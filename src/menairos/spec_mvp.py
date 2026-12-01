"""The inventory of an MVP and its decision holes (hito-0.md 4.2 and 4.5).

In MVP mode, ``inventario-mvp`` writes ``docs/inventario-mvp.md`` and every element
of it carries a hole for Pedro's decision. This module reads that document and
reports what is left undecided; ``menairos spec validar`` shows it as E14.

The format is fixed by T-16. The document has six sections (the ``##`` headings
of :data:`SECTIONS`). An **element** is a first-level list item of one of them, and
it ends with its hole::

    - **Registrar vasos** — apunta un vaso (`src/vasos.py`). **Decisión:** pendiente

The hole holds ``mantener``, ``cambiar: motivo`` or ``descartar: motivo``;
``pendiente`` (what the template writes) or anything else is a problem. Nested
items are part of their element and never elements, and neither are the items in
a code block or in an HTML comment. A section may have no element (a MVP with no
data), but a document with none at all is a problem.

Messages are in Spanish, because they are shown to the user.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from menairos import markdown

INVENTORY_FILE = "docs/inventario-mvp.md"
SECTIONS = (
    "Estructura",
    "Stack detectado",
    "Funcionalidades",
    "Datos",
    "Calidad",
    "Riesgos",
)
"""The sections of the template, in order."""
MARKER = "**Decisión:**"
PENDING = "pendiente"
KEEP = "mantener"
CHANGE = "cambiar"
DISCARD = "descartar"

_ITEM = re.compile(r"(?:[-*+]|[0-9]{1,9}[.)])(?:[ \t]+(.*))?")
_RULE = re.compile(r"([-*_])(?:[ \t]*\1){2,}[ \t]*")
"""A thematic break (``***``, ``- - -``): it looks like a list item and is not one."""
_NESTED = re.compile(r"[ \t]+(?:[-*+]|[0-9]{1,9}[.)])(?:[ \t]|$)")
_VALUE = re.compile(rf"({KEEP}|{CHANGE}|{DISCARD})(?::[ \t]*(.*))?", re.DOTALL)
_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
"""An HTML comment; one that is never closed runs to the end of the section."""
_SHOWN = 50


@dataclass(frozen=True)
class Element:
    """An element of the inventory: where it is and what its hole says."""

    section: str
    line: int
    text: str
    """Its text without the hole."""
    holes: tuple[str, ...]
    """What follows each ``**Decisión:**`` of the element (one, if it is right)."""


@dataclass(frozen=True)
class Problem:
    """Something wrong in the inventory; ``anchor`` is the section's, or ``""``."""

    message: str
    anchor: str = ""


def elements(document: markdown.Document) -> list[Element]:
    """The elements of the six sections, in document order."""
    found: list[Element] = []
    for heading in document.headings:
        if heading.text in SECTIONS:
            found += _section_elements(heading.text, document.section(heading))
    return sorted(found, key=lambda e: e.line)


def check(document: markdown.Document) -> list[Problem]:
    """The problems that keep the inventory from being decided (E14)."""
    problems: list[Problem] = []
    for name in SECTIONS:
        headings = [h for h in document.headings if h.text == name]
        if not headings:
            problems.append(Problem(f"falta la sección «{name}»"))
        for repeated in headings[1:]:
            message = (
                f"la sección «{name}» está repetida: líneas {headings[0].line} "
                f"y {repeated.line}"
            )
            problems.append(Problem(message, repeated.anchor))
    found = elements(document)
    anchors = {h.text: h.anchor for h in document.headings if h.text in SECTIONS}
    for element in found:
        problem = _problem(element)
        if problem:
            problems.append(Problem(problem, anchors[element.section]))
    if not found:
        problems.append(
            Problem(
                "el inventario no tiene ningún elemento: un punto de lista con su "
                f"hueco «{MARKER} pendiente» bajo cada sección"
            )
        )
    return problems


def _problem(element: Element) -> str | None:
    """Why the element is not decided, or ``None`` if it is."""
    where = f"el elemento «{_shown(element.text)}» (línea {element.line})"
    match element.holes:
        case ():
            return f"{where} no tiene su hueco «{MARKER}»"
        case (value,):
            pass
        case holes:
            return f"{where} tiene {len(holes)} huecos «{MARKER}»: solo uno"
    if not value or value == PENDING:
        return (
            f"{where} está sin decidir: mantener, cambiar: motivo o descartar: motivo"
        )
    found = _VALUE.fullmatch(value)
    if found is None:
        return (
            f"{where} tiene una decisión que no vale («{_shown(value)}»): "
            "mantener, cambiar: motivo o descartar: motivo"
        )
    if found[1] != KEEP and not (found[2] or "").strip():
        return f"{where} dice «{found[1]}» sin motivo: «{found[1]}: motivo»"
    return None


def _section_elements(section: str, lines: Sequence[markdown.Line]) -> list[Element]:
    found: list[Element] = []
    current: list[str] = []
    start = 0

    def close() -> None:
        if current:
            text = " ".join(part for part in current if part)
            before, *holes = text.split(MARKER)
            found.append(
                Element(section, start, before.strip(), tuple(h.strip() for h in holes))
            )
            current.clear()

    for line, text in zip(lines, _without_comments(lines), strict=False):
        if line.in_code:
            close()
            continue
        item = None if _RULE.fullmatch(text) else _ITEM.fullmatch(text)
        if item:
            close()
            start = line.number
            current.append((item[1] or "").strip())
        elif not text.strip() or text.lstrip().startswith("#"):
            close()
        elif current and not _NESTED.match(text):
            current.append(text.strip())
    close()
    return found


def _without_comments(lines: Sequence[markdown.Line]) -> list[str]:
    """The text of each line without HTML comments, which may span several lines.

    Code lines come out empty, so what looks like a comment in them is not one. A
    removed comment leaves its line breaks, so every text stays on its line.
    """
    text = "\n".join("" if line.in_code else line.text for line in lines)
    return _COMMENT.sub(lambda found: "\n" * found[0].count("\n"), text).split("\n")


def _shown(text: str) -> str:
    text = " ".join(markdown.visible_text(text).split())
    return text if len(text) <= _SHOWN else text[: _SHOWN - 1] + "…"
