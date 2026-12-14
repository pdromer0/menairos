"""Tests del marcador ``externa`` (T-20, R-18): pruebas externas de la demo.

``tests/demo/test_h1_*.py`` hablan con GitHub de verdad y quedan fuera de N1 a N3:
se saltan salvo con ``MENAIROS_PRUEBAS_EXTERNAS=1`` y, solo a ellas, se les quitan las
barreras de ``gh`` y de la máquina real. Cada caso lanza un ``pytest`` hijo con el mismo
``conftest.py``.
"""

import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from conftest import EXTERNAS

AQUI = Path(__file__).parent
RAIZ = AQUI.parent

PRUEBA = """\
import subprocess

import pytest
from menairos.environment import core


@pytest.mark.externa
def test_externa() -> None:
    print("EXTERNA-CORRE")
    assert subprocess.Popen.__name__ == "Popen"
    assert core.default_system.__name__ != "_sistema_real"


@pytest.mark.externa
class TestUnaClaseExterna:
    def test_hereda_el_marcador(self) -> None:
        print("CLASE-CORRE")


def test_ordinaria() -> None:
    print("ORDINARIA-CORRE")
    assert subprocess.Popen.__name__ == "GuardedPopen"
    assert core.default_system.__name__ == "_sistema_real"
"""


def _lanzar(carpeta: Path, valor: str | None) -> subprocess.CompletedProcess[str]:
    """Un ``pytest`` hijo sobre ``PRUEBA``, con el ``conftest.py`` de Menairos."""
    (carpeta / "test_hija.py").write_text(PRUEBA, encoding="utf-8")
    entorno = {k: v for k, v in os.environ.items() if k != EXTERNAS}
    entorno["PYTHONPATH"] = str(AQUI)
    entorno["PYTHONDONTWRITEBYTECODE"] = "1"
    if valor is not None:
        entorno[EXTERNAS] = valor
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "conftest",
            "-p",
            "no:cacheprovider",
            "-W",
            "ignore::pytest.PytestUnknownMarkWarning",
            "--rootdir",
            str(carpeta),
            "-s",
            "-rs",
            str(carpeta / "test_hija.py"),
        ],
        cwd=carpeta,
        env=entorno,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


@pytest.mark.parametrize("valor", [None, "", "0", "si", "true"])
def test_sin_el_uno_se_saltan_las_externas_y_corre_la_ordinaria(
    tmp_path: Path, valor: str | None
) -> None:
    hija = _lanzar(tmp_path, valor)
    assert hija.returncode == 0, hija.stdout + hija.stderr
    assert "2 skipped" in hija.stdout
    assert "1 passed" in hija.stdout
    assert "EXTERNA-CORRE" not in hija.stdout
    assert "CLASE-CORRE" not in hija.stdout
    assert "ORDINARIA-CORRE" in hija.stdout
    assert EXTERNAS in hija.stdout


def test_con_el_uno_corren_las_externas_sin_las_barreras(tmp_path: Path) -> None:
    hija = _lanzar(tmp_path, "1")
    assert hija.returncode == 0, hija.stdout + hija.stderr
    assert "3 passed" in hija.stdout
    assert "EXTERNA-CORRE" in hija.stdout
    assert "CLASE-CORRE" in hija.stdout


def test_el_marcador_esta_registrado_en_pyproject() -> None:
    config = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    marcadores = config["tool"]["pytest"]["ini_options"]["markers"]
    assert any(m.startswith("externa:") for m in marcadores)


def test_la_n3_no_recoge_las_externas_de_la_demo() -> None:
    """La suite ordinaria corre sin la variable: toda ``test_h1_*`` es ``externa``."""
    assert os.environ.get(EXTERNAS) != "1", "la N3 no debe correr con las externas"
    for ruta in sorted((AQUI / "demo").glob("test_h1_*.py")):
        assert "pytest.mark.externa" in ruta.read_text(encoding="utf-8"), ruta.name
