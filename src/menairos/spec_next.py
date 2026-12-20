"""``menairos spec siguiente``: open the next milestone's specification (hito-0.md 4.2).

``/crear-spec --siguiente`` specifies milestone N+1 once N is closed. This module
does what needs no conversation: it checks that N is closed (its report
``docs/specs/hito-N/informe.md`` has a version), makes the state of ``/crear-spec``
say that the phases are now about N+1 (reopening phase 7, so phase 8 goes to
review) and writes the two documents of N+1 that do not exist yet. It also lists
the files ``docs/specs/hito-N+1-*.md`` that exist (the preparation of the
milestone, written before it is specified) so that ``/crear-spec --siguiente``
reads them as input.

From the H2, the milestone it opens writes what changes in ``producto.md`` and
``diseno.md`` as a diff (:mod:`menairos.spec_changes`): the state notes
``diff_desde`` and the empty ``docs/specs/cambios-hito-N+1.md`` is written. A
milestone that was already open keeps going without it.

It is idempotent: with the state already about N+1 it reopens nothing and only
writes the documents of N+1 that went missing (the diff too, if it uses one). It
never overwrites a file, writes the state last (a cut run is repeated), and makes
no commit. Reading the
report does not touch the lessons about the method: they go to the repository of
Menairos, not to the next milestone.

Messages are in Spanish, because they are shown to the user.
"""

import re
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from menairos import spec_changes, spec_state, templates
from menairos.closing_report import read_outlook
from menairos.spec_validation import (
    CONFIG_FILE,
    SPECS_DIR,
    UsageError,
    load_required,
)

REPORT_NAME = "informe.md"
MILESTONE_TITLE = "Siguiente hito"
"""The title of the new milestone until phase 7 asks Pedro for the real one."""

_FOLDER = re.compile(r"hito-(0|[1-9][0-9]{0,8})")


@dataclass(frozen=True)
class Next:
    """What ``spec siguiente`` found and did. With ``errors`` nothing was written."""

    milestone: int | None
    following: int | None
    version: str = ""
    state_created: bool = False
    changed: bool = False
    opened: bool = False
    """Whether this run opened the milestone (phase 7 reopened, ``hito_actual``)."""
    files: tuple[str, ...] = ()
    to_fix: tuple[str, ...] = ()
    failures: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    state: spec_state.State | None = None
    preparation: tuple[str, ...] = ()
    """The ``docs/specs/hito-N+1-*.md`` files that exist, in order (from the root)."""

    @property
    def ok(self) -> bool:
        return not self.errors


def report_file(milestone: int) -> str:
    """The report of a closed milestone, relative to the root."""
    return f"{SPECS_DIR}/hito-{milestone}/{REPORT_NAME}"


def reported(root: Path) -> list[int]:
    """The milestones that have a report, in order."""
    specs = root / SPECS_DIR
    try:
        folders = [p for p in specs.iterdir() if p.is_dir()] if specs.is_dir() else []
    except OSError as error:
        raise UsageError(f"no se puede leer «{SPECS_DIR}»: {error.strerror}") from None
    return sorted(
        int(m[1])
        for p in folders
        if (m := _FOLDER.fullmatch(p.name)) and (p / REPORT_NAME).is_file()
    )


def preparation_files(root: Path, milestone: int) -> tuple[str, ...]:
    """The files ``docs/specs/hito-<milestone>-<name>.md`` that exist, in order.

    Only regular files (not links, which could lead out of the repository) and with
    a name after the dash: ``hito-1-*`` does not take ``hito-10-x.md``, ``hito-1.md``
    or ``hito-1.tareas.yaml``.
    """
    specs = root / SPECS_DIR
    prefix, suffix = f"hito-{milestone}-", ".md"
    try:
        found = sorted(p.name for p in specs.iterdir()) if specs.is_dir() else []
    except OSError as error:
        raise UsageError(f"no se puede leer «{SPECS_DIR}»: {error.strerror}") from None
    return tuple(
        f"{SPECS_DIR}/{name}"
        for name in found
        if name.startswith(prefix)
        and name.endswith(suffix)
        and len(name) > len(prefix) + len(suffix)
        and (specs / name).is_file()
        and not (specs / name).is_symlink()
    )


