"""Demo del H2, paso plugins: ``frontend-design`` llega a la sesión, fijado (T-21).

«`frontend-design` llega a la sesión, fijado a su commit» (``hito-2.md``, «Validación
funcional»). La plantilla ``typescript-node`` solo lo recomienda, y la demo no lo añadió
a ``plugins_terceros``: Pedro decidió el 2026-12-22 dejar el paso «sin probar» y
probarlo en el piloto web (``T-21.yaml``). Contra la demo:

- sin ``frontend-design`` en ``plugins_terceros``, el acta sale ``sin-probar``, con el
  enlace al ``menairos.toml`` de la demo en su commit;
- con él, se comprueba de verdad: fijado a un commit y con el paso «Plugins de terceros»
  en verde en la última sesión.
"""

import re
from typing import Any

import ayuda_actas
import pytest
from ayuda_h2 import (
    SESION,
    SESION_YML,
    TOPE,
    Comprobacion,
    commit_demo,
    ejecuciones,
    lanzar,
    llamadas,
    registro,
    toml_de_la_demo,
    trabajos,
    url,
)

from menairos.github import GitHub

PASO = "plugins"
PLUGIN = "frontend-design"
PASO_DEL_JOB = "Plugins de terceros"
CARGA = "Carga {}:"
"""Lo que dice el paso por cada plugin que carga (T-13)."""
_COMMIT = re.compile(r"^[0-9a-f]{40}$")


def ultima_sesion(gh: GitHub) -> dict[str, Any] | None:
    """El job de la sesión más reciente que llegó a arrancar."""
    con_sesion = {
        f"workflows/{n}" for n, usa in llamadas(gh).items() if SESION_YML in usa
    }
    for ejecucion in ejecuciones(gh, status="success"):
        if not any(ejecucion["path"].endswith(w) for w in con_sesion):
            continue
        sesion = trabajos(gh, ejecucion["id"]).get(SESION)
        if sesion is not None and sesion["conclusion"] == "success":
            return sesion
    return None


def comprobar(gh: GitHub) -> Comprobacion:
    sha = commit_demo(gh)
    enlace = url(f"blob/{sha}/menairos.toml")
    terceros = toml_de_la_demo(gh, sha).get("plugins_terceros") or []
    plugin = next((p for p in terceros if p.get("nombre") == PLUGIN), None)
    if plugin is None:
        return Comprobacion(
            resultado="sin-probar",
            enlaces=[enlace],
            detalle=[
                f"La demo no tiene {PLUGIN} en plugins_terceros: la plantilla "
                "typescript-node solo lo recomienda.",
                "Decisión de Pedro (2026-12-22): sin probar en la demo; se prueba "
                "en el piloto web.",
            ],
        )
    fallos: list[str] = []
    if not _COMMIT.match(str(plugin.get("commit", ""))):
        fallos.append(f"{PLUGIN} no está fijado a un commit.")
    if "automatico" not in plugin.get("modos", []):
        fallos.append(f"{PLUGIN} no está admitido en el modo automático.")
    sesion = ultima_sesion(gh)
    enlaces = [enlace]
    if sesion is None:
        fallos.append("No hay ninguna sesión en verde.")
    else:
        enlaces.append(sesion["html_url"])
        pasos = {p["name"]: p["conclusion"] for p in sesion.get("steps", [])}
        if pasos.get(PASO_DEL_JOB) != "success":
            fallos.append(f"El paso «{PASO_DEL_JOB}» de la sesión no está en verde.")
        elif CARGA.format(PLUGIN) not in registro(sesion["id"]):
            fallos.append(f"El paso «{PASO_DEL_JOB}» no cargó {PLUGIN}.")
    detalle = [f"{PLUGIN} en plugins_terceros, fijado a {plugin.get('commit')}."]
    return Comprobacion(
        resultado="falla" if fallos else "pasa",
        enlaces=enlaces,
        detalle=detalle + fallos,
    )


@pytest.mark.contra_la_demo
@pytest.mark.timeout(TOPE)
def test_contra_la_demo() -> None:
    lanzar(PASO, comprobar)


def test_el_acta_pasa_en_local() -> None:
    veredicto = ayuda_actas.veredicto_local(PASO, ayuda_actas.leer(PASO))
    assert veredicto.pasa, veredicto.dice
