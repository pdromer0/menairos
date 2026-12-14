"""Pedro's marks in his «Request changes» of the closing pull request (T-18).

The body of his review (``sesion cambios --revision``) may carry, one per line,
marks that a ``corregir`` applies with ``menairos informe N --aplicar-marcas``
to the report, to the YAML of the N.1 and to ``menairos.toml`` (hito-1.md 5.1
and 5.2; R-04, R-05 and R-27)::

    V3: al siguiente hito      a ✅ that fails goes to the next milestone
    V4: relanzar               a no-ejecutada is run again (its saved result)
    V4: pasa / V4: falla       Pedro judges a no-ejecutada
    A1: acepto / A2: rechazo   an adjustment of menairos.toml

The separator may be ``:``, ``·``, ``—``, ``–`` or ``-``, the id may go in
backticks and the line may start with a list marker; case and spaces do not
matter. Every line that starts with ``V`` or ``A`` and a digit (after a list
marker, if any) **is** a mark: if it does not follow the grammar, it is an
error, so a mark is never lost in silence. Lines in quotes and in code are not
marks; the rest of the text is free instructions for the session.

**All or nothing** (P4): an unknown id (it is never applied to another check:
``V1`` is not ``V11``), an id with two different orders, or an order that does
not fit the check's result (``al siguiente hito`` only for a ``falla``;
``relanzar``, ``pasa`` and ``falla`` only for a ``no-ejecutada``) is an error,
and with any error nothing is applied.

**Later rounds.** A mark that leaves its check or adjustment as it already is
(``V2: al siguiente hito`` again, Pedro's ``V4: pasa`` again, ``A1: acepto``
on an accepted one) is no error and changes nothing, so a review may repeat the
previous one. An adjustment that a review does not quote keeps its state; the
first time, with no state, it is rejected. An accepted one is already in
``menairos.toml`` and cannot be rejected later: that would need to undo it.
"""

import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from menairos import closing_adjustments as ca
from menairos import closing_checks as cc
from menairos import closing_n1, markdown, task_files
from menairos.spec_validation import (
    FUNCTIONAL_SECTION,
    SPECS_DIR,
    check_command,
    load_required,
)

NEXT, RERUN = "siguiente", "relanzar"
"""The orders on a check besides ``pasa`` and ``falla``."""
REPORT = "informe.md"
JUDGED = "lo juzgó Pedro en su revisión"
GRAMMAR = (
    "`V3: al siguiente hito`, `V4: relanzar`, `V4: pasa`, `V4: falla`, "
    "`A1: acepto` o `A2: rechazo`"
)

_LIST = re.compile(r"(?:[-*+]|[0-9]+[.)])\s+")
_ATTEMPT = re.compile(r"`?[VvAa][0-9]")
_MARK = re.compile(
    r"`?(?P<id>[VvAa][0-9]+)`?\s*(?:[:·—–-])\s*(?P<what>[^\s.].*?)\s*\.?",
    re.DOTALL,
)
_CHECK_ORDERS = {
    "al siguiente hito": NEXT,
    "relanzar": RERUN,
    "pasa": cc.PASS,
    "falla": cc.FAIL,
}
_ADJUSTMENT_ORDERS = {
    "acepto": True,
    "aceptado": True,
    "aceptada": True,
    "rechazo": False,
    "rechazado": False,
    "rechazada": False,
}
_ALLOWED = {
    NEXT: (cc.FAIL,),
    RERUN: (cc.NOT_RUN,),
    cc.PASS: (cc.NOT_RUN,),
    cc.FAIL: (cc.NOT_RUN,),
}


