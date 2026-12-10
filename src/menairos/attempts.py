"""The one policy of attempts: how many, with which model, from where (T-16).

hito-1.md 4.3 and 3.3. A session that fails is tried again once, with the
summary of what was tried and one step more of model; a second failure escalates
with the history. Everyone who launches or recovers a session asks this module:
``menairos siguiente`` (the orchestrator), ``menairos contexto`` (what the
session reads), the correction rounds of :mod:`menairos.pr_rounds` and, later,
the repaso (T-13). Nothing here writes: it reads the issue's comments, the way
:mod:`menairos.escalation` does, and decides.

**What counts as a failure.** An attempt of the role whose comments of the App
(the mark of :mod:`menairos.app_comments`) say it ended in ``fallo`` or
``plan-rechazado`` (the session's comment) or has an «Intento fallido» of the
publisher. An escalation is **not** a failure: it spends no attempt and moves no
model (T-14: three ``implementar`` with Sonnet, two of them escalations). An
attempt cut by the plan's quota (:data:`~menairos.app_comments.QUOTA_REASON`,
:mod:`menairos.quota`) is an infrastructure failure and does not count either.

**The window.** Failures count from the last escalation that Pedro answered
(:mod:`menairos.escalation`, the same rule as the rounds of T-10): his answer
starts a new window. An escalation that waits for him (:data:`PENDING`), that
another account took the label off, or that was cut between its comment and its
label, or that cannot be read, holds everything: :data:`WAIT`. One he took the
label off with no answer, or edited, does not: the session asks again
(hito-1.md 4.5, T-14), and it is not a failure.

**The ladder.** :data:`ATTEMPTS` per window (T-10-D27 moves here):

========  ==============  =========================================
failures  base Sonnet     base Opus
========  ==============  =========================================
0         launch, Sonnet  launch, Opus
1         launch, Opus    launch, Opus and **another approach**
2 or more escalate        escalate
========  ==============  =========================================

:func:`retry_step` is the step for any role. The effort never goes up.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from menairos import app_comments as ac
from menairos import escalation as esc
from menairos import inert_keys
from menairos.github import GitHub, GitHubError
from menairos.task_context import is_app

ATTEMPTS = inert_keys.ATTEMPTS
"""Attempts of one window (or round) at most; the second failure escalates."""
LAUNCH, WAIT, ESCALATE = "lanzar", "esperar", "escalar"
ROLES = ("implementar", "corregir", "revisar", "cerrar")
"""The roles of a session with a model."""
LADDER = ("haiku", "sonnet", "opus")
"""The models, from the smallest. Another name is repeated, not moved up."""

FAILED, ESCALATED, DONE, QUOTA = "fallo", "escalado", "publicado", "cuota"
"""How an attempt ended, from its comments."""
FIRST, AGAIN = "primer-intento", "otro-intento"
EXHAUSTED = "intentos-agotados"
HOLDING = {
    esc.PENDING: "escalado-pendiente",
    esc.FOREIGN: "escalado-retirada-ajena",
    esc.CUT: "escalado-cortado",
    esc.UNREADABLE: "escalado-ilegible",
}
"""The states of the escalation in force that hold a launch, and why."""
FROM_PLAN, FROM_APPROVED = "plan", "plan-aprobado"
ATTEMPT_KINDS = ("sesion", "fallo", "metricas", "escalado")
"""The marks that give an attempt a number."""


class AttemptsError(Exception):
    """The comments cannot be read as a history: nothing is launched or escalated."""


@dataclass(frozen=True)
class Step:
    """The model of an attempt, as a failure moves it."""

    model: str
    effort: str
    other_approach: bool = False
    """The model is the top of the ladder (or not on it) and was already tried:
    the session is told to take another approach."""


def after_failure(failures: int) -> str:
    """:data:`LAUNCH` while fewer than :data:`ATTEMPTS` failed, else escalate."""
    return LAUNCH if failures < ATTEMPTS else ESCALATE


def retry_step(role: str, failures: int, base: Mapping[str, str]) -> Step:
    """The model and effort of the next attempt of ``role``.

    ``base`` is ``{"modelo", "esfuerzo"}`` as :func:`menairos.models.model_choice`
    gives it. With no failure it is ``base``; with one, the next model of
    :data:`LADDER`, or the same one with ``other_approach`` at the top of the
    ladder or for a name that is not on it. The effort is never raised. It
    raises :class:`ValueError` for a role that has no session, a negative
    count, or a count that already escalates.
    """
    if role not in ROLES:
        raise ValueError(f"«{role}» no es el papel de una sesión con modelo")
    if failures < 0 or after_failure(failures) == ESCALATE:
        raise ValueError(f"con {failures} fallos no hay otro intento: se escala")
    model, effort = base["modelo"], base["esfuerzo"]
    if failures == 0:
        return Step(model, effort)
    family = _family(model)
    if family is None or family == LADDER[-1]:
        return Step(model, effort, other_approach=True)
    return Step(LADDER[LADDER.index(family) + 1], effort)


def _family(model: str) -> str | None:
    """The ladder's name inside ``model`` (``sonnet`` for ``claude-sonnet-5``)."""
    lowered = model.lower()
    return next((name for name in LADDER if name in lowered), None)


