"""Whether the repaso relaunches ``cerrar``: a failed closing (T-13, criterion 7).

hito-1.md 3.3 and 5.1 (3rd validation, R-24, R-28 to R-32 and R-39). With no
model and read-only; the repaso writes the escalation and T-18 adds the job
that calls the reusable ``cerrar`` with what :func:`decide` gives.

**When it is relaunched.** Every published task of the milestone closed (a
task of its tasks file with no issue is not published: nothing to close yet),
its tracking issue there (:mod:`menairos.tracking`), no branch
:func:`~menairos.milestone_closing.closing_branch` and no closing pull request
of the milestone, open, closed or merged (R-28), and no live run of ``cerrar``,
launched by its event or by the repaso (R-39).

**The signal of a live run** covers both: whoever launches a session of
``cerrar`` writes first the launch mark in the tracking issue
(:mod:`menairos.launches`, role ``cerrar``, task ``cierre``), as the
orchestrator does for ``implementar``. The job that launches it is T-18's, from
the repaso and from its event, and it writes the mark: T-13 only decides.

**The policy of T-16** (:mod:`menairos.attempts`), with its step of model from
``modelos.informe``: relaunched once, escalated at the second failure. The
failures are the attempts of ``cerrar`` in the tracking issue (the publisher's
comments, and the launches that died after starting their session with no
comment) **since Pedro last took ``necesita-pedro`` off** (R-31). After such a
removal, with or without a comment (in the tracking issue the label only means
a failed closing, R-35), there is **one** attempt more: it is given to
:func:`~menairos.attempts.decide` as one failure more, so it goes with the step
and, if it fails, escalates again. A removal by another account changes
nothing.

**What stops it**, and what it says instead (``nada`` and a reason): the label
on the tracking issue, the branch or any closing pull request, a live run. With
the branch and no pull request and no live run (the publisher pushed it and was
cut) it does not relaunch: it escalates (R-30).

**The escalation** (R-32) is fixed text, with the mark of §4.1 (``tipo=escalado``,
role ``repaso``, task ``cierre``) and the ``run_id`` of the last two failures:
:func:`escalation_text`.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from menairos import app_comments as ac
from menairos import attempts, launches
from menairos import escalation as esc
from menairos import milestone_status as status
from menairos.github import GitHub, GitHubError
from menairos.milestone_closing import closing_branch
from menairos.models import cap_effort, model_choice
from menairos.session_output import CLOSING_TASK
from menairos.task_context import is_app

RELAUNCH, ESCALATE, NOTHING = "relanzar", "escalar", "nada"
ROLE = "cerrar"
WRITER = "repaso"
"""The role in the mark of the escalation: the repaso writes it, no session."""
UNPUBLISHED = "sin-publicar"
OPEN_TASKS = "tareas-abiertas"
NO_TRACKING = "sin-seguimiento"
PULL = "pr-de-cierre"
BRANCH_ONLY = "rama-sin-pr"
LABELLED = "escalado-pendiente"
FOREIGN = "retirada-ajena"
ALIVE = "cerrar-vivo"
REASONS: Mapping[str, str] = {
    UNPUBLISHED: "el hito tiene tareas sin publicar, o ninguna",
    OPEN_TASKS: "quedan tareas publicadas abiertas",
    NO_TRACKING: "el hito no tiene issue de seguimiento",
    PULL: "el hito ya tiene un PR de cierre (abierto, cerrado o fusionado)",
    BRANCH_ONLY: "la rama de cierre existe y no tiene PR: se escala, no se relanza",
    LABELLED: "el seguimiento lleva necesita-pedro: espera a Pedro",
    FOREIGN: "otra cuenta quitó necesita-pedro: no es Pedro, no se relanza",
    ALIVE: "hay una ejecución viva de cerrar",
    attempts.FIRST: "cerrar no tiene ninguna ejecución: se lanza",
    attempts.AGAIN: "cerrar falló: otro intento",
    attempts.EXHAUSTED: "cerrar falló dos veces: se escala",
}


@dataclass(frozen=True)
class Failure:
    """A failed attempt of ``cerrar``: its run, for the escalation."""

    attempt: int
    run: int
    when: datetime


@dataclass(frozen=True)
class Verdict:
    """What the repaso does about the closing of a milestone."""

    milestone: int
    action: str
    reason: str
    tracking: int | None = None
    branch: str | None = None
    attempt: int = 0
    """With ``relanzar``: the number of the next attempt; with ``escalar``, the
    last one (at least 1)."""
    model: str | None = None
    effort: str | None = None
    other_approach: bool = False
    failures: tuple[Failure, ...] = field(default_factory=tuple[Failure, ...])
    """With ``escalar`` por fallos, the failed attempts counted, oldest first."""
    seed: str | None = None
    """With ``escalar``: what makes the escalation the same one (its digest)."""

    def as_json(self) -> dict[str, Any]:
        return {
            "hito": self.milestone,
            "accion": self.action,
            "motivo": self.reason,
            "mensaje": REASONS[self.reason],
            "seguimiento": self.tracking,
            "rama": self.branch,
            "intento": self.attempt,
            "modelo": self.model,
            "esfuerzo": self.effort,
            "otro_enfoque": self.other_approach,
            "fallos": [
                {"intento": f.attempt, "ejecucion": f.run} for f in self.failures
            ],
            "semilla": self.seed,
        }


def base_model(config: Mapping[str, Any]) -> dict[str, str]:
    """``modelos.informe``, the model of the closing session, at most ``high``."""
    choice, _ = cap_effort(model_choice(config["modelos"]["informe"]), "informe")
    return choice


def decide(
    client: GitHub,
    root: Path,
    seen: status.Snapshot,
    milestone: int,
    *,
    owner: Mapping[str, Any],
    config: Mapping[str, Any],
) -> Verdict:
    """The closing of ``milestone``: relaunch, escalate or nothing; see the module.

    Raises :class:`~menairos.github.GitHubError`,
    :class:`~menairos.launches.LaunchError` or
    :class:`~menairos.attempts.AttemptsError` if it cannot tell: the caller
    launches nothing for this milestone.
    """
    repo = seen.repo
    tasks = status.tasks_of(root, milestone, seen)
    issues = status.task_issues(seen)
    published = [issues.get((task["id"], milestone)) for task in tasks]
    if not published or any(issue is None for issue in published):
        return Verdict(milestone, NOTHING, UNPUBLISHED)
    if any(issue is not None and issue.get("state") != "closed" for issue in published):
        return Verdict(milestone, NOTHING, OPEN_TASKS)
    found = status.tracking_issues(seen, milestone)
    if not found:
        return Verdict(milestone, NOTHING, NO_TRACKING)
    tracking = found[0]
    number = int(tracking["number"])
    branch = closing_branch(milestone)

    def nothing(reason: str) -> Verdict:
        return Verdict(milestone, NOTHING, reason, number, branch)

    if any(_from_branch(pull, repo, branch) for pull in seen.pulls):
        return nothing(PULL)
    # A live run first: its publisher may have pushed the branch and not yet
    # opened the pull request (that is no cut closing, R-30).
    comments = list(client.get_all(f"repos/{repo}/issues/{number}/comments"))
    state = launches.status(
        client, repo, comments, milestone=milestone, task=CLOSING_TASK, role=ROLE
    )
    if state.alive is not None:
        return nothing(ALIVE)
    labelled = esc.NEEDS_PEDRO in _labels(tracking)
    if _branch_exists(client, repo, branch):
        if labelled:
            return nothing(LABELLED)
        return Verdict(
            milestone,
            ESCALATE,
            BRANCH_ONLY,
            number,
            branch,
            attempt=1,
            seed=f"{BRANCH_ONLY} {branch}",
        )
    if labelled:
        return nothing(LABELLED)
    events = list(client.get_all(f"repos/{repo}/issues/{number}/events"))
    removal, foreign = _removal(comments, events, owner)
    if foreign:
        return nothing(FOREIGN)
    lost = [x for x in state.lost if removal is None or x.when > removal]
    history = attempts.history(
        comments, milestone=milestone, task=CLOSING_TASK, role=ROLE
    )
    history = replace(history, window_start=removal, gate=None)
    extra = 1 if removal is not None else 0
    verdict = attempts.decide(
        history, base_model(config), role=ROLE, unaccounted=len(lost) + extra
    )
    failed = sorted(
        [
            Failure(a.number, a.run, a.when)
            for a in history.attempts
            if a.outcome == attempts.FAILED
        ]
        + [Failure(x.attempt, x.run, x.when) for x in state.lost],
        key=lambda f: (f.when, f.attempt),
    )
    following = launches.next_attempt(
        comments, milestone=milestone, task=CLOSING_TASK, role=ROLE
    )
    if verdict.action == attempts.ESCALATE:
        last = failed[-2:]
        seed = (
            f"{attempts.EXHAUSTED} ventana={removal.isoformat() if removal else '-'} "
            f"ejecuciones={','.join(str(f.run) for f in last)}"
        )
        return Verdict(
            milestone,
            ESCALATE,
            attempts.EXHAUSTED,
            number,
            branch,
            attempt=max(following - 1, 1),
            failures=tuple(last),
            seed=seed,
        )
    step = verdict.step
    assert step is not None
    return Verdict(
        milestone,
        RELAUNCH,
        verdict.reason,
        number,
        branch,
        attempt=following,
        model=step.model,
        effort=step.effort,
        other_approach=step.other_approach,
    )


def _from_branch(pull: Any, repo: str, branch: str) -> bool:
    """A pull request of the closing branch of this repository, in any state."""
    if not isinstance(pull, dict):
        return False
    head = pull.get("head")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if not isinstance(head, dict):
        return False
    source = head.get("repo")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    name = source.get("full_name") if isinstance(source, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return (
        head.get("ref") == branch  # pyright: ignore[reportUnknownMemberType]
        and isinstance(name, str)
        and name.lower() == repo.lower()
    )


def _branch_exists(client: GitHub, repo: str, branch: str) -> bool:
    """``GET git/ref/heads/<branch>``: a 404 is no branch (GitHub's documentation)."""
    try:
        client.get(f"repos/{repo}/git/ref/heads/{branch}")
    except GitHubError as error:
        if error.status == 404:
            return False
        raise
    return True


def _removal(
    comments: Sequence[Any], events: Sequence[Any], owner: Mapping[str, Any]
) -> tuple[datetime | None, bool]:
    """When Pedro last took ``necesita-pedro`` off, and whether, after the last
    escalation of the App, only another account took it off (that is not
    Pedro: nothing is relaunched)."""
    escalated = [
        when
        for comment in comments
        if is_app(comment)
        and (mark := ac.read_mark(_dig(comment, "body"))) is not None
        and mark.kind == "escalado"
        and (when := _when(_dig(comment, "created_at"))) is not None
    ]
    last_escalation = max(escalated, default=None)
    by_owner: datetime | None = None
    by_others: datetime | None = None
    for event in events:
        if _dig(event, "event") != "unlabeled":
            continue
        if _dig(event, "label", "name") != esc.NEEDS_PEDRO:
            continue
        when = _when(_dig(event, "created_at"))
        if when is None:
            raise esc.EscalationError("una retirada de necesita-pedro sin fecha")
        if esc.is_owner(_dig(event, "actor"), owner):
            by_owner = max(by_owner or when, when)
        else:
            by_others = max(by_others or when, when)
    foreign = (
        last_escalation is not None
        and by_others is not None
        and by_others > last_escalation
        and (by_owner is None or by_owner < last_escalation)
    )
    return by_owner, foreign


# ── The escalation ──────────────────────────────────────────────────────────


def escalation_text(verdict: Verdict, repo: str) -> dict[str, Any]:
    """The escalation of a failed closing, fixed text (R-32): the runs, nothing
    of a model. Both options say what to do before taking the label off."""
    branch = verdict.branch or closing_branch(verdict.milestone)
    if verdict.reason == BRANCH_ONLY:
        return {
            "contexto": (
                f"La rama {branch} existe y no tiene PR de cierre: el publicador "
                "la subió y se cortó antes de abrirlo. El repaso no relanza cerrar "
                "con la rama."
            ),
            "pregunta": "¿Cómo sigue el cierre?",
            "opciones": [
                {
                    "texto": (
                        f"Borra la rama {branch}, comenta aquí «A» y después quita "
                        "necesita-pedro."
                    ),
                    "consecuencia": "El repaso lanza cerrar una vez más.",
                },
                {
                    "texto": (
                        "Abre tú el PR de cierre desde la rama, comenta aquí «B» y "
                        "después quita necesita-pedro."
                    ),
                    "consecuencia": "Con el PR de cierre, el repaso no relanza nada.",
                },
            ],
            "recomendacion": "A, si la rama está a medias.",
            "bloquea": [],
        }
    runs = ", ".join(launches.run_url(repo, f.run) for f in verdict.failures)
    return {
        "contexto": (
            f"El cierre del hito {verdict.milestone} falló {len(verdict.failures)} "
            f"veces sin abrir su PR. Ejecuciones: {runs or 'ninguna con datos'}."
        ),
        "pregunta": "¿Cómo sigue el cierre?",
        "opciones": [
            {
                "texto": (
                    "Mira las ejecuciones, comenta aquí «A» y después quita "
                    "necesita-pedro."
                ),
                "consecuencia": (
                    "El repaso lanza cerrar una vez más; si falla, vuelve a preguntar."
                ),
            },
            {
                "texto": (
                    "Cierra tú el hito con /cerrar-hito, comenta aquí «B» y quita "
                    "necesita-pedro cuando su PR esté abierto."
                ),
                "consecuencia": "Con el PR de cierre, el repaso no relanza nada.",
            },
        ],
        "recomendacion": "A, si el fallo parece pasajero; B, si se repite.",
        "bloquea": [],
    }


def escalation_mark(verdict: Verdict, run: int) -> ac.Mark:
    """The mark of §4.1 of the escalation of a failed closing (R-32)."""
    assert verdict.seed is not None
    return ac.Mark(
        "escalado",
        verdict.milestone,
        CLOSING_TASK,
        WRITER,
        max(verdict.attempt, 1),
        run,
        ac.output_digest(verdict.seed.encode()),
    )


def _labels(item: Mapping[str, Any]) -> set[str]:
    found = item.get("labels") or []
    return {
        str(label.get("name"))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
        for label in found  # pyright: ignore[reportUnknownVariableType]
        if isinstance(label, dict)
    }


def _when(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def _dig(value: Any, *keys: str) -> Any:
    for name in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(name)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return value  # pyright: ignore[reportUnknownVariableType]
