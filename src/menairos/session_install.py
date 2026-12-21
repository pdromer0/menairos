"""What is installed before a model session in GitHub Actions (hito-2.md, T-12).

A step of ``sesion.yml`` with no model and no secret runs ``menairos sesion
instalar``, outside the sandbox: the session has no network. Each language template
declares in ``[instalacion]`` its package manager, its registries and its browsers
(:class:`menairos.stacks.Install`); how each manager installs is here, so that no
template can leave the scripts of the packages on.

- **uv:** ``uv sync --frozen`` if there is a ``uv.lock``, exactly what the step ran
  in v3.1.1: a Python project does not change. A package published only as source
  still runs its build (``docs/abiertas.md``).
- **npm:** ``npm ci --ignore-scripts``, after checking ``package-lock.json``: every
  package comes from the declared registry with its ``sha512``, or from the
  repository itself. ``npm-shrinkwrap.json`` is refused, at the root and inside a
  package, because npm would read it instead of the file that was checked. npm has
  no shell and no git either: it prepares a git dependency that the lock lacks
  before comparing the files, and its ``prepare`` ignores ``--ignore-scripts``.
- **Node (T-14 of the H2, decision of Pedro):** with a ``.node-version``, npm, the
  browsers and the session use that Node. If the one in the ``PATH`` is another, in
  Actions it comes from the tool cache of the runner, with nothing downloaded: it is
  copied with ``sudo`` to the root's folder of Menairos, because Bash writes in
  ``/opt`` and a program of the ``PATH`` that the session can change would run
  outside the sandbox (T-06-D20 of the H1). ``GITHUB_PATH`` gives it to the steps
  that follow. A Node that is not in the cache stops the run.
- **Browsers:** the installer is Playwright's, so it is code of a package. It runs
  inside bubblewrap (decision of Pedro, P1): it sees the system's programs and the
  project, read-only, and writes only in an empty ``/tmp`` and in the folder where
  Playwright looks for its browsers by default. No ``sudo``, no socket of the disk
  (Docker's would be root), no inherited environment; with the network of the
  runner, to download them, and so with its ``127.0.0.1`` and its abstract sockets.
  Never ``--with-deps``, which runs ``apt-get`` as root with a list the package gives.

The project is the checkout of ``main``, also in a correction: the step goes before
the branch of the pull request exists.
"""

import json
import os
import platform
import posixpath
import re
import secrets
import shutil
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from menairos.session_place import ACTIONS_VARIABLE
from menairos.stacks import Install, Template

UV_LOCK = "uv.lock"
UV_SYNC = ("uv", "sync", "--frozen")
NPM_MANIFEST = "package.json"
NPM_LOCK = "package-lock.json"
NPM_SHRINKWRAP = "npm-shrinkwrap.json"
NPM_LOCK_VERSIONS = (2, 3)
"""The ones with ``packages``; version 1 does not say where each package is."""
NOTHING = "/usr/bin/false"
"""What npm finds as its shell and as git. Its children inherit both, and no
``.npmrc`` overrides them."""
INTEGRITY = re.compile(r"sha512-[A-Za-z0-9+/]{86}==")
"""npm reads a text that is not a hash as none, and then checks nothing."""
LOCAL_PATH = re.compile(r"[\w@+./ -]+")
"""A ``file:`` path with one reading: npm parses it as a URL, so it decodes ``%2e``,
drops tabs and expands ``~``."""
NODE_FILE = ".node-version"
NODE_REQUEST = re.compile(r"v?([0-9]+(?:\.[0-9]+){0,2})")
NODE_VERSION = re.compile(r"v?([0-9]+\.[0-9]+\.[0-9]+)")
NODE_HOME = Path("/usr/local/lib/menairos/node")
"""Root's, like the CLI (T-06-D20 of the H1), and inside ``/usr``, which is what the
installer of the browsers sees."""
TOOL_CACHE_VARIABLE = "RUNNER_TOOL_CACHE"
PATH_FILE_VARIABLE = "GITHUB_PATH"
ARCHITECTURES: Mapping[str, str] = {"x86_64": "x64", "aarch64": "arm64"}
"""The folder of each architecture in the tool cache, by ``platform.machine()``."""
PLAYWRIGHT = "node_modules/playwright-core"
BROWSERS_DIR = ".cache/ms-playwright"
"""Under ``$HOME``: Playwright's default on Linux, so the session finds them with no
change in its settings."""
SYSTEM_PATH = "/usr/local/bin:/usr/bin:/bin"
RESOLV = Path("/etc/resolv.conf")
SHOWN_MAX = 120
PROBLEMS_MAX = 5


