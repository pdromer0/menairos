"""``menairos spec validar``: check the specification of a milestone (hito-0.md 2.3).

:func:`validate_spec` reads ``menairos.toml``, ``docs/specs/hito-N.md`` and
``docs/specs/hito-N.tareas.yaml``, ``docs/abiertas.md`` and ``docs/decisiones/``
under a root folder and returns a :class:`Report` with the errors (E01–E18) and
warnings (A01–A07). A05 reads ``.menairos/estado-spec.toml``, if there is one.
E14 reads ``docs/inventario-mvp.md``, which only a project in MVP mode has, and
E15 ``docs/specs/revision-hito-N.md``, which only a reviewed milestone has.
E16 reads the tasks file as text: a plain value cut short by ``<space>#``.
E17 reads the state tables of ``producto.md``, ``diseno.md`` and ``hito-N.md``
(:mod:`menairos.spec_tables`). E18 reads ``docs/specs/cambios-hito-N.md``, the changes
to ``producto.md`` and ``diseno.md`` as a diff (:mod:`menairos.spec_changes`): in a
milestone that uses it, E09 and E17 read those two documents as they would be merged.

A missing input is a :class:`UsageError` (exit code 2 in the CLI); a file that
exists but cannot be read is an error of the check that needed it. If E01 or
E02 fail, E03–E09 are skipped, because they need valid data; E10–E12 do not
use the data and always run, like E16. E13 only needs ``menairos.toml``: it is skipped
when E01 fails. A01 and A02 look at the documents as written, before
:func:`menairos.schemas.apply_defaults`.
"""

import difflib
import os
import re
import tomllib
from collections import deque
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from menairos import (
    markdown,
    spec_changes,
    spec_mvp,
    spec_report,
    spec_report_files,
    spec_review,
    spec_state,
    spec_tables,
    stacks,
    yaml_inline,
)
from menairos.inert_keys import inert_keys
from menairos.models import MAX_EFFORT, OVER_MAX
from menairos.schemas import (
    DuplicateKeyError,
    SchemaName,
    apply_defaults,
    format_path,
    load_document,
    validate,
)

CONFIG_FILE = "menairos.toml"
SPECS_DIR = "docs/specs"
OPEN_QUESTIONS_FILE = "docs/abiertas.md"
ADR_DIR = "docs/decisiones"
STATE_TABLE_DOCUMENTS = ("docs/producto.md", "docs/diseno.md")
"""The documents whose state tables E17 reads, besides ``hito-N.md``."""

FUNCTIONAL_SECTION = "Validación funcional"
DATA_CHECKS = ("E03", "E04", "E05", "E06", "E07", "E08", "E09")
CONFIG_CHECKS = ("E13",)

_TASKS_FILE = re.compile(r"hito-(0|[1-9][0-9]*)\.tareas\.yaml")
_ADR_FILE = re.compile(r"[0-9]{4}-.*\.md")
_ADR_STACK_LINE = "- **Tipo:** stack"
_JUSTIFICATION = "**Justificación:**"
_LIST_ITEM = re.compile(r"[ \t]*(?:[-*+]|[0-9]{1,9}[.)])(?:[ \t]+(.*))?")
_CHECK_MARKS = ("✅", "👁")
_DASH = re.compile(r"\s—\s+")
_CODE_SPAN = re.compile(r"(`+)(.+?)\1")


class UsageError(Exception):
    """The command cannot run: a missing input or a wrong argument (exit 2)."""


@dataclass(frozen=True)
class Finding:
    """An error or warning of ``spec validar``.

    ``file`` is relative to the root, with ``/``. ``path`` is a data path
    (``tareas[3].depende_de[0]``) or, in Markdown, the anchor of the section
    (``#validación-funcional``); ``""`` is the whole file.
    """

    code: str
    message: str
    file: str
    path: str


@dataclass(frozen=True)
class Report:
    """The result of validating a milestone's specification."""

    milestone: int
    tasks_file: str
    errors: tuple[Finding, ...]
    warnings: tuple[Finding, ...]
    skipped: tuple[str, ...] = field(default=())

    @property
    def ok(self) -> bool:
        """True if there are no errors (warnings do not count)."""
        return not self.errors


def milestones_with_tasks(root: Path) -> list[int]:
    """Every N with a ``docs/specs/hito-N.tareas.yaml``, in order."""
    specs = root / SPECS_DIR
    try:
        names = [p.name for p in specs.iterdir()] if specs.is_dir() else []
    except OSError as error:
        raise UsageError(f"no se puede leer «{SPECS_DIR}»: {error.strerror}") from None
    return sorted(int(m[1]) for name in names if (m := _TASKS_FILE.fullmatch(name)))


