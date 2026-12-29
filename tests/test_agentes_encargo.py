"""Los dos subagentes del bucle de /validar-spec leen su encargo desde un fichero
(#213): tienen `Read`, sus reglas de «lee solo lo que da el encargo» lo permiten y
no les dejan leer las respuestas anteriores de la misma carpeta. Comprueban el
texto de los agentes, no que el modelo lo siga."""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from menairos import spec_loop_run

RAIZ = Path(__file__).resolve().parents[1]
AGENTES = RAIZ / "plugin" / "agents"
NOMBRES = ["revisor-spec", "solucionador-spec"]


def _partes(nombre: str) -> tuple[dict[str, Any], str]:
    texto = (AGENTES / f"{nombre}.md").read_text(encoding="utf-8")
    assert texto.startswith("---\n")
    _, frontmatter, cuerpo = texto.split("---\n", 2)
    return yaml.safe_load(frontmatter), cuerpo


def _reglas(nombre: str) -> list[str]:
    """Las viñetas de «## Reglas», cada una en una línea."""
    cuerpo = _partes(nombre)[1].split("\n## Reglas\n", 1)[1].split("\n## ", 1)[0]
    viñetas = re.split(r"^- ", cuerpo, flags=re.MULTILINE)[1:]
    return [" ".join(v.split()) for v in viñetas]


@pytest.mark.parametrize("nombre", NOMBRES)
def test_puede_leer_el_fichero_del_encargo(nombre: str) -> None:
    campos, _ = _partes(nombre)
    herramientas = {h.strip() for h in campos["tools"].split(",")}
    assert "Read" in herramientas


@pytest.mark.parametrize("nombre", NOMBRES)
def test_sus_reglas_dejan_leer_el_encargo_y_solo_ese_fichero_de_la_carpeta(
    nombre: str,
) -> None:
    carpeta = spec_loop_run.SCRATCH
    reglas = _reglas(nombre)
    (permiso,) = [r for r in reglas if r.startswith("**El encargo puede venir")]
    assert f"de `{carpeta}`" in permiso
    assert "léelo entero con `Read`" in permiso
    assert "De esa carpeta lees solo ese fichero" in permiso
    assert "los demás son respuestas anteriores" in permiso
    # El permiso va antes del límite, y el límite sigue ahí.
    limite = next(i for i, r in enumerate(reglas) if r.startswith("**Lee solo"))
    assert reglas.index(permiso) < limite


@pytest.mark.parametrize("nombre", NOMBRES)
def test_la_carpeta_del_agente_es_la_que_usa_la_cli(nombre: str) -> None:
    assert spec_loop_run.SCRATCH == ".cache/menairos/bucle/"
    assert spec_loop_run.SCRATCH in _partes(nombre)[1]
