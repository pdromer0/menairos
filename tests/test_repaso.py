"""``menairos repaso``: lo que termina el repaso programado (T-13, hito-1.md 3.3).

El proyecto es una carpeta con su ``menairos.toml`` (en automático) y sus tareas;
los issues, los PR, los comentarios de la App y las ejecuciones están en el doble
de GitHub. La decisión de la fusión de cada PR (:func:`menairos.pr_merge.decide`,
con sus propios tests) es aquí un doble que apunta con qué se la llama. Datos
sintéticos.
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from doble_github import APP_BOT, OWNER_ID, FakeGitHub
from test_fusion import LA_APP

from menairos import app_comments as ac
from menairos import cli, consumption, launches, pr_merge, sweep
from menairos.github import GitHub
from menairos.spec_validation import UsageError

REPO = "ejemplo/ejemplo"
AHORA = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
CABEZA = "c" * 40
MAIN = "a" * 40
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


class Fusion:
    """El doble de ``pr_merge.decide``: lo que decide para cada PR."""

    def __init__(self) -> None:
        self.decisiones: dict[int, pr_merge.Decision] = {}
        self.llamadas: list[dict[str, Any]] = []

    def __call__(
        self, root: Path, repo: str, number: int, **opciones: Any
    ) -> pr_merge.Decision:
        self.llamadas.append({"pr": number, **opciones})
        return self.decisiones[number]

    def pon(self, pr: int, accion: str, motivo: str, **extra: Any) -> None:
        checks = extra.pop("checks", None) or (
            ("ci", "verde"),
            ("revision", "verde"),
            ("politica", "verde"),
            ("CodeQL", "verde"),
        )
        self.decisiones[pr] = pr_merge.Decision(
            accion, motivo, pr, CABEZA, MAIN, checks=checks, **extra
        )

    def sin_revision(self, pr: int) -> None:
        self.pon(
            pr,
            "nada",
            "esperando",
            checks=(
                ("ci", "verde"),
                ("revision", "falta"),
                ("politica", "verde"),
                ("CodeQL", "verde"),
            ),
        )


class Proyecto:
    def __init__(self, raiz: Path, doble: FakeGitHub, *tareas: str) -> None:
        self.raiz = raiz
        self.doble = doble
        (raiz / "docs" / "specs").mkdir(parents=True)
        (raiz / "menairos.toml").write_text(TOML, encoding="utf-8")
        cuerpo = 'hito: 1\ntitulo: "Hito"\ntareas:\n' + "".join(
            tareas or (tarea(1), tarea(2))
        )
        (raiz / "docs" / "specs" / "hito-1.tareas.yaml").write_text(
            cuerpo, encoding="utf-8"
        )
        for nombre in ("en-curso", "necesita-pedro", "modo:manual"):
            doble.add_label(nombre)
        for fino in (*consumption.session_workflows(), *sweep.LAUNCHERS):
            doble.workflow_runs.setdefault(fino, [])
        doble.writer = APP_BOT
        self.fusion = Fusion()

    def issue(self, numero: int, *etiquetas: str) -> int:
        cuerpo = f"Algo.\n\n<!-- menairos:tarea=T-0{numero} hito=1 -->\n"
        return self.doble.add_issue("Una tarea", cuerpo, etiquetas)["number"]

    def pr(self, numero: int) -> int:
        return self.doble.add_pull(
            f"feat/h1-{numero}", "PR", author=APP_BOT, head_sha=CABEZA
        )["number"]

    # Lo que deja una sesión de implementar.

    def lanzada(self, issue: int, intento: int, ejecucion: int, hora: str) -> None:
        cuerpo = launches.launch_comment(
            1, f"T-0{self._tarea(issue)}", "implementar", intento, ejecucion, "u"
        )
        self.doble.add_comment(issue, cuerpo, APP_BOT, created_at=hora)

    def muere(self, ejecucion: int, llamador: str = "sesion") -> None:
        self.doble.runs[ejecucion] = "completed"
        self.doble.run_jobs[ejecucion] = [
            {
                "id": ejecucion * 10,
                "name": f"{llamador} / sesion",
                "status": "completed",
                "conclusion": "failure",
                "started_at": "2026-12-09T08:00:00Z",
                "run_attempt": 1,
                "steps": [{"name": "Set up job"}],
            }
        ]

    def fallo(
        self,
        issue: int,
        intento: int,
        ejecucion: int,
        hora: str,
        papel: str = "implementar",
        motivo: str = "sin-salida",
    ) -> None:
        marca = ac.Mark(
            "fallo", 1, f"T-0{self._tarea(issue)}", papel, intento, ejecucion, "0" * 16
        )
        cuerpo = ac.failure_comment(marca, issue, "https://x/run", motivo)
        self.doble.add_comment(issue, cuerpo, APP_BOT, created_at=hora)

    def falla(self, issue: int, intento: int, ejecucion: int, hora: int) -> None:
        self.lanzada(issue, intento, ejecucion, f"2026-12-09T{hora:02d}:00:00Z")
        self.muere(ejecucion)
        self.fallo(issue, intento, ejecucion, f"2026-12-09T{hora:02d}:30:00Z")

    def _tarea(self, issue: int) -> int:
        cuerpo = self.doble.issues[issue]["body"]
        return int(cuerpo.split("tarea=T-0")[1][0])

    def decide(self, pausa: str = "", **opciones: Any) -> sweep.Decision:
        return sweep.decide(
            self.raiz,
            REPO,
            pause=pausa,
            client=GitHub(self.doble, read_only=True),
            now=opciones.pop("ahora", AHORA),
            pull_decider=self.fusion,
            run=999,
            **opciones,
        )

    def aplica(
        self, decision: sweep.Decision, ambito: str = "tareas"
    ) -> dict[str, Any]:
        datos = json.loads(json.dumps(decision.as_json()))
        return sweep.apply(
            datos, self.raiz, REPO, 4242, scope=ambito, client=GitHub(self.doble)
        )

    def etiquetas(self, issue: int) -> set[str]:
        return {e["name"] for e in self.doble.issues[issue]["labels"]}

    def comentarios(self, issue: int, tipo: str) -> list[dict[str, Any]]:
        return [
            c
            for c in self.doble.comments.get(issue, [])
            if (m := ac.read_mark(c["body"])) is not None and m.kind == tipo
        ]


@pytest.fixture
def p(tmp_path: Path, doble_github: FakeGitHub) -> Proyecto:
    return Proyecto(tmp_path / "p", doble_github)


# --- implementar: relanzar una vez y escalar al segundo fallo (criterio 1)


def test_un_implementar_fallido_se_relanza_con_un_escalon(p: Proyecto) -> None:
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    d = p.decide()
    assert d.session is not None
    assert (d.session.role, d.session.issue, d.session.attempt) == ("implementar", n, 2)
    assert (d.session.model, d.session.effort) == ("opus", "high")
    assert d.session.branch == "feat/h1-1"
    assert d.following is None


def test_al_segundo_fallo_escala_y_suelta_en_curso(p: Proyecto) -> None:
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    p.falla(n, 2, 101, 9)
    d = p.decide()
    assert d.session is None
    (escalado,) = d.raises
    assert (escalado.issue, escalado.reason, escalado.release) == (
        n,
        "intentos-agotados",
        True,
    )
    hecho = p.aplica(d)
    assert hecho["escalados"] == [n]
    assert p.etiquetas(n) == {"necesita-pedro"}
    (comentario,) = p.comentarios(n, "escalado")
    marca = ac.read_mark(comentario["body"])
    assert marca is not None and marca.role == "repaso"
    assert "falló 2 veces" in ac.texts(comentario["body"])["contexto"].replace(
        "\n", " "
    )


def test_un_intento_muerto_sin_comentario_cuenta_y_sale_en_el_escalado(
    p: Proyecto,
) -> None:
    n = p.issue(1, "en-curso")
    p.lanzada(n, 1, 100, "2026-12-09T08:00:00Z")
    p.muere(100)
    d = p.decide()
    assert d.session is not None and (d.session.attempt, d.session.model) == (2, "opus")
    p.falla(n, 2, 101, 9)
    d = p.decide()
    (escalado,) = d.raises
    assert escalado.text is not None
    contexto = escalado.text["contexto"]
    assert "sin-publicar" in contexto and "actions/runs/100" in contexto


def test_un_lanzamiento_sin_sesion_no_cuenta(p: Proyecto) -> None:
    """El tope diario o un preparar caído: no hay intento que contar."""
    n = p.issue(1, "en-curso")
    p.lanzada(n, 1, 100, "2026-12-09T08:00:00Z")
    p.doble.runs[100] = "completed"
    p.doble.run_jobs[100] = []
    d = p.decide()
    assert d.session is not None and d.session.model == "sonnet"


def test_con_una_ejecucion_viva_no_hace_nada(p: Proyecto) -> None:
    n = p.issue(1, "en-curso")
    p.lanzada(n, 1, 100, "2026-12-09T08:00:00Z")
    p.doble.runs[100] = "in_progress"
    d = p.decide()
    assert d.session is None and d.raises == () and d.following is not None
    assert any("sigue vivo" in linea for linea in d.waiting)


def test_sin_marca_y_con_un_orquestador_en_marcha_espera(p: Proyecto) -> None:
    n = p.issue(1, "en-curso")
    p.doble.workflow_runs["orquestador.yml"] = [
        {"id": 50, "status": "in_progress", "created_at": "2026-12-09T11:00:00Z"}
    ]
    d = p.decide()
    assert d.session is None
    assert any(f"#{n}: hay una ejecución sin marca" in linea for linea in d.waiting)


def test_sin_marca_ni_ejecuciones_relanza_sin_contar_fallo(p: Proyecto) -> None:
    n = p.issue(1, "en-curso")
    p.doble.workflow_runs["repaso.yml"] = [
        {
            "id": 999,
            "status": "in_progress",
            "created_at": "2026-12-09T11:00:00Z",
            "updated_at": "2026-12-09T11:00:00Z",
        }
    ]  # la propia ejecución no cuenta
    p.doble.run_jobs[999] = []  # aún sin sesión: no cuenta en el tope diario
    d = p.decide()
    assert d.session is not None
    assert (d.session.issue, d.session.attempt, d.session.model) == (n, 1, "sonnet")


def test_la_cuota_no_gasta_intento(p: Proyecto) -> None:
    n = p.issue(1, "en-curso")
    p.lanzada(n, 1, 100, "2026-12-09T08:00:00Z")
    p.muere(100)
    p.fallo(n, 1, 100, "2026-12-09T08:30:00Z", motivo=ac.QUOTA_REASON)
    d = p.decide()
    assert d.session is not None and (d.session.attempt, d.session.model) == (
        2,
        "sonnet",
    )


@pytest.mark.parametrize(
    "estado",
    ["revision", "retenido", "escalado"],
)
def test_con_su_pr_abierto_no_relanza_implementar(p: Proyecto, estado: str) -> None:
    """Criterio 2: el PR espera su revisión, la aprobación de Pedro o un escalado."""
    etiquetas = (
        ("en-curso", "necesita-pedro") if estado == "escalado" else ("en-curso",)
    )
    n = p.issue(1, *etiquetas)
    p.falla(n, 1, 100, 8)
    pr = p.pr(1)
    if estado == "revision":
        p.fusion.pon(pr, "nada", "esperando")
    else:
        p.fusion.pon(pr, "nada", "checks-en-rojo")
    d = p.decide()
    assert d.session is None or d.session.role != "implementar"
    assert all(r.issue != n or r.role != "implementar" for r in d.raises)
    if estado == "escalado":
        assert p.fusion.llamadas == []


def test_con_necesita_pedro_no_relanza(p: Proyecto) -> None:
    n = p.issue(1, "en-curso", "necesita-pedro")
    p.falla(n, 1, 100, 8)
    d = p.decide()
    assert d.session is None


def test_el_tope_diario_para_el_relanzamiento(p: Proyecto) -> None:
    (p.raiz / "menairos.toml").write_text(
        TOML + "\n[guardarrailes]\nsesiones_dia = 1\n", encoding="utf-8"
    )
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    p.doble.workflow_runs["implementar.yml"] = [
        {
            "id": 100,
            "status": "completed",
            "created_at": "2026-12-09T07:00:00Z",
            "updated_at": "2026-12-09T09:00:00Z",
        }
    ]
    p.doble.run_jobs[100][0]["started_at"] = "2026-12-09T08:00:00Z"
    d = p.decide()
    assert d.session is None and d.following is None
    assert [a.code for a in d.notices] == ["presupuesto"]


# --- revisar: una revisión cortada (criterio 3)


def _revisar_cortada(p: Proyecto, ejecucion: int, hora: str) -> None:
    p.doble.workflow_runs["revisar.yml"].append(
        {
            "id": ejecucion,
            "head_sha": CABEZA,
            "status": "completed",
            "created_at": hora,
        }
    )
    p.muere(ejecucion)


def test_una_revision_cortada_se_relanza(p: Proyecto) -> None:
    n = p.issue(1)
    pr = p.pr(1)
    p.fusion.sin_revision(pr)
    p.doble.workflow_runs["revisar.yml"] = []
    _revisar_cortada(p, 300, "2026-12-09T09:00:00Z")
    d = p.decide()
    assert d.session is not None
    assert (d.session.role, d.session.issue, d.session.pr, d.session.head) == (
        "revisar",
        n,
        pr,
        CABEZA,
    )
    assert (d.session.model, d.session.other_approach) == ("opus", True)
    hecho = p.aplica(d)
    assert hecho["sesion"]["papel"] == "revisar"
    (marca,) = launches.launches(
        p.doble.comments[n], milestone=1, task="T-01", role="revisar"
    )
    assert (marca.head, marca.run) == (CABEZA, 4242)


def test_con_una_revision_viva_no_la_relanza(p: Proyecto) -> None:
    p.issue(1)
    pr = p.pr(1)
    p.fusion.sin_revision(pr)
    p.doble.workflow_runs["revisar.yml"] = [
        {"id": 300, "head_sha": CABEZA, "status": "in_progress", "created_at": "x"}
    ]
    p.doble.workflow_runs["revisar.yml"][0]["created_at"] = "2026-12-09T09:00:00Z"
    d = p.decide()
    assert d.session is None or d.session.role != "revisar"


def test_al_segundo_fallo_de_la_revision_escala(p: Proyecto) -> None:
    n = p.issue(1)
    pr = p.pr(1)
    p.fusion.sin_revision(pr)
    p.doble.workflow_runs["revisar.yml"] = []
    _revisar_cortada(p, 300, "2026-12-09T09:00:00Z")
    p.doble.add_comment(
        n,
        launches.launch_comment(1, "T-01", "revisar", 2, 301, "u", CABEZA),
        APP_BOT,
        created_at="2026-12-09T10:00:00Z",
    )
    p.muere(301, "revision")
    # Su «Intento fallido» es de la misma ejecución: cuenta una vez.
    p.fallo(n, 1, 301, "2026-12-09T10:30:00Z", papel="revisar")
    d = p.decide()
    (escalado,) = d.raises
    assert (escalado.role, escalado.reason, escalado.release) == (
        "revisar",
        "intentos-agotados",
        False,
    )
    assert escalado.text is not None
    assert "2 veces" in escalado.text["contexto"]


def test_los_fallos_de_otra_cabeza_no_cuentan(p: Proyecto) -> None:
    p.issue(1)
    pr = p.pr(1)
    p.fusion.sin_revision(pr)
    p.doble.workflow_runs["revisar.yml"] = [
        {
            "id": 300,
            "head_sha": "d" * 40,
            "status": "completed",
            "created_at": "2026-12-09T09:00:00Z",
        }
    ]
    p.muere(300)
    d = p.decide()
    assert d.session is not None and d.session.model == "opus"
    assert not d.session.other_approach


# --- La fusión: corregir, la red de seguridad (criterios 3, 4 y 12)


def test_llama_a_la_fusion_con_relanzar_y_su_evento(p: Proyecto) -> None:
    p.issue(1)
    pr = p.pr(1)
    p.fusion.pon(pr, "corregir", "cambios-pedidos")
    d = p.decide(event="workflow_dispatch")
    assert d.merge == sweep.Merge(pr, CABEZA, "corregir", "cambios-pedidos")
    (llamada,) = p.fusion.llamadas
    assert (llamada["relaunch"], llamada["event"]) == (True, "workflow_dispatch")


FALTAN = (
    ("ci", "falta"),
    ("revision", "falta"),
    ("politica", "falta"),
    ("CodeQL", "falta"),
)


def test_un_pr_en_conflicto_sin_ci_es_candidato_a_corregir(p: Proyecto) -> None:
    """#184: sin ningún check, la fusión lo corrige; no se relanza revisar."""
    p.issue(1)
    pr = p.pr(1)
    p.fusion.pon(pr, "corregir", "en-conflicto", checks=FALTAN, conflict=True)
    d = p.decide()
    assert d.merge == sweep.Merge(pr, CABEZA, "corregir", "en-conflicto")
    assert d.session is None or d.session.role != "revisar"


