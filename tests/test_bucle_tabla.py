"""Tests de la tabla «El bucle» de hito-2.md (T-07): un caso por celda, y más en las que
dependen de un hecho.

Los datos van literales (no se construyen con el código que se prueba), y un test
comprueba que el texto de cada celda es el de la especificación.
"""

from pathlib import Path
from typing import Any

import pytest

from menairos import spec_loop
from menairos.spec_loop import Event, Facts, State, StepRefused

RAIZ = Path(__file__).resolve().parents[1]
HITO_2 = RAIZ / "docs" / "specs" / "hito-2.md"

FILAS = {
    "Vuelta 1, completa": "vuelta-1",
    "Vuelta 2, de cambios": "vuelta-2",
    "Vuelta 3, de cambios": "vuelta-3",
    "Final, completa": "final",
    "Corta": "corta",
    "Informe": "informe",
    "Pasada, solo de lo cambiado": "pasada",
    "Cerrado": "cerrado",
}
COLUMNAS = {
    "Revisión sin bloqueantes que cuenten": "sin",
    "Con bloqueantes que cuentan (en las vueltas 2 y 3, si bajan)": "con",
    "Esos bloqueantes no bajan respecto a la vuelta anterior": "no-bajan",
    "El informe no tiene nada pendiente de Pedro": "nada-pendiente",
    "Pedro responde o revoca": "responde",
    "Se pide otra validación": "otra",
}
EVENTOS = {
    "sin": "revisión sin bloqueantes que cuenten",
    "con": "con bloqueantes que cuentan",
    "no-bajan": "esos bloqueantes no bajan respecto a la vuelta anterior",
    "nada-pendiente": "el informe no tiene nada pendiente de Pedro",
    "responde": "Pedro responde o revoca",
    "otra": "se pide otra validación",
}

_INFORME_NADA = "Cerrado, si ningún hallazgo impide aprobar; si no, sigue en Informe"
_INFORME_RESPONDE = (
    "Pasada, si su respuesta cambia la especificación, reabre algo o desbloquea un "
    "hallazgo aparcado; si no, Cerrado cuando no quede nada suyo y ningún hallazgo "
    "impida aprobar. Mientras tanto, sigue en Informe"
)
_INFORME_OTRA = (
    "Vuelta 1 de la validación siguiente, si no queda ninguna pregunta de Pedro sin "
    "responder; si queda, sigue en Informe"
)
_PASADA_SIN = (
    "Cerrado, si ningún hallazgo impide aprobar; si no, Informe. Antes escribe las "
    "mejoras decididas (sin otra revisión)"
)

