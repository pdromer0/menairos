"""The status table of a milestone (hito-1.md 3.2, T-12), with no model.

``menairos estado`` prints it and the tracking issue carries it: both come from
:func:`render`. Nothing free reaches it. Each cell is a fixed text with numbers
and task ids, taken from:

* the tasks file of the default branch (ids, ``rama``, ``depende_de``,
  ``donde``); not the titles, which a closing session may write (T-19);
* GitHub: the issue with the task's mark by a trusted author, its labels and
  state, the pull requests of its branch by a trusted author, and the App's
  ``politica`` and ``revision`` checks on the head of an open one;
* the App's comments with their mark (:func:`~menairos.task_context.is_app`):
  the sessions (``metricas`` and ``fallo``), the duration the workflow took from
  ``result``, and the reservation of a correction.

**State**, in this order: ``hecha`` (issue closed), ``esperando a Pedro``
(``necesita-pedro``, or ``politica`` in ``failure``), ``en revisión`` (an open
pull request), ``en curso`` (``en-curso``), ``local pendiente`` (``donde: local``
with its dependencies done) and ``pendiente``. In a project in automatic mode
(:func:`~menairos.environment.core.automatic_in_actions`), a task with its
dependencies done that the orchestrator does not launch (``quien: codex`` or an
effective mode that is not ``automatico``, D33) is ``esperando a Pedro`` too
(T-11, from the review of T-12); in manual mode Pedro launches every task.

**Sessions** are the distinct (role, run, attempt, digest) of the ``metricas``
and ``fallo`` marks; **time** is the sum of their durations.

**Notices**, derived from the rows: each ``local pendiente`` task, and a stopped
milestone (published tasks left, none running, in review or ready); and the
spent budget of the day, when the tracking issue has the orchestrator's
``presupuesto`` notice of that UTC day (T-11, :mod:`menairos.notices`).
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from menairos import app_comments as ac
from menairos import attempts, notices, pr_rounds, task_files, tracking
from menairos.environment.core import automatic_in_actions
from menairos.github import GitHub
from menairos.labels import IN_PROGRESS, effective_mode
from menairos.milestone_metrics import is_own_pull
from menairos.pr_diff import REVIEW_CHECK, app_checks
from menairos.schemas import apply_defaults
from menairos.spec_validation import (
    CONFIG_FILE,
    latest_milestone,
    load_required,
    milestones_with_tasks,
)
from menairos.task_context import is_app, is_trusted
from menairos.task_issues import find_markers, normalize_body
from menairos.tracking import tracked_milestone

PENDING, RUNNING, REVIEW = "pendiente", "en curso", "en revisión"
WAITING, LOCAL, DONE = "esperando a Pedro", "local pendiente", "hecha"
STATES = (PENDING, RUNNING, REVIEW, WAITING, LOCAL, DONE)
READY = "lista"
"""The step of a task that could start."""
POLICY_CHECK = "politica"
HEADER = (
    "| Tarea | Estado | Paso | Sesiones | Tiempo |",
    "| --- | --- | --- | ---: | ---: |",
)
NO_TIME, NO_DATA = "—", "sin dato"
STOPPED = "Hito parado: ninguna de las tareas que quedan puede avanzar sin Pedro."
CODEX = "la hace Codex"
AMBIGUOUS_MODE = "dos etiquetas de modo"
NO_NOTICES = "Ninguno."
_FAILED_RESULTS = ("fallo", "plan-rechazado")
_ROW = re.compile(r"\| T-[0-9]+(?: · #[0-9]+)? \| ([^|]+) \|.*")
"""A row of :func:`render`, with its state."""


@dataclass(frozen=True)
class Row:
    """One task of the table."""

    task: str
    issue: int | None
    state: str
    step: str
    sessions: int = 0
    milliseconds: int = 0
    unknown: int = 0
    """Sessions with no duration."""


@dataclass(frozen=True)
class Status:
    """The table of a milestone and its notices."""

    milestone: int
    rows: tuple[Row, ...]
    notices: tuple[str, ...]


@dataclass(frozen=True)
class Snapshot:
    """Every issue and pull request of the repository, read once."""

    repo: str
    issues: tuple[dict[str, Any], ...]
    pulls: tuple[dict[str, Any], ...]

    @property
    def owner(self) -> str:
        return self.repo.split("/")[0]


def snapshot(client: GitHub, repo: str) -> Snapshot:
    """Read the issues and pull requests of ``repo``, open and closed."""
    issues = tuple(
        issue
        for issue in client.get_all(f"repos/{repo}/issues", {"state": "all"})
        if isinstance(issue, dict) and not issue.get("pull_request")  # pyright: ignore[reportUnknownMemberType]
    )
    pulls = tuple(
        pull
        for pull in client.get_all(f"repos/{repo}/pulls", {"state": "all"})
        if isinstance(pull, dict)
    )
    return Snapshot(repo, issues, pulls)


def tasks_of(root: Path, milestone: int, seen: Snapshot) -> list[dict[str, Any]]:
    """The tasks of ``milestone``, with their defaults: its own and, only once the
    publication of its N.1 is complete (:func:`correction_published`), the N.1's
    after them (T-19). Until then nobody chooses or shows a task of the N.1."""
    files = task_files.load(root, milestone)
    found = list(files[0].tasks)
    if len(files) > 1 and correction_published(seen, milestone, files[1]):
        found += files[1].tasks
    return found


def correction_published(
    seen: Snapshot, milestone: int, correction: task_files.TasksFile
) -> bool:
    """Whether the N.1 of ``milestone`` is published entirely (2.ª validación, R-26).

    Every task of ``correction`` has its issue (:func:`task_issues`), all of them
    in one GitHub milestone with the file's title, created by the owner's account
    (its whole login, in ASCII, with type ``User``), whose description has the
    mark of :func:`menairos.task_files.publication_mark` with the digest of these
    tasks. ``cierre --aprobar`` writes the mark last.
    """
    issues = task_issues(seen)
    own = [issues.get((task["id"], milestone)) for task in correction.tasks]
    if not own or any(issue is None for issue in own):
        return False
    groups = [issue.get("milestone") if issue else None for issue in own]
    first = groups[0]
    if not isinstance(first, dict) or any(
        not isinstance(group, dict) or group.get("number") != first.get("number")  # pyright: ignore[reportUnknownMemberType]
        for group in groups
    ):
        return False
    title = str(first.get("title") or "").strip().casefold()  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    if title != str(correction.document["titulo"]).strip().casefold():
        return False
    creator: Any = first.get("creator")  # pyright: ignore[reportUnknownMemberType]
    login = creator.get("login") if isinstance(creator, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if (
        not isinstance(login, str)
        or not login.isascii()
        or login.lower() != seen.owner.lower()
        or creator.get("type") != "User"  # pyright: ignore[reportUnknownMemberType, reportOptionalMemberAccess]
    ):
        return False
    mark = task_files.read_publication_mark(first.get("description"))  # pyright: ignore[reportUnknownMemberType]
    return mark == (milestone, task_files.publication_digest(correction.tasks))


def active(root: Path, seen: Snapshot) -> list[int]:
    """The milestones whose table can change: a published task still open, or a
    tracking issue that is open or, closed, still shows a task not done."""
    tracked: set[int] = set()
    for issue in seen.issues:
        if not is_trusted(issue, seen.owner):
            continue
        body = normalize_body(issue.get("body"))
        milestone = tracked_milestone(body)
        if milestone is not None and (
            issue.get("state") == "open" or _unfinished(body)
        ):
            tracked.add(milestone)
    open_tasks = {
        milestone
        for (_, milestone), issue in task_issues(seen).items()
        if issue.get("state") == "open"
    }
    found = milestones_with_tasks(root)
    return [m for m in found if m in tracked or m in open_tasks]


def shown(root: Path, seen: Snapshot) -> list[int]:
    """What ``estado`` prints without ``--hito``: the active milestones or, with
    none, the latest."""
    return active(root, seen) or [latest_milestone(root)]


def config_of(root: Path) -> dict[str, Any]:
    """The ``menairos.toml`` of ``root``, with its defaults."""
    return apply_defaults("menairos", load_required(root, CONFIG_FILE, "menairos"))


def launch_blocker(
    task: Mapping[str, Any], names: Iterable[str], default_mode: str, number: int
) -> str | None:
    """Why the orchestrator does not launch ``task`` (its step), or ``None``.

    ``quien: codex`` is done by Codex, only in manual mode; an effective mode
    that is not ``automatico`` is Pedro's (D33); two ``modo:*`` labels, fail
    closed.
    """
    if task["quien"] == "codex":
        return CODEX
    mode, _ = effective_mode(names, task["modo"], default_mode)
    if mode is None:
        return AMBIGUOUS_MODE
    if mode != "automatico":
        return f"modo {mode}: /implementar {number}"
    return None


def policy_blocker(
    client: GitHub,
    repo: str,
    milestone: int,
    task: Mapping[str, Any],
    issue: Mapping[str, Any],
) -> str | None:
    """Why the policy of attempts holds the next ``implementar`` (T-16), or ``None``.

    Two failed attempts in the window, or an escalation that is not answered
    (the label taken off by another account, or cut, or unreadable): the task
    waits for Pedro, as the repaso (T-13) writes the escalation. An answered
    escalation, or one he took the label off with no answer, does not hold it
    (hito-1.md 4.5). A history with an undated comment holds it too; GitHub
    failing is an error of the caller, as for the sessions of the row.
    """
    if issue.get("comments") == 0:
        return None
    try:
        found = attempts.read(
            client, repo, int(issue["number"]), milestone=milestone, task=task["id"]
        )
    except attempts.AttemptsError:
        return "intentos ilegibles"
    verdict = attempts.decide(found, None)
    if verdict.action == attempts.ESCALATE:
        return "intentos agotados"
    if verdict.action == attempts.WAIT:
        return f"escalado sin responder ({verdict.reason})"
    return None


def read_status(
    client: GitHub,
    root: Path,
    seen: Snapshot,
    milestone: int,
    *,
    today: date | None = None,
    budget_pending: bool = False,
) -> Status:
    """The table of ``milestone`` as GitHub is now.

    With ``today`` it looks for the ``presupuesto`` notice of that day in the
    tracking issue; ``budget_pending`` says one is about to be written.
    """
    config = config_of(root)
    tasks = tasks_of(root, milestone, seen)
    issues = task_issues(seen)
    done = {
        task["id"]
        for task in tasks
        if (task["id"], milestone) in issues
        and issues[task["id"], milestone].get("state") == "closed"
    }
    automatic = automatic_in_actions(config)
    default_mode: str = config["modo"]["defecto"]
    rows = tuple(
        _row(
            client,
            seen,
            milestone,
            task,
            issues.get((task["id"], milestone)),
            done,
            default_mode if automatic else None,
        )
        for task in tasks
    )
    found = row_notices(rows)
    if budget_pending or (
        today is not None and _budget_spent(client, seen, milestone, today)
    ):
        found = (*found, budget_notice(today))
    return Status(milestone, rows, found)


def budget_notice(day: date | None) -> str:
    """The table's line for a spent budget."""
    when = f" ({day.isoformat()})" if day is not None else ""
    return (
        f"Presupuesto del día agotado{when}: no se lanza ningún `implementar` más "
        "hasta el día siguiente (UTC)."
    )


