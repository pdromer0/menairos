"""``menairos informe``: the report Pedro reads and marks to close a milestone (6.2).

:func:`build_report` gathers the six sections of ``docs/specs/hito-N/informe.md``
and :func:`render_report` writes them; :func:`write_report` saves the file.

The file is a contract with ``menairos cierre --aprobar``, which reads what Pedro
marked in it, so its shape is fixed (hito-0.md 6.2):

* before the first section, a ``Versión: pendiente`` line, which Pedro changes to
  the version to publish (``3.0.0``);
* each marked decision is a ``### T-05-D1`` heading and, after it, a
  ``Veredicto: pendiente`` line (``aceptada``, ``corregir`` or ``elevar-a-adr``);
* each check of «Validación funcional» is a ``- [ ]`` item: ``[x]`` when it works
  (a 👁 may add ``nota: …`` after its text) and ``[!]`` with ``fallo: …`` when it
  does not;
* the last section, «Lecciones del método», says «Ninguna.» until Pedro writes a
  list, one item for each lesson about Menairos.

Text that somebody else wrote (a decision, an entry of the annex) goes quoted,
so a ``Veredicto:`` or a heading inside it is not read as part of the structure.
Nothing from GitHub is copied: see :mod:`menairos.milestone_metrics`.

The order is deliberate: first what needs no network (decisions, the section of
checks, an old report), then GitHub, and last the commands of the ✅ checks, the
slow part.
"""

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from menairos import closing_adjustments as ca
from menairos import (
    closing_captures,
    closing_n1,
    closing_proposals,
    guardrails,
    markdown,
    spec_metrics,
    spec_report_files,
)
from menairos import closing_checks as cc
from menairos.annex import ENTRY, task_files
from menairos.app_comments import Trip, programs_text
from menairos.closing_checks import COMMAND_TIMEOUT as COMMAND_TIMEOUT
from menairos.closing_checks import CommandRunner
from menairos.closing_data import NO_CONSUMPTION, Collected, Consumption, collect
from menairos.decision_validation import validate_decisions
from menairos.environment import core
from menairos.github import ForbiddenRequest, GitHub, GitHubError
from menairos.inert_keys import INERT_MODULES
from menairos.milestone_metrics import Metrics
from menairos.schemas import apply_defaults, is_marked
from menairos.spec_validation import (
    CONFIG_FILE,
    FUNCTIONAL_SECTION,
    SPECS_DIR,
    Finding,
    UsageError,
    check_command,
    check_functional_section,
    load_required,
    read_markdown,
    section_checks,
)

REPORT_NAME = "informe.md"

PENDING = "pendiente"
DECISION_LINES = (">", "- Tarea: ")
"""How the lines of a decision begin, between its heading and its verdict."""
VERSION_LABEL = "Versión:"
LESSONS_SECTION = "Lecciones del método"
NO_LESSONS = "Ninguna."
LESSONS_HELP = (
    "Cambia «Ninguna.» por una lista, con un elemento `- …` por lección sobre "
    "Menairos: `menairos cierre --aprobar` abre un issue por cada una en el repo de "
    "Menairos."
)
TRIGGERS = {
    "mutante": "más de 2 versiones incorrectas por tarea, o el árbol se ensucia (5.7)",
}
"""The triggers that are written down. The v2 script that checked them is not here."""
NO_TRIGGER = "sin disparador definido"
BY_HAND = "a mano"

_DECISION_HEADING = re.compile(r"### (T-[0-9]{2,3}-D[1-9][0-9]*)")
_VERDICT = re.compile(r"Veredicto:\s*(\S.*)")
_LABEL = re.compile(r"\*\*([^*]+)\*\*(.*)")
_DEVIATION_LABELS = ("Diferencias con", "Desviaci")
_MAX_LOST = 5


@dataclass(frozen=True)
class MarkedDecision:
    """A decision that is hard to revert or of high impact, with its verdict."""

    id: str
    task: str
    decision: str
    reason: str
    alternatives: tuple[str, ...]
    reversibility: str
    impact: str
    decided_by: str
    verdict: str
    by_reviewer: bool = False


@dataclass(frozen=True)
class DecisionsSummary:
    """How many decisions the milestone has, and the marked ones in full.

    ``unknown`` are ids the reviewer marked that no decisions file has.
    """

    total: int
    by_pedro: int
    by_agent: int
    marked: tuple[MarkedDecision, ...]
    unknown: tuple[str, ...] = ()


