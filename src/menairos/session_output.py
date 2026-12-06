"""``salida.json``: what a model session hands to the publisher (hito-1.md 1.4).

The session has no write token. It leaves its branch (a git bundle) and
``salida.json``, and the publisher, which does have one, trusts nothing else.
This module reads that file strictly and checks it against the ``salida``
schema and the coherences the schema cannot express.

Two moments, one schema:

* the **final** file, the one the publisher receives: ``revision.sha`` and
  ``metricas`` are there, written by the workflow after the session;
* the **session** file (``session=True``), as the model leaves it: those two
  fields are the workflow's, so they must be absent, and their absence is not
  an error. The workflow step that completes the file validates it this way
  first, so a value written by the model never reaches the publisher.

:func:`read_output` raises :class:`UnreadableOutput` when the file cannot be
read as JSON (exit code 2 in the CLI); :func:`check_output` returns the
:class:`~menairos.schemas.Issue` list of a document that was read (exit code 1
if it is not empty).
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from menairos.schemas import SHOWN_MAX, Issue, format_path, validate

CLOSING_TASK = "cierre"
"""The fixed ``tarea`` of the milestone-closing sessions (R-03, R-25)."""

SIZE_MAX = 1024 * 1024
"""Largest file read: a valid file written without padding stays well below."""

WORKFLOW_FIELDS: tuple[tuple[str, ...], ...] = (("metricas",), ("revision", "sha"))
"""Fields the workflow writes after the session, never the model."""


class UnreadableOutput(Exception):
    """The file cannot be read as JSON; the message is in Spanish."""


class _DuplicateKey(ValueError):
    """An object repeats a key (``json`` would silently keep the last one)."""


def read_output(path: Path) -> tuple[Any, list[Issue]]:
    """Read ``salida.json``: the document, or the issue of a file too large.

    UTF-8 with an optional BOM. ``NaN``, ``Infinity``, repeated keys, lone
    surrogates, integers too long for Python and nesting too deep for it make
    the file unreadable. A file over :data:`SIZE_MAX` is not parsed: it breaks
    the contract, so it comes back as an issue and no document.
    """
    if path.is_dir():
        raise UnreadableOutput(f"«{path}» es una carpeta, no un fichero")
    try:
        with path.open("rb") as file:
            data = file.read(SIZE_MAX + 1)  # one read: the size cannot change
    except FileNotFoundError:
        raise UnreadableOutput(f"«{path}» no existe") from None
    except OSError as error:
        raise UnreadableOutput(
            f"no se puede abrir «{path}»: {error.strerror}"
        ) from None
    return parse_output(data)


def parse_output(data: bytes) -> tuple[Any, list[Issue]]:
    """:func:`read_output` on bytes already read (at most :data:`SIZE_MAX` + 1)."""
    if len(data) > SIZE_MAX:
        message = f"ocupa más de {SIZE_MAX} bytes (1 MiB), el máximo"
        return None, [Issue("", "tamano", message)]
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UnreadableOutput("no se puede leer: no está en UTF-8") from None
    try:
        document = json.loads(
            text, object_pairs_hook=_unique_keys, parse_constant=_no_constant
        )
    except json.JSONDecodeError as error:
        raise UnreadableOutput(
            f"no es JSON: {error.msg} (línea {error.lineno}, columna {error.colno})"
        ) from None
    except _DuplicateKey as error:
        raise UnreadableOutput(f"no se puede leer el JSON: {error}") from None
    except ValueError as error:  # NaN, Infinity or an integer too long
        raise UnreadableOutput(f"no se puede leer el JSON: {error}") from None
    except RecursionError:
        raise UnreadableOutput(
            "no se puede leer: está anidado demasiado hondo"
        ) from None
    try:
        lone_surrogate = _has_lone_surrogate(document)
    except RecursionError:
        raise UnreadableOutput(
            "no se puede leer: está anidado demasiado hondo"
        ) from None
    if lone_surrogate:
        raise UnreadableOutput(
            "no se puede leer: un texto tiene un carácter suelto que no es UTF-8 "
            "válido (\\ud800–\\udfff)"
        )
    return document, []


def check_output(document: Any, *, session: bool = False) -> list[Issue]:
    """Validate a ``salida.json`` document; an empty list means valid.

    The schema and its strict checks first; with a valid shape, the
    coherences: every decision marked by the reviewer belongs to the task.
    With ``session``, the workflow's fields must be absent and are not
    required. A document nested too deep raises :class:`UnreadableOutput`.
    """
    try:
        issues = validate("salida", document)
    except RecursionError:
        raise UnreadableOutput(
            "no se puede validar: está anidado demasiado hondo"
        ) from None
    issues = [_explain(issue, document) for issue in issues]
    if session:
        workflow = {format_path(field) for field in WORKFLOW_FIELDS}
        issues = [
            i for i in issues if not (i.keyword == "required" and i.path in workflow)
        ]
        issues += _workflow_fields(document)
    if not issues:
        issues = _check_decisions(document)
    return issues


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    seen: dict[str, Any] = {}
    for key, value in pairs:
        if key in seen:
            raise _DuplicateKey(f"clave repetida «{key}»")
        seen[key] = value
    return seen


def _no_constant(name: str) -> Any:
    raise ValueError(f"«{name}» no es un número de JSON")


def _strings(value: Any) -> Iterator[str]:
    """Every key and text in a JSON value."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from _strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from _strings(child)


