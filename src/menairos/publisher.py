"""``menairos publicar``: what a model session produced, written to GitHub (1.5).

The session has no write token: it leaves its branch (``rama.bundle``) and
``salida.json`` in a folder, and this order, with the App's token, checks them
against **the workflow's inputs** and publishes them. Nothing of the files is
trusted beyond what is checked here.

1. **Inputs** (exit code 2 and nothing written if they do not hold): their
   formats, and the issue carries the mark of ``spec publicar`` for that task
   and milestone, by a trusted author. With the closing identity (``--tarea
   cierre``: ``cerrar``, or ``revisar`` and ``corregir`` of the closing pull
   request), the issue is the milestone's tracking issue, with its mark
   (:mod:`menairos.tracking`), and the branch is ``closing_branch`` (R-03, R-25).
2. **``salida.json``**: the contract of T-04, and ``issue``, ``tarea``, ``papel``
   and ``intento`` equal to the inputs, and ``revision.sha`` equal to
   ``--revisada``, the head the workflow fetched (T-08). Missing, unreadable,
   invalid or from another run: a fixed failure comment, and exit code 1.
3. **What goes up** (the table of 1.5). ``pr-listo`` of ``implementar``: a bundle
   with one ref, the task's branch, whose tip has the expected ``main`` (in the
   history of ``origin/main``) and at least one commit of its own; if the branch
   is already on GitHub, only with that same tip (a repetition),
   or with the branch an escalation saved (#212, below) or a fast forward of it
   that the tip contains. ``pr-listo`` of
   ``corregir``: an open pull request of the branch, and the bundle is a fast
   forward of the head the session started from (``--cabeza``), with at least one
   commit; GitHub's branch is still that head, or already the new one. ``fallo``
   and ``plan-rechazado``: no code, bundle or not. ``escalado`` of
   ``implementar`` **saves the branch** (#212): the same checks as ``pr-listo``,
   with no pull request, except that a tip with the saved branch
   (:func:`menairos.escalation.saved`) and without the expected ``main`` is
   enough (a second escalation before bringing ``main`` in). Saving it never
   stops the escalation: whatever does not fit only changes the fixed line of
   the escalation comment (:func:`menairos.app_comments.saved_line`), and is
   never a failed attempt. If the escalation of this run is already published,
   the branch is not touched: the comment says what happened. Other
   ``escalado``: no code. ``revisado`` of
   ``revisar``: no bundle at all; the review comment goes in the pull request
   and the check ``revision`` at the reviewed ``sha``, only if the pull
   request's head is still that ``sha`` (if not, or with no open pull request,
   only the metrics). Only a pull
   request by a trusted author (the owner or the App) is the branch's: one by
   anybody else on the branch is ``pr-ajeno``. Whatever does not fit, or a push
   GitHub refuses, is a failed attempt: the failure comment only. After a push
   that GitHub refused or that git could not finish, the branch is read again:
   if it is already at the tip that was going up, it went up.
   **The closing branch** (T-16) writes only the report and the tasks of the
   correction of its milestone (and ``menairos.toml``, in a correction), checked
   commit by commit (``ruta-no-permitida``). With ``cerrar``, the captures the
   workflow left in ``capturas/`` go up in a commit of the publisher on the
   session's branch: only the ones that hold every rule of
   :mod:`menairos.captures` and that the report shows; the pull request lists
   the rest. A capture that does not hold never stops the delivery.
4. **Writes, in this order**, each one skipped if it is done already: the push
   (never forced), the pull request (created or updated), or the review comment
   and the check; the comments with their mark (:mod:`menairos.app_comments`),
   each thread with its own; and, last, the labels:
   ``necesita-pedro`` with ``escalado``, and ``en-curso`` taken off with
   ``pr-listo`` and ``escalado``.

**The metrics comment goes out whatever happens** (T-15), with no data if the
session left none, with the soft guardrails reached and the tools ``dontAsk``
refused (:mod:`menairos.session_facts`, :mod:`menairos.guardrails`): they
record and change nothing else. In a failed attempt, a fixed line also says how
many writes (``Edit`` and ``Write``) were refused (#209). A session that died
on arrival also gets a notice in the milestone's tracking issue.

**The result of the run** (milestone 2, T-01). A role that has to deliver a pull
request (:data:`DELIVERS`) leaves the job of the session green even if its step
failed: ``corte`` of ``metricas.json`` says what cut it, and this order, which is
the one that knows whether the task was delivered, gives the exit code. It is
delivered when the pull request was opened or updated: 0, with a warning if the
session was cut. If not, 1 with ``fallo`` or with a session that was cut;
``escalado`` and ``plan-rechazado`` of a session that ended on its own are 0.

It never merges: its client has no ``allow_merge``. What it prints holds no free
text of the model (only ``resultado``, an enum of the schema): a line that starts
with ``::`` is an order to the runner. A ``corregir`` never opens a pull
request: if its own closes while publishing, it stops (:class:`Stopped`).
"""

import re
import tempfile
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from menairos import app_comments as ac
from menairos import (
    captures,
    closing_captures,
    guardrails,
    labels,
    menairos_ref,
    notices,
    quota,
    session_facts,
    task_files,
)
from menairos import escalation as esc
from menairos.closing_names import closing_branch
from menairos.environment import core
from menairos.environment.github_apps import APP_BOT_ID, APP_NAME
from menairos.github import GitHub, GitHubError
from menairos.milestone_metrics import read_figures
from menairos.milestone_report import REPORT_NAME
from menairos.pr_diff import REVIEW_CHECK, app_review_checks
from menairos.publisher_git import GitFailure, Workspace
from menairos.safe_read import NotReadable
from menairos.schemas import apply_defaults, load_text, validate
from menairos.session_output import (
    CLOSING_TASK,
    SIZE_MAX,
    UnreadableOutput,
    check_output,
    read_output,
)
from menairos.spec_validation import CONFIG_FILE, SPECS_DIR, UsageError
from menairos.synchronization import is_branch_name
from menairos.task_context import is_app, is_trusted
from menairos.task_issues import find_markers, normalize_body
from menairos.tracking import find as find_tracking
from menairos.tracking import is_tracking

