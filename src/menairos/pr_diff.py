"""The own diff of a pull request and its last review (hito-1.md 2.3, R-08).

A pull request whose branch was brought up to date with ``main``, without changes
of its own, keeps its verdict: ``revisar`` does not start a session (T-08), and
the merge job creates ``revision`` again at the new head (T-10). Both use these
functions, so it does not matter which one comes first.

**The own diff** of ``head`` is ``git diff merge-base(main, head) head``: what the
pull request brings, not what ``main`` brought. Its fingerprint is the SHA-256
of that patch without its ``index …`` lines, which change when ``main`` touched
the same file somewhere else. The line numbers of the hunks stay: if ``main``
moved a hunk, the pull request is reviewed again (decision of Pedro, T-08). A
false «changed» costs one review; a false «same» would skip one.

git runs on objects only (nothing is checked out), with no hooks, no
``fsmonitor``, no global or system configuration, no external diff and no
``textconv``: the commits of the pull request are data (note 1 of T-08).

**The last review** of a pull request is the head in the «Cabeza revisada» line
of the App's newest review comment (by run and attempt of its mark) whose
``sha`` has a ``revision`` check of the App. The comment says which head; the
check is what the ruleset counts.
"""

import hashlib
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from menairos import app_comments as ac
from menairos import markdown
from menairos.environment.github_settings import APP_ID
from menairos.github import GitHub
from menairos.session_bundle import git_environment
from menairos.task_context import is_app

REVIEW_CHECK = "revision"
"""The check of ``revisar``, which the ruleset requires from the App."""
SHA = re.compile(r"[0-9a-f]{40}")
TIMEOUT = 300

DIFF = (
    "diff",
    "--no-ext-diff",
    "--no-textconv",
    "--no-renames",
    "--binary",
    "--full-index",
    "--no-color",
    "--no-relative",
    "--diff-algorithm=myers",
    "--indent-heuristic",
    "--ignore-submodules=none",
    "--src-prefix=a/",
    "--dst-prefix=b/",
)
"""The same patch whatever the repository's configuration says."""
_INDEX = re.compile(rb"index [0-9a-f]+\.\.[0-9a-f]+(?: [0-7]{6})?")
_REVIEWED = re.compile(r"Cabeza revisada: `([0-9a-f]{40})`\.")


class DiffError(Exception):
    """git failed, or a commit is missing (exit code 2)."""


# ── git ─────────────────────────────────────────────────────────────────────


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            ["git", *args],
            cwd=repo,
            env=git_environment(),
            capture_output=True,
            timeout=TIMEOUT,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise DiffError(f"git {args[0]} no se pudo ejecutar: {error}") from None


def _ok(repo: Path, *args: str) -> bytes:
    done = _git(repo, *args)
    if done.returncode != 0:
        lines = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise DiffError(f"git {args[0]} falló: {(lines or ['—'])[-1]}")
    return done.stdout


def _check_sha(*shas: str) -> None:
    for sha in shas:
        if not SHA.fullmatch(sha):
            raise DiffError(f"«{sha}» no es el SHA completo de un commit")


def has_commit(repo: Path, sha: str) -> bool:
    """Whether commit ``sha`` is in the repository at ``repo``."""
    _check_sha(sha)
    return _git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode == 0


def is_ancestor(repo: Path, before: str, after: str) -> bool:
    """Whether ``before`` is ``after`` or one of its ancestors."""
    _check_sha(before, after)
    done = _git(repo, "merge-base", "--is-ancestor", before, after)
    if done.returncode not in (0, 1):
        raise DiffError(f"git merge-base falló con {before[:7]} y {after[:7]}")
    return done.returncode == 0


def parents(repo: Path, sha: str) -> list[str]:
    """The parents of commit ``sha``, in order."""
    _check_sha(sha)
    found = _ok(repo, "rev-list", "--parents", "-n", "1", sha).decode("ascii").split()
    _check_sha(*found)
    return found[1:]


def commit_time(repo: Path, sha: str) -> datetime | None:
    """The committer date of commit ``sha``, aware, or ``None`` if unreadable."""
    _check_sha(sha)
    text = _ok(repo, "show", "-s", "--format=%cI", sha).decode("ascii").strip()
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def tree(repo: Path, sha: str) -> str:
    """The tree of commit ``sha``."""
    _check_sha(sha)
    found = _ok(repo, "rev-parse", f"{sha}^{{tree}}").decode("ascii").strip()
    _check_sha(found)
    return found


def own_patch(repo: Path, main: str, head: str) -> bytes:
    """The own diff of ``head`` against ``main``, without its ``index`` lines."""
    base = merge_base(repo, main, head)
    patch = _ok(repo, *DIFF, base, head)
    lines = patch.split(b"\n")
    return b"\n".join(line for line in lines if not _INDEX.fullmatch(line))


def merge_base(repo: Path, main: str, head: str) -> str:
    """The commit ``head`` forked from ``main``."""
    _check_sha(main, head)
    for sha in (main, head):
        if not has_commit(repo, sha):
            raise DiffError(f"el commit {sha[:7]} no está en el repositorio")
    base = _ok(repo, "merge-base", main, head).decode("ascii").strip()
    _check_sha(base)
    return base


def own_files(repo: Path, main: str, head: str) -> list[str]:
    """Every path the own diff of ``head`` touches, both sides of a rename.

    With ``--no-renames`` a rename is a deletion and an addition, so both
    paths are listed. A name that is not UTF-8 keeps its other bytes as
    replacement characters: it can only match a protected path that has them.
    """
    base = merge_base(repo, main, head)
    names = _ok(repo, *DIFF, "--name-only", "-z", base, head)
    return sorted(
        {name.decode("utf-8", "replace") for name in names.split(b"\0") if name}
    )


