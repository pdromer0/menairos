"""What Pedro marked in ``informe.md``, for ``menairos cierre --aprobar`` (6.3).

:func:`read_report` reads the text that :mod:`menairos.milestone_report` wrote
and Pedro marked: the version, the verdict of each marked decision, the checks
of «Validación funcional» and the lessons about the method. It is compared with
the marked decisions of the YAML files and with the checks of ``hito-N.md``, so
a report that no longer matches them is an error, and not a partial closing.

Every problem is a :class:`Finding` whose message says the line (6.7):

* C01: the version. * C02: the verdicts. * C03: the checks. * C04: the lessons.
* C05: a section that is missing or repeated.
* ``no-ejecutada``: a ✅ whose record says it did not run (R-05): the closing
  stops until Pedro relaunches it or judges it (T-19).

**Two paths** (T-19, ``automatic``). In the automatic closing (the ruleset
requires ``politica``) a ✅ is what its record says: ``[x]`` with ``pasa`` and
``[ ]`` with ``falla`` (also ``al siguiente hito`` or ``juzgada por Pedro``),
never ``[!]``; its N.1 is the YAML of the closing pull request, built from these
records (:attr:`ClosingReport.records`). In the path of the H0 (a project in
manual mode), a ✅ that fails is marked ``[!]`` with ``fallo: …`` by Pedro and
gives an issue of the H0, as before; one ``[ ]`` with ``falla · al siguiente
hito`` is valid too, with no issue: it goes to the next specification.

The reading is strict: text that no mark explains (a note under a ✅, a 👁
note without ``nota:``, a ``fallo:`` after a blank line) would be lost, so it is
an error too. A ✅ carries the record of its result under its box (T-18,
:mod:`menairos.closing_checks`); a result other than ``pasa`` is a ✅ that does
not pass, like its «No pasa: …» line. A 👁 marked ``[x]`` may carry a
``nota: …`` after its text, on its line or below and indented (#63): it stays
in the report, and the closing does nothing else with it. Lines in code and in
quotes are never marks: what other people write goes quoted.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from menairos import closing_checks as cc
from menairos import markdown
from menairos.milestone_report import (
    DECISION_LINES,
    LESSONS_HELP,
    LESSONS_SECTION,
    NO_LESSONS,
    PENDING,
    VERSION_LABEL,
)
from menairos.spec_validation import FUNCTIONAL_SECTION, Finding

DECISIONS_SECTION = "Decisiones marcadas"
ACCEPTED, TO_FIX, TO_ADR = "aceptada", "corregir", "elevar-a-adr"
VERDICTS = (ACCEPTED, TO_FIX, TO_ADR)

_SECTION = "## "
_VERDICT_LABEL = "Veredicto:"
_NOT_PASSING = "No pasa:"
_HEADING = re.compile(r"### (\S+)")
_VERSION = re.compile(
    r"v?((?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*))", re.ASCII
)
_ITEM = re.compile(r"- \[(.*?)\](?: (.*))?")
_LESSON = re.compile(r"- +(\S.*)")
_FAILURE = re.compile(r"[\s—–·.,;-]*fallo:\s*(\S.*)", re.IGNORECASE | re.DOTALL)
_NOTE = re.compile(r"[\s—–·.,;-]+nota:\s*(.*)", re.IGNORECASE | re.DOTALL)


@dataclass(frozen=True)
class Failure:
    """A check that does not work: its text in ``hito-N.md`` and what Pedro saw."""

    check: str
    seen: str


@dataclass(frozen=True)
class Recorded:
    """A ✅ with its record: its id, its text in ``hito-N.md`` and the record."""

    id: str
    check: str
    record: cc.Record


@dataclass(frozen=True)
class Note:
    """A 👁 that works, with a nuance: its text in ``hito-N.md`` and the note."""

    check: str
    text: str


@dataclass(frozen=True)
class Outlook:
    """What ``/crear-spec --siguiente`` needs of a closed milestone's report.

    ``version`` is empty while the milestone is not closed (``problems`` says why).
    ``to_fix`` are the decisions marked ``corregir`` and ``failures`` the text of
    each check marked ``[!]``. The lessons about the method are not read: they
    go to Menairos, not to the next milestone.
    """

    version: str = ""
    problems: tuple[str, ...] = ()
    to_fix: tuple[str, ...] = ()
    failures: tuple[str, ...] = ()


@dataclass(frozen=True)
class ClosingReport:
    """The marks of a report. Only complete and reliable if there are no errors."""

    version: str = ""
    verdicts: dict[str, str] = field(default_factory=dict[str, str])
    failures: tuple[Failure, ...] = ()
    lessons: tuple[str, ...] = ()
    errors: tuple[Finding, ...] = ()
    notes: tuple[Note, ...] = ()
    records: tuple[Recorded, ...] = ()
    """Every ✅ with a readable record, in order."""

    @property
    def ok(self) -> bool:
        """True if the report is complete."""
        return not self.errors


def read_report(
    text: str,
    file: str,
    decisions: Sequence[str],
    checks: Sequence[str],
    *,
    automatic: bool = False,
) -> ClosingReport:
    """Read the marks in ``text`` (the report ``file``).

    ``decisions`` are the ids of the marked decisions and ``checks`` the texts
    of the checks of ``hito-N.md``, in their order. ``automatic``: the closing
    of a project whose ruleset requires ``politica`` (see the module).
    """
    reader = _Reader(file, automatic)
    header, sections = reader.split(markdown.parse(text))
    version = reader.version(header)
    verdicts = reader.verdicts(sections.get(DECISIONS_SECTION, []), decisions)
    failures = reader.checks(sections.get(FUNCTIONAL_SECTION, []), checks)
    lessons = reader.lessons(sections.get(LESSONS_SECTION, []))
    return ClosingReport(
        version,
        verdicts,
        failures,
        lessons,
        tuple(reader.errors),
        tuple(reader.notes),
        tuple(reader.records),
    )


def read_outlook(text: str, file: str) -> Outlook:
    """The version, the ``corregir`` decisions and the ``[!]`` checks of ``text``.

    It does not compare the report with the YAML files or with ``hito-N.md``, as
    :func:`read_report` does: the milestone is already closed, and the next one
    only needs what Pedro marked. Lines in code and in quotes are never marks.
    """
    reader = _Reader(file)
    header, sections = reader.split(markdown.parse(text))
    version = reader.version(header)
    problems = tuple(e.message for e in reader.errors if e.code == "C01")
    return Outlook(
        version,
        problems,
        reader.to_fix(sections.get(DECISIONS_SECTION, [])),
        reader.failures(sections.get(FUNCTIONAL_SECTION, [])),
    )


type _Lines = list[markdown.Line]


@dataclass
class _Item:
    line: int
    mark: str
    parts: list[str]


class _Reader:
    def __init__(self, file: str, automatic: bool = False) -> None:
        self.file = file
        self.automatic = automatic
        self.errors: list[Finding] = []
        self.notes: list[Note] = []
        self.records: list[Recorded] = []

    def _error(self, code: str, message: str, line: int | None = None) -> None:
        where = f"línea {line}: " if line is not None else ""
        self.errors.append(Finding(code, f"{where}{message}", self.file, ""))

    def split(self, document: markdown.Document) -> tuple[_Lines, dict[str, _Lines]]:
        """The lines before the first section and those of each section."""
        header: _Lines = []
        sections: dict[str, _Lines] = {}
        current = header
        for line in document.lines:
            if not line.in_code and line.text.startswith(_SECTION):
                name = line.text.removeprefix(_SECTION).strip()
                if name in sections:
                    self._error(
                        "C05", f"la sección «{name}» está repetida", line.number
                    )
                current = sections.setdefault(name, [])
            else:
                current.append(line)
        for name in (DECISIONS_SECTION, FUNCTIONAL_SECTION, LESSONS_SECTION):
            if name not in sections:
                self._error(
                    "C05",
                    f"falta la sección «{name}»: regenera el informe con "
                    "«menairos informe»",
                )
        return header, sections

    def version(self, header: _Lines) -> str:
        """The version as ``X.Y.Z``, without the ``v``."""
        found = [
            line
            for line in header
            if not line.in_code and line.text.startswith(VERSION_LABEL)
        ]
        if len(found) != 1:
            problem = "falta" if not found else "está repetida"
            self._error(
                "C01", f"la línea «{VERSION_LABEL} X.Y.Z» {problem} en la cabecera"
            )
            return ""
        [line] = found
        value = line.text.removeprefix(VERSION_LABEL).strip()
        match = _VERSION.fullmatch(value)
        if match is not None:
            return match[1]
        if value in ("", PENDING):
            self._error("C01", "la versión sigue pendiente", line.number)
        else:
            self._error(
                "C01",
                f"«{value}» no es una versión X.Y.Z (sin prerelease ni ceros delante)",
                line.number,
            )
        return ""

    def to_fix(self, lines: _Lines) -> tuple[str, ...]:
        """The decisions whose first verdict is ``corregir``, in order."""
        found: list[str] = []
        answered: set[str] = set()
        current: str | None = None
        for line in lines:
            text = line.text.rstrip()
            if line.in_code:
                continue
            if heading := _HEADING.fullmatch(text):
                current = heading[1]
            elif text.startswith(_VERDICT_LABEL) and current is not None:
                if current not in answered:
                    answered.add(current)
                    if text.removeprefix(_VERDICT_LABEL).strip() == TO_FIX:
                        found.append(current)
        return tuple(found)

    def failures(self, lines: _Lines) -> tuple[str, ...]:
        """The text of each check marked ``[!]``, with its indented lines."""
        return tuple(
            " ".join(part for part in item.parts if part and not cc.is_record(part))
            for item in self._items(lines)
            if item.mark == "!"
        )

    def verdicts(self, lines: _Lines, decisions: Sequence[str]) -> dict[str, str]:
        """The verdict of each decision; each one exactly once."""
        wanted = set(decisions)
        found: dict[str, str] = {}
        headings: dict[str, int] = {}
        answered: set[str] = set()
        current: str | None = None
        was_code = False
        for line in lines:
            text = line.text.rstrip()
            starts_code = line.in_code and not was_code
            was_code = line.in_code
            if line.in_code:
                if starts_code and current is not None:
                    self._error(
                        "C02",
                        f"un bloque de código en «{current}»: quítalo (si no está "
                        "cerrado, oculta lo que sigue)",
                        line.number,
                    )
            elif heading := _HEADING.fullmatch(text):
                current = name = heading[1]
                if name in headings:
                    self._error("C02", f"«{name}» está repetida", line.number)
                elif name not in wanted:
                    self._error(
                        "C02",
                        f"«{name}» no es una decisión marcada de los YAML: "
                        "regenera el informe",
                        line.number,
                    )
                headings.setdefault(name, line.number)
            elif text.startswith(_VERDICT_LABEL):
                value = text.removeprefix(_VERDICT_LABEL).strip()
                if current is None:
                    self._error("C02", "un veredicto sin su decisión", line.number)
                    continue
                if current in answered:
                    self._error(
                        "C02", f"«{current}» tiene más de un veredicto", line.number
                    )
                    continue
                answered.add(current)
                if value in VERDICTS:
                    found[current] = value
                elif value == PENDING:
                    self._error(
                        "C02",
                        f"el veredicto de «{current}» sigue pendiente",
                        line.number,
                    )
                else:
                    self._error(
                        "C02",
                        f"«{value}» no es un veredicto de «{current}» (se admite: "
                        f"{', '.join(VERDICTS)})",
                        line.number,
                    )
            elif (
                current is not None
                and text
                and (current in answered or not text.startswith(DECISION_LINES))
            ):
                self._error(
                    "C02",
                    f"este texto junto al veredicto de «{current}» no llegaría a "
                    "ningún sitio: quítalo y, si hace falta, escríbelo después en "
                    "su issue",
                    line.number,
                )
        for name in decisions:
            if name not in headings:
                self._error(
                    "C02", f"falta la decisión marcada «{name}»: regenera el informe"
                )
            elif name not in answered:
                self._error(
                    "C02", f"«{name}» no tiene su línea de veredicto", headings[name]
                )
        return {name: found[name] for name in decisions if name in found}

    def checks(self, lines: _Lines, checks: Sequence[str]) -> tuple[Failure, ...]:
        """The checks with ``[!]``; every check must be marked."""
        repeated = sorted({text for text in checks if checks.count(text) > 1})
        for text in repeated:
            self._error("C03", f"la comprobación «{text}» está repetida en el hito")
        items = self._items(lines)
        if len(items) != len(checks):
            self._error(
                "C03",
                f"el informe tiene {len(items)} comprobaciones y el hito, "
                f"{len(checks)}: regenera el informe",
            )
            return ()
        failures: list[Failure] = []
        for item, expected in zip(items, checks, strict=True):
            failure = self._check(item, expected)
            if failure is not None:
                failures.append(failure)
        return tuple(failures)

    def _items(self, lines: _Lines) -> list[_Item]:
        items: list[_Item] = []
        is_open = False
        for line in lines:
            text = line.text.strip()
            match = None if line.in_code else _ITEM.fullmatch(line.text.rstrip())
            if match is not None:
                items.append(_Item(line.number, match[1], [(match[2] or "").strip()]))
                is_open = True
            elif not text:
                is_open = False
            elif is_open and not line.in_code and line.text[:1] in (" ", "\t"):
                items[-1].parts.append(text)
            elif items or line.in_code or line.text.startswith("-"):
                self._error(
                    "C03",
                    "este texto no es de ninguna comprobación: ponlo en su línea, "
                    "o debajo y con sangría",
                    line.number,
                )
        return items

    def _check(self, item: _Item, expected: str) -> Failure | None:
        automatic = expected.startswith("✅")
        first, *rest = item.parts
        failed = False
        record: cc.Record | None = None
        if automatic:
            records = [part for part in rest if cc.is_record(part)]
            if len(records) > 1:
                self._error("C03", "una ✅ con más de un registro", item.line)
            for part in records:
                try:
                    record = cc.read_record(part)
                except cc.BadRecord as error:
                    self._error("C03", f"registro no válido: {error}", item.line)
                    continue
                failed = failed or record.result != cc.PASS
            rest = [part for part in rest if not cc.is_record(part)]
            kept = [part for part in rest if not part.startswith(_NOT_PASSING)]
            failed, rest = failed or len(kept) < len(rest), kept
        if record is not None:
            self.records.append(Recorded(record.id, expected, record))
            if record.result == cc.NOT_RUN:
                self._error(
                    "no-ejecutada",
                    f"la comprobación {record.id} no se ejecutó: relánzala o júzgala "
                    f"(«{record.id}: relanzar», «{record.id}: pasa» o "
                    f"«{record.id}: falla») antes de cerrar",
                    item.line,
                )
                return None
        body = " ".join([first, *rest]).strip()
        if item.mark == "!":
            if self.automatic and automatic:
                self._error(
                    "C03",
                    "en el cierre automático una ✅ no se marca con [!]: su estado es "
                    "su registro (márcala en tu «Request changes»)",
                    item.line,
                )
                return None
            if body.startswith(expected):
                body = body.removeprefix(expected)
            elif not body.lower().startswith("fallo:"):
                self._changed(item, expected)
                return None
            seen = _FAILURE.fullmatch(body)
            if seen is None:
                self._error(
                    "C03", "un [!] tiene que decir qué falla: «fallo: …»", item.line
                )
                return None
            return Failure(expected, seen[1].strip())
        if item.mark not in (" ", "x", "X"):
            self._error(
                "C03",
                f"«[{item.mark}]» no es una casilla (se admite: [ ], [x] y [!])",
                item.line,
            )
        elif body != expected:
            self._noted(item, expected, body, automatic)
        elif automatic and self._recorded_failure(item, record):
            return None
        elif automatic and (item.mark == " " or failed):
            self._error(
                "C03",
                "una ✅ que no pasa: arréglala y regenera el informe, o cámbiala a "
                "[!] con «fallo: …»",
                item.line,
            )
        elif item.mark == " ":
            self._error("C03", "una 👁 sin marcar", item.line)
        return None

    def _recorded_failure(self, item: _Item, record: cc.Record | None) -> bool:
        """A ✅ ``[ ]`` that fails by its record and needs no ``[!]`` (T-19).

        In the automatic closing, any ``falla``; in the path of the H0, only one
        Pedro sent to the next milestone.
        """
        if item.mark != " " or record is None or record.result != cc.FAIL:
            return False
        return self.automatic or record.next_milestone

    def _noted(self, item: _Item, expected: str, body: str, automatic: bool) -> None:
        """A 👁 with its text and a ``nota: …`` after it; anything else changed it."""
        note = None
        if not automatic and body.startswith(expected):
            note = _NOTE.fullmatch(body.removeprefix(expected))
        if note is None:
            self._changed(item, expected)
        elif item.mark == " ":
            self._error("C03", "una 👁 sin marcar", item.line)
        elif not note[1].strip():
            self._error("C03", "una nota tiene que decir algo: «nota: …»", item.line)
        else:
            self.notes.append(Note(expected, note[1].strip()))

    def _changed(self, item: _Item, expected: str) -> None:
        self._error(
            "C03",
            f"no coincide con la comprobación del hito («{expected}»): deja su texto "
            "(lo que falla va detrás de [!], con «fallo: …»; un matiz de una 👁 "
            "marcada, detrás de [x], con «nota: …») o regenera el informe",
            item.line,
        )

    def lessons(self, lines: _Lines) -> tuple[str, ...]:
        """The items of the list, with their indented lines joined."""
        found: list[tuple[int, list[str]]] = []
        none_at: int | None = None
        is_open = False
        for line in lines:
            text = line.text.strip()
            if not text:
                is_open = False
            elif line.in_code:
                self._error("C04", "una lección no admite código", line.number)
            elif text == LESSONS_HELP:
                continue
            elif text == NO_LESSONS:
                none_at = line.number
            elif item := _LESSON.fullmatch(line.text.rstrip()):
                found.append((line.number, [item[1]]))
                is_open = True
            elif is_open and line.text[:1] in (" ", "\t"):
                found[-1][1].append(text)
            else:
                self._error(
                    "C04",
                    "cada lección es un elemento de lista («- …»)",
                    line.number,
                )
        if found and none_at is not None:
            self._error("C04", f"quita «{NO_LESSONS}»: hay lecciones", none_at)
        lessons: list[str] = []
        for number, parts in found:
            lesson = " ".join(parts)
            if lesson in lessons:
                self._error("C04", "una lección repetida", number)
            else:
                lessons.append(lesson)
        return tuple(lessons)