def latest_milestone(root: Path) -> int:
    """The highest N with a ``docs/specs/hito-N.tareas.yaml``."""
    found = milestones_with_tasks(root)
    if not found:
        raise UsageError(
            f"no hay ningún {SPECS_DIR}/hito-N.tareas.yaml en «{root}»: "
            "indica la raíz del proyecto con --raiz"
        )
    return found[-1]


def validate_spec(root: Path, milestone: int | None = None) -> Report:
    """Validate the specification of ``milestone`` (by default, the latest)."""
    if not root.is_dir():
        raise UsageError(f"la raíz «{root}» no existe o no es una carpeta")
    root = Path(os.path.normpath(root))  # «docs/..» would not contain its own links
    if milestone is None:
        milestone = latest_milestone(root)
    tasks_file = f"{SPECS_DIR}/hito-{milestone}.tareas.yaml"
    spec_file = f"{SPECS_DIR}/hito-{milestone}.md"
    _require(root, [CONFIG_FILE, tasks_file, spec_file, OPEN_QUESTIONS_FILE], ADR_DIR)

    errors: list[Finding] = []
    warnings: list[Finding] = []
    config, config_ok = load_validated(root, CONFIG_FILE, "menairos", "E01", errors)
    tasks, tasks_ok = load_validated(root, tasks_file, "tareas", "E02", errors)
    if tasks_ok and tasks["hito"] != milestone:
        message = (
            f"el fichero es del hito {milestone} y «hito» dice {tasks['hito']}: "
            "el número del nombre y el del contenido deben coincidir"
        )
        errors.append(Finding("E02", message, tasks_file, "hito"))

    config_eff = apply_defaults("menairos", config) if config_ok else None
    tasks_eff = apply_defaults("tareas", tasks) if tasks_ok else None
    skipped: tuple[str, ...] = ()
    changes = spec_changes.check(root, milestone)
    merged = changes.merged or {}
    if tasks_eff is not None and config_ok:
        errors += _graph_checks(tasks_eff["tareas"], tasks_file)
        errors += _link_checks(root, tasks_eff["tareas"], tasks_file, merged)
    else:
        skipped = DATA_CHECKS
    errors += _inline_comments(root, tasks_file)
    errors += check_functional_section(root, spec_file)
    errors += _open_questions(root)
    errors += stack_adr(root)
    errors += _mvp_inventory(root)
    errors += _open_in_review(root, milestone)
    errors += _changes(changes, milestone)
    errors += _state_tables(root, milestone, merged)
    if config_eff is not None:
        errors += stack_templates(config_eff)
    else:
        skipped += CONFIG_CHECKS

    if tasks_ok:
        warnings += _motivo_without_critica(tasks["tareas"], tasks_file)
    if config_eff is not None:
        warnings += _config_coherence(config_eff)
        warnings += _effort_over_max(config_eff)
        warnings += _without_effect(config_eff, config.get("modulos", {}))
    if config_eff is not None and tasks_eff is not None:
        warnings += _area_with_parallelism(tasks["tareas"], config_eff, tasks_file)
        warnings += _codex_outside_manual(tasks_eff["tareas"], config_eff, tasks_file)
    warnings += _phases_to_review(root)

    return Report(
        milestone,
        tasks_file,
        tuple(_sorted(errors)),
        tuple(_sorted(warnings)),
        skipped,
    )


# ── Reading ─────────────────────────────────────────────────────────────────


def _require(root: Path, files: Sequence[str], folder: str) -> None:
    """Raise a UsageError naming every input that is missing."""
    missing = [f for f in files if not (root / f).is_file()]
    if not (root / folder).is_dir():
        missing.append(f"{folder}/")
    if missing:
        listed = ", ".join(f"«{m}»" for m in missing)
        raise UsageError(f"faltan ficheros del proyecto en «{root}»: {listed}")


