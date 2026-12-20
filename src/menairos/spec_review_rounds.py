"""The two rounds of ``/validar-spec`` (hito-0.md 4.3): what the reviewer gets and
how its report is kept.

:func:`prepare` checks that a review can start (layer 1 without errors, and the
round the report allows) and writes the *encargo*, the only thing the reviewer is
told besides its prompt. :func:`save` checks what the reviewer returned and writes
``docs/specs/revision-hito-N.md``; the second round is added to the first without
touching what is there. :mod:`menairos.spec_review` reads the format.

Round 1 needs no report. Round 2 needs one of round 1 with some blocker that was
not discarded and none still ``abierto``. There is no round 3: the specification
goes back to ``/crear-spec``, and a new cycle starts when the report is deleted.

Messages are in Spanish, because they are shown to the user.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from importlib.resources import files
from pathlib import Path

from menairos import (
    spec_changes,
    spec_report,
    spec_report_files,
    spec_review,
    spec_state,
)
from menairos.schemas import apply_defaults, load_document
from menairos.spec_validation import CONFIG_FILE, load_required, validate_spec

_PROMPT = files("menairos") / "plantillas" / "revisor" / "revisor-spec.md"
_QUESTION = re.compile(r"¿[^?\w]*\w[^?]*\?")


class ReviewRefused(Exception):
    """The review cannot go on; ``problems`` has one line each, in Spanish.

    ``reason`` is ``capa-1`` (``spec validar`` has errors), ``ronda`` (the report
    does not allow another round) or ``formato`` (a report that is not valid).
    """

    def __init__(self, reason: str, problems: Sequence[str]) -> None:
        self.reason = reason
        self.problems = tuple(problems)
        super().__init__("\n".join(problems))


@dataclass(frozen=True)
class Assignment:
    """What a round gives the reviewer; ``text`` is the encargo, as it is passed."""

    milestone: int
    round: int
    reviewer: str
    """``revisores.spec`` of ``menairos.toml``: ``claude`` or ``codex``."""
    documents: tuple[str, ...]
    text: str


@dataclass(frozen=True)
class Saved:
    """The report just written: its round and the new findings of each section."""

    milestone: int
    file: str
    round: int
    added: dict[str, int]
    open_blockers: tuple[str, ...]
    open_stops: tuple[str, ...] = ()
    """Of the whole report: a stop of round 1 may still be unanswered."""
    withdrawn: bool = False
    """Whether an approval of the milestone, now out of date, was removed."""


def prompt() -> str:
    """The reviewer's instructions: the same text as the plugin's ``revisor-spec``."""
    return _PROMPT.read_text(encoding="utf-8")


def prepare(root: Path, milestone: int | None = None) -> Assignment:
    """The encargo of the next round.

    Raises :class:`menairos.spec_validation.UsageError` if ``spec validar`` cannot
    run, and :class:`ReviewRefused` if the review cannot start.
    """
    report = validate_spec(root, milestone)
    root = root.resolve()
    milestone = report.milestone
    errors = [e for e in report.errors if e.code != "E15"]
    if errors:
        found = [
            f"{e.code} {e.file} {e.path}".rstrip() + f": {e.message}" for e in errors
        ]
        raise ReviewRefused("capa-1", found)
    previous = _previous(root, milestone)
    round_number = 1 if previous is None else previous.round + 1
    config = apply_defaults("menairos", load_document(root / CONFIG_FILE))
    documents = spec_review.documents(milestone, root)
    lines = [
        f"Revisa la especificación del hito {milestone}, ronda {round_number}.",
        f"Raíz del proyecto: {root}",
        "Documentos (lee solo estos):",
        *(f"- {name}" for name in documents),
    ]
    if previous is not None:
        file = spec_review.report_file(milestone)
        lines.append(f"- {file} (la revisión de la ronda 1)")
        documents = (*documents, file)
    first = 1 if previous is None else previous.next_number
    lines.append(f"Empieza los ids en {spec_review.finding_id(first)}.")
    return Assignment(
        milestone,
        round_number,
        config["revisores"]["spec"],
        documents,
        "\n".join(lines) + "\n",
    )


def check_returned(
    root: Path, milestone: int, text: str
) -> tuple[spec_review.Review, spec_review.Review | None]:
    """What the reviewer returned, checked, and the report it adds to (if any).

    A new predicted stop has to be a question for Pedro (hito-1.md 4.4). It is
    only asked of what the reviewer returns, so older reports are still read.

    Raises :class:`ReviewRefused`: ``ronda`` if the report allows no more rounds,
    ``formato`` if the text does not follow it.
    """
    previous = _previous(root, milestone)
    allowed = spec_review.documents(milestone, root)
    if previous is not None:
        allowed = (*allowed, spec_review.report_file(milestone))
    returned, problems = spec_review.parse(text, allowed, title=False)
    first = 1 if previous is None else previous.next_number
    for item in returned.items:
        if not item.open:
            problems.append(
                f"{item.id}: el revisor solo escribe «{spec_review.OPEN}», no "
                f"«{item.state}»"
            )
        if item.number < first:
            problems.append(
                f"{item.id}: los ids empiezan en {spec_review.finding_id(first)}"
            )
        if item.section == spec_review.STOPS and not _QUESTION.search(item.change):
            problems.append(
                f"{item.id}: una parada es una pregunta para Pedro: su «**Cambio:**» "
                "la lleva escrita entre «¿» y «?»"
            )
    if problems:
        raise ReviewRefused("formato", problems)
    return returned, previous


def save(root: Path, milestone: int, text: str, *, today: date | None = None) -> Saved:
    """Write the report with what the reviewer returned, or raise without writing."""
    returned, previous = check_returned(root, milestone, text)
    tasks_file = f"{spec_review.SPECS_DIR}/hito-{milestone}.tareas.yaml"
    title = " ".join(load_required(root, tasks_file, "tareas")["titulo"].split())
    round_number = 1 if previous is None else previous.round + 1
    old = () if previous is None else previous.items
    lines = [
        f"# Revisión del hito {milestone} — {title}",
        "",
        f"> **Estado:** {today or date.today()}, ronda {round_number}. La escribe el "
        "revisor de `/validar-spec`.",
    ]
    for section in spec_review.SECTIONS:
        lines += ["", f"## {section}", ""]
        items = [i for i in (*old, *returned.items) if i.section == section]
        if not items:
            lines.append(spec_review.NONE)
        for item in items:
            lines += item.lines
    file = spec_review.report_file(milestone)
    written = spec_review.Review((*old, *returned.items), round_number)
    # Before the report: if the state cannot be written, nothing is.
    withdrawn = spec_report_files.withdraw_approval(root, milestone)
    spec_report_files.write_text(root / file, "\n".join(lines) + "\n")
    return Saved(
        milestone,
        file,
        round_number,
        {name: len(returned.of(name)) for name in spec_review.SECTIONS},
        tuple(i.id for i in spec_review.open_blockers(returned)),
        tuple(i.id for i in spec_review.open_stops(written)),
        withdrawn,
    )


@dataclass(frozen=True)
class Approval:
    """What ``spec aprobar`` left written; ``new`` is false if it already was."""

    milestone: int
    day: str
    new: bool
    warnings: tuple[str, ...]
    merged: tuple[str, ...] = ()
    """The changes of the diff merged now into ``producto.md`` and ``diseno.md``."""


def approve(
    root: Path, milestone: int | None = None, *, today: date | None = None
) -> Approval:
    """Note Pedro's OK in the state of ``/crear-spec``.

    It asks for ``spec validar`` without errors (so no blocker open), a report and,
    if round 1 left a blocker that was not discarded, the second round. The
    warnings (A05 among them) do not stop it. In a milestone with a diff, its
    proposed changes are merged into the documents first, all or nothing: with a
    conflict, or a write that fails, they stay as they were. Raises
    :class:`~menairos.spec_state.StateError` without a readable state (nothing to
    note it in), :class:`~menairos.spec_validation.UsageError` and
    :class:`ReviewRefused`.
    """
    state = spec_state.read(root)
    report = validate_spec(root, milestone)
    milestone = report.milestone
    if not report.ok:
        found = [
            f"{e.code} {e.file} {e.path}".rstrip() + f": {e.message}"
            for e in report.errors
        ]
        raise ReviewRefused("capa-1", found)
    file = spec_review.report_file(milestone)
    if not (root / file).is_file():
        raise ReviewRefused(
            "ronda", [f"falta {file}: el hito {milestone} no se ha revisado"]
        )
    second = spec_report_files.read_format2(root, milestone)
    if second is not None:
        # No rounds in format 2. E15 already looked at all this; it is asked again for
        # a file changed in between.
        written, problems = second
        if problems:
            raise ReviewRefused("formato", problems)
        pending = spec_report.blocking(written)
        if pending:
            raise ReviewRefused("capa-1", [spec_report.reason(i) for i in pending])
    else:
        review, problems = spec_review.read_report(root, milestone)
        if problems:  # E15 already says it; kept for a file changed in between
            raise ReviewRefused("formato", problems)
        blockers = review.of(spec_review.BLOCKERS)
        if review.round < spec_review.LAST_ROUND and any(
            not item.discarded for item in blockers
        ):
            raise ReviewRefused(
                "ronda",
                ["falta la segunda ronda: la primera dejó bloqueantes que repasar"],
            )
    day = today or date.today()
    marked = spec_state.approve(state, milestone, day)
    new = marked != state
    file = spec_changes.changes_file(milestone)
    if not new and state.uses_diff(milestone):
        late = spec_changes.pending(root, milestone)
        if late:
            raise ReviewRefused(
                "capa-1",
                [
                    f"E18 {file}: el hito {milestone} ya está aprobado y "
                    f"{', '.join(late)} siguen propuestos: lo que entra después de "
                    "aprobar pasa por otra validación, o por reabrir una fase, que "
                    "anulan la aprobación"
                ],
            )
    # The approval goes in the same step as the merge: both or neither.
    also = {spec_state.STATE_FILE: spec_state.dump(marked)} if new else {}
    try:
        merged = spec_changes.merge_into(root, milestone, also)
    except spec_changes.ChangesError as error:
        raise ReviewRefused(
            "capa-1", [f"E18 {file}: {problem}" for problem in error.problems]
        ) from None
    if new and not merged:
        spec_state.write(root, marked)
    return Approval(
        milestone,
        marked.mark(milestone).approved,
        new,
        tuple(f"{w.code} {w.path}: {w.message}" for w in report.warnings),
        merged,
    )


def _previous(root: Path, milestone: int) -> spec_review.Review | None:
    """The report that the next round adds to, ``None`` for round 1."""
    file = spec_review.report_file(milestone)
    if not (root / file).exists():
        return None
    if spec_report_files.read_format2(root, milestone) is not None:
        raise ReviewRefused(
            "formato",
            [
                f"{file} es del formato 2: lo lleva el bucle de /validar-spec, y "
                "las dos rondas de spec revision son las del formato anterior"
            ],
        )
    review, problems = spec_review.read_report(root, milestone)
    if problems:
        raise ReviewRefused(
            "formato", [f"{file} no cumple el formato: {p}" for p in problems]
        )
    if review.round >= spec_review.LAST_ROUND:
        raise ReviewRefused(
            "ronda",
            [
                f"{file} ya es de la ronda {review.round}: no hay una tercera. Si "
                "quedan bloqueantes, vuelve a /crear-spec; para empezar otro ciclo "
                "de revisión, borra el fichero (queda en la historia de git)"
            ],
        )
    pending = spec_review.open_blockers(review)
    if pending:
        listed = ", ".join(item.id for item in pending)
        raise ReviewRefused(
            "ronda",
            [
                f"quedan bloqueantes abiertos ({listed}): antes de la segunda ronda, "
                "cada uno tiene que estar «resuelto» o «descartado: motivo»"
            ],
        )
    if all(item.discarded for item in review.of(spec_review.BLOCKERS)):
        raise ReviewRefused(
            "ronda",
            [
                "no hace falta una segunda ronda: la primera no dejó ningún "
                f"bloqueante que repasar. Para empezar otro ciclo, borra {file}"
            ],
        )
    return review
