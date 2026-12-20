"""The keys of ``menairos.toml`` that have no effect yet (T-15).

Some keys of the schema are not read: the code does one fixed thing. A value
that says otherwise would mislead whoever wrote it, so ``menairos spec
validar`` (A07) and ``menairos contexto`` warn. Nothing else changes: neither
the schema nor the behaviour. It imports nothing of Menairos, so the policies
take their constants from here.
"""

from collections.abc import Mapping
from typing import Any

ATTEMPTS = 2
"""Attempts of one window (or round) at most: ``escalado.fallos_seguidos`` is
not read (:data:`menairos.attempts.ATTEMPTS`)."""
ROUNDS = 2
"""Rounds of correction at most: ``escalado.rondas_pr`` is not read
(:data:`menairos.pr_rounds.ROUNDS`)."""
INERT_MODULES = frozenset({"orquestador", "auto_merge"})

PLAN_ROUNDS = 2
"""Reviews of a plan at most: ``escalado.rondas_plan`` is not read. The
``implementar`` skill stops at the second rejection and ``salida.json`` takes
``ronda`` 1 or 2."""


def inert_keys(
    config: Mapping[str, Any], explicit_modules: Mapping[str, Any] | None = None
) -> list[tuple[str, str]]:
    """``(key, message)`` of each key of ``config`` that says what the code
    does not do. ``config`` is valid and has its defaults applied; a key written
    with the value the code already follows is not listed.
    """
    guardrails, escalation = config["guardarrailes"], config["escalado"]
    found: list[tuple[str, str]] = []
    if guardrails["modo_observacion"] is False:
        found.append(
            (
                "guardarrailes.modo_observacion",
                "guardarrailes.modo_observacion = false no tiene efecto: los "
                "guardarraíles suaves todavía solo registran",
            )
        )
    if guardrails["ventana_horaria"]:
        found.append(
            (
                "guardarrailes.ventana_horaria",
                "guardarrailes.ventana_horaria no tiene efecto: nada la lee todavía",
            )
        )
    for key, fixed, what in (
        ("fallos_seguidos", ATTEMPTS, "se escala con {} fallos seguidos"),
        ("rondas_pr", ROUNDS, "se escala tras {} rondas de corrección"),
        ("rondas_plan", PLAN_ROUNDS, "el plan se revisa como mucho {} veces"),
    ):
        value = escalation[key]
        if value != fixed:
            message = f"escalado.{key} = {value} no tiene efecto: {what.format(fixed)}"
            found.append((f"escalado.{key}", message))
    for name in sorted(INERT_MODULES):
        if name in (explicit_modules or {}):
            key = f"modulos.{name}"
            found.append(
                (
                    key,
                    f"{key} no tiene efecto: lo determina el modo",
                )
            )
    return found
