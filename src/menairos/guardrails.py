"""The soft guardrails: they record, they never stop anything (hito-1.md 4.2, T-15).

The hard caps (time of the job, turns, anti-loop and the daily cap of sessions)
act elsewhere and always. Here, only whether a figure reached its threshold:

=================== ============================================= ==============
Code                Reached when                                  Recorded in
=================== ============================================= ==============
``sesion-turnos``   turns ≥ ``aviso_presupuesto_pct`` of the      the metrics
                    ``max_turnos`` of the role                    comment
``sesion-tiempo``   duration ≥ that share of the minutes of the   the metrics
                    role's session step                           comment
``tarea-sesiones``  sessions of the task ≥ ``sesiones_por_tarea`` the metrics
                                                                  comment
``tope-turnos``     ``--max-turns`` cut the session (a hard cap   the metrics
                    that fired)                                   comment
day                 the session being launched takes the day to   a notice in
                    the share of ``sesiones_dia``                 the tracking
                                                                  issue
milestone           sessions of its tasks ≥                       the milestone
                    ``sesiones_por_tarea`` × its tasks            report (T-18)
=================== ============================================= ==============

Every figure is compared in whole numbers (``value * 100 >= limit * share``).
``modo_observacion`` changes nothing here: in this version the soft guardrails
only record, and ``spec validar`` warns of ``false``
(:mod:`menairos.inert_keys`). A time cap that fires leaves no execution file, so
it cannot be recorded: that session has no data.
"""

from collections.abc import Mapping
from typing import Any

from menairos.app_comments import Trip
from menairos.session_facts import MAX_TURNS
from menairos.session_settings import ROLES, limits

SESSION_TURNS = "sesion-turnos"
SESSION_TIME = "sesion-tiempo"
TASK_SESSIONS = "tarea-sesiones"
TURN_CAP = "tope-turnos"
MILESTONE_SESSIONS = "hito-sesiones"


def reached(value: int, limit: int, share: int) -> bool:
    """Whether ``value`` is at least ``share`` per cent of ``limit``."""
    return value * 100 >= limit * share


def warning_at(limit: int, share: int) -> int:
    """The first whole number that :func:`reached` ``share`` per cent of ``limit``."""
    return (limit * share + 99) // 100


def session(
    role: str,
    metrics: Mapping[str, Any] | None,
    end: str | None,
    config: Mapping[str, Any],
) -> list[Trip]:
    """The trips of one session. ``config`` is valid and has its defaults.

    A role without caps of its own (``cerrar``, until T-18) has none.
    """
    if role not in ROLES:
        return []
    caps = limits(config, role)
    share = int(config["guardarrailes"]["aviso_presupuesto_pct"])
    turns_cap = caps["max_turnos"]
    found: list[Trip] = []
    if end == MAX_TURNS:
        turns = metrics["turnos"] if metrics is not None else turns_cap
        found.append(Trip(TURN_CAP, turns, turns_cap))
    if metrics is None:
        return found
    if reached(metrics["turnos"], turns_cap, share):
        found.append(Trip(SESSION_TURNS, metrics["turnos"], turns_cap))
    time_cap = caps["timeout_sesion_min"] * 60_000
    if reached(metrics["duracion_ms"], time_cap, share):
        found.append(Trip(SESSION_TIME, metrics["duracion_ms"], time_cap))
    return found


def task(sessions: int, config: Mapping[str, Any]) -> list[Trip]:
    """The trip of a task with ``sessions`` sessions, this one included."""
    limit = int(config["guardarrailes"]["sesiones_por_tarea"])
    return [Trip(TASK_SESSIONS, sessions, limit)] if sessions >= limit else []


def day(sessions: int, cap: int, share: int) -> bool:
    """Whether launching one more session, with ``sessions`` already counted,
    leaves the day at the share of its cap or over. Not with the day already
    spent (the orchestrator says so itself) nor with a share of 100, where the
    warning would be that notice.
    """
    return share < 100 and sessions < cap and reached(sessions + 1, cap, share)


def milestone(sessions: int, tasks: int, config: Mapping[str, Any]) -> list[Trip]:
    """The trip of a milestone of ``tasks`` tasks (the report of T-18)."""
    limit = int(config["guardarrailes"]["sesiones_por_tarea"]) * tasks
    if tasks < 1 or sessions < limit:
        return []
    return [Trip(MILESTONE_SESSIONS, sessions, limit)]
