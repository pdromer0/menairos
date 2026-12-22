"""Demo del H2, escenario del conflicto: un PR de tarea en conflicto con main (T-21).

Va aparte de las ocho ✅ y de la validación funcional (plan de T-21, E4). Pedro fusionó
dos PR suyos que tocan lo que reescribía la última tarea: el #13 (el ``<title>``) no
provocó conflicto, porque T-04 puso el año desde otro fichero; el #15 (``as const`` en
``useLecturas``) dejó en conflicto el PR de T-04, ya abierto y con sus checks en verde.
Contra la demo, el acta guarda:

- si el PR de la tarea nació en conflicto o entró después (el #15 se fusionó antes o
  después de abrirse el PR);
- qué lo despertó: ninguna sesión arrancó entre la fusión del #15 y la corrección, que
  salió de un ``workflow_dispatch`` de Pedro (lo que pide arreglar el #190);
- que la fusión pidió la corrección (``fusionar / decidir`` y luego la sesión) y que la
  corrección conservó los dos cambios: el ``as const`` del #15 y el título de T-04.

Pasa si el PR de la tarea se fusionó y conserva los dos cambios; lo demás es dato.
"""

import re

import ayuda_actas
import pytest
from ayuda_h2 import (
    SESION_YML,
    TOPE,
    Comprobacion,
    contenido,
    ejecuciones,
    lanzar,
    llamadas,
    momento,
    prs_de_tareas,
    sesiones,
    trabajos,
    url,
)

from menairos.github import GitHub, GitHubError

PASO = "conflicto"
TAREA = "T-04"
CORRECCION = "correccion / sesion"
"""El job de la sesión que corrige (no la de revisión ni la de otra tarea)."""
PR_DE_PEDRO = 15
"""El PR de Pedro que dejó en conflicto el de la tarea (el segundo intento)."""
INTENTOS = (13, 15)
FICHERO = "web/src/lecturas.tsx"
CAMBIO_DE_PEDRO = re.compile(r"return \{ estado, despachar[^}]*\} as const;")
CAMBIO_DE_LA_TAREA = "web/src/titulo.ts"
DUENO = ayuda_actas.REPO_DEMO.split("/")[0]


def quien(ejecucion: dict) -> str:
    """Quién lanzó una ejecución: Pedro (el dueño del repo), la App u otro."""
    login = ejecucion["actor"]["login"]
    return (
        "Pedro" if login == DUENO else "la App" if login.endswith("[bot]") else "otro"
    )


def comprobar(gh: GitHub) -> Comprobacion:
    repo = f"repos/{ayuda_actas.REPO_DEMO}"
    tarea = prs_de_tareas(gh)[TAREA]
    pedro = gh.get(f"{repo}/pulls/{PR_DE_PEDRO}")
    abierto, en_conflicto = momento(tarea["created_at"]), momento(pedro["merged_at"])
    con_sesion = {
        f"workflows/{n}" for n, usa in llamadas(gh).items() if SESION_YML in usa
    }
    correccion = None
    dormidas = 0
    for ejecucion in reversed(ejecuciones(gh)):
        if momento(ejecucion["created_at"]) <= en_conflicto:
            continue
        if not any(ejecucion["path"].endswith(w) for w in con_sesion):
            continue
        if ejecucion["conclusion"] in ("skipped", None):
            continue
        trabajos_ = trabajos(gh, ejecucion["id"])
        if any(s["name"] == CORRECCION for s in sesiones(trabajos_)):
            correccion = (ejecucion, trabajos_)
            break
        dormidas += 1
    fallos: list[str] = []
    enlaces = [pedro["html_url"], tarea["html_url"]]
    datos: dict = {
        "intentos": [f"#{n}" for n in INTENTOS],
        "nacio_en_conflicto": en_conflicto < abierto,
        "pr_tarea_abierto": tarea["created_at"],
        "pr_pedro_fusionado": pedro["merged_at"],
        "ejecuciones_sin_sesion_entre_medias": dormidas,
    }
    if correccion is None:
        fallos.append("No arrancó ninguna corrección después del conflicto.")
    else:
        ejecucion, trabajos_ = correccion
        enlaces.append(url(f"actions/runs/{ejecucion['id']}"))
        decidir = trabajos_.get("fusionar / decidir")
        datos |= {
            "despertada_por": f"{ejecucion['event']} de {quien(ejecucion)}",
            "ejecucion_correccion": ejecucion["id"],
            "decidir": decidir["completed_at"] if decidir else None,
            "sesion": trabajos_[CORRECCION]["started_at"],
        }
        if decidir is None or decidir["conclusion"] != "success":
            fallos.append("La corrección no salió de fusionar / decidir.")
    if not tarea.get("merged_at"):
        fallos.append(f"El PR de {TAREA} no se fusionó.")
    else:
        sha = tarea["merge_commit_sha"]
        enlaces.append(url(f"commit/{sha}"))
        if not CAMBIO_DE_PEDRO.search(contenido(gh, FICHERO, sha)):
            fallos.append(f"La fusión perdió el cambio del #{PR_DE_PEDRO}.")
        try:
            contenido(gh, CAMBIO_DE_LA_TAREA, sha)
        except GitHubError:
            fallos.append(f"La fusión perdió el cambio de {TAREA}.")
    detalle = [
        f"El #{INTENTOS[0]} no provocó conflicto: {TAREA} no tocó la misma línea.",
        f"El PR de {TAREA} (#{tarea['number']}) "
        + (
            "nació en conflicto."
            if datos["nacio_en_conflicto"]
            else f"se abrió antes de fusionarse el #{PR_DE_PEDRO} y entró en conflicto "
            "después."
        ),
        f"Ejecuciones con sesión posible sin arrancar ninguna, entre el conflicto y la "
        f"corrección: {dormidas}.",
    ]
    if correccion is not None:
        detalle.append(
            f"La corrección la despertó un {datos['despertada_por']} (#190)."
        )
    if not fallos:
        detalle.append(f"La fusión de {TAREA} conserva los dos cambios.")
    return Comprobacion(
        resultado="falla" if fallos else "pasa",
        enlaces=enlaces,
        detalle=detalle + fallos,
        datos=datos,
    )


@pytest.mark.contra_la_demo
@pytest.mark.timeout(TOPE)
def test_contra_la_demo() -> None:
    lanzar(PASO, comprobar)


def test_el_acta_pasa_en_local() -> None:
    veredicto = ayuda_actas.veredicto_local(PASO, ayuda_actas.leer(PASO))
    assert veredicto.pasa, veredicto.dice
