"""The deliberate checks that GitHub catches (hito-0.md 3.6): read, not provoked.

That the CI demands its check and that the ruleset rejects a push to ``main`` are
not provoked: a direct push is a write on ``main``, and if the ruleset were wrong
it would go through. Their settings are read through the API instead, with the
read-only client, and compared with what each check needs. It proves that the
setting is on, not what GitHub does with it: the step says so.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from menairos import github
from menairos.environment import local
from menairos.environment.core import GREEN, Step, System, maker
from menairos.environment.github_ruleset import (
    RULESET,
    required_checks,
    ruleset_body,
    ruleset_differences,
)
from menairos.environment.github_settings import Target, plan_limit
from menairos.github import GitHub, GitHubError
from menairos.stacks import Check

LAYER = "comprobaciones"
RERUN = "menairos entorno github"
DEFAULT_BRANCH = frozenset({"~DEFAULT_BRANCH", "~ALL"})
DIRECT_PUSH_RULES = ("pull_request", "non_fast_forward", "deletion")
"""The rules that, together, reject a push to ``main``: a PR, no force, no delete."""

Ruleset = Mapping[str, Any]
Verify = Callable[[Ruleset, bool], str | None]
"""What a remote check reads in the ruleset; the flag is the automatic mode."""


@dataclass(frozen=True)
class Problem:
    """Why the ruleset could not be read; it is the same for every remote check."""

    state: str
    detail: str
    order: str | None = None
    verifiable: bool = True


@dataclass(frozen=True)
class Reading:
    """The ruleset of ``main`` as GitHub shows it, and how it differs from ours."""

    ruleset: Ruleset
    default_branch: str
    differences: int


def reader() -> GitHub:
    """The client of these checks: anything but a ``GET`` is refused before ``gh``."""
    return GitHub(read_only=True)


def remote_steps(
    repo: str,
    pending: Sequence[Check],
    system: System,
    client: GitHub,
    automatic: bool = False,
) -> list[Step]:
    """One step per remote check, all from the same reading of the ruleset.

    ``automatic``: the ruleset is the one of the automatic mode (T-10).
    """
    if not pending:
        return []
    found = _read(repo, system, client, automatic)
    steps: list[Step] = []
    for check in pending:
        make = maker(LAYER, check.name)
        if isinstance(found, Problem):
            steps.append(
                make(
                    found.state, found.detail, found.order, verifiable=found.verifiable
                )
            )
            continue
        verify = VERIFY.get(check.name)
        if verify is None:
            steps.append(
                make("error", f"no sé verificar «{check.name}» leyendo GitHub")
            )
            continue
        problem = _applies(found.ruleset, found.default_branch) or verify(
            found.ruleset, automatic
        )
        if problem is not None:
            steps.append(make("error", problem, RERUN))
            continue
        step = make(
            "ok",
            f"leído, no provocado: {_done(check.name, automatic)} (si se provocara, "
            "GitHub diría "
            f"«{check.message}»)",
        )
        if found.differences:
            step.warnings.append(
                f"el ruleset difiere del de Menairos en {found.differences} puntos: "
                "«menairos entorno github --comprobar» los detalla"
            )
        steps.append(step)
    return steps


def _read(
    repo: str, system: System, client: GitHub, automatic: bool
) -> Reading | Problem:
    """The ruleset «Proteger main» of ``repo``, or why it cannot be had."""
    if system.which(github.PROGRAM) is None:
        return Problem("manual", "falta la CLI de GitHub (lo dice la capa local)")
    session = local.session_step(system)
    if session.state not in GREEN:
        return Problem(session.state, session.detail, session.order)
    base = f"repos/{repo}"
    private = False
    try:
        data = client.get(base)
        private = data.get("private") is True
        listed = client.get_all(f"{base}/rulesets", {"includes_parents": False})
        ours = [r for r in listed if r.get("name") == RULESET]
        if not ours:
            return Problem(
                "error",
                f"no existe el ruleset «{RULESET}»: un push a main no se rechazaría",
                RERUN,
            )
        if len(ours) > 1:
            return Problem(
                "error", f"hay {len(ours)} rulesets «{RULESET}»: deja uno", RERUN
            )
        current = client.get(f"{base}/rulesets/{ours[0]['id']}")
        wanted = ruleset_body(_user_id(client), automatic)
    except GitHubError as error:
        return _problem(error, Target(client, repo, 0, private, True))
    hidden = [k for k in ("rules", "conditions", "bypass_actors") if k not in current]
    if hidden:
        return Problem(
            "manual",
            f"GitHub no muestra {', '.join(hidden)} del ruleset: la sesión necesita "
            "poder administrar el repo",
        )
    differences, _ = ruleset_differences(current, wanted)
    return Reading(current, str(data.get("default_branch") or "main"), len(differences))


def _user_id(client: GitHub) -> int:
    """The session's user, whose bypass the ruleset of Menairos allows."""
    found = client.get("user").get("id")
    return found if isinstance(found, int) else 0