OUTPUT_FILE = "salida.json"
BUNDLE_FILE = "rama.bundle"
REFUSED_FILE = "rama-rechazada"
"""Left empty by ``menairos sesion bundle`` when it refuses the branch (#212):
without a bundle, it tells «it had commits that could not go up» from «there
were none». It only changes the text of an escalation's line, never what goes
up."""
ROLES = ("implementar", "corregir", "revisar", "cerrar")
"""The roles of a session."""
DELIVERS = ("implementar", "corregir", "cerrar")
"""The roles whose session has to leave a pull request (``sesion.yml`` too)."""
NEEDS_PEDRO = "necesita-pedro"
WRITE_INTERVAL = 1.0

DONE, UNCHANGED, FAILED = "hecho", "sin cambios", "fallo"
CAPTURES_DIR = "capturas"
"""The folder of the artifact with the captures of a closing (T-16)."""
IDENTITY = (
    f"{APP_NAME}[bot]",
    f"{APP_BOT_ID}+{APP_NAME}[bot]@users.noreply.github.com",
)
"""The author of the publisher's own commit: the App's bot."""
_CUT_REASONS = frozenset({"sin-salida", "salida-ilegible", "salida-invalida"})
"""The rejections that a session cut by the quota (T-16) or that never started
(T-15) can cause: its ``salida.json`` is missing, truncated or incomplete."""
_SESSION_KINDS = ("sesion", "metricas", "fallo")
"""The marks that stand for a session of the task, when a session role wrote
them: ``escalado`` is also written by the repaso and the merge job."""

_GONE = "000000"
"""The mode git gives a path that a commit removes."""
_REPO = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+")
_SHA = re.compile(r"[0-9a-f]{40}")
_EXTERNAL = re.compile(r"([1-9][0-9]*)\.([1-9][0-9]*)\.[0-9a-f]{16}")
"""``external_id`` of the App's check: run, attempt and digest of the file."""
_TASK = re.compile(r"T-(?:[0-9]{2}|[1-9][0-9]{2})")
_DECISIONS = re.compile(rf"{re.escape(SPECS_DIR)}/hito-[0-9]+/decisiones/[^/]+\.ya?ml")
"""A decisions file of any milestone and task (T-14: all of them are checked)."""
_IDENTITY = (
    ("issue", "issue"),
    ("tarea", "task"),
    ("papel", "role"),
    ("intento", "attempt"),
)


@dataclass(frozen=True)
class Inputs:
    """The workflow's inputs: the reference for everything in the artifact."""

    repo: str
    issue: int
    task: str
    role: str
    attempt: int
    milestone: int
    main: str
    run: int
    artifact: Path
    head: str | None = None
    reviewed: str | None = None

    def check(self) -> None:
        """Raise :class:`UsageError` if an input is not well formed."""
        problems: list[str] = []
        if not _REPO.fullmatch(self.repo):
            problems.append(f"--repo «{self.repo}» no es dueño/repo")
        for name, value, low in (
            ("--issue", self.issue, 1),
            ("--intento", self.attempt, 1),
            ("--hito", self.milestone, 0),
            ("--ejecucion", self.run, 1),
        ):
            if value < low:
                problems.append(f"{name} tiene que ser {low} o más")
        if not _TASK.fullmatch(self.task) and self.task != CLOSING_TASK:
            problems.append(
                f"--tarea «{self.task}» no es el id de una tarea (T-05) ni "
                f"«{CLOSING_TASK}»"
            )
        elif self.role == "cerrar" and self.task != CLOSING_TASK:
            problems.append(f"--papel cerrar va con --tarea {CLOSING_TASK}")
        elif self.role == "implementar" and self.task == CLOSING_TASK:
            problems.append(f"--tarea {CLOSING_TASK} no va con --papel implementar")
        if self.role not in ROLES:
            problems.append(f"--papel «{self.role}» no es {', '.join(ROLES)}")
        if not _SHA.fullmatch(self.main):
            problems.append("--main tiene que ser un commit (40 cifras hexadecimales)")
        if self.role == "corregir" and self.head is None:
            problems.append(
                "--cabeza (la cabeza del PR de la que partió) es obligatoria"
            )
        elif self.head is not None and not _SHA.fullmatch(self.head):
            problems.append(
                "--cabeza tiene que ser un commit (40 cifras hexadecimales)"
            )
        if self.role != "corregir" and self.head is not None:
            problems.append("--cabeza solo va con --papel corregir")
        if self.role == "revisar" and self.reviewed is None:
            problems.append(
                "--revisada (la cabeza que el workflow sacó para la sesión) es "
                "obligatoria"
            )
        elif self.reviewed is not None and not _SHA.fullmatch(self.reviewed):
            problems.append(
                "--revisada tiene que ser un commit (40 cifras hexadecimales)"
            )
        if self.role != "revisar" and self.reviewed is not None:
            problems.append("--revisada solo va con --papel revisar")
        if problems:
            raise UsageError("; ".join(problems))

    @property
    def closing(self) -> bool:
        """Whether the inputs carry the closing identity (``--tarea cierre``)."""
        return self.task == CLOSING_TASK

    @property
    def run_url(self) -> str:
        return f"https://github.com/{self.repo}/actions/runs/{self.run}"


@dataclass
class Publication:
    """What ``publicar`` did: its exit code, the reason of a failure and its steps.

    No message holds free text of the model: only codes, numbers, commits, the
    branch of the tasks file and ``resultado``, an enum of the schema.
    """

    code: int = 0
    reason: str | None = None
    branch: str | None = None
    delivered: bool | None = None
    """Whether the task's pull request was opened or updated; ``None`` in a
    review, which delivers none."""
    warnings: list[str] = field(default_factory=list[str])
    """Codes of :data:`menairos.app_comments.WARNINGS` of a delivered task."""
    steps: list[dict[str, str]] = field(default_factory=list[dict[str, str]])

    def step(self, name: str, state: str, message: str) -> None:
        self.steps.append({"paso": name, "estado": state, "mensaje": message})


class Stopped(Exception):
    """GitHub changed while publishing; nothing more is written (exit code 2)."""


