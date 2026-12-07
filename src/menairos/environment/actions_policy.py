"""The Actions policy that lets ``revisar`` and ``politica`` run (T-08, T-09).

Since 2026-12-02 GitHub blocks ``pull_request_target`` in public repositories
that have no Actions event policy allowing it (the changelog of that day and
«Governing execution of GitHub Actions workflows»). The thin workflows
``revisar`` and ``politica`` run on that event, so a public project in the
automatic mode needs a policy of the repository, created by Pedro on the web
(Settings, Actions, Policies), that:

- is ``active``;
- targets the thin workflows that need the event (:data:`WORKFLOWS`) and
  nothing else (``conditions.workflow_path``; its ``include`` is a list), and
- allows ``pull_request_target`` (a ``restrict_action_events`` rule, which
  filters by event, not by activity type).

One policy for both files, or one for each, is green; each thin workflow that
is checked has to be covered.

The step only reads (``GET repos/R/actions/policies?has_parents=true`` and each
policy, since the list has no conditions nor rules): it never creates one, and
a missing one is ``manual`` with the steps on the web, and so is a 404 (the
repository is not created yet, or the token cannot see its policies). Also
``manual``, since none of these can be green:

- a policy that allows the event to more than :data:`WORKFLOWS` (``~ALL``, a
  glob or another file), or another workflow of the repository that runs on
  ``pull_request_target``: either would open the event to code that is not the
  review or ``politica``;
- another active policy that covers one of them and restricts its events
  without ``pull_request_target``, or that restricts its actors (T-08-D18: no
  actor rule, since a wrong actor type would block the App's runs in
  silence). How GitHub combines several policies is not documented: the safe
  reading is that the strictest one wins;
- a policy of a higher level (an organisation) that cannot be read.

A private repository is not affected, and nothing is read.
"""

import fnmatch
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from menairos.environment.core import Step, maker
from menairos.github import ForbiddenRequest, GitHub, GitHubError
from menairos.schemas import apply_defaults

LAYER = "actions"
NAME = "politica-pull-request-target"
EVENT = "pull_request_target"
WORKFLOWS = (".github/workflows/revisar.yml", ".github/workflows/politica.yml")
"""The thin workflows that run on the event: the policy allows it to them only."""
_LISTED = " y ".join(WORKFLOWS)
ALL = "~ALL"
EVENTS = "restrict_action_events"
ACTORS = "restrict_actions_actors"
WORKFLOWS_DIR = ".github/workflows"
_PAGE = 100


def web_steps(repo: str) -> list[str]:
    """What Pedro does on the web, in order (T-08-D18, T-09)."""
    return [
        f"https://github.com/{repo}/settings: Actions → Policies; si ya hay una "
        f"que permite {EVENT} a {WORKFLOWS[0]}, edítala; si no, crea una",
        "nombre: pull-request-target; Enforcement: Active",
        f"destino: solo los workflows {_LISTED}, uno por línea, sin globs",
        f"Restrict events: solo {EVENT}; sin Restrict actors",
        "guárdala y repite menairos entorno actions --comprobar",
    ]


