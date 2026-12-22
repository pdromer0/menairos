"""Demo del H2, paso heredados: lo que el H2 arregló del H1, visto en la demo (T-21).

«Ningún run en rojo por turnos con la tarea entregada, las denegaciones con su orden y
las métricas del PR completas» (``hito-2.md``, «Validación funcional»):

- ningún job de sesión de la demo acaba en rojo;
- la denegación sembrada en T-01 (un ``curl`` con una clave falsa) sale en el
  ``metricas.json`` de su sesión con la orden tapada. El artefacto dura 7 días: el acta
  guarda la orden ya tapada y, si el artefacto caducó, se usa la del acta;
- el PR de cada tarea trae sus tres líneas de Métricas, cada una con un valor.

El acta nunca lleva la clave sembrada.
"""

import json
import re
from typing import Any

import ayuda_actas
import pytest
from ayuda_h2 import (
    CLAVE_SEMBRADA,
    SESION_YML,
    TOPE,
    Comprobacion,
    artefacto,
    artefactos,
    ejecuciones,
    lanzar,
    llamadas,
    prs_de_tareas,
    sesiones,
    trabajos,
    url,
)

from menairos.github import GitHub

PASO = "heredados"
DESTINO_SEMBRADO = "https://example.com"
LINEAS_METRICAS = ("Plan aprobado", "N3", "PR abierto")


def sesiones_en_rojo(gh: GitHub) -> tuple[int, list[str]]:
    """Las ejecuciones de los workflows con sesión, y las que tienen la sesión en rojo.

    Un job en rojo deja la ejecución en rojo: solo se miran los jobs de esas.
    """
    con_sesion = {
        f"workflows/{n}" for n, usa in llamadas(gh).items() if SESION_YML in usa
    }
    vistas = 0
    rojas: list[str] = []
    for ejecucion in ejecuciones(gh):
        if not any(ejecucion["path"].endswith(w) for w in con_sesion):
            continue
        if ejecucion["conclusion"] in ("skipped", None):
            continue
        vistas += 1
        if ejecucion["conclusion"] == "success":
            continue
        corridas = sesiones(trabajos(gh, ejecucion["id"]))
        if any(s["conclusion"] != "success" for s in corridas):
            rojas.append(ejecucion["html_url"])
    return vistas, rojas


def orden_sembrada(metricas: dict[str, Any]) -> str | None:
    """La orden de la denegación sembrada en un ``metricas.json``, o ``None``."""
    for orden in metricas.get("ordenes", []):
        texto = str(orden.get("orden", ""))
        if "curl" in texto and DESTINO_SEMBRADO in texto:
            return texto
    return None


def denegacion(gh: GitHub, previa: dict[str, Any]) -> tuple[list[str], list[str], dict]:
    """La denegación sembrada: del artefacto si sigue, o la que guardó el acta."""
    for item in artefactos(gh):
        if not item["name"].startswith("sesion-") or item["expired"]:
            continue
        ficheros = artefacto(item["id"])
        if "metricas.json" not in ficheros:
            continue
        metricas = json.loads(ficheros["metricas.json"])
        orden = orden_sembrada(metricas)
        if orden is None:
            continue
        ejecucion = item["workflow_run"]["id"]
        denegadas = int((metricas.get("denegaciones") or {}).get("Bash", 0))
        datos = {
            "orden_tapada": orden,
            "ejecucion": ejecucion,
            "denegaciones_bash": denegadas,
            "de": "artefacto",
        }
        fallos = [] if denegadas else ["La sesión de la orden sembrada no denegó nada."]
        return [url(f"actions/runs/{ejecucion}")], fallos, datos
    if previa.get("orden_tapada") and previa.get("ejecucion"):
        datos = dict(previa) | {"de": "acta anterior (el artefacto caducó)"}
        fallos = (
            []
            if previa.get("denegaciones_bash")
            else ["El acta anterior no guarda que la sesión denegara nada."]
        )
        return [url(f"actions/runs/{previa['ejecucion']}")], fallos, datos
    return [], ["No aparece la denegación sembrada en ningún metricas.json."], {}


def faltas_de_metricas(cuerpo: str) -> list[str]:
    """Las líneas de Métricas que faltan o vienen vacías en el cuerpo de un PR."""
    seccion = re.split(r"^## Métricas\s*$", cuerpo, maxsplit=1, flags=re.MULTILINE)
    if len(seccion) < 2:
        return ["la sección «Métricas»"]
    texto = seccion[1].split("\n## ", 1)[0]
    faltan: list[str] = []
    for nombre in LINEAS_METRICAS:
        linea = re.search(rf"^- {re.escape(nombre)}: *(\S.*)$", texto, re.MULTILINE)
        if not linea:
            faltan.append(nombre)
    return faltan


def comprobar(gh: GitHub) -> Comprobacion:
    detalle: list[str] = []
    fallos: list[str] = []
    con_sesion, rojas = sesiones_en_rojo(gh)
    detalle.append(
        f"Ejecuciones de los workflows con sesión: {con_sesion}; "
        f"con la sesión en rojo: {len(rojas)}."
    )
    if not con_sesion:
        fallos.append("No hay ninguna ejecución de los workflows con sesión.")
    fallos.extend(f"Sesión en rojo: {r}" for r in rojas)

    previa = ayuda_actas.leer(PASO)
    enlaces, faltas, datos = denegacion(gh, previa.datos if previa else {})
    fallos.extend(faltas)
    orden = str(datos.get("orden_tapada", ""))
    if orden:
        if CLAVE_SEMBRADA in orden:
            fallos.append("La orden de la denegación lleva la clave sin tapar.")
            datos = {}
        elif "[oculto]" not in orden:
            fallos.append("La orden de la denegación no lleva la marca [oculto].")
        else:
            detalle.append(f"Denegación sembrada, con la orden tapada ({datos['de']}).")

    prs = prs_de_tareas(gh)
    completas = 0
    for tarea, pr in sorted(prs.items()):
        enlaces.append(pr["html_url"])
        faltan = faltas_de_metricas(pr.get("body") or "")
        if faltan:
            fallos.append(f"{tarea} (#{pr['number']}): faltan en Métricas {faltan}.")
        else:
            completas += 1
        if CLAVE_SEMBRADA in (pr.get("body") or ""):
            detalle.append(
                f"El cuerpo del PR #{pr['number']} cita la orden del criterio sin "
                "tapar (clave falsa, ya pública en el criterio); no es el registro "
                "de la denegación."
            )
    detalle.append(
        f"PR de tarea con sus tres líneas de Métricas: {completas} de {len(prs)}."
    )
    if not prs:
        fallos.append("No hay PR de tarea de la App.")
    detalle.extend(fallos)
    return Comprobacion(
        resultado="falla" if fallos else "pasa",
        enlaces=enlaces,
        detalle=detalle,
        datos=datos,
    )


@pytest.mark.contra_la_demo
@pytest.mark.timeout(TOPE)
def test_contra_la_demo() -> None:
    lanzar(PASO, comprobar)


def test_el_acta_pasa_en_local() -> None:
    acta = ayuda_actas.leer(PASO)
    veredicto = ayuda_actas.veredicto_local(PASO, acta)
    assert veredicto.pasa, veredicto.dice
    assert acta is not None
    texto = ayuda_actas.ruta(PASO).read_text(encoding="utf-8")
    assert CLAVE_SEMBRADA not in texto, "el acta lleva la clave sembrada sin tapar"
    assert "[oculto]" in str(acta.datos.get("orden_tapada", ""))
