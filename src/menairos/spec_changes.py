"""The changes to ``producto.md`` and ``diseno.md`` as a diff (hito-2.md, T-10).

From the H2, a milestone that ``menairos spec siguiente`` opens writes what changes in
the product and the design apart, in ``docs/specs/cambios-hito-N.md``, and it is
merged when Pedro approves the specification (``diseno.md``, «Cambios como diff»)::

    ## C1 · Modificado

    - **Sección:** `docs/diseno.md#datos`
    - **Estado:** propuesto

    **Antes:**     the section as it is, heading included, in a fenced block
    **Después:**   the new section, heading included, in a fenced block

An ``Añadido`` has no «Antes» and may say ``- **Dentro de:** docs/…#ancla`` (it goes at
the end of that section; without it, at the end of the document); a ``Quitado`` has no
«Después». A change is written ``propuesto`` or ``fusionado``. A proposed change whose
«Antes» is not the text of its section any more is in conflict: that state is computed,
never written. The proposed changes are applied in order on the text in memory, so a
later one may target what an earlier one added; a merged one is history and is never
applied or checked against the documents again. :func:`merge_into` writes the merge all
or nothing.

Which milestones use the diff is in the state of ``/crear-spec`` (``diff_desde``,
:mod:`menairos.spec_state`): a milestone opened before keeps writing in the documents.

Messages are in Spanish, because they are shown to the user.
"""

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from menairos import markdown, spec_state, templates

SPECS_DIR = "docs/specs"
DOCUMENTS = ("docs/producto.md", "docs/diseno.md")
"""The only documents a diff changes."""
TEMPLATE = "cambios-hito-N.md"

ADDED = "Añadido"
MODIFIED = "Modificado"
REMOVED = "Quitado"
KINDS = (ADDED, MODIFIED, REMOVED)
PROPOSED = "propuesto"
MERGED = "fusionado"
CONFLICT = "conflicto"
"""Computed, never written: a proposed change whose «Antes» is not its section now."""

BEFORE = "Antes"
AFTER = "Después"
SECTION = "Sección"
STATE = "Estado"
INSIDE = "Dentro de"

_TITLE = re.compile(r"C([1-9][0-9]{0,3}) · (\S+)")
_FIELD = re.compile(r"- \*\*(Sección|Estado|Dentro de):\*\*(?:[ \t]+(.*))?")
_LABEL = re.compile(r"\*\*(Antes|Después):\*\*[ \t]*")
_FENCE_OPEN = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")
_TARGET = re.compile(r"(docs/[^#\s`]+)#([^#\s`]+)")
_BOM = chr(0xFEFF)
_TOP = 2
"""The level of the sections of a document (``##``): the title is the only ``#``."""


class ChangesError(Exception):
    """The diff cannot be merged; ``problems`` has one line each, in Spanish."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = tuple(problems)
        super().__init__("\n".join(self.problems))


@dataclass(frozen=True)
class Change:
    """One change of the file, as written."""

    id: str
    kind: str
    document: str
    anchor: str
    state: str
    inside: str
    """The anchor of the section an ``Añadido`` goes into, or ``""``."""
    before: tuple[str, ...] | None
    after: tuple[str, ...] | None
    path: str
    """Its place in the changes file: the anchor of its heading, with ``#``."""
    state_line: int
    """The line of its «Estado» in the changes file (from 1)."""

    @property
    def target(self) -> str:
        return f"{self.document}#{self.anchor}"


@dataclass(frozen=True)
class Problem:
    """Why the diff is not valid or cannot be merged; ``path`` is a place in the
    changes file (``#c1--modificado``, or ``""`` for the whole file)."""

    message: str
    path: str = ""


@dataclass(frozen=True)
class Target:
    """Where a proposed change goes, seen just before it is applied (after the
    changes before it): its document, the texts of the headings it touches (its
    section, the ones that contain it and, if it replaces or removes it, the ones
    inside) and the title and text of that section (for an addition, the one it
    goes into), if it exists."""

    change: str
    document: str
    headings: tuple[str, ...]
    title: str = ""
    text: str | None = None


