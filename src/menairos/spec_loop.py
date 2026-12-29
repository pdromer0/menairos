"""The loop of ``/validar-spec`` (hito-2.md, «El bucle»): which round comes next.

Every cell of the table «El bucle» is here, in the same order: eight states of the
loop by six events. :func:`step` gives the outcome of an event, or raises
:class:`StepRefused` when the table says «No ocurre» or «No se mira». The cells that
depend on a fact (whether anything changed, whether a finding stops approving, whether
something of Pedro's is still waiting…) take it in :class:`Facts`: the caller knows it,
and the table does not guess.

:func:`classify` says which of the first three columns a review falls in, from the
blockers that count; :func:`applies` says whether the solver's decisions of that round
are written («Los arregla», and the accepted improvements of the column without
blockers). The rules about pieces (parking, ``no-converge``, a task marked big) are the
pure functions at the end; :mod:`menairos.spec_loop_run` runs the loop with them.

Messages are in Spanish, because they are shown to the user.
"""

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum


class State(StrEnum):
    """The rows of the table: where the loop is."""

    ROUND_1 = "vuelta-1"
    ROUND_2 = "vuelta-2"
    ROUND_3 = "vuelta-3"
    FINAL = "final"
    SHORT = "corta"
    REPORT = "informe"
    PASS = "pasada"
    CLOSED = "cerrado"


class Event(StrEnum):
    """The columns of the table."""

    CLEAN = "revisión sin bloqueantes que cuenten"
    BLOCKERS = "con bloqueantes que cuentan"
    NOT_DOWN = "esos bloqueantes no bajan respecto a la vuelta anterior"
    NOTHING_PENDING = "el informe no tiene nada pendiente de Pedro"
    ANSWER = "Pedro responde o revoca"
    ANOTHER = "se pide otra validación"


REVIEWS = (State.ROUND_1, State.ROUND_2, State.ROUND_3, State.FINAL, State.SHORT)
"""The states with a review of the loop, before the report."""
COMPLETE = (State.ROUND_1, State.FINAL)
"""The reviews of the whole specification; the others see a diff."""
CHANGE_ROUNDS = (State.ROUND_2, State.ROUND_3)
"""Where «no bajan» is looked at."""
ROUND_NAMES = {
    State.ROUND_1: "vuelta 1",
    State.ROUND_2: "vuelta 2",
    State.ROUND_3: "vuelta 3",
    State.FINAL: "vuelta final",
    State.SHORT: "revisión corta",
    State.PASS: "pasada",
}


class StepRefused(Exception):
    """The table says «No ocurre» or «No se mira», or a fact a cell needs is not
    given."""


@dataclass(frozen=True)
class Facts:
    """What a cell may need to know; ``None`` is «not said»."""

    changed: bool | None = None
    """Whether the documents changed in the round, after the accepted improvements."""
    blocking: bool | None = None
    """Whether some finding stops approving (:func:`menairos.spec_report.blocking`)."""
    pedro_pending: bool | None = None
    """Whether something of Pedro's is still waiting for his answer."""
    answer_changes: bool | None = None
    """Whether his answer changes the specification, reopens or unparks something."""
    revokes: bool | None = None
    published: bool | None = None


@dataclass(frozen=True)
class Outcome:
    """What a cell says: the next state, and how the loop gets there."""

    to: State
    stopped: bool = False
    """«Para»: the blockers did not go down; the loop goes to the report early."""
    unresolved: bool = False
    """«con ellos sin resolver»: the blockers found go to the report as they are."""
    new_validation: bool = False
    """«Vuelta 1 de la validación siguiente»."""


_Cell = Callable[[Facts], Outcome]


def step(state: State, event: Event, facts: Facts | None = None) -> Outcome:
    """The outcome of ``event`` in ``state``, following the table."""
    cell = _TABLE[state][event]
    if isinstance(cell, str):
        raise StepRefused(f"{_where(state)} y {event.value}: la tabla dice «{cell}»")
    return cell(facts or Facts())


