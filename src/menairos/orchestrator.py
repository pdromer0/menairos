"""``menairos siguiente``: what the orchestrator launches (hito-1.md 3.1, T-11).

No model. Two steps, as the workflow runs them: :func:`decide` with a read token
(and ``actions: read`` for the sessions of the day) and :func:`apply` with the
App's token (only ``issues``), both inside the ``menairos-plaza`` concurrency
group, so two runs never take the same slot.

**What it launches:**

- With ``issues`` ``unlabeled`` of ``necesita-pedro`` (Pedro answered) on a task
  whose branch has an open pull request of ours: ``corregir`` on its current
  head, through the merge job (:mod:`menairos.pr_merge` with ``--evento
  issues``), with no slot and no daily cap (§3.1; R-01 of the 2nd validation).
- Otherwise, the next ``implementar``: the first ``pendiente · lista`` row of
  :mod:`menairos.milestone_status` (dependencies closed, no ``en-curso``, no
  ``necesita-pedro``, no open pull request of its branch, not ``donde: local``)
  in the lowest active milestone and the order of its tasks file, that the
  orchestrator may launch (not ``quien: codex``, effective mode
  ``automatico``: D33).
- Only with a free slot: the open tasks with ``en-curso`` and without an open
  pull request, that the orchestrator could launch, are fewer than
  ``autonomia.paralelismo`` (a local or manual task Pedro carries does not take
  one: P15).
- Only below the daily cap (:mod:`menairos.consumption`).

**What it writes:** ``en-curso`` on the chosen issue, after reading again that
nothing changed, and waiting until the list shows it; then the launch mark of
the attempt with its run (:mod:`menairos.launches`, T-13), also read back,
before the group is let go; the local tasks, assigned to the owner. The notices
go to the tracking issue in another job (:mod:`menairos.notices`).

**It fails closed:** an issue list, a pull request list or the sessions of the
day that cannot be read launch nothing and leave a notice.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Any

from menairos import app_comments as ac
from menairos import consumption, guardrails, launches, notices
from menairos import milestone_status as status
from menairos.closing_names import closing_branch
from menairos.github import GitHub, GitHubError, reread
from menairos.labels import IN_PROGRESS
from menairos.milestone_metrics import is_own_pull
from menairos.pr_rounds import NEEDS_PEDRO
from menairos.spec_validation import UsageError
from menairos.task_context import is_app, is_trusted
from menairos.task_issues import normalize_body
from menairos.tracking import tracked_milestone

IMPLEMENT, CORRECT, NOTHING = "implementar", "corregir", "nada"
ACTIONS = (IMPLEMENT, CORRECT, NOTHING)
DISPATCH, ISSUES = "workflow_dispatch", "issues"
CLOSED, UNLABELED = "closed", "unlabeled"
CHOSEN = "elegida"
ANSWERED = "respuesta-con-pr"
NOT_A_TASK = "no-es-tarea"
CLOSING_MERGE = "fusion-de-cierre"
"""The event of the merge of a closing pull request: it closes the tracking
issue of its milestone (``## Closes #N``). Nothing is launched: the N.1 is not
published yet, and ``cierre --aprobar`` launches the orchestrator when it is
(2.ª validación, R-06; T-19)."""
FULL = "plazas-llenas"
NO_TASKS = "sin-tareas"
BUDGET = "presupuesto"
LAUNCHED, CHANGED = "lanzado", "cambio"


@dataclass(frozen=True)
class Event:
    """What woke the orchestrator."""

    name: str = DISPATCH
    action: str | None = None
    issue: int | None = None
    label: str | None = None


@dataclass(frozen=True)
class Decision:
    """What one run of the orchestrator does."""

    action: str
    reason: str
    issue: int | None = None
    task: str | None = None
    milestone: int | None = None
    branch: str | None = None
    attempt: int | None = None
    pr: int | None = None
    head: str | None = None
    in_progress: tuple[int, ...] = ()
    """Every open task issue with ``en-curso`` when it decided."""
    occupied: int = 0
    parallel: int = 1
    count: consumption.Count | None = None
    notices: tuple[notices.Notice, ...] = ()
    assign: tuple[int, ...] = ()

    def as_json(self) -> dict[str, Any]:
        return {
            "accion": self.action,
            "motivo": self.reason,
            "issue": self.issue,
            "tarea": self.task,
            "hito": self.milestone,
            "rama": self.branch,
            "intento": self.attempt,
            "pr": self.pr,
            "cabeza": self.head,
            "en_curso": list(self.in_progress),
            "plazas": {"ocupadas": self.occupied, "paralelismo": self.parallel},
            "sesiones": self.count.as_json() if self.count is not None else None,
            "avisos": [n.as_json() for n in self.notices],
            "asignar": list(self.assign),
        }


@dataclass
class Task:
    """A task of an active milestone with its issue and its row."""

    milestone: int
    task: Mapping[str, Any]
    issue: Mapping[str, Any] | None
    row: status.Row
    labels: set[str] = field(default_factory=lambda: set[str]())

    @property
    def number(self) -> int:
        assert self.issue is not None
        return int(self.issue["number"])


def decide(
    root: Path,
    repo: str,
    event: Event = Event(),
    *,
    client: GitHub | None = None,
    today: date | None = None,
) -> Decision:
    """What to launch now, read-only."""
    expected = status.project_repo(root)
    if expected.lower() != repo.lower():
        raise UsageError(
            f"--repo «{repo}» no es el proyecto de menairos.toml («{expected}»)"
        )
    config = status.config_of(root)
    parallel = int(config["autonomia"]["paralelismo"])
    default_mode: str = config["modo"]["defecto"]
    day = today if today is not None else status.utc_today()
    reader = client if client is not None else GitHub(read_only=True)

    def unreadable() -> Decision:
        notice = notices.closed(notices.UNREADABLE_SLOTS, day)
        return Decision(
            NOTHING, notices.UNREADABLE_SLOTS, parallel=parallel, notices=(notice,)
        )

    try:
        seen = status.snapshot(reader, repo)
        listed = tasks(reader, root, seen)
    except GitHubError:
        return unreadable()

    if event.name == ISSUES:
        found = next(
            (t for t in listed if t.issue is not None and t.number == event.issue),
            None,
        )
        if found is None:
            reason = NOT_A_TASK
            if event.action == CLOSED and _closing_merge(seen, event.issue):
                reason = CLOSING_MERGE
            return Decision(NOTHING, reason, event.issue, parallel=parallel)
        if event.action == UNLABELED and event.label == NEEDS_PEDRO:
            opened = open_pull(seen, found)
            if opened is not None:
                return Decision(
                    CORRECT,
                    ANSWERED,
                    found.number,
                    str(found.task["id"]),
                    found.milestone,
                    str(found.task["rama"]),
                    pr=int(opened["number"]),
                    head=str(opened["head"]["sha"]),
                    parallel=parallel,
                )

    found_notices: list[notices.Notice] = []
    assign: list[int] = []
    for item in listed:
        if item.row.state == status.LOCAL and item.issue is not None:
            found_notices.append(
                notices.local(item.milestone, str(item.task["id"]), item.number)
            )
            if not _assigned(item.issue, seen.owner):
                assign.append(item.number)
    for milestone in sorted({t.milestone for t in listed}):
        rows = [t for t in listed if t.milestone == milestone]
        if status.STOPPED in status.row_notices(tuple(t.row for t in rows)):
            found_notices.append(
                notices.stopped(
                    milestone,
                    (
                        notices.row_text(
                            str(t.task["id"]), t.row.issue, t.row.state, t.row.step
                        )
                        for t in rows
                        if t.row.state != status.DONE and t.row.issue is not None
                    ),
                )
            )

    # Every open issue with en-curso, as apply lists them again: a task or not.
    in_progress = tuple(
        sorted(
            int(i["number"])
            for i in seen.issues
            if i.get("state") == "open" and IN_PROGRESS in _labels(i)
        )
    )
    occupied = sum(
        1
        for t in listed
        if t.row.state == status.RUNNING and launchable(t, default_mode)
    )
    base = Decision(
        NOTHING,
        FULL,
        in_progress=in_progress,
        occupied=occupied,
        parallel=parallel,
        notices=tuple(found_notices),
        assign=tuple(assign),
    )
    if occupied >= parallel:
        return base
    candidate = next(
        (
            t
            for t in listed
            if t.row.state == status.PENDING
            and t.row.step == status.READY
            and t.issue is not None
            and launchable(t, default_mode)
        ),
        None,
    )
    if candidate is None:
        return _replace(base, reason=NO_TASKS)
    try:
        count = consumption.count(reader, repo, day, consumption.daily_cap(root))
    except consumption.Unreadable:
        notice = notices.closed(notices.UNREADABLE_SESSIONS, day, candidate.milestone)
        return _replace(
            base,
            reason=notices.UNREADABLE_SESSIONS,
            notices=(*base.notices, notice),
        )
    if not count.launch:
        notice = notices.budget(candidate.milestone, day, count.sessions, count.cap)
        return _replace(
            base, reason=BUDGET, count=count, notices=(*base.notices, notice)
        )
    try:
        attempt = _next_attempt(reader, repo, candidate)
    except GitHubError, launches.LaunchError:
        notice = notices.closed(notices.UNREADABLE_SLOTS, day, candidate.milestone)
        return _replace(
            base,
            reason=notices.UNREADABLE_SLOTS,
            count=count,
            notices=(*base.notices, notice),
        )
    share = int(config["guardarrailes"]["aviso_presupuesto_pct"])
    if guardrails.day(count.sessions, count.cap, share):
        warning = notices.budget_warning(
            candidate.milestone, day, count.sessions + 1, count.cap
        )
        base = _replace(base, notices=(*base.notices, warning))
    return _replace(
        base,
        action=IMPLEMENT,
        reason=CHOSEN,
        issue=candidate.number,
        task=str(candidate.task["id"]),
        milestone=candidate.milestone,
        branch=str(candidate.task["rama"]),
        attempt=attempt,
        count=count,
    )


def apply(
    decision: Decision, repo: str, run: int, *, client: GitHub | None = None
) -> dict[str, Any]:
    """Write what ``decision`` says, with the App's token; what was done.

    With ``implementar``, ``run`` goes in the launch mark: the repaso tells by
    it whether the session is still alive (T-13).
    """
    writer = client if client is not None else GitHub()
    owner = repo.split("/")[0]
    assigned: list[int] = []
    for number in decision.assign:
        writer.post(f"repos/{repo}/issues/{number}/assignees", {"assignees": [owner]})
        assigned.append(number)
    done: dict[str, Any] = {
        "hecho": NOTHING,
        "motivo": decision.reason,
        "issue": decision.issue,
        "asignados": assigned,
    }
    if decision.action != IMPLEMENT:
        return done
    assert decision.issue is not None and decision.branch is not None
    number = decision.issue
    issue = writer.get(f"repos/{repo}/issues/{number}")
    labels = _labels(issue)
    now_in_progress = _in_progress(writer, repo)
    pulls = writer.get_all(
        f"repos/{repo}/pulls", {"state": "open", "head": f"{owner}:{decision.branch}"}
    )
    if (
        not isinstance(issue, dict)
        or issue.get("state") != "open"  # pyright: ignore[reportUnknownMemberType]
        or IN_PROGRESS in labels
        or NEEDS_PEDRO in labels
        or now_in_progress != set(decision.in_progress)
        or any(is_own_pull(p, repo, decision.branch) for p in pulls)
    ):
        return {**done, "hecho": CHANGED}
    writer.post(f"repos/{repo}/issues/{number}/labels", {"labels": [IN_PROGRESS]})
    shown = reread(
        writer, lambda: _in_progress(writer, repo), lambda found: number in found
    )
    if number not in shown:
        # Letting the group go now could give the slot twice: fail closed.
        raise GitHubError(
            f"#{number} tiene en-curso, pero la lista de issues aún no lo muestra: "
            "no se lanza la sesión",
            status=None,
            method="GET",
            path=f"repos/{repo}/issues",
        )
    assert decision.task is not None and decision.attempt is not None
    assert decision.milestone is not None
    launches.write(
        writer,
        repo,
        number,
        milestone=decision.milestone,
        task=decision.task,
        role=IMPLEMENT,
        attempt=decision.attempt,
        run=run,
    )
    return {**done, "hecho": LAUNCHED}


def checked(data: Any) -> Decision:
    """The decision of a JSON file; anything else is a :class:`UsageError`."""
    bad = UsageError("la decisión no tiene la forma de «menairos siguiente»")
    if not isinstance(data, dict):
        raise bad
    item: dict[str, Any] = data  # pyright: ignore[reportUnknownVariableType]

    def number(key: str, *, required: bool) -> int | None:
        value = item.get(key)
        if value is None and not required:
            return None
        if type(value) is not int or value < 1:
            raise bad
        return value

    def numbers(key: str) -> tuple[int, ...]:
        value = item.get(key)
        if not isinstance(value, list):
            raise bad
        found: list[int] = []
        for entry in value:  # pyright: ignore[reportUnknownVariableType]
            if type(entry) is not int or entry < 1:
                raise bad
            found.append(entry)
        return tuple(found)

    def text(key: str, *, required: bool) -> str | None:
        value = item.get(key)
        if value is None and not required:
            return None
        if not isinstance(value, str) or not value:
            raise bad
        return value

    action, reason = item.get("accion"), item.get("motivo")
    if action not in ACTIONS or not isinstance(reason, str) or not reason:
        raise bad
    implementing = action == IMPLEMENT
    slots = item.get("plazas")
    if not isinstance(slots, dict):
        raise bad
    parallel = slots.get("paralelismo")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    occupied = slots.get("ocupadas")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if type(parallel) is not int or type(occupied) is not int or parallel < 1:
        raise bad
    milestone = item.get("hito")
    if milestone is None and implementing:
        raise bad  # the launch mark needs it (T-13)
    if milestone is not None and (type(milestone) is not int or milestone < 0):
        raise bad
    task = text("tarea", required=implementing)
    if task is not None and not re.fullmatch(ac.TASK_ID, task):
        raise bad
    try:
        found_notices = tuple(notices.checked(n) for n in item.get("avisos") or [])
    except notices.BadNotice as error:
        raise bad from error
    return Decision(
        str(action),
        reason,
        number("issue", required=implementing),
        task,
        milestone if type(milestone) is int else None,
        text("rama", required=implementing),
        number("intento", required=implementing),
        in_progress=numbers("en_curso"),
        occupied=occupied,
        parallel=parallel,
        notices=found_notices,
        assign=numbers("asignar"),
    )


def _closing_merge(seen: status.Snapshot, number: int | None) -> bool:
    """Whether issue ``number`` is the tracking issue of a milestone whose
    closing pull request (its ``closing_branch``, by the App) is merged."""
    issue = next((i for i in seen.issues if i.get("number") == number), None)
    if issue is None or not is_trusted(issue, seen.owner):
        return False
    milestone = tracked_milestone(normalize_body(issue.get("body")))
    if milestone is None:
        return False
    branch = closing_branch(milestone)
    return any(
        is_app(pull) and pull.get("merged_at") and is_own_pull(pull, seen.repo, branch)
        for pull in seen.pulls
    )


def tasks(client: GitHub, root: Path, seen: status.Snapshot) -> list[Task]:
    """The tasks of the active milestones, lowest first, in their file's order."""
    found: list[Task] = []
    issues = status.task_issues(seen)
    for milestone in sorted(status.active(root, seen)):
        read = status.read_status(client, root, seen, milestone)
        for task, row in zip(
            status.tasks_of(root, milestone, seen), read.rows, strict=True
        ):
            issue = issues.get((task["id"], milestone))
            labels = _labels(issue) if issue is not None else set[str]()
            found.append(Task(milestone, task, issue, row, labels))
    return found


def launchable(item: Task, default_mode: str) -> bool:
    """Whether the orchestrator may launch ``item`` (not local, codex or manual)."""
    if item.task["donde"] == "local" or item.issue is None:
        return False
    return (
        status.launch_blocker(item.task, item.labels, default_mode, item.number) is None
    )


def open_pull(seen: status.Snapshot, item: Task) -> dict[str, Any] | None:
    """The open pull request of ours from ``item``'s branch, the newest."""
    own = [
        p
        for p in seen.pulls
        if is_own_pull(p, seen.repo, str(item.task["rama"]))
        and p.get("state") == "open"
    ]
    return max(own, key=lambda p: p["number"], default=None)


def _assigned(issue: Mapping[str, Any], owner: str) -> bool:
    found: Iterable[Any] = issue.get("assignees") or []
    return any(
        isinstance(a, dict) and str(a.get("login")).lower() == owner.lower()  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
        for a in found
    )


def _next_attempt(client: GitHub, repo: str, item: Task) -> int:
    """1 + the highest attempt of the task's ``implementar``: of the App's
    comments and of its launch marks (:func:`menairos.launches.next_attempt`),
    the numbering the repaso uses too.

    Whether the task may be launched at all is decided before, in its row
    (:func:`~menairos.milestone_status.policy_blocker`).
    """
    if item.issue is None or item.issue.get("comments") == 0:
        return 1
    return launches.next_attempt(
        client.get_all(f"repos/{repo}/issues/{item.number}/comments"),
        milestone=item.milestone,
        task=str(item.task["id"]),
        role=IMPLEMENT,
    )


def _in_progress(client: GitHub, repo: str) -> set[int]:
    """The open issues with ``en-curso`` now (pull requests are not issues)."""
    listed = client.get_all(
        f"repos/{repo}/issues", {"state": "open", "labels": IN_PROGRESS}
    )
    return {
        int(i["number"])
        for i in listed
        if isinstance(i, dict) and not i.get("pull_request")  # pyright: ignore[reportUnknownMemberType]
    }


def _labels(item: Any) -> set[str]:
    if not isinstance(item, dict):
        return set()
    found: Iterable[Any] = item.get("labels") or []  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return {str(label.get("name")) for label in found if isinstance(label, dict)}  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]


def _replace(decision: Decision, **changes: Any) -> Decision:
    return replace(decision, **changes)
