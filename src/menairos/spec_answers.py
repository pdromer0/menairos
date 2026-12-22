"""Pedro's answers to the report of ``/validar-spec`` (hito-2.md, «Informe y
respuestas»).

Pedro answers in one message, in text. :func:`parse_message` reads it; each line is one
answer, in one of three forms (``diseno.md``, «Informe de revisión de la especificación,
formato 2»)::

    V4-R-13: b                         the letter of one of the options
    V4-R-13: otra cosa: lo que sea     free text
    revoco V4-R-12: lo que decido      revokes what is resolved or discarded

Lines that follow a free text or a revocation without starting another answer go with
it. What is not understood, or names an id that is not in the report, is said and
changes nothing; the rest is applied: :func:`apply` follows the table of
:mod:`menairos.spec_report_states`, also for what depended on a finding that is
answered or revoked. Nothing here writes files: :mod:`menairos.spec_loop_run` does,
with a commit.

Messages are in Spanish, because they are shown to the user.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace

from menairos import spec_report
from menairos.spec_report import Finding, Report
from menairos.spec_report_states import Event, TransitionRefused, add_notices
from menairos.spec_report_states import apply as apply_change

OPTION = "opcion"
TEXT = "texto"
REVOKE = "revoca"
KINDS = (OPTION, TEXT, REVOKE)

_LINE = re.compile(
    r"[ \t]*(?:[-*+][ \t]+)?(?P<revoke>revoco[ \t]+)?"
    r"(?P<id>V[0-9]+-R-[0-9]+)[ \t]*:[ \t]*(?P<rest>.*)",
    re.IGNORECASE,
)
_LETTER = re.compile(r"(?P<letter>[a-z])[ \t]*[).]?[ \t]*", re.IGNORECASE)
_OTHER = re.compile(r"otra[ \t]+cosa[ \t]*:[ \t]*(?P<text>.*)", re.IGNORECASE)
_ID = re.compile(r"V(?P<v>[0-9]+)-R-(?P<n>[0-9]+)", re.IGNORECASE)
_SHOWN = 60
FORMS = (
    "una por línea: la letra de una opción («V4-R-13: b»), texto libre («V4-R-13: "
    "otra cosa: …») o «revoco V4-R-12: …»"
)
_SEVERAL = re.compile(
    r"[a-z][ \t]*[).]?(?:[ \t]*[,;][ \t]*|[ \t]+)"
    r"(?:revoco[ \t]+)?V[0-9]+-R-[0-9]+[ \t]*:",
    re.IGNORECASE,
)
"""A letter followed by another answer on the same line (``a, V1-R-02: b``)."""
_ANOTHER = re.compile(
    r"[,;][ \t]*(?:revoco[ \t]+)?V[0-9]+-R-[0-9]+[ \t]*:", re.IGNORECASE
)
"""Another answer after a free text or a revocation (``…, V1-R-02: b``)."""
SEVERAL = "van varias respuestas en una línea: escribe una por línea"


@dataclass(frozen=True)
class Answer:
    """One answer of Pedro."""

    line: int
    """Where it starts in his message."""
    id: str
    kind: str
    """One of :data:`KINDS`."""
    letter: str = ""
    text: str = ""
    """His text: with a free answer or a revocation, what he decides."""


@dataclass(frozen=True)
class Refused:
    """A line of the message that was not applied, and why."""

    shown: str
    why: str
    line: int | None = None

    def __str__(self) -> str:
        where = f"línea {self.line}: " if self.line else ""
        return f"{where}«{self.shown}»: {self.why}"


@dataclass(frozen=True)
class Applied:
    """What an answer did."""

    id: str
    kind: str
    before: str
    """The state the finding was in."""
    decision: str
    """What Pedro decided, as the finding says it now."""
    text: str = ""
    letter: str = ""


@dataclass(frozen=True)
class Outcome:
    """The report after the answers, and what came of each."""

    report: Report
    applied: tuple[Applied, ...]
    refused: tuple[Refused, ...]
    unparked: tuple[str, ...] = ()
    """Parked findings whose question was answered and that depend on no other."""
    reopened: tuple[str, ...] = ()
    """What the solver decided and depended on a finding Pedro revoked."""
    noticed: tuple[str, ...] = ()
    """What Pedro had decided and depended on a revoked one: the notices written."""
    waiting: tuple[str, ...] = ()
    """A B3 ``sin-resolver`` that depended on a revoked one: it keeps waiting."""

    @property
    def revokes(self) -> bool:
        return any(a.kind == REVOKE for a in self.applied)


# ── Reading the message ─────────────────────────────────────────────────────


def normalized_id(text: str) -> str | None:
    """``V4-R-3`` as ``V4-R-03``, or ``None`` if it is not an id."""
    found = _ID.fullmatch(text.strip())
    if found is None:
        return None
    return spec_report.finding_id(int(found["v"]), int(found["n"]))


def parse_message(text: str) -> tuple[tuple[Answer, ...], tuple[Refused, ...]]:
    """The answers in Pedro's message and the lines that are not understood.

    An id that appears twice is ambiguous: neither is applied. A line that is not an
    answer (and does not go with the free text before it) is listed, so he knows it
    did not count.
    """
    parsed: list[Answer] = []
    refused: list[Refused] = []
    open_text: list[str] | None = None
    first = 0
    for number, raw in enumerate(text.removeprefix("﻿").splitlines(), 1):
        found = _LINE.fullmatch(raw)
        if found is None:
            if not raw.strip():
                continue
            if open_text is not None:
                open_text.append(raw.strip())
                continue
            refused.append(
                Refused(
                    _shown(raw),
                    f"no es una respuesta; las respuestas son {FORMS}",
                    number,
                )
            )
            continue
        if open_text is not None:
            _close(parsed, first, open_text)
            open_text = None
        answer = _answer(found, number)
        if isinstance(answer, Refused):
            refused.append(answer)
        elif answer.kind == OPTION:
            parsed.append(answer)
        else:
            parsed.append(answer)
            open_text = [answer.text]
            first = len(parsed) - 1
    if open_text is not None:
        _close(parsed, first, open_text)
    return _unique(parsed, refused)


def _close(parsed: list[Answer], position: int, lines: Sequence[str]) -> None:
    parsed[position] = replace(parsed[position], text=" ".join(" ".join(lines).split()))


def _answer(found: re.Match[str], line: int) -> Answer | Refused:
    name = normalized_id(found["id"]) or found["id"]
    rest = found["rest"].strip()
    revoke = found["revoke"] is not None
    shown = _shown(found.string.strip())
    if _ANOTHER.search(rest):
        return Refused(shown, SEVERAL, line)
    if revoke:
        if not rest:
            return Refused(
                shown,
                f"«revoco» necesita lo que decide Pedro: «revoco {name}: …»",
                line,
            )
        return Answer(line, name, REVOKE, text=rest)
    letter = _LETTER.fullmatch(rest)
    if letter:
        return Answer(line, name, OPTION, letter=letter["letter"].lower())
    other = _OTHER.fullmatch(rest)
    if other and other["text"].strip():
        return Answer(line, name, TEXT, text=other["text"].strip())
    if _SEVERAL.match(rest):
        return Refused(shown, SEVERAL, line)
    return Refused(shown, f"no se entiende; usa {FORMS}", line)


def _unique(
    parsed: Sequence[Answer], refused: list[Refused]
) -> tuple[tuple[Answer, ...], tuple[Refused, ...]]:
    counts: dict[str, int] = {}
    for answer in parsed:
        counts[answer.id] = counts.get(answer.id, 0) + 1
    kept: list[Answer] = []
    for answer in parsed:
        if counts[answer.id] > 1:
            refused.append(
                Refused(
                    answer.id,
                    f"aparece {counts[answer.id]} veces en el mensaje: no se sabe cuál "
                    "vale, y no se aplica ninguna",
                    answer.line,
                )
            )
        else:
            kept.append(answer)
    refused.sort(key=lambda r: r.line or 0)
    return tuple(kept), tuple(refused)


# ── Applying them ───────────────────────────────────────────────────────────


def apply(report: Report, answers: Sequence[Answer]) -> Outcome:
    """The report after ``answers``, each applied if the table of states allows it.

    An answer that cannot be applied (the id is not in the report, the state does not
    take it, the letter is not an option) is refused with its reason and changes
    nothing; the others go ahead. What depended on the answered or revoked finding
    changes with it (``spec_report_states``).
    """
    applied: list[Applied] = []
    refused: list[Refused] = []
    unparked: list[str] = []
    reopened: list[str] = []
    waiting: list[str] = []
    notices: list[str] = []
    for answer in answers:
        found = report.find(answer.id)
        if found is None:
            refused.append(Refused(answer.id, "no existe en el informe", answer.line))
            continue
        closed = _close_finding(found, answer)
        if isinstance(closed, str):
            refused.append(Refused(answer.id, closed, answer.line))
            continue
        finding, done = closed
        report = replace(
            report,
            findings=tuple(finding if f.id == found.id else f for f in report.findings),
        )
        applied.append(done)
        if answer.kind == REVOKE:
            report, more = _dependants_revoked(report, finding, reopened, waiting)
            notices += more
        else:
            report = _unpark(report, finding, unparked)
    report = add_notices(report, notices)
    return Outcome(
        report,
        tuple(applied),
        tuple(refused),
        tuple(unparked),
        tuple(reopened),
        tuple(dict.fromkeys(notices)),
        tuple(waiting),
    )


def _close_finding(finding: Finding, answer: Answer) -> tuple[Finding, Applied] | str:
    """The finding closed with Pedro's decision, or why it cannot be."""
    revoke = answer.kind == REVOKE
    if revoke and finding.state not in spec_report.CLOSED:
        return (
            f"está «{finding.state}»: solo se revoca lo «{spec_report.SOLVED}» o "
            f"«{spec_report.DISCARDED}»; si es una pregunta suya, respóndela sin "
            "«revoco»"
        )
    if not revoke:
        why = _not_answerable(finding)
        if why:
            return why
    decision = answer.text
    if answer.kind == OPTION:
        option = next((o for o in finding.options if o.letter == answer.letter), None)
        if option is None:
            have = ", ".join(o.letter for o in finding.options)
            return (
                f"«{answer.letter}» no es una de sus opciones ({have})"
                if have
                else "no tiene opciones: usa «otra cosa: …» con lo que decides"
            )
        decision = f"opción {option.letter}) {option.text}"
    try:
        change = apply_change(
            finding,
            Event.REVOKES if revoke else Event.ANSWERS,
            to=spec_report.SOLVED,
        )
    except TransitionRefused as error:
        return str(error)
    who = "revoca" if revoke else "responde"
    closed = replace(
        change.finding,
        change=f"Decisión de Pedro ({who}): {decision}",
        support="Respuesta de Pedro al informe de la validación.",
    )
    return closed, Applied(
        finding.id, answer.kind, finding.state, decision, answer.text, answer.letter
    )