def _has_lone_surrogate(value: Any) -> bool:
    for text in _strings(value):
        try:
            text.encode("utf-8")
        except UnicodeEncodeError:
            return True
    return False


def _explain(issue: Issue, document: Any) -> Issue:
    """Say which role (and result, or task) rejects a key or a value."""
    if issue.keyword != "not" or not isinstance(document, dict):
        return issue
    role = _show(document.get("papel"))
    match issue.path:
        case "resultado":
            result = _show(document.get("resultado"))
            message = f"el resultado {result} no va con papel {role}"
            if document.get("tarea") == CLOSING_TASK:
                message += f" y la tarea de cierre ({_show(CLOSING_TASK)})"
        case "tarea":
            message = f"la tarea {_show(document.get('tarea'))} no va con papel {role}"
        case path:
            key = path.rpartition(".")[2]
            message = f"«{key}» no va con papel {role}"
            if key not in _REFUSED_BY_ROLE.get(document.get("papel"), ()):
                message += f" y resultado {_show(document.get('resultado'))}"
    return Issue(issue.path, issue.keyword, message)


_REFUSED_BY_ROLE: dict[object, frozenset[str]] = {
    "implementar": frozenset({"revision"}),
    "corregir": frozenset({"revision"}),
    "revisar": frozenset({"plan", "revision_plan", "pr", "escalado"}),
    "cerrar": frozenset({"plan", "revision_plan", "revision", "escalado"}),
}
"""Keys a role refuses whatever the result (hito-1.md 1.4); a test checks them."""


def _show(value: object) -> str:
    if not isinstance(value, str):
        return "(sin valor)"
    if len(value) > SHOWN_MAX:
        return f"«{value[:SHOWN_MAX]}…» ({len(value)} caracteres)"
    return f"«{value}»"


def _workflow_fields(document: Any) -> list[Issue]:
    issues: list[Issue] = []
    for field in WORKFLOW_FIELDS:
        parent: Any = document
        for part in field[:-1]:
            parent = parent.get(part) if isinstance(parent, dict) else None
        if isinstance(parent, dict) and field[-1] in parent:
            message = (
                f"«{format_path(field)}» lo escribe el workflow después de la "
                "sesión, no el modelo"
            )
            issues.append(Issue(format_path(field), "workflow", message))
    return issues


def _check_decisions(document: dict[str, Any]) -> list[Issue]:
    """The decisions the reviewer marks are those of the file's task (2.1)."""
    revision = document.get("revision")
    if revision is None:
        return []
    task: str = document["tarea"]
    issues: list[Issue] = []
    for index, decision in enumerate(revision["decisiones"]):
        if decision.rpartition("-D")[0] != task:
            if task == CLOSING_TASK:
                message = (
                    f"«{decision}»: la tarea de cierre no tiene fichero de "
                    "decisiones, así que la lista va vacía"
                )
            else:
                message = (
                    f"la decisión «{decision}» no es de la tarea «{task}»: "
                    f"debe empezar por «{task}-D»"
                )
            path = format_path(("revision", "decisiones", index))
            issues.append(Issue(path, "task_mismatch", message))
    return issues
