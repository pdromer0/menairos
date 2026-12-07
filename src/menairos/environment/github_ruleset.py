"""The ruleset of ``main`` and how an existing one is compared (hito-0.md 1.2).

**By mode** (hito-1.md 2.3, T-10). A project in the automatic mode in Actions
requires ``ci`` from GitHub Actions, ``revision`` and ``politica`` from the App
and ``CodeQL`` from GitHub Advanced Security, each one with its origin
(``integration_id``): a check with that name from anybody else does not count.
Any other project keeps the ruleset of the H0: ``ci`` from any origin.

**Strengthening** (T-10, P2). An existing ruleset of Menairos that only lacks
required checks, or the origin of one, is brought up to date by
:func:`strengthened`: the ruleset as read, with only its list of checks
changed. Nothing else is ever rewritten, and nothing is taken away.
"""

import copy
from collections.abc import Mapping, Sequence
from typing import Any

from menairos.environment.github_apps import (
    ACTIONS_APP_ID,
    APP_ID,
    CODE_SCANNING_APP_ID,
)

RULESET = "Proteger main"
CHECK = "ci"
REVIEW_CHECK = "revision"
POLICY_CHECK = "politica"
CODEQL_CHECK = "CodeQL"
MANUAL_CHECKS: tuple[dict[str, Any], ...] = ({"context": CHECK},)
"""The required checks of a manual project: ``ci``, from any origin (H0)."""
AUTOMATIC_CHECKS: tuple[dict[str, Any], ...] = (
    {"context": CHECK, "integration_id": ACTIONS_APP_ID},
    {"context": REVIEW_CHECK, "integration_id": APP_ID},
    {"context": POLICY_CHECK, "integration_id": APP_ID},
    {"context": CODEQL_CHECK, "integration_id": CODE_SCANNING_APP_ID},
)
"""The required checks of the automatic mode, each one from its App (T-10)."""
WRITABLE = ("name", "target", "enforcement", "bypass_actors", "conditions", "rules")
"""What a ``PUT`` of a ruleset carries: the rest (``id``, ``source``…) is GitHub's."""
RULES: tuple[dict[str, Any], ...] = (
    {"type": "deletion"},
    {"type": "non_fast_forward"},
    {
        "type": "pull_request",
        "parameters": {
            "required_approving_review_count": 0,
            "dismiss_stale_reviews_on_push": False,
            "require_code_owner_review": False,
            "require_last_push_approval": False,
            "required_review_thread_resolution": False,
            "allowed_merge_methods": ["squash"],
        },
    },
    {
        "type": "required_status_checks",
        "parameters": {
            "strict_required_status_checks_policy": True,
            "do_not_enforce_on_create": False,
            "required_status_checks": list(MANUAL_CHECKS),
        },
    },
)
ADDED_BY_GITHUB: Mapping[str, Mapping[str, Any]] = {
    "pull_request": {
        "required_reviewers": [],
        "require_extra_approval_for_unattributed_changes": True,
    }
}
"""What GitHub adds to a rule by itself (T-01); any other value is a difference."""


def required_checks(automatic: bool) -> list[dict[str, Any]]:
    """The required checks of the ruleset in that mode."""
    return copy.deepcopy(list(AUTOMATIC_CHECKS if automatic else MANUAL_CHECKS))


def ruleset_body(user_id: int, automatic: bool = False) -> dict[str, Any]:
    """The ruleset of ``main``; only ``user_id`` can bypass it, and through a PR.

    The App is never an exception: the merge job goes through the whole ruleset.
    """
    rules = copy.deepcopy(list(RULES))
    for rule in rules:
        if rule["type"] == "required_status_checks":
            rule["parameters"]["required_status_checks"] = required_checks(automatic)
    return {
        "name": RULESET,
        "target": "branch",
        "enforcement": "active",
        "bypass_actors": [
            {"actor_id": user_id, "actor_type": "User", "bypass_mode": "pull_request"}
        ],
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": rules,
    }


