"""The App's structured comments and the pull request body (hito-1.md 1.5, T-05).

Whatever a model session wrote reaches GitHub through here, with the App as its
author, so nothing the model wrote may pass for something else:

* **The mark.** Every structured comment of the App starts with one line::

      <!-- menairos:comentario tipo=sesion hito=1 tarea=T-05 papel=implementar
      intento=1 ejecucion=123 huella=0662cde8382740cb -->

  (in one line: here it is cut to fit).

  It is the **first** line, so no text after it (an unclosed code fence, an
  unclosed HTML comment) can hide it. ``huella`` is the digest of the
  ``salida.json`` the publisher received: repeating the publisher finds its own
  comments, and a new session in the same run publishes its own. This is the
  only place that writes or reads the mark; ``menairos contexto`` keeps only
  the App's comments that carry it (T-03).
* **Texts of the model, in code blocks.** Each one goes in a fenced block longer
  than any run of backticks in it, so it mentions nobody, links nothing, hides
  nothing and holds no mark. Its lines are cut at 100 columns (at the last
  space, or at 100 if there is none), because GitHub does not wrap a code block
  and the escalations are answered from a phone. :func:`texts` gives them back,
  cut.
* **One comment per group of texts** (the groups of the schema, T-04-D12), and
  each comment fits in GitHub: over :data:`COMMENT_MAX` bytes, the longest text
  gives way to a fixed notice, until it fits.
* **The pull request body** stays Markdown: every ``<!--`` is shown as text,
  every closing keyword followed by an issue reference goes in inline code, and
  the publisher writes the only ``## Closes #N``, with the issue of the
  workflow's inputs, and the ``- PR abierto:`` line of ``## Métricas``.
"""

import hashlib
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from menairos import markdown, redaction

COMMENT_MAX = 65535
"""Bytes of a comment or a body: the ``summary`` of a check (T-04-D12)."""
LINE_WIDTH = 100
"""Columns of a line inside a code block."""
ESCALATION_WIDTH = 30
"""Columns of the texts of an escalation: Pedro reads it on his phone, where a
code block shows about 30 without scrolling (T-14, his measure)."""
NOTICE = "(texto omitido: no cabe en un comentario de GitHub)"
"""What replaces a text that does not fit."""
BODY_NOTICE = (
    "(cuerpo omitido: no cabe en un PR de GitHub; el plan y las métricas están "
    "en el issue)"
)
"""What replaces a pull request body that does not fit."""

KINDS: tuple[str, ...] = (
    "sesion",
    "escalado",
    "metricas",
    "fallo",
    "revision",
    "reserva",
    "fusion",
    "seguimiento",
    "aviso",
    "lanzamiento",
    "recordatorio",
)
"""The kinds of mark. ``reserva`` and ``fusion`` are the merge
job's (T-10): the reservation of a correction and its notices. ``seguimiento`` is
the mark of the tracking issue's body (T-12, :mod:`menairos.tracking`). ``aviso``
is a notice of the orchestrator in the tracking issue (T-11,
:mod:`menairos.notices`). ``lanzamiento`` says which run launched an attempt of a
session (T-13, :mod:`menairos.launches`); ``recordatorio`` is the repaso's
reminder of an escalation with no answer (T-13, :mod:`menairos.sweep`)."""
ROLES: tuple[str, ...] = (
    "implementar",
    "corregir",
    "revisar",
    "cerrar",
    "fusion",
    "seguimiento",
    "orquestador",
    "repaso",
)
"""Who writes: a session's role, or a job with no model (the merge job, ``fusion``,
the tracking one, ``seguimiento``, the orchestrator, ``orquestador``, and the
repaso, ``repaso``)."""
TASK_ID = r"T-(?:[0-9]{2}|[1-9][0-9]{2})"
"""A task's id, as the mark reads it (T-05, T-104; not T-010)."""
_TASK = rf"{TASK_ID}|cierre"
_PREFIX = "<!-- menairos:comentario "
_MARK = re.compile(
    re.escape(_PREFIX)
    + rf"tipo=({'|'.join(KINDS)}) hito=(0|[1-9][0-9]*) tarea=({_TASK}) "
    rf"papel=({'|'.join(ROLES)}) intento=([1-9][0-9]*) ejecucion=([1-9][0-9]*) "
    r"huella=([0-9a-f]{16}) -->"
)
_DIGEST_LENGTH = 16


@dataclass(frozen=True)
class Mark:
    """What a structured comment of the App is: its kind and the run it comes from."""

    kind: str
    milestone: int
    task: str
    role: str
    attempt: int
    run: int
    digest: str

    @property
    def text(self) -> str:
        """The line of the mark."""
        return (
            f"{_PREFIX}tipo={self.kind} hito={self.milestone} tarea={self.task} "
            f"papel={self.role} intento={self.attempt} ejecucion={self.run} "
            f"huella={self.digest} -->"
        )


