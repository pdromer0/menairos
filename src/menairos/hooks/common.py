"""What the hooks share: the event, the project root, git and the answers.

Claude Code runs a hook as a command, gives it a JSON event on stdin and reads
its exit code and its stdout (https://code.claude.com/docs/en/hooks.md). A hook
here never raises: its answer is a :class:`Result`.
"""

import json
import os
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from menairos.session_place import in_actions

CONFIG_FILE = "menairos.toml"
GIT_TIMEOUT = 30


@dataclass(frozen=True)
class Result:
    """What a hook answers: the exit code and what goes to stdout and stderr."""

    code: int = 0
    out: str = ""
    err: str = ""


def answer(payload: Mapping[str, Any]) -> Result:
    """A successful answer with a JSON body (exit code 0)."""
    return Result(0, json.dumps(payload, ensure_ascii=False) + "\n")


def notice(message: str) -> Result:
    """Exit 0 with a message for the user (``systemMessage``)."""
    return answer({"systemMessage": message})


@dataclass(frozen=True)
class Context:
    """The event Claude Code sent and the root of the Menairos project."""

    root: Path
    data: Mapping[str, Any]
    actions: bool = False
    """In GitHub Actions: nothing of the project and no ``git`` (T-06)."""
    temp: Path | None = None
    """In Actions, ``RUNNER_TEMP``: where the hooks keep their notes, out of the
    project, which the session can write and fill with links."""

    @property
    def tool_input(self) -> Mapping[str, Any]:
        value = self.data.get("tool_input")
        return value if isinstance(value, dict) else {}

    def text(self, key: str) -> str:
        """A string field of the event ("" if missing or not a string)."""
        value = self.data.get(key)
        return value if isinstance(value, str) else ""


def parse_event(raw: str) -> Mapping[str, Any]:
    """The JSON object of stdin; ``{}`` if it is empty, not JSON or not an object."""
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def project_root(data: Mapping[str, Any], env: Mapping[str, str]) -> Path | None:
    """The folder with ``menairos.toml``: ``cwd`` or a parent, then the project dir.

    Claude may have ``cd``'d into a subfolder, so the parents of ``cwd`` count.
    ``None`` if there is none: the hooks do nothing outside a Menairos project.
    """
    cwd = data.get("cwd")
    starts = [cwd if isinstance(cwd, str) else "", env.get("CLAUDE_PROJECT_DIR", "")]
    for start in filter(None, starts):
        folder = Path(start)
        for candidate in (folder, *folder.parents):
            if (candidate / CONFIG_FILE).is_file():
                return candidate
    return None


def git(root: Path, *args: str) -> str | None:
    """Output of ``git args`` in ``root``; ``None`` if it fails or does not answer.

    Never in GitHub Actions: there the repository's configuration and attributes
    are the model's (T-06), so ``None`` without running anything. The hooks
    already avoid it; this is the second barrier.
    """
    if in_actions(os.environ):
        return None
    try:
        done = subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=GIT_TIMEOUT,
        )
    except OSError, subprocess.SubprocessError:
        return None
    return done.stdout if done.returncode == 0 else None
