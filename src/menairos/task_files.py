"""The tasks of a milestone, in its two files (hito-1.md 5.2, T-19).

A milestone ``N`` has its tasks in ``docs/specs/hito-N.tareas.yaml`` and, once
its closing pull request is merged with failing checks, the tasks of its N.1 in
``docs/specs/hito-N/correccion.tareas.yaml`` (:mod:`menairos.closing_n1`). Every
reader of tasks goes through :func:`load`, so both files count the same way:

* the second file is optional, says ``hito: N`` and shares no task id with the
  first (the N.1 ids are ``T-(m + k)``, so they never should);
* each file keeps its own path, which the body of an issue and the links of
  ``especificacion`` depend on (relative to the file's folder);
* ``read`` reads a path of a commit instead of the disk (the publisher reads
  ``main`` with ``git show``).

Neither file changes the highest milestone
(:func:`menairos.spec_validation.latest_milestone`).

**Complete publication** (2.ª validación, R-26): the tasks of the N.1 are not
chosen by anyone until ``cierre --aprobar`` has published every one of them
and, last, written :func:`publication_mark` in the description of the GitHub
milestone «Hito N.1 — Corrección». Its digest is that of the ids and branches
of the tasks, so a changed file is not complete any more; whether the mark is
there is told by :func:`menairos.milestone_status.correction_published`.
"""

import hashlib
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from menairos.schemas import apply_defaults, load_text, validate
from menairos.spec_validation import SPECS_DIR, UsageError, load_required

CORRECTION_NAME = "correccion.tareas.yaml"

type Reader = Callable[[str], str | None]
"""The text of a path of the repository, or ``None`` if it is not there."""

_MARK = re.compile(
    r"<!-- menairos:publicado hito=(0|[1-9][0-9]*) huella=([0-9a-f]{16}) -->"
)


@dataclass(frozen=True)
class TasksFile:
    """One tasks file: its path from the root and its document, with defaults."""

    path: str
    document: dict[str, Any]
    correction: bool

    @property
    def tasks(self) -> list[dict[str, Any]]:
        return self.document["tareas"]


def main_path(milestone: int) -> str:
    """``docs/specs/hito-N.tareas.yaml``."""
    return f"{SPECS_DIR}/hito-{milestone}.tareas.yaml"


def correction_path(milestone: int) -> str:
    """``docs/specs/hito-N/correccion.tareas.yaml``, the tasks of the N.1."""
    return f"{SPECS_DIR}/hito-{milestone}/{CORRECTION_NAME}"


def load(root: Path, milestone: int, *, read: Reader | None = None) -> list[TasksFile]:
    """The tasks files of ``milestone``: its own and, if there is one, the N.1's.

    Raises :class:`UsageError` if the first is missing or either is not valid,
    as :func:`~menairos.spec_validation.load_required` does.
    """
    first = _document(root, main_path(milestone), read, required=True)
    assert first is not None
    found = [TasksFile(main_path(milestone), first, False)]
    second = _document(root, correction_path(milestone), read, required=False)
    if second is None:
        return found
    name = correction_path(milestone)
    if second["hito"] != milestone:
        raise UsageError(f"«{name}» dice hito {second['hito']}, no {milestone}")
    known = {task["id"] for task in first["tareas"]}
    repeated = sorted(task["id"] for task in second["tareas"] if task["id"] in known)
    if repeated:
        raise UsageError(
            f"«{name}» repite tareas de «{main_path(milestone)}»: {', '.join(repeated)}"
        )
    return [*found, TasksFile(name, second, True)]


def find(
    root: Path, milestone: int, task: str, *, read: Reader | None = None
) -> tuple[str, dict[str, Any]] | None:
    """The file and the task with id ``task``, or ``None`` if neither has it."""
    for tasks_file in load(root, milestone, read=read):
        own = [t for t in tasks_file.tasks if t["id"] == task]
        if len(own) == 1:
            return tasks_file.path, own[0]
    return None


def all_tasks(
    root: Path, milestone: int, *, correction: bool = True, read: Reader | None = None
) -> list[dict[str, Any]]:
    """Every task of ``milestone``, the N.1's after its own (unless ``correction``
    is false)."""
    return [
        task
        for tasks_file in load(root, milestone, read=read)
        if correction or not tasks_file.correction
        for task in tasks_file.tasks
    ]


def correction_tasks(root: Path, milestone: int) -> TasksFile | None:
    """The N.1's file of ``milestone``, or ``None``."""
    found = load(root, milestone)
    return found[1] if len(found) > 1 else None


def publication_digest(tasks: Sequence[Mapping[str, Any]]) -> str:
    """The digest of the ids and branches of ``tasks``, in id order."""
    lines = sorted(f"{task['id']} {task['rama']}" for task in tasks)
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:16]


def publication_mark(milestone: int, tasks: Sequence[Mapping[str, Any]]) -> str:
    """The mark of the complete publication of the N.1 of ``milestone``."""
    digest = publication_digest(tasks)
    return f"<!-- menairos:publicado hito={milestone} huella={digest} -->"


def read_publication_mark(text: Any) -> tuple[int, str] | None:
    """The milestone and digest of the only mark in ``text``, or ``None``."""
    if not isinstance(text, str):
        return None
    found = _MARK.findall(text.replace("\r\n", "\n"))
    if len(found) != 1:
        return None
    milestone, digest = found[0]
    return int(milestone), digest


def _document(
    root: Path, name: str, read: Reader | None, *, required: bool
) -> dict[str, Any] | None:
    if read is None:
        if not (root / name).is_file():
            if required:
                raise UsageError(f"falta «{name}» en «{root}»")
            return None
        return apply_defaults("tareas", load_required(root, name, "tareas"))
    text = read(name)
    if text is None:
        if required:
            raise UsageError(f"falta «{name}»")
        return None
    try:
        document = load_text(text, ".yaml")
    except (ValueError, yaml.YAMLError, RecursionError) as error:
        raise UsageError(f"«{name}» no se puede leer: {error}") from None
    problems = validate("tareas", document)
    if problems:
        raise UsageError(f"«{name}» no se puede usar ({problems[0].message})")
    return apply_defaults("tareas", document)
