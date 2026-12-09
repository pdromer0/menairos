"""The anti-loop: stops a Bash command that keeps failing with nothing changed.

``PostToolUse`` and ``PostToolUseFailure`` note every Bash command with its exit
code and a fingerprint of the working tree; ``PreToolUse`` denies a command
that already failed ``anti_bucle_repeticiones`` times in a row (3 by default)
while the tree is still the same (hito-0.md 5.5). The notes are in
``.cache/menairos/anti-bucle.jsonl``. ``PostToolUse`` only runs when the tool
succeeded; a failed Bash goes to ``PostToolUseFailure``, whose ``error`` starts
with ``Exit code N`` (https://code.claude.com/docs/en/hooks.md).

In GitHub Actions the fingerprint does not use git, whose configuration is the
model's there (T-06): it walks the tree in Python, without following links and
leaving out ``.git``, caches, virtual environments and test artefacts, and takes
each regular file's path and content. The notes go to ``RUNNER_TEMP``, outside
the project: the hook runs outside the sandbox, and in the project the model
could put a link where the notes are written. Without ``RUNNER_TEMP`` the guard
does nothing there.
"""

import hashlib
import json
import os
import re
import stat
from pathlib import Path
from typing import Any

from menairos.environment import UsageError, read_config
from menairos.hooks.common import Context, Result, answer, git
from menairos.schemas import apply_defaults

EVENTS = ("PreToolUse", "PostToolUse", "PostToolUseFailure")
LOG = ".cache/menairos/anti-bucle.jsonl"
KEEP = 500
"""Notes kept; the file is cut to this when it reaches twice as many."""
IGNORED = ":(exclude).cache/menairos"
"""Left out of the fingerprint: the notes themselves live in the tree."""
FILE_LIMIT = 1 << 20
"""Bytes of an untracked file that go into the fingerprint (and its size)."""
SHOWN = 200
"""Characters of the command shown in the message."""
SKIPPED = frozenset(
    {
        ".git",
        ".cache",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        "dist",
        "build",
        "htmlcov",
        ".hypothesis",
        ".tox",
        ".nox",
        ".coverage",
    }
)
"""Names the tree walk of Actions leaves out, as ``.gitignore`` usually does:
folders, and test artefacts that change on every run."""
ACTIONS_LOG = "menairos-anti-bucle.jsonl"
"""The notes in Actions, in ``RUNNER_TEMP``."""
WALK_LIMIT = 50_000
"""Entries the tree walk looks at; past it, no fingerprint (the guard is off)."""

MANUAL = (
    "Para: no lo lances otra vez. Cuéntale a Pedro qué falla y qué has probado, y "
    "pregúntale cómo seguir."
)
"""What the guard says out of Actions: Pedro is in the session."""
AUTOMATIC = (
    "Es un escalado (modo automático): no lo lances otra vez ni por otra vía. "
    "Acaba con `resultado: escalado` si tu papel lo admite (`implementar`, o "
    "`corregir` de una tarea), y cuenta en el contexto qué falla y qué has "
    "probado; si no (`revisar`, `cerrar` o `corregir` del cierre), con "
    "`resultado: fallo` y ese motivo."
)
"""What it says in Actions, where every session is automatic (T-14): nobody
answers in the session, so it escalates instead of stopping (hito-1.md 4.1)."""

_EXIT_CODE = re.compile(r"Exit code (\d+)")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


def on_loop(ctx: Context) -> Result:
    """Note a Bash command that ran or deny one that keeps failing."""
    if ctx.text("tool_name") != "Bash":
        return Result()
    event = ctx.text("hook_event_name")
    command = ctx.tool_input.get("command")
    command = command.strip() if isinstance(command, str) else ""
    if not command or event not in EVENTS:
        return Result()
    if ctx.actions and ctx.temp is None:
        return Result()
    fingerprint = _tree(ctx.root) if ctx.actions else _fingerprint(ctx.root)
    if fingerprint is None:
        return Result()
    session = ctx.text("session_id")
    if event == "PreToolUse":
        return _check(ctx, session, command, fingerprint)
    if event == "PostToolUse":
        _note(_log(ctx), session, command, 0, fingerprint)
    elif event == "PostToolUseFailure" and ctx.data.get("is_interrupt") is not True:
        error = ctx.text("error")
        found = _EXIT_CODE.match(error)
        code = int(found[1]) if found else -1
        _note(_log(ctx), session, command, code, fingerprint)
    return Result()


def _check(ctx: Context, session: str, command: str, fingerprint: str) -> Result:
    repetitions = _repetitions(ctx)
    mine = [
        n
        for n in _read(_log(ctx))
        if n["session"] == session and n["command"] == command
    ]
    last = mine[-repetitions:]
    if len(last) < repetitions or not all(
        n["exit"] != 0 and n["tree"] == fingerprint for n in last
    ):
        return Result()
    what = (
        f"Menairos (anti-bucle): `{_shown(command)}` ya ha fallado {repetitions} "
        "veces seguidas sin que cambie ningún fichero. "
    )
    return answer(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": what
                + (AUTOMATIC if ctx.actions else MANUAL),
            }
        }
    )


