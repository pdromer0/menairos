"""Doble del sistema para ``menairos entorno`` y la barrera que aparta el real.

- ``FakeSystem``: una máquina en memoria con la forma de
  ``menairos.environment.core.System``. Tiene programas con su salida de
  ``--version``, respuestas por argv (fijas o con un efecto, como crear
  ``uv.lock``), ``realpath`` falsos para fingir rutas como ``/mnt/c`` y su
  propio ``home``. Anota cada llamada y, ante un argv que no conoce, lanza
  ``UnknownCommand``. ``git`` es el de verdad, pero con una configuración
  propia (sin la de la máquina) y sin red (``GIT_ALLOW_PROTOCOL=file``). Un
  ``push`` lanza ``ForbiddenPush``, salvo que el test lo permita con
  ``allow_push``: entonces, y solo a la URL esperada, va a un repo ``--bare``.
- ``RealSystemCall``: lo lanza la fixture autouse de ``conftest.py`` si un test
  llega al sistema real.
- ``preparado``: un doble con todo lo de base + python-uv ya instalado y en
  orden, con los efectos de ``uv sync`` y ``pre-commit install``; y, para
  typescript-node (T-19), Node 26, npm, ``npm ci`` y el instalador de Playwright,
  que dejan en disco lo que dejarían los de verdad. Las variables de entorno son
  las de ``environ``, nunca las de la máquina: ningún test escribe en su caché.
"""

import json
import os
import shutil
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from menairos import github
from menairos.environment import web
from menairos.environment.core import Result
from menairos.session_install import npm_order

Effect = Callable[[Path | None], Result]

# Lo que escribe en la carpeta del proyecto cada orden que actúa.
ACTING = (
    ("git", "init"),
    ("git", "add"),
    ("git", "commit"),
    ("git", "symbolic-ref", "HEAD"),
    ("git", "remote", "add"),
    ("git", "worktree"),
    ("git", "push"),
    ("uv", "sync"),
    ("uv", "lock"),
    ("uv", "python", "install"),
    ("uv", "run", "--frozen", "pre-commit", "install"),
    ("npm", "ci"),
    ("node", "node_modules/playwright-core/cli.js", "install"),
    ("pre-commit", "install"),
    ("sudo",),
)


class RealSystemCall(AssertionError):
    """Un test llegó al sistema real de ``menairos entorno``."""


PUSH = (
    "git",
    "push",
    "--no-follow-tags",
    "--recurse-submodules=no",
    "-u",
    "origin",
    "refs/heads/main:refs/heads/main",
)


class UnknownCommand(AssertionError):
    """El código probado lanzó un programa que el doble no conoce."""


class ForbiddenPush(AssertionError):
    """El código probado intentó un ``git push`` que el test no permite."""


def without_options(argv: Sequence[str]) -> tuple[str, ...]:
    """``argv`` de git sin sus ``-c clave=valor`` del principio."""
    words = list(argv)
    while words[:1] == ["git"] and words[1:2] == ["-c"]:
        del words[1:3]
    return tuple(words)


def acts(argv: Sequence[str]) -> bool:
    """Si ``argv`` es una de las órdenes que escriben (``uv sync --check`` no)."""
    if "--check" in argv:
        return False
    words = without_options(argv)
    return any(words[: len(prefix)] == prefix for prefix in ACTING)