def utc_today() -> date:
    return datetime.now(UTC).date()


def tracking_issues(seen: Snapshot, milestone: int) -> list[dict[str, Any]]:
    """The tracking issues of ``milestone``, the one that counts first."""
    return tracking.find(seen.issues, seen.owner, milestone)


def _budget_spent(client: GitHub, seen: Snapshot, milestone: int, day: date) -> bool:
    found = tracking_issues(seen, milestone)
    if not found or found[0].get("comments") == 0:
        return False
    comments = client.get_all(f"repos/{seen.repo}/issues/{found[0]['number']}/comments")
    return notices.budget_spent(notices.posted(comments, milestone), milestone, day)


def project_repo(root: Path) -> str:
    """``proyecto.repo`` of the ``menairos.toml`` of ``root``."""
    return load_required(root, CONFIG_FILE, "menairos")["proyecto"]["repo"]


def status_text(
    root: Path, milestone: int | None = None, *, client: GitHub | None = None
) -> str:
    """What ``menairos estado`` prints: the table of ``milestone`` or of
    :func:`shown`, as the tracking issues carry them."""
    repo = project_repo(root)
    reader = client if client is not None else GitHub(read_only=True)
    seen = snapshot(reader, repo)
    chosen = [milestone] if milestone is not None else shown(root, seen)
    today = utc_today()
    return "\n".join(
        render(read_status(reader, root, seen, m, today=today)) for m in chosen
    )