def test_en_conflicto_con_la_correccion_viva_no_relanza_revisar(p: Proyecto) -> None:
    """La corrección trae una cabeza nueva, y esa es la que se revisa (#184)."""
    p.issue(1)
    pr = p.pr(1)
    p.fusion.pon(pr, "nada", "correccion-viva", checks=FALTAN, conflict=True)
    p.doble.workflow_runs["revisar.yml"] = []
    _revisar_cortada(p, 300, "2026-12-09T09:00:00Z")
    d = p.decide()
    assert d.merge is None
    assert d.session is None or d.session.role != "revisar"
    assert not d.raises


def test_la_red_de_seguridad_lanza_el_job_y_no_fusiona(p: Proyecto) -> None:
    p.issue(1)
    pr = p.pr(1)
    p.fusion.pon(pr, "fusionar", "lista")
    hecho = p.aplica(p.decide())
    assert hecho["fusion"] == {
        "pr": pr,
        "sha": CABEZA,
        "accion": "fusionar",
        "motivo": "lista",
    }
    assert not p.doble.calls_to("PUT", r".*/merge$")


def test_una_fusion_por_repaso_por_orden(p: Proyecto) -> None:
    p.issue(1)
    p.issue(2)
    uno, dos = p.pr(1), p.pr(2)
    p.fusion.pon(uno, "actualizar", "desfasada")
    p.fusion.pon(dos, "fusionar", "lista")
    d = p.decide()
    assert d.merge is not None and d.merge.pr == dos
    assert any(f"#{uno}: la fusión espera" in linea for linea in d.waiting)


