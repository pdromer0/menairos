"""Where Pedro's answers are recorded (hito-2.md, «Informe y respuestas»).

Each answer that was applied becomes a subsection of «Decisiones de Pedro» in
``hito-N.md``, with a heading that gives it an anchor::

    ### V4-R-13, respuesta de Pedro        (or «V4-R-12, revocación de Pedro»)

    2026-12-20. Sobre `docs/specs/hito-1.md` § Objetivo. Opción b) Empieza vacío.

and the link to it is added to ``especificacion`` of the tasks the finding is about:
those of ``hito-N.tareas.yaml`` named in its section, or the ones whose
``especificacion`` already links the section of the document it is about. Nothing is
written here: :func:`plan` gives the new text of each file, and the caller writes them
with the rest of the step, or none (:class:`RecordRefused` says why not).

Messages are in Spanish, because they are shown to the user.
"""

import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml

from menairos import markdown, spec_answers, spec_report, spec_review, spec_solver
from menairos.spec_answers import REVOKE

_TASK_LINE = re.compile(
    r"[ \t]*-[ \t]+id:[ \t]*[\"']?(?P<id>T-[0-9]+[a-z]?)[\"']?[ \t]*(?:#.*)?"
)
_KEY = re.compile(r"(?P<indent>[ \t]+)especificacion:[ \t]*(?P<rest>.*)")
_INLINE = re.compile(r"\[(?P<body>.*)\](?P<tail>[ \t]*(?:#.*)?)")
_ITEM = re.compile(r"(?P<lead>[ \t]*-[ \t]+)(?P<value>.*)")
_MAX_LEVEL = 6
SECTION = "## Decisiones de Pedro"
INTRO = "Respuestas de Pedro a los informes de revisión de la especificación."