_CHOSEN = re.compile(r"Decisión de Pedro \(responde\): opción (?P<letter>[a-z])\) ")


def chosen_option(finding: Finding) -> str | None:
    """The letter of the option Pedro answered ``finding`` with, as :func:`apply` wrote
    it; ``None`` if he did not answer it with an option (#191)."""
    if finding.decided_by != spec_report.PEDRO:
        return None
    found = _CHOSEN.match(finding.change)
    return found["letter"] if found else None


def _not_answerable(finding: Finding) -> str:
    """Why a finding takes no plain answer, or ``""``."""
    state = finding.state
    if state == spec_report.PARKED:
        waits = ", ".join(finding.depends_on) or "una pregunta de Pedro"
        return (
            f"está «{state}»: no tiene respuesta propia, la da la pregunta de la que "
            f"depende ({waits})"
        )
    if state in spec_report.CLOSED:
        return (
            f"ya está «{state}»: para cambiarlo, «revoco {finding.id}: lo que decides»"
        )
    if state == spec_report.OPEN:
        return (
            f"sigue «{state}»: lo decide el solucionador o llega a Pedro, aún no hay "
            "nada que responder"
        )
    return ""


def _unpark(report: Report, answered: Finding, unparked: list[str]) -> Report:
    """What was parked on the question just answered is open again, unless another
    question of Pedro without answer still holds it."""
    findings: list[Finding] = []
    for finding in report.findings:
        if finding.state == spec_report.PARKED and answered.id in finding.depends_on:
            waiting = any(
                (other := report.find(name)) is not None
                and other.state == spec_report.WITH_PEDRO
                for name in finding.depends_on
            )
            moved = apply_change(finding, Event.ANSWERS, still_depends=waiting).finding
            if moved.state == spec_report.OPEN:
                unparked.append(finding.id)
            finding = moved
        findings.append(finding)
    return replace(report, findings=tuple(findings))


def _dependants_revoked(
    report: Report, revoked: Finding, reopened: list[str], waiting: list[str]
) -> tuple[Report, list[str]]:
    """Everything that depended on ``revoked``, by the table: what the solver
    decided is open again, what Pedro decided stays and he is told, a B3 waiting for
    him keeps waiting."""
    findings: list[Finding] = []
    notices: list[str] = []
    for finding in report.findings:
        if revoked.id in finding.depends_on and finding.id != revoked.id:
            change = apply_change(finding, Event.DEPENDENCY_REVOKED, revoked=revoked.id)
            notices += change.notices
            if change.finding.state == spec_report.OPEN != finding.state:
                reopened.append(finding.id)
            elif finding.state == spec_report.UNSOLVED and (
                change.finding.state == spec_report.UNSOLVED
            ):
                waiting.append(finding.id)
            finding = change.finding
        findings.append(finding)
    return replace(report, findings=tuple(findings)), notices


def _shown(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= _SHOWN else text[: _SHOWN - 1] + "…"