def test_un_check_ausente_es_candidato_y_va_antes_que_escalar(p: Proyecto) -> None:
    """#193: el repaso, cada hora, lanza el job que relanza el check ausente."""
    p.issue(1)
    p.issue(2)
    uno, dos = p.pr(1), p.pr(2)
    sin_codeql = (
        ("ci", "verde"),
        ("revision", "verde"),
        ("politica", "verde"),
        ("CodeQL", "falta"),
    )
    p.fusion.pon(uno, "escalar", "rondas-agotadas")
    p.fusion.pon(
        dos,
        "relanzar",
        "check-ausente",
        checks=sin_codeql,
        absent=("CodeQL",),
        minutes=25,
    )
    d = p.decide()
    assert d.merge == sweep.Merge(dos, CABEZA, "relanzar", "check-ausente")
    assert d.session is None or d.session.role != "revisar"


def test_el_pr_de_cierre_no_pasa_por_la_fusion(p: Proyecto) -> None:
    """Criterio 5: nunca la fusión ni una corrección; solo su revisar (T-18)."""
    _cierre_abierto(p)
    p.doble.add_check("revision", "neutral", sha=CABEZA, app=LA_APP)
    d = p.decide()
    assert p.fusion.llamadas == [] and d.merge is None and d.session is None


