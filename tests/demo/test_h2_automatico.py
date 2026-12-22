"""Demo del H2, paso automatico: el hito se construye solo (T-21).

«El hito se construye en automático: la N3 de los dos lenguajes y los tests con
navegador pasan en la sesión» (``hito-2.md``, «Validación funcional»). Contra la demo,
por cada tarea de su ``hito-1.tareas.yaml``:

- su PR es de la App, está fusionado y lo fusionó la App;
- alguna sesión de la tarea lanzó ``scripts/n3.sh`` (las órdenes de su
  ``metricas.json``; el artefacto dura 7 días, y después vale lo que guardó el acta);
- en la cabeza del PR, ``ci`` está en verde y su registro dice «OK» en la N3 de cada
  plantilla de lenguaje de la demo y en ``npm run test:e2e``.

La sesión no deja el resultado de su N3 en el artefacto: que pasa lo dice el ``ci`` del
mismo código, que ejecuta la misma ``scripts/n3.sh``.
"""

import re
from typing import Any

import ayuda_actas
import pytest
from ayuda_h2 import (
    APP_LOGIN,
    TOPE,
    Comprobacion,
    commit_demo,
    contenido,
    lanzar,
    ordenes_de_sesiones,
    prs_de_tareas,
    registro,
    tareas,
    url,
)

from menairos.github import GitHub

PASO = "automatico"
N3 = "scripts/n3.sh"
E2E = "npm run test:e2e"


def plantillas_de_lenguaje(gh: GitHub, ref: str) -> list[str]:
    texto = contenido(gh, "scripts/stack/plantillas.txt", ref)
    return [
        linea.split()[0]
        for linea in texto.splitlines()
        if linea.strip() and not linea.startswith("#")
    ]


def faltas_en_el_registro(texto: str, plantillas: list[str]) -> list[str]:
    """Lo que falta en el registro de ``ci``: el «OK» de cada plantilla y de e2e."""
    faltan = [
        p
        for p in plantillas
        if not re.search(rf"^\S*\s+OK\s+{re.escape(p)}\s*$", texto, re.MULTILINE)
    ]
    if not re.search(rf"^\S*\s+OK\s+{re.escape(E2E)}\s*$", texto, re.MULTILINE):
        faltan.append(E2E)
    return faltan


def ci_de(gh: GitHub, sha: str) -> dict[str, Any] | None:
    datos = gh.get(f"repos/{ayuda_actas.REPO_DEMO}/commits/{sha}/check-runs")
    ci = [c for c in datos["check_runs"] if c["name"] == "ci"]
    return max(ci, key=lambda c: c["started_at"]) if ci else None


def comprobar(gh: GitHub) -> Comprobacion:
    sha = commit_demo(gh)
    plantillas = plantillas_de_lenguaje(gh, sha)
    previa = ayuda_actas.leer(PASO)
    n3_previas: dict[str, list[int]] = (
        dict(previa.datos.get("n3_en", {})) if previa else {}
    )
    sesiones = ordenes_de_sesiones(gh)
    n3_en: dict[str, list[int]] = {}
    for ejecucion, (tarea, _papel, ordenes) in sorted(sesiones.items()):
        if any(N3 in orden for orden in ordenes):
            n3_en.setdefault(tarea, []).append(ejecucion)
    detalle: list[str] = []
    fallos: list[str] = []
    enlaces: list[str] = []
    prs = prs_de_tareas(gh)
    for tarea in [t["id"] for t in tareas(gh, sha)]:
        pr = prs.get(tarea)
        if pr is None:
            fallos.append(f"{tarea}: no tiene PR de la App.")
            continue
        enlaces.append(pr["html_url"])
        if (
            not pr.get("merged_at")
            or (pr.get("merged_by") or {}).get("login") != APP_LOGIN
        ):
            fallos.append(f"{tarea} (#{pr['number']}): no lo fusionó la App.")
        corridas = n3_en.get(tarea) or n3_previas.get(tarea) or []
        if corridas:
            n3_en[tarea] = corridas
            enlaces.append(url(f"actions/runs/{corridas[-1]}"))
        else:
            fallos.append(f"{tarea}: ninguna sesión lanzó {N3}.")
        ci = ci_de(gh, pr["head"]["sha"])
        if ci is None or ci["conclusion"] != "success":
            fallos.append(
                f"{tarea} (#{pr['number']}): ci no está en verde en su cabeza."
            )
            continue
        enlaces.append(ci["html_url"])
        faltan = faltas_en_el_registro(registro(ci["id"]), plantillas)
        if faltan:
            fallos.append(f"{tarea}: al registro de ci le falta el OK de {faltan}.")
        else:
            detalle.append(
                f"{tarea} (#{pr['number']}): fusionado por la App; la sesión lanzó la "
                f"N3; ci en verde con {', '.join(plantillas)} y {E2E}."
            )
    return Comprobacion(
        resultado="falla" if fallos else "pasa",
        enlaces=enlaces,
        detalle=detalle + fallos,
        datos={"n3_en": n3_en},
    )


@pytest.mark.contra_la_demo
@pytest.mark.timeout(TOPE)
def test_contra_la_demo() -> None:
    lanzar(PASO, comprobar)


def test_el_acta_pasa_en_local() -> None:
    veredicto = ayuda_actas.veredicto_local(PASO, ayuda_actas.leer(PASO))
    assert veredicto.pasa, veredicto.dice