class MarksError(ValueError):
    """Marks that cannot be applied; ``problems`` says each one."""

    def __init__(self, problems: Sequence[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = tuple(problems)


@dataclass(frozen=True)
class Marks:
    """The marks of a review: an order per check and a verdict per adjustment."""

    checks: Mapping[str, str] = field(default_factory=dict[str, str])
    adjustments: Mapping[str, bool] = field(default_factory=dict[str, bool])


def _candidates(body: str) -> Iterator[tuple[str, re.Match[str] | None]]:
    """Each line of ``body`` that tries to be a mark: where it is, and its match
    (``None`` if it is not well written). Code and quotes are never marks."""
    for line in markdown.parse(body).lines:
        text = line.text.strip()
        if line.in_code or text.startswith(">"):
            continue
        listed = _LIST.match(text)
        if listed is not None:
            text = text[listed.end() :]
        if _ATTEMPT.match(text) is None:
            continue
        yield f"línea {line.number} («{text}»)", _MARK.fullmatch(text)


def orders(body: str) -> list[tuple[str, str]]:
    """Every well-written mark of ``body`` as (id, order), with no other check.

    ``cierre --aprobar`` reads Pedro's reviews with it (T-19): what each one asked
    for, whether or not it could be applied then. The order of a ✅ is one of
    the values of ``_CHECK_ORDERS``; that of an adjustment, :data:`~ca.ACCEPTED` or
    :data:`~ca.REJECTED`. Words that are no order are left out.
    """
    found: list[tuple[str, str]] = []
    for _, match in _candidates(body):
        if match is None:
            continue
        ident = match["id"].upper()
        what = " ".join(match["what"].lower().split())
        if ident.startswith("V") and what in _CHECK_ORDERS:
            found.append((ident, _CHECK_ORDERS[what]))
        elif not ident.startswith("V") and what in _ADJUSTMENT_ORDERS:
            verdict = _ADJUSTMENT_ORDERS[what]
            found.append((ident, ca.ACCEPTED if verdict else ca.REJECTED))
    return found


def parse(
    body: str,
    records: Mapping[str, cc.Record],
    adjustments: Mapping[str, str | None],
    pilot: Collection[str] = (),
) -> Marks:
    """The marks of ``body``; :class:`MarksError` with every problem.

    ``records`` is the record of each ✅ of the report by id; ``adjustments``
    the state of each adjustment by id (``None`` if not decided yet); ``pilot``
    the ids marked «no aplicable en el piloto», which cannot be accepted (T-19).
    """
    problems: list[str] = []
    checks: dict[str, str] = {}
    verdicts: dict[str, bool] = {}
    for where, found in _candidates(body):
        if found is None:
            problems.append(f"{where}: no es una marca; se escriben así: {GRAMMAR}")
            continue
        ident = found["id"].upper()
        what = " ".join(found["what"].lower().split())
        if ident.startswith("V"):
            order = _CHECK_ORDERS.get(what)
            if order is None:
                problems.append(f"{where}: «{what}» no es una orden para {ident}")
            elif ident not in records:
                problems.append(f"{where}: {ident} no es ninguna ✅ del informe")
            elif checks.setdefault(ident, order) != order:
                problems.append(f"{where}: {ident} tiene dos órdenes distintas")
            elif records[ident].result not in _ALLOWED[order] and not _done(
                records[ident], order
            ):
                problems.append(
                    f"{where}: {ident} es «{records[ident].result}» y «{what}» solo "
                    f"vale para una comprobación «{_ALLOWED[order][0]}»"
                )
        else:
            verdict = _ADJUSTMENT_ORDERS.get(what)
            if verdict is None:
                problems.append(f"{where}: «{what}» no es una orden para {ident}")
            elif ident not in adjustments:
                problems.append(f"{where}: {ident} no es ningún ajuste del informe")
            elif verdicts.setdefault(ident, verdict) != verdict:
                problems.append(f"{where}: {ident} se acepta y se rechaza a la vez")
            elif not verdict and adjustments[ident] == ca.ACCEPTED:
                problems.append(
                    f"{where}: {ident} ya está aceptado y escrito en menairos.toml; "
                    "no se puede rechazar después"
                )
            elif verdict and ident in pilot:
                problems.append(
                    f"{where}: {ident} es {ca.PILOT}: en el primer hito del piloto "
                    "las críticas pasan por Pedro, así que no se puede aceptar"
                )
    if problems:
        raise MarksError(problems)
    return Marks(checks, verdicts)


def _done(record: cc.Record, order: str) -> bool:
    """Whether ``order`` was already applied to ``record`` (a repeated mark)."""
    if order == NEXT:
        return record.next_milestone
    if order in (cc.PASS, cc.FAIL):
        return record.by_pedro and record.result == order
    return False


# ── The report ──────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ReportCheck:
    """A ✅ of the report: its record and the lines that hold it (0-based)."""

    id: str
    text: str
    record: cc.Record
    box: int
    record_line: int
    note_line: int | None
    note: str | None


@dataclass(frozen=True)
class ReportAdjustment:
    adjustment: ca.Adjustment
    line: int


@dataclass(frozen=True)
class Report:
    lines: tuple[str, ...]
    checks: tuple[ReportCheck, ...]
    adjustments: tuple[ReportAdjustment, ...]


_BOX = re.compile(r"- \[([ xX!])\] (✅ .*)")
_NOTE = "No pasa:"


@dataclass
class _Open:
    """A ✅ of the report while it is read."""

    box: int
    text: str
    record: cc.Record | None = None
    record_line: int = 0
    note_line: int | None = None
    note: str | None = None


def read_report(text: str) -> Report:
    """The ✅ and the adjustments of a report written by ``informe --datos``."""
    document = markdown.parse(text)
    lines = tuple(line.text for line in document.lines)
    section: str | None = None
    checks: list[ReportCheck] = []
    adjustments: list[ReportAdjustment] = []
    problems: list[str] = []
    current: _Open | None = None

    def close(item: _Open | None) -> None:
        if item is None:
            return
        if item.record is None:
            problems.append(f"línea {item.box + 1}: una ✅ sin registro")
            return
        checks.append(
            ReportCheck(
                item.record.id,
                item.text,
                item.record,
                item.box,
                item.record_line,
                item.note_line,
                item.note,
            )
        )

    for index, line in enumerate(document.lines):
        if line.in_code:
            continue
        if line.text.startswith("## "):
            close(current)
            current = None
            section = line.text.removeprefix("## ").strip()
        elif section == FUNCTIONAL_SECTION:
            box = _BOX.fullmatch(line.text.rstrip())
            if box is not None or line.text.startswith("- "):
                close(current)
                current = None if box is None else _Open(index, box[2])
            elif current is not None and line.text.startswith(cc.INDENT):
                part = line.text.strip()
                if cc.is_record(part):
                    try:
                        current.record = cc.read_record(part)
                        current.record_line = index
                    except cc.BadRecord as error:
                        problems.append(f"línea {index + 1}: {error}")
                elif part.startswith(_NOTE):
                    current.note_line = index
                    current.note = part.removeprefix(_NOTE).strip().removesuffix(".")
        elif section == ca.SECTION and line.text.startswith("- "):
            try:
                adjustments.append(ReportAdjustment(ca.read_line(line.text), index))
            except ca.AdjustmentError as error:
                problems.append(f"línea {index + 1}: {error}")
    close(current)
    if problems:
        raise MarksError(problems)
    return Report(lines, tuple(checks), tuple(adjustments))


# ── Applying them ───────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Applied:
    """What :func:`apply_marks` changed."""

    checks: Mapping[str, cc.Record]
    accepted: tuple[str, ...]
    rejected: tuple[str, ...]
    report: Path
    config: Path | None
    correction: Path | None
    """``None`` in a project in manual mode, which has no YAML of the N.1."""


def report_path(root: Path, milestone: int) -> Path:
    return root / SPECS_DIR / f"hito-{milestone}" / REPORT


def apply_marks(
    root: Path, milestone: int, body: str, *, correction: bool = True
) -> Applied:
    """Apply the marks of ``body`` to the report, the N.1 and ``menairos.toml``.

    Everything is computed first and written last: with any problem
    (:class:`MarksError`) nothing is written. A ``relanzar`` needs the result
    that ``informe N --comprobacion Vk`` saved in this session. Without
    ``correction`` (a project in manual mode, whose closing follows the path of
    the H0) the YAML of the N.1 is neither written nor deleted (T-19).
    """
    path = report_path(root, milestone)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise MarksError([f"no existe «{path}»: no hay informe que marcar"]) from None
    report = read_report(text)
    marks = parse(
        body,
        {c.id: c.record for c in report.checks},
        {a.adjustment.id: a.adjustment.state for a in report.adjustments},
        {a.adjustment.id for a in report.adjustments if a.adjustment.pilot},
    )
    lines = list(report.lines)
    records: dict[str, cc.Record] = {c.id: c.record for c in report.checks}
    notes: dict[str, str | None] = {c.id: c.note for c in report.checks}
    problems: list[str] = []
    for check in report.checks:
        order = marks.checks.get(check.id)
        if order is None:
            continue
        if order == NEXT:
            records[check.id] = cc.Record(check.id, cc.FAIL, next_milestone=True)
        elif order == RERUN:
            command = check_command(check.text)
            saved = cc.result_path(root, milestone, check.id)
            if (
                command is None
                or not saved.is_file()
                or saved.stat().st_mtime <= path.stat().st_mtime
            ):
                problems.append(
                    f"{check.id}: falta su resultado de después del informe; ejecuta "
                    f"antes «menairos informe {milestone} --comprobacion {check.id}»"
                )
                continue
            outcome = cc.load(root, milestone, check.id, command)
            records[check.id] = cc.Record(check.id, outcome.result)
            notes[check.id] = outcome.note
        else:
            records[check.id] = cc.Record(check.id, order, by_pedro=True)
            notes[check.id] = None if order == cc.PASS else JUDGED
    accepted = [
        a.adjustment
        for a in report.adjustments
        if marks.adjustments.get(a.adjustment.id) and a.adjustment.state != ca.ACCEPTED
    ]
    config_path = root / "menairos.toml"
    new_config: str | None = None
    if accepted:
        try:
            old = config_path.read_text(encoding="utf-8")
            new_config = ca.apply(old, accepted)
        except (OSError, ca.AdjustmentError) as error:
            problems.append(f"menairos.toml: {error}")
    if problems:
        raise MarksError(problems)

    # The report, from the bottom up so that the line numbers hold.
    edits: list[tuple[int, int, list[str]]] = []
    for check in report.checks:
        record = records[check.id]
        if record == check.record and notes[check.id] == check.note:
            continue
        box = "x" if record.result == cc.PASS else " "
        block = [f"- [{box}] {check.text}", record.line()]
        if record.result != cc.PASS:
            block.append(f"{cc.INDENT}{_NOTE} {notes[check.id]}.")
        end = max(check.box, check.record_line, check.note_line or 0)
        edits.append((check.box, end, block))
    states: dict[str, str] = {}
    for item in report.adjustments:
        verdict = marks.adjustments.get(item.adjustment.id)
        if verdict is not None:
            state = ca.ACCEPTED if verdict else ca.REJECTED
        else:
            state = item.adjustment.state or ca.REJECTED
        states[item.adjustment.id] = state
        changed = replace(item.adjustment, state=state)
        if changed != item.adjustment:
            edits.append((item.line, item.line, [changed.line()]))
    for start, end, block in sorted(edits, reverse=True):
        lines[start : end + 1] = block
    document = None
    if correction:
        tasks = load_required(root, task_files.main_path(milestone), "tareas")
        failed = [closing_n1.Failed(c.id, c.text, records[c.id]) for c in report.checks]
        document = closing_n1.correction(milestone, tasks["tareas"], failed)

    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    if new_config is not None:
        config_path.write_text(new_config, encoding="utf-8", newline="\n")
    written = closing_n1.write(root, milestone, document) if correction else None
    return Applied(
        {k: v for k, v in records.items() if k in marks.checks},
        tuple(a.id for a in accepted),
        tuple(ident for ident, state in states.items() if state == ca.REJECTED),
        path,
        config_path if new_config is not None else None,
        written,
    )