def _repetitions(ctx: Context) -> int:
    try:
        config = apply_defaults("menairos", read_config(ctx.root))
        return int(config["guardarrailes"]["anti_bucle_repeticiones"])
    except UsageError, KeyError, TypeError, ValueError:
        return 3  # a broken configuration does not switch the guard off


def _shown(command: str) -> str:
    text = _CONTROL.sub(" ", command).replace("`", "'")
    return text if len(text) <= SHOWN else text[:SHOWN] + "…"


def _log(ctx: Context) -> Path:
    """Where the notes go: ``RUNNER_TEMP`` in Actions, the project elsewhere."""
    if ctx.actions and ctx.temp is not None:
        return ctx.temp / ACTIONS_LOG
    return ctx.root / LOG


def _read(path: Path) -> list[dict[str, Any]]:
    """The notes of the log; a line that is not a well-formed note is skipped."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    notes = []
    for line in lines:
        try:
            note = json.loads(line)
        except ValueError:
            continue
        if (
            isinstance(note, dict)
            and isinstance(note.get("session"), str)
            and isinstance(note.get("command"), str)
            and isinstance(note.get("exit"), int)
            and isinstance(note.get("tree"), str)
        ):
            notes.append(note)
    return notes


def _note(path: Path, session: str, command: str, code: int, tree: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(
        {"session": session, "command": command, "exit": code, "tree": tree},
        ensure_ascii=False,
    )
    with path.open("a", encoding="utf-8") as log:
        log.write(line + "\n")
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if len(lines) >= 2 * KEEP:
        temporary = path.with_suffix(f".{os.getpid()}.tmp")
        temporary.write_text("\n".join(lines[-KEEP:]) + "\n", encoding="utf-8")
        os.replace(temporary, path)  # atomic: no reader sees half a file


def _fingerprint(root: Path) -> str | None:
    """A hash of the uncommitted state; ``None`` if git cannot tell.

    ``git status --porcelain`` and ``git diff HEAD`` (staged and not), plus the
    content of the untracked files, which ``git diff`` does not show.
    """
    exclude = ["--", ".", IGNORED]
    status = git(root, "status", "--porcelain", *exclude)
    if status is None:
        return None
    diff = git(root, "diff", "HEAD", *exclude)
    if diff is None:  # no commits yet
        unstaged = git(root, "diff", *exclude)
        staged = git(root, "diff", "--cached", *exclude)
        if unstaged is None or staged is None:
            return None
        diff = unstaged + staged
    listed = git(root, "ls-files", "--others", "--exclude-standard", "-z", *exclude)
    if listed is None:
        return None
    digest = hashlib.sha256()
    for part in (status, diff):
        digest.update(part.encode("utf-8", "replace") + b"\0")
    for name in sorted(filter(None, listed.split("\0"))):
        digest.update(name.encode("utf-8", "replace") + b"\0")
        digest.update(_content(root / name))
    return digest.hexdigest()


def _tree(root: Path) -> str | None:
    """A hash of the tree without git: each path and kind, and regular files' content.

    ``os.walk`` does not follow links, and only regular files are opened, without
    following links and without blocking: a FIFO or a link planted by the model
    is only a name. ``None`` past :data:`WALK_LIMIT`.
    """
    digest = hashlib.sha256()
    seen = 0
    for folder, dirs, names in os.walk(root, onerror=None, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not _skipped(d))
        for name in sorted([*(n for n in names if not _skipped(n)), *dirs]):
            seen += 1
            if seen > WALK_LIMIT:
                return None
            path = os.path.join(folder, name)
            try:
                info = os.lstat(path)
            except OSError:
                continue
            kind = "d" if stat.S_ISDIR(info.st_mode) else "f"
            relative = os.path.relpath(path, root)
            digest.update(f"{relative}\0{kind}\0".encode())
            if stat.S_ISREG(info.st_mode):
                digest.update(_regular(path) + b"\0")
    return digest.hexdigest()


def _regular(path: str) -> bytes:
    """Size and first bytes of a regular file, opened without following links."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        handle = os.open(path, flags)
    except OSError:
        return b"-"
    try:
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            return b"-"
        size = os.fstat(handle).st_size
        return str(size).encode() + os.read(handle, FILE_LIMIT)
    except OSError:
        return b"-"
    finally:
        os.close(handle)


def _skipped(name: str) -> bool:
    return name in SKIPPED or name.endswith(("_cache", ".egg-info"))


def _content(path: Path) -> bytes:
    try:
        if path.is_symlink() or not path.is_file():
            return b"-"
        with path.open("rb") as handle:
            return str(path.stat().st_size).encode() + handle.read(FILE_LIMIT)
    except OSError:
        return b"-"
