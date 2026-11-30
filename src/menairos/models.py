"""The model and effort of each role, and the command that starts a session.

``[modelos]`` of ``menairos.toml`` gives each role a model name or a table with
the model and its effort (hito-0.md 2.2). A critical or delicate task uses the
``critica`` key of ``plan`` and ``implementacion``; the others, ``normal``.
"""

from collections.abc import Mapping
from typing import Any

DEFAULT_EFFORT = "high"
"""The effort of a model written without one, the same as in the schema."""

COMMAND_MODES = ("manual", "didactico")
"""The modes ``/implementar`` works in, and so the ones ``--modo`` takes."""

SKILL = "/menairos:implementar"


def model_choice(value: str | Mapping[str, Any]) -> dict[str, str]:
    """``{"modelo", "esfuerzo"}`` of a valid value of ``[modelos]``."""
    if isinstance(value, str):
        return {"modelo": value, "esfuerzo": DEFAULT_EFFORT}
    effort = value.get("esfuerzo", DEFAULT_EFFORT)
    return {"modelo": value["modelo"], "esfuerzo": effort}


def launch_command(
    choice: Mapping[str, str],
    *,
    repo: str,
    number: int,
    task: str | None,
    mode: str | None,
) -> str:
    """The ``claude`` command that starts the session of issue ``number``.

    The session is named after the repository (without its owner) and the task,
    or the issue if it has no task. The name is always given and followed by
    another option: it is optional, and Claude Code could take the prompt for
    it. Every part is validated by a schema or by the CLI, and free text (the
    notes) never goes in, so the double quotes are enough.
    """
    name = f"{repo.split('/')[1]} {task or f'#{number}'}"
    prompt = f"{SKILL} {number}" + (f" --modo {mode}" if mode else "")
    return (
        f'claude --remote-control "{name}" --model {choice["modelo"]} '
        f'--effort {choice["esfuerzo"]} --permission-mode plan "{prompt}"'
    )