@dataclass(frozen=True)
class Check:
    """A check of «Validación funcional».

    ``passed`` is ``None`` for a 👁 check (Pedro's). A ✅ has its ``id`` and its
    ``result`` (:mod:`menairos.closing_checks`); ``passed`` is whether it is
    ``pasa``, and ``note`` says why it is not.
    """

    line: int
    text: str
    command: str | None
    passed: bool | None
    note: str | None = None
    id: str | None = None
    result: str | None = None

    @property
    def automatic(self) -> bool:
        """True for a ✅ check: the agent runs it."""
        return self.text.startswith("✅")


@dataclass(frozen=True)
class AnnexBlock:
    """A block of an annex entry: its task, its label and its lines as written."""

    task: str
    label: str
    lines: tuple[str, ...]


@dataclass(frozen=True)
class ModuleRow:
    """A module of ``[modulos]``: its state and its written trigger."""

    name: str
    state: str
    trigger: str


@dataclass(frozen=True)
class MilestoneReport:
    """What ``menairos informe`` found. With ``errors`` nothing is written."""

    milestone: int
    file: str
    decisions: DecisionsSummary
    checks: tuple[Check, ...]
    metrics: Metrics
    annex: tuple[AnnexBlock, ...]
    modules: tuple[ModuleRow, ...]
    errors: tuple[Finding, ...]
    consumption: Consumption = NO_CONSUMPTION
    trips: tuple[Trip, ...] = ()
    """The trip of the milestone (``hito-sesiones``), if it was reached."""
    adjustments: tuple[ca.Adjustment, ...] = ()
    """The proposed adjustments of ``menairos.toml``: the script of T-19."""
    spec_metrics: tuple[tuple[str, str], ...] = ()
    """The metrics of the specification as ``(label, value)``, from the summary of the
    report of ``/validar-spec`` (T-11); empty only in a report built by hand."""
    captures: closing_captures.Outcome | None = None
    """The captures of a web project (T-16); ``None`` in any other, whose report
    has no section for them."""

    @property
    def ok(self) -> bool:
        """True if there are no errors (a failed ✅ check is not one)."""
        return not self.errors

    @property
    def failed(self) -> tuple[Check, ...]:
        """The ✅ checks that did not pass."""
        return tuple(c for c in self.checks if c.automatic and not c.passed)


def build_report(
    root: Path,
    milestone: int,
    *,
    client: GitHub | None = None,
    runner: CommandRunner | None = None,
    data: Collected | None = None,
) -> MilestoneReport:
    """Gather the report of ``milestone`` under ``root``.

    With ``data`` (``--datos``, in the session of ``cerrar``) nothing is asked
    of GitHub and no command is run: each ✅ takes the result that ``--comprobacion``
    saved, or ``no-ejecutada``.

    Raises :class:`UsageError` (exit code 2 in the CLI) if ``menairos.toml`` or
    the milestone's tasks file is missing or invalid. Anything else that stops
    the report (invalid decisions, a section of checks that breaks E10, a report
    with marks that would be lost, GitHub failing) is one of its ``errors``.
    """
    if not root.is_dir():
        raise UsageError(f"la raíz «{root}» no existe o no es una carpeta")
    root = Path(os.path.normpath(root))
    config = apply_defaults("menairos", load_required(root, CONFIG_FILE, "menairos"))
    tasks_file = f"{SPECS_DIR}/hito-{milestone}.tareas.yaml"
    tasks = load_required(root, tasks_file, "tareas")["tareas"]
    spec_file = f"{SPECS_DIR}/hito-{milestone}.md"
    file = f"{SPECS_DIR}/hito-{milestone}/{REPORT_NAME}"

    decisions, errors = read_decisions(root, milestone)
    errors += check_functional_section(root, spec_file)
    own_annexes, unreadable = _read_task_annexes(root, milestone)
    errors += unreadable
    modules = _modules(config)
    nothing = Metrics((), 0)
    if errors:
        return MilestoneReport(
            milestone, file, decisions, (), nothing, (), modules, tuple(errors)
        )

    saved = data is not None
    pairs = [(task["id"], task["rama"]) for task in tasks]
    try:
        if data is None:
            reader = client if client is not None else GitHub(read_only=True)
            data = collect(reader, config["proyecto"]["repo"], milestone, pairs)
    except GitHubError as error:
        found = Finding("I02", error.message, "", "")
        return MilestoneReport(
            milestone, file, decisions, (), nothing, (), modules, (found,)
        )
    except ForbiddenRequest as error:
        message = f"La CLI rechazó una petición antes de enviarla: {error}"
        found = Finding("I02", message, "", "")
        return MilestoneReport(
            milestone, file, decisions, (), nothing, (), modules, (found,)
        )

    metrics, usage = data.metrics, data.consumption
    decisions, errors = read_decisions(root, milestone, data.marks)
    errors += _marks_lost(root, file, decisions)
    if errors:
        return MilestoneReport(
            milestone, file, decisions, (), nothing, (), modules, tuple(errors)
        )
    document = read_markdown(root / spec_file)
    assert isinstance(document, markdown.Document)  # check_functional_section read it
    checks = _run_checks(root, document, runner, milestone if saved else None)
    # Like the ✅ checks: run here in full, read back with --datos (T-16).
    if saved:
        shots = closing_captures.load(root, milestone, config)
    else:
        shots = closing_captures.take(root, milestone, config, runner)
    annex = _annex(document) + _task_annex(own_annexes)
    trips = guardrails.milestone(usage.task_sessions, len(tasks), config)
    adjustments = closing_proposals.propose(
        root,
        milestone,
        config,
        (root / CONFIG_FILE).read_text(encoding="utf-8"),
        apply_defaults("tareas", load_required(root, tasks_file, "tareas"))["tareas"],
        usage,
    )
    return MilestoneReport(
        milestone,
        file,
        decisions,
        checks,
        metrics,
        annex,
        modules,
        (),
        usage,
        tuple(trips),
        adjustments,
        _spec_metrics(root, milestone),
        shots,
    )