def policy_step(
    root: Path,
    config: Mapping[str, Any],
    client: GitHub | None = None,
    needed: list[str] | None = None,
) -> Step:
    """The step of the policy; see the module.

    ``needed`` are the thin workflows that are checked and run on the event
    (by default ``revisar.yml``): each one has to be covered.
    """
    wanted = list(needed) if needed is not None else [WORKFLOWS[0]]
    make = maker(LAYER, NAME)
    settings = apply_defaults("menairos", config)
    repo: str = settings["proyecto"]["repo"]
    if settings["proyecto"]["visibilidad"] != "publico":
        return make("ok", f"no aplica: el repo es privado y GitHub no bloquea {EVENT}")
    others = _other_workflows(root)
    if others:
        return make(
            "manual",
            f"{', '.join(others)} también se lanza con {EVENT}: solo pueden hacerlo "
            f"{_LISTED}, que no ejecutan nada de la rama del PR",
        )
    try:
        read = _policies(client or GitHub(read_only=True), repo)
    except _NoList:
        return _missing(
            make,
            repo,
            f"GitHub da 404: el repo {repo} no existe todavía, o el token no ve sus "
            "políticas",
            wanted,
        )
    except GitHubError as error:
        return make("error", f"no se pudieron leer las políticas de Actions: {error}")
    if read.unreadable:
        return make(
            "manual",
            f"no se pudieron leer las políticas {', '.join(read.unreadable)} de un "
            f"nivel superior: no se puede comprobar si dejan lanzar {EVENT} a "
            f"{' y '.join(wanted)}",
        )
    policies = [p for p in read.policies if p.get("enforcement") == "active"]
    wide = [p for p in policies if _allows_event(p) and _wider(p)]
    if wide:
        return make(
            "manual",
            f"la política {_names(wide)} permite {EVENT} a más que {_LISTED}: "
            "déjala solo con esos ficheros (la de un nivel superior, en su "
            "organización)",
        )
    missing: list[str] = []
    for workflow in wanted:
        covering = [p for p in policies if _covers(p, workflow)]
        actors = [p for p in covering if _has_rule(p, ACTORS)]
        if actors:
            return make(
                "manual",
                f"la política {_names(actors)} restringe los actores de {workflow}: "
                "quita Restrict actors (T-08-D18), o bloquearía en silencio los "
                "workflows de los PR de la App",
            )
        blocking = [
            p for p in covering if _has_rule(p, EVENTS) and not _allows_event(p)
        ]
        if blocking:
            return make(
                "manual",
                f"la política {_names(blocking)} restringe los eventos de {workflow} "
                f"sin {EVENT}: GitHub no lo lanzaría",
            )
        if not any(_allows_event(p) for p in covering):
            missing.append(workflow)
    if missing:
        return _missing(make, repo, "", missing)
    return make(
        "ok", f"una política activa permite {EVENT} solo a {' y '.join(wanted)}"
    )


def _missing(make: Any, repo: str, why: str, workflows: list[str]) -> Step:
    reason = f" ({why})" if why else ""
    step: Step = make(
        "manual",
        f"falta la política de Actions que permite {EVENT} a "
        f"{' y '.join(workflows)}{reason}: sin ella, GitHub no los lanza en un repo "
        "público (T-08-D18)",
        lists={"pasos": web_steps(repo)},
    )
    return step


def _names(policies: list[dict[str, Any]]) -> str:
    """Each policy by its name and, if it is not the repository's, its source."""
    return ", ".join(_name(p) for p in policies)


def _name(policy: Mapping[str, Any]) -> str:
    if policy.get("source_type") == "Repository":
        return f"«{policy.get('name')}»"
    return f"«{policy.get('name')}» ({policy.get('source')})"


class _NoList(Exception):
    """The list of policies answers 404: no repository, or not visible."""


@dataclass
class _Read:
    """The policies read in full, and the higher ones that could not be read."""

    policies: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    unreadable: list[str] = field(default_factory=list[str])