# ── El PR de cierre (T-18): su revisar cortado ──────────────────────────────


def _cierre_abierto(p: Proyecto) -> tuple[int, int]:
    """Las dos tareas cerradas, el seguimiento y el PR de cierre de la App."""
    for n in (p.issue(1), p.issue(2)):
        p.doble.issues[n]["state"] = "closed"
    s = _seguimiento(p)
    pr = p.doble.add_pull(
        "chore/h1-cierre", f"## Closes #{s}\n", author=APP_BOT, head_sha=CABEZA
    )["number"]
    return s, pr


def test_un_revisar_cortado_del_pr_de_cierre_se_relanza_con_su_identidad(
    p: Proyecto,
) -> None:
    s, pr = _cierre_abierto(p)
    p.doble.workflow_runs["revisar.yml"] = []
    _revisar_cortada(p, 300, "2026-12-09T09:00:00Z")
    d = p.decide()
    assert d.session is not None
    assert (d.session.role, d.session.issue, d.session.task) == ("revisar", s, "cierre")
    assert (d.session.pr, d.session.head, d.session.attempt) == (pr, CABEZA, 1)
    hecho = p.aplica(d)
    assert hecho["sesion"]["issue"] == s
    (marca,) = [
        m
        for c in p.doble.comments[s]
        if (m := ac.read_mark(c["body"])) is not None and m.kind == "lanzamiento"
    ]
    assert (marca.task, marca.role) == ("cierre", "revisar")


def test_con_revision_en_la_cabeza_no_se_relanza(p: Proyecto) -> None:
    _cierre_abierto(p)
    p.doble.add_check("revision", "neutral", sha=CABEZA, app=LA_APP)
    assert p.decide().session is None


def test_con_necesita_pedro_en_el_seguimiento_no_se_relanza(p: Proyecto) -> None:
    s, _ = _cierre_abierto(p)
    p.doble.issues[s]["labels"].append({"name": "necesita-pedro"})
    p.doble.workflow_runs["revisar.yml"] = []
    assert p.decide().session is None


def test_al_segundo_fallo_avisa_sin_necesita_pedro_y_una_sola_vez(
    p: Proyecto,
) -> None:
    """P6: necesita-pedro en el seguimiento solo es un cierre fallido (R-35)."""
    s, pr = _cierre_abierto(p)
    p.doble.workflow_runs["revisar.yml"] = []
    _revisar_cortada(p, 300, "2026-12-09T09:00:00Z")
    _revisar_cortada(p, 301, "2026-12-09T10:00:00Z")
    d = p.decide()
    assert d.session is None
    (aviso,) = [r for r in d.raises if r.task == "cierre"]
    assert (aviso.issue, aviso.role, aviso.release) == (s, "revisar", False)
    assert p.aplica(d)["escalados"] == []
    assert p.aplica(d, "seguimiento")["escalados"] == [s]
    (comentario,) = p.comentarios(s, "aviso")
    assert comentario["body"].count("@ejemplo,") == 1
    assert (
        f"del PR de cierre #{pr} no publicó su veredicto 2 veces"
        in (comentario["body"])
    )
    assert "Re-run jobs" in comentario["body"]
    assert "necesita-pedro" not in p.etiquetas(s)
    assert p.aplica(p.decide(), "seguimiento")["escalados"] == []
    assert len(p.comentarios(s, "aviso")) == 1


def test_un_corregir_fallido_del_pr_de_cierre_nadie_lo_relanza(p: Proyecto) -> None:
    """Su comentario en el PR lo deja el publicador; el repaso no hace nada."""
    _, pr = _cierre_abierto(p)
    p.doble.add_check("revision", "neutral", sha=CABEZA, app=LA_APP)
    marca = ac.Mark("fallo", 1, "cierre", "corregir", 1, 77, "0" * 16)
    p.doble.add_comment(
        pr, ac.closing_failure_notice(marca, 1, "https://x/run", None), APP_BOT
    )
    d = p.decide()
    assert d.session is None and d.merge is None and d.raises == ()


def test_la_decision_dice_que_cierre_relanzar(p: Proyecto) -> None:
    for n in (p.issue(1), p.issue(2)):
        p.doble.issues[n]["state"] = "closed"
    _seguimiento(p)
    assert p.decide().as_json()["cierre"] == 1
    p.doble.heads = {"chore/h1-cierre": "b" * 40}.get
    d = p.decide()
    assert [c.action for c in d.closings] == ["escalar"]
    assert d.as_json()["cierre"] is None


def test_la_respuesta_durante_la_pausa_se_retoma_una_vez(p: Proyecto) -> None:
    """R-23 y R-24: con la pausa, nada; quitada, la fusión (que reserva y no repite)."""
    p.issue(1)
    pr = p.pr(1)
    p.fusion.pon(pr, "corregir", "cambios-pedidos")
    pausado = p.decide("1")
    assert pausado.merge is None and p.fusion.llamadas == []
    assert p.decide().merge is not None
    p.fusion.pon(pr, "nada", "correccion-viva")
    assert p.decide().merge is None


# --- La pausa (criterio 8)


@pytest.mark.parametrize(
    ("valor", "estado"), [("1", "pausa"), ("si", "pausa-ilegible")]
)
def test_con_la_pausa_solo_recuerda(p: Proyecto, valor: str, estado: str) -> None:
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    p.doble.add_event(
        n, "labeled", "necesita-pedro", actor=APP_BOT, created_at="2026-12-08T10:00:00Z"
    )
    d = p.decide(valor)
    assert d.pause == estado
    assert (d.session, d.following, d.merge, d.raises, d.closings) == (
        None,
        None,
        None,
        (),
        (),
    )
    assert [r.issue for r in d.reminders] == [n]
    codigos = [a.code for a in d.notices]
    assert codigos == (["pausa-ilegible"] if estado == "pausa-ilegible" else [])


