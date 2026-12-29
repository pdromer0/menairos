"""Qué comentario es la respuesta de Pedro a un escalado (R-12, T-14).

La función pura va con datos literales (comentarios y eventos con la forma de
GitHub); el lector, con el doble.
"""

from typing import Any

import pytest
from doble_github import APP_BOT, IMPOSTOR_BOT, OWNER_ID, FakeGitHub

from menairos import app_comments as ac
from menairos import escalation as esc
from menairos.github import GitHub

DUENO: dict[str, Any] = {"login": "ejemplo", "type": "User", "id": OWNER_ID}
PEDRO: dict[str, Any] = {"login": "ejemplo", "type": "User", "id": OWNER_ID}
OTRA: dict[str, Any] = {"login": "colaboradora", "type": "User", "id": 7}
CON_OTRO_ID: dict[str, Any] = {"login": "ejemplo", "type": "User", "id": 8}
APP_VIA = {"id": 5980951}


def marca(intento: int = 1, papel: str = "implementar") -> str:
    return ac.Mark("escalado", 1, "T-07", papel, intento, 1, "0" * 16).text


def escalado(ident: int, cuando: str, intento: int = 1) -> dict[str, Any]:
    return {
        "id": ident,
        "html_url": f"https://github.com/ejemplo/ejemplo/issues/3#issuecomment-{ident}",
        "user": APP_BOT,
        "performed_via_github_app": APP_VIA,
        "body": f"{marca(intento)}\n### Escalado\n",
        "created_at": cuando,
        "updated_at": cuando,
    }


def comentario(
    ident: int,
    cuando: str,
    texto: str,
    autor: Any = PEDRO,
    editado: str | None = None,
) -> dict[str, Any]:
    return {
        "id": ident,
        "html_url": f"https://github.com/ejemplo/ejemplo/issues/3#issuecomment-{ident}",
        "user": autor,
        "performed_via_github_app": None,
        "body": texto,
        "created_at": cuando,
        "updated_at": editado or cuando,
    }


def retirada(
    ident: int,
    cuando: str,
    actor: dict[str, Any] = PEDRO,
    etiqueta: str = "necesita-pedro",
) -> dict[str, Any]:
    return {
        "id": ident,
        "event": "unlabeled",
        "label": {"name": etiqueta},
        "actor": actor,
        "created_at": cuando,
    }


def puesta(ident: int, cuando: str, actor: dict[str, Any] = PEDRO) -> dict[str, Any]:
    return {**retirada(ident, cuando, actor), "event": "labeled"}


def t(hora: str) -> str:
    return f"2026-12-09T{hora}Z"


def vigente(
    comentarios: list[dict[str, Any]],
    eventos: list[dict[str, Any]],
    etiquetas: tuple[str, ...] = (),
    dueno: dict[str, Any] = DUENO,
) -> esc.Escalation:
    found = esc.current(esc.standing(comentarios, eventos, dueno, etiquetas))
    assert found is not None
    return found


# ── El ejemplo del plan (§4) ────────────────────────────────────────────────


def test_el_ejemplo_del_plan_da_la_ultima_respuesta_al_escalado_vigente() -> None:
    comentarios = [
        escalado(10, t("10:00:00")),
        comentario(11, t("10:05:00"), "A"),
        comentario(12, t("11:00:00"), "C", OTRA),
        escalado(13, t("12:00:00"), intento=2),
        comentario(14, t("12:10:00"), "B"),
        comentario(15, t("12:20:00"), "B, en mayúsculas"),
        comentario(16, t("12:40:00"), "tarde"),
    ]
    eventos = [retirada(1, t("10:30:00")), retirada(2, t("12:30:00"))]
    todos = esc.standing(comentarios, eventos, DUENO, ())
    assert [e.id for e in todos] == [10, 13]
    primero, segundo = todos
    assert segundo.state == esc.ANSWERED
    assert segundo.answer is not None and segundo.answer.body == "B, en mayúsculas"
    assert segundo.removal == t("12:30:00")
    assert primero.state == esc.ANSWERED
    assert primero.answer is not None and primero.answer.body == "A"
    assert esc.answer_urls(todos) == {
        "https://github.com/ejemplo/ejemplo/issues/3#issuecomment-11",
        "https://github.com/ejemplo/ejemplo/issues/3#issuecomment-15",
    }


