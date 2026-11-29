"""The ruleset of ``main`` and how an existing one is compared (hito-0.md 1.2)."""

from collections.abc import Mapping, Sequence
from typing import Any

RULESET = "Proteger main"
CHECK = "ci"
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
            "required_status_checks": [{"context": CHECK}],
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


def ruleset_body(user_id: int) -> dict[str, Any]:
    """The ruleset of ``main``; only ``user_id`` can bypass it, and through a PR."""
    return {
        "name": RULESET,
        "target": "branch",
        "enforcement": "active",
        "bypass_actors": [
            {"actor_id": user_id, "actor_type": "User", "bypass_mode": "pull_request"}
        ],
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": list(RULES),
    }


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
            differences, notes = _check_differences(current.get(name) or [])
            found += differences
        elif name not in current:
            found.append(f"{kind}.{name}: falta")
        elif name not in allowed:
            found.append(f"{kind}.{name}: {current[name]}, que no es de Menairos")
        elif current[name] != allowed[name]:
            found.append(f"{kind}.{name}: {current[name]} en lugar de {allowed[name]}")
    return found, notes


def _check_differences(
    checks: Sequence[Mapping[str, Any]],
) -> tuple[list[str], list[str]]:
    """``ci`` from any source (as in Menairos); other checks are only noted."""
    ours = [c for c in checks if c.get("context") == CHECK]
    others = sorted({str(c.get("context")) for c in checks} - {CHECK})
    found: list[str] = []
    if len(ours) != 1:
        found.append(f"el check «{CHECK}»: {'falta' if not ours else 'repetido'}")
    elif ours[0].get("integration_id") is not None:
        found.append(
            f"el check «{CHECK}»: solo vale el de la app {ours[0]['integration_id']}"
        )
    return found, [f"exige también el check «{name}»" for name in others]