def open_next(
    root: Path, milestone: int | None = None, *, today: date | None = None
) -> Next:
    """Open the milestone after ``milestone`` (by default, the last one with a report).

    Raises :class:`UsageError` (exit code 2 in the CLI) if it cannot run: no
    ``menairos.toml``, a report or a state that cannot be read. Anything else that
    stops it is one of the ``errors`` (exit code 1).
    """
    if not root.is_dir():
        raise UsageError(f"la raíz «{root}» no existe o no es una carpeta")
    config = load_required(root, CONFIG_FILE, "menairos")
    chosen = _closed_milestone(root, milestone)
    if isinstance(chosen, str):
        return Next(None, None, errors=(chosen,))
    milestone = chosen
    following = milestone + 1
    file = report_file(milestone)
    outlook = read_outlook(_read(root / file), file)
    if not outlook.version:
        why = "; ".join(outlook.problems)
        message = (
            f"el hito {milestone} no está cerrado: «{file}» no tiene su versión "
            f"({why}). Lo cierra Pedro al marcar el informe y /cerrar-hito; si ya "
            "está cerrado, actualiza la copia (git pull)"
        )
        return Next(milestone, following, errors=(message,))

    existing = spec_state.exists(root)
    try:
        state = spec_state.read(root) if existing else spec_state.before_state()
    except spec_state.StateError as error:
        raise UsageError(str(error)) from None
    warnings = _warnings(milestone, following, len(outlook.failures))
    preparation = preparation_files(root, following)
    seen = Next(
        milestone,
        following,
        outlook.version,
        state_created=False,
        to_fix=outlook.to_fix,
        failures=outlook.failures,
        warnings=warnings,
        state=state,
        preparation=preparation,
    )
    refusal = _refusal(state, following)
    if state.milestone == following:
        return _completed(root, config, seen, today)  # already open
    if existing and state.specifying == following and not refusal:
        # The first milestone, already being specified without hito_actual: say
        # which one it is, but keep its phases as they are.
        named = replace(seen, state=replace(state, milestone=following))
        return _completed(root, config, named, today, write_state=True)
    if refusal:
        return _with_errors(seen, refusal)

    opened = spec_state.with_diff(
        spec_state.begin(state, following, f"especificar el hito {following}"),
        following,
    )
    try:
        files = _skeleton(root, config, opened, following, today or date.today())
        spec_state.write(root, opened)
    except spec_state.StateError as error:
        raise UsageError(str(error)) from None
    return Next(
        milestone,
        following,
        outlook.version,
        state_created=not existing,
        changed=True,
        opened=True,
        files=files,
        to_fix=outlook.to_fix,
        failures=outlook.failures,
        warnings=warnings,
        state=opened,
        preparation=preparation,
    )


def _completed(
    root: Path,
    config: dict[str, object],
    seen: Next,
    today: date | None,
    *,
    write_state: bool = False,
) -> Next:
    """The milestone already being specified: no phase is reopened. Only what is
    missing is written: its documents (never overwritten) and, with
    ``write_state``, the state that names it, last."""
    assert seen.following is not None and seen.state is not None
    try:
        files = _skeleton(
            root, config, seen.state, seen.following, today or date.today()
        )
        if write_state:
            spec_state.write(root, seen.state)
    except spec_state.StateError as error:
        raise UsageError(str(error)) from None
    if not files and not write_state:
        return seen
    return replace(seen, changed=True, files=files)


def _closed_milestone(root: Path, milestone: int | None) -> int | str:
    """The milestone to follow, or why there is none."""
    have = reported(root)
    if milestone is None:
        if not have:
            return (
                f"no hay ningún informe de cierre ({SPECS_DIR}/hito-N/{REPORT_NAME}): "
                "primero se cierra un hito con /cerrar-hito; si ya está cerrado, "
                "actualiza la copia (git pull)"
            )
        return have[-1]
    if milestone not in have:
        return (
            f"el hito {milestone} no tiene informe de cierre "
            f"(«{report_file(milestone)}»): primero se cierra con /cerrar-hito"
        )
    return milestone


def _refusal(state: spec_state.State, following: int) -> str | None:
    if state.milestone is not None and state.milestone > following:
        return (
            f"el estado ya especifica el hito {state.milestone}, posterior al "
            f"{following}: no se vuelve atrás"
        )
    mark = state.mark(following)
    if mark.approved or mark.published:
        which = "publicado" if mark.published else "aprobado"
        return (
            f"el hito {following} ya está {which} en el estado: no se reabre su "
            "especificación con --siguiente"
        )
    return None


def _warnings(milestone: int, following: int, failures: int) -> tuple[str, ...]:
    if not failures:
        return ()
    plural = "fallo funcional" if failures == 1 else "fallos funcionales"
    return (
        f"el informe del hito {milestone} tiene {failures} {plural} ([!]): antes del "
        f"hito {following} va el mini-hito de corrección {milestone}.1; si sigues, "
        "lo decide Pedro",
    )


def _with_errors(found: Next, message: str) -> Next:
    return Next(
        found.milestone,
        found.following,
        found.version,
        to_fix=found.to_fix,
        failures=found.failures,
        warnings=found.warnings,
        errors=(message,),
        state=found.state,
        preparation=found.preparation,
    )


def _read(path: Path) -> str:
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise UsageError(f"«{path.name}» no está en UTF-8") from None
    except OSError as error:
        raise UsageError(f"no se puede leer «{path.name}»: {error.strerror}") from None


def _skeleton(
    root: Path,
    config: dict[str, object],
    state: spec_state.State,
    milestone: int,
    today: date,
) -> tuple[str, ...]:
    """Write the document and the tasks of ``milestone`` from the templates, and its
    diff if it uses one, unless they exist; the files written."""
    shown = templates.values(
        config,
        {
            "fecha": today.isoformat(),
            "hito.numero": milestone,
            "hito.titulo": MILESTONE_TITLE,
        },
    )
    written: list[str] = []
    for source, suffix in (
        ("hito-N.md", ".md"),
        ("hito-N.tareas.yaml", ".tareas.yaml"),
    ):
        name = f"{SPECS_DIR}/hito-{milestone}{suffix}"
        target = root / name
        if target.exists() or target.is_symlink():
            continue
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                templates.render(source, shown), encoding="utf-8", newline="\n"
            )
        except OSError as error:
            raise UsageError(
                f"no se puede escribir «{name}»: {error.strerror}"
            ) from None
        written.append(name)
    if state.uses_diff(milestone):
        try:
            changes = spec_changes.create(root, config, milestone, today)
        except spec_changes.ChangesError as error:
            raise UsageError(str(error)) from None
        if changes is not None:
            written.append(changes)
    return tuple(written)
