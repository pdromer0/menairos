"""Metrics of the specification (hito-2.md «Métricas de la especificación», T-11).

Pedro's time, the rounds and passes of the loop, the findings by class, how many
reached Pedro and what share of the solver's decisions he revoked. They live in the
*Resumen* of ``docs/specs/revision-hito-N.md`` (:func:`refresh` writes them) and
``menairos informe`` copies them to the report of the milestone
(:func:`read_summary`).

**Pedro's time is measured with timestamps** (his decision, 2026-12-19): the CLI
notes when a block is presented to him and when he answers, in ``/crear-spec``
(``spec tiempo``) and in ``/validar-spec`` (the loop itself), and adds up the spans.
It is an upper bound, because it counts his pauses; a block without an answer adds
nothing. The marks are in ``.menairos/metricas-hito-N.json``, committed with the rest
of the loop's files::

    {"version": 1,
     "tramos": [{"origen": "crear-spec", "bloque": "producto",
                 "presentado": "2026-12-19T10:00:00Z",
                 "respondido": "2026-12-19T10:07:00Z"}],
     "revocados": ["V1-R-04"]}

``revocados`` are the findings Pedro revoked that the solver had decided: after a
revocation the report only says that Pedro decided it, so the share revoked cannot be
read back from the report.

``preguntas`` (optional, #191) are the findings the reviewer asked as questions for
Pedro: the solver only closes them as ``ya-cubierto`` or ``jurisprudencia``, also in a
pass, when the review that brought them is no longer in the state of the loop.
``escaladas`` (optional, #191) are the questions the solver decided and the CLI passed
to Pedro with its proposal as option a): the *Resumen* counts them, and how many he
answered with that option, to see whether the rule can be relaxed. Both are written
only when they have something, so the files of before stay as they were.

Pedro can correct his time in the report: he changes its line to ``30 min (corregido
por Pedro; medido: 45 min)``. :func:`refresh` keeps it, goes on updating what was
measured and leaves alone a line it does not understand.

Messages are in Spanish, because they are shown to the user.
"""

import json
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from menairos import spec_answers, spec_report
from menairos.spec_loop import ROUND_NAMES, State
from menairos.spec_report import Report
from menairos.spec_report_files import write_text

VERSION = 1
CREATE = "crear-spec"
VALIDATE = "validar-spec"
ORIGINS = (CREATE, VALIDATE)
BLOCKS = ("producto", "tecnico-a", "tecnico-b", "reabiertas")
"""The blocks of ``/crear-spec`` (``bloques.md``); those of ``/validar-spec`` are
``informe-V<n>``, one for each validation that reaches the report."""

NO_DATA = "sin dato"
UNREADABLE = "ilegible"
PLACEHOLDER = "Sin datos todavía."

L_TIME = "Tiempo de Pedro"
L_ROUNDS = "Vueltas"
L_PASSES = "Pasadas"
L_FINDINGS = "Hallazgos"
L_REACHED = "Hallazgos que le llegaron a Pedro"
L_REVOKED = "Revocado por Pedro"
LABELS = (L_TIME, L_ROUNDS, L_PASSES, L_FINDINGS, L_REACHED, L_REVOKED)
"""The labels of the six lines, in the order they are written."""

_STAMP = "%Y-%m-%dT%H:%M:%SZ"
_METRIC = re.compile(r"-[ \t]+\*\*(?P<label>[^*:]+):\*\*[ \t]*(?P<value>.*?)[ \t]*")
_VOLATILE = re.compile(
    r"(?:sin dato|[0-9]+ min) \((?:medido: cota superior[^)]*|sin marcas de hora)\)"
)
"""The time line as :func:`refresh` writes it, before Pedro corrects it."""
_CORRECTED = re.compile(
    r"(?P<minutes>[0-9]+) min \(corregido por Pedro; "
    r"medido: (?P<measured>sin dato|[0-9]+ min)\)"
)
_ROUND_LINE = re.compile(r"-[ \t]+V[0-9]+:[ \t]*(?P<rest>.*)")
_PASS_LINE = "pasada tras las respuestas"
_SAFE = re.compile(r"[^\x00-\x1f`<>|]{1,200}")


