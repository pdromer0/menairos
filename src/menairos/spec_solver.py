"""The solver of ``/validar-spec`` (hito-2.md, «Solucionador»; diseno.md,
«Validación de la especificación en bucle»).

The subagent ``solucionador-spec`` decides the minor findings of a review and
fixes them in the documents of the specification; what is Pedro's it only
explains. This module is what the CLI does around it, without a model:

- :data:`CLASSES`: the closed list of twelve classes and who decides each one;
- :func:`read_findings`: the findings it gets, as JSON (the contract T-07 fills
  from the report);
- :func:`prepare`: its *encargo*, with only the findings, the specification,
  Pedro's previous decisions and the preparation of the milestone;
- :func:`check_answer`: what it returned, refused if it decides something that is
  Pedro's, does not say what it rests on or accepts more than five improvements;
- :func:`changes`: with git, the files changed since a commit that are not
  documents of the specification, or whose «Decisiones de Pedro» changed.

The ``estado`` of an answer is a verdict (``resuelto``, ``descartado`` or
``de-pedro``), not the state of the report: the loop (T-07) writes the report.

Messages are in Spanish, because they are shown to the user.
"""

import hashlib
import json
import os
import re
import subprocess
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from menairos import markdown, spec_next, spec_review
from menairos.models import cap_effort, model_choice
from menairos.schemas import apply_defaults, load_document
from menairos.spec_report import (
    FINDING_ID,
    NO_CONVERGE,
    PEDRO,
    PEDRO_CLASSES,
    SOLVER,
    SOLVER_CLASSES,
)
from menairos.spec_review_rounds import ReviewRefused
from menairos.spec_validation import (
    CONFIG_FILE,
    UsageError,
    latest_milestone,
    validate_spec,
)

CONDITIONAL = "condicional"
"""``no-converge``: Pedro's if the simplification it proposes touches one of his
classes; the solver's if not."""

CLASSES: dict[str, str] = {
    **dict.fromkeys(SOLVER_CLASSES, SOLVER),
    **dict.fromkeys(PEDRO_CLASSES, PEDRO),
    NO_CONVERGE: CONDITIONAL,
}
"""The twelve classes of diseno.md (those of the report, ``spec_report``) and who
decides each one."""

IMPROVEMENT = "mejora"
MAX_IMPROVEMENTS = 5
"""Accepted improvements per round, at most (rule 3 of the content rules)."""

OPEN = "abierto"
UNRESOLVED = "sin-resolver"
INPUT_STATES = (OPEN, UNRESOLVED)
"""The states a finding can have when it reaches the solver."""
BLOCKER_CASES = ("B1", "B2", "B3", "B4")
DATA_OR_SECURITY = "B3"

RESOLVED = "resuelto"
DISCARDED = "descartado"
FOR_PEDRO = "de-pedro"
VERDICTS = (RESOLVED, DISCARDED, FOR_PEDRO)

QUESTION_CLASSES = ("ya-cubierto", "jurisprudencia")
"""The only classes with which the solver closes what the reviewer asked Pedro: it is
already covered, or one of his decisions already answers it (#191)."""
ESCALATED_CLASS = "clase"
ESCALATED_QUESTION = "pregunta"
"""Why the CLI passes Pedro a finding the solver decided: its class is his, or the
reviewer asked it as a question for him."""

OPTIONS_MIN = 2
OPTIONS_MAX = 6
"""As in an escalation of ``salida.json``."""
CONTEXT_LINES = 2

MODEL_KEY = "solucionador_spec"
DECISIONS_ANCHOR = "decisiones-de-pedro"
_DECISIONS = re.compile(rf"(?:[0-9]+-?)*{DECISIONS_ANCHOR}(?:-.*)?")

_FINDING_KEYS = (
    "id",
    "bloqueante",
    "documento",
    "seccion",
    "problema",
    "cambio",
    "estado",
)
NO_CONVERGE_KEY = "no_converge"
BIG_KEY = "tarea_grande"
PEDRO_KEY = "decision_de_pedro"
_LOOP_KEYS = (NO_CONVERGE_KEY, BIG_KEY, PEDRO_KEY)
"""What the loop adds to a finding (T-07, T-08): its piece had findings in the round
before, it marks a task as big, or Pedro already decided it and the solver only writes
what he decided."""
BIG_MARKED = "marcada"
"""The reviewer marks the task as big for the first time: it is not split yet."""
BIG_SPLIT = "partir"
"""Marked big in two rounds in a row: it is split (rule 5)."""
BIG_VALUES = (BIG_MARKED, BIG_SPLIT)
SPLIT_CLASSES = ("refuerza", "alcance-coste-autonomia")
"""Splitting is the solver's (``refuerza``) unless it changes which tasks are
critical (``alcance-coste-autonomia``)."""

MODE_CLASSIFY = "clasificar"
MODE_APPLY = "aplicar"
MODES = (MODE_CLASSIFY, MODE_APPLY)
"""The two calls of a round of the loop: first it classifies without touching
anything, then it applies what the loop says (T-07)."""
_MODE_LINES = {
    MODE_CLASSIFY: (
        "Modo: clasificar. Decide cada hallazgo y di en «decision» qué escribirías y "
        "dónde, pero no cambies ningún documento: el bucle te pedirá después que "
        "apliques lo que toque."
    ),
    MODE_APPLY: (
        "Modo: aplicar. En «cambio» va lo que decidiste al clasificar: aplícalo con "
        "Edit y relee lo que has escrito. Si ya no lo ves claro, no lo toques: "
        "«de-pedro» como «duda»."
    ),
}
_RECOMMENDATION = re.compile(r"(?P<letter>[a-z])\)")
_BASE_KEYS = ("id", "clase", "estado", "decision", "apoyo")
_SUPPORT = "apoyo"
_NO_SUPPORT = "no dice en qué se apoya («apoyo»)"
_PEDRO_KEYS = ("contexto", "opciones", "recomendacion")
_TOUCHES = "toca"
_OPTION_KEYS = ("texto", "consecuencia")
_FENCE = re.compile(
    r"```[ \t]*(?:[\w-]+)?[ \t]*\n(?P<body>.*)\n[ \t]*```", re.DOTALL | re.IGNORECASE
)
_SHOWN = 60
TIMEOUT = 120


