"""git for ``menairos publicar``: an empty repository, a bundle and one push.

The publisher never checks out the project: it starts an empty repository in a
temporary folder, brings ``main`` (and the branch, if it is already on GitHub)
from ``origin``, reads the session's bundle there, and pushes one branch. It
runs nothing of the project:

* every order carries ``-c core.hooksPath=/dev/null``, which beats any other
  configuration (an empty value would make git look for hooks in ``/``);
* the global and system configuration files are not read
  (``GIT_CONFIG_GLOBAL`` and ``GIT_CONFIG_NOSYSTEM``): nothing of the runner can
  add a hook, a ``core.fsmonitor`` or a credential helper;
* the orders that reach the network use only the session of the GitHub CLI
  (``GIT_CREDENTIAL``), which in the workflow holds the App's token;
* the push is never forced, and ``--porcelain`` tells a push GitHub refused
  apart from a failure to reach it.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from menairos.environment.core import Result, System
from menairos.environment.github_layer import redact
from menairos.github import GIT_CREDENTIAL

NO_HOOKS = ("-c", "core.hooksPath=/dev/null")
ISOLATED = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
"""The environment of every git order of the publisher."""
LOCAL_BRANCH = "refs/publicador/rama"
"""Where the branch of the bundle is kept: not a branch, so nothing checks it out."""
TIMEOUT = 120
NETWORK_TIMEOUT = 900


class GitFailure(Exception):
    """git failed for a reason that is not the session's (exit code 2)."""


@dataclass(frozen=True)
class Pushed:
    """What a push did: ``refused`` is GitHub's answer when it refused it."""

    refused: str | None


