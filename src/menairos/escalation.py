"""Which comment is Pedro's answer to an escalation (hito-1.md 4.1, R-12, T-14).

A session escalates with ``resultado: escalado``, or the merge job does with a
fixed text: the App writes a comment with the mark ``tipo=escalado`` in the
task's issue and puts ``necesita-pedro``. Pedro answers with an ordinary
comment and takes the label off. One definition for everyone who reads it
(``menairos contexto``, the merge job and the publisher):

- **The escalation in force** is the newest comment of the App
  (:func:`~menairos.task_context.is_app`) whose first line is a mark of kind
  ``escalado``, by ``created_at`` and then ``id``, whatever its role.
- **Pedro** is the owner's account, strictly (:func:`is_owner`): the login in
  ASCII whatever its case, type ``User`` and the owner's id. Not the App, not
  another account with the same login, not a collaborator. A repository of an
  organisation has no such owner: never an answer (it fails closed).
- **The removal** is the last ``unlabeled`` of ``necesita-pedro`` by Pedro at
  or after the escalation, by ``created_at`` and then ``id``; it counts only if
  the label is not on the issue now.
- **The answer** is the last comment of Pedro in the window: ``created_at``
  strictly after the escalation's (a tie in the same second does not count)
  and at most the removal's (GitHub gives seconds, and Pedro comments and then
  takes the label off). The window is measured with ``created_at``; an answer
  whose ``updated_at`` is after the removal is not taken (:data:`EDITED`), and
  no earlier comment is taken in its place: what was there at the removal is
  not known. Comments of Pedro in the pull request do not count.

Every escalation of the issue gets its own window, which ends at the next one:
the publisher accepts a decision of Pedro that cites the answer to any of them
(a task may escalate twice with different questions). Nothing is decided by
the passing of time.

**The saved branch** (#212, :func:`saved`) is not the escalation in force: it is
the newest escalation of the App written for ``implementar`` of the task whose
head says ``Rama guardada`` for its branch. One without that line (of v3.2.0,
the repaso's, the merge job's, or one whose branch did not go up) does not hide
an older one.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from menairos import app_comments as ac
from menairos.github import GitHub
from menairos.task_context import is_app

NEEDS_PEDRO = "necesita-pedro"
PENDING = "pendiente"
"""The label is on the issue: Pedro has not answered yet."""
ANSWERED = "respondido"
"""Pedro took the label off and his last comment in the window is the answer."""
UNANSWERED = "sin-respuesta"
"""Pedro took the label off with no comment of his in the window."""
EDITED = "editada"
"""The answer was edited after the removal: it is not taken."""
FOREIGN = "retirada-ajena"
"""Only another account took the label off: not an answer."""
CUT = "cortado"
"""Nobody took the label off and it is not on: the escalation was cut between
its comment and its label."""
UNREADABLE = "ilegible"
"""The events, the owner or a date could not be read: no decision is made."""
STATES = (PENDING, ANSWERED, UNANSWERED, EDITED, FOREIGN, CUT, UNREADABLE)


class EscalationError(Exception):
    """What is needed to tell the answer cannot be read (it fails closed)."""


@dataclass(frozen=True)
class Answer:
    """Pedro's comment that answers an escalation."""

    id: int
    url: str
    created_at: str
    updated_at: str
    body: str


@dataclass(frozen=True)
class Escalation:
    """An escalation of the App and how it stands."""

    id: int
    url: str
    created_at: str
    mark: ac.Mark
    body: str
    state: str
    removal: str | None = None
    """``created_at`` of the removal that closes the window, if there is one."""
    answer: Answer | None = None
    """The answer, with :data:`ANSWERED` and :data:`EDITED` (not to be used)."""


def is_owner(actor: Any, owner: Mapping[str, Any]) -> bool:
    """Whether ``actor`` (a user as GitHub gives it) is the owner's account.

    The login is compared whole, in ASCII and whatever its case, with type
    ``User`` and the owner's id as an integer. An owner that is not a ``User``
    (an organisation) is nobody's.
    """
    login, wanted = _dig(actor, "login"), owner.get("login")
    return (
        isinstance(login, str)
        and isinstance(wanted, str)
        and login.isascii()
        and login.lower() == wanted.lower()
        and _dig(actor, "type") == "User"
        and owner.get("type", "User") == "User"
        and type(_dig(actor, "id")) is int
        and _dig(actor, "id") == owner.get("id")
    )


