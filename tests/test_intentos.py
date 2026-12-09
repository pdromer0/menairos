"""La política de intentos (T-16, hito-1.md 4.3): una sola, con sus datos literales.

Los comentarios llevan la forma de los de la App (marca, cabecera y secciones de
`app_comments`), y las escalaciones la de `test_escalado.py`. Los datos son sintéticos.
"""

import json
from typing import Any

import pytest
from doble_github import APP_BOT, IMPOSTOR_BOT, OWNER_ID, FakeGitHub

from menairos import app_comments as ac
from menairos import attempts as at
from menairos import cli, pr_rounds
from menairos import escalation as esc
from menairos.github import GitHub

PEDRO: dict[str, Any] = {"login": "ejemplo", "type": "User", "id": OWNER_ID}
DUENO = PEDRO
APP_VIA = {"id": 5980951}
SONNET = {"modelo": "sonnet", "esfuerzo": "high"}
OPUS = {"modelo": "opus", "esfuerzo": "high"}
LIBRE = "TEXTO LIBRE DEL MODELO"


def t(hora: str) -> str:
    return f"2026-12-09T{hora}Z"


def marca(
    tipo: str, intento: int, run: int, papel: str = "implementar", tarea: str = "T-07"
) -> ac.Mark:
    return ac.Mark(tipo, 1, tarea, papel, intento, run, "0" * 16)


def de_la_app(ident: int, cuando: str, cuerpo: str) -> dict[str, Any]:
    return {
        "id": ident,
        "html_url": f"https://github.com/ejemplo/ejemplo/issues/3#issuecomment-{ident}",
        "user": APP_BOT,
        "performed_via_github_app": APP_VIA,
        "body": cuerpo,
        "created_at": cuando,
        "updated_at": cuando,
    }


def sesion(
    ident: int,
    cuando: str,
    intento: int,
    resultado: str,
    *,
    run: int | None = None,
    plan: bool = False,
    papel: str = "implementar",
    tarea: str = "T-07",
) -> dict[str, Any]:
    salida: dict[str, Any] = {"resultado": resultado, "motivo": LIBRE}
    if plan:
        salida["plan"] = LIBRE
    cuerpo = ac.session_comment(
        marca("sesion", intento, run or 100 + intento, papel, tarea), salida
    )
    assert cuerpo is not None
    return de_la_app(ident, cuando, cuerpo)


def fallo(
    ident: int, cuando: str, intento: int, motivo: str = "sin-salida", run: int = 0
) -> dict[str, Any]:
    mark = marca("fallo", intento, run or 100 + intento)
    return de_la_app(
        ident, cuando, ac.failure_comment(mark, 3, "https://x/run", motivo)
    )


def escalado(
    ident: int, cuando: str, intento: int, run: int | None = None
) -> dict[str, Any]:
    mark = marca("escalado", intento, run or 100 + intento)
    return de_la_app(ident, cuando, f"{mark.text}\n### Escalado\n")


def metricas(ident: int, cuando: str, intento: int, ms: int = 1500) -> dict[str, Any]:
    mark = marca("metricas", intento, 100 + intento)
    cuerpo = ac.metrics_comment(mark, {"duracion_ms": ms, "turnos": 3, "modelos": []})
    return de_la_app(ident, cuando, cuerpo)


def de_pedro(ident: int, cuando: str, texto: str = "A") -> dict[str, Any]:
    return {
        "id": ident,
        "html_url": f"https://github.com/ejemplo/ejemplo/issues/3#issuecomment-{ident}",
        "user": PEDRO,
        "performed_via_github_app": None,
        "body": texto,
        "created_at": cuando,
        "updated_at": cuando,
    }


def retirada(ident: int, cuando: str, actor: dict[str, Any] = PEDRO) -> dict[str, Any]:
    return {
        "id": ident,
        "event": "unlabeled",
        "label": {"name": "necesita-pedro"},
        "actor": actor,
        "created_at": cuando,
    }


def historia(
    comentarios: list[dict[str, Any]],
    eventos: list[dict[str, Any]] | None = None,
    etiquetas: tuple[str, ...] = (),
    *,
    papel: str = "implementar",
) -> at.History:
    vigentes = esc.standing(comentarios, eventos or [], DUENO, etiquetas)
    return at.history(
        comentarios, milestone=1, task="T-07", role=papel, escalations=vigentes
    )


