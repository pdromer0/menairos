"""``menairos siguiente``: qué lanza el orquestador (T-11, hito-1.md 3.1 y 3.4).

El proyecto es una carpeta con su ``menairos.toml`` (en automático) y sus tareas;
los issues, los PR, los comentarios de la App y las ejecuciones están en el doble
de GitHub. Datos sintéticos.
"""

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from doble_github import APP_BOT, FakeGitHub, user

from menairos import app_comments as ac
from menairos import cli, consumption, launches, notices, orchestrator
from menairos.github import GitHub, GitHubError
from menairos.spec_validation import UsageError
from menairos.tracking import tracking_mark

REPO = "ejemplo/ejemplo"
DIA = date(2026, 12, 8)
TOML = f"""[menairos]
version = "3.1.0-dev"

[proyecto]
nombre = "ejemplo"
repo = "{REPO}"

[stack]
plantillas = ["base"]

[modo]
defecto = "automatico"
"""


def tarea(numero: int, **extra: str) -> str:
    lineas = [
        f"  - id: T-0{numero}",
        '    titulo: "Una tarea"',
        f"    rama: feat/h1-{numero}",
        "    area: general",
        '    especificacion: ["hito-1.md#algo"]',
        '    criterios_aceptacion: ["Algo"]',
    ]
    lineas += [f"    {clave}: {valor}" for clave, valor in extra.items()]
    return "\n".join(lineas) + "\n"


def tareas(hito: int, *cuerpos: str) -> str:
    return f'hito: {hito}\ntitulo: "Hito"\ntareas:\n' + "".join(cuerpos)


class Proyecto:
    def __init__(
        self, raiz: Path, doble: FakeGitHub, texto: str, extra: str = ""
    ) -> None:
        self.raiz = raiz
        self.doble = doble
        (raiz / "docs" / "specs").mkdir(parents=True)
        (raiz / "menairos.toml").write_text(TOML + extra, encoding="utf-8")
        self.tareas(1, texto)
        for nombre in (
            "en-curso",
            "necesita-pedro",
            "modo:manual",
            "modo:automatico",
            "modo:didactico",
        ):
            doble.add_label(nombre)
        for fino in consumption.session_workflows():
            doble.workflow_runs.setdefault(fino, [])
        doble.writer = APP_BOT  # lo que escribe --aplicar es de la App (T-13)

    def tareas(self, hito: int, texto: str) -> None:
        ruta = self.raiz / "docs" / "specs" / f"hito-{hito}.tareas.yaml"
        ruta.write_text(texto, encoding="utf-8")

    def issue(
        self, tarea: int, *etiquetas: str, estado: str = "open", hito: int = 1
    ) -> int:
        cuerpo = f"Algo.\n\n<!-- menairos:tarea=T-0{tarea} hito={hito} -->\n"
        return self.doble.add_issue(
            "Una tarea", cuerpo, etiquetas, state=estado, author=user("ejemplo")
        )["number"]

    def pr(self, tarea: int, **opciones: Any) -> dict[str, Any]:
        opciones.setdefault("author", APP_BOT)
        return self.doble.add_pull(f"feat/h1-{tarea}", "PR", **opciones)

    def sesiones(self, cuantas: int) -> None:
        jobs = [
            {
                "id": 9000 + i,
                "name": "sesion / sesion",
                "status": "completed",
                "conclusion": "success",
                "started_at": f"2026-12-08T{10 + i // 60:02d}:{i % 60:02d}:00Z",
                "run_attempt": 1,
                "steps": [{"name": "Set up job", "status": "completed"}],
            }
            for i in range(cuantas)
        ]
        self.doble.workflow_runs["revisar.yml"] = [
            {
                "id": 777,
                "created_at": "2026-12-08T09:00:00Z",
                "updated_at": "2026-12-08T20:00:00Z",
                "status": "completed",
                "conclusion": "success",
            }
        ]
        self.doble.run_jobs[777] = jobs

    def decide(self, evento: orchestrator.Event | None = None) -> orchestrator.Decision:
        return orchestrator.decide(
            self.raiz,
            REPO,
            evento or orchestrator.Event(),
            client=GitHub(self.doble, read_only=True),
            today=DIA,
        )

    def aplica(self, decision: orchestrator.Decision) -> dict[str, Any]:
        return orchestrator.apply(decision, REPO, 4242, client=GitHub(self.doble))


@pytest.fixture
def p(tmp_path: Path, doble_github: FakeGitHub) -> Proyecto:
    return Proyecto(
        tmp_path / "p", doble_github, tareas(1, tarea(1), tarea(2), tarea(3))
    )


# --- La elección


def test_elige_en_el_orden_del_yaml_y_no_del_numero(p: Proyecto) -> None:
    p.issue(3)  # 1
    p.issue(2)  # 2
    decision = p.decide()
    assert (decision.action, decision.reason) == ("implementar", "elegida")
    assert (decision.task, decision.issue, decision.branch) == ("T-02", 2, "feat/h1-2")
    assert (decision.milestone, decision.attempt) == (1, 1)