class FindingsInvalid(Exception):
    """The findings file is not valid (exit code 2); one problem per line."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = tuple(problems)
        super().__init__("\n".join(self.problems))


class ChangesError(Exception):
    """git failed, or the commit to compare with does not exist (exit code 2)."""


# ── The findings it gets ────────────────────────────────────────────────────


@dataclass(frozen=True)
class Finding:
    """A finding of the review, as the solver gets it."""

    id: str
    blocker: str | None
    """``B1`` to ``B4``, or ``None`` if it is not a blocker."""
    document: str
    section: str
    problem: str
    change: str
    state: str
    """``abierto`` or ``sin-resolver``."""
    no_converge: bool = False
    """Its piece had findings in the round before: it is ``no-converge``."""
    big: str | None = None
    """:data:`BIG_MARKED` or :data:`BIG_SPLIT` if it marks a task as big."""
    pedro_decision: str | None = None
    """What Pedro decided, in the pass after his answers: the solver writes it in the
    documents (``resuelto``) or says there is nothing to write (``descartado``); it
    never decides it again."""

    def as_json(self) -> dict[str, str | bool | None]:
        data: dict[str, str | bool | None] = {
            "id": self.id,
            "bloqueante": self.blocker,
            "documento": self.document,
            "seccion": self.section,
            "problema": self.problem,
            "cambio": self.change,
            "estado": self.state,
        }
        if self.no_converge:
            data[NO_CONVERGE_KEY] = True
        if self.big is not None:
            data[BIG_KEY] = self.big
        if self.pedro_decision is not None:
            data[PEDRO_KEY] = self.pedro_decision
        return data


def read_findings(text: str) -> tuple[Finding, ...]:
    """The findings of ``text``: ``{"hallazgos": [...]}``, every field required.

    Raises :class:`FindingsInvalid` with every problem it finds.
    """
    problems: list[str] = []
    items = _items(text, "los hallazgos", problems)
    found: list[Finding] = []
    seen: set[str] = set()
    for index, item in enumerate(items, 1):
        where = f"hallazgo {index}"
        if not isinstance(item, dict):
            problems.append(f"{where}: no es un objeto")
            continue
        fields: dict[str, Any] = item  # pyright: ignore[reportUnknownVariableType]
        number = fields.get("id")
        if not isinstance(number, str) or not FINDING_ID.fullmatch(number):
            problems.append(
                f"{where}: «id» tiene que ser como «V2-R-07», el del informe"
                f" (es {_shown(number)})"
            )
            continue
        where = number
        _check_keys(fields, _FINDING_KEYS, _LOOP_KEYS, where, problems)
        no_converge = fields.get(NO_CONVERGE_KEY, False)
        if not isinstance(no_converge, bool):
            problems.append(f"{where}: «{NO_CONVERGE_KEY}» es true o false")
        big = fields.get(BIG_KEY)
        if big is not None and big not in BIG_VALUES:
            listed = " o ".join(f"«{value}»" for value in BIG_VALUES)
            problems.append(f"{where}: «{BIG_KEY}» es {listed} (es {_shown(big)})")
        decision = fields.get(PEDRO_KEY)
        if PEDRO_KEY in fields and (
            not isinstance(decision, str) or not decision.strip()
        ):
            problems.append(f"{where}: «{PEDRO_KEY}» es un texto que no está vacío")
        if number in seen:
            problems.append(f"{number}: el id está repetido")
        seen.add(number)
        blocker = fields.get("bloqueante")
        if blocker is not None and blocker not in BLOCKER_CASES:
            problems.append(
                f"{where}: «bloqueante» es null o uno de "
                f"{', '.join(BLOCKER_CASES)} (es {_shown(blocker)})"
            )
        state = fields.get("estado")
        if state not in INPUT_STATES:
            problems.append(
                f"{where}: «estado» es «{OPEN}» o «{UNRESOLVED}» (es {_shown(state)})"
            )
        texts = [
            _text(fields, key, where, problems)
            for key in ("documento", "seccion", "problema", "cambio")
        ]
        keys = set(fields)
        complete = set(_FINDING_KEYS) <= keys <= {*_FINDING_KEYS, *_LOOP_KEYS}
        if complete and all(t is not None for t in texts):
            document, section, problem, change = (t or "" for t in texts)
            found.append(
                Finding(
                    number,
                    blocker,
                    document,
                    section,
                    problem,
                    change,
                    str(state),
                    no_converge is True,
                    big if big in BIG_VALUES else None,
                    decision
                    if isinstance(decision, str) and decision.strip()
                    else None,
                )
            )
    if not items and not problems:
        problems.append("no hay ningún hallazgo: no hay nada que decidir")
    if problems:
        raise FindingsInvalid(problems)
    return tuple(found)


# ── Its encargo ─────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Brief:
    """What the solver gets; ``text`` is the encargo, as it is passed."""

    milestone: int
    model: dict[str, str]
    """``modelos.solucionador_spec``: the one it is launched with."""
    warnings: tuple[str, ...]
    documents: tuple[str, ...]
    """The documents of the specification: the only ones it may change."""
    decisions: tuple[str, ...]
    """Where Pedro's previous decisions come from: «file § heading»."""
    preparation: tuple[str, ...]
    text: str