class Workspace:
    """An empty repository whose ``origin`` is the project on GitHub."""

    def __init__(self, folder: Path, repo: str, system: System) -> None:
        self.folder = folder
        self.system = system
        self._ok("init", "--quiet", str(folder), cwd=folder.parent)
        self._ok("remote", "add", "origin", f"https://github.com/{repo}.git")

    # ── Running git ─────────────────────────────────────────────────────

    def _git(
        self,
        *args: str,
        network: bool = False,
        cwd: Path | None = None,
        env: Mapping[str, str] | None = None,
    ) -> Result:
        credential = GIT_CREDENTIAL if network else ()
        return self.system.run(
            ["git", *credential, *NO_HOOKS, *args],
            cwd or self.folder,
            NETWORK_TIMEOUT if network else TIMEOUT,
            {**(env or {}), **ISOLATED},
        )

    def _ok(
        self,
        *args: str,
        network: bool = False,
        cwd: Path | None = None,
        env: Mapping[str, str] | None = None,
    ) -> str:
        done = self._git(*args, network=network, cwd=cwd, env=env)
        if done.code != 0:
            raise GitFailure(f"git {args[0]} falló: {redact(done.tail())}")
        return done.out

    # ── origin ──────────────────────────────────────────────────────────

    def fetch_main(self) -> str:
        """Bring ``main`` from ``origin``; its commit."""
        self._ok(
            "fetch",
            "--no-tags",
            "origin",
            "+refs/heads/main:refs/remotes/origin/main",
            network=True,
        )
        return self.commit("refs/remotes/origin/main") or ""

    def fetch_branch(self, branch: str) -> str | None:
        """Bring ``branch`` from ``origin`` if it is there; its commit or ``None``."""
        listed = self._ok(
            "ls-remote", "--heads", "origin", f"refs/heads/{branch}", network=True
        )
        if not listed.strip():
            return None
        target = f"refs/remotes/origin/{branch}"
        self._ok(
            "fetch",
            "--no-tags",
            "origin",
            f"+refs/heads/{branch}:{target}",
            network=True,
        )
        return self.commit(target)

    def push(self, branch: str) -> Pushed:
        """Push :data:`LOCAL_BRANCH` to ``branch``, never forced."""
        done = self._git(
            "push",
            "--porcelain",
            "--no-follow-tags",
            "--recurse-submodules=no",
            "origin",
            f"{LOCAL_BRANCH}:refs/heads/{branch}",
            network=True,
        )
        for line in done.out.splitlines():
            flag, _, rest = line.partition("\t")
            if flag == "!":
                return Pushed(rest.rpartition("\t")[2] or "rechazado")
        if done.code != 0:
            raise GitFailure(f"git push falló: {redact(done.tail())}")
        return Pushed(None)

    # ── The bundle ──────────────────────────────────────────────────────

    def bundle_heads(self, bundle: Path) -> list[tuple[str, str]] | None:
        """Each ``(commit, ref)`` of the bundle, or ``None`` if it cannot be read."""
        done = self._git("bundle", "list-heads", str(bundle))
        if done.code != 0:
            return None
        heads: list[tuple[str, str]] = []
        for line in done.out.splitlines():
            commit, _, ref = line.partition(" ")
            heads.append((commit, ref))
        return heads

    def take_bundle(self, bundle: Path, ref: str) -> str | None:
        """Keep ``ref`` of the bundle in :data:`LOCAL_BRANCH`; ``None`` if it fails.

        It fails if the bundle needs commits this repository does not have.
        """
        if self._git("bundle", "verify", "--quiet", str(bundle)).code != 0:
            return None
        done = self._git("fetch", "--no-tags", str(bundle), f"+{ref}:{LOCAL_BRANCH}")
        return self.commit(LOCAL_BRANCH) if done.code == 0 else None

    # ── Reading ─────────────────────────────────────────────────────────

    def commit(self, name: str) -> str | None:
        """The commit of a name, or ``None`` if there is none."""
        done = self._git("rev-parse", "--verify", "--quiet", f"{name}^{{commit}}")
        return done.out.strip() or None if done.code == 0 else None

    def contains(self, commit: str, ancestor: str) -> bool:
        """Whether ``ancestor`` is in the history of ``commit``."""
        return self._git("merge-base", "--is-ancestor", ancestor, commit).code == 0

    def show(self, commit: str, path: str) -> str | None:
        """A file of a commit, or ``None`` if it is not there."""
        done = self._git("show", f"{commit}:{path}")
        return done.out if done.code == 0 else None

    def changes(self, tip: str, *known: str) -> list[tuple[str, str, str]]:
        """What each commit of ``tip`` that is in none of ``known`` writes.

        One ``(mode, blob, path)`` per path a commit changes, against each of its
        parents (``-m``: a merge too), without renames; a removed path has mode
        ``000000``. Commit by commit, not the net change: a file added and then
        removed travels in the push all the same.
        """
        out = self._ok(
            "-c",
            "core.quotePath=false",
            "log",
            "-z",
            "-m",
            "--raw",
            "--no-renames",
            "--no-abbrev",
            "--format=",
            tip,
            *(f"^{commit}" for commit in known),
            "--",
        )
        found: list[tuple[str, str, str]] = []
        tokens = iter(out.split("\0"))
        for token in tokens:
            meta = token.lstrip("\n")
            if not meta.startswith(":"):
                continue
            fields = meta[1:].split()
            path = next(tokens, "")
            if len(fields) != 5 or not path:
                raise GitFailure("git log dio una línea que no se entiende")
            found.append((fields[1], fields[3], path))
        return found

    def tree(self, commit: str) -> dict[str, tuple[str, str]]:
        """Each path of ``commit`` with its ``(mode, object)``."""
        out = self._ok("-c", "core.quotePath=false", "ls-tree", "-r", "-z", commit)
        found: dict[str, tuple[str, str]] = {}
        for entry in out.split("\0"):
            meta, tab, path = entry.partition("\t")
            fields = meta.split()
            if tab and len(fields) == 3:
                found[path] = (fields[0], fields[2])
        return found

    def add_files(
        self,
        parent: str,
        files: Mapping[str, bytes],
        message: str,
        identity: tuple[str, str],
        scratch: Path,
    ) -> str:
        """A commit on ``parent`` that adds ``files``, kept in :data:`LOCAL_BRANCH`.

        Deterministic: its author and committer are ``identity`` (name, email),
        with the committer date of ``parent``, so the same files on the same
        parent give the same commit. Raises :class:`GitFailure` if git fails.
        """
        index = {"GIT_INDEX_FILE": str(scratch / "indice")}
        date = self._ok("log", "-1", "--format=%cd", "--date=raw", parent).strip()
        self._ok("read-tree", parent, env=index)
        blob = scratch / "fichero"
        for path, data in files.items():
            blob.write_bytes(data)
            sha = self._ok("hash-object", "-w", "--no-filters", "--", str(blob))
            entry = f"100644,{sha.strip()},{path}"
            self._ok("update-index", "--add", "--cacheinfo", entry, env=index)
        tree = self._ok("write-tree", env=index).strip()
        name, email = identity
        who = {
            "GIT_AUTHOR_NAME": name,
            "GIT_AUTHOR_EMAIL": email,
            "GIT_AUTHOR_DATE": date,
            "GIT_COMMITTER_NAME": name,
            "GIT_COMMITTER_EMAIL": email,
            "GIT_COMMITTER_DATE": date,
        }
        commit = self._ok(
            "commit-tree", "--no-gpg-sign", tree, "-p", parent, "-m", message, env=who
        ).strip()
        self._ok("update-ref", LOCAL_BRANCH, commit)
        return commit

    def changed(self, base: str, tip: str) -> list[str] | None:
        """The paths that change from ``base`` to ``tip``; ``None`` if git fails.

        Without renames: a moved file is a path that goes and one that comes.
        """
        done = self._git(
            "-c",
            "core.quotePath=false",
            "diff",
            "--name-only",
            "--no-renames",
            "-z",
            base,
            tip,
            "--",
        )
        if done.code != 0:
            return None
        return [path for path in done.out.split("\0") if path]