class MetricsError(Exception):
    """The file of marks cannot be read or is not valid; Spanish message."""


class MetricsRefused(Exception):
    """A mark that does not make sense (an answer to a block never presented); Spanish
    message."""


def now() -> datetime:
    """The clock of the marks, in whole seconds. The tests replace it."""
    return datetime.now(UTC).replace(microsecond=0)


def file(milestone: int) -> str:
    """Where the marks of a milestone are, from the root."""
    return f".menairos/metricas-hito-{milestone}.json"


# ── The marks ───────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Span:
    """A block shown to Pedro and, once he answered, when."""

    origin: str
    block: str
    presented: datetime
    answered: datetime | None = None

    @property
    def seconds(self) -> int | None:
        """How long he took; ``None`` while he has not answered, and never negative
        (a clock that went back counts as nothing)."""
        if self.answered is None:
            return None
        return max(0, int((self.answered - self.presented).total_seconds()))


@dataclass(frozen=True)
class Ledger:
    """The marks of a milestone."""

    spans: tuple[Span, ...] = ()
    revoked: tuple[str, ...] = ()
    """What Pedro revoked and the solver had decided."""
    questions: tuple[str, ...] = ()
    """What the reviewer asked as questions for Pedro (#191)."""
    escalated: tuple[str, ...] = ()
    """The questions the CLI passed to Pedro with the solver's proposal (#191)."""

    def is_open(self, origin: str, block: str) -> bool:
        return any(
            s.answered is None and (s.origin, s.block) == (origin, block)
            for s in self.spans
        )

    @property
    def unanswered(self) -> int:
        return sum(1 for s in self.spans if s.answered is None)

    def present(self, origin: str, block: str, at: datetime) -> Ledger:
        """The block is shown to Pedro. Showing it again while it waits for his answer
        is the same span: it keeps the first moment."""
        if self.is_open(origin, block):
            return self
        return replace(self, spans=(*self.spans, Span(origin, block, at)))

    def answer(self, origin: str, block: str | None, at: datetime) -> Ledger:
        """Pedro answers: closes the span of ``block`` (every one of ``origin`` if it
        is ``None``). Without one open, nothing changes."""
        spans = tuple(
            replace(s, answered=at)
            if s.answered is None and s.origin == origin and block in (None, s.block)
            else s
            for s in self.spans
        )
        return replace(self, spans=spans)

    def revoke(self, ids: Iterable[str]) -> Ledger:
        found = sorted({*self.revoked, *ids})
        return replace(self, revoked=tuple(found))

    def ask(self, ids: Iterable[str]) -> Ledger:
        """Note findings the reviewer asked as questions for Pedro."""
        found = sorted({*self.questions, *ids})
        return replace(self, questions=tuple(found))

    def escalate(self, ids: Iterable[str]) -> Ledger:
        """Note questions the CLI passed to Pedro with the solver's proposal."""
        found = sorted({*self.escalated, *ids})
        return replace(self, escalated=tuple(found))

    @property
    def minutes(self) -> int | None:
        """What Pedro took, in whole minutes (the nearest one), adding up only the
        spans he answered; ``None`` if nothing was ever noted."""
        if not self.spans:
            return None
        total = sum(s.seconds or 0 for s in self.spans)
        return (total + 30) // 60


def read(root: Path, milestone: int) -> Ledger:
    """The marks of the milestone; empty if there is no file. Raises
    :class:`MetricsError` if it is not valid."""
    path = root / file(milestone)
    if not path.is_file():
        return Ledger()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise MetricsError(f"«{file(milestone)}» no se puede leer: {error}") from None
    try:
        return _ledger(data)
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise MetricsError(
            f"«{file(milestone)}» no es un fichero de marcas válido ({error})"
        ) from None


def _ledger(data: object) -> Ledger:
    if not isinstance(data, dict) or data.get("version") != VERSION:
        raise ValueError("version")
    if not isinstance(data["tramos"], list):
        raise ValueError("«tramos» tiene que ser una lista")
    spans = tuple(_span(item) for item in data["tramos"])
    revoked = _ids(data, "revocados")
    return Ledger(
        spans,
        revoked,
        _ids(data, "preguntas", optional=True),
        _ids(data, "escaladas", optional=True),
    )


