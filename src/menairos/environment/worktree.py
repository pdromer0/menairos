"""A temporary worktree where faults can be provoked (hito-0.md 3.6).

A worktree is another folder of the same repository, with its own index and its
own ``HEAD``, but it **shares** the ``.git`` of the project: its objects, refs
and configuration. So a ``git add`` in it would write the staged file as an
object of the real repository, which is not the worktree and not the temporary
folder: the fake key would stay there, loose, until a ``git gc``.

To avoid it, every git order of the copy gets its own object folder
(``GIT_OBJECT_DIRECTORY``) and sees the ones of the project only to read
(``GIT_ALTERNATE_OBJECT_DIRECTORIES``). What git writes goes to the temporary
folder, and the real ``.git`` is left as it was, also its ``worktrees`` folder:
``git worktree remove`` deletes it.
"""

import os
import shutil
import tempfile
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from menairos.environment.core import Result, System

PREFIX = "menairos-comprobaciones-"
GUARD = "MENAIROS_COMPROBACIONES"
"""Set in every child: an order that finds it already set refuses to start."""


class NoCommit(Exception):
    """The repository has no commit: there is nothing to copy."""


class CopyError(Exception):
    """The temporary worktree could not be made; the message says why.

    ``leftovers`` is what could not be cleaned up afterwards."""

    def __init__(self, message: str, leftovers: Sequence[str] = ()) -> None:
        super().__init__(message)
        self.leftovers = list(leftovers)


@dataclass
class Copy:
    """The temporary worktree: its folder, the environment of its git orders and
    what could not be cleaned (set when the ``with`` block ends)."""

    path: Path
    env: Mapping[str, str]
    leftovers: list[str] = field(default_factory=list[str])


def uncommitted(root: Path, system: System) -> list[str]:
    """What the project has changed since its last commit, without touching it.

    ``--no-optional-locks`` keeps ``git status`` from refreshing the index.
    """
    done = system.run(
        ["git", "--no-optional-locks", "status", "--porcelain"], root, timeout=60
    )
    return [line for line in done.out.splitlines() if line.strip()]


def _git(system: System, root: Path, env: Mapping[str, str], *args: str) -> Result:
    return system.run(["git", *args], root, 120, env)


def _alternates(objects: Path) -> list[str]:
    """The object folders of the project: its own and the ones it borrows."""
    found = [str(objects)]
    listed = objects / "info" / "alternates"
    if listed.is_file():
        for line in listed.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                found.append(str((objects / line).resolve()))
    return found


@contextmanager
def temporary_worktree(
    root: Path, system: System, parent: Path | None = None
) -> Generator[Copy]:
    """A detached worktree of the ``HEAD`` of ``root``, deleted on exit.

    Raises :class:`NoCommit` without a commit and :class:`CopyError` if it
    cannot be made. ``parent`` is where the temporary folder goes (the system's
    by default). ``Copy.leftovers`` says what could not be deleted.
    """
    plain = {GUARD: "1"}
    if _git(system, root, plain, "rev-parse", "-q", "--verify", "HEAD").code != 0:
        raise NoCommit(str(root))
    where = _git(
        system,
        root,
        plain,
        "rev-parse",
        "--path-format=absolute",
        "--git-path",
        "objects",
    )
    if where.code != 0 or not where.out.strip():
        raise CopyError(f"git no dice dónde guarda sus objetos:\n{where.tail()}")
    temporary = Path(tempfile.mkdtemp(prefix=PREFIX, dir=parent))
    copy = Copy(
        temporary / "tree",
        {
            GUARD: "1",
            "GIT_OBJECT_DIRECTORY": str(temporary / "objects"),
            "GIT_ALTERNATE_OBJECT_DIRECTORIES": os.pathsep.join(
                _alternates(Path(where.out.strip()))
            ),
        },
    )
    try:
        (temporary / "objects").mkdir()  # without it git sees no repository
        added = _git(
            system,
            root,
            copy.env,
            "worktree",
            "add",
            "-q",
            "--detach",
            str(copy.path),
            "HEAD",
        )
    except BaseException:
        _clean(root, system, copy, temporary)
        raise
    if added.code != 0:
        _clean(root, system, copy, temporary)
        raise CopyError(f"git worktree add falló:\n{added.tail()}", copy.leftovers)
    try:
        yield copy
    finally:
        _clean(root, system, copy, temporary)


def _clean(root: Path, system: System, copy: Copy, temporary: Path) -> None:
    """Remove the worktree from the repository and delete the temporary folder."""
    if copy.path.exists():
        done = _git(
            system, root, copy.env, "worktree", "remove", "--force", str(copy.path)
        )
        if done.code != 0:
            copy.leftovers.append(
                "git no quitó el worktree; «git worktree prune» lo limpia:\n"
                + done.tail()
            )
    try:
        shutil.rmtree(temporary)
    except OSError as error:
        copy.leftovers.append(f"no se pudo borrar «{temporary}»: {error.strerror}")
