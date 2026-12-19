"""Tests de los guardarraíles suaves y del comentario de métricas (T-15, hito-1.md 4.2).

Los umbrales salen de los valores por defecto de ``menairos.toml``: 80 % de 275
turnos de implementar son 220, de 95 min de paso son 4 560 000 ms.
"""

from typing import Any

import pytest

from menairos import app_comments as ac
from menairos import guardrails
from menairos.app_comments import Observed, Trip
from menairos.schemas import apply_defaults
from menairos.session_settings import ROLES, limits

MARCA = ac.Mark("metricas", 1, "T-15", "implementar", 1, 5, "0" * 16)


def _config(**guardarrailes: Any) -> dict[str, Any]:
    return apply_defaults(
        "menairos",
        {
            "menairos": {"version": "3.0.1"},
            "proyecto": {"nombre": "a", "repo": "a/a"},
            "stack": {"plantillas": ["base"]},
            "guardarrailes": guardarrailes,
        },
    )


def _metricas(turnos: int = 1, ms: int = 1) -> dict[str, Any]:
    return {"duracion_ms": ms, "turnos": turnos, "modelos": []}


def _codigos(trips: list[Trip]) -> list[str]:
    return [t.code for t in trips]


@pytest.mark.parametrize(
    ("papel", "turnos", "ms"),
    [
        ("implementar", 220, 4_560_000),
        ("revisar", 20, 960_000),
        ("corregir", 200, 4_320_000),
    ],
)
def test_los_umbrales_de_la_sesion_por_papel(papel: str, turnos: int, ms: int) -> None:
    config = _config()
    justo = guardrails.session(papel, _metricas(turnos, ms), None, config)
    assert _codigos(justo) == ["sesion-turnos", "sesion-tiempo"]
    assert guardrails.session(papel, _metricas(turnos - 1, ms - 1), None, config) == []


def test_el_disparo_lleva_el_valor_y_el_tope() -> None:
    found = guardrails.session("implementar", _metricas(turnos=221), None, _config())
    assert found == [Trip("sesion-turnos", 221, 275)]


def test_el_porcentaje_es_el_de_aviso_presupuesto_pct() -> None:
    config = _config(aviso_presupuesto_pct=100)
    assert guardrails.session("revisar", _metricas(24), None, config) == []
    assert guardrails.session("revisar", _metricas(25), None, config)


def test_el_tope_de_turnos_que_salta_se_registra_aunque_no_haya_metricas() -> None:
    assert guardrails.session("revisar", None, "max_turnos", _config()) == [
        Trip("tope-turnos", 25, 25)
    ]
    assert guardrails.session("revisar", None, None, _config()) == []


def test_cerrar_registra_turnos_y_tiempo_con_los_topes_de_corregir() -> None:
    """Al 80 %: 200 turnos y 72 min (4 320 000 ms); con los de implementar, 220 y 76."""
    assert (
        guardrails.session("cerrar", _metricas(199, 4_319_999), None, _config()) == []
    )
    assert _codigos(
        guardrails.session("cerrar", _metricas(200, 4_320_000), None, _config())
    ) == ["sesion-turnos", "sesion-tiempo"]


def test_un_papel_sin_topes_no_registra_nada() -> None:
    assert guardrails.session("fusionar", _metricas(999, 10**9), None, _config()) == []


def test_modo_observacion_no_cambia_lo_que_se_registra() -> None:
    for valor in (True, False):
        found = guardrails.session(
            "revisar", _metricas(20), None, _config(modo_observacion=valor)
        )
        assert _codigos(found) == ["sesion-turnos"]


def test_las_sesiones_de_la_tarea() -> None:
    assert guardrails.task(7, _config()) == []
    assert guardrails.task(8, _config()) == [Trip("tarea-sesiones", 8, 8)]
    assert guardrails.task(9, _config()) == [Trip("tarea-sesiones", 9, 8)]


@pytest.mark.parametrize(
    ("sesiones", "avisa"), [(10, False), (11, True), (14, True), (15, False)]
)
def test_el_dia_avisa_al_lanzar_la_que_llega_al_80(sesiones: int, avisa: bool) -> None:
    assert guardrails.day(sesiones, 15, 80) is avisa


def test_con_aviso_al_100_no_hay_aviso_previo() -> None:
    assert not any(guardrails.day(n, 15, 100) for n in range(20))


def test_el_hito_son_sus_tareas_por_las_sesiones_de_una() -> None:
    assert guardrails.milestone(159, 20, _config()) == []
    assert guardrails.milestone(160, 20, _config()) == [Trip("hito-sesiones", 160, 160)]
    assert guardrails.milestone(0, 0, _config()) == []


@pytest.mark.parametrize(("n", "esperado"), [(15, 12), (275, 220), (7, 6), (1, 1)])
def test_el_primero_que_llega(n: int, esperado: int) -> None:
    assert guardrails.warning_at(n, 80) == esperado
    assert guardrails.reached(esperado, n, 80)
    assert not guardrails.reached(esperado - 1, n, 80)


