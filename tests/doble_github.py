"""Test double for GitHub and the guard that keeps tests away from the real one.

- ``FakeGitHub``: an in-memory GitHub, used as the transport of
  ``menairos.github.GitHub`` through the ``doble_github`` fixture of
  ``conftest.py``. Past its call limit it raises ``RunawayLoop``.
- ``RealGitHubCall``: raised by the autouse fixture of ``conftest.py`` when a
  test tries to launch ``gh``.
"""

import base64
import copy
import itertools
import re
import shlex
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePath, PureWindowsPath
from typing import Any
from urllib.parse import parse_qsl, quote, unquote, urlencode

from menairos.github import Request, Response

_GH_NAMES = frozenset({"gh", "gh.exe"})


class RealGitHubCall(AssertionError):
    """A test tried to run the real ``gh``."""


_SHELLS = frozenset({"sh", "bash", "dash", "zsh", "ksh"})
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*")


def _name(program: str) -> str:
    return PureWindowsPath(program).name.lower()


def _text(value: Any) -> str:
    return value.decode() if isinstance(value, bytes) else str(value)


def _shell_programs(command: str) -> list[str]:
    """Programs a shell command line starts: the first word of each simple command.

    Leading ``VAR=value`` words are skipped; ``&&``, ``||``, ``;``, ``|``, ``&``
    and parentheses start a new command.
    """
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        words = list(lexer)
    except ValueError:
        return command.split()[:1]
    programs: list[str] = []
    starts = True
    for word in words:
        if set(word) <= set("&|;()"):
            starts = True
        elif starts and not _ASSIGNMENT.fullmatch(word):
            programs.append(word)
            starts = False
    return programs


def _argv_programs(argv: list[str]) -> list[str]:
    """Programs an argv starts, looking through ``env`` and ``sh -c``."""
    if not argv:
        return []
    first = _name(argv[0])
    if first in ("env", "env.exe"):
        rest = [
            w
            for w in argv[1:]
            if not w.startswith("-") and not _ASSIGNMENT.fullmatch(w)
        ]
        return [argv[0], *_argv_programs(rest)]
    if first in _SHELLS and "-c" in argv[1:-1]:
        return [argv[0], *_shell_programs(argv[argv.index("-c") + 1])]
    return [argv[0]]


def launches_gh(args: Any, executable: Any = None, shell: bool = False) -> bool:
    """Whether a ``Popen(args, executable=..., shell=...)`` call starts ``gh``.

    It sees ``gh`` as the program, after ``env`` or leading assignments, and in
    each command of ``sh -c`` or of a ``shell=True`` line. Whatever it misses is
    caught by the fake ``gh`` that ``conftest.py`` puts first in ``PATH``.
    """
    if executable is not None and _name(_text(executable)) in _GH_NAMES:
        return True
    if isinstance(args, str | bytes | PurePath):
        text = _text(args)
        programs = _shell_programs(text) if shell else [text]
    elif isinstance(args, Sequence):
        argv = [_text(word) for word in args]  # pyright: ignore[reportUnknownVariableType]
        if shell and argv:
            programs = _shell_programs(argv[0])
        else:
            programs = _argv_programs(argv)
    else:
        return False
    return any(_name(program) in _GH_NAMES for program in programs)


class GuardedPopen(subprocess.Popen):  # pyright: ignore[reportMissingTypeArgument]
    """``subprocess.Popen`` that refuses to start ``gh`` and runs anything else."""

    def __init__(self, args: Any, *rest: Any, **kwargs: Any) -> None:
        executable = kwargs.get("executable", rest[1] if len(rest) > 1 else None)
        if launches_gh(args, executable, bool(kwargs.get("shell"))):
            raise RealGitHubCall(
                f"Un test intentó ejecutar gh de verdad: {args!r}. "
                "Usa la fixture doble_github."
            )
        super().__init__(args, *rest, **kwargs)


class RunawayLoop(BaseException):
    """The double went past its call limit: the code under test is looping.

    It derives from ``BaseException``, like ``pytest.fail``, so an
    ``except Exception`` in the code under test cannot swallow it.
    """

    def __init__(self, count: int, limit: int, last: list[Call]) -> None:
        self.count = count
        self.limit = limit
        self.last = last
        shown = "; ".join(call.describe() for call in last)
        super().__init__(
            f"El doble de GitHub pasó su tope de {limit} llamadas (van {count}): "
            f"¿un bucle? Últimas: {shown}"
        )


class UnsupportedRoute(AssertionError):
    """The code under test called something the double does not model."""


@dataclass(frozen=True)
class Call:
    """One call the double received.

    ``path`` has no query and uses the ``repos/{owner}/{repo}`` form, also for
    the ``repositories/{id}`` URLs of the ``Link`` header.
    """

    method: str
    path: str
    query: dict[str, str]
    body: Any = None

    def describe(self) -> str:
        query = f"?{urlencode(self.query)}" if self.query else ""
        return f"{self.method} {self.path}{query}"


@dataclass
class _Failure:
    status: int
    call: int | None
    method: str | None
    path: str | re.Pattern[str] | None
    times: int | None
    body: Any
    headers: dict[str, str]
    apply: bool
    text: str | None = None
    used: int = 0

    def matches(self, number: int, call: Call) -> bool:
        if self.times is not None and self.used >= self.times:
            return False
        if self.call is not None and self.call != number:
            return False
        if self.method is not None and self.method.upper() != call.method:
            return False
        if isinstance(self.path, str) and self.path != call.path:
            return False
        return not (
            isinstance(self.path, re.Pattern) and not self.path.fullmatch(call.path)
        )


_MESSAGES = {
    401: "Bad credentials",
    403: "Forbidden",
    404: "Not Found",
    422: "Validation Failed",
    429: "Too Many Requests",
    500: "Server Error",
    502: "Server Error",
    503: "Service Unavailable",
}


def _error_body(
    status: int, errors: list[dict[str, str]] | None = None
) -> dict[str, Any]:
    body: dict[str, Any] = {"message": _MESSAGES.get(status, "Error")}
    if errors:
        body["errors"] = errors
    body["documentation_url"] = "https://docs.github.com/rest"
    body["status"] = str(status)
    return body


class _Reply(Exception):
    """Internal: a non-2xx answer of a route."""

    def __init__(self, status: int, errors: list[dict[str, str]] | None = None) -> None:
        super().__init__(status)
        self.response = Response(status, {}, _error_body(status, errors))


def _invalid(resource: str, field: str, code: str = "invalid") -> _Reply:
    return _Reply(422, [{"resource": resource, "code": code, "field": field}])


def _dependency_error(problem: str) -> _Reply:
    """The 422 GitHub gives for a dependency it refuses: only a message (T-08)."""
    reply = _Reply(422)
    reply.response = Response(
        422,
        {},
        {
            "message": (
                "An error occurred while adding the blocking issue to the issue. "
                f"Validation failed: {problem}"
            ),
            "documentation_url": "https://docs.github.com/rest/issues/issue-dependencies",
            "status": "422",
        },
    )
    return reply


def _message_reply(status: int, message: str) -> _Reply:
    """A refusal that only says its ``message``, as ``update-branch`` gives them."""
    reply = _Reply(status)
    reply.response = Response(
        status,
        {},
        {
            "message": message,
            "documentation_url": "https://docs.github.com/rest/pulls/pulls",
            "status": str(status),
        },
    )
    return reply


UPDATE_REFUSALS: dict[str, tuple[int, str]] = {
    "conflicto": (422, "merge conflict between base and head"),
    "workflow": (
        422,
        "refusing to allow a GitHub App to create or update workflow "
        "`.github/workflows/ci.yml` without `workflows` permission",
    ),
    "otro": (422, "Validation Failed"),
    "prohibido": (403, "Resource not accessible by integration"),
}
"""What ``update-branch`` answers when it refuses, by ``update_refusal`` (T-10).

The conflict and the workflow messages are assumptions until V4 and E4 read
the real ones; the head mismatch is documented."""
LABEL_NAME_MAX = 50
LABEL_DESCRIPTION_MAX = 100
ISSUE_TITLE_MAX = 256
ISSUE_BODY_MAX = 65536


def _performed_via(author: Any) -> dict[str, Any] | None:
    """``performed_via_github_app`` of what ``author`` writes, as GitHub gives it.

    The App's bot writes through the App; a bot with the App's login and another
    id (another App that took the name) writes through its own App.
    """
    if not isinstance(author, Mapping) or author.get("type") != "Bot":
        return None
    if author.get("login") != APP_BOT["login"]:
        return None
    if author.get("id") == APP_BOT["id"]:
        return {"id": APP_ID, "slug": APP_BOT["login"].removesuffix("[bot]")}
    return {"id": IMPOSTOR_APP_ID, "slug": "otra-app"}


def _too_long(value: Any, limit: int) -> bool:
    return isinstance(value, str) and len(value) > limit


API = "https://api.github.com"
MAIN_SHA = "a" * 40
"""The head of the default branch, as far as the double knows."""


def user(login: str, kind: str = "User") -> dict[str, Any]:
    """The author of an issue or a comment, as GitHub gives it."""
    return {"login": login, "type": kind}