@dataclass(frozen=True)
class Merge:
    """The documents as they would be with the proposed changes merged."""

    texts: Mapping[str, str]
    """Every document read: merged, or as it was if no change was applied to it."""
    changes_text: str
    """The changes file with the merged changes marked ``fusionado``."""
    merged: tuple[str, ...] = ()
    conflicts: tuple[str, ...] = ()
    problems: tuple[Problem, ...] = field(default=())
    targets: tuple[Target, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.problems


def changes_file(milestone: int) -> str:
    """The diff of ``milestone``, relative to the root."""
    return f"{SPECS_DIR}/cambios-hito-{milestone}.md"


def uses_diff(root: Path, milestone: int) -> bool:
    """Whether ``milestone`` writes its changes as a diff; :class:`StateError` if
    the state of ``/crear-spec`` cannot be read."""
    return spec_state.exists(root) and spec_state.read(root).uses_diff(milestone)


def create(
    root: Path, config: Mapping[str, object], milestone: int, today: date
) -> str | None:
    """Write the empty diff of ``milestone`` from its template, unless it exists;
    the file written. Raises :class:`ChangesError` if it cannot be written."""
    name = changes_file(milestone)
    target = root / name
    if target.exists() or target.is_symlink():
        return None
    shown = templates.values(
        config, {"fecha": today.isoformat(), "hito.numero": milestone}
    )
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            templates.render(TEMPLATE, shown), encoding="utf-8", newline="\n"
        )
    except OSError as error:
        raise ChangesError(
            [f"no se puede escribir «{name}»: {error.strerror}"]
        ) from None
    return name


# ── Reading the file ────────────────────────────────────────────────────────


def parse(text: str) -> tuple[tuple[Change, ...], list[Problem]]:
    """The changes of the file and every problem of its format."""
    document = markdown.parse(text)
    changes: list[Change] = []
    problems: list[Problem] = []
    seen: set[str] = set()
    for position, heading in enumerate(document.headings):
        path = f"#{heading.anchor}" if heading.anchor else ""
        if heading.level == 1 and position == 0:
            continue  # the title of the file
        if heading.level == 1:
            problems.append(
                Problem(
                    f"el encabezado «{heading.text}» (línea {heading.line}) es de "
                    "nivel 1: solo lo es el título del fichero, y un cambio va "
                    "con «##»",
                    path,
                )
            )
            continue
        if heading.level > 2:
            problems.append(
                Problem(
                    f"el encabezado «{heading.text}» (línea {heading.line}) está fuera "
                    "de un bloque de código: el texto de una sección va en su «Antes» "
                    "o su «Después»",
                    path,
                )
            )
            continue
        title = _TITLE.fullmatch(heading.text)
        if title is None or title[2] not in KINDS:
            problems.append(
                Problem(
                    f"«{heading.text}» (línea {heading.line}) no es un cambio: se "
                    "titula «C<n> · Añadido», «C<n> · Modificado» o «C<n> · Quitado»",
                    path,
                )
            )
            continue
        name = f"C{title[1]}"
        if name in seen:
            problems.append(Problem(f"{name} está repetido", path))
            continue
        seen.add(name)
        change, found = _change(name, title[2], path, document.section(heading))
        problems += [Problem(f"{name}: {message}", path) for message in found]
        if change is not None:
            changes.append(change)
    return tuple(changes), problems


