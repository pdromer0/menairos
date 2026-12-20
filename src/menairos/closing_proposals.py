"""The adjustments of ``menairos.toml`` that the report proposes (T-19, §5.2).

A script with no model and fixed rules (R-21, R-35): it reads the decisions
files, the tasks of the milestone and the sessions of its metrics comments, and
proposes a few keys, each with its formula. Pedro accepts or rejects each one in
his «Request changes» (:mod:`menairos.closing_marks`), and only those he accepts
reach ``menairos.toml``, with the closing pull request.

``up(o)`` is ``⌈1.2 · o⌉``, the observed value with a margin of 20 %, in whole
numbers: ``(6 · o + 4) // 5``.

**Policy** (``autonomia.criticas_pasan_por_pedro``): ``D`` are the decisions with
a verdict (``revision`` that is not ``pendiente``) in ``docs/specs/hito-M/
decisiones/`` for every milestone ``M ≤ N`` (those of N are still pending while
the report is written); ``A`` those ``aceptada`` or ``elevar-a-adr``. With
``D ≥ 10``: ``false`` if ``100·A ≥ 80·D`` and it is ``true``; ``true`` if
``100·A < 80·D`` and it is ``false``. In the first milestone of the pilot (no
closing pull request of the App of an earlier milestone was merged) it goes
marked «no aplicable en el piloto» and cannot be accepted.

**Guardrails** (the observed maximum of the sessions with data):

* ``max_turnos.implementacion``: ``max(up(T) − max_turnos.plan)`` over the
  ``implementar`` sessions (one session does the plan and the implementation)
  and ``max(up(T))`` over ``corregir`` and ``cerrar``;
* ``max_turnos.revision``: ``up(T)`` of ``revisar``;
* ``timeout_min.implementacion``: with ``D`` the minutes (``⌈ms / 60 000⌉``),
  ``up(D) + 15 − timeout_min.plan`` for ``implementar`` (the session gets the sum
  less 15) and ``up(D)`` for ``corregir`` and ``cerrar``;
* ``timeout_min.revision``: ``up(D)`` of ``revisar``;
* ``sesiones_por_tarea``: ``up(S)``, ``S`` the most sessions of a task (not the
  closing's), counted as :func:`menairos.guardrails.task` does.

A threshold is proposed **up** whenever the value is higher than the current
one, and **down** only with 10 sessions with data or more of the roles that feed
it (10 tasks with sessions, for ``sesiones_por_tarea``): decision of Pedro, P7.

**Models** (``modelos.implementacion.normal``): ``S`` are the tasks of the
milestone that are neither critical nor delicate whose first ``implementar``
went with Sonnet, and ``R`` those of ``S`` with an ``implementar`` of attempt 2
or more with Opus; the model of a session is the one with most output tokens.
With ``|S| ≥ 5``, ``2·R ≥ |S|`` and ``normal`` in Sonnet: ``"opus"``.

Nothing else is proposed: ``max_turnos.plan`` and ``timeout_min.plan`` cannot be
told apart in one session, ``sesiones_dia`` has no date per session, and the
rest has no observed data. The keys with no effect never are. An adjustment that
cannot be written, or that leaves ``menairos.toml`` out of its schema, is not
proposed.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from menairos import closing_adjustments as ca
from menairos.closing_data import Consumption, SessionRow
from menairos.models import model_choice
from menairos.schemas import apply_defaults, load_document
from menairos.session_output import CLOSING_TASK
from menairos.session_settings import SESSION_MARGIN_MIN
from menairos.spec_validation import SPECS_DIR, milestones_with_tasks

POLICY_KEY = "autonomia.criticas_pasan_por_pedro"
MODELS_KEY = "modelos.implementacion.normal"
MIN_DECISIONS = 10
"""R-21: the policy, with 10 marked decisions or more."""
MIN_TASKS = 5
"""R-21: ``[modelos]``, with 5 tasks or more."""
MIN_DOWN = 10
"""P7: a threshold goes down only with 10 sessions with data or more."""
ACCEPTED_SHARE = 80
"""The share of accepted decisions, in percent, for the policy."""
ACCEPTED_VERDICTS = ("aceptada", "elevar-a-adr")
GIVEN_VERDICTS = ("aceptada", "corregir", "elevar-a-adr")

_IMPLEMENTING = ("corregir", "cerrar")
"""The roles with the limits of ``implementacion`` and no plan (T-10, T-18)."""


def up(observed: int) -> int:
    """``⌈1.2 · observed⌉``: the observed value with a margin of 20 %."""
    return (6 * observed + 4) // 5


@dataclass(frozen=True)
class _Candidate:
    key: str
    value: ca.Scalar
    pilot: bool = False


def propose(
    root: Path,
    milestone: int,
    config: Mapping[str, Any],
    text: str,
    tasks: Sequence[Mapping[str, Any]],
    usage: Consumption,
) -> tuple[ca.Adjustment, ...]:
    """The adjustments for the report of ``milestone``, numbered ``A1``…

    ``config`` is ``menairos.toml`` with its defaults, ``text`` the file as it
    is, ``tasks`` those of ``hito-N.tareas.yaml`` with their defaults and
    ``usage`` the sessions of the milestone.
    """
    pilot = not usage.earlier_closing
    groups = [
        *([c] for c in policy(root, milestone, config, pilot=pilot)),
        *([c] for c in thresholds(config, usage.sessions)),
    ]
    if alternatives := models(config, tasks, usage.sessions):
        groups.append(alternatives)
    found: list[ca.Adjustment] = []
    for alternatives in groups:
        # The first way of writing it that fits menairos.toml; with none, it is
        # not proposed (§5.3).
        for candidate in alternatives:
            adjustment = ca.Adjustment(
                f"A{len(found) + 1}",
                candidate.key,
                candidate.value,
                pilot=candidate.pilot,
            )
            try:
                ca.apply(text, [adjustment])
            except ca.AdjustmentError:
                continue
            found.append(adjustment)
            break
    return tuple(found)


# ── Policy ──────────────────────────────────────────────────────────────────


def verdicts(root: Path, milestone: int) -> tuple[int, int]:
    """``(D, A)``: the decisions with a verdict up to ``milestone``, and the
    accepted ones (``aceptada`` or ``elevar-a-adr``)."""
    given = accepted = 0
    for number in milestones_with_tasks(root):
        if number > milestone:
            continue
        folder = root / SPECS_DIR / f"hito-{number}" / "decisiones"
        for path in sorted(folder.glob("*.yaml")) if folder.is_dir() else []:
            for verdict in _file_verdicts(path):
                if verdict in GIVEN_VERDICTS:
                    given += 1
                    accepted += verdict in ACCEPTED_VERDICTS
    return given, accepted


def _file_verdicts(path: Path) -> list[str]:
    try:
        document = load_document(path)
    except Exception:  # an invalid file is spec validar's: it proposes nothing
        return []
    items = document.get("decisiones") if isinstance(document, dict) else None
    listed: list[Any] = items if isinstance(items, list) else []  # pyright: ignore[reportUnknownVariableType]
    return [str(item.get("revision")) for item in listed if isinstance(item, dict)]  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]


def policy(
    root: Path, milestone: int, config: Mapping[str, Any], *, pilot: bool
) -> list[_Candidate]:
    given, accepted = verdicts(root, milestone)
    if given < MIN_DECISIONS:
        return []
    current: bool = config["autonomia"]["criticas_pasan_por_pedro"]
    wanted = not (100 * accepted >= ACCEPTED_SHARE * given)
    if wanted == current:
        return []
    return [_Candidate(POLICY_KEY, wanted, pilot)]


# ── Guardrails ──────────────────────────────────────────────────────────────


def thresholds(
    config: Mapping[str, Any], sessions: Sequence[SessionRow]
) -> list[_Candidate]:
    guardrails = config["guardarrailes"]
    turns, minutes = guardrails["max_turnos"], guardrails["timeout_min"]
    found: list[_Candidate] = []
    defaults = apply_defaults("menairos", {})["guardarrailes"]

    def check(key: str, values: Sequence[int], count: int, current: int) -> None:
        if not values:
            return
        value = max(values)
        if value < current:
            if count < MIN_DOWN:
                return
            floor = defaults
            for part in key.split("."):
                floor = floor[part]
            value = max(value, (3 * current + 3) // 4, floor)
            if value >= current:
                return
        if value != current and (value > current or count >= MIN_DOWN):
            found.append(_Candidate(f"guardarrailes.{key}", value))

    implementing = [
        row for row in sessions if row.role in ("implementar", *_IMPLEMENTING)
    ]
    reviewing = [row for row in sessions if row.role == "revisar"]

    def turns_of(row: SessionRow) -> int | None:
        found_turns = row.metrics.turns
        if found_turns is None:
            return None
        if row.role == "implementar":
            return up(found_turns) - turns["plan"]
        return up(found_turns)

    def minutes_of(row: SessionRow) -> int | None:
        found_ms = row.metrics.duration_ms
        if found_ms is None:
            return None
        spent = -(-found_ms // 60_000)
        if row.role == "implementar":
            return up(spent) + SESSION_MARGIN_MIN - minutes["plan"]
        return up(spent)

    values = _known(turns_of(row) for row in implementing)
    check("max_turnos.implementacion", values, len(values), turns["implementacion"])
    values = _known(up(t) for row in reviewing if (t := row.metrics.turns) is not None)
    check("max_turnos.revision", values, len(values), turns["revision"])
    values = _known(minutes_of(row) for row in implementing)
    check("timeout_min.implementacion", values, len(values), minutes["implementacion"])
    values = _known(
        up(-(-ms // 60_000))
        for row in reviewing
        if (ms := row.metrics.duration_ms) is not None
    )
    check("timeout_min.revision", values, len(values), minutes["revision"])
    per_task: dict[str, int] = {}
    for row in sessions:
        if row.task != CLOSING_TASK:
            per_task[row.task] = per_task.get(row.task, 0) + 1
    check(
        "sesiones_por_tarea",
        [up(count) for count in per_task.values()],
        len(per_task),
        guardrails["sesiones_por_tarea"],
    )
    return found


def _known(values: Iterable[int | None]) -> list[int]:
    return [value for value in values if value is not None]


# ── Models ──────────────────────────────────────────────────────────────────


def family(row: SessionRow) -> str | None:
    """``opus``, ``sonnet`` or ``haiku``: the model with most output tokens."""
    if not row.metrics.models:
        return None
    name = max(row.metrics.models, key=lambda model: (model[2], model[0]))[0].lower()
    return next((f for f in ("opus", "sonnet", "haiku") if f in name), None)


def models(
    config: Mapping[str, Any],
    tasks: Sequence[Mapping[str, Any]],
    sessions: Sequence[SessionRow],
) -> list[_Candidate]:
    if model_choice(config["modelos"]["implementacion"]["normal"])["modelo"] != (
        "sonnet"
    ):
        return []
    normal = {
        task["id"]
        for task in tasks
        if not task["critica"] and task["complejidad"] != "delicada"
    }
    implementing = [row for row in sessions if row.role == "implementar"]
    started = {
        row.task
        for row in implementing
        if row.task in normal and row.attempt == 1 and family(row) == "sonnet"
    }
    retried = {
        row.task
        for row in implementing
        if row.task in started and row.attempt >= 2 and family(row) == "opus"
    }
    if len(started) < MIN_TASKS or 2 * len(retried) < len(started):
        return []
    return [
        _Candidate(MODELS_KEY, "opus"),
        _Candidate(f"{MODELS_KEY}.modelo", "opus"),
    ]
