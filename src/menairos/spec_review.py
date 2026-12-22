"""The report of ``/validar-spec``, ``docs/specs/revision-hito-N.md`` (hito-0.md 4.3).

The layer 2 reviewer only returns text; this module reads it, checks its format
and keeps the file. The report has the four sections of :data:`SECTIONS`, and
each one holds either findings or the line «Ninguno.», nothing else::

    - **R-01** · `docs/specs/hito-1.md` § Almacén — what is wrong.
      **Cambio:** what the reviewer proposes. **Estado:** abierto

Every line belongs to the header or to a section, so no finding can be skipped.
HTML comments are not read as such: they are text, and loose text is a problem.

A finding is a first-level list item (its lines may continue below). It says the
document and section it is about, which has to be one of the documents the
reviewer gets (:func:`documents`), and ends in its state: ``abierto``,
``resuelto`` or ``descartado: motivo``. Ids are ``R-01``, ``R-02``… and never
repeat. A reviewer only writes ``abierto``; the author changes the state later.

E15 of ``spec validar`` is :func:`open_blockers`, :func:`open_stops` and
:func:`read_report`: a blocker or a predicted stop (hito-1.md 4.4) still
``abierto`` stops publishing, and a report that cannot be read in full cannot be
trusted to have none open.

Messages are in Spanish, because they are shown to the user.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from menairos import markdown, spec_state

SPECS_DIR = "docs/specs"
BLOCKERS = "Bloqueantes"
STOPS = "Predicción de paradas"
"""Each stop is a question for Pedro: open, it blocks like a blocker."""
QUESTIONS = "Preguntas para Pedro"
"""What the reviewer asks Pedro: only he closes it, unless the solver finds it already
covered or answered by one of his decisions (#191)."""
SECTIONS = (BLOCKERS, "Mejoras", QUESTIONS, STOPS)
"""The sections of the report, in order."""

OPEN = "abierto"
SOLVED = "resuelto"
DISCARDED = "descartado"
NONE = "Ninguno."
LAST_ROUND = 2
_CHANGE = "**Cambio:**"
_STATE = "**Estado:**"

_ITEM = re.compile(r"[-*+][ \t]+(.*)")
_FINDING = re.compile(
    r"\*\*R-(?P<number>[0-9]{2,})\*\*[ \t]*·[ \t]*`(?P<document>[^`]+)`[ \t]*"
    r"§[ \t]*(?P<section>[^—]+?)[ \t]*—[ \t]*(?P<problem>.*)"
)
_ROUND = re.compile(r">[ \t]*\*\*Estado:\*\*.*\bronda ([0-9]+)\b.*")
_SHOWN = 50


@dataclass(frozen=True)
class Item:
    """A finding of the report."""

    section: str
    number: int
    document: str
    heading: str
    """The section of the document it is about, as written after «§»."""
    change: str
    """What follows «**Cambio:**»; in a stop, the question for Pedro."""
    state: str
    """``abierto``, ``resuelto`` or ``descartado: motivo``."""
    lines: tuple[str, ...]
    """Its lines as written, to keep them when a round is added."""
    problem: str = ""
    """What goes before «**Cambio:**»: what is wrong and what shows it."""

    @property
    def id(self) -> str:
        return finding_id(self.number)

    @property
    def open(self) -> bool:
        return self.state == OPEN

    @property
    def discarded(self) -> bool:
        return self.state.startswith(DISCARDED)


@dataclass(frozen=True)
class Review:
    """A report: its findings in document order and its round (0 if not written)."""

    items: tuple[Item, ...]
    round: int = 0

    @property
    def next_number(self) -> int:
        """The number of the next finding: ids are never reused."""
        return max((item.number for item in self.items), default=0) + 1

    def of(self, section: str) -> tuple[Item, ...]:
        return tuple(item for item in self.items if item.section == section)


def finding_id(number: int) -> str:
    return f"R-{number:02d}"


def report_file(milestone: int) -> str:
    """The path of the report, relative to the root."""
    return f"{SPECS_DIR}/revision-hito-{milestone}.md"


def documents(milestone: int, root: Path | None = None) -> tuple[str, ...]:
    """What the reviewer gets, and nothing else (hito-0.md 4.3, step 3).

    With ``root``, a milestone that writes its changes to ``producto.md`` and
    ``diseno.md`` as a diff adds its ``docs/specs/cambios-hito-N.md`` (hito-2.md
    «Cambios como diff»); a state that cannot be read adds nothing (``spec validar``
    says why).
    """
    names = (
        "docs/producto.md",
        "docs/diseno.md",
        "docs/hitos.md",
        f"{SPECS_DIR}/hito-{milestone}.md",
        f"{SPECS_DIR}/hito-{milestone}.tareas.yaml",
        "docs/abiertas.md",
    )
    if root is None or not _uses_diff(root, milestone):
        return names
    return (*names, changes_file(milestone))


def changes_file(milestone: int) -> str:
    """The diff of ``milestone`` (:mod:`menairos.spec_changes`), from the root."""
    return f"{SPECS_DIR}/cambios-hito-{milestone}.md"


def _uses_diff(root: Path, milestone: int) -> bool:
    try:
        return spec_state.exists(root) and spec_state.read(root).uses_diff(milestone)
    except spec_state.StateError:
        return False


def parse(
    text: str, allowed: Sequence[str], *, title: bool
) -> tuple[Review, list[str]]:
    """The findings of ``text`` and every problem of its format.

    With ``title`` the text is the report file, which starts with its title and
    its header with the round; without it, what a reviewer returned: only the
    four sections. ``allowed`` are the documents a finding may name.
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
    # A section runs up to the next «##», whatever other headings it holds: every
    # line is looked at.
    ends = [h.line - 1 for h in sections] + [len(document.lines)]
    number = _check_preamble(document.lines[: ends[0]], title, problems)
    items: list[Item] = []
    for heading, end in zip(sections, ends[1:], strict=True):
        body = document.lines[heading.line : end]
        items += _section(heading.text, body, problems)
    _check_items(items, allowed, problems)
    return Review(tuple(items), number), problems


def read_report(root: Path, milestone: int) -> tuple[Review, list[str]]:
    """The report of the milestone as it is on disk, with its problems.

    The file has to exist. In round 2 a finding may also be about the report of
    round 1, which is the file itself.
    """
    file = report_file(milestone)
    try:
        text = (root / file).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        return Review(()), ["no se puede leer: no está en UTF-8"]
    except OSError as error:
        return Review(()), [f"no se puede leer: {error.strerror}"]
    return parse(text, (*documents(milestone, root), file), title=True)


def open_blockers(review: Review) -> tuple[Item, ...]:
    """The blockers still ``abierto``: with one, the milestone is not published."""
    return tuple(item for item in review.of(BLOCKERS) if item.open)


def open_stops(review: Review) -> tuple[Item, ...]:
    """The predicted stops nobody has answered: they block publishing too."""
    return tuple(item for item in review.of(STOPS) if item.open)


def _check_preamble(
    lines: Sequence[markdown.Line], title: bool, problems: list[str]
) -> int:
    """What goes before the first section; returns the round of the header."""
    text = [line.text for line in lines if line.text.strip()]
    if not title:
        if text:
            problems.append(
                "sobra texto antes de la primera sección: devuelve solo las cuatro "
                f"secciones («{_shown(text[0])}»)"
            )
        return 0
    header = _ROUND.fullmatch(text[1]) if len(text) == 2 else None
    number = int(header[1]) if header else 0
    if not (1 <= number <= LAST_ROUND and text[0].startswith("# ")):
        problems.append(
            "antes de la primera sección van solo el título «# Revisión del hito N — "
            "…» y la línea «> **Estado:** fecha, ronda 1» (o ronda 2)"
        )
        return 0
    return number


def _section(
    section: str, lines: Sequence[markdown.Line], problems: list[str]
) -> list[Item]:
    """The findings of one section."""
    blocks: list[tuple[int, list[str], list[str]]] = []
    loose: list[tuple[int, str]] = []
    none = 0
    current: tuple[int, list[str], list[str]] | None = None
    for line in lines:
        number, text = line.number, line.text
        if line.in_code:
            current = None
            loose.append((number, line.text))
            continue
        item = _ITEM.fullmatch(text)
        if item:
            current = (number, [item[1].strip()], [line.text.rstrip()])
            blocks.append(current)
        elif not text.strip():
            current = None
        elif current is not None and text[0] in " \t":
            current[1].append(text.strip())
            current[2].append(line.text.rstrip())
        elif text.strip() == NONE:
            current = None
            none += 1
        else:
            current = None
            loose.append((number, text))
    for number, text in loose:
        problems.append(
            f"«{section}», línea {number}: sobra «{_shown(text)}»; solo hallazgos o "
            f"«{NONE}» (las líneas de un hallazgo van sangradas)"
        )
    if none > 1 or (none and blocks):
        problems.append(
            f"«{section}»: «{NONE}» solo va una vez y sin ningún hallazgo al lado"
        )
    if not none and not blocks:
        problems.append(f"«{section}» está vacía: pon sus hallazgos o «{NONE}»")
    found: list[Item] = []
    for number, parts, written in blocks:
        item = _finding(section, " ".join(parts), tuple(written))
        if isinstance(item, str):
            problems.append(f"«{section}», línea {number}: {item}")
        else:
            found.append(item)
    return found


def _finding(section: str, text: str, written: tuple[str, ...]) -> Item | str:
    """The finding an item holds, or why it is not one."""
    head = _FINDING.fullmatch(text)
    if head is None:
        return (
            f"«{_shown(text)}» no empieza como un hallazgo: "
            "«- **R-01** · `documento` § sección — problema»"
        )
    where = finding_id(int(head["number"]))
    rest = head["problem"]
    if rest.count(_CHANGE) != 1 or rest.count(_STATE) != 1:
        return (
            f"{where} tiene que llevar un «{_CHANGE}» y un «{_STATE}», una vez cada uno"
        )
    problem, after = rest.split(_CHANGE)
    if _STATE not in after:
        return f"{where}: «{_STATE}» va al final, después de «{_CHANGE}»"
    change, state = (part.strip() for part in after.split(_STATE))
    if not problem.strip():
        return f"{where} no dice qué pasa antes de «{_CHANGE}»"
    if not change:
        return f"{where} no propone ningún cambio tras «{_CHANGE}»"
    if state not in (OPEN, SOLVED):
        name, colon, reason = state.partition(":")
        if name != DISCARDED or not colon or not reason.strip():
            return (
                f"{where}: «{_shown(state)}» no es un estado: {OPEN}, {SOLVED} o "
                f"{DISCARDED}: motivo"
            )
    return Item(
        section,
        int(head["number"]),
        head["document"],
        head["section"],
        change,
        state,
        written,
        problem.strip(),
    )


def _check_items(
    items: Sequence[Item], allowed: Sequence[str], problems: list[str]
) -> None:
    seen: set[int] = set()
    for item in items:
        if item.number in seen:
            problems.append(f"el id {item.id} está repetido")
        seen.add(item.number)
        if item.document not in allowed:
            listed = ", ".join(f"«{name}»" for name in allowed)
            problems.append(
                f"{item.id}: «{item.document}» no es uno de los documentos revisados: "
                f"{listed}"
            )


def _shown(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= _SHOWN else text[: _SHOWN - 1] + "…"
