"""The files ``menairos cierre --aprobar`` changes: verdicts and ADRs (6.3).

Nothing here writes: each function reads a project folder and returns the new
content of the files, by path from its root. The caller compares and writes
them. For the same folder and day the result is always the same, so a closing
that was cut short can be recognised and completed.

* :func:`verdict_changes` puts ``revision`` in the decision files. It edits
  their text, so comments, line endings and the BOM stay, and checks that the
  data only changes in ``revision``.
* :func:`adr_changes` writes an ADR for each ``elevar-a-adr`` decision and its
  row in the index. An ADR is recognised by the ``Origen`` line of its header.

The text of a decision goes in a code fence (:func:`fenced`): inside it, an
HTML comment does not hide anything and a ``- **Tipo:** stack`` is not read as
the type of the ADR (E12).
"""

import copy
import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from menairos import markdown
from menairos.milestone_report import MarkedDecision
from menairos.schemas import load_text
from menairos.spec_validation import SPECS_DIR

ADR_DIR = "docs/decisiones"
ADR_INDEX = f"{ADR_DIR}/README.md"
ADR_TYPE = "arquitectura"
"""Decision files have no type (P8 of T-25). Never ``stack``: it would meet E12."""
INDEX_HEADER = "| ADR | Decisión | Origen | Tipo | Reversibilidad |"
TITLE_LENGTH = 80
SLUG_LENGTH = 60

type Changes = dict[str, bytes]

