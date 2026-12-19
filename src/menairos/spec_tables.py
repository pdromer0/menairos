"""State tables of the specification documents: the cells that say nothing (E17).

A **state table** is a Markdown table whose first header starts with «Estado»: one
row per state and one column per event, with what happens in every cell (the fourth
rule of content, ``hito-2.md`` «Reglas de contenido»). A cell that is empty, or holds
only a dash, is a case nobody decided, so ``spec validar`` reports it with its line and
column. Tables that are not about states are not read, and neither is anything inside a
code block. The tool cannot tell that a table is *missing*: the reviewer looks for that.

This is the reading of a GitHub table, as far as the documents of the method need it:

* the header row is followed by a delimiter row (``| --- | --- |``) with as many cells;
* the body runs up to the first blank line, or the first line without a ``|``;
* cells are split at ``|`` unless it is written ``\\|``, and a row with fewer cells than
  the header has empty cells for the rest, as GitHub renders it.

Messages are in Spanish, because they are shown to the user.
"""

import re
from dataclasses import dataclass

from menairos import markdown

FIRST_HEADER = "Estado"
DASHES = frozenset({"-", "–", "—"})
"""What a cell holds when it only pretends to say something: a hyphen, en or em dash."""

_DELIMITER_CELL = re.compile(r":?-+:?")
_UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")


@dataclass(frozen=True)
class EmptyCell:
    """A cell of a state table that says nothing."""

    line: int
    column: int
    """From 1, counting the first cell of the row."""
    header: str
    """The header of its column, as written."""
    row: str
    """The first cell of its row (the state), as written."""
    anchor: str
    """The section the table is in (``""`` before the first heading)."""


def empty_cells(document: markdown.Document) -> list[EmptyCell]:
    """Every empty cell of every state table of ``document``, in document order."""
    found: list[EmptyCell] = []
    lines = document.lines
    index = 0
    while index < len(lines) - 1:
        head, delimiter = lines[index], lines[index + 1]
        header = None if head.in_code or delimiter.in_code else _cells(head.text)
        if header is None or not _is_delimiter(delimiter.text, len(header)):
            index += 1
            continue
        index += 2
        body: list[markdown.Line] = []
        while index < len(lines) and _is_row(lines[index]):
            body.append(lines[index])
            index += 1
        if markdown.visible_text(header[0]).startswith(FIRST_HEADER):
            anchor = _anchor(document, head.number)
            for row in body:
                found += _empty_in(row, header, anchor)
    return found


def _empty_in(row: markdown.Line, header: list[str], anchor: str) -> list[EmptyCell]:
    cells = _cells(row.text)
    if cells is None:  # only escaped bars: one cell, as GitHub shows it
        cells = [row.text.strip()]
    cells += [""] * (len(header) - len(cells))
    return [
        EmptyCell(
            row.number,
            column,
            markdown.visible_text(header[column - 1]),
            markdown.visible_text(cells[0]),
            anchor,
        )
        for column in range(1, len(header) + 1)
        if _says_nothing(cells[column - 1])
    ]


def _says_nothing(cell: str) -> bool:
    return not cell or cell in DASHES


def _cells(text: str) -> list[str] | None:
    """The cells of a table row, stripped; ``None`` if the line has no ``|``."""
    text = text.strip()
    parts = _UNESCAPED_PIPE.split(text)
    if len(parts) == 1:
        return None
    if text.startswith("|"):
        parts = parts[1:]
    if text.endswith("|") and not text.endswith("\\|"):
        parts = parts[:-1]
    return [part.strip() for part in parts]


def _is_delimiter(text: str, width: int) -> bool:
    cells = _cells(text)
    return (
        cells is not None
        and len(cells) == width
        and all(_DELIMITER_CELL.fullmatch(cell) for cell in cells)
    )


def _is_row(line: markdown.Line) -> bool:
    return not line.in_code and bool(line.text.strip()) and "|" in line.text


def _anchor(document: markdown.Document, line: int) -> str:
    before = [h.anchor for h in document.headings if h.line < line]
    return before[-1] if before else ""