def output_digest(data: bytes) -> str:
    """The ``huella`` of a ``salida.json``: 16 hex digits of its SHA-256."""
    return hashlib.sha256(data).hexdigest()[:_DIGEST_LENGTH]


def read_mark(body: str | None) -> Mark | None:
    """The mark of a comment: its first line, whole, or ``None``."""
    if not body:
        return None
    first = body.split("\n", 1)[0].removesuffix("\r")
    found = _MARK.fullmatch(first)
    if found is None:
        return None
    kind, milestone, task, role, attempt, run, digest = found.groups()
    return Mark(kind, int(milestone), task, role, int(attempt), int(run), digest)


# ── Texts in code blocks ────────────────────────────────────────────────────

_TICKS = re.compile(r"`+")
_BREAK = re.compile(r"(\r\n|\r|\n)")


def wrap(text: str, width: int = LINE_WIDTH) -> str:
    """``text`` with its lines cut at ``width`` columns; its own breaks stay.

    A line is cut after its last space within the first ``width`` characters,
    or at ``width`` if there is none; nothing is removed.
    """
    parts = _BREAK.split(text)
    out: list[str] = []
    for index, part in enumerate(parts):
        if index % 2:  # a line break of the text
            out.append(part)
            continue
        pieces: list[str] = []
        line = part
        while len(line) > width:
            cut = line.rfind(" ", 1, width) + 1 or width
            pieces.append(line[:cut])
            line = line[cut:]
        pieces.append(line)
        out.append("\n".join(pieces))
    return "".join(out)


def fence_for(text: str) -> str:
    """A run of backticks longer than any in ``text`` (at least three)."""
    longest = max((len(run) for run in _TICKS.findall(text)), default=0)
    return "`" * max(3, longest + 1)


def block(text: str, width: int = LINE_WIDTH) -> list[str]:
    """``text``, cut at ``width`` columns, in a code block that it cannot close."""
    cut = wrap(text, width)
    fence = fence_for(cut)
    return [f"{fence}text", cut, fence]


@dataclass(frozen=True)
class Section:
    """A text of the model under its heading, in a comment."""

    heading: str
    key: str
    text: str


def render(
    head: Sequence[str], sections: Sequence[Section], width: int = LINE_WIDTH
) -> str:
    """A comment: ``head`` (its mark first), then each text under its heading,
    cut at ``width`` columns.

    Over :data:`COMMENT_MAX` bytes, the longest text left is replaced by
    :data:`NOTICE`, until it fits.
    """
    texts = [section.text for section in sections]
    while True:
        lines = list(head)
        for section, text in zip(sections, texts, strict=True):
            lines += ["", section.heading, "", *block(text, width)]
        body = "\n".join(lines) + "\n"
        if _size(body) <= COMMENT_MAX:
            return body
        candidates = [i for i, text in enumerate(texts) if text != NOTICE]
        if not candidates:
            return body  # only headings: they always fit (a test checks it)
        longest = max(candidates, key=lambda i: _size(wrap(texts[i], width)))
        texts[longest] = NOTICE


def texts(body: str) -> dict[str, str]:
    """The texts of a comment written by :func:`render`, by heading, as cut.

    A heading is a whole line written by this module; its text is the code
    block right after it, which no line of the text can close.
    """
    found: dict[str, str] = {}
    lines = body.split("\n")
    index = 0
    while index < len(lines):
        key = _HEADINGS.get(lines[index])
        if key is None or index + 2 >= len(lines):
            index += 1
            continue
        opening = lines[index + 2]
        fence = opening.removesuffix("text")
        if not opening.endswith("text") or len(fence) < 3 or set(fence) != {"`"}:
            index += 1
            continue
        try:
            end = lines.index(fence, index + 3)
        except ValueError:
            break  # not written by render: nothing more can be read
        found[key] = "\n".join(lines[index + 3 : end])
        index = end + 1
    return found


def _size(text: str) -> int:
    return len(text.encode("utf-8"))


# ── The comments ────────────────────────────────────────────────────────────

_REASON = "#### Motivo"
_REPORT = "#### Informe"
_PLAN = "#### Plan"
_CONTEXT = "#### Contexto"
_QUESTION = "#### Pregunta"
_RECOMMENDATION = "#### Recomendación"
LETTERS = "ABCDEF"


def _review_heading(round_: int) -> str:
    return f"#### Revisión del plan (ronda {round_})"


def _option_heading(letter: str) -> str:
    return f"#### Opción {letter}"