def test_elige_primero_el_hito_menor(tmp_path: Path, doble_github: FakeGitHub) -> None:
    p = Proyecto(tmp_path / "p", doble_github, tareas(1, tarea(1)))
    p.tareas(2, tareas(2, tarea(5)))
    p.issue(5, hito=2)
    p.issue(1)
    assert (p.decide().task, p.decide().milestone) == ("T-01", 1)


@pytest.mark.parametrize(
    ("preparar", "esperada"),
    [
        (lambda p: p.issue(1, "en-curso"), "T-02"),
        (lambda p: p.issue(1, "necesita-pedro"), "T-02"),
        (lambda p: (p.issue(1), p.pr(1)), "T-02"),
        (lambda p: p.issue(1, "modo:manual"), "T-02"),
        (lambda p: p.issue(1, "modo:manual", "modo:automatico"), "T-02"),
        (lambda p: p.issue(1, estado="closed"), "T-02"),
    ],
)
def test_no_elige_una_que_no_puede_lanzar(
    tmp_path: Path, doble_github: FakeGitHub, preparar: Any, esperada: str
) -> None:
    p = Proyecto(tmp_path / "p", doble_github, tareas(1, tarea(1), tarea(2)), "\n")
    (p.raiz / "menairos.toml").write_text(
        TOML + "\n[autonomia]\nparalelismo = 2\n", encoding="utf-8"
    )
    preparar(p)
    p.issue(2)
    assert p.decide().task == esperada


@pytest.mark.parametrize(
    "extra",
    [
        {"depende_de": "[T-02]"},
        {"donde": "local"},
        {"quien": "codex"},
        {"modo": "manual"},
        {"modo": "didactico"},
    ],
)
def test_no_elige_dependientes_locales_codex_ni_manuales(
    tmp_path: Path, doble_github: FakeGitHub, extra: dict[str, str]
) -> None:
    p = Proyecto(tmp_path / "p", doble_github, tareas(1, tarea(1, **extra), tarea(2)))
    p.issue(1)
    p.issue(2, "en-curso")
    (p.raiz / "menairos.toml").write_text(
        TOML + "\n[autonomia]\nparalelismo = 2\n", encoding="utf-8"
    )
    decision = p.decide()
    assert (decision.action, decision.reason) == ("nada", "sin-tareas")