def load_validated(
    root: Path, name: str, schema: SchemaName, code: str, errors: list[Finding]
) -> tuple[Any, bool]:
    """Load and validate a data file; return (document, valid).

    Each problem found (unreadable file or schema issue) is appended to
    ``errors`` as a :class:`Finding` with ``code``. Shared with
    ``decisiones validar``.
    """
    try:
        document = load_document(root / name)
    except (OSError, ValueError, yaml.YAMLError, RecursionError) as error:
        errors.append(Finding(code, _unreadable(error), name, ""))
        return None, False
    try:
        issues = validate(schema, document)
    except RecursionError:
        message = "no se puede validar: está anidado demasiado hondo"
        errors.append(Finding(code, message, name, ""))
        return None, False
    errors += (Finding(code, i.message, name, i.path) for i in issues)
    return document, not issues


def load_required(root: Path, name: str, schema: SchemaName) -> Any:
    """Load a data file that the command cannot do without.

    A missing or invalid file is a :class:`UsageError` that points to
    ``spec validar``. Shared by ``decisiones validar`` and ``contexto``.
    """
    if not (root / name).is_file():
        raise UsageError(f"falta «{name}» en «{root}»")
    problems: list[Finding] = []
    document, valid = load_validated(root, name, schema, "", problems)
    if not valid:
        raise UsageError(
            f"«{name}» no se puede usar ({problems[0].message}): "
            "ejecuta menairos spec validar"
        )
    return document


def _unreadable(error: BaseException) -> str:
    """Spanish message for a file that cannot be read; the detail is the parser's."""
    match error:
        case UnicodeDecodeError():
            return "no se puede leer: no está en UTF-8"
        case DuplicateKeyError():
            return f"no se puede leer el YAML: {error}"
        case yaml.MarkedYAMLError(problem_mark=mark) if mark is not None:
            where = f"línea {mark.line + 1}, columna {mark.column + 1}"
            return f"no se puede leer el YAML ({where}): {error.problem}"
        case yaml.YAMLError():
            return f"no se puede leer el YAML: {error}"
        case tomllib.TOMLDecodeError():
            return f"no se puede leer el TOML: {error}"
        case RecursionError():
            return "no se puede leer: está anidado demasiado hondo"
        case _:
            return f"no se puede leer: {error}"


def read_markdown(path: Path) -> markdown.Document | str:
    """The parsed document, or the reason it cannot be read (also ``contexto``)."""
    try:
        return markdown.read(path)
    except UnicodeDecodeError:
        return "no se puede leer: no está en UTF-8"
    except OSError as error:
        return f"no se puede leer: {error.strerror}"


def _sorted(findings: Iterable[Finding]) -> list[Finding]:
    """By code and file; within them, in the order found (document order)."""
    return sorted(findings, key=lambda f: (f.code, f.file))


# ── E03–E07: ids, branches and dependencies ─────────────────────────────────


def _graph_checks(tasks: Sequence[Mapping[str, Any]], file: str) -> list[Finding]:
    found: list[Finding] = []
    found += _repeated(tasks, "id", "E03", "el id «{}» está repetido", file)
    found += _repeated(tasks, "rama", "E04", "la rama «{}» está repetida", file)
    first_index = _first_index(tasks)
    for i, task in enumerate(tasks):
        for j, dep in enumerate(task["depende_de"]):
            at = format_path(("tareas", i, "depende_de", j))
            if dep == task["id"]:
                message = f"«{dep}» depende de sí misma"
                found.append(Finding("E06", message, file, at))
            elif dep not in first_index:
                message = f"la dependencia «{dep}» no es ninguna tarea del hito"
                found.append(Finding("E05", message, file, at))
    found += _cycles(tasks, first_index, file)
    return found


def _repeated(
    tasks: Sequence[Mapping[str, Any]], key: str, code: str, what: str, file: str
) -> Iterator[Finding]:
    seen: dict[str, int] = {}
    for i, task in enumerate(tasks):
        value = task[key]
        if value in seen:
            message = f"{what.format(value)}: ya se usó en tareas[{seen[value]}]"
            yield Finding(code, message, file, format_path(("tareas", i, key)))
        else:
            seen[value] = i