def _consequence_heading(letter: str) -> str:
    return f"#### Consecuencia de {letter}"


_HEADINGS: dict[str, str] = {
    _REASON: "motivo",
    _REPORT: "informe",
    _PLAN: "plan",
    _review_heading(1): "revision_plan",
    _review_heading(2): "revision_plan",
    _CONTEXT: "contexto",
    _QUESTION: "pregunta",
    _RECOMMENDATION: "recomendacion",
    **{_option_heading(letter): f"opcion_{letter.lower()}" for letter in LETTERS},
    **{
        _consequence_heading(letter): f"consecuencia_{letter.lower()}"
        for letter in LETTERS
    },
}


def session_comment(mark: Mark, output: Mapping[str, Any]) -> str | None:
    """The result of the session, with its reason, plan and plan review.

    ``None`` if the session left none of them (a review that passed).
    """
    sections: list[Section] = []
    if "motivo" in output:
        sections.append(Section(_REASON, "motivo", output["motivo"]))
    if "plan" in output:
        sections.append(Section(_PLAN, "plan", output["plan"]))
    review = output.get("revision_plan")
    if review is not None:
        heading = _review_heading(review["ronda"])
        sections.append(Section(heading, "revision_plan", review["informe"]))
    if not sections:
        return None
    head = [
        mark.text,
        f"### Sesión `{mark.role}` · intento {mark.attempt} · resultado "
        f"`{output['resultado']}`",
    ]
    return render(head, sections)


ANSWER_HOW = (
    "Responde **en este issue** con un comentario (la letra de la opción o un "
    "matiz) y **después** quita `necesita-pedro`. Vale tu último comentario antes "
    "de quitarla; si lo editas después, o la quitas sin responder, vuelvo a "
    "preguntar."
)
"""How Pedro answers an escalation (R-12, T-14): fixed text, ours."""


def escalation_comment(
    mark: Mark, escalation: Mapping[str, Any], branch: str | None = None
) -> str:
    """The question for Pedro (point 15), to read on the phone (T-14).

    The short parts first: the question, each option with its consequence and
    the recommendation; the context last. The texts of the model stay in code
    blocks (no mention, reference, link or HTML is alive there, and a text
    cannot close its fence), cut at :data:`ESCALATION_WIDTH` columns.

    ``branch``: the publisher's line of what happened to the session's branch
    (:func:`saved_line`, :data:`NOTHING_SAVED` or :func:`unsaved_line`, #212),
    in the head, before any text of the model. The repaso's and the merge job's
    escalations have none.
    """
    sections = [Section(_QUESTION, "pregunta", escalation["pregunta"])]
    for letter, option in zip(LETTERS, escalation["opciones"], strict=False):
        sections.append(
            Section(
                _option_heading(letter), f"opcion_{letter.lower()}", option["texto"]
            )
        )
        sections.append(
            Section(
                _consequence_heading(letter),
                f"consecuencia_{letter.lower()}",
                option["consecuencia"],
            )
        )
    sections.append(
        Section(_RECOMMENDATION, "recomendacion", escalation["recomendacion"])
    )
    sections.append(Section(_CONTEXT, "contexto", escalation["contexto"]))
    blocked = ", ".join(f"`{task}`" for task in escalation["bloquea"]) or "ninguna"
    head = [
        mark.text,
        f"### Escalado · `{mark.role}` · intento {mark.attempt}",
        "",
        ANSWER_HOW,
        "",
        f"Tareas que bloquea: {blocked}.",
        *(["", branch] if branch is not None else []),
    ]
    return render(head, sections, ESCALATION_WIDTH)


# ── The branch of an escalation (#212) ──────────────────────────────────────

NOTHING_SAVED = "No había commits que guardar."
"""The line of an escalation whose session left no commits of its own: the
usual case when it escalates while planning."""
_SAVED = re.compile(r"Rama guardada: `([a-z]+/[A-Za-z0-9._/-]+)` en `([0-9a-f]{40})`\.")


@dataclass(frozen=True)
class Saved:
    """The branch an escalation of ``implementar`` left on GitHub, and its tip."""

    branch: str
    sha: str


def saved_line(branch: str, sha: str) -> str:
    """The line of an escalation whose branch went up at ``sha``."""
    line = f"Rama guardada: `{branch}` en `{sha}`."
    if _SAVED.fullmatch(line) is None:
        raise ValueError(
            f"«{branch}» en «{sha}» no se puede escribir como rama guardada"
        )
    return line


def unsaved_line(reason: str) -> str:
    """The line of an escalation whose session had commits that did not go up:
    a code of :data:`REASONS`, with its fixed text."""
    return f"Rama sin guardar: {REASONS[reason]} (`{reason}`)."


