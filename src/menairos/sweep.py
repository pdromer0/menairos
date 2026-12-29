"""``menairos repaso``: what the scheduled sweep finishes (hito-1.md 3.3, T-13).

No model. Like ``siguiente`` and ``fusion``, two steps: :func:`decide` with a
read token (and ``actions: read`` for the runs), and :func:`apply` with the
App's (only ``issues``). The workflow runs the first scope of :func:`apply`
inside ``menairos-plaza`` and the one of the tracking issue inside
``menairos-seguimiento`` (T-12). It never merges and never cancels a run.

**What it looks at, in this order:**

1. **The pause** (``vars.MENAIROS_PAUSA``, as the thin workflow passes it):
   empty, everything; ``1``, only the reminders; any other value, only the
   reminders and the notice ``pausa-ilegible`` (it fails closed, as
   ``orquestar``; 3rd validation, R-17 and R-18).
2. **Reminders**, also with the pause: an open issue of a task or a tracking
   issue whose ``necesita-pedro`` was put (its last ``labeled``) at least
   ``escalado.recordatorio_horas`` ago gets one comment of the App that
   mentions the owner, once per that ``labeled``.
3. **Its own escalations**: one cut between its comment and its label gets the
   label; one of the repaso that Pedro took off with no answer (or whose
   answer he edited) is asked again once, with the same question (T-14).
4. **The open pull requests of the App** (nothing with ``necesita-pedro``):
   :func:`menairos.pr_merge.decide` with ``relaunch``, read-only. Anything to
   do (merge, a correction —a new round, another attempt of a dead one, the
   one the pause left after Pedro's answer—, update, relaunch an absent check
   (#193), escalate, a notice or a kept verdict) makes it a **candidate for the
   merge job**, which does it
   (the safety net, §2.3). With ``revision`` missing at the head, no kept
   verdict, no live ``revisar`` and no conflict (its correction brings a new
   head, #184), the policy of T-16 for that head:
   **relaunch ``revisar``** or **escalate**.

   **The closing pull request** (T-18, hito-1.md 3.3 and 5.1): no merge job
   (``--aprobar`` merges it) and never a correction (Pedro asks for it, R-37),
   only a ``revisar`` that was cut: with no ``revision`` of the App at its
   head (read here, not by :func:`menairos.pr_merge.decide`, which stops at
   ``pr-de-cierre``) and no ``necesita-pedro`` on the tracking issue, the same
   policy with the closing identity (the tracking issue and ``cierre``). At
   the second failure it does not escalate (``necesita-pedro`` there only means
   a failed closing, R-35): a notice in the tracking issue that mentions Pedro,
   once per head and runs, and no more relaunches (P6).
5. **An ``en-curso`` with no open pull request and no ``necesita-pedro``**
   (a task the orchestrator may launch): if no launch of it is alive
   (:mod:`menairos.launches`), :func:`menairos.attempts.decide` with the
   attempts that died with no comment: **relaunch ``implementar``** (under the
   daily cap), **escalate** (fixed text, ``necesita-pedro`` and no
   ``en-curso``) or wait.
6. **The next task**: with no session chosen, what ``menairos siguiente``
   would launch (:func:`menairos.orchestrator.decide`), with its notices.
7. **The closing** of each active milestone (:mod:`menairos.sweep_closing`).
   The first one to relaunch goes in ``cierre``, for the job of T-18 that
   calls ``preparar-cierre``: apart from the session of the tasks, at most one
   per run (P15).

At most **one session and one merge job per run**: ``revisar`` first, then a
relaunched ``implementar``, then a new one; and the merge candidates in the
order of :data:`MERGE_ORDER`. The rest waits for the next run.

**After a failed run** (``workflow_run``, #210): the thin workflow also starts
when a run of ``orquestador`` ends in ``failure``, with its ``run_id``
(``ended``). Then it only looks at the task whose launch mark of
``implementar`` is that run (open, ``en-curso``, no pull request, no
``necesita-pedro``): if that run spent an attempt (a ``fallo``, or a session that
started and left no comment), the policy of step 5 relaunches it (under the
daily cap) or escalates it. An attempt cut by the quota or that never started
(``cuota-agotada``, ``sin-arrancar``) waits for the scheduled run: the quota
spends no attempt, so relaunching it here could go on forever. With the pause,
nothing (only the notice ``pausa-ilegible``). No reminders, no next task, no
merge job, no closing. The thin workflow does not listen to itself: GitHub
rejects the whole file of a workflow that names itself in ``workflow_run``
(#217). So a session that ``repaso`` launched and that fails waits for the next
scheduled run or a manual one, as in v3.2.0.
"""

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from menairos import app_comments as ac
from menairos import (
    attempts,
    consumption,
    guardrails,
    launches,
    notices,
    orchestrator,
    pr_diff,
    pr_merge,
    pr_rounds,
    sweep_closing,
)
from menairos import escalation as esc
from menairos import milestone_status as status
from menairos.closing_names import closing_branch
from menairos.environment.github_ruleset import REVIEW_CHECK
from menairos.github import GitHub, GitHubError
from menairos.labels import IN_PROGRESS
from menairos.milestone_metrics import is_own_pull
from menairos.models import cap_effort, model_choice
from menairos.session_output import CLOSING_TASK
from menairos.spec_validation import UsageError
from menairos.task_context import is_app, is_trusted
from menairos.task_issues import find_markers, normalize_body
from menairos.tracking import tracked_milestone

NEEDS_PEDRO = esc.NEEDS_PEDRO
GO, PAUSED, UNREADABLE = "sin-pausa", "pausa", "pausa-ilegible"
SCHEDULE, DISPATCH, AFTER_RUN = "schedule", "workflow_dispatch", "workflow_run"
EVENTS = (SCHEDULE, DISPATCH, AFTER_RUN)
IMPLEMENT, REVIEW = "implementar", "revisar"
ROLE = "repaso"
"""The role of the marks the repaso writes (no session)."""
REMINDER = "recordatorio"
TASKS, TRACKING = "tareas", "seguimiento"
SCOPES = (TASKS, TRACKING)
LAUNCHERS = ("orquestador.yml", "implementar.yml", "repaso.yml")
"""The thin workflows that launch ``implementar``: before T-13 they left no
launch mark, so with none a live run of them is taken as the task's."""
REVIEWER = "revisar.yml"
MERGE_ORDER = (
    pr_merge.MERGE,
    pr_merge.CORRECT,
    pr_merge.UPDATE,
    pr_merge.RELAUNCH,
    pr_merge.ESCALATE,
    pr_merge.NOTICE,
    pr_merge.NOTHING,
)
"""Which candidate for the merge job goes first (``nada`` is a kept verdict)."""
EXHAUSTED = attempts.EXHAUSTED
CUT = "escalado-sin-etiqueta"
AGAIN_REASONS = pr_merge.AGAIN_REASONS
_SHA = re.compile(r"[0-9a-f]{40}")


