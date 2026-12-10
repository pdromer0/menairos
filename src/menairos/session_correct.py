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

**In the closing pull request** (T-18, R-34 and A2) a ``corregir`` follows
Pedro's «Request changes», not the App's review: :func:`pedro_changes` reads his
review by its id. Anybody who can write may launch the ``workflow_dispatch``
that asks for it, so everything is checked again by the API: the pull request
is the App's closing one of this repository (``closing_branch`` and the tracking
issue, :func:`menairos.session_review.identity`), the review is by the owner's
account (login, ``User`` and id), it requests changes and it is of the current
head. Its body is Pedro's: his marks and his instructions. The session goes
with ``modelos.informe`` (P12): no retries, so no step of model.
"""

import re
from pathlib import Path
from typing import Any

from menairos import app_comments as ac
from menairos import pr_diff
from menairos.escalation import is_owner
from menairos.github import GitHub
from menairos.milestone_closing import closing_branch
from menairos.milestone_status import config_of
from menairos.pr_merge import KEPT_PREFIX
from menairos.session_output import CLOSING_TASK
from menairos.session_review import Refused, identity
from menairos.spec_validation import UsageError
from menairos.sweep_closing import base_model
from menairos.task_context import is_app

CHANGES_REQUESTED = "CHANGES_REQUESTED"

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


def pedro_changes(
    client: GitHub, repo: str, root: Path, number: int, review: int
) -> dict[str, Any]:
    """Pedro's «Request changes» ``review`` of the closing pull request ``number``.

    :class:`NoReview` (exit code 1) with the reason when it is not one a
    ``corregir`` may follow; nothing is launched then.
    """
    pull = client.get(f"repos/{repo}/pulls/{number}")
    if not isinstance(pull, dict):
        raise NoReview(f"#{number} no es un PR")
    found: dict[str, Any] = pull  # pyright: ignore[reportUnknownVariableType]
    head = _dig(found, "head", "sha")
    branch = _dig(found, "head", "ref")
    source = _dig(found, "head", "repo", "full_name")
    if found.get("state") != "open":
        raise NoReview(f"#{number} no está abierto")
    if not is_app(found):
        raise NoReview(f"#{number} no es un PR de la App")
    if not isinstance(source, str) or source.lower() != repo.lower():
        raise NoReview(f"la rama de #{number} no es de este repositorio")
    if not isinstance(head, str) or not pr_diff.SHA.fullmatch(head):
        raise NoReview(f"#{number} no tiene una cabeza legible")
    if not isinstance(branch, str):
        raise NoReview(f"#{number} no tiene rama")
    try:
        issue, task, milestone = identity(client, repo, root, found, branch)
    except Refused as error:
        raise NoReview(f"#{number} no es el PR de cierre ({error})") from None
    if task != CLOSING_TASK or branch != closing_branch(milestone):
        raise NoReview(f"#{number} no es el PR de cierre")
    owner = _dig(client.get(f"repos/{repo}"), "owner")
    listed = [
        r
        for r in client.get_all(f"repos/{repo}/pulls/{number}/reviews")
        if isinstance(r, dict) and r.get("id") == review  # pyright: ignore[reportUnknownMemberType]
    ]
    if len(listed) != 1:
        raise NoReview(f"#{number} no tiene la revisión {review}")
    [chosen] = listed
    if not isinstance(owner, dict) or not is_owner(chosen.get("user"), owner):  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
        raise NoReview(f"la revisión {review} no es de la cuenta del dueño")
    if chosen.get("state") != CHANGES_REQUESTED:  # pyright: ignore[reportUnknownMemberType]
        raise NoReview(f"la revisión {review} no pide cambios")
    if chosen.get("commit_id") != head:  # pyright: ignore[reportUnknownMemberType]
        raise NoReview(
            f"la revisión {review} no es de la cabeza actual de #{number} ({head[:7]})"
        )
    body = chosen.get("body")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    model = base_model(config_of(root))
    return {
        "pr": number,
        "cabeza": head,
        "rama": branch,
        "issue": issue,
        "tarea": CLOSING_TASK,
        "hito": milestone,
        "revision": review,
        "cuerpo": (body if isinstance(body, str) else "").replace("\r\n", "\n"),
        "modelo": model["modelo"],
        "esfuerzo": model["esfuerzo"],
    }


def _dig(value: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return value  # pyright: ignore[reportUnknownVariableType]
