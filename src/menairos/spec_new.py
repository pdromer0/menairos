"""``menairos spec nuevo``: the folder where a specification is born (hito-0.md 4.2).

The specification lives in a local git folder from the first minute. This module
creates it: ``git init`` on ``main``, the skeleton of the documents (from the
templates of T-09), a draft of ``menairos.toml``, the state of ``/crear-spec`` and
a first commit. The GitHub repo is created later, by ``/preparar-entorno``.

Messages are in Spanish, because they are shown to the user.
"""

import json
import re
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from menairos import __version__, spec_state, templates
from menairos.environment import core
from menairos.environment.core import System
from menairos.schemas import validate
from menairos.spec_phases import FIRST_MILESTONE

PLACEHOLDER_OWNER = "pendiente"
"""The owner of ``proyecto.repo`` until phase 6 asks for the real one."""
FIRST_COMMIT = "chore: esqueleto de la especificación (menairos spec nuevo)"
MILESTONE_TITLE = "Primer hito"

_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_VERSION = re.compile(r"([0-9]+\.[0-9]+\.[0-9]+)(\.dev[0-9]+)?")

_DOCUMENTS: tuple[tuple[str, str], ...] = (
    ("producto.md", "docs/producto.md"),
    ("diseno.md", "docs/diseno.md"),
    ("hitos.md", "docs/hitos.md"),
    ("abiertas.md", "docs/abiertas.md"),
    ("hito-N.md", f"docs/specs/hito-{FIRST_MILESTONE}.md"),
    ("hito-N.tareas.yaml", f"docs/specs/hito-{FIRST_MILESTONE}.tareas.yaml"),
)
"""Template and destination of each document of the skeleton."""


ADR_DIR_README = "docs/decisiones/README.md"
ADR_INDEX = """\
# Decisiones (ADRs)

Cada ADR recoge una decisión de fondo: su contexto, la decisión, las alternativas y sus
consecuencias. Se llama `NNNN-titulo.md` y sus metadatos van como líneas de lista;
`menairos spec validar` lee la línea `- **Tipo:** …` y exige al menos un ADR de tipo
`stack` (comprobación E12), que escribe la fase 4 de `/crear-spec`.
"""
"""Index of the ADR folder: git keeps no empty folders and validating needs it."""


class UsageError(Exception):
    """The folder cannot be created: a wrong argument or a missing tool (exit 2)."""


class IncompleteError(Exception):
    """The folder was created but the first commit failed (exit 1)."""


@dataclass(frozen=True)
class Created:
    """What ``spec nuevo`` made."""

    folder: Path
    files: tuple[str, ...]


def semver(version: str) -> str:
    """``3.0.0.dev0`` as the semver ``menairos.toml`` asks for (``3.0.0-dev``)."""
    found = _VERSION.fullmatch(version)
    if found is None:
        raise UsageError(
            f"la versión de Menairos «{version}» no se puede escribir en menairos.toml"
        )
    return found[1] + ("-dev" if found[2] else "")


def draft_config(name: str, repo: str | None = None) -> str:
    """The text of the draft ``menairos.toml``."""
    shown_repo = repo if repo is not None else f"{PLACEHOLDER_OWNER}/{name}"
    return (
        "# Borrador de «menairos spec nuevo»: /crear-spec lo completa (fases 4 y 6).\n"
        "# El resto de claves toma su valor por defecto de menairos.schema.json.\n"
        "\n[menairos]\n"
        f"version = {json.dumps(semver(__version__))}\n"
        "\n[proyecto]\n"
        f"nombre = {json.dumps(name)}\n"
        f"repo = {json.dumps(shown_repo)}\n"
        '\n[stack]\nplantillas = ["base"]\n'
    )


def create(
    name: str,
    parent: Path,
    *,
    repo: str | None = None,
    system: System | None = None,
    today: date | None = None,
) -> Created:
    """Create ``parent/name`` as a new specification and commit its skeleton."""
    if not _NAME.fullmatch(name):
        raise UsageError(
            f"«{name[:40]}» no es un nombre válido: letras, cifras, «.», «_» y «-», "
            "y empieza por una letra o una cifra"
        )
    if not parent.is_dir():
        raise UsageError(f"la carpeta «{parent}» no existe")
    folder = parent / name
    if folder.exists() or folder.is_symlink():
        raise UsageError(f"«{folder}» ya existe: no se sobrescribe")
    config_text = draft_config(name, repo)
    config = tomllib.loads(config_text)
    issues = validate("menairos", config)
    if issues:
        raise UsageError(
            "el borrador de menairos.toml no es válido: "
            + "; ".join(f"{i.path or 'la raíz'}: {i.message}" for i in issues)
        )
    machine = system if system is not None else core.default_system()
    if machine.which("git") is None:
        raise UsageError("git no está instalado")
    values = templates.values(
        config,
        {
            "fecha": (today or date.today()).isoformat(),
            "hito.numero": FIRST_MILESTONE,
            "hito.titulo": MILESTONE_TITLE,
        },
    )
    rendered = {dest: templates.render(src, values) for src, dest in _DOCUMENTS}

    try:
        folder.mkdir()
    except OSError as error:
        raise UsageError(f"no se puede crear «{folder}»: {error.strerror}") from None
    started = machine.run(["git", "init", "-q", "-b", "main"], folder)
    if started.code != 0:
        raise IncompleteError(
            f"«{folder}» quedó creada, pero git init falló: {started.tail()}. "
            "Bórrala a mano y repite la orden"
        )
    files = ("menairos.toml", *rendered, ADR_DIR_README, spec_state.STATE_FILE)
    try:
        (folder / "menairos.toml").write_text(config_text, encoding="utf-8")
        for path, text in rendered.items():
            target = folder / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", newline="\n")
        (folder / ADR_DIR_README).parent.mkdir(parents=True, exist_ok=True)
        (folder / ADR_DIR_README).write_text(ADR_INDEX, encoding="utf-8", newline="\n")
        spec_state.write(folder, spec_state.new_state())
    except (OSError, spec_state.StateError) as error:
        raise IncompleteError(
            f"«{folder}» quedó creada, pero no se pudo escribir un fichero: {error}. "
            "Bórrala a mano y repite la orden"
        ) from None
    for argv in (
        ["git", "add", "--", *files],
        ["git", "commit", "-q", "-m", FIRST_COMMIT],
    ):
        done = machine.run(argv, folder)
        if done.code != 0:
            step = " ".join(argv[:2])
            raise IncompleteError(
                f"«{folder}» quedó creada con sus ficheros, pero «{step}» falló: "
                f"{done.tail()}. Arréglalo (por ejemplo, git config user.name y "
                f"user.email) y haz el primer commit a mano: {FIRST_COMMIT}"
            )
    return Created(folder, files)