def render(status: Status) -> str:
    """The Markdown of the table and its notices."""
    lines = [f"### Seguimiento del hito {status.milestone}", "", *HEADER]
    for row in status.rows:
        task = row.task if row.issue is None else f"{row.task} · #{row.issue}"
        lines.append(
            f"| {task} | {row.state} | {row.step} | {row.sessions} | {_time(row)} |"
        )
    lines += ["", "### Avisos", ""]
    lines += [f"- {notice}" for notice in status.notices or (NO_NOTICES,)]
    return "\n".join(lines) + "\n"


def _unfinished(body: str) -> bool:
    """Whether the table of a tracking issue still shows a task not done."""
    rows = (_ROW.fullmatch(line) for line in body.split("\n"))
    return any(found is not None and found[1] != DONE for found in rows)


def _time(row: Row) -> str:
    if not row.sessions:
        return NO_TIME
    if row.unknown == row.sessions:
        return NO_DATA
    seconds = row.milliseconds // 1000
    total = f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"
    return f"{total} ({row.unknown} {NO_DATA})" if row.unknown else total


def row_notices(rows: tuple[Row, ...]) -> tuple[str, ...]:
    found = [
        f"Tarea local pendiente: {row.task} (#{row.issue}). "
        f"Lánzala con `/implementar {row.issue}`."
        for row in rows
        if row.state == LOCAL
    ]
    left = [row for row in rows if row.state != DONE]
    moving = any(
        row.state in (RUNNING, REVIEW) or (row.state == PENDING and row.step == READY)
        for row in left
    )
    if not moving and any(row.issue is not None for row in left):
        found.append(STOPPED)
    return tuple(found)


