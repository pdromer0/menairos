"""El cierre fallido de un hito: si el repaso relanza cerrar (T-13, criterio 7).

hito-1.md 3.3 y 5.1 (3.ª validación, R-24, R-28 a R-32 y R-39). Aquí se prueba
la función que decide, con un doble de cerrar: sus ejecuciones, su job
``cierre / sesion`` y los fallos que deja el publicador. Sus marcas de
lanzamiento las escribe la función del job de T-18 (``sesion cerrar
--aplicar``), con la hora que necesita cada test. Datos sintéticos.
"""

from pathlib import Path
from typing import Any

import pytest
from doble_github import APP_BOT, OWNER, OWNER_ID, FakeGitHub, user

from menairos import app_comments as ac
from menairos import closing_launch
from menairos import milestone_status as status
from menairos import sweep_closing as sc
from menairos.github import GitHub
from menairos.schemas import apply_defaults
from menairos.tracking import tracking_mark

REPO = "ejemplo/ejemplo"
DUENO = {"login": "ejemplo", "type": "User", "id": OWNER_ID}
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
TAREAS = """hito: 1
titulo: "Hito"
tareas:
  - id: T-01
    titulo: "Una"
    rama: feat/h1-uno
    area: general
    especificacion: ["hito-1.md#algo"]
    criterios_aceptacion: ["Algo"]
  - id: T-02
    titulo: "Otra"
    rama: feat/h1-dos
    area: general
    especificacion: ["hito-1.md#algo"]
    criterios_aceptacion: ["Algo"]
"""
RAMA = "chore/h1-cierre"


class Cierre:
    """Un hito con sus dos tareas cerradas, su seguimiento y un doble de cerrar."""

    def __init__(self, raiz: Path, doble: FakeGitHub) -> None:
        self.raiz = raiz
        self.doble = doble
        (raiz / "docs" / "specs").mkdir(parents=True)
        (raiz / "menairos.toml").write_text(TOML, encoding="utf-8")
        (raiz / "docs" / "specs" / "hito-1.tareas.yaml").write_text(
            TAREAS, encoding="utf-8"
        )
        doble.add_label("necesita-pedro")
        self.tareas = [
            doble.add_issue(
                "Tarea", f"x\n\n<!-- menairos:tarea=T-0{n} hito=1 -->\n", state="closed"
            )["number"]
            for n in (1, 2)
        ]
        self.seguimiento = doble.add_issue(
            "Seguimiento",
            f"{tracking_mark(1, 5).text}\nLa tabla.\n",
            author=APP_BOT,
        )["number"]
        self.ramas: dict[str, str] = {}
        doble.heads = self.ramas.get

    # El doble de cerrar.

    def lanzamiento(self, intento: int, ejecucion: int, creado: str) -> None:
        """La marca, escrita por la App con la función del job de T-18."""
        self.doble.writer = APP_BOT
        escritor = GitHub(self.doble, sleep=self.doble.sleeps.append)
        closing_launch.write(
            escritor,
            REPO,
            self.seguimiento,
            milestone=1,
            attempt=intento,
            run=ejecucion,
        )
        self.doble.writer = None
        escrito = self.doble.comments[self.seguimiento][-1]
        escrito["created_at"] = escrito["updated_at"] = creado

    def corre(self, ejecucion: int) -> None:
        self.doble.runs[ejecucion] = "in_progress"

    def muere(self, ejecucion: int, *, sesion: bool = True) -> None:
        self.doble.runs[ejecucion] = "completed"
        self.doble.run_jobs[ejecucion] = [
            {
                "id": ejecucion * 10,
                "name": "cierre / sesion",
                "status": "completed",
                "conclusion": "failure" if sesion else "skipped",
                "started_at": "2026-12-09T10:00:00Z",
                "run_attempt": 1,
                "steps": [{"name": "Set up job"}] if sesion else [],
            }
        ]

    def fallo(
        self, intento: int, ejecucion: int, creado: str, motivo: str = "sin-salida"
    ) -> None:
        marca = ac.Mark("fallo", 1, "cierre", "cerrar", intento, ejecucion, "0" * 16)
        cuerpo = ac.failure_comment(marca, self.seguimiento, "https://x/run", motivo)
        self.doble.add_comment(self.seguimiento, cuerpo, APP_BOT, created_at=creado)

    def falla(self, intento: int, ejecucion: int, hora: int) -> None:
        """Un intento entero: marca, ejecución muerta y el fallo del publicador."""
        self.lanzamiento(intento, ejecucion, f"2026-12-09T{hora:02d}:00:00Z")
        self.muere(ejecucion)
        self.fallo(intento, ejecucion, f"2026-12-09T{hora:02d}:30:00Z")

    def escalado(self, creado: str) -> None:
        marca = ac.Mark("escalado", 1, "cierre", "repaso", 2, 900, "1" * 16)
        self.doble.add_comment(
            self.seguimiento,
            f"{marca.text}\n### Escalado\n",
            APP_BOT,
            created_at=creado,
        )
        self.doble.add_event(
            self.seguimiento,
            "labeled",
            "necesita-pedro",
            actor=APP_BOT,
            created_at=creado,
        )

    def retira(self, creado: str, actor: Any = OWNER) -> None:
        self.doble.add_event(
            self.seguimiento,
            "unlabeled",
            "necesita-pedro",
            actor=actor,
            created_at=creado,
        )

    def decide(self) -> sc.Verdict:
        cliente = GitHub(self.doble, read_only=True)
        visto = status.snapshot(cliente, REPO)
        config = apply_defaults("menairos", status.config_of(self.raiz))
        return sc.decide(cliente, self.raiz, visto, 1, owner=DUENO, config=config)