@pytest.mark.parametrize("papel", ROLES)
def test_modo_observacion_no_afloja_los_topes_duros(papel: str) -> None:
    assert limits(_config(modo_observacion=True), papel) == limits(
        _config(modo_observacion=False), papel
    )


# ── El comentario y su lector ───────────────────────────────────────────────

MODELO = {
    "modelo": "claude-`raro`|x",
    "tokens_entrada": 1,
    "tokens_salida": 2,
    "tokens_cache_lectura": 3,
    "tokens_cache_creacion": 4,
}


def test_se_lee_lo_que_se_escribe() -> None:
    metricas = {"duracion_ms": 5, "turnos": 101, "modelos": [MODELO]}
    observed = Observed(
        (Trip("sesion-turnos", 101, 125), Trip("tarea-sesiones", 8, 8)),
        {"Write": 1, "Bash": 2},
    )
    body = ac.metrics_comment(MARCA, metricas, observed)
    leido = ac.read_metrics(body)
    assert (leido.duration_ms, leido.turns) == (5, 101)
    assert leido.models == (("claude-`raro`|x", 1, 2, 3, 4),)
    assert leido.trips == observed.trips
    assert leido.denials == {"Bash": 2, "Write": 1}
    assert "`Bash` 2, `Write` 1" in body


def test_las_denegaciones_por_programa_van_de_mas_a_menos() -> None:
    programas = {"curl": 2, "otro": 1, "npm": 3, "g++": 1}
    body = ac.metrics_comment(MARCA, None, Observed((), {"Bash": 7}, (), programas))
    linea = (
        "- Denegaciones por programa: `npm` (3) · `curl` (2) · `g++` (1) · `otro` (1)"
    )
    assert linea in body.split("\n")
    leido = ac.read_metrics(body)
    assert leido.programs == programas
    assert leido.denials == {"Bash": 7}


@pytest.mark.parametrize(("programas", "texto"), [({}, "ninguna"), (None, "sin dato")])
def test_ninguna_denegacion_por_programa_no_es_lo_mismo_que_sin_dato(
    programas: dict[str, int] | None, texto: str
) -> None:
    body = ac.metrics_comment(MARCA, None, Observed((), {}, (), programas))
    assert f"- Denegaciones por programa: {texto}" in body.split("\n")
    assert ac.read_metrics(body).programs == programas


def test_un_comentario_de_la_v3_1_1_se_sigue_leyendo() -> None:
    """Sin sus dos líneas nuevas: sin dato, y lo demás igual."""
    body = ac.metrics_comment(
        MARCA, _metricas(3, 7), Observed((Trip("tarea-sesiones", 8, 8),), {"Bash": 2})
    )
    nuevas = ("- Denegaciones por programa:", "- Avisos:")
    viejo = "\n".join(x for x in body.split("\n") if not x.startswith(nuevas))
    leido = ac.read_metrics(viejo)
    assert (leido.programs, leido.warnings) == (None, None)
    assert leido.trips == (Trip("tarea-sesiones", 8, 8),)
    assert (leido.denials, leido.turns) == ({"Bash": 2}, 3)


def test_un_programa_que_no_lo_es_no_se_lee_del_comentario() -> None:
    body = ac.metrics_comment(MARCA, None, Observed((), {}, (), {"npm": 1}))
    cambiado = body.replace("`npm` (1)", "`npm` (1) · `TOKEN=x` (2)")
    assert ac.read_metrics(cambiado).programs == {"npm": 1}


def test_sin_dato_tambien_lleva_los_guardarrailes() -> None:
    body = ac.metrics_comment(MARCA, None, Observed((), None))
    assert "Sin dato: la sesión no dejó un `result` con sus métricas." in body
    assert "- Disparos: ninguno" in body
    leido = ac.read_metrics(body)
    assert (leido.duration_ms, leido.turns, leido.models) == (None, None, ())
    assert leido.trips == ()
    assert leido.denials is None


def test_sin_poder_leer_la_configuracion_los_disparos_son_desconocidos() -> None:
    body = ac.metrics_comment(MARCA, None, Observed(None, {}))
    assert "sin evaluar" in body
    leido = ac.read_metrics(body)
    assert (leido.trips, leido.denials) == (None, {})


def test_un_comentario_de_antes_no_tiene_disparos() -> None:
    leido = ac.read_metrics(ac.metrics_comment(MARCA, _metricas(3, 7)))
    assert (leido.duration_ms, leido.turns, leido.trips, leido.denials) == (
        7,
        3,
        None,
        None,
    )


def test_la_duracion_se_sigue_leyendo_igual() -> None:
    body = ac.metrics_comment(MARCA, _metricas(1, 42), Observed((), {}))
    assert ac.metrics_duration(body) == 42