def _change(
    name: str, kind: str, path: str, body: tuple[markdown.Line, ...]
) -> tuple[Change | None, list[str]]:
    fields: dict[str, tuple[str, int]] = {}
    blocks: dict[str, tuple[str, ...]] = {}
    problems: list[str] = []
    label: str | None = None
    index = 0
    while index < len(body):
        line = body[index]
        index += 1
        if line.in_code:
            opened = _FENCE_OPEN.fullmatch(line.text)
            fence = opened[1] if opened else "```"
            content: list[str] = []
            closed = False
            while index < len(body):
                text = body[index].text
                index += 1
                if _closes(text, fence):
                    closed = True
                    break
                content.append(text)
            if label is None:
                continue  # a code block of the prose: not part of the change
            if not closed:
                problems.append(f"el bloque de «{label}» no se cierra")
            if label in blocks:
                problems.append(f"«{label}» está repetido")
            blocks[label] = _trimmed(content)
            label = None
            continue
        found = _FIELD.fullmatch(line.text)
        marker = _LABEL.fullmatch(line.text)
        if label is not None and line.text.strip():
            problems.append(f"«{label}:» va seguido de su bloque de código")
            label = None
        if found:
            key, value = found[1], (found[2] or "").strip().strip("`").strip()
            if key in fields:
                problems.append(f"«{key}» está repetido")
            fields[key] = (value, line.number)
        elif marker:
            label = marker[1]
    if label is not None:
        problems.append(f"«{label}:» va seguido de su bloque de código")

    section, _ = fields.get(SECTION, ("", 0))
    state, state_line = fields.get(STATE, ("", 0))
    inside, _ = fields.get(INSIDE, ("", 0))
    target = _TARGET.fullmatch(section)
    if SECTION not in fields:
        problems.append(f"falta «{SECTION}» (- **{SECTION}:** docs/diseno.md#ancla)")
    elif target is None or target[1] not in DOCUMENTS:
        problems.append(
            f"«{SECTION}» es «{section}»: va un documento de {_listed()} y el ancla de "
            "la sección, como «docs/diseno.md#datos»"
        )
    if STATE not in fields:
        problems.append(f"falta «{STATE}» ({PROPOSED} o {MERGED})")
    elif state not in (PROPOSED, MERGED):
        problems.append(f"«{STATE}» es «{state}»: es {PROPOSED} o {MERGED}")
    anchor = target[2] if target else ""
    document = target[1] if target else ""
    inside_anchor = ""
    if INSIDE in fields:
        inner = _TARGET.fullmatch(inside)
        if kind != ADDED:
            problems.append(f"«{INSIDE}» solo va en un añadido")
        elif inner is None or (target is not None and inner[1] != document):
            problems.append(
                f"«{INSIDE}» es «{inside}»: va el ancla de una sección del mismo "
                f"documento, como «{document or 'docs/diseno.md'}#datos»"
            )
        else:
            inside_anchor = inner[2]
    wanted = {ADDED: (AFTER,), MODIFIED: (BEFORE, AFTER), REMOVED: (BEFORE,)}[kind]
    for block in (BEFORE, AFTER):
        if block in wanted and block not in blocks:
            problems.append(f"falta «{block}:» con su bloque de código")
        elif block not in wanted and block in blocks:
            problems.append(f"un {kind.lower()} no lleva «{block}»")
        elif block in blocks and _heading(blocks[block]) is None:
            problems.append(
                f"«{block}» empieza por el encabezado de la sección (#, ## …)"
            )
    after = blocks.get(AFTER)
    own = blocks.get(AFTER) if kind == ADDED else blocks.get(BEFORE)
    heading = _heading(own) if own is not None and target is not None else None
    if heading is not None and not _same_anchor(heading.anchor, anchor, kind):
        block = AFTER if kind == ADDED else BEFORE
        problems.append(
            f"el encabezado de «{block}» tiene el ancla «{heading.anchor}», y "
            f"«{SECTION}» dice «{anchor}»"
        )
    if problems:
        return None, problems
    change = Change(
        name,
        kind,
        document,
        anchor,
        state,
        inside_anchor,
        blocks.get(BEFORE),
        after,
        path,
        state_line,
    )
    return change, []


def _listed() -> str:
    return " o ".join(DOCUMENTS)


def _same_anchor(own: str, declared: str, kind: str) -> bool:
    """Whether a heading whose anchor alone is ``own`` can be the section
    ``declared``: the same anchor or, for an existing section, the one GitHub gives
    a repeated heading (``datos-1``)."""
    if own == declared:
        return True
    rest = declared.removeprefix(f"{own}-")
    return kind != ADDED and rest != declared and rest.isdecimal() and rest.isascii()


def _trimmed(lines: Sequence[str]) -> tuple[str, ...]:
    """``lines`` without the blank lines at both ends."""
    start, end = 0, len(lines)
    while start < end and not lines[start].strip():
        start += 1
    while end > start and not lines[end - 1].strip():
        end -= 1
    return tuple(lines[start:end])


def _heading(lines: Sequence[str]) -> markdown.Heading | None:
    """The heading on the first line of a block, if it has one."""
    if not lines:
        return None
    document = markdown.parse(lines[0])
    return document.headings[0] if document.headings else None


def _closes(line: str, fence: str) -> bool:
    """A closing fence: the same character, at least as long, and nothing after."""
    stripped = line.lstrip(" ")
    if len(line) - len(stripped) > 3:
        return False
    run = len(stripped) - len(stripped.lstrip(fence[0]))
    return run >= len(fence) and stripped[run:].strip(" \t") == ""