def strengthened(
    current: Mapping[str, Any], wanted: Mapping[str, Any]
) -> dict[str, Any] | None:
    """The ``PUT`` body that brings ``current`` up to ``wanted``, if only checks lack.

    Each wanted check is added if missing, or gets its origin if it has none;
    the other checks stay. If anything else differs, or a check comes from
    another App, or is repeated, or nothing would change: ``None``.
    """
    if any(key not in current for key in WRITABLE):
        return None
    body = {key: copy.deepcopy(current[key]) for key in WRITABLE}
    rules = [r for r in body["rules"] if r.get("type") == "required_status_checks"]
    if len(rules) != 1:
        return None
    parameters = rules[0].get("parameters")
    if not isinstance(parameters, dict):
        return None
    checks: list[dict[str, Any]] = list(parameters.get("required_status_checks") or [])  # pyright: ignore[reportUnknownArgumentType, reportUnknownMemberType]
    changed = False
    for want in _wanted_checks(wanted):
        same = [c for c in checks if c.get("context") == want["context"]]
        if not same:
            checks.append(dict(want))
            changed = True
        elif len(same) > 1:
            return None
        elif same[0].get("integration_id") != want.get("integration_id"):
            if same[0].get("integration_id") is not None:
                return None
            checks[checks.index(same[0])] = dict(want)
            changed = True
    parameters["required_status_checks"] = checks
    if not changed or ruleset_differences(body, wanted)[0]:
        return None
    return body


def _wanted_checks(wanted: Mapping[str, Any]) -> list[dict[str, Any]]:
    for rule in wanted["rules"]:
        if rule["type"] == "required_status_checks":
            return list(rule["parameters"]["required_status_checks"])
    return []


def ruleset_differences(
    current: Mapping[str, Any], wanted: Mapping[str, Any]
) -> tuple[list[str], list[str]]:
    """What differs from the wanted ruleset, and what it has besides (allowed).

    Only a required check can be added: another rule may change how ``main`` is
    merged, and another bypass actor weakens it. A ruleset that comes without
    its bypass actors (GitHub hides them without write access) is different.
    """
    found: list[str] = []
    for key, name in (
        ("target", "a qué se aplica"),
        ("enforcement", "el estado"),
        ("conditions", "las ramas"),
        ("bypass_actors", "las excepciones"),
    ):
        if key not in current:
            found.append(f"{name}: GitHub no lo muestra")
        elif current[key] != wanted[key]:
            found.append(f"{name}: {current[key]} en lugar de {wanted[key]}")
    rules: Sequence[Mapping[str, Any]] = current.get("rules") or []
    expected = {rule["type"]: rule for rule in wanted["rules"]}
    notes: list[str] = []
    for kind, rule in expected.items():
        same = [r for r in rules if r.get("type") == kind]
        if len(same) != 1:
            problem = "falta" if not same else "está repetida"
            found.append(f"la regla {kind}: {problem}")
            continue
        differences, extra = _rule_differences(
            kind, same[0].get("parameters") or {}, rule.get("parameters") or {}
        )
        found += differences
        notes += extra
    unknown = sorted({str(r.get("type")) for r in rules} - set(expected))
    found += [f"la regla {kind}: no es de Menairos" for kind in unknown]
    return found, notes


def _rule_differences(
    kind: str, current: Mapping[str, Any], wanted: Mapping[str, Any]
) -> tuple[list[str], list[str]]:
    found: list[str] = []
    notes: list[str] = []
    allowed = {**ADDED_BY_GITHUB.get(kind, {}), **wanted}
    for name in sorted({*current, *wanted}):
        if name == "required_status_checks":
            differences, notes = _check_differences(
                current.get(name) or [], wanted.get(name) or []
            )
            found += differences
        elif name not in current:
            found.append(f"{kind}.{name}: falta")
        elif name not in allowed:
            found.append(f"{kind}.{name}: {current[name]}, que no es de Menairos")
        elif current[name] != allowed[name]:
            found.append(f"{kind}.{name}: {current[name]} en lugar de {allowed[name]}")
    return found, notes


def _check_differences(
    checks: Sequence[Mapping[str, Any]], wanted: Sequence[Mapping[str, Any]]
) -> tuple[list[str], list[str]]:
    """Each wanted check once, with its origin; other checks are only noted.

    A wanted check without ``integration_id`` (``ci`` of a manual project, as
    in Menairos) has to come from any origin: one bound to an App is a
    difference.
    """
    names = [str(w["context"]) for w in wanted]
    found: list[str] = []
    for want in wanted:
        name = want["context"]
        ours = [c for c in checks if c.get("context") == name]
        if len(ours) != 1:
            found.append(f"el check «{name}»: {'falta' if not ours else 'repetido'}")
            continue
        origin = ours[0].get("integration_id")
        if origin == want.get("integration_id"):
            continue
        if want.get("integration_id") is None:
            found.append(f"el check «{name}»: solo vale el de la app {origin}")
        elif origin is None:
            found.append(
                f"el check «{name}»: vale de cualquier origen, y tiene que darlo la "
                f"app {want['integration_id']}"
            )
        else:
            found.append(
                f"el check «{name}»: lo da la app {origin}, y tiene que darlo la "
                f"app {want['integration_id']}"
            )
    others = sorted({str(c.get("context")) for c in checks} - set(names))
    return found, [f"exige también el check «{name}»" for name in others]