def _policies(client: GitHub, repo: str) -> _Read:
    """Every policy that applies to ``repo``, each with its conditions and rules.

    The list has neither. A policy of the repository is read at
    ``repos/R/actions/policies/ID``; one of a higher level, at its own link, and
    if it cannot be read it is listed as unreadable, not an error of the step.
    """
    listed: list[dict[str, Any]] = []
    page = 1
    while True:
        try:
            answer = client.get(
                f"repos/{repo}/actions/policies",
                {"has_parents": "true", "per_page": _PAGE, "page": page},
            )
        except GitHubError as error:
            if error.status == 404 and page == 1:
                raise _NoList from None
            raise
        found = answer.get("policies") if isinstance(answer, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if not isinstance(found, list) or not found:
            break
        listed.extend(p for p in found if isinstance(p, dict))  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
        total = answer.get("total_count")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if not isinstance(total, int) or len(listed) >= total:
            break
        page += 1
    read = _Read()
    for item in listed:
        ident = item.get("id")
        if not isinstance(ident, int) or isinstance(ident, bool):
            continue
        if item.get("enforcement") != "active":
            continue  # a disabled one does not apply: nothing to read
        if item.get("source_type") == "Repository":
            detail = client.get(f"repos/{repo}/actions/policies/{ident}")
            if not isinstance(detail, dict):
                raise GitHubError(
                    f"la política {ident} no es un objeto",
                    status=None,
                    method="GET",
                    path=f"repos/{repo}/actions/policies/{ident}",
                )
            read.policies.append(detail)  # pyright: ignore[reportUnknownArgumentType]
            continue
        link = _dig(item, "_links", "self", "href")
        prefix = "https://api.github.com/"
        try:
            if not isinstance(link, str) or not link.startswith(prefix):
                raise ForbiddenRequest("sin enlace a la API")
            detail = client.get(link.removeprefix(prefix))
        except ForbiddenRequest:
            detail = None
        except GitHubError as error:
            if error.status not in (403, 404):
                raise
            detail = None
        if isinstance(detail, dict):
            read.policies.append(detail)  # pyright: ignore[reportUnknownArgumentType]
        else:
            read.unreadable.append(_name(item))
    return read


def _has_rule(policy: Mapping[str, Any], kind: str) -> bool:
    rules = policy.get("rules")
    return isinstance(rules, list) and any(_dig(r, "type") == kind for r in rules)  # pyright: ignore[reportUnknownVariableType]


def _allows_event(policy: Mapping[str, Any]) -> bool:
    """Active, with a rule that allows ``pull_request_target``."""
    if policy.get("enforcement") != "active":
        return False
    rules = policy.get("rules")
    if not isinstance(rules, list):
        return False
    for rule in rules:  # pyright: ignore[reportUnknownVariableType]
        if _dig(rule, "type") != EVENTS:
            continue
        events = _dig(rule, "parameters", "allowed_events")
        if isinstance(events, list) and EVENT in events:
            return True
    return False


def _paths(policy: Mapping[str, Any], key: str) -> list[str]:
    found = _dig(policy, "conditions", "workflow_path", key)
    return [p for p in found if isinstance(p, str)] if isinstance(found, list) else []  # pyright: ignore[reportUnknownVariableType]


def _covers(policy: Mapping[str, Any], workflow: str) -> bool:
    """Whether its target includes ``workflow`` and does not exclude it.

    No ``include`` (or no conditions) is every workflow, as :func:`_wider` reads it.
    """
    included = _paths(policy, "include")
    excluded = _paths(policy, "exclude")
    hit = not included or any(
        p == ALL or fnmatch.fnmatchcase(workflow, p) for p in included
    )
    return hit and not any(fnmatch.fnmatchcase(workflow, p) for p in excluded)


def _wider(policy: Mapping[str, Any]) -> bool:
    """Whether its target is more than :data:`WORKFLOWS` (or nothing)."""
    included = _paths(policy, "include")
    return not included or any(p not in WORKFLOWS for p in included)


def _other_workflows(root: Path) -> list[str]:
    """Workflows of the project, other than :data:`WORKFLOWS`, triggered by the event.

    The triggers are the keys of ``on:`` (YAML 1.1 reads it as ``True``): a
    string, a list or a mapping. A comment or an ``if:`` that names the event
    does not count; a file that cannot be read as YAML and names it does.
    """
    folder = root / WORKFLOWS_DIR
    found: list[str] = []
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        return []
    for entry in entries:
        relative = f"{WORKFLOWS_DIR}/{entry.name}"
        if relative in WORKFLOWS or entry.suffix not in (".yml", ".yaml"):
            continue
        try:
            text = entry.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if EVENT in text and _triggered(text):
            found.append(relative)
    return found


def _triggered(text: str) -> bool:
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError:
        return True
    if not isinstance(document, dict):
        return False
    triggers = document.get(True, document.get("on"))  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if isinstance(triggers, str):
        return triggers == EVENT
    if isinstance(triggers, (list, dict)):
        return EVENT in triggers
    return False


def _dig(value: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return value  # pyright: ignore[reportUnknownVariableType]
