"""What the workflow saw of a session, whatever it left (hito-1.md 4.2, T-15).

``salida.json`` only exists if the session finished well enough to write it, so
``menairos salida completar`` also leaves ``metricas.json`` next to it, from
the execution file, **before** checking the session's file::

    {"metricas": {...} | null, "denegaciones": {"Bash": 2},
     "fin": "max_turnos" | null, "sin_arrancar": false,
     "corte": "tope" | "fallo" | null,
     "ordenes": [{"herramienta": "Bash", "orden": "npm ci"}],
     "ordenes_omitidas": 0, "programas": {"npm": 2}}

``denegaciones`` counts the tools of ``result.permission_denials`` (what
``dontAsk`` refused). ``ordenes`` says what was asked, hidden and cut by
:mod:`menairos.redaction`, at most :data:`ORDERS_MAX`: it stays in this file.
``programas`` counts the programs of every order of ``Bash``, and it does go to
the metrics comment. A file of v3.1.1 has only the first four keys and is read
too (milestone 2, T-01).

**Two counters of turns.** ``--max-turns`` counts the answers of the model;
``num_turns`` of the ``result`` is one more than the user messages of the main
thread, so parallel calls make it bigger. Claude Code can end well with
``num_turns`` over the cap, and then ``claude-code-action`` fails the step by
itself. ``fin`` only sees the first (``error_max_turns``); ``corte`` sees both:
it says why the step of the session did not end well on its own (:func:`cut`).

``sin_arrancar`` is the session that died on arrival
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
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from menairos import quota, redaction
from menairos.safe_read import NotReadable, read_no_follow

FACTS_FILE = "metricas.json"
SIZE_MAX = 64 * 1024
"""The file is small; a bigger one is not ours."""
MAX_TURNS = "max_turnos"
"""The value of ``fin`` when ``--max-turns`` cut the session."""
CUT_CAP, CUT_FAILURE = "tope", "fallo"
"""The values of ``corte``: the turn cap, or any other failure of the step."""
ORDERS_MAX = 50
"""Orders kept in ``ordenes``; the rest is counted in ``ordenes_omitidas``."""
PROGRAMS_MAX = 20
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
_OLD_KEYS = {"metricas", "denegaciones", "fin", "sin_arrancar"}
_KEYS = _OLD_KEYS | {"corte", "ordenes", "ordenes_omitidas", "programas"}


@dataclass(frozen=True)
class Order:
    """One denied call: its tool and what it asked for, already clean."""

    tool: str
    text: str


@dataclass(frozen=True)
class Facts:
    """The content of ``metricas.json``."""

    metrics: Mapping[str, Any] | None = None
    denials: Mapping[str, int] = field(default_factory=dict[str, int])
    end: str | None = None
    never_started: bool = False
    cut: str | None = None
    orders: tuple[Order, ...] = ()
    omitted: int = 0
    programs: Mapping[str, int] | None = field(default_factory=dict[str, int])
    """``None`` in a file of v3.1.1, which did not count them."""

    @property
    def hit_cap(self) -> bool:
        """Whether the turn cap ended the session, by either counter."""
        return self.end == MAX_TURNS or self.cut == CUT_CAP

    def as_json(self) -> dict[str, Any]:
        return {
            "metricas": self.metrics,
            "denegaciones": dict(self.denials),
            "fin": self.end,
            "sin_arrancar": self.never_started,
            "corte": self.cut,
            "ordenes": [{"herramienta": o.tool, "orden": o.text} for o in self.orders],
            "ordenes_omitidas": self.omitted,
            "programas": dict(self.programs or {}),
        }


def observe(
    messages: Iterable[Mapping[str, Any]],
    metrics: Mapping[str, Any] | None,
    outcome: str | None = None,
    max_turns: int | None = None,
) -> Facts:
    """The facts of the messages of an execution file; ``metrics`` is read
    apart (:mod:`menairos.session_complete`). ``outcome`` is how the step of the
    session ended and ``max_turns`` its cap: see :func:`cut`."""
    listed = list(messages)
    result = _last_result(listed)
    why = cut(result, outcome, max_turns)
    if result is None:
        return Facts(metrics, cut=why)
    facts = Facts(
        metrics,
        denials(result),
        MAX_TURNS if result.get("subtype") == "error_max_turns" else None,
        never_started(listed),
        why,
    )
    try:
        kept, omitted = orders(result)
        return replace(facts, orders=kept, omitted=omitted, programs=programs(result))
    except Exception:  # the model's text: it never costs the session its output
        return facts


def cut(
    result: Mapping[str, Any] | None, outcome: str | None, max_turns: int | None
) -> str | None:
    """Why the session did not end well on its own, or ``None`` if it did.

    :data:`CUT_CAP` if Claude Code stopped at ``--max-turns``, or if it ended
    well with more ``num_turns`` than the cap and the action failed the step for
    that. :data:`CUT_FAILURE` for any other step that is not ``success``: with
    no ``result`` too (the time limit of the step). Without ``outcome`` only the
    first can be told.
    """
    if result is not None and result.get("subtype") == "error_max_turns":
        return CUT_CAP
    if outcome is None or outcome == "success":
        return None
    if result is not None and max_turns is not None:
        turns: Any = result.get("num_turns")
        ended_well = (
            result.get("subtype") == "success" and result.get("is_error") is not True
        )
        if ended_well and type(turns) is int and turns > max_turns:
            return CUT_CAP
    return CUT_FAILURE


def _last_result(messages: list[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    found = [m for m in messages if m.get("type") == "result"]
    return found[-1] if found else None


def _denied(result: Mapping[str, Any]) -> list[tuple[str, Any]]:
    """The tool and the input of each call in ``permission_denials``."""
    listed: Any = result.get("permission_denials")
    if not isinstance(listed, list):
        return []
    found: list[tuple[str, Any]] = []
    for item in listed:  # pyright: ignore[reportUnknownVariableType]
        if not isinstance(item, dict):
            continue
        name: Any = item.get("tool_name")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if not isinstance(name, str) or not _TOOL.fullmatch(name):
            name = OTHER_TOOL
        found.append((name, item.get("tool_input")))  # pyright: ignore[reportUnknownMemberType]
    return found


def _tally(names: Iterable[str], limit: int, other: str) -> dict[str, int]:
    """How many times each name is there, with at most ``limit`` names: the
    ones that do not fit are counted as ``other``."""
    found: dict[str, int] = {}
    for name in names:
        if name not in found and len(found) >= limit - 1:
            name = other
        found[name] = found.get(name, 0) + 1
    return found


def denials(result: Mapping[str, Any]) -> dict[str, int]:
    """How many times each tool of ``permission_denials`` was refused."""
    return _tally((tool for tool, _ in _denied(result)), TOOLS_MAX, OTHER_TOOL)


def orders(result: Mapping[str, Any]) -> tuple[tuple[Order, ...], int]:
    """What the first :data:`ORDERS_MAX` denied calls asked for, clean, and how
    many more there were."""
    denied = _denied(result)
    kept = tuple(
        Order(tool, redaction.clean(redaction.asked(tool, given)))
        for tool, given in denied[:ORDERS_MAX]
    )
    return kept, len(denied) - len(kept)


def programs(result: Mapping[str, Any]) -> dict[str, int]:
    """How many denied orders of ``Bash`` each program has: all of them, not
    only the ones that are kept."""
    names = (
        redaction.program(redaction.asked(tool, given))
        for tool, given in _denied(result)
        if tool == "Bash"
    )
    return _tally(names, PROGRAMS_MAX, redaction.OTHER)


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
    if not isinstance(data, dict):
        return None
    keys: set[Any] = set(data)  # pyright: ignore[reportUnknownArgumentType]
    if keys not in (_OLD_KEYS, _KEYS):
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
    if keys == _OLD_KEYS:
        return Facts(metrics, found, end, never, programs=None)
    why: Any = data["corte"]
    listed: Any = data["ordenes"]
    omitted: Any = data["ordenes_omitidas"]
    counted: Any = data["programas"]
    if not (
        why in (None, CUT_CAP, CUT_FAILURE)
        and isinstance(listed, list)
        and len(listed) <= ORDERS_MAX  # pyright: ignore[reportUnknownArgumentType]
        and all(_is_order(order) for order in listed)  # pyright: ignore[reportUnknownVariableType]
        and _is_count(omitted)
        and is_programs(counted)
    ):
        return None
    kept = tuple(Order(o["herramienta"], o["orden"]) for o in listed)  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
    return Facts(metrics, found, end, never, why, kept, omitted, counted)


def _is_order(value: Any) -> bool:
    if not isinstance(value, dict) or set(value) != {"herramienta", "orden"}:  # pyright: ignore[reportUnknownArgumentType]
        return False
    tool: Any = value["herramienta"]
    text: Any = value["orden"]
    return (
        isinstance(tool, str)
        and _TOOL.fullmatch(tool) is not None
        and isinstance(text, str)
        and len(text) <= redaction.ORDER_MAX
    )


def is_programs(value: Any) -> bool:
    """Whether ``value`` is a count of programs that can be published."""
    if not isinstance(value, dict) or len(value) > PROGRAMS_MAX:  # pyright: ignore[reportUnknownArgumentType]
        return False
    return all(
        isinstance(name, str) and redaction.is_program(name) and _is_count(times)
        for name, times in value.items()  # pyright: ignore[reportUnknownVariableType]
    )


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