# (fila, columna, texto de la celda, hechos, resultado): el resultado es el estado al
# que va, con «+para», «+sin-resolver» o «+nueva», o «rechaza».
CELDAS: list[tuple[str, str, str, dict[str, bool], str]] = [
    (
        "vuelta-1",
        "sin",
        "Final; si además no cambió nada, Informe",
        {"changed": True},
        "final",
    ),
    (
        "vuelta-1",
        "sin",
        "Final; si además no cambió nada, Informe",
        {"changed": False},
        "informe",
    ),
    ("vuelta-1", "con", "Los arregla y va a la vuelta 2", {}, "vuelta-2"),
    ("vuelta-1", "no-bajan", "No ocurre: es la primera", {}, "rechaza"),
    ("vuelta-1", "nada-pendiente", "No se mira", {}, "rechaza"),
    ("vuelta-1", "responde", "No ocurre", {}, "rechaza"),
    ("vuelta-1", "otra", "No ocurre", {}, "rechaza"),
    ("vuelta-2", "sin", "Final", {}, "final"),
    ("vuelta-2", "con", "Los arregla y va a la vuelta 3", {}, "vuelta-3"),
    ("vuelta-2", "no-bajan", "Para y va a Informe", {}, "informe+para"),
    ("vuelta-2", "nada-pendiente", "No se mira", {}, "rechaza"),
    ("vuelta-2", "responde", "No ocurre", {}, "rechaza"),
    ("vuelta-2", "otra", "No ocurre", {}, "rechaza"),
    ("vuelta-3", "sin", "Final", {}, "final"),
    ("vuelta-3", "con", "Los arregla y va a Final", {}, "final"),
    ("vuelta-3", "no-bajan", "Para y va a Informe", {}, "informe+para"),
    ("vuelta-3", "nada-pendiente", "No se mira", {}, "rechaza"),
    ("vuelta-3", "responde", "No ocurre", {}, "rechaza"),
    ("vuelta-3", "otra", "No ocurre", {}, "rechaza"),
    ("final", "sin", "Informe", {}, "informe"),
    ("final", "con", "Los arregla y va a Corta", {}, "corta"),
    ("final", "no-bajan", "No se mira: es una revisión completa", {}, "rechaza"),
    ("final", "nada-pendiente", "No se mira", {}, "rechaza"),
    ("final", "responde", "No ocurre", {}, "rechaza"),
    ("final", "otra", "No ocurre", {}, "rechaza"),
    (
        "corta",
        "sin",
        "Informe, tras escribir las mejoras decididas (sin otra revisión)",
        {},
        "informe",
    ),
    ("corta", "con", "Informe, con ellos sin resolver", {}, "informe+sin-resolver"),
    ("corta", "no-bajan", "No se mira", {}, "rechaza"),
    ("corta", "nada-pendiente", "No se mira", {}, "rechaza"),
    ("corta", "responde", "No ocurre", {}, "rechaza"),
    ("corta", "otra", "No ocurre", {}, "rechaza"),
    ("informe", "sin", "No ocurre", {}, "rechaza"),
    ("informe", "con", "No ocurre", {}, "rechaza"),
    ("informe", "no-bajan", "No ocurre", {}, "rechaza"),
    ("informe", "nada-pendiente", _INFORME_NADA, {"blocking": False}, "cerrado"),
    ("informe", "nada-pendiente", _INFORME_NADA, {"blocking": True}, "informe"),
    (
        "informe",
        "responde",
        _INFORME_RESPONDE,
        {"answer_changes": True, "pedro_pending": True, "blocking": True},
        "pasada",
    ),
    (
        "informe",
        "responde",
        _INFORME_RESPONDE,
        {"answer_changes": False, "pedro_pending": False, "blocking": False},
        "cerrado",
    ),
    (
        "informe",
        "responde",
        _INFORME_RESPONDE,
        {"answer_changes": False, "pedro_pending": True, "blocking": False},
        "informe",
    ),
    (
        "informe",
        "responde",
        _INFORME_RESPONDE,
        {"answer_changes": False, "pedro_pending": False, "blocking": True},
        "informe",
    ),
    ("informe", "otra", _INFORME_OTRA, {"pedro_pending": False}, "vuelta-1+nueva"),
    ("informe", "otra", _INFORME_OTRA, {"pedro_pending": True}, "informe"),
    ("pasada", "sin", _PASADA_SIN, {"blocking": False}, "cerrado"),
    ("pasada", "sin", _PASADA_SIN, {"blocking": True}, "informe"),
    ("pasada", "con", "Informe, con ellos sin resolver", {}, "informe+sin-resolver"),
    ("pasada", "no-bajan", "No se mira", {}, "rechaza"),
    ("pasada", "nada-pendiente", "No se mira", {}, "rechaza"),
    ("pasada", "responde", "No ocurre", {}, "rechaza"),
    ("pasada", "otra", "No ocurre", {}, "rechaza"),
    ("cerrado", "sin", "No ocurre", {}, "rechaza"),
    ("cerrado", "con", "No ocurre", {}, "rechaza"),
    ("cerrado", "no-bajan", "No ocurre", {}, "rechaza"),
    ("cerrado", "nada-pendiente", "Igual", {}, "cerrado"),
    (
        "cerrado",
        "responde",
        "Pasada, si revoca antes de publicar",
        {"revokes": True, "published": False},
        "pasada",
    ),
    (
        "cerrado",
        "responde",
        "Pasada, si revoca antes de publicar",
        {"revokes": True, "published": True},
        "cerrado",
    ),
    (
        "cerrado",
        "responde",
        "Pasada, si revoca antes de publicar",
        {"revokes": False, "published": False},
        "cerrado",
    ),
    ("cerrado", "otra", "Vuelta 1 de la validación siguiente", {}, "vuelta-1+nueva"),
]

# Si la celda escribe lo que decidió el solucionador antes de seguir.
APLICA = [
    ("vuelta-1", "sin", True),
    ("vuelta-1", "con", True),
    ("vuelta-2", "sin", True),
    ("vuelta-2", "con", True),
    ("vuelta-2", "no-bajan", False),
    ("vuelta-3", "sin", True),
    ("vuelta-3", "con", True),
    ("vuelta-3", "no-bajan", False),
    ("final", "sin", True),
    ("final", "con", True),
    ("corta", "sin", True),
    ("corta", "con", False),
    ("pasada", "sin", True),
    ("pasada", "con", False),
]


def _tabla() -> dict[tuple[str, str], str]:
    """Las celdas de la tabla «El bucle» de hito-2.md, por fila y columna."""
    lineas = HITO_2.read_text(encoding="utf-8").splitlines()
    inicio = next(i for i, x in enumerate(lineas) if x.startswith("| Estado del bucle"))
    cabecera = [c.strip() for c in lineas[inicio].strip().strip("|").split("|")]
    celdas: dict[tuple[str, str], str] = {}
    for linea in lineas[inicio + 2 :]:
        if not linea.startswith("|"):
            break
        partes = [c.strip() for c in linea.strip().strip("|").split("|")]
        for columna, texto in zip(cabecera[1:], partes[1:], strict=True):
            celdas[(FILAS[partes[0]], COLUMNAS[columna])] = texto
    return celdas


def test_los_casos_cubren_cada_celda_de_la_especificacion_con_su_texto() -> None:
    tabla = _tabla()
    assert len(tabla) == 48
    casos = {(fila, columna): texto for fila, columna, texto, _, _ in CELDAS}
    assert casos == tabla


