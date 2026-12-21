"""Las rondas de corrección y su reserva (T-10), con el doble y git de verdad.

El proyecto y los checks son los de ``test_fusion``. Las decisiones que se
aplican una tras otra son lo que hace el grupo de concurrencia por PR: una
ejecución a la vez. «Simultáneos» son dos decisiones leídas antes de que
ninguna escriba.
"""

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from ayuda_politica import Proyecto
from ayuda_publicar import CUERPO_SEGUIMIENTO, REPO
from doble_github import APP_BOT, Call, FakeGitHub
from test_fusion import LA_APP, lector, revisa, verdes

from menairos import app_comments as ac
from menairos import cli, pr_merge, pr_rounds
from menairos.github import GitHub, GitHubError
from menairos.pr_merge import Decision
from menairos.pr_rounds import Plan, Reservation

EVENTO = "workflow_run"
COLABORADORA: dict[str, Any] = {"login": "colaboradora", "type": "User", "id": 7}


@pytest.fixture
def proyecto(tmp_path: Path, doble_github: FakeGitHub) -> Proyecto:
    p = Proyecto(tmp_path / "proyecto", doble_github)
    verdes(p, revision="failure")
    return p


def decide(
    p: Proyecto, evento: str | None = EVENTO, *, relanzar: bool = False
) -> Decision:
    return pr_merge.decide(
        p.raiz, REPO, p.pr, client=lector(p), event=evento, relaunch=relanzar
    )


def aplica(p: Proyecto, decision: Decision, ejecucion: int) -> pr_merge.Outcome:
    p.doble.writer = APP_BOT
    cliente = GitHub(p.doble, allow_merge=True, allow_update_branch=True)
    resultado = pr_merge.apply(decision, p.raiz, REPO, client=cliente, run=ejecucion)
    if resultado.result == "corregir":
        p.doble.runs[ejecucion] = "in_progress"  # la sesión, en esa ejecución
    return resultado


def reservas(p: Proyecto) -> list[Reservation]:
    return pr_rounds.reservations(GitHub(p.doble, read_only=True), REPO, p.pr)


def publica(p: Proyecto, ejecucion: int, veredicto: str = "cambios") -> None:
    """La corrección de ``ejecucion`` sube su avance rápido y acaba; se revisa."""
    p.cambia({"b.txt": f"corregido {ejecucion}\n"})
    p.doble.runs[ejecucion] = "completed"
    verdes(p, revision="failure" if veredicto == "cambios" else "success")


# ── La función pura ─────────────────────────────────────────────────────────

CABEZA = "a" * 40
OTRA = "b" * 40


def _r(
    head: str = CABEZA,
    ronda: int = 1,
    escalado: int = 0,
    intento: int = 1,
    run: int = 1,
) -> Reservation:
    return Reservation(head, ronda, escalado, "cambios", intento, run)


@pytest.mark.parametrize(
    ("reservas_", "vivas", "relanzar", "esperado"),
    [
        ([], set[int](), False, Plan("lanzar", "ronda-nueva", 1, 1)),
        ([_r()], {1}, False, Plan("esperar", "correccion-viva", 1, 1)),
        ([_r()], set[int](), False, Plan("esperar", "correccion-muerta", 1, 1)),
        ([_r()], set[int](), True, Plan("lanzar", "otro-intento", 1, 2, 1)),
        (
            [_r(), _r(intento=2, run=2)],
            {2},
            True,
            Plan("esperar", "correccion-viva", 1, 2),
        ),
        ([_r(OTRA)], set[int](), False, Plan("lanzar", "ronda-nueva", 2, 1)),
        (
            [_r(OTRA), _r("c" * 40, 2)],
            set[int](),
            False,
            Plan("escalar", "rondas-agotadas", 2),
        ),
        (
            [_r(OTRA), _r("c" * 40, 1, escalado=5)],
            set[int](),
            False,
            Plan("lanzar", "ronda-nueva", 2, 1),
        ),
        (
            [_r(OTRA, escalado=0), _r("c" * 40, 2)],
            set[int](),
            False,
            Plan("escalar", "rondas-agotadas", 2),
        ),
    ],
)
def test_el_plan_de_cada_caso(
    reservas_: list[Reservation], vivas: set[int], relanzar: bool, esperado: Plan
) -> None:
    escalado = 5 if any(r.escalation == 5 for r in reservas_) else 0
    hecho = pr_rounds.plan(
        reservas_, CABEZA, escalado, lambda run: run in vivas, relaunch=relanzar
    )
    assert hecho == esperado


def test_tras_la_respuesta_de_pedro_vuelve_a_haber_dos_rondas() -> None:
    gastadas = [_r(OTRA), _r("c" * 40, 2)]
    assert pr_rounds.plan(gastadas, CABEZA, 99, lambda run: False) == Plan(
        "lanzar", "ronda-nueva", 1, 1
    )


def test_la_huella_de_la_clave_es_una_linea_sin_salto() -> None:
    """El valor a mano del plan: con espacio y sin salto final."""
    sha = "1dbe565827fd73cfb1772ef06738261c15df953f"
    assert pr_rounds.key(sha, 1, 0, "cambios") == (
        f"cabeza={sha} ronda=1 escalado=0 motivo=cambios"
    )
    assert pr_rounds.digest(sha, 1, 0, "cambios") == "1794e0ed99eab13f"


# ── Una corrección, una reserva ─────────────────────────────────────────────


def test_con_cambios_pedidos_se_reserva_la_ronda_1(proyecto: Proyecto) -> None:
    decision = decide(proyecto)
    assert (decision.action, decision.reason) == ("corregir", "cambios-pedidos")
    resultado = aplica(proyecto, decision, 101)
    assert resultado.result == "corregir"
    assert resultado.correction == {
        "issue": 1,
        "tarea": "T-05",
        "hito": 1,
        "rama": proyecto.rama,
        "cabeza": proyecto.cabeza,
        "main": proyecto.main,
        "ronda": 1,
        "intento": 1,
        "motivo": "cambios",
        "escalado": 0,
    }
    assert reservas(proyecto) == [Reservation(proyecto.cabeza, 1, 0, "cambios", 1, 101)]
    (comentario,) = proyecto.doble.comments[proyecto.pr]
    marca = ac.read_mark(comentario["body"])
    assert marca is not None
    assert (marca.kind, marca.role, marca.attempt, marca.run) == (
        "reserva",
        "corregir",
        1,
        101,
    )


def test_el_mismo_evento_dos_veces_da_una_sola_correccion(proyecto: Proyecto) -> None:
    assert aplica(proyecto, decide(proyecto), 101).result == "corregir"
    segunda = decide(proyecto)
    assert (segunda.action, segunda.reason) == ("nada", "correccion-viva")
    assert aplica(proyecto, segunda, 102).result == "nada"
    assert len(reservas(proyecto)) == 1


