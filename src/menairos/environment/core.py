"""Steps, reports and the machine of ``menairos entorno`` (hito-0.md 3.4).

The machine also gives the variables of the environment (``getenv``): where
Playwright keeps its browsers depends on them (T-19 of the H2).

Every step ends in one of four states: ``ok`` (it was already there),
``hecho`` (done now), ``manual`` (it is the user's turn, with the exact order)
or ``error``. A ``manual`` step that nobody but the user can check (it has no
API) is not ``verifiable``, and does not count against green. Everything the
layers ask the machine goes through a :class:`System`; the tests replace
:func:`default_system` with a double.
"""

import os
import shutil
import subprocess
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from menairos import github

STATES = ("ok", "hecho", "manual", "error")
GREEN = frozenset({"ok", "hecho"})
_TAIL = 20
GIT_LOCATION = frozenset(
    {
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_CONFIG",
        "GIT_CONFIG_PARAMETERS",
        "GIT_CONFIG_COUNT",
        "GIT_OBJECT_DIRECTORY",
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_IMPLICIT_WORK_TREE",
        "GIT_GRAFT_FILE",
        "GIT_INDEX_FILE",
        "GIT_NO_REPLACE_OBJECTS",
        "GIT_REPLACE_REF_BASE",
        "GIT_PREFIX",
        "GIT_SHALLOW_FILE",
        "GIT_COMMON_DIR",
    }
)
"""``git rev-parse --local-env-vars`` (git 2.43): what points git to another repo.

Run from a git hook, they would make every ``git`` act on the outer repo."""


def automatic_in_actions(settings: Mapping[str, Any]) -> bool:
    """Whether the project uses the automatic mode in Actions (T-07-D19, T-10).

    ``settings`` is ``menairos.toml`` with its defaults applied: ``modo.defecto``
    is the mode of the project, as ``/preparar-entorno`` and the rule A03 read
    it, and ``entornos.automatico`` says where that mode runs. It decides the
    thin workflows that are required and the checks of the ruleset.
    """
    return (
        settings["modo"]["defecto"] == "automatico"
        and settings["entornos"]["automatico"] == "actions"
    )


class UsageError(Exception):
    """The order cannot run: no project root or no valid ``menairos.toml``."""


class CheckOnlyWrite(RuntimeError):
    """A bug: the code was about to write with ``--comprobar``."""


def write[T](check_only: bool, action: Callable[[], T]) -> T:
    """Run ``action``, which writes; with ``check_only`` it is a bug and it raises.

    Every write of the github and nube layers that does not go through the
    GitHub client goes through here. The client has its own barrier
    (``read_only``).
    """
    if check_only:
        raise CheckOnlyWrite("una escritura con --comprobar")
    return action()


@dataclass
class Step:
    """One step of a layer; ``lists`` carries named lists for the JSON output."""

    layer: str
    name: str
    state: str
    detail: str
    order: str | None = None
    warnings: list[str] = field(default_factory=list[str])
    lists: dict[str, list[str]] = field(default_factory=dict[str, list[str]])
    verifiable: bool = True

    def __post_init__(self) -> None:
        if self.state not in STATES:
            raise ValueError(f"estado desconocido: {self.state}")
        if not self.verifiable and self.state != "manual":
            raise ValueError(f"un paso no verificable es manual, no {self.state}")

    @property
    def green(self) -> bool:
        """``ok`` or ``hecho``, or a ``manual`` that only the user can check."""
        return self.state in GREEN or not self.verifiable


StepMaker = Callable[..., Step]


def maker(layer: str, name: str) -> StepMaker:
    """``make(state, detail, order=None, …)``: a step of ``layer`` called ``name``."""

    def make(
        state: str,
        detail: str,
        order: str | None = None,
        *,
        lists: dict[str, list[str]] | None = None,
        verifiable: bool = True,
    ) -> Step:
        return Step(
            layer,
            name,
            state,
            detail,
            order,
            lists=dict(lists or {}),
            verifiable=verifiable,
        )

    return make


@dataclass
class Layer:
    """The steps of one layer and the ones it did not reach."""

    name: str
    steps: list[Step] = field(default_factory=list[Step])
    not_run: list[str] = field(default_factory=list[str])

    @property
    def green(self) -> bool:
        return not self.not_run and all(step.green for step in self.steps)