def decide(
    comentarios: list[dict[str, Any]],
    eventos: list[dict[str, Any]] | None = None,
    base: dict[str, str] = SONNET,
    etiquetas: tuple[str, ...] = (),
    **kwargs: Any,
) -> at.Verdict:
    return at.decide(historia(comentarios, eventos, etiquetas), base, **kwargs)


# ── El escalón de modelo ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("base", "fallos", "esperado", "otro_enfoque"),
    [
        ("sonnet", 0, "sonnet", False),
        ("sonnet", 1, "opus", False),
        ("opus", 0, "opus", False),
        ("opus", 1, "opus", True),
        ("haiku", 1, "sonnet", False),
        ("claude-sonnet-5-5", 1, "opus", False),
        ("modelo-propio", 0, "modelo-propio", False),
        ("modelo-propio", 1, "modelo-propio", True),
    ],
)
def test_el_escalon_sube_el_modelo_y_no_el_esfuerzo(
    base: str, fallos: int, esperado: str, otro_enfoque: bool
) -> None:
    paso = at.retry_step("implementar", fallos, {"modelo": base, "esfuerzo": "medium"})
    assert (paso.model, paso.effort, paso.other_approach) == (
        esperado,
        "medium",
        otro_enfoque,
    )


@pytest.mark.parametrize("papel", ["implementar", "corregir", "revisar", "cerrar"])
def test_el_escalon_sirve_a_cualquier_papel(papel: str) -> None:
    assert at.retry_step(papel, 1, SONNET).model == "opus"
    assert at.retry_step(papel, 1, OPUS).other_approach is True
    assert at.retry_step(papel, 0, SONNET).model == "sonnet"


@pytest.mark.parametrize(
    ("papel", "fallos"),
    [("fusion", 1), ("implementar", -1), ("implementar", 2), ("corregir", 3)],
)
def test_el_escalon_no_inventa_un_intento_que_no_hay(papel: str, fallos: int) -> None:
    with pytest.raises(ValueError):
        at.retry_step(papel, fallos, SONNET)


def test_el_tope_es_de_dos_intentos() -> None:
    assert at.ATTEMPTS == 2
    assert [at.after_failure(n) for n in range(4)] == [
        at.LAUNCH,
        at.LAUNCH,
        at.ESCALATE,
        at.ESCALATE,
    ]


# ── La escalera de implementar ──────────────────────────────────────────────


def test_sin_comentarios_se_lanza_el_primer_intento_con_el_modelo_base() -> None:
    veredicto = at.decide(historia([]), SONNET)
    assert (veredicto.action, veredicto.reason) == (at.LAUNCH, at.FIRST)
    assert veredicto.attempt == 1 and veredicto.failures == 0
    assert veredicto.step == at.Step("sonnet", "high")
    assert veredicto.start_from == at.FROM_PLAN


def test_un_fallo_con_sonnet_se_reintenta_con_opus_y_el_resumen() -> None:
    veredicto = decide([sesion(10, t("10:00:00"), 1, "fallo")])
    assert (veredicto.action, veredicto.reason) == (at.LAUNCH, at.AGAIN)
    assert veredicto.step == at.Step("opus", "high", other_approach=False)
    assert veredicto.attempt == 2 and veredicto.failures == 1
    assert [a.number for a in veredicto.attempts] == [1]


def test_un_fallo_con_opus_se_reintenta_igual_con_otro_enfoque() -> None:
    veredicto = decide([sesion(10, t("10:00:00"), 1, "fallo")], base=OPUS)
    assert veredicto.action == at.LAUNCH
    assert veredicto.step == at.Step("opus", "high", other_approach=True)


@pytest.mark.parametrize("base", [SONNET, OPUS])
def test_un_segundo_fallo_escala_con_el_historial(base: dict[str, str]) -> None:
    veredicto = decide(
        [sesion(10, t("10:00:00"), 1, "fallo"), fallo(11, t("11:00:00"), 2)], base=base
    )
    assert (veredicto.action, veredicto.reason) == (at.ESCALATE, at.EXHAUSTED)
    assert veredicto.failures == 2 and veredicto.step is None
    assert [a.number for a in veredicto.attempts] == [1, 2]


def test_no_hay_tercer_intento_aunque_haya_mas_fallos() -> None:
    comentarios = [fallo(10 + n, t(f"1{n}:00:00"), n + 1) for n in range(4)]
    assert decide(comentarios).action == at.ESCALATE


