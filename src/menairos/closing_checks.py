"""The id and the result of each ✅ check of a milestone (hito-1.md 5.1, T-18).

**Id** (R-27): the ✅ checks of «Validación funcional» are numbered in their
order, ``V1``, ``V2``…; a 👁 has none. The id is the same in the report and in
the YAML of the N.1, and Pedro quotes it in his «Request changes».

**Result** (R-07): ``pasa`` (the command exited with 0), ``falla`` (it exited
with any other code, also 124 or 127 of its own) or ``no-ejecutada`` (it could
not run: an empty or invalid command, a missing program, the timeout, an error
of the system, or no result saved). Only ``falla`` goes into the N.1.

**Record**, the line under the check's box in the report, indented, with its
mark (the mark is what counts; the visible text must be the one it gives)::

    - [ ] ✅ La tarea normal se fusiona sola — `uv run pytest tests/demo/x.py`
      Comprobación `V2`: falla <!-- menairos:comprobacion id=V2 resultado=falla -->
      No pasa: salió con código 1.

After Pedro's marks the mark may carry ``siguiente=si`` (a ``falla`` he sends to
the next milestone, shown «· al siguiente hito») or ``origen=pedro`` (a
``no-ejecutada`` he judged, shown «· juzgada por Pedro»).

In Actions the session runs each ✅ on its own (``menairos informe N
--comprobacion Vk``), because one Bash call may last 900 s at most and a check
600 s; each result is saved under :data:`RESULTS_DIR` and the report reads them.
"""

import json
import re
import shlex
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from menairos.environment import core

PASS, FAIL, NOT_RUN = "pasa", "falla", "no-ejecutada"
RESULTS = (PASS, FAIL, NOT_RUN)
COMMAND_TIMEOUT = 600.0
"""Seconds each ✅ command may take."""
RESULTS_DIR = ".cache/menairos/comprobaciones"
"""Where ``--comprobacion`` leaves each result, ignored by git."""
INDENT = "  "
NEXT_MILESTONE = "al siguiente hito"
BY_PEDRO = "juzgada por Pedro"
NOT_SAVED = "no se ejecutó en esta sesión"

ID = re.compile(r"V[1-9][0-9]*")
_RECORD = re.compile(
    r"Comprobación `(V[1-9][0-9]*)`: .*"
    r"<!-- menairos:comprobacion id=(V[1-9][0-9]*) resultado=(\S+)"
    r"( siguiente=si)?( origen=pedro)? -->"
)
_RECORD_START = ("Comprobación `", "<!-- menairos:comprobacion")
_TIMED_OUT = 124
_NOT_FOUND = 127


class BadRecord(ValueError):
    """A line that looks like a record and is not one."""


class CommandRunner(Protocol):
    """What the ✅ checks need of the machine: ``environment.core.System`` has it."""

    def run(
        self,
        argv: Sequence[str],
        cwd: Path | None = None,
        timeout: float = 120,
        env: Mapping[str, str] | None = None,
    ) -> core.Result: ...


@dataclass(frozen=True)
class Outcome:
    """What running a ✅ gave: its result and, unless it passed, why."""

    result: str
    note: str | None = None


@dataclass(frozen=True)
class Record:
    """The record of a ✅ in the report."""

    id: str
    result: str
    next_milestone: bool = False
    by_pedro: bool = False

    def __post_init__(self) -> None:
        if ID.fullmatch(self.id) is None:
            raise BadRecord(f"«{self.id}» no es un id de comprobación (V1, V2…)")
        if self.result not in RESULTS:
            raise BadRecord(
                f"«{self.result}» no es un resultado ({', '.join(RESULTS)})"
            )
        if self.next_milestone and self.result != FAIL:
            raise BadRecord("solo una comprobación que falla va al siguiente hito")
        if self.by_pedro and self.result == NOT_RUN:
            raise BadRecord("Pedro juzga una comprobación con «pasa» o «falla»")

    @property
    def counts(self) -> bool:
        """Whether it goes into the N.1: a ``falla`` not sent to the next one."""
        return self.result == FAIL and not self.next_milestone

    def line(self) -> str:
        """The line of the report, with its indent."""
        shown = f"Comprobación `{self.id}`: {self.result}"
        mark = f"<!-- menairos:comprobacion id={self.id} resultado={self.result}"
        if self.next_milestone:
            shown += f" · {NEXT_MILESTONE}"
            mark += " siguiente=si"
        if self.by_pedro:
            shown += f" · {BY_PEDRO}"
            mark += " origen=pedro"
        return f"{INDENT}{shown} {mark} -->"