@pytest.fixture
def c(tmp_path: Path, doble_github: FakeGitHub) -> Cierre:
    return Cierre(tmp_path / "p", doble_github)


# --- El relanzamiento


def test_sin_ninguna_ejecucion_lo_lanza_con_el_modelo_del_informe(c: Cierre) -> None:
    v = c.decide()
    assert (v.action, v.reason, v.attempt) == ("relanzar", "primer-intento", 1)
    assert (v.model, v.effort, v.tracking) == ("sonnet", "high", c.seguimiento)


def test_tras_el_primer_fallo_lo_relanza_una_vez_con_opus(c: Cierre) -> None:
    c.falla(1, 101, 10)
    v = c.decide()
    assert (v.action, v.reason, v.attempt, v.model) == (
        "relanzar",
        "otro-intento",
        2,
        "opus",
    )


def test_al_segundo_fallo_escala_con_los_dos_run_id(c: Cierre) -> None:
    c.falla(1, 101, 10)
    c.falla(2, 102, 12)
    v = c.decide()
    assert (v.action, v.reason) == ("escalar", "intentos-agotados")
    assert [f.run for f in v.failures] == [101, 102]
    texto = sc.escalation_text(v, REPO)
    assert "actions/runs/101" in texto["contexto"]
    assert "actions/runs/102" in texto["contexto"]
    marca = sc.escalation_mark(v, 777)
    assert (marca.kind, marca.task, marca.role, marca.milestone) == (
        "escalado",
        "cierre",
        "repaso",
        1,
    )


def test_un_intento_muerto_sin_comentario_cuenta_si_arranco_su_sesion(
    c: Cierre,
) -> None:
    c.lanzamiento(1, 101, "2026-12-09T10:00:00Z")
    c.muere(101)
    c.falla(2, 102, 12)
    v = c.decide()
    assert (v.action, [f.run for f in v.failures]) == ("escalar", [101, 102])


def test_sin_sesion_no_es_un_intento(c: Cierre) -> None:
    c.lanzamiento(1, 101, "2026-12-09T10:00:00Z")
    c.muere(101, sesion=False)
    assert c.decide().reason == "primer-intento"


def test_la_cuota_no_gasta_intento(c: Cierre) -> None:
    c.lanzamiento(1, 101, "2026-12-09T10:00:00Z")
    c.muere(101)
    c.fallo(1, 101, "2026-12-09T10:30:00Z", ac.QUOTA_REASON)
    c.falla(2, 102, 12)
    v = c.decide()
    assert (v.action, v.attempt) == ("relanzar", 3)


# --- Lo que lo impide


@pytest.mark.parametrize(
    ("estado", "fusionado"),
    [("open", False), ("closed", True), ("closed", False)],
)
def test_cualquier_pr_de_cierre_lo_impide(
    c: Cierre, estado: str, fusionado: bool
) -> None:
    """Abierto, fusionado (con la rama ya borrada) o cerrado sin fusionar (R-28)."""
    c.doble.add_pull(RAMA, state=estado, merged=fusionado, author=APP_BOT)
    assert (c.decide().action, c.decide().reason) == ("nada", "pr-de-cierre")


def test_un_pr_de_otra_rama_o_de_otro_repo_no_cuenta(c: Cierre) -> None:
    c.doble.add_pull("feat/h1-uno", state="closed", merged=True, author=APP_BOT)
    c.doble.add_pull(RAMA, head_repo="otro/repo", author=user("otro"))
    assert c.decide().action == "relanzar"


def test_la_rama_sin_pr_escala_y_no_relanza(c: Cierre) -> None:
    """R-30: el publicador subió la rama y se cortó."""
    c.ramas[RAMA] = "a" * 40
    v = c.decide()
    assert (v.action, v.reason, v.branch) == ("escalar", "rama-sin-pr", RAMA)
    assert RAMA in sc.escalation_text(v, REPO)["contexto"]


def test_la_rama_sin_pr_con_la_etiqueta_espera(c: Cierre) -> None:
    c.ramas[RAMA] = "a" * 40
    c.escalado("2026-12-09T09:00:00Z")
    assert c.decide().reason == "escalado-pendiente"


