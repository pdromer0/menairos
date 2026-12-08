"""The sessions of a UTC day and the daily cap (hito-1.md 3.1, T-11).

``menairos consumo dia`` counts them for the orchestrator and for the ``tope``
job of ``sesion.yml``, which stops an ``implementar`` once the day reaches
``guardarrailes.sesiones_dia``. The other roles go on whatever the count, and
the cap acts also with ``modo_observacion`` (temas 6.2 y 9.1).

**The source is the history of Actions**, never a file of the repository or an
artifact (tema 9.2): a session is a job named ``… / sesion`` (the ``sesion`` job
of ``sesion.yml`` called from a thin workflow) in a run of a thin workflow that
calls ``sesion.yml``. It counts when its job starts (it has steps: a job
cancelled before a runner took it has none), with or without a ``result`` (a
session cut short counts), on the UTC day of its ``started_at``.

- The jobs are read with ``filter=all``. A re-run copies the jobs it does not
  repeat into the new attempt with another id and the same ``started_at``
  (measured in T-11, run 48022825181), so a session is a (run, name,
  ``started_at``), never a job id. A re-run of the publisher is another job and
  never counts; a re-run of the session starts again and counts.
- The runs are those created since the day before (``created>=D-1``), listed
  per workflow; a run not updated since the day began cannot have a job that
  started in it, and its jobs are not read. Known limit: a re-run today of a run
  created two or more days ago is not seen (only Pedro can re-run).
- **It fails closed:** an error of GitHub, an answer it cannot read or a list
  that ``total_count`` says is longer than what it gave (GitHub's limit of 1 000
  results) raise :class:`Unreadable`, and nothing is launched.

Only the sessions in Actions count: the local ones of Claude Code use the same
subscription and leave no trace here, so the cap limits what the automatic mode
spends, not the total (decision of Pedro, T-11).
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any

from menairos.environment.actions import THIN_WORKFLOWS
from menairos.github import GitHub, GitHubError
from menairos.schemas import apply_defaults
from menairos.spec_validation import CONFIG_FILE, load_required

SESSION_REUSABLE = "sesion.yml"
SESSION_JOB = "sesion"
"""The name of the job of :data:`SESSION_REUSABLE`; GitHub shows it as
``<caller> / sesion``."""
_STARTED = ("in_progress", "completed")


class Unreadable(Exception):
    """The sessions of the day could not be counted."""


@dataclass(frozen=True)
class Count:
    """The sessions of ``day`` and the cap."""

    day: date
    sessions: int
    cap: int

    @property
    def launch(self) -> bool:
        """Whether one more ``implementar`` fits in the day."""
        return self.sessions < self.cap

    def as_json(self) -> dict[str, Any]:
        return {
            "dia": self.day.isoformat(),
            "sesiones": self.sessions,
            "tope": self.cap,
            "lanzar": self.launch,
        }


def session_workflows() -> tuple[str, ...]:
    """The files of the thin workflows that call ``sesion.yml``, once each."""
    found: list[str] = []
    for workflow in THIN_WORKFLOWS:
        name = PurePosixPath(workflow.path).name
        if SESSION_REUSABLE in workflow.reusables and name not in found:
            found.append(name)
    return tuple(found)


def daily_cap(root: Path) -> int:
    """``guardarrailes.sesiones_dia`` of the ``menairos.toml`` of ``root``."""
    config = apply_defaults("menairos", load_required(root, CONFIG_FILE, "menairos"))
    return int(config["guardarrailes"]["sesiones_dia"])


def utc_day(moment: datetime) -> date:
    """The UTC day of an aware ``moment``."""
    return moment.astimezone(UTC).date()


def count(
    client: GitHub,
    repo: str,
    day: date,
    cap: int,
    workflows: Iterable[str] | None = None,
) -> Count:
    """The sessions that started on ``day`` (UTC) in the thin workflows."""
    start = datetime(day.year, day.month, day.day, tzinfo=UTC)
    since = (day - timedelta(days=1)).isoformat()
    seen: set[tuple[int, str, str]] = set()
    try:
        for workflow in workflows if workflows is not None else session_workflows():
            for run in _runs(client, repo, workflow, since):
                if run.get("conclusion") == "skipped":
                    continue
                if _moment(run.get("updated_at")) < start:
                    continue
                for job in _jobs(client, repo, _integer(run.get("id"))):
                    started = _started_on(job, day)
                    if started is None:
                        continue
                    seen.add((_integer(run.get("id")), str(job["name"]), started))
    except GitHubError as error:
        raise Unreadable(f"GitHub no dejó leer las ejecuciones: {error}") from error
    return Count(day, len(seen), cap)


def _runs(
    client: GitHub, repo: str, workflow: str, since: str
) -> list[Mapping[str, Any]]:
    """The runs of ``workflow`` created since ``since``; none if it does not exist."""
    path = f"repos/{repo}/actions/workflows/{workflow}/runs"
    try:
        return _pages(client, path, {"created": f">={since}"}, "workflow_runs")
    except GitHubError as error:
        if error.status == 404:
            return []
        raise


def _jobs(client: GitHub, repo: str, run: int) -> list[Mapping[str, Any]]:
    path = f"repos/{repo}/actions/runs/{run}/jobs"
    return _pages(client, path, {"filter": "all"}, "jobs")


def _pages(
    client: GitHub, path: str, params: Mapping[str, Any], key: str
) -> list[Mapping[str, Any]]:
    """Every item of a list that comes as ``{total_count, key}``, page by page.

    It fails closed if the pages give fewer items than ``total_count``.
    """
    found: list[Mapping[str, Any]] = []
    page = 1
    while True:
        answer = client.get(path, {**params, "per_page": 100, "page": page})
        items = answer.get(key) if isinstance(answer, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        total = answer.get("total_count") if isinstance(answer, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if not isinstance(items, list) or not isinstance(total, int):
            raise Unreadable(f"GitHub dio una respuesta que no se entiende en {path}")
        for item in items:  # pyright: ignore[reportUnknownVariableType]
            if not isinstance(item, dict):
                raise Unreadable(f"GitHub dio un elemento que no se entiende en {path}")
            found.append(item)  # pyright: ignore[reportUnknownArgumentType]
        if len(found) >= total:
            return found
        if not items:
            raise Unreadable(
                f"{path}: GitHub cuenta {total} y solo da {len(found)}; "
                "sin la lista entera no se cuenta"
            )
        page += 1


def _started_on(job: Mapping[str, Any], day: date) -> str | None:
    """The ``started_at`` of a session job that started on ``day``, or ``None``."""
    name = job.get("name")
    if not isinstance(name, str) or not name.endswith(f" / {SESSION_JOB}"):
        return None
    if job.get("status") not in _STARTED or job.get("conclusion") == "skipped":
        return None
    if not job.get("steps"):
        # Cancelled before a runner took it: GitHub still gives a started_at.
        return None
    started = job.get("started_at")
    if not isinstance(started, str):
        raise Unreadable(f"un job {name} sin started_at")
    return started if utc_day(_moment(started)) == day else None


def _moment(value: Any) -> datetime:
    if not isinstance(value, str):
        raise Unreadable("una ejecución sin fecha")
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise Unreadable(f"una fecha que no se entiende: {value!r}") from error
    if moment.tzinfo is None:
        raise Unreadable(f"una fecha sin zona: {value!r}")
    return moment


def _integer(value: Any) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise Unreadable("un id que no es un número")
    return value


Clock = Callable[[], datetime]


def now() -> datetime:
    """The current moment, aware (UTC)."""
    return datetime.now(UTC)
