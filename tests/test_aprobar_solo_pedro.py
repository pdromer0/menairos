"""``cierre --aprobar`` lo lanza solo Pedro: ningún workflow lo ejecuta (T-19).

Recorre los workflows de Menairos (``.github/workflows``), las plantillas de los
finos y las de ``ci`` de los stacks, une las líneas continuadas con ``\\`` y busca
en cada ``run:`` una llamada a ``cierre`` con ``--aprobar``. También comprueba que
el fino que despacha ``--aprobar`` es el del orquestador.
"""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from menairos.environment.actions import THIN_WORKFLOWS
from menairos.milestone_closing import ORCHESTRATOR_WORKFLOW

RAIZ = Path(__file__).resolve().parents[1]
PAQUETE = RAIZ / "src" / "menairos"
WORKFLOWS = sorted(
    [
        *(RAIZ / ".github" / "workflows").glob("*.yml"),
        *(PAQUETE / "plantillas" / "workflows").glob("*.plantilla"),
        *(PAQUETE / "plantillas" / "stacks").rglob("*.yml*"),
    ]
)
_APROBAR = re.compile(r"\bcierre\b.*--aprobar|--aprobar.*\bcierre\b")


def _runs(documento: Any) -> list[str]:
    """Todos los ``run:`` de un workflow, en cualquier job o paso."""
    encontrados: list[str] = []
    if isinstance(documento, dict):
        for clave, valor in documento.items():  # pyright: ignore[reportUnknownVariableType]
            if clave == "run" and isinstance(valor, str):
                encontrados.append(valor)
            else:
                encontrados += _runs(valor)
    elif isinstance(documento, list):
        for valor in documento:  # pyright: ignore[reportUnknownVariableType]
            encontrados += _runs(valor)
    return encontrados


def _ordenes(texto: str) -> list[str]:
    """Las órdenes de un ``run:``, con las líneas continuadas unidas."""
    return texto.replace("\\\n", " ").splitlines()


def test_hay_workflows_que_recorrer() -> None:
    nombres = {ruta.name for ruta in WORKFLOWS}
    assert {"sesion.yml", "cerrar.yml.plantilla", "orquestar.yml"} <= nombres


@pytest.mark.parametrize("ruta", WORKFLOWS, ids=lambda ruta: ruta.name)
def test_ningun_workflow_lanza_aprobar(ruta: Path) -> None:
    texto = ruta.read_text(encoding="utf-8")
    assert not any(_APROBAR.search(orden) for orden in _ordenes(texto)), ruta
    documento = yaml.safe_load(texto) if ruta.suffix == ".yml" else None
    for run in _runs(documento):
        assert not any(_APROBAR.search(orden) for orden in _ordenes(run)), ruta


@pytest.mark.parametrize(
    "orden",
    [
        "menairos cierre 1 --aprobar",
        'uv run menairos cierre "$HITO" \\\n  --aprobar --json',
        "menairos --raiz x cierre 2 --json --aprobar",
    ],
)
def test_el_buscador_encuentra_las_formas_de_lanzarlo(orden: str) -> None:
    """La versión incorrecta: un workflow con cualquiera de estas formas."""
    assert any(_APROBAR.search(linea) for linea in _ordenes(orden))


def test_el_fino_que_despacha_es_el_del_orquestador() -> None:
    [orquestador] = [w for w in THIN_WORKFLOWS if w.name == "orquestador"]
    assert orquestador.path == f".github/workflows/{ORCHESTRATOR_WORKFLOW}"