def _spec_metrics(root: Path, milestone: int) -> tuple[tuple[str, str], ...]:
    """The metrics of the specification, from the summary of the report of
    ``/validar-spec`` (format 2). A milestone without one, or with one that does not
    follow the format, has none: ``sin dato`` in each line, and no error (T-11)."""
    found = spec_report_files.read_format2(root, milestone)
    if found is None or found[1]:
        return tuple((label, spec_metrics.NO_DATA) for label in spec_metrics.LABELS)
    return spec_metrics.read_summary(found[0].summary)


def write_report(root: Path, report: MilestoneReport) -> Path:
    """Save the rendered report, creating its folder. ``report`` must have no errors."""
    path = Path(os.path.normpath(root)) / report.file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_report(report), encoding="utf-8", newline="\n")
    return path


def write_correction(root: Path, report: MilestoneReport) -> Path:
    """Write the YAML of the N.1 of ``report``, or delete it with no failure.

    Only the path of Actions calls it (``--datos``, P14). ``report`` must have no
    errors.
    """
    root = Path(os.path.normpath(root))
    tasks = load_required(
        root, f"{SPECS_DIR}/hito-{report.milestone}.tareas.yaml", "tareas"
    )["tareas"]
    failed = [
        closing_n1.Failed(c.id, c.text, cc.Record(c.id, c.result))
        for c in report.checks
        if c.id is not None and c.result is not None
    ]
    document = closing_n1.correction(report.milestone, tasks, failed)
    return closing_n1.write(root, report.milestone, document)


# ── Decisions ───────────────────────────────────────────────────────────────


def read_decisions(
    root: Path,
    milestone: int,
    reviewer: Mapping[str, Sequence[str]] | None = None,
) -> tuple[DecisionsSummary, list[Finding]]:
    """The marked decisions of the milestone, or what ``decisiones validar`` says.

    A decision is marked if it is hard to revert or of high impact, or if the
    reviewer marked it: ``reviewer`` has those ids by task
    (:func:`menairos.milestone_metrics.reviewer_marks`, T-08).
    """
    validated = validate_decisions(root, milestone)
    if not validated.ok:
        return DecisionsSummary(0, 0, 0, ()), list(validated.errors)
    flagged = {d for ids in (reviewer or {}).values() for d in ids}
    seen: set[str] = set()
    marked: list[MarkedDecision] = []
    for summary in validated.files:
        document = load_required(root, summary.file, "decisiones")
        for item in document["decisiones"]:
            seen.add(item["id"])
            by_reviewer = item["id"] in flagged
            if not is_marked(item) and not by_reviewer:
                continue
            marked.append(
                MarkedDecision(
                    id=item["id"],
                    task=document["tarea"],
                    decision=item["decision"].strip(),
                    reason=item["motivo"].strip(),
                    alternatives=tuple(a.strip() for a in item["alternativas"]),
                    reversibility=item["reversibilidad"],
                    impact=item["impacto"],
                    decided_by=item["decidido_por"],
                    verdict=item.get("revision", PENDING),
                    by_reviewer=by_reviewer,
                )
            )
    summary_of = DecisionsSummary(
        validated.total,
        validated.by_pedro,
        validated.by_agent,
        tuple(marked),
        tuple(sorted(flagged - seen)),
    )
    return summary_of, []


