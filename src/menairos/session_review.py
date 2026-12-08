"""``menairos sesion revisar``: whether a pull request gets a review session (T-08).

The gate of the ``revisar`` workflow, with no model and a read-only token. It
runs in the project's default branch (``main``, trusted), with the commits of
the pull request only as git objects: nothing of the branch is checked out or
run (note 1 of T-08). Given the pull request and the head of its event:

1. **The pull request** is open, the App's (:func:`is_app`, with its id), from
   this repository, against the default branch, and its head is still ``sha``.
   A closed one, or a head that moved on (a newer event brings its own review),
   is no session (exit code 0). A head that GitHub still gives but the checkout
   did not bring is an error (exit code 2): a review is not skipped in silence.
2. **Its identity**: the only ``## Closes #N`` of its body, which the publisher
   writes, points to the issue, which is then checked. The closing branch
   (``closing_branch``) is the closing identity: the tracking issue of its
   milestone (:mod:`menairos.tracking`), with no task's mark. Any other branch
   is the branch (``rama``) of the task whose trusted mark the issue carries, in
   the tasks file of ``main``. What does not hold is exit code 1: the workflow's
   filter should not have let it in.
3. **Its review** (hito-1.md 2.3, R-08): no session if the head already has the
   App's ``revision`` (the merge job came first), or if the last review is an
   ancestor with the same own diff against this ``main`` (the update only
   brought ``main``): the kept verdict is the only one. See
   :mod:`menairos.pr_diff`.
4. **The session**: model and effort of ``modelos.revisor_pr`` (``xhigh`` and
   ``max`` become ``high``, with a warning) and the limits of ``revisar``.

Nothing of the output is free text of the model: codes, numbers, commits and the
branch of the tasks file.
"""

import re
import subprocess
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from menairos import markdown, pr_diff, session_settings, tracking
from menairos.github import GitHub
from menairos.milestone_closing import closing_branch
from menairos.models import model_choice
from menairos.schemas import apply_defaults
from menairos.session_bundle import git_environment
from menairos.session_output import CLOSING_TASK
from menairos.spec_validation import CONFIG_FILE, SPECS_DIR, UsageError, load_required
from menairos.task_context import is_app, is_trusted
from menairos.task_issues import find_markers, normalize_body

MAX_EFFORT = "high"
"""No session goes over ``high`` (topic 9)."""
_SHA = re.compile(r"[0-9a-f]{40}")
_CLOSES = re.compile(r"## Closes #([1-9][0-9]*)")
_CLOSING = re.compile(r"chore/h([0-9]+)-cierre")

REVIEW, CLOSED, MOVED, REVIEWED, UNCHANGED = (
    "revisar",
    "pr-cerrado",
    "cabeza-cambiada",
    "ya-revisada",
    "sin-cambios-propios",
)
MESSAGES = {
    REVIEW: "se revisa",
    CLOSED: "el PR no está abierto: no se revisa",
    MOVED: "la cabeza del PR ya es otra: su evento trae su revisión",
    REVIEWED: "la cabeza ya tiene el check revision de la App",
    UNCHANGED: (
        "la cabeza solo trajo main sobre la última revisión, sin cambios propios: "
        "vale su veredicto"
    ),
}
REFUSALS = {
    "autor": "el PR no es de la App",
    "otro-repo": "la rama del PR es de otro repositorio",
    "otra-base": "el PR no va contra la rama por defecto",
    "sin-closes": "el cuerpo del PR no tiene una sola línea «## Closes #N»",
    "issue-ajeno": "el issue del PR no es de confianza o no es un issue",
    "sin-tarea": "el issue del PR no lleva la marca de una sola tarea",
    "sin-seguimiento": "el issue del PR de cierre no es el de seguimiento de su hito",
    "rama-ajena": "la rama del PR no es la de la tarea del issue",
}


class Refused(Exception):
    """The pull request is not one ``revisar`` reviews (exit code 1)."""

    def __init__(self, reason: str) -> None:
        super().__init__(REFUSALS[reason])
        self.reason = reason


@dataclass(frozen=True)
class Gate:
    """What the gate decided; :meth:`as_json` gives it to the workflow."""

    go: bool
    reason: str
    message: str
    pull: int
    sha: str
    main: str
    issue: int | None = None
    task: str | None = None
    milestone: int | None = None
    branch: str | None = None
    previous: str | None = None
    model: str | None = None
    effort: str | None = None
    warning: str | None = None
    timeout_min: int | None = None
    timeout_session_min: int | None = None
    max_turns: int | None = None

    def as_json(self) -> dict[str, Any]:
        """The keys the workflow reads, in Spanish, in this order."""
        return {_KEYS[key]: value for key, value in asdict(self).items()}


_KEYS = {
    "go": "seguir",
    "reason": "motivo",
    "message": "mensaje",
    "pull": "pr",
    "sha": "sha",
    "main": "main",
    "issue": "issue",
    "task": "tarea",
    "milestone": "hito",
    "branch": "rama",
    "previous": "anterior",
    "model": "modelo",
    "effort": "esfuerzo",
    "warning": "aviso",
    "timeout_min": "timeout_min",
    "timeout_session_min": "timeout_sesion_min",
    "max_turns": "max_turnos",
}


