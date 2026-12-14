"""Demo del H1, paso 2: una tarea normal se fusiona sola, sin Pedro (T-20).

«El orquestador la lanza, el publicador abre el PR, los tres checks salen en verde y la
fusión automática la fusiona sin Pedro» (``hito-1.md``, «Validación funcional»). Es una
prueba externa: lee ``menairos-demo-h1`` en GitHub de verdad, y se lanza con
``MENAIROS_PRUEBAS_EXTERNAS=1 uv run pytest tests/demo/test_h1_fusion_automatica.py``.
La tarea normal es T-01.
"""

import pytest
from ayuda_h1 import (
    APP_LOGIN,
    APP_USER_ID,
    CHECKS,
    DUENO,
    RAMAS,
    checks,
    cliente,
    ejecuciones,
    eventos,
    issue_de,
    momento,
    pr_de,
    trabajos,
)

pytestmark = pytest.mark.externa

TAREA = "T-01"


def test_el_publicador_abre_el_pr_de_la_app() -> None:
    pr = pr_de(cliente(), RAMAS[TAREA])
    assert pr["user"]["login"] == APP_LOGIN
    assert pr["user"]["type"] == "Bot"
    assert pr["user"]["id"] == APP_USER_ID
    assert pr["base"]["ref"] == "main"


def test_el_orquestador_la_lanza_con_una_sesion_y_un_publicador() -> None:
    gh = cliente()
    pr = pr_de(gh, RAMAS[TAREA])
    creado = momento(pr["created_at"])
    lanzadoras = [
        r
        for r in ejecuciones(gh, "orquestador.yml")
        if momento(r["created_at"]) <= creado <= momento(r["updated_at"])
    ]
    assert len(lanzadoras) == 1, "una sola ejecución del orquestador abre este PR"
    jobs = trabajos(gh, lanzadoras[0]["id"])
    for nombre in ("orquestar / elegir", "sesion / sesion", "publicar / publicar"):
        assert jobs[nombre]["conclusion"] == "success", nombre


def test_los_tres_checks_salen_en_verde_cada_uno_de_su_origen() -> None:
    gh = cliente()
    pr = pr_de(gh, RAMAS[TAREA])
    hechos = checks(gh, pr["head"]["sha"])
    for nombre, integracion in CHECKS.items():
        assert nombre in hechos, f"falta el check {nombre}"
        assert hechos[nombre]["conclusion"] == "success", nombre
        assert hechos[nombre]["app"]["id"] == integracion, nombre


def test_la_fusion_automatica_la_hace_la_app_sin_pedro() -> None:
    gh = cliente()
    pr = pr_de(gh, RAMAS[TAREA])
    assert pr["merged"] is True
    assert pr["merged_by"]["login"] == APP_LOGIN
    lista = eventos(gh, pr["number"])
    assert [e["actor"]["login"] for e in lista if e["actor"]["login"] == DUENO] == []
    assert not [e for e in lista if e["event"] in ("labeled", "assigned")]
    assert pr["assignees"] == []
    issue = issue_de(gh, TAREA)
    assert issue["state"] == "closed"
    assert issue["closed_by"]["login"] == APP_LOGIN
    assert momento(issue["closed_at"]) >= momento(pr["merged_at"])