def test_el_fallo_del_publicador_y_el_de_la_sesion_cuentan_una_vez() -> None:
    comentarios = [
        sesion(10, t("10:00:00"), 1, "fallo"),
        fallo(11, t("10:00:05"), 1),
        metricas(12, t("10:00:06"), 1),
    ]
    assert decide(comentarios).failures == 1


def test_un_plan_rechazado_cuenta_como_fallo_y_no_como_plan_aprobado() -> None:
    veredicto = decide([sesion(10, t("10:00:00"), 1, "plan-rechazado", plan=True)])
    assert veredicto.failures == 1
    assert veredicto.start_from == at.FROM_PLAN


def test_con_un_plan_aprobado_en_el_issue_el_reintento_parte_de_el() -> None:
    veredicto = decide([sesion(10, t("10:00:00"), 1, "fallo", plan=True)])
    assert veredicto.start_from == at.FROM_APPROVED
    assert veredicto.attempts[0].approved_plan is True


def test_sin_plan_aprobado_el_reintento_empieza_por_el_plan() -> None:
    veredicto = decide([sesion(10, t("10:00:00"), 1, "fallo", plan=False)])
    assert veredicto.start_from == at.FROM_PLAN


def test_el_primer_intento_nunca_parte_de_un_plan_ajeno() -> None:
    """Tras un escalado respondido, la ventana nueva empieza por el plan."""
    veredicto = decide(
        [
            sesion(10, t("10:00:00"), 1, "escalado", plan=True),
            escalado(11, t("10:00:01"), 1),
            de_pedro(12, t("10:30:00")),
        ],
        [retirada(1, t("10:31:00"))],
    )
    assert veredicto.failures == 0 and veredicto.start_from == at.FROM_PLAN


def test_los_intentos_se_numeran_con_cualquier_marca_del_papel() -> None:
    comentarios = [escalado(10, t("10:00:00"), 1), metricas(11, t("10:00:01"), 3)]
    assert decide(comentarios, [retirada(1, t("10:10:00"))]).attempt == 4


# ── Lo que no es un fallo: las pruebas reales de T-14 ───────────────────────


def test_el_historial_de_las_pruebas_reales_de_t14_no_gasta_intentos() -> None:
    """Tres implementar con Sonnet: dos escalados (el 2.º tras una retirada sin
    respuesta), la respuesta doble de Pedro y el PR; en cada lanzamiento, 0 fallos."""
    comentarios = [
        sesion(10, t("10:00:00"), 1, "escalado", plan=True),
        escalado(11, t("10:00:01"), 1),
        sesion(12, t("11:00:00"), 2, "escalado", plan=True),
        escalado(13, t("11:00:01"), 2),
        de_pedro(14, t("11:30:00"), "A"),
        de_pedro(15, t("11:31:00"), "B, mejor la cercana"),
    ]
    sin_etiqueta = [retirada(1, t("10:30:00")), retirada(2, t("11:32:00"))]
    # Tras el 1.er escalado y su retirada sin respuesta: se relanza (§4.5).
    primero = decide(comentarios[:2], sin_etiqueta[:1])
    assert (primero.action, primero.failures) == (at.LAUNCH, 0)
    assert primero.step == at.Step("sonnet", "high") and primero.attempt == 2
    # Con el 2.º escalado sin cerrar no se lanza nada; tras la respuesta, sí.
    assert decide(comentarios[:4], sin_etiqueta[:1]).action == at.WAIT
    final = decide(comentarios, sin_etiqueta)
    assert (final.action, final.failures) == (at.LAUNCH, 0)
    assert final.attempt == 3 and final.step == at.Step("sonnet", "high")


def test_un_escalado_no_cuenta_como_fallo() -> None:
    veredicto = decide(
        [sesion(10, t("10:00:00"), 1, "escalado"), escalado(11, t("10:00:01"), 1)],
        [retirada(1, t("10:30:00"))],
    )
    assert veredicto.failures == 0


def test_un_fallo_antes_de_la_respuesta_de_pedro_no_cuenta_en_la_ventana_nueva() -> (
    None
):
    comentarios = [
        sesion(10, t("09:00:00"), 1, "fallo"),
        sesion(11, t("10:00:00"), 2, "escalado"),
        escalado(12, t("10:00:01"), 2),
        de_pedro(13, t("10:30:00")),
    ]
    veredicto = decide(comentarios, [retirada(1, t("10:31:00"))])
    assert veredicto.failures == 0 and veredicto.step == at.Step("sonnet", "high")