def read_saved(body: str | None) -> Saved | None:
    """The saved branch of an escalation comment, or ``None``.

    Only the head counts: the lines after the mark and before the first
    ``#### Pregunta``, which the App writes. The texts of the model come after
    it, so a line of theirs that looks the same is never read. A comment with no
    such heading has no head that can be told apart: ``None``.
    """
    lines = (body or "").replace("\r\n", "\n").split("\n")
    if _QUESTION not in lines:
        return None
    for line in lines[1 : lines.index(_QUESTION)]:
        found = _SAVED.fullmatch(line)
        if found is not None:
            return Saved(found[1], found[2])
    return None


DECISIONS = "Decisiones marcadas:"
"""The line of the decisions the reviewer marked (for ``menairos informe``)."""
CLOSING_REVIEW = (
    "En el PR de cierre la revisión informa y no bloquea: el check `revision` va "
    "como `neutral`. Decide Pedro, con un *Request changes* o con `aprobado-pedro`."
)
"""The fixed line of a review that asks for changes in the closing pull request."""


_DECISIONS_LINE = re.compile(rf"{re.escape(DECISIONS)} (.+)\.")
_DECISION_ID = re.compile(r"`(T-(?:[0-9]{2}|[1-9][0-9]{2})-D[1-9][0-9]*)`")


def review_decisions(body: str) -> tuple[str, ...] | None:
    """The decisions a review comment marks, from its «Decisiones marcadas:» line.

    The first such line outside code, as :func:`review_comment` writes it; the
    report goes in a code block, so the model's text cannot add one. ``None``
    if there is none, or it does not have that exact shape.
    """
    for line in markdown.parse(body).lines:
        if line.in_code:
            continue
        found = _DECISIONS_LINE.fullmatch(line.text.rstrip())
        if found is None:
            continue
        if found[1] == "ninguna":
            return ()
        parts = found[1].split(", ")
        ids = [_DECISION_ID.fullmatch(part) for part in parts]
        if not all(ids):
            return None
        return tuple(match[1] for match in ids if match)
    return None


def review_comment(mark: Mark, review: Mapping[str, Any], closing: bool) -> str:
    """The review of a pull request, in the pull request (T-05-D6).

    The verdict is an enum, ``sha`` and the decisions match the schema's
    patterns, so they go as they are; the report, in a code block.
    """
    verdict: str = review["veredicto"]
    marked = ", ".join(f"`{decision}`" for decision in review["decisiones"])
    head = [
        mark.text,
        f"### Revisión · intento {mark.attempt} · veredicto `{verdict}`",
        "",
        f"Cabeza revisada: `{review['sha']}`.",
    ]
    if closing and verdict == "cambios":
        head += ["", CLOSING_REVIEW]
    head += ["", f"{DECISIONS} {marked or 'ninguna'}."]
    return render(head, [Section(_REPORT, "informe", review["informe"])])


@dataclass(frozen=True)
class Trip:
    """A soft guardrail reached (:mod:`menairos.guardrails`): ``value`` of ``limit``."""

    code: str
    value: int
    limit: int


@dataclass(frozen=True)
class Observed:
    """What the metrics comment records besides the figures (T-15).

    ``trips`` ``None``: they could not be evaluated. ``denials`` ``None``: no
    data (a session the workflow left no ``metricas.json`` of). ``warnings`` are
    codes of :data:`WARNINGS`; ``None``, not looked at (milestone 2, T-01).
    ``programs`` counts the denied orders of ``Bash`` by their first word, and
    nothing else of them: the comment is permanent and anyone can read it
    (:func:`menairos.redaction.program`). ``None``: no data.
    """

    trips: tuple[Trip, ...] | None
    denials: Mapping[str, int] | None
    warnings: tuple[str, ...] | None = None
    programs: Mapping[str, int] | None = None
    failed: bool = False
    """The attempt failed: the session's ``fallo`` or a failure of the
    publisher. Then the denials of :data:`WRITE_TOOLS` get a line of their own
    (#209)."""


WRITE_TOOLS = ("Edit", "Write")
"""The tools whose denials say the session could not write (#209)."""


def denied_writes(denials: Mapping[str, int] | None) -> int:
    """How many calls of :data:`WRITE_TOOLS` were denied (0 with no data)."""
    if not denials:
        return 0
    return sum(denials.get(tool, 0) for tool in WRITE_TOOLS)