_BOM = b"\xef\xbb\xbf"
_ADR_NAME = re.compile(r"([0-9]{4})-.*\.md")
_SENTENCE = re.compile(
    # «art. 5» or «p. ej. TOML» do not end a sentence. It is only a guess: another
    # abbreviation («vs. Otro») still cuts the title, and a lowercase start joins two.
    r"(.+?)(?<!\bej)(?<!\betc)(?<!\bSr)(?<!\bSra)(?<!\bDr)(?<!\bDra)[.!?]"
    r"(?:\s+(?![a-záéíóúüñ0-9])|$)"
)
_SPECIAL = re.compile(r"([\\`*_\[\]<>|#&~])")
_TICKS = re.compile(r"`+")
_PIECE = re.compile(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+")
_REVERSIBILITY = {"reversible": "reversible", "dificil": "difícil de revertir"}
_DECIDED_BY = {"pedro": "Pedro", "agente": "agente, validado por Pedro"}


class FilesError(Exception):
    """A file cannot be read or changed safely; the message says which one."""


@dataclass(frozen=True)
class Adr:
    """The ADR of a decision; ``new`` if this closing has to write it."""

    decision: str
    file: str
    new: bool


def fenced(text: str) -> list[str]:
    """``text`` in a code fence longer than any run of backticks in it."""
    longest = max((len(run) for run in _TICKS.findall(text)), default=0)
    fence = "`" * max(3, longest + 1)
    return [
        f"{fence}text",
        *(line.rstrip() for line in text.strip().splitlines()),
        fence,
    ]


def summary(text: str) -> str:
    """The first sentence of ``text``, in one line and cut at a word."""
    line = " ".join(text.split())
    sentence = _SENTENCE.match(line)
    line = (sentence[1] if sentence else line).rstrip(".")
    if len(line) <= TITLE_LENGTH:
        return line
    cut = line[: TITLE_LENGTH - 1]
    if not line[TITLE_LENGTH - 1].isspace() and " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return f"{cut.rstrip(' .,;:')}…"


# ── Verdicts ────────────────────────────────────────────────────────────────


def verdict_changes(
    root: Path, milestone: int, verdicts: Mapping[str, str]
) -> tuple[Changes, dict[str, int]]:
    """The decision files that change, and how many verdicts each one gets.

    Every file is worked out and checked before any is returned.
    """
    by_task: dict[str, dict[str, str]] = {}
    for decision, verdict in verdicts.items():
        by_task.setdefault(decision.rsplit("-", 1)[0], {})[decision] = verdict
    changes: Changes = {}
    counts: dict[str, int] = {}
    for task in sorted(by_task):
        file = f"{SPECS_DIR}/hito-{milestone}/decisiones/{task}.yaml"
        raw = _read(root, file)
        bom = _BOM if raw.startswith(_BOM) else b""
        text = _decode(raw.removeprefix(_BOM), file)
        new, count = _with_verdicts(text, by_task[task], file)
        if count:
            changes[file] = bom + new.encode("utf-8")
            counts[file] = count
    return changes, counts


def _with_verdicts(
    text: str, verdicts: Mapping[str, str], file: str
) -> tuple[str, int]:
    try:
        before = load_text(text, ".yaml")
        wanted = copy.deepcopy(before)
        count = 0
        for item in wanted["decisiones"]:
            verdict = verdicts.get(item["id"])
            if verdict is not None and item.get("revision") != verdict:
                item["revision"] = verdict
                count += 1
        if not count:
            return text, 0
        new = _insert(text, verdicts)
        same = load_text(new, ".yaml") == wanted
    except (yaml.YAMLError, KeyError, TypeError, StopIteration) as error:
        raise FilesError(_by_hand(file)) from error
    if not same:
        raise FilesError(_by_hand(file))
    return new, count


def _by_hand(file: str) -> str:
    return (
        f"no se puede poner el veredicto en «{file}» sin cambiar nada más: usa el "
        "estilo de siempre (una clave por línea) en sus decisiones"
    )


def _insert(text: str, verdicts: Mapping[str, str]) -> str:
    """Replace each ``revision``, or add it under ``decidido_por`` (one line always)."""
    document: Any = yaml.compose(text, Loader=yaml.SafeLoader)
    decisions = next(v for k, v in document.value if k.value == "decisiones")
    edits: list[tuple[int, int, str]] = []
    for item in decisions.value:
        keys = {key.value: (key, value) for key, value in item.value}
        verdict = verdicts.get(keys["id"][1].value)
        if verdict is None:
            continue
        if "revision" in keys:
            value = keys["revision"][1]
            edits.append((value.start_mark.index, value.end_mark.index, verdict))
            continue
        key, value = keys["decidido_por"]
        end = text.find("\n", value.end_mark.index)
        end = len(text) if end < 0 else end
        line_break = "\n"
        if text[end - 1 : end] == "\r":
            end -= 1
            line_break = "\r\n"
        indent = " " * key.start_mark.column
        edits.append((end, end, f"{line_break}{indent}revision: {verdict}"))
    for start, end, new in sorted(edits, reverse=True):
        text = text[:start] + new + text[end:]
    return text


# ── ADRs ────────────────────────────────────────────────────────────────────


def adr_changes(
    root: Path, milestone: int, decisions: Sequence[MarkedDecision], day: str
) -> tuple[Changes, tuple[Adr, ...]]:
    """The ADRs of ``decisions``, in order, and the index if it has its table.

    ``day`` (``AAAA-MM-DD``) is the date of the new ones.
    """
    if not decisions:
        return {}, ()
    existing, number = _existing_adrs(root)
    changes: Changes = {}
    adrs: list[Adr] = []
    rows: list[str] = []
    for decision in decisions:
        origin = _origin(decision.id, milestone)
        found = existing.get(_origin_line(origin))
        if found is not None:
            adrs.append(Adr(decision.id, found, False))
            continue
        number += 1
        title = summary(decision.decision)
        name = f"{number:04d}-{_slug(title) or decision.id.lower()}.md"
        file = f"{ADR_DIR}/{name}"
        changes[file] = _adr(number, title, decision, milestone, origin, day)
        adrs.append(Adr(decision.id, file, True))
        rows.append(
            f"| [{number:04d}]({name}) | {_escape(title, table=True)} | {origin} | "
            f"{ADR_TYPE} | "
            f"{_REVERSIBILITY[decision.reversibility]} |"
        )
    index = _index_with(root, rows)
    if index is not None:
        changes[ADR_INDEX] = index
    return changes, tuple(adrs)


def moved_adrs(
    root: Path, milestone: int, adrs: Sequence[Adr]
) -> list[tuple[Adr, str]]:
    """Each new ADR that ``root`` already has in another file, and that file."""
    new = [adr for adr in adrs if adr.new]
    existing = _existing_adrs(root)[0] if new else {}
    found = [
        (adr, existing.get(_origin_line(_origin(adr.decision, milestone))))
        for adr in new
    ]
    return [(adr, file) for adr, file in found if file not in (None, adr.file)]


def _existing_adrs(root: Path) -> tuple[dict[str, str], int]:
    """The ADR of each ``Origen`` line and the highest number in use."""
    origins: dict[str, str] = {}
    highest = 0
    folder = root / ADR_DIR
    try:
        names = sorted(path.name for path in folder.iterdir() if path.is_file())
    except OSError as error:
        raise FilesError(
            f"no se puede leer «{ADR_DIR}»: {error.strerror or error}"
        ) from error
    for name in names:
        match = _ADR_NAME.fullmatch(name)
        if match is None:
            continue
        highest = max(highest, int(match[1]))
        file = f"{ADR_DIR}/{name}"
        for line in markdown.parse(_decode(_read(root, file), file)).lines:
            if line.in_code:
                continue
            if line.text.startswith("## "):
                break  # the header ends here
            if line.text.startswith("- **Origen:**"):
                origins.setdefault(line.text.rstrip(), file)
    return origins, highest


def _origin(decision: str, milestone: int) -> str:
    return f"{decision}, cierre del hito {milestone}"


def _origin_line(origin: str) -> str:
    return f"- **Origen:** {origin}"


def _adr(
    number: int,
    title: str,
    decision: MarkedDecision,
    milestone: int,
    origin: str,
    day: str,
) -> bytes:
    record = f"hito-{milestone}/decisiones/{decision.task}.yaml"
    lines = [
        f"# ADR {number:04d} — {_escape(title)}",
        "",
        "- **Estado:** Aceptada",
        f"- **Fecha:** {day}",
        f"- **Tipo:** {ADR_TYPE}",
        f"- **Decidido por:** {_DECIDED_BY[decision.decided_by]}",
        f"- **Reversibilidad:** {_REVERSIBILITY[decision.reversibility]}",
        _origin_line(origin),
        "",
        "## Contexto",
        "",
        *fenced(decision.reason),
        "",
        "## Decisión",
        "",
        *fenced(decision.decision),
        "",
        "## Alternativas consideradas",
        "",
        *fenced("\n".join(f"- {text}" for text in decision.alternatives)),
        "",
        "## Consecuencias",
        "",
        f"Las de la decisión {decision.id}, en su registro: "
        f"[{decision.task}.yaml](../specs/{record}).",
    ]
    return ("\n".join(lines) + "\n").encode("utf-8")


def _index_with(root: Path, rows: Sequence[str]) -> bytes | None:
    """The index with ``rows`` at the end of its table, or ``None`` without one."""
    if not rows or not (root / ADR_INDEX).is_file():
        return None
    raw = _read(root, ADR_INDEX)
    text = _decode(raw, ADR_INDEX)
    lines = markdown.parse(text).lines
    start = next(
        (
            line.number
            for line in lines
            if not line.in_code and line.text.rstrip() == INDEX_HEADER
        ),
        None,
    )
    if start is None:
        return None
    end = start
    while end < len(lines) and lines[end].text.startswith("|"):
        end += 1
    pieces: list[str] = _PIECE.findall(text)
    line_break = "\r\n" if pieces[start - 1].endswith("\r\n") else "\n"
    if not pieces[end - 1].endswith(("\r", "\n")):
        pieces[end - 1] += line_break
    pieces[end:end] = [f"{row}{line_break}" for row in rows]
    return "".join(pieces).encode("utf-8")


def _escape(text: str, *, table: bool = False) -> str:
    """``text`` (one line) with nothing that Markdown, HTML or a table would read.

    Code spans are kept as they are (#70): a run of N backticks up to the next
    run of exactly N, as in CommonMark. Only the text out of them is escaped,
    and a run that is never closed (``summary`` may cut a title inside one) is
    escaped too. In a table row (``table``) a ``|`` splits the cell even inside
    code, so there it becomes ``\\|`` (GFM).
    """
    out: list[str] = []
    start = 0
    while (opening := _TICKS.search(text, start)) is not None:
        out.append(_SPECIAL.sub(r"\\\1", text[start : opening.start()]))
        closing = next(
            (
                run
                for run in _TICKS.finditer(text, opening.end())
                if len(run[0]) == len(opening[0])
            ),
            None,
        )
        if closing is None:
            out.append("\\`" * len(opening[0]))
            start = opening.end()
            continue
        code = text[opening.start() : closing.end()]
        out.append(code.replace("|", "\\|") if table else code)
        start = closing.end()
    out.append(_SPECIAL.sub(r"\\\1", text[start:]))
    return "".join(out)


def _slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")
    if len(slug) <= SLUG_LENGTH:
        return slug
    return slug[: SLUG_LENGTH + 1].rsplit("-", 1)[0][:SLUG_LENGTH]


# ── Reading ─────────────────────────────────────────────────────────────────


def _read(root: Path, file: str) -> bytes:
    try:
        return (root / file).read_bytes()
    except OSError as error:
        raise FilesError(
            f"no se puede leer «{file}»: {error.strerror or error}"
        ) from error


def _decode(raw: bytes, file: str) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise FilesError(f"«{file}» no está en UTF-8") from error