@dataclass
class FakeSystem:
    """Una máquina falsa; ``calls`` guarda cada argv con su carpeta."""

    home_dir: Path
    git_config: Path
    is_wsl: bool = False
    programs: dict[str, str] = field(default_factory=dict[str, str])
    answers: dict[tuple[str, ...], Effect] = field(
        default_factory=dict[tuple[str, ...], Effect]
    )
    fake_paths: dict[Path, Path] = field(default_factory=dict[Path, Path])
    calls: list[tuple[tuple[str, ...], Path | None]] = field(
        default_factory=list[tuple[tuple[str, ...], Path | None]]
    )
    envs: list[Mapping[str, str] | None] = field(
        default_factory=list[Mapping[str, str] | None]
    )
    push_url: str | None = None
    push_bare: Path | None = None
    push_effect: Callable[[], None] | None = None
    environ: dict[str, str] = field(default_factory=dict[str, str])

    # ── Preparación ──

    def allow_push(self, url: str, bare: Path, effect: Callable[[], None]) -> None:
        """Permite el push de ``main`` a ``url``, que en realidad va a ``bare``.

        ``effect`` es lo que cambia en GitHub cuando el push sale bien.
        """
        if not bare.exists():
            subprocess.run(
                ["git", "init", "-q", "--bare", "-b", "main", str(bare)],
                env=self.git_env(),
                check=True,
            )
        self.push_url, self.push_bare, self.push_effect = url, bare, effect

    def install(self, name: str, version: str | None = None) -> None:
        """Pone ``name`` en el PATH; ``version`` es la salida de ``--version``."""
        self.programs[name] = f"/usr/bin/{name}"
        if version is not None:
            self.answer([name, "--version"], out=version + "\n")

    def remove(self, name: str) -> None:
        self.programs.pop(name, None)

    def answer(
        self,
        argv: Sequence[str],
        code: int = 0,
        out: str = "",
        err: str = "",
        effect: Callable[[Path | None], None] | None = None,
    ) -> None:
        """Lo que da ``argv``; ``effect`` se ejecuta antes, con la carpeta."""

        def respond(cwd: Path | None) -> Result:
            if effect is not None:
                effect(cwd)
            return Result(code, out, err)

        self.answers[tuple(argv)] = respond

    def respond(self, argv: Sequence[str], effect: Effect) -> None:
        """``argv`` da lo que devuelva ``effect`` en cada llamada."""
        self.answers[tuple(argv)] = effect

    # ── El protocolo System ──

    def which(self, program: str) -> str | None:
        return self.programs.get(program)

    def run(
        self,
        argv: Sequence[str],
        cwd: Path | None = None,
        timeout: float = 120,
        env: Mapping[str, str] | None = None,
    ) -> Result:
        words = tuple(argv)
        self.calls.append((words, cwd))
        self.envs.append(env)
        if words[0] not in self.programs:
            return Result(127, "", f"no se encuentra «{words[0]}»", ran=False)
        if words[0] == "git":
            return self._git(words, cwd, timeout, env)
        if words not in self.answers:
            raise UnknownCommand(f"el doble no conoce «{' '.join(words)}»")
        return self.answers[words](cwd)

    def resolve(self, path: Path) -> Path:
        real = Path(os.path.realpath(path))
        for fake, shown in self.fake_paths.items():
            if real == fake or real.is_relative_to(fake):
                return shown / real.relative_to(fake)
        return real

    def home(self) -> Path:
        return self.home_dir

    def wsl(self) -> bool:
        return self.is_wsl

    def getenv(self, name: str) -> str | None:
        """Solo las variables de ``environ``: nunca las de la máquina."""
        return self.environ.get(name)

    # ── Ayudas ──

    def _git(
        self,
        words: tuple[str, ...],
        cwd: Path | None,
        timeout: float,
        extra: Mapping[str, str] | None = None,
    ) -> Result:
        command = without_options(words)
        if words in self.answers:
            return self.answers[words](cwd)
        if command in self.answers:
            return self.answers[command](cwd)
        if "push" in command and "get-url" not in command:
            return self._push(words, cwd, timeout)
        done = subprocess.run(
            list(words),
            cwd=cwd,
            env=self.git_env() | dict(extra or {}),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return Result(done.returncode, done.stdout, done.stderr)

    def _push(self, words: tuple[str, ...], cwd: Path | None, timeout: float) -> Result:
        """El push permitido: la orden y la URL exactas, y solo al ``--bare``."""
        if self.push_bare is None or without_options(words) != PUSH:
            raise ForbiddenPush(f"git push en un test: {' '.join(words)}")
        urls = subprocess.run(
            ["git", "remote", "get-url", "--push", "--all", "origin"],
            cwd=cwd,
            env=self.git_env(),
            capture_output=True,
            text=True,
            check=False,
        ).stdout.split()
        if urls != [self.push_url]:
            raise ForbiddenPush(f"git push a {urls} y no a {self.push_url}")
        redirect = ("-c", f"remote.origin.pushurl={self.push_bare}")
        done = subprocess.run(
            ["git", *redirect, *PUSH[1:]],
            cwd=cwd,
            env=self.git_env(),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if done.returncode == 0 and self.push_effect is not None:
            self.push_effect()
        return Result(done.returncode, done.stdout, done.stderr)

    def git_env(self) -> dict[str, str]:
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("GIT_") and key != "VIRTUAL_ENV"
        }
        env |= {
            "GIT_CONFIG_GLOBAL": str(self.git_config),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_ALLOW_PROTOCOL": "file",
            "GIT_TERMINAL_PROMPT": "0",
        }
        return env

    def acting_calls(self) -> list[tuple[str, ...]]:
        """Las llamadas que escriben algo."""
        return [argv for argv, _ in self.calls if acts(argv)]


HOOK = """#!/bin/sh
# File generated by pre-commit: https://pre-commit.com
exit 0
"""


def preparado(tmp: Path, *, wsl: bool = False) -> FakeSystem:
    """Un doble con base + python-uv en orden (las versiones son las mínimas)."""
    home = tmp / "casa"
    (home / "proyectos").mkdir(parents=True, exist_ok=True)
    config = tmp / "gitconfig"
    config.write_text(
        "[user]\n\tname = Prueba\n\temail = prueba@example.invalid\n"
        "[init]\n\tdefaultBranch = master\n",
        encoding="utf-8",
    )
    system = FakeSystem(home, config, wsl)
    system.install("git", "git version 2.43.0")
    system.install(github.PROGRAM, "gh version 2.103.3 (2026-10-26)")
    system.install("claude", "2.1.326 (Claude Code)")
    system.install("uv", "uv 0.13.10 (x86_64-unknown-linux-gnu)")
    system.install("codex", "codex-cli 0.166.0")
    system.answer(github.AUTH_STATUS)
    system.answer(["uv", "python", "find", "--no-project", "3.14"], out="/py/3.14\n")
    entorno_uv(system)
    entorno_web(system)
    return system


def entorno_uv(system: FakeSystem) -> None:
    """``uv sync`` crea ``uv.lock`` y ``.venv``; ``--check`` mira si están."""

    def synced(cwd: Path | None) -> bool:
        assert cwd is not None
        return (cwd / "uv.lock").is_file() and (cwd / ".venv").is_dir()

    def check(cwd: Path | None) -> Result:
        return Result(0 if synced(cwd) else 1)

    def sync(cwd: Path | None) -> Result:
        assert cwd is not None
        if not (cwd / "uv.lock").exists():
            (cwd / "uv.lock").write_text("version = 1\n", encoding="utf-8")
        (cwd / ".venv").mkdir(exist_ok=True)
        return Result(0)

    def install_hook(cwd: Path | None) -> Result:
        assert cwd is not None
        hook = cwd / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text(HOOK, encoding="utf-8")
        hook.chmod(0o755)
        return Result(0, "pre-commit installed at .git/hooks/pre-commit\n")

    system.respond(["uv", "sync", "--check"], check)
    system.respond(["pre-commit", "install"], install_hook)
    system.respond(["uv", "sync", "--check", "--locked"], check)
    system.respond(["uv", "sync"], sync)
    system.respond(["uv", "sync", "--locked"], sync)
    system.answer(["uv", "lock", "--check"])
    system.respond(["uv", "run", "--frozen", "pre-commit", "install"], install_hook)


REVISION = "1200"
"""La revisión del navegador en el ``browsers.json`` de mentira."""
NAVEGADOR = "chromium-headless-shell"


def browsers_json(revisiones: Mapping[str, object] | None = None) -> str:
    """El ``browsers.json`` de un ``playwright-core`` de mentira."""
    navegadores = [
        {"name": "chromium", "revision": REVISION},
        {"name": NAVEGADOR, "revision": REVISION, **(revisiones or {})},
        {"name": "firefox", "revision": "1500"},
    ]
    return json.dumps({"comment": "de mentira", "browsers": navegadores})


def npm_ci(cwd: Path | None) -> Result:
    """Lo que deja ``npm ci``: el bloqueo oculto sin la raíz ni las opcionales.

    Y, si el bloqueo trae ``playwright-core``, su ``browsers.json``.
    """
    assert cwd is not None
    paquetes = json.loads((cwd / "package-lock.json").read_text("utf-8"))["packages"]
    instalados = {
        nombre: entrada
        for nombre, entrada in paquetes.items()
        if nombre and not entrada.get("optional")
    }
    modulos = cwd / "node_modules"
    shutil.rmtree(modulos, ignore_errors=True)
    if not instalados:
        return Result(0)
    modulos.mkdir()
    oculto = {"name": "web", "lockfileVersion": 3, "packages": instalados}
    (modulos / ".package-lock.json").write_text(json.dumps(oculto), "utf-8")
    for nombre in instalados:
        (cwd / nombre).mkdir(parents=True, exist_ok=True)
        (cwd / nombre / "package.json").write_text("{}", "utf-8")
    if "node_modules/playwright-core" in instalados:
        nucleo = modulos / "playwright-core"
        (nucleo / "browsers.json").write_text(browsers_json(), "utf-8")
    return Result(0)


def instalar_navegador(system: FakeSystem, *, deja: bool = True) -> Effect:
    """El instalador de Playwright: deja su marca donde la busca menairos.

    Sin ``deja``, sale con 0 sin instalar nada. Lo que el sistema tiene para el
    navegador no lo dice el instalador, sino ``install-deps --dry-run``
    (:data:`DEPENDENCIAS`).
    """

    def efecto(cwd: Path | None) -> Result:
        assert cwd is not None
        if deja:
            carpeta = web.browsers_folder(cwd, system)
            sitio = web.browser_folders(cwd, [NAVEGADOR], carpeta)[NAVEGADOR][0]
            sitio.mkdir(parents=True, exist_ok=True)
            (sitio / web.INSTALLED_MARK).write_text("", "utf-8")
        return Result(0, "", "")

    return efecto


INSTALADOR = [*web.INSTALLER, "install", NAVEGADOR]
DEPENDENCIAS = [*web.INSTALLER, "install-deps", "--dry-run", NAVEGADOR]
TODO_PRESENTE = "All system dependencies are installed.\n"
FALTA_ALGO = "Missing system dependencies (2):\n  libuno\n  libdos\n"


def entorno_web(system: FakeSystem) -> None:
    """Node 26, npm, el instalador de Playwright y el pre-commit de uv tool."""
    system.install("node", "v26.15.1")
    system.install("npm", "11.6.2")
    system.install("pre-commit", "pre-commit 4.7.0")
    system.respond(list(npm_order("registry.npmjs.org")), npm_ci)
    system.respond(INSTALADOR, instalar_navegador(system))
    system.answer(DEPENDENCIAS, out=TODO_PRESENTE)
