"""The tracking issue of a milestone (hito-1.md 3.2, T-12).

Its identity is the mark of :mod:`menairos.app_comments` on the **first line of
its body**, never its title::

    <!-- menairos:comentario tipo=seguimiento hito=1 tarea=cierre
    papel=seguimiento intento=1 ejecucion=123 huella=… -->

(in one line). ``huella`` is the digest of the kind and the milestone, so the
mark stays the same while the table under it is regenerated. It counts only on
an issue by a trusted author (:func:`~menairos.task_context.is_trusted`) that
carries no task's mark. With the closing identity (``tarea cierre``) the
publisher and ``session_review.identity`` require it, so ``politica`` and the
merge job do too.
"""

from collections.abc import Iterable
from typing import Any

from menairos import app_comments as ac
from menairos.session_output import CLOSING_TASK
from menairos.task_context import is_trusted
from menairos.task_issues import find_markers, normalize_body

KIND = "seguimiento"
"""The kind and the role of the mark."""


def tracking_mark(milestone: int, run: int) -> ac.Mark:
    """The mark of the tracking issue of ``milestone``, created by ``run``."""
    return ac.Mark(KIND, milestone, CLOSING_TASK, KIND, 1, run, _digest(milestone))


def tracked_milestone(body: str | None) -> int | None:
    """The milestone whose tracking mark ``body`` starts with, or ``None``."""
    mark = ac.read_mark(body)
    if (
        mark is None
        or mark.kind != KIND
        or mark.role != KIND
        or mark.task != CLOSING_TASK
        or mark.digest != _digest(mark.milestone)
    ):
        return None
    return mark.milestone


def is_tracking(issue: Any, owner: str, milestone: int) -> bool:
    """Whether ``issue``, as GitHub gives it, tracks ``milestone``."""
    if not isinstance(issue, dict) or issue.get("pull_request"):  # pyright: ignore[reportUnknownMemberType]
        return False
    if not is_trusted(issue, owner):
        return False
    body = issue.get("body")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    text = normalize_body(body if isinstance(body, str) else None)
    return tracked_milestone(text) == milestone and not find_markers(text)


def find(issues: Iterable[Any], owner: str, milestone: int) -> list[dict[str, Any]]:
    """The tracking issues of ``milestone``, the one that counts first."""
    return sorted(
        (i for i in issues if is_tracking(i, owner, milestone)),
        key=lambda i: i["number"],
    )


def _digest(milestone: int) -> str:
    return ac.output_digest(f"{KIND} hito={milestone}".encode())
