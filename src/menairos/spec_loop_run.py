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
import hashlib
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
    spec_answers,
    spec_answers_record,
    spec_changes,
    spec_metrics,
    spec_report,
    spec_report_files,
    spec_review,
    spec_review_codex,
    spec_solver,
    spec_state,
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
DECIDE = "decidir"
CHANGES = "cambios"
PARTS = ("", DECIDE, CHANGES)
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
    ``cambios`` (a fix that was set aside), ``ruta`` (the answer does not come from
    the file ``siguiente`` gave) or ``git``. ``set_aside`` is the stash where an undone
    fix went. ``retry``, with ``respuesta`` or ``formato``, is the encargo for a
    subagent that tries again: the same one, with the problems and the answer (#191);
    ``retry_file`` is where it was written and ``answer_file`` where its answer goes.
    """

    def __init__(
        self,
        reason: str,
        problems: Sequence[str],
        set_aside: str | None = None,
        retry: str | None = None,
        retry_file: str | None = None,
        answer_file: str | None = None,
    ) -> None:
        self.reason = reason
        self.problems = tuple(problems)
        self.set_aside = set_aside
        self.retry = retry
        self.retry_file = retry_file
        self.answer_file = answer_file
        super().__init__("\n".join(self.problems))


class ReviewInvalid(LoopRefused):
    """What the reviewer returned does not follow the format: nothing was saved."""

    def __init__(
        self,
        problems: Sequence[str],
        retry: str | None = None,
        retry_file: str | None = None,
        answer_file: str | None = None,
    ) -> None:
        super().__init__("formato", problems, None, retry, retry_file, answer_file)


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
    part: str = ""
    """In the pass after Pedro's answers (T-08): :data:`DECIDE` (what his answers
    reopened or unparked, and what he decided, written by the solver) or
    :data:`CHANGES` (the review of what that changed). ``""`` in every other round."""
    pedro: tuple[str, ...] = ()
    """The findings Pedro decided in this answer, whose decision the solver writes."""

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
        _part(data.get("parte", "")),
        tuple(data.get("pedro", ())),
    )


def _part(name: str) -> str:
    if name not in PARTS:
        raise ValueError(f"«{name}» no es una parte de la pasada")
    return name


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
                # Only the pass has them: the file of a loop without one is as in T-07.
                **({"parte": r.part, "pedro": list(r.pedro)} if r.part else {}),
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
    brief_file: str | None = None
    """Where the encargo was written, from the root (:func:`deliver`)."""
    answer_file: str | None = None
    """Where the answer to it goes: the only file ``revision`` and ``solucion``
    accept."""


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
    escalated: tuple[str, ...] = ()
    """What the solver decided and the CLI passed to Pedro (#191)."""
    warnings: tuple[str, ...] = ()
    """What Pedro has to see before approving: what a round wrote with no review
    after it (#213)."""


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


# ── Handing the encargo over ────────────────────────────────────────────────


@dataclass(frozen=True)
class Handover:
    """The two files of an encargo, from the root: the encargo the subagent reads
    whole, and the one file where its answer goes."""

    brief: str
    answer: str
    attempt: int


def _stem(loop: Loop) -> str:
    """What every file of a step of a validation starts with: its validation, its
    round and its step."""
    return f"V{loop.validation}-r{len(loop.rounds)}-{loop.step}"


def _files(stem: str, attempt: int) -> Handover:
    base = f"{SCRATCH}{stem}-{attempt}"
    return Handover(f"{base}-encargo.md", f"{base}-respuesta.md", attempt)


def _delivered(root: Path, stem: str) -> int:
    """The last attempt whose encargo was written for ``stem``; 0 if none."""
    found = re.compile(rf"{re.escape(stem)}-(?P<n>[0-9]+)-encargo\.md")
    attempts = [0]
    folder = root / SCRATCH
    if folder.is_dir():
        for entry in folder.iterdir():
            match = found.fullmatch(entry.name)
            if match:
                attempts.append(int(match["n"]))
    return max(attempts)


def _put(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def current_files(root: Path, loop: Loop) -> Handover | None:
    """The files of the last encargo delivered for the step in course, if any."""
    stem = _stem(loop)
    attempt = _delivered(root, stem)
    return _files(stem, attempt) if attempt else None


def hand_over(root: Path, loop: Loop, brief: str) -> Handover:
    """Write ``brief`` for the step in course and say where it is and where its
    answer goes.

    It can be asked again: while the last encargo of the step is this one (or its
    retry, which starts with it) and nobody answered it, the same files come back, so
    a subagent that is working keeps a valid path. A new attempt, with a new path,
    only when that answer exists (a step repeated after a cut, a layer 1 in red or a
    refusal) or when the encargo changed.
    """
    last = current_files(root, loop)
    if last is not None and not (root / last.answer).exists():
        written = (root / last.brief).read_text(encoding="utf-8")
        if written == brief or written.startswith(f"{brief.rstrip()}\n\n## Tu "):
            return last
    stem = _stem(loop)
    files = _files(stem, (last.attempt if last else 0) + 1)
    _put(root, files.brief, brief)
    return files


def deliver(root: Path, action: Action) -> Action:
    """``action`` with the files of its encargo, for the steps that have one."""
    if action.brief is None or action.action not in STEPS:
        return action
    loop = read_state(root, action.milestone)
    if loop is None or loop.step != action.action:
        return action
    files = hand_over(root, loop, action.brief)
    return replace(action, brief_file=files.brief, answer_file=files.answer)


def _check_source(root: Path, loop: Loop, source: Path) -> None:
    """Only the file ``siguiente`` gave for this step is an answer to it: an older
    one (the answer of the step before) is not."""
    files = current_files(root, loop)
    if files is None:
        raise LoopRefused(
            "ruta",
            [
                "de este paso no se entregó ningún encargo: ejecuta «menairos spec "
                "bucle siguiente» y guarda la respuesta del subagente en su «respuesta»"
            ],
        )
    if (root / files.answer).resolve() != source.resolve():
        raise LoopRefused(
            "ruta",
            [
                f"«{source}» no es el fichero de respuesta de este paso: es "
                f"«{files.answer}». Vuelve a «menairos spec bucle siguiente» y guarda "
                "ahí lo que devuelva el subagente"
            ],
        )


def _retry_files(
    root: Path, loop: Loop, retry: str | None
) -> tuple[str | None, str | None]:
    """Write the encargo of a retry as the next attempt of the step: its file and
    where its answer goes."""
    if retry is None:
        return None, None
    last = current_files(root, loop)
    files = _files(_stem(loop), (last.attempt if last else 0) + 1)
    _put(root, files.brief, retry)
    return files.brief, files.answer


def _review_retry(brief: str, problems: Sequence[str], answer: str) -> str:
    """The encargo of a reviewer that tries again: ``brief`` as it was, the problems of
    its report and the report between marks a line of it cannot close."""
    mark = f"informe anterior · {hashlib.sha256(answer.encode()).hexdigest()[:16]}"
    lines = [
        brief.rstrip("\n"),
        "",
        "## Tu informe anterior no cumple el formato",
        "",
        *(f"- {problem}" for problem in problems),
        "",
        "Esto es lo que devolviste:",
        "",
        f"<<<<<< {mark}",
        answer.rstrip("\n"),
        f">>>>>> {mark}",
        "",
        "Devuelve el informe entero, corregido, y solo el informe.",
    ]
    return "\n".join(lines) + "\n"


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


# ── Answering ───────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Answered(Progress):
    """What a message of Pedro's did: what was applied and what was not."""

    applied: tuple[spec_answers.Applied, ...] = ()
    refused: tuple[spec_answers.Refused, ...] = ()
    unparked: tuple[str, ...] = ()
    reopened: tuple[str, ...] = ()
    noticed: tuple[str, ...] = ()
    waiting: tuple[str, ...] = ()
    recorded: tuple[spec_answers_record.Entry, ...] = ()
    withdrawn: bool = False
    """Whether the approval of the milestone, now out of date, was removed."""


def respond(
    root: Path,
    milestone: int | None,
    text: str,
    today: date | None = None,
) -> Answered:
    """Apply the answers of Pedro's message to the report, record each in «Decisiones
    de Pedro» and link it in its tasks, and start the pass; one commit.

    What is not understood or names an id that is not in the report is refused and
    changes nothing; the rest goes ahead. If nothing can be applied, or the loop is not
    at the report, :class:`LoopRefused` says why and nothing is written.
    """
    milestone = _milestone(root, milestone)
    day = today or date.today()
    loop = _read_state_checked(root, milestone)
    _check_clean(root, milestone, loop)
    if loop is None:
        raise LoopRefused(
            "estado", ["no hay ningún bucle: no hay un informe al que responder"]
        )
    if loop.step is not None:
        raise LoopRefused(
            "estado",
            [
                f"el bucle está en «{loop.step}», no en el informe: sigue con "
                "«menairos spec bucle siguiente» y responde cuando llegue"
            ],
        )
    report = _read_report(root, milestone)
    answers, unclear = spec_answers.parse_message(text)
    outcome = spec_answers.apply(report, answers)
    refused = tuple(sorted((*unclear, *outcome.refused), key=lambda r: r.line or 0))
    if not outcome.applied:
        why = [str(r) for r in refused] or [
            "el mensaje no trae ninguna respuesta: " + spec_answers.FORMS
        ]
        raise LoopRefused("respuestas", ["no se aplicó nada:", *why])
    blocked = _pass_blocked(root, milestone, loop, outcome)
    if blocked:
        raise LoopRefused("estado", [blocked])
    after = outcome.report
    try:
        recorded = spec_answers_record.plan(
            root, milestone, outcome.applied, report, day
        )
    except spec_answers_record.RecordRefused as error:
        raise LoopRefused("registro", error.problems) from None
    items = tuple(_as_item(f) for f in after.findings if f.state == spec_report.OPEN)
    first = Round(
        State.PASS,
        part=DECIDE,
        review=items,
        pedro=tuple(a.id for a in outcome.applied),
    )
    started = Loop(
        milestone, loop.validation, State.PASS, CLASSIFY if items else APPLY, (first,)
    )
    after = replace(after, in_progress=True, updated=day.isoformat())
    try:
        held = spec_metrics.read(root, milestone)
    except spec_metrics.MetricsError as error:
        raise LoopRefused("formato", [str(error)]) from None
    # Pedro answers: the span of this validation closes (an older one that never got
    # an answer is not his time), and what he revoked of the solver's is noted.
    block = f"informe-V{loop.validation}"
    marks = held.answer(spec_metrics.VALIDATE, block, spec_metrics.now()).revoke(
        a.id
        for a in outcome.applied
        if a.kind == spec_answers.REVOKE
        and (old := report.find(a.id)) is not None
        and old.decided_by == spec_report.SOLVER
    )
    return _record_answers(
        root, started, after, recorded, outcome, refused, loop.validation, marks
    )


def _pass_blocked(
    root: Path, milestone: int, loop: Loop, outcome: spec_answers.Outcome
) -> str:
    """Why the answers do not start a pass (the table of «El bucle»: in «cerrado»
    only a revocation before publishing does), or ``""``."""
    facts = Facts(
        answer_changes=True,
        pedro_pending=any(f.state in _OF_PEDRO for f in outcome.report.findings),
        blocking=bool(spec_report.blocking(outcome.report)),
        revokes=outcome.revokes,
        published=_published(root, milestone),
    )
    try:
        result = step(loop.state, Event.ANSWER, facts)
    except StepRefused as error:
        return str(error)
    if result.to == State.PASS:
        return ""
    if facts.published:
        return (
            f"la especificación del hito {milestone} ya está publicada: lo que se "
            "revoca ahora no cambia nada de lo publicado; se pide un cambio en el "
            "hito siguiente"
        )
    return (
        f"el bucle está en «{loop.state.value}»: ahí solo se revoca, antes de "
        "publicar; las respuestas a otra cosa no cambian nada"
    )


def _published(root: Path, milestone: int) -> bool:
    try:
        return bool(spec_state.read(root).mark(milestone).published)
    except spec_state.StateError:
        return False


def _record_answers(
    root: Path,
    loop: Loop,
    report: Report,
    recorded: spec_answers_record.Plan,
    outcome: spec_answers.Outcome,
    refused: tuple[spec_answers.Refused, ...],
    validation: int,
    marks: spec_metrics.Ledger,
) -> Answered:
    """Write the documents, check layer 1, withdraw the approval and commit it all
    with the report and the state; if anything fails, the documents go back."""
    milestone = loop.milestone
    undo: list[tuple[Path, bytes | None]] = []
    try:
        for name, content in recorded.files:
            undo.append(_write(root / name, content))
        problems = _layer_1(root, milestone)
        if problems:
            raise LoopRefused(
                "capa-1",
                ["registrar las respuestas deja la capa 1 en rojo:", *problems],
            )
        approval = root / ".menairos" / "estado-spec.toml"
        before = approval.read_bytes() if approval.is_file() else None
        withdrawn = spec_report_files.withdraw_approval(root, milestone)
        if withdrawn:
            undo.append((approval, before))
        paths = [*_loop_paths(milestone), *(name for name, _ in recorded.files)]
        if withdrawn:
            paths.append(".menairos/estado-spec.toml")
        message = (
            f"docs: respuestas de Pedro a la validación V{validation} del hito "
            f"{milestone}"
        )
        commit = _save(root, loop, report, paths, message, marks=marks)
    except BaseException:
        # Whatever failed (a refusal, a full disk, an interrupt), the documents go back.
        for file, content in reversed(undo):
            if content is None:
                file.unlink(missing_ok=True)
            else:
                file.write_bytes(content)
        # What the failed commit had staged goes back too.
        with contextlib.suppress(LoopRefused):
            _git(root, "reset", "--quiet", "--", *(str(f) for f, _ in undo))
        raise
    return Answered(
        milestone,
        loop.validation,
        loop.state.value,
        loop.step,
        commit,
        applied=outcome.applied,
        refused=refused,
        unparked=outcome.unparked,
        reopened=outcome.reopened,
        noticed=outcome.noticed,
        waiting=outcome.waiting,
        recorded=recorded.entries,
        withdrawn=withdrawn,
    )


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
            *(f"- {name}" for name in spec_review.documents(milestone, root)),
            f"Empieza los ids en {spec_review.finding_id(first)}.",
            *_changes_lines(root, milestone),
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
    targets = _targets(root, milestone)
    if targets:
        lines += [
            "",
            "## Secciones que toca el diff",
            "",
            "Como están ahora en su documento, antes de fusionar el diff:",
        ]
        for document, title, text in targets:
            lines += ["", f"### `{document}` § {title}", "", *_fenced(text, "")]
    return "\n".join(lines) + "\n"


def _changes_lines(root: Path, milestone: int) -> list[str]:
    """What a complete review is told of the diff of the milestone, if it has one:
    that it rules over the two documents, and the sections it touches."""
    file = spec_review.changes_file(milestone)
    if file not in spec_review.documents(milestone, root):
        return []
    lines = [
        "",
        f"Este hito escribe sus cambios a producto.md y diseno.md como un diff, en "
        f"{file}: hasta que se fusiona, manda sobre esos documentos. Revisa el diff y "
        "las secciones que toca, y lee los dos documentos como quedarían con él.",
    ]
    targets = _targets(root, milestone)
    if targets:
        lines.append("Secciones que toca el diff:")
        lines += [f"- `{document}` § {title}" for document, title, _ in targets]
    return lines


def _targets(root: Path, milestone: int) -> list[tuple[str, str, str]]:
    """The sections the proposed changes of the diff go to (for an addition, the
    one it goes into): document, title and text as they are now, once each."""
    if spec_review.changes_file(milestone) not in spec_review.documents(
        milestone, root
    ):
        return []
    found: list[tuple[str, str, str]] = []
    for document, title, text in spec_changes.sections(root, milestone):
        if (document, title, text) not in found:
            found.append((document, title, text))
    return found


def save_review(
    root: Path,
    milestone: int | None,
    text: str,
    today: date | None = None,
    *,
    source: Path | None = None,
    _empty: bool = False,
) -> Progress:
    """Keep what the reviewer returned for the round in course, and commit it.

    ``source`` is the file ``text`` was read from: it has to be the one ``siguiente``
    gave (``ruta``). Raises :class:`LoopRefused` (``formato``) without writing if it
    is not valid; with a ``source``, it brings the encargo to try again, written as
    the next attempt.
    """
    milestone = _milestone(root, milestone)
    loop = _at(root, milestone, (REVIEW,))
    if source is not None:
        _check_source(root, loop, source)
    report = _read_report(root, milestone)
    try:
        items = () if _empty else _review_items(root, milestone, loop, report, text)
    except ReviewInvalid as invalid:
        if source is None:
            raise
        last = current_files(root, loop)
        retry = None
        if last is not None:
            brief = (root / last.brief).read_text(encoding="utf-8")
            retry = _review_retry(
                brief.split("\n\n## Tu ", 1)[0], invalid.problems, text
            )
        file, answer = _retry_files(root, loop, retry)
        raise ReviewInvalid(invalid.problems, retry, file, answer) from None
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
    root: Path, milestone: int, loop: Loop, report: Report, text: str
) -> tuple[ReviewItem, ...]:
    """The findings of a review, with their ids in the report and what the loop adds
    (``no-converge``, a task marked big)."""
    returned, problems = spec_review.parse(
        text, spec_review.documents(milestone, root), title=False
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
    # In the pass nothing is fixed, so a piece is not «no-converge» for having been
    # reopened by an answer.
    previous = loop.previous if loop.state != State.PASS else None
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
    found = [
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
    if loop.step == APPLY:
        # What Pedro decided: the solver writes it, and does not decide it again.
        for name in loop.current.pedro:
            written = report.find(name)
            if written is not None:
                found.append(_pedro_finding(written))
    return found


def _pedro_finding(finding: Finding) -> spec_solver.Finding:
    return spec_solver.Finding(
        finding.id,
        None if finding.case == "no" else finding.case,
        finding.document,
        finding.heading,
        finding.problem,
        finding.change,
        spec_solver.OPEN,
        pedro_decision=finding.change,
    )


def record_answer(
    root: Path,
    milestone: int | None,
    text: str,
    today: date | None = None,
    source: Path | None = None,
) -> Progress:
    """Keep what the solver returned in the step in course, and commit it.

    ``source`` is the file ``text`` was read from: it has to be the one ``siguiente``
    gave (``ruta``).

    Classifying may not change anything; applying may only change documents of the
    specification, and layer 1 (E15 apart) has to pass. If not, what changed is set
    aside with ``git stash`` and :class:`LoopRefused` says why: resuming repeats the
    step.
    """
    milestone = _milestone(root, milestone)
    loop = _at(root, milestone, (CLASSIFY, APPLY))
    if source is not None:
        _check_source(root, loop, source)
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
    marks = _marks(root, milestone)
    marks = marks.ask(
        item.id
        for item in loop.current.review or ()
        if item.section == spec_review.QUESTIONS
    )
    classifying = loop.step == CLASSIFY
    try:
        answer = spec_solver.check_answer(
            text, findings, loop=True, questions=marks.questions, escalate=classifying
        )
    except ReviewRefused as refusal:
        stash = None
        if found.changed:
            stash = _set_aside(root, found.changed, f"respuesta de la {name}")
        retry = _retry(root, milestone, loop, findings, refusal.problems, text, stash)
        file, answer = _retry_files(root, loop, retry if source is not None else None)
        raise LoopRefused(
            "respuesta", refusal.problems, stash, retry, file, answer
        ) from None
    if classifying:
        answer, escalated = spec_solver.escalate(answer, findings, marks.questions)
        marks = marks.escalate(
            e.id for e in escalated if e.reason == spec_solver.ESCALATED_QUESTION
        )
        if loop.state == State.PASS and loop.current.part == DECIDE:
            report, loop = _classified_pass(loop, report, answer, _head(root))
        else:
            report, loop = _classified(root, loop, report, answer, today)
        message = (
            f"docs: clasifica los hallazgos de la {name} (V{loop.validation}) del hito "
            f"{milestone}"
        )
        commit = _save(root, loop, report, _loop_paths(milestone), message, marks=marks)
        return replace(
            _progress(loop, commit), escalated=tuple(e.id for e in escalated)
        )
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
    unreviewed: tuple[str, ...] = ()
    if loop.state == State.PASS and loop.current.part == DECIDE:
        start = loop.current.start or _head(root)
        current = replace(loop.current, start=start)
        loop = _to_changes(replace(loop, rounds=(*loop.rounds[:-1], current)))
    else:
        if loop.state in (State.SHORT, State.PASS):
            # Nothing reviews what this round writes (#213): the report says so.
            unreviewed = tuple(
                v.id for v in answer.verdicts if v.state == spec_solver.RESOLVED
            )
        event = Event(loop.current.event or Event.CLEAN.value)
        report, loop, _ = _advance(
            root, loop, report, event, bool(found.changed), today, unreviewed
        )
    message = f"docs: arreglos de la {name} (V{loop.validation}) del hito {milestone}"
    commit = _save(root, loop, report, _loop_paths(milestone), message, found.changed)
    done = _progress(loop, commit)
    if unreviewed:
        warning = (
            f"Se escribieron sin otra revisión ({name}): {', '.join(unreviewed)}. "
            "Míralas antes de aprobar."
        )
        done = replace(done, warnings=(warning,))
    return done


def _marks(root: Path, milestone: int) -> spec_metrics.Ledger:
    try:
        return spec_metrics.read(root, milestone)
    except spec_metrics.MetricsError as error:
        raise LoopRefused("formato", [str(error)]) from None


def _retry(
    root: Path,
    milestone: int,
    loop: Loop,
    findings: Sequence[spec_solver.Finding],
    problems: Sequence[str],
    answer: str,
    stash: str | None,
) -> str | None:
    """The encargo of the step again, with what was wrong in ``answer``; ``None`` if it
    cannot be prepared (layer 1 red, for instance): the loop stops with its reason."""
    payload = json.dumps(
        {"hallazgos": [f.as_json() for f in findings]}, ensure_ascii=False
    )
    try:
        brief = spec_solver.prepare(root, payload, milestone, loop.step)
    except ReviewRefused, UsageError, spec_solver.FindingsInvalid:
        return None
    return spec_solver.retry_brief(brief.text, problems, answer, stash is not None)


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


def _classified_pass(
    loop: Loop, report: Report, answer: spec_solver.Answer, head: str
) -> tuple[Report, Loop]:
    """The pass, first part: what Pedro's answers reopened or unparked, decided by the
    solver without touching anything. What is still held by a question of Pedro that
    has no answer is parked again; the rest goes on to «aplicar» if it is to be
    written, and to the review of the changes if nothing is."""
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
    findings = {f.id: f for f in report.findings}
    to_apply: list[str] = []
    for item in review:
        verdict = verdicts[item.id]
        found = findings[item.id]
        depends = tuple(d for d in parked_on(item.piece, questions) if d != item.id)
        if verdict.state == spec_solver.FOR_PEDRO:
            fresh = _finding(found.validation, item, verdict)
            findings[item.id] = apply_change(fresh, Change.IS_PEDRO).finding
        elif depends:
            parked = replace(found, depends_on=depends)
            findings[item.id] = apply_change(parked, Change.DEPENDS).finding
        elif verdict.state == spec_solver.DISCARDED:
            written = replace(
                found,
                kind=verdict.cls,
                change=verdict.decision,
                support=verdict.support,
            )
            findings[item.id] = apply_change(
                written,
                Change.DECIDES,
                to=spec_report.DISCARDED,
                reason=verdict.decision,
            ).finding
        else:
            to_apply.append(item.id)
    report = replace(report, findings=tuple(findings[f.id] for f in report.findings))
    current = replace(
        loop.current, start=loop.current.start or head, to_apply=tuple(to_apply)
    )
    loop = replace(loop, rounds=(*loop.rounds[:-1], current))
    if to_apply or current.pedro:
        return report, replace(loop, step=APPLY)
    return report, _to_changes(loop)


def _to_changes(loop: Loop) -> Loop:
    """The pass, second part: the review of what the first one changed."""
    current = replace(loop.current, to_apply=())
    return replace(
        loop,
        step=REVIEW,
        rounds=(*loop.rounds[:-1], current, Round(State.PASS, part=CHANGES)),
    )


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
    unreviewed: Sequence[str] = (),
) -> tuple[Report, Loop, State]:
    """The loop after the cell of ``event``: the next round, or the report.
    ``unreviewed`` are the findings this round wrote that no round reviews."""
    facts = Facts(changed=changed)
    if loop.state == State.PASS:
        # «Cerrado, si ningún hallazgo impide aprobar»: as it will be once it ends.
        ended = finish_validation(report, today or date.today())
        facts = Facts(blocking=bool(spec_report.blocking(ended)))
    outcome = step(loop.state, event, facts)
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
    report = replace(
        report, summary=_summary(report, loop, outcome.stopped, unreviewed)
    )
    state = State.REPORT
    if not any(f.state in _OF_PEDRO for f in report.findings):
        blocking = bool(spec_report.blocking(report))
        state = step(State.REPORT, Event.NOTHING_PENDING, Facts(blocking=blocking)).to
    return report, replace(loop, state=state, step=None), state


def _summary(
    report: Report, loop: Loop, stopped: bool, unreviewed: Sequence[str] = ()
) -> tuple[str, ...]:
    if loop.state == State.PASS:
        line = f"- V{loop.validation}: pasada tras las respuestas de Pedro."
    else:
        names = [ROUND_NAMES[r.state] for r in loop.rounds]
        line = f"- V{loop.validation}: {', '.join(names)}"
        line += (
            "; paró porque los bloqueantes que cuentan no bajaron."
            if stopped
            else "; sin paradas."
        )
    lines = [line]
    if unreviewed:
        lines.append(
            f"- V{loop.validation}: se escribieron sin otra revisión, en la "
            f"{ROUND_NAMES[loop.state]}: {', '.join(unreviewed)}."
        )
    kept = tuple(text for text in report.summary if text != "Sin datos todavía.")
    return (*kept, *lines)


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
    marks: spec_metrics.Ledger | None = None,
) -> str:
    """Write the report (checked) and the state, and commit ``paths`` (from the root)
    and ``changed`` (from the top of the repository).

    The marks of Pedro's time (``marks``, or what the file holds) go with them: reaching
    the report opens the span of its block, and the metrics of the report are written
    again from them (T-11).

    If git fails, the report and the state go back to what they were: what the loop
    wrote and could not commit is not left behind as a foreign change.
    """
    written: list[tuple[Path, bytes | None]] = []
    try:
        held = spec_metrics.read(root, loop.milestone)
    except spec_metrics.MetricsError as error:
        raise LoopRefused("formato", [str(error)]) from None
    ledger = held if marks is None else marks
    if loop.step is None and loop.state == State.REPORT:
        block = f"informe-V{loop.validation}"
        ledger = ledger.present(spec_metrics.VALIDATE, block, spec_metrics.now())
    paths = list(paths)
    if report is not None:
        report = spec_metrics.refresh(report, ledger)
        text = spec_report.render(report)
        allowed = (
            *spec_review.documents(loop.milestone, root),
            spec_review.report_file(loop.milestone),
        )
        _, problems = spec_report.parse(text, allowed)
        if problems:
            raise LoopRefused(
                "formato",
                [f"el informe que iba a escribir no vale: {p}" for p in problems],
            )
        written.append(_write(root / spec_review.report_file(loop.milestone), text))
    if ledger != held:
        written.append(_write_marks(root, loop.milestone, ledger))
        paths.append(spec_metrics.file(loop.milestone))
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


def _write_marks(
    root: Path, milestone: int, ledger: spec_metrics.Ledger
) -> tuple[Path, bytes | None]:
    path = root / spec_metrics.file(milestone)
    path.parent.mkdir(parents=True, exist_ok=True)
    return _write(path, spec_metrics.dump(ledger))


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
    documents = {prefix + name for name in spec_review.documents(milestone, root)}
    own = {prefix + name for name in _loop_paths(milestone)}
    own.add(prefix + spec_metrics.file(milestone))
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
    names = [prefix + name for name in spec_review.documents(milestone, root)]
    return _git(top, *_DIFF, "-U3", previous.start, _head(root), "--", *names)


_DIFF = ("diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames")


def _touched(root: Path, milestone: int, loop: Loop) -> list[tuple[str, str, str]]:
    """The sections (in the YAML, the tasks) the diff of the round before touches:
    document, title and text, once each and in order."""
    previous = loop.previous
    assert previous is not None and previous.start is not None
    top, prefix = _top(root)
    found: list[tuple[str, str, str]] = []
    for name in spec_review.documents(milestone, root):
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