# ── Merging ─────────────────────────────────────────────────────────────────


@dataclass
class _Text:
    """A document as lines, with what is kept when it is written back."""

    lines: list[str]
    newline: str
    bom: str

    @classmethod
    def of(cls, text: str) -> _Text:
        bom = _BOM if text.startswith(_BOM) else ""
        newline = "\r\n" if "\r\n" in text else "\n"
        lines = re.split(r"\r\n|\r|\n", text.removeprefix(_BOM))
        if lines and lines[-1] == "":
            lines.pop()
        return cls(lines, newline, bom)

    def text(self) -> str:
        lines = list(self.lines)
        while lines and not lines[-1].strip():
            lines.pop()
        return self.bom + self.newline.join(lines) + self.newline

    def parsed(self) -> markdown.Document:
        return markdown.parse("\n".join(self.lines))


def merge(texts: Mapping[str, str], changes_text: str) -> Merge:
    """Apply the proposed changes of ``changes_text`` to ``texts`` (document → text),
    in order and in memory. With any problem the merge is not valid: only the
    changes without one are applied, and nothing may be written."""
    changes, found = parse(changes_text)
    problems = list(found)
    documents = {name: _Text.of(text) for name, text in texts.items()}
    merged: list[str] = []
    conflicts: list[str] = []
    targets: list[Target] = []
    applied: set[str] = set()
    for change in changes:
        if change.state != PROPOSED:
            continue
        current = documents.get(change.document)
        if current is None:
            problems.append(
                Problem(f"{change.id}: no existe «{change.document}»", change.path)
            )
            targets.append(Target(change.id, change.document, _own(change)))
            continue
        targets.append(_target(current, change))
        why, conflict = _apply(current, change)
        if why:
            problems.append(Problem(f"{change.id}: {why}", change.path))
            if conflict:
                conflicts.append(change.id)
        else:
            merged.append(change.id)
            applied.add(change.document)
    marked = _Text.of(changes_text)
    for change in changes:
        if change.id in merged:
            marked.lines[change.state_line - 1] = f"- **{STATE}:** {MERGED}"
    return Merge(
        {
            name: text.text() if name in applied else texts[name]
            for name, text in documents.items()
        },
        marked.text(),
        tuple(merged),
        tuple(conflicts),
        tuple(problems),
        tuple(targets),
    )


def _own(change: Change) -> tuple[str, ...]:
    """The text of the heading an addition brings, if it brings one."""
    heading = _heading(change.after) if change.kind == ADDED and change.after else None
    return (heading.text,) if heading is not None else ()


def _target(text: _Text, change: Change) -> Target:
    document = text.parsed()
    anchor = change.inside if change.kind == ADDED else change.anchor
    heading = document.find(anchor) if anchor else None
    if heading is None:
        return Target(change.id, change.document, _own(change))
    start = heading.line - 1
    end = start + 1 + len(document.section(heading))
    inner = () if change.kind == ADDED else _inner(document, heading, end)
    return Target(
        change.id,
        change.document,
        (*_own(change), *_chain(document, heading), *inner),
        heading.text,
        "\n".join(text.lines[start : _block_end(text.lines, start, end)]),
    )


def _inner(
    document: markdown.Document, heading: markdown.Heading, end: int
) -> tuple[str, ...]:
    """The texts of the headings inside the section of ``heading``."""
    return tuple(h.text for h in document.headings if heading.line < h.line <= end)


def states(texts: Mapping[str, str], changes_text: str) -> dict[str, str]:
    """The state of each change: ``propuesto``, ``conflicto`` or ``fusionado``."""
    changes, _ = parse(changes_text)
    result = merge(texts, changes_text)
    return {c.id: CONFLICT if c.id in result.conflicts else c.state for c in changes}