def escalations(comments: Iterable[Any]) -> list[tuple[Mapping[str, Any], ac.Mark]]:
    """The App's escalation comments, oldest first, with their marks.

    Raises :class:`EscalationError` if one has no readable ``created_at``.
    """
    found: list[tuple[datetime, int, Mapping[str, Any], ac.Mark]] = []
    for comment in comments:
        if not isinstance(comment, dict) or not is_app(comment):
            continue
        mark = ac.read_mark(_text(comment, "body"))
        if mark is None or mark.kind != "escalado":
            continue
        when = _when(comment.get("created_at"))  # pyright: ignore[reportUnknownMemberType]
        if when is None:
            raise EscalationError("un escalado de la App no dice cuándo se escribió")
        found.append((when, _int(comment.get("id")), comment, mark))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    found.sort(key=lambda item: (item[0], item[1]))
    return [(comment, mark) for _, _, comment, mark in found]


def standing(
    comments: Sequence[Any],
    events: Sequence[Any],
    owner: Mapping[str, Any],
    labels: Iterable[str],
) -> list[Escalation]:
    """Every escalation of the issue, oldest first, with how it stands.

    ``comments`` and ``events`` are the issue's, as GitHub lists them;
    ``labels`` are the names on the issue now. The last one is the escalation
    in force; for the others, the window ends at the next escalation and the
    label is not looked at. Raises :class:`EscalationError` if a date that
    matters cannot be read.
    """
    found = escalations(comments)
    if not found:
        return []
    labelled = NEEDS_PEDRO in set(labels)
    removals = _removals(events)
    answers = _owner_comments(comments, owner)
    out: list[Escalation] = []
    for index, (comment, mark) in enumerate(found):
        start = _when(comment.get("created_at"))
        assert start is not None  # escalations() checked it
        end = (
            _when(found[index + 1][0].get("created_at"))
            if index + 1 < len(found)
            else None
        )
        last = index + 1 == len(found)
        out.append(
            _one(comment, mark, start, end, last and labelled, removals, answers, owner)
        )
    return out


def current(found: Sequence[Escalation]) -> Escalation | None:
    """The escalation in force: the newest one, or ``None``."""
    return found[-1] if found else None


def answer_urls(found: Iterable[Escalation]) -> set[str]:
    """The URLs of the answers of Pedro to the escalations of an issue."""
    return {e.answer.url for e in found if e.state == ANSWERED and e.answer is not None}


def read(
    client: GitHub,
    repo: str,
    issue: int,
    owner: Mapping[str, Any] | None = None,
    *,
    comments: Sequence[Any] | None = None,
) -> list[Escalation]:
    """:func:`standing` with what GitHub gives for ``issue`` of ``repo``.

    ``owner`` is the repository's owner as GitHub gives it (``login``, ``id``
    and ``type``); without it, ``GET repos/{repo}`` is read. ``comments``
    saves listing them again. With no escalation, nothing more is read.
    Raises :class:`EscalationError` or :class:`~menairos.github.GitHubError`.
    """
    listed = (
        list(comments)
        if comments is not None
        else list(client.get_all(f"repos/{repo}/issues/{issue}/comments"))
    )
    if not escalations(listed):
        return []
    if owner is None:
        owner = _dig(client.get(f"repos/{repo}"), "owner")
        if not isinstance(owner, dict):
            raise EscalationError(f"no se puede leer el dueño de {repo}")
    data = client.get(f"repos/{repo}/issues/{issue}")
    names = _dig(data, "labels")
    if not isinstance(names, list):
        raise EscalationError(f"no se pueden leer las etiquetas del #{issue}")
    labels = [str(_dig(label, "name")) for label in names]  # pyright: ignore[reportUnknownVariableType]
    events = list(client.get_all(f"repos/{repo}/issues/{issue}/events"))
    return standing(listed, events, owner, labels)  # pyright: ignore[reportUnknownArgumentType]


