"""``Stop``: the fast check (``scripts/n2.sh``) when Claude finishes its turn."""

import subprocess

from menairos.hooks.common import Context, Result, answer, notice

N2_SCRIPT = "scripts/n2.sh"
N2_TIMEOUT = 600
"""Seconds; the hook of the plugin has the same limit."""
TAIL_LINES = 40
IN_ACTIONS = (
    "Menairos: en GitHub Actions el hook no ejecuta la N2 (correría fuera del "
    "sandbox), y la N2 no sirve ahí (los ficheros del sandbox rompen su huella): "
    "lanza tú la N1 con las rutas que cambiaste (scripts/n1.sh RUTAS) antes de acabar."
)


def on_stop(ctx: Context) -> Result:
    """Run the N2; if it is red, ask Claude to fix it once.

    Nothing happens in plan mode (nothing was edited) or without a
    ``scripts/n2.sh``. With ``stop_hook_active`` (Claude is already continuing
    because of this hook) a red N2 is only reported, so it cannot loop. The
    warning that the N2 starts is the ``statusMessage`` of the plugin's entry.
    """
    if ctx.text("permission_mode") == "plan":
        return Result()
    if ctx.actions:
        return notice(IN_ACTIONS)
    script = ctx.root / N2_SCRIPT
    if not script.is_file():
        return Result()
    try:
        done = subprocess.run(
            ["bash", str(script)],
            cwd=ctx.root,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=N2_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return notice(f"Menairos: la N2 no acabó en {N2_TIMEOUT} s y se dejó")
    except OSError as error:
        return notice(f"Menairos: no se pudo ejecutar {N2_SCRIPT}: {error.strerror}")
    if done.returncode == 0:
        return Result()
    report = _tail(done.stdout + done.stderr)
    if ctx.data.get("stop_hook_active") is True:
        return notice(f"Menairos: la N2 sigue en rojo.\n{report}")
    return answer(
        {
            "decision": "block",
            "reason": (
                f"La N2 (scripts/n2.sh) ha salido en rojo; arréglalo antes de "
                f"parar:\n{report}"
            ),
        }
    )


def _tail(text: str) -> str:
    lines = text.strip().splitlines()
    return "\n".join(lines[-TAIL_LINES:])
