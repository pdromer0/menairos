"""``menairos seguimiento``: create or locate the tracking issue and keep its
table (hito-1.md 3.2, T-12). No model, and it writes only that issue.

Two steps, as the workflow runs them: :func:`decide` with a read token says what
each milestone needs, and :func:`apply` writes it with the App's token (only
``issues``).

**Idempotent.** The issue is found by its mark (:mod:`menairos.tracking`), never
by its title, open or closed. GitHub has no «create if missing», so two things
hold it: one run at a time (the ``menairos-seguimiento`` concurrency group of the
workflow) and listing again right before the ``POST``. A ``POST`` with a doubtful
answer is looked up, never repeated. With two tracking issues of a milestone the
lowest number counts and the others are named; nothing is closed or deleted.

The whole body is the script's, with no date: without changes nothing is written.
It is assigned to the owner when it is created, and not again.

**The orchestrator's notices** (T-11, :mod:`menairos.notices`) go through here,
so the issue exists before the first one: with ``--avisos`` the decision says
which ones the issue still lacks (once per key), and :func:`apply` writes them
after creating or updating the issue, looking again first. A notice without a
milestone goes to every milestone the decision covers.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from menairos import milestone_status as status
from menairos import notices as nt
from menairos.github import GitHub, GitHubError, reread
from menairos.spec_validation import UsageError
from menairos.task_issues import normalize_body
from menairos.tracking import is_tracking, tracking_mark

CREATE, UPDATE, NOTHING = "crear", "actualizar", "nada"
ACTIONS = (CREATE, UPDATE, NOTHING)
CREATED, UPDATED, UNCHANGED = "creado", "actualizado", "sin-cambios"


@dataclass(frozen=True)
class Plan:
    """What the tracking issue of one milestone needs."""

    milestone: int
    action: str
    issue: int | None
    table: str
    warnings: tuple[str, ...] = ()
    repeated: tuple[int, ...] = ()
    notices: tuple[nt.Notice, ...] = ()
    """The orchestrator's notices the issue still lacks."""

    @property
    def writes(self) -> bool:
        return self.action != NOTHING or bool(self.notices)

    def as_json(self) -> dict[str, Any]:
        return {
            "hito": self.milestone,
            "accion": self.action,
            "issue": self.issue,
            "repetidos": list(self.repeated),
            "avisos": list(self.warnings),
            "avisos_orquestador": [n.as_json() for n in self.notices],
            "tabla": self.table,
        }


def decide(
    root: Path,
    repo: str,
    milestone: int | None = None,
    *,
    client: GitHub | None = None,
    notices: Iterable[nt.Notice] = (),
    today: date | None = None,
) -> list[Plan]:
    """One plan per milestone: ``milestone``, or the active ones and those of
    ``notices``."""
    expected = status.project_repo(root)
    if expected.lower() != repo.lower():
        raise UsageError(
            f"--repo «{repo}» no es el proyecto de menairos.toml («{expected}»)"
        )
    reader = client if client is not None else GitHub(read_only=True)
    seen = status.snapshot(reader, repo)
    wanted = list(notices)
    day = today if today is not None else status.utc_today()
    if milestone is not None:
        chosen = [milestone]
    else:
        chosen = sorted(
            set(status.active(root, seen))
            | {n.milestone for n in wanted if n.milestone is not None}
        )
    plans: list[Plan] = []
    for number in chosen:
        found = _found(seen.issues, seen.owner, number)
        pending = [n for n in wanted if n.milestone in (None, number)]
        if found and pending:
            done = nt.posted(_comments(reader, repo, found[0]), number)
            pending = [n for n in pending if n.digest(number) not in done]
        read = status.read_status(
            reader,
            root,
            seen,
            number,
            today=day,
            budget_pending=any(
                n.code == nt.BUDGET and n.day == day.isoformat() for n in pending
            ),
        )
        table = status.render(read)
        if not found:
            plans.append(Plan(number, CREATE, None, table, notices=tuple(pending)))
            continue
        issue, others = found[0], tuple(i["number"] for i in found[1:])
        warnings = _repeated(number, found)
        if issue.get("state") != "open" and any(
            row.state != status.DONE for row in read.rows
        ):
            warnings.append(
                f"#{issue['number']} está cerrado y quedan tareas: se actualiza "
                "sin reabrirlo"
            )
        action = NOTHING if _content(issue) == table.rstrip("\n") else UPDATE
        plans.append(
            Plan(
                number,
                action,
                issue["number"],
                table,
                tuple(warnings),
                others,
                tuple(pending),
            )
        )
    return plans