# ── The history of an issue ─────────────────────────────────────────────────


@dataclass(frozen=True)
class Attempt:
    """One attempt of a role, from the App's comments of its run."""

    role: str
    number: int
    run: int
    outcome: str
    when: datetime
    reason: str | None = None
    """The publisher's reason or the session's ``resultado``, a closed code."""
    url: str | None = None
    duration_ms: int | None = None
    approved_plan: bool = False
    """The session's comment holds a plan that passed review (hito-1.md 4.3)."""

    def as_json(self) -> dict[str, Any]:
        """The attempt for ``menairos contexto``: codes and numbers, no free text."""
        return {
            "papel": self.role,
            "intento": self.number,
            "ejecucion": self.run,
            "resultado": self.outcome,
            "motivo": self.reason,
            "fecha": self.when.isoformat(),
            "comentario": self.url,
            "duracion_ms": self.duration_ms,
            "plan_aprobado": self.approved_plan,
        }


@dataclass(frozen=True)
class History:
    """What the issue's comments say about one task and role."""

    attempts: tuple[Attempt, ...]
    highest: int
    """The highest attempt number of the role's marks, of any kind."""
    window_start: datetime | None
    """When Pedro's last answer closed the previous window; ``None`` if never."""
    gate: str | None
    """Why nothing may launch (:data:`HOLDING`), or ``None``."""

    @property
    def window(self) -> tuple[Attempt, ...]:
        start = self.window_start
        return tuple(a for a in self.attempts if start is None or a.when > start)


def history(
    comments: Iterable[Any],
    *,
    milestone: int,
    task: str,
    role: str,
    escalations: Sequence[esc.Escalation] = (),
    unreadable: bool = False,
) -> History:
    """The history of ``role`` in the task's comments, with its window.

    ``escalations`` are the issue's (:func:`menairos.escalation.standing`);
    ``unreadable`` says they could not be read, which holds everything.
    Raises :class:`AttemptsError` if a comment of the role has no readable date.
    """
    if role not in ROLES:
        raise ValueError(f"«{role}» no es el papel de una sesión con modelo")
    found: dict[tuple[int, int], dict[str, Any]] = {}
    highest = 0
    for comment in comments:
        if not isinstance(comment, dict) or not is_app(comment):
            continue
        body = comment.get("body")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        text = body.replace("\r\n", "\n") if isinstance(body, str) else ""
        mark = ac.read_mark(text)
        if (
            mark is None
            or mark.role != role
            or (mark.milestone, mark.task) != (milestone, task)
            or mark.kind not in ATTEMPT_KINDS
        ):
            continue
        highest = max(highest, mark.attempt)
        when = _when(comment.get("created_at"))  # pyright: ignore[reportUnknownMemberType]
        entry = found.setdefault(
            (mark.run, mark.attempt),
            {"outcomes": set[str](), "when": None, "reason": None, "approved": False},
        )
        if mark.kind != "metricas":
            # An attempt is dated by the comment that gives its outcome: the
            # metrics can come after Pedro's answer and are not the attempt.
            entry["when"] = max(entry["when"] or when, when)
        _read(mark.kind, text, entry, comment)  # pyright: ignore[reportUnknownArgumentType]
    attempts = tuple(
        sorted(
            (
                Attempt(
                    role,
                    number,
                    run,
                    _outcome(entry["outcomes"]),
                    entry["when"],
                    entry["reason"],
                    entry.get("url"),
                    entry.get("duration"),
                    entry["approved"],
                )
                for (run, number), entry in found.items()
                if entry["outcomes"]
            ),
            key=lambda a: (a.when, a.number),
        )
    )
    answered = [
        _when(e.removal) for e in escalations if e.state == esc.ANSWERED and e.removal
    ]
    newest = escalations[-1] if escalations else None
    gate = None
    if unreadable:
        gate = HOLDING[esc.UNREADABLE]
    elif newest is not None:
        gate = HOLDING.get(newest.state)
    return History(attempts, highest, max(answered, default=None), gate)