CAP_WARNING, FAILURE_WARNING = "tope-con-entrega", "fallo-con-entrega"
PLAN_WARNING, N3_WARNING = "plan-sin-dato", "n3-sin-dato"
WARNINGS: Mapping[str, str] = {
    CAP_WARNING: "la tarea está entregada, pero la sesión llegó al tope de turnos",
    FAILURE_WARNING: (
        "la tarea está entregada, pero la sesión no acabó bien: el tope de tiempo u "
        "otro fallo"
    ),
    PLAN_WARNING: (
        "el PR no tiene una hora de «Plan aprobado» válida: queda como «sin dato»"
    ),
    N3_WARNING: "el PR no tiene una duración de la N3 válida: queda como «sin dato»",
}
"""What a green run with the task delivered warns of: a closed list of fixed
texts. The milestone report counts them."""


_GUARDRAILS = "#### Guardarraíles (observación)"
_TRIPS_NONE = "- Disparos: ninguno"
_TRIPS_UNKNOWN = "- Disparos: sin evaluar (no se pudo leer `menairos.toml`)"
_DENIALS = "- Denegaciones:"
_PROGRAMS = "- Denegaciones por programa:"
_WARNINGS = "- Avisos:"
_WRITES = "- Escrituras denegadas:"


def metrics_comment(
    mark: Mark,
    metrics: Mapping[str, Any] | None,
    observed: Observed | None = None,
) -> str:
    """«Métricas de la sesión»: what the workflow took from ``result`` (§4.2)."""
    lines = [
        mark.text,
        f"### Métricas de la sesión · `{mark.role}` · intento {mark.attempt}",
        "",
    ]
    if metrics is None:
        lines.append("Sin dato: la sesión no dejó un `result` con sus métricas.")
    else:
        lines += [
            f"- Duración: {metrics['duracion_ms']} ms",
            f"- Turnos: {metrics['turnos']}",
        ]
        if metrics["modelos"]:
            lines += [
                "",
                "| Modelo | Entrada | Salida | Caché (lectura) | Caché (creación) |",
                "| --- | ---: | ---: | ---: | ---: |",
            ]
            for model in metrics["modelos"]:
                lines.append(
                    f"| {_cell(model['modelo'])} | {model['tokens_entrada']} | "
                    f"{model['tokens_salida']} | {model['tokens_cache_lectura']} | "
                    f"{model['tokens_cache_creacion']} |"
                )
    if observed is not None:
        lines += ["", _GUARDRAILS, "", *_observed_lines(observed)]
    return "\n".join(lines) + "\n"


def _observed_lines(observed: Observed) -> list[str]:
    if observed.trips is None:
        lines = [_TRIPS_UNKNOWN]
    elif not observed.trips:
        lines = [_TRIPS_NONE]
    else:
        lines = [
            f"- Disparo: `{trip.code}` · {trip.value} de {trip.limit}"
            for trip in observed.trips
        ]
    if observed.denials is None:
        lines.append(f"{_DENIALS} sin dato")
    elif not observed.denials:
        lines.append(f"{_DENIALS} ninguna")
    else:
        listed = ", ".join(
            f"`{tool}` {times}" for tool, times in sorted(observed.denials.items())
        )
        lines.append(f"{_DENIALS} {listed}")
    writes = denied_writes(observed.denials)
    if observed.failed and writes:
        lines.append(
            f"{_WRITES} {writes} (`Edit` y `Write`): la sesión no pudo escribir, "
            "que puede ser la causa del fallo."
        )
    if observed.programs is None:
        lines.append(f"{_PROGRAMS} {NO_DATA}")
    else:
        lines.append(f"{_PROGRAMS} {programs_text(observed.programs) or 'ninguna'}")
    if observed.warnings is not None:
        listed = ", ".join(f"`{code}`" for code in observed.warnings)
        lines.append(f"{_WARNINGS} {listed or 'ninguno'}")
    return lines


def programs_text(programs: Mapping[str, int]) -> str:
    """``npm (3) · curl (2)``, the most denied first, with each name in code."""
    ordered = sorted(programs.items(), key=lambda item: (-item[1], item[0]))
    return " · ".join(f"`{name}` ({times})" for name, times in ordered)


@dataclass(frozen=True)
class SessionMetrics:
    """A metrics comment read back, for the milestone report (T-18).

    ``None`` where the comment has no data; ``models`` are
    ``(name, entrada, salida, cache_lectura, cache_creacion)``.
    """

    duration_ms: int | None
    turns: int | None
    models: tuple[tuple[str, int, int, int, int], ...]
    trips: tuple[Trip, ...] | None
    denials: Mapping[str, int] | None
    warnings: tuple[str, ...] | None = None
    programs: Mapping[str, int] | None = None