def _marks_lost(root: Path, file: str, decisions: DecisionsSummary) -> list[Finding]:
    """Refuse to overwrite a report whose marks the new one would not carry.

    A verdict is carried when the YAML already holds it (after ``--aprobar``);
    the version, a 👁 box, a ``[!]`` and a lesson never are. Pedro's work is not
    merged in: he deletes the file to regenerate it.
    """
    path = Path(root) / file
    if not path.is_file():
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError, UnicodeDecodeError:
        message = f"ya existe y no se puede leer: no se sobrescribe «{file}»"
        return [Finding("I01", message, file, "")]
    carried = {d.id: d.verdict for d in decisions.marked}
    lost: list[str] = []
    current: str | None = None
    answered = False
    section: str | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        line = line.rstrip()
        if line.startswith("## "):
            current, section = None, line.removeprefix("## ").strip()
        elif section is None and line.startswith(VERSION_LABEL):
            version = line.removeprefix(VERSION_LABEL).strip()
            if version not in ("", PENDING):
                lost.append(f"la versión {version}")
        elif section == LESSONS_SECTION:
            if line not in ("", LESSONS_HELP, NO_LESSONS):
                lost.append(f"la línea {number}")
            continue
        if heading := _DECISION_HEADING.fullmatch(line):
            current, answered = heading[1], False
        elif (verdict := _VERDICT.fullmatch(line)) and current is not None:
            answered = True
            if verdict[1] not in (PENDING, carried.get(current)):
                lost.append(f"{current}: {verdict[1]}")
        elif line.startswith(("- [!]", "- [x] 👁", "- [X] 👁")) or (
            # A note next to a verdict.
            current is not None
            and line
            and (answered or not line.startswith(DECISION_LINES))
        ):
            lost.append(f"la línea {number}")
    if not lost:
        return []
    shown = ", ".join(lost[:_MAX_LOST]) + ("…" if len(lost) > _MAX_LOST else "")
    message = (
        f"«{file}» ya tiene marcas de Pedro que se perderían ({shown}): "
        "bórralo si quieres regenerarlo"
    )
    return [Finding("I01", message, file, "")]


# ── Checks ──────────────────────────────────────────────────────────────────


def _section_checks(document: markdown.Document) -> list[tuple[int, str, str | None]]:
    """(line, text, id) of each check of «Validación funcional», in order."""
    heading = next(h for h in document.headings if h.text == FUNCTIONAL_SECTION)
    found = section_checks(document, heading)
    ids = cc.check_ids([text for _, text in found])
    return [(line, text, check) for (line, text), check in zip(found, ids, strict=True)]


def _run_checks(
    root: Path,
    document: markdown.Document,
    runner: CommandRunner | None,
    saved: int | None = None,
) -> tuple[Check, ...]:
    """Run each ✅ or, with ``saved`` (the milestone), read what was saved for it."""
    machine = runner
    checks: list[Check] = []
    for line, text, check in _section_checks(document):
        command = check_command(text) if check is not None else None
        if check is None or command is None:
            checks.append(Check(line, text, None, None))
            continue
        if saved is not None:
            outcome = cc.load(root, saved, check, command)
        else:
            machine = machine if machine is not None else core.default_system()
            outcome = cc.run(command, root, machine)
        checks.append(
            Check(
                line,
                text,
                command,
                outcome.result == cc.PASS,
                outcome.note,
                check,
                outcome.result,
            )
        )
    return tuple(checks)


