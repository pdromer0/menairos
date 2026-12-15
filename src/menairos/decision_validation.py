"""``menairos decisiones validar``: check a milestone's decision files (hito-0.md 5.4).

:func:`validate_decisions` reads ``docs/specs/hito-N.tareas.yaml`` and the files
of ``docs/specs/hito-N/decisiones/`` under a root folder and returns a
:class:`DecisionReport` with the errors (D01–D05) and a summary: the decisions
of each file by ``decidido_por`` and the marked ones.

* D01: the file does not exist, cannot be read or breaks the ``decisiones`` schema.
* D02: the coherences of :func:`menairos.schemas.check_decisions`.
* D03: the name of the file is not the ``tarea`` it holds.
* D04: that task is not in the milestone's tasks file.
* D05: a plain (unquoted) value is followed by whitespace and a ``#``: YAML reads
  the rest of the line as a comment and drops it from the text. A decision file
  has no inline comments, so that is an error whatever comes after the ``#``
  (``x #72``, ``x # nota``, ``x #``). ``a#b`` and quoted values are fine.

A missing or invalid tasks file is a :class:`UsageError` (exit code 2 in the
CLI): without it the existence of the task cannot be checked, and
``spec validar`` is the command that explains what is wrong with it. A file
that breaks its schema has no summary, because its data is not reliable.
"""

import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from menairos import task_files
from menairos.schemas import check_decisions, format_path, is_marked, load_schema
from menairos.spec_validation import (
    SPECS_DIR,
    Finding,
    UsageError,
    latest_milestone,
    load_required,
    load_validated,
)

_SUFFIX = ".yaml"
# The line breaks that PyYAML counts for the marks of its nodes.
_LINE_BREAK = re.compile(r"\r\n|[\n\r\x85\u2028\u2029]")
_SHOWN = 40


@dataclass(frozen=True)
class FileSummary:
    """The decisions of one valid file: how many, by whom, and which are marked."""

    file: str
    task: str
    total: int
    by_pedro: int
    by_agent: int
    marked: tuple[str, ...]


@dataclass(frozen=True)
class DecisionReport:
    """The result of validating the decision files of a milestone."""

    milestone: int
    checked: int
    files: tuple[FileSummary, ...]
    errors: tuple[Finding, ...]

    @property
    def ok(self) -> bool:
        """True if there are no errors."""
        return not self.errors

    @property
    def total(self) -> int:
        """Decisions in the files that have a summary."""
        return sum(f.total for f in self.files)

    @property
    def by_pedro(self) -> int:
        """Decisions with ``decidido_por: pedro``."""
        return sum(f.by_pedro for f in self.files)

    @property
    def by_agent(self) -> int:
        """Decisions with ``decidido_por: agente``."""
        return sum(f.by_agent for f in self.files)

    @property
    def marked(self) -> tuple[str, ...]:
        """The ids of the marked decisions, file by file."""
        return tuple(m for f in self.files for m in f.marked)


@cache
def _task_id_pattern() -> str:
    """The pattern of a task id, taken from the ``decisiones`` schema."""
    return load_schema("decisiones")["$defs"]["id_tarea"]["pattern"]


def is_task_id(text: str) -> bool:
    """True if ``text`` is a task id as the schemas write it (``T-05``, ``T-104``)."""
    return re.fullmatch(_task_id_pattern(), text) is not None


def validate_decisions(
    root: Path, milestone: int | None = None, tasks: Sequence[str] = ()
) -> DecisionReport:
    """Validate the decision files of ``milestone`` (by default, the latest).

    With ``tasks``, only ``T-xx.yaml`` of each (repeats are ignored); without
    them, every ``*.yaml`` in the folder. A folder that does not exist has no
    files, which is not an error.
    """
    for task in tasks:
        if not is_task_id(task):
            raise UsageError(f"«{task}» no es el id de una tarea (T-05, T-104…)")
    if not root.is_dir():
        raise UsageError(f"la raíz «{root}» no existe o no es una carpeta")
    root = Path(os.path.normpath(root))
    if milestone is None:
        milestone = latest_milestone(root)
    tasks_file = f"{SPECS_DIR}/hito-{milestone}.tareas.yaml"
    document = load_required(root, tasks_file, "tareas")
    known = {task["id"] for task in document["tareas"]}
    # The tasks of the N.1 write their decisions in this folder too (T-19). A
    # file of the N.1 that cannot be read only leaves its tasks out: the report
    # of the closing rewrites it.
    try:
        known |= {task["id"] for task in task_files.all_tasks(root, milestone)}
    except UsageError:
        pass

    folder = f"{SPECS_DIR}/hito-{milestone}/decisiones"
    names = list(dict.fromkeys(f"{t}{_SUFFIX}" for t in tasks)) or _listed(root, folder)
    summaries: list[FileSummary] = []
    errors: list[Finding] = []
    checked = 0
    for name in names:
        file = f"{folder}/{name}"
        if tasks and not (root / file).is_file():
            message = "no existe el fichero de decisiones de esta tarea"
            errors.append(Finding("D01", message, file, ""))
            continue
        checked += 1
        summary, found = _check_file(root, file, known, tasks_file)
        errors += found
        if summary is not None:
            summaries.append(summary)
    return DecisionReport(milestone, checked, tuple(summaries), tuple(errors))