def test_una_ejecucion_viva_lanzada_por_el_evento_lo_impide(c: Cierre) -> None:
    c.lanzamiento(1, 101, "2026-12-09T10:00:00Z")  # la escribe el job de T-18
    c.corre(101)
    assert c.decide().reason == "cerrar-vivo"


def test_una_ejecucion_viva_lanzada_por_el_repaso_lo_impide(c: Cierre) -> None:
    c.falla(1, 101, 10)
    c.lanzamiento(2, 102, "2026-12-09T12:00:00Z")
    c.corre(102)
    assert c.decide().reason == "cerrar-vivo"


def test_con_tareas_abiertas_o_sin_publicar_no_hace_nada(c: Cierre) -> None:
    c.doble.issues[c.tareas[0]]["state"] = "open"
    assert c.decide().reason == "tareas-abiertas"
    c.doble.issues[c.tareas[0]]["state"] = "closed"
    c.doble.issues[c.tareas[1]]["body"] = "sin marca"
    assert c.decide().reason == "sin-publicar"


def test_sin_seguimiento_no_hace_nada(c: Cierre) -> None:
    c.doble.issues[c.seguimiento]["body"] = "sin marca"
    assert c.decide().reason == "sin-seguimiento"


# --- La etiqueta y su retirada (R-31)


def test_con_la_etiqueta_puesta_no_lo_relanza(c: Cierre) -> None:
    c.falla(1, 101, 10)
    c.falla(2, 102, 11)
    c.escalado("2026-12-09T12:00:00Z")
    assert (c.decide().action, c.decide().reason) == ("nada", "escalado-pendiente")


@pytest.mark.parametrize("comenta", [True, False])
def test_quitada_por_pedro_hay_un_intento_mas(c: Cierre, comenta: bool) -> None:
    c.falla(1, 101, 10)
    c.falla(2, 102, 11)
    c.escalado("2026-12-09T12:00:00Z")
    if comenta:
        c.doble.add_comment(c.seguimiento, "A", created_at="2026-12-09T12:30:00Z")
    c.retira("2026-12-09T13:00:00Z")
    v = c.decide()
    assert (v.action, v.attempt, v.model) == ("relanzar", 3, "opus")


def test_y_si_ese_intento_falla_vuelve_a_escalar(c: Cierre) -> None:
    c.falla(1, 101, 10)
    c.falla(2, 102, 11)
    c.escalado("2026-12-09T12:00:00Z")
    c.retira("2026-12-09T13:00:00Z")
    c.falla(3, 103, 14)
    v = c.decide()
    assert (v.action, v.reason) == ("escalar", "intentos-agotados")
    assert [f.run for f in v.failures] == [102, 103]
    primero = sc.escalation_mark(
        sc.Verdict(1, "escalar", "intentos-agotados", seed="otra"), 1
    )
    assert sc.escalation_mark(v, 1).digest != primero.digest


def test_los_intentos_de_antes_de_la_retirada_no_cuentan(c: Cierre) -> None:
    c.falla(1, 101, 10)
    c.falla(2, 102, 11)
    c.escalado("2026-12-09T12:00:00Z")
    c.retira("2026-12-09T13:00:00Z")
    assert c.decide().action == "relanzar"


def test_quitada_por_otra_cuenta_no_lo_relanza(c: Cierre) -> None:
    c.falla(1, 101, 10)
    c.falla(2, 102, 11)
    c.escalado("2026-12-09T12:00:00Z")
    c.retira("2026-12-09T13:00:00Z", actor={**user("otra"), "id": 5})
    assert (c.decide().action, c.decide().reason) == ("nada", "retirada-ajena")


def test_escalado_cortado_sin_etiqueta_vuelve_a_escalar_con_la_misma_huella(
    c: Cierre,
) -> None:
    """Se escribió el comentario y no la etiqueta: el mismo escalado, que solo
    tiene que poner la etiqueta."""
    c.falla(1, 101, 10)
    c.falla(2, 102, 11)
    v = c.decide()
    marca = sc.escalation_mark(v, 900)
    c.doble.add_comment(
        c.seguimiento,
        f"{marca.text}\n### Escalado\n",
        APP_BOT,
        created_at="2026-12-09T12:00:00Z",
    )
    otra = c.decide()
    assert (otra.action, otra.seed) == ("escalar", v.seed)


def test_la_rama_con_un_cerrar_vivo_no_escala(c: Cierre) -> None:
    """Hallazgo de /code-review: el publicador subió la rama y aún abre el PR."""
    c.lanzamiento(1, 101, "2026-12-09T10:00:00Z")
    c.corre(101)
    c.ramas[RAMA] = "a" * 40
    assert (c.decide().action, c.decide().reason) == ("nada", "cerrar-vivo")
