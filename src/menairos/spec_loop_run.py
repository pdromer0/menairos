"""Runs the loop of ``/validar-spec`` (hito-2.md, «El bucle»; T-07) without a model.

The session of ``/validar-spec`` asks :func:`next_action` what to do, does it (a
review, or one of the two calls of the solver) and gives back what it got
(:func:`save_review`, :func:`record_answer`). The CLI decides everything else with
the table of :mod:`menairos.spec_loop` and writes the report of format 2, the state of
the loop and a commit after each step:

1. **revisar**: the reviewer gets the whole specification (rounds 1 and final) or the
   diff of the round before and the sections it touches (rounds 2 and 3, and the short
   review). What it returns is kept in the state of the loop, and a cut after it does
   not repeat it.
2. **clasificar**: the solver decides each finding without touching anything. The CLI
   parks what touches the piece of an unanswered question of Pedro, counts the
   blockers that count and picks the cell of the table.
3. **aplicar**: only if the cell writes something («Los arregla», or the accepted
   improvements of the column without blockers), the solver applies what it decided.
   A fix that leaves layer 1 red (E15 apart) or touches something else is set aside
   with ``git stash`` and the loop stops; resuming repeats it.

The state of the loop is ``.menairos/bucle-hito-N.json``; with uncommitted changes
that are not the loop's, nothing runs (hito-2.md: «para y pregunta a Pedro»).

Messages are in Spanish, because they are shown to the user.
"""

import contextlib
import json
import os
import re
import shlex
import subprocess
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

from menairos import (
    markdown,
    spec_report,
    spec_report_files,
    spec_review,
    spec_review_codex,
    spec_solver,
)
from menairos.schemas import apply_defaults, load_document
from menairos.spec_loop import (
    COMPLETE,
    REVIEWS,
    ROUND_NAMES,
    Event,
    Facts,
    Piece,
    State,
    StepRefused,
    applies,
    big_task,
    classify,
    parked_on,
    piece,
    step,
)
from menairos.spec_report import Finding, Report
from menairos.spec_report_states import Event as Change
from menairos.spec_report_states import apply as apply_change
from menairos.spec_report_states import finish_validation
from menairos.spec_review_rounds import ReviewRefused
from menairos.spec_validation import (
    CONFIG_FILE,
    UsageError,
    latest_milestone,
    load_required,
    validate_spec,
)

VERSION = 1
REVIEW = "revisar"
CLASSIFY = spec_solver.MODE_CLASSIFY
APPLY = spec_solver.MODE_APPLY
STEPS = (REVIEW, CLASSIFY, APPLY)
BEGIN = "empezar"
"""The action when there is no loop yet."""
TIMEOUT = 120
SCRATCH = ".cache/menairos/bucle/"
"""The loop's scratch folder, from the root: the skill writes there what the
reviewer and the solver answer. It is not a change of the loop nor a foreign one."""
_QUESTION = re.compile(r"¿[^?\w]*\w[^?]*\?")
_CASE = re.compile(r"\((?P<case>B[1-4])\)")
_HUNK = re.compile(
    r"@@ -[0-9]+(?:,[0-9]+)? \+(?P<start>[0-9]+)(?:,(?P<count>[0-9]+))? @@"
)
_TASK_LINE = re.compile(
    r"[ \t]*-[ \t]+id:[ \t]*[\"']?(?P<id>T-[0-9]+[a-z]?)[\"']?[ \t]*$"
)
_OPTION_LETTER = re.compile(r"\A[a-z]\)[ \t]*")


class LoopRefused(Exception):
    """The loop stops here; ``problems`` has one line each, in Spanish.

    ``reason`` is ``ajenos`` (uncommitted changes that are not the loop's),
    ``estado`` (no loop, or another step), ``formato`` (a review that is not valid),
    ``respuesta`` (an answer of the solver that is not valid), ``capa-1`` or
    ``cambios`` (a fix that was set aside) or ``git``. ``set_aside`` is the stash
    where an undone fix went.
    """

    def __init__(
        self, reason: str, problems: Sequence[str], set_aside: str | None = None
    ) -> None:
        self.reason = reason
        self.problems = tuple(problems)
        self.set_aside = set_aside
        super().__init__("\n".join(self.problems))


class ReviewInvalid(LoopRefused):
    """What the reviewer returned does not follow the format: nothing was saved."""

    def __init__(self, problems: Sequence[str]) -> None:
        super().__init__("formato", problems)


# ── The state of the loop ───────────────────────────────────────────────────


@dataclass(frozen=True)
class ReviewItem:
    """A finding of a review, as the reviewer returned it, with its id in the
    report."""

    id: str
    section: str
    """Its section in what the reviewer returned (``Bloqueantes``…)."""
    document: str
    heading: str
    problem: str
    change: str
    case: str
    """``no`` or ``B1``…``B4``."""
    no_converge: bool = False
    big: str | None = None

    @property
    def piece(self) -> Piece:
        return piece(self.document, self.heading)

    @property
    def task(self) -> str | None:
        """The task it marks as big, if it does."""
        return big_task(self.document, self.heading, self.problem)


