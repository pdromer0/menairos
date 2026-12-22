"""Demo del H2, paso cierre: el informe de cierre de la demo (T-21).

«El informe de cierre de la demo trae las métricas de la especificación y capturas de la
web» (``hito-2.md``, «Validación funcional»). Contra la demo, en su ``main``:

- el informe del hito 1 tiene «Métricas de la especificación» con sus seis líneas, y
  ninguna «sin dato» (la demo tiene un informe de revisión de formato 2);
- tiene «Capturas», con al menos una imagen, y cada una está en el repo;
- el PR de cierre está fusionado.
"""

import re

import ayuda_actas
import pytest
from ayuda_h2 import (
    TOPE,
    Comprobacion,
    carpeta,
    commit_demo,
    contenido,
    lanzar,
    prs,
    url,
)

from menairos.github import GitHub

PASO = "cierre"
HITO = 1
INFORME = f"docs/specs/hito-{HITO}/informe.md"
CAPTURAS = f"docs/specs/hito-{HITO}/capturas"
RAMA_CIERRE = f"chore/h{HITO}-cierre"
LINEAS = (
    "Tiempo de Pedro",
    "Vueltas",
    "Pasadas",
    "Hallazgos",
    "Hallazgos que le llegaron a Pedro",
    "Revocado por Pedro",
)
_IMAGEN = re.compile(r"!\[[^\]]*\]\((capturas/[^)\s]+)\)")


def seccion(texto: str, titulo: str) -> str | None:
    partes = re.split(rf"^## {re.escape(titulo)}\s*$", texto, maxsplit=1, flags=re.M)
    return partes[1].split("\n## ", 1)[0] if len(partes) == 2 else None


def faltas_de_metricas(texto: str) -> list[str]:
    cuerpo = seccion(texto, "Métricas de la especificación")
    if cuerpo is None:
        return ["la sección «Métricas de la especificación»"]
    faltan: list[str] = []
    for nombre in LINEAS:
        linea = re.search(rf"^- \*\*{re.escape(nombre)}:\*\* *(.+)$", cuerpo, re.M)
        if not linea or linea.group(1).strip().startswith("sin dato"):
            faltan.append(nombre)
    return faltan


def comprobar(gh: GitHub) -> Comprobacion:
    sha = commit_demo(gh)
    texto = contenido(gh, INFORME, sha)
    fallos = [f"Falta en las métricas: {n}." for n in faltas_de_metricas(texto)]
    capturas = seccion(texto, "Capturas") or ""
    imagenes = _IMAGEN.findall(capturas)
    en_el_repo = {f["name"] for f in carpeta(gh, CAPTURAS, sha)}
    enlaces = [url(f"blob/{sha}/{INFORME}")]
    if not imagenes:
        fallos.append("El informe no enlaza ninguna captura.")
    for imagen in imagenes:
        nombre = imagen.split("/", 1)[1]
        if nombre not in en_el_repo:
            fallos.append(f"La captura {nombre} no está en {CAPTURAS}.")
        else:
            enlaces.append(url(f"blob/{sha}/{CAPTURAS}/{nombre}"))
    cierre = [
        p for p in prs(gh) if p["head"]["ref"] == RAMA_CIERRE and p.get("merged_at")
    ]
    if len(cierre) != 1:
        fallos.append(f"No hay un PR fusionado de {RAMA_CIERRE}.")
    else:
        enlaces.append(cierre[0]["html_url"])
    detalle = [
        f"Informe del hito {HITO} con sus {len(LINEAS)} métricas de la "
        f"especificación y {len(imagenes)} capturas.",
    ]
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
