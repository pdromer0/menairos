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
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from menairos import app_comments as ac
from menairos import markdown
from menairos.github import GitHub, GitHubError
from menairos.task_context import is_app

ROUNDS = 2
"""Rounds of correction at most; the third escalates (hito-1.md 2.3)."""
ATTEMPTS = 2
"""Attempts of one round at most: one relaunch, and escalation at the second
failure, as the policy of T-16 that the repaso runs (§3.3)."""
ANSWERED, PENDING, FOREIGN, CUT = "respondido", "pendiente", "ajeno", "cortado"
"""How the escalation in force stands (:func:`escalation`)."""
NEEDS_PEDRO = "necesita-pedro"
CHANGES, CONFLICT = "cambios", "conflicto"
REASONS = (CHANGES, CONFLICT)
LAUNCH, WAIT, ESCALATE = "lanzar", "esperar", "escalar"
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

    It is the newest comment of the App with the mark ``escalado`` (0 if there
    is none: :data:`ANSWERED`). With ``necesita-pedro`` on the issue,
    :data:`PENDING`. Without it: :data:`ANSWERED` if, after the comment, the
    owner's account (login, ``User`` and id) took it off (P14);
    :data:`FOREIGN` if only another account did (not an answer); :data:`CUT`
    if nobody did: the escalation was cut between its comment and its label.
    """
    comments = [
        comment
        for comment in client.get_all(f"repos/{repo}/issues/{issue}/comments")
        if isinstance(comment, dict) and is_app(comment)
    ]
    newest: dict[str, Any] | None = None
    for comment in comments:  # pyright: ignore[reportUnknownVariableType]
        mark = ac.read_mark(_dig(comment, "body"))
        if mark is not None and mark.kind == "escalado":
            if newest is None or _int(comment.get("id")) > _int(newest.get("id")):  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
                newest = comment  # pyright: ignore[reportUnknownVariableType]
    if newest is None:
        return 0, ANSWERED
    ident = _int(newest.get("id"))
    labels = _dig(client.get(f"repos/{repo}/issues/{issue}"), "labels")
    if isinstance(labels, list) and any(
        _dig(label, "name") == NEEDS_PEDRO
        for label in labels  # pyright: ignore[reportUnknownVariableType]
    ):
        return ident, PENDING
    since = _when(newest.get("created_at"))
    if since is None:
        raise RoundsError("un escalado de la App no dice cuándo se escribió")
    state = CUT
    for event in client.get_all(f"repos/{repo}/issues/{issue}/events"):
        if (
            _dig(event, "event") == "unlabeled"
            and _dig(event, "label", "name") == NEEDS_PEDRO
            and (moment := _when(_dig(event, "created_at"))) is not None
            and moment >= since
        ):
            if _is_owner(_dig(event, "actor"), owner):
                return ident, ANSWERED
            state = FOREIGN
    return ident, state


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
) -> Plan:
    """What to do with a correction due at ``head``; see the module."""
    current = [r for r in found if r.escalation == escalation_id]
    mine = [r for r in current if r.head == head]
    if mine:
        last = max(mine, key=lambda r: r.attempt)
        if is_alive(last.run):
            return Plan(WAIT, "correccion-viva", last.round, last.attempt)
        if not relaunch:
            return Plan(WAIT, "correccion-muerta", last.round, last.attempt)
        if last.attempt >= ATTEMPTS:
            return Plan(ESCALATE, "intentos-agotados", last.round, last.attempt)
        return Plan(LAUNCH, "otro-intento", last.round, last.attempt + 1)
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
    number: int, head: str, reason: str, *, attempts: bool = False
) -> dict[str, Any]:
    """The escalation of the third round, or of a round whose correction died
    :data:`ATTEMPTS` times, with fixed text (T-14 widens it)."""
    why = (
        "la revisión sigue pidiendo cambios"
        if reason == CHANGES
        else "la rama tiene un conflicto con main"
    )
    context = (
        f"La corrección automática del PR #{number} murió {ATTEMPTS} veces sin "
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
                    "Responde con un matiz para la corrección y quita necesita-pedro."
                ),
                "consecuencia": (
                    "Se lanza corregir sobre la cabeza actual con tu respuesta, con "
                    f"{ROUNDS} rondas nuevas."
                ),
            },
            {
                "texto": "Arregla tú la rama del PR y quita necesita-pedro.",
                "consecuencia": "La cabeza nueva se revisa de nuevo.",
            },
        ],
        "recomendacion": "A, con lo que falta según la última revisión del PR.",
        "bloquea": [],
    }


# ── Small helpers ───────────────────────────────────────────────────────────


def _is_owner(actor: Any, owner: Mapping[str, Any]) -> bool:
    login, wanted = _dig(actor, "login"), owner.get("login")
    return (
        isinstance(login, str)
        and isinstance(wanted, str)
        and login.isascii()
        and login.lower() == wanted.lower()
        and _dig(actor, "type") == "User"
        and type(_dig(actor, "id")) is int
        and _dig(actor, "id") == owner.get("id")
    )


def _when(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def _int(value: Any) -> int:
    return value if type(value) is int else -1


def _dig(value: Any, *keys: str) -> Any:
    for name in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(name)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return value  # pyright: ignore[reportUnknownVariableType]
