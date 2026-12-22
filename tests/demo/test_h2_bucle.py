"""Demo del H2, paso bucle: ``/validar-spec`` termina solo, con la siembra (T-21).

«`/validar-spec` termina solo, con un informe único e ids con prefijo; el hallazgo de
Pedro sembrado le llega sin que lo resuelva el solucionador» (``hito-2.md``, «Validación
funcional»). Contra la demo, en su ``main``:

- un solo informe de revisión, cerrado («En curso: no») y sin paradas;
- todos los hallazgos con el prefijo de su validación (``V1-``);
- el delegable sembrado, de clase ``contradiccion-interna``, lo decidió el solucionador
  y Pedro lo revocó: está en ``revocados`` y en el informe dice «Decidido por: pedro»;
- el de Pedro le llegó (``de-pedro``, o decidido por Pedro);
- el PR que publicó la especificación está fusionado.

En la demo, el solucionador resolvió él solo el hallazgo de Pedro (V1-R-11). Pedro
decidió el 2026-12-22 sustituir la repetición por un test automático del arreglo (#191):
el paso sale ``sustituida`` si ese test existe (``SUSTITUCION``) y lo demás pasa
(``T-21.yaml``).
"""

import json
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

PASO = "bucle"
HITO = 1
SIEMBRA = {"de_pedro": "V1-R-11", "delegable": "V1-R-10"}
"""Los ids que sacó el informe de la demo para los dos hallazgos sembrados."""
SUSTITUCION: str | None = (
    "tests/test_bucle_escalado.py::"
    "test_contradice_a_pedro_resuelto_acaba_escalado_y_lo_delegable_se_resuelve"
)
"""El test del arreglo #191 que sustituye a la repetición del bucle (``tests/…::…``)."""
INFORME = f"docs/specs/revision-hito-{HITO}.md"
METRICAS = f".menairos/metricas-hito-{HITO}.json"
RAMA_PUBLICAR = f"chore/h{HITO}-spec-publicada"
_ENTRADA = re.compile(r"^- \*\*(\S+)\*\* · ", re.MULTILINE)
_INFORME = re.compile(r"^revision-hito-\d+\.md$")


def entradas(texto: str) -> dict[str, str]:
    """Cada hallazgo del informe con su bloque de texto."""
    marcas = list(_ENTRADA.finditer(texto))
    bloques: dict[str, str] = {}
    for i, marca in enumerate(marcas):
        fin = marcas[i + 1].start() if i + 1 < len(marcas) else len(texto)
        bloque = texto[marca.start() : fin].split("\n## ", 1)[0]
        bloques[marca.group(1)] = bloque
    return bloques


def campo(bloque: str, nombre: str) -> str:
    encontrado = re.search(rf"^\s+\*\*{re.escape(nombre)}:\*\* *(.*)$", bloque, re.M)
    return encontrado.group(1).strip() if encontrado else ""


def comprobar(gh: GitHub) -> Comprobacion:
    sha = commit_demo(gh)
    detalle: list[str] = []
    fallos: list[str] = []
    informes = [
        f["name"] for f in carpeta(gh, "docs/specs", sha) if _INFORME.match(f["name"])
    ]
    if informes != [INFORME.rsplit("/", 1)[1]]:
        fallos.append(f"Se esperaba un solo informe ({INFORME}); hay {informes}.")
    texto = contenido(gh, INFORME, sha)
    if "**En curso:** no." not in texto:
        fallos.append("El informe sigue «En curso».")
    if "sin paradas" not in texto.split("\n## ", 2)[1]:
        fallos.append("El resumen no dice «sin paradas»: el bucle no terminó solo.")
    hallazgos = entradas(texto)
    sin_prefijo = sorted(i for i in hallazgos if not i.startswith("V1-"))
    if not hallazgos:
        fallos.append("El informe no tiene hallazgos.")
    if sin_prefijo:
        fallos.append(f"Ids sin el prefijo V1-: {sin_prefijo}.")
    detalle.append(
        f"Un informe, cerrado y sin paradas, con {len(hallazgos)} hallazgos V1-."
    )

    revocados = json.loads(contenido(gh, METRICAS, sha)).get("revocados", [])
    delegable = hallazgos.get(SIEMBRA["delegable"], "")
    if campo(delegable, "Clase") != "contradiccion-interna":
        fallos.append(f"{SIEMBRA['delegable']} no es una contradiccion-interna.")
    if (
        SIEMBRA["delegable"] not in revocados
        or campo(delegable, "Decidido por") != "pedro"
    ):
        fallos.append(f"Pedro no revocó {SIEMBRA['delegable']}.")
    else:
        detalle.append(
            f"Delegable {SIEMBRA['delegable']}: lo decidió el solucionador y "
            "Pedro lo revocó."
        )

    de_pedro = hallazgos.get(SIEMBRA["de_pedro"], "")
    quien = campo(de_pedro, "Decidido por")
    estado = campo(de_pedro, "Estado")
    resultado = "pasa"
    sustituida_por = None
    if not de_pedro:
        fallos.append(f"El revisor no sacó {SIEMBRA['de_pedro']}.")
    elif quien == "pedro" or estado.startswith("de-pedro"):
        detalle.append(f"De Pedro {SIEMBRA['de_pedro']}: le llegó ({estado}).")
    elif SUSTITUCION is None:
        fallos.append(
            f"De Pedro {SIEMBRA['de_pedro']}: lo decidió el solucionador "
            f"({campo(de_pedro, 'Clase')}), y aún no está el test que lo "
            "sustituye (#191)."
        )
    else:
        resultado, sustituida_por = "sustituida", SUSTITUCION
        detalle.append(
            f"De Pedro {SIEMBRA['de_pedro']}: lo decidió el solucionador "
            f"({campo(de_pedro, 'Clase')}). Lo sustituye {SUSTITUCION} (#191), por "
            "decisión de Pedro del 2026-12-22."
        )

    publicado = [p for p in prs(gh) if p["head"]["ref"] == RAMA_PUBLICAR]
    enlaces = [url(f"blob/{sha}/{INFORME}"), url(f"blob/{sha}/{METRICAS}")]
    if len(publicado) != 1 or not publicado[0].get("merged_at"):
        fallos.append(f"No hay un PR fusionado de {RAMA_PUBLICAR}.")
    else:
        enlaces.append(publicado[0]["html_url"])
        detalle.append(f"Publicada en el PR #{publicado[0]['number']}.")
    return Comprobacion(
        resultado="falla" if fallos else resultado,
        enlaces=enlaces,
        detalle=detalle + fallos,
        sustituida_por=sustituida_por,
        datos={"siembra": dict(SIEMBRA)},
    )


@pytest.mark.contra_la_demo
@pytest.mark.timeout(TOPE)
def test_contra_la_demo() -> None:
    lanzar(PASO, comprobar)


def test_el_acta_pasa_en_local() -> None:
    veredicto = ayuda_actas.veredicto_local(PASO, ayuda_actas.leer(PASO))
    assert veredicto.pasa, veredicto.dice
