"""The state of ``/crear-spec``: which of its eight phases are closed (hito-0.md 4.2).

The state lives in ``.menairos/estado-spec.toml``, versioned with the rest of the
specification, so a conversation can resume from the files after a ``/clear``::

    version = 1
    fase_actual = 3

    [fase.1]
    estado = "cerrada"
    resumen = "lo decidido, en una línea"

    [fase.5]
    estado = "a_revisar"      # a phase it depends on was reopened
    resumen = "…"
    por = [4]

A project in MVP mode (hito-0.md 4.2) also has what phase 0 decided::

    [mvp]
    origen = "~/proyectos/mvp"   # "." if the specification went inside the MVP
    destino = "evolucionar"   # or "nuevo"
    secretos = "limpio"       # or "con_hallazgos", "no_comprobado"

A milestone that ``/validar-spec`` approved has its mark, and ``spec publicar`` adds
when it published it::

    [hito.1]
    aprobado = "2026-12-01"
    publicado = "2026-12-01"

Reopening a phase, or saving a new report, removes the approval of what is not
published yet, except for the milestones before the one being specified.

``menairos spec siguiente`` (``/crear-spec --siguiente``) specifies the milestone
after a closed one: it reopens phase 7 and writes which milestone the phases are
about, at the top (a key ``hito`` would clash with the tables ``[hito.N]``)::

    hito_actual = 2

Without it the phases are about the first milestone (:data:`FIRST_MILESTONE`).

From the H2, ``spec siguiente`` also writes the first milestone it opened with the
changes as a diff (``docs/specs/cambios-hito-N.md``, :mod:`menairos.spec_changes`)::

    diff_desde = 3

That milestone and the later ones use the diff; one opened before it never does, also
if one of its phases is reopened (hito-2.md «Cambios como diff»).

A phase is ``pendiente``, ``cerrada`` or ``a_revisar``. The current phase is the
first one that is not ``cerrada`` (9 when the eight are). Only the CLI writes the
file; it reads it back with the same checks, so a hand edit that breaks a rule is
reported instead of trusted.

Messages are in Spanish, because they are shown to the user.
"""

import json
import os
import re
import tomllib
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from itertools import islice
from pathlib import Path
from typing import Any, cast

STATE_FILE = ".menairos/estado-spec.toml"
VERSION = 1
LAST = 8
DONE = LAST + 1
"""``fase_actual`` once the eight phases are closed."""
FIRST_MILESTONE = 1
"""The milestone the phases are about while the state has no ``hito_actual``."""
DIFF_PHASES = (1, 2, 3, 4, 5, 6)
"""The phases that write in ``producto.md`` and ``diseno.md``: the only ones a diff
can touch (the 7 and the 8 write ``hitos.md`` and ``hito-N.md``)."""
BEFORE_STATE = "anteriores al estado"
"""The summary of the phases closed before the project had a state file."""

PENDING = "pendiente"
CLOSED = "cerrada"
TO_REVIEW = "a_revisar"
STATES = (PENDING, CLOSED, TO_REVIEW)

NAMES: Mapping[int, str] = {
    1: "Visión y problema",
    2: "Usuarios y casos de uso",
    3: "Alcance y restricciones",
    4: "Stack y coste",
    5: "Arquitectura y datos",
    6: "Entornos y modo",
    7: "Hitos",
    8: "Primer hito y tareas",
}

DEPENDS_ON: Mapping[int, tuple[int, ...]] = {
    1: (),
    2: (1,),
    3: (1, 2),
    4: (3,),
    5: (2, 4),
    6: (4, 5),
    7: (3, 5),
    8: (4, 5, 6, 7),
}
"""The phases whose decisions a phase builds on (direct dependencies)."""

_PHASE_KEYS = {"estado", "resumen", "por", "resumen_previo", "motivo"}

EVOLVE = "evolucionar"
NEW = "nuevo"
TARGETS = (EVOLVE, NEW)
"""What phase 0 decides: the specification goes in the MVP's repo, or in a new one."""
CLEAN = "limpio"
WITH_FINDINGS = "con_hallazgos"
NOT_CHECKED = "no_comprobado"
SCAN_STATES = (CLEAN, WITH_FINDINGS, NOT_CHECKED)
"""What gitleaks found in the history of the MVP (``no_comprobado``: it was not run)."""
_MVP_KEYS = {"origen", "destino", "secretos"}
OTHER_USER = "~otro"
"""``mvp.origen`` for a MVP in another user's folder: the name is not written."""