def test_los_estados_y_eventos_son_los_de_la_tabla() -> None:
    assert [s.value for s in State] == list(FILAS.values())
    assert [e.value for e in Event] == list(EVENTOS.values())


@pytest.mark.parametrize(("fila", "columna", "texto", "hechos", "resultado"), CELDAS)
def test_cada_celda(
    fila: str, columna: str, texto: str, hechos: dict[str, Any], resultado: str
) -> None:
    estado, evento = State(fila), Event(EVENTOS[columna])
    if resultado == "rechaza":
        with pytest.raises(StepRefused, match=texto.split(":")[0]):
            spec_loop.step(estado, evento, Facts(**hechos))
        return
    destino, _, marca = resultado.partition("+")
    salida = spec_loop.step(estado, evento, Facts(**hechos))
    assert salida.to == State(destino)
    assert salida.stopped == (marca == "para")
    assert salida.unresolved == (marca == "sin-resolver")
    assert salida.new_validation == (marca == "nueva")


@pytest.mark.parametrize(
    ("fila", "columna"),
    [
        ("vuelta-1", "sin"),
        ("informe", "nada-pendiente"),
        ("informe", "responde"),
        ("informe", "otra"),
        ("pasada", "sin"),
        ("cerrado", "responde"),
    ],
)
def test_una_celda_que_depende_de_un_hecho_no_lo_adivina(
    fila: str, columna: str
) -> None:
    with pytest.raises(StepRefused, match="la celda necesita saber"):
        spec_loop.step(State(fila), Event(EVENTOS[columna]), Facts())


@pytest.mark.parametrize(("fila", "columna", "aplica"), APLICA)
def test_que_celdas_escriben_lo_que_decidio_el_solucionador(
    fila: str, columna: str, aplica: bool
) -> None:
    assert spec_loop.applies(State(fila), Event(EVENTOS[columna])) is aplica


# ── Qué columna toca ────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("fila", "cuentan", "antes", "columna"),
    [
        ("vuelta-1", 0, None, "sin"),
        ("vuelta-1", 3, None, "con"),
        ("vuelta-2", 0, 3, "sin"),
        ("vuelta-2", 2, 3, "con"),
        ("vuelta-2", 3, 3, "no-bajan"),
        ("vuelta-2", 4, 3, "no-bajan"),
        ("vuelta-3", 1, 2, "con"),
        ("vuelta-3", 2, 2, "no-bajan"),
        ("final", 5, 1, "con"),
        ("final", 0, 1, "sin"),
        ("corta", 2, 1, "con"),
        ("corta", 0, 1, "sin"),
    ],
)
def test_la_columna_sale_de_los_bloqueantes_que_cuentan(
    fila: str, cuentan: int, antes: int | None, columna: str
) -> None:
    assert spec_loop.classify(State(fila), cuentan, antes) == Event(EVENTOS[columna])


def test_sin_revision_no_hay_columna_que_elegir() -> None:
    with pytest.raises(StepRefused):
        spec_loop.classify(State.REPORT, 1, None)
    with pytest.raises(StepRefused, match="cuántos contaban"):
        spec_loop.classify(State.ROUND_2, 1, None)


# ── Piezas ──────────────────────────────────────────────────────────────────


def test_una_pieza_no_distingue_espacios_ni_mayusculas() -> None:
    assert spec_loop.piece("docs/a.md", " El  Alta ") == spec_loop.piece(
        "docs/a.md", "el alta"
    )
    assert spec_loop.piece("docs/a.md", "Alta") != spec_loop.piece("docs/b.md", "Alta")


@pytest.mark.parametrize(
    ("documento", "seccion", "problema", "tarea"),
    [
        (
            "docs/specs/hito-2.tareas.yaml",
            "T-07",
            "(grande) Tiene 9 criterios.",
            "T-07",
        ),
        ("docs/specs/hito-2.tareas.yaml", "T-07", "(B1) (grande) Dos piezas.", "T-07"),
        ("docs/specs/hito-2.tareas.yaml", "T-07", "(GRANDE) Mayúsculas.", "T-07"),
        ("docs/specs/hito-2.tareas.yaml", "T-07", "Es grande.", None),
        ("docs/specs/hito-2.md", "T-07", "(grande) No es el YAML.", None),
        (
            "docs/specs/hito-2.tareas.yaml",
            "Cabecera",
            "(grande) No es una tarea.",
            None,
        ),
    ],
)
def test_una_tarea_grande_se_marca_con_su_prefijo(
    documento: str, seccion: str, problema: str, tarea: str | None
) -> None:
    assert spec_loop.big_task(documento, seccion, problema) == tarea


def test_lo_aparcado_depende_de_todas_las_preguntas_de_su_pieza() -> None:
    objetivo = spec_loop.piece("docs/x.md", "Objetivo")
    otra = spec_loop.piece("docs/x.md", "Otra")
    preguntas = [("V1-R-04", objetivo), ("V1-R-01", objetivo), ("V1-R-02", otra)]
    assert spec_loop.parked_on(objetivo, preguntas) == ("V1-R-01", "V1-R-04")
    assert spec_loop.parked_on(spec_loop.piece("docs/x.md", "Nada"), preguntas) == ()