def applies(state: State, event: Event) -> bool:
    """Whether the solver's decisions of the round are written before moving on.

    «Los arregla» says so; in the column without blockers of the rounds and the final,
    the accepted improvements are applied too (it is after them that «no cambió nada»
    is looked at). So are those of the short review and of the review of the pass
    without blockers (#213): nothing reviews them, and the report says so. A stop, and
    a review with blockers in the short review or the pass, write nothing new.
    """
    return (state, event) in _APPLIES


def classify(state: State, counting: int, previous: int | None) -> Event:
    """The column of a review: ``counting`` blockers that count, ``previous`` those of
    the round before (only looked at in the rounds of changes)."""
    if state not in (*REVIEWS, State.PASS):
        raise StepRefused(f"{_where(state)}: no hay revisión que clasificar")
    if counting < 0 or (previous is not None and previous < 0):
        raise StepRefused("el número de bloqueantes no puede ser negativo")
    if counting == 0:
        return Event.CLEAN
    if state in CHANGE_ROUNDS:
        if previous is None:
            raise StepRefused(f"{_where(state)}: falta cuántos contaban en la anterior")
        if counting >= previous:
            return Event.NOT_DOWN
    return Event.BLOCKERS


def _where(state: State) -> str:
    return f"el bucle está en «{state.value}»"


def _need(value: bool | None, name: str) -> bool:
    if value is None:
        raise StepRefused(f"la celda necesita saber «{name}»")
    return value


# ── The cells ───────────────────────────────────────────────────────────────

_NEVER = "No ocurre"
_FIRST = "No ocurre: es la primera"
_NOT_LOOKED = "No se mira"
_COMPLETE = "No se mira: es una revisión completa"


def _to(state: State, **flags: bool) -> _Cell:
    def cell(facts: Facts) -> Outcome:
        return Outcome(state, **flags)

    return cell


def _round_1_clean(facts: Facts) -> Outcome:
    """«Final; si además no cambió nada, Informe»."""
    if _need(facts.changed, "si cambió algo"):
        return Outcome(State.FINAL)
    return Outcome(State.REPORT)


def _closed_unless_blocking(facts: Facts) -> Outcome:
    if _need(facts.blocking, "si algún hallazgo impide aprobar"):
        return Outcome(State.REPORT)
    return Outcome(State.CLOSED)


def _report_answer(facts: Facts) -> Outcome:
    """Pasada if it changes something; if not, Cerrado when nothing of his is left
    and nothing stops approving; meanwhile, Informe."""
    if _need(facts.answer_changes, "si su respuesta cambia algo"):
        return Outcome(State.PASS)
    pending = _need(facts.pedro_pending, "si queda algo de Pedro")
    if pending or _need(facts.blocking, "si algún hallazgo impide aprobar"):
        return Outcome(State.REPORT)
    return Outcome(State.CLOSED)


def _report_another(facts: Facts) -> Outcome:
    if _need(facts.pedro_pending, "si queda alguna pregunta de Pedro sin responder"):
        return Outcome(State.REPORT)
    return Outcome(State.ROUND_1, new_validation=True)


def _closed_answer(facts: Facts) -> Outcome:
    """«Pasada, si revoca antes de publicar»; if not, it stays closed."""
    revokes = _need(facts.revokes, "si revoca")
    if revokes and not _need(facts.published, "si ya se publicó"):
        return Outcome(State.PASS)
    return Outcome(State.CLOSED)