_MARK_KEYS = {"aprobado", "publicado"}
_MILESTONE = re.compile(r"0|[1-9][0-9]{0,8}")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class StateError(Exception):
    """The state cannot be read, is not valid or cannot be changed; Spanish message."""


def dependents(phase: int) -> tuple[int, ...]:
    """The phases that depend on ``phase``, directly or through others, in order."""
    found: set[int] = set()
    changed = True
    while changed:
        changed = False
        for number, needs in DEPENDS_ON.items():
            if number not in found and (phase in needs or found.intersection(needs)):
                found.add(number)
                changed = True
    return tuple(sorted(found))


@dataclass(frozen=True)
class Phase:
    """One phase: its state, what was decided and, if it is to review, why."""

    number: int
    state: str = PENDING
    summary: str = ""
    because: tuple[int, ...] = ()
    previous_summary: str = ""
    reason: str = ""


@dataclass(frozen=True)
class Mvp:
    """What phase 0 of the MVP mode decided: where the MVP is, where its specification
    goes and what gitleaks found in its history."""

    origin: str
    target: str = NEW
    scan: str = NOT_CHECKED


@dataclass(frozen=True)
class Mark:
    """When a milestone was approved and published (``YYYY-MM-DD``, or ``""``)."""

    approved: str = ""
    published: str = ""


@dataclass(frozen=True)
class State:
    """The eight phases, by number, what phase 0 decided (in MVP mode) and the marks
    of the milestones, by number."""

    phases: Mapping[int, Phase] = field(
        default_factory=lambda: {n: Phase(n) for n in NAMES}
    )
    mvp: Mvp | None = None
    marks: Mapping[int, Mark] = field(default_factory=dict[int, Mark])
    milestone: int | None = None
    diff_from: int | None = None
    """``diff_desde``: the first milestone opened with the changes as a diff."""

    def uses_diff(self, milestone: int) -> bool:
        """Whether ``milestone`` writes its changes to the documents as a diff."""
        return self.diff_from is not None and milestone >= self.diff_from

    @property
    def specifying(self) -> int:
        """The milestone the phases are about."""
        return FIRST_MILESTONE if self.milestone is None else self.milestone

    def mark(self, milestone: int) -> Mark:
        return self.marks.get(milestone, Mark())

    @property
    def current(self) -> int:
        """The first phase that is not closed, or :data:`DONE`."""
        return next(
            (n for n in sorted(self.phases) if self.phases[n].state != CLOSED), DONE
        )

    def numbers(self, state: str) -> tuple[int, ...]:
        """The phases in ``state``, in order."""
        return tuple(n for n in sorted(self.phases) if self.phases[n].state == state)


def new_state(mvp: Mvp | None = None) -> State:
    """The state of a specification just created: phase 1, nothing closed."""
    if mvp is not None:
        _check_mvp(mvp)
    return State(mvp=mvp)


def before_state() -> State:
    """The state of a project that specified its milestones without ``/crear-spec``:
    the eight phases closed, as they were before the state file existed."""
    state = State()
    for number in sorted(NAMES):
        state = _with(state, Phase(number, CLOSED, BEFORE_STATE))
    return state


def begin(state: State, milestone: int, reason: str) -> State:
    """The phases about ``milestone``, which comes after a closed one.

    Phase 7 is reopened (and 8 goes to review) unless it is already open. The
    marks of the milestones before ``milestone`` stay: they are closed.
    """
    if milestone < 1 or milestone <= (state.milestone or 0):
        raise StateError(f"el hito {milestone} no sigue al que ya se especifica")
    moved = replace(state, milestone=milestone)
    if moved.phases[7].state == PENDING:
        return moved
    return reopen(moved, 7, reason)