def run_check(
    root: Path, milestone: int, check: str, runner: CommandRunner | None = None
) -> tuple[Check, Path]:
    """Run the ✅ ``check`` (``V3``) of ``milestone`` and save its result.

    Raises :class:`UsageError` if the milestone's section is not valid or has no
    such check.
    """
    root = Path(os.path.normpath(root))
    spec_file = f"{SPECS_DIR}/hito-{milestone}.md"
    if errors := check_functional_section(root, spec_file):
        raise UsageError("; ".join(f.message for f in errors))
    document = read_markdown(root / spec_file)
    assert isinstance(document, markdown.Document)  # check_functional_section read it
    for line, text, found in _section_checks(document):
        command = check_command(text) if found == check else None
        if command is None:
            continue
        machine = runner if runner is not None else core.default_system()
        outcome = cc.run(command, root, machine)
        path = cc.save(root, milestone, check, command, outcome)
        done = Check(
            line,
            text,
            command,
            outcome.result == cc.PASS,
            outcome.note,
            check,
            outcome.result,
        )
        return done, path
    raise UsageError(f"el hito {milestone} no tiene la comprobación ✅ «{check}»")


# ── The annex ───────────────────────────────────────────────────────────────


def _annex(document: markdown.Document) -> tuple[AnnexBlock, ...]:
    """The «Pendiente» and «Diferencias con…» / «Desviaci…» blocks of each entry.

    An entry is a level-3 heading that starts with a task id; a block starts at a
    line that opens with a bold label and runs to the next one. Lines inside code
    never open a block.
    """
    found: list[AnnexBlock] = []
    for heading in document.headings:
        entry = ENTRY.match(heading.text)
        if heading.level == 3 and entry is not None:
            found += _blocks(entry[1], document.section(heading))
    return tuple(found)


def _read_task_annexes(
    root: Path, milestone: int
) -> tuple[list[tuple[str, markdown.Document]], list[Finding]]:
    """The annex files of each task, as (task, document), and those unreadable."""
    documents: list[tuple[str, markdown.Document]] = []
    errors: list[Finding] = []
    for path in task_files(root, milestone):
        document = read_markdown(path)
        if isinstance(document, str):
            file = path.relative_to(root).as_posix()
            errors.append(Finding("I03", f"el anexo {document}", file, ""))
        else:
            # The name is text of somebody: on one line, it cannot add structure.
            documents.append((" ".join(path.stem.split()), document))
    return documents, errors


def _task_annex(
    documents: Sequence[tuple[str, markdown.Document]],
) -> tuple[AnnexBlock, ...]:
    """The blocks of the files of each task: the whole file is its entry.

    The task is the file's name, so a file without its heading loses nothing; a
    heading of level 3 or above ends the open block, as in ``hito-N.md``.
    """
    found: list[AnnexBlock] = []
    for task, document in documents:
        breaks = frozenset(h.line for h in document.headings if h.level <= 3)
        found += _blocks(task, document.lines, breaks)
    return tuple(found)


def _blocks(
    task: str,
    lines: Sequence[markdown.Line],
    breaks: frozenset[int] = frozenset(),
) -> list[AnnexBlock]:
    """The wanted blocks of one entry; a line of ``breaks`` ends the open one."""
    found: list[AnnexBlock] = []
    label: str | None = None
    body: list[str] = []

    def close() -> None:
        while body and not body[-1].strip():
            body.pop()
        while body and not body[0].strip():
            body.pop(0)
        if label is not None and body and _wanted(label):
            found.append(AnnexBlock(task, label, tuple(body)))

    for line in lines:
        if line.number in breaks:
            close()
            label, body = None, []
            continue
        opens = None if line.in_code else _LABEL.fullmatch(line.text.rstrip())
        if opens is not None and opens[2].strip() and not opens[2].startswith(" ("):
            opens = None  # bold text that starts a paragraph, not a label
        if opens is not None:
            close()
            label, body = opens[1].strip(), []
            if rest := opens[2].strip():
                body.append(rest)
        else:
            body.append(line.text.rstrip())
    close()
    return found


def _wanted(label: str) -> bool:
    return label == "Pendiente" or label.startswith(_DEVIATION_LABELS)


# ── Modules ─────────────────────────────────────────────────────────────────


def _modules(config: Mapping[str, Any]) -> tuple[ModuleRow, ...]:
    return tuple(
        ModuleRow(
            name,
            "sin efecto" if name in INERT_MODULES else state,
            TRIGGERS.get(name, NO_TRIGGER),
        )
        for name, state in config["modulos"].items()
    )


# ── The text of the report ──────────────────────────────────────────────────