def prepare(
    root: Path, findings: str, milestone: int | None = None, mode: str | None = None
) -> Brief:
    """The encargo of the solver for ``findings`` (the text of the JSON file).

    ``mode`` is one of :data:`MODES` in the loop, and ``None`` for one call that
    decides and applies at once.

    Layer 1 has to pass, without counting E15 (the findings of the report in
    course). Raises :class:`~menairos.spec_validation.UsageError` if
    ``spec validar`` cannot run, :class:`FindingsInvalid` and
    :class:`~menairos.spec_review_rounds.ReviewRefused` (``capa-1``).
    """
    items = read_findings(findings)
    report = validate_spec(root, milestone)
    root = root.resolve()
    milestone = report.milestone
    errors = [e for e in report.errors if e.code != "E15"]
    if errors:
        found = [
            f"{e.code} {e.file} {e.path}".rstrip() + f": {e.message}" for e in errors
        ]
        raise ReviewRefused("capa-1", found)
    config = apply_defaults("menairos", load_document(root / CONFIG_FILE))
    choice, warning = cap_effort(model_choice(config["modelos"][MODEL_KEY]), MODEL_KEY)
    documents = editable(root, milestone)
    decisions = previous_decisions(root, milestone)
    preparation = spec_next.preparation_files(root, milestone)
    if mode is not None and mode not in MODES:
        raise UsageError(f"«{mode}» no es un modo del solucionador: {', '.join(MODES)}")
    lines = [
        f"Decide los hallazgos de la especificación del hito {milestone}.",
        f"Raíz del proyecto: {root}",
        *((_MODE_LINES[mode],) if mode is not None else ()),
        "",
        "Documentos de la especificación (los únicos que puedes cambiar, sin tocar"
        " sus secciones «Decisiones de Pedro»):",
        *(f"- {name}" for name in documents),
        "",
    ]
    read_only = [
        name for name in spec_review.documents(milestone, root) if name not in documents
    ]
    if read_only:
        lines += [
            "Documentos que lees pero no cambias: este hito escribe sus cambios como "
            f"un diff, en {spec_review.changes_file(milestone)}, con su formato (lo "
            "explica su comentario):",
            *(f"- {name}" for name in read_only),
            "",
        ]
    if preparation:
        lines += [
            "Preparación del hito (léela; no la cambies):",
            *(f"- {name}" for name in preparation),
        ]
    else:
        lines.append("Preparación del hito: no hay.")
    lines.append("")
    if decisions:
        lines.append(
            "Decisiones anteriores de Pedro, de este hito y de los anteriores:"
        )
        for source, text in decisions:
            # The fingerprint of the text: a line of the text cannot close it.
            mark = f"{source} · {hashlib.sha256(text.encode()).hexdigest()[:16]}"
            lines += ["", f"<<<<<< {mark}", text, f">>>>>> {mark}"]
    else:
        lines.append("Decisiones anteriores de Pedro: no hay.")
    payload = {"hallazgos": [item.as_json() for item in items]}
    lines += [
        "",
        f"Hallazgos ({len(items)}), en JSON:",
        "",
        json.dumps(payload, ensure_ascii=False, indent=2),
    ]
    return Brief(
        milestone,
        choice,
        () if warning is None else (warning,),
        documents,
        tuple(source for source, _ in decisions),
        preparation,
        "\n".join(lines) + "\n",
    )


def previous_decisions(root: Path, milestone: int) -> tuple[tuple[str, str], ...]:
    """The «Decisiones de Pedro» of every ``hito-K.md`` up to ``milestone``.

    Each one is ``(source, text)``: the first section whose anchor, without a
    leading number (``## 5. Decisiones de Pedro``), starts with
    ``decisiones-de-pedro``, at any level and with its subsections. Links are not
    followed: they could lead out of the repository.
    """
    found: list[tuple[str, str]] = []
    for number in range(milestone + 1):
        name = f"{spec_review.SPECS_DIR}/hito-{number}.md"
        path = root / name
        if path.is_symlink() or not path.is_file():
            continue
        try:
            document = markdown.read(path)
        except (OSError, UnicodeDecodeError) as error:
            raise UsageError(f"no se puede leer «{name}»: {error}") from None
        sections = decisions_sections(document)
        if sections:
            heading, text = sections[0]
            found.append((f"{name} § {heading}", text))
    return tuple(found)


def decisions_heading(document: markdown.Document) -> markdown.Heading | None:
    """The heading of the first «Decisiones de Pedro» of ``document``, if any: where
    his answers are recorded (``spec_answers_record``)."""
    return next((h for h in document.headings if _DECISIONS.fullmatch(h.anchor)), None)


def decisions_sections(document: markdown.Document) -> tuple[tuple[str, str], ...]:
    """Every «Decisiones de Pedro» of ``document``, in order: the heading and the
    text (heading line included) of each section whose anchor matches.
    :func:`previous_decisions` takes the first; :func:`changes` compares them
    all."""
    found: list[tuple[str, str]] = []
    for heading in document.headings:
        if _DECISIONS.fullmatch(heading.anchor):
            lines = [document.lines[heading.line - 1], *document.section(heading)]
            text = "\n".join(line.text for line in lines).strip("\n")
            found.append((heading.text, text))
    return tuple(found)


# ── What it returns ─────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Option:
    text: str
    consequence: str


@dataclass(frozen=True)
class Verdict:
    """What the solver decided about one finding."""

    id: str
    cls: str
    state: str
    decision: str
    support: str
    context: str | None = None
    options: tuple[Option, ...] = ()
    recommendation: str | None = None
    touches: tuple[str, ...] | None = None
    """With ``no-converge``: the classes of Pedro its simplification touches."""


