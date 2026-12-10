"""The rounds of correction of a pull request and their reservation (T-10).

hito-1.md 2.3 (decision of Pedro, 2nd validation, R-03 and R-22).

With changes asked (``revision`` in ``failure``) or a conflict when updating the
branch, a ``corregir`` session works on the same branch: at most **two rounds**;
at the third, ``necesita-pedro``. The rounds count from the last escalation
Pedro answered (§4.1), so the key of a round is **head + round + escalation**.

**The reservation** is a comment of the App in the pull request, with the mark
``tipo=reserva`` and fixed lines (:func:`reservation_comment`): the head, the
round, the escalation, the reason and the attempt; the run is the mark's
``ejecucion``, the run that starts the session. Why it holds:

1. Only who holds the concurrency group of the pull request writes it (the
   merge job; later the orquestador and the repaso, with the same group): one
   run at a time in the whole repository.
2. It is read back before the group is let go: what comes next sees it.
3. Only a comment of the App (:func:`~menairos.task_context.is_app`) with the
   whole mark counts, and its digest has to be the one of its own fields; the
   model has no token, and the publisher writes its own marks.
4. Whether it is alive comes from the source: ``GET actions/runs/{run}`` not
   ``completed``. Published: the head of the pull request is no longer the
   reserved one. Dead: the run ended and the head is the same.

:func:`plan` decides: a reservation for the head that is alive, or dead without
``relaunch``, waits; dead with ``relaunch`` (the repaso, T-13) is another
attempt of the **same** round, which spends no round, once (:data:`ATTEMPTS`)
and then escalation; without one, a new round if fewer than two are spent, and
if not, escalation.
"""

import re
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from menairos import app_comments as ac
from menairos import attempts, inert_keys, markdown
from menairos import escalation as esc
from menairos.github import GitHub, GitHubError
from menairos.task_context import is_app

ROUNDS = inert_keys.ROUNDS
"""Rounds of correction at most; the third escalates (hito-1.md 2.3)."""
ATTEMPTS = attempts.ATTEMPTS
"""Attempts of one round at most: one relaunch, and escalation at the second
failure. The policy is the one of :mod:`menairos.attempts` (T-16, which took it
over from T-10-D27): the same number and the same step for every role."""
ANSWERED, PENDING, FOREIGN, CUT = "respondido", "pendiente", "ajeno", "cortado"
UNANSWERED, EDITED = esc.UNANSWERED, esc.EDITED
"""How the escalation in force stands (:func:`escalation`)."""
NEEDS_PEDRO = "necesita-pedro"
CHANGES, CONFLICT = "cambios", "conflicto"
REASONS = (CHANGES, CONFLICT)
LAUNCH, WAIT, ESCALATE = attempts.LAUNCH, attempts.WAIT, attempts.ESCALATE
SESSION_EVENTS = frozenset({"workflow_run", "workflow_dispatch", "schedule", "issues"})
"""The events that can start a ``corregir`` session.

claude-code-action (``d305b0f``) does not accept ``check_run`` (it stops with
«Unsupported event type»), and with an event of a pull request it copies the
pull request's files to ``.claude-pr/``: a correction never runs with one."""
_LINES = {
    "head": re.compile(r"- Cabeza: `([0-9a-f]{40})`"),
    "round": re.compile(r"- Ronda: ([1-9][0-9]*)"),
    "escalation": re.compile(r"- Escalado: (0|[1-9][0-9]*)"),
    "reason": re.compile(rf"- Motivo: ({'|'.join(REASONS)})"),
}


class RoundsError(Exception):
    """A reservation of the App that cannot be read (exit code 2): a round is
    never spent nor skipped in silence."""


@dataclass(frozen=True)
class Reservation:
    """A correction reserved for a head, a round and an escalation."""

    head: str
    round: int
    escalation: int
    reason: str
    attempt: int
    run: int


@dataclass(frozen=True)
class Plan:
    """What to do about a correction: launch, wait or escalate."""

    kind: str
    reason: str
    round: int = 0
    attempt: int = 0
    failures: int = 0
    """With ``relaunch``: the attempts of the round that died, without the ones
    the plan's quota cut. The step of model of the next one comes from it
    (:func:`menairos.attempts.retry_step`, T-13)."""


def key(head: str, round_: int, escalation: int, reason: str) -> str:
    """The key of a round, as its digest is made: one line, no line break."""
    return f"cabeza={head} ronda={round_} escalado={escalation} motivo={reason}"


def digest(head: str, round_: int, escalation: int, reason: str) -> str:
    return ac.output_digest(key(head, round_, escalation, reason).encode("utf-8"))


# ── Reading ─────────────────────────────────────────────────────────────────


def reservations(client: GitHub, repo: str, number: int) -> list[Reservation]:
    """The App's reservations in pull request ``number``, oldest first."""
    found: list[Reservation] = []
    for comment in client.get_all(f"repos/{repo}/issues/{number}/comments"):
        if not isinstance(comment, dict) or not is_app(comment):
            continue
        body = comment.get("body")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        mark = ac.read_mark(body if isinstance(body, str) else None)
        if mark is None or mark.kind != "reserva":
            continue
        found.append(_parse(mark, str(body)))  # pyright: ignore[reportUnknownArgumentType]
    return found


