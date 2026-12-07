"""The Actions policy that lets ``revisar`` run (T-08-D18 and D19).

Since 2026-12-02 GitHub blocks ``pull_request_target`` in public repositories
that have no Actions event policy allowing it (the changelog of that day and
«Governing execution of GitHub Actions workflows»). The thin workflow
``revisar`` runs on that event, so a public project in the automatic mode needs
a policy of the repository, created by Pedro on the web (Settings, Actions,
Policies), that:

- is ``active``;
- targets ``.github/workflows/revisar.yml`` and nothing else
  (``conditions.workflow_path``), and
- allows ``pull_request_target`` (a ``restrict_action_events`` rule).

The step only reads (``GET repos/R/actions/policies?has_parents=true`` and each
policy, since the list has no conditions nor rules): it never creates one, and
a missing one is ``manual`` with the steps on the web. A policy that allows the
event to more than ``revisar.yml`` (``~ALL``, a glob or another file), or
another workflow of the repository that runs on ``pull_request_target``, is
``manual`` too: either would open the event to code that is not the review. A
private repository is not affected, and nothing is read.
"""

import fnmatch
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from menairos.environment.core import Step, maker
from menairos.github import GitHub, GitHubError
from menairos.schemas import apply_defaults

LAYER = "actions"
NAME = "politica-revisar"
EVENT = "pull_request_target"
WORKFLOW = ".github/workflows/revisar.yml"
ALL = "~ALL"
WORKFLOWS_DIR = ".github/workflows"
_PAGE = 100


def web_steps(repo: str) -> list[str]:
    """What Pedro does on the web, in order (T-08-D18)."""
    return [
        f"https://github.com/{repo}/settings: Actions → Policies, una política nueva",
        "nombre: revisar-pull-request-target; Enforcement: Active",
        f"destino: solo el workflow {WORKFLOW}",
        f"Restrict events: solo {EVENT}; sin Restrict actors",
        "guárdala y repite menairos entorno actions --comprobar",
    ]


def policy_step(
    root: Path, config: Mapping[str, Any], client: GitHub | None = None
) -> Step:
    """The step of the policy; see the module."""
    make = maker(LAYER, NAME)
    settings = apply_defaults("menairos", config)
    repo: str = settings["proyecto"]["repo"]
    if settings["proyecto"]["visibilidad"] != "publico":
        return make("ok", f"no aplica: el repo es privado y GitHub no bloquea {EVENT}")
    others = _other_workflows(root)
    if others:
        return make(
            "manual",
            f"{', '.join(others)} también se lanza con {EVENT}: solo puede hacerlo "
            f"{WORKFLOW}, que no ejecuta nada de la rama del PR",
        )
    try:
        policies = _policies(client or GitHub(read_only=True), repo)
    except GitHubError as error:
        return make("error", f"no se pudieron leer las políticas de Actions: {error}")
    wide = [p for p in policies if _allows_event(p) and _wider(p)]
    if wide:
        names = ", ".join(f"«{p.get('name')}»" for p in wide)
        return make(
            "manual",
            f"la política {names} permite {EVENT} a más que {WORKFLOW}: déjala solo "
            "con ese fichero",
        )
    if any(_allows_event(p) and _covers(p) for p in policies):
        return make("ok", f"una política activa permite {EVENT} solo a {WORKFLOW}")
    return make(
        "manual",
        f"falta la política de Actions que permite {EVENT} a {WORKFLOW}: sin ella, "
        "GitHub no lanza revisar en un repo público (T-08-D18)",
        lists={"pasos": web_steps(repo)},
    )


def _policies(client: GitHub, repo: str) -> list[dict[str, Any]]:
    """Every policy that applies to ``repo``, each with its conditions and rules."""
    listed: list[dict[str, Any]] = []
    page = 1
    while True:
        answer = client.get(
            f"repos/{repo}/actions/policies",
            {"has_parents": "true", "per_page": _PAGE, "page": page},
        )
        found = answer.get("policies") if isinstance(answer, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if not isinstance(found, list) or not found:
            break
        listed.extend(p for p in found if isinstance(p, dict))  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
        total = answer.get("total_count")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if not isinstance(total, int) or len(listed) >= total:
            break
        page += 1
    full: list[dict[str, Any]] = []
    for item in listed:
        link = _dig(item, "_links", "self", "href")
        ident = item.get("id")
        if not isinstance(ident, int) or isinstance(ident, bool):
            continue
        path = (
            link.removeprefix("https://api.github.com/")
            if isinstance(link, str) and link.startswith("https://api.github.com/")
            else f"repos/{repo}/actions/policies/{ident}"
        )
        detail = client.get(path)
        if isinstance(detail, dict):
            full.append(detail)  # pyright: ignore[reportUnknownArgumentType]
    return full


def _allows_event(policy: Mapping[str, Any]) -> bool:
    """Active, with a rule that allows ``pull_request_target``."""
    if policy.get("enforcement") != "active":
        return False
    rules = policy.get("rules")
    if not isinstance(rules, list):
        return False
    for rule in rules:  # pyright: ignore[reportUnknownVariableType]
        if _dig(rule, "type") != "restrict_action_events":
            continue
        events = _dig(rule, "parameters", "allowed_events")
        if isinstance(events, list) and EVENT in events:
            return True
    return False


def _paths(policy: Mapping[str, Any], key: str) -> list[str]:
    found = _dig(policy, "conditions", "workflow_path", key)
    return [p for p in found if isinstance(p, str)] if isinstance(found, list) else []  # pyright: ignore[reportUnknownVariableType]


def _covers(policy: Mapping[str, Any]) -> bool:
    """Whether its target includes ``revisar.yml`` and does not exclude it."""
    included = _paths(policy, "include")
    excluded = _paths(policy, "exclude")
    hit = any(p == ALL or fnmatch.fnmatchcase(WORKFLOW, p) for p in included)
    return hit and not any(fnmatch.fnmatchcase(WORKFLOW, p) for p in excluded)


def _wider(policy: Mapping[str, Any]) -> bool:
    """Whether its target is more than exactly ``revisar.yml`` (or nothing)."""
    included = _paths(policy, "include")
    return not included or any(p != WORKFLOW for p in included)


def _other_workflows(root: Path) -> list[str]:
    """Workflows of the project, other than ``revisar.yml``, that name the event."""
    folder = root / WORKFLOWS_DIR
    found: list[str] = []
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        return []
    for entry in entries:
        relative = f"{WORKFLOWS_DIR}/{entry.name}"
        if relative == WORKFLOW or entry.suffix not in (".yml", ".yaml"):
            continue
        try:
            text = entry.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if EVENT in text:
            found.append(relative)
    return found


def _dig(value: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return value  # pyright: ignore[reportUnknownVariableType]
