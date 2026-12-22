"""``menairos fusion``: the merge job of a pull request of the App (T-10).

hito-1.md 2.3 and 2.4.

A job with no model, in the default branch (``main``, trusted), with the
commits of the pull request only as git objects: nothing of the branch is
checked out or run. It decides with a read-only token (:func:`decide`) and
writes with the App's (:func:`apply`), as ``politica`` does.

**What it does with the head of the pull request now:**

1. Nothing with a pull request that is not open, not the App's (login and bot
   id), from another repository, against another base, whose task cannot be
   told, or the **closing pull request** (R-36: ``--aprobar`` merges it; only
   its kept verdict of step 2 is written, T-19).
   Nothing either while the task's issue has ``necesita-pedro``.
2. **The kept verdict** (R-08): if the head has no ``revision`` of the App and
   the last review is an ancestor with the same own diff against this ``main``
   (:func:`menairos.pr_diff.same_own_diff`), the App creates ``revision`` at the
   head with that review's conclusion. ``revisar`` does the same comparison
   and starts no session, so it does not matter which comes first.
3. **A conflict with** ``main`` (#184): ``mergeable`` false in the pull
   request and ``main`` not an ancestor of the head. GitHub runs no
   ``pull_request`` workflow on a pull request in conflict, so ``ci`` and
   ``CodeQL`` never come: the correction is reserved at once, with the same
   rounds, escalation and events as a conflict when updating (step 6),
   whatever the checks say (only changes asked by ``revision`` go first).
   Unknown (``null``) is not a conflict.
4. **The required checks**, each one the newest at the head with its name and
   from its App (``ci`` from GitHub Actions, ``revision`` and ``politica`` from
   the App, ``CodeQL`` from GitHub Advanced Security): ``completed`` with
   ``success``. Anything else waits; a newer run of a check in progress is not
   green, and ``neutral`` is not either.
5. With the four green: a branch behind ``main`` is **updated** by REST
   (``update-branch`` with ``expected_head_sha``); one up to date is
   **merged** (``PUT pulls/N/merge``, ``squash``, ``sha`` = the head), right
   after computing ``politica`` again with :func:`menairos.pr_policy.decide`
   from the events (R-25): with no approval in force for the head, no merge,
   even if the check is still green. A 405 or a 409 is not an error: nothing
   is done, and the next event looks again. There is no bypass: the App is
   no exception of the ruleset, which GitHub applies to its ``PUT``.
6. An update that GitHub refuses because ``main`` changed a workflow (the App
   has no ``workflows`` permission, on purpose: a branch of the model cannot
   change ``ci.yml``) is not retried: the pull request is assigned to Pedro,
   with a fixed comment, and he updates the branch (decision of Pedro, T-10).
   A conflict is told by reading the pull request again (``mergeable``).
7. **A required check that never started** (#193): ``revision`` green, every
   other check green or with no run at all at the head, and more than
   :data:`ABSENT_MINUTES` since the head was pushed (the oldest ``started_at``
   of its required runs or, with none, the date of the head's commit). GitHub
   may not launch a check, and then no event
   ever comes: the App **relaunches** them once, with an empty commit on the
   branch (the head's tree, the head as its only parent: the own diff does
   not change, so ``revision`` and ``politica`` are kept). If the head is that
   empty commit and the check is still missing, or if GitHub does not let the
   App move the branch, it **escalates** instead.
   Closing and reopening the pull request does not relaunch ``CodeQL``.

The squash title comes from the tasks file of ``main`` (Pedro's text), never
from the model, and the message is empty: no closing keyword of a commit of
the model reaches ``main``.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from menairos import app_comments as ac
from menairos import (
    attempts,
    pr_diff,
    pr_policy,
    pr_rounds,
    session_review,
    task_files,
)
from menairos.closing_names import closing_branch
from menairos.environment.github_ruleset import AUTOMATIC_CHECKS, REVIEW_CHECK
from menairos.github import GitHub, GitHubError, reread
from menairos.schemas import apply_defaults
from menairos.session_output import CLOSING_TASK
from menairos.session_review import Refused
from menairos.spec_validation import CONFIG_FILE, UsageError, load_required
from menairos.task_context import is_app

NEEDS_PEDRO = "necesita-pedro"
ABSENT = "check-ausente"
"""A required check with no run at the head for too long (#193)."""
ABSENT_MINUTES = 20
"""Minutes since the push of the head before a missing check counts as absent."""
NOTHING, MERGE, UPDATE = "nada", "fusionar", "actualizar"
CORRECT, ESCALATE, NOTICE = "corregir", "escalar", "avisar"
RELAUNCH = "relanzar"
ACTIONS = (NOTHING, MERGE, UPDATE, CORRECT, ESCALATE, NOTICE, RELAUNCH)
GREEN, MISSING, RUNNING, RED = "verde", "falta", "en-marcha", "rojo"
CHANGES = "cambios"
"""``revision`` with ``failure``: the review asks for changes (a round, T-10)."""

REASONS = {
    "pr-cerrado": "el PR no está abierto",
    "pr-ajeno": (
        "el PR no es de la App, de este repositorio y contra la rama por defecto"
    ),
    "sin-identidad": "no se reconoce la tarea del PR",
    "pr-de-cierre": "es el PR de cierre: lo fusiona «menairos cierre --aprobar»",
    "cabeza-nueva": (
        "la cabeza del PR no está en el checkout: la ve el siguiente evento"
    ),
    NEEDS_PEDRO: f"el issue de la tarea lleva «{NEEDS_PEDRO}»",
    "esperando": "faltan checks obligatorios o siguen en marcha",
    "cambios-pedidos": "la revisión pide cambios",
    "en-conflicto": (
        "la rama tiene un conflicto con main: GitHub no lanza su CI, así que se "
        "corrige sin esperar a los checks"
    ),
    "revision-fallida": (
        "el check revision no acabó en success ni en failure (cancelado, agotado…)"
    ),
    "checks-en-rojo": "hay checks obligatorios en rojo",
    ABSENT: (
        "falta un check obligatorio en la cabeza, sin ninguna ejecución, desde hace "
        "más de 20 min: se relanza una vez con un commit vacío y, si sigue "
        "faltando, se escala"
    ),
    "desfasada": "los cuatro checks en verde y la rama va detrás de main",
    "lista": "los cuatro checks en verde y la rama al día",
    "escalado-sin-etiqueta": (
        f"hay un escalado sin responder y el issue no lleva «{NEEDS_PEDRO}»"
    ),
    "correccion-viva": "la corrección reservada para esta cabeza sigue en marcha",
    "correccion-muerta": (
        "la corrección reservada para esta cabeza acabó sin publicar: la relanza "
        "el repaso"
    ),
    "corregir-pendiente": (
        "toca corregir, pero este evento no admite una sesión (check_run): la "
        "lanza el evento de revisar que lo sigue"
    ),
    "rondas-agotadas": "se gastaron las dos rondas de corrección",
    "intentos-agotados": (
        "la corrección de esta ronda murió dos veces sin publicar: escala"
    ),
    "escalado-sin-respuesta": (
        f"otra cuenta quitó «{NEEDS_PEDRO}»: no es la respuesta de Pedro, y no "
        "se corrige hasta que él responda"
    ),
    "respuesta-ausente": (
        f"Pedro quitó «{NEEDS_PEDRO}» sin un comentario antes: se vuelve a "
        "preguntar, sin sesión y sin rondas nuevas"
    ),
    "respuesta-editada": (
        "la respuesta de Pedro se editó después de quitar la etiqueta: se vuelve "
        "a preguntar, sin sesión y sin rondas nuevas"
    ),
}
"""Why the job decides what it decides, in the order it looks."""
KEPT_PREFIX = "conservado-"
"""``external_id`` of a kept ``revision``: never the publisher's form
(``ejecucion.intento.huella``), so it neither hides nor follows a review."""
_SHA = re.compile(r"[0-9a-f]{40}")
WORKFLOW_REFUSAL = re.compile(r"workflow", re.IGNORECASE)
"""How GitHub's refusal of an update that changes a workflow is told (V4)."""
MANUAL_UPDATE = (
    "La rama de este PR va detrás de `main`, y `main` cambió un workflow: la App no "
    "puede traerlo, porque no tiene el permiso `workflows` (así una rama del modelo "
    "no puede cambiar `ci.yml`). **Actualiza la rama tú** con «Update branch»: "
    "`revision` y la aprobación se conservan, porque el diff propio no cambia."
)


@dataclass(frozen=True)
class Kept:
    """The verdict of an earlier head that holds for this one (R-08)."""

    reviewed: str
    conclusion: str


@dataclass(frozen=True)
class Decision:
    """What the merge job decided for the head of a pull request."""

    action: str
    reason: str
    pull: int
    sha: str | None
    main: str
    issue: int | None = None
    task: str | None = None
    milestone: int | None = None
    branch: str | None = None
    checks: tuple[tuple[str, str], ...] = ()
    kept: Kept | None = None
    round: pr_rounds.Plan | None = None
    """For a correction (or the one a conflict would need), its plan."""
    escalation: int = 0
    """The escalation in force that Pedro answered (0: none): part of the key."""
    session: bool = False
    """Whether the event of this run can start a ``corregir`` session."""
    conflict: bool = False
    """Whether the round is for a conflict with ``main`` seen in ``mergeable``
    (#184): it is reserved and escalated with that reason, not ``cambios``."""
    absent: tuple[str, ...] = ()
    """With :data:`ABSENT`: the required checks with no run at the head."""
    minutes: int = 0
    """With :data:`ABSENT`: whole minutes since the head was pushed."""

    def as_json(self) -> dict[str, Any]:
        """The keys ``menairos fusion`` prints, in Spanish, in this order."""
        return {
            "accion": self.action,
            "motivo": self.reason,
            "mensaje": REASONS[self.reason],
            "pr": self.pull,
            "sha": self.sha,
            "main": self.main,
            "issue": self.issue,
            "tarea": self.task,
            "hito": self.milestone,
            "rama": self.branch,
            "checks": dict(self.checks),
            "conservar": None
            if self.kept is None
            else {"desde": self.kept.reviewed, "conclusion": self.kept.conclusion},
            "ronda": None
            if self.round is None
            else {
                "plan": self.round.kind,
                "motivo": self.round.reason,
                "ronda": self.round.round,
                "intento": self.round.attempt,
                "fallos": self.round.failures,
            },
            "escalado": self.escalation,
            "sesion": self.session,
            "conflicto": self.conflict,
            "ausentes": list(self.absent),
            "minutos": self.minutes,
        }


class MergeError(Exception):
    """The job could not do what it decided (exit code 2)."""


# ── Deciding ────────────────────────────────────────────────────────────────


def decide(
    root: Path,
    repo: str,
    number: int,
    *,
    client: GitHub | None = None,
    head_of: Callable[[Path], str] | None = None,
    event: str | None = None,
    relaunch: bool = False,
    now: datetime | None = None,
) -> Decision:
    """What the merge job does with pull request ``number`` at its head now.

    ``root`` is the default branch checked out, with every branch as git
    objects. ``event`` is the event of the run: only one of
    :data:`~menairos.pr_rounds.SESSION_EVENTS` starts a correction. With
    ``relaunch`` (the repaso, T-13), a correction that died without publishing
    gets another attempt of the same round. ``now`` is the moment that
    measures an absent check (the clock, by default). Raises :class:`UsageError`,
    :class:`~menairos.github.GitHubError`, :class:`~menairos.pr_diff.DiffError`
    or :class:`~menairos.pr_rounds.RoundsError` if it cannot decide (exit 2).
    """
    if number < 1:
        raise UsageError("el PR tiene que ser 1 o más")
    config = apply_defaults("menairos", load_required(root, CONFIG_FILE, "menairos"))
    if config["proyecto"]["repo"].lower() != repo.lower():
        raise UsageError(
            f"--repo «{repo}» no es el proyecto de «{CONFIG_FILE}» "
            f"(«{config['proyecto']['repo']}»)"
        )
    main = (head_of or session_review.checked_out)(root)
    reader = client if client is not None else GitHub(read_only=True)
    pull = reader.get(f"repos/{repo}/pulls/{number}")
    if not isinstance(pull, dict):
        raise UsageError(f"#{number} no es un PR")

    def stop(reason: str, **extra: Any) -> Decision:
        return Decision(NOTHING, reason, number, extra.pop("sha", None), main, **extra)

    if pull.get("state") != "open":  # pyright: ignore[reportUnknownMemberType]
        return stop("pr-cerrado")
    sha = _dig(pull, "head", "sha")
    if not isinstance(sha, str) or not _SHA.fullmatch(sha):
        raise UsageError(f"la cabeza del PR #{number} no es un SHA")
    if not is_ours(pull, repo):  # pyright: ignore[reportUnknownArgumentType]
        return stop("pr-ajeno", sha=sha)
    branch = str(_dig(pull, "head", "ref"))
    try:
        issue, task, milestone = session_review.identity(
            reader,
            repo,
            root,
            pull,  # pyright: ignore[reportUnknownArgumentType]
            branch,
        )
    except Refused:
        return stop("sin-identidad", sha=sha, branch=branch)
    found: dict[str, Any] = {
        "sha": sha,
        "issue": issue,
        "task": task,
        "milestone": milestone,
        "branch": branch,
    }
    if task == CLOSING_TASK:
        # Never merged here (R-36), but its kept verdict is written as in any
        # pull request (T-19, P15): after an «Update branch» with no change of
        # its own, revisar opens no session, and without revision at the head
        # the ruleset holds it for ever.
        kept = None
        if pr_diff.has_commit(root, sha) and not pr_diff.app_review_checks(
            reader, repo, sha
        ):
            kept = kept_verdict(reader, repo, root, number, main, sha)
        return stop("pr-de-cierre", kept=kept, **found)
    if not pr_diff.has_commit(root, sha):
        return stop("cabeza-nueva", **found)
    owner = _dig(pull, "base", "repo", "owner")
    escalation, standing = pr_rounds.escalation(
        reader, repo, issue, owner if isinstance(owner, dict) else {}
    )
    if standing == pr_rounds.PENDING:
        return stop(NEEDS_PEDRO, **found)
    if NEEDS_PEDRO in _labels(reader.get(f"repos/{repo}/issues/{issue}")):
        return stop(NEEDS_PEDRO, **found)  # put by hand, with no escalation
    if standing == pr_rounds.FOREIGN:
        # Another account took the label off: no answer (P14). The label is not
        # put back against that account; Pedro gets a notice, once.
        return Decision(
            NOTICE,
            "escalado-sin-respuesta",
            number,
            sha,
            main,
            escalation=escalation,
            **_ids(found),
        )
    if standing == pr_rounds.CUT:
        # The comment is there and nobody ever took the label off: the
        # escalation was cut between its two writes; only the label is left.
        return Decision(
            ESCALATE, "escalado-sin-etiqueta", number, sha, main, **_ids(found)
        )
    if standing in (pr_rounds.UNANSWERED, pr_rounds.EDITED) and not any(
        r.escalation == escalation for r in pr_rounds.reservations(reader, repo, number)
    ):
        # Pedro took the label off with no answer (R-12, T-14): the same
        # question again, with no session and no new rounds. An answer that was
        # used already (a round reserved with it) is not taken back by a later
        # edit or deletion: the rounds go on as answered.
        why = (
            "respuesta-ausente"
            if standing == pr_rounds.UNANSWERED
            else "respuesta-editada"
        )
        return Decision(
            ESCALATE, why, number, sha, main, escalation=escalation, **_ids(found)
        )
    session = event in pr_rounds.SESSION_EVENTS
    more: dict[str, Any] = {"escalation": escalation, "session": session}

    states, pushed = read_checks_since(reader, repo, sha)
    if pushed is None:
        # No run at all (only a kept revision, written later): the date of the
        # head, whose commit GitHub or the App made when pushing it (#193).
        pushed = pr_diff.commit_time(root, sha)
    kept = None
    if states[REVIEW_CHECK] == MISSING:
        kept = kept_verdict(reader, repo, root, number, main, sha)
        if kept is not None:
            states[REVIEW_CHECK] = {"success": GREEN, "failure": CHANGES}.get(
                kept.conclusion, RED
            )
    checks = tuple(states.items())

    def correction() -> pr_rounds.Plan:
        # Only a relaunch counts the attempts of a round (the repaso, T-13); the
        # ones the plan's quota cut are not failures (T-16).
        cut: frozenset[int] = frozenset()
        if relaunch:
            cut = attempts.quota_runs(
                reader.get_all(f"repos/{repo}/issues/{found['issue']}/comments"),
                milestone=found["milestone"],
                task=found["task"],
                role="corregir",
            )
        return pr_rounds.plan(
            pr_rounds.reservations(reader, repo, number),
            sha,
            escalation,
            lambda run: pr_rounds.alive(reader, repo, run),
            relaunch=relaunch,
            quota_runs=cut,
        )

    def due_round(launch: str, conflict: bool) -> Decision:
        due = correction()  # an unreadable reservation fails closed here
        if due.kind == pr_rounds.ESCALATE:
            action, reason = ESCALATE, due.reason
        elif due.kind == pr_rounds.WAIT:
            action, reason = NOTHING, due.reason
        elif session:
            action, reason = CORRECT, launch
        else:
            action, reason = NOTHING, "corregir-pendiente"
        return Decision(
            action,
            reason,
            number,
            sha,
            main,
            checks=checks,
            kept=kept,
            round=due,
            conflict=conflict,
            **more,
            **_ids(found),
        )

    if states[REVIEW_CHECK] == CHANGES:
        return due_round("cambios-pedidos", conflict=False)
    if _dig(pull, "mergeable") is False and not pr_diff.is_ancestor(root, main, sha):
        # GitHub runs no pull_request workflow (ci, CodeQL) on a pull request in
        # conflict: waiting for the four checks would wait for ever (#184). The
        # round is the same one a conflict when updating gets; nothing here
        # merges or updates. Unknown (null) waits, as before.
        return due_round("en-conflicto", conflict=True)
    if states[REVIEW_CHECK] == RED:
        reason = "revision-fallida"
    elif any(state == RED for state in states.values()):
        reason = "checks-en-rojo"
    elif (
        absent := absent_checks(states, pushed, now or datetime.now(UTC))
    ) is not None:
        names, minutes = absent
        again = relaunched_head(reader, repo, root, number, sha, escalation)
        return Decision(
            ESCALATE if again else RELAUNCH,
            ABSENT,
            number,
            sha,
            main,
            checks=checks,
            kept=kept,
            absent=names,
            minutes=minutes,
            **more,
            **_ids(found),
        )
    elif any(state in (MISSING, RUNNING) for state in states.values()):
        reason = "esperando"
    elif (due := lenient(correction)) is not None and due.reason == "correccion-viva":
        # A correction of this head is still running: neither merge nor update
        # under it (its publisher needs the head as it reserved it).
        reason = "correccion-viva"
    elif not pr_diff.is_ancestor(root, main, sha):
        # The plan a conflict would need, read now (only this token sees runs).
        return Decision(
            UPDATE,
            "desfasada",
            number,
            sha,
            main,
            checks=checks,
            kept=kept,
            round=due,
            **more,
            **_ids(found),
        )
    else:
        return Decision(
            MERGE,
            "lista",
            number,
            sha,
            main,
            checks=checks,
            kept=kept,
            **more,
            **_ids(found),
        )
    return Decision(
        NOTHING,
        reason,
        number,
        sha,
        main,
        checks=checks,
        kept=kept,
        **more,
        **_ids(found),
    )


def lenient(
    correction: Callable[[], pr_rounds.Plan],
) -> pr_rounds.Plan | None:
    """The plan, or ``None`` if a reservation cannot be read (T-10-D29).

    Merging or updating does not stop for a broken reservation: only the App
    writes them, and one of another head has nothing to do with this one. With
    ``None``, a conflict only waits (the repaso).
    """
    try:
        return correction()
    except pr_rounds.RoundsError:
        return None


def _ids(found: Mapping[str, Any]) -> dict[str, Any]:
    return {key: found[key] for key in ("issue", "task", "milestone", "branch")}


def is_ours(pull: dict[str, Any], repo: str) -> bool:
    """The App's (login, type and bot id), from this repository, against main."""
    if not is_app(pull):
        return False
    if str(_dig(pull, "head", "repo", "full_name")).lower() != repo.lower():
        return False
    default = _dig(pull, "base", "repo", "default_branch")
    return isinstance(default, str) and _dig(pull, "base", "ref") == default


def read_checks(client: GitHub, repo: str, sha: str) -> dict[str, str]:
    """The state of each required check at ``sha``, from its App.

    Of the runs with that name and App, the newest one (highest id) counts,
    as on GitHub: a newer run still in progress is not green.
    """
    return read_checks_since(client, repo, sha)[0]


def read_checks_since(
    client: GitHub, repo: str, sha: str
) -> tuple[dict[str, str], datetime | None]:
    """:func:`read_checks`, and when the head was pushed, as far as they tell.

    That moment is the oldest ``started_at`` of the required runs at ``sha``
    (none can start before the push), or ``None`` with none to read.
    """
    states: dict[str, str] = {}
    starts: list[datetime] = []
    for required in AUTOMATIC_CHECKS:
        name: str = required["context"]
        runs = pr_diff.app_checks(client, repo, sha, name, required["integration_id"])
        starts.extend(
            moment
            for run in runs
            if (moment := _moment(run.get("started_at"))) is not None
        )
        newest = max(runs, key=lambda run: _int(run.get("id")), default=None)
        if newest is None:
            states[name] = MISSING
        elif newest.get("status") != "completed":
            states[name] = RUNNING
        elif newest.get("conclusion") == "success":
            states[name] = GREEN
        elif name == REVIEW_CHECK and newest.get("conclusion") == "failure":
            states[name] = CHANGES
        else:
            states[name] = RED
    return states, min(starts, default=None)


def absent_checks(
    states: Mapping[str, str], pushed: datetime | None, now: datetime
) -> tuple[tuple[str, ...], int] | None:
    """The absent checks and the minutes since the push, or ``None`` (#193).

    Absent: ``revision`` green, the others green or with no run at all, at
    least one with none, and more than :data:`ABSENT_MINUTES` since the push.
    ``revision`` missing has its own policy (the repaso relaunches ``revisar``,
    T-16), and a check in progress, red or ``neutral`` is not absent.
    """
    if states.get(REVIEW_CHECK) != GREEN or pushed is None:
        return None
    if any(state not in (GREEN, MISSING) for state in states.values()):
        return None
    names = tuple(name for name, state in states.items() if state == MISSING)
    elapsed = now - pushed
    if not names or elapsed <= timedelta(minutes=ABSENT_MINUTES):
        return None
    return names, int(elapsed / timedelta(minutes=1))


def relaunch_digest(sha: str, escalation: int) -> str:
    """The digest of the relaunch from ``sha`` with the escalation in force."""
    return ac.output_digest(f"relanzar-checks {sha} {escalation}".encode())


def relaunches(client: GitHub, repo: str, number: int) -> set[str]:
    """The digests of the relaunches the App recorded in pull request ``number``."""
    found: set[str] = set()
    for comment in client.get_all(f"repos/{repo}/issues/{number}/comments"):
        if not is_app(comment):
            continue
        mark = ac.read_mark(_dig(comment, "body"))
        if mark is not None and mark.kind == "fusion" and mark.role == "fusion":
            found.add(mark.digest)
    return found


def relaunched_head(
    client: GitHub, repo: str, root: Path, number: int, sha: str, escalation: int
) -> bool:
    """Whether ``sha`` is the empty commit of a relaunch with this escalation.

    It has one parent with its same tree, and the App recorded a relaunch from
    that parent with the escalation in force: once per head and answer.
    """
    above = pr_diff.parents(root, sha)
    if len(above) != 1 or pr_diff.tree(root, sha) != pr_diff.tree(root, above[0]):
        return False
    return relaunch_digest(above[0], escalation) in relaunches(client, repo, number)


def kept_verdict(
    client: GitHub, repo: str, root: Path, number: int, main: str, sha: str
) -> Kept | None:
    """The verdict of the last review, if ``sha`` only brought ``main`` onto it.

    The conclusion is the one of the check of that review (its run and
    attempt); if it has none of its own, the newest ``revision`` at its head.
    """
    last = pr_diff.last_review(client, repo, number)
    if (
        last is None
        or last.sha == sha
        or not pr_diff.has_commit(root, last.sha)
        or not pr_diff.same_own_diff(root, main, last.sha, sha)
    ):
        return None
    runs = pr_diff.app_review_checks(client, repo, last.sha)
    own = f"{last.run}.{last.attempt}."
    mine = [r for r in runs if str(r.get("external_id") or "").startswith(own)]
    pick = max(mine or runs, key=lambda run: _int(run.get("id")), default=None)
    if pick is None or pick.get("status") != "completed":
        return None
    conclusion = pick.get("conclusion")
    if conclusion not in ("success", "failure", "neutral"):
        return None
    return Kept(last.sha, str(conclusion))


# ── The decision, as a file between the two steps ───────────────────────────


def checked(data: Any) -> Decision:
    """The decision that ``menairos fusion`` printed, checked field by field."""

    def bad(why: str) -> MergeError:
        return MergeError(f"la decisión no es válida: {why}")

    if not isinstance(data, dict):
        raise bad("no es un objeto")
    get: Callable[[str], Any] = data.get  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    action, reason, pull = get("accion"), get("motivo"), get("pr")
    if action not in ACTIONS or reason not in REASONS:
        raise bad("accion o motivo")
    if not isinstance(pull, int) or isinstance(pull, bool) or pull < 1:
        raise bad("pr")
    sha, main = get("sha"), get("main")
    if not isinstance(main, str) or not _SHA.fullmatch(main):
        raise bad("main")
    if action == NOTHING and get("conservar") is None:
        return Decision(NOTHING, reason, pull, None, main)
    if not isinstance(sha, str) or not _SHA.fullmatch(sha):
        raise bad("sha")
    issue, task, milestone, branch = (
        get("issue"),
        get("tarea"),
        get("hito"),
        get("rama"),
    )
    if not isinstance(issue, int) or isinstance(issue, bool) or issue < 1:
        raise bad("issue")
    if not isinstance(milestone, int) or isinstance(milestone, bool) or milestone < 0:
        raise bad("hito")
    # The closing pull request is never merged here, but its kept verdict is
    # written (T-19, P15): «nothing» with the closing identity, and only that.
    closing = reason == "pr-de-cierre"
    if closing != (task == CLOSING_TASK):
        raise bad("tarea")
    if not isinstance(task, str) or (
        not closing and not re.fullmatch(ac.TASK_ID, task)
    ):
        raise bad("tarea")
    if closing and (action != NOTHING or branch != closing_branch(milestone)):
        raise bad("rama")
    if not isinstance(branch, str) or not re.fullmatch(
        r"[a-z]+/[A-Za-z0-9._/-]+", branch
    ):
        raise bad("rama")
    kept = None
    raw = get("conservar")
    if raw is not None:
        if not isinstance(raw, dict):
            raise bad("conservar")
        reviewed = raw.get("desde")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        conclusion = raw.get("conclusion")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if not isinstance(reviewed, str) or not _SHA.fullmatch(reviewed):
            raise bad("conservar.desde")
        if conclusion not in ("success", "failure", "neutral"):
            raise bad("conservar.conclusion")
        kept = Kept(reviewed, str(conclusion))  # pyright: ignore[reportUnknownArgumentType]
    if reason not in _EXPECTED[action]:
        raise bad("accion y motivo no casan")
    escalation, session = get("escalado"), get("sesion")
    if type(escalation) is not int or escalation < 0:
        raise bad("escalado")
    if type(session) is not bool:
        raise bad("sesion")
    conflict = get("conflicto")
    if type(conflict) is not bool:
        raise bad("conflicto")
    if conflict and reason not in _CONFLICT_REASONS:
        raise bad("conflicto con un motivo que no es de un conflicto")
    if action == CORRECT and conflict != (reason == "en-conflicto"):
        raise bad("conflicto y motivo no casan")
    absent, minutes = get("ausentes"), get("minutos")
    names = {str(required["context"]) for required in AUTOMATIC_CHECKS}
    if (
        not isinstance(absent, list)
        or any(name not in names - {REVIEW_CHECK} for name in absent)  # pyright: ignore[reportUnknownVariableType]
        or len(set(absent)) != len(absent)  # pyright: ignore[reportUnknownArgumentType]
    ):
        raise bad("ausentes")
    if type(minutes) is not int or minutes < 0:
        raise bad("minutos")
    if (reason == ABSENT) != bool(absent) or (
        reason == ABSENT and minutes < ABSENT_MINUTES
    ):
        raise bad("ausentes y motivo no casan")
    due = _round(get("ronda"), bad)
    needs_round = action == CORRECT or reason in (
        "rondas-agotadas",
        "intentos-agotados",
    )
    if needs_round and due is None:
        raise bad("falta la ronda")
    if action == CORRECT and (
        due is None or due.kind != pr_rounds.LAUNCH or not session
    ):
        raise bad("corregir sin una ronda que lanzar o sin sesión")
    if due is not None and reason in _ROUND_KINDS and due.reason != reason:
        raise bad("la ronda no casa con el motivo")
    return Decision(
        action,
        reason,
        pull,
        sha,
        main,
        issue,
        task,
        milestone,
        branch,
        kept=kept,
        round=due,
        escalation=escalation,
        session=session,
        conflict=conflict,
        absent=tuple(str(name) for name in absent),  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
        minutes=minutes if reason == ABSENT else 0,
    )


_EXPECTED: dict[str, tuple[str, ...]] = {
    MERGE: ("lista",),
    UPDATE: ("desfasada",),
    CORRECT: ("cambios-pedidos", "en-conflicto"),
    RELAUNCH: (ABSENT,),
    ESCALATE: (
        ABSENT,
        "rondas-agotadas",
        "intentos-agotados",
        "escalado-sin-etiqueta",
        "respuesta-ausente",
        "respuesta-editada",
    ),
    NOTICE: ("escalado-sin-respuesta",),
    NOTHING: (
        "esperando",
        "revision-fallida",
        "checks-en-rojo",
        "correccion-viva",
        "correccion-muerta",
        "corregir-pendiente",
        "pr-de-cierre",
    ),
}
"""The reasons each action can come with, besides a «nothing» without a head."""
_CONFLICT_REASONS = (
    "en-conflicto",
    "corregir-pendiente",
    "correccion-viva",
    "correccion-muerta",
    "rondas-agotadas",
    "intentos-agotados",
)
"""The reasons a decision of a conflict seen in ``mergeable`` can come with."""
_ROUND_KINDS = {
    "ronda-nueva": "lanzar",
    "otro-intento": "lanzar",
    "correccion-viva": "esperar",
    "correccion-muerta": "esperar",
    "rondas-agotadas": "escalar",
    "intentos-agotados": "escalar",
}
"""The plan each reason of a round comes with."""


def _round(raw: Any, bad: Callable[[str], MergeError]) -> pr_rounds.Plan | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise bad("ronda")
    kind = raw.get("plan")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    reason = raw.get("motivo")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    number = raw.get("ronda")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    attempt = raw.get("intento")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    failures = raw.get("fallos", 0)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if kind not in (pr_rounds.LAUNCH, pr_rounds.WAIT, pr_rounds.ESCALATE):
        raise bad("ronda.plan")
    if _ROUND_KINDS.get(str(reason)) != kind:  # pyright: ignore[reportUnknownArgumentType]
        raise bad("ronda.motivo")
    if type(number) is not int or not 0 <= number <= pr_rounds.ROUNDS:
        raise bad("ronda.ronda")
    # Any attempt from 1: the ones the plan's quota cut take a number and spend
    # none (T-16), so a round can reach the third or the fourth (T-13).
    if type(attempt) is not int or attempt < 0:
        raise bad("ronda.intento")
    if type(failures) is not int or not 0 <= failures <= pr_rounds.ATTEMPTS:
        raise bad("ronda.fallos")
    if kind == pr_rounds.LAUNCH and (number < 1 or attempt < 1):
        raise bad("ronda que lanzar sin ronda o sin intento")
    return pr_rounds.Plan(str(kind), str(reason), number, attempt, failures)  # pyright: ignore[reportUnknownArgumentType]


# ── Writing ─────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Outcome:
    """What :func:`apply` did; ``as_json`` gives it to the workflow."""

    result: str
    reason: str
    pull: int
    sha: str | None
    kept: bool = False
    correction: dict[str, Any] | None = None
    """With ``corregir``: what the session needs (the reservation it holds)."""

    def as_json(self) -> dict[str, Any]:
        return {
            "resultado": self.result,
            "motivo": self.reason,
            "pr": self.pull,
            "sha": self.sha,
            "conservado": self.kept,
            "correccion": self.correction,
        }


def writer() -> GitHub:
    """The App's client: it may merge and update a branch, with their guards."""
    return GitHub(allow_merge=True, allow_update_branch=True)


def apply(
    decision: Decision,
    root: Path,
    repo: str,
    *,
    client: GitHub,
    run: int,
    head_of: Callable[[Path], str] | None = None,
) -> Outcome:
    """Do what ``decision`` says, with the App's token, checking it again first.

    The head has to be the decided one. The kept ``revision`` is created only
    if the head still has none, whatever the action (also «nothing» while a
    check runs: ``revisar`` and the ruleset see it at once). The merge only
    goes after :func:`pr_policy.decide` passes for that head. Raises
    :class:`MergeError` or :class:`~menairos.github.GitHubError` (exit 2).
    """
    number, sha = decision.pull, decision.sha
    if sha is None or (decision.action == NOTHING and decision.kept is None):
        return Outcome(NOTHING, decision.reason, number, sha)
    pull = client.get(f"repos/{repo}/pulls/{number}")
    if _dig(pull, "state") != "open" or _dig(pull, "head", "sha") != sha:
        return Outcome(NOTHING, "cabeza-cambiada", number, sha)
    kept = False
    if decision.kept is not None:
        kept = keep_review(client, repo, sha, decision.kept, run)
    if decision.action == NOTHING:
        return Outcome(NOTHING, decision.reason, number, sha, kept)
    if decision.action == NOTICE:
        notify_foreign(client, repo, decision, run)
        return Outcome("avisado", decision.reason, number, sha, kept)
    cause = pr_rounds.CONFLICT if decision.conflict else pr_rounds.CHANGES
    if decision.action == ESCALATE:
        escalate(client, repo, decision, cause, run, decision.reason, root=root)
        return Outcome("escalado", decision.reason, number, sha, kept)
    # Escalated after deciding: no merge, update or correction (the publisher).
    if NEEDS_PEDRO in _labels(client.get(f"repos/{repo}/issues/{decision.issue}")):
        return Outcome(NOTHING, NEEDS_PEDRO, number, sha, kept)
    if decision.action == CORRECT:
        return reserve(client, repo, decision, cause, run, kept)
    if decision.action == RELAUNCH:
        return relaunch_checks(client, repo, root, decision, run, kept)
    if decision.action == UPDATE:
        done = update_branch(client, repo, decision, run, kept)
        if done.result != "conflicto":
            return done
        return conflict(client, repo, decision, run, kept, root=root)
    return merge(client, repo, root, decision, kept, head_of)


def conflict(
    client: GitHub,
    repo: str,
    decision: Decision,
    run: int,
    kept: bool,
    *,
    root: Path | None = None,
) -> Outcome:
    """A conflict when updating: a correction (a round), or escalation (R-04).

    With the rounds spent, escalation; with a correction alive or dead for this
    head, or an event that cannot start a session, nothing (the repaso).
    """
    number, sha = decision.pull, decision.sha
    due = decision.round
    if due is not None and due.kind == pr_rounds.ESCALATE:
        escalate(client, repo, decision, pr_rounds.CONFLICT, run, due.reason, root=root)
        return Outcome("escalado", due.reason, number, sha, kept)
    if due is None or due.kind != pr_rounds.LAUNCH:
        reason = due.reason if due is not None else "conflicto"
        return Outcome("conflicto", reason, number, sha, kept)
    if not decision.session:
        return Outcome("conflicto", "corregir-pendiente", number, sha, kept)
    return reserve(client, repo, decision, pr_rounds.CONFLICT, run, kept)


def reserve(
    client: GitHub,
    repo: str,
    decision: Decision,
    reason: str,
    run: int,
    kept: bool,
) -> Outcome:
    """The reservation of the correction, read back before going on (§2.3).

    Inside the concurrency group nobody else writes one; if one for this head
    and escalation with that attempt (or a later one) is there already, a
    repeated run of the job reserved it: nothing more.
    """
    number, sha = decision.pull, decision.sha or ""
    due = decision.round
    if due is None or due.kind != pr_rounds.LAUNCH:
        raise MergeError("una corrección sin una ronda que lanzar")
    wanted = pr_rounds.Reservation(
        sha, due.round, decision.escalation, reason, due.attempt, run
    )
    for found in pr_rounds.reservations(client, repo, number):
        if (
            found.head == sha
            and found.escalation == decision.escalation
            and found.attempt >= due.attempt
        ):
            return Outcome(NOTHING, "ya-reservada", number, sha, kept)
    body = pr_rounds.reservation_comment(
        decision.milestone or 0, decision.task or "", wanted, _run_url(repo, run)
    )
    client.post(f"repos/{repo}/issues/{number}/comments", {"body": body})
    seen = reread(
        client,
        lambda: pr_rounds.reservations(client, repo, number),
        lambda listed: wanted in listed,
    )
    if wanted not in seen:
        raise MergeError(
            f"la reserva de #{number} no se ve tras escribirla: no se lanza la "
            "corrección"
        )
    return Outcome(
        CORRECT,
        reason,
        number,
        sha,
        kept,
        correction={
            "issue": decision.issue,
            "tarea": decision.task,
            "hito": decision.milestone,
            "rama": decision.branch,
            "cabeza": sha,
            "main": decision.main,
            "ronda": due.round,
            "intento": due.attempt,
            "motivo": reason,
            "escalado": decision.escalation,
        },
    )


RELAUNCH_MESSAGE = "chore: relanza los checks de la cabeza {head}"
"""The message of the empty commit; no closing keyword can come into it."""


def relaunch_checks(
    client: GitHub, repo: str, root: Path, decision: Decision, run: int, kept: bool
) -> Outcome:
    """The empty commit that relaunches the checks of the head (#193).

    First the record of the relaunch in the pull request (once per head and
    escalation), then the commit (the head's tree, the head as its only
    parent) and the branch moved to it with no force: if the branch moved
    meanwhile, GitHub refuses it and nothing more is done; if it refuses it
    with the head as it was, the relaunch cannot work and it escalates. Cut
    between the record and the branch, the next look relaunches from the same
    head and does not write the record again.
    """
    number, sha = decision.pull, decision.sha or ""
    branch = decision.branch or ""
    digest = relaunch_digest(sha, decision.escalation)
    if digest not in relaunches(client, repo, number):
        mark = ac.Mark(
            "fusion",
            decision.milestone or 0,
            decision.task or "",
            "fusion",
            1,
            run,
            digest,
        )
        body = "\n".join(
            [
                mark.text,
                "### Fusión: se relanzan los checks",
                "",
                f"Falta {_listed(decision.absent)} en la cabeza `{sha}` desde hace "
                f"{decision.minutes} min, sin ninguna ejecución: GitHub no lo lanzó. "
                "La App sube un commit vacío a la rama para relanzar los checks; el "
                "diff propio no cambia, así que `revision` y `politica` se "
                "conservan. Si en la cabeza nueva sigue faltando, se escala.",
                "",
                f"Ejecución: {_run_url(repo, run)}",
            ]
        )
        client.post(f"repos/{repo}/issues/{number}/comments", {"body": body})
    created = client.post(
        f"repos/{repo}/git/commits",
        {
            "message": RELAUNCH_MESSAGE.format(head=sha[:12]),
            "tree": pr_diff.tree(root, sha),
            "parents": [sha],
        },
    )
    new = _dig(created, "sha")
    if not isinstance(new, str) or not _SHA.fullmatch(new):
        raise MergeError(f"GitHub no dio el SHA del commit vacío de #{number}")
    try:
        client.patch(
            f"repos/{repo}/git/refs/heads/{branch}", {"sha": new, "force": False}
        )
    except GitHubError as error:
        if error.status != 422:
            raise
        if _dig(client.get(f"repos/{repo}/pulls/{number}"), "head", "sha") != sha:
            return Outcome(NOTHING, "cabeza-cambiada", number, sha, kept)
        # GitHub refuses to move the branch with the head as it was (a rule of
        # the branch): relaunching again would fail the same way, for ever.
        escalate(
            client,
            repo,
            decision,
            pr_rounds.CHANGES,
            run,
            ABSENT,
            root=root,
            refused=True,
        )
        return Outcome("escalado", ABSENT, number, sha, kept)
    return Outcome("relanzado", ABSENT, number, sha, kept)


def absent_text(
    number: int,
    head: str,
    names: Sequence[str],
    minutes: int,
    *,
    relaunched: str | None = None,
    refused: bool = False,
    blocked: Sequence[str] = (),
) -> dict[str, Any]:
    """The escalation of a check still absent after its relaunch: fixed text.

    ``relaunched`` is the head the empty commit relaunched, if it is known;
    ``refused``, that GitHub did not let the App move the branch to it."""
    since = f" desde la cabeza {relaunched}" if relaunched else ""
    why = (
        "y GitHub no dejó a la App mover la rama al commit vacío que lo relanzaría"
        if refused
        else f"y esa cabeza ya es el commit vacío que lo relanzó{since}"
    )
    return {
        "contexto": (
            f"Falta {_listed(names)} en la cabeza {head} del PR #{number} desde "
            f"hace {minutes} min, sin ninguna ejecución, {why} (motivo "
            f"`{ABSENT}`: {REASONS[ABSENT]})."
        ),
        "pregunta": "¿Cómo sigue el PR?",
        "opciones": [
            {
                "texto": (
                    "Relanza tú el check en GitHub, comenta aquí «A» y después "
                    "quita necesita-pedro."
                ),
                "consecuencia": (
                    "La fusión sigue sola cuando llegue el check; si vuelve a "
                    "faltar, la App lo relanza una vez más y, si no, pregunta otra "
                    "vez."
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
        "recomendacion": "A, si GitHub no tiene una incidencia abierta.",
        "bloquea": list(blocked),
    }


def _listed(names: Sequence[str]) -> str:
    quoted = [f"`{name}`" for name in names]
    if len(quoted) < 2:
        return f"el check {''.join(quoted)}"
    return f"los checks {', '.join(quoted[:-1])} y {quoted[-1]}"


FOREIGN_NOTICE = (
    f"Otra cuenta quitó `{NEEDS_PEDRO}` después del escalado de esta tarea: no "
    "cuenta como la respuesta de Pedro, así que no se corrige ni se fusiona nada "
    "hasta que responda. Para responder, comenta con la cuenta del dueño del repo y "
    f"quita la etiqueta desde ella (como ya no está, ponla y quítala)."
)


def notify_foreign(client: GitHub, repo: str, decision: Decision, run: int) -> None:
    """:data:`FOREIGN_NOTICE` in the task's issue, once per escalation."""
    issue = decision.issue or 0
    mark = ac.Mark(
        "fusion",
        decision.milestone or 0,
        decision.task or "",
        "fusion",
        1,
        run,
        ac.output_digest(f"sin-respuesta {decision.escalation}".encode()),
    )
    for comment in client.get_all(f"repos/{repo}/issues/{issue}/comments"):
        found = ac.read_mark(_dig(comment, "body"))
        if is_app(comment) and found is not None and found.digest == mark.digest:
            return
    body = "\n".join(
        [mark.text, "### Fusión: el escalado sigue sin respuesta", "", FOREIGN_NOTICE]
    )
    client.post(f"repos/{repo}/issues/{issue}/comments", {"body": body})


AGAIN_REASONS = ("respuesta-ausente", "respuesta-editada")
"""The escalations asked again because Pedro's answer is missing (T-14)."""


def escalate(
    client: GitHub,
    repo: str,
    decision: Decision,
    reason: str,
    run: int,
    why: str,
    *,
    root: Path | None = None,
    refused: bool = False,
) -> None:
    """``necesita-pedro`` with an escalation of fixed text: first the comment.

    The comment first, once per head and escalation: if the job is cut before
    the label, the next look sees an escalation not answered without the label
    (``escalado-sin-etiqueta``) and only puts it. Rounds never start again
    without Pedro's answer, whatever the order (P14). ``why`` is the reason of
    the plan (``rondas-agotadas`` or ``intentos-agotados``), one of
    :data:`AGAIN_REASONS` (the same question again, once per escalation in
    force), :data:`ABSENT` (a check still absent after its relaunch, once per
    head and escalation, #193) or ``escalado-sin-etiqueta`` to put only the
    label. ``root`` is
    the checkout of ``main``: the tasks that depend on this one, for
    ``bloquea``. ``refused``: with :data:`ABSENT`, GitHub did not let the App
    move the branch to the empty commit.
    """
    issue = decision.issue or 0
    sha = decision.sha or ""
    if why != "escalado-sin-etiqueta":
        if why in AGAIN_REASONS:
            seed = f"{why} {decision.escalation}"
        elif why == ABSENT:
            seed = f"{why} {sha} {decision.escalation}"
        else:
            spent = pr_rounds.key(
                sha, pr_rounds.ROUNDS + 1, decision.escalation, reason
            )
            seed = f"{why} {spent}"
        mark = ac.Mark(
            "escalado",
            decision.milestone or 0,
            decision.task or "",
            "fusion",
            1,
            run,
            ac.output_digest(seed.encode()),
        )
        comments = [
            comment
            for comment in client.get_all(f"repos/{repo}/issues/{issue}/comments")
            if is_app(comment)
        ]
        posted = any(
            (found := ac.read_mark(_dig(comment, "body"))) is not None
            and found.kind == "escalado"
            and found.digest == mark.digest
            for comment in comments
        )
        if not posted:
            blocked = dependents(root, decision.milestone, decision.task)
            if why == ABSENT:
                above = pr_diff.parents(root, sha) if root is not None else []
                text = absent_text(
                    decision.pull,
                    sha,
                    decision.absent,
                    decision.minutes,
                    relaunched=above[0] if len(above) == 1 else None,
                    refused=refused,
                    blocked=blocked,
                )
            elif why in AGAIN_REASONS:
                previous = next(
                    (c for c in comments if _dig(c, "id") == decision.escalation),
                    None,
                )
                body = _dig(previous, "body")
                text = pr_rounds.again_text(
                    ac.texts(body) if isinstance(body, str) else None,
                    str(_dig(previous, "html_url") or ""),
                    blocked=blocked,
                )
            else:
                text = pr_rounds.escalation_text(
                    decision.pull,
                    sha,
                    reason,
                    attempts=why == "intentos-agotados",
                    tries=max(
                        decision.round.attempt if decision.round else 0,
                        pr_rounds.ATTEMPTS,
                    ),
                    blocked=blocked,
                )
            body = ac.escalation_comment(mark, text)
            client.post(f"repos/{repo}/issues/{issue}/comments", {"body": body})
    if NEEDS_PEDRO not in _labels(client.get(f"repos/{repo}/issues/{issue}")):
        client.post(f"repos/{repo}/issues/{issue}/labels", {"labels": [NEEDS_PEDRO]})


def dependents(root: Path | None, milestone: int | None, task: str | None) -> list[str]:
    """The tasks of the milestone's YAML in ``main`` that depend on ``task``.

    It only informs Pedro (``bloquea``): a file that cannot be read gives none,
    and the escalation still goes out.
    """
    if root is None or milestone is None or task is None:
        return []
    try:
        tasks = task_files.all_tasks(root, milestone)
    except UsageError:
        return []
    return [str(item["id"]) for item in tasks if task in item.get("depende_de", ())][
        :100
    ]


def keep_review(client: GitHub, repo: str, sha: str, kept: Kept, run: int) -> bool:
    """The App's ``revision`` at ``sha`` with the kept verdict, if it has none."""
    if pr_diff.app_review_checks(client, repo, sha):
        return False
    summary = (
        f"Veredicto conservado de la revisión de `{kept.reviewed}`: esta cabeza solo "
        f"trae `main`, sin cambios en el diff propio (hito-1.md 2.3, R-08). "
        f"Ejecución: {_run_url(repo, run)}"
    )
    client.post(
        f"repos/{repo}/check-runs",
        {
            "name": REVIEW_CHECK,
            "head_sha": sha,
            "conclusion": kept.conclusion,
            "external_id": f"{KEPT_PREFIX}{kept.reviewed}",
            "details_url": _run_url(repo, run),
            "output": {"title": "Revisión conservada", "summary": summary},
        },
    )
    return True


def merge(
    client: GitHub,
    repo: str,
    root: Path,
    decision: Decision,
    kept: bool,
    head_of: Callable[[Path], str] | None = None,
) -> Outcome:
    """``politica`` again from the events, and the ``PUT`` at that head (R-25)."""
    number, sha = decision.pull, decision.sha
    policy = pr_policy.decide(root, repo, number, client=client, head_of=head_of)
    if policy.sha != sha:
        return Outcome(NOTHING, "cabeza-cambiada", number, sha, kept)
    if policy.action != pr_policy.PASS:
        return Outcome(NOTHING, "sin-aprobacion", number, sha, kept)
    body = {
        "merge_method": "squash",
        "sha": sha,
        "commit_title": squash_title(root, decision),
        "commit_message": "",
    }
    try:
        client.put(f"repos/{repo}/pulls/{number}/merge", body)
    except GitHubError as error:
        if error.status in (405, 409):
            return Outcome(NOTHING, f"no-fusionable-{error.status}", number, sha, kept)
        raise
    return Outcome("fusionado", "lista", number, sha, kept)


def squash_title(root: Path, decision: Decision) -> str:
    """``<prefix>: <title of the task> (<T-xx>) (#N)``, from the tasks file of main.

    The task's title is Pedro's; with a closing keyword in it, only the task
    and the number are left.
    """
    task, number = decision.task, decision.pull
    tasks = task_files.all_tasks(root, decision.milestone or 0)
    titles = [str(t.get("titulo", "")) for t in tasks if t.get("id") == task]
    prefix = (decision.branch or "").split("/", 1)[0]
    if len(titles) != 1 or not titles[0].strip():
        return f"{task} (#{number})"
    title = f"{prefix}: {' '.join(titles[0].split())} ({task}) (#{number})"
    if ac.has_closing_keyword(title):
        return f"{task} (#{number})"
    return title


def update_branch(
    client: GitHub, repo: str, decision: Decision, run: int, kept: bool
) -> Outcome:
    """``update-branch`` with the head as ``expected_head_sha``.

    A refusal that names a workflow goes to Pedro (:data:`MANUAL_UPDATE`). Any
    other 422 is read again: a head that moved is nothing, ``mergeable: false``
    is a conflict, and one that stays unknown waits for the next look.
    """
    number, sha = decision.pull, decision.sha or ""
    path = f"repos/{repo}/pulls/{number}"
    try:
        client.put(f"{path}/update-branch", {"expected_head_sha": sha})
    except GitHubError as error:
        if error.status not in (403, 422):
            raise
        said = _said(error)
        if WORKFLOW_REFUSAL.search(said):
            hand_over(client, repo, decision, run)
            return Outcome("rama-a-mano", "workflow-en-main", number, sha, kept)
        if error.status == 403:
            raise
        pull = reread(
            client,
            lambda: client.get(path),
            lambda p: (
                _dig(p, "state") != "open"
                or _dig(p, "head", "sha") != sha
                or _dig(p, "mergeable") is not None
            ),
        )
        if _dig(pull, "state") != "open":
            return Outcome(NOTHING, "pr-cerrado", number, sha, kept)
        if _dig(pull, "head", "sha") != sha:
            return Outcome(NOTHING, "cabeza-cambiada", number, sha, kept)
        if _dig(pull, "mergeable") is False:
            return Outcome("conflicto", "conflicto", number, sha, kept)
        if _dig(pull, "mergeable") is None:
            return Outcome(NOTHING, "sin-saber-si-hay-conflicto", number, sha, kept)
        raise MergeError(
            f"GitHub rechazó actualizar la rama de #{number} ({error.status}) sin "
            f"conflicto ni cabeza nueva: «{said}»"
        ) from None
    return Outcome("actualizada", "desfasada", number, sha, kept)


def hand_over(client: GitHub, repo: str, decision: Decision, run: int) -> None:
    """The pull request to Pedro, with :data:`MANUAL_UPDATE`, once per head."""
    number, sha = decision.pull, decision.sha or ""
    mark = ac.Mark(
        "fusion",
        decision.milestone or 0,
        decision.task or "",
        "fusion",
        1,
        run,
        ac.output_digest(f"rama-a-mano {sha}".encode()),
    )
    posted = False
    for comment in client.get_all(f"repos/{repo}/issues/{number}/comments"):
        if not is_app(comment):
            continue
        found = ac.read_mark(_dig(comment, "body"))
        if found is not None and found.kind == "fusion" and found.digest == mark.digest:
            posted = True
    body = "\n".join(
        [
            mark.text,
            "### Fusión: actualiza la rama tú",
            "",
            MANUAL_UPDATE,
            "",
            f"Cabeza: `{sha}`. Ejecución: {_run_url(repo, run)}",
        ]
    )
    if not posted:
        client.post(f"repos/{repo}/issues/{number}/comments", {"body": body})
    # After the comment: if the assignment fails, the notice is already there.
    pr_policy.assign_owner(client, repo, number)


# ── Small helpers ───────────────────────────────────────────────────────────


def _labels(issue: Any) -> set[str]:
    found = _dig(issue, "labels")
    if not isinstance(found, list):
        return set()
    return {str(_dig(label, "name")) for label in found}  # pyright: ignore[reportUnknownVariableType]


def _said(error: GitHubError) -> str:
    detail = error.detail
    if isinstance(detail, dict):
        message = detail.get("message")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if isinstance(message, str):
            return message
    return error.message


def _run_url(repo: str, run: int) -> str:
    return f"https://github.com/{repo}/actions/runs/{run}"


def _int(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else -1


def _moment(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def _dig(value: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return value  # pyright: ignore[reportUnknownVariableType]
