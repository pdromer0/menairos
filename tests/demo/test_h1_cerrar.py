"""Demo del H1, paso 7: el cierre del hito y su PR (T-20).

«Al cerrarse la última tarea, `cerrar` ejecuta las ✅, escribe el informe y el YAML
del N.1, y el publicador abre el PR de cierre asignado a Pedro y retenido por
`politica`» (``hito-1.md``, «Validación funcional»). Es una prueba externa: lee
``menairos-demo-h1`` en GitHub de verdad y se lanza con
``MENAIROS_PRUEBAS_EXTERNAS=1 uv run pytest tests/demo/test_h1_cerrar.py``.

El informe se lee en el primer commit de la rama de cierre, el que dejó la sesión de
``cerrar``: las rondas de Pedro y la corrección lo cambian después. Lo que decidió
Pedro en su «Request changes» se comprueba aparte, en la cabeza de la rama.
"""

import base64
import re
import tomllib
from typing import Any

import pytest
import yaml
from ayuda_h1 import (
    APP_INTEGRATION,
    APP_LOGIN,
    APP_USER_ID,
    DUENO,
    RAMAS,
    REPO,
    checks,
    cliente,
    ejecuciones,
    eventos,
    momento,
    pr_de,
    trabajos,
)

from menairos.github import GitHub

pytestmark = pytest.mark.externa

RAMA_CIERRE = "chore/h1-cierre"
INFORME = "docs/specs/hito-1/informe.md"
N1 = "docs/specs/hito-1/correccion.tareas.yaml"
COMPROBACION = re.compile(
    r"<!-- menairos:comprobacion id=(?P<id>\w+) resultado=(?P<resultado>[\w-]+) -->"
)
AJUSTE = re.compile(
    r"<!-- menairos:ajuste id=(?P<id>\w+) clave=(?P<clave>[\w.]+) "
    r"valor=(?P<valor>\S+) -->"
)
SEMBRADA = "V4"
"""La ✅ que la semilla deja fallar hasta el N.1."""


def _pr_de_cierre(gh: GitHub) -> dict[str, Any]:
    return pr_de(gh, RAMA_CIERRE)


def _fichero(gh: GitHub, ref: str, ruta: str) -> str:
    datos = gh.get(f"repos/{REPO}/contents/{ruta}", {"ref": ref})
    return base64.b64decode(datos["content"]).decode("utf-8")


def _primer_commit(gh: GitHub, pr: dict[str, Any]) -> str:
    commits = gh.get_all(f"repos/{REPO}/pulls/{pr['number']}/commits")
    return str(commits[0]["sha"])


def _informe_original(gh: GitHub) -> str:
    return _fichero(gh, _primer_commit(gh, _pr_de_cierre(gh)), INFORME)


def test_cerrar_lo_lanza_el_cierre_de_la_ultima_tarea_y_la_app_abre_el_pr() -> None:
    gh = cliente()
    pr = _pr_de_cierre(gh)
    assert pr["user"]["login"] == APP_LOGIN
    assert pr["user"]["id"] == APP_USER_ID
    assert pr["base"]["ref"] == "main"
    assert [a["login"] for a in pr["assignees"]] == [DUENO]
    cuarta = pr_de(gh, RAMAS["T-04"])
    assert cuarta["merged"] is True
    lanzadas = [
        e
        for e in ejecuciones(gh, "cerrar.yml", event="issues")
        if momento(e["created_at"]) >= momento(cuarta["merged_at"])
    ]
    assert lanzadas, "ninguna ejecución de cerrar tras la fusión de la cuarta tarea"
    assert momento(pr["created_at"]) > momento(cuarta["merged_at"])


def test_el_pr_de_cierre_lo_retiene_politica_hasta_que_lo_apruebe_pedro() -> None:
    gh = cliente()
    pr = _pr_de_cierre(gh)
    primera = checks(gh, _primer_commit(gh, pr))
    assert primera["politica"]["conclusion"] == "failure"
    assert primera["politica"]["app"]["id"] == APP_INTEGRATION
    lista = eventos(gh, pr["number"])
    puestas = [
        e
        for e in lista
        if e["event"] == "labeled" and e["label"]["name"] == "aprobado-pedro"
    ]
    assert puestas, "Pedro no puso aprobado-pedro"
    assert {e["actor"]["login"] for e in puestas} == {DUENO}
    assert momento(puestas[0]["created_at"]) > momento(
        primera["politica"]["started_at"]
    )
    assert pr["merged"] is True and pr["merged_by"]["login"] == DUENO


def test_el_informe_ejecuta_las_comprobaciones_y_solo_la_sembrada_falla() -> None:
    resultados = {
        m["id"]: m["resultado"]
        for m in COMPROBACION.finditer(_informe_original(cliente()))
    }
    assert resultados == {"V1": "pasa", "V2": "pasa", "V3": "pasa", SEMBRADA: "falla"}


