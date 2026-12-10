"""The YAML of the N.1, in the closing pull request (hito-1.md 5.1 and 5.2, T-18).

The session of ``cerrar`` writes it with one task per ✅ that fails (R-06), and
a ``corregir`` of the closing pull request rewrites it after Pedro's marks; it
reaches ``main`` with the merge, and ``--aprobar`` (T-19) publishes it. With no
failing check there is no file (and one that was there is deleted).

**Name** (P3): ``docs/specs/hito-N/correccion.tareas.yaml``, next to the report.
It does not match ``hito-N.tareas.yaml``, so it does not change which milestone
is the highest. It follows ``tareas.schema.json``:

* ``hito`` is N and ``titulo`` «Hito N.1 — Corrección», the milestone of T-25;
* each task corrects one check ``Vk``: its id is ``T-(m + k)``, where ``m`` is
  the highest task number of ``hito-N.tareas.yaml``, so it never clashes with a
  task of the milestone and stays the same when the file is rewritten; its
  branch is ``fix/hN.1-vk`` and ``comprobacion`` is ``Vk``;
* in ``automatico``, with no dependencies, its ``especificacion`` is the section
  of the checks (``../hito-N.md#validación-funcional``: links are relative to
  the YAML's folder) and its criterion is the check itself, with its command.

Only the path of Actions writes it (P14): a local ``menairos informe`` keeps the
N.1 of the H0, which ``cierre --aprobar`` creates from the report's ``[!]``.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from menairos import closing_checks as cc
from menairos.schemas import validate
from menairos.spec_validation import SPECS_DIR

NAME = "correccion.tareas.yaml"
AREA = "correccion"
SECTION_ANCHOR = "validación-funcional"
"""The anchor GitHub gives «## Validación funcional» (accents kept, lesson of
T-01: ``\\p{Word}``)."""
_TASK_NUMBER = re.compile(r"T-([0-9]{2,3})")


@dataclass(frozen=True)
class Failed:
    """A ✅ of the report with its record."""

    id: str
    text: str
    record: cc.Record


def path(milestone: int) -> str:
    """Where the YAML of the N.1 of ``milestone`` goes."""
    return f"{SPECS_DIR}/hito-{milestone}/{NAME}"


def title(milestone: int) -> str:
    return f"Hito {milestone}.1 — Corrección"


def correction(
    milestone: int, tasks: Sequence[Mapping[str, Any]], checks: Iterable[Failed]
) -> dict[str, Any] | None:
    """The YAML of the N.1, or ``None`` if no check counts (``falla`` not marked)."""
    counted = [c for c in checks if c.record.counts]
    if not counted:
        return None
    base = max(
        (int(m[1]) for t in tasks if (m := _TASK_NUMBER.fullmatch(str(t["id"])))),
        default=0,
    )
    found: list[dict[str, Any]] = []
    for check in counted:
        number = int(check.id.removeprefix("V"))
        text = check.text.removeprefix("✅").strip()
        found.append(
            {
                "id": f"T-{base + number:02d}",
                "titulo": f"Corregir la comprobación {check.id}",
                "rama": f"fix/h{milestone}.1-v{number}",
                "area": AREA,
                "modo": "automatico",
                "especificacion": [f"../hito-{milestone}.md#{SECTION_ANCHOR}"],
                "criterios_aceptacion": [
                    f"La comprobación {check.id} de la validación funcional del "
                    f"hito {milestone} pasa: {text}"
                ],
                "comprobacion": check.id,
            }
        )
    document = {"hito": milestone, "titulo": title(milestone), "tareas": found}
    if problems := validate("tareas", document):
        shown = "; ".join(f"{p.path}: {p.message}" for p in problems)
        raise ValueError(f"el YAML del N.1 no cumple su esquema: {shown}")
    return document


def write(root: Path, milestone: int, document: Mapping[str, Any] | None) -> Path:
    """Write the YAML, or delete it when there is none; the path either way."""
    target = root / path(milestone)
    if document is None:
        target.unlink(missing_ok=True)
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(dict(document), allow_unicode=True, sort_keys=False)
    target.write_text(text, encoding="utf-8", newline="\n")
    return target