def _ids(data: dict[str, Any], key: str, *, optional: bool = False) -> tuple[str, ...]:
    """The ids under ``key``; an optional key that is missing is an empty list."""
    found = data.get(key, []) if optional else data[key]
    if not isinstance(found, list) or not all(
        isinstance(i, str) and spec_report.FINDING_ID.fullmatch(i)
        for i in found  # pyright: ignore[reportUnknownVariableType]
    ):
        raise ValueError(key)
    return tuple(found)  # pyright: ignore[reportUnknownArgumentType]


def _span(item: dict[str, str | None]) -> Span:
    if item["origen"] not in ORIGINS or not isinstance(item["bloque"], str):
        raise ValueError("tramo")
    answered = item["respondido"]
    presented = item["presentado"]
    if not isinstance(presented, str):
        raise ValueError("presentado")
    return Span(
        item["origen"],
        item["bloque"],
        _parse_stamp(presented),
        None if answered is None else _parse_stamp(answered),
    )


def _parse_stamp(text: str) -> datetime:
    return datetime.strptime(text, _STAMP).replace(tzinfo=UTC)


def dump(ledger: Ledger) -> str:
    """The text of the file."""

    def stamp(at: datetime | None) -> str | None:
        return None if at is None else at.astimezone(UTC).strftime(_STAMP)

    data = {
        "version": VERSION,
        "tramos": [
            {
                "origen": s.origin,
                "bloque": s.block,
                "presentado": stamp(s.presented),
                "respondido": stamp(s.answered),
            }
            for s in ledger.spans
        ],
        "revocados": list(ledger.revoked),
    }
    if ledger.questions:
        data["preguntas"] = list(ledger.questions)
    if ledger.escalated:
        data["escaladas"] = list(ledger.escalated)
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def write(root: Path, milestone: int, ledger: Ledger) -> None:
    path = root / file(milestone)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text(path, dump(ledger))


def present(
    root: Path, milestone: int, origin: str, block: str, at: datetime | None = None
) -> tuple[Ledger, bool]:
    """Note that ``block`` is shown to Pedro. The second value is whether a span was
    opened: with the block already waiting, it was not. Nothing is committed."""
    before = read(root, milestone)
    after = before.present(origin, block, at or now())
    if after != before:
        write(root, milestone, after)
    return after, after != before


def answered(
    root: Path, milestone: int, origin: str, block: str, at: datetime | None = None
) -> Ledger:
    """Note that Pedro answered ``block``. Raises :class:`MetricsRefused` if it was
    not waiting for his answer: nothing is written."""
    before = read(root, milestone)
    if not before.is_open(origin, block):
        raise MetricsRefused(
            f"el bloque «{block}» no está presentado sin respuesta: presenta el "
            "bloque antes de anotar que Pedro responde"
        )
    after = before.answer(origin, block, at or now())
    write(root, milestone, after)
    return after


# ── The summary of the report ───────────────────────────────────────────────


def refresh(report: Report, ledger: Ledger) -> Report:
    """``report`` with the six lines of metrics written (or written again) at the end of
    its *Resumen*, after the lines of the loop, which stay as they are; and, if the CLI
    passed Pedro a question the solver decided, the line that counts them (#191)."""
    own = _lines(report, ledger)
    escalated = _escalated(report, ledger)
    if escalated is not None:
        own.append((L_ESCALATED, escalated))
    kept = [
        line
        for line in report.summary
        if line != PLACEHOLDER and _label(line) not in (*LABELS, L_ESCALATED)
    ]
    return replace(report, summary=(*kept, *(f"- **{k}:** {v}" for k, v in own)))


L_ESCALATED = "Preguntas que escaló la CLI"
"""Not one of the six :data:`LABELS`: the report of the milestone does not copy it."""


def _escalated(report: Report, ledger: Ledger) -> str | None:
    """How many questions the CLI passed to Pedro with the solver's proposal and how
    many he answered with it (option a), or ``None`` if it passed none."""
    found = [f for f in report.findings if f.id in ledger.escalated]
    if not found:
        return None
    accepted = sum(spec_answers.chosen_option(f) == "a" for f in found)
    return f"{len(found)} ({accepted} con la propuesta del solucionador)"


