"""The orchestrator's notices in the tracking issue (hito-1.md 3.1 y 3.2, T-11).

A notice is a comment of the App on the tracking issue of a milestone, so that
it reaches Pedro (the issue is assigned to him); the table only shows what is
derived from the state. Each one carries the mark of :mod:`menairos.app_comments`
(``tipo=aviso``, ``tarea=cierre``, ``papel=orquestador``) with the digest of a
fixed key, and **is written once per key**: a notice with the same kind,
milestone and digest already there is not written again.

Texts are fixed, with numbers, UTC days and task ids only: nothing free reaches
them.

=================== ======================================= ====================
Code                Key (once per…)                         Where
=================== ======================================= ====================
``presupuesto``     milestone and UTC day                   the next task's one
``presupuesto-``    milestone and UTC day                   the next task's one
``aviso``
``local``           milestone and task                      its milestone's one
``credencial``      milestone and UTC day                   the task's milestone
``parado``          the rows left (task, state, step)       its milestone's one
fail-closed codes   code, milestone and UTC day             each active one
=================== ======================================= ====================

The fail-closed codes say that the orchestrator launched nothing because it
could not read something (note 1 of Pedro in T-11): ``pausa-ilegible``,
``sesiones-ilegibles``, ``plazas-ilegibles`` and ``sin-decidir``.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from menairos import app_comments as ac
from menairos.session_output import CLOSING_TASK
from menairos.task_context import is_app

KIND = "aviso"
ROLE = "orquestador"
BUDGET, LOCAL, STOPPED = "presupuesto", "local", "parado"
BUDGET_WARNING = "presupuesto-aviso"
CREDENTIAL = "credencial"
"""Written by the publisher alone (T-15): never in a file of notices."""
UNREADABLE_PAUSE = "pausa-ilegible"
UNREADABLE_SESSIONS = "sesiones-ilegibles"
UNREADABLE_SLOTS = "plazas-ilegibles"
UNDECIDED = "sin-decidir"
CLOSED = (UNREADABLE_PAUSE, UNREADABLE_SESSIONS, UNREADABLE_SLOTS, UNDECIDED)
"""The codes of «launched nothing because it could not read»."""
CODES = (BUDGET, BUDGET_WARNING, LOCAL, STOPPED, *CLOSED)

_WHAT = {
    UNREADABLE_PAUSE: (
        "`MENAIROS_PAUSA` tiene un valor que no se entiende, o el workflow fino no "
        "la pasa. Para pausar, ponla a `1`; para seguir, bórrala"
    ),
    UNREADABLE_SESSIONS: "no se pudieron contar las sesiones del día",
    UNREADABLE_SLOTS: "no se pudieron leer las tareas y sus plazas",
    UNDECIDED: "no se pudo decidir qué lanzar",
}
_DAY = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
STEP_MAX = 120
"""Characters of the step of a row of a ``parado`` notice."""


class BadNotice(ValueError):
    """A notice that does not have its form."""


@dataclass(frozen=True)
class Notice:
    """One notice; ``milestone`` ``None`` goes to every active milestone."""

    code: str
    milestone: int | None
    day: str | None = None
    task: str | None = None
    issue: int | None = None
    sessions: int | None = None
    cap: int | None = None
    rows: tuple[str, ...] = field(default=())
    """With ``parado``: the rows left, ``T-xx (#n): estado · paso``."""

    def key(self, milestone: int) -> str:
        """What makes it the same notice in ``milestone``."""
        if self.code == BUDGET:
            return f"aviso presupuesto hito={milestone} dia={self.day}"
        if self.code == BUDGET_WARNING:
            return f"aviso presupuesto-aviso hito={milestone} dia={self.day}"
        if self.code == LOCAL:
            return f"aviso local hito={milestone} tarea={self.task}"
        if self.code == CREDENTIAL:
            return f"aviso credencial hito={milestone} dia={self.day}"
        if self.code == STOPPED:
            return f"aviso parado hito={milestone} filas={'|'.join(self.rows)}"
        return f"aviso {self.code} hito={milestone} dia={self.day}"

    def digest(self, milestone: int) -> str:
        return ac.output_digest(self.key(milestone).encode())

    def mark(self, milestone: int, run: int) -> ac.Mark:
        return ac.Mark(
            KIND, milestone, CLOSING_TASK, ROLE, 1, run, self.digest(milestone)
        )

    def text(self, run: int) -> str:
        """The fixed text, under the mark."""
        if self.code == BUDGET:
            return (
                f"**Presupuesto del día agotado** ({self.day}): {self.sessions} de "
                f"{self.cap} sesiones con modelo en Actions "
                "(`guardarrailes.sesiones_dia`). No se lanza ningún `implementar` "
                "más hasta el día siguiente (UTC); las revisiones, las correcciones "
                "y el cierre siguen. Las sesiones locales de Claude Code no cuentan."
            )
        if self.code == BUDGET_WARNING:
            return (
                f"**Presupuesto del día cerca del tope** ({self.day}): al lanzar la "
                f"siguiente sesión serán {self.sessions} de {self.cap} "
                "(`guardarrailes.sesiones_dia`). Es solo un aviso "
                "(`guardarrailes.aviso_presupuesto_pct`): no se para nada."
            )
        if self.code == CREDENTIAL:
            return (
                f"**Una sesión murió al arrancar sin coste** ({self.day}): "
                f"{self.task}, en #{self.issue}. Lo más probable es que "
                "`CLAUDE_CODE_OAUTH_TOKEN` haya caducado: renueva el secreto del "
                f"repositorio. Mira la ejecución {run}."
            )
        if self.code == LOCAL:
            return (
                f"**Tarea local pendiente:** {self.task} (#{self.issue}), asignada a "
                f"ti. Lánzala con `/implementar {self.issue}`; el orquestador sigue "
                "con las que no dependen de ella."
            )
        if self.code == STOPPED:
            lines = [
                "**Hito parado:** ninguna de las tareas que quedan puede avanzar sin "
                "Pedro.",
                "",
                *(f"- {row}" for row in self.rows),
            ]
            return "\n".join(lines)
        return (
            f"**El orquestador no lanzó nada** ({self.day}): {_WHAT[self.code]}. "
            f"Mira la ejecución {run}."
        )

    def body(self, milestone: int, run: int) -> str:
        return f"{self.mark(milestone, run).text}\n{self.text(run)}\n"

    def as_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {"codigo": self.code, "hito": self.milestone}
        for key, value in (
            ("dia", self.day),
            ("tarea", self.task),
            ("issue", self.issue),
            ("sesiones", self.sessions),
            ("tope", self.cap),
        ):
            if value is not None:
                data[key] = value
        if self.rows:
            data["filas"] = list(self.rows)
        return data


def budget(milestone: int, day: date, sessions: int, cap: int) -> Notice:
    return Notice(BUDGET, milestone, day.isoformat(), sessions=sessions, cap=cap)


def budget_warning(milestone: int, day: date, sessions: int, cap: int) -> Notice:
    return Notice(
        BUDGET_WARNING, milestone, day.isoformat(), sessions=sessions, cap=cap
    )


def credential(milestone: int, day: date, task: str, issue: int) -> Notice:
    return Notice(CREDENTIAL, milestone, day.isoformat(), task=task, issue=issue)


def local(milestone: int, task: str, issue: int) -> Notice:
    return Notice(LOCAL, milestone, task=task, issue=issue)


def stopped(milestone: int, rows: Iterable[str]) -> Notice:
    return Notice(STOPPED, milestone, rows=tuple(rows))


def closed(code: str, day: date, milestone: int | None = None) -> Notice:
    if code not in CLOSED:
        raise BadNotice(f"«{code}» no es un aviso de fallo cerrado")
    return Notice(code, milestone, day.isoformat())


def checked(data: Any) -> Notice:
    """A notice of a JSON file; anything else is a :class:`BadNotice`."""
    if not isinstance(data, dict):
        raise BadNotice("un aviso que no es un objeto")
    item: dict[str, Any] = data  # pyright: ignore[reportUnknownVariableType]
    allowed = {"codigo", "hito", "dia", "tarea", "issue", "sesiones", "tope", "filas"}
    if set(item) - allowed:
        raise BadNotice(
            f"claves desconocidas en un aviso: {sorted(set(item) - allowed)}"
        )
    code = item.get("codigo")
    milestone = item.get("hito")
    if code not in CODES:
        raise BadNotice(f"código de aviso desconocido: {code!r}")
    if milestone is not None and (type(milestone) is not int or milestone < 0):
        raise BadNotice("un aviso con un hito que no es un número")

    def text(key: str, pattern: str) -> str:
        value = item.get(key)
        if not isinstance(value, str) or not re.fullmatch(pattern, value):
            raise BadNotice(f"un aviso «{code}» sin «{key}» válido")
        return value

    def number(key: str, low: int) -> int:
        value = item.get(key)
        if type(value) is not int or value < low:
            raise BadNotice(f"un aviso «{code}» sin «{key}» válido")
        return value

    if code in (BUDGET, BUDGET_WARNING):
        if milestone is None:
            raise BadNotice("el aviso de presupuesto va a un hito")
        return Notice(
            str(code),
            milestone,
            text("dia", _DAY),
            sessions=number("sesiones", 0),
            cap=number("tope", 1),
        )
    if code == LOCAL:
        if milestone is None:
            raise BadNotice("el aviso de tarea local va a un hito")
        return Notice(
            LOCAL, milestone, task=text("tarea", ac.TASK_ID), issue=number("issue", 1)
        )
    if code == STOPPED:
        rows = item.get("filas")
        if milestone is None or not isinstance(rows, list) or not rows:
            raise BadNotice("el aviso de hito parado va a un hito, con sus filas")
        row = rf"{ac.TASK_ID} \(#[1-9][0-9]*\): [A-Za-zá-úñ ]+ · [^\n|]{{1,{STEP_MAX}}}"
        found: list[str] = []
        for value in rows:  # pyright: ignore[reportUnknownVariableType]
            if not isinstance(value, str) or not re.fullmatch(row, value):
                raise BadNotice("una fila del aviso de hito parado sin su forma")
            found.append(value)
        return Notice(STOPPED, milestone, rows=tuple(found))
    return Notice(str(code), milestone, text("dia", _DAY))


def posted(comments: Iterable[Any], milestone: int) -> set[str]:
    """The digests of the notices of ``milestone`` already in ``comments``."""
    found: set[str] = set()
    for comment in comments:
        if not isinstance(comment, dict) or not is_app(comment):
            continue
        body = comment.get("body")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        mark = ac.read_mark(
            body.replace("\r\n", "\n") if isinstance(body, str) else None
        )
        if (
            mark is not None
            and mark.kind == KIND
            and mark.role == ROLE
            and mark.task == CLOSING_TASK
            and mark.milestone == milestone
        ):
            found.add(mark.digest)
    return found


def budget_spent(digests: set[str], milestone: int, day: date) -> bool:
    """Whether a ``presupuesto`` notice of ``day`` is among ``digests``."""
    return budget(milestone, day, 0, 1).digest(milestone) in digests


def row_text(task: str, issue: int | None, state: str, step: str) -> str:
    """A row of a ``parado`` notice, with the step cut to :data:`STEP_MAX`."""
    if len(step) > STEP_MAX:
        step = step[: STEP_MAX - 1] + "…"
    return f"{task} (#{issue}): {state} · {step}"
