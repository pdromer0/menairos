"""The steps of the repo layer for a template with npm (T-19 of the H2).

``npm ci`` and the browsers of the template, on the user's machine. Both check
first, by reading files, and with ``--comprobar`` they stop there; the one
exception is the system check of the browsers (below).

- **npm ci:** the same order and the same checks of ``package-lock.json`` as the
  session of Actions (:mod:`menairos.session_install`): no script of any package,
  no shell and no git. Before, the Node of ``.node-version``, because the
  project's ``engine-strict`` can be removed. The dependencies are in place when
  ``node_modules/.package-lock.json``, which npm writes, has every package of the
  lock in its version and none more; an optional one may be missing (npm skips
  those of other platforms).
- **Browsers:** Playwright's installer, never ``--with-deps``. It is code of a
  package and runs here outside bubblewrap: on this machine the N3 runs the same
  code unconfined (``playwright test``), and the confinement needs a Node in
  ``/usr``. A browser is installed when its folder has ``INSTALLATION_COMPLETE``.
  What the system has for it is read from ``install-deps --dry-run``, by its exit
  code: it only simulates ``apt-get install -s``, writes nothing and needs no
  administrator. Playwright's own mark ``DEPENDENCIES_VALIDATED`` is not read: in
  1.66 only firefox and webkit write it, never chromium (#195). That runs code of
  the package, also with ``--comprobar`` (Pedro's exception to "only reads
  files"), and only when ``node_modules`` is what ``package-lock.json`` says, never
  with ``sudo`` and with a time limit; otherwise, or if it fails, the step is
  ``manual`` with the same order, for the user to read. What is missing needs an
  administrator, and nothing runs as root.
"""

import json
import re
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from menairos import session_install
from menairos.environment.core import Step, System, maker
from menairos.environment.local import node_order
from menairos.stacks import Template

LAYER = "repo"
RERUN = "menairos entorno repo"
HIDDEN_LOCK = "node_modules/.package-lock.json"
"""The lock npm writes when it installs: what is in ``node_modules``."""
COMPARED = ("version", "resolved", "integrity", "link")
NPM_TIMEOUT = 900
BROWSERS_JSON = "node_modules/playwright-core/browsers.json"
INSTALLER = ("node", f"{session_install.PLAYWRIGHT}/cli.js")
INSTALLED_MARK = "INSTALLATION_COMPLETE"
SKIP_VALIDATION = "PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS"
"""With it, Playwright does not validate the system, and neither does the step."""
BROWSERS_PATH = ("PLAYWRIGHT_BROWSERS_PATH", "npm_config_playwright_browsers_path")
"""Where the user puts the browsers, in the order Playwright reads them."""
BROWSERS_TIMEOUT = 1800
DEPENDENCIES_TIMEOUT = 120
"""Seconds for ``install-deps --dry-run``: it only simulates ``apt-get``."""
TIMED_OUT = 124
"""The code of a :class:`~menairos.environment.core.Result` that hit its timeout."""
_SAFE = re.compile(r"[A-Za-z0-9._-]+")


def npm_step(
    root: Path,
    system: System,
    check_only: bool,
    say: Callable[[str], None],
    template: Template,
) -> Step:
    """The dependencies of ``package-lock.json`` in ``node_modules``."""
    make = maker(LAYER, "npm ci")
    need = template.install
    assert need is not None, "solo una plantilla de lenguaje instala"
    asked, problem = session_install.node_request(root)
    if problem is not None:
        return make("error", problem)
    wanted = asked or template.tools.get("node")
    order = node_order(wanted) if wanted else None
    if system.which("npm") is None:
        return make(
            "manual",
            "npm no está en el PATH: viene con Node, y sin él no se instalan las "
            "dependencias",
            order,
        )
    if asked is not None:
        found = system.run(["node", "--version"], root, 30)
        if found.code != 0 or not session_install.node_fits(found.out, asked):
            here = found.out.strip() if found.code == 0 else "ninguno"
            detail = (
                f"{session_install.NODE_FILE} pide Node {asked}, y el del PATH es "
                f"{here or 'ninguno'}"
            )
            return make("manual", detail, order)
    problem = session_install.npm_problem(need, root)
    if problem is not None:
        return make("error", problem)
    lock = session_install.NPM_LOCK
    if dependencies_in_place(root):
        return make("ok", f"node_modules casa con {lock}")
    if check_only:
        detail = f"las dependencias de {lock} no están en node_modules o no casan"
        return make("manual", detail, RERUN)
    say(f"npm ci: instalando las dependencias de {lock}, sin sus scripts…")
    [registry] = need.registries
    done = system.run(session_install.npm_order(registry), root, NPM_TIMEOUT)
    if done.code != 0:
        return make("error", f"npm ci falló:\n{done.tail()}")
    if not dependencies_in_place(root):
        return make(
            "error",
            f"tras npm ci, node_modules sigue sin casar con {lock}; si npm omite "
            "las de desarrollo (omit=dev o NODE_ENV=production), quítalo y repite",
        )
    return make("hecho", f"dependencias de {lock} instaladas, sin sus scripts")