def _label(line: str) -> str | None:
    found = _METRIC.fullmatch(line.strip())
    return found["label"] if found else None


def _lines(report: Report, ledger: Ledger) -> list[tuple[str, str]]:
    rounds, passes = _count_rounds(report.summary)
    findings = report.findings
    by_class = Counter(f.kind for f in findings)
    classes = ", ".join(
        f"{k} {by_class[k]}" for k in spec_report.CLASSES if by_class[k]
    )
    reached = sum(1 for f in findings if _reached(f, ledger))
    return [
        (L_TIME, _time(report.summary, ledger)),
        (L_ROUNDS, str(rounds)),
        (L_PASSES, str(passes)),
        (L_FINDINGS, f"{len(findings)} ({classes})" if classes else "0"),
        (L_REACHED, str(reached)),
        (L_REVOKED, _revoked(report, ledger)),
    ]


def _count_rounds(summary: Sequence[str]) -> tuple[int, int]:
    """The rounds and the passes the loop wrote in the summary, one line per validation
    or per pass."""
    names = {n for state, n in ROUND_NAMES.items() if state != State.PASS}
    rounds = passes = 0
    for line in summary:
        found = _ROUND_LINE.fullmatch(line.strip())
        if found is None:
            continue
        rest = found["rest"]
        if rest.startswith(_PASS_LINE):
            passes += 1
        else:
            listed = rest.split(";")[0].rstrip(".").split(",")
            rounds += sum(1 for name in listed if name.strip() in names)
    return rounds, passes


def _reached(finding: spec_report.Finding, ledger: Ledger) -> bool:
    """Whether the finding went to Pedro: a class of his, De Pedro, or something he
    decided without having revoked what the solver had."""
    if finding.of_pedro or finding.state == spec_report.WITH_PEDRO:
        return True
    return finding.decided_by == spec_report.PEDRO and finding.id not in ledger.revoked


def _time(summary: Sequence[str], ledger: Ledger) -> str:
    measured = NO_DATA if ledger.minutes is None else f"{ledger.minutes} min"
    current = next(
        (v for line in summary if (v := _value(line, L_TIME)) is not None), None
    )
    if current is not None:
        corrected = _CORRECTED.fullmatch(current)
        if corrected:
            return (
                f"{corrected['minutes']} min (corregido por Pedro; medido: {measured})"
            )
        if not _VOLATILE.fullmatch(current):
            return current  # Pedro wrote it his way: it is his
    if ledger.minutes is None:
        return f"{NO_DATA} (sin marcas de hora)"
    note = ""
    if ledger.unanswered:
        word = "bloque" if ledger.unanswered == 1 else "bloques"
        note = f"; {ledger.unanswered} {word} sin respuesta no suma"
    return f"{measured} (medido: cota superior{note})"


def _value(line: str, label: str) -> str | None:
    found = _METRIC.fullmatch(line.strip())
    return found["value"] if found and found["label"] == label else None


def _revoked(report: Report, ledger: Ledger) -> str:
    decided = {f.id for f in report.findings if f.decided_by == spec_report.SOLVER}
    # Only what the report still has: an id that is not in it says nothing.
    revoked_ids = {f.id for f in report.findings} & set(ledger.revoked)
    decided |= revoked_ids
    if not decided:
        return NO_DATA
    revoked = len(revoked_ids)
    percent = (200 * revoked + len(decided)) // (2 * len(decided))
    return f"{revoked} de {len(decided)} ({percent} %)"


def read_summary(summary: Sequence[str]) -> tuple[tuple[str, str], ...]:
    """The six metrics of a *Resumen*, as ``(label, value)``: ``sin dato`` where a line
    is missing and ``ilegible`` where its value is not plain text of one line."""
    found: list[tuple[str, str]] = []
    for label in LABELS:
        values = [v for line in summary if (v := _value(line, label)) is not None]
        if not values:
            found.append((label, NO_DATA))
        else:
            ok = _SAFE.fullmatch(values[0])
            found.append((label, values[0] if ok else UNREADABLE))
    return tuple(found)
