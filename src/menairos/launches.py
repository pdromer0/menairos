"""Which run launched an attempt of a session, and whether it still lives (T-13).

hito-1.md 3.3: the repaso checks that each ``en-curso`` has a live run, and
relaunches the one that died. GitHub does not say which run carries the session
of an issue, so whoever launches one leaves it written: **the launch mark**, a
comment of the App in the task's issue (or in the tracking issue, with the task
``cierre``) with the mark ``tipo=lanzamiento``, the role of the session, the
attempt and the run (:func:`launch_comment`). It is written inside the
concurrency group of the launch (``menairos-plaza``), and read back before the
group is let go (:func:`write`), as ``en-curso`` is.

- **Alive:** ``GET actions/runs/{run}`` is not ``completed`` (a 404 is dead), as
  the reservations of a correction (:mod:`menairos.pr_rounds`).
- **A lost attempt** (:func:`status`): a dead launch whose run started its
  session (a job ``<caller> / sesion`` with steps, the rule of
  :mod:`menairos.consumption`) and left no comment of an attempt of that run
  (``sesion``, ``fallo``, ``metricas`` or ``escalado``). It counts as a failure
  of the policy of attempts (``unaccounted`` of :func:`menairos.attempts.decide`).
  A run that never started its session (the daily cap, ``preparar`` failing) is
  no attempt: it does not count.

The orchestrator (``menairos siguiente``) and the repaso write it; the
``cerrar`` launched by its own event (T-18) too. Only the App's comments with
the whole mark count, and the digest has to be the one of its fields.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from menairos import app_comments as ac
from menairos import attempts, markdown
from menairos.github import GitHub, GitHubError, reread
from menairos.task_context import is_app

KIND = "lanzamiento"
ROLES = ("implementar", "revisar", "cerrar")
"""The roles a launch mark is written for: ``corregir`` has its reservation."""
SESSION_JOB = "sesion"
"""The job of ``sesion.yml``; GitHub shows it as ``<caller> / sesion``."""
CALLERS = {"implementar": "sesion", "revisar": "revision", "cerrar": "cierre"}
"""The job of a thin workflow that calls ``sesion.yml`` for each role, in the
orchestrator and the repaso (T-18 names ``cierre`` the one of ``cerrar``)."""
_HEAD = re.compile(r"- Cabeza: `([0-9a-f]{40})`")
_STARTED = ("in_progress", "completed")


class LaunchError(Exception):
    """A launch mark that cannot be written or read back: nothing is launched."""


@dataclass(frozen=True)
class Launch:
    """An attempt of a session that a run launched."""

    role: str
    attempt: int
    run: int
    when: datetime
    head: str | None = None
    """For ``revisar``: the head it reviews."""
    url: str | None = None


def digest(role: str, attempt: int, run: int, head: str | None) -> str:
    key = f"{KIND} papel={role} intento={attempt} ejecucion={run} cabeza={head or '-'}"
    return ac.output_digest(key.encode())


def launch_comment(
    milestone: int,
    task: str,
    role: str,
    attempt: int,
    run: int,
    run_url: str,
    head: str | None = None,
) -> str:
    """The comment of a launch: fixed lines, nothing of a model."""
    if role not in ROLES:
        raise ValueError(f"«{role}» no lleva marca de lanzamiento")
    if (head is None) != (role != "revisar"):
        raise ValueError("solo un lanzamiento de revisar lleva cabeza")
    mark = ac.Mark(
        KIND, milestone, task, role, attempt, run, digest(role, attempt, run, head)
    )
    lines = [
        mark.text,
        f"### Lanzamiento · `{role}` · intento {attempt}",
        "",
        f"- Ejecución: [{run}]({run_url})",
    ]
    if head is not None:
        lines.append(f"- Cabeza: `{head}`")
    return "\n".join(lines) + "\n"


def launches(
    comments: Iterable[Any], *, milestone: int, task: str, role: str
) -> list[Launch]:
    """The launches of ``role`` of the task in ``comments``, oldest first.

    A comment of the App with the launch mark whose digest is not the one of
    its fields (or of its head line) is a :class:`LaunchError`: a launch is
    never skipped in silence.
    """
    found: list[Launch] = []
    for comment in comments:
        if not isinstance(comment, dict) or not is_app(comment):
            continue
        body = comment.get("body")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        text = body.replace("\r\n", "\n") if isinstance(body, str) else ""
        mark = ac.read_mark(text)
        if (
            mark is None
            or mark.kind != KIND
            or mark.role != role
            or (mark.milestone, mark.task) != (milestone, task)
        ):
            continue
        head = _head(text)
        if mark.digest != digest(mark.role, mark.attempt, mark.run, head):
            raise LaunchError(
                "una marca de lanzamiento de la App no casa con su huella"
            )
        found.append(
            Launch(
                mark.role,
                mark.attempt,
                mark.run,
                _when(comment.get("created_at")),  # pyright: ignore[reportUnknownMemberType]
                head,
                comment.get("html_url"),  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
            )
        )
    return sorted(found, key=lambda launch: (launch.when, launch.attempt))


def _head(text: str) -> str | None:
    for line in markdown.parse(text).lines:
        found = None if line.in_code else _HEAD.fullmatch(line.text.rstrip())
        if found:
            return found[1]
    return None


def _when(value: Any) -> datetime:
    if isinstance(value, str):
        try:
            moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            moment = None
        if moment is not None and moment.tzinfo is not None:
            return moment
    raise LaunchError("una marca de lanzamiento de la App no dice cuándo se escribió")


def accounted(
    comments: Iterable[Any], *, milestone: int, task: str, role: str
) -> frozenset[int]:
    """The runs that left a comment of an attempt of ``role`` (any outcome)."""
    runs: set[int] = set()
    for comment in comments:
        if not isinstance(comment, dict) or not is_app(comment):
            continue
        body = comment.get("body")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        mark = ac.read_mark(body if isinstance(body, str) else None)
        if (
            mark is not None
            and mark.kind in attempts.ATTEMPT_KINDS
            and mark.role == role
            and (mark.milestone, mark.task) == (milestone, task)
        ):
            runs.add(mark.run)
    return frozenset(runs)


def next_attempt(
    comments: Iterable[Any], *, milestone: int, task: str, role: str
) -> int:
    """1 + the highest attempt of ``role``: of its comments and its launches.

    The orchestrator and the repaso number the same way: an attempt that died
    without a comment keeps its number.
    """
    listed = list(comments)
    highest = 0
    for comment in listed:
        if not isinstance(comment, dict) or not is_app(comment):
            continue
        body = comment.get("body")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        mark = ac.read_mark(body if isinstance(body, str) else None)
        if (
            mark is not None
            and mark.kind in (*attempts.ATTEMPT_KINDS, KIND)
            and mark.role == role
            and (mark.milestone, mark.task) == (milestone, task)
        ):
            highest = max(highest, mark.attempt)
    return highest + 1


# ── Runs ────────────────────────────────────────────────────────────────────


def alive(client: GitHub, repo: str, run: int) -> bool:
    """Whether ``run`` is still going (a 404 is a run that is gone)."""
    try:
        data = client.get(f"repos/{repo}/actions/runs/{run}")
    except GitHubError as error:
        if error.status == 404:
            return False
        raise
    status = data.get("status") if isinstance(data, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return status != "completed"


def started_session(client: GitHub, repo: str, run: int, caller: str) -> bool:
    """Whether ``run`` has a job ``<caller> / sesion`` that started (with steps).

    The rule of :mod:`menairos.consumption`: a job cancelled before a runner
    took it has no steps, and a skipped one is no session. A run that is gone
    (404) started none that can be told.
    """
    name = f"{caller} / {SESSION_JOB}"
    path = f"repos/{repo}/actions/runs/{run}/jobs"
    page = 1
    seen = 0
    while True:
        try:
            answer = client.get(path, {"filter": "all", "per_page": 100, "page": page})
        except GitHubError as error:
            if error.status == 404:
                return False
            raise
        jobs = answer.get("jobs") if isinstance(answer, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        total = answer.get("total_count") if isinstance(answer, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if not isinstance(jobs, list) or not isinstance(total, int):
            raise LaunchError(f"GitHub dio una respuesta que no se entiende en {path}")
        for job in jobs:  # pyright: ignore[reportUnknownVariableType]
            if (
                isinstance(job, dict)
                and job.get("name") == name  # pyright: ignore[reportUnknownMemberType]
                and job.get("status") in _STARTED  # pyright: ignore[reportUnknownMemberType]
                and job.get("conclusion") != "skipped"  # pyright: ignore[reportUnknownMemberType]
                and job.get("steps")  # pyright: ignore[reportUnknownMemberType]
            ):
                return True
        seen += len(jobs)  # pyright: ignore[reportUnknownArgumentType]
        if seen >= total or not jobs:
            return False
        page += 1


@dataclass(frozen=True)
class Status:
    """What the launches of a role say now."""

    alive: Launch | None
    """The newest launch whose run is still going, if any."""
    lost: tuple[Launch, ...]
    """Dead launches since ``since`` whose session started and left no comment."""
    launched: bool
    """Whether there is any launch mark of the role (since ``since`` or not)."""


def status(
    client: GitHub,
    repo: str,
    comments: Sequence[Any],
    *,
    milestone: int,
    task: str,
    role: str,
    since: datetime | None = None,
    head: str | None = None,
) -> Status:
    """The live launch of ``role`` and the attempts lost since ``since``.

    With ``head`` (``revisar``), only the launches of that head count.
    """
    found = [
        launch
        for launch in launches(comments, milestone=milestone, task=task, role=role)
        if head is None or launch.head == head
    ]
    done = accounted(comments, milestone=milestone, task=task, role=role)
    living: Launch | None = None
    lost: list[Launch] = []
    for launch in reversed(found):
        if alive(client, repo, launch.run):
            living = living or launch
            continue
        if launch.run in done or (since is not None and launch.when <= since):
            continue
        if started_session(client, repo, launch.run, CALLERS[role]):
            lost.append(launch)
    return Status(living, tuple(reversed(lost)), bool(found))


# ── Writing ─────────────────────────────────────────────────────────────────


def write(
    client: GitHub,
    repo: str,
    issue: int,
    *,
    milestone: int,
    task: str,
    role: str,
    attempt: int,
    run: int,
    head: str | None = None,
) -> Launch:
    """The launch mark in ``issue``, read back until the list shows it.

    If it is there already (a repeated run of the job), it is not written
    again. Raises :class:`LaunchError` if it cannot be seen after writing:
    letting the group go then could launch twice.
    """

    def mine(listed: Iterable[Any]) -> Launch | None:
        return next(
            (
                launch
                for launch in launches(
                    listed, milestone=milestone, task=task, role=role
                )
                if (launch.attempt, launch.run, launch.head) == (attempt, run, head)
            ),
            None,
        )

    path = f"repos/{repo}/issues/{issue}/comments"
    found = mine(client.get_all(path))
    if found is not None:
        return found
    body = launch_comment(milestone, task, role, attempt, run, run_url(repo, run), head)
    client.post(path, {"body": body})
    seen = mine(
        reread(
            client, lambda: list(client.get_all(path)), lambda c: mine(c) is not None
        )
    )
    if seen is None:
        raise LaunchError(
            f"la marca de lanzamiento de #{issue} no se ve tras escribirla: no se "
            "lanza la sesión"
        )
    return seen


def run_url(repo: str, run: int) -> str:
    return f"https://github.com/{repo}/actions/runs/{run}"