def close(
    state: State, phase: int, summary: str, touched: frozenset[int] | None = None
) -> State:
    """``phase`` closed with ``summary``; it has to be the current one.

    A phase to review is closed the same way, which clears its mark. With
    ``touched`` (the milestone uses a diff: the phases its changes touch), the
    dependents of ``phase`` that the diff touches go to review now, because the diff
    is written after reopening.
    """
    _known(phase)
    text = _clean(summary, "el resumen")
    if state.phases[phase].state == CLOSED:
        raise StateError(f"la fase {phase} ya está cerrada")
    if phase != state.current:
        raise StateError(
            f"no se puede cerrar la fase {phase}: la actual es la {state.current} "
            f"({NAMES[state.current]})"
        )
    closed = _with(state, Phase(phase, CLOSED, text))
    if touched is None:
        return closed
    phases = dict(closed.phases)
    for number in dependents(phase):
        if number in DIFF_PHASES and number in touched:
            _to_review(phases, number, phase)
    return replace(closed, phases=phases)


def reopen(
    state: State, phase: int, reason: str = "", touched: frozenset[int] | None = None
) -> State:
    """``phase`` back to pending and the closed phases that depend on it to review.

    Only the named phase is reopened. A dependent that was pending stays pending;
    one already to review keeps its mark and adds this phase to ``por``. With
    ``touched`` (the milestone uses a diff), a dependent among :data:`DIFF_PHASES`
    goes to review only if the diff touches it.
    """
    _known(phase)
    current = state.phases[phase]
    if current.state == PENDING:
        raise StateError(f"la fase {phase} no está cerrada: no hay nada que reabrir")
    note = _clean(reason, "el motivo") if reason else ""
    phases = dict(state.phases)
    phases[phase] = Phase(phase, PENDING, previous_summary=current.summary, reason=note)
    for number in dependents(phase):
        if touched is None or number not in DIFF_PHASES or number in touched:
            _to_review(phases, number, phase)
    reopened = replace(state, phases=phases)
    for number in state.marks:
        if number >= state.specifying:
            reopened = withdraw(reopened, number)
    return reopened


def _to_review(phases: dict[int, Phase], number: int, cause: int) -> None:
    """``number`` to review because of ``cause``: a closed phase gets the mark, one
    already to review adds the cause and a pending one stays pending."""
    other = phases[number]
    if other.state == CLOSED:
        phases[number] = replace(other, state=TO_REVIEW, because=(cause,))
    elif other.state == TO_REVIEW:
        because = tuple(sorted({*other.because, cause}))
        phases[number] = replace(other, because=because)


def with_diff(state: State, milestone: int) -> State:
    """``state`` with the diff from ``milestone`` on; one already set stays."""
    if state.diff_from is not None:
        return state
    return replace(state, diff_from=milestone)


def withdraw(state: State, milestone: int) -> State:
    """The milestone without its approval; one already published keeps its marks."""
    mark = state.mark(milestone)
    if mark.published or not mark.approved:
        return state
    marks = {n: m for n, m in state.marks.items() if n != milestone}
    return replace(state, marks=marks)


def approve(state: State, milestone: int, day: date) -> State:
    """The milestone approved on ``day``; one already approved keeps its date."""
    mark = state.mark(milestone)
    if mark.approved:
        return state
    return _marked(state, milestone, replace(mark, approved=day.isoformat()))


def publish(state: State, milestone: int, day: date) -> State:
    """The milestone published on ``day``; one already published keeps its date."""
    mark = state.mark(milestone)
    if mark.published:
        return state
    return _marked(state, milestone, replace(mark, published=day.isoformat()))


def _marked(state: State, milestone: int, mark: Mark) -> State:
    return replace(state, marks={**state.marks, milestone: mark})


def _known(phase: int) -> None:
    if phase not in NAMES:
        raise StateError(f"la fase {phase} no existe: son de la 1 a la {LAST}")


def _with(state: State, phase: Phase) -> State:
    phases = dict(state.phases)
    phases[phase.number] = phase
    return replace(state, phases=phases)


def _clean(text: str, what: str) -> str:
    """``text`` as a one-line, printable, non-blank value (TOML and JSON safe)."""
    if not text.strip():
        raise StateError(f"{what} está vacío o solo tiene espacios")
    if text.splitlines() != [text]:
        raise StateError(f"{what} tiene saltos de línea: una sola línea")
    if any(unicodedata.category(c) in ("Cc", "Cs") for c in text):
        raise StateError(f"{what} tiene caracteres de control")
    return text


# ── Reading and writing ─────────────────────────────────────────────────────


