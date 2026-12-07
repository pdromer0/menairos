"""``menairos cierre N --aprobar``: close a milestone once Pedro marked its report.

It follows ``hito-0.md`` 6.3. :func:`close_milestone` reads and checks
**everything** before its first write, and takes every input from one commit
(the head of the closing pull request, or ``origin/main`` once it is merged):
see :mod:`menairos.closing_git`. Then, in this order:

1. ``pr``, ``informe`` and ``version``: the closing pull request, the report
   Pedro marked (:mod:`menairos.closing_report`) and the tag to create, which has
   to be ``v`` + the version of the project's version files
   (:mod:`menairos.closing_versions`);
2. ``veredictos``: ``revision`` in the decision files;
3. ``correcciones``: an issue for each ``corregir``;
4. ``mini-hito``: the milestone «Hito N.1 — Corrección» and an issue per failure;
5. ``adrs``: an ADR for each ``elevar-a-adr``;
6. ``rama``, ``ci`` and ``fusion``: the commit and the push of those files, the
   checks **on that very commit** (any red one stops it, required or not) and the
   squash merge at that commit.
   Pedro can bypass the ruleset, so it is not trusted to stop a red ``ci``;
7. ``etiqueta`` and ``release``, on the commit of the merge. Without the tag the
   Release is never tried: GitHub would create the tag on the default branch;
8. ``lecciones``: an issue per lesson, in the repository of Menairos.

A step that fails stops the next ones. No write is ever repeated: running the
command again finds what is already done (marks, the ``Origen`` of the ADRs,
the pull request, the tag and the Release) and completes the rest. With
``dry_run`` nothing is written but a temporary folder, and ``writes`` says the
method, the path and the body of each call to GitHub.
"""

import difflib
import os
import re
import shlex
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from menairos import labels, markdown
from menairos.closing_files import (
    Adr,
    Changes,
    FilesError,
    adr_changes,
    moved_adrs,
    verdict_changes,
)
from menairos.closing_git import (
    MAIN,
    Checkout,
    GitProblem,
    commit_order,
    content,
    push_order,
    shown,
)
from menairos.closing_issues import (
    ClosingIssue,
    correction,
    failed_check,
    lesson,
    marked_issues,
)
from menairos.closing_report import TO_ADR, TO_FIX, ClosingReport, read_report
from menairos.closing_versions import VERSION_FILES, VersionFileError, check_versions
from menairos.environment import core
from menairos.environment.core import System
from menairos.environment.github_layer import Remote, origin_user_problem, read_origin
from menairos.environment.github_ruleset import CHECK
from menairos.github import PROGRAM, ForbiddenRequest, GitHub, GitHubError, RateLimited
from menairos.milestone_metrics import reviewer_marks
from menairos.milestone_report import REPORT_NAME, MarkedDecision, read_decisions
from menairos.schemas import apply_defaults
from menairos.spec_publication import WRITE_INTERVAL, Item, notice
from menairos.spec_validation import (
    CONFIG_FILE,
    FUNCTIONAL_SECTION,
    SPECS_DIR,
    Finding,
    UsageError,
    check_functional_section,
    load_required,
    read_markdown,
    section_checks,
)
from menairos.stacks import MARKETPLACE_REPO
from menairos.task_context import is_trusted
from menairos.task_issues import BODY_MAX

OK, DONE, UNCHANGED, WOULD, MANUAL, ERROR, SKIPPED = (
    "ok",
    "hecho",
    "sin cambios",
    "haría",
    "manual",
    "error",
    "omitido",
)
"""The state of a step. ``MANUAL`` is what Pedro has to finish."""

STEPS = (
    "pr",
    "informe",
    "version",
    "veredictos",
    "correcciones",
    "mini-hito",
    "adrs",
    "rama",
    "ci",
    "fusion",
    "etiqueta",
    "release",
    "lecciones",
)
BACKLOG = "Backlog"
CHECK_INTERVAL = 20.0
CHECK_TRIES = 60
"""20 minutes: the ``ci`` job may take 15, and it may have to queue."""
MERGE_READS = (1.0, 2.0, 4.0)
"""Waits before reading again a pull request that does not look merged yet."""
NEW_MILESTONE = "«el número del milestone nuevo»"
MERGE_COMMIT = "«el commit de la fusión»"

_SHA = re.compile(r"[0-9a-f]{40}")
_VERSION_TAG = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+", re.ASCII)
_PASSED = frozenset({"success", "skipped", "neutral"})
_GREEN, _RUNNING, _RED = "verde", "en marcha", "rojo"


def closing_branch(milestone: int) -> str:
    """The branch of the closing pull request."""
    return f"chore/h{milestone}-cierre"


def closing_title(milestone: int) -> str:
    """The title of the closing pull request and of its commits."""
    return f"chore: cierre del hito {milestone}"


@dataclass
class Closing:
    """What ``cierre`` did, or would do (``dry_run``).

    ``steps`` has a ``paso``, an ``estado`` and a ``mensaje`` each. ``writes`` are
    the calls that write in GitHub (``metodo``, ``ruta`` and ``cuerpo``),
    ``files`` the diff of each file, ``git`` the orders that write in git, and
    ``commands`` what Pedro has to run himself.
    """

    repo: str
    milestone: int
    dry_run: bool = False
    version: str | None = None
    pull: Item | None = None
    steps: list[Item] = field(default_factory=list[Item])
    writes: list[Item] = field(default_factory=list[Item])
    files: list[Item] = field(default_factory=list[Item])
    git: list[str] = field(default_factory=list[str])
    commands: list[str] = field(default_factory=list[str])
    next: str | None = None
    warnings: list[Item] = field(default_factory=list[Item])
    errors: list[Item] = field(default_factory=list[Item])

    @property
    def ok(self) -> bool:
        """True if nothing failed and nothing is left for Pedro to do."""
        return not self.errors and all(s["estado"] != MANUAL for s in self.steps)