@dataclass(frozen=True)
class Round:
    """One review of the loop and what came of it."""

    state: State
    start: str | None = None
    """``HEAD`` when its review was saved: the diff of the next round starts here."""
    review: tuple[ReviewItem, ...] | None = None
    counting: int | None = None
    """The blockers that count, once classified."""
    event: str | None = None
    to_apply: tuple[str, ...] = ()
    stopped: bool = False

    @property
    def pieces(self) -> frozenset[Piece]:
        return frozenset(item.piece for item in self.review or ())

    @property
    def big(self) -> frozenset[str]:
        return frozenset(t for t in (item.task for item in self.review or ()) if t)


@dataclass(frozen=True)
class Loop:
    milestone: int
    validation: int
    state: State
    step: str | None
    """What comes next in the round; ``None`` once the loop reached the report."""
    rounds: tuple[Round, ...]

    @property
    def current(self) -> Round:
        return self.rounds[-1]

    @property
    def previous(self) -> Round | None:
        return self.rounds[-2] if len(self.rounds) > 1 else None


def state_file(milestone: int) -> str:
    return f".menairos/bucle-hito-{milestone}.json"


def read_state(root: Path, milestone: int) -> Loop | None:
    """The loop of the milestone, ``None`` if it never started. Raises
    :class:`LoopRefused` (``estado``) if the file cannot be read."""
    path = root / state_file(milestone)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return _loop_from(data, milestone)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise LoopRefused(
            "estado", [f"no se puede leer «{state_file(milestone)}»: {error}"]
        ) from None


def _loop_from(data: dict[str, Any], milestone: int) -> Loop:
    if data["version"] != VERSION or data["hito"] != milestone:
        raise ValueError("no es de esta versión o de este hito")
    step_name = data["paso"]
    if step_name is not None and step_name not in STEPS:
        raise ValueError(f"«{step_name}» no es un paso")
    rounds = tuple(_round_from(item) for item in data["vueltas"])
    return Loop(
        milestone, int(data["validacion"]), State(data["estado"]), step_name, rounds
    )


def _round_from(data: dict[str, Any]) -> Round:
    review = data["revision"]
    return Round(
        State(data["estado"]),
        data["inicio"],
        None if review is None else tuple(ReviewItem(**item) for item in review),
        data["cuentan"],
        data["evento"],
        tuple(data["aplicar"]),
        bool(data["paro"]),
    )


