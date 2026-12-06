"""``SessionStart``: puts the git state and the task at hand into the context."""

from pathlib import Path

from menairos.hooks.common import Context, Result, answer, git
from menairos.schemas import load_document
from menairos.spec_validation import SPECS_DIR, UsageError, latest_milestone


def on_session_start(ctx: Context) -> Result:
    """The branch, the last tag, the milestone, the task and ``git status -sb``.

    Only local git and files: the ``en-curso`` label lives in GitHub, so the
    task is the one whose ``rama`` is the current branch (hito-0.md 5.5).
    In GitHub Actions, no git: the task and its context come from the file
    ``menairos contexto`` left before the session (T-06).
    """
    if ctx.actions:
        lines = ["Menairos · sesión en GitHub Actions (los hooks no usan git):"]
        lines += _milestone_lines(ctx.root, "")[:1]
        lines.append("- La tarea: en .cache/menairos/contexto.json")
        return _context(lines)
    branch = (git(ctx.root, "branch", "--show-current") or "").strip()
    tag = (git(ctx.root, "describe", "--tags", "--abbrev=0") or "").strip()
    status = (git(ctx.root, "status", "-sb") or "").rstrip()
    lines = [
        "Menairos · estado al empezar la sesión (solo git local):",
        f"- Rama: {branch or '(HEAD suelto o sin repo)'}",
        f"- Última etiqueta: {tag or 'ninguna'}",
    ]
    lines += _milestone_lines(ctx.root, branch)
    lines.append("- git status -sb:")
    lines += [f"    {line}" for line in status.splitlines()] or ["    (no disponible)"]
    return _context(lines)


def _context(lines: list[str]) -> Result:
    return answer(
        {
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": "\n".join(lines),
            }
        }
    )


def _milestone_lines(root: Path, branch: str) -> list[str]:
    try:
        milestone = latest_milestone(root)
    except UsageError:
        return ["- Hito en curso: ninguno (no hay hito-N.tareas.yaml)"]
    lines = [f"- Hito en curso: {milestone}"]
    file = root / SPECS_DIR / f"hito-{milestone}.tareas.yaml"
    try:
        task = _task_of(file, branch)
    except Exception:  # unreadable YAML: say so, the session goes on
        return [*lines, f"- Tarea de esta rama: no se pudo leer {file.name}"]
    lines.append(f"- Tarea de esta rama: {task or 'ninguna'}")
    return lines


def _task_of(path: Path, branch: str) -> str | None:
    """``T-xx · título`` of the task whose ``rama`` is ``branch`` (``None`` if none)."""
    if not branch:
        return None
    document = load_document(path)
    tasks = document.get("tareas") if isinstance(document, dict) else None
    for task in tasks if isinstance(tasks, list) else []:
        if isinstance(task, dict) and task.get("rama") == branch:
            return f"{task.get('id')} · {task.get('titulo')}"
    return None