# ── Los estados ─────────────────────────────────────────────────────────────


def test_sin_escalados_no_hay_nada() -> None:
    assert esc.standing([comentario(1, t("10:00:00"), "hola")], [], DUENO, ()) == []
    assert esc.current([]) is None


def test_con_la_etiqueta_puesta_esta_pendiente() -> None:
    hecho = vigente(
        [escalado(1, t("10:00:00")), comentario(2, t("10:05:00"), "A")],
        [retirada(3, t("10:06:00"))],
        ("necesita-pedro",),
    )
    assert hecho.state == esc.PENDING
    assert hecho.answer is None


def test_la_retirada_sin_comentario_es_sin_respuesta() -> None:
    hecho = vigente([escalado(1, t("10:00:00"))], [retirada(2, t("10:30:00"))])
    assert hecho.state == esc.UNANSWERED
    assert hecho.removal == t("10:30:00")


def test_la_retirada_de_otra_cuenta_no_es_respuesta() -> None:
    hecho = vigente(
        [escalado(1, t("10:00:00")), comentario(2, t("10:05:00"), "A")],
        [retirada(3, t("10:30:00"), OTRA)],
    )
    assert hecho.state == esc.FOREIGN
    assert hecho.answer is None


def test_sin_ninguna_retirada_esta_cortado() -> None:
    hecho = vigente([escalado(1, t("10:00:00"))], [])
    assert hecho.state == esc.CUT


def test_la_ultima_retirada_de_pedro_cierra_la_ventana() -> None:
    comentarios = [
        escalado(1, t("10:00:00")),
        comentario(2, t("10:20:00"), "primero"),
        comentario(3, t("10:40:00"), "después de volver a ponerla"),
    ]
    eventos = [
        retirada(4, t("10:10:00")),
        puesta(5, t("10:15:00")),
        retirada(6, t("10:45:00")),
    ]
    hecho = vigente(comentarios, eventos)
    assert hecho.state == esc.ANSWERED
    assert (
        hecho.answer is not None and hecho.answer.body == "después de volver a ponerla"
    )


def test_una_retirada_anterior_al_escalado_no_cuenta() -> None:
    hecho = vigente(
        [comentario(1, t("09:00:00"), "A"), escalado(2, t("10:00:00"))],
        [retirada(3, t("09:30:00"))],
    )
    assert hecho.state == esc.CUT


def test_una_retirada_de_otra_etiqueta_no_cuenta() -> None:
    hecho = vigente(
        [escalado(1, t("10:00:00")), comentario(2, t("10:05:00"), "A")],
        [retirada(3, t("10:30:00"), etiqueta="en-curso")],
    )
    assert hecho.state == esc.CUT


# ── Quién responde ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "autor",
    [OTRA, CON_OTRO_ID, APP_BOT, IMPOSTOR_BOT, None],
    ids=["otra-cuenta", "login-de-pedro-otro-id", "la-app", "impostor", "sin-autor"],
)
def test_solo_cuenta_el_comentario_de_pedro(autor: dict[str, Any] | None) -> None:
    hecho = vigente(
        [escalado(1, t("10:00:00")), comentario(2, t("10:05:00"), "A", autor)],
        [retirada(3, t("10:30:00"))],
    )
    assert hecho.state == esc.UNANSWERED


def test_la_app_con_un_comentario_suyo_no_responde_aunque_lleve_marca() -> None:
    falso = escalado(2, t("10:05:00"))
    falso["body"] = ac.Mark("sesion", 1, "T-07", "implementar", 1, 1, "0" * 16).text
    hecho = vigente([escalado(1, t("10:00:00")), falso], [retirada(3, t("10:30:00"))])
    assert hecho.state == esc.UNANSWERED


