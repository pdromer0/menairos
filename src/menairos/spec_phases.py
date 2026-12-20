"""What each phase of ``/crear-spec`` writes, and the check made when it closes.

hito-0.md 4.2 says where every phase writes; ``diseno.md`` adds a format check
when a phase closes. That check is deterministic and small: the sections of the
phase must exist and say something (a template comment does not count), and
phases 4, 6 and 8 add the rule of the file they also write.

In a milestone that writes its changes as a diff (:mod:`menairos.spec_changes`), the
sections of ``producto.md`` and ``diseno.md`` are checked as they would be with the
diff merged, and :func:`touched_phases` says which phases the diff touches.

Messages are in Spanish, because they are shown to the user.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from menairos import markdown, spec_changes, spec_state
from menairos.schemas import apply_defaults
from menairos.spec_validation import (
    CONFIG_FILE,
    SPECS_DIR,
    Finding,
    UsageError,
    load_validated,
    read_markdown,
    stack_adr,
    stack_templates,
    validate_spec,
)

FIRST_MILESTONE = spec_state.FIRST_MILESTONE
"""The first milestone a new project specifies (hito-0.md 4.2)."""

_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", flags=re.DOTALL)


@dataclass(frozen=True)
class Sections:
    """Headings of one document that a phase fills in."""

    file: str
    headings: tuple[str, ...]


SECTIONS: Mapping[int, tuple[Sections, ...]] = {
    1: (Sections("docs/producto.md", ("Visión", "Problema")),),
    2: (Sections("docs/producto.md", ("Usuarios", "Casos de uso")),),
    3: (
        Sections(
            "docs/producto.md", ("Alcance", "Restricciones", "Criterios de éxito")
        ),
    ),
    4: (Sections("docs/diseno.md", ("Stack", "Coste")),),
    5: (
        Sections("docs/diseno.md", ("Arquitectura", "Componentes", "Datos", "Riesgos")),
    ),
    6: (Sections("docs/diseno.md", ("Entornos",)),),
    7: (
        Sections(
            "docs/hitos.md",
            (
                "Vista general",
                "Objetivo",
                "Contenido",
                "Criterios de salida",
                "Demo funcional",
            ),
        ),
    ),
    8: (
        Sections(
            f"{SPECS_DIR}/hito-{FIRST_MILESTONE}.md",
            ("Objetivo", "Validación funcional"),
        ),
    ),
}
"""Where each phase writes (the table of hito-0.md 4.2), by phase number, with
phase 8 about the first milestone; :func:`sections_of` gives it for another."""


def sections_of(phase: int, milestone: int = FIRST_MILESTONE) -> tuple[Sections, ...]:
    """Where ``phase`` writes when it specifies ``milestone`` (only phase 8 depends)."""
    if phase != 8:
        return SECTIONS[phase]
    return (
        Sections(
            f"{SPECS_DIR}/hito-{milestone}.md", ("Objetivo", "Validación funcional")
        ),
    )


def check_phase(root: Path, phase: int, milestone: int = FIRST_MILESTONE) -> list[str]:
    """The problems that keep ``phase`` from closing; none means it can close.

    ``milestone`` is the one being specified (``hito_actual`` of the state): phase 8
    writes and validates its document and its tasks.
    """
    problems: list[str] = []
    merged: Mapping[str, str] = {}
    if any(s.file in spec_changes.DOCUMENTS for s in sections_of(phase, milestone)):
        checked = spec_changes.check(root, milestone)
        file = spec_changes.changes_file(milestone)
        problems += [f"{file}: {p.message}" for p in checked.problems]
        merged = checked.merged or {}
    for sections in sections_of(phase, milestone):
        problems += _check_sections(root, sections, merged.get(sections.file))
    if phase in (4, 6):
        problems += _check_config(root, with_stack=phase == 4)
    if phase == 6:
        problems += _check_public_history(root)
    if phase == 4:
        problems += [f"{f.file}: {f.message}" for f in stack_adr(root)]
    if phase == 7:
        problems += _check_roadmap(root, milestone)
    if phase == 8:
        problems += _check_milestone(root, milestone)
    return problems


def _check_roadmap(root: Path, milestone: int) -> list[str]:
    """``hitos.md`` has the ``## Hito M — …`` of the milestone being specified."""
    file = SECTIONS[7][0].file
    document = read_markdown(root / file)
    if isinstance(document, str):
        return []  # _check_sections already says why
    own = re.compile(rf"Hito {milestone}(?:\s+[—–-].*)?")
    if any(h.level == 2 and own.fullmatch(h.text) for h in document.headings):
        return []
    return [
        f"{file}: falta la sección «## Hito {milestone} — …» del hito que se especifica"
    ]