def apply(
    plans: list[Plan], repo: str, run: int, *, client: GitHub | None = None
) -> list[dict[str, Any]]:
    """Write what ``plans`` say, with the App's token; what was done."""
    writer = client if client is not None else GitHub()
    owner = repo.split("/")[0]
    done: list[dict[str, Any]] = []
    for plan in plans:
        if not plan.writes:
            done.append(_done(plan, UNCHANGED, plan.issue))
            continue
        found = _listed(writer, repo, plan.milestone)
        if found:
            result = _update(writer, repo, plan, found[0])
        else:
            result = _create(writer, repo, owner, plan, run)
        result["avisos"] += [
            w for w in _repeated(plan.milestone, found) if w not in result["avisos"]
        ]
        result["avisos_escritos"] = _post_notices(
            writer, repo, plan, result["issue"], run
        )
        done.append(result)
    return done


def checked(data: Any) -> list[Plan]:
    """The plans of a decision file; anything else is a :class:`UsageError`."""
    bad = UsageError("la decisión no tiene la forma de «menairos seguimiento»")
    entries = data.get("hitos") if isinstance(data, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if not isinstance(entries, list):
        raise bad
    plans: list[Plan] = []
    for entry in entries:  # pyright: ignore[reportUnknownVariableType]
        if not isinstance(entry, dict):
            raise bad
        milestone = entry.get("hito")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        action = entry.get("accion")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        issue = entry.get("issue")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        table = entry.get("tabla")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        found = entry.get("avisos_orquestador", [])  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if (
            type(milestone) is not int
            or milestone < 0
            or action not in ACTIONS
            or (issue is not None and type(issue) is not int)
            or not isinstance(table, str)
            or not table.startswith(f"### Seguimiento del hito {milestone}\n")
            or not isinstance(found, list)
        ):
            raise bad
        try:
            pending = tuple(nt.checked(n) for n in found)  # pyright: ignore[reportUnknownVariableType]
        except nt.BadNotice as error:
            raise bad from error
        if any(n.milestone not in (None, milestone) for n in pending):
            raise bad
        plans.append(Plan(milestone, str(action), issue, table, notices=pending))  # pyright: ignore[reportUnknownArgumentType]
    return plans


def notices_of(data: Any) -> list[nt.Notice]:
    """The notices of a file with ``avisos`` (the decision of ``siguiente`` or
    the workflow's); anything else is a :class:`UsageError`."""
    found = data.get("avisos") if isinstance(data, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if not isinstance(found, list):
        raise UsageError("el fichero de avisos no tiene una lista «avisos»")
    try:
        return [nt.checked(n) for n in found]  # pyright: ignore[reportUnknownVariableType]
    except nt.BadNotice as error:
        raise UsageError(f"un aviso sin su forma: {error}") from error


def title(milestone: int) -> str:
    """The title of the tracking issue; nothing is ever found by it."""
    return f"Seguimiento del hito {milestone}"


def _found(
    issues: tuple[dict[str, Any], ...] | list[Any], owner: str, milestone: int
) -> list[dict[str, Any]]:
    """The tracking issues of ``milestone``, the one that counts first."""
    return sorted(
        (i for i in issues if is_tracking(i, owner, milestone)),
        key=lambda i: i["number"],
    )


def _repeated(milestone: int, found: list[dict[str, Any]]) -> list[str]:
    """The warning that names the tracking issues that do not count, if any."""
    if len(found) < 2:
        return []
    others = ", ".join(f"#{issue['number']}" for issue in found[1:])
    return [
        f"hay más de un seguimiento del hito {milestone}: vale "
        f"#{found[0]['number']} y sobran {others}"
    ]


def _awaited(client: GitHub, repo: str, milestone: int) -> list[dict[str, Any]]:
    """:func:`_listed` after a ``POST``, listing again while it is not there: the
    list may lag behind the write."""
    return reread(client, lambda: _listed(client, repo, milestone), bool)


def _listed(client: GitHub, repo: str, milestone: int) -> list[dict[str, Any]]:
    """:func:`_found` of what GitHub lists now."""
    issues = client.get_all(f"repos/{repo}/issues", {"state": "all"})
    return _found(issues, repo.split("/")[0], milestone)


def _comments(client: GitHub, repo: str, issue: Mapping[str, Any]) -> list[Any]:
    if issue.get("comments") == 0:
        return []
    return client.get_all(f"repos/{repo}/issues/{issue['number']}/comments")


def _post_notices(
    client: GitHub, repo: str, plan: Plan, number: int, run: int
) -> list[str]:
    """Write the notices the issue still lacks, looking first; their codes.

    A ``POST`` with a doubtful answer is looked up, never repeated.
    """
    if not plan.notices:
        return []
    path = f"repos/{repo}/issues/{number}/comments"
    done = nt.posted(client.get_all(path), plan.milestone)
    written: list[str] = []
    for notice in plan.notices:
        digest = notice.digest(plan.milestone)
        if digest in done:
            continue
        try:
            client.post(path, {"body": notice.body(plan.milestone, run)})
        except GitHubError:
            found = reread(
                client,
                lambda: nt.posted(client.get_all(path), plan.milestone),
                lambda seen, digest=digest: digest in seen,
            )
            if digest not in found:
                raise
        done.add(digest)
        written.append(notice.code)
    return written


def _content(issue: Mapping[str, Any]) -> str:
    """The body of a tracking issue without its mark, as :func:`status.render`."""
    body = normalize_body(issue.get("body"))
    return body.partition("\n")[2].rstrip("\n")


def _create(
    client: GitHub, repo: str, owner: str, plan: Plan, run: int
) -> dict[str, Any]:
    body = f"{tracking_mark(plan.milestone, run).text}\n{plan.table}"
    payload = {"title": title(plan.milestone), "body": body, "assignees": [owner]}
    try:
        created = client.post(f"repos/{repo}/issues", payload)
    except GitHubError:
        # It may have been done: look, never post again.
        found = _awaited(client, repo, plan.milestone)
        if not found:
            raise
        created = found[0]
    if not isinstance(created, dict) or type(created.get("number")) is not int:  # pyright: ignore[reportUnknownMemberType]
        found = _awaited(client, repo, plan.milestone)
        if not found:
            raise GitHubError(
                "GitHub no dio el issue creado ni aparece en la lista: míralo antes "
                "de repetir",
                status=None,
                method="POST",
                path=f"repos/{repo}/issues",
            )
        created = found[0]
    number: int = created["number"]  # pyright: ignore[reportUnknownVariableType]
    result = _done(plan, CREATED, number)
    assignees = created.get("assignees") or []  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if not any(
        isinstance(a, dict) and str(a.get("login")).lower() == owner.lower()  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
        for a in assignees  # pyright: ignore[reportUnknownVariableType]
    ):
        result["avisos"].append(f"#{number} no quedó asignado a {owner}: asígnalo")
    return result


def _update(
    client: GitHub, repo: str, plan: Plan, issue: Mapping[str, Any]
) -> dict[str, Any]:
    number: int = issue["number"]
    if _content(issue) == plan.table.rstrip("\n"):
        return _done(plan, UNCHANGED, number)
    mark = normalize_body(issue.get("body")).partition("\n")[0]
    client.patch(f"repos/{repo}/issues/{number}", {"body": f"{mark}\n{plan.table}"})
    return _done(plan, UPDATED, number)


def _done(plan: Plan, what: str, issue: int | None) -> dict[str, Any]:
    return {
        "hito": plan.milestone,
        "hecho": what,
        "issue": issue,
        "avisos": list(plan.warnings),
        "avisos_escritos": [],
    }