@dataclass(frozen=True)
class Answer:
    """An answer of the solver that passed every check, in the order it came."""

    verdicts: tuple[Verdict, ...]

    @property
    def decided(self) -> tuple[Verdict, ...]:
        return tuple(v for v in self.verdicts if v.state != FOR_PEDRO)

    @property
    def for_pedro(self) -> tuple[Verdict, ...]:
        return tuple(v for v in self.verdicts if v.state == FOR_PEDRO)

    @property
    def accepted_improvements(self) -> int:
        return sum(v.cls == IMPROVEMENT and v.state == RESOLVED for v in self.verdicts)


def check_answer(
    text: str,
    findings: Sequence[Finding],
    *,
    loop: bool = False,
    questions: Collection[str] = (),
    escalate: bool = False,
) -> Answer:
    """What the solver returned for ``findings``, checked.

    Raises :class:`~menairos.spec_review_rounds.ReviewRefused` (``respuesta``)
    with every problem: a finding of Pedro's (by its class, by the simplification
    of a ``no-converge``, because it is ``sin-resolver`` or because the reviewer
    asked it as a question, its id in ``questions``) that it decides, one without
    what it rests on, more than five accepted improvements, and anything out of
    the format.

    With ``escalate`` (the loop, classifying), what it decides of Pedro's by its
    class or as a question is not refused: :func:`escalate` passes it to Pedro. A
    ``sin-resolver`` it decides is refused anyway.
    """
    problems: list[str] = []
    items = read_blocks(_unfenced(text), problems)
    by_id = {finding.id: finding for finding in findings}
    verdicts: list[Verdict] = []
    seen: set[str] = set()
    for index, item in enumerate(items, 1):
        number, verdict = _verdict(item, index, problems)
        if number is None:
            continue
        if number in seen:
            problems.append(f"{number}: está repetido")
            continue
        seen.add(number)
        finding = by_id.get(number)
        if finding is None:
            problems.append(f"{number}: no es uno de los hallazgos del encargo")
            continue
        if verdict is None:  # its problems are already said
            continue
        problems += _who_decides(verdict, finding, number in questions, escalate)
        if loop:
            problems += _loop_rules(verdict, finding)
        verdicts.append(verdict)
    missing = [finding.id for finding in findings if finding.id not in seen]
    if missing:
        problems.append(f"faltan hallazgos del encargo: {', '.join(missing)}")
    answer = Answer(tuple(verdicts))
    # What Pedro decided, or what goes to him, is not an improvement the solver accepts.
    accepted = sum(
        v.cls == IMPROVEMENT
        and v.state == RESOLVED
        and by_id[v.id].pedro_decision is None
        and not (escalate and v.id in questions)
        for v in verdicts
    )
    if accepted > MAX_IMPROVEMENTS:
        problems.append(
            f"acepta {accepted} mejoras («{IMPROVEMENT}» y "
            f"«{RESOLVED}»): como mucho {MAX_IMPROVEMENTS} por vuelta; las demás, "
            f"«{DISCARDED}» con su motivo"
        )
    if problems:
        raise ReviewRefused("respuesta", problems)
    return answer


def _verdict(
    item: object, index: int, problems: list[str]
) -> tuple[str | None, Verdict | None]:
    """The id of one element of the answer and its verdict, ``None`` if they are
    not valid (with their problems said)."""
    where = f"elemento {index}"
    if not isinstance(item, dict):
        problems.append(f"{where}: no es un objeto")
        return None, None
    fields: dict[str, Any] = item  # pyright: ignore[reportUnknownVariableType]
    number = fields.get("id")
    if not isinstance(number, str) or not FINDING_ID.fullmatch(number):
        problems.append(f"{where}: «id» no es el de un hallazgo ({_shown(number)})")
        return None, None
    where = number
    cls, state = fields.get("clase"), fields.get("estado")
    count = len(problems)
    if not isinstance(cls, str) or cls not in CLASSES:
        problems.append(f"{where}: {_shown(cls)} no es una de las doce clases")
    if state not in VERDICTS:
        listed = ", ".join(f"«{v}»" for v in VERDICTS)
        problems.append(f"{where}: «estado» es {listed} (es {_shown(state)})")
    required = (
        *(key for key in _BASE_KEYS if key != _SUPPORT),
        *(_PEDRO_KEYS if state == FOR_PEDRO else ()),
        *((_TOUCHES,) if cls == NO_CONVERGE else ()),
    )
    _check_keys(fields, required, (_SUPPORT,), where, problems)
    decision = _text(fields, "decision", where, problems)
    support = _text(fields, _SUPPORT, where, problems, _NO_SUPPORT)
    if _SUPPORT not in fields:
        problems.append(f"{where}: {_NO_SUPPORT}")
    context = options = recommendation = touches = None
    if state == FOR_PEDRO:
        context = _text(fields, "contexto", where, problems)
        if context is not None and len(context.strip().splitlines()) > CONTEXT_LINES:
            problems.append(
                f"{where}: el «contexto» va en {CONTEXT_LINES} líneas como mucho"
            )
        if "opciones" in fields:
            options = _options(fields["opciones"], where, problems)
        recommendation = _text(fields, "recomendacion", where, problems)
    if cls == NO_CONVERGE and _TOUCHES in fields:
        touches = _touches(fields[_TOUCHES], where, problems)
    if len(problems) > count:
        return number, None
    return number, Verdict(
        number,
        str(cls),
        str(state),
        decision or "",
        support or "",
        context,
        options or (),
        recommendation,
        touches,
    )