APP_ID = 5980951
"""The id of the App (``performed_via_github_app.id``, seen in T-26)."""
APP_BOT: dict[str, Any] = {
    "login": "menairos-agente[bot]",
    "type": "Bot",
    "id": 362780672,
}
"""The App's bot user, with its id (seen in T-26)."""
OWNER_ID = 70000001
"""The id of the owner of the double's repository (a synthetic one)."""
IMPOSTOR_APP_ID = 1234567
"""The id of another App that took the App's name after it was deleted."""
IMPOSTOR_BOT: dict[str, Any] = {
    "login": "menairos-agente[bot]",
    "type": "Bot",
    "id": 987654321,
}
"""The bot of that other App: the App's login, with another id."""
NOW = "2026-12-05T10:00:00Z"
"""``created_at`` of what the double creates through a ``POST``."""
PULL_TITLE_MAX = 256
CHECK_SUMMARY_MAX = 65535
CHECK_CONCLUSIONS = (
    "action_required",
    "cancelled",
    "failure",
    "neutral",
    "success",
    "skipped",
    "timed_out",
)
"""The conclusions a check run can be created with (``stale`` is GitHub's only)."""


OWNER: Any = object()
"""Default author of the double: the owner of its repository."""


class FakeGitHub:
    """GitHub double: a transport for ``menairos.github.GitHub`` with a call limit.

    It keeps labels, milestones, issues (and pull requests, which ``/issues``
    lists too), their comments (only to read) and «blocked by» relations in
    memory, records every call, and
    paginates like GitHub (``per_page`` 30 by default and 100 at most, ``page``,
    and a ``Link`` header with ``repositories/{id}`` URLs, as observed in T-07).

    Faithful where callers trip: ``id`` is never the issue ``number``; issue and
    milestone lists only show open ones unless ``state`` says otherwise; a
    repeated label name (any case) or milestone title is a 422
    ``already_exists``.

    Stricter than GitHub when unsure: an issue with a label or milestone that
    does not exist is a 422, and an unknown route, query parameter or body field
    raises ``UnsupportedRoute``. GitHub's length limits (label name 50 and
    description 100 characters, issue title 256 and body 65536) are a 422.

    The dependency routes were verified in T-08 against the test repository:
    ``issue_id`` is the blocking issue's ``id``; adding answers 201 with the
    *blocked* issue; a repeated relation or an issue blocked by itself is a 422
    with only a ``message``; an unknown id is a 404; a closed blocking issue is
    accepted and listed. A blocking issue from another repository can be set up
    with ``add_foreign_blocked_by`` (its number may clash with a local one).

    ``GET pulls/{n}`` has ``merged`` and ``head.sha``; the list of pulls has
    neither ``merged`` (as on GitHub: only ``merged_at``). Taking a label off an
    issue (``DELETE issues/{n}/labels/{name}``, T-23) answers 200 with the labels
    that remain and 404 if the issue lacks it; both come from GitHub's
    documentation and the real test of T-23.

    For ``menairos cierre`` (T-25, from GitHub's documentation):

    - ``PUT pulls/{n}/merge`` does **not** look at the checks, as if the user could
      bypass the ruleset: only the code under test can stop a red ``ci``. It
      answers 405 for a draft or a closed pull request and 409 if ``sha`` is not
      its head. ``on_merge`` gives the commit of the merge, and ``heads`` the head
      of a branch (tests with a real ``origin``). ``stale_reads`` is how many
      ``GET pulls/{n}`` still see the pull request open after the merge;
    - ``check_runs`` and ``statuses`` belong to a ``sha``, or to any with ``"*"``;
    - a Release whose tag does not exist **creates the tag** at
      ``target_commitish`` or at the default branch (``MAIN_SHA``);
    - ``add_repo`` adds a second repository, which answers through this one.

    Issues and comments carry their author in ``user``: the owner of the
    repository unless another is given, or ``None``, which GitHub's schema
    allows. Comments are listed by ascending id (GitHub's documentation, T-19).

    Writes of the publisher (T-05): ``POST issues/{n}/comments`` (a body over
    65536 characters is a 422), ``POST issues/{n}/labels`` (a label that does not
    exist is created, as GitHub does), ``POST pulls`` and ``PATCH pulls/{n}``.
    A new pull request needs its branch in ``heads`` (if not, a 422 on ``head``),
    and a second open one for the same branch is a 422 with GitHub's message
    («A pull request already exists for …»). What these routes create is written
    by ``writer`` (by default the owner, like ``POST issues``; ``APP_BOT`` for the
    App), at ``now``. Issues and comments carry ``performed_via_github_app``, as on
    GitHub (T-26): the App's for ``APP_BOT``, another App's for ``IMPOSTOR_BOT``
    (the App's login with another id) and ``None`` for anybody else (T-03).

    Checks (T-05, from GitHub's documentation): ``POST check-runs`` creates one
    for the App of ``writer``, with ``external_id``, ``details_url`` and
    ``output``; ``GET commits/{sha}/check-runs`` takes ``check_name``,
    ``app_id`` and ``filter`` (``latest``, by name and App, or ``all``), and each
    run carries ``app`` and ``external_id``.

    For ``politica`` (T-09, from GitHub's documentation and what T-09 read in
    the test repository): ``GET issues/{n}/events`` lists the events added with
    ``add_event``, oldest first; ``GET activity`` lists those of ``add_activity``
    for one ``ref`` (``refs/heads/X`` or ``X``), newest first, like GitHub;
    ``PATCH check-runs/{id}`` changes a run's conclusion and output; ``POST
    issues/{n}/assignees`` adds the assignees in ``assignable`` (by default the
    owner) and ignores the others in silence, as documented, and all of them
    with ``ignore_assignees`` (an App token without the permission). Issues
    carry ``assignees``, and the base of a pull request its ``owner`` with
    ``OWNER_ID``. ``assignee_lag`` is how many reads of an issue still miss a
    new assignee.

    Past ``limit`` calls it raises ``RunawayLoop``, and keeps raising it: the
    count only grows.
    """

    def __init__(
        self, repo: str = "ejemplo/ejemplo", *, limit: int = 500, repo_id: int = 424242
    ) -> None:
        self.repo = repo
        self.repo_id = repo_id
        self.limit = limit
        self.calls: list[Call] = []
        self.sleeps: list[float] = []
        self.variables: dict[str, str] = {}
        self.secret_names: set[str] = set()
        self.labels: list[dict[str, Any]] = []
        self.milestones: list[dict[str, Any]] = []
        self.issues: dict[int, dict[str, Any]] = {}
        self.blocked_by: dict[int, list[int]] = {}
        self.foreign_blocked_by: dict[int, list[dict[str, Any]]] = {}
        self.comments: dict[int, list[dict[str, Any]]] = {}
        self.pulls: dict[int, dict[str, Any]] = {}
        self.reviews: dict[int, list[dict[str, Any]]] = {}
        self.heads: Callable[[str], str | None] = lambda branch: None
        self.on_merge: Callable[[dict[str, Any], dict[str, Any]], str] = (
            lambda pull, body: f"{pull['number']:039x}f"
        )
        self.stale_reads = 0
        self.on_update: Callable[[dict[str, Any]], str] = lambda pull: (
            f"{int(pull['head']['sha'][:8], 16) + 1:08x}" + "0" * 32
        )
        self.update_refusal: str | None = None
        self.runs: dict[int, str] = {}
        """``GET actions/runs/{id}``: the ``status`` of each run (T-10); an
        unknown one is a 404."""
        self.workflow_runs: dict[str, list[dict[str, Any]]] = {}
        """``GET actions/workflows/{file}/runs`` (T-11): the runs of each workflow
        file, newest first, as given; ``created`` filters ``>=AAAA-MM-DD``. An
        unknown file is a 404."""
        self.runs_hidden = 0
        """Runs that ``total_count`` counts but no page shows (GitHub's limit of
        1 000 results of a search)."""
        self.run_jobs: dict[int, list[dict[str, Any]]] = {}
        """``GET actions/runs/{id}/jobs`` (T-11): the jobs of each run, of every
        attempt (``filter=all``); ``filter=latest`` keeps the last attempt's."""
        self.before: Callable[[Call], None] | None = None
        """Called with each call before it is answered: what changes on GitHub
        between two calls of the code under test (T-10)."""
        self.check_runs: list[dict[str, Any]] = []
        self.git_commits: dict[str, dict[str, Any]] = {}
        self.events: dict[int, list[dict[str, Any]]] = {}
        self.activity: list[dict[str, Any]] = []
        self.assignable: set[str] = {repo.split("/")[0]}
        self.ignore_assignees = False
        self.assignee_lag = 0
        self.actions_policies: list[dict[str, Any]] = []
        self.statuses: list[dict[str, Any]] = []
        self.required_checks: list[str | dict[str, Any]] = ["ci"]
        """Each a name, or ``{"context", "integration_id"}`` (the origin, T-10)."""
        self.dispatches: list[tuple[str, dict[str, Any]]] = []
        """``POST actions/workflows/{file}/dispatches``: the file and the body."""
        self.dispatch_status = 204
        self.behind_by = 0
        self.compares: dict[tuple[str, str], str | int] = {}
        """``compare/{base}...{head}`` of two commits (#212): GitHub's ``status``
        (``ahead``, ``identical``, ``behind`` or ``diverged``) or an error code;
        a pair that is not here is a 404 (a commit GitHub does not have)."""
        self.head_ref_status: int | None = None
        """An error code for ``GET git/ref/heads/…`` other than its 404 (#212)."""
        self.tags: dict[str, dict[str, str]] = {}
        self.tag_objects: dict[str, str] = {}
        self.commits: dict[str, str] = {}
        self.main_history: set[str] = set()
        self.repo_files: dict[tuple[str, str], bytes | list[str]] = {}
        self.releases: list[dict[str, Any]] = []
        self.other_repos: list[FakeGitHub] = []
        self.session = repo.split("/")[0]
        self.writer: dict[str, Any] | None = None
        self.owner_type = "User"
        """``type`` of the owner in ``GET repos/{o}/{r}`` (``Organization``, T-14)."""
        self.now = NOW
        self._failures: list[_Failure] = []
        self._ids = itertools.count(9001)
        self._route_table = [
            (re.compile(pattern), handlers) for pattern, handlers in self._routes()
        ]

    # ── State ────────────────────────────────────────────────────────────

    def add_label(
        self, name: str, color: str = "ededed", description: str = ""
    ) -> dict[str, Any]:
        """Add a label directly (no call is recorded)."""
        ident = next(self._ids)
        label: dict[str, Any] = {
            "id": ident,
            "node_id": f"LA_{ident}",
            "url": f"{API}/repos/{self.repo}/labels/{quote(name, safe='')}",
            "name": name,
            "color": color,
            "default": False,
            "description": description or None,
            "archived_at": None,
            "archived_by": None,
        }
        self.labels.append(label)
        return label

    def add_milestone(
        self,
        title: str,
        state: str = "open",
        description: str = "",
        creator: dict[str, Any] | None = OWNER,
    ) -> dict[str, Any]:
        """Add a milestone directly (no call is recorded).

        ``creator`` is who created it, as GitHub gives it (T-19 checks it).
        """
        ident = next(self._ids)
        number = len(self.milestones) + 1
        milestone: dict[str, Any] = {
            "id": ident,
            "node_id": f"MI_{ident}",
            "number": number,
            "title": title,
            "description": description or None,
            "state": state,
            "creator": self._author(creator),
            "url": f"{API}/repos/{self.repo}/milestones/{number}",
            "html_url": f"https://github.com/{self.repo}/milestone/{number}",
        }
        self.milestones.append(milestone)
        return milestone

    def add_issue(
        self,
        title: str,
        body: str = "",
        labels: Sequence[str] = (),
        state: str = "open",
        milestone: int | None = None,
        pull_request: bool = False,
        author: dict[str, Any] | None = OWNER,
    ) -> dict[str, Any]:
        """Add an issue (or a pull request) directly (no call is recorded).

        Its labels and milestone must exist already (``ValueError`` if not).
        """
        missing = [name for name in labels if not self._has_label(name)]
        if missing:
            raise ValueError(
                f"add_issue: el doble no tiene las etiquetas {missing}; créalas antes "
                "con add_label"
            )
        if milestone is not None and not any(
            m["number"] == milestone for m in self.milestones
        ):
            raise ValueError(
                f"add_issue: el doble no tiene el milestone {milestone}; créalo antes "
                "con add_milestone"
            )
        ident = next(self._ids)
        number = len(self.issues) + 1
        kind = "pull" if pull_request else "issues"
        issue: dict[str, Any] = {
            "id": ident,
            "node_id": f"I_{ident}",
            "number": number,
            "title": title,
            "body": body or None,
            "user": self._author(author),
            "performed_via_github_app": None
            if author is OWNER
            else _performed_via(author),
            "state": state,
            "labels": [self._label(name) for name in labels],
            "assignees": [],
            "milestone": self._milestone(milestone),
            "url": f"{API}/repos/{self.repo}/issues/{number}",
            "repository_url": f"{API}/repos/{self.repo}",
            "html_url": f"https://github.com/{self.repo}/{kind}/{number}",
        }
        if pull_request:
            issue["pull_request"] = {"url": f"{API}/repos/{self.repo}/pulls/{number}"}
        self.issues[number] = issue
        return issue

    def add_comment(
        self,
        number: int,
        body: str,
        author: dict[str, Any] | None = OWNER,
        *,
        created_at: str = "2026-01-02T03:04:05Z",
        updated_at: str | None = None,
    ) -> dict[str, Any]:
        """Add a comment to issue ``number`` directly (no call is recorded).

        ``updated_at`` is ``created_at`` unless given (an edit, T-14).
        """
        if number not in self.issues:
            raise ValueError(f"add_comment: el doble no tiene el issue {number}")
        ident = next(self._ids)
        comment: dict[str, Any] = {
            "id": ident,
            "node_id": f"IC_{ident}",
            "url": f"{API}/repos/{self.repo}/issues/comments/{ident}",
            "html_url": (
                f"https://github.com/{self.repo}/issues/{number}#issuecomment-{ident}"
            ),
            "issue_url": f"{API}/repos/{self.repo}/issues/{number}",
            "user": self._author(author),
            "body": body,
            "created_at": created_at,
            "updated_at": updated_at or created_at,
            "performed_via_github_app": None
            if author is OWNER
            else _performed_via(author),
        }
        self.comments.setdefault(number, []).append(comment)
        return comment

    def _author(self, author: dict[str, Any] | None) -> dict[str, Any] | None:
        """The owner, with its id as on GitHub (T-14 compares it), or ``author``."""
        if author is OWNER:
            return {**user(self.repo.split("/")[0]), "id": OWNER_ID}
        return author

    def _writer(self) -> dict[str, Any]:
        """Who writes what a ``POST`` of the publisher creates."""
        return copy.deepcopy(self.writer) if self.writer else user(self.session)

    def add_pull(
        self,
        branch: str,
        body: str = "",
        *,
        title: str = "un PR",
        state: str = "open",
        merged: bool = False,
        created_at: str = "2026-01-02T03:04:05Z",
        merged_at: str = "2026-01-02T04:05:06Z",
        author: dict[str, Any] | None = OWNER,
        head_repo: str | None = None,
        head_sha: str | None = None,
        draft: bool = False,
        base: str = "main",
        merge_commit_sha: str | None = None,
    ) -> dict[str, Any]:
        """Add a pull request directly (no call is recorded).

        It takes its number from the issues, as on GitHub, and is also listed
        among them with ``pull_request``. A merged one is ``closed`` with
        ``merged_at``; a closed one that was not merged has ``closed_at`` and
        no ``merged_at``. ``head_repo`` is the repository of its branch (a
        fork), by default this one. Like GitHub's single-pull answer (not its
        list), it carries ``merged`` (a boolean, ``True`` only if merged) and the
        ``sha`` of its head, ``head_sha`` or the number as 40 hex digits (T-23).
        While it is open, ``merge_commit_sha`` is the test merge, as on GitHub.
        """
        if merged:
            state = "closed"
        if state not in ("open", "closed"):
            raise ValueError(f"add_pull: estado {state!r} no válido")
        issue = self.add_issue(
            title, body, state=state, pull_request=True, author=author
        )
        number = issue["number"]
        source = head_repo or self.repo
        pull: dict[str, Any] = {
            "id": next(self._ids),
            "number": number,
            "title": title,
            "body": body or None,
            "user": issue["user"],
            "state": state,
            "html_url": f"https://github.com/{self.repo}/pull/{number}",
            "created_at": created_at,
            "closed_at": merged_at if state == "closed" else None,
            "merged_at": merged_at if merged else None,
            "merged": merged,
            "draft": draft,
            "merge_commit_sha": merge_commit_sha or f"{number:039x}e",
            "mergeable": True,
            "head": {
                "ref": branch,
                "sha": head_sha or f"{number:040x}",
                "label": f"{source.split('/')[0]}:{branch}",
                "repo": {"full_name": source, "owner": user(source.split("/")[0])},
            },
            "base": {
                "ref": base,
                "repo": {
                    "full_name": self.repo,
                    "default_branch": "main",
                    "owner": {
                        "login": self.repo.split("/")[0],
                        "type": "User",
                        "id": OWNER_ID,
                    },
                },
            },
        }
        self.pulls[number] = pull
        return pull

    def add_check(
        self,
        name: str = "ci",
        conclusion: str | None = "success",
        *,
        sha: str = "*",
        app: dict[str, Any] | None = None,
        external_id: str | None = None,
        started_at: str | None = None,
    ) -> dict[str, Any]:
        """Add a check run; without ``conclusion`` it is still running.

        ``app`` is the App that created it (``None`` by default: the tests that
        do not look at it); ``started_at``, when it started (#193).
        """
        check: dict[str, Any] = {
            "id": next(self._ids),
            "name": name,
            "status": "completed" if conclusion else "in_progress",
            "conclusion": conclusion,
            "head_sha": sha,
            "app": copy.deepcopy(app),
            "external_id": external_id,
            "started_at": started_at,
        }
        self.check_runs.append(check)
        return check

    def add_tag(self, name: str, sha: str, *, annotated: bool = False) -> None:
        """Add a tag at commit ``sha``; an annotated one points to a tag object."""
        if annotated:
            ident = f"{next(self._ids):040x}"
            self.tag_objects[ident] = sha
            self.tags[name] = {"type": "tag", "sha": ident}
        else:
            self.tags[name] = {"type": "commit", "sha": sha}

    def add_commit(self, ref: str, sha: str, *, in_main: bool = True) -> None:
        """``GET commits/{ref}`` gives ``sha``; the full ``sha`` resolves too.

        ``in_main``: ``compare/{sha}...main`` says it is in the history of main.
        """
        self.commits[ref] = sha
        self.commits[sha] = sha
        if in_main:
            self.main_history.add(sha)

    def add_file(self, ref: str, path: str, data: bytes) -> None:
        """``GET contents/{path}?ref={ref}`` gives a file with ``data``."""
        self.repo_files[(ref, path)] = data

    def add_folder(self, ref: str, path: str, names: list[str]) -> None:
        """``GET contents/{path}?ref={ref}`` lists those files."""
        self.repo_files[(ref, path)] = list(names)

    def add_repo(self, repo: str) -> FakeGitHub:
        """Add another repository; its calls are recorded in this double.

        What is created there is by the same session: the owner of this one.
        """
        other = FakeGitHub(repo, repo_id=self.repo_id + len(self.other_repos) + 1)
        other.session = self.session
        self.other_repos.append(other)
        return other

    def add_event(
        self,
        number: int,
        event: str,
        label: str = "aprobado-pedro",
        *,
        actor: dict[str, Any] | None = OWNER,
        created_at: str = NOW,
    ) -> dict[str, Any]:
        """Add an event of issue ``number`` (``labeled``, ``unlabeled``…).

        ``labeled`` and ``unlabeled`` also put the label on the issue or take it
        off, as GitHub does; the label is created if the double lacks it.
        """
        if actor is OWNER:
            actor = {**user(self.repo.split("/")[0]), "id": OWNER_ID}
        item: dict[str, Any] = {
            "id": next(self._ids),
            "event": event,
            "actor": copy.deepcopy(actor),
            "created_at": created_at,
        }
        if event in ("labeled", "unlabeled"):
            item["label"] = {"name": label, "color": "0e8a16"}
            if not self._has_label(label):
                self.add_label(label)
            issue = self.issues[number]
            issue["labels"] = [x for x in issue["labels"] if x["name"] != label]
            if event == "labeled":
                issue["labels"].append(self._label(label))
        self.events.setdefault(number, []).append(item)
        return item

    def add_activity(
        self,
        branch: str,
        activity_type: str,
        after: str,
        timestamp: str,
        *,
        before: str = "0" * 40,
        actor: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Add an activity of ``branch`` (a push, its creation…)."""
        item: dict[str, Any] = {
            "id": next(self._ids),
            "ref": f"refs/heads/{branch}",
            "activity_type": activity_type,
            "before": before,
            "after": after,
            "timestamp": timestamp,
            "actor": copy.deepcopy(actor),
        }
        self.activity.append(item)
        return item

    def add_review(
        self,
        number: int,
        state: str = "COMMENTED",
        body: str = "",
        author: dict[str, Any] | None = OWNER,
    ) -> dict[str, Any]:
        """Add a review to pull request ``number`` directly (no call is recorded)."""
        if number not in self.pulls:
            raise ValueError(f"add_review: el doble no tiene el PR {number}")
        review: dict[str, Any] = {
            "id": next(self._ids),
            "user": self._author(author),
            "body": body,
            "state": state,
            "submitted_at": "2026-01-02T03:30:00Z",
        }
        self.reviews.setdefault(number, []).append(review)
        return review

    def add_blocked_by(self, number: int, blocking_number: int) -> None:
        """Mark issue ``number`` as blocked by ``blocking_number`` (no call)."""
        missing = [n for n in (number, blocking_number) if n not in self.issues]
        if missing:
            raise ValueError(f"add_blocked_by: el doble no tiene los issues {missing}")
        self.blocked_by.setdefault(number, []).append(blocking_number)

    def add_foreign_blocked_by(
        self,
        number: int,
        *,
        repo: str = "otro/repo",
        foreign_number: int = 1,
        state: str = "open",
    ) -> dict[str, Any]:
        """Mark issue ``number`` as blocked by an issue of another repo (no call).

        Returns the foreign issue, with its own ``id``.
        """
        if number not in self.issues:
            raise ValueError(
                f"add_foreign_blocked_by: el doble no tiene el issue {number}"
            )
        ident = next(self._ids)
        foreign: dict[str, Any] = {
            "id": ident,
            "node_id": f"I_{ident}",
            "number": foreign_number,
            "title": f"Issue {foreign_number} de {repo}",
            "body": None,
            "state": state,
            "labels": [],
            "milestone": None,
            "url": f"{API}/repos/{repo}/issues/{foreign_number}",
            "repository_url": f"{API}/repos/{repo}",
            "html_url": f"https://github.com/{repo}/issues/{foreign_number}",
        }
        self.foreign_blocked_by.setdefault(number, []).append(foreign)
        return foreign

    # ── Failures and queries ─────────────────────────────────────────────

    def fail(
        self,
        status: int,
        *,
        call: int | None = None,
        method: str | None = None,
        path: str | re.Pattern[str] | None = None,
        times: int | None = 1,
        body: Any = None,
        headers: Mapping[str, str] | None = None,
        apply: bool = False,
        text: str | None = None,
    ) -> None:
        """Answer ``status`` to the calls that match every criterion given.

        ``call`` is the call number (from 1); ``path`` is compared without the
        query, exactly (``str``) or with ``fullmatch`` (``re.Pattern``);
        ``times=None`` fails every time. With ``apply=True`` a write is done
        before answering the error, like a failure after GitHub saved it.
        With ``text``, the answer is that text and not JSON (a 2xx that cannot
        be read).
        """
        self._failures.append(
            _Failure(
                status,
                call,
                method,
                path,
                times,
                body if body is not None else _error_body(status),
                dict(headers or {}),
                apply,
                text,
            )
        )

    def calls_to(self, method: str, path: str) -> list[Call]:
        """Calls with that method whose path ``fullmatch``-es the regex."""
        pattern = re.compile(path)
        return [
            call
            for call in self.calls
            if call.method == method.upper() and pattern.fullmatch(call.path)
        ]

    # ── Transport ────────────────────────────────────────────────────────

    def send(self, request: Request, timeout: float) -> Response:
        del timeout
        raw_path, _, raw_query = request.path.partition("?")
        call = Call(
            request.method,
            self._normalize(raw_path),
            dict(parse_qsl(raw_query, keep_blank_values=True)),
            request.body,
        )
        self.calls.append(call)
        if len(self.calls) > self.limit:
            raise RunawayLoop(len(self.calls), self.limit, self.calls[-5:])
        if self.before is not None:
            self.before(call)
        failure = next(
            (f for f in self._failures if f.matches(len(self.calls), call)), None
        )
        if failure is not None:
            failure.used += 1
            if failure.apply:
                self._answer(call)
            if failure.text is not None:
                return Response(failure.status, failure.headers, None, failure.text)
            return Response(failure.status, failure.headers, failure.body)
        return self._answer(call)

    def _list_variables(self, call: Call) -> Response:
        rows = [{"name": n, "value": v} for n, v in self.variables.items()]
        response = self._page(call, rows)
        return Response(
            200,
            response.headers,
            {"total_count": len(rows), "variables": response.data},
        )

    def _list_secrets(self, call: Call) -> Response:
        rows = [{"name": n} for n in sorted(self.secret_names)]
        response = self._page(call, rows)
        return Response(
            200, response.headers, {"total_count": len(rows), "secrets": response.data}
        )

    def _get_variable(self, call: Call, name: str) -> Response:
        if name not in self.variables:
            return Response(
                404,
                {},
                {"message": "Not Found", "documentation_url": "…", "status": "404"},
            )
        return Response(200, {}, {"name": name, "value": self.variables[name]})

    def _create_variable(self, call: Call) -> Response:
        self.variables[call.body["name"]] = call.body["value"]
        return Response(201, {}, {})

    def _patch_variable(self, call: Call, name: str) -> Response:
        self.variables[name] = call.body["value"]
        return Response(204, {}, None)

    def _normalize(self, path: str) -> str:
        for double in (self, *self.other_repos):
            prefix = f"repositories/{double.repo_id}/"
            if path.startswith(prefix):
                return f"repos/{double.repo}/{path.removeprefix(prefix)}"
        return path

    def _answer(self, call: Call) -> Response:
        try:
            return self._route(call)
        except _Reply as reply:
            return reply.response

    def _route(self, call: Call) -> Response:
        for other in self.other_repos:
            if call.path.startswith(f"repos/{other.repo}/"):
                return other._route(call)
        if call.path == f"repos/{self.repo}" and call.method == "GET":
            return self._get_repo(call)
        base = f"repos/{self.repo}/"
        if not call.path.startswith(base):
            raise UnsupportedRoute(f"El doble no modela {call.describe()}")
        rest = call.path.removeprefix(base)
        method = call.method
        for pattern, handlers in self._route_table:
            match = pattern.fullmatch(rest)
            if match and method in handlers:
                return handlers[method](call, *match.groups())
        raise UnsupportedRoute(f"El doble no modela {call.describe()}")

    def _routes(self) -> list[tuple[str, dict[str, Callable[..., Response]]]]:
        return [
            (
                "actions/variables",
                {"GET": self._list_variables, "POST": self._create_variable},
            ),
            (
                "actions/variables/([^/]+)",
                {"GET": self._get_variable, "PATCH": self._patch_variable},
            ),
            ("actions/secrets", {"GET": self._list_secrets}),
            ("labels", {"GET": self._list_labels, "POST": self._create_label}),
            ("labels/([^/]+)", {"GET": self._get_label}),
            (
                "milestones",
                {"GET": self._list_milestones, "POST": self._create_milestone},
            ),
            ("milestones/([0-9]+)", {"PATCH": self._update_milestone}),
            ("issues", {"GET": self._list_issues, "POST": self._create_issue}),
            ("issues/([0-9]+)", {"GET": self._get_issue, "PATCH": self._update_issue}),
            (
                "issues/([0-9]+)/comments",
                {"GET": self._list_comments, "POST": self._create_comment},
            ),
            ("issues/([0-9]+)/labels", {"POST": self._add_issue_labels}),
            ("issues/([0-9]+)/labels/([^/]+)", {"DELETE": self._remove_issue_label}),
            ("pulls", {"GET": self._list_pulls, "POST": self._create_pull}),
            ("pulls/([0-9]+)", {"GET": self._get_pull, "PATCH": self._update_pull}),
            ("pulls/([0-9]+)/reviews", {"GET": self._list_reviews}),
            ("pulls/([0-9]+)/merge", {"PUT": self._merge_pull}),
            ("pulls/([0-9]+)/update-branch", {"PUT": self._update_branch}),
            ("actions/runs/([0-9]+)", {"GET": self._get_run}),
            ("actions/runs/([0-9]+)/jobs", {"GET": self._list_run_jobs}),
            ("actions/workflows/([^/]+)/runs", {"GET": self._list_workflow_runs}),
            ("actions/workflows/([^/]+)/dispatches", {"POST": self._dispatch}),
            ("rules/branches/main", {"GET": self._branch_rules}),
            (r"compare/main\.\.\.([0-9a-f]{40})", {"GET": self._compare}),
            ("commits/([0-9a-f]{40})/check-runs", {"GET": self._list_checks}),
            ("actions/policies", {"GET": self._list_policies}),
            ("actions/policies/([0-9]+)", {"GET": self._get_policy}),
            ("check-runs", {"POST": self._create_check}),
            ("check-runs/([0-9]+)", {"PATCH": self._update_check}),
            ("issues/([0-9]+)/events", {"GET": self._list_events}),
            ("issues/([0-9]+)/assignees", {"POST": self._add_assignees}),
            ("activity", {"GET": self._list_activity}),
            ("commits/([0-9a-f]{40})/status", {"GET": self._status}),
            ("tags", {"GET": self._list_tags}),
            ("git/ref/tags/([^/]+)", {"GET": self._get_tag_ref}),
            ("git/ref/heads/(.+)", {"GET": self._get_head_ref}),
            ("commits/([^/]+)", {"GET": self._get_commit}),
            (r"compare/([0-9a-f]{40})\.\.\.main", {"GET": self._compare_to_main}),
            (
                r"compare/([0-9a-f]{40})\.\.\.([0-9a-f]{40})",
                {"GET": self._compare_commits},
            ),
            ("contents/(.+)", {"GET": self._get_contents}),
            ("git/refs", {"POST": self._create_ref}),
            ("git/refs/heads/(.+)", {"PATCH": self._move_branch}),
            ("git/commits", {"POST": self._create_commit}),
            ("git/tags/([0-9a-f]{40})", {"GET": self._get_tag_object}),
            ("releases/tags/([^/]+)", {"GET": self._get_release}),
            ("releases", {"POST": self._create_release}),
            (
                "issues/([0-9]+)/dependencies/blocked_by",
                {"GET": self._list_blocked_by, "POST": self._add_blocked_by},
            ),
            (
                "issues/([0-9]+)/dependencies/blocked_by/([0-9]+)",
                {"DELETE": self._remove_blocked_by},
            ),
        ]

    # ── Helpers ──────────────────────────────────────────────────────────

    def _only(self, call: Call, *allowed: str) -> None:
        unknown = sorted(set(call.query) - {"per_page", "page", *allowed})
        if unknown:
            raise UnsupportedRoute(
                f"El doble no modela el parámetro {unknown} de {call.describe()}"
            )

    def _body(self, call: Call, *allowed: str) -> dict[str, Any]:
        body = call.body if call.body is not None else {}
        if not isinstance(body, dict):
            raise _Reply(400)
        unknown = sorted(set(body) - set(allowed))  # pyright: ignore[reportUnknownArgumentType]
        if unknown:
            raise UnsupportedRoute(
                f"El doble no modela el campo {unknown} de {call.describe()}"
            )
        return body  # pyright: ignore[reportUnknownVariableType]

    def _page(self, call: Call, items: list[dict[str, Any]]) -> Response:
        """One page of ``items`` and its ``Link`` header, as GitHub builds them."""
        try:
            per_page = min(max(int(call.query.get("per_page", "30")), 1), 100)
            page = max(int(call.query.get("page", "1")), 1)
        except ValueError:
            raise _Reply(422) from None
        pages = max(1, -(-len(items) // per_page))
        chosen = items[(page - 1) * per_page : page * per_page]
        links: list[str] = []
        if pages > 1:
            rest = call.path.removeprefix(f"repos/{self.repo}/")

            def url(number: int) -> str:
                query = {**call.query, "page": str(number)}
                return f"<{API}/repositories/{self.repo_id}/{rest}?{urlencode(query)}>"

            if page > 1:
                links.append(f'{url(page - 1)}; rel="prev"')
            if page < pages:
                links.append(f'{url(page + 1)}; rel="next"')
                links.append(f'{url(pages)}; rel="last"')
            if page > 1:
                links.append(f'{url(1)}; rel="first"')
        headers = {"Link": ", ".join(links)} if links else {}
        return Response(200, headers, copy.deepcopy(chosen))

    def _state(self, call: Call, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        state = call.query.get("state", "open")
        if state not in ("open", "closed", "all"):
            raise _Reply(422)
        return [item for item in items if state in ("all", item["state"])]

    def _has_label(self, name: str) -> bool:
        return any(label["name"].lower() == name.lower() for label in self.labels)

    def _label(self, name: str) -> dict[str, Any]:
        for label in self.labels:
            if label["name"].lower() == name.lower():
                return label
        raise _invalid("Label", "name")

    def _milestone(self, number: int | None) -> dict[str, Any] | None:
        if number is None:
            return None
        for milestone in self.milestones:
            if milestone["number"] == number:
                return milestone
        raise _invalid("Issue", "milestone")

    def _issue(self, number: int) -> dict[str, Any]:
        if number not in self.issues:
            raise _Reply(404)
        return self.issues[number]

    def _check_issue_lengths(self, body: Mapping[str, Any]) -> None:
        if _too_long(body.get("title"), ISSUE_TITLE_MAX):
            raise _invalid("Issue", "title")
        if _too_long(body.get("body"), ISSUE_BODY_MAX):
            raise _invalid("Issue", "body")

    def _created(self, item: dict[str, Any]) -> Response:
        return Response(201, {}, copy.deepcopy(item))

    # ── Routes ───────────────────────────────────────────────────────────

    def _list_labels(self, call: Call) -> Response:
        self._only(call)
        return self._page(call, self.labels)

    def _get_label(self, call: Call, name: str) -> Response:
        self._only(call)
        try:
            return Response(200, {}, copy.deepcopy(self._label(unquote(name))))
        except _Reply:
            raise _Reply(404) from None

    def _create_label(self, call: Call) -> Response:
        body = self._body(call, "name", "color", "description")
        name = body.get("name")
        if not isinstance(name, str) or not name.strip():
            raise _invalid("Label", "name", "missing_field")
        if _too_long(name, LABEL_NAME_MAX):
            raise _invalid("Label", "name")
        if _too_long(body.get("description"), LABEL_DESCRIPTION_MAX):
            raise _invalid("Label", "description")
        if any(label["name"].lower() == name.lower() for label in self.labels):
            raise _invalid("Label", "name", "already_exists")
        return self._created(
            self.add_label(
                name, body.get("color", "ededed"), body.get("description", "")
            )
        )

    def _list_milestones(self, call: Call) -> Response:
        self._only(call, "state")
        return self._page(call, self._state(call, self.milestones))

    def _create_milestone(self, call: Call) -> Response:
        body = self._body(call, "title", "state", "description")
        title = body.get("title")
        if not isinstance(title, str) or not title.strip():
            raise _invalid("Milestone", "title", "missing_field")
        if any(milestone["title"] == title for milestone in self.milestones):
            raise _invalid("Milestone", "title", "already_exists")
        state = body.get("state", "open")
        return self._created(
            self.add_milestone(
                title, state, body.get("description", ""), creator=self._writer()
            )
        )

    def _update_milestone(self, call: Call, number: str) -> Response:
        body = self._body(call, "title", "state", "description")
        found = [m for m in self.milestones if m["number"] == int(number)]
        if not found:
            raise _Reply(404)
        [milestone] = found
        for key in ("title", "state", "description"):
            if key in body:
                milestone[key] = body[key]
        return Response(200, {}, copy.deepcopy(milestone))

    def _list_issues(self, call: Call) -> Response:
        self._only(call, "state", "labels")
        issues = self._state(
            call, sorted(self.issues.values(), key=lambda i: -i["number"])
        )
        wanted = [
            name.lower() for name in call.query.get("labels", "").split(",") if name
        ]
        if wanted:
            issues = [
                issue
                for issue in issues
                if set(wanted) <= {label["name"].lower() for label in issue["labels"]}
            ]
        return self._page(call, issues)

    def _create_issue(self, call: Call) -> Response:
        body = self._body(call, "title", "body", "labels", "milestone", "assignees")
        title = body.get("title")
        if not isinstance(title, str) or not title.strip():
            raise _invalid("Issue", "title", "missing_field")
        self._check_issue_lengths(body)
        labels = body.get("labels", [])
        if not isinstance(labels, list) or not all(isinstance(n, str) for n in labels):  # pyright: ignore[reportUnknownVariableType]
            raise _invalid("Issue", "labels")
        for name in labels:  # pyright: ignore[reportUnknownVariableType]
            self._label(name)  # pyright: ignore[reportUnknownArgumentType]
        milestone = body.get("milestone")
        self._milestone(milestone)
        issue = self.add_issue(
            title,
            body.get("body") or "",
            labels,  # pyright: ignore[reportUnknownArgumentType]
            milestone=milestone,
            author=self._writer(),
        )
        for name in body.get("assignees", []):  # pyright: ignore[reportUnknownVariableType]
            if not self.ignore_assignees and name in self.assignable:
                issue["assignees"].append(user(str(name)))  # pyright: ignore[reportUnknownArgumentType]
        return self._created(issue)

    def _get_issue(self, call: Call, number: str) -> Response:
        self._only(call)
        issue = copy.deepcopy(self._issue(int(number)))
        if self.assignee_lag > 0 and issue["assignees"]:
            self.assignee_lag -= 1
            issue["assignees"] = issue["assignees"][:-1]
        return Response(200, {}, issue)

    def _get_repo(self, call: Call) -> Response:
        """``GET repos/{o}/{r}``: its name and its owner, with ``OWNER_ID`` (T-14)."""
        self._only(call)
        owner: dict[str, Any] = {
            "login": self.repo.split("/")[0],
            "type": self.owner_type,
            "id": OWNER_ID,
        }
        return Response(
            200,
            {},
            {"id": self.repo_id, "full_name": self.repo, "owner": owner},
        )

    def _list_events(self, call: Call, number: str) -> Response:
        self._only(call)
        self._issue(int(number))
        return self._page(call, self.events.get(int(number), []))

    def _list_activity(self, call: Call) -> Response:
        self._only(call, "ref")
        ref = call.query.get("ref", "")
        wanted = ref if ref.startswith("refs/") else f"refs/heads/{ref}"
        found = [a for a in self.activity if not ref or a["ref"] == wanted]
        found.sort(key=lambda a: (a["timestamp"], a["id"]), reverse=True)
        return self._page(call, found)

    def _add_assignees(self, call: Call, number: str) -> Response:
        self._only(call)
        body = self._body(call, "assignees")
        issue = self._issue(int(number))
        names = body.get("assignees")
        if not isinstance(names, list):
            raise _invalid("Issue", "assignees")
        for name in names:  # pyright: ignore[reportUnknownVariableType]
            if self.ignore_assignees or name not in self.assignable:
                continue
            if all(a["login"] != name for a in issue["assignees"]):
                issue["assignees"].append(user(str(name)))  # pyright: ignore[reportUnknownArgumentType]
        return self._created(issue)

    def _update_issue(self, call: Call, number: str) -> Response:
        issue = self._issue(int(number))
        body = self._body(call, "title", "body", "state", "labels", "milestone")
        if "title" in body and (
            not isinstance(body["title"], str) or not body["title"].strip()
        ):
            raise _invalid("Issue", "title")
        if body.get("state", "open") not in ("open", "closed"):
            raise _invalid("Issue", "state")
        self._check_issue_lengths(body)
        labels = (
            [self._label(name) for name in body.get("labels", [])]
            if "labels" in body
            else None
        )
        milestone = self._milestone(body["milestone"]) if "milestone" in body else None
        for key in ("title", "body", "state"):
            if key in body:
                issue[key] = body[key]
        if labels is not None:
            issue["labels"] = labels
        if "milestone" in body:
            issue["milestone"] = milestone
        return Response(200, {}, copy.deepcopy(issue))

    def _list_comments(self, call: Call, number: str) -> Response:
        self._only(call)
        self._issue(int(number))
        return self._page(call, self.comments.get(int(number), []))

    def _create_comment(self, call: Call, number: str) -> Response:
        body = self._body(call, "body")
        self._issue(int(number))
        text = body.get("body")
        if not isinstance(text, str) or not text.strip():
            raise _invalid("IssueComment", "body", "missing_field")
        if _too_long(text, ISSUE_BODY_MAX):
            raise _invalid("IssueComment", "body")
        comment = self.add_comment(int(number), text, author=self._writer())
        comment["created_at"] = comment["updated_at"] = self.now
        return self._created(comment)

    def _add_issue_labels(self, call: Call, number: str) -> Response:
        """Adds the labels; one that does not exist is created, as GitHub does."""
        body = self._body(call, "labels")
        issue = self._issue(int(number))
        names = body.get("labels")
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):  # pyright: ignore[reportUnknownVariableType]
            raise _invalid("Label", "labels")
        for name in names:  # pyright: ignore[reportUnknownVariableType]
            if not self._has_label(name):  # pyright: ignore[reportUnknownArgumentType]
                self.add_label(name)  # pyright: ignore[reportUnknownArgumentType]
            label = self._label(name)  # pyright: ignore[reportUnknownArgumentType]
            if all(old["name"] != label["name"] for old in issue["labels"]):
                issue["labels"].append(label)
        return Response(200, {}, copy.deepcopy(issue["labels"]))

    def _check_pull_lengths(self, body: Mapping[str, Any]) -> None:
        if "title" in body and (
            not isinstance(body["title"], str) or not body["title"].strip()
        ):
            raise _invalid("PullRequest", "title", "missing_field")
        if _too_long(body.get("title"), PULL_TITLE_MAX):
            raise _invalid("PullRequest", "title")
        if _too_long(body.get("body"), ISSUE_BODY_MAX):
            raise _invalid("PullRequest", "body")

    def _create_pull(self, call: Call) -> Response:
        body = self._body(call, "title", "head", "base", "body")
        if "title" not in body:
            raise _invalid("PullRequest", "title", "missing_field")
        self._check_pull_lengths(body)
        head = body.get("head")
        if not isinstance(head, str):
            raise _invalid("PullRequest", "head", "missing_field")
        owner, colon, branch = head.rpartition(":")
        if colon and owner.lower() != self.session.lower():
            raise _invalid("PullRequest", "head")
        sha = self.heads(branch)
        if sha is None:
            raise _invalid("PullRequest", "head")
        if body.get("base") != "main":
            raise _invalid("PullRequest", "base")
        for pull in self.pulls.values():
            if pull["state"] == "open" and pull["head"]["ref"] == branch:
                reply = _Reply(422)
                reply.response = Response(
                    422,
                    {},
                    {
                        "message": "Validation Failed",
                        "errors": [
                            {
                                "resource": "PullRequest",
                                "code": "custom",
                                "message": "A pull request already exists for "
                                f"{self.session}:{branch}.",
                            }
                        ],
                        "documentation_url": "https://docs.github.com/rest",
                        "status": "422",
                    },
                )
                raise reply
        pull = self.add_pull(
            branch,
            body.get("body") or "",
            title=body["title"],
            created_at=self.now,
            author=self._writer(),
            head_sha=sha,
        )
        return self._created(pull)

    def _update_pull(self, call: Call, number: str) -> Response:
        body = self._body(call, "title", "body")
        if int(number) not in self.pulls:
            raise _Reply(404)
        self._check_pull_lengths(body)
        pull = self.pulls[int(number)]
        for key in ("title", "body"):
            if key in body:
                pull[key] = body[key]
                self.issues[int(number)][key] = body[key]
        return Response(200, {}, copy.deepcopy(pull))

    def _refresh_heads(self) -> None:
        """The head of an open pull request follows its branch."""
        for pull in self.pulls.values():
            head = self.heads(pull["head"]["ref"])
            if pull["state"] == "open" and head is not None:
                pull["head"]["sha"] = head

    def _list_pulls(self, call: Call) -> Response:
        """``head=dueño:rama`` filters; a ``head`` without owner is ignored (T-22)."""
        self._only(call, "state", "head")
        self._refresh_heads()
        pulls = self._state(
            call, sorted(self.pulls.values(), key=lambda p: -p["number"])
        )
        owner, colon, branch = call.query.get("head", "").partition(":")
        if colon:
            # ``label`` survives a deleted fork, whose ``repo`` is null
            wanted = f"{owner.lower()}:{branch}"
            pulls = [p for p in pulls if p["head"]["label"].lower() == wanted]
        # GitHub's list has no ``merged``, only the single-pull answer has (T-23).
        return self._page(
            call, [{k: v for k, v in p.items() if k != "merged"} for p in pulls]
        )

    def _get_pull(self, call: Call, number: str) -> Response:
        self._only(call)
        self._refresh_heads()
        if int(number) not in self.pulls:
            raise _Reply(404)
        pull = copy.deepcopy(self.pulls[int(number)])
        if pull["merged"] and self.stale_reads > 0:
            self.stale_reads -= 1
            pull |= {"state": "open", "merged": False, "merged_at": None}
            pull["merge_commit_sha"] = f"{pull['number']:039x}e"
        return Response(200, {}, pull)

    def _merge_pull(self, call: Call, number: str) -> Response:
        self._only(call)
        body = self._body(call, "commit_title", "commit_message", "sha", "merge_method")
        self._refresh_heads()
        pull = self.pulls.get(int(number))
        if pull is None:
            raise _Reply(404)
        if pull["state"] != "open" or pull["draft"]:
            raise _Reply(405)
        if body.get("merge_method") != "squash":
            raise _Reply(405)
        if body.get("sha") not in (None, pull["head"]["sha"]):
            raise _Reply(409)
        sha = self.on_merge(pull, body)
        pull |= {
            "state": "closed",
            "merged": True,
            "merged_at": "2026-01-02T05:06:07Z",
            "closed_at": "2026-01-02T05:06:07Z",
            "merge_commit_sha": sha,
        }
        self.issues[int(number)]["state"] = "closed"
        answer = {"sha": sha, "merged": True, "message": "merged"}
        return Response(200, {}, answer)

    def _get_run(self, call: Call, ident: str) -> Response:
        """``GET actions/runs/{id}`` with its ``status`` (``runs``)."""
        self._only(call)
        status = self.runs.get(int(ident))
        if status is None:
            raise _Reply(404)
        conclusion = "success" if status == "completed" else None
        data = {"id": int(ident), "status": status, "conclusion": conclusion}
        return Response(200, {}, data)

    def _list_workflow_runs(self, call: Call, name: str) -> Response:
        """``GET actions/workflows/{file}/runs`` with ``created`` (T-11) and
        ``head_sha`` (T-13), from GitHub's documentation («List workflow runs for a
        workflow»): an object with ``total_count`` and ``workflow_runs``."""
        self._only(call, "created", "head_sha")
        if name not in self.workflow_runs:
            raise _Reply(404)
        runs = self.workflow_runs[name]
        head = call.query.get("head_sha")
        if head is not None:
            runs = [r for r in runs if r.get("head_sha") == head]
        created = call.query.get("created")
        if created is not None:
            if not re.fullmatch(r">=[0-9]{4}-[0-9]{2}-[0-9]{2}", created):
                raise _Reply(422)
            since = created.removeprefix(">=")
            runs = [r for r in runs if str(r.get("created_at", ""))[:10] >= since]
        page = self._page(call, runs)
        data = {"total_count": len(runs) + self.runs_hidden, "workflow_runs": page.data}
        return Response(200, {}, data)

    def _list_run_jobs(self, call: Call, ident: str) -> Response:
        """``GET actions/runs/{id}/jobs`` with ``filter`` (T-11): ``all`` gives
        the jobs of every attempt; ``latest``, those of the last one."""
        self._only(call, "filter")
        number = int(ident)
        if number not in self.run_jobs:
            raise _Reply(404)
        jobs = self.run_jobs[number]
        if call.query.get("filter", "latest") == "latest":
            last = max((j.get("run_attempt", 1) for j in jobs), default=1)
            jobs = [j for j in jobs if j.get("run_attempt", 1) == last]
        elif call.query.get("filter") != "all":
            raise _Reply(422)
        page = self._page(call, jobs)
        return Response(200, {}, {"total_count": len(jobs), "jobs": page.data})

    def _update_branch(self, call: Call, number: str) -> Response:
        """``PUT pulls/{n}/update-branch`` (T-10, GitHub's documentation).

        A ``expected_head_sha`` that is not the head is a 422; so is a closed
        pull request. ``update_refusal`` names a refusal of
        :data:`UPDATE_REFUSALS` (a conflict also makes ``mergeable`` false).
        Otherwise ``on_update`` gives the new head (a merge of ``main``) and the
        answer is a 202, as documented.
        """
        self._only(call)
        body = self._body(call, "expected_head_sha")
        pull = self.pulls.get(int(number))
        if pull is None:
            raise _Reply(404)
        if pull["state"] != "open":
            raise _message_reply(422, "Pull request is closed")
        if body.get("expected_head_sha") not in (None, pull["head"]["sha"]):
            raise _message_reply(
                422, "expected head sha didn't match current head ref."
            )
        if self.update_refusal is not None:
            status, message = UPDATE_REFUSALS[self.update_refusal]
            if self.update_refusal == "conflicto":
                pull["mergeable"] = False
            raise _message_reply(status, message)
        new = self.on_update(pull)
        pull["head"]["sha"] = new
        answer = {
            "message": "Updating pull request branch.",
            "url": f"https://github.com/{self.repo}/pull/{number}",
        }
        return Response(202, {}, answer)

    def _dispatch(self, call: Call, workflow: str) -> Response:
        """``workflow_dispatch``: 204 with no body (version 2022-11-28) or, with
        ``dispatch_status = 200``, the run's details as in 2026-03-10 (T-19)."""
        body = self._body(call, "ref", "inputs")
        if not isinstance(body.get("ref"), str):
            raise _invalid("Workflow", "ref", "missing_field")
        if self.dispatch_status >= 400:
            raise _Reply(self.dispatch_status)
        self.dispatches.append((workflow, dict(body)))
        if self.dispatch_status == 200:
            return Response(200, {}, {"workflow_run_id": 4242, "run_url": "x"})
        return Response(204, {}, None)

    def _branch_rules(self, call: Call) -> Response:
        self._only(call)
        checks = [
            {"context": name} if isinstance(name, str) else dict(name)
            for name in self.required_checks
        ]
        rule = {
            "type": "required_status_checks",
            "parameters": {
                "strict_required_status_checks_policy": True,
                "required_status_checks": checks,
            },
        }
        return self._page(call, [{"type": "deletion"}, *([rule] if checks else [])])

    def _compare(self, call: Call, sha: str) -> Response:
        self._only(call)
        return Response(200, {}, {"behind_by": self.behind_by, "ahead_by": 1})

    def add_policy(
        self,
        name: str = "pull-request-target",
        *,
        include: list[str] | None = None,
        exclude: list[str] | None = None,
        events: list[str] | None = None,
        enforcement: str = "active",
        rules: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Add an Actions policy of the repository (T-08), as GitHub gives it.

        By default, the one of T-08-D18 widened by T-09: active, only
        ``revisar.yml`` and ``politica.yml`` and only ``pull_request_target``.
        ``rules`` replaces the rule of ``events``.
        """
        ident = next(self._ids)
        policy: dict[str, Any] = {
            "id": ident,
            "name": name,
            "target": "actions",
            "source_type": "Repository",
            "source": self.repo,
            "enforcement": enforcement,
            "conditions": {
                "workflow_path": {
                    "exclude": list(exclude or []),
                    "include": list(
                        [
                            ".github/workflows/revisar.yml",
                            ".github/workflows/politica.yml",
                        ]
                        if include is None
                        else include
                    ),
                }
            },
            "rules": rules
            if rules is not None
            else [
                {
                    "type": "restrict_action_events",
                    "parameters": {
                        "allowed_events": list(
                            ["pull_request_target"] if events is None else events
                        )
                    },
                }
            ],
            "_links": {
                "self": {"href": f"{API}/repos/{self.repo}/actions/policies/{ident}"}
            },
        }
        self.actions_policies.append(policy)
        return policy

    def _list_policies(self, call: Call) -> Response:
        """The list has no conditions nor rules, as on GitHub (T-08)."""
        self._only(call, "has_parents")
        short = [
            {k: v for k, v in p.items() if k not in ("conditions", "rules")}
            for p in self.actions_policies
        ]
        page = self._page(call, short)
        data = {"total_count": len(short), "policies": page.data}
        return Response(200, page.headers, data)

    def _get_policy(self, call: Call, ident: str) -> Response:
        for policy in self.actions_policies:
            if str(policy["id"]) == ident:
                return Response(200, {}, copy.deepcopy(policy))
        raise _Reply(404)

    def _list_checks(self, call: Call, sha: str) -> Response:
        """The runs of a commit: the latest of each name and App, or ``filter=all``.

        ``filter=latest`` is GitHub's default; ``check_name`` and ``app_id``
        narrow the list.
        """
        self._only(call, "check_name", "app_id", "filter")
        wanted = call.query.get("check_name")
        app_id = call.query.get("app_id")
        which = call.query.get("filter", "latest")
        if which not in ("latest", "all"):
            raise _Reply(422)
        found = [
            check
            for check in self.check_runs
            if check["head_sha"] in ("*", sha)
            and wanted in (None, check["name"])
            and app_id in (None, str((check.get("app") or {}).get("id")))
        ]
        if which == "all":
            runs = found
        else:
            latest = {
                (check["name"], (check.get("app") or {}).get("id")): check
                for check in found
            }
            runs = list(latest.values())
        page = self._page(call, runs)
        data = {"total_count": len(runs), "check_runs": page.data}
        return Response(200, page.headers, data)

    def _create_check(self, call: Call) -> Response:
        """``POST check-runs``: only an App creates them (GitHub's documentation).

        ``name``, ``head_sha`` and, in ``output``, ``title`` and ``summary`` are
        required, as documented; ``summary`` over 65535 characters is a 422. A
        ``conclusion`` makes it ``completed``. The 403 for a writer that is not
        an App's bot is an assumption: the documentation only gives the 201.
        """
        self._only(call)
        body = self._body(
            call,
            "name",
            "head_sha",
            "status",
            "conclusion",
            "external_id",
            "details_url",
            "output",
            "completed_at",
            "started_at",
        )
        app = _performed_via(self._writer())
        if app is None:
            raise _Reply(403)
        for field_name in ("name", "head_sha"):
            if not isinstance(body.get(field_name), str) or not body[field_name]:
                raise _invalid("CheckRun", field_name, "missing_field")
        if not re.fullmatch(r"[0-9a-f]{40}", body["head_sha"]):
            raise _invalid("CheckRun", "head_sha")
        output = body.get("output")
        if output is not None:
            if not isinstance(output, dict) or set(output) - {
                "title",
                "summary",
                "text",
            }:  # pyright: ignore[reportUnknownArgumentType]
                raise UnsupportedRoute(f"El doble no modela ese output: {output!r}")
            for field_name in ("title", "summary"):
                if not isinstance(output.get(field_name), str):  # pyright: ignore[reportUnknownMemberType]
                    raise _invalid("CheckRun", f"output.{field_name}", "missing_field")
            if _too_long(output.get("summary"), CHECK_SUMMARY_MAX):  # pyright: ignore[reportUnknownMemberType]
                raise _invalid("CheckRun", "output.summary")
        conclusion = body.get("conclusion")
        if conclusion is not None and conclusion not in CHECK_CONCLUSIONS:
            raise _invalid("CheckRun", "conclusion")
        check = self.add_check(
            body["name"],
            conclusion,
            sha=body["head_sha"],
            app=app,
            external_id=body.get("external_id"),
        )
        check["output"] = copy.deepcopy(output)
        check["details_url"] = body.get("details_url")
        return self._created(check)

    def _update_check(self, call: Call, ident: str) -> Response:
        """``PATCH check-runs/{id}``: the App that created it changes it."""
        self._only(call)
        body = self._body(call, "status", "conclusion", "output", "completed_at")
        check = next((c for c in self.check_runs if c["id"] == int(ident)), None)
        if check is None:
            raise _Reply(404)
        writer = _performed_via(self._writer())
        if writer is None or writer["id"] != (check.get("app") or {}).get("id"):
            raise _Reply(403)
        conclusion = body.get("conclusion")
        if conclusion is not None:
            if conclusion not in CHECK_CONCLUSIONS:
                raise _invalid("CheckRun", "conclusion")
            check |= {"status": "completed", "conclusion": conclusion}
        if "output" in body:
            check["output"] = copy.deepcopy(body["output"])
        return Response(200, {}, copy.deepcopy(check))

    def _status(self, call: Call, sha: str) -> Response:
        self._only(call)
        found = [s for s in self.statuses if s["sha"] in ("*", sha)]
        shown = [{"context": s["context"], "state": s["state"]} for s in found]
        page = self._page(call, shown)
        data = {"total_count": len(shown), "statuses": page.data}
        return Response(200, page.headers, data)

    def _commit_of(self, tag: Mapping[str, str]) -> str:
        return self.tag_objects[tag["sha"]] if tag["type"] == "tag" else tag["sha"]

    def _list_tags(self, call: Call) -> Response:
        self._only(call)
        return self._page(
            call,
            [
                {"name": name, "commit": {"sha": self._commit_of(tag)}}
                for name, tag in self.tags.items()
            ],
        )

    def _get_tag_ref(self, call: Call, name: str) -> Response:
        self._only(call)
        tag = self.tags.get(unquote(name))
        if tag is None:
            raise _Reply(404)
        return Response(
            200, {}, {"ref": f"refs/tags/{unquote(name)}", "object": dict(tag)}
        )

    def _compare_commits(self, call: Call, base: str, head: str) -> Response:
        self._only(call)
        found = self.compares.get((base, head))
        if found is None:
            raise _Reply(404)
        if isinstance(found, int):
            raise _Reply(found)
        return Response(200, {}, {"status": found})

    def _get_head_ref(self, call: Call, name: str) -> Response:
        self._only(call)
        if self.head_ref_status is not None:
            raise _Reply(self.head_ref_status)
        sha = self.heads(unquote(name))
        if sha is None:
            raise _Reply(404)
        ref = f"refs/heads/{unquote(name)}"
        return Response(200, {}, {"ref": ref, "object": {"type": "commit", "sha": sha}})

    def _get_commit(self, call: Call, ref: str) -> Response:
        """A commit by branch, tag or SHA; GitHub gives 422 for an unknown one."""
        self._only(call)
        sha = self.commits.get(unquote(ref))
        if sha is None:
            raise _Reply(422)
        return Response(200, {}, {"sha": sha, "commit": {"message": "x"}})

    def _compare_to_main(self, call: Call, sha: str) -> Response:
        self._only(call)
        if sha not in self.commits:
            raise _Reply(404)
        status = "ahead" if sha in self.main_history else "diverged"
        return Response(200, {}, {"status": status})

    def _get_contents(self, call: Call, path: str) -> Response:
        """A file (base64, like GitHub) or a folder, at the ``ref`` of the query."""
        self._only(call, "ref")
        found = self.repo_files.get((call.query.get("ref", "main"), unquote(path)))
        if found is None:
            raise _Reply(404)
        if isinstance(found, list):
            return Response(
                200,
                {},
                [
                    {"name": name, "type": "file", "path": f"{path}/{name}"}
                    for name in found
                ],
            )
        encoded = base64.b64encode(found).decode("ascii")
        wrapped = "\n".join(encoded[i : i + 60] for i in range(0, len(encoded), 60))
        return Response(
            200, {}, {"type": "file", "encoding": "base64", "content": wrapped + "\n"}
        )

    def _get_tag_object(self, call: Call, sha: str) -> Response:
        self._only(call)
        if sha not in self.tag_objects:
            raise _Reply(404)
        commit = {"type": "commit", "sha": self.tag_objects[sha]}
        return Response(200, {}, {"sha": sha, "object": commit})

    def _create_ref(self, call: Call) -> Response:
        body = self._body(call, "ref", "sha")
        ref, sha = str(body.get("ref")), str(body.get("sha"))
        if not ref.startswith("refs/tags/") or not re.fullmatch("[0-9a-f]{40}", sha):
            raise UnsupportedRoute(f"El doble solo crea etiquetas, no {body}")
        name = ref.removeprefix("refs/tags/")
        if name in self.tags:
            raise _Reply(422)
        self.add_tag(name, sha)
        return self._created({"ref": ref, "object": dict(self.tags[name])})

    def _create_commit(self, call: Call) -> Response:
        """``POST git/commits``: a commit object, kept in ``git_commits`` (#193)."""
        body = self._body(call, "message", "tree", "parents")
        sha = f"{next(self._ids):040x}"
        self.git_commits[sha] = copy.deepcopy(body)
        return self._created({"sha": sha, **body})

    def _move_branch(self, call: Call, branch: str) -> Response:
        """``PATCH git/refs/heads/{branch}``: the head of its open pull request.

        Without ``force`` (or with it false) only a fast-forward: a commit of
        ``git_commits`` whose first parent is the head now; else 422.
        """
        body = self._body(call, "sha", "force")
        sha = str(body.get("sha"))
        pulls = [
            pull
            for pull in self.pulls.values()
            if pull["state"] == "open" and pull["head"]["ref"] == unquote(branch)
        ]
        if not pulls:
            raise _Reply(422)
        parents = self.git_commits.get(sha, {}).get("parents", [])
        if not body.get("force") and parents[:1] != [pulls[0]["head"]["sha"]]:
            raise _Reply(422)
        for pull in pulls:
            pull["head"]["sha"] = sha
        return Response(
            200, {}, {"ref": f"refs/heads/{branch}", "object": {"sha": sha}}
        )

    def _get_release(self, call: Call, name: str) -> Response:
        self._only(call)
        for release in self.releases:
            if release["tag_name"] == unquote(name):
                return Response(200, {}, copy.deepcopy(release))
        raise _Reply(404)

    def _create_release(self, call: Call) -> Response:
        body = self._body(call, "tag_name", "name", "body", "target_commitish")
        tag = str(body.get("tag_name"))
        if any(release["tag_name"] == tag for release in self.releases):
            raise _invalid("Release", "tag_name", "already_exists")
        if tag not in self.tags:
            self.add_tag(tag, str(body.get("target_commitish") or MAIN_SHA))
        release = {
            **body,
            "id": next(self._ids),
            "html_url": f"https://github.com/{self.repo}/releases/tag/{tag}",
        }
        self.releases.append(release)
        return self._created(release)

    def _remove_issue_label(self, call: Call, number: str, name: str) -> Response:
        """Answers 200 with the labels that remain; 404 if the issue lacks the label."""
        self._only(call)
        issue = self._issue(int(number))
        wanted = unquote(name).lower()
        kept = [label for label in issue["labels"] if label["name"].lower() != wanted]
        if len(kept) == len(issue["labels"]):
            raise _Reply(404)
        issue["labels"] = kept
        return Response(200, {}, copy.deepcopy(kept))

    def _list_reviews(self, call: Call, number: str) -> Response:
        self._only(call)
        if int(number) not in self.pulls:
            raise _Reply(404)
        return self._page(call, self.reviews.get(int(number), []))

    def _by_id(self, ident: Any) -> int:
        for number, issue in self.issues.items():
            if issue["id"] == ident:
                return number
        raise _Reply(404)

    def _list_blocked_by(self, call: Call, number: str) -> Response:
        self._only(call)
        self._issue(int(number))
        blocking = [self.issues[n] for n in self.blocked_by.get(int(number), [])]
        blocking += self.foreign_blocked_by.get(int(number), [])
        return self._page(call, blocking)

    def _add_blocked_by(self, call: Call, number: str) -> Response:
        blocked = int(number)
        self._issue(blocked)
        body = self._body(call, "issue_id")
        ident = body.get("issue_id")
        if not isinstance(ident, int) or isinstance(ident, bool):
            raise _invalid("IssueDependency", "issue_id")
        blocking = self._by_id(ident)
        if blocking == blocked:
            raise _dependency_error(
                "Target issue cannot be the same as the source issue"
            )
        if blocking in self.blocked_by.get(blocked, []):
            raise _dependency_error("Target issue has already been taken")
        self.blocked_by.setdefault(blocked, []).append(blocking)
        # GitHub answers with the blocked issue, not the blocking one (T-08).
        return self._created(self.issues[blocked])

    def _remove_blocked_by(self, call: Call, number: str, ident: str) -> Response:
        blocked = int(number)
        self._issue(blocked)
        foreign = self.foreign_blocked_by.get(blocked, [])
        match = [issue for issue in foreign if issue["id"] == int(ident)]
        if match:
            foreign.remove(match[0])
        else:
            blocking = self._by_id(int(ident))
            if blocking not in self.blocked_by.get(blocked, []):
                raise _Reply(404)
            self.blocked_by[blocked].remove(blocking)
        return Response(200, {}, copy.deepcopy(self.issues[blocked]))