def test_el_informe_marca_la_decision_del_escalado_para_que_la_mire_pedro() -> None:
    informe = _informe_original(cliente())
    assert "### T-03-D1" in informe
    seccion = informe.split("### T-03-D1", 1)[1].split("\n## ", 1)[0]
    assert "Decidida por: pedro" in seccion
    assert "Marcada por el revisor" in seccion
    assert "hacia el par" in seccion
    assert "Veredicto: pendiente" in seccion


def test_el_informe_trae_las_metricas_y_los_guardarrailes_de_todas_las_tareas() -> None:
    informe = _informe_original(cliente())
    assert "## Consumo y guardarraíles" in informe
    assert "**Disparos de las sesiones**" in informe
    for tarea in ("T-01", "T-02", "T-03", "T-04"):
        assert f"| {tarea} | implementar |" in informe, tarea
    assert "| T-03 | implementar | 2 |" in informe, "la sesión relanzada de T-03"
    assert "| T-02 | corregir | 1 |" in informe, "la ronda de corrección de T-02"


def test_los_ajustes_son_de_umbrales_y_ninguno_de_politica_ni_de_modelos() -> None:
    ajustes = [m.groupdict() for m in AJUSTE.finditer(_informe_original(cliente()))]
    assert len(ajustes) >= 2
    claves = {a["clave"] for a in ajustes}
    assert {
        "guardarrailes.max_turnos.implementacion",
        "guardarrailes.timeout_min.implementacion",
    } <= claves
    for clave in claves:
        assert clave.startswith("guardarrailes."), clave
    assert not any(c.startswith(("politica", "modelos")) for c in claves)


def test_el_yaml_del_n1_tiene_una_tarea_por_comprobacion_que_falla() -> None:
    gh = cliente()
    pr = _pr_de_cierre(gh)
    datos = yaml.safe_load(_fichero(gh, _primer_commit(gh, pr), N1))
    assert datos["hito"] == 1
    assert [t["comprobacion"] for t in datos["tareas"]] == [SEMBRADA]
    assert datos["tareas"][0]["modo"] == "automatico"
    assert datos["tareas"][0]["especificacion"] == ["../hito-1.md#validación-funcional"]


def _ultimo_commit(gh: GitHub, pr: dict[str, Any]) -> str:
    commits = gh.get_all(f"repos/{REPO}/pulls/{pr['number']}/commits")
    return str(commits[-1]["sha"])


def test_el_request_changes_de_pedro_lanza_la_correccion_con_la_app_de_actor() -> None:
    """T-20: con el GITHUB_TOKEN, el actor del dispatch era github-actions[bot] y la
    sesión moría antes de empezar; con el token de la App, la sesión corre entera."""
    gh = cliente()
    lanzadas = [
        e
        for e in ejecuciones(gh, "cerrar.yml", event="workflow_dispatch")
        if e["triggering_actor"]["login"] == APP_LOGIN
    ]
    assert lanzadas, "ningún dispatch de cerrar con la App de actor"
    dispatch = min(lanzadas, key=lambda e: e["created_at"])
    assert dispatch["conclusion"] == "success"
    jobs = trabajos(gh, dispatch["id"])
    for nombre in ("correccion / sesion", "publicar-correccion / publicar"):
        assert jobs[nombre]["conclusion"] == "success", nombre
    pedido = [
        e
        for e in ejecuciones(gh, "cerrar.yml", event="pull_request_review")
        if e["triggering_actor"]["login"] == DUENO
        and 0
        <= (momento(dispatch["created_at"]) - momento(e["created_at"])).total_seconds()
        <= 60
    ]
    assert len(pedido) == 1, "una sola revisión de Pedro pidió esta corrección"
    assert trabajos(gh, pedido[0]["id"])["pedir-correccion / pedir"]["conclusion"] == (
        "success"
    )


def test_la_correccion_deja_solo_el_ajuste_aceptado_y_la_desviacion_pedida() -> None:
    gh = cliente()
    ultimo = _ultimo_commit(gh, _pr_de_cierre(gh))
    config = tomllib.loads(_fichero(gh, ultimo, "menairos.toml"))
    assert config["guardarrailes"]["max_turnos"] == {"implementacion": 82}
    assert set(config["guardarrailes"]) >= {"max_turnos"}
    assert "timeout_min" not in config["guardarrailes"]
    informe = _fichero(gh, ultimo, INFORME)
    desviaciones = informe.split("## Desviaciones y pendientes", 1)[1].split(
        "\n## ", 1
    )[0]
    assert "github-actions[bot]" in desviaciones
    assert "Ninguna." not in desviaciones