def test_quitada_la_pausa_lanza_la_siguiente_sin_lanzamiento_manual(
    p: Proyecto,
) -> None:
    """Criterio 6: un hito recién publicado, o la pausa quitada."""
    n = p.issue(1)
    d = p.decide()
    assert d.following is not None and d.following.issue == n
    hecho = p.aplica(d)
    assert hecho["sesion"]["issue"] == n and hecho["sesion"]["modelo"] is None
    assert "en-curso" in p.etiquetas(n)
    assert launches.launches(
        p.doble.comments[n], milestone=1, task="T-01", role="implementar"
    )


# --- El recordatorio (criterio 10)


@pytest.mark.parametrize(
    ("puesta", "recuerda"),
    [("2026-12-08T12:00:01Z", False), ("2026-12-08T12:00:00Z", True)],
)
def test_recuerda_a_las_24_h(p: Proyecto, puesta: str, recuerda: bool) -> None:
    n = p.issue(1, "necesita-pedro")
    p.doble.add_event(n, "labeled", "necesita-pedro", actor=APP_BOT, created_at=puesta)
    assert bool(p.decide().reminders) is recuerda


def test_el_recordatorio_menciona_a_pedro_y_no_se_repite(p: Proyecto) -> None:
    n = p.issue(1)
    p.doble.add_event(
        n, "labeled", "necesita-pedro", actor=APP_BOT, created_at="2026-12-08T09:00:00Z"
    )
    assert p.aplica(p.decide())["recordatorios"] == [n]
    (comentario,) = p.comentarios(n, "recordatorio")
    assert comentario["body"].split("\n")[3].startswith("@ejemplo,")
    assert p.decide().reminders == ()
    assert p.aplica(p.decide())["recordatorios"] == []


def test_quitada_y_puesta_otra_vez_vuelve_a_recordar(p: Proyecto) -> None:
    n = p.issue(1)
    p.doble.add_event(
        n, "labeled", "necesita-pedro", actor=APP_BOT, created_at="2026-12-07T09:00:00Z"
    )
    p.aplica(p.decide())
    p.doble.add_event(
        n, "unlabeled", "necesita-pedro", created_at="2026-12-07T10:00:00Z"
    )
    assert p.decide().reminders == ()
    p.doble.add_event(
        n, "labeled", "necesita-pedro", actor=APP_BOT, created_at="2026-12-08T10:00:00Z"
    )
    assert [r.issue for r in p.decide().reminders] == [n]


# --- Sus propios escalados


def test_un_escalado_cortado_recibe_su_etiqueta(p: Proyecto) -> None:
    n = p.issue(1, "en-curso")
    marca = ac.Mark("escalado", 1, "T-01", "repaso", 2, 50, "2" * 16)
    p.doble.add_comment(
        n, f"{marca.text}\n### Escalado\n", APP_BOT, created_at="2026-12-09T09:00:00Z"
    )
    d = p.decide()
    (completa,) = [r for r in d.raises if r.reason == "escalado-sin-etiqueta"]
    assert completa.seed is None
    p.aplica(d)
    assert p.etiquetas(n) == {"necesita-pedro"}
    assert len(p.comentarios(n, "escalado")) == 1


def test_retirado_sin_responder_se_vuelve_a_preguntar_una_vez(p: Proyecto) -> None:
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    p.falla(n, 2, 101, 9)
    p.aplica(p.decide())
    p.doble.add_event(
        n, "unlabeled", "necesita-pedro", created_at="2026-12-09T13:00:00Z"
    )
    d = p.decide()
    (otra,) = d.raises
    assert otra.reason == "respuesta-ausente"
    p.aplica(d)
    assert len(p.comentarios(n, "escalado")) == 2
    assert "necesita-pedro" in p.etiquetas(n)


# --- Escribir y releer


def test_aplicar_dos_veces_no_duplica_nada(p: Proyecto) -> None:
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    d = p.decide()
    p.aplica(d)
    p.doble.writer = APP_BOT
    antes = len(p.doble.comments[n])
    segunda = p.aplica(d)
    assert segunda["sesion"] is None  # el intento 2 ya tiene su marca
    assert len(p.doble.comments[n]) == antes


def test_aplicar_relee_y_no_relanza_si_algo_cambio(p: Proyecto) -> None:
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    d = p.decide()
    p.doble.add_event(n, "unlabeled", "en-curso", created_at="2026-12-09T12:01:00Z")
    assert p.aplica(d)["sesion"] is None
    assert not launches.launches(
        [c for c in p.doble.comments[n] if "intento 2" in c["body"]],
        milestone=1,
        task="T-01",
        role="implementar",
    )


def test_la_decision_va_y_vuelve_por_json(p: Proyecto) -> None:
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    p.issue(2)
    pr = p.pr(2)
    p.fusion.pon(pr, "fusionar", "lista")
    d = p.decide()
    assert sweep.checked(json.loads(json.dumps(d.as_json()))).as_json() == d.as_json()


@pytest.mark.parametrize(
    "cambio",
    [
        {"pausa": "quizas"},
        {"sesion": {"papel": "corregir"}},
        {"fusion": {"pr": 1, "sha": "no", "accion": "x", "motivo": "y"}},
        {"recordatorios": [{"issue": 0}]},
    ],
)
def test_una_decision_con_otra_forma_no_se_aplica(
    p: Proyecto, cambio: dict[str, Any]
) -> None:
    datos = p.decide().as_json() | cambio
    with pytest.raises(UsageError):
        sweep.checked(datos)


# --- La orden


def test_la_orden_decide_y_aplica(
    p: Proyecto, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sweep.pr_merge, "decide", p.fusion)
    monkeypatch.setattr(sweep, "GitHub", lambda **opciones: GitHub(p.doble, **opciones))
    n = p.issue(1)
    orden = ["repaso", "--raiz", str(p.raiz), "--pausa", "", "--ejecucion", "7"]
    assert cli.main(orden) == 0
    datos = json.loads(capsys.readouterr().out)
    assert datos["siguiente"]["issue"] == n
    fichero = p.raiz / "decision.json"
    fichero.write_text(json.dumps(datos), encoding="utf-8")
    orden = ["repaso", "--raiz", str(p.raiz), "--aplicar", str(fichero)]
    assert cli.main([*orden, "--ejecucion", "7"]) == 0
    assert json.loads(capsys.readouterr().out)["sesion"]["issue"] == n