def prepare(
    root: Path,
    repo: str,
    number: int,
    sha: str,
    *,
    client: GitHub | None = None,
    head_of: Callable[[Path], str] | None = None,
) -> Gate:
    """Decide whether pull request ``number`` at ``sha`` gets a review session.

    Raises :class:`Refused` (exit code 1), :class:`UsageError`,
    :class:`~menairos.github.GitHubError` or :class:`~menairos.pr_diff.DiffError`
    (exit code 2).
    """
    if number < 1:
        raise UsageError("--pr tiene que ser 1 o más")
    if not _SHA.fullmatch(sha):
        raise UsageError(f"--sha «{sha}» no es el SHA completo de un commit")
    config = apply_defaults("menairos", load_required(root, CONFIG_FILE, "menairos"))
    if config["proyecto"]["repo"].lower() != repo.lower():
        raise UsageError(
            f"--repo «{repo}» no es el proyecto de «{CONFIG_FILE}» "
            f"(«{config['proyecto']['repo']}»)"
        )
    main = (head_of or checked_out)(root)
    reader = client if client is not None else GitHub(read_only=True)
    pull = reader.get(f"repos/{repo}/pulls/{number}")
    if not isinstance(pull, dict):
        raise UsageError(f"#{number} no es un PR")

    def stop(reason: str, **extra: Any) -> Gate:
        return Gate(False, reason, MESSAGES[reason], number, sha, main, **extra)

    if pull.get("state") != "open":  # pyright: ignore[reportUnknownMemberType]
        return stop(CLOSED)
    if not is_app(pull):
        raise Refused("autor")
    if str(_dig(pull, "head", "repo", "full_name")).lower() != repo.lower():
        raise Refused("otro-repo")
    default = _dig(pull, "base", "repo", "default_branch")
    if not isinstance(default, str) or _dig(pull, "base", "ref") != default:
        raise Refused("otra-base")
    if _dig(pull, "head", "sha") != sha:
        return stop(MOVED)
    if not pr_diff.has_commit(root, sha):
        # GitHub still says it is the head: the checkout did not bring it.
        raise pr_diff.DiffError(
            f"la cabeza {sha[:7]} del PR no está en el repositorio: el checkout "
            "no la trajo"
        )

    branch = str(_dig(pull, "head", "ref"))
    issue, task, milestone = identity(reader, repo, root, pull, branch)
    found: dict[str, Any] = {
        "issue": issue,
        "task": task,
        "milestone": milestone,
        "branch": branch,
    }
    if pr_diff.app_review_checks(reader, repo, sha):
        return stop(REVIEWED, **found)
    last = pr_diff.last_review(reader, repo, number)
    if (
        last is not None
        and last.sha != sha
        and pr_diff.has_commit(root, last.sha)
        and pr_diff.same_own_diff(root, main, last.sha, sha)
    ):
        return stop(UNCHANGED, previous=last.sha, **found)

    choice = model_choice(config["modelos"]["revisor_pr"])
    effort, warning = choice["esfuerzo"], None
    if effort in ("xhigh", "max"):
        warning = (
            f"el esfuerzo {effort} de modelos.revisor_pr se rebaja a {MAX_EFFORT}: "
            f"ninguna sesión pasa de {MAX_EFFORT}"
        )
        effort = MAX_EFFORT
    limits = session_settings.limits(config, "revisar")
    return Gate(
        True,
        REVIEW,
        MESSAGES[REVIEW],
        number,
        sha,
        main,
        issue=issue,
        task=task,
        milestone=milestone,
        branch=branch,
        previous=last.sha if last is not None else None,
        model=choice["modelo"],
        effort=effort,
        warning=warning,
        timeout_min=limits["timeout_min"],
        timeout_session_min=limits["timeout_sesion_min"],
        max_turns=limits["max_turnos"],
    )


def identity(
    client: GitHub, repo: str, root: Path, pull: dict[str, Any], branch: str
) -> tuple[int, str, int]:
    """The issue, task and milestone of the pull request; see the module."""
    body = pull.get("body")
    issues = [
        int(found[1])
        for line in markdown.parse(body if isinstance(body, str) else "").lines
        if not line.in_code and (found := _CLOSES.fullmatch(line.text.rstrip()))
    ]
    if len(issues) != 1:
        raise Refused("sin-closes")
    [number] = issues
    owner = repo.split("/")[0]
    issue = client.get(f"repos/{repo}/issues/{number}")
    if (
        not isinstance(issue, dict)
        or issue.get("pull_request")  # pyright: ignore[reportUnknownMemberType]
        or not is_trusted(issue, owner)
    ):
        raise Refused("issue-ajeno")
    markers = find_markers(normalize_body(issue.get("body")))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    closing = _CLOSING.fullmatch(branch)
    if closing and branch == closing_branch(int(closing[1])):
        if markers:
            raise Refused("sin-tarea")
        if not tracking.is_tracking(issue, owner, int(closing[1])):
            raise Refused("sin-seguimiento")
        return number, CLOSING_TASK, int(closing[1])
    if len(markers) != 1:
        raise Refused("sin-tarea")
    [marker] = markers
    tasks = load_required(
        root, f"{SPECS_DIR}/hito-{marker.milestone}.tareas.yaml", "tareas"
    )["tareas"]
    own = [t for t in tasks if t["id"] == marker.task]
    if len(own) != 1 or own[0]["rama"] != branch:
        raise Refused("rama-ajena")
    return number, marker.task, marker.milestone


def checked_out(root: Path) -> str:
    """The commit checked out at ``root``: the default branch's."""
    try:
        done = subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD^{commit}"],
            cwd=root,
            env=git_environment(),
            capture_output=True,
            text=True,
            timeout=pr_diff.TIMEOUT,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise UsageError(f"git rev-parse no se pudo ejecutar: {error}") from None
    head = done.stdout.strip()
    if done.returncode != 0 or not _SHA.fullmatch(head):
        raise UsageError(f"«{root}» no es un repositorio con un commit")
    return head


def _dig(value: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return value  # pyright: ignore[reportUnknownVariableType]