def test_la_etiqueta_automatico_gana_al_modo_manual_de_la_tarea(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    p = Proyecto(tmp_path / "p", doble_github, tareas(1, tarea(1, modo="manual")))
    p.issue(1, "modo:automatico")
    assert p.decide().task == "T-01"


def test_una_tarea_sin_publicar_no_se_elige(p: Proyecto) -> None:
    p.issue(3)
    assert p.decide().task == "T-03"


def test_en_un_proyecto_manual_no_lanza_nada(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    p = Proyecto(tmp_path / "p", doble_github, tareas(1, tarea(1)))
    (p.raiz / "menairos.toml").write_text(
        TOML.replace('defecto = "automatico"', 'defecto = "manual"'), encoding="utf-8"
    )
    p.issue(1)
    assert p.decide().reason == "sin-tareas"


# --- Las plazas


def test_una_plaza_ocupada_con_paralelismo_1_no_lanza(p: Proyecto) -> None:
    p.issue(1, "en-curso")
    p.issue(2)
    decision = p.decide()
    assert (decision.action, decision.reason) == ("nada", "plazas-llenas")
    assert (decision.occupied, decision.parallel) == (1, 1)
    assert decision.in_progress == (1,)


def test_con_paralelismo_2_y_una_ocupada_lanza(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    p = Proyecto(
        tmp_path / "p",
        doble_github,
        tareas(1, tarea(1), tarea(2)),
        "\n[autonomia]\nparalelismo = 2\n",
    )
    p.issue(1, "en-curso")
    p.issue(2)
    assert (p.decide().task, p.decide().occupied) == ("T-02", 1)


def test_ni_el_pr_abierto_ni_la_tarea_local_o_manual_ocupan_plaza(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    texto = tareas(
        1, tarea(1), tarea(2, donde="local"), tarea(3, modo="manual"), tarea(4)
    )
    p = Proyecto(tmp_path / "p", doble_github, texto)
    p.issue(1, "en-curso")
    p.pr(1)
    p.issue(2, "en-curso")
    p.issue(3, "en-curso")
    p.issue(4)
    decision = p.decide()
    assert (decision.task, decision.occupied) == ("T-04", 0)
    assert decision.in_progress == (1, 3, 4)


def test_dos_disparos_con_una_plaza_lanzan_una_sola_sesion(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    """El grupo menairos-plaza los pone en fila: el segundo decide tras el
    en-curso del primero y no lanza."""
    p = Proyecto(tmp_path / "p", doble_github, tareas(1, tarea(1), tarea(2)))
    p.issue(1)
    p.issue(2)
    primera = p.decide()
    assert p.aplica(primera)["hecho"] == "lanzado"
    segunda = p.decide()
    assert (segunda.action, segunda.reason) == ("nada", "plazas-llenas")
    assert p.aplica(segunda)["hecho"] == "nada"
    etiquetadas = doble_github.calls_to("POST", rf"repos/{REPO}/issues/[0-9]+/labels")
    assert len(etiquetadas) == 1


# --- El tope diario


@pytest.mark.parametrize(("sesiones", "lanza"), [(14, True), (15, False), (16, False)])
def test_el_tope_diario(p: Proyecto, sesiones: int, lanza: bool) -> None:
    p.issue(1)
    p.sesiones(sesiones)
    decision = p.decide()
    assert (decision.action == "implementar") is lanza
    assert decision.count is not None
    assert decision.count.sessions == sesiones
    if not lanza:
        assert decision.reason == "presupuesto"
        assert notices.budget(1, DIA, sesiones, 15) in decision.notices


def test_el_tope_actua_tambien_en_modo_observacion(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    p = Proyecto(
        tmp_path / "p",
        doble_github,
        tareas(1, tarea(1)),
        "\n[guardarrailes]\nsesiones_dia = 2\nmodo_observacion = true\n",
    )
    p.issue(1)
    p.sesiones(2)
    assert p.decide().reason == "presupuesto"


def test_sin_tarea_que_lanzar_no_cuenta_las_sesiones(p: Proyecto) -> None:
    p.issue(1, "en-curso")
    p.decide()
    assert not p.doble.calls_to("GET", r".*/actions/workflows/.*/runs")


# --- Falla cerrado


def test_sin_poder_contar_las_sesiones_no_lanza_y_avisa(p: Proyecto) -> None:
    p.issue(1)
    p.doble.fail(500, path=re.compile(r".*/actions/workflows/.*/runs"), times=None)
    decision = p.decide()
    assert (decision.action, decision.reason) == ("nada", "sesiones-ilegibles")
    assert notices.closed(notices.UNREADABLE_SESSIONS, DIA, 1) in decision.notices


@pytest.mark.parametrize("ruta", [rf"repos/{REPO}/issues", rf"repos/{REPO}/pulls"])
def test_sin_poder_leer_las_tareas_no_lanza_y_avisa(p: Proyecto, ruta: str) -> None:
    p.issue(1)
    p.doble.fail(500, path=ruta, times=None)
    decision = p.decide()
    assert (decision.action, decision.reason) == ("nada", "plazas-ilegibles")
    assert decision.notices == (notices.closed(notices.UNREADABLE_SLOTS, DIA),)


def test_sin_poder_leer_el_intento_no_lanza(p: Proyecto) -> None:
    numero = p.issue(1)
    p.doble.add_comment(numero, "un comentario")
    p.doble.fail(500, path=rf"repos/{REPO}/issues/{numero}/comments", times=None)
    assert p.decide().reason == "plazas-ilegibles"


# --- Los eventos


def test_la_respuesta_de_pedro_con_el_pr_abierto_lanza_corregir(p: Proyecto) -> None:
    numero = p.issue(1)
    pr = p.pr(1, head_sha="c" * 40)
    p.issue(2)
    evento = orchestrator.Event("issues", "unlabeled", numero, "necesita-pedro")
    decision = p.decide(evento)
    assert (decision.action, decision.reason) == ("corregir", "respuesta-con-pr")
    assert (decision.pr, decision.head, decision.branch) == (
        pr["number"],
        "c" * 40,
        "feat/h1-1",
    )


def test_la_respuesta_con_la_plaza_llena_o_el_tope_lanza_igual_corregir(
    p: Proyecto,
) -> None:
    numero = p.issue(1)
    p.pr(1)
    p.issue(2, "en-curso")
    p.sesiones(20)
    evento = orchestrator.Event("issues", "unlabeled", numero, "necesita-pedro")
    assert p.decide(evento).action == "corregir"
    assert not p.doble.calls_to("GET", r".*/actions/workflows/.*/runs")


def test_la_respuesta_sin_pr_vuelve_a_elegir(p: Proyecto) -> None:
    numero = p.issue(1)
    evento = orchestrator.Event("issues", "unlabeled", numero, "necesita-pedro")
    assert (p.decide(evento).action, p.decide(evento).task) == ("implementar", "T-01")


def test_quitar_otra_etiqueta_con_el_pr_abierto_no_es_una_respuesta(
    p: Proyecto,
) -> None:
    numero = p.issue(1)
    p.pr(1)
    evento = orchestrator.Event("issues", "unlabeled", numero, "modo:manual")
    assert p.decide(evento).action != "corregir"


def test_el_cierre_de_un_issue_que_no_es_de_tarea_no_hace_nada(p: Proyecto) -> None:
    p.issue(1)
    cuerpo = f"{tracking_mark(1, 9).text}\n### Seguimiento del hito 1\n"
    seguimiento = p.doble.add_issue("S", cuerpo, (), author=APP_BOT, state="closed")
    evento = orchestrator.Event("issues", "closed", seguimiento["number"])
    decision = p.decide(evento)
    assert (decision.action, decision.reason) == ("nada", "no-es-tarea")


def test_el_cierre_de_una_tarea_lanza_la_siguiente(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    p = Proyecto(
        tmp_path / "p", doble_github, tareas(1, tarea(1), tarea(2, depende_de="[T-01]"))
    )
    uno = p.issue(1, estado="closed")
    p.issue(2)
    decision = p.decide(orchestrator.Event("issues", "closed", uno))
    assert decision.task == "T-02"


def test_reanudar_y_arrancar_un_hito_recien_publicado_con_workflow_dispatch(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    p = Proyecto(tmp_path / "p", doble_github, tareas(1, tarea(1)))
    assert p.decide().reason == "sin-tareas"  # sin publicar
    p.issue(1)  # publicado
    assert p.decide().task == "T-01"


# --- Los avisos y las tareas locales


def test_la_tarea_local_se_asigna_y_avisa_y_sigue_con_las_independientes(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    texto = tareas(1, tarea(1, donde="local"), tarea(2, depende_de="[T-01]"), tarea(3))
    p = Proyecto(tmp_path / "p", doble_github, texto)
    uno = p.issue(1)
    p.issue(2)
    p.issue(3)
    decision = p.decide()
    assert decision.task == "T-03"
    assert decision.assign == (uno,)
    assert notices.local(1, "T-01", uno) in decision.notices
    hecho = p.aplica(decision)
    assert hecho["asignados"] == [uno]
    assert doble_github.issues[uno]["assignees"][0]["login"] == "ejemplo"
    assert p.decide().assign == ()


def test_el_hito_parado_avisa_con_sus_filas(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    texto = tareas(
        1,
        tarea(1, donde="local"),
        tarea(2, depende_de="[T-01]"),
        tarea(3, quien="codex"),
    )
    p = Proyecto(tmp_path / "p", doble_github, texto)
    p.issue(1)
    p.issue(2)
    p.issue(3)
    decision = p.decide()
    assert decision.reason == "sin-tareas"
    [parado] = [n for n in decision.notices if n.code == "parado"]
    assert parado.rows == (
        "T-01 (#1): local pendiente · lanzar /implementar 1",
        "T-02 (#2): pendiente · espera a T-01",
        "T-03 (#3): esperando a Pedro · la hace Codex",
    )


# --- El intento


def test_el_intento_sigue_al_mayor_de_implementar_de_la_tarea(p: Proyecto) -> None:
    numero = p.issue(1)

    def marca(
        tipo: str, papel: str, intento: int, tarea: str = "T-01", hito: int = 1
    ) -> None:
        texto = ac.Mark(tipo, hito, tarea, papel, intento, 5, "a" * 16).text
        p.doble.add_comment(numero, f"{texto}\nalgo", APP_BOT)

    marca("fallo", "implementar", 1)
    marca("escalado", "implementar", 2)
    marca("metricas", "revisar", 7)
    marca("reserva", "corregir", 9)
    marca("sesion", "implementar", 8, tarea="T-02")
    marca("sesion", "implementar", 8, hito=2)
    p.doble.add_comment(
        numero, ac.Mark("sesion", 1, "T-01", "implementar", 6, 5, "a" * 16).text
    )
    # Pedro respondió el escalado: sin ello la política espera (T-16) y no lanza.
    p.doble.add_comment(numero, "A", created_at="2026-01-02T03:05:00Z")
    p.doble.add_event(numero, "unlabeled", "necesita-pedro")
    assert p.decide().attempt == 3


# --- La política de intentos (T-16)


def _sesion(
    p: Proyecto,
    numero: int,
    intento: int,
    resultado: str,
    hora: str,
    *,
    tarea: str = "T-01",
) -> None:
    marca = ac.Mark("sesion", 1, tarea, "implementar", intento, 100 + intento, "a" * 16)
    cuerpo = ac.session_comment(marca, {"resultado": resultado, "motivo": "x"})
    assert cuerpo is not None
    p.doble.add_comment(numero, cuerpo, APP_BOT, created_at=f"2026-12-08T{hora}Z")


def _escalado(p: Proyecto, numero: int, intento: int, hora: str) -> None:
    marca = ac.Mark(
        "escalado", 1, "T-01", "implementar", intento, 100 + intento, "a" * 16
    )
    cuerpo = f"{marca.text}\n### Escalado\n"
    p.doble.add_comment(numero, cuerpo, APP_BOT, created_at=f"2026-12-08T{hora}Z")


def test_dos_fallos_no_lanzan_un_tercer_implementar(p: Proyecto) -> None:
    numero = p.issue(1)
    _sesion(p, numero, 1, "fallo", "09:00:00")
    _sesion(p, numero, 2, "fallo", "10:00:00")
    decision = p.decide()
    assert (decision.action, decision.reason) == ("nada", "sin-tareas")
    assert decision.attempt is None and decision.issue is None


def test_dos_fallos_de_la_primera_dejan_pasar_a_la_siguiente_tarea(p: Proyecto) -> None:
    primera = p.issue(1)
    p.issue(2)
    _sesion(p, primera, 1, "fallo", "09:00:00")
    _sesion(p, primera, 2, "plan-rechazado", "10:00:00")
    decision = p.decide()
    assert (decision.action, decision.task, decision.attempt) == (
        "implementar",
        "T-02",
        1,
    )


def test_la_tabla_muestra_la_tarea_frenada_esperando_a_pedro(p: Proyecto) -> None:
    from menairos import milestone_status as status

    numero = p.issue(1)
    _sesion(p, numero, 1, "fallo", "09:00:00")
    _sesion(p, numero, 2, "fallo", "10:00:00")
    lectura = status.read_status(
        GitHub(p.doble, read_only=True),
        p.raiz,
        status.snapshot(GitHub(p.doble), REPO),
        1,
    )
    fila = lectura.rows[0]
    assert (fila.state, fila.step) == ("esperando a Pedro", "intentos agotados")


def test_un_fallo_si_lanza_y_con_el_numero_siguiente(p: Proyecto) -> None:
    numero = p.issue(1)
    _sesion(p, numero, 1, "fallo", "09:00:00")
    decision = p.decide()
    assert (decision.action, decision.task, decision.attempt) == (
        "implementar",
        "T-01",
        2,
    )


def test_un_fallo_se_reintenta_con_opus_en_el_contexto_de_la_sesion(
    p: Proyecto,
) -> None:
    """De punta a punta: lo que lanza `siguiente` y el modelo que da `contexto`."""
    from menairos.task_context import build_context

    numero = p.issue(1)
    _sesion(p, numero, 1, "fallo", "09:00:00")
    decision = p.decide()
    assert decision.action == "implementar" and decision.attempt == 2
    (p.raiz / "docs" / "specs" / "hito-1.md").write_text(
        "# Hito\n\n## algo\n\nTexto.\n", encoding="utf-8"
    )
    contexto = build_context(p.raiz, numero, client=GitHub(p.doble, read_only=True))
    assert contexto.ok
    assert contexto.models is not None
    assert contexto.models["implementacion"] == {"modelo": "opus", "esfuerzo": "high"}
    assert contexto.attempts is not None and contexto.attempts["fallos"] == 1


def test_un_escalado_sin_cerrar_no_se_lanza(p: Proyecto) -> None:
    """Cortado entre su comentario y su etiqueta, o la etiqueta quitada por otra."""
    numero = p.issue(1)
    _sesion(p, numero, 1, "escalado", "09:00:00")
    _escalado(p, numero, 1, "09:00:01")
    assert p.decide().reason == "sin-tareas"
    p.doble.add_event(
        numero,
        "unlabeled",
        "necesita-pedro",
        actor=user("colaboradora"),
        created_at="2026-12-08T09:30:00Z",
    )
    decision = p.decide()
    assert decision.action == "nada"


def test_un_escalado_respondido_se_lanza_con_fallos_a_cero(p: Proyecto) -> None:
    numero = p.issue(1)
    _sesion(p, numero, 1, "fallo", "08:00:00")
    _sesion(p, numero, 2, "escalado", "09:00:00")
    _escalado(p, numero, 2, "09:00:01")
    p.doble.add_comment(numero, "A", created_at="2026-12-08T09:20:00Z")
    p.doble.add_event(
        numero, "unlabeled", "necesita-pedro", created_at="2026-12-08T09:30:00Z"
    )
    decision = p.decide()
    assert (decision.action, decision.attempt) == ("implementar", 3)


def test_la_retirada_de_pedro_sin_responder_relanza_y_no_es_un_fallo(
    p: Proyecto,
) -> None:
    """Como en las pruebas reales de T-14: la sesión vuelve a escalar (§4.5)."""
    numero = p.issue(1)
    _sesion(p, numero, 1, "escalado", "09:00:00")
    _escalado(p, numero, 1, "09:00:01")
    p.doble.add_event(
        numero, "unlabeled", "necesita-pedro", created_at="2026-12-08T09:30:00Z"
    )
    decision = p.decide()
    assert (decision.action, decision.attempt) == ("implementar", 2)


def test_un_historial_que_no_se_lee_no_lanza(p: Proyecto) -> None:
    numero = p.issue(1)
    _sesion(p, numero, 1, "fallo", "09:00:00")
    p.doble.comments[numero][-1]["created_at"] = "ayer"
    assert p.decide().action == "nada"


# --- Lo que escribe


def test_aplicar_pone_en_curso_y_espera_a_verlo_en_la_lista(p: Proyecto) -> None:
    numero = p.issue(1)
    decision = p.decide()
    hecho = p.aplica(decision)
    assert hecho == {
        "hecho": "lanzado",
        "motivo": "elegida",
        "issue": numero,
        "asignados": [],
    }
    assert "en-curso" in {e["name"] for e in p.doble.issues[numero]["labels"]}
    # Relee la lista después del POST, antes de soltar el grupo.
    llamadas = [(c.method, c.path, c.query.get("labels")) for c in p.doble.calls]
    puesta = llamadas.index(("POST", f"repos/{REPO}/issues/{numero}/labels", None))
    assert ("GET", f"repos/{REPO}/issues", "en-curso") in llamadas[puesta + 1 :]


def test_aplicar_deja_la_marca_de_lanzamiento_tras_ver_en_curso(p: Proyecto) -> None:
    """T-13: la ejecución del lanzamiento queda escrita, y releída, antes de
    soltar el grupo; el repaso sabe por ella si la sesión sigue viva."""
    numero = p.issue(1)
    p.aplica(p.decide())
    marcas = launches.launches(
        p.doble.comments[numero], milestone=1, task="T-01", role="implementar"
    )
    assert [(m.attempt, m.run) for m in marcas] == [(1, 4242)]
    llamadas = [(c.method, c.path, c.query.get("labels")) for c in p.doble.calls]
    lista = llamadas.index(("GET", f"repos/{REPO}/issues", "en-curso"))
    comentario = llamadas.index(
        ("POST", f"repos/{REPO}/issues/{numero}/comments", None)
    )
    assert lista < comentario
    assert ("GET", f"repos/{REPO}/issues/{numero}/comments", None) in llamadas[
        comentario + 1 :
    ]


def test_aplicar_no_repite_la_marca_de_su_ejecucion(p: Proyecto) -> None:
    numero = p.issue(1)
    decision = p.decide()
    p.doble.add_comment(
        numero,
        launches.launch_comment(
            1, "T-01", "implementar", 1, 4242, launches.run_url(REPO, 4242)
        ),
        APP_BOT,
    )
    assert p.aplica(decision)["hecho"] == "lanzado"
    assert not p.doble.calls_to("POST", rf"repos/{REPO}/issues/{numero}/comments")


def test_el_intento_cuenta_las_marcas_de_lanzamiento(p: Proyecto) -> None:
    """Un intento que murió sin comentario no reutiliza su número (T-13)."""
    numero = p.issue(1)
    p.doble.add_comment(
        numero,
        launches.launch_comment(
            1, "T-01", "implementar", 2, 77, launches.run_url(REPO, 77)
        ),
        APP_BOT,
    )
    assert p.decide().attempt == 3


@pytest.mark.parametrize(
    "cambio",
    [
        lambda p, n: p.doble.add_issue("X", "x", ("en-curso",)),
        lambda p, n: p.pr(1),
        lambda p, n: p.doble.issues[n]["labels"].append({"name": "necesita-pedro"}),
        lambda p, n: p.doble.issues[n].update(state="closed"),
    ],
)
def test_aplicar_relee_y_no_lanza_si_algo_cambio(p: Proyecto, cambio: Any) -> None:
    numero = p.issue(1)
    decision = p.decide()
    cambio(p, numero)
    assert p.aplica(decision)["hecho"] == "cambio"
    assert not p.doble.calls_to("POST", rf"repos/{REPO}/issues/{numero}/labels")


def test_la_decision_va_y_vuelve_por_json(p: Proyecto) -> None:
    p.issue(1)
    p.issue(2, "en-curso")
    decision = p.decide()
    leida = orchestrator.checked(json.loads(json.dumps(decision.as_json())))
    assert leida.as_json() == {**decision.as_json(), "sesiones": None}


@pytest.mark.parametrize(
    "cambio",
    [
        {"accion": "lanzar"},
        {"motivo": ""},
        {"issue": 0},
        {"tarea": "T-1"},
        {"rama": None},
        {"intento": None},
        {"en_curso": [0]},
        {"plazas": {"ocupadas": 0, "paralelismo": 0}},
        {"avisos": [{"codigo": "x"}]},
    ],
)
def test_una_decision_sin_su_forma_se_rechaza(
    p: Proyecto, cambio: dict[str, Any]
) -> None:
    p.issue(1)
    datos = {**p.decide().as_json(), **cambio}
    with pytest.raises(UsageError):
        orchestrator.checked(datos)


def test_otro_repo_que_el_del_toml_es_un_error(p: Proyecto) -> None:
    with pytest.raises(UsageError):
        orchestrator.decide(p.raiz, "otro/repo", client=GitHub(p.doble, read_only=True))


# --- La orden


def test_siguiente_da_la_decision_en_json(
    p: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    p.issue(1)
    codigo = cli.main(["siguiente", "--raiz", str(p.raiz), "--dia", "2026-12-08"])
    assert codigo == 0
    datos = json.loads(capsys.readouterr().out)
    assert (datos["accion"], datos["tarea"], datos["intento"]) == (
        "implementar",
        "T-01",
        1,
    )


def test_siguiente_aplica_con_la_ejecucion(
    p: Proyecto, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    numero = p.issue(1)
    fichero = tmp_path / "decision.json"
    fichero.write_text(json.dumps(p.decide().as_json()), encoding="utf-8")
    codigo = cli.main(
        [
            "siguiente",
            "--raiz",
            str(p.raiz),
            "--aplicar",
            str(fichero),
            "--ejecucion",
            "9",
        ]
    )
    assert codigo == 0
    assert json.loads(capsys.readouterr().out)["hecho"] == "lanzado"
    assert "en-curso" in {e["name"] for e in p.doble.issues[numero]["labels"]}


@pytest.mark.parametrize(
    "opciones",
    [
        ["--evento", "issues"],
        ["--evento", "issues", "--accion", "closed"],
        ["--evento", "issues", "--accion", "unlabeled", "--issue", "1"],
        ["--evento", "issues", "--accion", "closed", "--issue", "1", "--etiqueta", "x"],
        ["--issue", "1"],
        ["--aplicar", "x.json"],
        ["--ejecucion", "3"],
        ["--aplicar", "x.json", "--ejecucion", "3", "--dia", "2026-12-08"],
    ],
)
def test_siguiente_rechaza_opciones_que_no_van_juntas(
    p: Proyecto, opciones: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["siguiente", "--raiz", str(p.raiz), *opciones]) == 2
    assert "menairos siguiente: error:" in capsys.readouterr().err


# --- Los hallazgos de la revisión del PR 1


def test_un_en_curso_que_no_es_de_tarea_no_bloquea_el_lanzamiento(
    p: Proyecto,
) -> None:
    p.doble.add_issue("Suelto", "sin marca", ("en-curso",))
    numero = p.issue(1)
    decision = p.decide()
    assert decision.task == "T-01"
    assert p.aplica(decision)["hecho"] == "lanzado"
    assert "en-curso" in {e["name"] for e in p.doble.issues[numero]["labels"]}


def test_sin_ver_el_en_curso_en_la_lista_falla_cerrado(
    p: Proyecto, monkeypatch: pytest.MonkeyPatch
) -> None:
    p.issue(1)
    decision = p.decide()
    monkeypatch.setattr(orchestrator, "_in_progress", lambda client, repo: set())
    with pytest.raises(GitHubError, match="no se lanza la sesión"):
        p.aplica(decision)


def test_una_fila_larga_del_hito_parado_se_recorta_y_la_decision_vale(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    otras = [f"T-{n}" for n in range(10, 40)]
    cuerpos = [
        tarea(1, donde="local"),
        tarea(2, depende_de=f"[T-01, {', '.join(otras)}]"),
    ]
    cuerpos += [
        tarea(1, depende_de="[T-01]")
        .replace("T-01", ident, 1)
        .replace("h1-1", ident.lower())
        for ident in otras
    ]
    p = Proyecto(tmp_path / "p", doble_github, tareas(1, *cuerpos))
    p.issue(1)
    p.issue(2)
    decision = p.decide()
    [parado] = [n for n in decision.notices if n.code == "parado"]
    assert len(parado.rows[1]) < 160
    assert parado.rows[1].endswith("…")
    assert orchestrator.checked(decision.as_json()).notices == decision.notices


def test_sin_poder_leer_el_intento_conserva_los_avisos(
    tmp_path: Path, doble_github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    p = Proyecto(
        tmp_path / "p", doble_github, tareas(1, tarea(1, donde="local"), tarea(2))
    )
    p.issue(1)
    p.issue(2)

    def falla(*args: Any) -> int:
        raise GitHubError("502", status=502, method="GET", path="comments")

    monkeypatch.setattr(orchestrator, "_next_attempt", falla)
    decision = p.decide()
    assert decision.reason == "plazas-ilegibles"
    assert notices.local(1, "T-01", 1) in decision.notices
    assert notices.closed(notices.UNREADABLE_SLOTS, DIA, 1) in decision.notices
    assert decision.assign == (1,)


def test_una_marca_que_no_se_ve_sale_con_2_sin_traza(
    p: Proyecto, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Hallazgo de /code-review de T-13: LaunchError falla cerrado, con 2."""
    p.issue(1)
    fichero = tmp_path / "decision.json"
    fichero.write_text(json.dumps(p.decide().as_json()), encoding="utf-8")
    p.doble.writer = None  # la lista nunca la muestra como de la App
    orden = ["siguiente", "--raiz", str(p.raiz), "--aplicar", str(fichero)]
    assert cli.main([*orden, "--ejecucion", "9"]) == 2
    salida = capsys.readouterr()
    assert salida.out == "" and "no se ve tras escribirla" in salida.err


def test_un_implementar_sin_hito_no_se_acepta(p: Proyecto) -> None:
    p.issue(1)
    datos = p.decide().as_json() | {"hito": None}
    with pytest.raises(UsageError):
        orchestrator.checked(datos)


@pytest.mark.parametrize(("sesiones", "avisa"), [(10, False), (11, True), (14, True)])
def test_avisa_al_lanzar_la_sesion_que_llega_al_80_del_dia(
    p: Proyecto, sesiones: int, avisa: bool
) -> None:
    p.issue(1)
    p.sesiones(sesiones)
    decision = p.decide()
    assert decision.action == "implementar"
    esperado = notices.budget_warning(1, DIA, sesiones + 1, 15)
    assert (esperado in decision.notices) is avisa
    codigos = [n.code for n in decision.notices]
    assert codigos == (["presupuesto-aviso"] if avisa else [])


def test_con_el_tope_agotado_solo_avisa_de_eso(p: Proyecto) -> None:
    p.issue(1)
    p.sesiones(15)
    assert [n.code for n in p.decide().notices] == ["presupuesto"]


def test_con_aviso_al_100_no_hay_aviso_previo(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    p = Proyecto(
        tmp_path / "p",
        doble_github,
        tareas(1, tarea(1)),
        "\n[guardarrailes]\nsesiones_dia = 2\naviso_presupuesto_pct = 100\n",
    )
    p.issue(1)
    p.sesiones(1)
    decision = p.decide()
    assert decision.action == "implementar"
    assert decision.notices == ()


# --- El N.1: solo con la publicación completa (T-19, 2.ª validación, R-26)

N1_TITULO = "Hito 1.1 — Corrección"


def n1(*numeros: int) -> str:
    """El YAML del N.1 del hito 1, con una tarea fix/h1.1-vk por número."""
    cuerpos = [
        tarea(n, modo="automatico").replace(f"feat/h1-{n}", f"fix/h1.1-v{n}")
        for n in numeros
    ]
    return f'hito: 1\ntitulo: "{N1_TITULO}"\ntareas:\n' + "".join(cuerpos)


def con_n1(p: Proyecto, *numeros: int, **milestone: Any) -> dict[str, Any]:
    """T-01 hecha; el N.1 con sus tareas y su milestone, sin issues aún."""
    ruta = p.raiz / "docs" / "specs" / "hito-1" / "correccion.tareas.yaml"
    ruta.parent.mkdir(parents=True)
    ruta.write_text(n1(*numeros), encoding="utf-8")
    p.issue(1, estado="closed")
    return p.doble.add_milestone(N1_TITULO, **milestone)


def issue_n1(p: Proyecto, numero: int, grupo: dict[str, Any]) -> int:
    cuerpo = f"Algo.\n\n<!-- menairos:tarea=T-0{numero} hito=1 -->\n"
    return p.doble.add_issue(
        "Una tarea", cuerpo, author=user("ejemplo"), milestone=grupo["number"]
    )["number"]


def marca(p: Proyecto, grupo: dict[str, Any], *numeros: int) -> None:
    from menairos import task_files

    tareas = [{"id": f"T-0{n}", "rama": f"fix/h1.1-v{n}"} for n in numeros]
    grupo["description"] = "N.1\n\n" + task_files.publication_mark(1, tareas)


@pytest.fixture
def p1(tmp_path: Path, doble_github: FakeGitHub) -> Proyecto:
    return Proyecto(tmp_path / "p", doble_github, tareas(1, tarea(1)))


def test_con_la_publicacion_parcial_no_elige_nada_del_n1(p1: Proyecto) -> None:
    grupo = con_n1(p1, 2, 3)
    issue_n1(p1, 2, grupo)  # T-03 aún sin issue: el corte de --aprobar
    marca(p1, grupo, 2, 3)
    assert p1.decide().action == "nada"


def test_sin_la_marca_no_elige_nada_del_n1(p1: Proyecto) -> None:
    grupo = con_n1(p1, 2)
    issue_n1(p1, 2, grupo)
    assert p1.decide().action == "nada"


def test_con_la_publicacion_completa_elige_la_tarea_del_n1(p1: Proyecto) -> None:
    grupo = con_n1(p1, 2, 3)
    n = issue_n1(p1, 2, grupo)
    issue_n1(p1, 3, grupo)
    marca(p1, grupo, 2, 3)
    decision = p1.decide()
    assert (decision.action, decision.task, decision.issue) == (
        "implementar",
        "T-02",
        n,
    )
    assert (decision.milestone, decision.branch) == (1, "fix/h1.1-v2")


@pytest.mark.parametrize(
    "estropea",
    [
        lambda p, g: marca(p, g, 2),  # la huella de otras tareas
        lambda p, g: g.update(creator=user("otra-persona")),
        lambda p, g: g.update(creator={**user("ejemplo"), "type": "Bot"}),
        lambda p, g: g.update(title="Otro milestone"),
        lambda p, g: g.update(description=g["description"] * 2),  # dos marcas
    ],
)
def test_una_marca_que_no_vale_no_publica_el_n1(p1: Proyecto, estropea: Any) -> None:
    grupo = con_n1(p1, 2, 3)
    issue_n1(p1, 2, grupo)
    issue_n1(p1, 3, grupo)
    marca(p1, grupo, 2, 3)
    estropea(p1, grupo)
    assert p1.decide().action == "nada"


def test_las_tareas_del_n1_en_dos_milestones_no_estan_publicadas(
    p1: Proyecto,
) -> None:
    grupo = con_n1(p1, 2, 3)
    otro = p1.doble.add_milestone("Otro")
    issue_n1(p1, 2, grupo)
    issue_n1(p1, 3, otro)
    marca(p1, grupo, 2, 3)
    otro["description"] = grupo["description"]
    assert p1.decide().action == "nada"


# --- La fusión del PR de cierre (T-19, 2.ª validación, R-06 y R-28)


def _seguimiento(p: Proyecto) -> int:
    cuerpo = tracking_mark(1, 5).text + "\n### Seguimiento del hito 1\n"
    return p.doble.add_issue(
        "Seguimiento", cuerpo, state="closed", author=user("ejemplo")
    )["number"]


@pytest.mark.parametrize(
    ("fusionado", "autor", "motivo"),
    [
        (True, APP_BOT, "fusion-de-cierre"),
        (False, APP_BOT, "no-es-tarea"),
        (True, user("ejemplo"), "no-es-tarea"),
    ],
    ids=["fusionado", "abierto", "de-pedro"],
)
def test_el_evento_de_la_fusion_del_pr_de_cierre_no_lanza_nada(
    p1: Proyecto, fusionado: bool, autor: Any, motivo: str
) -> None:
    """Lo reconoce por su rama de cierre (closing_branch), con el N.1 a medio
    publicar: el evento llega antes de que --aprobar ponga la marca."""
    grupo = con_n1(p1, 2)
    issue_n1(p1, 2, grupo)  # publicado a medias: sin marca
    numero = _seguimiento(p1)
    p1.doble.add_pull("chore/h1-cierre", "PR", author=autor, merged=fusionado)
    evento = orchestrator.Event(orchestrator.ISSUES, "closed", numero)
    decision = p1.decide(evento)
    assert (decision.action, decision.reason) == ("nada", motivo)