@pytest.mark.parametrize(
    "extra",
    [
        [],  # sin --pausa
        ["--pausa", "", "--aplicar", "x.json", "--ejecucion", "1"],
        ["--pausa", "", "--ambito", "seguimiento"],
        ["--aplicar", "x.json"],
    ],
)
def test_la_orden_sale_con_2_con_opciones_que_no_casan(
    p: Proyecto, capsys: pytest.CaptureFixture[str], extra: list[str]
) -> None:
    assert cli.main(["repaso", "--raiz", str(p.raiz), *extra]) == 2
    assert capsys.readouterr().out == ""


def test_el_dueno_tiene_su_id(p: Proyecto) -> None:
    assert sweep._owner(GitHub(p.doble, read_only=True), REPO)["id"] == OWNER_ID  # pyright: ignore[reportPrivateUsage]


# --- Una sesión por repaso, el tope y el seguimiento


def test_una_sesion_por_repaso_revisar_primero(p: Proyecto) -> None:
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    p.issue(2)
    pr = p.pr(2)
    p.fusion.sin_revision(pr)
    p.doble.workflow_runs["revisar.yml"] = []
    d = p.decide()
    assert d.session is not None and d.session.role == "revisar"
    assert d.following is None
    assert any(f"#{n}: implementar espera" in linea for linea in d.waiting)


def test_con_el_tope_alcanzado_revisar_sigue(p: Proyecto) -> None:
    (p.raiz / "menairos.toml").write_text(
        TOML + "\n[guardarrailes]\nsesiones_dia = 1\n", encoding="utf-8"
    )
    p.issue(1)
    pr = p.pr(1)
    p.fusion.sin_revision(pr)
    p.doble.workflow_runs["revisar.yml"] = []
    d = p.decide()
    assert d.session is not None and d.session.role == "revisar"


def _seguimiento(p: Proyecto) -> int:
    from menairos.tracking import tracking_mark

    return p.doble.add_issue(
        "Seguimiento", f"{tracking_mark(1, 5).text}\nLa tabla.\n", author=APP_BOT
    )["number"]


def test_el_seguimiento_se_escribe_en_su_ambito(p: Proyecto) -> None:
    """El recordatorio del seguimiento y el escalado del cierre van en el job del
    grupo menairos-seguimiento; los de las tareas, en el otro."""
    for n in (p.issue(1), p.issue(2)):
        p.doble.issues[n]["state"] = "closed"
    s = _seguimiento(p)
    p.doble.heads = {"chore/h1-cierre": "b" * 40}.get
    d = p.decide()
    (cierre,) = d.closings
    assert (cierre.action, cierre.reason) == ("escalar", "rama-sin-pr")
    assert p.aplica(d)["escalados"] == []
    assert p.aplica(d, "seguimiento")["escalados"] == [s]
    (comentario,) = p.comentarios(s, "escalado")
    marca = ac.read_mark(comentario["body"])
    assert marca is not None and (marca.task, marca.role) == ("cierre", "repaso")
    assert "necesita-pedro" in p.etiquetas(s)
    assert p.aplica(d, "seguimiento")["escalados"] == []
    assert len(p.comentarios(s, "escalado")) == 1


def test_el_recordatorio_del_seguimiento_va_en_su_ambito(p: Proyecto) -> None:
    p.issue(1)
    s = _seguimiento(p)
    p.doble.add_event(
        s, "labeled", "necesita-pedro", actor=APP_BOT, created_at="2026-12-08T09:00:00Z"
    )
    d = p.decide()
    assert [r.task for r in d.reminders] == ["cierre"]
    assert p.aplica(d)["recordatorios"] == []
    assert p.aplica(d, "seguimiento")["recordatorios"] == [s]


def test_una_revision_cortada_por_la_cuota_no_gasta_intento(p: Proyecto) -> None:
    n = p.issue(1)
    pr = p.pr(1)
    p.fusion.sin_revision(pr)
    p.doble.workflow_runs["revisar.yml"] = []
    _revisar_cortada(p, 300, "2026-12-09T09:00:00Z")
    p.fallo(n, 1, 300, "2026-12-09T09:30:00Z", papel="revisar", motivo=ac.QUOTA_REASON)
    d = p.decide()
    assert d.session is not None and not d.session.other_approach


def test_una_revision_cortada_con_su_fallo_se_relanza_y_no_escala(p: Proyecto) -> None:
    """La ejecución acabada y su «Intento fallido» son un solo fallo."""
    n = p.issue(1)
    pr = p.pr(1)
    p.fusion.sin_revision(pr)
    p.doble.workflow_runs["revisar.yml"] = []
    _revisar_cortada(p, 300, "2026-12-09T09:00:00Z")
    p.fallo(n, 1, 300, "2026-12-09T09:30:00Z", papel="revisar")
    d = p.decide()
    assert d.raises == () and d.session is not None and d.session.role == "revisar"


def test_un_escalado_cortado_al_aplicar_no_se_duplica(p: Proyecto) -> None:
    """Se corta tras el comentario: el siguiente --aplicar solo pone la etiqueta."""
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    p.falla(n, 2, 101, 9)
    d = p.decide()
    p.doble.fail(403, method="POST", path=f"repos/{REPO}/issues/{n}/labels")
    with pytest.raises(Exception, match="403|permiso|GitHub"):
        p.aplica(d)
    assert len(p.comentarios(n, "escalado")) == 1
    p.aplica(d)
    assert len(p.comentarios(n, "escalado")) == 1
    assert p.etiquetas(n) == {"necesita-pedro"}


def test_revisar_numera_con_comentarios_y_marcas(p: Proyecto) -> None:
    """Hallazgo de /code-review: tras un intento cortado por la cuota, el número
    sigue (3), aunque los fallos que cuentan para el escalón sean uno."""
    n = p.issue(1)
    pr = p.pr(1)
    p.fusion.sin_revision(pr)
    p.doble.workflow_runs["revisar.yml"] = []
    _revisar_cortada(p, 300, "2026-12-09T09:00:00Z")
    p.doble.add_comment(
        n,
        launches.launch_comment(1, "T-01", "revisar", 2, 301, "u", CABEZA),
        APP_BOT,
        created_at="2026-12-09T10:00:00Z",
    )
    p.muere(301, "revision")
    p.fallo(n, 2, 301, "2026-12-09T10:30:00Z", papel="revisar", motivo=ac.QUOTA_REASON)
    d = p.decide()
    assert d.session is not None and d.session.attempt == 3
    assert d.session.other_approach  # un fallo que cuenta: el escalón


