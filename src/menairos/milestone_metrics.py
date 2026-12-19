"""The metrics of a milestone, read from its pull requests (hito-0.md 6.2).

:func:`collect_metrics` asks GitHub, with ``GET`` only, for the pull requests
of each task's branch and keeps the numbers the report shows: how long each
one took from open to merged, the approval time of its plan and the duration
of its N3 (the ``- Plan aprobado:`` and ``- N3:`` lines of its ``Métricas``,
5.2) and its rounds of review.

Everything on a pull request is written by someone, so nothing free reaches the
report. A pull request counts only if its author passes
:func:`menairos.task_context.is_trusted` and its branch is this repository's
own; the links are built here, and the two values taken from the body must match
a strict pattern, or they come out as ``ilegible``.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from menairos import app_comments as ac
from menairos import markdown
from menairos.github import GitHub
from menairos.task_context import is_app, is_trusted

NO_DATA = ac.NO_DATA
UNREADABLE = "ilegible"
NOT_MERGED = "sin fusionar"

METRICS_SECTION = "Métricas"
ADJUSTMENTS_SECTION = "Ajustes de la revisión"
CHANGES_REQUESTED = "CHANGES_REQUESTED"

_UTC_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_DURATION = re.compile(r"[\w .,:~()+-]{1,40}")
_DIGIT = re.compile(r"[0-9]")
_APPROVED = re.compile(r"- Plan aprobado:(.*)")
_N3 = re.compile(r"- N3:(.*)")


@dataclass(frozen=True)
class PullMetrics:
    """One pull request of a task. The text fields are final: see the constants."""

    number: int
    url: str
    state: str
    elapsed: str
    plan_approved: str
    n3: str
    changes_requested: int
    adjusted: bool


@dataclass(frozen=True)
class TaskMetrics:
    """The pull requests of one task's branch, by ascending number."""

    task: str
    branch: str
    pulls: tuple[PullMetrics, ...]


@dataclass(frozen=True)
class Metrics:
    """The metrics of every task, and how many pull requests were left out."""

    tasks: tuple[TaskMetrics, ...]
    ignored: int


def collect_metrics(
    client: GitHub, repo: str, tasks: Iterable[tuple[str, str]]
) -> Metrics:
    """The metrics of ``tasks``, as ``(id, branch)`` pairs, in ``repo``.

    Each branch is asked as ``dueño:rama``: without the owner GitHub ignores the
    filter and answers with anybody's pull requests (T-22). The answer is
    checked anyway. A call that fails raises ``GitHubError``.
    """
    owner = repo.split("/")[0]
    collected: list[TaskMetrics] = []
    ignored = 0
    for task, branch in tasks:
        found = client.get_all(
            f"repos/{repo}/pulls", {"head": f"{owner}:{branch}", "state": "all"}
        )
        own = [p for p in found if is_own_pull(p, repo, branch)]
        ignored += len(found) - len(own)
        pulls = sorted(own, key=lambda p: p["number"])
        collected.append(
            TaskMetrics(
                task, branch, tuple(_metrics(client, repo, owner, p) for p in pulls)
            )
        )
    return Metrics(tuple(collected), ignored)


def reviewer_marks(
    client: GitHub, repo: str, tasks: Iterable[tuple[str, str]]
) -> dict[str, tuple[str, ...]]:
    """The decisions the reviewer marked, by task (hito-1.md 2.1, T-08).

    For each merged pull request of the task's branch (by a trusted author, from
    this repository), its last review comment of the App for that task (by run
    and attempt of its mark): with rounds, the review of the head that was
    merged. The marks of every merged pull request of the task are joined (a
    task may go in two). Only ids of the task count. They are read from the
    comment, not written in the decisions file: that would need a commit in the
    branch, which would start the review again (topic 7.2).
    """
    owner = repo.split("/")[0]
    found: dict[str, tuple[str, ...]] = {}
    for task, branch in tasks:
        listed = client.get_all(
            f"repos/{repo}/pulls", {"head": f"{owner}:{branch}", "state": "all"}
        )
        marked: set[str] = set()
        for pull in listed:
            if not is_own_pull(pull, repo, branch) or not _dig(pull, "merged_at"):
                continue
            marked.update(_last_marks(client, repo, task, pull["number"]))
        if marked:
            found[task] = tuple(sorted(marked, key=_decision_order))
    return found


def _last_marks(client: GitHub, repo: str, task: str, number: int) -> tuple[str, ...]:
    latest: tuple[tuple[int, int], tuple[str, ...]] | None = None
    for comment in client.get_all(f"repos/{repo}/issues/{number}/comments"):
        if not isinstance(comment, dict) or not is_app(comment):
            continue
        body = comment.get("body")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if not isinstance(body, str):
            continue
        mark = ac.read_mark(body)
        if mark is None or mark.kind != "revision" or mark.task != task:
            continue
        decisions = ac.review_decisions(body)
        if decisions is None:
            continue
        key = (mark.run, mark.attempt)
        if latest is None or key >= latest[0]:
            latest = (key, decisions)
    if latest is None:
        return ()
    return tuple(d for d in latest[1] if d.startswith(f"{task}-D"))


