"""``menairos sesion bundle``: the branch of a session, as a git bundle (T-06).

After the session, outside the sandbox, the workflow bundles the task's branch
for the publisher (``rama.bundle``, one ref; anexo de T-05). The project is the
session's checkout, which the model could change, so:

* git runs with an environment built from scratch: no token, no system or
  global configuration, ``core.hooksPath=/dev/null`` and
  ``core.fsmonitor=false``. It never works in the checkout: an empty bare
  repository fetches the branch from it, and the bundle is made there;
* the branch must start from the expected ``main``; a correction
  (``corregir``, T-10) from the head of the pull request (``head``): its
  branch is a fast forward of that head, which may be behind ``main``. So is
  an ``implementar`` that continues from the branch an escalation saved
  (#212): ``head`` is where it started;
* no commit of ``base..rama`` (``base`` is ``main`` or the head) may touch what
  Claude Code creates in the project to protect it (:data:`SANDBOX_NAMES`), nor
  ``.claude-pr/``, where claude-code-action leaves the files of a pull request
  (:data:`ACTION_NAMES`), unless that path is already in the base or in ``main``:
  it is the project's (decision of Pedro, T-06-D15 and T-06-D22). Every commit
  is looked at, merges included (``-m``), not only the net diff.

The publisher checks the bundle again; this step keeps a branch with those
files from ever reaching it.
"""

import os
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

SANDBOX_NAMES = frozenset(
    {
        # The sandbox (sandbox-runtime, DANGEROUS_FILES and folders).
        ".gitconfig",
        ".gitmodules",
        ".bashrc",
        ".bash_profile",
        ".zshrc",
        ".zprofile",
        ".profile",
        ".ripgreprc",
        ".mcp.json",
        ".vscode",
        ".idea",
        # The credential scrub: empty stubs, and node_modules/.bin.
        "bunfig.toml",
        "package.json",
        ".npmrc",
        ".yarnrc",
        ".yarnrc.yml",
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        ".env",
        ".env.local",
        ".env.development",
        ".env.development.local",
        ".env.test",
        ".env.test.local",
        ".env.production",
        ".env.production.local",
        "node_modules",
    }
)
"""First-level names Claude Code creates in the project (binary 2.1.332; V11 of
T-06 saw each of them in the runner, with 2.1.337)."""

ACTION_NAMES = frozenset({".claude-pr"})
"""First-level names claude-code-action creates: with an event of a pull
request it copies the pull request's sensitive files to ``.claude-pr/`` (code
of ``d305b0f``, T-08). A correction never runs with such an event (T-10), and
its bundle refuses them anyway."""

GIT_CONFIG = (
    ("core.hooksPath", "/dev/null"),
    ("core.fsmonitor", "false"),
)
SHA = re.compile(r"[0-9a-f]{40}")
TIMEOUT = 300
SHOWN = 20
"""Paths shown when a branch is refused; the rest are counted."""


class BundleError(Exception):
    """The bundle cannot be made for a reason that is not the branch (exit 2)."""


@dataclass
class Bundled:
    """What :func:`bundle` did: ``written`` is ``None`` if there is no bundle."""

    written: Path | None = None
    branch_found: bool = True
    refused: list[str] = field(default_factory=list[str])


def git_environment() -> dict[str, str]:
    """The whole environment of every git order: nothing of the job's."""
    env = {
        "PATH": "/usr/bin:/bin",
        "LC_ALL": "C",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_COUNT": str(len(GIT_CONFIG)),
    }
    for index, (key, value) in enumerate(GIT_CONFIG):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return env


def bundle(
    project: Path, branch: str, main: str, target: Path, head: str | None = None
) -> Bundled:
    """Bundle ``refs/heads/<branch>`` of ``project`` into ``target``, if allowed.

    ``head``: with a correction, the head of the pull request it started from,
    or the saved branch an ``implementar`` continues from (#212), which the
    branch has to contain (instead of ``main``).
    """
    for sha in (main, *([head] if head is not None else [])):
        if not SHA.fullmatch(sha):
            raise BundleError(f"«{sha}» no es el SHA completo de un commit")
    if target.exists() or target.is_symlink():
        raise BundleError(f"«{target}» ya existe")
    ref = f"refs/heads/{branch}"
    if branch.startswith("-") or (
        _git(["check-ref-format", ref], Path.cwd()).returncode != 0
    ):
        raise BundleError(f"«{branch}» no es un nombre de rama válido")
    with tempfile.TemporaryDirectory(prefix="menairos-bundle-") as folder:
        repo = Path(folder) / "repo.git"
        _ok(["init", "--quiet", "--bare", str(repo)], Path(folder))
        listed = _ok(["ls-remote", "--heads", str(project.resolve()), ref], repo)
        if not listed.strip():
            return Bundled(branch_found=False)
        _ok(
            ["fetch", "--quiet", "--no-tags", str(project.resolve()), f"+{ref}:{ref}"],
            repo,
        )
        if head is not None:
            # main, to tell the project's paths; by its SHA, never by a ref the
            # session could have moved.
            _ok(["fetch", "--quiet", "--no-tags", str(project.resolve()), main], repo)
            if _git(["merge-base", "--is-ancestor", head, ref], repo).returncode != 0:
                return Bundled(
                    refused=[f"la rama no avanza desde la cabeza del PR ({head[:7]})"]
                )
            refused = _sandbox_paths(repo, head, ref, main)
        else:
            # Only the branch was fetched: main is there only if it is an
            # ancestor, and merge-base fails too when main is missing.
            if _git(["merge-base", "--is-ancestor", main, ref], repo).returncode != 0:
                return Bundled(refused=[f"la rama no parte de main ({main[:7]})"])
            refused = _sandbox_paths(repo, main, ref, main)
        if refused:
            return Bundled(refused=refused)
        _ok(["bundle", "create", "--quiet", str(target.resolve()), ref], repo)
    return Bundled(written=target)


def _sandbox_paths(repo: Path, base: str, ref: str, main: str) -> list[str]:
    """Paths of ``base..ref`` that Claude Code or the action create, and that
    neither ``base`` nor ``main`` has."""
    log = _ok(
        [
            "log",
            "-z",
            "-m",
            "--no-renames",
            "--format=",
            "--name-only",
            f"{base}..{ref}",
        ],
        repo,
    )
    found: list[str] = []
    for path in dict.fromkeys(p.strip("\n") for p in log.split("\0") if p.strip()):
        top = path.split("/", 1)[0]
        if top not in SANDBOX_NAMES | ACTION_NAMES and "node_modules" not in (
            path.split("/")
        ):
            continue
        if any(
            _git(["cat-file", "-e", f"{known}:{path}"], repo).returncode == 0
            for known in dict.fromkeys((base, main))
        ):
            continue  # already in the base or in main: the project's own
        found.append(path)
    return found


def _git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["git", *args],
            cwd=cwd,
            env=git_environment(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise BundleError(f"git {args[0]} no se pudo ejecutar: {error}") from None


def _ok(args: list[str], cwd: Path) -> str:
    done = _git(args, cwd)
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).strip().splitlines()[-1:] or ["—"]
        raise BundleError(f"git {args[0]} falló: {detail[0]}")
    return done.stdout


def shown(path: str) -> str:
    """A path of the model, safe for a log line (no control characters)."""
    return path.encode("unicode_escape").decode("ascii")
