"""``menairos spec nuevo``: the folder where a specification is born (hito-0.md 4.2).

The specification lives in a local git folder from the first minute. This module
creates it: ``git init`` on ``main``, the skeleton of the documents (from the
templates of T-09), a draft of ``menairos.toml``, the state of ``/crear-spec``, a
``.gitignore`` with the cache of menairos and a first commit. The GitHub repo is
created later, by ``/preparar-entorno``.

Messages are in Spanish, because they are shown to the user.
"""

import json
import re
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from menairos import __version__, spec_mvp, spec_secrets, spec_state, templates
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
_INVENTORY = ("inventario-mvp.md", spec_mvp.INVENTORY_FILE)
"""The inventory template, which only the MVP mode adds."""


MVP_FIRST_COMMIT = (
    "chore: esqueleto de la especificación desde un MVP (menairos spec nuevo)"
)
_USER_FOLDER = re.compile(r"^(?:/mnt/[a-z]/Users|/Users|/home)/[^/]+")
_REMOTE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://|git@[^/\s]+:")

GITIGNORE = ".gitignore"
GITIGNORE_TEXT = ".cache/\n"
"""What a new folder ignores from the first commit: the cache of menairos (#58).
It differs from the one of the stack templates, so ``menairos entorno repo`` lists
it as a conflict, and ``/preparar-entorno`` merges both with the user (decision D3)."""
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
    """What ``spec nuevo`` made; ``scan`` is what gitleaks found (MVP mode)."""

    folder: Path
    files: tuple[str, ...]
    scan: spec_secrets.Scan | None = None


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


def _documents(
    name: str, repo: str | None, today: date | None, *, mvp: bool
) -> tuple[str, dict[str, str]]:
    """The text of ``menairos.toml`` and the rendered documents of the skeleton."""
    if not _NAME.fullmatch(name):
        raise UsageError(
            f"«{name[:40]}» no es un nombre válido: letras, cifras, «.», «_» y «-», "
            "y empieza por una letra o una cifra"
        )
    config_text = draft_config(name, repo)
    config = tomllib.loads(config_text)
    issues = validate("menairos", config)
    if issues:
        raise UsageError(
            "el borrador de menairos.toml no es válido: "
            + "; ".join(f"{i.path or 'la raíz'}: {i.message}" for i in issues)
        )
    values = templates.values(
        config,
        {
            "fecha": (today or date.today()).isoformat(),
            "hito.numero": FIRST_MILESTONE,
            "hito.titulo": MILESTONE_TITLE,
        },
    )
    documents = _DOCUMENTS + ((_INVENTORY,) if mvp else ())
    return config_text, {dest: templates.render(src, values) for src, dest in documents}


def _write_skeleton(
    folder: Path,
    config_text: str,
    rendered: dict[str, str],
    state: spec_state.State,
    created: list[Path],
) -> None:
    """Write every file of the skeleton; ``created`` collects what was written."""
    plan = {
        "menairos.toml": config_text,
        **rendered,
        ADR_DIR_README: ADR_INDEX,
    }
    for path, text in plan.items():
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        created.append(target)  # before writing: a half-written file is undone too
        target.write_text(text, encoding="utf-8", newline="\n")
    created.append(folder / spec_state.STATE_FILE)
    spec_state.write(folder, state)


def _commit(
    machine: System,
    folder: Path,
    files: tuple[str, ...],
    message: str,
    state: str,
    redo: str,
) -> None:
    """Add and commit ``files``; ``state`` and ``redo`` say, in a failure, what was
    left and what to do by hand."""
    for argv in (["git", "add", "--", *files], ["git", "commit", "-q", "-m", message]):
        done = machine.run(argv, folder)
        if done.code != 0:
            step = " ".join(argv[:2])
            raise IncompleteError(
                f"«{folder}» {state}, pero «{step}» falló: {done.tail()}. "
                f"Arréglalo (por ejemplo, git config user.name y user.email) y "
                f"{redo} a mano: {message}"
            )


