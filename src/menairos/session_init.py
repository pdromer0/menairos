"""What a session in Actions started with, read from its ``execution_file``.

claude-code-action leaves the session's messages in a JSON array; the first
``system`` message with ``subtype: init`` lists the plugins, the skills and the
permission mode. Without the plugin the session still ends in green (T-26), so
the workflow fails the job when this check finds a problem (hito-1.md 1.6).
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from menairos.safe_read import NotReadable, read_no_follow

PLUGIN_NAME = "menairos"
PERMISSION_MODES = ("default", "dontAsk")
"""The modes a session may report. The workflow asks for ``dontAsk``, but
claude-code-action hands it to the CLI and the SDK reports ``default``; with
nobody to answer, both deny what ``allow`` does not list (V4 of T-06, decision
of Pedro). ``acceptEdits``, ``auto``, ``bypassPermissions``, ``plan`` and any
other mode fail."""
SKILL_NAME = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
SIZE_MAX = 64 * 1024 * 1024
"""An execution file is far smaller; past this, it is not read."""


class UnreadableExecution(Exception):
    """The file cannot be read as an execution file (exit code 2)."""


@dataclass(frozen=True)
class Init:
    """The facts of the ``init`` message that the check looks at."""

    plugins: tuple[str, ...]
    skills: tuple[str, ...]
    permission_mode: str | None
    model: str | None
    version: str | None


def read_init(path: Path) -> Init | None:
    """The ``init`` message of ``path``; ``None`` if the session has none."""
    for message in read_messages(path):
        if message.get("type") == "system" and message.get("subtype") == "init":
            return _init(message)
    return None


def read_messages(path: Path) -> list[dict[str, Any]]:
    """The messages of an execution file (its objects; anything else is skipped)."""
    try:
        # $RUNNER_TEMP is writable from the session: no link, no FIFO.
        raw = read_no_follow(path, SIZE_MAX + 1)
    except NotReadable as error:
        raise UnreadableExecution(f"no se puede leer: {error}") from None
    if len(raw) > SIZE_MAX:
        raise UnreadableExecution(f"«{path}» pasa de {SIZE_MAX} bytes")
    try:
        messages = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise UnreadableExecution(f"«{path}» no es JSON: {error}") from None
    if not isinstance(messages, list):
        raise UnreadableExecution(f"«{path}» no es una lista de mensajes")
    return [m for m in _list(messages) if isinstance(m, dict)]


def _init(message: dict[str, Any]) -> Init:
    plugins = tuple(
        name
        for item in _list(message.get("plugins"))
        if isinstance(name := item.get("name") if isinstance(item, dict) else item, str)
    )
    skills = tuple(
        item
        for key in ("skills", "slash_commands")
        for item in _list(message.get(key))
        if isinstance(item, str)
    )
    return Init(
        plugins=plugins,
        skills=skills,
        permission_mode=_text(message.get("permissionMode")),
        model=_text(message.get("model")),
        version=_text(message.get("claude_code_version")),
    )


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []  # pyright: ignore[reportUnknownVariableType]


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def problems(
    init: Init | None, skill: str, third_party: Sequence[str] = ()
) -> list[str]:
    """Why the session did not start as Menairos asks; empty if it did.

    ``third_party`` are the plugins of others the workflow gave it (T-13 of
    milestone 2): each has to be there too.
    """
    if init is None:
        return ["el fichero no tiene el mensaje «init» de la sesión"]
    found: list[str] = []
    if PLUGIN_NAME not in init.plugins:
        found.append(f"la sesión arrancó sin el plugin «{PLUGIN_NAME}»")
    found.extend(
        f"la sesión arrancó sin el plugin de terceros «{name}»"
        for name in third_party
        if name not in init.plugins
    )
    wanted = f"{PLUGIN_NAME}:{skill}"
    if wanted not in init.skills:
        found.append(f"la sesión arrancó sin la skill «{wanted}»")
    if init.permission_mode not in PERMISSION_MODES:
        found.append(
            f"la sesión arrancó en el modo «{init.permission_mode}», no en "
            "«dontAsk» ni en «default»"
        )
    return found
