"""git for ``menairos cierre --aprobar``: one commit is the source, not the disk.

Whatever Pedro approves is in a commit: the head of the closing pull request,
or the tip of ``origin/main`` once it is merged. :class:`Checkout` extracts it
to a temporary folder (:meth:`Checkout.extract`), where the new files are
worked out, and then checks that nothing else can go with them:

* on disk, each file is as in that commit or already as worked out
  (:meth:`Checkout.unexpected`), and nothing else has changed;
* ``HEAD`` is that commit, or a single commit on top of it that changes exactly
  those files to exactly that content (:meth:`Checkout.is_closing_commit`): a
  closing that was cut short before its push.

Files are compared by their blob, as ``git add`` would store them, so a checkout
that converts line endings works too. The commit runs the hooks, and is checked
again before the push, because a hook may change it.
"""

import os
import shutil
import tarfile
from collections.abc import Mapping
from pathlib import Path

from menairos.closing_versions import VERSION_FILES
from menairos.environment.core import Result, System
from menairos.environment.github_layer import redact
from menairos.github import GIT_CREDENTIAL
from menairos.spec_validation import CONFIG_FILE, SPECS_DIR, UsageError

MAIN = "main"
ORIGIN_MAIN = f"refs/remotes/origin/{MAIN}"
SNAPSHOT = (CONFIG_FILE, SPECS_DIR, "docs/decisiones")
"""What the closing reads of the commit, besides the version files that exist
(:data:`menairos.closing_versions.VERSION_FILES`)."""
TIMEOUT = 120
SLOW_TIMEOUT = 900
"""For the network and the hooks: gitleaks may take minutes to compile (T-02)."""
PUSH = ("push", "--no-follow-tags", "--recurse-submodules=no", "origin")

_FILE_MODE = "100644"
_REGULAR_MODES = frozenset({"100644", "100755"})
_SHOWN = 5


