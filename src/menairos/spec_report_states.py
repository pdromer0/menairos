"""The states of a finding of the report, format 2: the table of ``diseno.md``.

Every cell of «Informe de revisión de la especificación, formato 2» is here, in the same
order: six states by seven events. :func:`apply` gives the finding after an event, or
raises :class:`TransitionRefused` if the table says «no ocurre» for it. «Igual» gives
the same finding, untouched. The cells that depend on a fact (whether the finding is of
Pedro, who decided it, whether it still depends on a question) take it as an argument:
the caller knows it, and the table does not guess.

:func:`begin_validation` and :func:`finish_validation` change the report as a whole: a
new validation takes the next prefix, and when it ends what was still ``abierto`` is
``sin-resolver``. :func:`add_notices` writes what a change tells Pedro.

Messages are in Spanish, because they are shown to the user.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date
from enum import StrEnum

from menairos import spec_report
from menairos.spec_report import Finding, Report


class Event(StrEnum):
    """The columns of the table."""

    DECIDES = "el solucionador decide"
    IS_PEDRO = "es de Pedro"
    DEPENDS = "pasa a depender de una pregunta de Pedro sin responder"
    ANSWERS = "Pedro responde"
    REVOKES = "Pedro lo revoca"
    DEPENDENCY_REVOKED = "Pedro revoca otro del que depende"
    ENDS = "acaba el bucle o la pasada corta"


class TransitionRefused(Exception):
    """The table says «no ocurre» for this state and event, or the data is missing."""


@dataclass(frozen=True)
class Change:
    """What an event did: the finding after it and what to tell Pedro."""

    finding: Finding
    notices: tuple[str, ...] = ()
    """For example «V2-R-05 dependía de V2-R-04, revocado»."""


@dataclass(frozen=True)
class _Input:
    """What the caller says about the event."""

    to: str | None
    reason: str
    still_depends: bool
    revoked: str


_Cell = Callable[[Finding, _Input], Change]


def apply(
    finding: Finding,
    event: Event,
    *,
    to: str | None = None,
    reason: str = "",
    still_depends: bool = False,
    revoked: str = "",
) -> Change:
    """The finding after ``event``, following the table.

    ``to`` is ``resuelto`` or ``descartado`` when the event closes it (with its
    ``reason`` for the second); ``still_depends`` says, for a ``aparcado`` one that
    gets an answer, whether it still depends on some other question without answer;
    ``revoked`` is the id Pedro revoked, for the notice.
    """
    cell = _TABLE[finding.state][event]
    given = _Input(to, reason, still_depends, revoked)
    if cell is _NEVER:
        raise TransitionRefused(
            f"{finding.id} está «{finding.state}» y {event.value}: la tabla de "
            "estados dice que no ocurre"
        )
    return cell(finding, given)


def _same(finding: Finding, given: _Input) -> Change:
    return Change(finding)


def _never(finding: Finding, given: _Input) -> Change:
    raise AssertionError("_NEVER is looked at before it is called")


def _closing(finding: Finding, given: _Input, decided_by: str) -> Change:
    if given.to not in spec_report.CLOSED:
        wanted = f"{spec_report.SOLVED} o {spec_report.DISCARDED}"
        raise TransitionRefused(f"{finding.id}: tiene que quedar {wanted}")
    reason = " ".join(given.reason.split())
    if given.to == spec_report.DISCARDED and not reason:
        raise TransitionRefused(f"{finding.id}: descartar pide su motivo")
    seen = False if decided_by == spec_report.SOLVER else None
    return Change(
        replace(
            finding,
            state=given.to,
            reason=reason if given.to == spec_report.DISCARDED else "",
            decided_by=decided_by,
            seen=seen,
            raw=None,
        )
    )


def _solver_decides(finding: Finding, given: _Input) -> Change:
    if finding.of_pedro:
        raise TransitionRefused(
            f"{finding.id} es de Pedro ({finding.kind}): no lo decide el solucionador"
        )
    return _closing(finding, given, spec_report.SOLVER)


def _pedro_decides(finding: Finding, given: _Input) -> Change:
    return _closing(finding, given, spec_report.PEDRO)


def _waits_for_pedro(finding: Finding) -> Change:
    """The finding in ``de-pedro``, with the options he chooses from.

    The caller adds them and the recommendation before: a question without them is
    not one he can answer.
    """
    moved = replace(finding, state=spec_report.WITH_PEDRO, raw=None)
    problem = spec_report.options_problem(moved)
    if problem:
        raise TransitionRefused(f"{problem} (antes de pasarlo a Pedro)")
    return Change(moved)


def _to_pedro(finding: Finding, given: _Input) -> Change:
    return _waits_for_pedro(finding)


def _depends(finding: Finding, given: _Input) -> Change:
    """Parked if the solver can decide it later; a question of Pedro stays his."""
    if finding.of_pedro:
        return _waits_for_pedro(finding)
    return Change(replace(finding, state=spec_report.PARKED, raw=None))


def _unpark(finding: Finding, given: _Input) -> Change:
    if given.still_depends:
        return Change(finding)
    return Change(replace(finding, state=spec_report.OPEN, raw=None))


def _reopen(finding: Finding) -> Finding:
    return replace(
        finding,
        state=spec_report.OPEN,
        reason="",
        decided_by=spec_report.UNDECIDED,
        seen=None,
        raw=None,
    )


def _closed_dependency_revoked(finding: Finding, given: _Input) -> Change:
    """What the solver decided is open again; what Pedro decided he is told about."""
    if finding.decided_by == spec_report.SOLVER:
        return Change(_reopen(finding))
    revoked = given.revoked or spec_report.ANOTHER
    return Change(finding, (spec_report.notice_text(finding.id, revoked),))


def _unsolved_dependency_revoked(finding: Finding, given: _Input) -> Change:
    """A B3 waiting for Pedro keeps waiting: only he closes it."""
    if finding.case == spec_report.DATA_LOSS:
        return Change(finding)
    return Change(_reopen(finding))


def _ends(finding: Finding, given: _Input) -> Change:
    return Change(replace(finding, state=spec_report.UNSOLVED, raw=None))


_NEVER: _Cell = _never

_CLOSED_ROW: dict[Event, _Cell] = {
    Event.DECIDES: _same,
    Event.IS_PEDRO: _NEVER,
    Event.DEPENDS: _same,
    Event.ANSWERS: _NEVER,
    Event.REVOKES: _pedro_decides,
    Event.DEPENDENCY_REVOKED: _closed_dependency_revoked,
    Event.ENDS: _same,
}

_TABLE: dict[str, dict[Event, _Cell]] = {
    spec_report.OPEN: {
        Event.DECIDES: _solver_decides,
        Event.IS_PEDRO: _to_pedro,
        Event.DEPENDS: _depends,
        Event.ANSWERS: _NEVER,
        Event.REVOKES: _NEVER,
        Event.DEPENDENCY_REVOKED: _same,
        Event.ENDS: _ends,
    },
    spec_report.WITH_PEDRO: {
        Event.DECIDES: _NEVER,
        Event.IS_PEDRO: _same,
        Event.DEPENDS: _same,
        Event.ANSWERS: _pedro_decides,
        Event.REVOKES: _NEVER,
        Event.DEPENDENCY_REVOKED: _same,
        Event.ENDS: _same,
    },
    spec_report.PARKED: {
        Event.DECIDES: _NEVER,
        Event.IS_PEDRO: _to_pedro,
        Event.DEPENDS: _same,
        Event.ANSWERS: _unpark,
        Event.REVOKES: _NEVER,
        Event.DEPENDENCY_REVOKED: _same,
        Event.ENDS: _same,
    },
    spec_report.SOLVED: _CLOSED_ROW,
    spec_report.DISCARDED: _CLOSED_ROW,
    spec_report.UNSOLVED: {
        Event.DECIDES: _NEVER,
        Event.IS_PEDRO: _NEVER,
        Event.DEPENDS: _NEVER,
        Event.ANSWERS: _pedro_decides,
        Event.REVOKES: _NEVER,
        Event.DEPENDENCY_REVOKED: _unsolved_dependency_revoked,
        Event.ENDS: _same,
    },
}


def begin_validation(report: Report, today: date) -> Report:
    """The report with a new validation started, with the next prefix.

    Raises :class:`TransitionRefused` if the last one is still running or something is
    waiting to be decided (:func:`menairos.spec_report.begin_problems`). Nothing that is
    written changes.
    """
    problems = spec_report.begin_problems(report)
    if problems:
        raise TransitionRefused("; ".join(problems))
    return replace(
        report,
        validations=report.validations + 1,
        in_progress=True,
        updated=today.isoformat(),
    )


def add_notices(report: Report, notices: Sequence[str]) -> Report:
    """The report with the notices of :class:`Change` written in De Pedro, each once."""
    wanted = tuple(n for n in dict.fromkeys(notices) if n not in report.notices)
    return replace(report, notices=report.notices + wanted)


def finish_validation(report: Report, today: date) -> Report:
    """The report with the last validation ended: what was ``abierto`` is
    ``sin-resolver``, and it is no longer running."""
    if not report.in_progress:
        raise TransitionRefused(
            f"la validación {report.validations} no está en curso: no hay nada "
            "que acabar"
        )
    ended = tuple(
        apply(f, Event.ENDS).finding if f.state == spec_report.OPEN else f
        for f in report.findings
    )
    return replace(report, in_progress=False, updated=today.isoformat(), findings=ended)