def task_issues(seen: Snapshot) -> dict[tuple[str, int], dict[str, Any]]:
    """The issue of each (task, milestone): its only mark, by a trusted author.

    With two, the one with the lowest number.
    """
    found: dict[tuple[str, int], dict[str, Any]] = {}
    for issue in sorted(seen.issues, key=lambda i: i["number"]):
        if not is_trusted(issue, seen.owner):
            continue
        markers = find_markers(normalize_body(issue.get("body")))
        if len(markers) == 1:
            found.setdefault((markers[0].task, markers[0].milestone), issue)
    return found


def _row(
    client: GitHub,
    seen: Snapshot,
    milestone: int,
    task: Mapping[str, Any],
    issue: dict[str, Any] | None,
    done: set[str],
    default_mode: str | None = None,
) -> Row:
    """The row of ``task``; ``default_mode`` only in automatic mode."""
    name: str = task["id"]
    waits = [d for d in task["depende_de"] if d not in done]
    if issue is None:
        return Row(name, None, PENDING, "sin publicar")
    number: int = issue["number"]
    own = sorted(
        (p for p in seen.pulls if is_own_pull(p, seen.repo, task["rama"])),
        key=lambda p: p["number"],
    )
    sessions, milliseconds, unknown, failed = _sessions(
        client, seen.repo, issue, milestone, name
    )

    def row(state: str, step: str) -> Row:
        return Row(name, number, state, step, sessions, milliseconds, unknown)

    if issue.get("state") == "closed":
        merged = [p["number"] for p in own if p.get("merged_at")]
        step = f"PR #{merged[-1]} fusionado" if merged else "cerrado sin PR"
        return row(DONE, step)
    opened = next((p for p in reversed(own) if p.get("state") == "open"), None)
    labels = _labels(issue) | (_labels(opened) if opened else set())
    if pr_rounds.NEEDS_PEDRO in labels:
        return row(WAITING, "escalado")
    if opened is not None:
        return row(*_review(client, seen.repo, opened))
    if IN_PROGRESS in labels:
        return row(RUNNING, f"intento {failed} fallido" if failed else "implementar")
    if waits:
        return row(PENDING, f"espera a {', '.join(waits)}")
    if task["donde"] == "local":
        return row(LOCAL, f"lanzar /implementar {number}")
    if default_mode is not None:
        blocker = launch_blocker(task, labels, default_mode, number)
        if blocker is not None:
            return row(WAITING, blocker)
    held = policy_blocker(client, seen.repo, milestone, task, issue)
    if held is not None:
        return row(WAITING, held)
    return row(PENDING, READY)


