"""``menairos sesion cambios``: what the review asked of a correction (T-10).

A ``corregir`` session for changes asked works on the review the App published
for the head it starts from: the comment of the App with the mark
``tipo=revision`` whose «Cabeza revisada» is that head. If the head's
``revision`` was kept from an earlier head (an update with no changes of its
own), the review is the one of that earlier head. Only the App's marked
comments count: the same texts that ``menairos contexto`` would pass to the
model (T-03), here from the pull request.

The report is a text of the reviewing model, cut at 100 columns: the session
reads it as data, like the diff.
"""

import re
from typing import Any

from menairos import app_comments as ac
from menairos import pr_diff
from menairos.github import GitHub
from menairos.pr_merge import KEPT_PREFIX
from menairos.spec_validation import UsageError
from menairos.task_context import is_app

_VERDICT = re.compile(
    r"### Revisión · intento [1-9][0-9]* · veredicto `(aprobado|cambios)`"
)


class NoReview(Exception):
    """The head has no review of the App to correct (exit code 1)."""


def requested_changes(
    client: GitHub, repo: str, number: int, head: str
) -> dict[str, Any]:
    """The verdict, report and marked decisions of the review of ``head``."""
    if not pr_diff.SHA.fullmatch(head):
        raise UsageError(f"--cabeza «{head}» no es el SHA completo de un commit")
    # The newest completed revision of the head is the one the merge job decided
    # on; only if it is a kept one does the review come from before. A run of
    # revisar still going (repeated on the head) does not hide it.
    reviewed = head
    checks = pr_diff.app_review_checks(client, repo, head)
    done = [c for c in checks if c.get("status") == "completed"]
    newest_check = max(done, key=lambda c: _int(c.get("id")), default=None)
    external = str((newest_check or {}).get("external_id") or "")
    if external.startswith(KEPT_PREFIX):
        reviewed = external.removeprefix(KEPT_PREFIX)
        if not pr_diff.SHA.fullmatch(reviewed):
            raise UsageError(
                f"el revision conservado de {head[:7]} no dice de qué cabeza"
            )
    newest: tuple[tuple[int, int], str] | None = None
    for comment in client.get_all(f"repos/{repo}/issues/{number}/comments"):
        if not isinstance(comment, dict) or not is_app(comment):
            continue
        body = comment.get("body")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if not isinstance(body, str):
            continue
        mark = ac.read_mark(body)
        if mark is None or mark.kind != "revision":
            continue
        if pr_diff.reviewed_head(body) != reviewed:
            continue
        order = (mark.run, mark.attempt)
        if newest is None or order > newest[0]:
            newest = (order, body)
    if newest is None:
        raise NoReview(f"no hay una revisión de la App de {reviewed[:7]} en #{number}")
    body = newest[1].replace("\r\n", "\n")
    lines = body.split("\n")
    found = _VERDICT.fullmatch(lines[1]) if len(lines) > 1 else None
    verdict = found[1] if found else None
    if verdict != "cambios":
        raise NoReview(f"la revisión de {reviewed[:7]} no pide cambios")
    decisions = ac.review_decisions(body)
    return {
        "pr": number,
        "cabeza": head,
        "revisada": reviewed,
        "veredicto": verdict,
        "informe": ac.texts(body).get("informe", ""),
        "decisiones": list(decisions or ()),
    }


def _int(value: Any) -> int:
    return value if type(value) is int else -1