def dependencies_in_place(root: Path) -> bool:
    """Whether ``node_modules`` holds what ``package-lock.json`` says, by npm's lock.

    Every dependency of the lock that is not optional has to be there in its
    version, and nothing that the lock does not have. Without dependencies, npm
    does not even make ``node_modules``. Each installed package, but a link, has
    to keep its ``package.json``: npm's lock says nothing of a folder removed by
    hand.
    """
    wanted = _dependencies(root / session_install.NPM_LOCK)
    if wanted is None:
        return False
    hidden = root / HIDDEN_LOCK
    if not hidden.exists():
        return all(_optional(entry) for entry in wanted.values())
    there = _dependencies(hidden)
    if there is None:
        return False
    for name, entry in there.items():
        if name not in wanted or any(
            entry.get(key) != wanted[name].get(key) for key in COMPARED
        ):
            return False
        if not entry.get("link") and not (root / name / "package.json").is_file():
            return False
    return all(name in there or _optional(e) for name, e in wanted.items())


def _dependencies(path: Path) -> dict[str, dict[str, Any]] | None:
    """The packages of a lock that are dependencies (under ``node_modules``)."""
    try:
        data: Any = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError, ValueError, RecursionError:
        return None
    packages: Any = data.get("packages") if isinstance(data, dict) else None
    if not isinstance(packages, dict):
        return None
    found: dict[str, dict[str, Any]] = {}
    for name, entry in packages.items():
        if not isinstance(entry, dict):
            return None
        if "node_modules" in str(name).split("/"):
            found[str(name)] = entry
    return found


def _optional(entry: dict[str, Any]) -> bool:
    return bool(entry.get("optional") or entry.get("devOptional"))


def browsers_step(
    root: Path,
    system: System,
    check_only: bool,
    say: Callable[[str], None],
    browsers: Sequence[str],
) -> Step:
    """The browsers of the template, in Playwright's folder and ready to start."""
    make = maker(LAYER, "navegadores")
    shown = ", ".join(browsers)
    folder = browsers_folder(root, system)
    try:
        folders = browser_folders(root, browsers, folder)
    except ValueError as error:
        return make("error", str(error))
    missing = _missing(folders)
    if missing and check_only:
        return make("manual", f"falta {', '.join(missing)} en {folder}", RERUN)
    state = "ok"
    if missing:
        say(f"navegadores: el instalador de Playwright prepara {shown}…")
        done = system.run([*INSTALLER, "install", *browsers], root, BROWSERS_TIMEOUT)
        if done.code != 0:
            return make("error", f"el instalador de Playwright falló:\n{done.tail()}")
        missing = _missing(folders)
        if missing:
            detail = (
                f"tras el instalador de Playwright, falta {', '.join(missing)} "
                f"en {folder}"
            )
            return make("error", detail)
        state = "hecho"
    problem = system_problem(root, system, browsers)
    if problem is not None:
        return make("manual", problem, dependencies_order(browsers))
    return make(state, f"{shown}, en {folder}")


def system_problem(root: Path, system: System, browsers: Sequence[str]) -> str | None:
    """Why the system is not known to have what the browsers need; ``None``: it has.

    Runs :func:`dependencies_command` only when ``node_modules`` is what the lock
    says (it is package code), with a time limit, and without ``sudo``. Only the
    exit code counts: ``0`` is everything there. With Playwright's variable for
    skipping the validation, nothing is looked at.
    """
    if skips_validation(system):
        return None
    shown = ", ".join(browsers)
    ask = (
        "Esta orden, en la raíz del proyecto, lista lo que falta sin instalar nada "
        "(simula apt-get): revísala, instala los paquetes como administrador y "
        "repite «menairos entorno repo»"
    )
    if not dependencies_in_place(root):
        return (
            f"no se comprueba lo que necesita {shown}: node_modules no casa con "
            f"{session_install.NPM_LOCK}, y esa orden es código de sus paquetes. "
            "Repite «menairos entorno repo» para instalarlos"
        )
    done = system.run(dependencies_command(browsers), root, DEPENDENCIES_TIMEOUT)
    if done.code == 0:
        return None
    if not done.ran:
        why = (
            f"pasó el límite de {DEPENDENCIES_TIMEOUT} s"
            if done.code == TIMED_OUT
            else done.tail()
        )
        return f"no se pudo comprobar lo que necesita {shown}: {why}. {ask}"
    return (
        f"al sistema le falta lo que necesita {shown}, o no se pudo comprobar, y eso "
        "pide permisos de administrador: menairos no lo instala. Playwright dijo:\n"
        f"{done.tail()}\n{ask}"
    )