def test_una_sesion_revisar_sin_pr_no_se_acepta(p: Proyecto) -> None:
    p.issue(1)
    pr = p.pr(1)
    p.fusion.sin_revision(pr)
    p.doble.workflow_runs["revisar.yml"] = []
    datos = p.decide().as_json()
    datos["sesion"]["pr"] = None
    with pytest.raises(UsageError):
        sweep.checked(datos)


@pytest.mark.parametrize(
    ("extra", "mensaje"),
    [
        (["--pausa", ""], "falta --ejecucion"),
        (["--ejecucion", "1"], "al decidir falta --pausa"),
    ],
)
def test_la_orden_dice_lo_que_falta(
    p: Proyecto, capsys: pytest.CaptureFixture[str], extra: list[str], mensaje: str
) -> None:
    assert cli.main(["repaso", "--raiz", str(p.raiz), *extra]) == 2
    assert mensaje in capsys.readouterr().err


def test_el_relanzamiento_que_llega_al_80_del_dia_avisa(p: Proyecto) -> None:
    (p.raiz / "menairos.toml").write_text(
        TOML + "\n[guardarrailes]\nsesiones_dia = 2\n", encoding="utf-8"
    )
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    p.doble.workflow_runs["implementar.yml"] = [
        {
            "id": 100,
            "status": "completed",
            "created_at": "2026-12-09T07:00:00Z",
            "updated_at": "2026-12-09T09:00:00Z",
        }
    ]
    p.doble.run_jobs[100][0]["started_at"] = "2026-12-09T08:00:00Z"
    d = p.decide()
    assert d.session is not None
    assert [a.code for a in d.notices] == ["presupuesto-aviso"]


# --- El N.1, con la publicación cortada y reanudada (T-19, 2.ª validación, R-26)


def _n1(p: Proyecto) -> dict[str, Any]:
    """T-01 hecha y el N.1 con T-03, en su milestone, con su issue y sin marca."""
    p.doble.issues[p.issue(1)]["state"] = "closed"
    p.doble.issues[p.issue(2)]["state"] = "closed"
    ruta = p.raiz / "docs" / "specs" / "hito-1" / "correccion.tareas.yaml"
    ruta.parent.mkdir(parents=True)
    texto = 'hito: 1\ntitulo: "Hito 1.1 — Corrección"\ntareas:\n' + tarea(
        3, modo="automatico"
    ).replace("feat/h1-3", "fix/h1.1-v3")
    ruta.write_text(texto, encoding="utf-8")
    grupo = p.doble.add_milestone("Hito 1.1 — Corrección")
    cuerpo = "Algo.\n\n<!-- menairos:tarea=T-03 hito=1 -->\n"
    p.doble.add_issue("Una tarea", cuerpo, milestone=grupo["number"])
    return grupo


def test_un_repaso_durante_la_publicacion_parcial_no_lanza_el_n1(p: Proyecto) -> None:
    _n1(p)
    d = p.decide()
    assert d.following is not None
    assert (d.following.action, d.following.task) == ("nada", None)


def test_un_repaso_tras_reanudar_la_publicacion_lanza_el_n1(p: Proyecto) -> None:
    from menairos import task_files

    grupo = _n1(p)
    grupo["description"] = task_files.publication_mark(
        1, [{"id": "T-03", "rama": "fix/h1.1-v3"}]
    )
    d = p.decide()
    assert d.following is not None
    assert d.following.action == "implementar"
    assert (d.following.task, d.following.branch) == ("T-03", "fix/h1.1-v3")


# --- Tras una ejecución que acaba en failure (workflow_run, #210)


def _final(p: Proyecto, terminada: int, pausa: str = "") -> sweep.Decision:
    return p.decide(pausa, event="workflow_run", ended=terminada)


def _nada_mas(d: sweep.Decision) -> None:
    """El modo final no da tareas nuevas, recordatorios, fusiones ni cierres."""
    assert (d.following, d.merge, d.closings, d.reminders) == (None, None, (), ())


def test_el_primer_fallo_se_relanza_al_terminar_su_ejecucion(p: Proyecto) -> None:
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    d = _final(p, 100)
    assert d.session is not None
    assert (d.session.role, d.session.issue, d.session.attempt) == ("implementar", n, 2)
    assert (d.session.model, d.session.effort) == ("opus", "high")
    _nada_mas(d)
    hecho = p.aplica(d)
    assert hecho["sesion"]["issue"] == n and hecho["siguiente"] is None
    marcas = launches.launches(
        p.doble.comments[n], milestone=1, task="T-01", role="implementar"
    )
    assert {(m.attempt, m.run) for m in marcas} == {(1, 100), (2, 4242)}


def test_el_segundo_fallo_escala_al_terminar_su_ejecucion(p: Proyecto) -> None:
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    p.falla(n, 2, 101, 9)
    d = _final(p, 101)
    assert d.session is None
    (escalado,) = d.raises
    assert (escalado.issue, escalado.reason, escalado.release) == (
        n,
        "intentos-agotados",
        True,
    )
    _nada_mas(d)
    p.aplica(d)
    assert p.etiquetas(n) == {"necesita-pedro"}


def test_un_intento_perdido_sin_comentario_tambien_se_relanza(p: Proyecto) -> None:
    n = p.issue(1, "en-curso")
    p.lanzada(n, 1, 100, "2026-12-09T08:00:00Z")
    p.muere(100)
    d = _final(p, 100)
    assert d.session is not None and (d.session.attempt, d.session.model) == (2, "opus")


@pytest.mark.parametrize("motivo", [ac.QUOTA_REASON, ac.NEVER_STARTED_REASON])
def test_la_cuota_y_la_sesion_que_no_arranca_esperan_al_repaso(
    p: Proyecto, motivo: str
) -> None:
    n = p.issue(1, "en-curso")
    p.lanzada(n, 1, 100, "2026-12-09T08:00:00Z")
    p.muere(100)
    p.fallo(n, 1, 100, "2026-12-09T08:30:00Z", motivo=motivo)
    d = _final(p, 100)
    assert d.session is None and d.raises == ()
    assert f"#{n}: {motivo}, espera al repaso" in d.waiting
    _nada_mas(d)
    # El repaso programado sí la relanza, como hasta ahora.
    assert p.decide().session is not None


def test_una_ejecucion_que_no_arranco_la_sesion_no_relanza(p: Proyecto) -> None:
    """preparar falló o el tope no dejó arrancar: no hay intento que contar."""
    n = p.issue(1, "en-curso")
    p.lanzada(n, 1, 100, "2026-12-09T08:00:00Z")
    p.doble.runs[100] = "completed"
    p.doble.run_jobs[100] = []
    d = _final(p, 100)
    assert d.session is None and d.raises == ()
    assert f"#{n}: la ejecución 100 no gastó un intento" in d.waiting


