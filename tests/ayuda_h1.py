"""Ayudas de las pruebas externas de la demo del H1 (T-20, R-18).

Las ``tests/demo/test_h1_*.py`` leen el repo de la demo en GitHub de verdad. Solo leen:
el cliente es de solo lectura, así que ninguna prueba puede escribir. Las pone en marcha
quien las lanza, con ``MENAIROS_PRUEBAS_EXTERNAS=1`` y la sesión de ``gh`` de Pedro.
"""

import os
import re
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

import pytest

from menairos.github import GitHub

REPO = os.environ.get("MENAIROS_DEMO_REPO", "pdromer0/menairos-demo-h1")
DUENO = REPO.split("/")[0]
APP_LOGIN = "menairos-agente[bot]"
APP_USER_ID = 362780672
APP_INTEGRATION = 5980951
ACTIONS_INTEGRATION = 15368
RAMAS = {
    "T-01": "feat/h1-saludo",
    "T-02": "feat/h1-codigo",
    "T-03": "feat/h1-redondeo",
    "T-04": "feat/h1-resumen",
}
CHECKS = {
    "ci": ACTIONS_INTEGRATION,
    "revision": APP_INTEGRATION,
    "politica": APP_INTEGRATION,
}
"""Los tres checks obligatorios de una tarea y la App que crea cada uno."""


def cliente() -> GitHub:
    """Un cliente de GitHub que no puede escribir."""
    return GitHub(read_only=True)


def momento(texto: str) -> datetime:
    return datetime.fromisoformat(texto.replace("Z", "+00:00"))


def issue_de(gh: GitHub, tarea: str) -> dict[str, Any]:
    """El issue de una tarea, por la marca que le pone ``spec publicar``."""
    marca = re.compile(rf"<!-- menairos:tarea={re.escape(tarea)} ")
    todos = gh.get_all(f"repos/{REPO}/issues", {"state": "all"})
    encontrados = [
        i
        for i in todos
        if "pull_request" not in i and marca.search(i.get("body") or "")
    ]
    assert len(encontrados) == 1, f"issues de {tarea}: {len(encontrados)}"
    return encontrados[0]


def pr_de(gh: GitHub, rama: str) -> dict[str, Any]:
    """El PR de una rama (con ``dueño:``: sin él, GitHub ignora el filtro)."""
    prs = gh.get_all(f"repos/{REPO}/pulls", {"head": f"{DUENO}:{rama}", "state": "all"})
    assert len(prs) == 1, f"PR de {rama}: {len(prs)}"
    return gh.get(f"repos/{REPO}/pulls/{prs[0]['number']}")


def checks(gh: GitHub, sha: str) -> dict[str, dict[str, Any]]:
    """Los check-runs de un commit, el más reciente de cada nombre."""
    datos = gh.get(f"repos/{REPO}/commits/{sha}/check-runs", {"per_page": 100})
    ultimos: dict[str, dict[str, Any]] = {}
    for run in datos["check_runs"]:
        previo = ultimos.get(run["name"])
        if previo is None or run["started_at"] >= previo["started_at"]:
            ultimos[run["name"]] = run
    return ultimos


def eventos(gh: GitHub, numero: int) -> list[dict[str, Any]]:
    return gh.get_all(f"repos/{REPO}/issues/{numero}/events")


def ejecuciones(gh: GitHub, workflow: str, **filtros: Any) -> list[dict[str, Any]]:
    """Las ejecuciones de un workflow, la más reciente primero."""
    datos = gh.get(
        f"repos/{REPO}/actions/workflows/{workflow}/runs",
        {"per_page": 100, **filtros},
    )
    return list(datos["workflow_runs"])


def trabajos(gh: GitHub, ejecucion: int) -> dict[str, dict[str, Any]]:
    datos = gh.get(f"repos/{REPO}/actions/runs/{ejecucion}/jobs", {"per_page": 100})
    return {j["name"]: j for j in datos["jobs"]}


def esperar(
    condicion: Callable[[], Any],
    *,
    plazo: float,
    cada: float = 15.0,
    que: str,
) -> Any:
    """Repite ``condicion`` hasta que es cierta o pasa ``plazo`` (si no, falla)."""
    limite = time.monotonic() + plazo
    while True:
        resultado = condicion()
        if resultado:
            return resultado
        if time.monotonic() >= limite:
            pytest.fail(f"Pasaron {plazo:.0f} s sin que ocurriera: {que}")
        time.sleep(cada)