def _who_decides(
    verdict: Verdict, finding: Finding, question: bool = False, escalate: bool = False
) -> list[str]:
    """Whether the verdict respects who decides the finding (hito-2.md).

    With ``escalate``, what is Pedro's by its class or as a ``question`` and the solver
    decides is no problem here: :func:`escalate` passes it to him."""
    where, cls, state = verdict.id, verdict.cls, verdict.state
    if finding.pedro_decision is not None:
        if state == FOR_PEDRO:
            return [
                f"{where}: Pedro ya lo decidió: escribe lo que decidió («{RESOLVED}») "
                f"o di que no hay nada que escribir («{DISCARDED}»), no «{state}»"
            ]
        return []
    if finding.state == UNRESOLVED:
        if state == FOR_PEDRO:
            return []
        what = (
            "un B3 «sin-resolver»"
            if finding.blocker == DATA_OR_SECURITY
            else ("«sin-resolver»")
        )
        return [
            f"{where}: es {what}: el solucionador no lo decide, lo cierra Pedro "
            f"(«{FOR_PEDRO}», no «{state}»)"
        ]
    if escalate and escalation_reason(verdict, finding, question) is not None:
        return []
    if CLASSES[cls] == PEDRO and state != FOR_PEDRO:
        return [f"{where}: «{cls}» es de Pedro: «{FOR_PEDRO}», no «{state}»"]
    if question and cls not in QUESTION_CLASSES and state != FOR_PEDRO:
        listed = " o ".join(f"«{c}»" for c in QUESTION_CLASSES)
        return [
            f"{where}: el revisor lo planteó como pregunta para Pedro: el "
            f"solucionador solo lo cierra como {listed}; si no, «{FOR_PEDRO}», no "
            f"«{state}»"
        ]
    if cls == NO_CONVERGE:
        touched = ", ".join(f"«{c}»" for c in verdict.touches or ())
        if touched and state != FOR_PEDRO:
            return [
                f"{where}: su simplificación toca clases de Pedro ({touched}): "
                f"«{FOR_PEDRO}», no «{state}»"
            ]
        if not touched and state == FOR_PEDRO:
            return [
                f"{where}: «{NO_CONVERGE}» sin clases de Pedro en «{_TOUCHES}» lo "
                f"decide el solucionador; si hay duda, pon «duda» en «{_TOUCHES}»"
            ]
        return []
    if CLASSES[cls] == SOLVER and state == FOR_PEDRO:
        return [
            f"{where}: «{cls}» lo decide el solucionador; si es de Pedro, usa su "
            "clase (ante la duda, «duda»)"
        ]
    if cls == "ya-cubierto" and state != DISCARDED:
        return [f"{where}: «ya-cubierto» se descarta citando dónde está cubierto"]
    if cls in ("refuerza", "contradiccion-interna") and state != RESOLVED:
        return [f"{where}: «{cls}» se resuelve: escribe el arreglo"]
    return []


def escalation_reason(
    verdict: Verdict, finding: Finding, question: bool = False
) -> str | None:
    """Why the CLI passes Pedro a finding the solver decided, or ``None``: its class is
    his (:data:`ESCALATED_CLASS`), or the reviewer asked it as a ``question`` and the
    solver did not close it with one of :data:`QUESTION_CLASSES`
    (:data:`ESCALATED_QUESTION`). Never what Pedro already decided."""
    if verdict.state == FOR_PEDRO or finding.pedro_decision is not None:
        return None
    if finding.state == UNRESOLVED:
        return None  # the solver never decides it: refused, not escalated
    if question and verdict.cls not in QUESTION_CLASSES:
        return ESCALATED_QUESTION
    if CLASSES[verdict.cls] == PEDRO or (
        verdict.cls == NO_CONVERGE and verdict.touches
    ):
        return ESCALATED_CLASS
    return None


@dataclass(frozen=True)
class Escalation:
    """A finding the solver decided and the CLI passed to Pedro."""

    id: str
    reason: str
    """:data:`ESCALATED_CLASS` or :data:`ESCALATED_QUESTION`."""


def escalate(
    answer: Answer, findings: Sequence[Finding], questions: Collection[str] = ()
) -> tuple[Answer, tuple[Escalation, ...]]:
    """``answer`` with what is Pedro's and the solver decided passed to him
    (:func:`escalation_reason`), and which ones.

    Nothing of it is applied. Its question gets the solver's proposal as option a),
    the one recommended, so Pedro can answer it with a letter; option b) is to leave
    the documents as they are or, if the solver discarded it, what the reviewer
    proposes."""
    by_id = {finding.id: finding for finding in findings}
    verdicts: list[Verdict] = []
    found: list[Escalation] = []
    for verdict in answer.verdicts:
        finding = by_id[verdict.id]
        reason = escalation_reason(verdict, finding, verdict.id in questions)
        if reason is None:
            verdicts.append(verdict)
            continue
        verdicts.append(_escalated(verdict, finding, reason))
        found.append(Escalation(verdict.id, reason))
    return Answer(tuple(verdicts)), tuple(found)