class InstallError(Exception):
    """A template could not install; the message is in Spanish and names it."""

    def __init__(self, template: str, detail: str) -> None:
        self.template = template
        self.detail = detail
        super().__init__(f"la plantilla «{template}» no se pudo instalar: {detail}")


class _Failed(Exception):
    """Why an installation stopped, before knowing whose it is."""


def install(
    stack: Sequence[Template], root: Path, home: Path, say: Callable[[str], None]
) -> None:
    """Install what each language template declares, in order, for ``root``.

    Stops at the first one that fails, with an :class:`InstallError`.
    """
    for template in stack:
        if template.install is None:
            continue
        try:
            _MANAGERS[template.install.manager](
                template.install,
                root,
                home,
                lambda t, n=template.name: say(f"{n}: {t}"),
            )
        except _Failed as error:
            raise InstallError(template.name, str(error)) from None


# ── uv ──────────────────────────────────────────────────────────────────────


def _uv(need: Install, root: Path, home: Path, say: Callable[[str], None]) -> None:
    if not (root / UV_LOCK).is_file():
        say(f"sin {UV_LOCK}, no hay nada que instalar")
        return
    _run(UV_SYNC, root, say)


# ── npm ─────────────────────────────────────────────────────────────────────


def npm_order(registry: str) -> tuple[str, ...]:
    """``npm ci`` with no script of any package, not even a git one, and no request
    but the downloads."""
    return (
        "npm",
        "ci",
        "--ignore-scripts",
        f"--script-shell={NOTHING}",
        f"--git={NOTHING}",
        "--no-audit",
        "--no-fund",
        f"--registry=https://{registry}/",
    )


def _npm(need: Install, root: Path, home: Path, say: Callable[[str], None]) -> None:
    if not _check_npm(need, root):
        say(f"sin {NPM_MANIFEST}, no hay nada que instalar")
        return
    [registry] = need.registries
    _node(root, say)
    _run(npm_order(registry), root, say)
    if need.browsers:
        _browsers(need.browsers, root, home, say)


def npm_problem(need: Install, root: Path) -> str | None:
    """Why ``npm ci`` would not install only what was checked in ``root``, or ``None``.

    The checks that Actions runs before installing; ``menairos entorno`` runs
    them before its local ``npm ci`` (T-19 of the H2). Without a manifest and a
    lock there is nothing to check, and that is a problem too: in the repo
    layer the template has already written them.
    """
    try:
        if not _check_npm(need, root):
            return f"faltan {NPM_MANIFEST} y {NPM_LOCK}"
    except _Failed as error:
        return str(error)
    return None


def _check_npm(need: Install, root: Path) -> bool:
    """Check the project before ``npm ci``; ``False`` if it has nothing to install."""
    if _present(root / NPM_SHRINKWRAP):
        raise _Failed(
            f"hay un {NPM_SHRINKWRAP}, y npm lo usaría en lugar de {NPM_LOCK}, que es "
            "el que se comprueba"
        )
    manifest, lock = _present(root / NPM_MANIFEST), _present(root / NPM_LOCK)
    if not manifest and not lock:
        return False
    if not manifest or not lock:
        raise _Failed(f"falta {NPM_LOCK if manifest else NPM_MANIFEST}")
    [registry] = need.registries
    packages = _packages(root / NPM_LOCK)
    problems = lock_problems(packages, registry)
    if problems:
        more = len(problems) - PROBLEMS_MAX
        raise _Failed(
            f"{NPM_LOCK} no vale: "
            + "; ".join(problems[:PROBLEMS_MAX])
            + (f"; y {more} más" if more > 0 else "")
        )
    if need.browsers and PLAYWRIGHT not in packages:
        raise _Failed(
            "declara navegadores y playwright-core no está en la raíz de "
            f"node_modules según {NPM_LOCK}: añade @playwright/test al proyecto"
        )
    return True


