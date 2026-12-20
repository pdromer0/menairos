"""The report of ``/validar-spec``, format 2 (H2): model, reader and writer.

``docs/specs/revision-hito-N.md`` has two formats. The one from before the H2 is read by
:mod:`menairos.spec_review` and is never converted; this one is told from it by the line
``> **Formato:** 2`` in its header (:func:`is_format2`). ``diseno.md`` («Informe de
revisión de la especificación, formato 2») says what a finding holds and which states
it goes through; this module is how it is written::

   # Revisión del hito 2 — Título

   > **Formato:** 2. **Validaciones:** 2. **En curso:** no. **Actualizado:** 2026-12-19.

   ## Resumen            free text, kept as it is (the metrics of T-11 read it)
   ## De Pedro           de-pedro and aparcado, and the notices (see below)
   ## Resuelto           resuelto and descartado
   ## Sin resolver       abierto and sin-resolver

Each finding is a first-level list item, one field per line, and the writer keeps the
text of a finding as it was read until a change touches it::

    - **V2-R-13** · `docs/diseno.md` § Sección
      **Clase:** refuerza
      **Bloqueante:** B1
      **Qué pasa:** …
      **Cambio:** …
      **Opciones:**                     only for a finding of Pedro
      - **a)** Una opción. **Consecuencia:** lo que pasa
      **Recomendación:** a
      **Apoyo:** …
      **Depende de:** ninguno           or ids: V2-R-01, V2-R-02
      **Decidido por:** solucionador    pedro, or sin-decidir while it is open
      **Revisión completa:** no         only if the solucionador decided it
      **Mirar:** B3, sin revisión completa   what Pedro may want to revoke (see below)
      **Estado:** resuelto              descartado: motivo

«Resuelto» is written grouped by class, each group under a ``### clase`` heading (the
reader accepts it ungrouped too). What the solver decided carries ``**Mirar:**`` when
Pedro should look at it, in case he wants to revoke it: a B3, or a decision that no
complete review has seen since (:func:`look_at`).

A notice is a plain list item, not bold, only in De Pedro: «- V2-R-05 dependía de
V2-R-03, revocado» (``diseno.md``: what Pedro decided and depended on a revoked finding
stays as it is, and he is told). It goes before the findings and is read back as it was
written.

The id ``V4-R-13`` is the fourth validation of that milestone, finding 13. A new
validation goes in the same file with the next prefix, and nothing is deleted: its
decisions are precedent. ``Validaciones`` counts them even if one found nothing, and
``En curso`` says whether the last one is still running.
:mod:`menairos.spec_report_states` changes the states; :func:`blocking` says what
stops approving.

Messages are in Spanish, because they are shown to the user.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from menairos import markdown

FORMAT = 2
SUMMARY = "Resumen"
FOR_PEDRO = "De Pedro"
RESOLVED = "Resuelto"
UNRESOLVED = "Sin resolver"
SECTIONS = (SUMMARY, FOR_PEDRO, RESOLVED, UNRESOLVED)
"""The four sections, in order."""

OPEN = "abierto"
WITH_PEDRO = "de-pedro"
PARKED = "aparcado"
SOLVED = "resuelto"
DISCARDED = "descartado"
UNSOLVED = "sin-resolver"
STATES = (OPEN, WITH_PEDRO, PARKED, SOLVED, DISCARDED, UNSOLVED)
PENDING = (OPEN, WITH_PEDRO, PARKED)
"""States that stop approving and publishing, whatever the finding is."""
CLOSED = (SOLVED, DISCARDED)
SECTION_OF = {
    OPEN: UNRESOLVED,
    UNSOLVED: UNRESOLVED,
    WITH_PEDRO: FOR_PEDRO,
    PARKED: FOR_PEDRO,
    SOLVED: RESOLVED,
    DISCARDED: RESOLVED,
}
"""Where each state is written."""
_WHY_PENDING = {
    OPEN: "sigue abierto: el solucionador lo decide o va a Pedro",
    WITH_PEDRO: "espera la respuesta de Pedro",
    PARKED: "está aparcado: espera la respuesta a una pregunta de Pedro",
}

SOLVER = "solucionador"
PEDRO = "pedro"
UNDECIDED = "sin-decidir"
DECIDERS = (SOLVER, PEDRO)

SOLVER_CLASSES = (
    "ya-cubierto",
    "detalle",
    "refuerza",
    "contradiccion-interna",
    "jurisprudencia",
    "mejora",
)
PEDRO_CLASSES = (
    "contradice-pedro",
    "alcance-coste-autonomia",
    "riesgo",
    "opciones",
    "duda",
)
NO_CONVERGE = "no-converge"
"""Pedro decides it if the simplification touches a class of his; if not, the solver."""
CLASSES = (*SOLVER_CLASSES, *PEDRO_CLASSES, NO_CONVERGE)
"""The twelve classes of ``diseno.md``."""

NOT_A_BLOCKER = "no"
CASES = ("B1", "B2", "B3", "B4")
DATA_LOSS = "B3"
"""Data lost or a security risk: a ``sin-resolver`` one is always closed by Pedro."""
NONE_YET = "ninguno"
YES, NO = "sí", "no"
NONE = "Ninguno."

_NUMBER = r"(?:0[1-9]|[1-9][0-9]+)"
"""``01``…``99``, ``100``…: the number is written as :func:`finding_id` writes it."""
_BARE_ID = rf"V[1-9][0-9]*-R-{_NUMBER}"
_ID = rf"V(?P<v>[1-9][0-9]*)-R-(?P<n>{_NUMBER})"
_ID_ONLY = re.compile(_ID)
FINDING_ID = re.compile(_BARE_ID)
"""The id of a finding (``V2-R-07``), as the report writes it: use ``fullmatch``."""
ANOTHER = "otro hallazgo"
_NOTICE = re.compile(
    rf"[-*+][ \t]+(?P<id>{_BARE_ID})[ \t]+dependía de[ \t]+"
    rf"(?P<other>{_BARE_ID}|{ANOTHER}),[ \t]+revocado[ \t]*"
)
_ITEM = re.compile(r"[-*+][ \t]+(.*)")
_GROUP = re.compile(r"###[ \t]+(?P<kind>\S.*?)[ \t]*")
_HEAD = re.compile(
    rf"\*\*{_ID}\*\*[ \t]*·[ \t]*`(?P<document>[^`]+)`[ \t]*§[ \t]*(?P<section>.+)"
)
_FIELD = re.compile(r"\*\*(?P<label>[^*:]+):\*\*[ \t]*(?P<value>.*)")
_OPTION = re.compile(r"-[ \t]+\*\*(?P<letter>[a-z]\))\*\*[ \t]*(?P<text>.*)")
_CONSEQUENCE = "**Consecuencia:**"
_HEADER = re.compile(
    r">[ \t]*\*\*Formato:\*\*[ \t]*2\.[ \t]*\*\*Validaciones:\*\*[ \t]*(?P<n>[0-9]+)\."
    r"[ \t]*\*\*En curso:\*\*[ \t]*(?P<progress>sí|no)\.[ \t]*"
    r"\*\*Actualizado:\*\*[ \t]*(?P<day>[0-9]{4}-[0-9]{2}-[0-9]{2})\."
)
_FORMAT_LINE = re.compile(r">[ \t]*\*\*Formato:\*\*[ \t]*2\b")
_SHOWN = 50

L_CLASS = "Clase"
L_CASE = "Bloqueante"
L_PROBLEM = "Qué pasa"
L_CHANGE = "Cambio"
L_OPTIONS = "Opciones"
L_RECOMMENDATION = "Recomendación"
L_SUPPORT = "Apoyo"
L_DEPENDS = "Depende de"
L_DECIDED = "Decidido por"
L_SEEN = "Revisión completa"
L_LOOK = "Mirar"
L_STATE = "Estado"
REQUIRED = (
    L_CLASS,
    L_CASE,
    L_PROBLEM,
    L_CHANGE,
    L_SUPPORT,
    L_DEPENDS,
    L_DECIDED,
    L_STATE,
)
OPTIONAL = (L_OPTIONS, L_RECOMMENDATION, L_SEEN, L_LOOK)


@dataclass(frozen=True)
class Option:
    """One way out of a question for Pedro, and what it leads to."""

    letter: str
    """``a``, ``b``…: what Pedro answers with (``V4-R-13: b``)."""
    text: str
    consequence: str


@dataclass(frozen=True)
class Finding:
    """A finding of the report."""

    validation: int
    number: int
    document: str
    heading: str
    """The section of the document it is about, as written after «§»."""
    kind: str
    """One of :data:`CLASSES`."""
    case: str
    """``no``, or the case of the blocker: ``B1`` to ``B4``."""
    problem: str
    change: str
    support: str
    """What the class and the decision rest on."""
    depends_on: tuple[str, ...]
    decided_by: str
    """:data:`SOLVER` or :data:`PEDRO` if it is closed; :data:`UNDECIDED` if not."""
    state: str
    reason: str = ""
    """Why it was discarded."""
    seen: bool | None = None
    """For what the solver decided: whether a complete review has seen it since."""
    options: tuple[Option, ...] = ()
    recommendation: str = ""
    raw: tuple[str, ...] | None = None
    """Its lines as read; ``None`` for one that is new or changed."""

    @property
    def id(self) -> str:
        return finding_id(self.validation, self.number)

    @property
    def blocker(self) -> bool:
        return self.case != NOT_A_BLOCKER

    @property
    def of_pedro(self) -> bool:
        return self.kind in PEDRO_CLASSES

    @property
    def section(self) -> str:
        return SECTION_OF[self.state]


@dataclass(frozen=True)
class Report:
    """A report: its title and header, its summary, its findings in order and the
    notices of De Pedro."""

    title: str
    validations: int
    """How many validations the file holds; the last one is the highest prefix."""
    in_progress: bool
    updated: str
    summary: tuple[str, ...]
    findings: tuple[Finding, ...]
    notices: tuple[str, ...] = ()
    """«V2-R-05 dependía de V2-R-03, revocado»: Pedro decided it and what it rested
    on was revoked; written in De Pedro, without changing the finding."""

    def of(self, section: str) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.section == section)

    def find(self, wanted: str) -> Finding | None:
        return next((f for f in self.findings if f.id == wanted), None)

    def next_number(self, validation: int) -> int:
        """The number of the next finding of that validation: ids are never reused."""
        numbers = (f.number for f in self.findings if f.validation == validation)
        return max(numbers, default=0) + 1


def finding_id(validation: int, number: int) -> str:
    return f"V{validation}-R-{number:02d}"


def is_format2(text: str) -> bool:
    """Whether the report is of format 2: its header says so, before any section."""
    for line in text.removeprefix("﻿").splitlines():
        if line.startswith("## "):
            return False
        if _FORMAT_LINE.match(line):
            return True
    return False


def empty_report(title: str, today: date, validations: int = 0) -> Report:
    """A report with no findings, for ``validations`` validations already done."""
    return Report(
        title, validations, False, today.isoformat(), ("Sin datos todavía.",), ()
    )


# ── Reading ─────────────────────────────────────────────────────────────────


def parse(text: str, allowed: Sequence[str]) -> tuple[Report, list[str]]:
    """The report in ``text`` and every problem of its format, with its line.

    ``allowed`` are the documents a finding may name. The report is whatever could be
    read: with a problem, nobody should trust it.
    """
    document = markdown.parse(text)
    problems: list[str] = []
    sections = [h for h in document.headings if h.level == 2]
    names = [h.text for h in sections]
    if names != list(SECTIONS):
        wanted = ", ".join(f"«## {name}»" for name in SECTIONS)
        found = ", ".join(f"«## {name}»" for name in names) or "ninguna"
        problems.append(
            f"las secciones tienen que ser {wanted}, en ese orden y una vez; "
            f"hay {found}"
        )
    ends = [h.line - 1 for h in sections] + [len(document.lines)]
    title, validations, in_progress, day = _header(document.lines[: ends[0]], problems)
    summary: tuple[str, ...] = ()
    findings: list[Finding] = []
    notices: list[str] = []
    for heading, end in zip(sections, ends[1:], strict=True):
        body = document.lines[heading.line : end]
        if heading.text == SUMMARY:
            summary = _summary(body, problems)
        elif heading.text in SECTIONS:
            findings += _section(heading.text, body, problems, notices)
    _check_findings(findings, notices, validations, allowed, problems)
    report = Report(
        title, validations, in_progress, day, summary, tuple(findings), tuple(notices)
    )
    return report, problems


def _header(
    lines: Sequence[markdown.Line], problems: list[str]
) -> tuple[str, int, bool, str]:
    text = [line.text for line in lines if line.text.strip()]
    header = _HEADER.fullmatch(text[1]) if len(text) == 2 else None
    ok = len(text) == 2 and text[0].startswith("# ") and header is not None
    day = header["day"] if header else ""
    if ok and header is not None:
        try:
            date.fromisoformat(day)
        except ValueError:
            ok = False
    if not ok or header is None:
        problems.append(
            "antes de la primera sección van solo el título «# Revisión del hito N — "
            "…» y la línea «> **Formato:** 2. **Validaciones:** N. **En curso:** sí "
            "(o no). **Actualizado:** AAAA-MM-DD.»"
        )
        return (text[0].removeprefix("# ") if text else ""), 0, False, ""
    count = int(header["n"])
    if count < 1:
        problems.append("«Validaciones» tiene que ser 1 o más")
    return text[0].removeprefix("# ").strip(), count, header["progress"] == YES, day


def _summary(lines: Sequence[markdown.Line], problems: list[str]) -> tuple[str, ...]:
    written = [line.text.rstrip() for line in lines]
    while written and not written[-1]:
        written.pop()
    while written and not written[0]:
        written.pop(0)
    if not written:
        problems.append(f"«{SUMMARY}» está vacía: pon su texto")
    return tuple(written)


def _section(
    section: str,
    lines: Sequence[markdown.Line],
    problems: list[str],
    notices: list[str],
) -> list[Finding]:
    """The findings of one section; its notices go to ``notices`` (only De Pedro has
    them)."""
    blocks: list[tuple[int, list[markdown.Line]]] = []
    groups: dict[int, str] = {}
    """The class heading a block is under, by the number of its first line."""
    loose: list[tuple[int, str]] = []
    none = 0
    noticed = 0
    group = ""
    current: list[markdown.Line] | None = None
    for line in lines:
        notice = _NOTICE.fullmatch(line.text) if section == FOR_PEDRO else None
        heading = _GROUP.fullmatch(line.text) if section == RESOLVED else None
        if line.in_code:
            current = None
            loose.append((line.number, line.text))
        elif heading:
            current = None
            group = heading["kind"]
            if group not in CLASSES:
                problems.append(
                    f"«{section}», línea {line.number}: «{_shown(group)}» no es una "
                    "clase: cada grupo lleva el nombre de una de las doce"
                )
        elif notice:
            current = None
            noticed += 1
            notices.append(notice_text(notice["id"], notice["other"]))
            if blocks:
                problems.append(
                    f"«{section}», línea {line.number}: los avisos van antes de los "
                    "hallazgos"
                )
        elif _ITEM.fullmatch(line.text):
            current = [line]
            blocks.append((line.number, current))
            groups[line.number] = group
        elif not line.text.strip():
            current = None
        elif current is not None and line.text[0] in " \t":
            current.append(line)
        elif line.text.strip() == NONE:
            current = None
            none += 1
        else:
            current = None
            loose.append((line.number, line.text))
    for number, text in loose:
        problems.append(
            f"«{section}», línea {number}: sobra «{_shown(text)}»; solo hallazgos o "
            f"«{NONE}» (las líneas de un hallazgo van sangradas)"
        )
    if none > 1 or (none and (blocks or noticed)):
        problems.append(f"«{section}»: «{NONE}» solo va una vez y sin nada más al lado")
    if not none and not blocks and not noticed:
        problems.append(f"«{section}» está vacía: pon sus hallazgos o «{NONE}»")
    found: list[Finding] = []
    for number, block in blocks:
        item = _finding(block)
        if isinstance(item, str):
            problems.append(f"«{section}», línea {number}: {item}")
            continue
        if item.section != section:
            problems.append(
                f"«{section}», línea {number}: {item.id} está «{item.state}», que "
                f"va en «{item.section}»"
            )
        if groups[number] in CLASSES and item.kind != groups[number]:
            problems.append(
                f"«{section}», línea {number}: {item.id} es «{item.kind}» y está en "
                f"el grupo «{groups[number]}»"
            )
        found.append(item)
    return found


def _finding(block: Sequence[markdown.Line]) -> Finding | str:
    """The finding a list item holds, or why it is not one."""
    first = _ITEM.fullmatch(block[0].text)
    head = _HEAD.fullmatch(first[1].strip()) if first else None
    if head is None:
        return (
            f"«{_shown(block[0].text)}» no empieza como un hallazgo: "
            "«- **V1-R-01** · `documento` § sección»"
        )
    where = finding_id(int(head["v"]), int(head["n"]))
    fields, options, error = _fields(block[1:], where)
    if error:
        return error
    missing = [label for label in REQUIRED if label not in fields]
    if missing:
        listed = ", ".join(f"«**{label}:**»" for label in missing)
        return f"{where} no tiene {listed}"
    written = tuple(line.text.rstrip() for line in block)
    return _build(head, where, fields, options, written)


def _fields(
    lines: Sequence[markdown.Line], where: str
) -> tuple[dict[str, str], list[str], str]:
    """The fields of a finding by label, its option lines, and the first problem."""
    known = (*REQUIRED, *OPTIONAL)
    fields: dict[str, str] = {}
    options: list[str] = []
    current: str | None = None
    for line in lines:
        text = line.text.strip()
        field = _FIELD.fullmatch(text)
        if field and field["label"] in known:
            label = field["label"]
            if label in fields:
                return {}, [], f"{where} tiene dos «**{label}:**»"
            fields[label] = field["value"].strip()
            current = label
        elif field:
            return {}, [], f"{where}: «**{field['label']}:**» no es un campo"
        elif current == L_OPTIONS and text.startswith("-"):
            options.append(text)
        elif current == L_OPTIONS and options:
            options[-1] += " " + text
        elif current is not None:
            fields[current] = f"{fields[current]} {text}".strip()
        else:
            return {}, [], f"{where}: sobra «{_shown(text)}» antes de su primer campo"
    return fields, options, ""


def _build(
    head: re.Match[str],
    where: str,
    fields: dict[str, str],
    options: list[str],
    written: tuple[str, ...],
) -> Finding | str:
    for label in REQUIRED:
        if not fields[label]:
            return f"{where}: «**{label}:**» está vacío"
    kind, case = fields[L_CLASS], fields[L_CASE]
    if kind not in CLASSES:
        return f"{where}: «{_shown(kind)}» no es una clase: {', '.join(CLASSES)}"
    if case != NOT_A_BLOCKER and case not in CASES:
        return (
            f"{where}: «{_shown(case)}» no es un caso de bloqueante: "
            f"{NOT_A_BLOCKER} o {', '.join(CASES)}"
        )
    deciders = (*DECIDERS, UNDECIDED)
    decided = fields[L_DECIDED]
    if decided not in deciders:
        return (
            f"{where}: «{_shown(decided)}» no es quién lo decidió: "
            f"{', '.join(deciders)}"
        )
    state, reason = _state(fields[L_STATE], where)
    if reason is None:
        return state
    depends = _depends(fields[L_DEPENDS], where)
    if isinstance(depends, str):
        return depends
    seen = _seen(fields.get(L_SEEN), decided, where)
    if isinstance(seen, str):
        return seen
    if fields.get(L_OPTIONS) or (L_OPTIONS in fields and not options):
        return (
            f"{where}: «**{L_OPTIONS}:**» va sola en su línea, con sus opciones "
            "debajo, una por línea"
        )
    choices = _options(options, where)
    if isinstance(choices, str):
        return choices
    recommendation = fields.get(L_RECOMMENDATION, "")
    problem = _coherence(
        where, kind, state, decided, choices, recommendation, L_RECOMMENDATION in fields
    )
    if problem:
        return problem
    return Finding(
        int(head["v"]),
        int(head["n"]),
        head["document"],
        head["section"].strip(),
        kind,
        case,
        fields[L_PROBLEM],
        fields[L_CHANGE],
        fields[L_SUPPORT],
        depends,
        decided,
        state,
        reason,
        seen,
        choices,
        recommendation,
        written,
    )


def _state(text: str, where: str) -> tuple[str, str | None]:
    """(state, reason), or (the problem, ``None``)."""
    name, colon, reason = (part.strip() for part in text.partition(":"))
    if name not in STATES or (colon and name != DISCARDED):
        return (
            f"{where}: «{_shown(text)}» no es un estado: {', '.join(STATES[:-2])}, "
            f"{DISCARDED}: motivo o {UNSOLVED}"
        ), None
    if name == DISCARDED and not reason:
        return f"{where}: «{DISCARDED}» tiene que decir su motivo tras «:»", None
    return name, reason


def _depends(text: str, where: str) -> tuple[str, ...] | str:
    if text == NONE_YET:
        return ()
    wanted = tuple(part.strip() for part in text.split(","))
    for name in wanted:
        if not _ID_ONLY.fullmatch(name):
            return (
                f"{where}: «{_shown(name)}» no es un id en «**{L_DEPENDS}:**»; "
                f"pon «{NONE_YET}» o ids como V1-R-02, separados por comas"
            )
    return wanted


def _seen(text: str | None, decided: str, where: str) -> bool | None | str:
    if decided != SOLVER:
        if text is not None:
            return f"{where}: «**{L_SEEN}:**» solo va en lo que decidió el {SOLVER}"
        return None
    if text not in (YES, NO):
        return (
            f"{where}: lo que decidió el {SOLVER} tiene «**{L_SEEN}:** {YES}» o «{NO}»"
        )
    return text == YES


def _options(lines: Sequence[str], where: str) -> tuple[Option, ...] | str:
    found: list[Option] = []
    for text in lines:
        option = _OPTION.fullmatch(text)
        parts = option["text"].split(_CONSEQUENCE) if option else []
        if option is None or len(parts) != 2 or not all(p.strip() for p in parts):
            return (
                f"{where}: «{_shown(text)}» no es una opción: "
                f"«- **a)** Texto. {_CONSEQUENCE} lo que pasa»"
            )
        letter = option["letter"][0]
        if letter != chr(ord("a") + len(found)):
            return f"{where}: las opciones van como a), b), c)…, seguidas"
        found.append(Option(letter, parts[0].strip(), parts[1].strip()))
    return tuple(found)


def _coherence(
    where: str,
    kind: str,
    state: str,
    decided: str,
    options: tuple[Option, ...],
    recommendation: str,
    has_recommendation: bool,
) -> str:
    if (state in CLOSED) == (decided == UNDECIDED):
        return (
            f"{where}: «{state}» con «{decided}» no cuadra: lo que está "
            f"{SOLVED} o {DISCARDED} lo decidió {SOLVER} o {PEDRO}; lo demás, "
            f"{UNDECIDED}"
        )
    if kind in PEDRO_CLASSES and decided == SOLVER:
        return f"{where}: es de Pedro ({kind}) y no lo decide el {SOLVER}"
    if (kind in PEDRO_CLASSES or state == WITH_PEDRO) and not (
        options and has_recommendation
    ):
        # What waits for Pedro is his, whatever its class: he gets options to choose.
        whose = (
            "un hallazgo de Pedro" if kind in PEDRO_CLASSES else "lo que espera a Pedro"
        )
        return (
            f"{where}: {whose} ({kind}) lleva «**{L_OPTIONS}:**» y "
            f"«**{L_RECOMMENDATION}:**»"
        )
    if bool(options) != has_recommendation:
        return f"{where}: «**{L_OPTIONS}:**» y «**{L_RECOMMENDATION}:**» van juntas"
    if has_recommendation:
        letters = [option.letter for option in options]
        if len(options) < 2 or recommendation[:1] not in letters:
            return (
                f"{where}: lleva dos opciones o más y su «**{L_RECOMMENDATION}:**» "
                f"empieza por la letra de una de ellas ({', '.join(letters)})"
            )
    return ""


def options_problem(finding: Finding) -> str:
    """What is wrong with the options of ``finding`` for its state, or ``""``."""
    return _coherence(
        finding.id,
        finding.kind,
        finding.state,
        finding.decided_by,
        finding.options,
        finding.recommendation,
        bool(finding.recommendation),
    )


def notice_text(finding: str, revoked: str) -> str:
    """The notice that ``finding`` depended on ``revoked`` (an id or ``ANOTHER``)."""
    return f"{finding} dependía de {revoked}, revocado"


def _check_findings(
    findings: Sequence[Finding],
    notices: Sequence[str],
    validations: int,
    allowed: Sequence[str],
    problems: list[str],
) -> None:
    seen: set[str] = set()
    ids = {f.id for f in findings}
    for finding in findings:
        if finding.id in seen:
            problems.append(f"el id {finding.id} está repetido")
        seen.add(finding.id)
        if validations and finding.validation > validations:
            problems.append(
                f"{finding.id}: el informe dice {validations} validaciones y este "
                f"es de la {finding.validation}"
            )
        if finding.document not in allowed:
            listed = ", ".join(f"«{name}»" for name in allowed)
            problems.append(
                f"{finding.id}: «{finding.document}» no es uno de los documentos "
                f"revisados: {listed}"
            )
        for name in finding.depends_on:
            if name == finding.id:
                problems.append(f"{finding.id} depende de sí mismo")
            elif name not in ids:
                problems.append(f"{finding.id} depende de {name}, que no existe")
    decided = {f.id for f in findings if f.state in CLOSED and f.decided_by == PEDRO}
    for position, notice in enumerate(notices):
        name, _, other = notice.removesuffix(", revocado").partition(" dependía de ")
        if name not in decided:
            problems.append(
                f"el aviso «{notice}» nombra {name}, que no es un hallazgo que Pedro "
                "haya decidido: solo se avisa de lo suyo"
            )
        if other not in (ANOTHER, *ids) or other == name:
            problems.append(
                f"el aviso «{notice}» nombra {other}, que no existe o es el mismo "
                "hallazgo; pon el id del que se revocó o «otro hallazgo»"
            )
        if notice in notices[:position]:
            problems.append(f"el aviso «{notice}» está repetido")


# ── Writing ─────────────────────────────────────────────────────────────────


def render(report: Report) -> str:
    """The text of the file. Each finding keeps the lines it was read with."""
    day = report.updated
    progress = YES if report.in_progress else NO
    lines = [
        f"# {report.title}",
        "",
        f"> **Formato:** {FORMAT}. **Validaciones:** {report.validations}. "
        f"**En curso:** {progress}. **Actualizado:** {day}.",
    ]
    for section in SECTIONS:
        lines += ["", f"## {section}", ""]
        if section == SUMMARY:
            lines += report.summary or ("Sin datos todavía.",)
            continue
        found = report.of(section)
        notices = report.notices if section == FOR_PEDRO else ()
        if not found and not notices:
            lines.append(NONE)
        lines += (f"- {notice}" for notice in notices)
        if section == RESOLVED:
            lines += _grouped(found)
            continue
        for finding in found:
            lines += _written(finding)
    return "\n".join(lines) + "\n"


def _written(finding: Finding) -> list[str]:
    """Its lines as read, unless they lack a mark (:func:`look_at`) it has to carry or
    carry one it no longer needs."""
    raw = finding.raw
    if raw is not None and _has_mark(raw) == bool(look_at(finding)):
        return list(raw)
    return _lines(finding)


def _has_mark(raw: Sequence[str]) -> bool:
    return any(line.strip().startswith(f"**{L_LOOK}:**") for line in raw)


def _grouped(found: Sequence[Finding]) -> list[str]:
    """What is resolved, grouped by class in the order of :data:`CLASSES`."""
    lines: list[str] = []
    for kind in CLASSES:
        group = [f for f in found if f.kind == kind]
        if group:
            if lines:
                lines.append("")
            lines += [f"### {kind}", ""]
            for finding in group:
                lines += _written(finding)
    return lines


def look_at(finding: Finding) -> str:
    """What Pedro should look at in a finding the solver decided, to revoke it if he
    wants: a B3, and a decision no complete review has seen since. ``""`` if there is
    nothing to say (also for what Pedro decided)."""
    if finding.decided_by != SOLVER:
        return ""
    marks = [DATA_LOSS] if finding.case == DATA_LOSS else []
    if finding.seen is False:
        marks.append("sin revisión completa")
    return ", ".join(marks)


def _lines(finding: Finding) -> list[str]:
    def one(text: str) -> str:
        return " ".join(text.split())

    state = finding.state
    if state == DISCARDED:
        state = f"{DISCARDED}: {one(finding.reason)}"
    depends = ", ".join(finding.depends_on) or NONE_YET
    lines = [
        f"- **{finding.id}** · `{finding.document}` § {one(finding.heading)}",
        f"  **{L_CLASS}:** {finding.kind}",
        f"  **{L_CASE}:** {finding.case}",
        f"  **{L_PROBLEM}:** {one(finding.problem)}",
        f"  **{L_CHANGE}:** {one(finding.change)}",
    ]
    if finding.options:
        lines.append(f"  **{L_OPTIONS}:**")
        lines += [
            f"  - **{o.letter})** {one(o.text)} {_CONSEQUENCE} {one(o.consequence)}"
            for o in finding.options
        ]
        lines.append(f"  **{L_RECOMMENDATION}:** {one(finding.recommendation)}")
    lines += [
        f"  **{L_SUPPORT}:** {one(finding.support)}",
        f"  **{L_DEPENDS}:** {depends}",
        f"  **{L_DECIDED}:** {finding.decided_by}",
    ]
    if finding.seen is not None:
        lines.append(f"  **{L_SEEN}:** {YES if finding.seen else NO}")
    if look_at(finding):
        lines.append(f"  **{L_LOOK}:** {look_at(finding)}")
    lines.append(f"  **{L_STATE}:** {state}")
    return lines


# ── What stops approving ────────────────────────────────────────────────────


def blocking(report: Report) -> tuple[Finding, ...]:
    """The findings that stop ``spec aprobar``, ``spec publicar`` and E15.

    Any finding ``abierto``, ``de-pedro`` or ``aparcado`` does, and so does a
    blocker ``sin-resolver``; a ``sin-resolver`` improvement does not. A blocker
    ``sin-resolver`` of an earlier validation stops doing it once the last one has
    ended without blockers ``sin-resolver`` of its own, unless it is a B3: those are
    always closed by Pedro.
    """
    last = report.validations
    last_ended = not report.in_progress and not any(
        f.validation == last and f.blocker and f.state == UNSOLVED
        for f in report.findings
    )
    return tuple(
        f
        for f in report.findings
        if f.state in PENDING
        or (
            f.state == UNSOLVED
            and f.blocker
            and (f.case == DATA_LOSS or f.validation == last or not last_ended)
        )
    )


def reason(finding: Finding) -> str:
    """Why a blocking finding stops approving, for E15 and for ``spec aprobar``."""
    where = f"«{finding.document}» § {finding.heading}"
    if finding.state == UNSOLVED:
        who = "lo cierra Pedro" if finding.case == DATA_LOSS else "falta decidirlo"
        why = f"es un bloqueante {finding.case} sin resolver: {who}"
    else:
        why = _WHY_PENDING[finding.state]
    return f"el hallazgo {finding.id} ({where}) {why}"


def begin_problems(report: Report) -> list[str]:
    """Why a new validation cannot start in this report; empty if it can.

    The last one has to have ended, and nothing of Pedro's can be waiting: a question
    unanswered stays in the report, and the new validation starts after it.
    """
    problems: list[str] = []
    if report.in_progress:
        problems.append(
            f"la validación {report.validations} sigue en curso: acábala antes de "
            "empezar otra"
        )
    waiting = [f.id for f in report.findings if f.state in PENDING]
    if waiting:
        problems.append(
            f"quedan hallazgos pendientes ({', '.join(waiting)}): antes de otra "
            "validación, Pedro responde a los suyos y el bucle cierra los demás"
        )
    return problems


def _shown(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= _SHOWN else text[: _SHOWN - 1] + "…"