def _review(client: GitHub, repo: str, pull: dict[str, Any]) -> tuple[str, str]:
    """State and step of an open pull request."""
    number: int = pull["number"]
    sha = str(pull["head"]["sha"])
    if _conclusion(client, repo, sha, POLICY_CHECK) == "failure":
        return WAITING, f"PR #{number} retenido por politica"
    try:
        reserved = [
            r.round
            for r in pr_rounds.reservations(client, repo, number)
            if r.head == sha
        ]
    except pr_rounds.RoundsError:
        reserved = []  # the merge job fails closed on it; the table goes on
    if reserved:
        return REVIEW, f"PR #{number}: corrección, ronda {max(reserved)}"
    verdict = _conclusion(client, repo, sha, REVIEW_CHECK)
    if verdict == "failure":
        return REVIEW, f"PR #{number}: cambios pedidos"
    if verdict in ("success", "neutral"):
        return REVIEW, f"PR #{number}: revisado"
    return REVIEW, f"PR #{number} abierto"


def _conclusion(client: GitHub, repo: str, sha: str, name: str) -> str | None:
    """The conclusion of the App's newest ``name`` check at ``sha``."""
    runs = app_checks(client, repo, sha, name)
    if not runs:
        return None
    newest = max(runs, key=lambda run: run.get("id", 0))
    conclusion = newest.get("conclusion")
    return conclusion if isinstance(conclusion, str) else None


def _sessions(
    client: GitHub, repo: str, issue: Mapping[str, Any], milestone: int, task: str
) -> tuple[int, int, int, int | None]:
    """Sessions, their known milliseconds, how many have none, and the attempt of
    the last one if it failed."""
    if issue.get("comments") == 0:
        return 0, 0, 0, None
    durations: dict[tuple[str, int, int, str], int | None] = {}
    # Of each session: its newest comment's id and whether it failed.
    outcomes: dict[tuple[str, int, int, str], tuple[int, bool]] = {}
    path = f"repos/{repo}/issues/{issue['number']}/comments"
    for comment in client.get_all(path):
        if not isinstance(comment, dict) or not is_app(comment):
            continue
        body = comment.get("body")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        text = body.replace("\r\n", "\n") if isinstance(body, str) else ""
        mark = ac.read_mark(text)
        if mark is None or (mark.milestone, mark.task) != (milestone, task):
            continue
        if mark.kind not in ("sesion", "metricas", "fallo"):
            continue
        key = (mark.role, mark.run, mark.attempt, mark.digest)
        if mark.kind == "metricas":
            durations[key] = ac.metrics_duration(text)
        elif mark.kind == "fallo":
            durations.setdefault(key, None)
        newest, failed = outcomes.get(key, (0, False))
        if mark.kind == "fallo":
            failed = True
        elif mark.kind == "sesion":
            failed = failed or ac.session_result(text) in _FAILED_RESULTS
        outcomes[key] = (max(newest, comment.get("id", 0)), failed)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    known = [ms for ms in durations.values() if ms is not None]
    last = max(outcomes, key=lambda key: outcomes[key][0], default=None)
    attempt = last[2] if last is not None and outcomes[last][1] else None
    return len(durations), sum(known), len(durations) - len(known), attempt


def _labels(item: Mapping[str, Any]) -> set[str]:
    found: Iterable[Any] = item.get("labels") or []
    return {str(label.get("name")) for label in found if isinstance(label, dict)}  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType, reportUnknownVariableType]