class _Rejected(Exception):
    """The artifact does not fit: the attempt failed for ``reason``."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def publish(
    inputs: Inputs,
    *,
    client: GitHub | None = None,
    system: core.System | None = None,
    now: Callable[[], datetime] | None = None,
) -> Publication:
    """Publish the artifact of a session; see the module.

    Raises :class:`UsageError` (exit code 2) if the inputs do not hold,
    :class:`GitHubError` or :class:`GitFailure` if GitHub or git fail.
    """
    inputs.check()
    publisher = _Publisher(
        inputs,
        client or GitHub(write_interval=WRITE_INTERVAL),
        system or core.default_system(),
        now or _utc_now,
    )
    publisher.run()
    return publisher.out


class _Publisher:
    def __init__(
        self,
        inputs: Inputs,
        client: GitHub,
        system: core.System,
        now: Callable[[], datetime],
    ) -> None:
        self.inputs = inputs
        self.client = client
        self.system = system
        self.now = now
        self.out = Publication()
        self.owner = inputs.repo.split("/")[0]
        self.issue_path = f"repos/{inputs.repo}/issues/{inputs.issue}"
        self.digest = ac.output_digest(b"")
        self._threads: dict[int, set[ac.Mark]] = {}
        self._listed: dict[int, list[Any]] = {}
        self._pushed = False
        self.facts: session_facts.Facts | None = None
        self._refused: list[captures.Rejected] = []
        """The captures of the closing that did not go up, for its pull request."""

    def run(self) -> None:
        self._check_issue()
        # The workflow wrote it, outside the sandbox, from the execution file
        # (T-16): the session ran out of the plan's quota.
        quota_window = quota.read_flag(self.inputs.artifact)
        self.facts = session_facts.read(self.inputs.artifact)
        output: dict[str, Any] | None = None
        try:
            output = self._read_output()
            if output["resultado"] == "pr-listo":
                with tempfile.TemporaryDirectory(prefix="menairos-publicar-") as tmp:
                    self._push(output["resultado"], Path(tmp))
                self._pull(output["pr"])
                self._delivered()
            elif output["resultado"] == "revisado":
                with tempfile.TemporaryDirectory(prefix="menairos-publicar-") as tmp:
                    self._review(output["revision"], Path(tmp))
        except _Rejected as rejected:
            # Only a session that left no usable file is cut by the quota; the
            # other rejections (a foreign branch, a decision…) keep their reason.
            cut = rejected.reason in _CUT_REASONS
            never = self.facts is not None and self.facts.never_started
            if cut and quota_window:
                reason = ac.QUOTA_REASON
            elif cut and never:
                reason = ac.NEVER_STARTED_REASON
            else:
                reason = rejected.reason
            self._failure(reason)
            self._closing_notice(reason)
            # A salida.json of this run that was read keeps its figures; one
            # that was not accepted gives nothing.
            self._metrics(
                output["metricas"] if output is not None else None, failed=True
            )
            if reason == ac.NEVER_STARTED_REASON:
                self._credential_notice()
            return
        line = None
        if output["resultado"] == "escalado" and self.inputs.role == "implementar":
            line = self._save()
        self._comments(output, line)
        if output["resultado"] == "fallo":
            if quota_window:
                # The attempt is the session's own ``fallo``; this one says why
                # it does not spend an attempt (menairos.attempts).
                self._quota_comment()
            self._closing_notice(ac.QUOTA_REASON if quota_window else None)
        self._labels(output["resultado"])
        self._result(output["resultado"])

    def _result(self, result: str) -> None:
        """The exit code of an artifact that was published: see the module."""
        if self.inputs.role not in DELIVERS:
            return
        self.out.delivered = bool(self.out.delivered)
        if not self.out.delivered and (result == "fallo" or self._cut() is not None):
            self.out.code = 1

    def _delivered(self) -> None:
        """The pull request is there: what has to be warned of, if the session
        was cut or a figure is missing (:meth:`_figures`)."""
        self.out.delivered = True
        cut = self._cut()
        if cut is not None:
            capped = cut == session_facts.CUT_CAP
            self.out.warnings.insert(
                0, ac.CAP_WARNING if capped else ac.FAILURE_WARNING
            )

    def _cut(self) -> str | None:
        """What cut the session, or ``None``: :data:`session_facts.CUT_CAP` or
        :data:`session_facts.CUT_FAILURE`."""
        if self.facts is None:
            return None
        return session_facts.CUT_CAP if self.facts.hit_cap else self.facts.cut

    # ── 1: the inputs ───────────────────────────────────────────────────

    def _check_issue(self) -> None:
        issue = self.client.get(self.issue_path)
        if not isinstance(issue, dict) or issue.get("pull_request"):  # pyright: ignore[reportUnknownMemberType]
            raise UsageError(f"#{self.inputs.issue} no es un issue")
        author_allowed = is_trusted(issue, self.owner)
        markers = []
        if author_allowed:
            markers = find_markers(normalize_body(issue.get("body")))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
        if self.inputs.closing:
            if not is_tracking(issue, self.owner, self.inputs.milestone):
                raise UsageError(
                    f"#{self.inputs.issue} no es un issue de seguimiento del hito "
                    f"{self.inputs.milestone}: con --tarea {CLOSING_TASK} tiene que "
                    "llevar su marca, ser de un autor de confianza y no tener la de "
                    "ninguna tarea"
                )
            self.out.step(
                "issue",
                DONE,
                f"#{self.inputs.issue} es el seguimiento del hito "
                f"{self.inputs.milestone}",
            )
            return
        own = [(m.task, m.milestone) for m in markers]
        if own != [(self.inputs.task, self.inputs.milestone)]:
            raise UsageError(
                f"#{self.inputs.issue} no lleva la marca de {self.inputs.task} "
                f"del hito {self.inputs.milestone} de un autor de confianza"
            )
        self.out.step(
            "issue", DONE, f"#{self.inputs.issue} es la tarea {self.inputs.task}"
        )

    # ── 2: salida.json ──────────────────────────────────────────────────

    def _read_output(self) -> dict[str, Any]:
        path = self.inputs.artifact / OUTPUT_FILE
        if not path.is_file():
            raise _Rejected("sin-salida")
        try:
            with path.open("rb") as file:
                self.digest = ac.output_digest(file.read(SIZE_MAX + 1))
        except OSError:
            raise _Rejected("salida-ilegible") from None
        try:
            document, issues = read_output(path)
            if not issues:
                issues = check_output(document)
        except UnreadableOutput:
            raise _Rejected("salida-ilegible") from None
        if issues:
            raise _Rejected("salida-invalida")
        if any(
            document[key] != getattr(self.inputs, attribute)
            for key, attribute in _IDENTITY
        ):
            raise _Rejected("otra-ejecucion")
        review = document.get("revision")
        if isinstance(review, dict) and review.get("sha") != self.inputs.reviewed:  # pyright: ignore[reportUnknownMemberType]
            raise _Rejected("otra-cabeza")
        self.out.step("salida", DONE, f"válida, resultado «{document['resultado']}»")
        return document

    # ── 3 and 4.1: the branch ───────────────────────────────────────────

    def _save(self) -> str | None:
        """The branch of an escalation of ``implementar``, on GitHub (#212).

        The fixed line of the escalation comment, or ``None`` if the
        escalation of this run is already published (its line stands, and the
        branch is not touched). Never raises for the branch: what does not fit
        is the line «Rama sin guardar», and no commits is
        :data:`~menairos.app_comments.NOTHING_SAVED`.
        """
        if self._mark("escalado") in self._published(self.inputs.issue):
            self.out.step("rama", UNCHANGED, "el escalado ya está: la rama no se toca")
            return None
        reason: str
        try:
            with tempfile.TemporaryDirectory(prefix="menairos-publicar-") as tmp:
                final = self._push("escalado", Path(tmp))
            return ac.saved_line(self.out.branch or "", final)
        except _Rejected as rejected:
            reason = rejected.reason
        except GitFailure:
            reason = "git-fallido"
        except GitHubError:
            reason = "github-fallido"
        except UsageError:
            reason = "tarea-sin-rama"
        if reason == "sin-commits" or (
            reason == "sin-bundle"
            and not (self.inputs.artifact / REFUSED_FILE).exists()
        ):
            self.out.step("rama", UNCHANGED, "no había commits que guardar")
            return ac.NOTHING_SAVED
        if reason == "sin-bundle":
            reason = "bundle-rechazado"
        self.out.step("rama", FAILED, f"sin guardar: {reason}")
        return ac.unsaved_line(reason)

    def _push(self, result: str, tmp: Path) -> str:
        """Push the session's branch; the commit that is on GitHub after it.

        ``result`` is ``pr-listo``, or ``escalado`` when an escalation of
        ``implementar`` saves its branch (:meth:`_save`).
        """
        bundle = self.inputs.artifact / BUNDLE_FILE
        if not bundle.is_file():
            raise _Rejected("sin-bundle")
        work = self._workspace(tmp)
        main = self.inputs.main
        branch = self._branch(work)
        heads = work.bundle_heads(bundle)
        if heads is None or len(heads) != 1:
            raise _Rejected("bundle-invalido")
        ref = heads[0][1]
        if ref != f"refs/heads/{branch}":
            raise _Rejected("rama-ajena")
        remote = work.fetch_branch(branch)
        tip = work.take_bundle(bundle, ref)
        if tip is None:
            raise _Rejected("bundle-invalido")
        allowed, foreign = self._branch_pulls(branch)
        start = self.inputs.head or ""
        final = tip
        saved = self._saved(branch) if self.inputs.role == "implementar" else None
        on_saved = saved is not None and work.contains(tip, saved)
        if self.inputs.role in ("implementar", "cerrar"):
            # A second escalation may still lack main: the saved branch is enough.
            if not work.contains(tip, main) and not (result == "escalado" and on_saved):
                raise _Rejected("base-ajena")
            if tip == main:
                raise _Rejected("sin-commits")
            if self.inputs.closing:
                self._closing_paths(work, main, tip)
                final = self._with_captures(work, tip, tmp)
            if remote is not None and remote not in (tip, final):
                # Only the saved branch, or a fast forward of it (P1 of Pedro,
                # #212), that the tip contains: never anything else.
                if not (
                    saved is not None
                    and work.contains(remote, saved)
                    and work.contains(final, remote)
                ):
                    raise _Rejected("rama-existente")
            if foreign and not allowed:
                raise _Rejected("pr-ajeno")
        else:
            if tip == start:
                raise _Rejected("sin-commits")
            if not allowed:
                raise _Rejected("pr-ajeno" if foreign else "sin-pr")
            if not work.contains(tip, start) or remote not in (start, tip):
                raise _Rejected("no-avance-rapido")
            if self.inputs.closing:
                self._closing_paths(work, start, tip)
        base = main if self.inputs.role in ("implementar", "cerrar") else start
        # The saved branch was checked when it went up; a fast forward on it
        # (X, P1) never counts as known: what it brings is checked.
        self._pedro_decisions(work, base, tip, *([saved] if saved and on_saved else []))
        if remote == final:
            self._pushed = True
            self.out.step("rama", UNCHANGED, f"«{branch}» ya está en {final[:7]}")
            return final
        failure: GitFailure | None = None
        refused = False
        try:
            refused = work.push(branch).refused is not None
        except GitFailure as error:
            failure = error
        if refused or failure is not None:
            # A push with an error may have reached GitHub all the same.
            try:
                now = work.fetch_branch(branch)
            except GitFailure:
                now = None
            if now != final:
                if failure is not None:
                    raise failure
                raise _Rejected("push-rechazado")
            self.out.step(
                "rama", DONE, f"el push dio error, pero ya está en {final[:7]}"
            )
        else:
            self.out.step("rama", DONE, f"{final[:7]} subido a «{branch}»")
        self._pushed = True
        return final

    def _saved(self, branch: str) -> str | None:
        """The commit an escalation of the App saved ``branch`` at, or ``None``
        (:func:`menairos.escalation.saved`): read again from the issue, never
        from the session."""
        found = esc.saved(
            self._comments_of(self.inputs.issue), self.inputs.task, branch
        )
        return found.sha if found is not None else None

    def _closing_paths(self, work: Workspace, base: str, tip: str) -> None:
        """The closing branch writes only its own files (T-16, P9).

        Checked commit by commit, as each blob goes up in the push: with
        ``cerrar``, the report and the tasks of the correction of the milestone;
        with ``corregir`` of the closing pull request, also ``menairos.toml``.
        Each one as a regular file. Anything else only if it is the same, mode
        and content, as in ``base`` or in the expected ``main``: what a merge of
        ``main`` brings, or the captures of the publisher's own commit. If not,
        nothing goes up: the captures reach the branch only through the
        publisher, which checks them.
        """
        milestone = self.inputs.milestone
        own = {
            f"{SPECS_DIR}/hito-{milestone}/{REPORT_NAME}",
            task_files.correction_path(milestone),
        }
        if self.inputs.role == "corregir":
            own.add(CONFIG_FILE)
        known: list[dict[str, tuple[str, str]]] = []
        for mode, blob, path in work.changes(tip, base, self.inputs.main):
            if path in own and mode in ("100644", _GONE):
                continue
            if not known:
                known = [work.tree(c) for c in dict.fromkeys((base, self.inputs.main))]
            entry = None if mode == _GONE else (mode, blob)
            if any(tree.get(path) == entry for tree in known):
                continue
            raise _Rejected("ruta-no-permitida")
        self.out.step("rutas", DONE, "la rama de cierre solo toca lo suyo")

    def _with_captures(self, work: Workspace, tip: str, tmp: Path) -> str:
        """``tip``, or the publisher's commit on it with the captures (T-16, P10).

        Only with ``cerrar`` (``corregir`` never redoes them): the workflow left
        them in ``capturas/`` of the artifact. Each one is checked again
        (:mod:`menairos.captures`), and only the ones the branch's report shows
        go up, in one commit with the App's identity and the date of ``tip``:
        publishing again gives the same commit. A capture that does not hold is
        left out, and the pull request says so; if the commit cannot be made,
        ``tip`` goes up without any.
        """
        milestone = self.inputs.milestone
        try:
            found = captures.read_folder(self.inputs.artifact / CAPTURES_DIR)
        except NotReadable:
            found = captures.Folder((), (captures.Rejected(None, "no-regular"),))
        report = work.show(tip, f"{SPECS_DIR}/hito-{milestone}/{REPORT_NAME}")
        shown = closing_captures.linked(report or "")
        kept = [c for c in found.accepted if c.name in shown]
        self._refused = [
            *found.rejected,
            *(
                captures.Rejected(c.name, "sin-enlace")
                for c in found.accepted
                if c.name not in shown
            ),
        ]
        if not kept:
            self.out.step(
                "capturas",
                UNCHANGED,
                f"ninguna que subir ({len(self._refused)} rechazadas)",
            )
            return tip
        where = closing_captures.folder(milestone)
        files = {f"{where}/{c.name}": c.data for c in kept}
        message = (
            f"chore: capturas del cierre del hito {milestone}\n\n"
            f"Las sube el publicador de Menairos tras validarlas: {len(kept)}."
        )
        scratch = tmp / "capturas"
        scratch.mkdir()
        try:
            commit = work.add_files(tip, files, message, IDENTITY, scratch)
        except GitFailure:
            self._refused = [
                captures.Rejected(c.name, "commit") for c in kept
            ] + self._refused
            self.out.step(
                "capturas", FAILED, "no se pudo hacer su commit: sin capturas"
            )
            return tip
        self.out.step(
            "capturas",
            DONE,
            f"{len(kept)} en {commit[:7]} ({len(self._refused)} rechazadas)",
        )
        return commit

    def _pedro_decisions(
        self, work: Workspace, base: str, tip: str, *known_too: str
    ) -> None:
        """Each decision of Pedro new in the branch cites his answer (T-14).

        In automatic mode Pedro approves no plan: a decision with
        ``decidido_por: pedro`` that is new or changed in the branch, in **any**
        decisions file, has to carry in ``respuesta`` the URL of Pedro's answer
        to an escalation of this issue (:func:`menairos.escalation.answer_urls`).
        If not, or if a file or the answers cannot be read, nothing goes up (it
        fails closed). A decision that is already, the same, in ``base`` or in
        the expected ``main`` is not new: a correction that merges ``main``
        brings the decisions other tasks took with Pedro. ``known_too``: other
        commits whose decisions are not new (the branch an escalation saved,
        #212). ``revision`` does not count: it is Pedro's verdict, which the
        closing writes.
        """
        changed = work.changed(base, tip)
        if changed is None:
            raise _Rejected("decisiones-ilegibles")
        answers: set[str] | None = None
        checked = 0
        for path in (p for p in changed if _DECISIONS.fullmatch(p)):
            text = work.show(tip, path)
            if text is None:
                continue  # removed in the branch: nothing new of Pedro's
            new = _decisions(text)
            if new is None:
                raise _Rejected("decisiones-ilegibles")
            known: list[dict[str, Any]] = []
            for commit in dict.fromkeys((base, self.inputs.main, *known_too)):
                before = work.show(commit, path)
                known += (_decisions(before) if before is not None else None) or []
            seen = [_without_verdict(d) for d in known]
            for decision in new:
                if decision.get("decidido_por") != "pedro":
                    continue
                if _without_verdict(decision) in seen:
                    continue
                checked += 1
                if answers is None:
                    try:
                        answers = esc.answer_urls(
                            esc.read(self.client, self.inputs.repo, self.inputs.issue)
                        )
                    except esc.EscalationError:
                        raise _Rejected("decisiones-ilegibles") from None
                if decision.get("respuesta") not in answers:
                    raise _Rejected("decision-sin-respuesta")
        if checked:
            self.out.step("decisiones", DONE, f"{checked} de Pedro citan su respuesta")
        else:
            self.out.step("decisiones", UNCHANGED, "ninguna decisión de Pedro nueva")

    def _workspace(self, tmp: Path) -> Workspace:
        """An empty repository with ``main``, which has the expected ``main``."""
        work = Workspace(tmp / "repo", self.inputs.repo, self.system)
        main = self.inputs.main
        tip_of_main = work.fetch_main()
        if work.commit(main) is None or not work.contains(tip_of_main, main):
            raise _Rejected("base-ajena")
        return work

    def _branch(self, work: Workspace) -> str:
        """The task's branch, from the tasks file of the expected ``main``.

        With the closing identity, the milestone's closing branch.
        """
        if self.inputs.closing:
            self.out.branch = closing_branch(self.inputs.milestone)
            return self.out.branch
        # The milestone's file and the N.1's (T-19), both from the expected main.
        path = task_files.main_path(self.inputs.milestone)
        try:
            found = task_files.find(
                Path("."),
                self.inputs.milestone,
                self.inputs.task,
                read=lambda name: work.show(self.inputs.main, name),
            )
        except UsageError as error:  # a broken file in main: not the session's
            raise UsageError(
                f"las tareas no se pueden leer en --main: {error}"
            ) from None
        branch = found[1].get("rama") if found is not None else None
        if not isinstance(branch, str) or not is_branch_name(branch):
            where = found[0] if found is not None else path
            raise UsageError(f"{self.inputs.task} no tiene una rama válida en {where}")
        self.out.branch = branch
        return branch

    # ── 4.2: the pull request ───────────────────────────────────────────

    def _branch_pulls(
        self, branch: str
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """The open pull requests of ``branch``: by a trusted author, and the rest.

        Anybody may open a pull request from a branch of the repository; only
        one by the owner or the App (:func:`is_trusted`) is the task's.
        """
        listed = self.client.get_all(
            f"repos/{self.inputs.repo}/pulls",
            {"head": f"{self.owner}:{branch}", "state": "open"},
        )
        own = [
            pull
            for pull in listed
            if isinstance(pull, dict)
            and _dig(pull, "head", "ref") == branch
            and str(_dig(pull, "head", "repo", "full_name")).lower()
            == self.inputs.repo.lower()
        ]
        # Not named «trusted»: CodeQL takes that name for a secret (T-05-D30).
        allowed = [pull for pull in own if is_trusted(pull, self.owner)]
        return allowed, [pull for pull in own if pull not in allowed]

    def _open_pulls(self, branch: str) -> list[dict[str, Any]]:
        """The open pull requests of ``branch`` by a trusted author."""
        return self._branch_pulls(branch)[0]

    def _pull(self, pr: Mapping[str, Any]) -> None:
        branch = self.out.branch or ""
        title: str = pr["titulo"]
        if self._refused:
            pr = {**pr, "cuerpo": pr["cuerpo"] + _refused_section(self._refused)}
        found = self._open_pulls(branch)
        if not found and self.inputs.role == "corregir":
            raise Stopped(
                f"el PR de «{branch}» se cerró mientras se publicaba la corrección: "
                "la rama ya está subida y no se abre otro PR"
            )
        if not found:
            opened = self.now().strftime("%Y-%m-%dT%H:%M:%SZ")
            figures = self._figures(pr["cuerpo"], None)
            body = ac.pull_body(pr["cuerpo"], self.inputs.issue, opened, figures)
            payload = {"title": title, "head": branch, "base": "main", "body": body}
            try:
                created = self.client.post(f"repos/{self.inputs.repo}/pulls", payload)
            except GitHubError as error:
                if error.status != 422:
                    raise
                found, foreign = self._branch_pulls(branch)
                if not found and foreign:
                    raise _Rejected("pr-ajeno") from None
                if not found:
                    raise
            else:
                number = _dig(created, "number")
                self.out.step("pr", DONE, f"PR #{number} abierto")
                return
        [pull] = found[:1]
        opened = ac.opened_value(pull.get("body")) or str(pull.get("created_at"))
        figures = self._figures(pr["cuerpo"], pull.get("body"))
        body = ac.pull_body(pr["cuerpo"], self.inputs.issue, opened, figures)
        number = pull["number"]
        if pull.get("title") == title and pull.get("body") == body:
            self.out.step("pr", UNCHANGED, f"PR #{number} ya estaba al día")
            return
        self.client.patch(
            f"repos/{self.inputs.repo}/pulls/{number}", {"title": title, "body": body}
        )
        self.out.step("pr", DONE, f"PR #{number} actualizado")

    def _figures(self, body: str, before: Any) -> ac.Figures | None:
        """``Plan aprobado`` and ``N3``, which only the session knows: from the
        body it left and the one the pull request had (``before``).

        The plan is approved once, so the pull request's stands; the N3 is the
        one of the newest commit: without the session's there is none, as the
        pull request's is of a commit before it (P6). ``None`` in the closing of
        a milestone, which has no plan (milestone 2, T-01, P5).
        """
        if self.inputs.closing:
            return None
        new = read_figures(body)
        old = read_figures(before if isinstance(before, str) else None)
        figures = ac.Figures(
            old.plan_approved or new.plan_approved,
            new.n3,
        )
        self.out.warnings = [
            code
            for code, value in (
                (ac.PLAN_WARNING, figures.plan_approved),
                (ac.N3_WARNING, figures.n3),
            )
            if value is None
        ]
        return figures

    # ── 4.3: the comments ───────────────────────────────────────────────

    def _mark(self, kind: str) -> ac.Mark:
        i = self.inputs
        return ac.Mark(kind, i.milestone, i.task, i.role, i.attempt, i.run, self.digest)

    def _published(self, number: int) -> set[ac.Mark]:
        """The marks of the App's comments already in issue or pull ``number``.

        Each thread has its own: the same mark may go to the issue and to the
        pull request.
        """
        if number in self._threads:
            return self._threads[number]
        found: set[ac.Mark] = set()
        for comment in self._comments_of(number):
            if not is_app(comment):
                continue
            mark = ac.read_mark(comment.get("body"))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
            if mark is not None:
                found.add(mark)
        self._threads[number] = found
        return found

    def _comments_of(self, number: int) -> list[Any]:
        """The comments of issue or pull ``number``, as GitHub lists them, read
        once."""
        if number not in self._listed:
            self._listed[number] = list(
                self.client.get_all(
                    f"repos/{self.inputs.repo}/issues/{number}/comments"
                )
            )
        return self._listed[number]

    def _post(self, mark: ac.Mark, body: str, number: int | None = None) -> None:
        """Comment ``body`` in issue or pull ``number`` (the inputs' issue)."""
        number = self.inputs.issue if number is None else number
        published = self._published(number)
        if mark in published:
            self.out.step(f"comentario {mark.kind}", UNCHANGED, "ya estaba publicado")
            return
        self.client.post(
            f"repos/{self.inputs.repo}/issues/{number}/comments", {"body": body}
        )
        published.add(mark)
        self.out.step(f"comentario {mark.kind}", DONE, f"publicado en #{number}")

    def _comments(self, output: Mapping[str, Any], line: str | None = None) -> None:
        """The session's comments; ``line``, what happened to the branch of an
        escalation of ``implementar`` (:meth:`_save`)."""
        mark = self._mark("sesion")
        session = ac.session_comment(mark, output)
        if session is not None:
            self._post(mark, session)
        if output["resultado"] == "escalado":
            mark = self._mark("escalado")
            self._post(mark, ac.escalation_comment(mark, output["escalado"], line))
        self._metrics(output["metricas"], failed=output["resultado"] == "fallo")

    def _metrics(
        self, fallback: Mapping[str, Any] | None, *, failed: bool = False
    ) -> None:
        """«Métricas de la sesión», in every path. ``metricas.json`` is the
        source; ``fallback``, ``salida.json``'s, if the workflow left none.
        ``failed``: the attempt failed, so denied writes are told (#209)."""
        mark = self._mark("metricas")
        if mark in self._published(self.inputs.issue):
            self.out.step("comentario metricas", UNCHANGED, "ya estaba publicado")
            return
        facts = self.facts
        metrics = facts.metrics if facts is not None else fallback
        observed = ac.Observed(
            self._trips(metrics, facts),
            facts.denials if facts is not None else None,
            tuple(self.out.warnings),
            facts.programs if facts is not None else None,
            failed,
        )
        self._post(mark, ac.metrics_comment(mark, metrics, observed))

    def _trips(
        self,
        metrics: Mapping[str, Any] | None,
        facts: session_facts.Facts | None,
    ) -> tuple[ac.Trip, ...] | None:
        """The soft guardrails reached, or ``None`` if they cannot be evaluated."""
        config = self._config()
        if config is None:
            return None
        end = session_facts.MAX_TURNS if facts is not None and facts.hit_cap else None
        found = guardrails.session(self.inputs.role, metrics, end, config)
        if not self.inputs.closing:
            found += guardrails.task(self._task_sessions(), config)
        return tuple(found)

    def _config(self) -> dict[str, Any] | None:
        """The ``menairos.toml`` of the expected ``main``, with its defaults:
        never the session's copy. ``None`` if it cannot be read or is invalid;
        the publication goes on."""
        try:
            found = menairos_ref.read_file(
                self.client, self.inputs.repo, CONFIG_FILE, self.inputs.main
            )
            if found is None:
                return None
            document = tomllib.loads(found.decode("utf-8-sig"))
        except GitHubError, menairos_ref.RefError, ValueError:
            return None
        if validate("menairos", document):
            return None
        return apply_defaults("menairos", document)

    def _task_sessions(self) -> int:
        """The sessions of the task with comments in its issue, this one
        included: one per role, run and attempt."""
        i = self.inputs
        seen = {
            (mark.role, mark.run, mark.attempt)
            for mark in self._published(i.issue)
            if mark.kind in _SESSION_KINDS
            and mark.role in ROLES
            and (mark.milestone, mark.task) == (i.milestone, i.task)
        }
        return len(seen | {(i.role, i.run, i.attempt)})

    def _credential_notice(self) -> None:
        """The notice of a session that died on arrival, once per milestone and
        day, in the tracking issue. Without one, the failure comment stands."""
        i = self.inputs
        found = find_tracking(
            self.client.get_all(f"repos/{i.repo}/issues", {"state": "all"}),
            self.owner,
            i.milestone,
        )
        if not found:
            self.out.step("aviso", UNCHANGED, "el hito no tiene issue de seguimiento")
            return
        number = found[0]["number"]
        path = f"repos/{i.repo}/issues/{number}/comments"
        notice = notices.credential(i.milestone, self.now().date(), i.task, i.issue)
        if notice.digest(i.milestone) in notices.posted(
            self.client.get_all(path), i.milestone
        ):
            self.out.step("aviso", UNCHANGED, f"ya estaba en #{number}")
            return
        self.client.post(path, {"body": notice.body(i.milestone, i.run)})
        self.out.step("aviso", DONE, f"credencial, en #{number}")

    def _failure(self, reason: str) -> None:
        self.out.code, self.out.reason = 1, reason
        if self.inputs.role in DELIVERS:
            self.out.delivered = False
        mark = self._mark("fallo")
        body = ac.failure_comment(
            mark, self.inputs.issue, self.inputs.run_url, reason, pushed=self._pushed
        )
        self._post(mark, body)

    def _quota_comment(self) -> None:
        """The failure comment with the reason of the quota, as a note: the
        session's own ``fallo`` was published as usual (and the exit code is
        still the one of a ``fallo``: 1)."""
        mark = self._mark("fallo")
        body = ac.failure_comment(
            mark, self.inputs.issue, self.inputs.run_url, ac.QUOTA_REASON
        )
        self._post(mark, body)

    def _closing_notice(self, reason: str | None) -> None:
        """A failed correction of the closing pull request, also told there (§5.1).

        Its comments go to the tracking issue (criterion 11); the pull request,
        assigned to Pedro, gets a fixed notice, if it is open.
        """
        if self.inputs.role != "corregir" or not self.inputs.closing:
            return
        found = self._open_pulls(closing_branch(self.inputs.milestone))
        if not found:
            return
        mark = self._mark("fallo")
        body = ac.closing_failure_notice(
            mark, self.inputs.issue, self.inputs.run_url, reason
        )
        self._post(mark, body, found[0]["number"])

    # ── 3 and 4: the review ─────────────────────────────────────────────

    def _review(self, review: Mapping[str, Any], tmp: Path) -> None:
        """The review comment in the pull request and the check, at ``sha``.

        Only if the pull request's head is still the reviewed ``sha``: the new
        head has its own review (R-26). Without an open pull request by a
        trusted author there is nothing to review either. In both cases only the
        metrics are published.
        """
        if (self.inputs.artifact / BUNDLE_FILE).is_file():
            raise _Rejected("bundle-en-revision")
        branch = self._branch(self._workspace(tmp))
        found = self._open_pulls(branch)
        sha: str = review["sha"]
        if not found:
            self.out.step(
                "revision", UNCHANGED, f"«{branch}» no tiene un PR abierto: sin check"
            )
            return
        number = found[0]["number"]
        head = _dig(found[0], "head", "sha")
        if head != sha:
            self.out.step(
                "revision",
                UNCHANGED,
                f"la cabeza de #{number} ya no es {sha[:7]}: sin check ni comentario",
            )
            return
        closing = branch == closing_branch(self.inputs.milestone)
        mark = self._mark("revision")
        self._post(mark, ac.review_comment(mark, review, closing), number)
        self._check(sha, review["veredicto"], closing)

    def _check(self, sha: str, verdict: str, closing: bool) -> None:
        """The App's check ``revision`` at ``sha``, once per run, attempt and file.

        Not over a later verdict: if the App already has one at ``sha`` from a
        later run, or a later attempt of this run, repeating an old publisher
        does not create its own (it would become the latest).
        """
        if verdict == "aprobado":
            conclusion = "success"
        else:
            conclusion = "neutral" if closing else "failure"
        external = f"{self.inputs.run}.{self.inputs.attempt}.{self.digest}"
        order = (self.inputs.run, self.inputs.attempt)
        mine = later = False
        for check in app_review_checks(self.client, self.inputs.repo, sha):
            value = check.get("external_id")
            mine = mine or value == external
            found = _EXTERNAL.fullmatch(value) if isinstance(value, str) else None
            later = later or (
                found is not None and (int(found[1]), int(found[2])) > order
            )
        if mine:
            self.out.step("check", UNCHANGED, f"«{REVIEW_CHECK}» ya está en {sha[:7]}")
            return
        if later:
            self.out.step(
                "check",
                UNCHANGED,
                f"ya hay un veredicto posterior en {sha[:7]}: no se crea otro",
            )
            return
        summary = (
            f"Veredicto de la revisión: `{verdict}` (intento {self.inputs.attempt}), "
            f"en `{sha}`. El informe está en el comentario de revisión del PR. "
            f"Ejecución: {self.inputs.run_url}"
        )
        self.client.post(
            f"repos/{self.inputs.repo}/check-runs",
            {
                "name": REVIEW_CHECK,
                "head_sha": sha,
                "conclusion": conclusion,
                "external_id": external,
                "details_url": self.inputs.run_url,
                "output": {"title": f"Revisión: {verdict}", "summary": summary},
            },
        )
        self.out.step("check", DONE, f"«{REVIEW_CHECK}» {conclusion} en {sha[:7]}")

    # ── 4.4: the labels ─────────────────────────────────────────────────

    def _labels(self, result: str) -> None:
        issue = self.client.get(self.issue_path)
        names = {str(_dig(label, "name")) for label in _dig(issue, "labels") or []}
        if result == "escalado":
            if NEEDS_PEDRO in names:
                self.out.step("etiquetas", UNCHANGED, f"ya lleva «{NEEDS_PEDRO}»")
            else:
                self.client.post(f"{self.issue_path}/labels", {"labels": [NEEDS_PEDRO]})
                self.out.step("etiquetas", DONE, f"«{NEEDS_PEDRO}» puesta")
        if result not in ("pr-listo", "escalado"):
            self.out.step("etiquetas", UNCHANGED, f"«{labels.IN_PROGRESS}» se queda")
            return
        if labels.IN_PROGRESS not in names:
            self.out.step("etiquetas", UNCHANGED, f"no lleva «{labels.IN_PROGRESS}»")
            return
        try:
            self.client.delete(f"{self.issue_path}/labels/{labels.IN_PROGRESS}")
        except GitHubError as error:
            if error.status != 404:
                raise
        self.out.step("etiquetas", DONE, f"«{labels.IN_PROGRESS}» quitada")


def _refused_section(refused: list[captures.Rejected]) -> str:
    """What the closing pull request says of the captures that did not go up.

    Fixed texts and names that hold :data:`menairos.captures.NAME`: nothing else
    of the session.
    """
    lines = [
        "",
        "",
        "## Capturas que no se publican",
        "",
        "El publicador no las sube (las demás, sí):",
        "",
        *(f"- {r.text()}." for r in refused),
    ]
    return "\n".join(lines) + "\n"


def _decisions(text: str) -> list[dict[str, Any]] | None:
    """The decisions of a decisions file, or ``None`` if it cannot be read."""
    try:
        document = load_text(text, ".yaml")
    except Exception:  # whatever the branch holds: it fails closed
        return None
    found: Any = document.get("decisiones") if isinstance(document, dict) else None  # pyright: ignore[reportUnknownMemberType]
    if not isinstance(found, list) or not all(isinstance(d, dict) for d in found):  # pyright: ignore[reportUnknownVariableType]
        return None
    return found  # pyright: ignore[reportUnknownVariableType]


def _without_verdict(decision: Mapping[str, Any]) -> dict[str, Any]:
    """A decision without ``revision``, Pedro's verdict at the closing."""
    return {key: value for key, value in decision.items() if key != "revision"}


def _utc_now() -> datetime:
    """The clock of «PR abierto» (the tests replace it)."""
    return datetime.now(UTC)


def _dig(value: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return value  # pyright: ignore[reportUnknownVariableType]


__all__ = [
    "BUNDLE_FILE",
    "OUTPUT_FILE",
    "REFUSED_FILE",
    "GitFailure",
    "Inputs",
    "Publication",
    "Stopped",
    "publish",
]