# ── What it decides ─────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Reminder:
    """One reminder of an escalation with no answer."""

    issue: int
    event: int
    """The ``labeled`` of ``necesita-pedro`` it is about (once per event)."""
    milestone: int
    task: str
    since: str

    def as_json(self) -> dict[str, Any]:
        return {
            "issue": self.issue,
            "evento": self.event,
            "hito": self.milestone,
            "tarea": self.task,
            "desde": self.since,
        }


@dataclass(frozen=True)
class Raise:
    """An escalation the repaso writes (or completes) in an issue."""

    issue: int
    milestone: int
    task: str
    role: str
    reason: str
    attempt: int
    seed: str | None
    """What makes it the same escalation (the digest); ``None`` only puts the
    label of one that was cut."""
    text: Mapping[str, Any] | None
    release: bool
    """Whether ``en-curso`` goes: the task waits for Pedro, not for a recovery."""

    def as_json(self) -> dict[str, Any]:
        return {
            "issue": self.issue,
            "hito": self.milestone,
            "tarea": self.task,
            "papel": self.role,
            "motivo": self.reason,
            "intento": self.attempt,
            "semilla": self.seed,
            "texto": dict(self.text) if self.text is not None else None,
            "soltar": self.release,
        }


@dataclass(frozen=True)
class Session:
    """The session the repaso relaunches, with its model."""

    role: str
    issue: int
    milestone: int
    task: str
    attempt: int
    model: str
    effort: str
    other_approach: bool = False
    pr: int | None = None
    head: str | None = None
    reason: str = attempts.AGAIN
    branch: str | None = None
    """With ``implementar``: the task's branch, from the tasks file of ``main``."""

    def as_json(self) -> dict[str, Any]:
        return {
            "papel": self.role,
            "issue": self.issue,
            "hito": self.milestone,
            "tarea": self.task,
            "intento": self.attempt,
            "modelo": self.model,
            "esfuerzo": self.effort,
            "otro_enfoque": self.other_approach,
            "pr": self.pr,
            "sha": self.head,
            "motivo": self.reason,
            "rama": self.branch,
        }


@dataclass(frozen=True)
class Merge:
    """The pull request whose merge job the repaso launches (the safety net)."""

    pr: int
    head: str
    action: str
    reason: str

    def as_json(self) -> dict[str, Any]:
        return {
            "pr": self.pr,
            "sha": self.head,
            "accion": self.action,
            "motivo": self.reason,
        }


@dataclass(frozen=True)
class Decision:
    """What one run of the repaso does."""

    pause: str
    reminders: tuple[Reminder, ...] = ()
    raises: tuple[Raise, ...] = ()
    session: Session | None = None
    following: orchestrator.Decision | None = None
    """With no session of its own: what ``siguiente`` decided."""
    merge: Merge | None = None
    closings: tuple[sweep_closing.Verdict, ...] = ()
    notices: tuple[notices.Notice, ...] = ()
    waiting: tuple[str, ...] = field(default_factory=tuple[str, ...])
    """Fixed lines for the log: what waits, and why."""

    def as_json(self) -> dict[str, Any]:
        return {
            "pausa": self.pause,
            "recordatorios": [r.as_json() for r in self.reminders],
            "escalados": [r.as_json() for r in self.raises],
            "sesion": self.session.as_json() if self.session else None,
            "siguiente": self.following.as_json() if self.following else None,
            "fusion": self.merge.as_json() if self.merge else None,
            "cierres": [c.as_json() for c in self.closings],
            "cierre": next(
                (
                    c.milestone
                    for c in self.closings
                    if c.action == sweep_closing.RELAUNCH
                ),
                None,
            ),
            "avisos": [n.as_json() for n in self.notices],
            "espera": list(self.waiting),
        }


PullDecider = Callable[..., pr_merge.Decision]


def decide(
    root: Path,
    repo: str,
    *,
    pause: str,
    event: str = SCHEDULE,
    run: int | None = None,
    ended: int | None = None,
    client: GitHub | None = None,
    now: datetime | None = None,
    pull_decider: PullDecider | None = None,
) -> Decision:
    """What this run of the repaso does, read-only; see the module.

    ``run`` is this run (it is not a live run of another launch); ``ended``,
    with :data:`AFTER_RUN` and only with it, the run that ended in ``failure``;
    ``pull_decider`` is :func:`menairos.pr_merge.decide` (a double in tests).
    Raises :class:`~menairos.spec_validation.UsageError` or
    :class:`~menairos.github.GitHubError` if it cannot decide anything.
    """
    expected = status.project_repo(root)
    if expected.lower() != repo.lower():
        raise UsageError(
            f"--repo «{repo}» no es el proyecto de menairos.toml («{expected}»)"
        )
    if event not in EVENTS:
        raise UsageError(f"--evento «{event}» no es {' ni '.join(EVENTS)}")
    if (event == AFTER_RUN) != (ended is not None):
        raise UsageError(
            f"--terminada va con --evento {AFTER_RUN}, y solo con él: es la "
            "ejecución que acabó en failure"
        )
    config = status.config_of(root)
    reader = client if client is not None else GitHub(read_only=True)
    moment = now if now is not None else consumption.now()
    state = pause_state(pause)
    seen = status.snapshot(reader, repo)
    owner = _owner(reader, repo)
    waiting: list[str] = []
    if ended is not None:
        look = _Look(root, repo, reader, seen, owner, config, moment, run, waiting)
        return look.after_run(ended, state)
    reminders = _reminders(reader, seen, config, moment, waiting)
    if state != GO:
        found = (
            (notices.closed(notices.UNREADABLE_PAUSE, moment.date()),)
            if state == UNREADABLE
            else ()
        )
        return Decision(state, reminders, notices=found, waiting=tuple(waiting))
    look = _Look(root, repo, reader, seen, owner, config, moment, run, waiting)
    tasks = orchestrator.tasks(reader, root, seen)
    default_mode: str = config["modo"]["defecto"]
    raises: list[Raise] = []
    merges: list[tuple[int, Merge]] = []
    reviews: list[Session] = []
    relaunches: list[Session] = []
    decider = pull_decider if pull_decider is not None else pr_merge.decide
    for item in tasks:
        if item.issue is None or item.issue.get("state") != "open":
            continue
        opened = orchestrator.open_pull(seen, item)
        if opened is not None:
            if NEEDS_PEDRO in item.labels:
                continue
            look.pull(item, opened, decider, event, merges, reviews, raises)
        else:
            look.own_escalation(item, raises)
            if item.row.state == status.RUNNING and orchestrator.launchable(
                item, default_mode
            ):
                look.implement(item, relaunches, raises)
    for milestone in sorted(status.active(root, seen)):
        look.closing_pull(milestone, reviews, raises)
    found_notices: list[notices.Notice] = []
    session = reviews[0] if reviews else None
    if session is None and relaunches:
        session = look.under_cap(relaunches[0], found_notices)
    following = None
    if session is None and not relaunches:
        following = orchestrator.decide(
            root,
            repo,
            orchestrator.Event(),
            client=reader,
            today=moment.date(),
        )
        found_notices += following.notices
    merge = min(merges, key=lambda pair: pair[0])[1] if merges else None
    for skipped in sorted(merges, key=lambda pair: pair[0])[1:]:
        waiting.append(f"#{skipped[1].pr}: la fusión espera al siguiente repaso")
    for later in [*reviews[1:], *relaunches[(1 if session in relaunches else 0) :]]:
        waiting.append(
            f"#{later.issue}: {later.role} espera al siguiente repaso (una sesión "
            "por repaso)"
        )
    closings = look.closings()
    return Decision(
        GO,
        reminders,
        tuple(raises),
        session,
        following,
        merge,
        closings,
        tuple(found_notices),
        tuple(waiting),
    )