def _first_index(tasks: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    first: dict[str, int] = {}
    for i, task in enumerate(tasks):
        first.setdefault(task["id"], i)
    return first


def _cycles(
    tasks: Sequence[Mapping[str, Any]], first_index: Mapping[str, int], file: str
) -> Iterator[Finding]:
    """One E07 per strongly connected component with more than one task."""
    edges: dict[str, list[str]] = {tid: [] for tid in first_index}
    for task in tasks:
        out = edges[task["id"]]
        for dep in task["depende_de"]:
            if dep != task["id"] and dep in first_index and dep not in out:
                out.append(dep)
    components = [
        c for c in _strongly_connected(list(first_index), edges) if len(c) > 1
    ]
    components.sort(key=lambda c: min(first_index[t] for t in c))
    for component in components:
        members = sorted(component, key=first_index.__getitem__)
        cycle = _shortest_cycle(members[0], set(component), edges)
        message = "ciclo de dependencias: " + " → ".join(cycle)
        if len(members) > len(cycle) - 1:
            message += f"; dependen unas de otras {_join(members)}"
        start, step = cycle[0], cycle[1]
        i, j = next(
            (i, t["depende_de"].index(step))
            for i, t in enumerate(tasks)
            if t["id"] == start and step in t["depende_de"]
        )
        yield Finding("E07", message, file, format_path(("tareas", i, "depende_de", j)))


def _strongly_connected(
    nodes: Sequence[str], edges: Mapping[str, Sequence[str]]
) -> list[list[str]]:
    """Tarjan's algorithm, iterative, so 1000 tasks do not hit the recursion limit."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    components: list[list[str]] = []

    def visit(node: str) -> None:
        index[node] = low[node] = len(index)
        stack.append(node)
        on_stack.add(node)

    for root in nodes:
        if root in index:
            continue
        visit(root)
        work: list[tuple[str, Iterator[str]]] = [(root, iter(edges[root]))]
        while work:
            node, pending = work[-1]
            for nxt in pending:
                if nxt not in index:
                    visit(nxt)
                    work.append((nxt, iter(edges[nxt])))
                    break
                if nxt in on_stack:
                    low[node] = min(low[node], index[nxt])
            else:
                work.pop()
                if work:
                    parent = work[-1][0]
                    low[parent] = min(low[parent], low[node])
                if low[node] == index[node]:
                    component: list[str] = []
                    while True:
                        member = stack.pop()
                        on_stack.discard(member)
                        component.append(member)
                        if member == node:
                            break
                    components.append(component)
    return components


def _shortest_cycle(
    start: str, component: set[str], edges: Mapping[str, Sequence[str]]
) -> list[str]:
    """The shortest path from ``start`` back to itself inside its component (BFS)."""
    parent: dict[str, str] = {}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nxt in edges[node]:
            if nxt == start:
                path = [node]
                while path[-1] != start:
                    path.append(parent[path[-1]])
                return [*reversed(path), start]
            if nxt in component and nxt not in parent and nxt != start:
                parent[nxt] = node
                queue.append(nxt)
    raise AssertionError("a strongly connected component always has a cycle")


def _join(items: Sequence[str]) -> str:
    """«a, b y c»."""
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} y {items[-1]}"


# ── E08–E09: links of `especificacion` ──────────────────────────────────────


def _link_checks(
    root: Path,
    tasks: Sequence[Mapping[str, Any]],
    file: str,
    merged: Mapping[str, str],
) -> list[Finding]:
    """E08 and E09. ``merged`` has the documents as they would be with the diff of
    the milestone merged (path → text): a task can cite what the diff adds, and not
    what it removes."""
    base = (root / file).parent
    real_root = root.resolve()
    cache: dict[Path, markdown.Document | str] = {
        (root / name).resolve(): markdown.parse(text) for name, text in merged.items()
    }
    found: list[Finding] = []
    for i, task in enumerate(tasks):
        for j, link in enumerate(task["especificacion"]):
            at = format_path(("tareas", i, "especificacion", j))
            name, _, anchor = link.partition("#")
            problem = target_problem(root, real_root, base, name)
            if problem:
                found.append(Finding("E08", problem, file, at))
                continue
            if not anchor:
                continue
            target = (base / name).resolve()
            if target not in cache:
                cache[target] = read_markdown(target)
            document = cache[target]
            if isinstance(document, str):
                found.append(Finding("E09", f"«{name}»: {document}", file, at))
            elif anchor not in document.anchors:
                message = f"el ancla «#{anchor}» no existe en «{name}»"
                close = difflib.get_close_matches(anchor, sorted(document.anchors), 1)
                if close:
                    message += f"; la más parecida es «#{close[0]}»"
                found.append(Finding("E09", message, file, at))
    return found


def target_problem(root: Path, real_root: Path, base: Path, name: str) -> str | None:
    """Why ``name`` (relative to the YAML's folder) is not a valid link, if so.

    It keeps the links of ``especificacion`` inside the repository, also
    through a symbolic link. Shared with ``contexto``. ``root`` must be
    normalised, ``real_root`` resolved and ``base`` under ``root``.
    """
    lexical = Path(os.path.normpath(base / name))
    if not lexical.is_relative_to(root) or not lexical.resolve().is_relative_to(
        real_root
    ):
        return f"«{name}» apunta fuera del repo"
    if not lexical.is_file():
        shown = lexical.relative_to(root).as_posix()
        return f"el fichero «{name}» no existe (se busca en «{shown}»)"
    folder = root
    for part in lexical.relative_to(root).parts:
        try:
            names = os.listdir(folder)
        except OSError as error:
            return f"«{name}»: no se puede leer la carpeta: {error.strerror}"
        if part not in names:
            return (
                f"«{name}» no coincide en mayúsculas con el fichero del repo: "
                "GitHub distingue mayúsculas"
            )
        folder = folder / part
    return None


# ── E10–E12: Markdown documents ─────────────────────────────────────────────


def check_functional_section(root: Path, file: str) -> list[Finding]:
    """E10: one «Validación funcional» with ✅/👁 checks; each ✅ ends in its command.

    Also what ``menairos informe`` asks before it runs anything.
    """
    document = read_markdown(root / file)
    if isinstance(document, str):
        return [Finding("E10", document, file, "")]
    sections = [h for h in document.headings if h.text == FUNCTIONAL_SECTION]
    if not sections:
        message = (
            f"falta la sección «{FUNCTIONAL_SECTION}» (un encabezado con ese texto)"
        )
        return [Finding("E10", message, file, "")]
    heading = sections[0]
    at = f"#{heading.anchor}"
    found: list[Finding] = []
    for repeated in sections[1:]:
        message = (
            f"la sección «{FUNCTIONAL_SECTION}» está repetida: líneas "
            f"{heading.line} y {repeated.line}"
        )
        found.append(Finding("E10", message, file, f"#{repeated.anchor}"))
    checks = section_checks(document, heading)
    if not checks:
        message = (
            f"la sección «{FUNCTIONAL_SECTION}» (línea {heading.line}) no tiene "
            "ninguna comprobación: un elemento de lista que empiece por ✅ o 👁"
        )
        found.append(Finding("E10", message, file, at))
    for line, text in checks:
        if text.startswith("✅") and check_command(text) is None:
            message = (
                f"la comprobación ✅ de la línea {line} no termina con su orden: "
                "« — `orden`» (6.2)"
            )
            found.append(Finding("E10", message, file, at))
    return found


def section_checks(
    document: markdown.Document, heading: markdown.Heading
) -> list[tuple[int, str]]:
    """(line, text) of each ✅ or 👁 check under ``heading``, in order."""
    return [
        (line, text)
        for line, text in list_items(document.section(heading))
        if text.startswith(_CHECK_MARKS)
    ]


def list_items(lines: Sequence[markdown.Line]) -> Iterator[tuple[int, str]]:
    """(line, text) of each list item, its continuation lines joined with spaces."""
    current: list[str] = []
    start = 0
    for line in lines:
        item = None if line.in_code else _LIST_ITEM.fullmatch(line.text)
        ends = (
            line.in_code or not line.text.strip() or line.text.lstrip().startswith("#")
        )
        if current and (item or ends):
            yield start, " ".join(current)
            current = []
        if item:
            start, current = line.number, [(item[1] or "").strip()]
        elif current:
            current.append(line.text.strip())
    if current:
        yield start, " ".join(current)


def check_command(text: str) -> str | None:
    """The command a ✅ check ends with, or ``None`` if it has none.

    The item ends in « — » and a single non-empty code span (any « — » may be
    it); the command is that span's text without the spaces around it. E10 and
    ``menairos informe`` read it with this one function.
    """
    text = text.rstrip(" \t")
    for dash in _DASH.finditer(text):
        span = _CODE_SPAN.fullmatch(text, dash.end())
        if span is None:
            continue
        ticks, code = span[1], span[2]
        inner = re.search(rf"(?<!`)`{{{len(ticks)}}}(?!`)", code)
        if code.strip() and inner is None:
            return code.strip()
    return None


def _open_questions(root: Path) -> list[Finding]:
    """E11: each ``###`` point of abiertas.md has a **Justificación:** with text."""
    file = OPEN_QUESTIONS_FILE
    document = read_markdown(root / file)
    if isinstance(document, str):
        return [Finding("E11", document, file, "")]
    found: list[Finding] = []
    for heading in document.headings:
        if heading.level != 3:
            continue
        if not any(_is_justification(line) for line in document.section(heading)):
            message = (
                f"el punto «{heading.text}» (línea {heading.line}) no tiene una línea "
                f"«{_JUSTIFICATION}» con texto"
            )
            path = f"#{heading.anchor}" if heading.anchor else ""
            found.append(Finding("E11", message, file, path))
    return found


def _is_justification(line: markdown.Line) -> bool:
    text = line.text.lstrip(" ")
    return (
        not line.in_code
        and text.startswith(_JUSTIFICATION)
        and bool(text.removeprefix(_JUSTIFICATION).strip())
    )


def stack_adr(root: Path) -> list[Finding]:
    """E12: at least one ADR (``NNNN-*.md``) with the line ``- **Tipo:** stack``."""
    folder = root / ADR_DIR
    found: list[Finding] = []
    has_stack = False
    try:
        paths = sorted(folder.iterdir())
    except OSError as error:
        message = f"no se puede leer la carpeta: {error.strerror}"
        return [Finding("E12", message, f"{ADR_DIR}/", "")]
    for path in paths:
        if not (_ADR_FILE.fullmatch(path.name) and path.is_file()):
            continue
        document = read_markdown(path)
        if isinstance(document, str):
            found.append(Finding("E12", document, f"{ADR_DIR}/{path.name}", ""))
        elif any(
            not line.in_code and line.text == _ADR_STACK_LINE for line in document.lines
        ):
            has_stack = True
    if not has_stack:
        message = (
            "no hay ningún ADR de tipo «stack»: hace falta una línea "
            f"«{_ADR_STACK_LINE}» en algún {ADR_DIR}/NNNN-*.md"
        )
        found.append(Finding("E12", message, f"{ADR_DIR}/", ""))
    return found


def _mvp_inventory(root: Path) -> list[Finding]:
    """E14: an element of ``inventario-mvp.md`` without a decision.

    A project in MVP mode (``[mvp]`` in its state, or just the inventory) is checked;
    one without either, never.
    """
    file = spec_mvp.INVENTORY_FILE
    if not (root / file).is_file():
        if _in_mvp_mode(root):
            message = f"el proyecto está en modo MVP y falta el inventario «{file}»"
            return [Finding("E14", message, file, "")]
        return []
    document = read_markdown(root / file)
    if isinstance(document, str):
        return [Finding("E14", document, file, "")]
    return [
        Finding("E14", p.message, file, f"#{p.anchor}" if p.anchor else "")
        for p in spec_mvp.check(document)
    ]


def _in_mvp_mode(root: Path) -> bool:
    """Whether the state of ``/crear-spec`` says the project started from an MVP."""
    try:
        return spec_state.exists(root) and spec_state.read(root).mvp is not None
    except spec_state.StateError:
        return False  # A05 already says that it cannot be read


def _inline_comments(root: Path, file: str) -> list[Finding]:
    """E16: a plain value of the tasks file that YAML cuts short at ``<space>#``.

    Nothing is said if the file cannot be read as YAML (E02 does). It runs
    whether or not the data are valid. The detection is shared with D05 of
    ``decisiones validar`` (:mod:`menairos.yaml_inline`).
    """
    return [
        Finding("E16", yaml_inline.message(hit, "tarea"), file, format_path(hit.path))
        for hit in yaml_inline.find(root / file, "tareas")
    ]


def _changes(checked: spec_changes.Checked, milestone: int) -> list[Finding]:
    """E18: the diff of the milestone (hito-2.md «Cambios como diff»): its format,
    the section each change goes to and its conflicts; a milestone that started
    without a diff and has the file, or the other way round."""
    file = spec_changes.changes_file(milestone)
    return [Finding("E18", p.message, file, p.path) for p in checked.problems]


def _state_tables(
    root: Path, milestone: int, merged: Mapping[str, str]
) -> list[Finding]:
    """E17: an empty cell, or one with only a dash, in a state table of
    ``producto.md``, ``diseno.md`` or ``hito-N.md`` (hito-2.md «Reglas de contenido»).

    ``merged`` has the documents as they would be with the diff of the milestone
    merged; the rest are read from the disk. A document that is not there, or cannot
    be read, says nothing here: the checks that need it say so (E10 for
    ``hito-N.md``).
    """
    found: list[Finding] = []
    for file in STATE_TABLE_DOCUMENTS + (f"{SPECS_DIR}/hito-{milestone}.md",):
        if file in merged:
            document = markdown.parse(merged[file])
        else:
            document = read_markdown(root / file) if (root / file).is_file() else None
        if document is None or isinstance(document, str):
            continue
        for cell in spec_tables.empty_cells(document):
            where = f"línea {cell.line}, columna {cell.column}"
            message = (
                f"{where} («{cell.header}», fila «{cell.row}»): la celda de la tabla "
                "de estados no dice nada; escribe qué pasa y a qué estado va, "
                "«igual» o «no ocurre»"
            )
            path = f"#{cell.anchor}" if cell.anchor else ""
            found.append(Finding("E17", message, file, path))
    return found


def _open_in_review(root: Path, milestone: int) -> list[Finding]:
    """E15: a blocker (4.3) or a predicted stop (hito-1.md 4.4) still ``abierto``
    in the milestone's review.

    A report that cannot be read in full is E15 too: nobody can tell that none
    is open. A milestone without a report has no E15.
    """
    file = spec_review.report_file(milestone)
    if not (root / file).exists():
        return []
    second = spec_report_files.read_format2(root, milestone)
    if second is not None:
        return _open_in_report2(*second, file)
    review, problems = spec_review.read_report(root, milestone)
    if problems:
        why = "no se puede comprobar si quedan bloqueantes o paradas abiertos"
        return [Finding("E15", f"{why}: {p}", file, "") for p in problems]
    blockers = [
        Finding(
            "E15",
            f"el bloqueante {item.id} («{item.document}» § {item.heading}) sigue "
            "abierto: aplica su cambio y márcalo «resuelto», o «descartado: motivo»",
            file,
            "#bloqueantes",
        )
        for item in spec_review.open_blockers(review)
    ]
    stops = [
        Finding(
            "E15",
            f"la parada {item.id} («{item.document}» § {item.heading}) sigue sin "
            "responder: apunta la respuesta de Pedro en «Decisiones de Pedro» y "
            "márcala «resuelto», o «descartado: motivo»",
            file,
            "#predicción-de-paradas",
        )
        for item in spec_review.open_stops(review)
    ]
    return blockers + stops


def _open_in_report2(
    report: spec_report.Report, problems: Sequence[str], file: str
) -> list[Finding]:
    """E15 for a report of format 2: what stops approving and publishing (diseno.md,
    «Informe de revisión de la especificación, formato 2»)."""
    if problems:
        why = "no se puede comprobar qué hallazgos quedan pendientes"
        return [Finding("E15", f"{why}: {p}", file, "") for p in problems]
    return [
        Finding(
            "E15",
            spec_report.reason(item),
            file,
            f"#{markdown.github_slug(item.section)}",
        )
        for item in spec_report.blocking(report)
    ]


def stack_templates(config: Mapping[str, Any]) -> list[Finding]:
    """E13: every template of ``stack.plantillas`` exists in this Menairos.

    The name is looked up in the list of templates of the package, so a path
    such as ``.`` or ``../docs`` never counts as a template.
    """
    found: list[Finding] = []
    try:
        names = stacks.available()
    except stacks.StackError as error:  # the package itself is broken
        return [Finding("E13", str(error), CONFIG_FILE, "stack.plantillas")]
    listed = ", ".join(names)
    for i, name in enumerate(config["stack"]["plantillas"]):
        if name not in names:
            message = (
                f"la plantilla «{name}» no existe en esta versión de Menairos; "
                f"las que hay: {listed}"
            )
            found.append(
                Finding(
                    "E13", message, CONFIG_FILE, format_path(("stack", "plantillas", i))
                )
            )
    return found


# ── Warnings ────────────────────────────────────────────────────────────────


def _motivo_without_critica(
    tasks: Sequence[Mapping[str, Any]], file: str
) -> Iterator[Finding]:
    """A01, on the tasks as written."""
    for i, task in enumerate(tasks):
        if "motivo_critica" in task and task.get("critica") is not True:
            message = (
                f"«{task['id']}» tiene motivo_critica pero no es crítica: "
                "falta «critica: true» o sobra el motivo"
            )
            yield Finding(
                "A01", message, file, format_path(("tareas", i, "motivo_critica"))
            )


def _area_with_parallelism(
    tasks: Sequence[Mapping[str, Any]], config: Mapping[str, Any], file: str
) -> Iterator[Finding]:
    """A02: a task without an explicit area (as written) when tasks run in parallel."""
    parallelism: int = config["autonomia"]["paralelismo"]
    if parallelism <= 1:
        return
    for i, task in enumerate(tasks):
        if "area" not in task:
            message = (
                f"«{task['id']}» no tiene area explícita y autonomia.paralelismo es "
                f"{parallelism}: tomará «general»"
            )
            yield Finding("A02", message, file, format_path(("tareas", i)))


def _phases_to_review(root: Path) -> Iterator[Finding]:
    """A05: phases of ``/crear-spec`` marked «a revisar» in its state file.

    A project made without ``/crear-spec`` has no state file and no warning; one
    that cannot be read is a warning too, because it does not stop publishing.
    """
    if not spec_state.exists(root):
        return
    try:
        state = spec_state.read(root)
    except spec_state.StateError as error:
        message = f"no se puede comprobar qué fases están a revisar: {error}"
        yield Finding("A05", message, spec_state.STATE_FILE, "")
        return
    for number in state.numbers(spec_state.TO_REVIEW):
        phase = state.phases[number]
        causes = ", ".join(str(n) for n in phase.because)
        message = (
            f"la fase {number} ({spec_state.NAMES[number]}) está a revisar: se "
            f"reabrió la fase {causes} y sus decisiones pueden haber cambiado"
        )
        yield Finding("A05", message, spec_state.STATE_FILE, f"fase.{number}")


def _config_coherence(config: Mapping[str, Any]) -> Iterator[Finding]:
    """A03: the two coherences of menairos.toml (hito-0.md 2.2)."""
    if config["modo"]["defecto"] == "automatico" and (
        config["proyecto"]["visibilidad"] == "privado"
    ):
        message = (
            "el modo automático en un repo privado requiere GitHub Pro: "
            "GitHub Free no aplica los rulesets en los repos privados"
        )
        yield Finding("A03", message, CONFIG_FILE, "modo.defecto")
    if config["revisores"]["pr"] == "codex":
        message = (
            "Codex como revisor bloqueante de los PR está sin verificar: hasta que el "
            "hito 0 confirme que puede ser un check bloqueante, el revisor es Claude"
        )
        yield Finding("A03", message, CONFIG_FILE, "revisores.pr")


def _effort_over_max(config: Mapping[str, Any]) -> Iterator[Finding]:
    """A06: an ``esfuerzo`` of ``[modelos]`` over ``high`` (hito-1.md 4.3, T-16).

    The schema still admits ``xhigh`` and ``max`` (they leave in the next major
    version); ``menairos contexto`` and the sessions lower them to ``high``.
    """
    for where, entry in _model_entries(config.get("modelos", {}), ("modelos",)):
        effort = entry.get("esfuerzo")
        if effort in OVER_MAX:
            message = (
                f"el esfuerzo {effort} de {where} se rebaja a {MAX_EFFORT}: "
                f"ninguna sesión pasa de {MAX_EFFORT}"
            )
            yield Finding("A06", message, CONFIG_FILE, where)


def _without_effect(
    config: Mapping[str, Any], explicit_modules: Mapping[str, Any]
) -> Iterator[Finding]:
    """A07: a key of menairos.toml that has no effect (T-15)."""
    for key, message in inert_keys(config, explicit_modules):
        yield Finding("A07", message, CONFIG_FILE, key)


def _model_entries(
    value: Any, path: tuple[str, ...]
) -> Iterator[tuple[str, Mapping[str, Any]]]:
    """Every table of ``[modelos]`` that names a model, with its dotted path."""
    if not isinstance(value, dict):
        return
    if "modelo" in value:
        yield ".".join(path), value  # pyright: ignore[reportUnknownArgumentType]
        return
    for key, inner in value.items():  # pyright: ignore[reportUnknownVariableType]
        yield from _model_entries(inner, (*path, str(key)))  # pyright: ignore[reportUnknownArgumentType]


def _codex_outside_manual(
    tasks: Sequence[Mapping[str, Any]], config: Mapping[str, Any], file: str
) -> Iterator[Finding]:
    """A04: ``quien: codex`` in a task whose effective mode is not manual."""
    default: str = config["modo"]["defecto"]
    for i, task in enumerate(tasks):
        mode: str = task["modo"] or default
        if task["quien"] == "codex" and mode != "manual":
            message = (
                f"«{task['id']}» la hace Codex en modo {mode}: Codex como "
                "implementador solo está previsto en modo manual (5.8)"
            )
            yield Finding("A04", message, file, format_path(("tareas", i, "quien")))