def _read(
    kind: str, text: str, entry: dict[str, Any], comment: Mapping[str, Any]
) -> None:
    """Fold one comment of the App into the attempt of its run."""
    outcomes: set[str] = entry["outcomes"]
    if kind == "fallo":
        reason = ac.failure_reason(text)
        outcomes.add(QUOTA if reason == ac.QUOTA_REASON else FAILED)
        entry["reason"] = entry["reason"] or reason
        entry["url"] = entry.get("url") or comment.get("html_url")
    elif kind == "escalado":
        outcomes.add(ESCALATED)
        entry["url"] = entry.get("url") or comment.get("html_url")
    elif kind == "sesion":
        result = ac.session_result(text)
        if result in ("fallo", "plan-rechazado"):
            outcomes.add(FAILED)
        elif result == "escalado":
            outcomes.add(ESCALATED)
        elif result in ("pr-listo", "revisado"):
            outcomes.add(DONE)
        entry["reason"] = entry["reason"] or result
        entry["url"] = comment.get("html_url") or entry.get("url")
        # The plan of an escalation may be the one the reviewer rejected twice
        # (automatico.md): only a ``fallo`` or a ``pr-listo`` went on after the
        # review passed.
        if result in ("fallo", "pr-listo") and "plan" in ac.texts(text):
            entry["approved"] = True
    elif kind == "metricas":
        entry["duration"] = ac.metrics_duration(text)


def _outcome(outcomes: set[str]) -> str:
    """The attempt's outcome: the quota wins, then an escalation, then the rest."""
    for name in (QUOTA, ESCALATED, DONE, FAILED):
        if name in outcomes:
            return name
    raise AssertionError("an attempt without an outcome")  # pragma: no cover


def _when(value: Any) -> datetime:
    if isinstance(value, str):
        try:
            moment = datetime.fromisoformat(value)
        except ValueError:
            moment = None
        else:
            if moment.tzinfo is not None:
                return moment
    raise AttemptsError("un comentario de la App no dice cuándo se escribió")


def quota_runs(
    comments: Iterable[Any], *, milestone: int, task: str, role: str
) -> frozenset[int]:
    """The runs whose attempt of ``role`` the plan's quota cut (they spend none).

    For a policy that counts its own attempts, as the correction rounds do
    (:func:`menairos.pr_rounds.plan`).
    """
    found = history(comments, milestone=milestone, task=task, role=role)
    return frozenset(a.run for a in found.attempts if a.outcome == QUOTA)


def read(
    client: GitHub,
    repo: str,
    issue: int,
    *,
    milestone: int,
    task: str,
    role: str = "implementar",
    owner: Mapping[str, Any] | None = None,
    comments: Sequence[Any] | None = None,
) -> History:
    """:func:`history` with what GitHub gives for ``issue`` of ``repo``.

    With no comment, nothing more is read. An escalation that cannot be read
    (a date, or the events or labels GitHub does not give) holds everything
    (:data:`HOLDING`); a comment without a date is an :class:`AttemptsError`.
    """
    listed = (
        list(comments)
        if comments is not None
        else list(client.get_all(f"repos/{repo}/issues/{issue}/comments"))
    )
    if not listed:
        return History((), 0, None, None)
    try:
        standing = esc.read(client, repo, issue, owner, comments=listed)
    except esc.EscalationError, GitHubError:
        return history(
            listed, milestone=milestone, task=task, role=role, unreadable=True
        )
    return history(
        listed, milestone=milestone, task=task, role=role, escalations=standing
    )


