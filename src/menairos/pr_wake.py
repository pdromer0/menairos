"""``menairos despertar``: the open pull requests of the App after a merge (#193).

The merge job (:mod:`menairos.pr_merge`) only wakes with an event of a check of
its own pull request. A merge in ``main`` brings none to the other pull
requests: one left behind ``main`` is not updated, and one left in conflict is
not corrected, until the repaso. The thin workflow ``despertar`` runs after the
``seguimiento`` that a push to the default branch launched (``workflow_run``:
a correction can start from it), and this module tells it, read-only, which
merge jobs to launch:

1. Every open pull request of the App, from this repository and against the
   default branch, oldest first.
2. While GitHub does not know yet whether it is mergeable (``mergeable``
   ``null``: it computes it in the background after ``main`` moves), it is
   read again, after :data:`WAITS`; then it is decided anyway. An update that
   meets a conflict is a round too, so that update goes in ``correccion`` if
   it is free (the job that can start the session).
3. :func:`menairos.pr_merge.decide` with the ``workflow_run`` event, as the
   repaso does: anything to do (or a kept verdict) makes it a **candidate**.
4. The first candidate that corrects goes in ``correccion``, with the session
   (one per run: the outputs of a matrix cannot carry one per pull request),
   or, with none, the first update of point 2; the other corrections wait for
   the next merge or the repaso. The rest go in
   ``fusiones``, for merge jobs whose event cannot start a session
   (:data:`NO_SESSION`), so that none reserves a correction without one.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from menairos import attempts, pr_diff, pr_merge, pr_rounds
from menairos import escalation as esc
from menairos import milestone_status as status
from menairos.github import GitHub, GitHubError
from menairos.spec_validation import UsageError

EVENT = "workflow_run"
"""The event the thin workflow runs on: a correction can start from it."""
NO_SESSION = "despertar"
"""The event the merge jobs of the matrix get: not one of
:data:`menairos.pr_rounds.SESSION_EVENTS`."""
WAITS: tuple[float, ...] = (5.0, 10.0, 20.0, 30.0)
"""Seconds before each new read of a pull request whose ``mergeable`` is
``null``: 65 s at most, then it is decided anyway."""

PullDecider = Callable[..., pr_merge.Decision]


@dataclass(frozen=True)
class Candidate:
    """A pull request whose merge job is launched."""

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
class Wake:
    """What the thin workflow launches."""

    merges: tuple[Candidate, ...] = ()
    correction: Candidate | None = None
    waiting: tuple[str, ...] = field(default_factory=tuple[str, ...])
    """Fixed lines for the log: what waits, and why."""

    def as_json(self) -> dict[str, Any]:
        return {
            "fusiones": [c.as_json() for c in self.merges],
            "correccion": self.correction.as_json() if self.correction else None,
            "espera": list(self.waiting),
        }


def decide(
    root: Path,
    repo: str,
    *,
    client: GitHub | None = None,
    pull_decider: PullDecider | None = None,
    waits: Sequence[float] = WAITS,
) -> Wake:
    """The merge jobs to launch now, read-only; see the module.

    ``pull_decider`` is :func:`menairos.pr_merge.decide` (a double in tests).
    A pull request that cannot be decided waits (the repaso sees it). Raises
    :class:`~menairos.spec_validation.UsageError` if ``repo`` is not the
    project's, or :class:`~menairos.github.GitHubError` if the pull requests
    cannot be listed.
    """
    expected = status.project_repo(root)
    if expected.lower() != repo.lower():
        raise UsageError(
            f"--repo «{repo}» no es el proyecto de menairos.toml («{expected}»)"
        )
    reader = client if client is not None else GitHub(read_only=True)
    decider = pull_decider if pull_decider is not None else pr_merge.decide
    found: list[tuple[Candidate, bool]] = []
    waiting: list[str] = []
    for number in open_pulls(reader, repo):
        try:
            known = settled(reader, repo, number, waits)
            if not known:
                waiting.append(f"#{number}: GitHub aún no sabe si se puede fusionar")
            decision = decider(root, repo, number, client=reader, event=EVENT)
        except (
            UsageError,
            GitHubError,
            pr_diff.DiffError,
            pr_rounds.RoundsError,
            esc.EscalationError,
            attempts.AttemptsError,
        ):
            waiting.append(f"#{number}: no se pudo decidir su fusión")
            continue
        if decision.sha is None or (
            decision.action == pr_merge.NOTHING and decision.kept is None
        ):
            continue
        candidate = Candidate(number, decision.sha, decision.action, decision.reason)
        found.append((candidate, known))
    corrections = [c for c, _ in found if c.action == pr_merge.CORRECT]
    # With no correction, an update while GitHub still does not know may meet a
    # conflict: in the session's job, its round starts at once.
    blind = [c for c, known in found if c.action == pr_merge.UPDATE and not known]
    correction = (corrections or blind or [None])[0]
    merges: list[Candidate] = []
    for candidate, _ in found:
        if candidate is correction:
            continue
        if candidate.action == pr_merge.CORRECT:
            waiting.append(
                f"#{candidate.pr}: su corrección espera a la siguiente fusión o al "
                "repaso (una sesión por despertar)"
            )
        else:
            merges.append(candidate)
    return Wake(tuple(merges), correction, tuple(waiting))


def open_pulls(client: GitHub, repo: str) -> list[int]:
    """The open pull requests of the App, of this repository and against the
    default branch (the rule of the merge job), oldest first."""
    found: list[int] = []
    for pull in client.get_all(f"repos/{repo}/pulls", {"state": "open"}):
        number = _dig(pull, "number")
        if type(number) is int and pr_merge.is_ours(pull, repo):
            found.append(number)
    return sorted(found)


def settled(client: GitHub, repo: str, number: int, waits: Sequence[float]) -> bool:
    """Whether GitHub knows if pull request ``number`` is mergeable, reading it
    again after each of ``waits`` while it does not (a read starts the work)."""
    for seconds in (*waits, None):
        if _dig(client.get(f"repos/{repo}/pulls/{number}"), "mergeable") is not None:
            return True
        if seconds is not None:
            client.wait(seconds)
    return False


def _dig(value: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return value  # pyright: ignore[reportUnknownVariableType]
