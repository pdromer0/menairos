"""Demo del H1, pasos 5 y 6: con la pausa no arranca nada; al quitarla, sigue (T-20).

«Con `MENAIROS_PAUSA` el orquestador no lanza nada; al quitarla, sigue donde estaba»
(`hito-1.md`, «Validación funcional»; R-20, R-23 y R-37). La pausa cae sobre la tercera
tarea: Pedro la pone entre el arranque de su sesión relanzada tras el escalado y la
fusión de su PR, el PR se revisa y se fusiona igual (R-17 y R-18), y la cuarta no
arranca hasta que Pedro quita la pausa y lanza el orquestador con `workflow_dispatch`.

Es una prueba externa y solo lee GitHub. La pausa es una variable que Pedro borra, así
que sus horas se leen del registro que apunta el agente (`MENAIROS_PAUSA_REGISTRO`, por
defecto `.cache/menairos/pausa-t20.txt`). Los plazos que fija T-20:

- hasta `PLAZO_EVENTO` desde el dispatch hasta que existe su ejecución;
- hasta `PLAZO_SESION` desde el dispatch hasta que arranca la sesión de la cuarta
  tarea, sin esperar al repaso (la sesión sale de la ejecución del dispatch).
"""

import os
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from ayuda_h1 import (
    RAMAS,
    REPO,
    cliente,
    ejecuciones,
    esperar,
    momento,
    pr_de,
    trabajos,
)

from menairos.github import GitHub

pytestmark = pytest.mark.externa

PLAZO_EVENTO = 120.0
"""Segundos desde el dispatch hasta que existe su ejecución."""
PLAZO_SESION = 600.0
"""Segundos desde el dispatch hasta que arranca la sesión de la cuarta tarea."""
SESION = "sesion / sesion"
REGISTRO = Path(
    os.environ.get(
        "MENAIROS_PAUSA_REGISTRO",
        str(Path(__file__).parents[2] / ".cache" / "menairos" / "pausa-t20.txt"),
    )
)
LANZADORES = ("orquestador.yml", "repaso.yml")
"""Los workflows a los que para la pausa (R-17 y R-18)."""


def _registro() -> dict[str, str]:
    assert REGISTRO.is_file(), f"falta el registro de la pausa: {REGISTRO}"
    hechos: dict[str, str] = {}
    for linea in REGISTRO.read_text(encoding="utf-8").splitlines():
        clave, _, valor = linea.partition("=")
        hechos[clave.strip()] = valor.strip()
    return hechos


def _hora(registro: dict[str, str], clave: str) -> datetime:
    assert registro.get(clave), f"el registro no tiene {clave}"
    return momento(registro[clave])


def _sesiones_desde(
    gh: GitHub, desde: datetime, hasta: datetime | None = None
) -> list[tuple[str, str, datetime]]:
    """Las sesiones de los lanzadores que arrancaron en ``[desde, hasta)``."""
    encontradas: list[tuple[str, str, datetime]] = []
    for workflow in LANZADORES:
        for ejecucion in ejecuciones(gh, workflow):
            if momento(ejecucion["created_at"]) < desde:
                continue
            sesion = trabajos(gh, ejecucion["id"]).get(SESION)
            if sesion is None or not sesion.get("started_at"):
                continue
            inicio = momento(sesion["started_at"])
            if inicio >= desde and (hasta is None or inicio < hasta):
                encontradas.append((workflow, ejecucion["event"], inicio))
    return encontradas


def _dispatch_tras(gh: GitHub, fusion: datetime) -> dict[str, Any] | None:
    """El primer ``workflow_dispatch`` del orquestador tras la fusión de la tercera."""
    lanzados = [
        e
        for e in ejecuciones(gh, "orquestador.yml", event="workflow_dispatch")
        if momento(e["created_at"]) > fusion
    ]
    return min(lanzados, key=lambda e: e["created_at"]) if lanzados else None


def test_la_pausa_cae_en_la_ventana_de_la_tercera_y_su_pr_se_fusiona_igual() -> None:
    registro = _registro()
    inicio = _hora(registro, "sesion_relanzada_T03_inicio")
    pausa = _hora(registro, "pausa_puesta")
    abierto = _hora(registro, "pr_T03_abierto")
    fusion = _hora(registro, "pr_T03_fusionado")
    assert inicio < pausa < abierto < fusion, "la pausa se puso fuera de su ventana"
    pr = pr_de(cliente(), RAMAS["T-03"])
    assert pr["merged"] is True
    assert momento(pr["merged_at"]) == fusion
    assert momento(pr["created_at"]) == abierto


def test_con_la_pausa_puesta_no_arranca_ninguna_sesion_tras_la_fusion() -> None:
    gh = cliente()
    registro = _registro()
    fusion = _hora(registro, "pr_T03_fusionado")
    dispatch = _dispatch_tras(gh, fusion)
    limite = momento(dispatch["created_at"]) if dispatch else None
    assert _sesiones_desde(gh, fusion, limite) == []
    cuarta = pr_de_cuarta(gh)
    assert cuarta is None or limite is not None, "la cuarta arrancó con la pausa"


def pr_de_cuarta(gh: GitHub) -> dict[str, Any] | None:
    prs = gh.get_all(
        f"repos/{REPO}/pulls",
        {"head": f"pdromer0:{RAMAS['T-04']}", "state": "all"},
    )
    return prs[0] if prs else None


@pytest.mark.timeout(PLAZO_EVENTO + PLAZO_SESION + 120)
def test_al_quitarla_la_cuarta_arranca_con_el_dispatch_sin_esperar_al_repaso() -> None:
    gh = cliente()
    fusion = _hora(_registro(), "pr_T03_fusionado")
    dispatch = esperar(
        lambda: _dispatch_tras(gh, fusion),
        plazo=PLAZO_EVENTO,
        que="el workflow_dispatch del orquestador tras la fusión de T-03",
    )
    lanzado = momento(dispatch["created_at"])
    assert dispatch["triggering_actor"]["login"] == "pdromer0"

    def sesion_de_la_cuarta() -> datetime | None:
        sesion = trabajos(gh, dispatch["id"]).get(SESION)
        if sesion and sesion.get("started_at"):
            return momento(sesion["started_at"])
        return None

    inicio = esperar(
        sesion_de_la_cuarta,
        plazo=PLAZO_SESION,
        que="la sesión de la cuarta tarea en la ejecución del dispatch",
    )
    assert 0 <= (inicio - lanzado).total_seconds() <= PLAZO_SESION
    # La cuarta sale de la ejecución del dispatch, no del repaso: ninguna ejecución del
    # repaso lanzó una sesión desde la fusión.
    repaso = [e for e in _sesiones_desde(gh, fusion) if e[0] == "repaso.yml"]
    assert repaso == []
    cuarta = esperar(
        lambda: pr_de_cuarta(gh),
        plazo=PLAZO_SESION,
        que="el PR de la cuarta tarea",
    )
    assert momento(cuarta["created_at"]) > lanzado
