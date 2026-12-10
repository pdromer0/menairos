"""Los avisos del orquestador en el issue de seguimiento (T-11).

Textos fijos, una marca con la huella de una clave fija y un solo aviso por
clave. Datos sintéticos.
"""

from datetime import date
from typing import Any

import pytest
from doble_github import APP_BOT, IMPOSTOR_BOT

from menairos import app_comments as ac
from menairos import notices

DIA = date(2026, 12, 8)


def test_las_huellas_de_las_claves_son_las_del_plan() -> None:
    assert notices.budget(2, DIA, 15, 15).digest(2) == "55c501f084bcf67a"
    assert notices.local(2, "T-06", 39).digest(2) == "2b57ecc6d144421b"


def test_la_clave_cambia_con_el_dia_el_hito_y_la_tarea() -> None:
    presupuesto = notices.budget(2, DIA, 15, 15)
    assert presupuesto.digest(2) != notices.budget(2, date(2026, 12, 9), 15, 15).digest(
        2
    )
    assert presupuesto.digest(2) != presupuesto.digest(3)
    # El número de sesiones no forma parte de la clave: un aviso por día.
    assert presupuesto.digest(2) == notices.budget(2, DIA, 16, 15).digest(2)
    assert notices.local(2, "T-06", 39).digest(2) != notices.local(
        2, "T-07", 40
    ).digest(2)
    cerrado = notices.closed(notices.UNREADABLE_SLOTS, DIA)
    assert cerrado.digest(1) != notices.closed(notices.UNREADABLE_SESSIONS, DIA).digest(
        1
    )
    assert cerrado.digest(1) != cerrado.digest(2)
    parado = notices.stopped(1, ["T-01 (#3): esperando a Pedro · escalado"])
    otro = notices.stopped(1, ["T-01 (#3): esperando a Pedro · la hace Codex"])
    assert parado.digest(1) != otro.digest(1)


def test_la_marca_y_el_texto_fijo() -> None:
    cuerpo = notices.budget(2, DIA, 15, 15).body(2, 777)
    marca = ac.read_mark(cuerpo)
    assert marca == ac.Mark(
        "aviso", 2, "cierre", "orquestador", 1, 777, "55c501f084bcf67a"
    )
    assert "Presupuesto del día agotado** (2026-12-08): 15 de 15" in cuerpo
    assert "Las sesiones locales de Claude Code no cuentan" in cuerpo
    local = notices.local(2, "T-06", 39).text(1)
    assert "T-06 (#39)" in local
    assert "`/implementar 39`" in local
    cerrado = notices.closed(notices.UNREADABLE_PAUSE, DIA).text(4242)
    assert "`MENAIROS_PAUSA`" in cerrado
    assert "ejecución 4242" in cerrado
    parado = notices.stopped(1, ["T-01 (#3): esperando a Pedro · escalado"]).text(1)
    assert parado.endswith("- T-01 (#3): esperando a Pedro · escalado")


@pytest.mark.parametrize(
    "aviso",
    [
        notices.budget(2, DIA, 15, 15),
        notices.local(2, "T-06", 39),
        notices.stopped(1, ["T-01 (#3): esperando a Pedro · escalado"]),
        *(notices.closed(codigo, DIA) for codigo in notices.CLOSED),
        notices.closed(notices.UNREADABLE_SESSIONS, DIA, 2),
    ],
)
def test_ida_y_vuelta_en_json(aviso: notices.Notice) -> None:
    assert notices.checked(aviso.as_json()) == aviso


@pytest.mark.parametrize(
    "datos",
    [
        None,
        [],
        {"codigo": "otro", "hito": 1},
        {
            "codigo": "presupuesto",
            "hito": None,
            "dia": "2026-12-08",
            "sesiones": 1,
            "tope": 1,
        },
        {"codigo": "presupuesto", "hito": 1, "dia": "8/12", "sesiones": 1, "tope": 1},
        {
            "codigo": "presupuesto",
            "hito": 1,
            "dia": "2026-12-08",
            "sesiones": 1,
            "tope": 0,
        },
        {"codigo": "local", "hito": 1, "tarea": "T-6", "issue": 3},
        {"codigo": "local", "hito": 1, "tarea": "T-06", "issue": 0},
        {"codigo": "parado", "hito": 1, "filas": []},
        {"codigo": "parado", "hito": 1, "filas": ["cualquier texto"]},
        {"codigo": "parado", "hito": 1, "filas": ["T-01 (#3): x · a | b"]},
        {"codigo": "sin-decidir", "hito": True, "dia": "2026-12-08"},
        {"codigo": "sin-decidir", "hito": None, "dia": "2026-12-08", "extra": 1},
    ],
)
def test_un_aviso_sin_su_forma_se_rechaza(datos: Any) -> None:
    with pytest.raises(notices.BadNotice):
        notices.checked(datos)


def comentario(cuerpo: str, autor: Any = APP_BOT) -> dict[str, Any]:
    return {"id": 1, "body": cuerpo, **_autor(autor)}


def _autor(autor: Any) -> dict[str, Any]:
    via = {"id": 5980951} if autor is APP_BOT else None
    return {"user": autor, "performed_via_github_app": via}


def test_solo_cuentan_los_avisos_de_la_app_de_ese_hito() -> None:
    aviso = notices.budget(1, DIA, 15, 15)
    comentarios = [
        comentario(aviso.body(1, 5)),
        comentario(notices.local(1, "T-02", 2).body(1, 5), IMPOSTOR_BOT),
        comentario(notices.local(2, "T-03", 3).body(2, 5)),
        comentario("texto sin marca"),
        {"id": 2, "body": None},
        "no es un comentario",
    ]
    hechos = notices.posted(comentarios, 1)
    assert hechos == {aviso.digest(1)}
    assert notices.budget_spent(hechos, 1, DIA)
    assert not notices.budget_spent(hechos, 1, date(2026, 12, 9))


def test_un_cerrado_con_un_codigo_que_no_lo_es() -> None:
    with pytest.raises(notices.BadNotice):
        notices.closed(notices.BUDGET, DIA)


# ── El aviso del 80 % y el de la credencial (T-15) ─────────────────────────


def test_el_aviso_del_80_tiene_su_clave_y_su_texto() -> None:
    aviso = notices.budget_warning(1, DIA, 12, 15)
    cuerpo = aviso.body(1, 777)
    assert "serán 12 de 15" in cuerpo
    # Uno por hito y día, y distinto del de presupuesto agotado.
    assert aviso.digest(1) == notices.budget_warning(1, DIA, 14, 15).digest(1)
    assert aviso.digest(1) != notices.budget(1, DIA, 12, 15).digest(1)
    assert notices.checked(aviso.as_json()) == aviso


def test_el_de_credencial_no_llega_nunca_de_un_fichero() -> None:
    aviso = notices.credential(1, DIA, "T-05", 3)
    assert "CLAUDE_CODE_OAUTH_TOKEN" in aviso.body(1, 777)
    with pytest.raises(notices.BadNotice):
        notices.checked(aviso.as_json())