def _escalated(verdict: Verdict, finding: Finding, reason: str) -> Verdict:
    why = (
        "el revisor lo planteó como pregunta para Pedro"
        if reason == ESCALATED_QUESTION
        else f"«{verdict.cls}» es de Pedro, aunque el solucionador lo diera por "
        f"«{verdict.state}»"
    )
    proposal = _one_line(verdict.decision)
    if verdict.state == RESOLVED:
        options = (
            Option(
                f"a) {proposal}",
                "Se escribe en la pasada, como propone el solucionador.",
            ),
            Option(
                "b) Dejar los documentos como están",
                "No cambia nada: lo que señala el hallazgo sigue como está.",
            ),
        )
    else:
        options = (
            Option(
                f"a) Dejarlo como está: {proposal}",
                "No cambia nada, como propone el solucionador.",
            ),
            Option(
                f"b) Lo que propone el revisor: {_one_line(finding.change)}",
                "Se escribe en la pasada.",
            ),
        )
    return replace(
        verdict,
        state=FOR_PEDRO,
        decision="¿Vale lo que propone el solucionador (la opción a)?",
        context=f"La CLI te lo pasa: {why}.",
        options=options,
        recommendation=(
            f"a), es lo que propone el solucionador: {_one_line(verdict.support)}"
        ),
    )


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _loop_rules(verdict: Verdict, finding: Finding) -> list[str]:
    """What the loop asks besides who decides: ``no-converge`` only and always for
    what it marks, a task marked big split only the second time, and a
    recommendation that names its option (the report writes it as a letter)."""
    where, cls = verdict.id, verdict.cls
    problems: list[str] = []
    if finding.no_converge and cls != NO_CONVERGE:
        problems.append(
            f"{where}: su pieza tuvo hallazgos en la vuelta anterior: es "
            f"«{NO_CONVERGE}» (propón simplificarla), no «{cls}»"
        )
    if not finding.no_converge and cls == NO_CONVERGE:
        problems.append(
            f"{where}: «{NO_CONVERGE}» solo vale para lo que el bucle marca así"
        )
    if finding.big == BIG_MARKED and verdict.state == RESOLVED:
        problems.append(
            f"{where}: la tarea sale grande por primera vez: no se parte hasta que "
            f"vuelva a salir («{DISCARDED}», o «{FOR_PEDRO}» si es de Pedro)"
        )
    if finding.big == BIG_SPLIT and cls not in SPLIT_CLASSES:
        problems.append(
            f"{where}: la tarea sale grande dos vueltas seguidas: se parte "
            "(«refuerza») o, si cambia qué tareas son críticas, es de Pedro "
            "(«alcance-coste-autonomia»)"
        )
    if verdict.state == FOR_PEDRO and verdict.recommendation is not None:
        found = _RECOMMENDATION.match(verdict.recommendation.strip())
        letters = [chr(ord("a") + i) for i in range(len(verdict.options))]
        if found is None or found["letter"] not in letters:
            listed = ", ".join(f"«{letter})»" for letter in letters)
            problems.append(
                f"{where}: «recomendacion» empieza por la letra de una opción: {listed}"
            )
    return problems


def _options(value: object, where: str, problems: list[str]) -> tuple[Option, ...]:
    if not isinstance(value, list):
        problems.append(f"{where}: «opciones» es una lista")
        return ()
    listed: list[Any] = value  # pyright: ignore[reportUnknownVariableType]
    if not OPTIONS_MIN <= len(listed) <= OPTIONS_MAX:
        problems.append(
            f"{where}: van de {OPTIONS_MIN} a {OPTIONS_MAX} opciones "
            f"(hay {len(listed)})"
        )
    found: list[Option] = []
    for number, option in enumerate(listed, 1):
        here = f"{where}, opción {number}"
        if not isinstance(option, dict):
            problems.append(f"{here}: no es un objeto")
            continue
        fields: dict[str, Any] = option  # pyright: ignore[reportUnknownVariableType]
        _check_keys(fields, _OPTION_KEYS, (), here, problems)
        text = _text(fields, "texto", here, problems)
        consequence = _text(fields, "consecuencia", here, problems)
        if text is not None and consequence is not None:
            found.append(Option(text, consequence))
    return tuple(found)


def _touches(value: object, where: str, problems: list[str]) -> tuple[str, ...]:
    if not isinstance(value, list):
        problems.append(f"{where}: «{_TOUCHES}» es una lista (puede ir vacía)")
        return ()
    listed: list[Any] = value  # pyright: ignore[reportUnknownVariableType]
    found: list[str] = []
    for cls in listed:
        if cls not in PEDRO_CLASSES:
            problems.append(
                f"{where}: en «{_TOUCHES}» van clases de Pedro, no {_shown(cls)}"
            )
        elif cls in found:
            problems.append(f"{where}: «{cls}» está repetida en «{_TOUCHES}»")
        else:
            found.append(cls)
    return tuple(found)


# ── The answer, in blocks ───────────────────────────────────────────────────

ANSWER_FIELDS = (
    "clase",
    "estado",
    "decision",
    "apoyo",
    "contexto",
    "opcion",
    "consecuencia",
    "recomendacion",
    _TOUCHES,
)
"""The keys of a block, as ``clave: valor`` lines (``opcion`` and ``consecuencia`` go in
pairs, one pair per option)."""
NONE_TOUCHED = "ninguna"
"""``toca: ninguna``: the simplification touches no class of Pedro."""
_OPTION = "opcion"
_CONSEQUENCE = "consecuencia"
_MULTILINE = "contexto"
"""The only field whose lines are kept apart: it is counted in lines."""
_HEADER = re.compile(r"##[ \t]+(?P<id>\S+)[ \t]*")
_FIELD = re.compile(r"(?P<key>[a-z_]+)[ \t]*:(?:[ \t]*(?P<value>.*?))?[ \t]*")


def read_blocks(text: str, problems: list[str]) -> list[dict[str, Any]]:
    """The blocks of an answer of the solver, as the fields of each verdict.

    A block starts with ``## V1-R-01`` and has one ``clave: valor`` line per field.
    Nothing is escaped: the value is the rest of the line, quotes included. A line
    indented with two spaces or a tab goes on with the field before it (joined with a
    space, but ``contexto`` keeps its lines). Blank lines do not count. Any other line
    is a problem that says its number.
    """
    items: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    last: tuple[dict[str, Any], str] | None = None
    for number, raw in enumerate(text.removeprefix("\ufeff").splitlines(), 1):
        line = raw.rstrip()
        where = f"la respuesta, línea {number}"
        if not line.strip():
            continue
        if line[:1] in (" ", "\t"):
            if last is None:
                problems.append(
                    f"{where}: va sangrada, pero no sigue a ningún campo "
                    f"({_shown(line)})"
                )
                continue
            target, key = last
            joint = "\n" if key == _MULTILINE else " "
            target[key] = f"{target[key]}{joint}{line.strip()}".strip()
            continue
        header = _HEADER.fullmatch(line)
        if header:
            current = {"id": header["id"]}
            items.append(current)
            last = None
            continue
        if current is None:
            problems.append(
                f"{where}: antes del primer «## V1-R-01» no va nada ({_shown(line)})"
            )
            continue
        last = _block_field(line, current, where, problems)
    if not items and not problems:
        problems.append("la respuesta no trae ningún bloque «## V1-R-01»")
    return items


