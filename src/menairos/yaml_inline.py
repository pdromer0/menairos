"""Plain YAML values that ``<space>#`` cuts short: the check D05 and E16 share.

A plain (unquoted) value followed by whitespace and a ``#`` is read by YAML as the
value and a comment: the rest of the line is dropped from the text, whatever comes
after the ``#`` (``x #72``, ``x # nota``, ``x #``). ``a#b`` and quoted values are
fine. :func:`find` reads a file again as nodes with their marks and returns each
such value as an :class:`InlineComment`; the caller turns it into its own finding
(D05 in ``decisiones validar`` for the decision files, E16 in ``spec validar`` for
``hito-N.tareas.yaml``), with :func:`message`.

This module imports nothing from the validators, so both can import it.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

# The line breaks that PyYAML counts for the marks of its nodes.
_LINE_BREAK = re.compile(r"\r\n|[\n\r\x85  ]")
_SHOWN = 40


@dataclass(frozen=True)
class InlineComment:
    """A plain value cut short: where it is and what YAML took as a comment."""

    path: tuple[str | int, ...]
    ident: str
    """The ``id`` of the item of the list that holds the value, or ``""``."""
    line: int
    """1-based line of the ``#``."""
    tail: str
    """What YAML takes as a comment, from the ``#`` to the end of the line."""


def find(path: Path, list_key: str) -> list[InlineComment]:
    """The plain values of ``path`` that ``<space>#`` cuts short, in file order.

    ``list_key`` is the top-level key of the list whose items have an ``id``
    (``decisiones``, ``tareas``): the id of the item names each value found
    under it. Nothing is returned if the file cannot be read as YAML (the check
    that loads it already says so). Quoted values, block scalars, keys, empty
    values and whole-line comments are fine.
    """
    try:
        text = path.read_text(encoding="utf-8-sig")
        node = yaml.compose(text, Loader=yaml.SafeLoader)
    except OSError, ValueError, yaml.YAMLError, RecursionError:
        return []
    lines = _LINE_BREAK.split(text)
    found: list[InlineComment] = []
    _walk_plain(node, (), "", list_key, lines, found, set())
    return found


def message(hit: InlineComment, noun: str) -> str:
    """The error text: the line, the item (``noun`` then its id) and what is lost."""
    shown = hit.tail if len(hit.tail) <= _SHOWN else hit.tail[:_SHOWN] + "…"
    where = f"línea {hit.line}"
    if hit.ident:
        where += f", {noun} {hit.ident}"
    return (
        f"{where}: YAML toma «{shown}» por un comentario y lo quita del texto: "
        "pon el valor entre comillas"
    )


def _walk_plain(
    node: Any,
    path: tuple[str | int, ...],
    ident: str,
    list_key: str,
    lines: list[str],
    found: list[InlineComment],
    seen: set[int],
) -> None:
    """Visit the values and items under ``node``; ``ident`` is the item's id.

    A node reached again through an alias is visited once, so a recursive or
    exponentially aliased file ends and reports each value at its first place.
    """
    if id(node) in seen:
        return
    seen.add(id(node))
    if isinstance(node, yaml.ScalarNode):
        if node.style is None and node.value:
            tail = _comment_after(node, lines)
            if tail:
                found.append(InlineComment(path, ident, node.end_mark.line + 1, tail))
    elif isinstance(node, yaml.SequenceNode):
        for index, item in enumerate(node.value):
            if len(path) == 1 and path[0] == list_key:
                ident = _node_id(item)
            _walk_plain(item, (*path, index), ident, list_key, lines, found, seen)
    elif isinstance(node, yaml.MappingNode):
        for key, value in node.value:
            name = key.value if isinstance(key, yaml.ScalarNode) else "?"
            _walk_plain(value, (*path, name), ident, list_key, lines, found, seen)


def _node_id(node: Any) -> str:
    """The ``id`` of an item node, or ``""`` if it has none as a plain text."""
    if isinstance(node, yaml.MappingNode):
        for key, value in node.value:
            if (
                isinstance(key, yaml.ScalarNode)
                and key.value == "id"
                and isinstance(value, yaml.ScalarNode)
            ):
                return value.value
    return ""


def _comment_after(node: yaml.ScalarNode, lines: list[str]) -> str:
    """What YAML takes as a comment after the scalar: ``#…`` to the end of its line."""
    mark = node.end_mark
    rest = lines[mark.line][mark.column :]
    if rest[:1] in (" ", "\t") and rest.lstrip(" \t").startswith("#"):
        return rest.strip(" \t")
    return ""