def has_content(lines: tuple[markdown.Line, ...]) -> bool:
    """Whether the lines say something besides blanks and HTML comments."""
    text = "\n".join(line.text for line in lines)
    return bool(_COMMENT.sub("", text).strip())


def touched_phases(root: Path, milestone: int) -> frozenset[int]:
    """The phases whose sections the proposed changes of ``milestone`` touch: a
    change touches a phase when its section, or one that contains it, is one of the
    headings that phase writes in that document."""
    found: set[int] = set()
    for document, chain in spec_changes.touched(root, milestone):
        for number in spec_state.DIFF_PHASES:
            for sections in SECTIONS[number]:
                if sections.file == document and set(chain) & set(sections.headings):
                    found.add(number)
    return frozenset(found)


def _check_sections(
    root: Path, sections: Sections, merged: str | None = None
) -> list[str]:
    document = (
        read_markdown(root / sections.file)
        if merged is None
        else markdown.parse(merged)
    )
    if isinstance(document, str):
        return [f"{sections.file}: {document}"]
    problems: list[str] = []
    for name in sections.headings:
        found = [h for h in document.headings if h.text == name]
        if not found:
            problems.append(f"{sections.file}: falta la sección «{name}»")
        for heading in found:
            if not has_content(document.section(heading)):
                problems.append(
                    f"{sections.file}: la sección «{name}» (línea {heading.line}) "
                    "está vacía o solo tiene comentarios"
                )
    return problems


def _check_config(root: Path, *, with_stack: bool) -> list[str]:
    if not (root / CONFIG_FILE).is_file():
        return [f"falta {CONFIG_FILE}"]
    found: list[Finding] = []
    config, valid = load_validated(root, CONFIG_FILE, "menairos", "E01", found)
    if valid and with_stack:
        found += stack_templates(apply_defaults("menairos", config))
    return [f"{CONFIG_FILE}: {f.path or 'raíz'}: {f.message}" for f in found]


def _check_public_history(root: Path) -> list[str]:
    """A public project and a history of the MVP that is not ``limpio``: never both.

    What was deleted after a commit is still published with the repo (hito-0.md
    4.6), and a history that could not be checked may hold keys, so phase 6 does
    not close with ``proyecto.visibilidad = "publico"`` unless phase 0 says
    ``limpio``. It does not depend on the skill.
    """
    try:
        blocker = spec_state.public_blocker(root)
    except spec_state.StateError as error:
        return [f"no se puede comprobar si el MVP tiene claves en su historia: {error}"]
    if blocker is None:
        return []
    found: list[Finding] = []
    config, valid = load_validated(root, CONFIG_FILE, "menairos", "E01", found)
    if not valid:
        return []  # _check_config already says what is wrong with menairos.toml
    if apply_defaults("menairos", config)["proyecto"]["visibilidad"] != "publico":
        return []
    return ["proyecto.visibilidad es «publico» y " + spec_state.why_not_public(blocker)]


def _check_milestone(root: Path, milestone: int) -> list[str]:
    """``spec validar`` without E15: after two review rounds with blockers open the
    specification comes back to /crear-spec, which has to be able to close it. An
    unanswered stop is E15 too, and it is answered in /validar-spec."""
    try:
        report = validate_spec(root, milestone)
    except UsageError as error:
        return [str(error)]
    return [
        f"{e.code} {e.file} {e.path}".rstrip() + f": {e.message}"
        for e in report.errors
        if e.code != "E15"
    ]
