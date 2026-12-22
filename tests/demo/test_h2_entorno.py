"""Demo del H2, paso entorno: ``/preparar-entorno`` en automático (T-21).

«``/preparar-entorno`` en automático con las tres plantillas: la App antes del ruleset,
los secretos pedidos y ``--comprobar`` en verde» (``hito-2.md``, «Validación
funcional»). Contra la demo:

- ``menairos.toml`` lleva las tres plantillas, y ``scripts/stack/plantillas.txt``, las
  dos de lenguaje;
- el ruleset de ``main`` exige ``ci`` de Actions y ``revision`` y ``politica`` de la
  App;
  GitHub solo acepta ese ruleset con la App instalada, así que existir prueba el orden;
- existen los dos secretos y la variable del automático (solo sus nombres);
- los workflows finos van a un solo commit de Menairos;
- el issue de evidencia tiene los cuatro momentos de la preparación: la primera parada,
  lo que pidió a Pedro, la preparación posterior y ``--comprobar`` en verde.

La evidencia es un issue reconstruido después (T-21-D8): sus horas son de GitHub o
del registro de Pedro, y lo dice él mismo.
"""

from collections.abc import Mapping

import ayuda_actas
import pytest
from ayuda_h2 import (
    ACTIONS_INTEGRATION,
    APP_INTEGRATION,
    TOPE,
    Comprobacion,
    commit_demo,
    commit_menairos,
    contenido,
    evidencia,
    lanzar,
    toml_de_la_demo,
    url,
)

from menairos.github import GitHub

PASO = "entorno"
PLANTILLAS = ("base", "python-uv", "typescript-node")
DE_LENGUAJE = ("python-uv", "typescript-node")
RULESET = "Proteger main"
CHECKS = {
    "ci": ACTIONS_INTEGRATION,
    "revision": APP_INTEGRATION,
    "politica": APP_INTEGRATION,
}
SECRETOS = ("MENAIROS_APP_PRIVATE_KEY", "CLAUDE_CODE_OAUTH_TOKEN")
VARIABLE = "MENAIROS_APP_CLIENT_ID"
DE_LA_PREPARACION = (
    "primera-parada",
    "lo-que-pidio",
    "preparacion-posterior",
    "comprobar",
)


def checks_del_ruleset(ruleset: dict) -> dict[str, int | None]:
    """Cada check exigido por el ruleset con la integración a la que va ligado."""
    exigidos: dict[str, int | None] = {}
    for regla in ruleset.get("rules", []):
        if regla.get("type") != "required_status_checks":
            continue
        for check in regla["parameters"]["required_status_checks"]:
            exigidos[check["context"]] = check.get("integration_id")
    return exigidos


def faltas_del_ruleset(exigidos: Mapping[str, int | None]) -> list[str]:
    return [
        f"El check {nombre} no está ligado a la integración {integracion}."
        for nombre, integracion in CHECKS.items()
        if exigidos.get(nombre) != integracion
    ]


def plantillas_de_lenguaje(texto: str) -> list[str]:
    """Las plantillas de ``scripts/stack/plantillas.txt`` (su primera palabra)."""
    return [
        linea.split()[0]
        for linea in texto.splitlines()
        if linea.strip() and not linea.startswith("#")
    ]


def comprobar(gh: GitHub) -> Comprobacion:
    sha = commit_demo(gh)
    fallos: list[str] = []
    plantillas = toml_de_la_demo(gh, sha).get("stack", {}).get("plantillas", [])
    if sorted(plantillas) != sorted(PLANTILLAS):
        fallos.append(f"menairos.toml no lleva las tres plantillas: {plantillas}.")
    lenguaje = plantillas_de_lenguaje(
        contenido(gh, "scripts/stack/plantillas.txt", sha)
    )
    if sorted(lenguaje) != sorted(DE_LENGUAJE):
        fallos.append(f"scripts/stack/plantillas.txt no lleva las dos: {lenguaje}.")
    rulesets = [
        r
        for r in gh.get(f"repos/{ayuda_actas.REPO_DEMO}/rulesets")
        if r["name"] == RULESET
    ]
    enlaces = [url(f"blob/{sha}/menairos.toml")]
    if len(rulesets) != 1:
        fallos.append(f"No hay un ruleset «{RULESET}».")
    else:
        ruleset = gh.get(f"repos/{ayuda_actas.REPO_DEMO}/rulesets/{rulesets[0]['id']}")
        fallos += faltas_del_ruleset(checks_del_ruleset(ruleset))
        enlaces.append(url(f"rules/{ruleset['id']}"))
    secretos = {
        s["name"]
        for s in gh.get(f"repos/{ayuda_actas.REPO_DEMO}/actions/secrets")["secrets"]
    }
    variables = {
        v["name"]
        for v in gh.get(f"repos/{ayuda_actas.REPO_DEMO}/actions/variables")["variables"]
    }
    fallos += [f"Falta el secreto {n}." for n in SECRETOS if n not in secretos]
    if VARIABLE not in variables:
        fallos.append(f"Falta la variable {VARIABLE}.")
    fijado = commit_menairos(gh)
    hecha = evidencia(gh)
    fallos += [f for f in hecha.fallos if not f.startswith("Falta el momento")]
    for momento in DE_LA_PREPARACION:
        comentario = hecha.momentos.get(momento)
        if comentario is None:
            fallos.append(f"Falta el momento {momento} en la evidencia.")
        else:
            enlaces.append(comentario["html_url"])
    detalle = [
        f"Las tres plantillas ({', '.join(PLANTILLAS)}), con las dos de lenguaje en "
        "scripts/stack/plantillas.txt.",
        f"Ruleset «{RULESET}»: ci ligado a Actions y revision y politica a la App, que "
        "GitHub solo acepta con la App instalada.",
        f"Secretos {' y '.join(SECRETOS)} y variable {VARIABLE}, por su nombre.",
        f"Los workflows finos, fijados a {fijado[:7]}.",
        f"Evidencia en el issue #{hecha.issue['number']}, reconstruida después "
        "(T-21-D8): la primera parada con el 422 de la App, lo que pidió a Pedro, la "
        "preparación posterior y --comprobar sin fallos.",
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


def test_un_check_ligado_a_otra_integracion_no_vale() -> None:
    bien = {"ci": ACTIONS_INTEGRATION, "revision": APP_INTEGRATION}
    bien["politica"] = APP_INTEGRATION
    assert faltas_del_ruleset(bien) == []
    assert faltas_del_ruleset(bien | {"CodeQL": 57789}) == []
    assert len(faltas_del_ruleset(bien | {"revision": None})) == 1
    assert len(faltas_del_ruleset(bien | {"politica": ACTIONS_INTEGRATION})) == 1
    sin_ci = {k: v for k, v in bien.items() if k != "ci"}
    assert len(faltas_del_ruleset(sin_ci)) == 1


def test_el_acta_pasa_en_local() -> None:
    veredicto = ayuda_actas.veredicto_local(PASO, ayuda_actas.leer(PASO))
    assert veredicto.pasa, veredicto.dice