_TURNS = re.compile(r"- Turnos: ([0-9]+)")
_MODEL_ROW = re.compile(
    r"\| (`+) (.*?) \1 \| ([0-9]+) \| ([0-9]+) \| ([0-9]+) \| ([0-9]+) \|"
)
_TRIP = re.compile(r"- Disparo: `([a-z-]+)` · ([0-9]+) de ([0-9]+)")
_DENIAL = re.compile(r"`([A-Za-z0-9_.:-]+)` ([0-9]+)")
_PROGRAM = re.compile(r"`([^`]+)` \(([0-9]+)\)")
_WARNING = re.compile(r"`([a-z0-9-]+)`")


def read_metrics(body: str) -> SessionMetrics:
    """The data of a :func:`metrics_comment`; lines in code do not count."""
    lines = [
        line.text.rstrip() for line in markdown.parse(body).lines if not line.in_code
    ]
    models = tuple(
        (
            found[2].replace("\\|", "|"),
            int(found[3]),
            int(found[4]),
            int(found[5]),
            int(found[6]),
        )
        for found in map(_MODEL_ROW.fullmatch, lines)
        if found
    )
    trips: tuple[Trip, ...] | None = None
    denials: dict[str, int] | None = None
    warnings: tuple[str, ...] | None = None
    programs: dict[str, int] | None = None
    if _GUARDRAILS in lines:
        if _TRIPS_UNKNOWN not in lines:
            trips = tuple(
                Trip(found[1], int(found[2]), int(found[3]))
                for found in map(_TRIP.fullmatch, lines)
                if found
            )
        for line in lines:
            if line.startswith(_DENIALS) and not line.endswith("sin dato"):
                denials = {m[1]: int(m[2]) for m in _DENIAL.finditer(line)}
            if line.startswith(_PROGRAMS) and not line.endswith(NO_DATA):
                programs = {
                    m[1]: int(m[2])
                    for m in _PROGRAM.finditer(line)
                    if redaction.is_program(m[1])
                }
            if line.startswith(_WARNINGS):
                codes = _WARNING.findall(line)
                warnings = tuple(code for code in codes if code in WARNINGS)
    return SessionMetrics(
        metrics_duration(body),
        _first(body, _TURNS, int),
        models,
        trips,
        denials,
        warnings,
        programs,
    )


_DURATION = re.compile(r"- Duración: ([0-9]+) ms")
_RESULT = re.compile(r"### Sesión `[a-z]+` · intento [0-9]+ · resultado `([a-z-]+)`")


def metrics_duration(body: str) -> int | None:
    """The milliseconds of a :func:`metrics_comment`, or ``None`` with no data."""
    return _first(body, _DURATION, int)


def session_result(body: str) -> str | None:
    """The ``resultado`` in the heading of a :func:`session_comment`."""
    return _first(body, _RESULT, str)


_FAILURE_REASON = re.compile(r"- Motivo: `([a-z-]+)`.*")


def failure_reason(body: str) -> str | None:
    """The reason code of a :func:`failure_comment`, or ``None``."""
    return _first(body, _FAILURE_REASON, str)


def _first[T](
    body: str, pattern: re.Pattern[str], read: Callable[[str], T]
) -> T | None:
    """The group of the first line outside code that matches ``pattern``.

    The model's texts go in code blocks, so they cannot add such a line.
    """
    for line in markdown.parse(body).lines:
        found = None if line.in_code else pattern.fullmatch(line.text.rstrip())
        if found:
            return read(found[1])
    return None


def _cell(text: str) -> str:
    """A name in inline code inside a table cell: nothing in it is Markdown."""
    text = " ".join(text.split())
    ticks = "`" * (max((len(r) for r in _TICKS.findall(text)), default=0) + 1)
    return f"{ticks} {text.replace('|', '\\|')} {ticks}"


