"""What the milestone report needs of GitHub, read outside the session (T-18).

The session of ``cerrar`` has no network and no GitHub token (its barrier,
:mod:`menairos.session_settings`), so a step of the workflow, with a read-only
token, runs ``menairos informe N --recoger FICHERO`` before it: :func:`collect`
reads GitHub and :func:`write` keeps it as JSON. In the session, ``menairos
informe N --datos FICHERO`` reads it back with :func:`read` and makes no call.

Only what a trusted author wrote, or what carries the App's mark, is kept (A3):

* the metrics of the pull requests (:mod:`menairos.milestone_metrics`: trusted
  author, this repository's branch, values with strict patterns);
* the decisions the reviewer marked, from the App's review comments;
* the consumption (hito-1.md 4.2, T-15): each ``metricas`` comment of the App in
  the issues of the tasks and in the tracking issue (read with
  :func:`menairos.app_comments.read_metrics`), and the budget notices of the
  tracking issue, whose day must give the digest of their mark.

Nothing free from GitHub is kept: texts are task ids, roles, model names from
the App's comments, numbers and days.
"""

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from menairos import app_comments as ac
from menairos import milestone_status as status
from menairos import notices, redaction
from menairos.app_comments import Trip
from menairos.closing_names import closing_branch
from menairos.github import GitHub
from menairos.milestone_metrics import (
    Metrics,
    PullMetrics,
    TaskMetrics,
    collect_metrics,
    reviewer_marks,
)
from menairos.session_output import CLOSING_TASK
from menairos.task_context import is_app

VERSION = 3
BUDGET_CODES = (notices.BUDGET, notices.BUDGET_WARNING)
_BUDGET_TEXT = {
    notices.BUDGET: re.compile(
        r"\*\*Presupuesto del día agotado\*\* \(([0-9]{4}-[0-9]{2}-[0-9]{2})\)"
    ),
    notices.BUDGET_WARNING: re.compile(
        r"\*\*Presupuesto del día cerca del tope\*\* \(([0-9]{4}-[0-9]{2}-[0-9]{2})\)"
    ),
}
_TASK = re.compile(r"T-(?:[0-9]{2}|[1-9][0-9]{2})|cierre")
_DECISION = re.compile(r"T-(?:[0-9]{2}|[1-9][0-9]{2})-D[1-9][0-9]*")
_WORD = re.compile(r"[a-z][a-z-]{0,39}")
_VALUE = re.compile(r"[\w .,:~()+-]{1,40}")
_BRANCH = re.compile(r"(?:feat|fix|docs|refactor|test|chore|ci)/[a-z0-9_.-]{1,100}")
"""The ``rama`` of ``tareas.schema.json``, loosely (git refuses the rest)."""
_MODEL = re.compile(r"[\w.:@/\[\]-]{1,80}")
_STATES = ("fusionado", "abierto", "cerrado")


class BadData(ValueError):
    """A file of data that is not the one ``--recoger`` writes."""


@dataclass(frozen=True)
class SessionRow:
    """One session with its metrics comment (T-15)."""

    task: str
    role: str
    attempt: int
    run: int
    metrics: ac.SessionMetrics


@dataclass(frozen=True)
class BudgetNotice:
    """A budget notice of the tracking issue: its code and its UTC day."""

    code: str
    day: str


@dataclass(frozen=True)
class Consumption:
    """The sessions of the milestone and the budget notices."""

    published: int
    sessions: tuple[SessionRow, ...]
    notices: tuple[BudgetNotice, ...]
    earlier_closing: bool = False
    """Whether a closing pull request of the App of an earlier milestone was
    merged: without one, this is the first milestone of the pilot (T-19, R-21)."""

    @property
    def task_sessions(self) -> int:
        """The sessions of the tasks (not of the closing), for ``hito-sesiones``."""
        return sum(1 for row in self.sessions if row.task != CLOSING_TASK)


NO_CONSUMPTION = Consumption(0, (), ())


@dataclass(frozen=True)
class Collected:
    """What the report needs of GitHub."""

    milestone: int
    metrics: Metrics
    marks: Mapping[str, tuple[str, ...]]
    consumption: Consumption


# ── Reading GitHub ──────────────────────────────────────────────────────────


def collect(
    client: GitHub, repo: str, milestone: int, tasks: Iterable[tuple[str, str]]
) -> Collected:
    """What the report of ``milestone`` needs, for its ``(id, rama)`` tasks."""
    pairs = list(tasks)
    metrics = collect_metrics(client, repo, pairs)
    marks = reviewer_marks(client, repo, pairs)
    return Collected(milestone, metrics, marks, consumption(client, repo, milestone))