def create(
    name: str,
    parent: Path,
    *,
    repo: str | None = None,
    system: System | None = None,
    today: date | None = None,
    mvp: spec_state.Mvp | None = None,
) -> Created:
    """Create ``parent/name`` as a new specification and commit its skeleton.

    With ``mvp`` (the MVP mode, hito-0.md 4.2) it also writes the template of the
    inventory and records what phase 0 decided in the state.
    """
    if not parent.is_dir():
        raise UsageError(f"la carpeta «{parent}» no existe")
    folder = parent / name
    config_text, rendered = _documents(name, repo, today, mvp=mvp is not None)
    rendered[GITIGNORE] = GITIGNORE_TEXT  # not in --evolucionar: the MVP has its own
    if folder.exists() or folder.is_symlink():
        raise UsageError(f"«{folder}» ya existe: no se sobrescribe")
    machine = system if system is not None else core.default_system()
    if machine.which("git") is None:
        raise UsageError("git no está instalado")
    try:
        state = spec_state.new_state(mvp)  # validated before anything is created
    except spec_state.StateError as error:
        raise UsageError(f"el estado del modo MVP no vale: {error}") from None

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
        _write_skeleton(folder, config_text, rendered, state, created=[])
    except (OSError, spec_state.StateError) as error:
        raise IncompleteError(
            f"«{folder}» quedó creada, pero no se pudo escribir un fichero: {error}. "
            "Bórrala a mano y repite la orden"
        ) from None
    message = FIRST_COMMIT if mvp is None else MVP_FIRST_COMMIT
    _commit(
        machine,
        folder,
        files,
        message,
        "quedó creada con sus ficheros",
        "haz el primer commit",
    )
    return Created(folder, files)


def from_mvp(
    where: str | Path,
    name: str | None,
    parent: Path,
    *,
    evolve: bool,
    check_history: bool = True,
    repo: str | None = None,
    system: System | None = None,
    today: date | None = None,
) -> Created:
    """The MVP mode of ``spec nuevo``: the specification of a product that starts from
    the MVP at ``source``, in a new folder or, with ``evolve``, inside its repo.

    gitleaks goes over the whole history first and nothing is written if it cannot
    run (unless ``check_history`` is false: then the state says «no comprobado»).
    The MVP is never changed, except for the skeleton that ``evolve`` adds.
    """
    machine = system if system is not None else core.default_system()
    if _REMOTE.match(str(where)):
        raise UsageError(
            f"«{str(where)[:60]}» es un repo remoto: clónalo antes y da la carpeta"
        )
    source = Path(where)
    if not source.is_dir():
        raise UsageError(f"el MVP «{source}» no existe o no es una carpeta")
    if machine.which("git") is None:
        raise UsageError("git no está instalado")
    origin = "." if evolve else _shown_origin(machine.resolve(source), machine.home())
    target = spec_state.EVOLVE if evolve else spec_state.NEW
    try:
        spec_state.new_state(spec_state.Mvp(origin, target))  # before the slow scan
    except spec_state.StateError as error:
        raise UsageError(f"el estado del modo MVP no vale: {error}") from None
    if not evolve:
        _check_new_folder(name, parent, source, repo, today, machine)
    scan: spec_secrets.Scan | None = None
    scan_state = spec_state.NOT_CHECKED
    if check_history:
        try:
            scan = spec_secrets.scan(source, machine)
        except spec_secrets.UsageError as error:
            raise UsageError(str(error)) from None
        scan_state = scan.state
    mvp = spec_state.Mvp(origin, target, scan_state)
    if evolve:
        created = _evolve(
            source,
            name or machine.resolve(source).name,
            repo,
            machine,
            today,
            mvp,
            named=name is not None,
        )
    else:
        assert name is not None  # _check_new_folder said so
        created = create(name, parent, repo=repo, system=machine, today=today, mvp=mvp)
    return Created(created.folder, created.files, scan)


def _check_new_folder(
    name: str | None,
    parent: Path,
    source: Path,
    repo: str | None,
    today: date | None,
    machine: System,
) -> None:
    """What ``create`` would refuse, asked before the scan, which can take minutes;
    and the folder cannot go inside the MVP, which it would leave dirty."""
    if name is None:
        raise UsageError("falta NOMBRE: la carpeta nueva de la especificación")
    _documents(name, repo, today, mvp=True)
    if not parent.is_dir():
        raise UsageError(f"la carpeta «{parent}» no existe")
    folder = parent / name
    if folder.exists() or folder.is_symlink():
        raise UsageError(f"«{folder}» ya existe: no se sobrescribe")
    if machine.resolve(folder).is_relative_to(machine.resolve(source)):
        raise UsageError(
            f"«{folder}» quedaría dentro del MVP, y su repo lo dejaría sucio: usa --en "
            "con la carpeta que lo contiene, o --evolucionar para añadirle el esqueleto"
        )