def test_el_login_de_pedro_en_mayusculas_cuenta() -> None:
    mayus = {**PEDRO, "login": "EJEMPLO"}
    hecho = vigente(
        [escalado(1, t("10:00:00")), comentario(2, t("10:05:00"), "A", mayus)],
        [retirada(3, t("10:30:00"), mayus)],
    )
    assert hecho.state == esc.ANSWERED


def test_en_un_repo_de_organizacion_nunca_hay_respuesta() -> None:
    organizacion = {**DUENO, "type": "Organization"}
    hecho = vigente(
        [escalado(1, t("10:00:00")), comentario(2, t("10:05:00"), "A")],
        [retirada(3, t("10:30:00"))],
        dueno=organizacion,
    )
    assert hecho.state == esc.FOREIGN


def test_un_dueno_sin_id_no_es_nadie() -> None:
    assert not esc.is_owner(PEDRO, {"login": "ejemplo", "type": "User"})
    assert not esc.is_owner({**PEDRO, "id": True}, {**DUENO, "id": True})
    assert not esc.is_owner({**PEDRO, "type": "Bot"}, DUENO)
    assert not esc.is_owner({**PEDRO, "login": "ejemploK"}, DUENO)
    assert esc.is_owner(PEDRO, DUENO)


# ── La ventana ──────────────────────────────────────────────────────────────


def test_vale_el_ultimo_comentario_de_la_ventana() -> None:
    hecho = vigente(
        [
            escalado(1, t("10:00:00")),
            comentario(2, t("10:05:00"), "A"),
            comentario(3, t("10:06:00"), "B"),
        ],
        [retirada(4, t("10:30:00"))],
    )
    assert hecho.answer is not None and hecho.answer.body == "B"


def test_en_el_mismo_segundo_desempata_el_id() -> None:
    hecho = vigente(
        [
            escalado(1, t("10:00:00")),
            comentario(3, t("10:05:00"), "B"),
            comentario(2, t("10:05:00"), "A"),
        ],
        [retirada(4, t("10:30:00"))],
    )
    assert hecho.answer is not None and hecho.answer.body == "B"


def test_un_comentario_despues_de_la_retirada_no_cuenta() -> None:
    hecho = vigente(
        [escalado(1, t("10:00:00")), comentario(2, t("10:31:00"), "tarde")],
        [retirada(3, t("10:30:00"))],
    )
    assert hecho.state == esc.UNANSWERED


def test_un_comentario_en_el_mismo_segundo_que_el_escalado_no_cuenta() -> None:
    hecho = vigente(
        [escalado(1, t("10:00:00")), comentario(2, t("10:00:00"), "A")],
        [retirada(3, t("10:30:00"))],
    )
    assert hecho.state == esc.UNANSWERED


def test_un_comentario_en_el_mismo_segundo_que_la_retirada_cuenta() -> None:
    hecho = vigente(
        [escalado(1, t("10:00:00")), comentario(2, t("10:30:00"), "A")],
        [retirada(3, t("10:30:00"))],
    )
    assert hecho.state == esc.ANSWERED


def test_la_respuesta_al_primer_escalado_no_vale_para_el_segundo() -> None:
    hecho = vigente(
        [
            escalado(1, t("10:00:00")),
            comentario(2, t("10:05:00"), "A"),
            escalado(3, t("11:00:00"), intento=2),
        ],
        [retirada(4, t("10:30:00")), retirada(5, t("11:30:00"))],
    )
    assert hecho.id == 3
    assert hecho.state == esc.UNANSWERED


def test_el_vigente_es_el_mas_reciente_por_fecha_no_por_id() -> None:
    hecho = vigente(
        [escalado(9, t("10:00:00")), escalado(5, t("11:00:00"), intento=2)],
        [],
    )
    assert hecho.id == 5