class RecordRefused(Exception):
    """The answers cannot be recorded; ``problems`` has one line each."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = tuple(problems)
        super().__init__("\n".join(problems))


@dataclass(frozen=True)
class Entry:
    """One answer recorded: its heading, its link and the tasks it was linked in."""

    id: str
    heading: str
    link: str
    tasks: tuple[str, ...]
    """The tasks it is about, whether the link was added or was already there."""


@dataclass(frozen=True)
class Plan:
    """The new text of each file to write, from the root, and what it says."""

    files: tuple[tuple[str, str], ...]
    entries: tuple[Entry, ...]

    @property
    def unlinked(self) -> tuple[str, ...]:
        """The answers about no task: they are recorded but linked nowhere."""
        return tuple(e.id for e in self.entries if not e.tasks)


def decisions_file(milestone: int) -> str:
    return f"{spec_review.SPECS_DIR}/hito-{milestone}.md"


def tasks_file(milestone: int) -> str:
    return f"{spec_review.SPECS_DIR}/hito-{milestone}.tareas.yaml"


def heading_of(answer: spec_answers.Applied) -> str:
    what = "revocación" if answer.kind == REVOKE else "respuesta"
    return f"{answer.id}, {what} de Pedro"


def plan(
    root: Path,
    milestone: int,
    applied: Sequence[spec_answers.Applied],
    before: spec_report.Report,
    today: date,
) -> Plan:
    """What recording ``applied`` changes. A ``hito-N.md`` without «Decisiones de
    Pedro» gets the section, before its «Anexo» or at the end. Raises
    :class:`RecordRefused` without having written anything if a file cannot be read or
    a task cannot be edited."""
    name = decisions_file(milestone)
    text = _read(root / name)
    document = markdown.parse(text)
    heading = spec_solver.decisions_heading(document)
    eol = "\r\n" if "\r\n" in text else "\n"
    level = min(heading.level + 1, _MAX_LEVEL) if heading else 3
    block: list[str] = []
    for answer in applied:
        block += ["", f"{'#' * level} {heading_of(answer)}", ""]
        block.append(_body(answer, before, today))
    if heading is None:
        written = _insert_section(text, eol, document, block)
    else:
        written = _insert(text, eol, document, heading, block)
    anchors = _anchors(written, [heading_of(a) for a in applied])
    tasks_text = _read(root / tasks_file(milestone))
    task_ids = _task_links(tasks_text, milestone)
    entries: list[Entry] = []
    for answer in applied:
        link = f"hito-{milestone}.md#{anchors[heading_of(answer)]}"
        found = before.find(answer.id)
        about = (
            _tasks_about(root, milestone, found, task_ids) if found is not None else ()
        )
        for task in about:
            tasks_text = _add_link(tasks_text, task, link)
        entries.append(Entry(answer.id, heading_of(answer), link, about))
    files = [(name, written)]
    if tasks_text != _read(root / tasks_file(milestone)):
        files.append((tasks_file(milestone), tasks_text))
    return Plan(tuple(files), tuple(entries))


def _read(path: Path) -> str:
    try:
        # Bytes, so that the line endings the file has are kept.
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise RecordRefused([f"no se puede leer «{path.name}»: {error}"]) from None


def _body(answer: spec_answers.Applied, before: spec_report.Report, today: date) -> str:
    """One line: the day, what it is about and what Pedro decided."""
    found = before.find(answer.id)
    about = ""
    if found is not None:
        where = f"`{found.document}` § {' '.join(found.heading.split())}"
        about = f" Sobre {where}."
    if answer.kind == REVOKE:
        who = "del solucionador"
        if found is not None and found.decided_by == spec_report.PEDRO:
            who = "suya"
        what = f"Revoca la decisión {who} (estaba «{answer.before}»): {answer.text}"
    elif answer.kind == spec_answers.OPTION:
        what = f"Elige la {answer.decision}"
    else:
        what = f"Su respuesta: {answer.text}"
    return " ".join(f"{today.isoformat()}.{about} {what}".split())


def _insert(
    text: str,
    eol: str,
    document: markdown.Document,
    heading: markdown.Heading,
    block: Sequence[str],
) -> str:
    """``block`` at the end of the section of ``heading``, before the blank lines
    that precede the next heading."""
    lines = text.split(eol)
    last = heading.line + len(document.section(heading))
    position = min(last, len(lines)) - 1
    while position > heading.line - 1 and not lines[position].strip():
        position -= 1
    lines[position + 1 : position + 1] = list(block)
    return eol.join(lines)


def _insert_section(
    text: str, eol: str, document: markdown.Document, block: Sequence[str]
) -> str:
    """A new «Decisiones de Pedro» with ``block``: before «Anexo», or at the end."""
    lines = text.split(eol)
    section = [SECTION, "", INTRO, *block, ""]
    anexo = next(
        (h for h in document.headings if h.level == 2 and h.text == "Anexo"), None
    )
    if anexo is not None:
        position = anexo.line - 1
    else:
        position = len(lines) - 1 if lines and not lines[-1] else len(lines)
        section = ["", *section[:-1]]
    lines[position:position] = section
    return eol.join(lines)


def _anchors(text: str, headings: Sequence[str]) -> dict[str, str]:
    """The anchor of the last heading with each text: the one just written."""
    found = {h.text: h.anchor for h in markdown.parse(text).headings}
    return {name: found[name] for name in headings}


# ── Tasks ───────────────────────────────────────────────────────────────────


def _task_links(text: str, milestone: int) -> dict[str, tuple[str, ...]]:
    """Each task of ``hito-N.tareas.yaml`` with its ``especificacion`` links."""
    try:
        data = yaml.safe_load(text)
        tasks = data["tareas"]
        return {
            str(task["id"]): tuple(str(x) for x in task["especificacion"])
            for task in tasks
        }
    except (yaml.YAMLError, KeyError, TypeError) as error:
        raise RecordRefused(
            [f"no se puede leer «{tasks_file(milestone)}»: {error}"]
        ) from None


def _tasks_about(
    root: Path,
    milestone: int,
    finding: spec_report.Finding,
    tasks: dict[str, tuple[str, ...]],
) -> tuple[str, ...]:
    """The tasks a finding is about, in order."""
    if finding.document == tasks_file(milestone):
        name = finding.heading.strip()
        return (name,) if name in tasks else ()
    anchor = _anchor_of(root / finding.document, finding.heading)
    if not anchor:
        return ()
    base = spec_review.SPECS_DIR
    found: list[str] = []
    for task, links in tasks.items():
        for link in links:
            name, _, target = link.partition("#")
            path = os.path.normpath(f"{base}/{name}").replace(os.sep, "/")
            if path == finding.document and target == anchor:
                found.append(task)
                break
    return tuple(found)


def _anchor_of(path: Path, heading: str) -> str:
    """The anchor of the section ``heading`` names in ``path``; ``""`` if there is
    none (or it cannot be read)."""
    try:
        document = markdown.read(path)
    except OSError, UnicodeDecodeError:
        return ""
    wanted = " ".join(heading.split()).casefold()
    for found in document.headings:
        if " ".join(found.text.split()).casefold() == wanted:
            return found.anchor
    return ""


def _add_link(text: str, task: str, link: str) -> str:
    """``link`` at the end of ``especificacion`` of ``task``, once. Raises
    :class:`RecordRefused` if the list is written in a form not known."""
    eol = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(eol)
    starts = [n for n, line in enumerate(lines) if _TASK_LINE.fullmatch(line)]
    for position, start in enumerate(starts):
        found = _TASK_LINE.fullmatch(lines[start])
        if found is not None and found["id"] == task:
            end = starts[position + 1] if position + 1 < len(starts) else len(lines)
            return eol.join(_edit_block(lines, start, end, task, link))
    raise RecordRefused([f"no encuentro la tarea {task} en el YAML de tareas"])


def _has_link(text: str, link: str) -> bool:
    """Whether ``link`` is one of the links in ``text``, not just the start or the end
    of a longer one (``…#v4-r-13-respuesta-de-pedro`` and its repeat ``…-1``)."""
    return re.search(rf"(?<![\w#./-]){re.escape(link)}(?![\w-])", text) is not None


def _edit_block(
    lines: list[str], start: int, end: int, task: str, link: str
) -> list[str]:
    """The lines with ``link`` in the ``especificacion`` of the task at
    ``start``…``end``."""
    quoted = f'"{link}"'
    for number in range(start + 1, end):
        key = _KEY.fullmatch(lines[number])
        if key is None:
            continue
        rest = key["rest"]
        inline = _INLINE.fullmatch(rest)
        if inline:
            body = inline["body"]
            if _has_link(body, link):
                return lines
            joined = f"{body.rstrip()}, {quoted}" if body.strip() else quoted
            lines[number] = f"{key['indent']}especificacion: [{joined}]{inline['tail']}"
            return lines
        if rest.strip() and not rest.lstrip().startswith("#"):
            break
        last = number
        for after in range(number + 1, end):
            item = _ITEM.fullmatch(lines[after])
            if item is None:
                if lines[after].strip():
                    break
                continue
            if _has_link(item["value"], link):
                return lines
            last = after
        if last == number:
            break
        lead = _ITEM.fullmatch(lines[last])
        assert lead is not None
        lines.insert(last + 1, f"{lead['lead']}{quoted}")
        return lines
    raise RecordRefused(
        [
            f"no sé añadir el enlace a «especificacion» de {task}: déjala como "
            "una lista entre corchetes o con un elemento por línea"
        ]
    )