def _decision_order(decision: str) -> tuple[str, int]:
    task, number = decision.rsplit("-D", 1)
    return task, int(number)


def is_own_pull(pull: Any, repo: str, branch: str) -> bool:
    """Our author, our repository's branch and the branch asked for."""
    if not isinstance(pull, dict) or type(pull.get("number")) is not int:  # pyright: ignore[reportUnknownMemberType]
        return False
    head = _dig(pull, "head")
    source = _dig(head, "repo", "full_name")
    return (
        is_trusted(pull, repo.split("/")[0])
        and isinstance(source, str)
        and source.lower() == repo.lower()
        and _dig(head, "ref") == branch
    )


def _metrics(
    client: GitHub, repo: str, owner: str, pull: dict[str, Any]
) -> PullMetrics:
    number: int = pull["number"]
    reviews = client.get_all(f"repos/{repo}/pulls/{number}/reviews")
    rounds = sum(
        isinstance(r, dict)
        and r.get("state") == CHANGES_REQUESTED  # pyright: ignore[reportUnknownMemberType]
        and is_trusted(r, owner)
        for r in reviews
    )
    text = pull.get("body")
    body = markdown.parse(text if isinstance(text, str) else "")
    return PullMetrics(
        number=number,
        url=f"https://github.com/{repo}/pull/{number}",
        state=_state(pull),
        elapsed=_elapsed(pull),
        plan_approved=_plan_approved(body),
        n3=_n3(body),
        changes_requested=rounds,
        adjusted=any(h.text == ADJUSTMENTS_SECTION for h in body.headings),
    )


def _state(pull: dict[str, Any]) -> str:
    if pull.get("merged_at") is not None:
        return "fusionado"
    return "abierto" if pull.get("state") == "open" else "cerrado"


def _elapsed(pull: dict[str, Any]) -> str:
    """``H:MM:SS`` from opened to merged, with the hours in total (no days).

    Not ``closed_at``: a pull request closed without merging has no time.
    """
    merged = pull.get("merged_at")
    if merged is None:
        return NOT_MERGED
    start, end = parse_utc(pull.get("created_at")), parse_utc(merged)
    if start is None or end is None or end < start:
        return UNREADABLE
    seconds = int((end - start).total_seconds())
    return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def parse_utc(text: Any) -> datetime | None:
    """A time as ``2026-01-31T09:00:00Z`` and nothing else, or ``None``."""
    if not isinstance(text, str) or _UTC_TIME.fullmatch(text) is None:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None


def read_figures(body: str | None) -> ac.Figures:
    """The figures of ``Métricas`` in the body of a pull request, only if they
    are valid: the publisher writes no other (milestone 2, T-01).

    Stricter than the report with the N3: it needs a digit, so ``sin dato`` or
    ``no ejecutada`` is no data.
    """
    text = (body or "").replace("\r\n", "\n").replace("\r", "\n")
    document = markdown.parse(text)
    approved, n3 = _metric_line(document, _APPROVED), _metric_line(document, _N3)
    if n3 is not None and not (_DURATION.fullmatch(n3) and _DIGIT.search(n3)):
        n3 = None
    if n3 is not None and ac.has_closing_keyword(n3):
        n3 = None  # The publisher writes it as it is: «fixes GH-12» would close.
    return ac.Figures(approved if parse_utc(approved) is not None else None, n3)


def _plan_approved(body: markdown.Document) -> str:
    value = _metric_line(body, _APPROVED)
    if value is None or value == NO_DATA:
        return NO_DATA
    return value if parse_utc(value) is not None else UNREADABLE


def _n3(body: markdown.Document) -> str:
    value = _metric_line(body, _N3)
    if value is None:
        return NO_DATA
    return value if _DURATION.fullmatch(value) else UNREADABLE


def _metric_line(body: markdown.Document, pattern: re.Pattern[str]) -> str | None:
    """The value of the first line of ``Métricas`` that matches, if it has one.

    An empty value (the template as it comes) is no data: ``None``.
    """
    for heading in body.headings:
        if heading.text != METRICS_SECTION:
            continue
        for line in body.section(heading):
            found = None if line.in_code else pattern.fullmatch(line.text.rstrip())
            if found and found[1].strip():
                return found[1].strip()
        return None
    return None


def _dig(value: Any, *keys: str) -> Any:
    """``value[k1][k2]…``, or ``None`` as soon as one level is not an object."""
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)  # pyright: ignore[reportUnknownMemberType]
    return value