def pause_state(value: str) -> str:
    """:data:`GO` with no pause, :data:`PAUSED` with ``1``, else :data:`UNREADABLE`."""
    if value == "":
        return GO
    if value == "1":
        return PAUSED
    return UNREADABLE


def implement_base(
    config: Mapping[str, Any], task: Mapping[str, Any]
) -> dict[str, str]:
    """``modelos.implementacion`` of the task (``critica`` for a critical or
    delicate one), at most ``high``: the base of the ladder, never the model
    ``contexto`` already moved up."""
    key = (
        "critica" if task["critica"] or task["complejidad"] == "delicada" else "normal"
    )
    choice, _ = cap_effort(
        model_choice(config["modelos"]["implementacion"][key]), f"implementacion.{key}"
    )
    return choice


def review_base(config: Mapping[str, Any]) -> dict[str, str]:
    """``modelos.revisor_pr``, at most ``high``."""
    choice, _ = cap_effort(model_choice(config["modelos"]["revisor_pr"]), "revisor_pr")
    return choice


@dataclass
class _Look:
    """What one decision reads, and the comments it already read."""

    root: Path
    repo: str
    client: GitHub
    seen: status.Snapshot
    owner: Mapping[str, Any]
    config: Mapping[str, Any]
    moment: datetime
    run: int | None
    waiting: list[str]
    _comments: dict[int, list[Any]] = field(default_factory=lambda: {})

    def comments(self, issue: int) -> list[Any]:
        if issue not in self._comments:
            self._comments[issue] = list(
                self.client.get_all(f"repos/{self.repo}/issues/{issue}/comments")
            )
        return self._comments[issue]

    # 4. The open pull requests.

    def pull(
        self,
        item: orchestrator.Task,
        opened: Mapping[str, Any],
        decider: PullDecider,
        event: str,
        merges: list[tuple[int, Merge]],
        reviews: list[Session],
        raises: list[Raise],
    ) -> None:
        number = int(opened["number"])
        try:
            found = decider(
                self.root,
                self.repo,
                number,
                client=self.client,
                event=event,
                relaunch=True,
            )
        except (
            UsageError,
            GitHubError,
            pr_diff.DiffError,
            pr_rounds.RoundsError,
            esc.EscalationError,
            attempts.AttemptsError,
        ):
            self.waiting.append(f"#{number}: no se pudo decidir su fusión")
            return
        if found.sha is None:
            return
        if found.action != pr_merge.NOTHING or found.kept is not None:
            order = MERGE_ORDER.index(found.action)
            merges.append((order, Merge(number, found.sha, found.action, found.reason)))
            return
        if found.conflict:
            # Its correction is alive: it brings a new head, reviewed then (#184).
            return
        if dict(found.checks).get(REVIEW_CHECK) != pr_merge.MISSING:
            return
        task = str(item.task["id"])
        self.review(
            item.number, item.milestone, task, number, found.sha, reviews, raises
        )

    def closing_pull(
        self, milestone: int, reviews: list[Session], raises: list[Raise]
    ) -> None:
        """The ``revisar`` cut on the closing pull request of ``milestone``."""
        tracking = status.tracking_issues(self.seen, milestone)
        if not tracking or NEEDS_PEDRO in _labels(tracking[0]):
            return
        branch = closing_branch(milestone)
        found = [
            pull
            for pull in self.seen.pulls
            if _dig(pull, "state") == "open"
            and is_app(pull)
            and _dig(pull, "head", "ref") == branch
            and str(_dig(pull, "head", "repo", "full_name") or "").lower()
            == self.repo.lower()
        ]
        if len(found) != 1:
            return
        [pull] = found
        number, head = _dig(pull, "number"), _dig(pull, "head", "sha")
        if type(number) is not int or not isinstance(head, str):
            return
        try:
            if pr_merge.read_checks(self.client, self.repo, head)[REVIEW_CHECK] != (
                pr_merge.MISSING
            ):
                return
        except GitHubError:
            self.waiting.append(f"#{number}: no se pudieron leer sus checks")
            return
        issue = int(tracking[0]["number"])
        self.review(issue, milestone, CLOSING_TASK, number, head, reviews, raises)

    def review(
        self,
        issue: int,
        milestone: int,
        task: str,
        number: int,
        head: str,
        reviews: list[Session],
        raises: list[Raise],
    ) -> None:
        """``revision`` is missing at ``head``: the policy of T-16 for it.

        ``issue`` and ``task`` are the task's, or the tracking issue and
        ``cierre`` on the closing pull request.
        """
        try:
            comments = self.comments(issue)
            history = attempts.read(
                self.client,
                self.repo,
                issue,
                milestone=milestone,
                task=task,
                role=REVIEW,
                owner=self.owner,
                comments=comments,
            )
            if history.gate is not None:
                self.waiting.append(f"#{number}: revisar espera ({history.gate})")
                return
            quota = attempts.quota_runs(
                comments, milestone=milestone, task=task, role=REVIEW
            )
            runs: dict[int, tuple[datetime, str, bool]] = {}
            for listed in self._runs(REVIEWER, {"head_sha": head}):
                ident, when = _run_id(listed), _moment(listed.get("created_at"))
                runs[ident] = (when, "sesion", listed.get("status") != "completed")
            for launch in launches.launches(
                comments, milestone=milestone, task=task, role=REVIEW
            ):
                if launch.head != head or launch.run in runs:
                    continue
                living = launches.alive(self.client, self.repo, launch.run)
                runs[launch.run] = (launch.when, launches.CALLERS[REVIEW], living)
            if any(living for _, _, living in runs.values()):
                self.waiting.append(f"#{number}: hay una revisión viva")
                return
            failed: list[tuple[datetime, int]] = []
            start = history.window_start
            for ident, (when, caller, _) in sorted(runs.items()):
                if (start is not None and when <= start) or ident in quota:
                    continue
                if launches.started_session(self.client, self.repo, ident, caller):
                    failed.append((when, ident))
        except GitHubError, launches.LaunchError, attempts.AttemptsError:
            self.waiting.append(f"#{number}: no se pudieron leer sus revisiones")
            return
        failures = len(failed)
        if attempts.after_failure(failures) == attempts.ESCALATE:
            runs_text = [launches.run_url(self.repo, ident) for _, ident in failed]
            if task == CLOSING_TASK:
                raises.append(
                    Raise(
                        issue,
                        milestone,
                        task,
                        REVIEW,
                        EXHAUSTED,
                        failures,
                        f"{REVIEW} {EXHAUSTED} cierre cabeza={head} "
                        f"ejecuciones={','.join(str(i) for _, i in failed)}",
                        closing_review_text(number, head, runs_text),
                        False,
                    )
                )
                return
            raises.append(
                Raise(
                    issue,
                    milestone,
                    task,
                    REVIEW,
                    EXHAUSTED,
                    failures,
                    f"{REVIEW} {EXHAUSTED} cabeza={head} "
                    f"ejecuciones={','.join(str(i) for _, i in failed)}",
                    review_escalation_text(
                        number,
                        head,
                        runs_text,
                        pr_merge.dependents(self.root, milestone, task),
                    ),
                    False,
                )
            )
            return
        step = attempts.retry_step(REVIEW, failures, review_base(self.config))
        reviews.append(
            Session(
                REVIEW,
                issue,
                milestone,
                task,
                launches.next_attempt(
                    comments, milestone=milestone, task=task, role=REVIEW
                ),
                step.model,
                step.effort,
                step.other_approach,
                number,
                head,
                attempts.AGAIN if failures else attempts.FIRST,
            )
        )

    # After a failed run of orquestador (workflow_run, #210 and #217).

    def after_run(self, ended: int, state: str) -> Decision:
        """Only the task that ``ended`` launched: relaunch it or escalate it."""
        if state != GO:
            found = (
                (notices.closed(notices.UNREADABLE_PAUSE, self.moment.date()),)
                if state == UNREADABLE
                else ()
            )
            return Decision(state, notices=found, waiting=tuple(self.waiting))
        default_mode: str = self.config["modo"]["defecto"]
        relaunches: list[Session] = []
        raises: list[Raise] = []
        found_notices: list[notices.Notice] = []
        for item in orchestrator.tasks(self.client, self.root, self.seen):
            if item.issue is None or item.issue.get("state") != "open":
                continue
            if NEEDS_PEDRO in item.labels or orchestrator.open_pull(self.seen, item):
                continue
            if item.row.state != status.RUNNING or not orchestrator.launchable(
                item, default_mode
            ):
                continue
            milestone, task = item.milestone, str(item.task["id"])
            try:
                marks = launches.launches(
                    self.comments(item.number),
                    milestone=milestone,
                    task=task,
                    role=IMPLEMENT,
                )
            except GitHubError, launches.LaunchError:
                self.waiting.append(f"#{item.number}: no se pudieron leer sus marcas")
                continue
            if any(mark.run == ended for mark in marks):
                if self._spent(item, ended):
                    self.implement(item, relaunches, raises)
                break
        else:
            self.waiting.append(
                f"la ejecución {ended} no lanzó ningún implementar que siga en curso"
            )
        session = self.under_cap(relaunches[0], found_notices) if relaunches else None
        return Decision(
            GO,
            raises=tuple(raises),
            session=session,
            notices=tuple(found_notices),
            waiting=tuple(self.waiting),
        )

    def _spent(self, item: orchestrator.Task, ended: int) -> bool:
        """Whether ``ended`` spent an attempt of the task that can be relaunched
        now: a ``fallo`` or a session that started and left no comment, never
        the quota or a session that did not start."""
        issue, milestone, task = item.number, item.milestone, str(item.task["id"])
        try:
            comments = self.comments(issue)
            history = attempts.read(
                self.client,
                self.repo,
                issue,
                milestone=milestone,
                task=task,
                role=IMPLEMENT,
                owner=self.owner,
                comments=comments,
            )
            mine = [a for a in history.attempts if a.run == ended]
            for attempt in mine:
                if attempt.outcome == attempts.QUOTA:
                    held = ac.QUOTA_REASON
                elif attempt.reason == ac.NEVER_STARTED_REASON:
                    held = ac.NEVER_STARTED_REASON
                else:
                    continue
                self.waiting.append(f"#{issue}: {held}, espera al repaso")
                return False
            if any(a.outcome == attempts.FAILED for a in mine):
                return True
            if mine:
                self.waiting.append(f"#{issue}: la ejecución {ended} no falló")
                return False
            found = launches.status(
                self.client,
                self.repo,
                comments,
                milestone=milestone,
                task=task,
                role=IMPLEMENT,
                since=history.window_start,
            )
        except (
            GitHubError,
            launches.LaunchError,
            attempts.AttemptsError,
            esc.EscalationError,
        ):
            self.waiting.append(f"#{issue}: no se pudieron leer sus intentos")
            return False
        if any(launch.run == ended for launch in found.lost):
            return True
        self.waiting.append(f"#{issue}: la ejecución {ended} no gastó un intento")
        return False

    # 5. An en-curso with no pull request.

    def implement(
        self,
        item: orchestrator.Task,
        relaunches: list[Session],
        raises: list[Raise],
    ) -> None:
        issue, milestone, task = item.number, item.milestone, str(item.task["id"])
        try:
            verdict, lost, comments = self._policy(item)
            if verdict is None:
                return
            if (
                not launches.launches(
                    comments, milestone=milestone, task=task, role=IMPLEMENT
                )
                and self._legacy_alive()
            ):
                self.waiting.append(
                    f"#{issue}: hay una ejecución sin marca que puede ser la suya"
                )
                return
        except (
            GitHubError,
            launches.LaunchError,
            attempts.AttemptsError,
            esc.EscalationError,
        ):
            self.waiting.append(f"#{issue}: no se pudieron leer sus intentos")
            return
        if verdict.action == attempts.WAIT:
            self.waiting.append(f"#{issue}: espera ({verdict.reason})")
            return
        if verdict.action == attempts.ESCALATE:
            raises.append(self._exhausted(item, verdict, lost, comments))
            return
        step = verdict.step
        assert step is not None
        relaunches.append(
            Session(
                IMPLEMENT,
                issue,
                milestone,
                task,
                launches.next_attempt(
                    comments, milestone=milestone, task=task, role=IMPLEMENT
                ),
                step.model,
                step.effort,
                step.other_approach,
                reason=verdict.reason,
                branch=str(item.task["rama"]),
            )
        )

    def _policy(
        self, item: orchestrator.Task
    ) -> tuple[attempts.Verdict | None, tuple[launches.Launch, ...], list[Any]]:
        """The policy of ``implementar`` of the task, with its lost attempts;
        ``None`` while a launch is alive."""
        issue, milestone, task = item.number, item.milestone, str(item.task["id"])
        comments = self.comments(issue)
        history = attempts.read(
            self.client,
            self.repo,
            issue,
            milestone=milestone,
            task=task,
            role=IMPLEMENT,
            owner=self.owner,
            comments=comments,
        )
        found = launches.status(
            self.client,
            self.repo,
            comments,
            milestone=milestone,
            task=task,
            role=IMPLEMENT,
            since=history.window_start,
        )
        if found.alive is not None:
            self.waiting.append(f"#{issue}: implementar sigue vivo")
            return None, (), comments
        base = implement_base(self.config, item.task)
        verdict = attempts.decide(
            history, base, role=IMPLEMENT, unaccounted=len(found.lost)
        )
        return verdict, found.lost, comments

    def _exhausted(
        self,
        item: orchestrator.Task,
        verdict: attempts.Verdict,
        lost: Sequence[launches.Launch],
        comments: Sequence[Any],
    ) -> Raise:
        """The escalation of a task that failed twice, with the lost runs."""
        milestone, task = item.milestone, str(item.task["id"])
        dead = tuple(
            attempts.Attempt(
                IMPLEMENT,
                launch.attempt,
                launch.run,
                attempts.FAILED,
                launch.when,
                "sin-publicar",
                launches.run_url(self.repo, launch.run),
            )
            for launch in lost
        )
        tried = tuple(
            sorted((*verdict.attempts, *dead), key=lambda a: (a.when, a.number))
        )
        last = (
            launches.next_attempt(
                comments, milestone=milestone, task=task, role=IMPLEMENT
            )
            - 1
        )
        text = attempts.escalation_text(
            task,
            replace(verdict, attempts=tried),
            blocked=pr_merge.dependents(self.root, milestone, task),
        )
        return Raise(
            item.number,
            milestone,
            task,
            IMPLEMENT,
            EXHAUSTED,
            max(last, 1),
            f"{IMPLEMENT} {EXHAUSTED} intento={last} "
            f"ejecuciones={','.join(str(a.run) for a in tried)}",
            text,
            True,
        )

    # 3. Its own escalations, in an issue with no pull request.

    def own_escalation(self, item: orchestrator.Task, raises: list[Raise]) -> None:
        if item.issue is None or item.issue.get("comments") == 0:
            return
        issue, milestone, task = item.number, item.milestone, str(item.task["id"])
        try:
            comments = self.comments(issue)
            standing = esc.read(
                self.client, self.repo, issue, self.owner, comments=comments
            )
        except GitHubError, esc.EscalationError:
            self.waiting.append(f"#{issue}: no se pudo leer su escalado")
            return
        current = esc.current(standing)
        if current is None:
            return
        if current.state == esc.CUT:
            raises.append(
                Raise(
                    issue, milestone, task, current.mark.role, CUT, 1, None, None, True
                )
            )
            return
        if (
            current.state not in (esc.UNANSWERED, esc.EDITED)
            or current.mark.role != ROLE
        ):
            return
        try:
            verdict, _, _ = self._policy(item)
        except GitHubError, launches.LaunchError, attempts.AttemptsError:
            self.waiting.append(f"#{issue}: no se pudieron leer sus intentos")
            return
        if verdict is None or verdict.action != attempts.ESCALATE:
            return
        why = AGAIN_REASONS[0] if current.state == esc.UNANSWERED else AGAIN_REASONS[1]
        text = pr_rounds.again_text(
            ac.texts(current.body),
            current.url,
            blocked=pr_merge.dependents(self.root, milestone, task),
        )
        raises.append(
            Raise(
                issue,
                milestone,
                task,
                IMPLEMENT,
                why,
                max(current.mark.attempt, 1),
                f"{why} {current.id}",
                text,
                True,
            )
        )

    # The daily cap and the closings.

    def under_cap(
        self, session: Session, found: list[notices.Notice]
    ) -> Session | None:
        """``session`` if the day still has room for an ``implementar``."""
        day = self.moment.date()
        try:
            count = consumption.count(
                self.client, self.repo, day, consumption.daily_cap(self.root)
            )
        except consumption.Unreadable:
            found.append(
                notices.closed(notices.UNREADABLE_SESSIONS, day, session.milestone)
            )
            return None
        if not count.launch:
            found.append(
                notices.budget(session.milestone, day, count.sessions, count.cap)
            )
            self.waiting.append(f"#{session.issue}: presupuesto del día agotado")
            return None
        share = int(
            status.config_of(self.root)["guardarrailes"]["aviso_presupuesto_pct"]
        )
        if guardrails.day(count.sessions, count.cap, share):
            found.append(
                notices.budget_warning(
                    session.milestone, day, count.sessions + 1, count.cap
                )
            )
        return session

    def closings(self) -> tuple[sweep_closing.Verdict, ...]:
        found: list[sweep_closing.Verdict] = []
        for milestone in sorted(status.active(self.root, self.seen)):
            try:
                found.append(
                    sweep_closing.decide(
                        self.client,
                        self.root,
                        self.seen,
                        milestone,
                        owner=self.owner,
                        config=self.config,
                    )
                )
            except (
                GitHubError,
                launches.LaunchError,
                attempts.AttemptsError,
                esc.EscalationError,
            ):
                self.waiting.append(f"hito {milestone}: no se pudo decidir su cierre")
        return tuple(found)

    # Runs.

    def _runs(
        self, workflow: str, params: Mapping[str, str]
    ) -> list[Mapping[str, Any]]:
        path = f"repos/{self.repo}/actions/workflows/{workflow}/runs"
        try:
            answer = self.client.get(path, {**params, "per_page": 100})
        except GitHubError as error:
            if error.status == 404:
                return []
            raise
        runs = answer.get("workflow_runs") if isinstance(answer, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if not isinstance(runs, list):
            raise launches.LaunchError(
                f"GitHub dio una respuesta que no se entiende en {path}"
            )
        return [r for r in runs if isinstance(r, dict)]  # pyright: ignore[reportUnknownVariableType]

    def _legacy_alive(self) -> bool:
        """Whether a launcher has a run that is not done (other than this one)."""
        since = (self.moment.date() - timedelta(days=1)).isoformat()
        for workflow in LAUNCHERS:
            for listed in self._runs(workflow, {"created": f">={since}"}):
                if listed.get("status") != "completed" and _run_id(listed) != self.run:
                    return True
        return False


# ── Reminders ───────────────────────────────────────────────────────────────


def _reminders(
    client: GitHub,
    seen: status.Snapshot,
    config: Mapping[str, Any],
    moment: datetime,
    waiting: list[str],
) -> tuple[Reminder, ...]:
    hours = int(config["escalado"]["recordatorio_horas"])
    found: list[Reminder] = []
    for issue in seen.issues:
        if issue.get("state") != "open" or NEEDS_PEDRO not in _labels(issue):
            continue
        whose = _whose(issue, seen.owner)
        if whose is None:
            continue
        number = int(issue["number"])
        try:
            labelled = _last_labelled(client, seen.repo, number)
            if labelled is None:
                continue
            ident, since = labelled
            if moment - _moment(since) < timedelta(hours=hours):
                continue
            comments = client.get_all(f"repos/{seen.repo}/issues/{number}/comments")
            if reminded(comments, ident):
                continue
        except GitHubError, launches.LaunchError:
            waiting.append(f"#{number}: no se pudo mirar su recordatorio")
            continue
        found.append(Reminder(number, ident, whose[0], whose[1], since))
    return tuple(found)


def _whose(issue: Mapping[str, Any], owner: str) -> tuple[int, str] | None:
    """(milestone, task) of a task's issue or of a tracking issue (``cierre``)."""
    if not is_trusted(issue, owner):
        return None
    body = normalize_body(issue.get("body"))
    markers = find_markers(body)
    if len(markers) == 1:
        return markers[0].milestone, markers[0].task
    milestone = tracked_milestone(body)
    if milestone is not None and not markers:
        return milestone, CLOSING_TASK
    return None


def _last_labelled(client: GitHub, repo: str, issue: int) -> tuple[int, str] | None:
    """The id and date of the last ``labeled`` of ``necesita-pedro``."""
    last: tuple[datetime, int, str] | None = None
    for event in client.get_all(f"repos/{repo}/issues/{issue}/events"):
        if _dig(event, "event") != "labeled":
            continue
        if _dig(event, "label", "name") != NEEDS_PEDRO:
            continue
        created = _dig(event, "created_at")
        ident = _dig(event, "id")
        if not isinstance(created, str) or type(ident) is not int:
            raise launches.LaunchError(f"#{issue}: un evento labeled sin fecha o id")
        when = _moment(created)
        if last is None or (when, ident) > (last[0], last[1]):
            last = (when, ident, created)
    return None if last is None else (last[1], last[2])


def reminder_digest(event: int) -> str:
    return ac.output_digest(f"{REMINDER} evento={event}".encode())


def reminded(comments: Iterable[Any], event: int) -> bool:
    """Whether the App already reminded the ``labeled`` ``event``."""
    wanted = reminder_digest(event)
    return any(
        is_app(comment)
        and (mark := ac.read_mark(_dig(comment, "body"))) is not None
        and mark.kind == REMINDER
        and mark.digest == wanted
        for comment in comments
    )


def reminder_comment(reminder: Reminder, owner: str, hours: int, run: int) -> str:
    """The reminder: fixed text that mentions the owner (outside code)."""
    mark = ac.Mark(
        REMINDER,
        reminder.milestone,
        reminder.task,
        ROLE,
        1,
        run,
        reminder_digest(reminder.event),
    )
    return (
        "\n".join(
            [
                mark.text,
                "### Recordatorio",
                "",
                f"@{owner}, este issue lleva `{NEEDS_PEDRO}` desde {reminder.since} "
                f"(más de {hours} h) sin respuesta. Responde con un comentario y "
                "después quita la etiqueta. No se vuelve a recordar.",
            ]
        )
        + "\n"
    )


# ── Escalation texts ────────────────────────────────────────────────────────


CLOSING_REVIEW_NOTICE = "aviso"
"""The kind of the notice of a closing review that died twice (no label, P6)."""


def closing_review_text(number: int, head: str, runs: Sequence[str]) -> dict[str, Any]:
    """The notice of a ``revisar`` of the closing pull request that died twice."""
    listed = ", ".join(runs) or "ninguna con datos"
    return {
        "contexto": (
            f"La revisión automática del PR de cierre #{number} no publicó su "
            f"veredicto {len(runs)} veces en la cabeza {head}. Ejecuciones: {listed}."
        ),
    }


def closing_review_comment(item: Raise, owner: str, run: int) -> tuple[ac.Mark, str]:
    """The notice: fixed text that mentions the owner, with no label (P6)."""
    mark = ac.Mark(
        CLOSING_REVIEW_NOTICE,
        item.milestone,
        CLOSING_TASK,
        ROLE,
        max(item.attempt, 1),
        run,
        ac.output_digest((item.seed or "").encode()),
    )
    context = str((item.text or {}).get("contexto", ""))
    body = "\n".join(
        [
            mark.text,
            "### Revisión del PR de cierre sin veredicto",
            "",
            f"@{owner}, {context} El repaso no la vuelve a lanzar en esta cabeza y "
            f"no pone `{NEEDS_PEDRO}`, que en este issue solo es un cierre fallido. "
            "Para seguir, relanza en Actions una de esas ejecuciones de `revisar` "
            "(«Re-run jobs»): sin `revision` en la cabeza, el PR de cierre no se "
            "puede fusionar.",
        ]
    )
    return mark, body + "\n"


def review_escalation_text(
    number: int, head: str, runs: Sequence[str], blocked: Sequence[str]
) -> dict[str, Any]:
    """The escalation of a review that died twice at ``head``: fixed text, with
    its runs. Both options ask for a comment before the label goes (R-12)."""
    listed = ", ".join(runs) or "ninguna con datos"
    return {
        "contexto": (
            f"La revisión automática del PR #{number} no publicó su veredicto "
            f"{len(runs)} veces en la cabeza {head}. Ejecuciones: {listed}."
        ),
        "pregunta": "¿Cómo sigue la revisión?",
        "opciones": [
            {
                "texto": (
                    "Mira las ejecuciones, comenta aquí «A» y después quita "
                    "necesita-pedro."
                ),
                "consecuencia": (
                    "El repaso lanza otra revisión de la cabeza actual, con dos "
                    "intentos nuevos."
                ),
            },
            {
                "texto": (
                    "Cierra tú el PR si la tarea no sigue, comenta aquí «B» y "
                    "después quita necesita-pedro."
                ),
                "consecuencia": "La tarea queda contigo.",
            },
        ],
        "recomendacion": "A, si el fallo parece pasajero.",
        "bloquea": list(blocked),
    }


# ── Writing ─────────────────────────────────────────────────────────────────


def apply(
    data: Mapping[str, Any],
    root: Path,
    repo: str,
    run: int,
    *,
    scope: str = TASKS,
    client: GitHub | None = None,
) -> dict[str, Any]:
    """Write what the decision ``data`` (its JSON) says, with the App's token.

    :data:`TASKS` writes in the tasks' issues: reminders, escalations and the
    launch (``en-curso`` and the launch mark, read back before the group is
    let go). :data:`TRACKING` writes in the tracking issues: their reminders
    and the escalation of a failed closing. Every write is checked against
    GitHub first, and nothing written is written again.
    """
    if scope not in SCOPES:
        raise UsageError(f"--ambito «{scope}» no es {' ni '.join(SCOPES)}")
    decision = checked(data)
    writer = client if client is not None else GitHub()
    owner = repo.split("/")[0]
    hours = int(status.config_of(root)["escalado"]["recordatorio_horas"])
    done: dict[str, Any] = {
        "ambito": scope,
        "recordatorios": [],
        "escalados": [],
        "sesion": None,
        "fusion": None,
        "siguiente": None,
    }
    for reminder in decision.reminders:
        if (reminder.task == CLOSING_TASK) != (scope == TRACKING):
            continue
        if _remind(writer, repo, reminder, owner, hours, run):
            done["recordatorios"].append(reminder.issue)
    if scope == TRACKING:
        for item in decision.raises:
            if item.task == CLOSING_TASK and _notify_closing_review(
                writer, repo, item, owner, run
            ):
                done["escalados"].append(item.issue)
        for verdict in decision.closings:
            if verdict.action != sweep_closing.ESCALATE:
                continue
            if _escalate_closing(writer, repo, verdict, run):
                done["escalados"].append(verdict.tracking)
        return done
    for item in decision.raises:
        if item.task != CLOSING_TASK and _raise(writer, repo, item, run):
            done["escalados"].append(item.issue)
    if decision.session is not None:
        launched = _launch(writer, repo, decision.session, run)
        done["sesion"] = decision.session.as_json() if launched else None
    elif decision.following is not None:
        result = orchestrator.apply(decision.following, repo, run, client=writer)
        done["siguiente"] = result
        if result.get("hecho") == orchestrator.LAUNCHED:
            chosen = decision.following
            done["sesion"] = {
                "papel": IMPLEMENT,
                "issue": chosen.issue,
                "hito": chosen.milestone,
                "tarea": chosen.task,
                "intento": chosen.attempt,
                "modelo": None,
                "esfuerzo": None,
                "otro_enfoque": False,
                "pr": None,
                "sha": None,
                "motivo": chosen.reason,
                "rama": chosen.branch,
            }
    if decision.merge is not None:
        done["fusion"] = decision.merge.as_json()
    return done


def _remind(
    client: GitHub, repo: str, reminder: Reminder, owner: str, hours: int, run: int
) -> bool:
    """One reminder, if the label is still the one of its event."""
    issue = client.get(f"repos/{repo}/issues/{reminder.issue}")
    if _dig(issue, "state") != "open" or NEEDS_PEDRO not in _labels(issue):
        return False
    labelled = _last_labelled(client, repo, reminder.issue)
    if labelled is None or labelled[0] != reminder.event:
        return False
    path = f"repos/{repo}/issues/{reminder.issue}/comments"
    if reminded(client.get_all(path), reminder.event):
        return False
    client.post(path, {"body": reminder_comment(reminder, owner, hours, run)})
    return True


def _raise(client: GitHub, repo: str, item: Raise, run: int) -> bool:
    """The escalation (comment first, then the label), and ``en-curso`` off."""
    path = f"repos/{repo}/issues/{item.issue}"
    issue = client.get(path)
    if _dig(issue, "state") != "open":
        return False
    labels = _labels(issue)
    wrote = False
    if item.seed is not None and item.text is not None:
        if NEEDS_PEDRO in labels:
            return False  # escalated meanwhile: Pedro answers that one
        mark = ac.Mark(
            "escalado",
            item.milestone,
            item.task,
            ROLE,
            max(item.attempt, 1),
            run,
            ac.output_digest(item.seed.encode()),
        )
        if not _posted(client.get_all(f"{path}/comments"), mark.digest):
            client.post(
                f"{path}/comments", {"body": ac.escalation_comment(mark, item.text)}
            )
            wrote = True
    if NEEDS_PEDRO not in labels:
        client.post(f"{path}/labels", {"labels": [NEEDS_PEDRO]})
        wrote = True
    if item.release and IN_PROGRESS in labels:
        client.delete(f"{path}/labels/{IN_PROGRESS}")
        wrote = True
    return wrote


def _notify_closing_review(
    client: GitHub, repo: str, item: Raise, owner: str, run: int
) -> bool:
    """The notice of a dead closing review, once per head and runs (P6)."""
    path = f"repos/{repo}/issues/{item.issue}"
    if _dig(client.get(path), "state") != "open":
        return False
    mark, body = closing_review_comment(item, owner, run)
    for comment in client.get_all(f"{path}/comments"):
        found = ac.read_mark(_dig(comment, "body")) if is_app(comment) else None
        if (
            found is not None
            and found.kind == mark.kind
            and found.role == ROLE
            and found.digest == mark.digest
        ):
            return False
    client.post(f"{path}/comments", {"body": body})
    return True


def _escalate_closing(
    client: GitHub, repo: str, verdict: sweep_closing.Verdict, run: int
) -> bool:
    if verdict.tracking is None or verdict.seed is None:
        return False
    path = f"repos/{repo}/issues/{verdict.tracking}"
    issue = client.get(path)
    if NEEDS_PEDRO in _labels(issue):
        return False
    mark = sweep_closing.escalation_mark(verdict, run)
    if not _posted(client.get_all(f"{path}/comments"), mark.digest):
        text = sweep_closing.escalation_text(verdict, repo)
        client.post(f"{path}/comments", {"body": ac.escalation_comment(mark, text)})
    client.post(f"{path}/labels", {"labels": [NEEDS_PEDRO]})
    return True


def _launch(client: GitHub, repo: str, session: Session, run: int) -> bool:
    """The launch mark of a relaunch, after reading that nothing changed."""
    issue = client.get(f"repos/{repo}/issues/{session.issue}")
    labels = _labels(issue)
    if _dig(issue, "state") != "open" or NEEDS_PEDRO in labels:
        return False
    if session.role == IMPLEMENT:
        if IN_PROGRESS not in labels:
            return False
        branch = session.branch
        if branch is None:
            return False
        owner = repo.split("/")[0]
        pulls = client.get_all(
            f"repos/{repo}/pulls", {"state": "open", "head": f"{owner}:{branch}"}
        )
        if any(is_own_pull(p, repo, branch) for p in pulls):
            return False
        comments = client.get_all(f"repos/{repo}/issues/{session.issue}/comments")
        if (
            launches.next_attempt(
                comments,
                milestone=session.milestone,
                task=session.task,
                role=IMPLEMENT,
            )
            != session.attempt
        ):
            return False  # somebody launched it meanwhile
    else:
        pull = client.get(f"repos/{repo}/pulls/{session.pr}")
        if _dig(pull, "state") != "open" or _dig(pull, "head", "sha") != session.head:
            return False
        if session.head is None:
            return False
        if pr_merge.read_checks(client, repo, session.head)[REVIEW_CHECK] != (
            pr_merge.MISSING
        ):
            return False
    launches.write(
        client,
        repo,
        session.issue,
        milestone=session.milestone,
        task=session.task,
        role=session.role,
        attempt=session.attempt,
        run=run,
        head=session.head if session.role == REVIEW else None,
    )
    return True


def _posted(comments: Iterable[Any], digest: str) -> bool:
    return any(
        is_app(comment)
        and (mark := ac.read_mark(_dig(comment, "body"))) is not None
        and mark.kind == "escalado"
        and mark.digest == digest
        for comment in comments
    )


# ── The JSON of a decision ──────────────────────────────────────────────────


def checked(data: Mapping[str, Any]) -> Decision:
    """The decision of a JSON file; anything else is a :class:`UsageError`."""
    bad = UsageError("la decisión no tiene la forma de «menairos repaso»")
    try:
        pause = data["pausa"]
        if pause not in (GO, PAUSED, UNREADABLE):
            raise bad
        reminders = tuple(
            Reminder(
                _int(r["issue"]),
                _int(r["evento"]),
                _nat(r["hito"]),
                _task(r["tarea"]),
                _text(r["desde"]),
            )
            for r in data["recordatorios"]
        )
        raises = tuple(_raise_of(r) for r in data["escalados"])
        session = _session_of(data["sesion"]) if data["sesion"] is not None else None
        following = (
            orchestrator.checked(data["siguiente"])
            if data["siguiente"] is not None
            else None
        )
        merge = None
        if data["fusion"] is not None:
            raw = data["fusion"]
            head = raw["sha"]
            if not isinstance(head, str) or not _SHA.fullmatch(head):
                raise bad
            merge = Merge(
                _int(raw["pr"]), head, _text(raw["accion"]), _text(raw["motivo"])
            )
        closings = tuple(_closing_of(c) for c in data["cierres"])
        found = tuple(notices.checked(n) for n in data["avisos"])
        waiting = tuple(_text(w) for w in data["espera"])
    except (KeyError, TypeError, ValueError, notices.BadNotice) as error:
        raise bad from error
    return Decision(
        pause, reminders, raises, session, following, merge, closings, found, waiting
    )


def _raise_of(raw: Mapping[str, Any]) -> Raise:
    text = raw["texto"]
    seed = raw["semilla"]
    if (text is None) != (seed is None):
        raise ValueError("semilla y texto van juntos")
    if text is not None and not isinstance(text, dict):
        raise ValueError("texto")
    if seed is not None:
        _text(seed)
    release = raw["soltar"]
    if type(release) is not bool:
        raise ValueError("soltar")
    return Raise(
        _int(raw["issue"]),
        _nat(raw["hito"]),
        _task(raw["tarea"]),
        _text(raw["papel"]),
        _text(raw["motivo"]),
        _int(raw["intento"]),
        seed,
        text,  # pyright: ignore[reportUnknownArgumentType]
        release,
    )


def _session_of(raw: Mapping[str, Any]) -> Session:
    role = raw["papel"]
    if role not in (IMPLEMENT, REVIEW):
        raise ValueError("papel")
    head = raw["sha"]
    if role == REVIEW and (not isinstance(head, str) or not _SHA.fullmatch(head)):
        raise ValueError("sha")
    if role == IMPLEMENT and head is not None:
        raise ValueError("sha")
    model = _text(raw["modelo"])
    if not re.fullmatch(r"[a-z][a-z0-9.-]*", model):
        raise ValueError("modelo")
    effort = raw["esfuerzo"]
    if effort not in ("low", "medium", "high"):
        raise ValueError("esfuerzo")
    other = raw["otro_enfoque"]
    if type(other) is not bool:
        raise ValueError("otro_enfoque")
    pr = raw["pr"]
    if (pr is None) != (role == IMPLEMENT):
        raise ValueError("pr")
    return Session(
        role,
        _int(raw["issue"]),
        _nat(raw["hito"]),
        _task(raw["tarea"]),
        _int(raw["intento"]),
        model,
        effort,
        other,
        _int(pr) if pr is not None else None,
        head,
        _text(raw["motivo"]),
        raw["rama"] if isinstance(raw["rama"], str) else None,
    )


def _closing_of(raw: Mapping[str, Any]) -> sweep_closing.Verdict:
    action = raw["accion"]
    reason = raw["motivo"]
    if (
        action
        not in (
            sweep_closing.RELAUNCH,
            sweep_closing.ESCALATE,
            sweep_closing.NOTHING,
        )
        or reason not in sweep_closing.REASONS
    ):
        raise ValueError("cierre")
    failures = tuple(
        sweep_closing.Failure(_int(f["intento"]), _int(f["ejecucion"]), datetime.min)
        for f in raw["fallos"]
    )
    tracking = raw["seguimiento"]
    return sweep_closing.Verdict(
        _nat(raw["hito"]),
        action,
        reason,
        _int(tracking) if tracking is not None else None,
        raw["rama"] if isinstance(raw["rama"], str) else None,
        raw["intento"] if type(raw["intento"]) is int else 0,
        raw["modelo"] if isinstance(raw["modelo"], str) else None,
        raw["esfuerzo"] if isinstance(raw["esfuerzo"], str) else None,
        raw["otro_enfoque"] is True,
        failures,
        raw["semilla"] if isinstance(raw["semilla"], str) else None,
    )


def _int(value: Any) -> int:
    if type(value) is not int or value < 1:
        raise ValueError("un número que no vale")
    return value


def _nat(value: Any) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("un hito que no vale")
    return value


def _task(value: Any) -> str:
    if not isinstance(value, str) or not re.fullmatch(
        rf"{ac.TASK_ID}|{CLOSING_TASK}", value
    ):
        raise ValueError("una tarea que no vale")
    return value


def _text(value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError("un texto vacío")
    return value


# ── Small helpers ───────────────────────────────────────────────────────────


def _owner(client: GitHub, repo: str) -> Mapping[str, Any]:
    owner = _dig(client.get(f"repos/{repo}"), "owner")
    if not isinstance(owner, dict):
        raise GitHubError(
            f"no se puede leer el dueño de {repo}",
            status=None,
            method="GET",
            path=f"repos/{repo}",
        )
    return owner  # pyright: ignore[reportUnknownVariableType]


def _labels(item: Any) -> set[str]:
    found = _dig(item, "labels")
    if not isinstance(found, list):
        return set()
    return {str(_dig(label, "name")) for label in found}  # pyright: ignore[reportUnknownVariableType]


def _run_id(run: Mapping[str, Any]) -> int:
    ident = run.get("id")
    if type(ident) is not int:
        raise launches.LaunchError("una ejecución sin id")
    return ident


def _moment(value: Any) -> datetime:
    if isinstance(value, str):
        try:
            moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            moment = None
        if moment is not None and moment.tzinfo is not None:
            return moment
    raise launches.LaunchError(f"una fecha que no se entiende: {value!r}")


def _dig(value: Any, *keys: str) -> Any:
    for name in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(name)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return value  # pyright: ignore[reportUnknownVariableType]