def read(root: Path) -> State:
    """The state of the project at ``root``; :class:`StateError` if it is not valid."""
    path = root / STATE_FILE
    try:
        text = path.read_bytes().decode("utf-8")
    except FileNotFoundError:
        raise StateError(
            f"no existe {STATE_FILE}: lo crea «menairos spec nuevo»"
            + _nearby_projects(root)
        ) from None
    except (OSError, UnicodeDecodeError) as error:
        raise StateError(f"no se puede leer {STATE_FILE}: {_why(error)}") from None
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise StateError(f"{STATE_FILE} no es un TOML válido: {error}") from None
    return parse(data)


MAX_CHILDREN = 500
"""The folders of ``root`` that :func:`_nearby_projects` looks into."""

MAX_LISTED = 3
"""The projects that :func:`_nearby_projects` names."""


def _nearby_projects(root: Path) -> str:
    """Where the project is, if the session was opened in the wrong folder (#61).

    ``/crear-spec`` picks up after a ``/clear`` from the state file of the folder the
    session was opened in. If ``root`` has none but the folder around it does (a
    parent, as after ``spec nuevo NOMBRE``), or one inside it, say so. It only looks:
    the exit code and the root of every command stay as they were.
    """
    try:
        here = root.resolve()
    except OSError:
        return ""
    found = [
        (parent, "la carpeta que contiene esta")
        for parent in here.parents
        if (parent / STATE_FILE).is_file()
    ]
    try:
        children = sorted(
            islice(
                (c for c in here.iterdir() if not c.name.startswith(".")),
                MAX_CHILDREN,
            )
        )
    except OSError:
        children = []
    found += [
        (child, "dentro de esta carpeta")
        for child in children
        if (child / STATE_FILE).is_file()
    ]
    if not found:
        return ""
    named = ", ".join(f"«{path}» ({where})" for path, where in found[:MAX_LISTED])
    more = f" y {len(found) - MAX_LISTED} más" if len(found) > MAX_LISTED else ""
    return (
        f". El proyecto está en {named}{more}: abre Claude Code dentro de esa carpeta "
        "o usa --raiz"
    )


def public_blocker(root: Path) -> str | None:
    """What keeps the project from going public: its ``mvp.secretos`` if it is not
    ``limpio`` (keys found, or the history could not be checked); ``None`` if it is
    ``limpio`` or the project has no state or no ``[mvp]``. A state that cannot be
    read is a :class:`StateError`: the caller is about to publish and cannot tell."""
    if not exists(root):
        return None
    mvp = read(root).mvp
    if mvp is None or mvp.scan == CLEAN:
        return None
    return mvp.scan


def why_not_public(scan_state: str) -> str:
    """Why that ``mvp.secretos`` stops a public repo, and how to go on (Spanish)."""
    if scan_state == WITH_FINDINGS:
        reason = (
            "la historia del MVP tiene claves (mvp.secretos = con_hallazgos en "
            f"{STATE_FILE}) y lo que se borró después de un commit se publica con "
            "el repo"
        )
    else:
        reason = (
            "la historia del MVP no se ha podido comprobar (mvp.secretos = "
            f"{scan_state} en {STATE_FILE}): para publicar en abierto hace falta "
            "«limpio»"
        )
    return (
        f"{reason}. Pon proyecto.visibilidad = «privado», o deja la historia limpia y "
        "escaneable (sin .gitleaksignore ni .gitleaks.toml, y completa) y pasa "
        "`menairos spec secretos --anotar`"
    )


def with_scan(state: State, scan_state: str) -> State:
    """``state`` with what gitleaks found now; the project has to be in MVP mode."""
    if state.mvp is None:
        raise StateError("el proyecto no está en modo MVP: no hay «mvp» que anotar")
    mvp = replace(state.mvp, scan=scan_state)
    _check_mvp(mvp)
    return replace(state, mvp=mvp)


def mvp_path(mvp: Mvp, root: Path, home: Path) -> Path:
    """Where the MVP is, from ``mvp.origen``: ``.`` is the project, ``~`` the home."""
    if mvp.origin == OTHER_USER or mvp.origin.startswith(f"{OTHER_USER}/"):
        raise StateError(
            f"el MVP estaba en la carpeta de otro usuario ({mvp.origin}) y su ruta "
            "no se guardó, porque el estado se publica: da la ruta"
        )
    if mvp.origin == ".":
        return root
    if mvp.origin == "~":
        return home
    if mvp.origin.startswith("~/"):
        return home / mvp.origin[2:]
    return Path(mvp.origin)