def _listed(root: Path, folder: str) -> list[str]:
    """Names of the ``*.yaml`` files of the folder, sorted; none if it is missing."""
    path = root / folder
    if not path.is_dir():
        return []
    try:
        return sorted(
            p.name for p in path.iterdir() if p.suffix == _SUFFIX and p.is_file()
        )
    except OSError as error:
        raise UsageError(f"no se puede leer «{folder}»: {error.strerror}") from None


def _check_file(
    root: Path, file: str, known: set[str], tasks_file: str
) -> tuple[FileSummary | None, list[Finding]]:
    """The summary of one existing file (if its schema holds) and its errors."""
    errors: list[Finding] = []
    document, valid = load_validated(root, file, "decisiones", "D01", errors)
    errors += _inline_comments(root, file)
    if not valid:
        return None, errors
    task: str = document["tarea"]
    errors += (
        Finding("D02", issue.message, file, issue.path)
        for issue in check_decisions(document)
    )
    stem = Path(file).stem
    if stem != task:
        message = (
            f"el fichero se llama «{stem}» pero su tarea es «{task}»: "
            f"debe llamarse «{task}{_SUFFIX}»"
        )
        errors.append(Finding("D03", message, file, "tarea"))
    if task not in known:
        message = f"la tarea «{task}» no está en «{tasks_file}»"
        errors.append(Finding("D04", message, file, "tarea"))
    decisions = document["decisiones"]
    summary = FileSummary(
        file=file,
        task=task,
        total=len(decisions),
        by_pedro=sum(d["decidido_por"] == "pedro" for d in decisions),
        by_agent=sum(d["decidido_por"] == "agente" for d in decisions),
        marked=tuple(d["id"] for d in decisions if is_marked(d)),
    )
    return summary, errors


def _inline_comments(root: Path, file: str) -> list[Finding]:
    """D05: the plain values that YAML cuts short because ``<space>#`` follows them.

    Reads the file again as nodes with their marks. Nothing is reported if the
    file cannot be read as YAML (``load_validated`` already says so). Quoted
    values, block scalars, keys, empty values and whole-line comments are fine.
    """
    try:
        text = (root / file).read_text(encoding="utf-8-sig")
        node = yaml.compose(text, Loader=yaml.SafeLoader)
    except OSError, ValueError, yaml.YAMLError, RecursionError:
        return []
    lines = _LINE_BREAK.split(text)
    found: list[Finding] = []
    _walk_plain(node, (), "", lines, file, found, set())
    return found


def _walk_plain(
    node: Any,
    path: tuple[str | int, ...],
    ident: str,
    lines: list[str],
    file: str,
    found: list[Finding],
    seen: set[int],
) -> None:
    """Visit the values and items under ``node``; ``ident`` is the decision's id.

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
                found.append(_inline_finding(file, path, ident, node, tail))
    elif isinstance(node, yaml.SequenceNode):
        for index, item in enumerate(node.value):
            if len(path) == 1 and path[0] == "decisiones":
                ident = _node_id(item)
            _walk_plain(item, (*path, index), ident, lines, file, found, seen)
    elif isinstance(node, yaml.MappingNode):
        for key, value in node.value:
            name = key.value if isinstance(key, yaml.ScalarNode) else "?"
            _walk_plain(value, (*path, name), ident, lines, file, found, seen)


def _node_id(node: Any) -> str:
    """The ``id`` of a decision node, or ``""`` if it has none as a plain text."""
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


def _inline_finding(
    file: str, path: tuple[str | int, ...], ident: str, node: yaml.ScalarNode, tail: str
) -> Finding:
    shown = tail if len(tail) <= _SHOWN else tail[:_SHOWN] + "…"
    where = f"línea {node.end_mark.line + 1}"
    if ident:
        where += f", decisión {ident}"
    message = (
        f"{where}: YAML toma «{shown}» por un comentario y lo quita del texto: "
        "pon el valor entre comillas"
    )
    return Finding("D05", message, file, format_path(path))