REASONS: Mapping[str, str] = {
    "sin-salida": "no hay `salida.json`",
    "salida-ilegible": "`salida.json` no se puede leer",
    "salida-invalida": "`salida.json` no cumple su esquema",
    "otra-ejecucion": (
        "`salida.json` es de otra ejecución (issue, tarea, papel o intento)"
    ),
    "otra-cabeza": "`salida.json` revisó otra cabeza que la que sacó el workflow",
    "sin-bundle": "falta el bundle de la rama",
    "bundle-invalido": "el bundle no se puede leer o no trae una sola rama",
    "rama-ajena": "la rama del bundle no es la de la tarea ni la de cierre",
    "base-ajena": "la rama no parte del `main` esperado",
    "sin-commits": "la rama no tiene commits propios",
    "rama-existente": "la rama ya existe en GitHub con otro contenido",
    "sin-pr": "no hay un PR abierto de la rama que corregir",
    "pr-ajeno": "la rama tiene un PR abierto de otro autor",
    "no-avance-rapido": "la corrección no es un avance rápido sobre la cabeza del PR",
    "push-rechazado": "GitHub rechazó el push",
    "git-fallido": "git falló al leer o subir la rama",
    "github-fallido": "GitHub no respondió al comprobar la rama",
    "tarea-sin-rama": "la tarea no tiene una rama válida en el `main` esperado",
    "bundle-rechazado": (
        "`menairos sesion bundle` rechazó la rama: no parte de su base o trae "
        "ficheros del *sandbox*"
    ),
    "ruta-no-permitida": (
        "la rama de cierre toca algo que no es el informe, las tareas de la "
        "corrección o (al corregir) `menairos.toml`: las capturas solo las sube el "
        "publicador"
    ),
    "bundle-en-revision": "una revisión no sube código, y el artefacto trae una rama",
    "decision-sin-respuesta": (
        "una decisión con `decidido_por: pedro` no cita una respuesta de Pedro a "
        "un escalado de este issue"
    ),
    "decisiones-ilegibles": (
        "un fichero de decisiones de la rama, o las respuestas de Pedro, no se "
        "pueden leer"
    ),
    "sin-arrancar": (
        "la sesión murió al arrancar sin coste: lo más probable es que "
        "`CLAUDE_CODE_OAUTH_TOKEN` haya caducado"
    ),
    "cuota-agotada": (
        "la cuota de Max se agotó durante la sesión: es un fallo de infraestructura "
        "y no gasta intento"
    ),
}
"""Why an attempt failed: a closed list of fixed texts (nothing of the file)."""
QUOTA_REASON = "cuota-agotada"
"""The reason of an attempt cut by the plan's quota (T-16, :mod:`menairos.quota`)."""
NEVER_STARTED_REASON = "sin-arrancar"
"""The reason of a session that died on arrival (:mod:`menairos.session_facts`)."""


def closing_failure_notice(
    mark: Mark, issue: int, run_url: str, reason: str | None
) -> str:
    """The fixed notice of a failed correction, in the closing pull request (§5.1).

    ``reason`` is the publisher's, from :data:`REASONS`, or ``None`` if the
    session itself ended in ``fallo``.
    """
    cause = (
        "la sesión acabó en `fallo`"
        if reason is None
        else f"`{reason}` ({REASONS[reason]})"
    )
    lines = [
        mark.text,
        f"### Corrección sin publicar · `{mark.role}` · intento {mark.attempt}",
        "",
        "Esta corrección del PR de cierre no ha subido cambios. Nadie la relanza: "
        "para pedir otra, deja un *Request changes* en este PR.",
        "",
        f"- Motivo: {cause}",
        f"- Ejecución: [{mark.run}]({run_url})",
        f"- El detalle y las métricas están en #{issue}.",
    ]
    return "\n".join(lines) + "\n"


def failure_comment(
    mark: Mark, issue: int, run_url: str, reason: str, *, pushed: bool = False
) -> str:
    """The fixed comment of a failed attempt, with the data of the run.

    ``pushed``: the branch went up before the failure (the pull request could
    not be opened), so the comment says so.
    """
    what = (
        "El publicador subió la rama de la sesión, pero no ha abierto ni "
        "actualizado el PR ni ha usado nada más de lo que dejó la sesión de esta "
        "ejecución."
        if pushed
        else "El publicador no ha subido código ni ha usado nada de lo que dejó la "
        "sesión de esta ejecución."
    )
    lines = [
        mark.text,
        f"### Intento fallido · `{mark.role}` · intento {mark.attempt}",
        "",
        what,
        "",
        f"- Issue: #{issue}",
        f"- Ejecución: [{mark.run}]({run_url})",
        f"- Motivo: `{reason}` ({REASONS[reason]})",
    ]
    return "\n".join(lines) + "\n"


# ── The pull request body ───────────────────────────────────────────────────

_KEYWORD = r"(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)"
_REF = (
    r"(?:#[0-9]+|GH-[0-9]+|[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[0-9]+"
    r"|https?://(?:www\.)?github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/issues/[0-9]+)"
)
_CLOSING = re.compile(
    rf"{_KEYWORD}(?:\s*:\s*|\s+){_REF}(?:\s*,\s*(?:and\s+)?{_REF})*",
    re.IGNORECASE,
)
_CLOSES_HEADING = re.compile(r" {0,3}#{1,6}[ \t]+closes\b.*", re.IGNORECASE)
METRICS_SECTION = "Métricas"
APPROVED, N3, OPENED = "- Plan aprobado:", "- N3:", "- PR abierto:"
"""The lines of ``## Métricas`` of a pull request."""
NO_DATA = "sin dato"
_OPENED = re.compile(r"- PR abierto:.*")
_UTC_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")


def has_closing_keyword(text: str) -> bool:
    """Whether ``text`` has a closing keyword followed by an issue reference."""
    return _CLOSING.search(text) is not None