def exists(root: Path) -> bool:
    """Whether the project has a state file (without ``/crear-spec``, it has none)."""
    return (root / STATE_FILE).is_file()


def parse(data: Mapping[str, Any]) -> State:
    """The state a document describes, checking every rule of the format."""
    unknown = set(data) - {
        "version",
        "fase_actual",
        "fase",
        "mvp",
        "hito",
        "hito_actual",
        "diff_desde",
    }
    if unknown:
        raise StateError(f"clave desconocida: {_names(unknown)}")
    if data.get("version") != VERSION or isinstance(data.get("version"), bool):
        raise StateError(f"«version» tiene que ser {VERSION}")
    table = data.get("fase")
    if not isinstance(table, dict) or set(table) != {str(n) for n in NAMES}:
        raise StateError(f"«fase» tiene que tener las fases 1 a {LAST}, y solo esas")
    phases = {n: _phase(n, table[str(n)]) for n in NAMES}
    for number, phase in phases.items():
        if phase.state == TO_REVIEW:
            _check_because(number, phase)
    state = State(
        phases,
        _mvp(data["mvp"]) if "mvp" in data else None,
        _marks(data["hito"]) if "hito" in data else {},
        _milestone(data["hito_actual"]) if "hito_actual" in data else None,
        _milestone(data["diff_desde"], "diff_desde") if "diff_desde" in data else None,
    )
    given = data.get("fase_actual")
    if given != state.current or isinstance(given, bool):
        raise StateError(
            f"«fase_actual» es {given!r} y por las fases tendría que ser "
            f"{state.current}"
        )
    return state


def _milestone(raw: object, key: str = "hito_actual") -> int:
    if type(raw) is not int or raw < 1:
        raise StateError(f"«{key}» tiene que ser un número de hito entero, 1 o más")
    return raw


def _marks(raw: object) -> dict[int, Mark]:
    if not isinstance(raw, dict):
        raise StateError("«hito» tiene que ser una tabla por cada hito: «[hito.1]»")
    marks: dict[int, Mark] = {}
    for key, value in cast(dict[str, object], raw).items():
        where = f"hito.{key}"
        if not _MILESTONE.fullmatch(key):
            raise StateError(f"«{where}»: «{key}» no es un número de hito")
        if not isinstance(value, dict) or not value:
            raise StateError(f"«{where}» tiene que ser una tabla con alguna fecha")
        table = cast(dict[str, object], value)
        unknown = set(table) - _MARK_KEYS
        if unknown:
            raise StateError(f"«{where}»: clave desconocida: {_names(unknown)}")
        dates = {name: _day(f"{where}.{name}", table[name]) for name in table}
        marks[int(key)] = Mark(dates.get("aprobado", ""), dates.get("publicado", ""))
    return marks


def _day(where: str, value: object) -> str:
    if isinstance(value, str) and _DATE.fullmatch(value):
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            pass
    raise StateError(f"«{where}» tiene que ser una fecha entre comillas: «2026-12-01»")


def _mvp(raw: object) -> Mvp:
    if not isinstance(raw, dict):
        raise StateError("«mvp» tiene que ser una tabla")
    table = cast(dict[str, object], raw)
    unknown = set(table) - _MVP_KEYS
    if unknown:
        raise StateError(f"«mvp»: clave desconocida: {_names(unknown)}")
    missing = _MVP_KEYS - set(table)
    if missing:
        raise StateError(f"«mvp» no tiene {_names(missing)}")
    values: dict[str, str] = {}
    for key in sorted(_MVP_KEYS):
        value = table[key]
        if not isinstance(value, str):
            raise StateError(f"«mvp.{key}» tiene que ser un texto")
        values[key] = value
    mvp = Mvp(values["origen"], values["destino"], values["secretos"])
    _check_mvp(mvp)
    return mvp


def _check_mvp(mvp: Mvp) -> None:
    _clean(mvp.origin, "«mvp.origen»")
    if mvp.target not in TARGETS:
        raise StateError(f"«mvp.destino» tiene que ser uno de {', '.join(TARGETS)}")
    if mvp.scan not in SCAN_STATES:
        raise StateError(
            f"«mvp.secretos» tiene que ser uno de {', '.join(SCAN_STATES)}"
        )


