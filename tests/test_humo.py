"""Tests de humo del paquete menairos."""

import re
import tomllib
from pathlib import Path

import pytest

import menairos
from menairos.cli import main


def test_version_devuelve_cero_e_imprime_la_version(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`--version` devuelve 0 e imprime exactamente "menairos <versión>"."""
    codigo = main(["--version"])
    salida = capsys.readouterr().out
    assert codigo == 0
    assert salida == "menairos " + menairos.__version__ + "\n"


def test_version_del_paquete() -> None:
    """La versión del paquete es la de pyproject.toml (sin fijarla aquí a mano)."""
    ruta = Path(__file__).resolve().parents[1] / "pyproject.toml"
    proyecto = tomllib.loads(ruta.read_text(encoding="utf-8"))["project"]
    assert menairos.__version__ == proyecto["version"]


def test_sin_argumentos_devuelve_cero(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Sin argumentos se imprime la ayuda y se devuelve 0."""
    codigo = main([])
    salida = capsys.readouterr().out
    assert codigo == 0
    assert "menairos" in salida


def test_las_dependencias_llevan_cota_superior() -> None:
    """uv tool install no usa uv.lock (T-22): sin cota, entraría una versión mayor."""
    ruta = Path(__file__).resolve().parents[1] / "pyproject.toml"
    proyecto = tomllib.loads(ruta.read_text(encoding="utf-8"))["project"]
    assert proyecto["dependencies"]
    for dependencia in proyecto["dependencies"]:
        assert re.search(r",<[0-9]+(\.[0-9]+)*$", dependencia), dependencia
