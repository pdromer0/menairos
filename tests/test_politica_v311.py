"""Un proyecto solo Python: el mismo resultado de ``politica`` que en la v3.1.1 (T-17).

``tests/data/politica_v311/decisiones.json`` lo dio el código de la etiqueta v3.1.1 con
los escenarios de ``ayuda_politica_v311`` (cómo, en ``congelar.py``): proyectos con
``base`` y ``python-uv`` (o solo ``base``) y PR que tocan sus dependencias, sus rutas
protegidas y, además, ficheros de npm y de web, que en un proyecto sin plantilla web no
cambian nada. El código de hoy tiene que decidir lo mismo en cada uno. Son unos 70
repositorios de git: va como lento, en la N3.
"""

import json
from pathlib import Path

import pytest
from ayuda_politica_v311 import ESCENARIOS, Escenario, decidir
from ayuda_stacks import RAIZ

CONGELADAS = json.loads(
    (RAIZ / "tests" / "data" / "politica_v311" / "decisiones.json").read_text("utf-8")
)


def test_la_copia_congelada_tiene_todos_los_escenarios() -> None:
    assert sorted(CONGELADAS) == sorted(e.nombre for e in ESCENARIOS)


@pytest.mark.slow
@pytest.mark.parametrize("escenario", ESCENARIOS, ids=lambda e: e.nombre)
def test_decide_lo_mismo_que_la_v3_1_1(escenario: Escenario, tmp_path: Path) -> None:
    assert decidir(escenario, tmp_path / "proyecto") == CONGELADAS[escenario.nombre]