def _present(path: Path) -> bool:
    """Whether something has that name, a broken link included."""
    return os.path.lexists(path)


def _packages(lock: Path) -> dict[str, Any]:
    """``packages`` of ``package-lock.json``; :class:`_Failed` if it is not one."""
    try:
        data: Any = json.loads(lock.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError) as error:
        raise _Failed(f"{NPM_LOCK} no se puede leer: {error}") from None
    version: Any = data.get("lockfileVersion") if isinstance(data, dict) else None
    packages: Any = data.get("packages") if isinstance(data, dict) else None
    if type(version) is not int or version not in NPM_LOCK_VERSIONS:
        raise _Failed(
            f"{NPM_LOCK} tiene que ser de la versión 2 o 3 (lockfileVersion); vuelve a "
            "generarlo con una versión de npm con soporte"
        )
    if not isinstance(packages, dict) or not all(
        isinstance(entry, dict) for entry in packages.values()
    ):
        raise _Failed(f"{NPM_LOCK} no tiene la tabla packages")
    return packages


def lock_problems(
    packages: Mapping[str, Mapping[str, Any]], registry: str
) -> list[str]:
    """What would not come from ``registry`` or from inside the repository.

    ``packages`` is the table of ``package-lock.json``: the root is ``""``, a
    dependency is under some ``node_modules/`` and anything else is a folder of the
    repository (a workspace). A package inside the tarball of another one
    (``inBundle``) has no ``resolved`` of its own; npm ignores that mark when nobody
    bundles it, so some package around it has to.
    """
    problems: list[str] = []
    for name, entry in packages.items():
        reason = (
            _entry_problem(name, entry, f"https://{registry}/", packages)
            if name
            else None
        )
        if reason is not None:
            problems.append(f"{_show(name)}, {reason}")
    return problems


def _entry_problem(
    name: str,
    entry: Mapping[str, Any],
    origin: str,
    packages: Mapping[str, Mapping[str, Any]],
) -> str | None:
    resolved = entry.get("resolved")
    if _outside(name):
        return "está fuera del repo"
    if resolved is not None and not isinstance(resolved, str):
        return "tiene un resolved que no es un texto"
    if entry.get("hasShrinkwrap"):
        return f"trae su propio {NPM_SHRINKWRAP}, que no se puede comprobar antes"
    if entry.get("link"):
        if resolved is None or _outside(resolved):
            return "enlaza fuera del repo"
        return None
    if resolved is None:
        dependency = "node_modules" in name.split("/")
        if dependency and not (entry.get("inBundle") and _bundled(name, packages)):
            return "no dice de dónde sale (resolved)"
        return None
    if resolved.startswith("file:"):
        path = resolved.removeprefix("file:")
        if LOCAL_PATH.fullmatch(path) is None:
            return f"tiene una ruta con caracteres que no valen: {_show(resolved)}"
        if _outside(path):
            return f"sale de fuera del repo: {_show(resolved)}"
    elif not resolved.startswith(origin):
        return f"no sale de {origin}: {_show(resolved)}"
    integrity = entry.get("integrity")
    if not isinstance(integrity, str) or INTEGRITY.fullmatch(integrity) is None:
        return "no lleva su huella sha512 (integrity)"
    return None


def _bundled(name: str, packages: Mapping[str, Mapping[str, Any]]) -> bool:
    """Whether some package around ``name`` carries others in its own tarball."""
    while "/node_modules/" in name:
        name = name.rpartition("/node_modules/")[0]
        around = packages.get(name, {})
        if around.get("bundleDependencies") and around.get("resolved"):
            return True
    return False


def _outside(path: str) -> bool:
    """Whether a path of the lock leaves the repository, once normalised."""
    clean = posixpath.normpath(path)
    return clean.startswith("/") or clean == ".." or clean.startswith("../")


# ── Node ────────────────────────────────────────────────────────────────────