def _problem(error: GitHubError, target: Target) -> Problem:
    if error.status == 404 and error.path == f"repos/{target.repo}":
        return Problem(
            "manual",
            f"el repo «{target.repo}» no existe en GitHub, o la sesión no lo ve",
            RERUN,
        )
    if plan_limit(target, error, (403,), "/rulesets") is not None:
        return Problem(
            "manual",
            "GitHub no ofrece rulesets en este repo privado: no hay nada que verificar",
            verifiable=False,
        )
    return Problem("manual", f"no se pudo leer GitHub: {error}")


def _applies(ruleset: Ruleset, default_branch: str) -> str | None:
    """Why the ruleset does not protect the default branch, or ``None``."""
    if ruleset.get("enforcement") != "active":
        return (
            f"el ruleset «{RULESET}» está en «{ruleset.get('enforcement')}», no activo"
        )
    if ruleset.get("target") != "branch":
        return f"el ruleset «{RULESET}» no es de ramas"
    ref = (ruleset.get("conditions") or {}).get("ref_name") or {}
    wanted = DEFAULT_BRANCH | {f"refs/heads/{default_branch}"}
    if not wanted & set(ref.get("include") or []):
        return (
            f"el ruleset «{RULESET}» no se aplica a la rama por defecto "
            f"({default_branch})"
        )
    if ref.get("exclude"):
        return f"el ruleset «{RULESET}» excluye ramas: {ref['exclude']}"
    return None


def _rules(ruleset: Ruleset, kind: str) -> list[Mapping[str, Any]]:
    return [r for r in ruleset.get("rules") or [] if r.get("type") == kind]


def requires_check(ruleset: Ruleset, automatic: bool = False) -> str | None:
    """Why the required checks are not the ones of the mode, or ``None``.

    Manual: ``ci``, from any origin. Automatic (T-10): ``ci``, ``revision``,
    ``politica`` and ``CodeQL``, each one once and from its App.
    """
    rules = _rules(ruleset, "required_status_checks")
    if len(rules) != 1:
        return f"hay {len(rules)} reglas required_status_checks y tiene que haber una"
    checks = (rules[0].get("parameters") or {}).get("required_status_checks") or []
    for want in required_checks(automatic):
        name, origin = want["context"], want.get("integration_id")
        ours = [c for c in checks if c.get("context") == name]
        if len(ours) != 1:
            return f"el check «{name}»: {'falta' if not ours else 'está repetido'}"
        found = ours[0].get("integration_id")
        if origin is None and found is not None:
            return f"el check «{name}» solo vale si lo da la app {found}"
        if found != origin:
            return f"el check «{name}» tiene que darlo la app {origin}"
    return None


def rejects_direct_push(ruleset: Ruleset, automatic: bool = False) -> str | None:
    """Why a push straight to ``main`` would not be rejected, or ``None``."""
    del automatic  # the same rules in both modes
    for kind in DIRECT_PUSH_RULES:
        count = len(_rules(ruleset, kind))
        if count != 1:
            return f"la regla {kind}: {'falta' if not count else 'está repetida'}"
    direct = [
        actor
        for actor in ruleset.get("bypass_actors") or []
        if actor.get("bypass_mode") != "pull_request"
    ]
    if direct:
        return f"hay excepciones que se saltan el ruleset sin PR: {direct}"
    return None


VERIFY: Mapping[str, Verify] = {
    "check-obligatorio": requires_check,
    "push-a-main": rejects_direct_push,
}
"""The remote checks of the manifests and what each one reads in the ruleset."""
DONE = {
    "check-obligatorio": "el ruleset exige el check «ci» en la rama por defecto",
    "push-a-main": (
        "el ruleset rechaza un push directo a la rama por defecto (exige PR, no "
        "admite fuerza ni borrado, y las excepciones solo se lo saltan vía PR)"
    ),
}
DONE_AUTOMATIC = (
    "el ruleset exige en la rama por defecto «ci» de GitHub Actions, «revision» y "
    "«politica» de la App y «CodeQL» de GitHub Advanced Security"
)


def _done(name: str, automatic: bool) -> str:
    if automatic and name == "check-obligatorio":
        return DONE_AUTOMATIC
    return DONE[name]