def retry_brief(brief: str, problems: Sequence[str], answer: str, undone: bool) -> str:
    """The encargo of a solver that tries again: ``brief`` as it was, the problems of
    its answer, word for word, and the answer itself, between marks a line of it
    cannot close. ``undone``: the changes it made were set aside."""
    mark = f"respuesta anterior · {hashlib.sha256(answer.encode()).hexdigest()[:16]}"
    lines = [
        brief.rstrip("\n"),
        "",
        "## Tu respuesta anterior no vale",
        "",
        *(f"- {problem}" for problem in problems),
        "",
    ]
    if undone:
        lines += [
            "Los cambios que hiciste en los documentos se han deshecho: vuelve a "
            "hacerlos.",
            "",
        ]
    lines += [
        "Esto es lo que devolviste:",
        "",
        f"<<<<<< {mark}",
        answer.rstrip("\n"),
        f">>>>>> {mark}",
        "",
        "Devuelve la respuesta entera, corregida, y solo la respuesta.",
    ]
    return "\n".join(lines) + "\n"


def _block_field(
    line: str, block: dict[str, Any], where: str, problems: list[str]
) -> tuple[dict[str, Any], str] | None:
    """Put one ``clave: valor`` line in ``block``; where the next indented line goes."""
    found = _FIELD.fullmatch(line)
    if found is None or found["key"] not in ANSWER_FIELDS:
        listed = ", ".join(f"«{key}»" for key in ANSWER_FIELDS)
        problems.append(
            f"{where}: no es «clave: valor» con una de estas claves: {listed}; si "
            f"sigue al campo de antes, va sangrada con dos espacios ({_shown(line)})"
        )
        return None
    key, value = found["key"], found["value"] or ""
    if key == _OPTION:
        option = {"texto": value}
        block.setdefault("opciones", []).append(option)
        return option, "texto"
    if key == _CONSEQUENCE:
        options = block.get("opciones") or []
        if not options or _CONSEQUENCE in options[-1]:
            problems.append(
                f"{where}: «{_CONSEQUENCE}» va justo después de su «opcion»"
            )
            return None
        options[-1][_CONSEQUENCE] = value
        return options[-1], _CONSEQUENCE
    if key in block:
        problems.append(f"{where}: «{key}» está repetida en {block['id']}")
        return None
    if key == _TOUCHES:
        block[key] = _touched(value, where, problems)
        return None
    block[key] = value
    return block, key


def _touched(value: str, where: str, problems: list[str]) -> list[str]:
    """``toca: ninguna`` or the classes, separated by commas."""
    if value == NONE_TOUCHED:
        return []
    listed = [part.strip() for part in value.split(",")]
    if not value or not all(listed):
        problems.append(
            f"{where}: «{_TOUCHES}» es «{NONE_TOUCHED}» o las clases de Pedro "
            "separadas por comas"
        )
        return []
    return listed


# ── What it changed ─────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Changes:
    """The files changed since ``since`` and the ones the solver may not change.

    ``outside`` are the files that are not documents of the specification, the
    documents that were deleted or created (the solver only edits them) and the
    ones whose «Decisiones de Pedro» changed.
    ``problems`` says why, one line each. Paths are relative to the top of the
    repository, as git gives them.
    """

    milestone: int
    since: str
    """The full SHA of the commit compared with."""
    changed: tuple[str, ...]
    outside: tuple[str, ...]
    problems: tuple[str, ...]


_GIT_DIFF = (
    "diff",
    "--name-status",
    "-z",
    "--no-renames",
    "--no-ext-diff",
    "--no-textconv",
    "--no-relative",
    "--ignore-submodules=none",
)
_DELETED, _ADDED = "D", "A"


def editable(root: Path, milestone: int) -> tuple[str, ...]:
    """The documents the solver may change: those of the review, except
    ``producto.md`` and ``diseno.md`` in a milestone that changes them as a diff
    (their changes go to the diff)."""
    names = spec_review.documents(milestone, root)
    if spec_review.changes_file(milestone) not in names:
        return names
    return tuple(n for n in names if n not in ("docs/producto.md", "docs/diseno.md"))


def changes(root: Path, since: str, milestone: int | None = None) -> Changes:
    """What changed since commit ``since``: in the index, in the working tree and
    the untracked files that are not ignored.

    ``since`` is the commit before the solver ran, with nothing uncommitted then:
    what was already changed would count as the solver's. A commit made after it
    counts too. A rename counts as both names, and a change anywhere in the
    repository counts, also outside ``root``. Raises :class:`ChangesError` if git
    fails or ``since`` is not a commit, and :class:`UsageError` without a
    milestone.
    """
    if not root.is_dir():
        raise UsageError(f"la raíz «{root}» no existe o no es una carpeta")
    if milestone is None:
        milestone = latest_milestone(root)
    if not since or since.startswith("-"):
        raise ChangesError(f"«{since}» no es un commit")
    top = Path(_git(root, "rev-parse", "--show-toplevel").decode().rstrip("\n"))
    prefix = _git(root, "rev-parse", "--show-prefix").decode().rstrip("\n")
    done = _run(root, "rev-parse", "--verify", "--quiet", f"{since}^{{commit}}")
    if done.returncode != 0:
        raise ChangesError(f"«{since}» no es un commit de este repositorio")
    sha = done.stdout.decode().strip()
    statuses: dict[str, set[str]] = {}
    for listed in (
        _git(top, *_GIT_DIFF, sha, "--"),
        _git(top, *_GIT_DIFF, "--cached", sha, "--"),
    ):
        fields = listed.split(b"\0")
        for status, name in zip(fields[0::2], fields[1::2], strict=False):
            if name:
                path = name.decode("utf-8", "replace")
                statuses.setdefault(path, set()).add(status.decode()[:1])
    untracked = _git(
        top, "ls-files", "-z", "--others", "--exclude-standard", "--full-name"
    )
    for name in untracked.split(b"\0"):
        if name:
            statuses.setdefault(name.decode("utf-8", "replace"), set()).add(_ADDED)
    allowed = {prefix + name for name in editable(root, milestone)}
    outside: list[str] = []
    problems: list[str] = []
    for path in sorted(statuses):
        if path not in allowed:
            outside.append(path)
            problems.append(
                f"«{path}» no es un documento de la especificación del hito {milestone}"
            )
        elif statuses[path] & {_DELETED, _ADDED}:
            what = "borrado" if _DELETED in statuses[path] else "creado"
            outside.append(path)
            problems.append(
                f"«{path}» es un documento de la especificación, pero se ha {what}: "
                "solo se edita"
            )
        elif _decisions_touched(top, sha, path):
            outside.append(path)
            problems.append(
                f"«{path}» cambia su sección «Decisiones de Pedro»: es de Pedro, el "
                "solucionador no la toca"
            )
    return Changes(
        milestone, sha, tuple(sorted(statuses)), tuple(outside), tuple(problems)
    )


