"""Fixtures comunes de los tests.

- ``_sin_codex_real`` (autouse): un ``codex`` falso, primero en el ``PATH``, sale
  con 97 sin llamar a nada: ningún test envía documentos a OpenAI.
- ``_sin_github_real`` (autouse): ningún test puede lanzar ``gh``. En el proceso
  de pytest, ``subprocess.Popen`` lo rechaza con ``RealGitHubCall``; en los
  procesos hijos y en ``os.system``, un ``gh`` falso, primero en el ``PATH``,
  sale con 97 sin llamar a nada.
- ``doble_github``: un ``FakeGitHub`` conectado a ``menairos.github``. Cualquier
  ``GitHub()`` creado en el test lo usa como transporte, y las esperas entre
  reintentos se anotan en ``doble_github.sleeps`` sin esperar. El tope se cambia
  con ``doble_github.limit``.
- ``doble_ajustes``: un ``FakeSettingsGitHub`` (el repo y sus ajustes), conectado
  igual que ``doble_github``.
- ``_sin_sistema_real`` (autouse): ``menairos entorno`` no puede usar la máquina
  real; ``default_system`` lanza ``RealSystemCall``.
- ``externa`` (marcador, T-20): las pruebas externas de ``tests/demo/test_h1_*.py``
  se saltan salvo con ``MENAIROS_PRUEBAS_EXTERNAS=1`` y, solo a ellas, se les quitan
  las barreras de ``gh`` y de la máquina real.
- ``contra_la_demo`` (marcador, T-21 del H2): las comprobaciones de
  ``tests/demo/test_h2_*.py`` contra ``menairos-demo-h2`` solo corren con la opción
  ``--contra-la-demo``; un token o una variable no bastan. Solo a ellas se les quitan
  las barreras de ``gh`` y de la máquina real.
- ``node`` (marcador, T-14 del H2): las pruebas que necesitan Node y la red se saltan
  salvo con ``MENAIROS_PRUEBAS_NODE=1``: la N3 pasa en una máquina sin ellos.
- ``_sesion_local`` (autouse): sin ``CLAUDE_CODE_REMOTE`` ni ``GITHUB_ACTIONS``, los
  tests pasan igual en una sesión en la nube y en la CI de Actions.
- ``doble_sistema``: un ``FakeSystem`` con base + python-uv en orden, que
  ``menairos entorno`` usa cuando no se le pasa un sistema.
"""

import os
import subprocess
from pathlib import Path

import pytest
from doble_ajustes import FakeSettingsGitHub
from doble_github import FakeGitHub, GuardedPopen
from doble_sistema import FakeSystem, RealSystemCall, preparado

from menairos import github
from menairos.environment import core
from menairos.session_place import ACTIONS_VARIABLE, CLOUD_VARIABLE

EXTERNAS = "MENAIROS_PRUEBAS_EXTERNAS"
"""Con ``1``, las pruebas marcadas ``externa`` se ejecutan (con GitHub real)."""
CON_NODE = "MENAIROS_PRUEBAS_NODE"
"""Con ``1``, las pruebas marcadas ``node`` se ejecutan (con Node y la red)."""
A_MANO = {
    "externa": (EXTERNAS, "prueba externa: se lanza con {}=1 y sus credenciales"),
    "node": (CON_NODE, "prueba con Node: se lanza con {}=1, Node 26 y red"),
}


