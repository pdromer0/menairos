"""Whether to launch ``cerrar``, and its launch mark (hito-1.md 5.1, T-18).

``menairos sesion cerrar`` is the first job of the reusable workflow
``preparar-cierre``, in a concurrency group per milestone
(``menairos-cierre-h<N>``), from both callers:

* **its event**, the closing of an issue (``--issue``): the milestone is the
  one of the task the issue is; an issue that is not a published task (the
  tracking issue among them, closed by the merge of the closing pull request)
  launches nothing;
* **the repaso** (``--hito``), when :func:`menairos.sweep_closing.decide` said
  ``relanzar``.

Both decide again with that same function, inside the group: so two closings at
once give one session (the second sees the live launch mark of the first, R-02),
and a branch or a closing pull request that exists stops it. Only ``relanzar``
launches; an ``escalar`` is the repaso's to write (R-30). With ``--aplicar`` the
job writes the launch mark (:func:`menairos.launches.write`, read back before
the group is let go), with the App's token and ``issues`` only.

``MENAIROS_PAUSA`` does not stop the event (3rd validation, R-17 and R-18): the
repaso, which does stop with it, is the one that waits.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from menairos import launches
from menairos import milestone_status as status
from menairos import sweep_closing as sc
from menairos.github import GitHub, GitHubError
from menairos.session_output import CLOSING_TASK
from menairos.spec_validation import UsageError

NOT_A_TASK = "no-es-tarea"
NOT_A_TASK_TEXT = "el issue cerrado no es una tarea publicada de un hito"


def decide(
    client: GitHub,
    root: Path,
    repo: str,
    *,
    issue: int | None = None,
    milestone: int | None = None,
) -> dict[str, Any]:
    """The decision as JSON: the verdict of the repaso and ``lanzar``.

    Exactly one of ``issue`` (the event) and ``milestone`` (the repaso).
    """
    if (issue is None) == (milestone is None):
        raise UsageError("hace falta --issue o --hito, y solo uno de los dos")
    seen = status.snapshot(client, repo)
    if issue is not None:
        found = [
            number
            for (_, number), item in status.task_issues(seen).items()
            if item.get("number") == issue
        ]
        if len(found) != 1:
            return {
                "lanzar": False,
                "hito": None,
                "accion": sc.NOTHING,
                "motivo": NOT_A_TASK,
                "mensaje": NOT_A_TASK_TEXT,
            }
        milestone = found[0]
    assert milestone is not None
    owner = _owner(client, repo)
    config = status.config_of(root)
    verdict = sc.decide(client, root, seen, milestone, owner=owner, config=config)
    return {"lanzar": verdict.action == sc.RELAUNCH, **verdict.as_json()}


def apply(
    client: GitHub, repo: str, decision: Mapping[str, Any], run: int
) -> dict[str, Any]:
    """Write the launch mark of a decision with ``lanzar``; the rest, nothing."""
    if decision.get("lanzar") is not True:
        return {"lanzado": False}
    milestone, tracking, attempt = (
        decision.get("hito"),
        decision.get("seguimiento"),
        decision.get("intento"),
    )
    valid = type(milestone) is int and milestone >= 0
    if not (valid and all(type(v) is int and v > 0 for v in (tracking, attempt))):
        raise UsageError("la decisión no tiene hito, seguimiento e intento válidos")
    assert isinstance(milestone, int) and isinstance(tracking, int)
    assert isinstance(attempt, int)
    write(client, repo, tracking, milestone=milestone, attempt=attempt, run=run)
    return {"lanzado": True, "seguimiento": tracking, "intento": attempt}


def write(
    client: GitHub, repo: str, tracking: int, *, milestone: int, attempt: int, run: int
) -> launches.Launch:
    """The launch mark of ``cerrar`` in the tracking issue, read back."""
    return launches.write(
        client,
        repo,
        tracking,
        milestone=milestone,
        task=CLOSING_TASK,
        role=sc.ROLE,
        attempt=attempt,
        run=run,
    )


def _owner(client: GitHub, repo: str) -> Mapping[str, Any]:
    data = client.get(f"repos/{repo}")
    owner = data.get("owner") if isinstance(data, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if not isinstance(owner, dict):
        raise GitHubError(
            f"no se puede leer el dueño de {repo}",
            status=None,
            method="GET",
            path=f"repos/{repo}",
        )
    return owner  # pyright: ignore[reportUnknownVariableType]
