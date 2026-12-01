"""Tests del hito que se especifica en el estado de /crear-spec (T-17, hito-0.md 4.2).

`hito_actual` dice de qué hito hablan las fases; sin él, del primero. Reabrir una
fase no anula la aprobación de un hito anterior al que se especifica, y `begin`
abre el siguiente a uno cerrado. Datos sintéticos y casos literales.
"""

import tomllib
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from menairos import spec_state
from menairos.spec_state import (
    CLOSED,
    PENDING,
    TO_REVIEW,
    State,
    StateError,
)

DIA = date(2026, 12, 1)


def _cerradas() -> State:
    estado = spec_state.new_state()
    for fase in range(1, 9):
        estado = spec_state.close(estado, fase, f"decidido en la fase {fase}")
    return estado


def _fases(estado: State, situacion: str) -> tuple[int, ...]:
    return estado.numbers(situacion)


# ── Sin hito_actual, todo es como era ───────────────────────────────────────


def test_sin_hito_actual_las_fases_hablan_del_primer_hito() -> None:
    estado = spec_state.new_state()
    assert estado.milestone is None and estado.specifying == 1
    assert "hito_actual" not in spec_state.dump(estado)


def test_un_estado_sin_hito_actual_se_escribe_igual_que_antes() -> None:
    texto = spec_state.dump(_cerradas())
    assert texto.startswith(
        "# Lo escribe «menairos spec»: no se edita a mano.\n"
        "version = 1\nfase_actual = 9\n\n[fase.1]\n"
    )
    assert spec_state.dump(spec_state.parse(tomllib.loads(texto))) == texto


# ── Escribir y leer hito_actual ─────────────────────────────────────────────


def test_hito_actual_va_tras_fase_actual_y_se_lee_igual() -> None:
    estado = spec_state.begin(_cerradas(), 2, "especificar el hito 2")
    texto = spec_state.dump(estado)
    assert "version = 1\nfase_actual = 7\nhito_actual = 2\n\n[fase.1]\n" in texto
    leido = spec_state.parse(tomllib.loads(texto))
    assert leido.milestone == 2 and leido.specifying == 2
    assert spec_state.dump(leido) == texto


def test_hito_actual_y_las_marcas_conviven_en_el_toml() -> None:
    estado = spec_state.approve(spec_state.begin(_cerradas(), 2, "x"), 1, DIA)
    texto = spec_state.dump(estado)
    assert tomllib.loads(texto)["hito_actual"] == 2
    assert tomllib.loads(texto)["hito"] == {"1": {"aprobado": "2026-12-01"}}
    assert spec_state.parse(tomllib.loads(texto)).mark(1).approved == "2026-12-01"


def _con(cambio: dict[str, Any]) -> dict[str, Any]:
    datos = tomllib.loads(spec_state.dump(_cerradas()))
    datos["fase_actual"] = 9
    datos.update(cambio)
    return datos


@pytest.mark.parametrize("valor", [True, False, 0, -1, "2", 2.0, [2], {"n": 2}])
def test_un_hito_actual_que_no_es_un_numero_de_hito_se_rechaza(valor: object) -> None:
    with pytest.raises(StateError, match="«hito_actual»"):
        spec_state.parse(_con({"hito_actual": valor}))


def test_hito_actual_1_y_los_grandes_valen() -> None:
    assert spec_state.parse(_con({"hito_actual": 1})).milestone == 1
    assert spec_state.parse(_con({"hito_actual": 40})).milestone == 40


# ── begin: abrir el hito siguiente ──────────────────────────────────────────


def test_begin_reabre_la_7_y_deja_la_8_a_revisar() -> None:
    estado = spec_state.begin(_cerradas(), 2, "especificar el hito 2")
    assert estado.current == 7
    assert _fases(estado, PENDING) == (7,)
    assert _fases(estado, TO_REVIEW) == (8,)
    assert _fases(estado, CLOSED) == (1, 2, 3, 4, 5, 6)
    assert estado.phases[8].because == (7,)
    assert estado.phases[7].previous_summary == "decidido en la fase 7"
    assert estado.phases[7].reason == "especificar el hito 2"


def test_begin_sobre_un_estado_de_antes_deja_las_fases_1_a_6_cerradas() -> None:
    estado = spec_state.begin(spec_state.before_state(), 2, "x")
    assert _fases(estado, CLOSED) == (1, 2, 3, 4, 5, 6)
    assert estado.phases[1].summary == "anteriores al estado"
    assert estado.phases[7].previous_summary == "anteriores al estado"
    assert estado.milestone == 2