def _decisions_touched(top: Path, sha: str, path: str) -> bool:
    """Whether the «Decisiones de Pedro» of ``path`` changed since ``sha``: in the
    working tree or in the index. Adding or removing a section counts, and so does
    any change to a file that is not UTF-8 (its sections cannot be read)."""
    before = _decisions_of(_git(top, "cat-file", "blob", f"{sha}:{path}"))
    try:
        now = (top / path).read_bytes()
    except OSError as error:
        raise ChangesError(f"no se puede leer «{path}»: {error}") from None
    staged = _git(top, "cat-file", "blob", f":{path}")
    return any(_decisions_of(data) != before for data in (now, staged))


def _decisions_of(data: bytes) -> tuple[str, ...] | bytes:
    """The texts of every «Decisiones de Pedro» of ``data``, or ``data`` itself if
    it is not UTF-8."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return data
    return tuple(text for _, text in decisions_sections(markdown.parse(text)))


def _environment() -> dict[str, str]:
    """The user's environment without the ``GIT_*`` variables, which could point
    git at another repository: their configuration still counts (global ignores,
    ``safe.directory``), as in the other local commands."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def _run(cwd: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            ["git", "-c", "core.fsmonitor=false", "--no-optional-locks", *args],
            cwd=cwd,
            env=_environment(),
            capture_output=True,
            timeout=TIMEOUT,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ChangesError(f"git {args[0]} no se pudo ejecutar: {error}") from None


def _git(cwd: Path, *args: str) -> bytes:
    done = _run(cwd, *args)
    if done.returncode != 0:
        lines = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ChangesError(f"git {args[0]} falló: {(lines or ['—'])[-1]}")
    return done.stdout


# ── Common ──────────────────────────────────────────────────────────────────


def _items(text: str, what: str, problems: list[str]) -> list[Any]:
    """The list under ``hallazgos`` of a JSON object that has nothing else."""
    try:
        data = json.loads(
            text,
            object_pairs_hook=_no_repeated_keys,
            parse_constant=_no_constant,
        )
    except (ValueError, RecursionError) as error:
        problems.append(f"{what} no es JSON válido: {error}")
        return []
    if not isinstance(data, dict) or set(data) != {"hallazgos"}:  # pyright: ignore[reportUnknownArgumentType]
        problems.append(f"{what}: tiene que ser un objeto con solo «hallazgos»")
        return []
    items = data["hallazgos"]  # pyright: ignore[reportUnknownVariableType]
    if not isinstance(items, list):
        problems.append(f"{what}: «hallazgos» tiene que ser una lista")
        return []
    return items  # pyright: ignore[reportUnknownVariableType]


def _no_repeated_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    keys = [key for key, _ in pairs]
    repeated = sorted({key for key in keys if keys.count(key) > 1})
    if repeated:
        raise ValueError(f"clave repetida: {', '.join(repeated)}")
    return dict(pairs)


def _no_constant(name: str) -> None:
    raise ValueError(f"«{name}» no es un valor JSON")


def _unfenced(text: str) -> str:
    """The JSON of an answer, also inside one ```json block and nothing else."""
    stripped = text.strip()
    found = _FENCE.fullmatch(stripped)
    return found["body"] if found else stripped


def _check_keys(
    fields: Mapping[str, Any],
    required: Sequence[str],
    optional: Sequence[str],
    where: str,
    problems: list[str],
) -> None:
    missing = [key for key in required if key not in fields]
    extra = sorted(set(fields) - {*required, *optional})
    if missing:
        problems.append(f"{where}: faltan {', '.join(f'«{k}»' for k in missing)}")
    if extra:
        problems.append(f"{where}: sobran {', '.join(f'«{k}»' for k in extra)}")


def _text(
    fields: Mapping[str, Any],
    key: str,
    where: str,
    problems: list[str],
    empty: str | None = None,
) -> str | None:
    """The text of ``key``; one that is missing is already said by the keys."""
    if key not in fields:
        return None
    value = fields[key]
    if not isinstance(value, str) or not value.strip():
        problems.append(f"{where}: {empty or f'«{key}» está vacío o no es un texto'}")
        return None
    return value


def _shown(value: object) -> str:
    """A value of the JSON as it is shown in a message: a text between «»."""
    if not isinstance(value, str):
        text = json.dumps(value, ensure_ascii=False)
        return text if len(text) <= _SHOWN else text[: _SHOWN - 1] + "…"
    text = " ".join(value.split())
    return f"«{text if len(text) <= _SHOWN else text[: _SHOWN - 1] + '…'}»"