def test_check_run_no_lanza_y_el_workflow_run_que_lo_sigue_si(
    proyecto: Proyecto,
) -> None:
    """El check_run de revision y el workflow_run de revisar: una ronda."""
    primera = decide(proyecto, "check_run")
    assert (primera.action, primera.reason) == ("nada", "corregir-pendiente")
    assert aplica(proyecto, primera, 101).result == "nada"
    assert aplica(proyecto, decide(proyecto), 102).result == "corregir"
    assert aplica(proyecto, decide(proyecto, "check_run"), 103).result == "nada"
    assert [r.run for r in reservas(proyecto)] == [102]


@pytest.mark.parametrize(
    "evento", ["pull_request", "pull_request_target", "check_run", None]
)
def test_ningun_evento_de_pr_lanza_una_correccion(
    proyecto: Proyecto, evento: str | None
) -> None:
    assert decide(proyecto, evento).action == "nada"


@pytest.mark.parametrize("evento", sorted(pr_rounds.SESSION_EVENTS))
def test_los_eventos_que_admite_la_accion_lanzan(
    proyecto: Proyecto, evento: str
) -> None:
    assert decide(proyecto, evento).action == "corregir"


def test_dos_simultaneos_sobre_la_misma_cabeza_dan_una_sola(proyecto: Proyecto) -> None:
    """Las dos leyeron antes de escribir ninguna: la segunda relee y no reserva."""
    uno, dos = decide(proyecto), decide(proyecto)
    assert uno.action == dos.action == "corregir"
    assert aplica(proyecto, uno, 101).result == "corregir"
    resultado = aplica(proyecto, dos, 102)
    assert (resultado.result, resultado.reason) == ("nada", "ya-reservada")
    assert len(reservas(proyecto)) == 1
    assert len(proyecto.doble.comments[proyecto.pr]) == 1


# ── La reserva muerta ───────────────────────────────────────────────────────


def _muerta(p: Proyecto) -> None:
    aplica(p, decide(p), 101)
    p.doble.runs[101] = "completed"  # acabó sin publicar: la cabeza es la misma


def test_una_reserva_muerta_no_la_relanza_el_job_por_eventos(
    proyecto: Proyecto,
) -> None:
    _muerta(proyecto)
    decision = decide(proyecto)
    assert (decision.action, decision.reason) == ("nada", "correccion-muerta")


def test_dos_disparos_sobre_una_reserva_muerta_dan_un_solo_intento_nuevo(
    proyecto: Proyecto,
) -> None:
    """2.ª validación, R-22: otro intento de la misma ronda, sin gastar ronda."""
    _muerta(proyecto)
    uno = decide(proyecto, relanzar=True)
    dos = decide(proyecto, relanzar=True)
    assert uno.round == dos.round == Plan("lanzar", "otro-intento", 1, 2, 1)
    assert aplica(proyecto, uno, 201).result == "corregir"
    assert aplica(proyecto, dos, 202).reason == "ya-reservada"
    tercero = decide(proyecto, relanzar=True)
    assert (tercero.action, tercero.reason) == ("nada", "correccion-viva")
    assert [(r.round, r.attempt, r.run) for r in reservas(proyecto)] == [
        (1, 1, 101),
        (1, 2, 201),
    ]


def test_una_reejecucion_de_la_reservada_esta_viva(proyecto: Proyecto) -> None:
    _muerta(proyecto)
    proyecto.doble.runs[101] = "in_progress"  # «re-run failed jobs»
    assert decide(proyecto, relanzar=True).reason == "correccion-viva"


def test_una_ejecucion_que_github_ya_no_tiene_esta_muerta(proyecto: Proyecto) -> None:
    _muerta(proyecto)
    del proyecto.doble.runs[101]
    assert decide(proyecto).reason == "correccion-muerta"


# ── Las rondas y el escalado ────────────────────────────────────────────────


def _ronda(p: Proyecto, ejecucion: int) -> pr_merge.Outcome:
    resultado = aplica(p, decide(p), ejecucion)
    assert resultado.result == "corregir"
    return resultado


def test_como_mucho_dos_rondas_y_a_la_tercera_necesita_pedro(
    proyecto: Proyecto,
) -> None:
    assert _ronda(proyecto, 101).correction["ronda"] == 1  # type: ignore[index]
    publica(proyecto, 101)
    assert _ronda(proyecto, 102).correction["ronda"] == 2  # type: ignore[index]
    publica(proyecto, 102)
    tercera = decide(proyecto)
    assert (tercera.action, tercera.reason) == ("escalar", "rondas-agotadas")
    resultado = aplica(proyecto, tercera, 103)
    assert resultado.result == "escalado"
    issue = proyecto.doble.issues[1]
    assert "necesita-pedro" in {e["name"] for e in issue["labels"]}
    (escalado,) = [
        c
        for c in proyecto.doble.comments[1]
        if (m := ac.read_mark(c["body"])) is not None and m.kind == "escalado"
    ]
    assert "ya gastó sus 2 rondas" in _plano(escalado)
    assert len(reservas(proyecto)) == 2
    # Con la etiqueta, nada más: ni otra corrección ni otro escalado.
    assert decide(proyecto).reason == "necesita-pedro"


def test_el_escalado_cortado_tras_el_comentario_solo_pone_la_etiqueta(
    proyecto: Proyecto,
) -> None:
    _ronda(proyecto, 101)
    publica(proyecto, 101)
    _ronda(proyecto, 102)
    publica(proyecto, 102)
    proyecto.doble.fail(500, method="POST", path=f"repos/{REPO}/issues/1/labels")
    with pytest.raises(GitHubError):
        aplica(proyecto, decide(proyecto), 103)
    # Sin etiqueta, el escalado sin responder no reinicia las rondas.
    siguiente = decide(proyecto)
    assert (siguiente.action, siguiente.reason) == ("escalar", "escalado-sin-etiqueta")
    assert aplica(proyecto, siguiente, 104).result == "escalado"
    escalados = [
        c
        for c in proyecto.doble.comments[1]
        if (m := ac.read_mark(c["body"])) is not None and m.kind == "escalado"
    ]
    assert len(escalados) == 1
    assert "necesita-pedro" in {e["name"] for e in proyecto.doble.issues[1]["labels"]}


def _escalado(p: Proyecto) -> None:
    _ronda(p, 101)
    publica(p, 101)
    _ronda(p, 102)
    publica(p, 102)
    aplica(p, decide(p), 103)


def responde(p: Proyecto, texto: str = "A, con el matiz", minuto: int = 5) -> None:
    """Pedro comenta en el issue y después quita la etiqueta (R-12, T-14).

    El escalado del doble se escribe en ``NOW`` (las 10:00): la respuesta va
    ``minuto`` minutos después, y la retirada un minuto más tarde.
    """
    p.doble.add_comment(1, texto, created_at=f"2026-12-05T10:{minuto:02d}:00Z")
    p.doble.add_event(
        1,
        "unlabeled",
        "necesita-pedro",
        created_at=f"2026-12-05T10:{minuto + 1:02d}:00Z",
    )