def _parse(mark: ac.Mark, body: str) -> Reservation:
    values: dict[str, str] = {}
    for line in markdown.parse(body).lines:
        if line.in_code:
            continue
        for name, pattern in _LINES.items():
            matched = pattern.fullmatch(line.text.rstrip())
            if matched:
                if name in values:
                    raise RoundsError("una reserva de la App repite una línea")
                values[name] = matched[1]
    if set(values) != set(_LINES):
        raise RoundsError("una reserva de la App no tiene todas sus líneas")
    reservation = Reservation(
        values["head"],
        int(values["round"]),
        int(values["escalation"]),
        values["reason"],
        mark.attempt,
        mark.run,
    )
    expected = digest(
        reservation.head, reservation.round, reservation.escalation, reservation.reason
    )
    if mark.digest != expected or mark.role != "corregir":
        raise RoundsError("una reserva de la App no casa con su marca")
    if reservation.round > ROUNDS:
        raise RoundsError(f"una reserva de la App tiene la ronda {reservation.round}")
    return reservation


def escalation(
    client: GitHub, repo: str, issue: int, owner: Mapping[str, Any]
) -> tuple[int, str]:
    """The escalation in force in the task's issue, and how it stands.

    It is :func:`menairos.escalation.read` (R-12, T-14), the same rule that
    ``menairos contexto`` gives the session: the newest comment of the App with
    the mark ``escalado`` (0 if there is none: :data:`ANSWERED`). With
    ``necesita-pedro`` on the issue, :data:`PENDING`. Without it:
    :data:`ANSWERED` only if the owner's account (login, ``User`` and id) took
    it off **and** his last comment before that is the answer (T-10-D22
    widened: an answer is a comment); :data:`UNANSWERED` if he took it off
    with no comment, :data:`EDITED` if his answer was edited after;
    :data:`FOREIGN` if only another account did; :data:`CUT` if nobody did:
    the escalation was cut between its comment and its label. What cannot be
    read is a :class:`RoundsError`: no round starts again without Pedro.
    """
    try:
        found = esc.current(esc.read(client, repo, issue, owner))
    except esc.EscalationError as error:
        raise RoundsError(str(error)) from None
    if found is None:
        return 0, ANSWERED
    state = {
        esc.PENDING: PENDING,
        esc.ANSWERED: ANSWERED,
        esc.UNANSWERED: UNANSWERED,
        esc.EDITED: EDITED,
        esc.FOREIGN: FOREIGN,
        esc.CUT: CUT,
    }.get(found.state)
    if state is None:
        raise RoundsError(f"un escalado en un estado que no se espera: {found.state}")
    return found.id, state


def alive(client: GitHub, repo: str, run: int) -> bool:
    """Whether the run of a reservation is still going (also a re-run)."""
    try:
        data = client.get(f"repos/{repo}/actions/runs/{run}")
    except GitHubError as error:
        if error.status == 404:
            return False  # gone from GitHub: it is not running
        raise
    return _dig(data, "status") != "completed"


# ── Deciding ────────────────────────────────────────────────────────────────


def plan(
    found: Iterable[Reservation],
    head: str,
    escalation_id: int,
    is_alive: Callable[[int], bool],
    *,
    relaunch: bool = False,
    quota_runs: Collection[int] = (),
) -> Plan:
    """What to do with a correction due at ``head``; see the module.

    ``quota_runs`` are the runs of the correction cut by the plan's quota
    (:func:`menairos.attempts.quota_runs`): an infrastructure failure, so it
    does not spend an attempt of the round (it still takes an attempt number).
    """
    current = [r for r in found if r.escalation == escalation_id]
    mine = [r for r in current if r.head == head]
    if mine:
        last = max(mine, key=lambda r: r.attempt)
        if is_alive(last.run):
            return Plan(WAIT, "correccion-viva", last.round, last.attempt)
        if not relaunch:
            return Plan(WAIT, "correccion-muerta", last.round, last.attempt)
        # Every earlier attempt of the round died; the quota's are not failures.
        failures = sum(r.run not in quota_runs for r in mine)
        if attempts.after_failure(failures) == ESCALATE:
            return Plan(
                ESCALATE, attempts.EXHAUSTED, last.round, last.attempt, failures
            )
        return Plan(LAUNCH, attempts.AGAIN, last.round, last.attempt + 1, failures)
    spent = max((r.round for r in current), default=0)
    if spent >= ROUNDS:
        return Plan(ESCALATE, "rondas-agotadas", spent)
    return Plan(LAUNCH, "ronda-nueva", spent + 1, 1)


# ── Writing ─────────────────────────────────────────────────────────────────