def test_un_comentario_de_la_app_sin_marca_de_escalado_no_es_escalado() -> None:
    otro = escalado(1, t("10:00:00"))
    otro["body"] = "### Escalado\nsin marca"
    assert esc.standing([otro], [], DUENO, ()) == []


# ── Comentarios editados (created_at frente a updated_at) ───────────────────


def test_editada_antes_de_la_retirada_vale() -> None:
    hecho = vigente(
        [
            escalado(1, t("10:00:00")),
            comentario(2, t("10:05:00"), "A", editado=t("10:20:00")),
        ],
        [retirada(3, t("10:30:00"))],
    )
    assert hecho.state == esc.ANSWERED


def test_editada_despues_de_la_retirada_no_vale_ni_se_toma_la_anterior() -> None:
    hecho = vigente(
        [
            escalado(1, t("10:00:00")),
            comentario(2, t("10:04:00"), "A"),
            comentario(3, t("10:05:00"), "B", editado=t("10:40:00")),
        ],
        [retirada(4, t("10:30:00"))],
    )
    assert hecho.state == esc.EDITED
    assert hecho.answer is not None and hecho.answer.body == "B"
    assert esc.answer_urls([hecho]) == set()


def test_la_ventana_se_mide_con_created_at() -> None:
    """Un comentario anterior al escalado y editado dentro de la ventana no vale."""
    hecho = vigente(
        [
            comentario(1, t("09:00:00"), "viejo", editado=t("10:10:00")),
            escalado(2, t("10:00:00")),
        ],
        [retirada(3, t("10:30:00"))],
    )
    assert hecho.state == esc.UNANSWERED


# ── Falla cerrado ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("fecha", [None, "ayer", "2026-12-09T10:00:00"])
def test_un_escalado_sin_fecha_legible_es_un_error(fecha: str | None) -> None:
    roto = escalado(1, t("10:00:00"))
    roto["created_at"] = fecha
    with pytest.raises(esc.EscalationError):
        esc.standing([roto], [], DUENO, ())


def test_una_retirada_sin_fecha_es_un_error() -> None:
    evento = retirada(2, t("10:30:00"))
    evento["created_at"] = None
    with pytest.raises(esc.EscalationError):
        esc.standing([escalado(1, t("10:00:00"))], [evento], DUENO, ())


def test_un_comentario_de_pedro_sin_fecha_es_un_error() -> None:
    roto = comentario(2, t("10:05:00"), "A")
    roto["created_at"] = "no"
    with pytest.raises(esc.EscalationError):
        esc.standing([escalado(1, t("10:00:00")), roto], [], DUENO, ())


# ── El lector, con el doble ─────────────────────────────────────────────────


@pytest.fixture
def doble() -> FakeGitHub:
    d = FakeGitHub()
    d.add_label("necesita-pedro")
    d.add_issue("una tarea")
    return d


def _escala(d: FakeGitHub, cuando: str) -> dict[str, Any]:
    return d.add_comment(1, f"{marca()}\n### Escalado\n", APP_BOT, created_at=cuando)


def test_el_lector_sin_escalado_no_lee_nada_mas(doble: FakeGitHub) -> None:
    doble.add_comment(1, "hola")
    assert esc.read(GitHub(doble, read_only=True), "ejemplo/ejemplo", 1) == []
    assert [c.path for c in doble.calls] == ["repos/ejemplo/ejemplo/issues/1/comments"]


def test_el_lector_lee_el_dueno_la_etiqueta_y_los_eventos(doble: FakeGitHub) -> None:
    _escala(doble, t("10:00:00"))
    respuesta = doble.add_comment(1, "A", created_at=t("10:05:00"))
    doble.add_event(1, "unlabeled", "necesita-pedro", created_at=t("10:30:00"))
    [hecho] = esc.read(GitHub(doble, read_only=True), "ejemplo/ejemplo", 1)
    assert hecho.state == esc.ANSWERED
    assert hecho.answer is not None and hecho.answer.id == respuesta["id"]
    assert "repos/ejemplo/ejemplo" in [c.path for c in doble.calls]