def render_report(report: MilestoneReport) -> str:
    """The Markdown of ``informe.md``."""
    out = [
        f"# Informe del hito {report.milestone}",
        "",
        f"<!-- Lo genera `menairos informe {report.milestone}`. Marca tus veredictos "
        "aquí mismo (6.2); `menairos cierre --aprobar` los lee. -->",
        "",
        f"Cambia `{VERSION_LABEL} {PENDING}` por la versión que se publica "
        "(`X.Y.Z`): la etiqueta y la Release serán `vX.Y.Z`.",
        "",
        f"{VERSION_LABEL} {PENDING}",
        "",
        *_decisions_section(report.decisions),
        *_checks_section(report.checks),
        *_captures_section(report.captures),
        *_metrics_section(report.metrics),
        *_spec_metrics_section(report.milestone, report.spec_metrics),
        *_consumption_section(report.consumption, report.trips),
        *_annex_section(report.annex),
        *_modules_section(report.modules),
        *ca.section(report.adjustments),
        *_lessons_section(),
    ]
    return "\n".join(out).rstrip("\n") + "\n"


def _quote(text: str) -> list[str]:
    return [f"> {line}".rstrip() for line in text.splitlines()]


def _decisions_section(decisions: DecisionsSummary) -> list[str]:
    flagged = sum(1 for d in decisions.marked if d.by_reviewer)
    out = [
        "## Decisiones marcadas",
        "",
        f"{decisions.total} decisiones en el hito ({decisions.by_pedro} de Pedro, "
        f"{decisions.by_agent} del agente); {len(decisions.marked)} marcadas, "
        "difíciles de revertir o de impacto alto"
        + (f" o señaladas por el revisor ({flagged})" if flagged else "")
        + ".",
        "",
    ]
    if decisions.unknown:
        unknown = ", ".join(f"`{d}`" for d in decisions.unknown)
        out += [
            f"El revisor marcó decisiones que no están en los ficheros: {unknown}.",
            "",
        ]
    if not decisions.marked:
        return [*out, "Ninguna decisión marcada.", ""]
    out += [
        "Cambia cada `Veredicto: pendiente` por `aceptada`, `corregir` o "
        "`elevar-a-adr`.",
        "",
    ]
    for item in decisions.marked:
        out += [
            f"### {item.id}",
            "",
            f"- Tarea: {item.task} · Decidida por: {item.decided_by} · "
            f"Reversibilidad: {item.reversibility} · Impacto: {item.impact}"
            + (" · Marcada por el revisor" if item.by_reviewer else ""),
            "",
            *_quote(f"**Decisión:** {item.decision}"),
            ">",
            *_quote(f"**Motivo:** {item.reason}"),
            ">",
            "> **Alternativas:**",
            *(line for alt in item.alternatives for line in _quote(f"- {alt}")),
            "",
            f"Veredicto: {item.verdict}",
            "",
        ]
    return out


def _checks_section(checks: Sequence[Check]) -> list[str]:
    out = [
        "## Validación funcional",
        "",
        "El agente ha ejecutado cada ✅: `[x]` es que su orden pasó. Las 👁 son tuyas: "
        "marca `[x]` lo que funciona (con un matiz, añade `nota: …` detrás), o cambia "
        "`[ ]` por `[!]` y añade `fallo: …` con lo que has visto.",
        "",
        "En el PR de cierre de Actions, marca cada ✅ por su id en tu «Request "
        "changes»: `V2: al siguiente hito` para una que falla, y `V3: relanzar`, "
        "`V3: pasa` o `V3: falla` para una no-ejecutada.",
        "",
    ]
    for check in checks:
        box = "x" if check.passed else " "
        out.append(f"- [{box}] {check.text}")
        if check.id is not None and check.result is not None:
            out.append(cc.Record(check.id, check.result).line())
        if check.automatic and not check.passed:
            out.append(f"{cc.INDENT}No pasa: {check.note}.")
    return [*out, ""]


CAPTURES_SECTION = "Capturas"


def _captures_section(shots: closing_captures.Outcome | None) -> list[str]:
    """The captures of a web project, next to the report; nothing for any other."""
    if shots is None:
        return []
    out = [
        f"## {CAPTURES_SECTION}",
        "",
        "Las hacen los tests de navegador al cerrar el hito, con datos de prueba "
        "(`menairos informe N --capturas`). Están en `capturas/`, junto a este "
        "informe.",
        "",
    ]
    if shots.accepted:
        for name in shots.accepted:
            out += [f"![{name.removesuffix('.png')}](capturas/{name})", ""]
    else:
        out += [f"Sin capturas: {shots.why()}.", ""]
    if shots.rejected:
        out += ["Rechazadas, que no se publican:", ""]
        out += [f"- {rejected.text()}." for rejected in shots.rejected]
        out.append("")
    return out


