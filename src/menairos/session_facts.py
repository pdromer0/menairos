"""What the workflow saw of a session, whatever it left (hito-1.md 4.2, T-15).

``salida.json`` only exists if the session finished well enough to write it, so
``menairos salida completar`` also leaves ``metricas.json`` next to it, from
the execution file, **before** checking the session's file::

    {"metricas": {...} | null, "denegaciones": {"Bash": 2},
     "fin": "max_turnos" | null, "sin_arrancar": false}

``denegaciones`` counts the tools of ``result.permission_denials`` (what
``dontAsk`` refused): the name only, never the input. ``fin`` says that the
turn cap cut the session. ``sin_arrancar`` is the session that died on arrival
without spending anything, which is what an expired
``CLAUDE_CODE_OAUTH_TOKEN`` looks like (seen in T-10: 2 s, ``is_error``, cost 0
and no account skills).

The signal of ``sin_arrancar``, read in the types of the SDK we pin
(``sdk.d.ts`` of claude-agent-sdk ``0.3.337``): the last ``result`` has
``is_error`` and ``total_cost_usd`` 0, the plan's quota did not run out, and
either the API refused the credential (``authentication_failed``,
``oauth_org_not_allowed`` or ``api_error_status`` 401) or it took less than
:data:`FAST_MS` with no other error of the API. **No real sample** of an expired
token was read: the tests use synthetic files.

The publisher reads the file with :func:`read`, strictly: anything else, or no
file, is no data. The session can write the execution file, so it can only
change what is observed about itself.
"""

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from menairos import quota
from menairos.safe_read import NotReadable, read_no_follow

FACTS_FILE = "metricas.json"
SIZE_MAX = 64 * 1024
"""The file is small; a bigger one is not ours."""
MAX_TURNS = "max_turnos"
"""The value of ``fin`` when ``--max-turns`` cut the session."""
OTHER_TOOL = "otra"
"""A denial of a tool whose name cannot be shown."""
TOOLS_MAX = 20
MODELS_MAX = 10
NAME_MAX = 100
FAST_MS = 10_000
"""A session that died with no cost in less than this did not start."""
_TOOL = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
_CREDENTIAL_ERRORS = frozenset({"authentication_failed", "oauth_org_not_allowed"})
_OTHER_ERRORS = frozenset(
    {
        "account_on_hold",
        "verification_required",
        "billing_error",
        "rate_limit",
        "overloaded",
        "invalid_request",
        "model_not_found",
        "server_error",
        "max_output_tokens",
        "cloud_credential_error",
    }
)
"""Errors of ``SDKAssistantMessageError`` that say it was something else
(``unknown`` does not)."""
_COUNTS = (
    "tokens_entrada",
    "tokens_salida",
    "tokens_cache_lectura",
    "tokens_cache_creacion",
)
_KEYS = {"metricas", "denegaciones", "fin", "sin_arrancar"}


@dataclass(frozen=True)
class Facts:
    """The content of ``metricas.json``."""

    metrics: Mapping[str, Any] | None = None
    denials: Mapping[str, int] = field(default_factory=dict[str, int])
    end: str | None = None
    never_started: bool = False

    def as_json(self) -> dict[str, Any]:
        return {
            "metricas": self.metrics,
            "denegaciones": dict(self.denials),
            "fin": self.end,
            "sin_arrancar": self.never_started,
        }


def observe(
    messages: Iterable[Mapping[str, Any]], metrics: Mapping[str, Any] | None
) -> Facts:
    """The facts of the messages of an execution file; ``metrics`` is read
    apart (:mod:`menairos.session_complete`)."""
    listed = list(messages)
    result = _last_result(listed)
    if result is None:
        return Facts(metrics)
    return Facts(
        metrics,
        denials(result),
        MAX_TURNS if result.get("subtype") == "error_max_turns" else None,
        never_started(listed),
    )


