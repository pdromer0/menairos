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
  package comes from the declared registry with its ``integrity``, or from the
  repository itself. ``npm-shrinkwrap.json`` is refused, because npm would read it
  instead of the file that was checked.
- **Browsers:** the installer is Playwright's, so it is code of a package. It runs
  inside bubblewrap (decision of Pedro, P1): it sees the system's programs and the
  project, read-only, and writes only in an empty ``/tmp`` and in the folder where
  Playwright looks for its browsers by default. No ``sudo``, no Unix socket (Docker's
  would be root), no inherited environment; with network, to download them. Never
  ``--with-deps``, which runs ``apt-get`` as root with a list the package gives.

The project is the checkout of ``main``, also in a correction: the step goes before
the branch of the pull request exists.
"""

import json
import os
import posixpath
import shutil
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from menairos.stacks import Install, Template

UV_LOCK = "uv.lock"
UV_SYNC = ("uv", "sync", "--frozen")
NPM_MANIFEST = "package.json"
NPM_LOCK = "package-lock.json"
NPM_SHRINKWRAP = "npm-shrinkwrap.json"
NPM_LOCK_VERSIONS = (2, 3)
"""The ones with ``packages``; version 1 does not say where each package is."""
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
    """``npm ci`` with no script of any package and no request but the downloads."""
    return (
        "npm",
        "ci",
        "--ignore-scripts",
        "--no-audit",
        "--no-fund",
        f"--registry=https://{registry}/",
    )


def _npm(need: Install, root: Path, home: Path, say: Callable[[str], None]) -> None:
    if _present(root / NPM_SHRINKWRAP):
        raise _Failed(
            f"hay un {NPM_SHRINKWRAP}, y npm lo usaría en lugar de {NPM_LOCK}, que es "
            "el que se comprueba"
        )
    manifest, lock = _present(root / NPM_MANIFEST), _present(root / NPM_LOCK)
    if not manifest and not lock:
        say(f"sin {NPM_MANIFEST}, no hay nada que instalar")
        return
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
    _run(npm_order(registry), root, say)
    if need.browsers:
        _browsers(need.browsers, root, home, say)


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
    (``inBundle``) has no ``resolved`` of its own.
    """
    problems: list[str] = []
    for name, entry in packages.items():
        reason = _entry_problem(name, entry, f"https://{registry}/") if name else None
        if reason is not None:
            problems.append(f"{_show(name)}, {reason}")
    return problems


def _entry_problem(name: str, entry: Mapping[str, Any], origin: str) -> str | None:
    resolved = entry.get("resolved")
    if _outside(name):
        return "está fuera del repo"
    if resolved is not None and not isinstance(resolved, str):
        return "tiene un resolved que no es un texto"
    if entry.get("link"):
        if resolved is None or _outside(resolved):
            return "enlaza fuera del repo"
        return None
    if resolved is None:
        dependency = "node_modules" in name.split("/")
        if dependency and not entry.get("inBundle"):
            return "no dice de dónde sale (resolved)"
        return None
    if resolved.startswith("file:"):
        if _outside(resolved.removeprefix("file:")):
            return f"sale de fuera del repo: {_show(resolved)}"
    elif not resolved.startswith(origin):
        return f"no sale de {origin}: {_show(resolved)}"
    if not entry.get("integrity"):
        return "no lleva su huella (integrity)"
    return None


def _outside(path: str) -> bool:
    """Whether a path of the lock leaves the repository, once normalised."""
    clean = posixpath.normpath(path)
    return clean.startswith("/") or clean == ".." or clean.startswith("../")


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
    """Run ``order`` in ``root`` with this process's environment and output."""
    say(" ".join(order))
    try:
        done = subprocess.run(order, cwd=root, check=False, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise _Failed(f"falta el programa {order[0]}") from None
    except OSError as error:
        raise _Failed(f"no se puede ejecutar {order[0]}: {error.strerror}") from None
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