def test_la_respuesta_de_pedro_da_dos_rondas_nuevas_con_su_clave(
    proyecto: Proyecto,
) -> None:
    _escalado(proyecto)
    responde(proyecto)
    (escalado,) = [
        c
        for c in proyecto.doble.comments[1]
        if (m := ac.read_mark(c["body"])) is not None and m.kind == "escalado"
    ]
    resultado = _ronda(proyecto, 104)
    assert resultado.correction is not None
    assert (resultado.correction["ronda"], resultado.correction["escalado"]) == (
        1,
        escalado["id"],
    )


def test_la_etiqueta_quitada_por_otra_cuenta_no_es_una_respuesta(
    proyecto: Proyecto,
) -> None:
    _escalado(proyecto)
    proyecto.doble.add_event(1, "unlabeled", "necesita-pedro", actor=COLABORADORA)
    decision = decide(proyecto)
    # Ni corrige ni vuelve a poner la etiqueta contra esa cuenta: avisa y espera.
    assert (decision.action, decision.reason) == ("avisar", "escalado-sin-respuesta")
    assert aplica(proyecto, decision, 104).result == "avisado"
    aplica(proyecto, decide(proyecto), 105)  # el aviso, una sola vez
    avisos = [
        c for c in proyecto.doble.comments[1] if pr_merge.FOREIGN_NOTICE in c["body"]
    ]
    assert len(avisos) == 1
    assert ac.read_mark(avisos[0]["body"]) is not None
    assert "necesita-pedro" not in {
        e["name"] for e in proyecto.doble.issues[1]["labels"]
    }
    assert len(reservas(proyecto)) == 2
    # Cuando Pedro comenta, la pone y la quita, es su respuesta.
    proyecto.doble.add_event(
        1, "labeled", "necesita-pedro", created_at="2026-12-05T10:04:00Z"
    )
    responde(proyecto)
    assert decide(proyecto).action == "corregir"


# ── El conflicto ────────────────────────────────────────────────────────────


def _desfasada(p: Proyecto) -> None:
    verdes(p)  # revision en verde, más nueva que la de cambios del fixture
    p.avanza_main()
    p.doble.update_refusal = "conflicto"


def test_un_conflicto_lanza_una_correccion_que_cuenta_como_ronda(
    proyecto: Proyecto,
) -> None:
    _desfasada(proyecto)
    decision = decide(proyecto)
    assert decision.action == "actualizar"
    resultado = aplica(proyecto, decision, 101)
    assert resultado.result == "corregir"
    assert resultado.correction is not None
    assert (resultado.correction["motivo"], resultado.correction["ronda"]) == (
        "conflicto",
        1,
    )
    assert reservas(proyecto)[0].reason == "conflicto"


def test_un_conflicto_con_las_rondas_gastadas_escala(proyecto: Proyecto) -> None:
    _ronda(proyecto, 101)
    publica(proyecto, 101)
    _ronda(proyecto, 102)
    publica(proyecto, 102, veredicto="aprobado")
    _desfasada(proyecto)
    resultado = aplica(proyecto, decide(proyecto), 103)
    assert (resultado.result, resultado.reason) == ("escalado", "rondas-agotadas")
    (escalado,) = [
        c
        for c in proyecto.doble.comments[1]
        if (m := ac.read_mark(c["body"])) is not None and m.kind == "escalado"
    ]
    assert "conflicto con main" in _plano(escalado)


def test_un_conflicto_con_check_run_espera(proyecto: Proyecto) -> None:
    _desfasada(proyecto)
    resultado = aplica(proyecto, decide(proyecto, "check_run"), 101)
    assert (resultado.result, resultado.reason) == ("conflicto", "corregir-pendiente")
    assert reservas(proyecto) == []


# ── La reserva, fiable ──────────────────────────────────────────────────────


def test_una_reserva_que_no_es_de_la_app_no_cuenta(proyecto: Proyecto) -> None:
    falsa = pr_rounds.reservation_comment(
        1, "T-05", Reservation(proyecto.cabeza, 1, 0, "cambios", 1, 9), "x"
    )
    proyecto.doble.add_comment(proyecto.pr, falsa)  # la escribe el dueño
    assert decide(proyecto).action == "corregir"


def test_una_reserva_de_la_app_que_no_casa_con_su_marca_es_un_error(
    proyecto: Proyecto,
) -> None:
    buena = pr_rounds.reservation_comment(
        1, "T-05", Reservation(proyecto.cabeza, 1, 0, "cambios", 1, 9), "x"
    )
    proyecto.doble.add_comment(
        proyecto.pr, buena.replace("- Ronda: 1", "- Ronda: 2"), APP_BOT
    )
    with pytest.raises(pr_rounds.RoundsError):
        decide(proyecto)


def test_la_reserva_que_no_se_ve_tras_escribirla_no_lanza(proyecto: Proyecto) -> None:
    decision = decide(proyecto)

    def esconder(llamada: Call) -> None:
        if llamada.method == "GET" and llamada.path.endswith(
            f"issues/{proyecto.pr}/comments"
        ):
            proyecto.doble.comments[proyecto.pr] = []

    escrita = {"ya": False}

    def tras_escribir(llamada: Call) -> None:
        if llamada.method == "POST" and llamada.path.endswith("/comments"):
            escrita["ya"] = True
        elif escrita["ya"]:
            esconder(llamada)

    proyecto.doble.before = tras_escribir
    with pytest.raises(pr_merge.MergeError, match="no se ve"):
        aplica(proyecto, decision, 101)


def test_una_decision_de_corregir_sin_ronda_o_sin_sesion_no_se_aplica(
    proyecto: Proyecto,
) -> None:
    datos = decide(proyecto).as_json()
    for cambio in (
        {"sesion": False},
        {"ronda": None},
        {
            "ronda": {
                "plan": "esperar",
                "motivo": "correccion-viva",
                "ronda": 1,
                "intento": 1,
            }
        },
        {
            "ronda": {
                "plan": "lanzar",
                "motivo": "ronda-nueva",
                "ronda": 3,
                "intento": 1,
            }
        },
        {"escalado": -1},
        {"sesion": "si"},
    ):
        with pytest.raises(pr_merge.MergeError):
            pr_merge.checked(datos | cambio)
    assert pr_merge.checked(datos).round == Plan("lanzar", "ronda-nueva", 1, 1)