def reservation_comment(
    milestone: int,
    task: str,
    reservation: Reservation,
    run_url: str,
) -> str:
    """The comment that reserves a correction (no text of a model in it)."""
    r = reservation
    mark = ac.Mark(
        "reserva",
        milestone,
        task,
        "corregir",
        r.attempt,
        r.run,
        digest(r.head, r.round, r.escalation, r.reason),
    )
    return "\n".join(
        [
            mark.text,
            f"### Corrección reservada · ronda {r.round} de {ROUNDS} · intento "
            f"{r.attempt}",
            "",
            f"- Cabeza: `{r.head}`",
            f"- Ronda: {r.round}",
            f"- Escalado: {r.escalation}",
            f"- Motivo: {r.reason}",
            f"- Ejecución: {run_url}",
        ]
    )


def escalation_text(
    number: int,
    head: str,
    reason: str,
    *,
    attempts: bool = False,
    tries: int = ATTEMPTS,
    blocked: Sequence[str] = (),
) -> dict[str, Any]:
    """The escalation of the third round, or of a round whose correction died
    :data:`ATTEMPTS` times, with fixed text. Both options ask for a comment
    before the label is taken off: without one there is no answer (R-12, T-14).
    ``tries`` are the attempts of the round, the ones the quota cut included
    (T-13); ``blocked`` are the tasks that depend on this one."""
    why = (
        "la revisión sigue pidiendo cambios"
        if reason == CHANGES
        else "la rama tiene un conflicto con main"
    )
    context = (
        f"La corrección automática del PR #{number} murió {tries} veces sin "
        f"publicar en la cabeza {head}, y {why}."
        if attempts
        else f"El PR #{number} ya gastó sus {ROUNDS} rondas de corrección "
        f"automática y {why} en la cabeza {head}."
    )
    return {
        "contexto": context,
        "pregunta": "¿Cómo sigue la tarea?",
        "opciones": [
            {
                "texto": (
                    "Comenta aquí «A» con un matiz para la corrección y después "
                    "quita necesita-pedro."
                ),
                "consecuencia": (
                    "Se lanza corregir sobre la cabeza actual con tu respuesta, con "
                    f"{ROUNDS} rondas nuevas."
                ),
            },
            {
                "texto": (
                    "Arregla tú la rama del PR, comenta aquí «B» y después quita "
                    "necesita-pedro."
                ),
                "consecuencia": "La cabeza nueva se revisa de nuevo.",
            },
        ],
        "recomendacion": "A, con lo que falta según la última revisión del PR.",
        "bloquea": list(blocked),
    }


AGAIN = (
    "Quitaste `necesita-pedro` sin responder en este issue, o editaste tu "
    "respuesta después de quitarla: la pregunta sigue abierta. Responde con un "
    "comentario y después quita la etiqueta."
)
"""The context of an escalation asked again with no answer (T-14)."""


def again_text(
    previous: Mapping[str, str] | None,
    previous_url: str,
    *,
    blocked: Sequence[str] = (),
) -> dict[str, Any]:
    """The same question again, after a removal with no valid answer (T-14).

    ``previous`` are the texts of the escalation in force
    (:func:`menairos.app_comments.texts`); its question, options and
    recommendation are copied. A text left out because it did not fit
    (:data:`~menairos.app_comments.NOTICE`) counts as missing. Without them,
    no other question is made up: Pedro is sent to the previous one, by its
    link, with options that only say how to answer it.
    """
    context = f"{AGAIN}\n\nEl escalado anterior: {previous_url}"
    texts = {
        key: value for key, value in (previous or {}).items() if value != ac.NOTICE
    }
    options: list[dict[str, str]] = []
    for letter in ac.LETTERS:
        text = texts.get(f"opcion_{letter.lower()}")
        then = texts.get(f"consecuencia_{letter.lower()}")
        if text is None or then is None:
            break
        options.append({"texto": text, "consecuencia": then})
    question, advice = texts.get("pregunta"), texts.get("recomendacion")
    if len(options) < 2 or question is None or advice is None:
        return {
            "contexto": context,
            "pregunta": (
                "La del escalado anterior, en el enlace del contexto: no se ha "
                "podido copiar aquí."
            ),
            "opciones": [
                {
                    "texto": (
                        "Comenta aquí tu respuesta a esa pregunta y después quita "
                        "necesita-pedro."
                    ),
                    "consecuencia": (
                        "Se lanza corregir sobre la cabeza actual con tu respuesta, "
                        f"con {ROUNDS} rondas nuevas."
                    ),
                },
                {
                    "texto": (
                        "Arregla tú la rama del PR, comenta aquí «B» y después "
                        "quita necesita-pedro."
                    ),
                    "consecuencia": "La cabeza nueva se revisa de nuevo.",
                },
            ],
            "recomendacion": "A, con tu respuesta a la pregunta del escalado anterior.",
            "bloquea": list(blocked),
        }
    return {
        "contexto": context,
        "pregunta": question,
        "opciones": options,
        "recomendacion": advice,
        "bloquea": list(blocked),
    }


# ── Small helpers ───────────────────────────────────────────────────────────


def _dig(value: Any, *keys: str) -> Any:
    for name in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(name)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return value  # pyright: ignore[reportUnknownVariableType]
