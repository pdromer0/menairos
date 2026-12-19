"""Las ayudas de los tests, en el entorno de la sesión automática (#160).

La sesión de Actions se distingue de una máquina normal en dos cosas que los tests
notan: ``claude-code-action`` pone ``safe.bareRepository=explicit`` en la
configuración global de git, y el *sandbox* no deja llegar a
``files.pythonhosted.org``.
"""

import os
import shutil
import urllib.error
import urllib.request
from email.message import Message
from pathlib import Path
from typing import Any

import ayuda_stacks
import pytest
import yaml
from ayuda_publicar import RAMA, Escenario, crea
from ayuda_stacks import FICHEROS_PYPI, RAIZ, TRABAJO_CI, sin_pypi, uv_sync
from doble_github import FakeGitHub


@pytest.fixture
def escenario(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, doble_github: FakeGitHub
) -> Escenario:
    """El de ``menairos publicar``, con la configuración global de la sesión."""
    configuracion = tmp_path / "gitconfig"
    configuracion.write_text("[safe]\n\tbareRepository = explicit\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(configuracion))
    return crea(tmp_path / "escenario", monkeypatch, doble_github)


# ── La punta de una rama en el origin ───────────────────────────────────────


def test_la_punta_de_una_rama_subida(escenario: Escenario) -> None:
    sha = escenario.commit(escenario.main, "a.txt")
    escenario.sube(RAMA, sha)
    assert escenario.punta() == sha


def test_la_punta_de_una_rama_que_no_existe(escenario: Escenario) -> None:
    assert escenario.punta() is None


def test_un_error_de_git_no_parece_una_rama_que_no_existe(
    escenario: Escenario,
) -> None:
    shutil.rmtree(escenario.origen)
    with pytest.raises(AssertionError, match="not a git repository"):
        escenario.punta()


# ── Los tests que bajan paquetes de PyPI ────────────────────────────────────


def _prepara(
    carpeta: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    codigo: int,
    red: str | None,
    trabajo: str | None,
) -> list[str]:
    """Un ``uv`` falso que sale con ``codigo``, la sonda y el job; las sondas hechas."""
    binarios = carpeta / "bin"
    binarios.mkdir()
    uv = binarios / "uv"
    uv.write_text(f"#!/bin/sh\necho 'error de uv' >&2\nexit {codigo}\n", "utf-8")
    uv.chmod(0o755)
    monkeypatch.setenv("PATH", f"{binarios}{os.pathsep}{os.environ['PATH']}")
    if trabajo is None:
        monkeypatch.delenv("GITHUB_JOB", raising=False)
    else:
        monkeypatch.setenv("GITHUB_JOB", trabajo)
    sondas: list[str] = []

    def sonda() -> str | None:
        sondas.append("sonda")
        return red

    monkeypatch.setattr(ayuda_stacks, "sin_pypi", sonda)
    return sondas


def test_si_uv_sync_funciona_el_test_corre_aunque_no_haya_red(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sondas = _prepara(tmp_path, monkeypatch, codigo=0, red="403", trabajo=None)
    try:
        uv_sync(tmp_path, timeout=30)
    except pytest.skip.Exception:  # sin esto, el salto indebido saltaría este test
        pytest.fail("se salta aunque uv sync funciona")
    assert sondas == []


@pytest.mark.parametrize("trabajo", [None, "sesion"])
def test_sin_red_se_salta_y_dice_por_que(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, trabajo: str | None
) -> None:
    _prepara(tmp_path, monkeypatch, codigo=2, red="403 denegado", trabajo=trabajo)
    with pytest.raises(pytest.skip.Exception, match="sin red: .*403 denegado"):
        uv_sync(tmp_path, timeout=30)


@pytest.mark.parametrize(
    ("red", "trabajo"),
    [pytest.param("403", TRABAJO_CI, id="sin-red-en-el-ci"), (None, None)],
)
def test_cualquier_otro_fallo_de_uv_hace_fallar_el_test(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    red: str | None,
    trabajo: str | None,
) -> None:
    _prepara(tmp_path, monkeypatch, codigo=2, red=red, trabajo=trabajo)
    # Un salto también haría fallar aquí: se mira qué excepción sale.
    with pytest.raises(BaseException) as salio:
        uv_sync(tmp_path, timeout=30)
    assert salio.type is AssertionError
    assert "uv sync salió con 2:\nerror de uv" in str(salio.value)


@pytest.mark.parametrize(
    ("error", "motivo"),
    [
        (urllib.error.HTTPError(FICHEROS_PYPI, 404, "no está", Message(), None), None),
        (
            urllib.error.URLError(OSError("Tunnel connection failed: 403 user denied")),
            "403 user denied",
        ),
        (TimeoutError("timed out"), "timed out"),
    ],
    ids=["contesta-404", "el-proxy-lo-niega", "no-contesta"],
)
def test_hay_red_si_contesta_el_servidor(
    monkeypatch: pytest.MonkeyPatch, error: OSError, motivo: str | None
) -> None:
    def urlopen(*_: Any, **__: Any) -> None:
        raise error

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    hallado = sin_pypi()
    if motivo is None:
        assert hallado is None
    else:
        assert hallado is not None and motivo in hallado


def test_la_n3_del_ci_corre_en_el_job_que_no_salta_nada() -> None:
    """Si el job cambia de nombre, ``TRABAJO_CI`` tiene que cambiar con él."""
    ci = yaml.safe_load((RAIZ / ".github/workflows/ci.yml").read_text("utf-8"))
    con_n3 = [
        nombre
        for nombre, job in ci["jobs"].items()
        if any("scripts/n3.sh" in paso.get("run", "") for paso in job["steps"])
    ]
    assert con_n3 == [TRABAJO_CI]
