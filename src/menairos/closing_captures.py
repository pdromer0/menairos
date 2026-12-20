"""The captures of the closing report of a web project (hito-2.md, T-16).

A project is **web** if a template of its stack installs browsers
(``[instalacion].navegadores``). Only then does its report have a section
«Capturas»: the report of any other project does not change.

:func:`take` runs the project's browser tests once, with
:data:`menairos.captures.VARIABLE` set to a folder of ``.cache``, keeps the
captures that hold every rule of :mod:`menairos.captures` in
``docs/specs/hito-N/capturas/``, next to the report, and saves what happened
(:data:`RESULT_FILE`). If the tests fail, no capture is kept: they could show a
broken screen. It is ``menairos informe N --capturas`` (in Actions, a step of the
session ``cerrar``) and part of ``menairos informe N`` run in full, after the ✅
checks. :func:`load` reads it back for ``--datos``, with the captures that are in
the folder now, checked again.

Nothing here fails the closing: a project with no captures gets a report that
says why.
"""

import json
import re
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from menairos import captures, stacks
from menairos.closing_checks import CommandRunner
from menairos.environment import core
from menairos.safe_read import NotReadable
from menairos.spec_validation import SPECS_DIR

RESULT_FILE = ".cache/menairos/capturas/resultado.json"
"""What the last :func:`take` gave, ignored by git."""
WORK_DIR = ".cache/menairos/capturas/hechas"
"""Where the tests leave them before they are checked."""
TIMEOUT = 600.0
"""As a ✅ check: one Bash call of the session lasts 900 s at most."""
E2E_COMMANDS = {"npm": ("npm", "run", "test:e2e")}
"""The browser tests of each package manager that installs browsers."""
NO_BROWSER = "Executable doesn't exist"
"""What Playwright says when its browser is not installed."""

TAKEN, NONE, FAILED, NO_BROWSER_STATE, NOT_RUN, NOT_TAKEN = (
    "hechas",
    "ninguna",
    "e2e-falla",
    "sin-navegador",
    "no-ejecutada",
    "sin-hacer",
)
STATES = (TAKEN, NONE, FAILED, NO_BROWSER_STATE, NOT_RUN, NOT_TAKEN)


@dataclass(frozen=True)
class Outcome:
    """What there is to show: the state, why (if it went wrong) and the captures."""

    state: str
    command: str
    note: str | None = None
    accepted: tuple[str, ...] = ()
    rejected: tuple[captures.Rejected, ...] = ()

    def why(self) -> str:
        """Why there are no captures, in Spanish, for the report."""
        if self.state == NONE:
            return "los tests de navegador no hicieron ninguna"
        if self.state == NO_BROWSER_STATE:
            return (
                f"falta el navegador de Playwright (`{self.command}` salió con error)"
            )
        if self.state in (FAILED, NOT_RUN):
            return f"`{self.command}` {self.note or 'falló'}"
        if self.state == TAKEN:
            return "ninguna pasó la validación"
        return "no se hicieron en esta sesión (`menairos informe N --capturas`)"


def folder(milestone: int) -> str:
    """Where the captures of ``milestone`` go, next to its report."""
    return f"{SPECS_DIR}/hito-{milestone}/capturas"


_LINK = re.compile(r"\]\(capturas/([^()\s]+)\)")


def linked(report: str) -> frozenset[str]:
    """The captures the report shows: each valid name in ``](capturas/NAME)``."""
    return frozenset(
        name for name in _LINK.findall(report) if captures.NAME.fullmatch(name)
    )


def e2e_command(config: Mapping[str, Any]) -> tuple[str, ...] | None:
    """The browser tests of the stack, or ``None`` if it is not a web project."""
    for name in config["stack"]["plantillas"]:
        try:
            template = stacks.load(name)
        except stacks.StackError:
            continue  # the stack's own checks say it; here it is just not web
        install = template.install
        if install is not None and install.browsers:
            return E2E_COMMANDS.get(install.manager)
    return None


def take(
    root: Path,
    milestone: int,
    config: Mapping[str, Any],
    runner: CommandRunner | None = None,
) -> Outcome | None:
    """Run the browser tests with their variable and keep the good captures.

    ``None`` if the project is not web. It never raises for the captures: what
    went wrong is in the outcome, and the closing goes on.
    """
    command = e2e_command(config)
    if command is None:
        return None
    shown = " ".join(command)
    work = root / WORK_DIR
    try:
        if work.is_dir() and not work.is_symlink():
            shutil.rmtree(work)
        work.unlink(missing_ok=True)  # a file or a link where the folder goes
        work.mkdir(parents=True)
    except OSError as error:
        return _kept(root, milestone, Outcome(NOT_RUN, shown, _unwritable(error)))
    machine = runner if runner is not None else core.default_system()
    try:
        result = machine.run(
            command,
            cwd=root,
            timeout=TIMEOUT,
            env={captures.VARIABLE: str(work.resolve())},
        )
    except OSError as error:
        result = core.Result(127, err=str(error), ran=False)
    if not result.ran:
        timed_out = result.code == 124
        reason = f"no terminó en {TIMEOUT:g} s" if timed_out else "no se pudo ejecutar"
        return _kept(root, milestone, Outcome(NOT_RUN, shown, reason))
    if result.code != 0:
        state = NO_BROWSER_STATE if NO_BROWSER in result.out + result.err else FAILED
        note = f"salió con código {result.code}"
        return _kept(root, milestone, Outcome(state, shown, note))
    try:
        found = captures.read_folder(work)
    except NotReadable:
        found = captures.Folder((), (captures.Rejected(None, "no-regular"),))
    names = tuple(c.name for c in found.accepted)
    outcome = Outcome(TAKEN if names else NONE, shown, None, names, found.rejected)
    return _kept(root, milestone, outcome, found.accepted)