def test_un_fallo_despues_de_la_respuesta_cuenta_uno_y_sube_a_opus() -> None:
    comentarios = [
        sesion(10, t("09:00:00"), 1, "fallo"),
        escalado(11, t("10:00:01"), 2),
        de_pedro(12, t("10:30:00")),
        sesion(13, t("12:00:00"), 3, "fallo"),
    ]
    veredicto = decide(comentarios, [retirada(1, t("10:31:00"))])
    assert veredicto.failures == 1
    assert veredicto.step == at.Step("opus", "high")
    assert [a.number for a in veredicto.attempts] == [3]


# ── Un escalado que no está respondido ──────────────────────────────────────


def _escalado_sin_cerrar() -> list[dict[str, Any]]:
    return [sesion(10, t("10:00:00"), 1, "escalado"), escalado(11, t("10:00:01"), 1)]


def test_con_la_etiqueta_puesta_se_espera() -> None:
    veredicto = decide(_escalado_sin_cerrar(), etiquetas=("necesita-pedro",))
    assert (veredicto.action, veredicto.reason) == (at.WAIT, "escalado-pendiente")


def test_retirada_por_otra_cuenta_se_espera() -> None:
    otra = {"login": "colaboradora", "type": "User", "id": 7}
    veredicto = decide(_escalado_sin_cerrar(), [retirada(1, t("10:30:00"), otra)])
    assert (veredicto.action, veredicto.reason) == (at.WAIT, "escalado-retirada-ajena")


def test_escalado_cortado_entre_su_comentario_y_su_etiqueta_se_espera() -> None:
    veredicto = decide(_escalado_sin_cerrar())
    assert (veredicto.action, veredicto.reason) == (at.WAIT, "escalado-cortado")


def test_retirada_de_pedro_sin_comentar_relanza_y_no_es_un_fallo() -> None:
    """§4.5 y T-14: la sesión relanzada vuelve a escalar con la misma pregunta."""
    veredicto = decide(_escalado_sin_cerrar(), [retirada(1, t("10:30:00"))])
    assert (veredicto.action, veredicto.failures) == (at.LAUNCH, 0)


def test_respuesta_editada_tras_la_retirada_relanza_y_no_es_un_fallo() -> None:
    respuesta = {**de_pedro(12, t("10:20:00")), "updated_at": t("10:45:00")}
    veredicto = decide(
        [*_escalado_sin_cerrar(), respuesta], [retirada(1, t("10:30:00"))]
    )
    assert (veredicto.action, veredicto.failures) == (at.LAUNCH, 0)


def test_un_escalado_ilegible_se_espera() -> None:
    leidos = at.history(
        [sesion(10, t("10:00:00"), 1, "fallo")],
        milestone=1,
        task="T-07",
        role="implementar",
        unreadable=True,
    )
    veredicto = at.decide(leidos, SONNET)
    assert (veredicto.action, veredicto.reason) == (at.WAIT, "escalado-ilegible")


# ── La cuota y lo que no se ve ──────────────────────────────────────────────


def test_un_fallo_por_cuota_no_gasta_intento() -> None:
    veredicto = decide([fallo(10, t("10:00:00"), 1, motivo=ac.QUOTA_REASON)])
    assert veredicto.failures == 0 and veredicto.step == at.Step("sonnet", "high")
    assert veredicto.attempts[0].outcome == at.QUOTA
    assert veredicto.attempt == 2


def test_la_cuota_gana_a_un_fallo_de_la_sesion_del_mismo_intento() -> None:
    comentarios = [
        sesion(10, t("10:00:00"), 1, "fallo"),
        fallo(11, t("10:00:05"), 1, motivo=ac.QUOTA_REASON),
    ]
    assert decide(comentarios).failures == 0


def test_dos_cuotas_y_un_fallo_cuentan_un_fallo() -> None:
    comentarios = [
        fallo(10, t("10:00:00"), 1, motivo=ac.QUOTA_REASON),
        fallo(11, t("11:00:00"), 2, motivo=ac.QUOTA_REASON),
        fallo(12, t("12:00:00"), 3),
    ]
    assert decide(comentarios).failures == 1


