"""``menairos salida completar``: the final ``salida.json`` (hito-1.md 1.4 and 1.6).

The model leaves its ``salida.json`` in the project, inside the sandbox. After
the session, outside the sandbox, the workflow completes it: it checks the
file as the session's (``metricas`` and ``revision.sha`` are not the model's),
adds ``metricas`` from the ``result`` message of the execution file and, in a
review, ``revision.sha``: the head the workflow fetched for the session, given
with ``--sha`` (T-08). It writes the final file in the artifact's folder,
outside the project. That folder is
the only thing uploaded, so a file that does not pass never reaches the
publisher (T-04).

The session could plant anything in the project, so the file is read with
:func:`~menairos.safe_read.read_no_follow` (no link, no FIFO, a regular file,
one read). Nothing of its content goes to the output, which is a public log:
only paths of the schema (escaped, since an unknown key is the model's), error
codes and counts.

``metricas`` (T-04, T-15): at most :data:`MODELS_MAX` models, in the file's
order, and names cut to :data:`NAME_MAX_BYTES` bytes without splitting a
character. A count that is missing, negative, a boolean or not an integer
makes ``metricas`` null, and so does a final file that does not validate with
them. No ``result`` (a session cut short) is null too: no data.
"""

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from menairos import quota, session_facts
from menairos.safe_read import NotReadable, read_no_follow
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
SHA = re.compile(r"[0-9a-f]{40}")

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


def complete(
    session: Path, execution: Path, destination: Path, reviewed: str | None = None
) -> Completion:
    """Check the session's file, add ``metricas`` and write the final one.

    ``reviewed`` is the head the workflow fetched: it becomes ``revision.sha``
    when the file has a ``revision`` (a review). Without it, a review does not
    validate. It is never taken from the file, where ``--sesion`` refuses it.

    Raises :class:`CompletionError` if the session's file cannot be read or
    the destination cannot be written; returns the issues (and writes
    nothing) if the file is not valid.
    """
    try:
        document, issues = parse_output(read_no_follow(session, SIZE_MAX + 1))
        if not issues:
            issues = check_output(document, session=True)
    except (NotReadable, UnreadableOutput) as error:
        raise CompletionError(str(error)) from None
    done = Completion()
    if issues:
        done.issues = issues
        return done
    if reviewed is not None and not SHA.fullmatch(reviewed):
        raise CompletionError(f"--sha «{reviewed}» no es el SHA completo de un commit")
    review = document.get("revision")
    if reviewed is not None and isinstance(review, dict):
        document = {**document, "revision": {**review, "sha": reviewed}}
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


def record_quota(execution: Path, destination: Path) -> str | None:
    """Leave ``cuota.json`` in ``destination`` if the session ran out of quota.

    The window of the quota, or ``None`` (the file is not written). It looks
    only at the execution file (:mod:`menairos.quota`), so it works when the
    session left no ``salida.json``. Raises :class:`CompletionError` if the
    flag cannot be written.
    """
    try:
        window = quota.exhausted(read_messages(execution))
    except UnreadableExecution:
        return None
    if window is not None:
        _write_new(destination / quota.QUOTA_FILE, quota.flag(window))
    return window


def record_facts(
    execution: Path,
    destination: Path,
    outcome: str | None = None,
    max_turns: int | None = None,
) -> session_facts.Facts:
    """Leave ``metricas.json`` in ``destination``, whatever the session left.

    It looks only at the execution file (:mod:`menairos.session_facts`) and, for
    ``corte``, at how the step ended (``outcome``) and its cap; with no file to
    read, there is no other data. Raises :class:`CompletionError` if the file
    cannot be written.
    """
    try:
        messages = read_messages(execution)
    except UnreadableExecution:
        messages = []
    facts = session_facts.observe(messages, _metrics(execution, []), outcome, max_turns)
    _write_new(destination / session_facts.FACTS_FILE, facts.as_json())
    return facts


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
    try:
        data = (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode()
    except ValueError:  # a lone surrogate: UTF-8 has no bytes for it
        raise CompletionError(f"«{path.name}» no se puede escribir en UTF-8") from None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        file = os.open(
            path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644
        )
    except OSError as error:
        raise CompletionError(
            f"no se puede escribir «{path}»: {error.strerror}"
        ) from None
    with os.fdopen(file, "wb") as writer:
        writer.write(data)
    return path