def close_milestone(
    root: Path,
    milestone: int,
    *,
    dry_run: bool = False,
    client: GitHub | None = None,
    system: System | None = None,
) -> Closing:
    """Close ``milestone`` of the project in ``root`` (its top folder in git).

    Raises :class:`menairos.spec_validation.UsageError` (exit code 2 in the CLI)
    if ``menairos.toml`` is missing or invalid or ``root`` is not the top folder
    of a git repository. Anything else is one of the ``errors``.
    """
    if not root.is_dir():
        raise UsageError(f"la raíz «{root}» no existe o no es una carpeta")
    root = Path(os.path.normpath(root))
    config = apply_defaults("menairos", load_required(root, CONFIG_FILE, "menairos"))
    machine = system if system is not None else core.default_system()
    out = Closing(config["proyecto"]["repo"], milestone, dry_run)
    if client is None:
        client = GitHub(
            write_interval=WRITE_INTERVAL, read_only=dry_run, allow_merge=not dry_run
        )
    checkout = Checkout(root, machine)
    with tempfile.TemporaryDirectory(prefix="menairos-cierre-") as temporary:
        runner = _Runner(out, config, client, checkout, machine, Path(temporary))
        runner.run()
    return out


class _Stop(Exception):
    """A step failed: the reason is already in the errors."""


@dataclass
class _Plan:
    """What has to be written, worked out before the first write."""

    verdicts: Changes = field(default_factory=dict[str, bytes])
    verdict_count: int = 0
    adrs: Changes = field(default_factory=dict[str, bytes])
    adr_files: list[str] = field(default_factory=list[str])
    corrections: list[ClosingIssue] = field(default_factory=list[ClosingIssue])
    failures: list[ClosingIssue] = field(default_factory=list[ClosingIssue])
    lessons: list[ClosingIssue] = field(default_factory=list[ClosingIssue])

    @property
    def files(self) -> Changes:
        return {**self.verdicts, **self.adrs}