def _shown_origin(path: Path, home: Path) -> str:
    """The MVP as the state writes it, without the user's name: the state is versioned
    and ends up published, so ``~/…`` under the home folder and the path otherwise."""
    if path == home:
        return "~"
    if path.is_relative_to(home):
        return f"~/{path.relative_to(home).as_posix()}"
    # Another user's folder (/mnt/c/Users/ana in WSL, /Users/ana, /home/ana) has a name
    # too, and it is not the reader's home, so it cannot be rebuilt: ``~otro``.
    return _USER_FOLDER.sub(spec_state.OTHER_USER, str(path), count=1)


def _evolve(
    folder: Path,
    name: str,
    repo: str | None,
    machine: System,
    today: date | None,
    mvp: spec_state.Mvp,
    named: bool = True,
) -> Created:
    """Add the skeleton to the repo of the MVP, without overwriting anything.

    ``named`` is false when ``name`` comes from the folder (an invalid one asks for it).
    """
    top = machine.run(["git", "rev-parse", "--show-toplevel"], folder)
    if top.code != 0 or machine.resolve(Path(top.out.strip())) != machine.resolve(
        folder
    ):
        raise UsageError(
            f"«{folder}» no es la raíz de un repo de git: para evolucionarlo hace "
            "falta un repo; si no, empieza uno nuevo (sin --evolucionar)"
        )
    if machine.run(["git", "rev-parse", "--verify", "-q", "HEAD"], folder).code != 0:
        raise UsageError(f"el repo «{folder}» no tiene ningún commit")
    if machine.run(["git", "symbolic-ref", "-q", "HEAD"], folder).code != 0:
        raise UsageError(f"el repo «{folder}» tiene la HEAD suelta: ponte en una rama")
    try:
        config_text, rendered = _documents(name, repo, today, mvp=True)
    except UsageError as error:
        if named:
            raise
        raise UsageError(f"{error}; dalo con NOMBRE") from None
    files = ("menairos.toml", *rendered, ADR_DIR_README, spec_state.STATE_FILE)
    clashes = [f for f in files if (folder / f).exists() or (folder / f).is_symlink()]
    if clashes:
        raise UsageError(
            f"«{folder}» ya tiene {', '.join(f'«{c}»' for c in clashes)}: "
            "no se sobrescribe nada"
        )
    ignored = machine.run(["git", "check-ignore", "--", *files], folder)
    if ignored.code == 0 and ignored.out.strip():
        listed = ", ".join(f"«{line}»" for line in ignored.out.splitlines())
        raise UsageError(
            f"el .gitignore del MVP excluye {listed}: el esqueleto no se podría añadir "
            "a su commit. Quita esa regla o empieza uno nuevo (sin --evolucionar)"
        )
    dirty = machine.run(
        ["git", "status", "--porcelain", "--untracked-files=all"], folder
    )
    if dirty.code != 0 or dirty.out.strip():
        shown = ", ".join(line[3:] for line in dirty.out.splitlines()[:5])
        raise UsageError(
            f"el repo «{folder}» tiene cambios sin commit ({shown}): haz commit o "
            "guárdalos antes de añadirle la especificación"
        )
    written: list[Path] = []
    made_dirs = _new_dirs(folder, files)
    try:
        _write_skeleton(
            folder, config_text, rendered, spec_state.new_state(mvp), written
        )
    except (OSError, spec_state.StateError) as error:
        _undo(written, made_dirs)
        raise UsageError(
            f"no se pudo escribir un fichero en «{folder}» ({error}): se deshizo "
            "lo escrito y el repo queda como estaba"
        ) from None
    _commit(
        machine,
        folder,
        files,
        MVP_FIRST_COMMIT,
        "tiene los ficheros del esqueleto sin commit",
        "haz el commit",
    )
    return Created(folder, files)


def _new_dirs(folder: Path, files: tuple[str, ...]) -> list[Path]:
    """The folders of ``files`` that do not exist yet, outermost first."""
    found: list[Path] = []
    for file in files:
        for parent in reversed((folder / file).relative_to(folder).parents):
            path = folder / parent
            if parent != Path(".") and not path.exists() and path not in found:
                found.append(path)
    return found


def _undo(written: list[Path], folders: list[Path]) -> None:
    for path in written:
        path.unlink(missing_ok=True)
    for path in reversed(folders):
        try:
            path.rmdir()
        except OSError:
            pass