def test_el_lector_con_la_etiqueta_puesta_da_pendiente(doble: FakeGitHub) -> None:
    _escala(doble, t("10:00:00"))
    doble.add_event(
        1, "labeled", "necesita-pedro", actor=APP_BOT, created_at=t("10:00:01")
    )
    [hecho] = esc.read(GitHub(doble, read_only=True), "ejemplo/ejemplo", 1)
    assert hecho.state == esc.PENDING


def test_el_lector_en_una_organizacion_no_da_respuesta(doble: FakeGitHub) -> None:
    doble.owner_type = "Organization"
    _escala(doble, t("10:00:00"))
    doble.add_comment(1, "A", created_at=t("10:05:00"))
    doble.add_event(1, "unlabeled", "necesita-pedro", created_at=t("10:30:00"))
    [hecho] = esc.read(GitHub(doble, read_only=True), "ejemplo/ejemplo", 1)
    assert hecho.state == esc.FOREIGN


# ── La rama guardada (#212) ────────────────────────────────────────────────

S1 = "1" * 40
S2 = "2" * 40


def _con_rama(
    ident: int,
    cuando: str,
    linea: str | None,
    papel: str = "implementar",
    tarea: str = "T-07",
) -> dict[str, Any]:
    marca = ac.Mark("escalado", 1, tarea, papel, 1, ident, "0" * 16)
    textos = {
        "contexto": "c",
        "pregunta": "p",
        "opciones": [{"texto": "a", "consecuencia": "b"}] * 2,
        "recomendacion": "r",
        "bloquea": [],
    }
    return {
        **escalado(ident, cuando),
        "body": ac.escalation_comment(marca, textos, linea),
    }


def test_la_rama_guardada_es_la_del_ultimo_escalado_que_la_guardo() -> None:
    comentarios = [
        _con_rama(1, t("10:00:00"), ac.saved_line("feat/x", S1)),
        _con_rama(2, t("11:00:00"), ac.saved_line("feat/x", S2)),
        _con_rama(3, t("12:00:00"), ac.NOTHING_SAVED),
        _con_rama(4, t("13:00:00"), ac.unsaved_line("push-rechazado")),
    ]
    assert esc.saved(comentarios, "T-07", "feat/x") == ac.Saved("feat/x", S2)
    assert esc.saved(list(reversed(comentarios)), "T-07", "feat/x") == ac.Saved(
        "feat/x", S2
    )


def test_el_escalado_del_repaso_no_oculta_la_rama_guardada() -> None:
    comentarios = [
        _con_rama(1, t("10:00:00"), ac.saved_line("feat/x", S1)),
        _con_rama(2, t("11:00:00"), None, papel="repaso"),
        _con_rama(3, t("12:00:00"), None, papel="fusion"),
    ]
    assert esc.saved(comentarios, "T-07", "feat/x") == ac.Saved("feat/x", S1)


def test_solo_cuentan_la_app_el_papel_implementar_la_tarea_y_la_rama() -> None:
    linea = ac.saved_line("feat/x", S1)
    impostor = {**_con_rama(1, t("10:00:00"), linea), "user": IMPOSTOR_BOT}
    impostor["performed_via_github_app"] = None
    otros = [
        impostor,
        _con_rama(2, t("10:00:00"), linea, papel="corregir"),
        _con_rama(3, t("10:00:00"), linea, tarea="T-08"),
        _con_rama(4, t("10:00:00"), ac.saved_line("feat/y", S2)),
        {**_con_rama(5, t("10:00:00"), linea), "created_at": "ayer"},
        comentario(6, t("10:00:00"), linea),
    ]
    assert esc.saved(otros, "T-07", "feat/x") is None


def test_sin_escalados_o_con_los_de_la_v320_no_hay_rama_guardada() -> None:
    assert esc.saved([], "T-07", "feat/x") is None
    assert esc.saved([escalado(1, t("10:00:00"))], "T-07", "feat/x") is None