@dataclass
class Report:
    """What ``menairos entorno`` did, layer by layer."""

    root: Path
    check_only: bool
    layers: list[Layer]

    @property
    def ok(self) -> bool:
        return all(layer.green for layer in self.layers)

    def steps(self) -> Iterator[Step]:
        for layer in self.layers:
            yield from layer.steps


@dataclass(frozen=True)
class Result:
    """What a program gave: its exit code and its output.

    ``ran`` is ``False`` when the program never ran to its end: it was not found
    (``127``) or it hit its timeout (``124``). A program that exits with one of
    those codes itself ran (T-18: a ✅ that fails, not one that was not run).
    """

    code: int
    out: str = ""
    err: str = ""
    ran: bool = True

    def tail(self) -> str:
        """The last lines of its output, for an error message."""
        lines = (self.out + "\n" + self.err).strip().splitlines()
        return "\n".join(lines[-_TAIL:]) or f"código de salida {self.code}"


class System(Protocol):
    """What the layers ask the machine; the tests use a double."""

    def which(self, program: str) -> str | None: ...

    def run(
        self,
        argv: Sequence[str],
        cwd: Path | None = None,
        timeout: float = 120,
        env: Mapping[str, str] | None = None,
    ) -> Result: ...

    def resolve(self, path: Path) -> Path: ...

    def home(self) -> Path: ...

    def wsl(self) -> bool: ...

    def getenv(self, name: str) -> str | None: ...


class RealSystem:
    """The real machine: ``shutil.which``, ``subprocess.run`` and the file system."""

    def which(self, program: str) -> str | None:
        return shutil.which(program)

    def run(
        self,
        argv: Sequence[str],
        cwd: Path | None = None,
        timeout: float = 120,
        env: Mapping[str, str] | None = None,
    ) -> Result:
        """Run ``argv``; ``env`` is added on top of the cleaned environment.

        That is the only way to hand a child a variable that
        :func:`environment_for_children` removes (``GIT_OBJECT_DIRECTORY``).
        """
        child = environment_for_children(os.environ, Path(argv[0]).name)
        if uses_gh_credential(argv):
            child["GIT_ASKPASS"] = ""
        child |= env or {}
        try:
            done = subprocess.run(
                list(argv),
                cwd=cwd,
                env=child,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
                stdin=subprocess.DEVNULL,
            )
        except FileNotFoundError:
            return Result(127, "", f"no se encuentra «{argv[0]}»", ran=False)
        except subprocess.TimeoutExpired:
            return Result(
                124, "", f"«{' '.join(argv)}» no terminó en {timeout:g} s", ran=False
            )
        return Result(done.returncode, done.stdout, done.stderr)

    def resolve(self, path: Path) -> Path:
        return Path(os.path.realpath(path))

    def home(self) -> Path:
        return Path.home()

    def wsl(self) -> bool:
        try:
            release = Path("/proc/sys/kernel/osrelease").read_text(encoding="utf-8")
        except OSError:
            return False
        return "microsoft" in release.lower()

    def getenv(self, name: str) -> str | None:
        """A variable of this process, which the programs it runs also see."""
        return os.environ.get(name)


def environment_for_children(
    parent: Mapping[str, str], program: str = ""
) -> dict[str, str]:
    """The environment of a program: no outer venv nor outer repo, and gh quiet.

    git also gets ``LC_ALL=C``: its messages, which the repo layer reads (``not
    a git repository``), are then in English whatever the user's language. And
    ``GIT_TERMINAL_PROMPT=0``: it never asks for a password in the terminal.
    """
    env = {
        key: value
        for key, value in parent.items()
        if key != "VIRTUAL_ENV" and key not in GIT_LOCATION
    }
    if program == "git":
        env |= {"LC_ALL": "C", "GIT_TERMINAL_PROMPT": "0"}
    return env | dict(github.GH_ENV)


def uses_gh_credential(argv: Sequence[str]) -> bool:
    """Whether a git order carries ``GIT_CREDENTIAL`` (the push).

    It also gets an empty ``GIT_ASKPASS``, which turns off every helper (the one
    VS Code sets, ``core.askPass`` and ``SSH_ASKPASS``): it could hang or answer
    with another account. Other orders keep theirs: the hooks of a commit may
    need it to download from a private repository.
    """
    size = len(github.GIT_CREDENTIAL)
    return tuple(argv[1 : 1 + size]) == github.GIT_CREDENTIAL


def default_system() -> System:
    """The machine used when none is given; the tests replace this function."""
    return RealSystem()