def _apply(text: _Text, change: Change) -> tuple[str, bool]:
    """Apply ``change`` to ``text`` in place; why it cannot be applied (``""`` if it
    was) and whether that is a conflict."""
    document = text.parsed()
    lines = text.lines
    if change.kind == ADDED:
        return _add(text, document, change), False
    heading = document.find(change.anchor)
    if heading is None:
        return (
            f"la sección de destino «{change.target}» no existe: si cambió de nombre "
            "o se quitó, pon al día el cambio",
            False,
        )
    start = heading.line - 1
    end = start + 1 + len(document.section(heading))
    block_end = _block_end(lines, start, end)
    if tuple(lines[start:block_end]) != change.before:
        return (
            f"está en conflicto: «{change.target}» ha cambiado desde que se escribió "
            f"su «{BEFORE}». Pon al día «{BEFORE}» (y «{AFTER}») con el texto de ahora",
            True,
        )
    if change.kind == REMOVED:
        text.lines = lines[:start] + lines[end:]
        return "", False
    assert change.after is not None
    new = _heading(change.after)
    assert new is not None
    if new.level != heading.level:
        return (
            f"el encabezado de «{AFTER}» es de nivel {new.level} y la sección es de "
            f"nivel {heading.level}: un modificado no cambia el nivel",
            False,
        )
    text.lines = lines[:start] + list(change.after) + lines[block_end:]
    return "", False


def _add(text: _Text, document: markdown.Document, change: Change) -> str:
    assert change.after is not None
    if document.find(change.anchor) is not None:
        return (
            f"la sección «{change.target}» ya existe: un añadido es una sección que "
            "todavía no está"
        )
    new = _heading(change.after)
    assert new is not None
    lines = text.lines
    at = _block_end(lines, 0, len(lines))
    if not change.inside and new.level != _TOP:
        return (
            f"el encabezado de «{AFTER}» es de nivel {new.level}: sin «{INSIDE}» va al "
            f"final del documento, con «{'#' * _TOP}»"
        )
    if change.inside:
        parent = document.find(change.inside)
        if parent is None:
            return f"«{INSIDE}» es «{change.document}#{change.inside}», que no existe"
        if new.level != parent.level + 1:
            return (
                f"el encabezado de «{AFTER}» es de nivel {new.level}: dentro de una "
                f"sección de nivel {parent.level} va uno de nivel {parent.level + 1}"
            )
        start = parent.line - 1
        at = _block_end(lines, start, start + 1 + len(document.section(parent)))
    tail = lines[at:]
    gap = [""] if tail and tail[0].strip() else []
    text.lines = lines[:at] + ["", *change.after, *gap] + tail
    return ""


def _block_end(lines: Sequence[str], start: int, end: int) -> int:
    """``end`` without the blank lines before it (never before ``start + 1``)."""
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return end


# ── On disk ─────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Checked:
    """What ``spec validar`` sees of the diff of a milestone."""

    uses: bool
    problems: tuple[Problem, ...] = ()
    merged: Mapping[str, str] | None = None
    """The documents as they would be merged, if the diff has no problem."""


def check(root: Path, milestone: int) -> Checked:
    """The diff of ``milestone``: its problems and, without them, the documents as
    they would be with it merged. A milestone without diff and without the file
    has nothing to check."""
    name = changes_file(milestone)
    present = (root / name).exists() or (root / name).is_symlink()
    try:
        uses = uses_diff(root, milestone)
    except spec_state.StateError as error:
        if not present:
            return Checked(False)
        return Checked(
            False,
            (
                Problem(
                    f"no se puede saber si el hito {milestone} usa el diff: {error}"
                ),
            ),
        )
    if not uses:
        if not present:
            return Checked(False)
        return Checked(
            False,
            (
                Problem(
                    f"el hito {milestone} empezó sin diff, y este fichero no se "
                    "fusionaría nunca: pasa sus cambios a producto.md y diseno.md y "
                    "bórralo"
                ),
            ),
        )
    if not present:
        return Checked(
            True,
            (
                Problem(
                    f"falta: el hito {milestone} escribe sus cambios a producto.md y "
                    "diseno.md como un diff, y lo vuelven a crear «menairos spec "
                    "siguiente» o «menairos spec fase reabrir»"
                ),
            ),
        )
    read = _read_all(root, milestone)
    if isinstance(read, Problem):
        return Checked(True, (read,))
    texts, changes_text = read
    result = merge(texts, changes_text)
    if result.problems:
        return Checked(True, result.problems)
    return Checked(True, (), result.texts)