def test_los_intentos_que_murieron_sin_comentario_son_fallos() -> None:
    comentarios = [sesion(10, t("10:00:00"), 1, "fallo")]
    assert decide(comentarios, unaccounted=1).action == at.ESCALATE
    assert decide([], unaccounted=1).step == at.Step("opus", "high")
    assert decide([], unaccounted=-5).failures == 0


# ── Quién cuenta ────────────────────────────────────────────────────────────


def test_solo_cuentan_los_comentarios_de_la_app_de_ese_papel_y_esa_tarea() -> None:
    ajenos = [
        {
            **sesion(10, t("10:00:00"), 1, "fallo"),
            "user": IMPOSTOR_BOT,
            "performed_via_github_app": None,
        },
        sesion(11, t("10:00:00"), 1, "fallo", papel="corregir"),
        sesion(12, t("10:00:00"), 1, "fallo", tarea="T-08"),
        de_pedro(13, t("10:00:00"), sesion(0, t("10:00:00"), 1, "fallo")["body"]),
    ]
    veredicto = decide(ajenos)
    assert veredicto.failures == 0 and veredicto.attempt == 1


def test_cada_papel_lleva_su_propia_cuenta() -> None:
    comentarios = [sesion(10, t("10:00:00"), 1, "fallo", papel="corregir")]
    vigentes = esc.standing(comentarios, [], DUENO, ())
    corregir = at.history(
        comentarios, milestone=1, task="T-07", role="corregir", escalations=vigentes
    )
    assert at.decide(corregir, SONNET, role="corregir").failures == 1


def test_un_comentario_del_papel_sin_fecha_legible_no_se_adivina() -> None:
    sin_fecha = {**sesion(10, t("10:00:00"), 1, "fallo"), "created_at": "ayer"}
    with pytest.raises(at.AttemptsError):
        at.history([sin_fecha], milestone=1, task="T-07", role="implementar")


def test_un_papel_sin_sesion_no_tiene_historia() -> None:
    with pytest.raises(ValueError):
        at.history([], milestone=1, task="T-07", role="fusion")


# ── Lo que sale al contexto no lleva texto del modelo ───────────────────────


def test_el_veredicto_en_json_son_codigos_y_numeros() -> None:
    veredicto = decide(
        [
            sesion(10, t("10:00:00"), 1, "fallo", plan=True),
            metricas(11, t("10:00:01"), 1),
        ]
    )
    texto = json.dumps(veredicto.as_json(), ensure_ascii=False)
    assert LIBRE not in texto
    datos = veredicto.as_json()
    assert datos["accion"] == "lanzar" and datos["fallos"] == 1 and datos["maximo"] == 2
    assert datos["modelo"] == {"modelo": "opus", "esfuerzo": "high"}
    assert datos["otro_enfoque"] is False and datos["desde"] == "plan-aprobado"
    intento = datos["intentos"][0]
    assert intento["resultado"] == "fallo" and intento["duracion_ms"] == 1500
    assert intento["plan_aprobado"] is True and intento["intento"] == 1


# ── El escalado por fallos ──────────────────────────────────────────────────


def test_el_escalado_por_fallos_lleva_el_historial_y_cabe_en_el_comentario() -> None:
    veredicto = decide(
        [
            sesion(10, t("10:00:00"), 1, "fallo", plan=True),
            fallo(11, t("11:00:00"), 2, motivo="sin-bundle"),
        ]
    )
    texto = at.escalation_text("T-07", veredicto, blocked=["T-08"])
    assert "Intento 1: fallo" in texto["contexto"]
    assert "Intento 2: fallo (sin-bundle)" in texto["contexto"]
    assert LIBRE not in json.dumps(texto, ensure_ascii=False)
    assert texto["bloquea"] == ["T-08"]
    assert all("necesita-pedro" in o["texto"] for o in texto["opciones"])
    cuerpo = ac.escalation_comment(marca("escalado", 3, 9), texto)
    leidos = ac.texts(cuerpo)
    assert leidos["pregunta"] == "¿Cómo sigue la tarea?"
    assert "T-07 falló 2 veces" in leidos["contexto"]


# ── Leer el issue ───────────────────────────────────────────────────────────


def _issue(doble: FakeGitHub, comentarios: list[dict[str, Any]]) -> int:
    doble.add_label("necesita-pedro")
    numero = doble.add_issue("T-07", "cuerpo")["number"]
    for comentario in comentarios:
        creado = doble.add_comment(
            numero,
            comentario["body"],
            author=comentario["user"],
            created_at=comentario["created_at"],
            updated_at=comentario["updated_at"],
        )
        creado["user"] = comentario["user"]
    return numero