def check_ids(texts: Sequence[str]) -> list[str | None]:
    """The id of each check of the section, in order: ``None`` for a 👁."""
    found: list[str | None] = []
    number = 0
    for text in texts:
        if text.startswith("✅"):
            number += 1
            found.append(f"V{number}")
        else:
            found.append(None)
    return found


def is_record(text: str) -> bool:
    """Whether a line (without its indent) means to be a record."""
    return text.strip().startswith(_RECORD_START)


def read_record(text: str) -> Record:
    """The record of a line (with or without its indent), or :class:`BadRecord`."""
    stripped = text.strip()
    found = _RECORD.fullmatch(stripped)
    if found is None:
        raise BadRecord(f"«{stripped}» no es un registro de comprobación")
    if found[1] != found[2]:
        raise BadRecord(f"el texto dice {found[1]} y su marca, {found[2]}")
    record = Record(found[2], found[3], bool(found[4]), bool(found[5]))
    if record.line().strip() != stripped:
        raise BadRecord(f"el texto de {record.id} no es el que da su marca")
    return record


# ── Running a check ─────────────────────────────────────────────────────────


def run(
    command: str,
    root: Path,
    machine: CommandRunner,
    timeout: float = COMMAND_TIMEOUT,
) -> Outcome:
    """Run one command with no shell: its words are the program and its arguments."""
    try:
        argv = shlex.split(command)
    except ValueError as error:
        return Outcome(NOT_RUN, f"la orden no es válida: {error}")
    if not argv:
        return Outcome(NOT_RUN, "la orden está vacía")
    try:
        result = machine.run(argv, cwd=root, timeout=timeout)
    except OSError as error:
        return Outcome(NOT_RUN, f"no se pudo ejecutar: {error.strerror or error}")
    if not result.ran:
        if result.code == _TIMED_OUT:
            return Outcome(NOT_RUN, f"no terminó en {timeout:g} s")
        if result.code == _NOT_FOUND:
            return Outcome(NOT_RUN, f"no se encontró el programa «{argv[0]}»")
        return Outcome(NOT_RUN, "no llegó a terminar")
    if result.code == 0:
        return Outcome(PASS)
    return Outcome(FAIL, f"salió con código {result.code}")


# ── Saved results ───────────────────────────────────────────────────────────


def result_path(root: Path, milestone: int, check: str) -> Path:
    return root / RESULTS_DIR / f"hito-{milestone}" / f"{check}.json"


def save(
    root: Path, milestone: int, check: str, command: str, outcome: Outcome
) -> Path:
    """Keep the result of ``check`` for the report; it says which command it is of."""
    path = result_path(root, milestone, check)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "id": check,
        "orden": command,
        "resultado": outcome.result,
        "nota": outcome.note,
    }
    path.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def load(root: Path, milestone: int, check: str, command: str) -> Outcome:
    """The saved result of ``check``; without a valid one, ``no-ejecutada``."""
    path = result_path(root, milestone, check)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Outcome(NOT_RUN, NOT_SAVED)
    except OSError, UnicodeDecodeError, ValueError:
        return Outcome(NOT_RUN, "su resultado guardado no se puede leer")
    if (
        not isinstance(data, dict)
        or data.get("id") != check  # pyright: ignore[reportUnknownMemberType]
        or data.get("orden") != command  # pyright: ignore[reportUnknownMemberType]
    ):
        return Outcome(NOT_RUN, "su resultado guardado no es de esta orden")
    result = data.get("resultado")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    note = data.get("nota")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if result not in RESULTS or not (note is None or isinstance(note, str)):
        return Outcome(NOT_RUN, "su resultado guardado no se puede leer")
    if (result == PASS) != (note is None):
        return Outcome(NOT_RUN, "su resultado guardado no se puede leer")
    return Outcome(str(result), note)  # pyright: ignore[reportUnknownArgumentType]