def neutralize(text: str) -> str:
    """``text`` with no hidden HTML comment and no live closing keyword.

    ``<!--`` becomes ``&lt;!--``. A closing keyword and its references go in
    ``<code>…</code>``, which is code in a Markdown paragraph and in an HTML
    block alike, where backticks are not; its spaces become one.
    """
    text = text.replace("<!--", "&lt;!--")
    return _CLOSING.sub(
        lambda found: f"<code>{' '.join(found[0].split())}</code>", text
    )


@dataclass(frozen=True)
class Figures:
    """What only the session knows of its task, for ``## Métricas``: when the
    plan was approved and how long the N3 took. ``None`` is no data."""

    plan_approved: str | None = None
    n3: str | None = None


def pull_body(
    body: str, issue: int, opened: str, figures: Figures | None = None
) -> str:
    """The body the publisher writes: the model's, made safe, with its lines.

    The template's ``## Closes …`` line becomes ``## Closes #issue`` (or the
    heading goes first if there is none), and ``- PR abierto: opened`` goes in
    ``## Métricas``, which is added if missing. With ``figures`` (a task, not the
    closing of a milestone) the lines ``- Plan aprobado:`` and ``- N3:`` are
    written too, with :data:`NO_DATA` if there is none (milestone 2, T-01). Over
    :data:`COMMENT_MAX` bytes, the model's text gives way to :data:`BODY_NOTICE`
    and the lines stay.
    """
    values = {OPENED: opened}
    if figures is not None:
        values = {
            APPROVED: figures.plan_approved or NO_DATA,
            N3: figures.n3 or NO_DATA,
            OPENED: opened,
        }
    text = body.replace("\r\n", "\n").replace("\r", "\n")
    closes = f"## Closes #{issue}"
    lines = text.split("\n")
    document = markdown.parse(text)
    heading = next(
        (
            line.number - 1
            for line in document.lines
            if not line.in_code and _CLOSES_HEADING.fullmatch(line.text)
        ),
        None,
    )
    if heading is None:
        result = f"{closes}\n\n{neutralize(text)}"
    else:
        before = neutralize("\n".join(lines[:heading]))
        after = neutralize("\n".join(lines[heading + 1 :]))
        result = "\n".join([before, closes, after])
    result = _with_lines(_closed(result), values)
    if _size(result) > COMMENT_MAX:
        result = _with_lines(f"{closes}\n\n{BODY_NOTICE}\n", values)
    return result


_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")
_CLOSING_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})[ \t]*")


def _closed(text: str) -> str:
    """``text`` with the code block it ends in, if one is left open, closed."""
    lines = markdown.parse(text).lines
    start = len(lines)
    while start and lines[start - 1].in_code:
        start -= 1
    fence: str | None = None
    for line in lines[start:]:
        if fence is None:
            opening = _FENCE.match(line.text)
            fence = opening[1] if opening else None
            continue
        closing = _CLOSING_FENCE.fullmatch(line.text)
        if closing and closing[1][0] == fence[0] and len(closing[1]) >= len(fence):
            fence = None
    return text if fence is None else text.rstrip("\n") + f"\n{fence}\n"


def opened_value(body: str | None) -> str | None:
    """The time on the ``- PR abierto:`` line of ``## Métricas``, if valid."""
    document = markdown.parse((body or "").replace("\r\n", "\n"))
    for heading in document.headings:
        if heading.level != 2 or heading.text != METRICS_SECTION:
            continue
        for line in document.section(heading):
            if not line.in_code and _OPENED.fullmatch(line.text.rstrip()):
                value = line.text.removeprefix(OPENED).strip()
                return value if _UTC_TIME.fullmatch(value) else None
    return None


def _with_lines(text: str, values: Mapping[str, str]) -> str:
    """``text`` with the lines ``label value`` of ``values``, together, in its
    ``## Métricas``: where the first of them was, or at the end. The section
    keeps no other line with those labels, so a reader finds only these."""
    new = [f"{label} {value}" for label, value in values.items()]
    lines = text.split("\n")
    document = markdown.parse(text)
    section = next(
        (h for h in document.headings if h.level == 2 and h.text == METRICS_SECTION),
        None,
    )
    if section is None:
        listed = "\n".join(new)
        return text.rstrip("\n") + f"\n\n## {METRICS_SECTION}\n\n{listed}\n"
    own = document.section(section)
    old = [
        found.number - 1
        for found in own
        if not found.in_code and found.text.startswith(tuple(values))
    ]
    if old:
        at = old[0]
    else:
        filled = [found.number for found in own if found.text.strip()]
        at = filled[-1] if filled else section.line
    for index in reversed(old):
        del lines[index]
    lines[at:at] = new
    return "\n".join(lines)
