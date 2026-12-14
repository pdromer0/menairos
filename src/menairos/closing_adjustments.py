"""The adjustments of ``menairos.toml`` in the closing report (hito-1.md 5.2, T-18).

A script with no model (T-19) proposes them in the report, in the section
«Ajustes propuestos»: one line per adjustment, with its mark, which is what
counts::

    - `A1` · `modo.defecto` = "manual" <!-- menairos:ajuste id=A1 clave=modo.defecto
      valor="manual" -->

(on one line).

Pedro accepts or rejects each one in his «Request changes» of the closing pull
request (``A1: acepto``, ``A2: rechazo``; :mod:`menairos.closing_marks`); one he
does not quote stays rejected. A ``corregir`` writes the accepted ones in the
``menairos.toml`` of the closing branch with :func:`apply`, so they reach
``main`` with the merge (R-04), and marks the line ``estado=aceptado`` or
``estado=rechazado``.

:func:`apply` edits the file by lines, so the rest of it (comments, order)
stays: it changes the line of the key in its table, or adds the key, and the
table if it is missing. Only scalar values (integers, numbers, true or false and
short words) are written; a key in an inline table, or a value that is not a
scalar, is not. The result is read again with ``tomllib`` and must be exactly
the old file with the accepted values (:func:`change_problems`, which
``--aprobar`` reuses in T-19) and must follow the schema.
"""

import copy
import json
import math
import re
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from menairos.schemas import validate

SECTION = "Ajustes propuestos"
ACCEPTED, REJECTED = "aceptado", "rechazado"
INTRO = (
    "Los propone un script sin modelo. Acepta o rechaza cada uno en tu «Request "
    "changes» del PR de cierre (`A1: acepto`, `A2: rechazo`): el que no cites "
    "queda rechazado, y los aceptados se escriben en `menairos.toml`."
)
NONE = "Ninguno."
PILOT = "no aplicable en el piloto"
"""The note of a proposal of policy in the first milestone of the pilot (R-21):
there the critical tasks go through Pedro, so it cannot be accepted (T-19)."""

ID = re.compile(r"A[1-9][0-9]*")
_KEY = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+")
_WORD = re.compile(r"[A-Za-z0-9._:-]{1,40}")
_LINE = re.compile(
    r"- `(A[1-9][0-9]*)` · `([a-z0-9_.]+)` = (\S+)(?: · no aplicable en el piloto)?"
    r"(?: · (aceptado|rechazado))? "
    r"<!-- menairos:ajuste id=(A[1-9][0-9]*) clave=(\S+) valor=(\S+)"
    r"( nota=piloto)?(?: estado=(aceptado|rechazado))? -->"
)
_HEADER = re.compile(r"\s*\[([^\[\]]+)\]\s*(?:#.*)?")
_ARRAY_HEADER = re.compile(r"\s*\[\[")

type Scalar = bool | int | float | str


class AdjustmentError(ValueError):
    """An adjustment that cannot be read or written."""


@dataclass(frozen=True)
class Adjustment:
    """A proposed change of one key of ``menairos.toml``."""

    id: str
    key: str
    value: Scalar
    state: str | None = None
    pilot: bool = False
    """Marked «no aplicable en el piloto» (:data:`PILOT`)."""

    def __post_init__(self) -> None:
        if ID.fullmatch(self.id) is None:
            raise AdjustmentError(f"«{self.id}» no es un id de ajuste (A1, A2…)")
        if _KEY.fullmatch(self.key) is None:
            raise AdjustmentError(f"«{self.key}» no es una clave de menairos.toml")
        if self.state not in (None, ACCEPTED, REJECTED):
            raise AdjustmentError(f"«{self.state}» no es un estado de ajuste")
        toml_value(self.value)

    def line(self) -> str:
        shown = toml_value(self.value)
        mark = f"id={self.id} clave={self.key} valor={shown}"
        state = ""
        if self.pilot:
            mark += " nota=piloto"
            state = f" · {PILOT}"
        if self.state is not None:
            mark += f" estado={self.state}"
            state += f" · {self.state}"
        return (
            f"- `{self.id}` · `{self.key}` = {shown}{state} "
            f"<!-- menairos:ajuste {mark} -->"
        )