def test_read_lee_los_comentarios_y_las_retiradas_del_issue() -> None:
    doble = FakeGitHub()
    numero = _issue(
        doble,
        [
            sesion(10, t("09:00:00"), 1, "fallo"),
            sesion(11, t("10:00:00"), 2, "escalado"),
            escalado(12, t("10:00:01"), 2),
            de_pedro(13, t("10:30:00")),
            sesion(14, t("12:00:00"), 3, "fallo"),
        ],
    )
    doble.add_event(numero, "unlabeled", "necesita-pedro", created_at=t("10:31:00"))
    cliente = GitHub(doble, sleep=doble.sleeps.append)
    encontrada = at.read(cliente, "ejemplo/ejemplo", numero, milestone=1, task="T-07")
    veredicto = at.decide(encontrada, SONNET)
    assert veredicto.failures == 1 and veredicto.step == at.Step("opus", "high")
    assert veredicto.attempt == 4


def test_read_sin_comentarios_no_lee_mas() -> None:
    doble = FakeGitHub()
    numero = _issue(doble, [])
    cliente = GitHub(doble, sleep=doble.sleeps.append)
    encontrada = at.read(cliente, "ejemplo/ejemplo", numero, milestone=1, task="T-07")
    assert (encontrada.attempts, encontrada.highest, encontrada.gate) == ((), 0, None)
    assert len(doble.calls) == 1


def test_read_con_un_escalado_ilegible_lo_espera_todo() -> None:
    doble = FakeGitHub()
    numero = _issue(
        doble,
        [
            sesion(10, t("09:00:00"), 1, "fallo"),
            escalado(11, t("10:00:01"), 2),
            de_pedro(12, "ayer"),
        ],
    )
    cliente = GitHub(doble, sleep=doble.sleeps.append)
    encontrada = at.read(cliente, "ejemplo/ejemplo", numero, milestone=1, task="T-07")
    assert at.decide(encontrada, SONNET).reason == "escalado-ilegible"


# ── Las rondas de corrección usan esta política (T-10-D27 pasó aquí) ────────

CABEZA = "a" * 40


def _reserva(intento: int) -> pr_rounds.Reservation:
    return pr_rounds.Reservation(CABEZA, 1, 0, "cambios", intento, 100 + intento)


@pytest.mark.parametrize(
    ("reservas", "relanzar", "esperado"),
    [
        ([], False, pr_rounds.Plan("lanzar", "ronda-nueva", 1, 1)),
        ([1], False, pr_rounds.Plan("esperar", "correccion-muerta", 1, 1)),
        ([1], True, pr_rounds.Plan("lanzar", "otro-intento", 1, 2, 1)),
        ([1, 2], True, pr_rounds.Plan("escalar", "intentos-agotados", 1, 2, 2)),
    ],
)
def test_la_ronda_da_lo_mismo_que_antes_de_t16(
    reservas: list[int], relanzar: bool, esperado: pr_rounds.Plan
) -> None:
    """La salida de T-10-D27, ejecutada antes del cambio (plan de T-16, apartado 4)."""
    plan = pr_rounds.plan(
        [_reserva(n) for n in reservas],
        CABEZA,
        0,
        lambda run: False,
        relaunch=relanzar,
    )
    assert plan == esperado


def test_la_ronda_toma_el_tope_de_la_politica(monkeypatch: pytest.MonkeyPatch) -> None:
    assert pr_rounds.ATTEMPTS == at.ATTEMPTS
    monkeypatch.setattr(at, "ATTEMPTS", 3)
    plan = pr_rounds.plan(
        [_reserva(1), _reserva(2)], CABEZA, 0, lambda run: False, relaunch=True
    )
    assert plan == pr_rounds.Plan("lanzar", "otro-intento", 1, 3, 2)


# ── Los hallazgos de /code-review de T-16 ───────────────────────────────────


def test_las_rondas_no_gastan_intento_en_un_corte_de_cuota() -> None:
    cortes = frozenset({101})
    plan = pr_rounds.plan(
        [_reserva(1), _reserva(2)],
        CABEZA,
        0,
        lambda run: False,
        relaunch=True,
        quota_runs=cortes,
    )
    assert plan == pr_rounds.Plan("lanzar", "otro-intento", 1, 3, 1)
    ambos = pr_rounds.plan(
        [_reserva(1), _reserva(2)],
        CABEZA,
        0,
        lambda run: False,
        relaunch=True,
        quota_runs=frozenset({101, 102}),
    )
    assert ambos == pr_rounds.Plan("lanzar", "otro-intento", 1, 3, 0)


