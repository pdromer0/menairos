"""Un proyecto solo Python: el mismo resultado de ``politica`` que en la v3.1.1 (T-17).

``tests/data/politica_v311/decisiones.json`` lo dio el código de la etiqueta v3.1.1 con
los escenarios de ``ayuda_politica_v311`` (cómo, en ``congelar.py``): proyectos con
``base`` y ``python-uv`` (o solo ``base``) y PR que tocan sus dependencias, sus rutas
protegidas y, además, ficheros de npm y de web, que en un proyecto sin plantilla web no
cambian nada. El código de hoy tiene que decidir lo mismo en cada uno, salvo en
:data:`CAMBIAN_EN_182`: un fichero de dependencias que pasa a ser un enlace simbólico,
que la v3.1.1 leía como el texto de su destino y hoy retiene. Son unos 80 repositorios
de git: va como lento, en la N3.
"""

import json
from pathlib import Path

import pytest
from ayuda_politica_v311 import ESCENARIOS, Escenario, decidir
from ayuda_stacks import RAIZ

CONGELADAS = json.loads(
    (RAIZ / "tests" / "data" / "politica_v311" / "decisiones.json").read_text("utf-8")
)
CAMBIAN_EN_182 = frozenset(
    {
        "enlace:uv.lock",
        "enlace:uv.lock:mismo-texto",
        "enlace:pyproject.toml",
        "enlace:uv.toml",
        "enlace:.pre-commit-config.yaml",
        "enlace:solo-base:.pre-commit-config.yaml",
        "enlace:miembro:pyproject.toml",
        "enlace:miembro:uv.lock",
        "enlace:miembro:uv.toml",
    }
)
"""Los escenarios que cambian a propósito (#182): hoy retienen por ilegibles."""
ILEGIBLE = {
    "accion": "retener",
    "motivos": ["dependencias-ilegibles"],
    "dependencias": [],
}


def test_la_copia_congelada_tiene_todos_los_escenarios() -> None:
    assert sorted(CONGELADAS) == sorted(e.nombre for e in ESCENARIOS)


@pytest.mark.slow
@pytest.mark.parametrize("escenario", ESCENARIOS, ids=lambda e: e.nombre)
def test_decide_lo_mismo_que_la_v3_1_1(escenario: Escenario, tmp_path: Path) -> None:
    congelada = CONGELADAS[escenario.nombre]
    hoy = decidir(escenario, tmp_path / "proyecto")
    if escenario.nombre not in CAMBIAN_EN_182:
        assert hoy == congelada
    else:
        assert hoy == {**congelada, **ILEGIBLE} != congelada


def test_los_que_cambian_en_182_son_escenarios_de_la_copia() -> None:
    assert CAMBIAN_EN_182 <= set(CONGELADAS)
