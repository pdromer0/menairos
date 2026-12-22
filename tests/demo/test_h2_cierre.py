"""Demo del H2, paso cierre: el informe de cierre de la demo (T-21).

«El informe de cierre de la demo trae las métricas de la especificación y capturas de la
web» (``hito-2.md``, «Validación funcional»). Contra la demo, en su ``main``:

- el informe del hito 1 tiene «Métricas de la especificación» con sus seis líneas, y
  ninguna «sin dato» (la demo tiene un informe de revisión de formato 2);
- tiene «Capturas», con al menos una imagen, y cada una está en el repo;
- el PR de cierre está fusionado;
- lo que T-16 dejó para T-21 (anexo de ``hito-2.md``): en la ejecución de ``cerrar``
  que preparó el informe, el paso «Las capturas del cierre» en verde y su artefacto;
  en el PR de cierre, un solo commit de capturas, del publicador (la App), con
  exactamente las imágenes del informe, así que publicar otra vez no añadió otro.
"""

import re

import ayuda_actas
import pytest
from ayuda_h2 import (
    APP_LOGIN,
    TOPE,
    Comprobacion,
    carpeta,
    commit_demo,
    contenido,
    ejecuciones,
    lanzar,
    prs,
    trabajos,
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
CERRAR = ".github/workflows/cerrar.yml"
SESION_CIERRE = "cierre / sesion"
PASO_CAPTURAS = "Las capturas del cierre"
COMMIT_CAPTURAS = f"chore: capturas del cierre del hito {HITO}"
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
    detalle = [
        f"Informe del hito {HITO} con sus {len(LINEAS)} métricas de la "
        f"especificación y {len(imagenes)} capturas.",
    ]
    datos: dict = {}
    if len(cierre) != 1:
        fallos.append(f"No hay un PR fusionado de {RAMA_CIERRE}.")
    else:
        enlaces.append(cierre[0]["html_url"])
        commits = list(
            gh.get_all(
                f"repos/{ayuda_actas.REPO_DEMO}/pulls/{cierre[0]['number']}/commits"
            )
        )
        fallos += faltas_del_commit_de_capturas(gh, commits, imagenes, enlaces)
    fallos += faltas_de_la_ejecucion(gh, enlaces, datos)
    if not fallos:
        detalle.append(
            f"En Actions: el paso «{PASO_CAPTURAS}» en verde, su artefacto "
            f"({datos.get('artefacto')}) y un solo commit de capturas, del publicador, "
            "con las imágenes del informe."
        )
    return Comprobacion(
        resultado="falla" if fallos else "pasa",
        enlaces=enlaces,
        detalle=detalle + fallos,
        datos=datos,
    )


def capturas_de(commits: list[dict]) -> list[dict]:
    """Los commits de capturas del publicador entre los de un PR."""
    return [
        c
        for c in commits
        if c["commit"]["message"].split("\n", 1)[0] == COMMIT_CAPTURAS
        and (c.get("author") or {}).get("login") == APP_LOGIN
    ]


def faltas_del_commit_de_capturas(
    gh: GitHub, commits: list[dict], imagenes: list[str], enlaces: list[str]
) -> list[str]:
    de_capturas = capturas_de(commits)
    if len(de_capturas) != 1:
        return [f"El PR de cierre tiene {len(de_capturas)} commits de capturas, no 1."]
    sha = de_capturas[0]["sha"]
    enlaces.append(url(f"commit/{sha}"))
    tocados = {
        f["filename"]
        for f in gh.get(f"repos/{ayuda_actas.REPO_DEMO}/commits/{sha}")["files"]
    }
    esperados = {f"docs/specs/hito-{HITO}/{i}" for i in imagenes}
    if tocados != esperados:
        return [
            "El commit de capturas no trae las imágenes del informe: "
            f"{sorted(tocados)}."
        ]
    return []


def faltas_de_la_ejecucion(gh: GitHub, enlaces: list[str], datos: dict) -> list[str]:
    """La ejecución de cerrar del informe: su paso de capturas y su artefacto.

    Es la primera que corrió la sesión del cierre.
    """
    for ejecucion in reversed(ejecuciones(gh)):
        if not ejecucion["path"].endswith(CERRAR):
            continue
        sesion = trabajos(gh, ejecucion["id"]).get(SESION_CIERRE)
        if sesion is None or sesion["conclusion"] == "skipped":
            continue
        enlaces.append(sesion["html_url"])
        pasos = {p["name"]: p["conclusion"] for p in sesion.get("steps", [])}
        fallos = []
        if pasos.get(PASO_CAPTURAS) != "success":
            fallos.append(f"El paso «{PASO_CAPTURAS}» no está en verde.")
        artefactos = gh.get(
            f"repos/{ayuda_actas.REPO_DEMO}/actions/runs/{ejecucion['id']}/artifacts"
        )["artifacts"]
        nombres = [a["name"] for a in artefactos if a["name"].startswith("cierre-")]
        if not nombres:
            fallos.append("La ejecución de cerrar no dejó su artefacto.")
        datos |= {"ejecucion_cierre": ejecucion["id"], "artefacto": ", ".join(nombres)}
        return fallos
    return [f"Ninguna ejecución de cerrar corrió «{SESION_CIERRE}»."]


def _commit(mensaje: str, login: str | None) -> dict:
    return {"sha": "0" * 40, "commit": {"message": mensaje}, "author": {"login": login}}


def test_solo_cuenta_el_commit_de_capturas_del_publicador() -> None:
    bueno = _commit(COMMIT_CAPTURAS + "\n\nCuerpo.", APP_LOGIN)
    otros = [
        _commit("docs: informe del hito 1", APP_LOGIN),
        _commit(COMMIT_CAPTURAS, "alguien"),
        _commit(COMMIT_CAPTURAS + " (2)", APP_LOGIN),
    ]
    assert capturas_de([*otros, bueno]) == [bueno]
    assert len(capturas_de([bueno, bueno])) == 2


@pytest.mark.contra_la_demo
@pytest.mark.timeout(TOPE)
def test_contra_la_demo() -> None:
    lanzar(PASO, comprobar)


def test_el_acta_pasa_en_local() -> None:
    veredicto = ayuda_actas.veredicto_local(PASO, ayuda_actas.leer(PASO))
    assert veredicto.pasa, veredicto.dice