def merge_into(
    root: Path, milestone: int, also: Mapping[str, str] | None = None
) -> tuple[str, ...]:
    """Merge the proposed changes of ``milestone`` into its documents, all or
    nothing; the ids merged (none if the milestone has no diff). If something is
    merged, the files of ``also`` (path → text) are written in the same step, so
    ``spec aprobar`` notes its approval with them or not at all. Raises
    :class:`ChangesError` if it cannot, with the documents as they were."""
    try:
        if not uses_diff(root, milestone):
            return ()
    except spec_state.StateError as error:
        raise ChangesError([str(error)]) from None
    read = _read_all(root, milestone)
    if isinstance(read, Problem):
        raise ChangesError([read.message])
    texts, changes_text = read
    result = merge(texts, changes_text)
    if result.problems:
        raise ChangesError([p.message for p in result.problems])
    if not result.merged:
        return ()
    files = {name: text for name, text in result.texts.items() if text != texts[name]}
    files[changes_file(milestone)] = result.changes_text
    write_all(root, {**files, **(also or {})})
    return result.merged


def pending(root: Path, milestone: int) -> tuple[str, ...]:
    """The ids of the changes of ``milestone`` still proposed (none without a diff
    or a file that can be read)."""
    try:
        text = (root / changes_file(milestone)).read_bytes().decode("utf-8")
    except OSError, UnicodeDecodeError:
        return ()
    changes, _ = parse(text)
    return tuple(c.id for c in changes if c.state == PROPOSED)


def touched(root: Path, milestone: int) -> list[tuple[str, tuple[str, ...]]]:
    """Where the proposed changes of ``milestone`` go: (document, the texts of the
    headings they touch, :class:`Target`), in order and each one after the changes
    before it. A section that cannot be found adds only what the change says of
    itself; an unreadable file, nothing."""
    return [(t.document, t.headings) for t in _targets(root, milestone)]


def sections(root: Path, milestone: int) -> list[tuple[str, str, str]]:
    """The sections the proposed changes of ``milestone`` go to: (document, title,
    text with its heading), in order, each one as the changes before it leave it.
    An addition gives the section it goes into, if it says one; a section that does
    not exist, nothing."""
    return [
        (t.document, t.title, t.text)
        for t in _targets(root, milestone)
        if t.text is not None
    ]


def _targets(root: Path, milestone: int) -> tuple[Target, ...]:
    read = _read_all(root, milestone)
    if isinstance(read, Problem):
        return ()
    texts, changes_text = read
    return merge(texts, changes_text).targets


def _chain(
    document: markdown.Document, heading: markdown.Heading | None
) -> tuple[str, ...]:
    """The texts of ``heading`` and of the headings that contain it."""
    if heading is None:
        return ()
    chain = [heading.text]
    level = heading.level
    for other in reversed(document.headings):
        if other.line < heading.line and other.level < level:
            chain.append(other.text)
            level = other.level
    return tuple(chain)


def _read_all(root: Path, milestone: int) -> tuple[dict[str, str], str] | Problem:
    """The two documents that exist and the changes file, or why they cannot be read."""
    texts: dict[str, str] = {}
    for name in (*DOCUMENTS, changes_file(milestone)):
        path = root / name
        if name in DOCUMENTS and not path.is_file():
            continue
        try:
            texts[name] = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            return Problem(f"«{name}» no está en UTF-8")
        except OSError as error:
            return Problem(f"no se puede leer «{name}»: {error.strerror}")
    changes_text = texts.pop(changes_file(milestone))
    return texts, changes_text


def write_all(root: Path, files: Mapping[str, str]) -> None:
    """Write every file or none: each one to a temporary first, then they replace
    the old ones; if a replacement fails, the ones already replaced go back."""
    previous: dict[Path, bytes | None] = {}
    replaced: list[Path] = []
    paths = [root / name for name in files]
    try:
        for path, text in zip(paths, files.values(), strict=True):
            previous[path] = path.read_bytes() if path.is_file() else None
            _temporary(path).write_bytes(text.encode("utf-8"))
        for path in paths:
            os.replace(_temporary(path), path)
            replaced.append(path)
    except BaseException as error:
        for path in reversed(replaced):
            before = previous[path]
            if before is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(before)
        for path in paths:
            _temporary(path).unlink(missing_ok=True)
        if isinstance(error, OSError):
            raise ChangesError(
                [
                    f"no se pudo fusionar el diff ({error.strerror or error}): los "
                    "documentos quedan como estaban"
                ]
            ) from None
        raise


def _temporary(path: Path) -> Path:
    return path.with_name(path.name + ".tmp")