def saved(comments: Iterable[Any], task: str, branch: str) -> ac.Saved | None:
    """The branch an escalation of ``implementar`` of ``task`` left on GitHub.

    The newest comment of the App (by ``created_at``, then ``id``) with a mark
    of kind ``escalado``, role ``implementar`` and that task, whose head says
    ``Rama guardada`` for ``branch`` (:func:`menairos.app_comments.read_saved`).
    A comment whose date cannot be read is not taken. ``None`` with none.
    """
    found: list[tuple[datetime, int, ac.Saved]] = []
    for comment in comments:
        if not isinstance(comment, dict) or not is_app(comment):
            continue
        body = _text(comment, "body")  # pyright: ignore[reportUnknownArgumentType]
        mark = ac.read_mark(body)
        if mark is None or (mark.kind, mark.role, mark.task) != (
            "escalado",
            "implementar",
            task,
        ):
            continue
        line = ac.read_saved(body)
        when = _when(comment.get("created_at"))  # pyright: ignore[reportUnknownMemberType]
        if line is None or line.branch != branch or when is None:
            continue
        found.append((when, _int(comment.get("id")), line))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    if not found:
        return None
    return max(found, key=lambda item: (item[0], item[1]))[2]


# ── One escalation ──────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _Removal:
    when: datetime
    ident: int
    created_at: str
    by_owner: bool


def _one(
    comment: Mapping[str, Any],
    mark: ac.Mark,
    start: datetime,
    end: datetime | None,
    labelled: bool,
    removals: Sequence[tuple[datetime, int, str, Any]],
    answers: Sequence[tuple[datetime, int, Mapping[str, Any]]],
    owner: Mapping[str, Any],
) -> Escalation:
    base: dict[str, Any] = {
        "id": _int(comment.get("id")),
        "url": str(comment.get("html_url") or ""),
        "created_at": str(comment.get("created_at")),
        "mark": mark,
        "body": _text(comment, "body") or "",
    }
    if labelled:
        return Escalation(**base, state=PENDING)
    inside = [
        _Removal(when, ident, created, is_owner(actor, owner))
        for when, ident, created, actor in removals
        if when >= start and (end is None or when < end)
    ]
    mine = [r for r in inside if r.by_owner]
    if not mine:
        return Escalation(**base, state=FOREIGN if inside else CUT)
    removal = max(mine, key=lambda r: (r.when, r.ident))
    window = [
        (when, ident, item)
        for when, ident, item in answers
        if start < when <= removal.when
    ]
    if not window:
        return Escalation(**base, state=UNANSWERED, removal=removal.created_at)
    _, _, chosen = max(window, key=lambda found: (found[0], found[1]))
    edited = _when(chosen.get("updated_at"))
    if edited is None:
        raise EscalationError("la respuesta de Pedro no dice cuándo se editó")
    answer = Answer(
        _int(chosen.get("id")),
        str(chosen.get("html_url") or ""),
        str(chosen.get("created_at")),
        str(chosen.get("updated_at")),
        _text(chosen, "body") or "",
    )
    state = EDITED if edited > removal.when else ANSWERED
    return Escalation(**base, state=state, removal=removal.created_at, answer=answer)


def _removals(events: Iterable[Any]) -> list[tuple[datetime, int, str, Any]]:
    """The ``unlabeled`` of ``necesita-pedro``, with their date and actor."""
    out: list[tuple[datetime, int, str, Any]] = []
    for event in events:
        if _dig(event, "event") != "unlabeled":
            continue
        if _dig(event, "label", "name") != NEEDS_PEDRO:
            continue
        created = _dig(event, "created_at")
        when = _when(created)
        if when is None:
            raise EscalationError("una retirada de la etiqueta no dice cuándo fue")
        out.append((when, _int(_dig(event, "id")), str(created), _dig(event, "actor")))
    return out


def _owner_comments(
    comments: Iterable[Any], owner: Mapping[str, Any]
) -> list[tuple[datetime, int, Mapping[str, Any]]]:
    """Pedro's comments, with their date; never one of the App."""
    out: list[tuple[datetime, int, Mapping[str, Any]]] = []
    for comment in comments:
        if not isinstance(comment, dict) or not is_owner(comment.get("user"), owner):  # pyright: ignore[reportUnknownMemberType]
            continue
        when = _when(comment.get("created_at"))  # pyright: ignore[reportUnknownMemberType]
        if when is None:
            raise EscalationError("un comentario de Pedro no dice cuándo se escribió")
        out.append((when, _int(comment.get("id")), comment))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    return out


# ── Small helpers ───────────────────────────────────────────────────────────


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


def _text(item: Mapping[str, Any], key: str) -> str | None:
    value = item.get(key)
    return value if isinstance(value, str) else None


def _dig(value: Any, *keys: str) -> Any:
    for name in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(name)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return value  # pyright: ignore[reportUnknownVariableType]