class GitProblem(Exception):
    """git failed or the checkout is not as expected; ``code`` says which."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def shown(items: list[str]) -> str:
    """The first items, and how many more there are."""
    more = f" y {len(items) - _SHOWN} más" if len(items) > _SHOWN else ""
    return f"{', '.join(items[:_SHOWN])}{more}"


class Checkout:
    """The project's clone: ``root`` is its top folder."""

    def __init__(self, root: Path, system: System) -> None:
        self.root = root
        self.system = system
        top = self._git("rev-parse", "--show-toplevel")
        if top.code != 0:
            raise UsageError(f"«{root}» no es un repositorio git")
        if system.resolve(Path(top.out.rstrip("\n"))) != system.resolve(root):
            raise UsageError(
                f"«{root}» no es la raíz de su repositorio git: usa --raiz con ella"
            )

    def _git(self, *args: str, timeout: float = TIMEOUT) -> Result:
        return self.system.run(["git", *args], self.root, timeout)

    def _ok(self, *args: str, timeout: float = TIMEOUT) -> str:
        done = self._git(*args, timeout=timeout)
        if done.code != 0:
            raise GitProblem("git", f"git {args[0]} falló: {redact(done.tail())}")
        return done.out

    # ── Reading ─────────────────────────────────────────────────────────

    def head(self) -> str:
        """The commit of ``HEAD``."""
        return self._ok("rev-parse", "--verify", "HEAD").strip()

    def branch(self) -> str | None:
        """The current branch, or ``None`` if ``HEAD`` is detached."""
        done = self._git("symbolic-ref", "--short", "-q", "HEAD")
        return (done.out.strip() or None) if done.code == 0 else None

    def has_commit(self, sha: str) -> bool:
        """Whether the commit is in this clone."""
        return self._git("cat-file", "-e", f"{sha}^{{commit}}").code == 0

    def main_tip(self) -> str | None:
        """The last known commit of ``origin/main``."""
        done = self._git("rev-parse", "--verify", "--quiet", ORIGIN_MAIN)
        return (done.out.strip() or None) if done.code == 0 else None

    def show(self, commit: str, path: str) -> bytes | None:
        """The file ``path`` of ``commit``, or ``None`` if it is not there."""
        done = self._git("show", f"{commit}:{path}")
        return done.out.encode("utf-8") if done.code == 0 else None

    def contains(self, commit: str, ancestor: str) -> bool:
        """Whether ``ancestor`` is in the history of ``commit``."""
        return self._git("merge-base", "--is-ancestor", ancestor, commit).code == 0

    def ahead(self, base: str) -> list[str]:
        """One line for each commit of ``HEAD`` that is not in ``base``."""
        return self._ok("log", "--oneline", f"{base}..HEAD").splitlines()

    def day(self, commit: str) -> str:
        """The date of a commit (``AAAA-MM-DD``): the same on every run."""
        return self._ok("show", "-s", "--format=%cs", commit).strip()

    def changed(self) -> list[str]:
        """Every path that is not as in ``HEAD``, untracked files included."""
        out = self._ok(
            "--no-optional-locks",
            "status",
            "--porcelain",
            "-z",
            "--no-renames",
            "--untracked-files=all",
        )
        return [entry[3:] for entry in out.split("\0") if entry]

    def extract(self, commit: str, folder: Path) -> None:
        """Write what the closing reads of ``commit`` in ``folder``, as checked out."""
        archive = folder.with_suffix(".tar")
        self._ok(
            "archive",
            "--format=tar",
            f"--output={archive}",
            commit,
            "--",
            *SNAPSHOT,
            *self._version_files(commit),
        )
        with tarfile.open(archive) as tar:
            tar.extractall(folder, filter="data")

    def _version_files(self, commit: str) -> list[str]:
        """The version files of the project that exist in ``commit``.

        ``git archive`` fails for a path that is not there, so they are looked up
        first. A link or a folder with such a name is not read: it stops the closing.
        """
        out = self._ok("ls-tree", "-z", commit, "--", *VERSION_FILES)
        found: list[str] = []
        for entry in out.split("\0"):
            if not entry:
                continue
            meta, _, path = entry.partition("\t")
            if meta.split()[0] not in _REGULAR_MODES or path not in VERSION_FILES:
                raise GitProblem(
                    "fichero-de-version",
                    f"«{path}» no es un fichero normal en el commit del cierre",
                )
            found.append(path)
        return found

    # ── Comparing ───────────────────────────────────────────────────────

    def unexpected(self, changes: Mapping[str, bytes], base: Path) -> list[str]:
        """The files on disk that are neither as in ``base`` nor as worked out."""
        return [
            path
            for path, new in changes.items()
            if content(self.root / path) not in (content(base / path), new)
        ]

    def is_closing_commit(
        self, base: str, changes: Mapping[str, bytes], folder: Path
    ) -> bool:
        """Whether ``HEAD`` is ``base`` plus exactly ``changes``, in one commit.

        ``folder`` is a temporary one, to hash the content that is expected.
        """
        parents = self._ok("rev-list", "--parents", "-n", "1", "HEAD").split()
        if parents[1:] != [base]:
            return False
        raw = self._ok("diff-tree", "-r", "-z", "--raw", "--no-renames", base, "HEAD")
        fields = raw.split("\0")
        found: dict[str, str] = {}
        for meta, path in zip(fields[::2], fields[1::2], strict=False):
            old_mode, new_mode, _, blob, kind = meta.removeprefix(":").split()
            expected_mode = _FILE_MODE if kind == "A" else old_mode
            if kind not in ("A", "M") or new_mode != expected_mode:
                return False
            found[path] = blob
        if found.keys() != changes.keys():
            return False
        # As full ids: diff-tree gives them whole in its raw format.
        return all(
            found[path] == self._blob(path, data, folder)
            for path, data in changes.items()
        )

    def _blob(self, path: str, data: bytes, folder: Path) -> str:
        """The id of ``data`` as ``git add`` would store it at ``path``."""
        sample = folder / "contenido"
        sample.write_bytes(data)
        return self._ok("hash-object", f"--path={path}", "--", str(sample)).strip()

    # ── Writing ─────────────────────────────────────────────────────────

    def fetch_main(self) -> None:
        """Bring ``origin/main``; it touches neither a branch nor the disk."""
        order = ("fetch", "--no-tags", "origin", f"refs/heads/{MAIN}:{ORIGIN_MAIN}")
        done = self._git(*GIT_CREDENTIAL, *order, timeout=SLOW_TIMEOUT)
        if done.code != 0:
            raise GitProblem("git", f"git fetch falló: {redact(done.tail())}")

    def write(self, changes: Mapping[str, bytes]) -> None:
        """Write the files, each one whole or not at all."""
        for path, data in changes.items():
            target = self.root / path
            if content(target) == data:
                continue
            temporary = target.with_name(f".{target.name}.menairos")
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                temporary.write_bytes(data)
                if target.exists():
                    shutil.copymode(target, temporary)
                os.replace(temporary, target)
            except OSError as error:
                raise GitProblem(
                    "disco",
                    f"no se puede escribir «{path}»: {error.strerror or error}",
                ) from error
            finally:
                if temporary.is_file():
                    temporary.unlink()

    def commit(self, message: str, paths: list[str]) -> None:
        """Commit only ``paths``, with the hooks."""
        self._ok("add", "--", *paths)
        self._ok(*commit_order(message, paths), timeout=SLOW_TIMEOUT)

    def push(self, branch: str) -> None:
        """Push only ``branch``, never forced, with the session of the GitHub CLI."""
        done = self._git(*GIT_CREDENTIAL, *push_order(branch), timeout=SLOW_TIMEOUT)
        if done.code != 0:
            raise GitProblem(
                "push",
                f"git push falló: {redact(done.tail())}. No se ha fusionado nada",
            )


def commit_order(message: str, paths: list[str]) -> tuple[str, ...]:
    """The arguments of the commit of the closing."""
    return ("commit", "--quiet", "-m", message, "--", *paths)


def push_order(branch: str) -> tuple[str, ...]:
    """The arguments of its push, without the credential options."""
    return (*PUSH, f"refs/heads/{branch}:refs/heads/{branch}")


def content(path: Path) -> bytes | None:
    """The bytes of a file, or ``None`` if it does not exist or is not a file."""
    try:
        return path.read_bytes()
    except FileNotFoundError, IsADirectoryError, NotADirectoryError:
        return None
    except OSError as error:
        raise GitProblem(
            "disco", f"no se puede leer «{path}»: {error.strerror or error}"
        ) from error