def _state_json(loop: Loop) -> str:
    def item(entry: ReviewItem) -> dict[str, object]:
        return {
            "id": entry.id,
            "section": entry.section,
            "document": entry.document,
            "heading": entry.heading,
            "problem": entry.problem,
            "change": entry.change,
            "case": entry.case,
            "no_converge": entry.no_converge,
            "big": entry.big,
        }

    data = {
        "version": VERSION,
        "hito": loop.milestone,
        "validacion": loop.validation,
        "estado": loop.state.value,
        "paso": loop.step,
        "vueltas": [
            {
                "estado": r.state.value,
                "inicio": r.start,
                "revision": None if r.review is None else [item(i) for i in r.review],
                "cuentan": r.counting,
                "evento": r.event,
                "aplicar": list(r.to_apply),
                "paro": r.stopped,
            }
            for r in loop.rounds
        ],
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


# ── What comes next ─────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Action:
    """What the session does now. ``action`` is :data:`BEGIN`, a step
    (:data:`REVIEW`, :data:`CLASSIFY`, :data:`APPLY`) or the state the loop ended in
    (``informe`` or ``cerrado``)."""

    milestone: int
    action: str
    validation: int | None = None
    state: str | None = None
    round: str | None = None
    reviewer: str | None = None
    brief: str | None = None
    model: dict[str, str] | None = None
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class Progress:
    """What a step left written and committed."""

    milestone: int
    validation: int
    state: str
    step: str | None
    commit: str
    event: str | None = None
    counting: int | None = None
    parked: tuple[str, ...] = ()
    for_pedro: tuple[str, ...] = ()


def next_action(
    root: Path, milestone: int | None = None, today: date | None = None
) -> Action:
    """What the session does now: read only, except a round of changes with nothing
    to review (the round before changed nothing), which saves an empty review and
    moves on.

    With uncommitted changes it stops (``ajenos``), also when they may be the work of
    a cut ``aplicar``: only Pedro knows whether a document was edited by him or by the
    solver. Raises :class:`LoopRefused` and :class:`UsageError`.
    """
    milestone = _milestone(root, milestone)
    loop = _read_state_checked(root, milestone)
    _check_clean(root, milestone, loop)
    if loop is None:
        return Action(milestone, BEGIN)
    if loop.step is None:
        return Action(milestone, loop.state.value, loop.validation, loop.state.value)
    report = _read_report(root, milestone)
    name = ROUND_NAMES[loop.state]
    if loop.step == REVIEW:
        if loop.state not in COMPLETE and not _diff(root, milestone, loop):
            save_review(root, milestone, "", today, _empty=True)
            again = next_action(root, milestone, today)
            nothing = f"la {name} no tenía cambios que revisar: se guardó sin revisor"
            return replace(again, warnings=(nothing, *again.warnings))
        reviewer = _config(root)["revisores"]["spec"]
        brief = review_brief(root, milestone, loop, report)
        return Action(
            milestone,
            REVIEW,
            loop.validation,
            loop.state.value,
            name,
            reviewer,
            brief,
        )
    findings = _solver_findings(loop, report)
    payload = json.dumps(
        {"hallazgos": [f.as_json() for f in findings]}, ensure_ascii=False
    )
    try:
        brief = spec_solver.prepare(root, payload, milestone, loop.step)
    except ReviewRefused as refusal:
        raise LoopRefused(refusal.reason, refusal.problems) from None
    return Action(
        milestone,
        loop.step,
        loop.validation,
        loop.state.value,
        name,
        None,
        brief.text,
        brief.model,
        tuple(brief.warnings),
    )


# ── Starting ────────────────────────────────────────────────────────────────


def begin(
    root: Path,
    milestone: int | None = None,
    today: date | None = None,
    title: str | None = None,
) -> Progress:
    """Start a validation: the report goes on with the next prefix (or starts in
    format 2), the loop is in round 1 and both are committed."""
    milestone = _milestone(root, milestone)
    day = today or date.today()
    loop = _read_state_checked(root, milestone)
    # A validation in course goes on with «siguiente», which also says what a cut
    # step may have left behind: that comes before the check of foreign changes.
    if loop is not None and loop.step is not None:
        raise LoopRefused(
            "estado",
            [
                f"la validación V{loop.validation} sigue en la "
                f"{ROUND_NAMES[loop.state]}: sigue con «menairos spec bucle "
                "siguiente»"
            ],
        )
    _check_clean(root, milestone, None)
    if loop is not None:
        report = _read_report(root, milestone)
        pending = any(f.state in _OF_PEDRO for f in report.findings)
        try:
            outcome = step(loop.state, Event.ANOTHER, Facts(pedro_pending=pending))
        except StepRefused as error:
            raise LoopRefused("estado", [str(error)]) from None
        if outcome.to != State.ROUND_1:
            waiting = [f.id for f in report.findings if f.state in _OF_PEDRO]
            raise LoopRefused(
                "estado",
                [
                    "queda alguna pregunta de Pedro sin responder "
                    f"({', '.join(waiting)}): otra validación espera a sus respuestas"
                ],
            )
    try:
        started = spec_report_files.start_validation(
            root, milestone, day, title or _title(root, milestone)
        )
    except spec_report_files.ReportError as error:
        raise LoopRefused("estado", error.problems) from None
    new = Loop(
        milestone, started.validation, State.ROUND_1, REVIEW, (Round(State.ROUND_1),)
    )
    paths = [started.file, state_file(milestone)]
    if started.set_aside:
        paths.append(started.set_aside)
    if started.withdrawn:
        paths.append(".menairos/estado-spec.toml")
    message = f"docs: empieza la validación V{started.validation} del hito {milestone}"
    commit = _save(root, new, None, paths, message)
    return Progress(milestone, new.validation, new.state.value, new.step, commit)


def _title(root: Path, milestone: int) -> str:
    tasks = load_required(
        root, f"{spec_review.SPECS_DIR}/hito-{milestone}.tareas.yaml", "tareas"
    )
    return f"Revisión del hito {milestone} — {' '.join(str(tasks['titulo']).split())}"


# ── Reviewing ───────────────────────────────────────────────────────────────


def review_brief(root: Path, milestone: int, loop: Loop, report: Report) -> str:
    """The encargo of the reviewer for the round in course."""
    first = report.next_number(loop.validation)
    name = ROUND_NAMES[loop.state]
    lines = [
        f"Revisa la especificación del hito {milestone}, validación "
        f"V{loop.validation}, {name}.",
        f"Raíz del proyecto: {root.resolve()}",
    ]
    if loop.state in COMPLETE:
        lines += [
            "Revisión completa. Documentos (lee solo estos):",
            *(f"- {name}" for name in spec_review.documents(milestone)),
            f"Empieza los ids en {spec_review.finding_id(first)}.",
        ]
        return "\n".join(lines) + "\n"
    diff = _diff(root, milestone, loop)
    lines += [
        "Revisión de cambios: no leas los documentos enteros. Revisa solo los cambios "
        "de la vuelta anterior y las secciones que tocan, que van aquí abajo; cada "
        "hallazgo cita su documento y su sección como aparecen aquí.",
        f"Empieza los ids en {spec_review.finding_id(first)}.",
        "",
        "## Cambios de la vuelta anterior",
        "",
        *_fenced(diff, "diff"),
        "",
        "## Secciones que tocan",
    ]
    for document, title, text in _touched(root, milestone, loop):
        lines += ["", f"### `{document}` § {title}", "", *_fenced(text, "")]
    return "\n".join(lines) + "\n"


def save_review(
    root: Path,
    milestone: int | None,
    text: str,
    today: date | None = None,
    *,
    _empty: bool = False,
) -> Progress:
    """Keep what the reviewer returned for the round in course, and commit it.

    Raises :class:`LoopRefused` (``formato``) without writing if it is not valid.
    """
    milestone = _milestone(root, milestone)
    loop = _at(root, milestone, (REVIEW,))
    report = _read_report(root, milestone)
    items = () if _empty else _review_items(milestone, loop, report, text)
    head = _head(root)
    current = replace(
        loop.current, start=head, review=items, counting=None if items else 0
    )
    loop = replace(loop, rounds=(*loop.rounds[:-1], current), step=CLASSIFY)
    if loop.state in COMPLETE:
        # A complete review sees what the solver decided before it.
        report = replace(
            report,
            findings=tuple(
                replace(f, seen=True, raw=None) if f.seen is False else f
                for f in report.findings
            ),
        )
    name = ROUND_NAMES[loop.state]
    message = f"docs: revisión de la {name} (V{loop.validation}) del hito {milestone}"
    if not items:
        report, loop, _ = _advance(root, loop, report, Event.CLEAN, False, today)
        message = f"{message}, sin hallazgos"
    commit = _save(root, loop, report, _loop_paths(milestone), message)
    return _progress(loop, commit)


def review_with_codex(
    root: Path, milestone: int | None = None, today: date | None = None
) -> Progress:
    """The review of the round in course with Codex, kept as :func:`save_review`
    does. Raises :class:`~menairos.spec_review_codex.CodexUnavailable` and
    :class:`~menairos.spec_review_codex.CodexReportInvalid`."""
    milestone = _milestone(root, milestone)
    action = next_action(root, milestone, today)
    if action.action != REVIEW or action.brief is None:
        raise LoopRefused(
            "estado",
            [
                f"ahora no toca revisar, sino «{action.action}»: mira «menairos "
                "spec bucle siguiente»"
            ],
        )

    def keep(text: str) -> Progress:
        return save_review(root, milestone, text, today)

    return spec_review_codex.review_with(root, action.brief, keep, ReviewInvalid)


def _review_items(
    milestone: int, loop: Loop, report: Report, text: str
) -> tuple[ReviewItem, ...]:
    """The findings of a review, with their ids in the report and what the loop adds
    (``no-converge``, a task marked big)."""
    returned, problems = spec_review.parse(
        text, spec_review.documents(milestone), title=False
    )
    first = report.next_number(loop.validation)
    for item in returned.items:
        if not item.open:
            problems.append(
                f"{item.id}: el revisor solo escribe «abierto», no «{item.state}»"
            )
        if item.number < first:
            problems.append(
                f"{item.id}: los ids empiezan en {spec_review.finding_id(first)}"
            )
        if item.section == spec_review.STOPS and not _QUESTION.search(item.change):
            problems.append(
                f"{item.id}: una parada es una pregunta para Pedro: su "
                "«**Cambio:**» la lleva escrita entre «¿» y «?»"
            )
        if item.section == spec_review.BLOCKERS and not _CASE.match(item.problem):
            problems.append(
                f"{item.id}: un bloqueante empieza por su caso: «(B1)», «(B2)», "
                "«(B3)» o «(B4)»"
            )
    if problems:
        raise ReviewInvalid(problems)
    previous = loop.previous
    before = previous.pieces if previous else frozenset()
    big_before = previous.big if previous else frozenset()
    items: list[ReviewItem] = []
    for item in returned.items:
        case = "no"
        if item.section == spec_review.BLOCKERS:
            found = _CASE.match(item.problem)
            case = found["case"] if found else "no"
        entry = ReviewItem(
            spec_report.finding_id(loop.validation, item.number),
            item.section,
            item.document,
            item.heading.strip(),
            item.problem,
            item.change,
            case,
        )
        big = None
        if entry.task:
            big = (
                spec_solver.BIG_SPLIT
                if entry.task in big_before
                else spec_solver.BIG_MARKED
            )
        # A task split by rule 5 is not also a piece that does not converge.
        no_converge = entry.piece in before and big != spec_solver.BIG_SPLIT
        items.append(replace(entry, no_converge=no_converge, big=big))
    return tuple(items)


# ── The solver ──────────────────────────────────────────────────────────────


def _solver_findings(loop: Loop, report: Report) -> list[spec_solver.Finding]:
    """What the solver gets in the step in course: every finding of the review to
    classify, or those to apply with what it decided."""
    review = {item.id: item for item in loop.current.review or ()}
    if loop.step == CLASSIFY:
        chosen = [(item, item.change) for item in review.values()]
    else:
        chosen = []
        for name in loop.current.to_apply:
            written = report.find(name)
            chosen.append(
                (review[name], written.change if written else review[name].change)
            )
    return [
        spec_solver.Finding(
            item.id,
            None if item.case == "no" else item.case,
            item.document,
            item.heading,
            item.problem,
            change,
            spec_solver.OPEN,
            item.no_converge,
            item.big,
        )
        for item, change in chosen
    ]


def record_answer(
    root: Path, milestone: int | None, text: str, today: date | None = None
) -> Progress:
    """Keep what the solver returned in the step in course, and commit it.

    Classifying may not change anything; applying may only change documents of the
    specification, and layer 1 (E15 apart) has to pass. If not, what changed is set
    aside with ``git stash`` and :class:`LoopRefused` says why: resuming repeats the
    step.
    """
    milestone = _milestone(root, milestone)
    loop = _at(root, milestone, (CLASSIFY, APPLY))
    report = _read_report(root, milestone)
    found = _changes(root, milestone)
    name = ROUND_NAMES[loop.state]
    if loop.step == CLASSIFY and found.changed:
        stash = _set_aside(
            root, found.changed, f"clasificar de la {name} (V{loop.validation})"
        )
        raise LoopRefused(
            "cambios",
            [
                "al clasificar, el solucionador no cambia nada, y cambió: "
                + ", ".join(found.changed)
            ],
            stash,
        )
    findings = _solver_findings(loop, report)
    try:
        answer = spec_solver.check_answer(text, findings, loop=True)
    except ReviewRefused as refusal:
        stash = None
        if found.changed:
            stash = _set_aside(root, found.changed, f"respuesta de la {name}")
        raise LoopRefused("respuesta", refusal.problems, stash) from None
    if loop.step == CLASSIFY:
        report, loop = _classified(root, loop, report, answer, today)
        message = (
            f"docs: clasifica los hallazgos de la {name} (V{loop.validation}) del hito "
            f"{milestone}"
        )
        commit = _save(root, loop, report, _loop_paths(milestone), message)
        return _progress(loop, commit)
    problems = list(found.problems)
    reason = "cambios"
    if not problems:
        problems = _layer_1(root, milestone)
        reason = "capa-1"
    if problems:
        # Nothing changed, nothing to set aside: an older stash is not this one.
        stash = None
        if found.changed:
            stash = _set_aside(
                root, found.changed, f"arreglo de la {name} (V{loop.validation})"
            )
        raise LoopRefused(reason, problems, stash)
    report = _applied(report, answer, loop.current.review or ())
    event = Event(loop.current.event or Event.CLEAN.value)
    report, loop, _ = _advance(root, loop, report, event, bool(found.changed), today)
    message = f"docs: arreglos de la {name} (V{loop.validation}) del hito {milestone}"
    commit = _save(root, loop, report, _loop_paths(milestone), message, found.changed)
    return _progress(loop, commit)


def _classified(
    root: Path,
    loop: Loop,
    report: Report,
    answer: spec_solver.Answer,
    today: date | None,
) -> tuple[Report, Loop]:
    """The findings of the review in the report, parked or with Pedro as they go, and
    the cell of the table: on to «aplicar» if it writes something."""
    verdicts = {v.id: v for v in answer.verdicts}
    review = loop.current.review or ()
    questions = [
        (f.id, piece(f.document, f.heading))
        for f in report.findings
        if f.state == spec_report.WITH_PEDRO
    ]
    questions += [
        (item.id, item.piece)
        for item in review
        if verdicts[item.id].state == spec_solver.FOR_PEDRO
    ]
    new: list[Finding] = []
    counting = 0
    for item in review:
        verdict = verdicts[item.id]
        finding = _finding(loop.validation, item, verdict)
        if verdict.state == spec_solver.FOR_PEDRO:
            finding = apply_change(finding, Change.IS_PEDRO).finding
        else:
            depends = parked_on(item.piece, questions)
            if depends:
                finding = replace(finding, depends_on=depends)
                finding = apply_change(finding, Change.DEPENDS).finding
            elif item.case != "no":
                counting += 1
        new.append(finding)
    previous = loop.previous.counting if loop.previous else None
    event = classify(loop.state, counting, previous)
    to_apply: list[str] = []
    if applies(loop.state, event):
        for position, finding in enumerate(new):
            verdict = verdicts[finding.id]
            if finding.state != spec_report.OPEN:
                continue
            if verdict.state == spec_solver.DISCARDED:
                new[position] = apply_change(
                    finding,
                    Change.DECIDES,
                    to=spec_report.DISCARDED,
                    reason=verdict.decision,
                ).finding
            elif verdict.state == spec_solver.RESOLVED:
                to_apply.append(finding.id)
    report = replace(report, findings=(*report.findings, *new))
    current = replace(
        loop.current, counting=counting, event=event.value, to_apply=tuple(to_apply)
    )
    loop = replace(loop, rounds=(*loop.rounds[:-1], current))
    if to_apply:
        return report, replace(loop, step=APPLY)
    report, loop, _ = _advance(root, loop, report, event, False, today)
    return report, loop


def _finding(
    validation: int, item: ReviewItem, verdict: spec_solver.Verdict
) -> Finding:
    """A new finding, ``abierto`` and undecided, with what the solver said."""
    number = int(item.id.rsplit("-", 1)[1])
    problem = item.problem
    if verdict.context:
        problem = f"{problem} Contexto: {' '.join(verdict.context.split())}"
    options = tuple(
        spec_report.Option(
            chr(ord("a") + i),
            _OPTION_LETTER.sub("", option.text.strip(), count=1),
            option.consequence,
        )
        for i, option in enumerate(verdict.options)
    )
    return Finding(
        validation,
        number,
        item.document,
        item.heading,
        verdict.cls,
        item.case,
        problem,
        verdict.decision,
        verdict.support,
        (),
        spec_report.UNDECIDED,
        spec_report.OPEN,
        options=options,
        recommendation=(verdict.recommendation or "").strip(),
    )


def _applied(
    report: Report, answer: spec_solver.Answer, review: Iterable[ReviewItem]
) -> Report:
    """The report with what the solver applied: resolved, discarded, or with Pedro if
    it no longer saw it clear (rebuilt from the review, not from the report, so the
    context of the step before does not stay)."""
    verdicts = {v.id: v for v in answer.verdicts}
    items = {item.id: item for item in review}
    findings: list[Finding] = []
    for finding in report.findings:
        verdict = verdicts.get(finding.id)
        if verdict is None or finding.state != spec_report.OPEN:
            findings.append(finding)
            continue
        if verdict.state == spec_solver.FOR_PEDRO:
            item = items.get(finding.id) or _as_item(finding)
            fresh = _finding(finding.validation, item, verdict)
            findings.append(apply_change(fresh, Change.IS_PEDRO).finding)
            continue
        written = replace(
            finding, kind=verdict.cls, change=verdict.decision, support=verdict.support
        )
        findings.append(
            apply_change(
                written, Change.DECIDES, to=verdict.state, reason=verdict.decision
            ).finding
        )
    return replace(report, findings=tuple(findings))


def _as_item(finding: Finding) -> ReviewItem:
    return ReviewItem(
        finding.id,
        "",
        finding.document,
        finding.heading,
        finding.problem,
        finding.change,
        finding.case,
    )


# ── Moving on ───────────────────────────────────────────────────────────────

_OF_PEDRO = (spec_report.WITH_PEDRO, spec_report.PARKED)
"""What waits for an answer of Pedro."""


def _advance(
    root: Path,
    loop: Loop,
    report: Report,
    event: Event,
    changed: bool,
    today: date | None,
) -> tuple[Report, Loop, State]:
    """The loop after the cell of ``event``: the next round, or the report."""
    outcome = step(loop.state, event, Facts(changed=changed))
    current = replace(
        loop.current, event=event.value, stopped=outcome.stopped, to_apply=()
    )
    loop = replace(loop, rounds=(*loop.rounds[:-1], current))
    if outcome.to in REVIEWS:
        loop = replace(
            loop,
            state=outcome.to,
            step=REVIEW,
            rounds=(*loop.rounds, Round(outcome.to)),
        )
        return report, loop, outcome.to
    day = today or date.today()
    report = finish_validation(report, day)
    report = replace(report, summary=_summary(report, loop, outcome.stopped))
    state = State.REPORT
    if not any(f.state in _OF_PEDRO for f in report.findings):
        blocking = bool(spec_report.blocking(report))
        state = step(State.REPORT, Event.NOTHING_PENDING, Facts(blocking=blocking)).to
    return report, replace(loop, state=state, step=None), state


def _summary(report: Report, loop: Loop, stopped: bool) -> tuple[str, ...]:
    names = [ROUND_NAMES[r.state] for r in loop.rounds]
    line = f"- V{loop.validation}: {', '.join(names)}"
    line += (
        "; paró porque los bloqueantes que cuentan no bajaron."
        if stopped
        else "; sin paradas."
    )
    kept = tuple(text for text in report.summary if text != "Sin datos todavía.")
    return (*kept, line) if kept else (line,)


def _progress(loop: Loop, commit: str) -> Progress:
    current = loop.rounds[-1]
    last = next((r for r in reversed(loop.rounds) if r.event is not None), current)
    return Progress(
        loop.milestone,
        loop.validation,
        loop.state.value,
        loop.step,
        commit,
        last.event,
        last.counting,
    )


# ── Files, git and layer 1 ──────────────────────────────────────────────────


def _milestone(root: Path, milestone: int | None) -> int:
    if not root.is_dir():
        raise UsageError(f"la raíz «{root}» no existe o no es una carpeta")
    return latest_milestone(root) if milestone is None else milestone


def _config(root: Path) -> dict[str, Any]:
    return apply_defaults("menairos", load_document(root / CONFIG_FILE))


def _at(root: Path, milestone: int, steps: Iterable[str | None]) -> Loop:
    loop = read_state(root, milestone)
    if loop is None:
        raise LoopRefused(
            "estado",
            ["no hay ningún bucle en curso: empieza con «menairos spec bucle empezar»"],
        )
    wanted = tuple(steps)
    if loop.step not in wanted:
        now = loop.step or loop.state.value
        listed = " o ".join(str(s) for s in wanted)
        raise LoopRefused(
            "estado",
            [
                f"el bucle está en «{now}», no en «{listed}»: mira «menairos spec "
                "bucle siguiente»"
            ],
        )
    return loop


def _read_report(root: Path, milestone: int) -> Report:
    found = spec_report_files.read_format2(root, milestone)
    file = spec_review.report_file(milestone)
    if found is None:
        raise LoopRefused("estado", [f"«{file}» no existe o no es del formato 2"])
    report, problems = found
    if problems:
        raise LoopRefused(
            "formato", [f"«{file}» no cumple el formato: {p}" for p in problems]
        )
    return report


def _loop_paths(milestone: int) -> list[str]:
    return [spec_review.report_file(milestone), state_file(milestone)]


def _save(
    root: Path,
    loop: Loop,
    report: Report | None,
    paths: Sequence[str],
    message: str,
    changed: Sequence[str] = (),
) -> str:
    """Write the report (checked) and the state, and commit ``paths`` (from the root)
    and ``changed`` (from the top of the repository).

    If git fails, the report and the state go back to what they were: what the loop
    wrote and could not commit is not left behind as a foreign change.
    """
    written: list[tuple[Path, bytes | None]] = []
    if report is not None:
        text = spec_report.render(report)
        allowed = (
            *spec_review.documents(loop.milestone),
            spec_review.report_file(loop.milestone),
        )
        _, problems = spec_report.parse(text, allowed)
        if problems:
            raise LoopRefused(
                "formato",
                [f"el informe que iba a escribir no vale: {p}" for p in problems],
            )
        written.append(_write(root / spec_review.report_file(loop.milestone), text))
    path = root / state_file(loop.milestone)
    path.parent.mkdir(parents=True, exist_ok=True)
    written.append(_write(path, _state_json(loop)))
    try:
        top, prefix = _top(root)
        names = sorted({*(prefix + p for p in paths), *changed})
        _git(top, "add", "--all", "--", *names)
        _git(top, "commit", "--quiet", "--message", message, "--", *names)
    except LoopRefused:
        for file, before in reversed(written):
            if before is None:
                file.unlink(missing_ok=True)
            else:
                file.write_bytes(before)
        with contextlib.suppress(LoopRefused):
            _git(root, "reset", "--quiet", "--", *(str(f) for f, _ in written))
        raise
    return _head(root)


def _write(path: Path, text: str) -> tuple[Path, bytes | None]:
    """Write ``text`` and say what ``path`` held before (``None`` if nothing)."""
    before = path.read_bytes() if path.is_file() else None
    spec_report_files.write_text(path, text)
    return path, before


def _head(root: Path) -> str:
    return _git(root, "rev-parse", "--verify", "HEAD").strip()


def _top(root: Path) -> tuple[Path, str]:
    top = Path(_git(root, "rev-parse", "--show-toplevel").rstrip("\n"))
    prefix = _git(root, "rev-parse", "--show-prefix").rstrip("\n")
    return top, prefix


def _changes(root: Path, milestone: int) -> spec_solver.Changes:
    """What the solver changed, without the scratch folder (:data:`SCRATCH`)."""
    try:
        found = spec_solver.changes(root, "HEAD", milestone)
    except spec_solver.ChangesError as error:
        raise LoopRefused("git", [str(error)]) from None
    scratch = _top(root)[1] + SCRATCH
    # ``outside`` and ``problems`` go in pairs, one line for each path.
    kept = [
        (path, problem)
        for path, problem in zip(found.outside, found.problems, strict=True)
        if not path.startswith(scratch)
    ]
    return replace(
        found,
        changed=tuple(p for p in found.changed if not p.startswith(scratch)),
        outside=tuple(path for path, _ in kept),
        problems=tuple(problem for _, problem in kept),
    )


def _uncommitted(root: Path) -> list[str]:
    """Every path with uncommitted changes, also untracked, from the top."""
    top, _ = _top(root)
    out = _git(top, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    fields = out.split("\0")
    paths: list[str] = []
    position = 0
    while position < len(fields):
        entry = fields[position]
        position += 1
        if not entry:
            continue
        paths.append(entry[3:])
        if entry[0] in "RC":
            paths.append(fields[position])
            position += 1
    return sorted(set(paths))


def _read_state_checked(root: Path, milestone: int) -> Loop | None:
    """:func:`read_state`; if the file cannot be read, uncommitted changes (a cut
    write of the state, for one) are said first."""
    try:
        return read_state(root, milestone)
    except LoopRefused:
        _check_clean(root, milestone, None)
        raise


def _check_clean(root: Path, milestone: int, loop: Loop | None) -> None:
    """Stop with uncommitted changes (the scratch folder apart) and ask Pedro, as
    «El bucle» says: the loop never sets them aside by itself. When they may be what
    a cut step left (a fix of «aplicar», or the loop's own files written before
    their commit), the message says so and how to go on from the last commit."""
    _, prefix = _top(root)
    scratch = prefix + SCRATCH
    paths = [p for p in _uncommitted(root) if not p.startswith(scratch)]
    if not paths:
        return
    listed = ", ".join(paths)
    problems = [
        f"hay cambios sin commit que no son del bucle: {listed}. Pregunta a Pedro qué "
        "hacer con ellos (commit, guardarlos aparte o descartarlos) antes de seguir"
    ]
    documents = {prefix + name for name in spec_review.documents(milestone)}
    own = {prefix + name for name in _loop_paths(milestone)}
    # What a write cut before its os.replace leaves (spec_report_files.write_text).
    own |= {f"{name}.tmp" for name in own}
    # Both hints list only paths under the root, from where the skill runs.
    quoted = " ".join(shlex.quote(p.removeprefix(prefix)) for p in paths)
    aside = f"«git stash push --include-untracked -- {quoted}»"
    if loop is not None and loop.step == APPLY and set(paths) <= documents:
        name = ROUND_NAMES[loop.state]
        problems.append(
            f"la sesión se cortó al aplicar los arreglos de la {name}: pueden ser el "
            "arreglo a medias del solucionador o cambios de Pedro. Si son del "
            f"solucionador, apartarlos con {aside} hace que se repita"
        )
    elif own & set(paths) and set(paths) <= own | documents:
        problems.append(
            "llevan los ficheros del propio bucle: la sesión se cortó entre "
            "escribirlos y su commit. Si nadie los editó, apartarlos con "
            f"{aside} retoma desde el último commit y repite ese paso"
        )
    raise LoopRefused("ajenos", problems)


def _set_aside(root: Path, paths: Sequence[str], what: str) -> str:
    """``git stash`` of ``paths`` (from the top), untracked ones included: nothing is
    lost, and ``git stash list`` shows it."""
    top, _ = _top(root)
    message = f"menairos: {what}, deshecho por el bucle"
    _git(
        top, "stash", "push", "--include-untracked", "--message", message, "--", *paths
    )
    return _git(top, "rev-parse", "--verify", "stash@{0}").strip()


def _layer_1(root: Path, milestone: int) -> list[str]:
    """The errors of ``spec validar`` without E15: what is pending in the report in
    course only stops approving."""
    found = validate_spec(root, milestone)
    return [
        f"{e.code} {e.file} {e.path}".rstrip() + f": {e.message}"
        for e in found.errors
        if e.code != "E15"
    ]


def _diff(root: Path, milestone: int, loop: Loop) -> str:
    """The diff of the documents of the specification made in the round before."""
    previous = loop.previous
    if previous is None or previous.start is None:
        raise LoopRefused(
            "estado", ["falta la vuelta anterior: no hay diff que revisar"]
        )
    top, prefix = _top(root)
    names = [prefix + name for name in spec_review.documents(milestone)]
    return _git(top, *_DIFF, "-U3", previous.start, _head(root), "--", *names)


_DIFF = ("diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames")


def _touched(root: Path, milestone: int, loop: Loop) -> list[tuple[str, str, str]]:
    """The sections (in the YAML, the tasks) the diff of the round before touches:
    document, title and text, once each and in order."""
    previous = loop.previous
    assert previous is not None and previous.start is not None
    top, prefix = _top(root)
    found: list[tuple[str, str, str]] = []
    for name in spec_review.documents(milestone):
        hunks = _git(
            top, *_DIFF, "-U0", previous.start, _head(root), "--", prefix + name
        )
        lines: list[int] = []
        for match in _HUNK.finditer(hunks):
            start = int(match["start"])
            count = 1 if match["count"] is None else int(match["count"])
            lines += range(start, start + count) if count else [max(start, 1)]
        if not lines:
            continue
        text = (root / name).read_text(encoding="utf-8-sig")
        sections = _yaml_tasks(text) if name.endswith(".yaml") else _md_sections(text)
        for title, first, last in sections:
            if any(first <= line <= last for line in lines):
                body = "\n".join(text.splitlines()[first - 1 : last]).strip("\n")
                found.append((name, title, body))
    return found


def _md_sections(text: str) -> list[tuple[str, int, int]]:
    """Each line belongs to the deepest heading above it: (title, first, last)."""
    document = markdown.parse(text)
    total = len(document.lines)
    heads = list(document.headings)
    sections: list[tuple[str, int, int]] = []
    if not heads or heads[0].line > 1:
        sections.append(
            (
                "(antes del primer encabezado)",
                1,
                (heads[0].line - 1) if heads else total,
            )
        )
    for position, heading in enumerate(heads):
        end = heads[position + 1].line - 1 if position + 1 < len(heads) else total
        sections.append((heading.text, heading.line, end))
    return sections


def _yaml_tasks(text: str) -> list[tuple[str, int, int]]:
    lines = text.splitlines()
    starts = [
        (n, m["id"]) for n, line in enumerate(lines, 1) if (m := _TASK_LINE.match(line))
    ]
    sections: list[tuple[str, int, int]] = []
    if not starts or starts[0][0] > 1:
        sections.append(("(cabecera)", 1, (starts[0][0] - 1) if starts else len(lines)))
    for position, (first, name) in enumerate(starts):
        end = starts[position + 1][0] - 1 if position + 1 < len(starts) else len(lines)
        sections.append((name, first, end))
    return sections


def _fenced(text: str, language: str) -> list[str]:
    """``text`` in a code block whose fence no line of it can close."""
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return [f"{fence}{language}", text.rstrip("\n"), fence]


def _environment() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def _git(cwd: Path, *args: str) -> str:
    try:
        done = subprocess.run(
            ["git", "-c", "core.fsmonitor=false", *args],
            cwd=cwd,
            env=_environment(),
            capture_output=True,
            timeout=TIMEOUT,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise LoopRefused(
            "git", [f"git {args[0]} no se pudo ejecutar: {error}"]
        ) from None
    if done.returncode != 0:
        lines = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise LoopRefused("git", [f"git {args[0]} falló: {(lines or ['—'])[-1]}"])
    return done.stdout.decode("utf-8", "replace")