_TABLE: dict[State, dict[Event, _Cell | str]] = {
    State.ROUND_1: {
        Event.CLEAN: _round_1_clean,
        Event.BLOCKERS: _to(State.ROUND_2),
        Event.NOT_DOWN: _FIRST,
        Event.NOTHING_PENDING: _NOT_LOOKED,
        Event.ANSWER: _NEVER,
        Event.ANOTHER: _NEVER,
    },
    State.ROUND_2: {
        Event.CLEAN: _to(State.FINAL),
        Event.BLOCKERS: _to(State.ROUND_3),
        Event.NOT_DOWN: _to(State.REPORT, stopped=True),
        Event.NOTHING_PENDING: _NOT_LOOKED,
        Event.ANSWER: _NEVER,
        Event.ANOTHER: _NEVER,
    },
    State.ROUND_3: {
        Event.CLEAN: _to(State.FINAL),
        Event.BLOCKERS: _to(State.FINAL),
        Event.NOT_DOWN: _to(State.REPORT, stopped=True),
        Event.NOTHING_PENDING: _NOT_LOOKED,
        Event.ANSWER: _NEVER,
        Event.ANOTHER: _NEVER,
    },
    State.FINAL: {
        Event.CLEAN: _to(State.REPORT),
        Event.BLOCKERS: _to(State.SHORT),
        Event.NOT_DOWN: _COMPLETE,
        Event.NOTHING_PENDING: _NOT_LOOKED,
        Event.ANSWER: _NEVER,
        Event.ANOTHER: _NEVER,
    },
    State.SHORT: {
        Event.CLEAN: _to(State.REPORT),
        Event.BLOCKERS: _to(State.REPORT, unresolved=True),
        Event.NOT_DOWN: _NOT_LOOKED,
        Event.NOTHING_PENDING: _NOT_LOOKED,
        Event.ANSWER: _NEVER,
        Event.ANOTHER: _NEVER,
    },
    State.REPORT: {
        Event.CLEAN: _NEVER,
        Event.BLOCKERS: _NEVER,
        Event.NOT_DOWN: _NEVER,
        Event.NOTHING_PENDING: _closed_unless_blocking,
        Event.ANSWER: _report_answer,
        Event.ANOTHER: _report_another,
    },
    State.PASS: {
        Event.CLEAN: _closed_unless_blocking,
        Event.BLOCKERS: _to(State.REPORT, unresolved=True),
        Event.NOT_DOWN: _NOT_LOOKED,
        Event.NOTHING_PENDING: _NOT_LOOKED,
        Event.ANSWER: _NEVER,
        Event.ANOTHER: _NEVER,
    },
    State.CLOSED: {
        Event.CLEAN: _NEVER,
        Event.BLOCKERS: _NEVER,
        Event.NOT_DOWN: _NEVER,
        Event.NOTHING_PENDING: _to(State.CLOSED),
        Event.ANSWER: _closed_answer,
        Event.ANOTHER: _to(State.ROUND_1, new_validation=True),
    },
}

_APPLIES = {
    (State.ROUND_1, Event.CLEAN),
    (State.ROUND_1, Event.BLOCKERS),
    (State.ROUND_2, Event.CLEAN),
    (State.ROUND_2, Event.BLOCKERS),
    (State.ROUND_3, Event.CLEAN),
    (State.ROUND_3, Event.BLOCKERS),
    (State.FINAL, Event.CLEAN),
    (State.FINAL, Event.BLOCKERS),
    # No review follows them: the report says they were written unreviewed (#213).
    (State.SHORT, Event.CLEAN),
    (State.PASS, Event.CLEAN),
}


# ── Pieces ──────────────────────────────────────────────────────────────────

Piece = tuple[str, str]
"""A component, screen or flow with its own section: the document and the section
(``§``) a finding is about, as :func:`piece` writes them."""

BIG = "(grande)"
"""How the reviewer marks a task as big: the text of its finding starts with it."""
_TASK = re.compile(r"T-[0-9]+[a-z]?")
_TASKS_FILE = re.compile(r"docs/specs/hito-[0-9]+\.tareas\.yaml")


def piece(document: str, heading: str) -> Piece:
    """The piece of a finding: spaces and case do not tell two sections apart."""
    return document.strip(), " ".join(heading.split()).casefold()


def big_task(document: str, heading: str, problem: str) -> str | None:
    """The task a finding marks as big, or ``None``: a finding about a task of
    ``hito-N.tareas.yaml`` whose text starts with «(grande)», after its case."""
    text = re.sub(r"^\(B[1-4]\)[ \t]*", "", problem.strip())
    name = heading.strip()
    if _TASKS_FILE.fullmatch(document) and _TASK.fullmatch(name):
        if text.casefold().startswith(BIG):
            return name
    return None


def parked_on(target: Piece, questions: Iterable[tuple[str, Piece]]) -> tuple[str, ...]:
    """The ids of the unanswered questions of Pedro about the same piece."""
    return tuple(sorted({name for name, where in questions if where == target}))