def consumption(client: GitHub, repo: str, milestone: int) -> Consumption:
    """The metrics comments and budget notices of ``milestone`` in ``repo``."""
    seen = status.snapshot(client, repo)
    issues = status.task_issues(seen)
    tasks = sorted(
        (task, issue) for (task, number), issue in issues.items() if number == milestone
    )
    rows: list[SessionRow] = []
    for task, issue in tasks:
        rows += _sessions(client, repo, issue, milestone, task)
    found: list[BudgetNotice] = []
    tracking = status.tracking_issues(seen, milestone)
    if tracking:
        comments = _comments(client, repo, tracking[0])
        rows += _rows(comments, milestone, CLOSING_TASK)
        found = _budget_notices(comments, milestone)
    earlier = any(_earlier_closing(pull, repo, milestone) for pull in seen.pulls)
    return Consumption(len(tasks), tuple(rows), tuple(found), earlier)


def _earlier_closing(pull: Mapping[str, Any], repo: str, milestone: int) -> bool:
    """A merged closing pull request of the App, of a milestone before this one,
    from this repository (``closing_branch``, the App by login and id)."""
    head = pull.get("head")
    ref = head.get("ref") if isinstance(head, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    source = head.get("repo") if isinstance(head, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    name = source.get("full_name") if isinstance(source, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if not is_app(pull) or not pull.get("merged_at") or not isinstance(ref, str):
        return False
    if not isinstance(name, str) or name.lower() != repo.lower():
        return False
    return any(ref == closing_branch(earlier) for earlier in range(milestone))


def _comments(client: GitHub, repo: str, issue: Mapping[str, Any]) -> list[Any]:
    if issue.get("comments") == 0:
        return []
    return client.get_all(f"repos/{repo}/issues/{issue['number']}/comments")


def _sessions(
    client: GitHub, repo: str, issue: Mapping[str, Any], milestone: int, task: str
) -> list[SessionRow]:
    return _rows(_comments(client, repo, issue), milestone, task)


def _app_marks(comments: Iterable[Any]) -> Iterable[tuple[ac.Mark, str]]:
    for comment in comments:
        if not isinstance(comment, dict) or not is_app(comment):
            continue
        body = comment.get("body")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if not isinstance(body, str):
            continue
        text = body.replace("\r\n", "\n")
        mark = ac.read_mark(text)
        if mark is not None:
            yield mark, text


def _rows(comments: Iterable[Any], milestone: int, task: str) -> list[SessionRow]:
    """One row per session (its role, run, attempt and digest), the first comment."""
    rows: dict[tuple[str, int, int, str], SessionRow] = {}
    for mark, text in _app_marks(comments):
        if mark.kind != "metricas" or (mark.milestone, mark.task) != (milestone, task):
            continue
        key = (mark.role, mark.run, mark.attempt, mark.digest)
        if key not in rows:
            rows[key] = SessionRow(
                task, mark.role, mark.attempt, mark.run, ac.read_metrics(text)
            )
    return list(rows.values())


def _budget_notices(comments: Iterable[Any], milestone: int) -> list[BudgetNotice]:
    found: dict[tuple[str, str], BudgetNotice] = {}
    for mark, text in _app_marks(comments):
        if (
            mark.kind != notices.KIND
            or mark.role != notices.ROLE
            or (mark.milestone, mark.task) != (milestone, CLOSING_TASK)
        ):
            continue
        for code, pattern in _BUDGET_TEXT.items():
            seen = pattern.search(text)
            if seen is None:
                continue
            try:
                day = date.fromisoformat(seen[1])
            except ValueError:
                continue
            notice = notices.Notice(code, milestone, day.isoformat())
            if notice.digest(milestone) == mark.digest:
                found.setdefault((code, seen[1]), BudgetNotice(code, seen[1]))
    return sorted(found.values(), key=lambda n: (n.day, n.code))


# ── The file ────────────────────────────────────────────────────────────────


def to_json(data: Collected) -> dict[str, Any]:
    """The JSON of :func:`write`."""
    return {
        "version": VERSION,
        "hito": data.milestone,
        "metricas": {
            "tareas": [
                {
                    "tarea": t.task,
                    "rama": t.branch,
                    "prs": [
                        {
                            "numero": p.number,
                            "estado": p.state,
                            "tiempo": p.elapsed,
                            "plan_aprobado": p.plan_approved,
                            "n3": p.n3,
                            "rondas": p.changes_requested,
                            "ajustes": p.adjusted,
                        }
                        for p in t.pulls
                    ],
                }
                for t in data.metrics.tasks
            ],
            "descartados": data.metrics.ignored,
        },
        "revisor": {task: list(ids) for task, ids in data.marks.items()},
        "consumo": {
            "tareas_publicadas": data.consumption.published,
            "sesiones": [_row_json(row) for row in data.consumption.sessions],
            "avisos": [
                {"codigo": n.code, "dia": n.day} for n in data.consumption.notices
            ],
            "cierre_previo": data.consumption.earlier_closing,
        },
    }


def _row_json(row: SessionRow) -> dict[str, Any]:
    m = row.metrics
    return {
        "tarea": row.task,
        "papel": row.role,
        "intento": row.attempt,
        "ejecucion": row.run,
        "duracion_ms": m.duration_ms,
        "turnos": m.turns,
        "modelos": [list(model) for model in m.models],
        "disparos": None
        if m.trips is None
        else [[t.code, t.value, t.limit] for t in m.trips],
        "denegaciones": None if m.denials is None else dict(m.denials),
        "avisos": None if m.warnings is None else list(m.warnings),
        "programas": None if m.programs is None else dict(m.programs),
    }


def write(path: Path, data: Collected) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(to_json(data), ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
    return path


def read(path: Path, repo: str, milestone: int) -> Collected:
    """The data of ``path``, checked; :class:`BadData` if it is not valid."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BadData(f"no existe «{path}»: créalo con «--recoger»") from None
    except (OSError, UnicodeDecodeError, ValueError) as error:
        raise BadData(f"no se puede leer «{path}»: {error}") from None
    return from_json(raw, repo, milestone)


def from_json(raw: Any, repo: str, milestone: int) -> Collected:
    """Check every field: a file that is not what ``--recoger`` wrote is refused."""
    root = _obj(
        raw, "el fichero", ("version", "hito", "metricas", "revisor", "consumo")
    )
    if root["version"] != VERSION or type(root["version"]) is not int:
        raise BadData(f"versión de datos no válida (se espera {VERSION})")
    if type(root["hito"]) is not int or root["hito"] != milestone:
        raise BadData(f"los datos no son del hito {milestone}")
    metrics = _obj(root["metricas"], "metricas", ("tareas", "descartados"))
    tasks = tuple(
        _task_metrics(item, repo) for item in _list(metrics["tareas"], "tareas")
    )
    marks = _obj(root["revisor"], "revisor", None)
    found_marks: dict[str, tuple[str, ...]] = {}
    for task, ids in marks.items():
        _text(task, _TASK, "una tarea del revisor")
        found_marks[task] = tuple(
            _text(d, _DECISION, "una decisión del revisor") for d in _list(ids, task)
        )
    usage = _obj(
        root["consumo"],
        "consumo",
        ("tareas_publicadas", "sesiones", "avisos", "cierre_previo"),
    )
    if type(usage["cierre_previo"]) is not bool:
        raise BadData("«cierre_previo» no es true ni false")
    rows = tuple(_row(item) for item in _list(usage["sesiones"], "sesiones"))
    found_notices = tuple(_notice(item) for item in _list(usage["avisos"], "avisos"))
    return Collected(
        milestone,
        Metrics(tasks, _int(metrics["descartados"], "descartados")),
        found_marks,
        Consumption(
            _int(usage["tareas_publicadas"], "tareas_publicadas"),
            rows,
            found_notices,
            usage["cierre_previo"],
        ),
    )


def _task_metrics(raw: Any, repo: str) -> TaskMetrics:
    item = _obj(raw, "una tarea", ("tarea", "rama", "prs"))
    pulls: list[PullMetrics] = []
    for pull_raw in _list(item["prs"], "prs"):
        pull = _obj(
            pull_raw,
            "un PR",
            ("numero", "estado", "tiempo", "plan_aprobado", "n3", "rondas", "ajustes"),
        )
        number = _int(pull["numero"], "numero")
        if pull["estado"] not in _STATES:
            raise BadData("estado de un PR no válido")
        if type(pull["ajustes"]) is not bool:
            raise BadData("«ajustes» de un PR no es sí o no")
        pulls.append(
            PullMetrics(
                number=number,
                url=f"https://github.com/{repo}/pull/{number}",
                state=pull["estado"],
                elapsed=_text(pull["tiempo"], _VALUE, "un tiempo"),
                plan_approved=_text(pull["plan_aprobado"], _VALUE, "un plan aprobado"),
                n3=_text(pull["n3"], _VALUE, "una N3"),
                changes_requested=_int(pull["rondas"], "rondas"),
                adjusted=pull["ajustes"],
            )
        )
    return TaskMetrics(
        _text(item["tarea"], _TASK, "una tarea"),
        _text(item["rama"], _BRANCH, "una rama"),
        tuple(pulls),
    )


def _row(raw: Any) -> SessionRow:
    item = _obj(
        raw,
        "una sesión",
        (
            "tarea",
            "papel",
            "intento",
            "ejecucion",
            "duracion_ms",
            "turnos",
            "modelos",
            "disparos",
            "denegaciones",
            "avisos",
            "programas",
        ),
    )
    models: list[tuple[str, int, int, int, int]] = []
    for model_raw in _list(item["modelos"], "modelos"):
        model = _list(model_raw, "un modelo")
        if len(model) != 5:
            raise BadData("un modelo no tiene sus cinco datos")
        name = _text(model[0], _MODEL, "un modelo")
        a, b, c, d = (_int(value, "un consumo") for value in model[1:])
        models.append((name, a, b, c, d))
    trips: tuple[Trip, ...] | None = None
    if item["disparos"] is not None:
        found: list[Trip] = []
        for trip_raw in _list(item["disparos"], "disparos"):
            trip = _list(trip_raw, "un disparo")
            if len(trip) != 3:
                raise BadData("un disparo no tiene sus tres datos")
            found.append(
                Trip(
                    _text(trip[0], _WORD, "un disparo"),
                    _int(trip[1], "un disparo"),
                    _int(trip[2], "un disparo"),
                )
            )
        trips = tuple(found)
    denials: dict[str, int] | None = None
    if item["denegaciones"] is not None:
        raw_denials = _obj(item["denegaciones"], "denegaciones", None)
        denials = {
            _text(tool, _MODEL, "una herramienta"): _int(count, "una denegación")
            for tool, count in raw_denials.items()
        }
    warnings: tuple[str, ...] | None = None
    if item["avisos"] is not None:
        warnings = tuple(_list(item["avisos"], "avisos de una sesión"))
        if not all(isinstance(c, str) and c in ac.WARNINGS for c in warnings):
            raise BadData("aviso de una sesión no válido")
    programs: dict[str, int] | None = None
    if item["programas"] is not None:
        raw_programs = _obj(item["programas"], "programas", None)
        if not all(redaction.is_program(name) for name in raw_programs):
            raise BadData("programa de una denegación no válido")
        programs = {
            name: _int(count, "una denegación") for name, count in raw_programs.items()
        }
    return SessionRow(
        _text(item["tarea"], _TASK, "una tarea"),
        _text(item["papel"], _WORD, "un papel"),
        _int(item["intento"], "intento"),
        _int(item["ejecucion"], "ejecucion"),
        ac.SessionMetrics(
            _optional_int(item["duracion_ms"], "duracion_ms"),
            _optional_int(item["turnos"], "turnos"),
            tuple(models),
            trips,
            denials,
            warnings,
            programs,
        ),
    )


def _notice(raw: Any) -> BudgetNotice:
    item = _obj(raw, "un aviso", ("codigo", "dia"))
    if item["codigo"] not in BUDGET_CODES:
        raise BadData("código de aviso no válido")
    day = item["dia"]
    try:
        if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
            raise ValueError
    except ValueError:
        raise BadData("día de un aviso no válido") from None
    return BudgetNotice(item["codigo"], day)


def _obj(raw: Any, what: str, keys: tuple[str, ...] | None) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise BadData(f"{what} no es un objeto")
    found: dict[str, Any] = raw  # pyright: ignore[reportUnknownVariableType]
    if keys is not None and set(found) != set(keys):
        raise BadData(f"{what} no tiene las claves esperadas")
    return found


def _list(raw: Any, what: str) -> list[Any]:
    if not isinstance(raw, list):
        raise BadData(f"«{what}» no es una lista")
    return raw  # pyright: ignore[reportUnknownVariableType]


def _int(raw: Any, what: str) -> int:
    if type(raw) is not int or raw < 0:
        raise BadData(f"«{what}» no es un entero")
    return raw


def _optional_int(raw: Any, what: str) -> int | None:
    return None if raw is None else _int(raw, what)


def _text(raw: Any, pattern: re.Pattern[str], what: str) -> str:
    if not isinstance(raw, str) or pattern.fullmatch(raw) is None:
        raise BadData(f"{what} no es válido")
    return raw