def _phase(number: int, raw: object) -> Phase:
    where = f"fase.{number}"
    if not isinstance(raw, dict):
        raise StateError(f"«{where}» tiene que ser una tabla")
    unknown = set(raw) - _PHASE_KEYS
    if unknown:
        raise StateError(f"«{where}»: clave desconocida: {_names(unknown)}")
    state = raw.get("estado")
    if state not in STATES:
        raise StateError(f"«{where}.estado» tiene que ser uno de {', '.join(STATES)}")

    def text(key: str) -> str:
        if key not in raw:
            return ""
        value = raw[key]
        if not isinstance(value, str):
            raise StateError(f"«{where}.{key}» tiene que ser un texto")
        return _clean(value, f"«{where}.{key}»")

    summary = text("resumen")
    previous = text("resumen_previo")
    reason = text("motivo")
    because = _because(where, raw.get("por"))
    if state == PENDING and (summary or because):
        raise StateError(f"«{where}» está pendiente y no lleva «resumen» ni «por»")
    if state != PENDING and not summary:
        raise StateError(f"«{where}» no tiene «resumen»")
    if state != PENDING and (previous or reason):
        raise StateError(f"«{where}» no lleva «resumen_previo» ni «motivo»")
    if state == CLOSED and because:
        raise StateError(f"«{where}» está cerrada y no lleva «por»")
    if state == TO_REVIEW and not because:
        raise StateError(f"«{where}» está a revisar y le falta «por»")
    return Phase(number, state, summary, because, previous, reason)


def _because(where: str, raw: object) -> tuple[int, ...]:
    if raw is None:
        return ()
    if isinstance(raw, list):
        items = cast(list[object], raw)
        numbers = [n for n in items if type(n) is int and n in NAMES]
        if items and len(numbers) == len(items) and numbers == sorted(set(numbers)):
            return tuple(numbers)
    raise StateError(
        f"«{where}.por» tiene que ser una lista de fases, ordenada y sin repetir"
    )


def _check_because(number: int, phase: Phase) -> None:
    for cause in phase.because:
        if number not in dependents(cause):
            raise StateError(
                f"«fase.{number}.por» cita la fase {cause}, de la que no depende"
            )


def _names(keys: set[str]) -> str:
    return ", ".join(f"«{key}»" for key in sorted(keys))


def _why(error: BaseException) -> str:
    if isinstance(error, UnicodeDecodeError):
        return "no es UTF-8"
    return getattr(error, "strerror", None) or str(error)


def dump(state: State) -> str:
    """The text of the state file (TOML; texts as JSON strings, which TOML accepts)."""
    lines = [
        "# Lo escribe «menairos spec»: no se edita a mano.",
        f"version = {VERSION}",
        f"fase_actual = {state.current}",
    ]
    if state.milestone is not None:
        lines.append(f"hito_actual = {state.milestone}")
    if state.diff_from is not None:
        lines.append(f"diff_desde = {state.diff_from}")
    if state.mvp is not None:
        lines += [
            "",
            "[mvp]",
            f"origen = {_quote(state.mvp.origin)}",
            f"destino = {_quote(state.mvp.target)}",
            f"secretos = {_quote(state.mvp.scan)}",
        ]
    for number in sorted(state.phases):
        phase = state.phases[number]
        lines += ["", f"[fase.{number}]", f"estado = {_quote(phase.state)}"]
        if phase.summary:
            lines.append(f"resumen = {_quote(phase.summary)}")
        if phase.because:
            lines.append(f"por = [{', '.join(str(n) for n in phase.because)}]")
        if phase.previous_summary:
            lines.append(f"resumen_previo = {_quote(phase.previous_summary)}")
        if phase.reason:
            lines.append(f"motivo = {_quote(phase.reason)}")
    for milestone in sorted(state.marks):
        mark = state.marks[milestone]
        lines += ["", f"[hito.{milestone}]"]
        if mark.approved:
            lines.append(f"aprobado = {_quote(mark.approved)}")
        if mark.published:
            lines.append(f"publicado = {_quote(mark.published)}")
    return "\n".join(lines) + "\n"


def _quote(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)


def write(root: Path, state: State) -> None:
    """Write the state atomically: a failure leaves the previous file as it was."""
    path = root / STATE_FILE
    temporary = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(dump(state), encoding="utf-8", newline="\n")
        os.replace(temporary, path)
    except OSError as error:
        temporary.unlink(missing_ok=True)
        raise StateError(f"no se puede escribir {STATE_FILE}: {_why(error)}") from None
