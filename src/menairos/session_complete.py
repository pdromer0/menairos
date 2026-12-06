"""``menairos salida completar``: the final ``salida.json`` (hito-1.md 1.4 and 1.6).

The model leaves its ``salida.json`` in the project, inside the sandbox. After
the session, outside the sandbox, the workflow completes it: it checks the
file as the session's (``metricas`` and ``revision.sha`` are not the model's),
adds ``metricas`` from the ``result`` message of the execution file and writes
the final file in the artifact's folder, outside the project. That folder is
the only thing uploaded, so a file that does not pass never reaches the
publisher (T-04).

The session could plant anything in the project, so the file is opened without
following a link at any point of its path, must be a regular file and is read
once, at most :data:`~menairos.session_output.SIZE_MAX` + 1 bytes. Nothing of
its content goes to the output, which is a public log: only paths of the
schema, error codes and counts.

``metricas`` (T-04, T-15): at most :data:`MODELS_MAX` models, in the file's
order, and names cut to :data:`NAME_MAX_BYTES` bytes without splitting a
character. A count that is missing, negative, a boolean or not an integer
makes ``metricas`` null, and so does a final file that does not validate with
them. No ``result`` (a session cut short) is null too: no data.
"""

import errno
import json
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from menairos.schemas import Issue
from menairos.session_init import UnreadableExecution, read_messages
from menairos.session_output import (
    SIZE_MAX,
    UnreadableOutput,
    check_output,
    parse_output,
)

OUTPUT_FILE = "salida.json"
MODELS_MAX = 10
NAME_MAX_BYTES = 100
"""Limits of ``metricas`` in the ``salida`` schema (``maxItems``, ``maxLength``)."""

_USAGE = (
    ("tokens_entrada", "inputTokens"),
    ("tokens_salida", "outputTokens"),
    ("tokens_cache_lectura", "cacheReadInputTokens"),
    ("tokens_cache_creacion", "cacheCreationInputTokens"),
)


class CompletionError(Exception):
    """The session file or the destination cannot be used (exit code 2)."""


@dataclass
class Completion:
    """What :func:`complete` did; ``written`` is ``None`` if nothing was written."""

    written: Path | None = None
    metrics: bool = False
    issues: list[Issue] = field(default_factory=list[Issue])
    notes: list[str] = field(default_factory=list[str])


def complete(session: Path, execution: Path, destination: Path) -> Completion:
    """Check the session's file, add ``metricas`` and write the final one.

    Raises :class:`CompletionError` if the session's file cannot be read or
    the destination cannot be written; returns the issues (and writes
    nothing) if the file is not valid.
    """
    try:
        document, issues = parse_output(_read_no_follow(session))
        if not issues:
            issues = check_output(document, session=True)
    except UnreadableOutput as error:
        raise CompletionError(str(error)) from None
    done = Completion()
    if issues:
        done.issues = issues
        return done
    metrics = _metrics(execution, done.notes)
    final = {**document, "metricas": metrics}
    issues = check_output(final)
    if issues and metrics is not None:
        done.notes.append("con métricas no valida: van a null")
        metrics = None
        final = {**document, "metricas": None}
        issues = check_output(final)
    if issues:
        done.issues = issues
        return done
    done.written = _write_new(destination / OUTPUT_FILE, final)
    done.metrics = metrics is not None
    return done


def _read_no_follow(path: Path) -> bytes:
    """Read ``path`` with no link anywhere on its way: a regular file only."""
    absolute = Path(os.path.abspath(path))
    parts = absolute.parts
    try:
        folder = os.open(parts[0], os.O_RDONLY | os.O_DIRECTORY)
    except OSError as error:
        raise CompletionError(f"no se puede abrir «/»: {error.strerror}") from None
    try:
        for part in parts[1:-1]:
            try:
                inner = os.open(
                    part,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                    dir_fd=folder,
                )
            except OSError as error:
                raise CompletionError(_why(absolute, error)) from None
            os.close(folder)
            folder = inner
        try:
            file = os.open(
                parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder
            )
        except OSError as error:
            raise CompletionError(_why(absolute, error)) from None
    finally:
        os.close(folder)
    try:
        if not stat.S_ISREG(os.fstat(file).st_mode):
            raise CompletionError(f"«{absolute}» no es un fichero normal")
        with os.fdopen(file, "rb", closefd=False) as reader:
            return reader.read(SIZE_MAX + 1)
    finally:
        os.close(file)


def _why(path: Path, error: OSError) -> str:
    if error.errno == errno.ENOENT:
        return f"«{path}» no existe"
    if error.errno in (errno.ELOOP, errno.ENOTDIR):
        return f"«{path}» pasa por un enlace o por algo que no es una carpeta"
    return f"no se puede abrir «{path}»: {error.strerror}"


def _metrics(execution: Path, notes: list[str]) -> dict[str, Any] | None:
    """``metricas`` from the last ``result`` of the execution file, or ``None``."""
    try:
        messages = read_messages(execution)
    except UnreadableExecution as error:
        notes.append(f"sin métricas: {error}")
        return None
    results = [m for m in messages if m.get("type") == "result"]
    if not results:
        notes.append("sin métricas: el execution_file no tiene mensaje result")
        return None
    result = results[-1]
    duration, turns = result.get("duration_ms"), result.get("num_turns")
    usage = result.get("modelUsage")
    if not (_count(duration) and _count(turns) and isinstance(usage, dict)):
        notes.append("sin métricas: el result no trae duración, turnos y modelos")
        return None
    models: list[dict[str, Any]] = []
    for name, tokens in list(usage.items())[:MODELS_MAX]:  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
        if not isinstance(tokens, dict):
            notes.append("sin métricas: un modelo sin sus tokens")
            return None
        counts = {key: tokens.get(source) for key, source in _USAGE}  # pyright: ignore[reportUnknownMemberType]
        if not all(_count(value) for value in counts.values()):
            notes.append("sin métricas: un contador de tokens no es un entero")
            return None
        models.append({"modelo": _cut(str(name)), **counts})  # pyright: ignore[reportUnknownArgumentType]
    if len(usage) > MODELS_MAX:  # pyright: ignore[reportUnknownArgumentType]
        notes.append(f"métricas: solo los {MODELS_MAX} primeros modelos")
    return {"duracion_ms": duration, "turnos": turns, "modelos": models}


def _count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _cut(name: str) -> str:
    """``name`` in at most :data:`NAME_MAX_BYTES` UTF-8 bytes, whole characters."""
    data = name.encode("utf-8", errors="replace")
    return data[:NAME_MAX_BYTES].decode("utf-8", errors="ignore")


def _write_new(path: Path, document: dict[str, Any]) -> Path:
    """Write a new file: never over one that is there, nor through a link."""
    text = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        file = os.open(
            path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644
        )
    except OSError as error:
        raise CompletionError(
            f"no se puede escribir «{path}»: {error.strerror}"
        ) from None
    with os.fdopen(file, "w", encoding="utf-8") as writer:
        writer.write(text)
    return path