def _node(root: Path, say: Callable[[str], None]) -> None:
    """Put the Node of ``.node-version`` in the ``PATH``; nothing without that file."""
    wanted = _requested_node(root / NODE_FILE)
    if wanted is None:
        return
    current = _node_version()
    if current is not None and _is(current, wanted):
        return
    asked = f"{NODE_FILE} pide Node {wanted}"
    here = f"el del PATH es {current}" if current else "no hay ninguno en el PATH"
    if os.environ.get(ACTIONS_VARIABLE) != "true":
        raise _Failed(f"{asked} y {here}")
    cached = _cached_nodes()
    fitting = [version for version in cached if _is(version, wanted)]
    if not fitting:
        listed = ", ".join(sorted(cached, key=_numbers)) or "ninguno"
        raise _Failed(f"{asked}, {here} y el runner no lo guarda; guarda {listed}")
    version = max(fitting, key=_numbers)
    for order in node_copy(cached[version], NODE_HOME):
        _run(order, root, say)
    programs = str(NODE_HOME / "bin")
    path_file = os.environ.get(PATH_FILE_VARIABLE)
    if not path_file:
        raise _Failed(f"falta {PATH_FILE_VARIABLE}: la sesión no vería Node {version}")
    os.environ["PATH"] = os.pathsep.join(
        part for part in (programs, os.environ.get("PATH", "")) if part
    )
    found = _node_version()
    if found != version:
        raise _Failed(f"se copió Node {version} y el PATH da {found or 'ninguno'}")
    try:
        with open(path_file, "a", encoding="utf-8") as lines:
            lines.write(f"{programs}\n")
    except OSError as error:
        raise _Failed(
            f"no se puede escribir {PATH_FILE_VARIABLE}: {error.strerror}"
        ) from None
    say(f"Node {version}, de la caché del runner, en {NODE_HOME}")


def node_copy(source: Path, target: Path) -> tuple[tuple[str, ...], ...]:
    """The orders that leave in ``target`` a copy of ``source`` that only root writes.

    ``cp`` runs as root and keeps the modes and the links, never the owner.
    """
    return (
        ("sudo", "install", "-d", "-m", "755", str(target)),
        ("sudo", "cp", "-R", "--preserve=mode,links", f"{source}/.", str(target)),
        ("sudo", "chmod", "-R", "go-w", str(target)),
    )


def node_request(root: Path) -> tuple[str | None, str | None]:
    """The Node that ``.node-version`` of ``root`` asks for, and the problem, if any.

    ``(None, None)`` without the file. ``menairos entorno`` reads it the same way
    as the session (T-19 of the H2).
    """
    try:
        return _requested_node(root / NODE_FILE), None
    except _Failed as error:
        return None, str(error)


def node_fits(version: str, wanted: str) -> bool:
    """Whether a ``node --version`` (``v26.13.1``) is the Node ``wanted`` (``26``)."""
    match = NODE_VERSION.fullmatch(version.strip())
    return match is not None and _is(match[1], wanted)


def _requested_node(path: Path) -> str | None:
    """The version ``.node-version`` asks for, or ``None`` if there is no such file."""
    if not _present(path):
        return None
    try:
        text = path.read_text(encoding="utf-8-sig").strip()
    except (OSError, ValueError) as error:
        raise _Failed(f"{NODE_FILE} no se puede leer: {error}") from None
    match = NODE_REQUEST.fullmatch(text)
    if match is None:
        raise _Failed(
            f"{NODE_FILE} tiene que ser un número de versión (26 o 26.13.1), y dice "
            + _show(text)
        )
    return match[1]


