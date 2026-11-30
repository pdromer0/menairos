"""The issues ``menairos cierre --aprobar`` creates, and how it finds them (6.3).

There are three kinds, each with its hidden mark, a whole line of the body::

    <!-- menairos:cierre hito=1 decision=T-01-D1 -->
    <!-- menairos:cierre hito=1 fallo=0662cde8382740cb -->
    <!-- menairos:cierre hito=1 leccion=613657bc7a9f3511 repo=ejemplo/ejemplo -->

The value of ``fallo`` is the digest of the check as ``hito-N.md`` writes it,
not of what Pedro saw, so rewording the failure does not make another issue.
A lesson says its project, because every project writes in the same repository.
The marks are not those of ``spec publicar`` (``menairos:tarea=``): these issues
are not tasks of the milestone.

Only the marks of trusted authors count: in a public repository anybody could
open an issue with a mark, and the real one would never be created. Free text
goes in a code fence, so it mentions nobody, closes nothing and holds no mark.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from menairos import markdown
from menairos.closing_files import fenced, summary
from menairos.closing_report import Failure
from menairos.milestone_report import MarkedDecision
from menairos.spec_validation import SPECS_DIR
from menairos.task_context import is_trusted
from menairos.task_issues import digest, normalize_body

BUG = "tipo:bug"
IDEA = "tipo:idea"

_MARK = re.compile(r"<!-- menairos:cierre hito=[^\n]* -->")


@dataclass(frozen=True)
class ClosingIssue:
    """An issue to create: what it is about, its mark, title, body and label."""

    subject: str
    mark: str
    title: str
    content: str
    label: str

    @property
    def body(self) -> str:
        """The content and, at the end, the mark."""
        return f"{self.content}\n\n{self.mark}"


def correction(decision: MarkedDecision, milestone: int, repo: str) -> ClosingIssue:
    """The issue of a decision that Pedro wants corrected."""
    file = f"{SPECS_DIR}/hito-{milestone}/decisiones/{decision.task}.yaml"
    lines = [
        f"Decisión **{decision.id}** del hito {milestone}, con el veredicto "
        "`corregir` en su cierre.",
        "",
        "## Decisión",
        "",
        *fenced(decision.decision),
        "",
        "## Motivo",
        "",
        *fenced(decision.reason),
        "",
        f"Registro: [{decision.task}.yaml](https://github.com/{repo}/blob/main/{file})",
    ]
    return ClosingIssue(
        decision.id,
        f"<!-- menairos:cierre hito={milestone} decision={decision.id} -->",
        f"Corregir {decision.id}: {summary(decision.decision)}",
        "\n".join(lines),
        IDEA,
    )


def failed_check(failure: Failure, milestone: int) -> ClosingIssue:
    """The issue of a check of «Validación funcional» that does not work."""
    lines = [
        f"Fallo de la validación funcional del hito {milestone}, visto en su cierre.",
        "",
        "## Comprobación",
        "",
        *fenced(failure.check),
        "",
        "## Qué falla",
        "",
        *fenced(failure.seen),
    ]
    return ClosingIssue(
        failure.check,
        f"<!-- menairos:cierre hito={milestone} fallo={digest(failure.check)} -->",
        f"Fallo: {summary(failure.check.lstrip('✅👁 '))}",
        "\n".join(lines),
        BUG,
    )


def lesson(text: str, milestone: int, repo: str) -> ClosingIssue:
    """The issue, in the repository of Menairos, of a lesson about the method."""
    lines = [
        f"Lección sobre el método, del cierre del hito {milestone} de `{repo}`.",
        "",
        *fenced(text),
    ]
    return ClosingIssue(
        text,
        f"<!-- menairos:cierre hito={milestone} leccion={digest(text)} repo={repo} -->",
        f"Lección: {summary(text)}",
        "\n".join(lines),
        IDEA,
    )


def find_marks(body: str | None) -> frozenset[str]:
    """The marks of a body: whole lines outside code, whatever its line endings."""
    return frozenset(
        line.text.rstrip()
        for line in markdown.parse(normalize_body(body)).lines
        if not line.in_code and _MARK.fullmatch(line.text.rstrip())
    )


def marked_issues(
    issues: Iterable[Mapping[str, Any]], owner: str
) -> dict[str, list[int]]:
    """The numbers of the issues with each mark, open or closed.

    Pull requests and issues of somebody who is not trusted do not count.
    """
    found: dict[str, list[int]] = {}
    for issue in issues:
        if issue.get("pull_request") or not is_trusted(issue.get("user"), owner):
            continue
        for mark in find_marks(issue.get("body")):
            found.setdefault(mark, []).append(issue["number"])
    return found
