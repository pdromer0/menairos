"""Demo del H2, paso pausa: la primera publicación deja la pausa puesta (T-21).

«La primera publicación deja la pausa puesta y ninguna tarea arranca hasta que Pedro
lanza el orquestador; se comprueba con lo que queda en GitHub, también después de
quitarla» (``hito-2.md``, «Validación funcional»). GitHub no guarda la historia de una
variable, así que contra la demo:

- el PR que publicó el hito está fusionado, y es el único de esa rama;
- Pedro lanzó el orquestador con ``workflow_dispatch`` después, y en esa ejecución
  corrió la sesión;
- entre la fusión y ese lanzamiento ninguna ejecución corrió una sesión;
- ``MENAIROS_PAUSA`` ya no existe;
- el issue de evidencia tiene la pausa puesta y el lanzamiento.
"""

from typing import Any

import ayuda_actas
import pytest
from ayuda_h2 import (
    TOPE,
    Comprobacion,
    dueno,
    ejecuciones,
    evidencia,
    lanzar,
    momento,
    prs,
    sesiones,
    trabajos,
)

from menairos.github import GitHub, GitHubError

PASO = "pausa"
HITO = 1
RAMA_PUBLICACION = f"chore/h{HITO}-spec-publicada"
ORQUESTADOR = ".github/workflows/orquestador.yml"
PAUSA = "MENAIROS_PAUSA"
DE_LA_PAUSA = ("pausa-puesta", "lanzamiento")


def lanzamiento(
    ejecuciones_: list[dict[str, Any]], desde: str, quien: str
) -> dict[str, Any] | None:
    """El primer ``workflow_dispatch`` del orquestador de ``quien`` tras ``desde``."""
    candidatas = [
        e
        for e in ejecuciones_
        if e["event"] == "workflow_dispatch"
        and e["path"] == ORQUESTADOR
        and e["actor"]["login"] == quien
        and momento(e["created_at"]) > momento(desde)
    ]
    return min(candidatas, key=lambda e: momento(e["created_at"]), default=None)


def entre(ejecuciones_: list[dict[str, Any]], desde: str, hasta: str) -> list[dict]:
    """Las ejecuciones creadas después de ``desde`` y antes de ``hasta``."""
    return [
        e
        for e in ejecuciones_
        if momento(desde) < momento(e["created_at"]) < momento(hasta)
    ]


def pausa_puesta(gh: GitHub) -> bool:
    try:
        gh.get(f"repos/{ayuda_actas.REPO_DEMO}/actions/variables/{PAUSA}")
    except GitHubError as error:
        if error.status == 404:
            return False
        raise
    return True


def comprobar(gh: GitHub) -> Comprobacion:
    fallos: list[str] = []
    enlaces: list[str] = []
    publicadas = [p for p in prs(gh) if p["head"]["ref"] == RAMA_PUBLICACION]
    fusionadas = [p for p in publicadas if p.get("merged_at")]
    if len(publicadas) != 1 or len(fusionadas) != 1:
        return Comprobacion(
            resultado="falla",
            enlaces=[p["html_url"] for p in publicadas],
            detalle=[f"No hay un solo PR fusionado de {RAMA_PUBLICACION}."],
        )
    publicacion = fusionadas[0]
    enlaces.append(publicacion["html_url"])
    todas = ejecuciones(gh)
    lanzada = lanzamiento(todas, publicacion["merged_at"], dueno(gh))
    detalle = [f"Publicación en el PR #{publicacion['number']}."]
    if lanzada is None:
        fallos.append("Pedro no lanzó el orquestador después de publicar.")
    else:
        enlaces.append(lanzada["html_url"])
        if not sesiones(trabajos(gh, lanzada["id"])):
            fallos.append("En el lanzamiento de Pedro no corrió ninguna sesión.")
        antes = entre(todas, publicacion["merged_at"], lanzada["created_at"])
        con_sesion = [e for e in antes if sesiones(trabajos(gh, e["id"]))]
        fallos += [
            f"La ejecución {e['id']} corrió una sesión antes del lanzamiento."
            for e in con_sesion
        ]
        detalle.append(
            f"Entre la fusión ({publicacion['merged_at']}) y el lanzamiento de Pedro "
            f"({lanzada['created_at']}) hubo {len(antes)} ejecuciones y ninguna "
            "corrió una sesión; en la de Pedro sí corrió."
            if not con_sesion
            else f"Entre la fusión y el lanzamiento hubo {len(antes)} ejecuciones."
        )
    if pausa_puesta(gh):
        fallos.append(f"{PAUSA} sigue existiendo.")
    else:
        detalle.append(f"{PAUSA} ya no existe.")
    hecha = evidencia(gh)
    fallos += [f for f in hecha.fallos if not f.startswith("Falta el momento")]
    for nombre in DE_LA_PAUSA:
        comentario = hecha.momentos.get(nombre)
        if comentario is None:
            fallos.append(f"Falta el momento {nombre} en la evidencia.")
        else:
            enlaces.append(comentario["html_url"])
    detalle.append(
        f"La pausa puesta y el lanzamiento, en el issue #{hecha.issue['number']} "
        "(reconstruido después, T-21-D8)."
    )
    return Comprobacion(
        resultado="falla" if fallos else "pasa",
        enlaces=enlaces,
        detalle=detalle + fallos,
    )


@pytest.mark.contra_la_demo
@pytest.mark.timeout(TOPE)
def test_contra_la_demo() -> None:
    lanzar(PASO, comprobar)


def _ejecucion(minuto: int, **cambios: Any) -> dict[str, Any]:
    base = {
        "event": "workflow_dispatch",
        "path": ORQUESTADOR,
        "actor": {"login": "duena"},
        "created_at": f"2026-01-01T10:{minuto:02d}:00Z",
    }
    return base | cambios


def test_el_lanzamiento_es_el_primer_dispatch_del_dueno_tras_publicar() -> None:
    desde = "2026-01-01T10:10:00Z"
    antes = _ejecucion(5)
    ajeno = _ejecucion(12, actor={"login": "otra"})
    evento = _ejecucion(13, event="push")
    otro = _ejecucion(14, path=".github/workflows/repaso.yml")
    bueno, tarde = _ejecucion(20), _ejecucion(30)
    todas = [tarde, bueno, otro, evento, ajeno, antes]
    assert lanzamiento(todas, desde, "duena") is bueno
    assert lanzamiento([antes, ajeno], desde, "duena") is None


def test_entre_no_cuenta_los_extremos() -> None:
    todas = [_ejecucion(10), _ejecucion(15), _ejecucion(20)]
    elegidas = entre(todas, "2026-01-01T10:10:00Z", "2026-01-01T10:20:00Z")
    assert [e["created_at"] for e in elegidas] == ["2026-01-01T10:15:00Z"]


def test_el_acta_pasa_en_local() -> None:
    veredicto = ayuda_actas.veredicto_local(PASO, ayuda_actas.leer(PASO))
    assert veredicto.pasa, veredicto.dice