def _node_version() -> str | None:
    """The version of the ``node`` of the ``PATH``; ``None`` if none answers."""
    try:
        done = subprocess.run(
            ("node", "--version"),
            capture_output=True,
            text=True,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except OSError:
        return None
    match = NODE_VERSION.fullmatch(done.stdout.strip())
    return match[1] if match is not None and done.returncode == 0 else None


def _cached_nodes() -> dict[str, Path]:
    """Each complete Node of the tool cache of the runner and its folder."""
    cache = os.environ.get(TOOL_CACHE_VARIABLE)
    machine = ARCHITECTURES.get(platform.machine())
    if not cache or machine is None:
        return {}
    return {
        folder.name: folder / machine
        for folder in (Path(cache) / "node").glob("*")
        if NODE_VERSION.fullmatch(folder.name)
        and (folder / f"{machine}.complete").is_file()
        and (folder / machine / "bin" / "node").is_file()
    }


def _numbers(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def _is(version: str, wanted: str) -> bool:
    """Whether ``version`` is one of the ``wanted``: ``26`` takes any 26."""
    parts = _numbers(wanted)
    return _numbers(version)[: len(parts)] == parts


# ── Browsers ────────────────────────────────────────────────────────────────


def _browsers(
    browsers: Sequence[str], root: Path, home: Path, say: Callable[[str], None]
) -> None:
    found = shutil.which("node")
    if found is None:
        raise _Failed("falta el programa node")
    node = Path(found).resolve()
    if not node.is_relative_to("/usr"):
        raise _Failed(
            f"node está en «{node}», y el instalador de los navegadores solo ve los "
            "programas de /usr"
        )
    folder = home / BROWSERS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    installer = (str(node), f"{PLAYWRIGHT}/cli.js", "install", *browsers)
    _run((*confined(root, folder, RESOLV.resolve()), *installer), root, say)


def confined(root: Path, writable: Path, resolv: Path) -> tuple[str, ...]:
    """The ``bwrap`` order that runs code of a package with nothing at hand.

    Only what is listed exists inside: the system's programs and ``/etc``, the file
    of the DNS (a link into ``/run`` or elsewhere) and the project, read-only, and
    ``writable``. Neither ``/run`` nor ``/var``: a Unix socket works through a
    read-only mount. The empty folders go first, so that they hide nothing.
    """
    base, target = str(root.resolve()), str(writable.resolve())
    return (
        "bwrap",
        "--unshare-all",
        "--share-net",
        "--die-with-parent",
        "--new-session",
        "--clearenv",
        *("--tmpfs", "/tmp"),
        *("--tmpfs", "/run"),
        *("--proc", "/proc"),
        *("--dev", "/dev"),
        *("--ro-bind", "/usr", "/usr"),
        *("--symlink", "usr/bin", "/bin"),
        *("--symlink", "usr/sbin", "/sbin"),
        *("--symlink", "usr/lib", "/lib"),
        *("--symlink", "usr/lib64", "/lib64"),
        *("--ro-bind", "/etc", "/etc"),
        *(
            ()
            if resolv.is_relative_to("/etc")
            else ("--ro-bind-try", str(resolv), str(resolv))
        ),
        *("--ro-bind", base, base),
        *("--bind", target, target),
        *("--setenv", "PATH", SYSTEM_PATH),
        *("--setenv", "HOME", "/tmp"),
        *("--setenv", "PLAYWRIGHT_BROWSERS_PATH", target),
        *("--chdir", base),
        "--",
    )


# ── Running ─────────────────────────────────────────────────────────────────


def _run(order: Sequence[str], root: Path, say: Callable[[str], None]) -> None:
    """Run ``order`` in ``root`` with this process's environment and output.

    In Actions, the runner obeys no ``::`` line of that output.
    """
    say(" ".join(order))
    in_actions = os.environ.get(ACTIONS_VARIABLE) == "true"
    token = secrets.token_hex(16)
    if in_actions:
        print(f"::stop-commands::{token}", flush=True)
    try:
        done = subprocess.run(order, cwd=root, check=False, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise _Failed(f"falta el programa {order[0]}") from None
    except OSError as error:
        raise _Failed(f"no se puede ejecutar {order[0]}: {error.strerror}") from None
    finally:
        if in_actions:
            print(f"::{token}::", flush=True)
    if done.returncode != 0:
        shown = " ".join(order)
        if order[0] == "bwrap":
            shown = " ".join(order[order.index("--") + 1 :])
        raise _Failed(f"«{shown}» salió con {done.returncode}")


def _show(text: str) -> str:
    """A text of the lock in one line, short and without control characters."""
    clean = "".join(c if c.isprintable() else "?" for c in text)
    return f"«{clean[:SHOWN_MAX]}…»" if len(clean) > SHOWN_MAX else f"«{clean}»"


_MANAGERS: Mapping[
    str, Callable[[Install, Path, Path, Callable[[str], None]], None]
] = {"uv": _uv, "npm": _npm}
