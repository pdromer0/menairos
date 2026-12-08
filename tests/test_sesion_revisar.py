"""Tests de ``menairos sesion revisar``: la puerta del workflow revisar (T-08).

El proyecto es un repositorio de git de verdad en su rama por defecto, con la
rama del PR solo como commits; el PR, su issue, sus comentarios y sus checks
están en el doble de GitHub. Datos sintéticos.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from ayuda_publicar import CUERPO_ISSUE, CUERPO_SEGUIMIENTO, RAMA, REPO, TAREAS
from ayuda_stacks import git
from doble_github import APP_BOT, APP_ID, IMPOSTOR_BOT, FakeGitHub

from menairos import app_comments as ac
from menairos import cli, session_review
from menairos.github import GitHub
from menairos.pr_diff import DiffError
from menairos.session_review import Gate, Refused
from menairos.spec_validation import UsageError

TOML = f"""[menairos]
version = "3.1.0-dev"

[proyecto]
nombre = "ejemplo"
repo = "{REPO}"

[stack]
plantillas = ["base", "python-uv"]

[modo]
defecto = "automatico"
"""
CUERPO_PR = "## Resumen\n\nAlgo.\n\n## Closes #1\n\n## Métricas\n\n- Plan aprobado: x\n"
SEGUIMIENTO = CUERPO_SEGUIMIENTO


class Proyecto:
    """El checkout de ``main`` y la rama del PR, con su PR en el doble."""

    def __init__(self, raiz: Path, doble: FakeGitHub) -> None:
        self.raiz = raiz
        self.doble = doble
        raiz.mkdir(parents=True)
        git(raiz, "init", "-q", "-b", "main", str(raiz))
        self.escribe("menairos.toml", TOML)
        self.escribe("docs/specs/hito-1.tareas.yaml", TAREAS)
        self.escribe("a.txt", "".join(f"{n}\n" for n in range(1, 13)))
        self.main = self.commit("chore: inicio")
        git(raiz, "switch", "-q", "-c", RAMA)
        self.escribe("b.txt", "b\n")
        self.cabeza = self.commit("feat: b")
        git(raiz, "switch", "-q", "main")
        doble.writer = None
        doble.add_issue("T-05 · Publicador", CUERPO_ISSUE)
        self.pr = doble.add_pull(RAMA, CUERPO_PR, author=APP_BOT, head_sha=self.cabeza)[
            "number"
        ]

    def escribe(self, nombre: str, texto: str) -> None:
        ruta = self.raiz / nombre
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(texto, encoding="utf-8")

    def commit(self, mensaje: str) -> str:
        git(self.raiz, "add", "-A")
        git(self.raiz, "commit", "-q", "-m", mensaje)
        return git(self.raiz, "rev-parse", "HEAD").strip()

    def avanza_main(self, nombre: str = "c.txt") -> str:
        git(self.raiz, "switch", "-q", "main")
        self.escribe(nombre, "main\n")
        self.main = self.commit(f"chore: {nombre}")
        return self.main

    def en_la_rama(self, nombre: str | None = None, *, trae_main: bool = False) -> str:
        """Un commit propio (``nombre``) o un merge de ``main`` en la rama del PR."""
        git(self.raiz, "switch", "-q", RAMA)
        if trae_main:
            git(self.raiz, "merge", "-q", "--no-edit", "main")
        else:
            self.escribe(nombre or "d.txt", "propio\n")
            self.commit("feat: propio")
        cabeza = git(self.raiz, "rev-parse", "HEAD").strip()
        git(self.raiz, "switch", "-q", "main")
        self.doble.pulls[self.pr]["head"]["sha"] = cabeza
        return cabeza

    @property
    def pull(self) -> dict[str, Any]:
        return self.doble.pulls[self.pr]

    def revisada(self, sha: str, ejecucion: int = 10) -> None:
        """La App revisó ``sha``: su comentario de revisión y su check."""
        marca = ac.Mark("revision", 1, "T-05", "revisar", 1, ejecucion, "0" * 16)
        revision = {
            "veredicto": "aprobado",
            "informe": "Bien.",
            "decisiones": [],
            "sha": sha,
        }
        cuerpo = ac.review_comment(marca, revision, closing=False)
        self.doble.add_comment(self.pr, cuerpo, author=APP_BOT)
        self.doble.add_check("revision", "success", sha=sha, app={"id": APP_ID})

    def puerta(self, sha: str | None = None) -> Gate:
        cliente = GitHub(self.doble, read_only=True)
        return session_review.prepare(
            self.raiz, REPO, self.pr, sha or self.cabeza, client=cliente
        )


@pytest.fixture
def proyecto(tmp_path: Path, doble_github: FakeGitHub) -> Proyecto:
    return Proyecto(tmp_path / "proyecto", doble_github)


def _rechazo(proyecto: Proyecto) -> str:
    with pytest.raises(Refused) as rechazo:
        proyecto.puerta()
    return rechazo.value.reason


# ── Se revisa ───────────────────────────────────────────────────────────────


def test_un_pr_nuevo_de_la_app_se_revisa(proyecto: Proyecto) -> None:
    puerta = proyecto.puerta()
    assert puerta.as_json() == {
        "seguir": True,
        "motivo": "revisar",
        "mensaje": "se revisa",
        "pr": proyecto.pr,
        "sha": proyecto.cabeza,
        "main": proyecto.main,
        "issue": 1,
        "tarea": "T-05",
        "hito": 1,
        "rama": RAMA,
        "anterior": None,
        "modelo": "opus",
        "esfuerzo": "high",
        "aviso": None,
        "timeout_min": 35,
        "timeout_sesion_min": 20,
        "max_turnos": 20,
    }


def test_el_modelo_sale_de_revisor_pr_y_no_pasa_de_high(proyecto: Proyecto) -> None:
    with (proyecto.raiz / "menairos.toml").open("a", encoding="utf-8") as fichero:
        fichero.write('\n[modelos.revisor_pr]\nmodelo = "sonnet"\nesfuerzo = "max"\n')
    puerta = proyecto.puerta()
    assert (puerta.model, puerta.effort) == ("sonnet", "high")
    assert puerta.warning is not None and "max" in puerta.warning


def test_un_cambio_propio_tras_la_revision_se_revisa(proyecto: Proyecto) -> None:
    proyecto.revisada(proyecto.cabeza)
    nueva = proyecto.en_la_rama("d.txt")
    puerta = proyecto.puerta(nueva)
    assert (puerta.go, puerta.reason) == (True, "revisar")
    assert puerta.previous == proyecto.cabeza


def test_un_check_revision_de_otra_app_no_cuenta(proyecto: Proyecto) -> None:
    proyecto.doble.add_check(
        "revision", "success", sha=proyecto.cabeza, app={"id": 1234567}
    )
    assert proyecto.puerta().go


# ── No se lanza sesión ──────────────────────────────────────────────────────


def test_si_la_cabeza_ya_tiene_revision_de_la_app_no_hay_sesion(
    proyecto: Proyecto,
) -> None:
    """El job de fusión (T-10) llegó antes y conservó el veredicto."""
    proyecto.doble.add_check(
        "revision", "success", sha=proyecto.cabeza, app={"id": APP_ID}
    )
    puerta = proyecto.puerta()
    assert (puerta.go, puerta.reason) == (False, "ya-revisada")
    assert puerta.task == "T-05" and puerta.model is None


def test_traer_main_sin_cambios_propios_conserva_el_veredicto(
    proyecto: Proyecto,
) -> None:
    """El evento de revisar llegó antes que la fusión (R-08)."""
    proyecto.revisada(proyecto.cabeza)
    proyecto.avanza_main()
    nueva = proyecto.en_la_rama(trae_main=True)
    puerta = proyecto.puerta(nueva)
    assert (puerta.go, puerta.reason) == (False, "sin-cambios-propios")
    assert puerta.previous == proyecto.cabeza
    assert puerta.main == proyecto.main


def test_sin_check_de_la_revision_anterior_se_revisa_de_nuevo(
    proyecto: Proyecto,
) -> None:
    marca = ac.Mark("revision", 1, "T-05", "revisar", 1, 10, "0" * 16)
    revision = {
        "veredicto": "aprobado",
        "informe": "Bien.",
        "decisiones": [],
        "sha": proyecto.cabeza,
    }
    cuerpo = ac.review_comment(marca, revision, closing=False)
    proyecto.doble.add_comment(proyecto.pr, cuerpo, author=APP_BOT)
    proyecto.avanza_main()
    nueva = proyecto.en_la_rama(trae_main=True)
    assert proyecto.puerta(nueva).go


def test_la_cabeza_que_ya_no_es_la_del_pr_no_tiene_sesion(proyecto: Proyecto) -> None:
    nueva = proyecto.en_la_rama("d.txt")
    puerta = proyecto.puerta(proyecto.cabeza)
    assert (puerta.go, puerta.reason) == (False, "cabeza-cambiada")
    assert proyecto.pull["head"]["sha"] == nueva


def test_una_cabeza_que_github_da_y_falta_en_el_repositorio_es_un_error(
    proyecto: Proyecto,
) -> None:
    """El checkout no la trajo: no se salta la revisión en silencio."""
    proyecto.pull["head"]["sha"] = "f" * 40
    with pytest.raises(DiffError, match="no está en el repositorio"):
        proyecto.puerta("f" * 40)


@pytest.mark.parametrize("estado", ["closed"])
def test_un_pr_cerrado_no_tiene_sesion(proyecto: Proyecto, estado: str) -> None:
    proyecto.pull["state"] = estado
    assert proyecto.puerta().reason == "pr-cerrado"


# ── No es un PR que se revise ───────────────────────────────────────────────


@pytest.mark.parametrize("autor", ["dueño", "impostor"])
def test_un_pr_que_no_es_de_la_app_se_rechaza(proyecto: Proyecto, autor: str) -> None:
    proyecto.pull["user"] = (
        IMPOSTOR_BOT if autor == "impostor" else {"login": "ejemplo", "type": "User"}
    )
    assert _rechazo(proyecto) == "autor"


def test_un_pr_desde_otro_repositorio_se_rechaza(proyecto: Proyecto) -> None:
    proyecto.pull["head"]["repo"]["full_name"] = "otro/ejemplo"
    assert _rechazo(proyecto) == "otro-repo"


def test_un_pr_contra_otra_rama_se_rechaza(proyecto: Proyecto) -> None:
    proyecto.pull["base"]["ref"] = "otra"
    assert _rechazo(proyecto) == "otra-base"


@pytest.mark.parametrize(
    "cuerpo",
    [
        "Sin la línea.",
        "## Closes #1\n\n## Closes #2\n",
        "```\n## Closes #1\n```\n",
        "## Closes #1 y algo más\n",
        None,
    ],
)
def test_sin_una_sola_linea_closes_se_rechaza(
    proyecto: Proyecto, cuerpo: str | None
) -> None:
    proyecto.pull["body"] = cuerpo
    assert _rechazo(proyecto) == "sin-closes"


def test_un_issue_de_un_impostor_se_rechaza(proyecto: Proyecto) -> None:
    proyecto.doble.issues[1]["user"] = IMPOSTOR_BOT
    proyecto.doble.issues[1]["performed_via_github_app"] = {"id": 1234567}
    assert _rechazo(proyecto) == "issue-ajeno"


def test_closes_que_apunta_a_un_pr_se_rechaza(proyecto: Proyecto) -> None:
    proyecto.pull["body"] = f"## Closes #{proyecto.pr}\n"
    assert _rechazo(proyecto) == "issue-ajeno"


def test_el_issue_de_otra_tarea_se_rechaza(proyecto: Proyecto) -> None:
    proyecto.doble.issues[1]["body"] = "<!-- menairos:tarea=T-04 hito=1 -->\n"
    assert _rechazo(proyecto) == "rama-ajena"


def test_un_issue_sin_marca_se_rechaza(proyecto: Proyecto) -> None:
    proyecto.doble.issues[1]["body"] = SEGUIMIENTO
    assert _rechazo(proyecto) == "sin-tarea"


# ── El PR de cierre ─────────────────────────────────────────────────────────


def _de_cierre(proyecto: Proyecto, cuerpo_issue: str) -> None:
    proyecto.pull["head"]["ref"] = "chore/h1-cierre"
    proyecto.doble.issues[1]["body"] = cuerpo_issue


def test_el_pr_de_cierre_lleva_la_identidad_de_cierre(proyecto: Proyecto) -> None:
    _de_cierre(proyecto, SEGUIMIENTO)
    puerta = proyecto.puerta()
    assert puerta.go
    assert (puerta.task, puerta.milestone, puerta.branch) == (
        "cierre",
        1,
        "chore/h1-cierre",
    )


def test_el_pr_de_cierre_con_un_issue_de_tarea_se_rechaza(proyecto: Proyecto) -> None:
    _de_cierre(proyecto, CUERPO_ISSUE)
    assert _rechazo(proyecto) == "sin-tarea"


def test_una_rama_parecida_a_la_de_cierre_no_es_de_cierre(proyecto: Proyecto) -> None:
    proyecto.pull["head"]["ref"] = "chore/h01-cierre"
    proyecto.doble.issues[1]["body"] = SEGUIMIENTO
    assert _rechazo(proyecto) == "sin-tarea"


# ── Entradas y la orden ─────────────────────────────────────────────────────


def test_otro_repo_que_el_del_proyecto_es_un_error(proyecto: Proyecto) -> None:
    cliente = GitHub(proyecto.doble, read_only=True)
    with pytest.raises(UsageError, match="no es el proyecto"):
        session_review.prepare(
            proyecto.raiz, "otro/repo", proyecto.pr, proyecto.cabeza, client=cliente
        )


def _orden(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str], *extra: str
) -> tuple[int, str, str]:
    argv = ["sesion", "revisar", "--repo", REPO, "--raiz", str(proyecto.raiz)]
    codigo = cli.main([*argv, *extra])
    salida = capsys.readouterr()
    return codigo, salida.out, salida.err


def test_la_orden_da_el_json_de_la_puerta(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    proyecto.pull["title"] = "::error::inyectado"
    codigo, salida, _ = _orden(
        proyecto, capsys, "--pr", str(proyecto.pr), "--sha", proyecto.cabeza
    )
    assert codigo == 0
    assert json.loads(salida) == proyecto.puerta().as_json()
    assert "inyectado" not in salida


def test_la_orden_sale_con_1_si_no_se_revisa(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    proyecto.pull["user"] = {"login": "ejemplo", "type": "User"}
    codigo, salida, _ = _orden(
        proyecto, capsys, "--pr", str(proyecto.pr), "--sha", proyecto.cabeza
    )
    assert codigo == 1
    assert json.loads(salida) == {
        "seguir": False,
        "motivo": "autor",
        "mensaje": "el PR no es de la App",
    }


@pytest.mark.parametrize(
    ("pr", "sha"), [("0", "a" * 40), ("1", "rama"), ("1", "A" * 40)]
)
def test_la_orden_sale_con_2_con_entradas_malas(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str], pr: str, sha: str
) -> None:
    codigo, salida, error = _orden(proyecto, capsys, "--pr", pr, "--sha", sha)
    assert (codigo, salida) == (2, "")
    assert "menairos sesion revisar: error:" in error


def test_la_orden_sale_con_2_sin_repositorio(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "menairos.toml").write_text(TOML, encoding="utf-8")
    argv = ["sesion", "revisar", "--repo", REPO, "--raiz", str(tmp_path)]
    assert cli.main([*argv, "--pr", "1", "--sha", "a" * 40]) == 2
    assert "no es un repositorio" in capsys.readouterr().err