def _last_result(messages: list[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    found = [m for m in messages if m.get("type") == "result"]
    return found[-1] if found else None


def denials(result: Mapping[str, Any]) -> dict[str, int]:
    """How many times each tool of ``permission_denials`` was refused."""
    listed: Any = result.get("permission_denials")
    found: dict[str, int] = {}
    if not isinstance(listed, list):
        return found
    for item in listed:  # pyright: ignore[reportUnknownVariableType]
        if not isinstance(item, dict):
            continue
        name: Any = item.get("tool_name")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if not isinstance(name, str) or not _TOOL.fullmatch(name):
            name = OTHER_TOOL
        if name not in found and len(found) >= TOOLS_MAX - 1:
            name = OTHER_TOOL
        found[name] = found.get(name, 0) + 1
    return found


def never_started(messages: Iterable[Mapping[str, Any]]) -> bool:
    """Whether the session died on arrival, most likely by its credential."""
    listed = list(messages)
    result = _last_result(listed)
    if result is None or result.get("is_error") is not True:
        return False
    cost: Any = result.get("total_cost_usd")
    if type(cost) not in (int, float) or cost != 0:
        return False
    if quota.exhausted(listed) is not None:
        return False
    errors = {
        str(m.get("error"))
        for m in listed
        if m.get("type") == "assistant" and m.get("error")
    }
    status = result.get("api_error_status")
    if errors & _CREDENTIAL_ERRORS or status == 401:
        return True
    if errors & _OTHER_ERRORS or status is not None:
        return False
    duration: Any = result.get("duration_ms")
    return type(duration) is int and 0 <= duration < FAST_MS


def read(folder: Path) -> Facts | None:
    """``metricas.json`` in ``folder``, or ``None`` if there is none that is ours."""
    try:
        raw = read_no_follow(folder / FACTS_FILE, SIZE_MAX + 1)
    except NotReadable:
        return None
    if len(raw) > SIZE_MAX:
        return None
    try:
        data: Any = json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError, ValueError, RecursionError:
        return None
    if not isinstance(data, dict) or set(data) != _KEYS:  # pyright: ignore[reportUnknownArgumentType]
        return None
    metrics: Any = data["metricas"]
    found: Any = data["denegaciones"]
    end: Any = data["fin"]
    never: Any = data["sin_arrancar"]
    if not (
        (metrics is None or _is_metrics(metrics))
        and _is_denials(found)
        and end in (None, MAX_TURNS)
        and type(never) is bool
    ):
        return None
    return Facts(metrics, found, end, never)


def _is_count(value: Any) -> bool:
    return type(value) is int and value >= 0


def _is_metrics(value: Any) -> bool:
    """The ``metricas`` of the ``salida`` schema."""
    if not isinstance(value, dict):
        return False
    item: dict[str, Any] = value  # pyright: ignore[reportUnknownVariableType]
    models: Any = item.get("modelos")
    return (
        set(item) == {"duracion_ms", "turnos", "modelos"}
        and _is_count(item["duracion_ms"])
        and _is_count(item["turnos"])
        and isinstance(models, list)
        and len(models) <= MODELS_MAX  # pyright: ignore[reportUnknownArgumentType]
        and all(_is_model(model) for model in models)  # pyright: ignore[reportUnknownVariableType]
    )


def _is_model(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    item: dict[str, Any] = value  # pyright: ignore[reportUnknownVariableType]
    name: Any = item.get("modelo")
    return (
        set(item) == {"modelo", *_COUNTS}
        and isinstance(name, str)
        and bool(name.strip())
        and len(name) <= NAME_MAX
        and all(_is_count(item[key]) for key in _COUNTS)
    )


def _is_denials(value: Any) -> bool:
    if not isinstance(value, dict) or len(value) > TOOLS_MAX:  # pyright: ignore[reportUnknownArgumentType]
        return False
    return all(
        isinstance(name, str) and _TOOL.fullmatch(name) and _is_count(times)
        for name, times in value.items()  # pyright: ignore[reportUnknownVariableType]
    )