def _metrics_section(metrics: Metrics) -> list[str]:
    with_pr = sum(1 for t in metrics.tasks if t.pulls)
    merged = sum(1 for t in metrics.tasks for p in t.pulls if p.state == "fusionado")
    out = [
        "## Métricas",
        "",
        f"{len(metrics.tasks)} tareas; {with_pr} con PR, de ellos {merged} fusionados. "
        f"PR descartados por su autor o su rama: {metrics.ignored}.",
        "",
        "| Tarea | PR | Estado | Abierto → fusionado | Plan aprobado | N3 | Rondas "
        "| Ajustes |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for task in metrics.tasks:
        if not task.pulls:
            out.append(f"| {task.task} | sin PR | — | — | — | — | — | — |")
        for pull in task.pulls:
            out.append(
                f"| {task.task} | [#{pull.number}]({pull.url}) | {pull.state} | "
                f"{pull.elapsed} | {pull.plan_approved} | {pull.n3} | "
                f"{pull.changes_requested} | {'sí' if pull.adjusted else 'no'} |"
            )
    return [*out, ""]


SPEC_METRICS_SECTION = "Métricas de la especificación"


def _spec_metrics_section(
    milestone: int, metrics: Sequence[tuple[str, str]]
) -> list[str]:
    """The metrics of ``/crear-spec`` and ``/validar-spec``, copied from the summary of
    the report of ``/validar-spec`` (T-11). Each line is read and written again: what
    the summary says is never copied as it is."""
    metrics = metrics or tuple((n, spec_metrics.NO_DATA) for n in spec_metrics.LABELS)
    return [
        f"## {SPEC_METRICS_SECTION}",
        "",
        f"Salen del Resumen de `docs/specs/revision-hito-{milestone}.md`. El tiempo "
        "de Pedro se mide con marcas de hora y es una cota superior; se corrige en "
        "ese informe. Sin un informe de formato 2, todo sale como "
        f"«{spec_metrics.NO_DATA}».",
        "",
        *(f"- **{label}:** {value}" for label, value in metrics),
        "",
    ]


CONSUMPTION_SECTION = "Consumo y guardarraíles"


def _consumption_section(usage: Consumption, trips: Sequence[Trip]) -> list[str]:
    """The metrics comments of the sessions and the budget notices (T-15, T-18)."""
    out = [f"## {CONSUMPTION_SECTION}", ""]
    if not usage.sessions:
        out += ["Ninguna sesión con métricas.", ""]
    else:
        known = [r.metrics.duration_ms for r in usage.sessions]
        turns = [r.metrics.turns for r in usage.sessions]
        out += [
            f"{len(usage.sessions)} sesiones con métricas ({usage.task_sessions} de "
            f"las tareas); duración {_hms(sum(ms for ms in known if ms is not None))}"
            f" y {sum(t for t in turns if t is not None)} turnos, sin dato en "
            f"{sum(1 for ms in known if ms is None)} y "
            f"{sum(1 for t in turns if t is None)}.",
            "",
            "| Tarea | Papel | Intento | Ejecución | Duración | Turnos |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for row in usage.sessions:
            ms, turn = row.metrics.duration_ms, row.metrics.turns
            out.append(
                f"| {row.task} | {row.role} | {row.attempt} | {row.run} | "
                f"{'sin dato' if ms is None else _hms(ms)} | "
                f"{'sin dato' if turn is None else turn} |"
            )
        out += ["", *_tokens(usage), *_session_trips(usage), *_denials(usage)]
        out += _warnings(usage)
    out += ["**Presupuesto del día**", ""]
    if not usage.notices:
        out += ["Ningún aviso.", ""]
    else:
        names = {"presupuesto": "agotado", "presupuesto-aviso": "cerca del tope"}
        out += [f"- {n.day}: {names[n.code]}" for n in usage.notices] + [""]
    out += ["**Hito**", ""]
    if trips:
        out += [f"- Disparo: `{t.code}` · {t.value} de {t.limit}" for t in trips]
    else:
        out.append(f"Sin disparo: {usage.task_sessions} sesiones de las tareas.")
    return [*out, ""]


def _hms(ms: int) -> str:
    seconds = ms // 1000
    return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"


def _tokens(usage: Consumption) -> list[str]:
    totals: dict[str, list[int]] = {}
    for row in usage.sessions:
        for name, *counts in row.metrics.models:
            found = totals.setdefault(name, [0, 0, 0, 0])
            for index, count in enumerate(counts):
                found[index] += count
    if not totals:
        return []
    out = [
        "**Tokens por modelo**",
        "",
        "| Modelo | Entrada | Salida | Caché leída | Caché creada |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name in sorted(totals):
        a, b, c, d = totals[name]
        out.append(f"| `{name}` | {a} | {b} | {c} | {d} |")
    return [*out, ""]


def _session_trips(usage: Consumption) -> list[str]:
    out = ["**Disparos de las sesiones**", ""]
    found = [
        f"- {row.task} · {row.role} · intento {row.attempt}: `{t.code}` · "
        f"{t.value} de {t.limit}"
        for row in usage.sessions
        for t in row.metrics.trips or ()
    ]
    unknown = sum(1 for row in usage.sessions if row.metrics.trips is None)
    out += found or ["Ninguno."]
    if unknown:
        out.append(f"Sin evaluar en {unknown} sesiones.")
    return [*out, ""]


def _denials(usage: Consumption) -> list[str]:
    totals: dict[str, int] = {}
    unknown = 0
    for row in usage.sessions:
        if row.metrics.denials is None:
            unknown += 1
            continue
        for tool, count in row.metrics.denials.items():
            totals[tool] = totals.get(tool, 0) + count
    shown = ", ".join(f"`{tool}` {totals[tool]}" for tool in sorted(totals))
    out = ["**Denegaciones**", "", shown or "Ninguna."]
    if unknown:
        out.append(f"Sin dato en {unknown} sesiones.")
    return [*out, "", *_denied_programs(usage)]


def _denied_programs(usage: Consumption) -> list[str]:
    """The denied orders of ``Bash``, by program and without arguments."""
    totals: dict[str, int] = {}
    unknown = 0
    for row in usage.sessions:
        if row.metrics.programs is None:
            unknown += 1
            continue
        for name, count in row.metrics.programs.items():
            totals[name] = totals.get(name, 0) + count
    out = [
        "**Órdenes denegadas, por programa**",
        "",
        programs_text(totals) or "Ninguna.",
    ]
    if unknown:
        out.append(f"Sin dato en {unknown} sesiones.")
    return [*out, ""]


def _warnings(usage: Consumption) -> list[str]:
    """The warnings of the green runs with their task delivered (H2, T-01)."""
    totals: dict[str, int] = {}
    found: list[str] = []
    unknown = 0
    for row in usage.sessions:
        if row.metrics.warnings is None:
            unknown += 1
            continue
        for code in row.metrics.warnings:
            totals[code] = totals.get(code, 0) + 1
            found.append(f"- {row.task} · {row.role} · intento {row.attempt}: `{code}`")
    out = ["**Avisos de las sesiones**", ""]
    if found:
        shown = ", ".join(f"`{code}` {totals[code]}" for code in sorted(totals))
        out += [f"{len(found)} en total: {shown}.", "", *found]
    else:
        out.append("Ninguno.")
    if unknown:
        out += [""] if found else []
        out.append(f"Sin dato en {unknown} sesiones.")
    return [*out, ""]


def _annex_section(annex: Sequence[AnnexBlock]) -> list[str]:
    out = ["## Desviaciones y pendientes", ""]
    if not annex:
        return [*out, "Ninguna.", ""]
    for block in annex:
        out += [f"**{block.task} · {block.label}**", ""]
        out += _quote("\n".join(block.lines))
        out.append("")
    return out


def _modules_section(modules: Sequence[ModuleRow]) -> list[str]:
    return [
        "## Disparadores del método",
        "",
        "Estado de cada módulo en `menairos.toml` y su disparador escrito. Los "
        "disparadores se evalúan a mano.",
        "",
        "| Módulo | Estado | Disparador | Evaluación |",
        "| --- | --- | --- | --- |",
        *(f"| {m.name} | {m.state} | {m.trigger} | {BY_HAND} |" for m in modules),
        "",
    ]


def _lessons_section() -> list[str]:
    return [f"## {LESSONS_SECTION}", "", LESSONS_HELP, "", NO_LESSONS, ""]