def test_quota_runs_da_las_ejecuciones_cortadas_por_la_cuota_del_papel() -> None:
    comentarios = [
        fallo(10, t("10:00:00"), 1, motivo=ac.QUOTA_REASON),
        fallo(11, t("11:00:00"), 2),
        sesion(12, t("12:00:00"), 3, "fallo", papel="corregir"),
    ]
    assert at.quota_runs(
        comentarios, milestone=1, task="T-07", role="implementar"
    ) == frozenset({101})
    assert (
        at.quota_runs(comentarios, milestone=1, task="T-07", role="corregir")
        == frozenset()
    )


def test_un_escalado_con_plan_no_es_un_plan_aprobado() -> None:
    """Con el plan rechazado dos veces, la sesión escala con ese plan; si Pedro
    quita la etiqueta sin responder, ese intento sigue en la ventana."""
    veredicto = decide(
        [
            sesion(10, t("09:00:00"), 1, "fallo"),
            sesion(11, t("10:00:00"), 2, "escalado", plan=True),
            escalado(12, t("10:00:01"), 2),
        ],
        [retirada(1, t("10:30:00"))],
    )
    assert veredicto.failures == 1
    assert [a.approved_plan for a in veredicto.attempts] == [False, False]
    assert veredicto.start_from == at.FROM_PLAN


def test_un_fallo_con_plan_o_un_pr_listo_si_dejan_un_plan_aprobado() -> None:
    assert (
        decide([sesion(10, t("10:00:00"), 1, "fallo", plan=True)])
        .attempts[0]
        .approved_plan
    )
    listo = decide([sesion(10, t("10:00:00"), 1, "pr-listo", plan=True)])
    assert listo.attempts[0].approved_plan


def test_la_fecha_de_un_intento_es_la_de_su_resultado_y_no_la_de_las_metricas() -> None:
    """Las métricas pueden llegar tras la respuesta de Pedro: no cambian la ventana."""
    comentarios = [
        sesion(10, t("09:00:00"), 1, "fallo"),
        escalado(11, t("09:30:00"), 2),
        de_pedro(12, t("09:40:00")),
        metricas(13, t("10:05:00"), 1),  # las del intento 1, tarde
    ]
    veredicto = decide(comentarios, [retirada(1, t("09:50:00"))])
    assert veredicto.failures == 0


# ── menairos sesion modelo (T-13) ───────────────────────────────────────────


@pytest.mark.parametrize(
    ("papel", "fallos", "modelo", "esperado"),
    [
        ("corregir", 0, "sonnet", {"modelo": "sonnet", "otro_enfoque": False}),
        ("corregir", 1, "sonnet", {"modelo": "opus", "otro_enfoque": False}),
        ("revisar", 1, "opus", {"modelo": "opus", "otro_enfoque": True}),
        ("cerrar", 1, "claude-sonnet-5-5", {"modelo": "opus", "otro_enfoque": False}),
    ],
)
def test_sesion_modelo_da_el_escalon_de_cualquier_papel(
    capsys: pytest.CaptureFixture[str],
    papel: str,
    fallos: int,
    modelo: str,
    esperado: dict[str, Any],
) -> None:
    orden = ["sesion", "modelo", "--papel", papel, "--fallos", str(fallos)]
    orden += ["--modelo", modelo, "--esfuerzo", "medium"]
    assert cli.main(orden) == 0
    assert json.loads(capsys.readouterr().out) == {**esperado, "esfuerzo": "medium"}


@pytest.mark.parametrize(
    "extra",
    [
        ["--papel", "corregir", "--fallos", "2", "--modelo", "sonnet"],
        ["--papel", "corregir", "--fallos", "-1", "--modelo", "sonnet"],
        ["--papel", "corregir", "--fallos", "0", "--modelo", "Sonnet 5"],
    ],
)
def test_sesion_modelo_sale_con_2_si_no_hay_otro_intento(
    capsys: pytest.CaptureFixture[str], extra: list[str]
) -> None:
    assert cli.main(["sesion", "modelo", *extra, "--esfuerzo", "high"]) == 2
    assert capsys.readouterr().out == ""