def _kept(
    root: Path,
    milestone: int,
    outcome: Outcome,
    taken: tuple[captures.Capture, ...] = (),
) -> Outcome:
    """Leave ``taken`` (none if the tests failed) next to the report and save
    ``outcome``; if that cannot be written, the outcome says so."""
    try:
        captures.write_folder(root / folder(milestone), taken)
    except OSError as error:
        outcome = Outcome(NOT_RUN, outcome.command, _unwritable(error))
    try:
        _save(root, milestone, outcome)
    except OSError:
        pass  # the report of this same run still says it
    return outcome


def _unwritable(error: OSError) -> str:
    return f"no pudo guardar las capturas: {error.strerror or error}"


def load(root: Path, milestone: int, config: Mapping[str, Any]) -> Outcome | None:
    """What :func:`take` saved, with the captures that are in the folder now.

    ``None`` if the project is not web; ``sin-hacer`` if nothing was saved.
    """
    command = e2e_command(config)
    if command is None:
        return None
    shown = " ".join(command)
    saved = _read(root, milestone, shown)
    try:
        found = captures.read_folder(root / folder(milestone))
    except NotReadable:
        found = captures.Folder((), (captures.Rejected(None, "no-regular"),))
    names = tuple(c.name for c in found.accepted)
    if saved is None:
        state = TAKEN if names else NOT_TAKEN
        return Outcome(state, shown, None, names, found.rejected)
    rejected = tuple(dict.fromkeys(saved.rejected + found.rejected))
    # Captures are only shown if the tests passed: a folder with others is stale.
    shown_names = names if saved.state == TAKEN else ()
    return Outcome(saved.state, shown, saved.note, shown_names, rejected)


def _save(root: Path, milestone: int, outcome: Outcome) -> None:
    path = root / RESULT_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "hito": milestone,
        "orden": outcome.command,
        "estado": outcome.state,
        "nota": outcome.note,
        "aceptadas": list(outcome.accepted),
        "rechazadas": [
            {"nombre": r.name, "motivo": r.reason} for r in outcome.rejected
        ],
    }
    path.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")


def _read(root: Path, milestone: int, command: str) -> Outcome | None:
    """The saved outcome, if it is of this milestone and command and reads well."""
    try:
        data = json.loads((root / RESULT_FILE).read_text(encoding="utf-8"))
    except OSError, UnicodeDecodeError, ValueError:
        return None
    if not isinstance(data, dict):
        return None
    saved: dict[str, Any] = data  # pyright: ignore[reportUnknownVariableType]
    state, note, rejected = (
        saved.get("estado"),
        saved.get("nota"),
        saved.get("rechazadas"),
    )
    if (
        saved.get("hito") != milestone
        or saved.get("orden") != command
        or state not in STATES
        or not (note is None or isinstance(note, str))
        or not isinstance(rejected, list)
    ):
        return None
    found: list[captures.Rejected] = []
    for item in rejected:  # pyright: ignore[reportUnknownVariableType]
        if not isinstance(item, dict):
            return None
        name, reason = item.get("nombre"), item.get("motivo")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if reason not in captures.REASONS or not (
            name is None or (isinstance(name, str) and captures.NAME.fullmatch(name))
        ):
            return None
        found.append(captures.Rejected(name, str(reason)))  # pyright: ignore[reportUnknownArgumentType]
    return Outcome(str(state), command, note, (), tuple(found))


def copy(project: Path, milestone: int, destination: Path) -> captures.Folder:
    """Copy the good captures of ``milestone`` in ``project`` to ``destination``.

    It is the step of the workflow after the session ``cerrar``, outside the
    sandbox: it reads nothing but that folder, never through a link, and does
    not read ``menairos.toml``, which the session could have changed. Without
    the folder (a project that is not web) it copies nothing. Raises
    :class:`menairos.safe_read.NotReadable` if the folder goes through a link,
    and :class:`OSError` if ``destination`` cannot be written.
    """
    found = captures.read_folder(project / folder(milestone))
    if found.accepted:
        captures.write_folder(destination, found.accepted)
    return found