def test_el_pr_de_cierre_no_tiene_rondas(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    p = Proyecto(tmp_path / "cierre", doble_github, rama="chore/h1-cierre")
    doble_github.issues[1]["body"] = CUERPO_SEGUIMIENTO
    verdes(p, revision="failure")
    assert decide(p).reason == "pr-de-cierre"


# ── La orden ────────────────────────────────────────────────────────────────


def test_la_orden_decide_con_el_evento_y_relanzar(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["fusion", str(proyecto.pr), "--repo", REPO, "--raiz", str(proyecto.raiz)]
    assert cli.main([*argv, "--evento", "check_run"]) == 0
    assert '"motivo": "corregir-pendiente"' in capsys.readouterr().out
    assert cli.main([*argv, "--evento", "workflow_run", "--relanzar"]) == 0
    assert '"accion": "corregir"' in capsys.readouterr().out


@pytest.mark.parametrize(
    "extra",
    [
        ["--evento", "Check Run"],
        ["--aplicar", "x.json", "--ejecucion", "1", "--relanzar"],
    ],
)
def test_la_orden_rechaza_un_evento_raro_o_relanzar_al_aplicar(
    doble_github: FakeGitHub, capsys: pytest.CaptureFixture[str], extra: list[str]
) -> None:
    assert cli.main(["fusion", "2", "--repo", REPO, *extra]) == 2
    assert doble_github.calls == []
    capsys.readouterr()


def test_una_reserva_ilegible_sale_con_2(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    proyecto.doble.add_comment(
        proyecto.pr,
        pr_rounds.reservation_comment(
            1, "T-05", Reservation(proyecto.cabeza, 1, 0, "cambios", 1, 9), "x"
        ).replace("- Motivo: cambios\n", ""),
        APP_BOT,
    )
    argv = ["fusion", str(proyecto.pr), "--repo", REPO, "--raiz", str(proyecto.raiz)]
    assert cli.main([*argv, "--evento", EVENTO]) == 2
    assert "no tiene todas sus líneas" in capsys.readouterr().err


def test_un_comentario_de_revision_con_cambios_tambien_lanza_la_correccion(
    proyecto: Proyecto,
) -> None:
    revisa(proyecto, proyecto.cabeza, "cambios")
    assert decide(proyecto).action == "corregir"


# ── Huecos que encontraron las versiones incorrectas ────────────────────────


def _escalado_de_la_app(p: Proyecto) -> dict[str, Any]:
    marca = ac.Mark("escalado", 1, "T-05", "fusion", 1, 9, "0123456789abcdef")
    texto = pr_rounds.escalation_text(p.pr, p.cabeza, "cambios")
    return p.doble.add_comment(1, ac.escalation_comment(marca, texto), APP_BOT)


def test_un_unlabeled_de_pedro_anterior_al_escalado_no_lo_responde(
    proyecto: Proyecto,
) -> None:
    proyecto.doble.add_label("necesita-pedro")
    proyecto.doble.add_event(
        1, "unlabeled", "necesita-pedro", created_at="2025-06-01T00:00:00Z"
    )
    _escalado_de_la_app(proyecto)  # 2026-01-02, después del unlabeled
    decision = decide(proyecto)
    assert (decision.action, decision.reason) == ("escalar", "escalado-sin-etiqueta")


def test_un_escalado_con_la_etiqueta_puesta_de_nuevo_no_esta_respondido(
    proyecto: Proyecto,
) -> None:
    comentario = _escalado_de_la_app(proyecto)
    proyecto.doble.add_event(1, "labeled", "necesita-pedro")
    proyecto.doble.add_event(1, "unlabeled", "necesita-pedro")
    proyecto.doble.add_event(1, "labeled", "necesita-pedro", actor=COLABORADORA)
    dueno = {
        "login": "ejemplo",
        "type": "User",
        "id": proyecto.pull["base"]["repo"]["owner"]["id"],
    }
    lectura = pr_rounds.escalation(
        GitHub(proyecto.doble, read_only=True), REPO, 1, dueno
    )
    assert lectura == (comentario["id"], "pendiente")


def test_una_reserva_de_la_app_con_ronda_3_es_un_error(proyecto: Proyecto) -> None:
    tercera = pr_rounds.reservation_comment(
        1, "T-05", Reservation(proyecto.cabeza, 3, 0, "cambios", 1, 9), "x"
    )
    proyecto.doble.add_comment(proyecto.pr, tercera, APP_BOT)
    with pytest.raises(pr_rounds.RoundsError, match="ronda 3"):
        decide(proyecto)


def test_dos_escalados_simultaneos_dejan_un_solo_comentario(
    proyecto: Proyecto,
) -> None:
    _ronda(proyecto, 101)
    publica(proyecto, 101)
    _ronda(proyecto, 102)
    publica(proyecto, 102)
    uno, dos = decide(proyecto), decide(proyecto)
    assert uno.action == dos.action == "escalar"
    aplica(proyecto, uno, 103)
    aplica(proyecto, dos, 104)
    escalados = [
        c
        for c in proyecto.doble.comments[1]
        if (m := ac.read_mark(c["body"])) is not None and m.kind == "escalado"
    ]
    assert len(escalados) == 1


def test_relanzar_no_va_con_aplicar_aunque_la_decision_se_lea(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    fichero = tmp_path / "decision.json"
    fichero.write_text(json.dumps(decide(proyecto).as_json()), encoding="utf-8")
    argv = [
        "fusion",
        str(proyecto.pr),
        "--repo",
        REPO,
        "--raiz",
        str(proyecto.raiz),
        "--aplicar",
        str(fichero),
        "--ejecucion",
        "5",
    ]
    proyecto.doble.calls.clear()
    assert cli.main([*argv, "--relanzar"]) == 2
    assert cli.main([*argv, "--evento", "workflow_run"]) == 2
    assert proyecto.doble.calls == []
    capsys.readouterr()


# ── Hallazgos de /code-review de la parte 2 ─────────────────────────────────


def test_una_correccion_que_muere_dos_veces_escala(proyecto: Proyecto) -> None:
    """Un relanzamiento por ronda (la política de T-16) y, al segundo fallo, escala."""
    _muerta(proyecto)
    aplica(proyecto, decide(proyecto, relanzar=True), 201)
    proyecto.doble.runs[201] = "completed"
    decision = decide(proyecto, relanzar=True)
    assert (decision.action, decision.reason) == ("escalar", "intentos-agotados")
    assert aplica(proyecto, decision, 301).result == "escalado"
    (escalado,) = [
        c
        for c in proyecto.doble.comments[1]
        if (m := ac.read_mark(c["body"])) is not None and m.kind == "escalado"
    ]
    assert "murió 2 veces sin publicar" in _plano(escalado)
    assert "necesita-pedro" in {e["name"] for e in proyecto.doble.issues[1]["labels"]}


def _cuota_de_corregir(p: Proyecto, intento: int, run: int) -> None:
    """El publicador dejó el fallo de la cuota de ese intento de corregir (T-16)."""
    [reserva, *_] = [
        ac.read_mark(c["body"])
        for c in p.doble.comments[p.pr]
        if (m := ac.read_mark(c["body"])) is not None and m.kind == "reserva"
    ]
    assert reserva is not None
    marca = ac.Mark(
        "fallo", reserva.milestone, reserva.task, "corregir", intento, run, "0" * 16
    )
    cuerpo = ac.failure_comment(marca, 1, "https://x/run", ac.QUOTA_REASON)
    p.doble.add_comment(1, cuerpo, APP_BOT)


def test_una_correccion_cortada_por_la_cuota_no_gasta_intento(
    proyecto: Proyecto,
) -> None:
    """T-16: la cuota agotada no cuenta para el tope de dos de la ronda."""
    _muerta(proyecto)
    _cuota_de_corregir(proyecto, 1, 101)
    aplica(proyecto, decide(proyecto, relanzar=True), 201)  # el intento 2
    proyecto.doble.runs[201] = "completed"
    decision = decide(proyecto, relanzar=True)
    assert decision.action == "corregir"
    # El número sigue (3); el gasto, no: solo cuenta el intento 2.
    assert decision.round == Plan("lanzar", "otro-intento", 1, 3, 1)
    # Y vuelve de su JSON para --aplicar (T-13).
    assert pr_merge.checked(decision.as_json()).round == decision.round


def test_dos_cortes_de_cuota_y_un_fallo_de_verdad_aun_dejan_otro_intento(
    proyecto: Proyecto,
) -> None:
    _muerta(proyecto)
    _cuota_de_corregir(proyecto, 1, 101)
    aplica(proyecto, decide(proyecto, relanzar=True), 201)
    proyecto.doble.runs[201] = "completed"
    # El intento 2 murió sin dejar el fallo de cuota: un fallo de verdad.
    decision = decide(proyecto, relanzar=True)
    assert decision.action == "corregir"
    aplica(proyecto, decision, 301)
    proyecto.doble.runs[301] = "completed"
    final = decide(proyecto, relanzar=True)
    assert (final.action, final.reason) == ("escalar", "intentos-agotados")


@pytest.mark.parametrize("desfasada", [False, True])
def test_no_se_fusiona_ni_actualiza_con_una_correccion_viva(
    proyecto: Proyecto, desfasada: bool
) -> None:
    """La revisión se repite y aprueba mientras la corrección de esa cabeza corre."""
    aplica(proyecto, decide(proyecto), 101)  # corrección viva de la cabeza
    verdes(proyecto)  # revision en verde, más nueva
    if desfasada:
        proyecto.avanza_main()
    decision = decide(proyecto)
    assert (decision.action, decision.reason) == ("nada", "correccion-viva")
    proyecto.doble.runs[101] = "completed"
    assert decide(proyecto).action == ("actualizar" if desfasada else "fusionar")


def test_una_ronda_que_no_casa_con_el_motivo_no_se_acepta(
    proyecto: Proyecto,
) -> None:
    datos = decide(proyecto).as_json()
    for cambio in (
        {
            "ronda": {
                "plan": "esperar",
                "motivo": "ronda-nueva",
                "ronda": 1,
                "intento": 1,
            }
        },
        {"accion": "escalar", "motivo": "rondas-agotadas"},
        {
            "ronda": {
                "plan": "lanzar",
                "motivo": "correccion-viva",
                "ronda": 1,
                "intento": 1,
            }
        },
    ):
        with pytest.raises(pr_merge.MergeError):
            pr_merge.checked(datos | cambio)


# ── Segunda /code-review (6ff80c2) ──────────────────────────────────────────


def test_un_conflicto_que_murio_dos_veces_escala_por_intentos(
    proyecto: Proyecto,
) -> None:
    verdes(proyecto)
    proyecto.avanza_main()
    proyecto.doble.update_refusal = "conflicto"
    assert aplica(proyecto, decide(proyecto), 101).result == "corregir"
    proyecto.doble.runs[101] = "completed"
    assert aplica(proyecto, decide(proyecto, relanzar=True), 102).result == "corregir"
    proyecto.doble.runs[102] = "completed"
    decision = decide(proyecto, relanzar=True)
    assert decision.round == Plan("escalar", "intentos-agotados", 1, 2, 2)
    resultado = aplica(proyecto, decision, 103)
    assert (resultado.result, resultado.reason) == ("escalado", "intentos-agotados")
    (escalado,) = [
        c
        for c in proyecto.doble.comments[1]
        if (m := ac.read_mark(c["body"])) is not None and m.kind == "escalado"
    ]
    assert "murió 2 veces sin publicar" in _plano(escalado)
    assert "conflicto con main" in _plano(escalado)


def _rota(p: Proyecto) -> None:
    """Una reserva de la App ilegible, de una cabeza anterior."""
    vieja = pr_rounds.reservation_comment(
        1, "T-05", Reservation("d" * 40, 1, 0, "cambios", 1, 9), "x"
    )
    p.doble.add_comment(p.pr, vieja.replace("- Motivo: cambios\n", ""), APP_BOT)


@pytest.mark.parametrize("desfasada", [False, True])
def test_una_reserva_rota_no_frena_fusionar_ni_actualizar(
    proyecto: Proyecto, desfasada: bool
) -> None:
    verdes(proyecto)
    if desfasada:
        proyecto.avanza_main()
    _rota(proyecto)
    decision = decide(proyecto)
    assert decision.action == ("actualizar" if desfasada else "fusionar")
    assert decision.round is None
    assert pr_merge.checked(decision.as_json()).action == decision.action


def test_con_cambios_pedidos_una_reserva_rota_sigue_siendo_un_error(
    proyecto: Proyecto,
) -> None:
    _rota(proyecto)
    with pytest.raises(pr_rounds.RoundsError):
        decide(proyecto)


def test_un_conflicto_sin_plan_legible_espera(proyecto: Proyecto) -> None:
    verdes(proyecto)
    proyecto.avanza_main()
    proyecto.doble.update_refusal = "conflicto"
    _rota(proyecto)
    resultado = aplica(proyecto, decide(proyecto), 101)
    assert (resultado.result, resultado.reason) == ("conflicto", "conflicto")


def test_un_escalado_sin_fecha_es_un_error(proyecto: Proyecto) -> None:
    comentario = _escalado_de_la_app(proyecto)
    comentario["created_at"] = None
    with pytest.raises(pr_rounds.RoundsError, match="cuándo"):
        decide(proyecto)


def test_el_intento_3_de_una_ronda_con_un_corte_por_cuota_se_acepta(
    proyecto: Proyecto,
) -> None:
    """T-13: con la cuota, el intento pasa de 2 sin gastar más (T-16), y la
    decisión tiene que volver de su JSON para que --aplicar la relance."""
    datos = decide(proyecto).as_json() | {
        "accion": "corregir",
        "motivo": "cambios-pedidos",
        "sesion": True,
        "ronda": {
            "plan": "lanzar",
            "motivo": "otro-intento",
            "ronda": 1,
            "intento": 3,
            "fallos": 1,
        },
    }
    leida = pr_merge.checked(datos)
    assert leida.round == Plan("lanzar", "otro-intento", 1, 3, 1)


@pytest.mark.parametrize(
    "ronda",
    [
        {"plan": "lanzar", "motivo": "otro-intento", "ronda": 1, "intento": 0},
        {
            "plan": "lanzar",
            "motivo": "otro-intento",
            "ronda": 1,
            "intento": 2,
            "fallos": 3,
        },
        {
            "plan": "lanzar",
            "motivo": "otro-intento",
            "ronda": 1,
            "intento": 2,
            "fallos": -1,
        },
        {"plan": "lanzar", "motivo": "otro-intento", "ronda": 3, "intento": 2},
    ],
)
def test_una_ronda_fuera_de_su_forma_no_se_acepta(
    proyecto: Proyecto, ronda: dict[str, Any]
) -> None:
    datos = decide(proyecto).as_json() | {
        "accion": "corregir",
        "motivo": "cambios-pedidos",
        "sesion": True,
        "ronda": ronda,
    }
    with pytest.raises(pr_merge.MergeError):
        pr_merge.checked(datos)


# ── La respuesta de Pedro en la puerta de la fusión (R-12, T-14) ────────────


def _plano(comentario: dict[str, Any]) -> str:
    """El contexto de un escalado sin los saltos que añade wrap (que no quita nada)."""
    return ac.texts(comentario["body"])["contexto"].replace("\n", "")


def _escalados(p: Proyecto) -> list[dict[str, Any]]:
    return [
        c
        for c in p.doble.comments[1]
        if (m := ac.read_mark(c["body"])) is not None and m.kind == "escalado"
    ]


def _etiquetas(p: Proyecto) -> set[str]:
    return {e["name"] for e in p.doble.issues[1]["labels"]}


def test_la_retirada_sin_comentario_vuelve_a_preguntar_sin_sesion(
    proyecto: Proyecto,
) -> None:
    _escalado(proyecto)
    (primero,) = _escalados(proyecto)
    proyecto.doble.add_event(
        1, "unlabeled", "necesita-pedro", created_at="2026-12-05T10:06:00Z"
    )
    decision = decide(proyecto)
    assert (decision.action, decision.reason) == ("escalar", "respuesta-ausente")
    assert decision.escalation == primero["id"]
    proyecto.doble.now = "2026-12-05T10:10:00Z"
    assert aplica(proyecto, decision, 104).result == "escalado"
    _, segundo = _escalados(proyecto)
    marca = ac.read_mark(segundo["body"])
    assert marca is not None and marca.role == "fusion"
    textos = ac.texts(segundo["body"])
    assert textos["pregunta"] == ac.texts(primero["body"])["pregunta"]
    assert textos["opcion_a"] == ac.texts(primero["body"])["opcion_a"]
    contexto = textos["contexto"].replace("\n", "")  # wrap no quita nada
    assert pr_rounds.AGAIN in contexto
    assert primero["html_url"] in contexto
    assert "necesita-pedro" in _etiquetas(proyecto)
    assert len(reservas(proyecto)) == 2  # ni sesión ni ronda nueva
    # Repetir la decisión no duplica el escalado.
    aplica(proyecto, decision, 105)
    assert len(_escalados(proyecto)) == 2
    # Con la etiqueta puesta, nada.
    assert decide(proyecto).reason == "necesita-pedro"
    # Pedro responde al escalado nuevo: dos rondas nuevas con su clave.
    proyecto.doble.add_comment(1, "A", created_at="2026-12-05T10:11:00Z")
    proyecto.doble.add_event(
        1, "unlabeled", "necesita-pedro", created_at="2026-12-05T10:12:00Z"
    )
    resultado = _ronda(proyecto, 106)
    assert resultado.correction is not None
    assert (resultado.correction["ronda"], resultado.correction["escalado"]) == (
        1,
        segundo["id"],
    )


def test_la_respuesta_al_escalado_anterior_no_vale_para_el_nuevo(
    proyecto: Proyecto,
) -> None:
    _escalado(proyecto)
    responde(proyecto, minuto=5)
    proyecto.doble.add_event(
        1, "labeled", "necesita-pedro", created_at="2026-12-05T10:20:00Z"
    )
    marca = ac.Mark("escalado", 1, "T-05", "corregir", 2, 9, "0123456789abcdef")
    texto = pr_rounds.escalation_text(proyecto.pr, proyecto.cabeza, "conflicto")
    proyecto.doble.add_comment(
        1,
        ac.escalation_comment(marca, texto),
        APP_BOT,
        created_at="2026-12-05T10:21:00Z",
    )
    proyecto.doble.add_event(
        1, "unlabeled", "necesita-pedro", created_at="2026-12-05T10:30:00Z"
    )
    decision = decide(proyecto)
    assert (decision.action, decision.reason) == ("escalar", "respuesta-ausente")


def test_una_respuesta_editada_despues_vuelve_a_preguntar(
    proyecto: Proyecto,
) -> None:
    _escalado(proyecto)
    proyecto.doble.add_comment(
        1,
        "A",
        created_at="2026-12-05T10:05:00Z",
        updated_at="2026-12-05T10:20:00Z",
    )
    proyecto.doble.add_event(
        1, "unlabeled", "necesita-pedro", created_at="2026-12-05T10:06:00Z"
    )
    decision = decide(proyecto)
    assert (decision.action, decision.reason) == ("escalar", "respuesta-editada")


def test_una_respuesta_ya_usada_no_se_invalida_al_editarla(
    proyecto: Proyecto,
) -> None:
    _escalado(proyecto)
    respuesta = proyecto.doble.add_comment(1, "A", created_at="2026-12-05T10:05:00Z")
    proyecto.doble.add_event(
        1, "unlabeled", "necesita-pedro", created_at="2026-12-05T10:06:00Z"
    )
    resultado = _ronda(proyecto, 104)
    assert resultado.correction is not None
    publica(proyecto, 104)
    respuesta["updated_at"] = "2026-12-05T11:00:00Z"  # Pedro corrige una errata
    decision = decide(proyecto)
    assert (decision.action, decision.reason) == ("corregir", "cambios-pedidos")
    assert decision.round == Plan("lanzar", "ronda-nueva", 2, 1)


def test_el_escalado_de_una_sesion_corregir_respondido_da_dos_rondas_nuevas(
    proyecto: Proyecto,
) -> None:
    """Un conflicto que la sesión no resuelve: escala con el papel corregir."""
    _ronda(proyecto, 101)
    marca = ac.Mark("escalado", 1, "T-05", "corregir", 1, 101, "0123456789abcdef")
    texto = pr_rounds.escalation_text(proyecto.pr, proyecto.cabeza, "conflicto")
    escalado = proyecto.doble.add_comment(
        1,
        ac.escalation_comment(marca, texto),
        APP_BOT,
        created_at="2026-12-05T10:00:00Z",
    )
    proyecto.doble.runs[101] = "completed"
    proyecto.doble.add_event(
        1, "labeled", "necesita-pedro", actor=APP_BOT, created_at=escalado["created_at"]
    )
    assert decide(proyecto).reason == "necesita-pedro"
    responde(proyecto)
    decision = decide(proyecto)
    assert decision.escalation == escalado["id"]
    assert decision.round == Plan("lanzar", "ronda-nueva", 1, 1)


def test_las_opciones_del_texto_fijo_piden_comentar_antes_de_quitar() -> None:
    texto = pr_rounds.escalation_text(1, CABEZA, "cambios", blocked=["T-06"])
    for opcion in texto["opciones"]:
        assert "comenta aquí" in opcion["texto"].lower()
        assert "después quita necesita-pedro" in opcion["texto"]
    assert texto["bloquea"] == ["T-06"]


def test_el_escalado_de_texto_fijo_lleva_las_tareas_que_bloquea(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    from ayuda_publicar import TAREAS

    tareas = TAREAS + (
        "  - id: T-06\n"
        '    titulo: "Siguiente"\n'
        "    rama: feat/h1-siguiente\n"
        "    depende_de: [T-05]\n"
        "    area: a\n"
        '    especificacion: ["hito-1.md#a"]\n'
        '    criterios_aceptacion: ["algo"]\n'
    )
    p = Proyecto(tmp_path / "proyecto", doble_github, tareas=tareas)
    verdes(p, revision="failure")
    _escalado(p)
    (escalado,) = _escalados(p)
    assert "Tareas que bloquea: `T-06`." in escalado["body"]
    assert pr_merge.dependents(p.raiz, 1, "T-05") == ["T-06"]
    assert pr_merge.dependents(p.raiz, 7, "T-05") == []  # sin YAML, ninguna


@pytest.mark.parametrize(
    "textos",
    [
        None,
        {"pregunta": "¿A o B?", "recomendacion": "A"},
        {
            "pregunta": ac.NOTICE,
            "opcion_a": "a",
            "consecuencia_a": "b",
            "opcion_b": "c",
            "consecuencia_b": "d",
            "recomendacion": "A",
        },
    ],
    ids=["ilegible", "sin-opciones", "pregunta-omitida"],
)
def test_sin_la_pregunta_anterior_no_se_inventa_otra(
    textos: dict[str, str] | None,
) -> None:
    url = "https://github.com/ejemplo/ejemplo/issues/1#issuecomment-5"
    texto = pr_rounds.again_text(textos, url, blocked=["T-06"])
    assert url in texto["contexto"]
    assert "escalado anterior" in texto["pregunta"]
    assert ac.NOTICE not in json.dumps(texto, ensure_ascii=False)
    assert "revisión" not in texto["pregunta"]
    assert texto["bloquea"] == ["T-06"]
    for opcion in texto["opciones"]:
        assert "después quita necesita-pedro" in opcion["texto"]


def test_el_escalado_por_intentos_cuenta_tambien_los_cortes_de_cuota() -> None:
    """T-13: con un corte por la cuota, la ronda murió tres veces, no dos."""
    texto = pr_rounds.escalation_text(7, "c" * 40, "cambios", attempts=True, tries=3)
    assert "murió 3 veces sin publicar" in texto["contexto"]


def test_tras_un_corte_de_cuota_el_escalado_dice_tres_intentos(
    proyecto: Proyecto,
) -> None:
    """T-13: el intento 1 lo cortó la cuota; el 2 y el 3 murieron de verdad."""
    _muerta(proyecto)
    _cuota_de_corregir(proyecto, 1, 101)
    for ejecucion in (201, 301):
        assert aplica(proyecto, decide(proyecto, relanzar=True), ejecucion).result == (
            "corregir"
        )
        proyecto.doble.runs[ejecucion] = "completed"
    decision = decide(proyecto, relanzar=True)
    assert decision.round == Plan("escalar", "intentos-agotados", 1, 3, 2)
    assert aplica(proyecto, decision, 401).result == "escalado"
    (escalado,) = _escalados(proyecto)
    assert "murió 3 veces sin publicar" in _plano(escalado)


# ── El conflicto que dice mergeable, sin CI (#184) ──────────────────────────
#
# GitHub no lanza los workflows pull_request (ci, CodeQL) de un PR en conflicto:
# la corrección se reserva sin esperar a los checks.


@pytest.fixture
def en_conflicto(tmp_path: Path, doble_github: FakeGitHub) -> Proyecto:
    """Un PR que nace en conflicto: main avanzó, mergeable false y ningún check."""
    p = Proyecto(tmp_path / "proyecto", doble_github)
    p.avanza_main()
    p.pull["mergeable"] = False
    return p


def _otra_cabeza(p: Proyecto, ejecucion: int) -> None:
    """La corrección publica otra cabeza que sigue en conflicto, y acaba."""
    p.cambia({"b.txt": f"corregido {ejecucion}\n"})
    p.doble.runs[ejecucion] = "completed"


def test_un_pr_en_conflicto_sin_ningun_check_lanza_la_correccion(
    en_conflicto: Proyecto,
) -> None:
    decision = decide(en_conflicto)
    assert (decision.action, decision.reason, decision.conflict) == (
        "corregir",
        "en-conflicto",
        True,
    )
    assert dict(decision.checks) == {
        "ci": "falta",
        "revision": "falta",
        "politica": "falta",
        "CodeQL": "falta",
    }
    resultado = aplica(en_conflicto, decision, 101)
    assert resultado.result == "corregir"
    assert resultado.correction is not None
    assert (resultado.correction["motivo"], resultado.correction["ronda"]) == (
        "conflicto",
        1,
    )
    assert reservas(en_conflicto) == [
        Reservation(en_conflicto.cabeza, 1, 0, "conflicto", 1, 101)
    ]
    assert not en_conflicto.doble.calls_to("PUT", r".*/update-branch$")
    assert not en_conflicto.doble.calls_to("PUT", r".*/merge$")


@pytest.mark.parametrize("mergeable", [True, None])
def test_sin_conflicto_o_sin_saberlo_y_sin_ci_sigue_esperando(
    en_conflicto: Proyecto, mergeable: bool | None
) -> None:
    """«Desconocido» (null mientras GitHub lo calcula) no es un conflicto."""
    en_conflicto.pull["mergeable"] = mergeable
    decision = decide(en_conflicto)
    assert (decision.action, decision.reason, decision.conflict) == (
        "nada",
        "esperando",
        False,
    )


def test_un_conflicto_con_check_run_queda_pendiente_y_el_workflow_run_lo_lanza(
    en_conflicto: Proyecto,
) -> None:
    """El check_run de politica y el workflow_run de revisar (pull_request_target)."""
    primera = decide(en_conflicto, "check_run")
    assert (primera.action, primera.reason) == ("nada", "corregir-pendiente")
    assert aplica(en_conflicto, primera, 101).result == "nada"
    assert reservas(en_conflicto) == []
    assert aplica(en_conflicto, decide(en_conflicto), 102).result == "corregir"
    assert [r.run for r in reservas(en_conflicto)] == [102]


def test_un_conflicto_con_su_correccion_viva_no_reserva_otra(
    en_conflicto: Proyecto,
) -> None:
    aplica(en_conflicto, decide(en_conflicto), 101)
    segunda = decide(en_conflicto)
    assert (segunda.action, segunda.reason) == ("nada", "correccion-viva")
    assert aplica(en_conflicto, segunda, 102).result == "nada"
    en_conflicto.doble.runs[101] = "completed"  # murió sin publicar
    assert decide(en_conflicto).reason == "correccion-muerta"
    # El repaso: schedule y relanzar dan otro intento de la misma ronda.
    repaso = decide(en_conflicto, "schedule", relanzar=True)
    assert (repaso.action, repaso.reason) == ("corregir", "en-conflicto")
    assert repaso.round == Plan("lanzar", "otro-intento", 1, 2, 1)
    assert aplica(en_conflicto, repaso, 201).result == "corregir"
    assert [(r.round, r.attempt, r.reason) for r in reservas(en_conflicto)] == [
        (1, 1, "conflicto"),
        (1, 2, "conflicto"),
    ]


def test_un_conflicto_con_las_rondas_gastadas_escala_sin_esperar_al_ci(
    en_conflicto: Proyecto,
) -> None:
    assert _ronda(en_conflicto, 101).correction["ronda"] == 1  # type: ignore[index]
    _otra_cabeza(en_conflicto, 101)
    assert _ronda(en_conflicto, 102).correction["ronda"] == 2  # type: ignore[index]
    _otra_cabeza(en_conflicto, 102)
    tercera = decide(en_conflicto)
    assert (tercera.action, tercera.reason, tercera.conflict) == (
        "escalar",
        "rondas-agotadas",
        True,
    )
    assert aplica(en_conflicto, tercera, 103).result == "escalado"
    (escalado,) = _escalados(en_conflicto)
    assert "conflicto con main" in _plano(escalado)
    assert "necesita-pedro" in _etiquetas(en_conflicto)
    # El camino viejo (un conflicto al actualizar) escala con la misma huella:
    # si los dos llegan a la misma cabeza, queda un solo escalado.
    en_conflicto.doble.writer = APP_BOT
    pr_merge.escalate(
        GitHub(en_conflicto.doble),
        REPO,
        tercera,
        pr_rounds.CONFLICT,
        104,
        "rondas-agotadas",
    )
    assert len(_escalados(en_conflicto)) == 1


def test_con_cambios_pedidos_y_en_conflicto_va_primero_la_ronda_de_cambios(
    en_conflicto: Proyecto,
) -> None:
    """La sesión de cambios no trae main: el conflicto es la ronda siguiente."""
    en_conflicto.doble.add_check(
        "revision", "failure", sha=en_conflicto.cabeza, app=LA_APP
    )
    decision = decide(en_conflicto)
    assert (decision.action, decision.reason, decision.conflict) == (
        "corregir",
        "cambios-pedidos",
        False,
    )
    assert aplica(en_conflicto, decision, 101).correction["motivo"] == "cambios"  # type: ignore[index]


@pytest.mark.parametrize(
    "rojo", [{"revision": "cancelled"}, {"politica": "failure"}, {"ci": "failure"}]
)
def test_en_conflicto_con_un_check_en_rojo_tambien_se_corrige(
    en_conflicto: Proyecto, rojo: dict[str, str]
) -> None:
    """Un PR en conflicto no se fusiona nunca; la cabeza nueva recalcula todo."""
    verdes(en_conflicto, **rojo)
    decision = decide(en_conflicto)
    assert (decision.action, decision.reason) == ("corregir", "en-conflicto")


def test_en_conflicto_con_los_cuatro_en_verde_corrige_sin_actualizar(
    en_conflicto: Proyecto,
) -> None:
    """main se movió después del CI: ya no hace falta el 422 de update-branch."""
    verdes(en_conflicto)
    resultado = aplica(en_conflicto, decide(en_conflicto), 101)
    assert (resultado.result, resultado.reason) == ("corregir", "conflicto")
    assert not en_conflicto.doble.calls_to("PUT", r".*/update-branch$")


def test_un_mergeable_false_con_la_rama_al_dia_sigue_como_hoy(
    proyecto: Proyecto,
) -> None:
    """Un dato caducado: sin main detrás de la cabeza no hay conflicto posible."""
    verdes(proyecto)
    proyecto.pull["mergeable"] = False
    decision = decide(proyecto)
    assert (decision.action, decision.reason, decision.conflict) == (
        "fusionar",
        "lista",
        False,
    )


def test_en_conflicto_una_reserva_rota_es_un_error(en_conflicto: Proyecto) -> None:
    """Como con cambios pedidos: una corrección no sale de una reserva ilegible."""
    _rota(en_conflicto)
    with pytest.raises(pr_rounds.RoundsError):
        decide(en_conflicto)


def test_la_decision_de_un_conflicto_va_y_vuelve_por_json(
    en_conflicto: Proyecto,
) -> None:
    decision = decide(en_conflicto)
    datos = json.loads(json.dumps(decision.as_json()))
    assert datos["conflicto"] is True
    # checks solo va al log: checked no lo lee.
    assert pr_merge.checked(datos) == replace(decision, checks=())
    for cambio in (
        {"conflicto": "si"},
        {"conflicto": None},
        {"conflicto": False},  # corregir en-conflicto sin conflicto
        {"motivo": "cambios-pedidos"},  # corregir por cambios con conflicto
    ):
        with pytest.raises(pr_merge.MergeError):
            pr_merge.checked(datos | cambio)
    sin = {k: v for k, v in datos.items() if k != "conflicto"}
    with pytest.raises(pr_merge.MergeError):
        pr_merge.checked(sin)


def test_un_conflicto_no_va_con_motivos_que_no_son_de_una_ronda(
    proyecto: Proyecto,
) -> None:
    verdes(proyecto)
    datos = decide(proyecto).as_json()  # fusionar, lista
    with pytest.raises(pr_merge.MergeError):
        pr_merge.checked(datos | {"conflicto": True})