def read_file(repo: Path, commit: str, path: str) -> bytes | None:
    """The bytes of ``path`` at ``commit``, or ``None`` if it has no such file."""
    _check_sha(commit)
    spec = f"{commit}:{path}"
    if _git(repo, "cat-file", "-e", spec).returncode != 0:
        return None
    if _ok(repo, "cat-file", "-t", spec).strip() != b"blob":
        return None
    return _ok(repo, "cat-file", "blob", spec)


def file_mode(repo: Path, commit: str, path: str) -> str | None:
    """The git mode of ``path`` at ``commit`` (``100644``, ``120000``…), or ``None``.

    A symbolic link is a blob too: :func:`read_file` gives the text of its
    target, which the author of the branch chooses, while a program on disk
    follows it. Its mode is ``120000``.
    """
    _check_sha(commit)
    folder, _, name = path.rpartition("/")
    tree = f"{commit}:{folder}" if folder else f"{commit}^{{tree}}"
    done = _git(repo, "ls-tree", "-z", tree)
    if done.returncode != 0:
        return None
    for entry in done.stdout.split(b"\0"):
        meta, _, entry_name = entry.partition(b"\t")
        if entry and entry_name.decode("utf-8", "replace") == name:
            return meta.split(b" ")[0].decode("ascii", "replace")
    return None


def symlinks(repo: Path, commit: str) -> list[str]:
    """Every symbolic link (mode ``120000``) in the whole tree of ``commit``.

    One ``git ls-tree -r``, so a link that no diff touches shows too: a program
    that follows it reads what the branch changed at its target (#188).
    """
    _check_sha(commit)
    listed = _ok(repo, "ls-tree", "-r", "-z", commit)
    found: list[str] = []
    for entry in listed.split(b"\0"):
        meta, _, name = entry.partition(b"\t")
        if entry and meta.split(b" ")[0] == b"120000":
            found.append(name.decode("utf-8", "replace"))
    return sorted(found)


def own_fingerprint(repo: Path, main: str, head: str) -> str:
    """The SHA-256 of :func:`own_patch`, in hex."""
    return hashlib.sha256(own_patch(repo, main, head)).hexdigest()


def same_own_diff(repo: Path, main: str, before: str, after: str) -> bool:
    """Whether ``after`` only brought ``main`` on top of ``before``.

    ``before`` has to be an ancestor of ``after`` (a forced push is reviewed
    again), and both own diffs, against the same ``main``, the same.
    """
    if not is_ancestor(repo, before, after):
        return False
    return own_fingerprint(repo, main, before) == own_fingerprint(repo, main, after)


# ── GitHub ──────────────────────────────────────────────────────────────────


def app_review_checks(client: GitHub, repo: str, sha: str) -> list[dict[str, Any]]:
    """Every ``revision`` check of the App at ``sha``, page by page."""
    return app_checks(client, repo, sha, REVIEW_CHECK)


def app_checks(
    client: GitHub, repo: str, sha: str, name: str, app_id: int = APP_ID
) -> list[dict[str, Any]]:
    """Every check called ``name`` of App ``app_id`` (ours by default) at ``sha``.

    Page by page: the answer is an object with ``total_count``, not a list; a
    check of another App with the same name does not count.
    """
    found: list[dict[str, Any]] = []
    page = 1
    while True:
        answer = client.get(
            f"repos/{repo}/commits/{sha}/check-runs",
            {
                "check_name": name,
                "app_id": app_id,
                "filter": "all",
                "per_page": 100,
                "page": page,
            },
        )
        runs = _dig(answer, "check_runs")
        if not isinstance(runs, list) or not runs:
            break
        found.extend(run for run in runs if isinstance(run, dict))  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
        total = _dig(answer, "total_count")
        if not isinstance(total, int) or len(found) >= total:
            break
        page += 1
    return [
        check
        for check in found
        if _dig(check, "app", "id") == app_id and check.get("name") == name
    ]


@dataclass(frozen=True)
class Review:
    """A review the App published: its head, run and attempt."""

    sha: str
    run: int
    attempt: int


def reviewed_head(body: str) -> str | None:
    """The «Cabeza revisada» of a review comment, outside code; or ``None``."""
    for line in markdown.parse(body).lines:
        if line.in_code:
            continue
        found = _REVIEWED.fullmatch(line.text.rstrip())
        if found:
            return found[1]
    return None


def reviews(client: GitHub, repo: str, number: int) -> list[Review]:
    """The App's review comments in pull request ``number``, newest first."""
    found: list[Review] = []
    for comment in client.get_all(f"repos/{repo}/issues/{number}/comments"):
        if not isinstance(comment, dict) or not is_app(comment):
            continue
        body = comment.get("body")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if not isinstance(body, str):
            continue
        mark = ac.read_mark(body)
        if mark is None or mark.kind != "revision":
            continue
        sha = reviewed_head(body)
        if sha is not None:
            found.append(Review(sha, mark.run, mark.attempt))
    return sorted(found, key=lambda r: (r.run, r.attempt), reverse=True)


def last_review(client: GitHub, repo: str, number: int) -> Review | None:
    """The newest review of ``number`` whose head has the App's ``revision``."""
    for review in reviews(client, repo, number):
        if app_review_checks(client, repo, review.sha):
            return review
    return None


def _dig(value: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return value  # pyright: ignore[reportUnknownVariableType]