# ── Deciding ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Verdict:
    """What the policy says about the next attempt of a role."""

    action: str
    reason: str
    failures: int = 0
    attempt: int = 0
    """The number of the next attempt: one more than the highest."""
    step: Step | None = None
    start_from: str = FROM_PLAN
    """:data:`FROM_APPROVED` if the retry can start from a plan that passed
    review in this window; else :data:`FROM_PLAN`."""
    attempts: tuple[Attempt, ...] = field(default_factory=tuple[Attempt, ...])
    """What was tried in the window, oldest first: the summary for the session."""

    def as_json(self) -> dict[str, Any]:
        """The verdict for ``menairos contexto``: codes and numbers only."""
        step = self.step
        return {
            "accion": self.action,
            "motivo": self.reason,
            "fallos": self.failures,
            "maximo": ATTEMPTS,
            "intento": self.attempt,
            "modelo": None
            if step is None
            else {"modelo": step.model, "esfuerzo": step.effort},
            "otro_enfoque": step is not None and step.other_approach,
            "desde": self.start_from,
            "intentos": [a.as_json() for a in self.attempts],
        }


def decide(
    found: History,
    base: Mapping[str, str] | None,
    *,
    role: str = "implementar",
    unaccounted: int = 0,
) -> Verdict:
    """Launch, wait or escalate; see the module.

    ``base`` is the model of the role (:func:`~menairos.models.model_choice`);
    without it (who only asks whether to launch) the verdict has no step.
    ``unaccounted`` is the number of attempts of the window that died without
    leaving any comment (the repaso counts them from the runs): each is a
    failure.
    """
    window = found.window
    failures = sum(a.outcome == FAILED for a in window) + max(unaccounted, 0)
    number = found.highest + 1
    if found.gate is not None:
        return Verdict(WAIT, found.gate, failures, number, attempts=window)
    if after_failure(failures) == ESCALATE:
        return Verdict(ESCALATE, EXHAUSTED, failures, number, attempts=window)
    step = retry_step(role, failures, base) if base is not None else None
    approved = failures > 0 and any(a.approved_plan for a in window)
    return Verdict(
        LAUNCH,
        AGAIN if failures else FIRST,
        failures,
        number,
        step,
        FROM_APPROVED if approved else FROM_PLAN,
        window,
    )


# ── The escalation by failures ──────────────────────────────────────────────


def escalation_text(
    task: str, found: Verdict, *, blocked: Sequence[str] = ()
) -> dict[str, Any]:
    """The escalation of a task that failed :data:`ATTEMPTS` times, fixed text.

    Written by a job with no model (the repaso, T-13). It carries the history of
    the window: attempt, outcome, reason and run, nothing of what the model
    wrote. Both options ask for a comment before the label is taken off
    (R-12, T-14).
    """
    lines = [
        f"- Intento {a.number}: {a.outcome}"
        + (f" ({a.reason})" if a.reason else "")
        + (f", {a.url}" if a.url else "")
        for a in found.attempts
    ]
    context = f"{task} falló {found.failures} veces seguidas sin publicar un PR." + (
        " Esto se intentó:\n" + "\n".join(lines) if lines else ""
    )
    return {
        "contexto": context,
        "pregunta": "¿Cómo sigue la tarea?",
        "opciones": [
            {
                "texto": (
                    "Comenta aquí «A» con una pista y después quita necesita-pedro."
                ),
                "consecuencia": (
                    "Se lanza otro intento con tu respuesta y dos intentos nuevos."
                ),
            },
            {
                "texto": (
                    "Haz tú la tarea, comenta aquí «B» y después quita necesita-pedro."
                ),
                "consecuencia": "La tarea sigue contigo.",
            },
        ],
        "recomendacion": "A, con lo que falta según el historial.",
        "bloquea": list(blocked),
    }
