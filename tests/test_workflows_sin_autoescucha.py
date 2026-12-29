"""Ningún workflow se nombra a sí mismo en ``on.workflow_run.workflows`` (#217).

GitHub da por inválido el fichero entero de un workflow que está en su propia
lista de ``workflow_run``: no corre con ningún evento, ni el cron ni a mano. Se
comprueban las plantillas de workflows (las de los finos y las de CI de los
stacks) y los ficheros de ``.github/workflows``, leídos tal cual.
"""

from pathlib import Path
from typing import Any

import pytest
import yaml

RAIZ = Path(__file__).parents[1]
PLANTILLAS = RAIZ / "src" / "menairos" / "plantillas"
WORKFLOWS = RAIZ / ".github" / "workflows"
FICHEROS = sorted(
    {
        *PLANTILLAS.glob("workflows/*.plantilla"),
        *PLANTILLAS.glob("stacks/*/ficheros/.github/workflows/*.plantilla"),
        *WORKFLOWS.glob("*.yml"),
        *WORKFLOWS.glob("*.yaml"),
    }
)

# El bloque de la plantilla del repaso antes del arreglo (#210, PR #214).
ANTES = """\
name: repaso

on:
  schedule:
    - cron: "@CRON"
  workflow_dispatch:
  workflow_run:
    workflows: [orquestador, repaso]
    types: [completed]
"""


def _se_nombra(documento: Any, fichero: str) -> list[str]:
    """Los nombres de ``on.workflow_run.workflows`` que son el del propio workflow.

    PyYAML lee la clave ``on`` como ``True`` (YAML 1.1). Un fragmento (una lista
    de pasos) o un ``on`` que no es un mapa no escuchan nada. Sin ``name``,
    GitHub usa la ruta del fichero. Se compara sin mayúsculas, por si acaso.
    """
    if not isinstance(documento, dict):
        return []
    disparos = documento.get("on", documento.get(True))
    if not isinstance(disparos, dict):
        return []
    escucha = disparos.get("workflow_run")
    if not isinstance(escucha, dict):
        return []
    nombres = escucha.get("workflows") or []
    if isinstance(nombres, str):
        nombres = [nombres]
    propio = str(
        documento.get("name")
        or f".github/workflows/{fichero.removesuffix('.plantilla')}"
    )
    return [str(n) for n in nombres if str(n).casefold() == propio.casefold()]


def _leer(ruta: Path) -> Any:
    return yaml.safe_load(ruta.read_text(encoding="utf-8"))


@pytest.mark.parametrize("ruta", FICHEROS, ids=lambda r: str(r.relative_to(RAIZ)))
def test_ningun_workflow_se_escucha_a_si_mismo(ruta: Path) -> None:
    assert _se_nombra(_leer(ruta), ruta.name) == []


def test_la_recogida_no_esta_vacia() -> None:
    """Un glob que no encuentra nada, o un helper que no ve ``on``, daría verde."""
    assert PLANTILLAS / "workflows" / "repaso.yml.plantilla" in FICHEROS
    assert WORKFLOWS / "seguimiento.yml" in FICHEROS
    escuchan = [
        r
        for r in FICHEROS
        if isinstance(d := _leer(r), dict)
        and isinstance(on := d.get(True, d.get("on")), dict)
        and "workflow_run" in on
    ]
    assert escuchan


def test_la_plantilla_de_antes_se_escuchaba_a_si_misma() -> None:
    assert _se_nombra(yaml.safe_load(ANTES), "repaso.yml.plantilla") == ["repaso"]


@pytest.mark.parametrize(
    ("documento", "esperado"),
    [
        ([{"run": "true"}], []),
        ({"name": "a", "on": "push"}, []),
        ({"name": "a", True: ["push", "workflow_run"]}, []),
        ({"name": "a", True: {"workflow_run": {"workflows": "a"}}}, ["a"]),
        (
            {"name": "Repaso", True: {"workflow_run": {"workflows": ["repaso"]}}},
            ["repaso"],
        ),
        ({"name": "b", True: {"workflow_run": {"workflows": ["a", "c"]}}}, []),
        (
            {True: {"workflow_run": {"workflows": [".github/workflows/x.yml"]}}},
            [".github/workflows/x.yml"],
        ),
    ],
)
def test_los_casos_limite_del_helper(documento: Any, esperado: list[str]) -> None:
    assert _se_nombra(documento, "x.yml.plantilla") == esperado