class _Runner:
    def __init__(
        self,
        out: Closing,
        config: Mapping[str, Any],
        client: GitHub,
        checkout: Checkout,
        system: System,
        temporary: Path,
    ) -> None:
        self.out = out
        self.config = config
        self.client = client
        self.checkout = checkout
        self.system = system
        self.temporary = temporary
        self.snapshot = temporary / "base"
        self.snapshot.mkdir()
        self.repo = out.repo
        self.base_path = f"repos/{out.repo}"
        self.owner = out.repo.split("/")[0]
        self.milestone = out.milestone
        self.branch = closing_branch(out.milestone)
        self.report_file = f"{SPECS_DIR}/hito-{out.milestone}/{REPORT_NAME}"
        self.active = STEPS[0]
        self.pending_write = ""
        self.pull_number = 0
        self.merged = False
        self.merge_sha = ""
        self.base = ""
        self.head = ""
        self.committed = False
        self.tag = ""
        self.tag_exists = False
        self.release_exists = False
        self.title = ""
        self.required: list[str] = [CHECK]
        self.plan = _Plan()
        self.label_names: dict[str, set[str]] = {}
        self.milestones: dict[str, Mapping[str, Any]] = {}
        self.marks: dict[str, dict[str, list[int]]] = {}
        self.next_milestone = BACKLOG

    # ── Driver ──────────────────────────────────────────────────────────

    def run(self) -> None:
        try:
            self._check()
            self._write()
        except _Stop:
            pass
        except (GitHubError, ForbiddenRequest) as error:
            self._fail("github", self._failure(error))
        except GitProblem as error:
            self._fail(error.code, error.message)
        except FilesError as error:
            self._fail("ficheros", str(error))
        self._finish()

    def _check(self) -> None:
        self.active = "pr"
        self._find_pull()
        self._find_base()
        self.active = "informe"
        self._read_inputs()
        self.active = "pr"
        self._check_checkout()
        self._check_pull()
        self.active = "version"
        self._check_version()
        self._read_github()

    def _write(self) -> None:
        actions = (
            ("veredictos", self._verdicts),
            ("correcciones", self._corrections),
            ("mini-hito", self._mini_milestone),
            ("adrs", self._adrs),
            ("rama", self._push),
            ("ci", self._wait_checks),
            ("fusion", self._merge),
            ("etiqueta", self._create_tag),
            ("release", self._create_release),
            ("lecciones", self._lessons),
        )
        for name, action in actions:
            self.active = name
            action()
        if self.plan.failures:
            self.out.next = f"el mini-hito de corrección: «{self._mini_title()}»"
        else:
            self.out.next = "/crear-spec --siguiente"

    def _finish(self) -> None:
        done = {step["paso"] for step in self.out.steps}
        failed = next((s["paso"] for s in self.out.steps if s["estado"] == ERROR), None)
        why = f"no se hizo porque falló «{failed}»" if failed else "no se llegó a él"
        for name in STEPS:
            if name not in done:
                self._step(name, SKIPPED, why)
        self.out.steps.sort(key=lambda step: STEPS.index(step["paso"]))

    def _step(self, name: str, state: str, message: str) -> None:
        self.out.steps.append({"paso": name, "estado": state, "mensaje": message})

    def _fail(self, code: str, message: str) -> None:
        self.out.errors.append(notice(code, message))
        self.out.steps = [s for s in self.out.steps if s["paso"] != self.active]
        self._step(self.active, ERROR, message)

    def _stop(self, code: str, message: str) -> _Stop:
        self._fail(code, message)
        return _Stop()

    def _findings(self, findings: Sequence[Finding]) -> _Stop:
        """Stop with every finding, not only the first one."""
        for found in findings:
            item = notice(found.code, found.message)
            self.out.errors.append({**item, "fichero": found.file})
        count = len(findings)
        message = "1 error" if count == 1 else f"{count} errores"
        self._step(self.active, ERROR, f"{message}: {findings[0].message}")
        return _Stop()

    def _warn(self, code: str, message: str) -> None:
        self.out.warnings.append(notice(code, message))

    def _done(self, name: str, message: str) -> None:
        self._step(name, WOULD if self.out.dry_run else DONE, message)

    def _failure(self, error: GitHubError | ForbiddenRequest) -> str:
        if isinstance(error, ForbiddenRequest):
            return f"La CLI rechazó una petición antes de enviarla: {error}"
        if not self.pending_write:
            return error.message
        if _uncertain(error):
            return (
                f"{error.message} Escritura con resultado desconocido: "
                f"{self.pending_write}. No se repite: comprueba si se hizo. Después, "
                "lanzar otra vez la orden completa lo que falte sin duplicar nada"
            )
        return (
            f"{error.message} No se guardó: {self.pending_write}. Lo anterior sigue "
            "hecho, y lanzar otra vez la orden completa lo que falte"
        )

    def _send(self, what: str, method: str, path: str, body: Any) -> Any:
        """One write: its answer, or ``None`` with ``dry_run``, which sends nothing."""
        self.out.writes.append({"metodo": method, "ruta": path, "cuerpo": body})
        if self.out.dry_run:
            return None
        self.pending_write = what
        response = self.client.request(method, path, body=body)
        if not isinstance(response.data, Mapping):
            raise GitHubError(
                f"GitHub respondió sin datos a {method} {path}.",
                status=response.status,
                method=method,
                path=path,
            )
        self.pending_write = ""
        return response.data  # pyright: ignore[reportUnknownVariableType]

    # ── The pull request and the commit everything is read from ─────────

    def _find_pull(self) -> None:
        found = self.client.get_all(
            f"{self.base_path}/pulls",
            {"head": f"{self.owner}:{self.branch}", "state": "all"},
        )
        own = [
            pull
            for pull in found
            if is_trusted(pull, self.owner)
            and _text(pull, "head", "ref") == self.branch
            and _text(pull, "head", "repo", "full_name").lower() == self.repo.lower()
            and _text(pull, "base", "ref") == MAIN
        ]
        is_open = [p["number"] for p in own if p.get("state") == "open"]
        merged = [p["number"] for p in own if p.get("merged_at")]
        if len(is_open) > 1 or (is_open and merged):
            numbers = ", ".join(f"#{n}" for n in sorted([*is_open, *merged]))
            raise self._stop(
                "pr-ambiguo",
                f"hay más de un PR de cierre en «{self.branch}» ({numbers}): cierra o "
                "fusiona tú el que sobra",
            )
        if not is_open and not merged:
            problem = "está cerrado sin fusionar" if own else "no existe"
            raise self._stop(
                "sin-pr",
                f"el PR de cierre («{self.branch}» hacia {MAIN}) {problem}: ábrelo "
                f"con /cerrar-hito {self.milestone}",
            )
        self.pull_number = is_open[0] if is_open else max(merged)
        pull = self._get_pull()
        self.merged = pull.get("merged") is True
        if not self.merged and pull.get("state") != "open":
            raise self._stop("sin-pr", f"el PR #{self.pull_number} ya no está abierto")
        self.out.pull = {
            "numero": self.pull_number,
            "url": f"https://github.com/{self.repo}/pull/{self.pull_number}",
            "fusionado": self.merged,
        }
        if self.merged:
            self.merge_sha = self._sha(pull.get("merge_commit_sha"))
        else:
            self.head = self._sha(_text(pull, "head", "sha"))
            if pull.get("draft"):
                raise self._stop(
                    "pr-borrador", f"el PR #{self.pull_number} es un borrador"
                )

    def _get_pull(self) -> Mapping[str, Any]:
        return self.client.get(f"{self.base_path}/pulls/{self.pull_number}")

    def _sha(self, value: Any) -> str:
        if not isinstance(value, str) or _SHA.fullmatch(value) is None:
            raise self._stop(
                "pr-sin-commit", f"GitHub no dio el commit del PR #{self.pull_number}"
            )
        return value

    def _find_base(self) -> None:
        if self.merged:
            self._check_origin()
            if not self.out.dry_run:
                self.checkout.fetch_main()
            tip = self.checkout.main_tip()
            if (
                tip is None
                or not self.checkout.has_commit(self.merge_sha)
                or not self.checkout.contains(tip, self.merge_sha)
            ):
                raise self._stop(
                    "main-antigua",
                    f"origin/{MAIN} no tiene en esta copia la fusión del PR "
                    f"#{self.pull_number}: ejecuta «git fetch origin» y repite",
                )
            self.base = tip
        else:
            if not self.checkout.has_commit(self.head):
                raise self._stop(
                    "rama-antigua",
                    f"esta copia no tiene el último commit del PR "
                    f"#{self.pull_number}: ejecuta «git pull --ff-only» en "
                    f"«{self.branch}» y repite",
                )
            self.base = self.head
        self.checkout.extract(self.base, self.snapshot)

    # ── The report and what has to be written ───────────────────────────

    def _read_inputs(self) -> None:
        try:
            self._read_snapshot()
        except UsageError as error:
            raise self._stop("informe", f"en el commit del cierre, {error}") from error

    def _read_snapshot(self) -> None:
        root = self.snapshot
        config = load_required(root, CONFIG_FILE, "menairos")
        if config["proyecto"]["repo"] != self.repo:
            raise self._stop(
                "otro-repo",
                f"«{CONFIG_FILE}» dice «{self.repo}» en el disco y "
                f"«{config['proyecto']['repo']}» en el commit del cierre",
            )
        tasks_file = f"{SPECS_DIR}/hito-{self.milestone}.tareas.yaml"
        tasks = load_required(root, tasks_file, "tareas")
        self.title = tasks["titulo"].strip()
        spec_file = f"{SPECS_DIR}/hito-{self.milestone}.md"
        # The same marks as menairos informe: the reviewer's are read from its
        # comments, so the report's headings are the ones expected (T-08).
        pairs = [(task["id"], task["rama"]) for task in tasks["tareas"]]
        marks = reviewer_marks(self.client, self.repo, pairs)
        decisions, errors = read_decisions(root, self.milestone, marks)
        errors += check_functional_section(root, spec_file)
        if errors:
            raise self._findings(errors)
        raw = content(root / self.report_file)
        if raw is None:
            raise self._stop(
                "sin-informe",
                f"«{self.report_file}» no está en el commit del cierre: genéralo con "
                f"«menairos informe {self.milestone}»",
            )
        # First: an incomplete report may be only that the marks are not in a commit.
        if content(self.checkout.root / self.report_file) != raw:
            if self.merged:
                where, how = f"origin/{MAIN}", f"trae {MAIN} con «git pull --ff-only»"
            else:
                where = "el PR"
                how = "haz su commit y su push, o trae el del PR con un pull"
            raise self._stop(
                "informe-distinto",
                f"«{self.report_file}» no es el mismo en el disco y en {where}: {how}",
            )
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise self._stop(
                "informe", f"«{self.report_file}» no está en UTF-8"
            ) from None
        report = read_report(
            text,
            self.report_file,
            [decision.id for decision in decisions.marked],
            self._checks(root / spec_file),
        )
        if not report.ok:
            raise self._findings(report.errors)
        self._make_plan(report, decisions.marked)
        self.out.version = report.version
        self.tag = f"v{report.version}"
        self._step("informe", OK, f"«{self.report_file}» está completo")

    def _checks(self, spec: Path) -> list[str]:
        document = read_markdown(spec)
        assert isinstance(document, markdown.Document)  # E10 has just read it
        heading = next(h for h in document.headings if h.text == FUNCTIONAL_SECTION)
        return [text for _, text in section_checks(document, heading)]

    def _make_plan(
        self, report: ClosingReport, decisions: Sequence[MarkedDecision]
    ) -> None:
        plan = self.plan
        plan.verdicts, counts = verdict_changes(
            self.snapshot, self.milestone, report.verdicts
        )
        plan.verdict_count = sum(counts.values())
        to_adr = [d for d in decisions if report.verdicts[d.id] == TO_ADR]
        # The tip of main moves; the merge and the head of the pull request do not.
        day = self.checkout.day(self.merge_sha or self.base)
        plan.adrs, adrs = adr_changes(self.snapshot, self.milestone, to_adr, day)
        plan.adr_files = [adr.file for adr in adrs if adr.new]
        self._check_adrs(adrs)
        plan.corrections = [
            correction(d, self.milestone, self.repo)
            for d in decisions
            if report.verdicts[d.id] == TO_FIX
        ]
        plan.failures = [failed_check(f, self.milestone) for f in report.failures]
        plan.lessons = [lesson(t, self.milestone, self.repo) for t in report.lessons]
        for issue in (*plan.corrections, *plan.failures, *plan.lessons):
            if len(issue.body) > BODY_MAX:
                raise self._stop(
                    "limite",
                    f"el issue «{issue.title}» tendría {len(issue.body)} caracteres "
                    f"y GitHub admite {BODY_MAX}",
                )
        for path, data in plan.files.items():
            before = content(self.snapshot / path)
            self.out.files.append({"fichero": path, "diff": _diff(path, before, data)})

    def _check_adrs(self, adrs: Sequence[Adr]) -> None:
        """Stop if the disk has a new ADR in another file: it would be there twice.

        With the pull request merged, the ADRs wait on the disk for another one,
        and meanwhile ``main`` may take their number.
        """
        if not self.merged:
            return
        for adr, file in moved_adrs(self.checkout.root, self.milestone, adrs):
            raise self._stop(
                "adr-en-otro-fichero",
                f"el ADR de «{adr.decision}» está en el disco en «{file}» y ahora le "
                f"toca «{adr.file}», porque {MAIN} ha cambiado. Aparta lo que escribió "
                f"el cierre («git stash -u»), trae {MAIN} («git pull --ff-only») y "
                "repite: se vuelve a calcular",
            )

    # ── The checkout, the pull request and the version ──────────────────

    def _check_checkout(self) -> None:
        files = self.plan.files
        if not self.merged:
            self._check_branch(files)
        unexpected = self.checkout.unexpected(files, self.snapshot)
        if unexpected:
            raise self._stop(
                "fichero-distinto",
                "estos ficheros del cierre tienen otros cambios en el disco: "
                f"{shown(unexpected)}",
            )

    def _check_branch(self, files: Changes) -> None:
        current = self.checkout.branch()
        if current != self.branch:
            where = f"en «{current}»" if current else "sin rama"
            raise self._stop(
                "otra-rama", f"esta copia está {where}: ponte en «{self.branch}»"
            )
        if self.checkout.head() != self.base:
            if files and self.checkout.is_closing_commit(
                self.base, files, self.temporary
            ):
                self.committed = True
            elif not self.checkout.contains("HEAD", self.base):
                raise self._stop(
                    "rama-distinta",
                    f"«{self.branch}» no tiene el último commit del PR: ejecuta "
                    "«git pull --ff-only» y repite",
                )
            else:
                raise self._stop(
                    "commits-sin-subir",
                    f"«{self.branch}» tiene commits que no están en el PR "
                    f"({shown(self.checkout.ahead(self.base))}): súbelos para que "
                    "Pedro los revise, o quítalos",
                )
        allowed = set() if self.committed else set(files)
        others = [path for path in self.checkout.changed() if path not in allowed]
        if others:
            raise self._stop(
                "arbol-sucio",
                f"hay cambios que no son del cierre: {shown(others)}. Haz commit o "
                "déjalos aparte y repite",
            )
        self._check_origin()

    def _check_origin(self) -> None:
        """Both the push and the fetch use the session of the GitHub CLI."""
        remote = Remote(
            self.checkout.root,
            self.config,
            self.system,
            self.client,
            True,
            False,
            (),
            lambda _: None,
        )
        problem = read_origin(remote)
        if problem is None and not remote.origin:
            problem = "no hay un remoto «origin»"
        problem = problem or origin_user_problem(remote)
        if problem is not None:
            raise self._stop("origin", problem)

    def _check_pull(self) -> None:
        number = self.pull_number
        if self.merged:
            self._step("pr", OK, f"el PR #{number} ya está fusionado: se sigue")
            return
        self._read_required()
        self._check_behind(self.base)
        state, detail = self._checks_state(self.base)
        if state == _RED:
            raise self._stop("ci-rojo", f"en el PR #{number}, {detail}")
        self._step("pr", OK, f"el PR #{number} está abierto y al día ({detail})")

    def _read_required(self) -> None:
        try:
            rules = self.client.get_all(f"{self.base_path}/rules/branches/{MAIN}")
        except RateLimited:
            raise
        except GitHubError as error:
            if error.status != 403:
                raise
            self._warn(
                "reglas-ocultas",
                f"GitHub no deja leer las reglas de {MAIN}: solo se exige «{CHECK}»",
            )
            return
        for rule in rules:
            if rule.get("type") != "required_status_checks":
                continue
            checks = (rule.get("parameters") or {}).get("required_status_checks") or []
            for check in checks:
                if check["context"] not in self.required:
                    self.required.append(check["context"])

    def _check_behind(self, sha: str) -> None:
        compared = self.client.get(f"{self.base_path}/compare/{MAIN}...{sha}")
        if compared.get("behind_by") != 0:
            raise self._stop(
                "rama-por-detras",
                f"«{self.branch}» va por detrás de {MAIN}: ponla al día en el PR",
            )

    def _checks_state(self, sha: str) -> tuple[str, str]:
        """How the checks of a commit are, and the words for it.

        A required check has to be there. Any other check or commit status that is
        there counts too: the ruleset may not require it (P14). Only ``CHECK`` cannot
        be skipped. The combined ``state`` is not used: it is ``pending`` when there
        are no statuses.
        """
        commit = f"{self.base_path}/commits/{sha}"
        runs, all_runs = self._listed(f"{commit}/check-runs", "check_runs")
        statuses, all_statuses = self._listed(f"{commit}/status", "statuses")
        running: list[str] = []
        for run in runs:
            name = run["name"]
            allowed = frozenset({"success"}) if name == CHECK else _PASSED
            if run["status"] != "completed":
                running.append(name)
            elif run["conclusion"] not in allowed:
                return _RED, f"el check «{name}» acabó en «{run['conclusion']}»"
        for status in statuses:
            if status["state"] == "pending":
                running.append(status["context"])
            elif status["state"] != "success":
                return _RED, f"el check «{status['context']}» ha fallado"
        present = {run["name"] for run in runs} | {s["context"] for s in statuses}
        running += [name for name in self.required if name not in present]
        if running:
            names = ", ".join(f"«{name}»" for name in dict.fromkeys(running))
            return _RUNNING, f"sin terminar: {names}"
        if not (all_runs and all_statuses):
            return _RUNNING, "GitHub no ha dado todos los checks"
        return _GREEN, "checks en verde"

    def _listed(self, path: str, key: str) -> tuple[list[Mapping[str, Any]], bool]:
        """Every page of a list inside an object, and whether it is complete."""
        found: list[Mapping[str, Any]] = []
        page = 1
        while True:
            answer = self.client.get(path, {"per_page": 100, "page": page})
            found.extend(answer[key])
            if len(found) >= answer["total_count"]:
                return found, True
            if not answer[key]:
                return found, False
            page += 1

    def _check_version_files(self) -> str:
        """Stop if a version file of the project says another version than the tag.

        It reads the files of the commit being closed, and only those that exist.
        Returns what to add to the message of the step.
        """
        files = {
            path: raw
            for path in VERSION_FILES
            if (raw := content(self.snapshot / path)) is not None
        }
        try:
            check = check_versions(files, self.tag)
        except VersionFileError as error:
            raise self._stop(
                "version-ilegible", f"en el commit del cierre, {error}"
            ) from error
        if check.different:
            shown_files = ", ".join(
                f"«{path}» dice {found}" for path, found in check.different
            )
            raise self._stop(
                "version-distinta",
                f"la etiqueta {self.tag} no es v + la versión del proyecto: "
                f"{shown_files}. Sube la versión en el commit del cierre o cambia la "
                "del informe",
            )
        notes = [f"igual en {', '.join(check.same)}"] if check.same else []
        if check.skipped:
            notes.append(f"sin versión que comparar en {', '.join(check.skipped)}")
        return f" ({'; '.join(notes)})" if notes else ""

    def _check_version(self) -> None:
        note = self._check_version_files()
        existing = self._tag_commit()
        if existing is not None and not self.merged:
            raise self._stop(
                "etiqueta-previa",
                f"la etiqueta {self.tag} ya existe (en {existing[:7]}) y el PR sigue "
                "abierto: cambia la versión del informe",
            )
        if existing is not None and existing != self.merge_sha:
            raise self._stop(
                "etiqueta-en-otro-commit",
                f"la etiqueta {self.tag} está en {existing[:7]} y la fusión es "
                f"{self.merge_sha[:7]}: no se publica nada",
            )
        if self.merged:
            others = sorted(
                tag["name"]
                for tag in self.client.get_all(f"{self.base_path}/tags")
                if tag["commit"]["sha"] == self.merge_sha
                and tag["name"] != self.tag
                and _VERSION_TAG.fullmatch(tag["name"])
            )
            if others:
                raise self._stop(
                    "otra-etiqueta",
                    f"la fusión ya tiene la etiqueta {', '.join(others)} y el informe "
                    f"dice {self.tag}: no se crea otra",
                )
        self.tag_exists = existing is not None
        self.release_exists = self._exists(f"releases/tags/{self.tag}") is not None
        if self.release_exists and not self.tag_exists:
            raise self._stop(
                "release-previa", f"la Release {self.tag} existe sin su etiqueta"
            )
        self._step("version", OK, f"la versión es {self.tag}{note}")

    def _exists(self, path: str) -> Any:
        """The answer of a ``GET``, or ``None`` if it is a 404."""
        try:
            return self.client.get(f"{self.base_path}/{path}")
        except GitHubError as error:
            if error.status != 404:
                raise
            return None

    def _tag_commit(self) -> str | None:
        found = self._exists(f"git/ref/tags/{self.tag}")
        if found is None:
            return None
        target = found["object"]
        if target["type"] == "tag":  # an annotated tag points to its own object
            path = f"{self.base_path}/git/tags/{target['sha']}"
            target = self.client.get(path)["object"]
        return str(target["sha"])

    # ── What is already in GitHub ───────────────────────────────────────

    def _read_github(self) -> None:
        plan = self.plan
        if plan.corrections or plan.failures:
            self._read_issues(self.repo)
            for milestone in self.client.get_all(
                f"{self.base_path}/milestones", {"state": "all"}
            ):
                title = milestone["title"].strip().casefold()
                self.milestones.setdefault(title, milestone)
        if plan.lessons:
            self._read_issues(MARKETPLACE_REPO)
        for repo, issues in (
            (self.repo, (*plan.corrections, *plan.failures)),
            (MARKETPLACE_REPO, plan.lessons),
        ):
            for issue in issues:
                numbers = self.marks[repo].get(issue.mark, [])
                if len(numbers) > 1:
                    listed = ", ".join(f"#{n}" for n in sorted(numbers))
                    self._warn(
                        "marca-repetida",
                        f"hay varios issues de «{issue.title}» ({listed}): no se crea "
                        "otro",
                    )
        if plan.corrections:
            self.next_milestone = self._next_title()

    def _read_issues(self, repo: str) -> None:
        if repo in self.marks:
            return
        names = self.client.get_all(f"repos/{repo}/labels")
        self.label_names[repo] = {label["name"].lower() for label in names}
        issues = self.client.get_all(f"repos/{repo}/issues", {"state": "all"})
        self.marks[repo] = marked_issues(issues, self.owner)

    def _next_title(self) -> str:
        """The milestone for the corrections: the next one if it is published."""
        name = f"{SPECS_DIR}/hito-{self.milestone + 1}.tareas.yaml"
        if not (self.snapshot / name).is_file():
            return BACKLOG
        try:
            title: str = load_required(self.snapshot, name, "tareas")["titulo"].strip()
        except UsageError as error:
            raise self._stop("hito-siguiente", str(error)) from error
        return title if title.casefold() in self.milestones else BACKLOG

    def _missing(self, repo: str, issues: Sequence[ClosingIssue]) -> list[ClosingIssue]:
        return [issue for issue in issues if issue.mark not in self.marks[repo]]

    # ── 2 to 5: files and issues ────────────────────────────────────────

    def _write_files(self, changes: Changes) -> None:
        if not self.out.dry_run and not self.committed:
            self.checkout.write(changes)

    def _verdicts(self) -> None:
        changes = self.plan.verdicts
        if not changes:
            self._step("veredictos", UNCHANGED, "los YAML ya los tienen")
            return
        self._write_files(changes)
        count = self.plan.verdict_count
        what = "1 veredicto" if count == 1 else f"{count} veredictos"
        self._files_step("veredictos", f"{what} en {shown(list(changes))}")

    def _adrs(self) -> None:
        if not self.plan.adrs:
            self._step("adrs", UNCHANGED, "no hay ningún ADR que escribir")
            return
        self._write_files(self.plan.adrs)
        self._files_step("adrs", shown(self.plan.adr_files))

    def _files_step(self, name: str, message: str) -> None:
        if self.merged:
            self._step(
                name,
                MANUAL,
                f"{message}: no estaban en el PR ya fusionado. Llévalos a {MAIN} por "
                "otro PR, desde otra rama",
            )
        elif self.committed:
            self._step(name, UNCHANGED, f"{message}: ya en el commit del cierre")
        else:
            self._done(name, message)

    def _corrections(self) -> None:
        issues = self.plan.corrections
        if not issues:
            self._step("correcciones", UNCHANGED, "ninguna decisión que corregir")
            return
        self._issues("correcciones", issues, self.next_milestone)

    def _mini_title(self) -> str:
        return f"Hito {self.milestone}.1 — Corrección"

    def _mini_milestone(self) -> None:
        if not self.plan.failures:
            self._step("mini-hito", UNCHANGED, "ningún fallo funcional")
            return
        self._issues("mini-hito", self.plan.failures, self._mini_title())

    def _issues(self, step: str, issues: Sequence[ClosingIssue], title: str) -> None:
        missing = self._missing(self.repo, issues)
        if not missing:
            self._step(step, UNCHANGED, f"sus {len(issues)} issues ya existen")
            return
        self._ensure_labels(missing)
        milestone = self._ensure_milestone(title)
        self._create_issues(self.repo, missing, milestone)
        count = f"{len(missing)} de {len(issues)} issues"
        self._done(step, f"{count} en el milestone «{title}»")

    def _ensure_labels(self, issues: Sequence[ClosingIssue]) -> None:
        existing = self.label_names[self.repo]
        needed = {issue.label for issue in issues}
        for label in labels.BASE_LABELS:
            if label.name in needed and label.name not in existing:
                self._send(
                    f"crear la etiqueta «{label.name}»",
                    "POST",
                    f"{self.base_path}/labels",
                    {
                        "name": label.name,
                        "color": label.color,
                        "description": label.description,
                    },
                )
                existing.add(label.name)

    def _ensure_milestone(self, title: str) -> Any:
        found = self.milestones.get(title.casefold())
        if found is None:
            created = self._send(
                f"crear el milestone «{title}»",
                "POST",
                f"{self.base_path}/milestones",
                {"title": title},
            )
            return created["number"] if created else NEW_MILESTONE
        if found["state"] != "open":
            self._warn(
                "milestone-cerrado",
                f"el milestone «{found['title']}» está cerrado: los issues nuevos se "
                "le asignan igual",
            )
        return found["number"]

    def _create_issues(
        self, repo: str, issues: Sequence[ClosingIssue], milestone: Any = None
    ) -> None:
        for issue in issues:
            body: dict[str, Any] = {"title": issue.title, "body": issue.body}
            if issue.label in self.label_names[repo]:
                body["labels"] = [issue.label]
            if milestone is not None:
                body["milestone"] = milestone
            self._send(
                f"crear el issue «{issue.title}»", "POST", f"repos/{repo}/issues", body
            )

    # ── 6: the branch, the checks and the merge ─────────────────────────

    def _already_merged(self, name: str) -> bool:
        if self.merged:
            message = f"el PR #{self.pull_number} ya estaba fusionado"
            self._step(name, UNCHANGED, message)
        return self.merged

    def _push(self) -> None:
        if self._already_merged("rama"):
            return
        files = list(self.plan.files)
        if not files:
            self._step("rama", UNCHANGED, "no hay nada que subir")
            return
        message = closing_title(self.milestone)
        orders = [push_order(self.branch)]
        if not self.committed:
            orders = [("add", "--", *files), commit_order(message, files), *orders]
        self.out.git = [shlex.join(["git", *order]) for order in orders]
        if self.out.dry_run:
            self._step("rama", WOULD, "haría el commit del cierre y lo subiría")
            return
        if not self.committed:
            self.checkout.commit(message, files)
            if not self.checkout.is_closing_commit(
                self.base, self.plan.files, self.temporary
            ):
                raise self._stop(
                    "commit-distinto",
                    "el commit del cierre no es el calculado (¿lo cambió un hook?): no "
                    "se ha subido",
                )
        self.head = self.checkout.head()
        self.checkout.push(self.branch)
        self._step("rama", DONE, f"{self.head[:7]} subido a «{self.branch}»")

    def _wait_checks(self) -> None:
        if self._already_merged("ci"):
            return
        if self.out.dry_run:
            if self.plan.files:
                message = "esperaría los checks del commit del cierre"
            else:
                message = f"exigiría los checks en {self.head[:7]}"
            self._step("ci", WOULD, message)
            return
        for attempt in range(CHECK_TRIES + 1):
            state, detail = self._checks_state(self.head)
            if state == _RED:
                raise self._stop("ci-rojo", f"en {self.head[:7]}, {detail}")
            if state == _GREEN:
                self._check_behind(self.head)
                self._step("ci", OK, f"{detail} en {self.head[:7]}")
                return
            if attempt < CHECK_TRIES:
                self.client.wait(CHECK_INTERVAL)
            else:
                minutes = int(CHECK_TRIES * CHECK_INTERVAL // 60)
                raise self._stop(
                    "ci-en-marcha",
                    f"tras {minutes} minutos, {detail}. No ha fallado: cuando "
                    "termine, lanza otra vez la orden",
                )

    def _merge(self) -> None:
        if self._already_merged("fusion"):
            return
        number = self.pull_number
        body = {
            "merge_method": "squash",
            "sha": self.head,
            "commit_title": f"{closing_title(self.milestone)} (#{number})",
            "commit_message": "",
        }
        if self.out.dry_run and self.plan.files:
            body["sha"] = "«el commit del cierre»"
        answered: str | None = None
        try:
            answer = self._send(
                f"fusionar el PR #{number}",
                "PUT",
                f"{self.base_path}/pulls/{number}/merge",
                body,
            )
            if self.out.dry_run:
                self._step("fusion", WOULD, f"fusionaría el PR #{number} por squash")
                return
            if answer.get("merged") is True and _SHA.fullmatch(str(answer.get("sha"))):
                answered = str(answer["sha"])
        except GitHubError as error:
            if isinstance(error, RateLimited) or not _uncertain(error):
                raise
            # Never sent again: only reading says whether GitHub did it.
        # From here on, a failed reading says nothing about the write.
        self.pending_write = ""
        self.merge_sha = self._merged_commit(answered)
        self._step("fusion", DONE, f"PR #{number} fusionado en {self.merge_sha[:7]}")

    def _merged_commit(self, answered: str | None) -> str:
        """The commit of the merge, read from the pull request.

        ``answered`` is the one GitHub gave when it merged, if it said so.
        """
        number = self.pull_number
        if answered:
            known = f"GitHub respondió que fusionó el PR #{number} en {answered[:7]}"
        else:
            known = f"No se sabe si el PR #{number} se ha fusionado"
        problem = found = ""
        for wait in (0.0, *MERGE_READS):
            if wait:
                self.client.wait(wait)
            try:
                pull = self._get_pull()
            except GitHubError as error:
                problem = f"{known}, y no se puede leer el PR: {error.message}"
                if isinstance(error, RateLimited):
                    break
                continue
            if not isinstance(pull, Mapping):
                problem = f"{known}, y la lectura del PR está vacía."
                continue
            if pull.get("merged") is not True:
                problem = f"{known}. El PR aún no aparece como fusionado."
                continue
            if self.out.pull is not None:
                self.out.pull["fusionado"] = True
            known = f"El PR #{number} está fusionado"
            found = str(pull.get("merge_commit_sha"))
            if _SHA.fullmatch(found) is None:
                problem = f"{known}, pero GitHub no da el commit de la fusión."
            elif answered in (None, found):
                return found
            else:
                problem = (
                    f"{known}, pero GitHub da dos commits ({str(answered)[:7]} y "
                    f"{found[:7]}): no se etiqueta nada."
                )
        raise self._stop(
            "fusion-dudosa",
            f"{problem} La fusión no se repite: mira el PR y, después, lanza otra vez "
            "la orden",
        )

    # ── 6: the tag and the Release ──────────────────────────────────────

    def _create_tag(self) -> None:
        if self.tag_exists:
            message = f"{self.tag} ya existe en la fusión"
            self._step("etiqueta", UNCHANGED, message)
            return
        path = f"{self.base_path}/git/refs"
        body = {"ref": f"refs/tags/{self.tag}", "sha": self.merge_sha or MERGE_COMMIT}
        if self._allowed("etiqueta", f"crear la etiqueta {self.tag}", path, body):
            self.tag_exists = True
            self._done("etiqueta", self.tag)

    def _create_release(self) -> None:
        if self.release_exists:
            self._step("release", UNCHANGED, f"la Release {self.tag} ya existe")
            return
        commit = self.merge_sha or MERGE_COMMIT
        path = f"{self.base_path}/releases"
        report = f"https://github.com/{self.repo}/blob/{commit}/{self.report_file}"
        body = {
            "tag_name": self.tag,
            "target_commitish": commit,
            "name": self.tag,
            "body": (
                f"Cierre del hito {self.milestone}: {self.title}\n\n"
                f"[Informe del hito]({report})"
            ),
        }
        if not self.tag_exists:
            self.out.commands.append(_command(path, body))
            self._step("release", MANUAL, "después de la etiqueta, lanza su orden")
            return
        if self._allowed("release", f"publicar la Release {self.tag}", path, body):
            self._done("release", self.tag)

    def _allowed(
        self, step: str, what: str, path: str, body: Mapping[str, str]
    ) -> bool:
        """Send a ``POST``; without permission, leave its command to Pedro.

        Hitting the rate limit is also a 403, but it is an error like any other.
        """
        try:
            self._send(what, "POST", path, dict(body))
        except RateLimited:
            raise
        except GitHubError as error:
            if error.status != 403:
                raise
            self.pending_write = ""
            self.out.writes.pop()
            self.out.commands.append(_command(path, body))
            self._step(
                step,
                MANUAL,
                f"esta sesión no puede {what} (HTTP 403): lanza su orden en local",
            )
            return False
        return True

    # ── 7: the lessons ──────────────────────────────────────────────────

    def _lessons(self) -> None:
        issues = self.plan.lessons
        if not issues:
            self._step("lecciones", UNCHANGED, "ninguna lección sobre el método")
            return
        missing = self._missing(MARKETPLACE_REPO, issues)
        if not missing:
            message = f"sus {len(issues)} issues ya existen en {MARKETPLACE_REPO}"
            self._step("lecciones", UNCHANGED, message)
            return
        self._create_issues(MARKETPLACE_REPO, missing)
        self._done(
            "lecciones",
            f"{len(missing)} de {len(issues)} issues en {MARKETPLACE_REPO}",
        )


def _uncertain(error: GitHubError) -> bool:
    """Whether GitHub may have done the write that failed.

    A 2xx here is an answer that could not be read: the write was accepted.
    """
    return error.status is None or error.status >= 500 or error.status < 300


def _text(item: Mapping[str, Any], *keys: str) -> str:
    """A text inside nested objects, or ``""`` (a deleted fork has no ``repo``)."""
    value: Any = item
    for key in keys:
        value = (value or {}).get(key)
    return str(value or "")


def _command(path: str, body: Mapping[str, str]) -> str:
    """The command that sends a ``POST`` by hand, quoted for the shell."""
    fields = [word for key, value in body.items() for word in ("-f", f"{key}={value}")]
    return shlex.join([PROGRAM, "api", "--method", "POST", path, *fields])


def _diff(path: str, before: bytes | None, after: bytes) -> str:
    old = (before or b"").decode("utf-8", "replace").splitlines()
    new = after.decode("utf-8", "replace").splitlines()
    source = path if before is not None else "/dev/null"
    return "\n".join(difflib.unified_diff(old, new, source, path, lineterm=""))