CONTRA_LA_DEMO = "--contra-la-demo"
"""La opción que lanza las comprobaciones contra la demo del H2 y escribe sus actas."""


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        CONTRA_LA_DEMO,
        action="store_true",
        default=False,
        help="comprueba tests/demo/test_h2_*.py contra la demo del H2",
    )


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Salta ``externa`` y ``node`` sin su variable, y ``contra_la_demo`` sin opción."""
    if not config.getoption(CONTRA_LA_DEMO):
        saltar = pytest.mark.skip(
            reason=f"contra la demo: se lanza con {CONTRA_LA_DEMO}"
        )
        for item in items:
            if item.get_closest_marker("contra_la_demo"):
                item.add_marker(saltar)
    for marca, (variable, motivo) in A_MANO.items():
        if os.environ.get(variable) == "1":
            continue
        saltar = pytest.mark.skip(reason=motivo.format(variable))
        for item in items:
            if item.get_closest_marker(marca):
                item.add_marker(saltar)


def _es_externa(request: pytest.FixtureRequest) -> bool:
    return any(
        request.node.get_closest_marker(marca) is not None
        for marca in ("externa", "contra_la_demo")
    )


@pytest.fixture(autouse=True)
def _sesion_local(monkeypatch: pytest.MonkeyPatch) -> None:
    """Los tests pasan igual en una sesión en la nube y en Actions."""
    monkeypatch.delenv(CLOUD_VARIABLE, raising=False)
    monkeypatch.delenv(ACTIONS_VARIABLE, raising=False)


GH_FALSO = """#!/bin/sh
echo "gh bloqueado en los tests: usa la fixture doble_github" >&2
exit 97
"""


@pytest.fixture(scope="session")
def _carpeta_gh_falso(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Carpeta con un ``gh`` falso que sale con 97."""
    carpeta = tmp_path_factory.mktemp("gh-falso")
    gh = carpeta / "gh"
    gh.write_text(GH_FALSO, encoding="utf-8")
    gh.chmod(0o755)
    return carpeta


CODEX_FALSO = """#!/bin/sh
echo "codex bloqueado en los tests: usa el doble de tests/doble_codex.py" >&2
exit 97
"""


@pytest.fixture(scope="session")
def _carpeta_codex_falso(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Carpeta con un ``codex`` falso que sale con 97."""
    carpeta = tmp_path_factory.mktemp("codex-falso")
    codex = carpeta / "codex"
    codex.write_text(CODEX_FALSO, encoding="utf-8")
    codex.chmod(0o755)
    return carpeta


@pytest.fixture(autouse=True)
def _sin_codex_real(
    monkeypatch: pytest.MonkeyPatch, _carpeta_codex_falso: Path
) -> None:
    """Hace fallar cualquier ejecución de ``codex``, también en los procesos hijos."""
    monkeypatch.setenv(
        "PATH", f"{_carpeta_codex_falso}{os.pathsep}{os.environ.get('PATH', '')}"
    )


@pytest.fixture(autouse=True)
def _sin_github_real(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    _carpeta_gh_falso: Path,
) -> None:
    """Hace fallar cualquier ejecución de ``gh``, también en los procesos hijos.

    No se aplica a las pruebas ``externa``: son las que hablan con GitHub de verdad.
    """
    if _es_externa(request):
        return
    monkeypatch.setattr(subprocess, "Popen", GuardedPopen)
    monkeypatch.setenv(
        "PATH", f"{_carpeta_gh_falso}{os.pathsep}{os.environ.get('PATH', '')}"
    )


@pytest.fixture
def doble_github(monkeypatch: pytest.MonkeyPatch) -> FakeGitHub:
    """El doble de GitHub, conectado como transporte y espera por defecto."""
    doble = FakeGitHub()
    monkeypatch.setattr(github, "default_transport", lambda: doble)
    monkeypatch.setattr(github, "default_sleep", doble.sleeps.append)
    return doble


@pytest.fixture
def doble_ajustes(monkeypatch: pytest.MonkeyPatch) -> FakeSettingsGitHub:
    """El doble de los ajustes de GitHub, como transporte y espera por defecto."""
    doble = FakeSettingsGitHub()
    monkeypatch.setattr(github, "default_transport", lambda: doble)
    monkeypatch.setattr(github, "default_sleep", doble.sleeps.append)
    return doble


def _sistema_real() -> core.System:
    raise RealSystemCall(
        "Un test llegó a la máquina real de menairos entorno: usa doble_sistema."
    )


@pytest.fixture(autouse=True)
def _sin_sistema_real(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``menairos entorno`` sin sistema inyectado lanza ``RealSystemCall``.

    No se aplica a las pruebas ``externa``, que usan la máquina real.
    """
    if _es_externa(request):
        return
    monkeypatch.setattr(core, "default_system", _sistema_real)


@pytest.fixture
def doble_sistema(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeSystem:
    """El doble del sistema, con todo en orden, como sistema por defecto."""
    doble = preparado(tmp_path)
    monkeypatch.setattr(core, "default_system", lambda: doble)
    return doble
