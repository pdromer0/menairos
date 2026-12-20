"""``PostToolUse`` of Edit and Write: formats the file that was just written."""

import subprocess

from menairos import stacks
from menairos.environment import UsageError, read_config
from menairos.hooks.common import Context, Result, notice

FORMAT_TIMEOUT = 60
"""Seconds the formatter has."""
IN_ACTIONS = (
    "Menairos: en GitHub Actions el hook no formatea (correría fuera del "
    "sandbox); formatea tú el fichero con la orden formato_fichero del stack, y la "
    "N1 lo comprueba."
)


def on_format(ctx: Context) -> Result:
    """Run the ``formato_fichero`` order of the template that owns the file.

    Nothing happens if no template owns its extension, if the path is outside
    the repo or if the file is not there. A formatter that fails or hangs is
    only reported: it never breaks the session.
    """
    path = ctx.tool_input.get("file_path")
    if not isinstance(path, str) or not path:
        return Result()
    if not (ctx.root / "scripts/stack/plantillas.txt").is_file():
        return Result()
    if ctx.actions:
        return notice(IN_ACTIONS)
    try:
        contract = stacks.contract(read_config(ctx.root), ctx.root)
    except (UsageError, stacks.StackError) as error:
        return Result(1, err=f"menairos hook format: {error}\n")
    try:
        command = contract.format_command(path)
    except stacks.StackError:  # outside the repo
        return Result()
    if command is None or not (ctx.root / contract.relative(path)).is_file():
        return Result()
    try:
        done = subprocess.run(
            command,
            shell=True,
            cwd=ctx.root,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=FORMAT_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return notice(f"Menairos: formatear {path} no acabó en {FORMAT_TIMEOUT} s")
    except OSError as error:
        return notice(f"Menairos: no se pudo formatear {path}: {error.strerror}")
    if done.returncode == 0:
        return Result()
    detail = (done.stderr or done.stdout).strip().splitlines()[-5:]
    return notice(f"Menairos: no se pudo formatear {path}:\n" + "\n".join(detail))