def toml_value(value: Any) -> str:
    """The TOML of a scalar value; :class:`AdjustmentError` for anything else."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise AdjustmentError("un número de un ajuste tiene que ser finito")
        return repr(value)
    if isinstance(value, str) and _WORD.fullmatch(value):
        return json.dumps(value)
    raise AdjustmentError(f"«{value!r}» no es un valor que se pueda escribir")


def read_value(text: str) -> Scalar:
    """The value of a mark, as :func:`toml_value` wrote it."""
    try:
        found = tomllib.loads(f"v = {text}")["v"]
    except tomllib.TOMLDecodeError:
        raise AdjustmentError(f"«{text}» no es un valor de un ajuste") from None
    if toml_value(found) != text:
        raise AdjustmentError(f"«{text}» no está escrito como se espera")
    return found


def section(adjustments: Sequence[Adjustment]) -> list[str]:
    """The lines of the section, with its heading."""
    out = [f"## {SECTION}", "", INTRO, ""]
    if not adjustments:
        return [*out, NONE, ""]
    return [*out, *(a.line() for a in adjustments), ""]


def read_line(text: str) -> Adjustment:
    """The adjustment of a line of the section, or :class:`AdjustmentError`."""
    found = _LINE.fullmatch(text.strip())
    if found is None:
        raise AdjustmentError(f"«{text.strip()}» no es la línea de un ajuste")
    adjustment = Adjustment(
        found[5], found[6], read_value(found[7]), found[9], pilot=bool(found[8])
    )
    if adjustment.line() != text.strip():
        raise AdjustmentError(f"el texto de {adjustment.id} no es el que da su marca")
    return adjustment


# ── Writing menairos.toml ───────────────────────────────────────────────────


def apply(text: str, accepted: Iterable[Adjustment]) -> str:
    """``text`` (a ``menairos.toml``) with the accepted values, by lines."""
    chosen = list(accepted)
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    for adjustment in chosen:
        lines = _set(lines, adjustment)
    result = "".join(lines)
    if problems := change_problems(text, result, chosen):
        raise AdjustmentError("; ".join(problems))
    return result


def change_problems(old: str, new: str, accepted: Iterable[Adjustment]) -> list[str]:
    """Why ``new`` is not exactly ``old`` with ``accepted``, or nothing.

    Both are read with ``tomllib``; ``new`` must also follow the schema.
    """
    try:
        before = tomllib.loads(old)
        after = tomllib.loads(new)
    except tomllib.TOMLDecodeError as error:
        return [f"menairos.toml no se puede leer tras el cambio: {error}"]
    expected = copy.deepcopy(before)
    for adjustment in accepted:
        node: Any = expected
        *parents, last = adjustment.key.split(".")
        for part in parents:
            node = node.setdefault(part, {})
            if not isinstance(node, dict):
                return [f"«{adjustment.key}» no cuelga de una tabla"]
        node[last] = adjustment.value
    problems: list[str] = []
    if after != expected:
        problems.append(
            "el cambio de menairos.toml no es exactamente el de los ajustes aceptados"
        )
    problems += [
        f"menairos.toml no cumple su esquema: {issue.path}: {issue.message}"
        for issue in validate("menairos", after)
    ]
    return problems


def _set(lines: list[str], adjustment: Adjustment) -> list[str]:
    *parents, key = adjustment.key.split(".")
    table = ".".join(parents)
    entry = f"{key} = {toml_value(adjustment.value)}\n"
    start = _table_start(lines, table)
    if start is None:
        tail = [] if not lines or lines[-1].strip() == "" else ["\n"]
        return [*lines, *tail, f"[{table}]\n", entry]
    end = _table_end(lines, start)
    assignment = re.compile(rf"(\s*){re.escape(key)}\s*=\s*(.*)")
    for index in range(start, end):
        found = assignment.fullmatch(lines[index].rstrip("\n"))
        if found is None:
            continue
        if found[2].lstrip().startswith(("{", "[", '"""', "'''")):
            raise AdjustmentError(
                f"«{adjustment.key}» no tiene un valor escalar en menairos.toml"
            )
        return [*lines[:index], f"{found[1]}{entry}", *lines[index + 1 :]]
    last = end
    while last > start and lines[last - 1].strip() == "":
        last -= 1
    return [*lines[:last], entry, *lines[last:]]


def _table_start(lines: Sequence[str], table: str) -> int | None:
    for index, line in enumerate(lines):
        found = _HEADER.fullmatch(line.rstrip("\n"))
        if (
            found is not None
            and not _ARRAY_HEADER.match(line)
            and _name(found[1]) == table
        ):
            return index + 1
    return None


def _table_end(lines: Sequence[str], start: int) -> int:
    for index in range(start, len(lines)):
        if lines[index].lstrip().startswith("["):
            return index
    return len(lines)


def _name(header: str) -> str:
    return ".".join(part.strip() for part in header.split("."))


def accepted_values(adjustments: Iterable[Adjustment]) -> Mapping[str, Scalar]:
    """The accepted adjustments as ``clave: valor``."""
    return {a.key: a.value for a in adjustments if a.state == ACCEPTED}