def skips_validation(system: System) -> bool:
    """Whether Playwright skips the system's validation, as it reads its variable.

    The variable, or npm's one (``npm_config_`` in lowercase) without it. ``false``
    and ``0`` count as not set: if Playwright took ``0`` as set, the step asks for
    the order of the system without need, and never gives as done a browser that
    Playwright did not validate.
    """
    names = (SKIP_VALIDATION, f"npm_config_{SKIP_VALIDATION.lower()}")
    value = next((v for name in names if (v := system.getenv(name)) is not None), None)
    return bool(value) and value not in ("false", "0")


def dependencies_command(browsers: Sequence[str]) -> list[str]:
    """What lists what the system lacks, without installing it (and no ``sudo``)."""
    return [*INSTALLER, "install-deps", "--dry-run", *browsers]


def dependencies_order(browsers: Sequence[str]) -> str:
    """:func:`dependencies_command` as the order the user reads."""
    return " ".join(dependencies_command(browsers))


def browsers_folder(root: Path, system: System) -> Path:
    """Where Playwright keeps its browsers, as it decides it on Linux.

    Its variable (``0`` is inside ``playwright-core``), or ``ms-playwright`` in the
    cache folder: ``XDG_CACHE_HOME`` or ``~/.cache``. An empty value is no value,
    and a relative one goes from the root, where the installer runs.
    """
    chosen = next(
        (value for name in BROWSERS_PATH if (value := system.getenv(name)) is not None),
        None,
    )
    if chosen == "0":
        folder = root / session_install.PLAYWRIGHT / ".local-browsers"
    elif chosen:
        folder = Path(chosen)
    else:
        cache = system.getenv("XDG_CACHE_HOME") or str(system.home() / ".cache")
        folder = Path(cache) / "ms-playwright"
    return folder if folder.is_absolute() else root / folder


def browser_folders(
    root: Path, browsers: Sequence[str], folder: Path
) -> dict[str, list[Path]]:
    """Each browser and the folders where Playwright may have put it.

    Its own one is ``<name>-<revision>`` with ``-`` as ``_``; one with a revision
    of its own for some platform is ``<name>_<platform>_special-<revision>``.
    ``browsers.json`` comes from a package: a revision or a platform that is not a
    plain name is an error, so no path leaves ``folder``.
    """
    path = root / BROWSERS_JSON
    try:
        data: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as error:
        raise ValueError(f"{BROWSERS_JSON} no se puede leer: {error}") from None
    listed: Any = data.get("browsers") if isinstance(data, dict) else None
    entries = {
        entry["name"]: entry
        for entry in (listed if isinstance(listed, list) else [])
        if isinstance(entry, dict) and isinstance(entry.get("name"), str)
    }
    found: dict[str, list[Path]] = {}
    for name in browsers:
        entry = entries.get(name)
        if entry is None:
            raise ValueError(f"{BROWSERS_JSON} no trae el navegador «{name}»")
        overrides: Any = entry.get("revisionOverrides") or {}
        if not isinstance(overrides, dict):
            raise ValueError(
                f"{BROWSERS_JSON} trae unas revisiones de «{name}» que no valen"
            )
        pairs = [(name, entry.get("revision"))]
        pairs += [(f"{name}_{p}_special", r) for p, r in overrides.items()]
        found[name] = []
        for prefix, revision in pairs:
            if not all(
                isinstance(part, str) and _SAFE.fullmatch(part) and ".." not in part
                for part in (prefix, revision)
            ):
                raise ValueError(
                    f"{BROWSERS_JSON} trae una revisión de «{name}» que no vale"
                )
            found[name].append(folder / f"{prefix.replace('-', '_')}-{revision}")
    return found


def _missing(folders: dict[str, list[Path]]) -> list[str]:
    """The browsers with no folder that has ``INSTALLATION_COMPLETE``."""
    return [
        name
        for name, places in folders.items()
        if not any((p / INSTALLED_MARK).is_file() for p in places)
    ]