def test_before_state_es_un_estado_valido_con_las_ocho_cerradas() -> None:
    estado = spec_state.before_state()
    assert estado.current == spec_state.DONE
    assert spec_state.parse(tomllib.loads(spec_state.dump(estado))) == estado


def test_begin_con_la_7_ya_pendiente_no_toca_nada_mas() -> None:
    abierta = spec_state.reopen(_cerradas(), 7, "antes")
    estado = spec_state.begin(abierta, 2, "ahora")
    assert estado.phases == abierta.phases
    assert estado.milestone == 2


def test_begin_con_la_7_a_revisar_la_reabre() -> None:
    estado = spec_state.begin(spec_state.reopen(_cerradas(), 5, "x"), 2, "y")
    assert estado.phases[7].state == PENDING
    assert estado.phases[7].reason == "y"
    assert estado.current == 5


def test_begin_no_baja_ni_repite_el_hito() -> None:
    estado = spec_state.begin(_cerradas(), 3, "x")
    for hito in (3, 2, 0, -1):
        with pytest.raises(StateError, match="no sigue al que ya se especifica"):
            spec_state.begin(estado, hito, "x")


def test_begin_conserva_el_mvp_y_las_marcas_de_los_hitos_anteriores() -> None:
    mvp = spec_state.Mvp("~/mvp", spec_state.NEW, spec_state.CLEAN)
    base = spec_state.before_state()
    estado = spec_state.approve(
        State(base.phases, mvp, base.marks, base.milestone), 1, DIA
    )
    siguiente = spec_state.begin(estado, 2, "x")
    assert siguiente.mvp == mvp
    assert siguiente.mark(1).approved == "2026-12-01"


# ── reopen: las marcas de los hitos cerrados no se tocan ────────────────────


def test_reabrir_en_el_hito_siguiente_conserva_la_aprobacion_del_anterior() -> None:
    estado = spec_state.approve(spec_state.begin(_cerradas(), 2, "x"), 1, DIA)
    estado = spec_state.close(estado, 7, "hitos")
    estado = spec_state.close(estado, 8, "tareas")
    reabierto = spec_state.reopen(estado, 5, "cambia la arquitectura")
    assert reabierto.mark(1).approved == "2026-12-01"
    assert reabierto.current == 5


def test_reabrir_en_el_hito_siguiente_anula_la_aprobacion_de_ese_hito() -> None:
    estado = spec_state.begin(_cerradas(), 2, "x")
    estado = spec_state.approve(estado, 1, DIA)
    estado = spec_state.approve(estado, 2, DIA)
    reabierto = spec_state.reopen(spec_state.close(estado, 7, "h"), 7, "otra vez")
    assert reabierto.mark(1).approved == "2026-12-01"
    assert reabierto.mark(2).approved == ""


def test_la_marca_de_un_hito_publicado_sobrevive_siempre() -> None:
    estado = spec_state.begin(_cerradas(), 2, "x")
    estado = spec_state.publish(spec_state.approve(estado, 2, DIA), 2, DIA)
    estado = spec_state.close(spec_state.close(estado, 7, "h"), 8, "t")
    assert spec_state.reopen(estado, 5).mark(2).published == "2026-12-01"


def test_sin_hito_actual_reabrir_anula_todas_las_aprobaciones_sin_publicar() -> None:
    estado = spec_state.approve(_cerradas(), 1, DIA)
    assert spec_state.reopen(estado, 5).mark(1).approved == ""


# ── Recorrido de punta a punta, en el modelo ────────────────────────────────


def test_se_especifica_el_hito_2_reabriendo_la_5() -> None:
    estado = spec_state.approve(_cerradas(), 1, DIA)
    estado = spec_state.begin(estado, 2, "especificar el hito 2")
    estado = spec_state.reopen(estado, 5, "cambia la arquitectura")
    assert estado.current == 5
    assert _fases(estado, PENDING) == (5, 7)
    assert _fases(estado, TO_REVIEW) == (6, 8)
    assert estado.phases[8].because == (5, 7)
    recorrido = []
    for fase in (5, 6, 7, 8):
        recorrido.append(estado.current)
        estado = spec_state.close(estado, fase, f"rehecha la {fase}")
    assert recorrido == [5, 6, 7, 8]
    assert estado.current == spec_state.DONE
    assert estado.mark(1).approved == "2026-12-01"


def test_el_estado_de_ese_recorrido_se_guarda_y_se_lee(tmp_path: Path) -> None:
    estado = spec_state.reopen(spec_state.begin(_cerradas(), 2, "x"), 5, "y")
    spec_state.write(tmp_path, estado)
    assert spec_state.read(tmp_path) == estado