@pytest.mark.parametrize(
    ("valor", "estado"), [("1", "pausa"), ("si", "pausa-ilegible")]
)
def test_con_la_pausa_no_relanza_ni_recuerda(
    p: Proyecto, valor: str, estado: str
) -> None:
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    otra = p.issue(2, "necesita-pedro")
    p.doble.add_event(
        otra,
        "labeled",
        "necesita-pedro",
        actor=APP_BOT,
        created_at="2026-12-08T10:00:00Z",
    )
    d = _final(p, 100, valor)
    assert d.pause == estado
    assert (d.session, d.raises) == (None, ())
    _nada_mas(d)
    assert [a.code for a in d.notices] == (
        ["pausa-ilegible"] if estado == "pausa-ilegible" else []
    )
    # Con la misma pausa, el repaso programado sí recuerda.
    assert [r.issue for r in p.decide(valor).reminders] == [otra]


def test_con_el_tope_agotado_no_relanza(p: Proyecto) -> None:
    (p.raiz / "menairos.toml").write_text(
        TOML + "\n[guardarrailes]\nsesiones_dia = 1\n", encoding="utf-8"
    )
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    p.doble.workflow_runs["orquestador.yml"] = [
        {
            "id": 100,
            "status": "completed",
            "created_at": "2026-12-09T07:00:00Z",
            "updated_at": "2026-12-09T09:00:00Z",
        }
    ]
    p.doble.run_jobs[100][0]["started_at"] = "2026-12-09T08:00:00Z"
    d = _final(p, 100)
    assert d.session is None
    assert [a.code for a in d.notices] == ["presupuesto"]
    _nada_mas(d)


def test_solo_mira_la_tarea_de_la_ejecucion_que_termino(p: Proyecto) -> None:
    """Otra en-curso muerta queda para el repaso programado."""
    uno = p.issue(1, "en-curso")
    dos = p.issue(2, "en-curso")
    p.falla(uno, 1, 100, 8)
    p.falla(dos, 1, 200, 9)
    d = _final(p, 200)
    assert d.session is not None and d.session.issue == dos
    assert _final(p, 300).session is None
    assert "la ejecución 300 no lanzó ningún implementar que siga en curso" in (
        _final(p, 300).waiting
    )


@pytest.mark.parametrize("caso", ["revisar", "pr", "necesita-pedro"])
def test_una_ejecucion_sin_un_implementar_en_curso_no_hace_nada(
    p: Proyecto, caso: str
) -> None:
    n = p.issue(
        1, "en-curso", *(("necesita-pedro",) if caso == "necesita-pedro" else ())
    )
    if caso == "revisar":
        pr = p.pr(1)
        p.fusion.sin_revision(pr)
        p.doble.workflow_runs["revisar.yml"] = []
        _revisar_cortada(p, 100, "2026-12-09T09:00:00Z")
    else:
        p.falla(n, 1, 100, 8)
        if caso == "pr":
            p.fusion.pon(p.pr(1), "nada", "esperando")
    d = _final(p, 100)
    assert (d.session, d.raises) == (None, ())
    _nada_mas(d)
    assert p.fusion.llamadas == []


def test_si_el_cron_ya_la_relanzo_espera(p: Proyecto) -> None:
    """Llegan a la vez: el que va segundo ve viva la marca del primero."""
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    p.aplica(p.decide())  # el cron relanza el intento 2 en la ejecución 4242
    p.doble.runs[4242] = "in_progress"
    d = _final(p, 100)
    assert d.session is None and d.raises == ()
    assert f"#{n}: implementar sigue vivo" in d.waiting


def test_si_el_final_ya_la_relanzo_el_cron_espera(p: Proyecto) -> None:
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    p.aplica(_final(p, 100))
    p.doble.runs[4242] = "in_progress"
    d = p.decide()
    assert d.session is None or d.session.issue != n


def test_aplicar_dos_finales_no_lanza_dos_sesiones(p: Proyecto) -> None:
    """La segunda decisión, tomada antes de escribir la primera, no se aplica."""
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    primera, segunda = _final(p, 100), _final(p, 100)
    assert p.aplica(primera)["sesion"] is not None
    assert p.aplica(segunda)["sesion"] is None
    assert len(p.comentarios(n, "lanzamiento")) == 2  # el 1 y el relanzamiento


@pytest.mark.parametrize(
    ("evento", "terminada"),
    [("workflow_run", None), ("schedule", 100), ("workflow_dispatch", 100)],
)
def test_terminada_va_solo_con_workflow_run(
    p: Proyecto, evento: str, terminada: int | None
) -> None:
    with pytest.raises(UsageError, match="--terminada"):
        p.decide(event=evento, ended=terminada)


def test_la_orden_decide_el_modo_final(
    p: Proyecto, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sweep, "GitHub", lambda **opciones: GitHub(p.doble, **opciones))
    n = p.issue(1, "en-curso")
    p.falla(n, 1, 100, 8)
    orden = ["repaso", "--raiz", str(p.raiz), "--pausa", "", "--ejecucion", "7"]
    assert cli.main([*orden, "--evento", "workflow_run", "--terminada", "100"]) == 0
    datos = json.loads(capsys.readouterr().out)
    assert datos["sesion"]["issue"] == n and datos["siguiente"] is None


@pytest.mark.parametrize(
    "extra",
    [
        ["--pausa", "", "--ejecucion", "7", "--evento", "workflow_run"],
        ["--pausa", "", "--ejecucion", "7", "--terminada", "100"],
        ["--aplicar", "x.json", "--ejecucion", "7", "--terminada", "100"],
    ],
)
def test_la_orden_sale_con_2_si_terminada_no_casa(
    p: Proyecto, capsys: pytest.CaptureFixture[str], extra: list[str]
) -> None:
    assert cli.main(["repaso", "--raiz", str(p.raiz), *extra]) == 2
    salida = capsys.readouterr()
    assert salida.out == "" and "--terminada" in salida.err


def test_la_orden_no_admite_una_terminada_que_no_es_una_ejecucion(
    p: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    orden = ["repaso", "--raiz", str(p.raiz), "--pausa", "", "--ejecucion", "7"]
    with pytest.raises(SystemExit) as salida:
        cli.main([*orden, "--evento", "workflow_run", "--terminada", "0"])
    assert salida.value.code == 2
    assert "--terminada" in capsys.readouterr().err
