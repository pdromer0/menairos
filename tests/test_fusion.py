"""El job de fusión (T-10): qué decide y qué escribe, con el doble y git de verdad.

El proyecto es el de los tests de ``politica``: ``main`` sacado, la rama del PR
solo como commits, el issue #1 de la tarea T-05 y el PR #2 de la App. Los
checks se ponen con su App: ``ci`` de GitHub Actions, ``revision`` y
``politica`` de la App y ``CodeQL`` de GitHub Advanced Security.
"""

import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from ayuda_politica import CUERPO_PR, Proyecto, hora
from ayuda_publicar import CUERPO_SEGUIMIENTO, REPO, TAREAS
from ayuda_stacks import git
from doble_github import APP_BOT, IMPOSTOR_BOT, Call, FakeGitHub

from menairos import app_comments as ac
from menairos import cli, pr_merge, pr_policy
from menairos.environment.github_apps import (
    ACTIONS_APP_ID,
    APP_ID,
    CODE_SCANNING_APP_ID,
)
from menairos.environment.github_ruleset import AUTOMATIC_CHECKS
from menairos.github import ForbiddenRequest, GitHub, GitHubError
from menairos.pr_merge import Decision, Kept

ACCIONES = {"id": ACTIONS_APP_ID, "slug": "github-actions"}
LA_APP = {"id": APP_ID, "slug": "menairos-agente"}
GHAS = {"id": CODE_SCANNING_APP_ID, "slug": "github-advanced-security"}
ORIGEN = {"ci": ACCIONES, "revision": LA_APP, "politica": LA_APP, "CodeQL": GHAS}
EJECUCION = 777
CRITICA = 'titulo: "Publicador"\n    critica: true\n    motivo_critica: "Decide algo"'


@pytest.fixture
def proyecto(tmp_path: Path, doble_github: FakeGitHub) -> Proyecto:
    return Proyecto(tmp_path / "proyecto", doble_github)


def verdes(p: Proyecto, sha: str | None = None, **cambios: Any) -> None:
    """Los cuatro checks en la cabeza (o en ``sha``); ``nombre=None`` lo quita."""
    for nombre, app in ORIGEN.items():
        conclusion = cambios.get(nombre, "success")
        if nombre in cambios and conclusion is None:
            continue
        p.doble.add_check(nombre, conclusion, sha=sha or p.cabeza, app=app)


def lector(p: Proyecto) -> GitHub:
    return GitHub(p.doble, read_only=True)


def escritor(p: Proyecto) -> GitHub:
    p.doble.writer = APP_BOT
    return GitHub(p.doble, allow_merge=True, allow_update_branch=True)


def decide(p: Proyecto) -> Decision:
    return pr_merge.decide(p.raiz, REPO, p.pr, client=lector(p))


def aplica(p: Proyecto, decision: Decision) -> pr_merge.Outcome:
    return pr_merge.apply(decision, p.raiz, REPO, client=escritor(p), run=EJECUCION)


def fusiones(doble: FakeGitHub) -> list[Call]:
    return doble.calls_to("PUT", r"repos/.+/pulls/[0-9]+/merge")


def actualizaciones(doble: FakeGitHub) -> list[Call]:
    return doble.calls_to("PUT", r"repos/.+/pulls/[0-9]+/update-branch")


def revisa(
    p: Proyecto, sha: str, veredicto: str = "aprobado", ejecucion: int = 500
) -> None:
    """La revisión de la App en el PR (comentario y check), como la publica T-05."""
    huella = "0123456789abcdef"
    marca = ac.Mark("revision", 1, "T-05", "revisar", 1, ejecucion, huella)
    revision = {
        "veredicto": veredicto,
        "informe": "Bien.",
        "decisiones": [],
        "sha": sha,
    }
    p.doble.add_comment(p.pr, ac.review_comment(marca, revision, False), APP_BOT)
    conclusion = "success" if veredicto == "aprobado" else "failure"
    p.doble.add_check(
        "revision",
        conclusion,
        sha=sha,
        app=LA_APP,
        external_id=f"{ejecucion}.1.{huella}",
    )


# ── Fusionar ────────────────────────────────────────────────────────────────


def test_con_los_cuatro_en_verde_y_al_dia_fusiona_por_squash(
    proyecto: Proyecto,
) -> None:
    verdes(proyecto)
    decision = decide(proyecto)
    assert (decision.action, decision.reason) == ("fusionar", "lista")
    resultado = aplica(proyecto, decision)
    assert resultado.result == "fusionado"
    (llamada,) = fusiones(proyecto.doble)
    assert llamada.body == {
        "merge_method": "squash",
        "sha": proyecto.cabeza,
        "commit_title": "feat: Publicador (T-05) (#2)",
        "commit_message": "",
    }


@pytest.mark.parametrize("nombre", list(ORIGEN))
def test_sin_uno_de_los_cuatro_no_fusiona(proyecto: Proyecto, nombre: str) -> None:
    verdes(proyecto, **{nombre: None})
    decision = decide(proyecto)
    assert (decision.action, decision.reason) == ("nada", "esperando")
    assert dict(decision.checks)[nombre] == "falta"
    assert aplica(proyecto, decision).result == "nada"
    assert fusiones(proyecto.doble) == []


@pytest.mark.parametrize("nombre", list(ORIGEN))
def test_un_check_de_otra_app_no_cuenta(proyecto: Proyecto, nombre: str) -> None:
    verdes(proyecto, **{nombre: None})
    otra = ACCIONES if ORIGEN[nombre] is not ACCIONES else LA_APP
    proyecto.doble.add_check(nombre, "success", sha=proyecto.cabeza, app=otra)
    proyecto.doble.add_check(
        nombre, "success", sha=proyecto.cabeza, app={"id": 1234567, "slug": "otra"}
    )
    assert dict(decide(proyecto).checks)[nombre] == "falta"


@pytest.mark.parametrize("nombre", list(ORIGEN))
def test_un_check_en_marcha_no_es_verde(proyecto: Proyecto, nombre: str) -> None:
    verdes(proyecto)
    proyecto.doble.add_check(nombre, None, sha=proyecto.cabeza, app=ORIGEN[nombre])
    decision = decide(proyecto)
    assert (decision.reason, dict(decision.checks)[nombre]) == (
        "esperando",
        "en-marcha",
    )


def test_cuenta_el_mas_reciente_de_cada_check(proyecto: Proyecto) -> None:
    verdes(proyecto, ci="failure")
    proyecto.doble.add_check("ci", "success", sha=proyecto.cabeza, app=ACCIONES)
    assert decide(proyecto).action == "fusionar"
    proyecto.doble.add_check("ci", "failure", sha=proyecto.cabeza, app=ACCIONES)
    assert decide(proyecto).reason == "checks-en-rojo"


@pytest.mark.parametrize("nombre", ["ci", "politica", "CodeQL"])
@pytest.mark.parametrize("conclusion", ["failure", "neutral", "cancelled", "skipped"])
def test_un_check_que_no_es_success_no_fusiona(
    proyecto: Proyecto, nombre: str, conclusion: str
) -> None:
    verdes(proyecto, **{nombre: conclusion})
    decision = decide(proyecto)
    assert (decision.action, decision.reason) == ("nada", "checks-en-rojo")


def test_con_cambios_pedidos_no_fusiona(proyecto: Proyecto) -> None:
    verdes(proyecto, revision="failure")
    decision = decide(proyecto)
    # Sin un evento que admita la sesión, la corrección queda para el siguiente.
    assert (decision.action, decision.reason) == ("nada", "corregir-pendiente")


def test_los_checks_de_otra_cabeza_no_valen(proyecto: Proyecto) -> None:
    anterior = proyecto.cabeza
    verdes(proyecto)
    proyecto.cambia({"b.txt": "otra\n"})
    decision = decide(proyecto)
    assert decision.reason == "esperando"
    assert anterior != proyecto.cabeza


def test_el_pr_de_cierre_no_se_toca(tmp_path: Path, doble_github: FakeGitHub) -> None:
    p = Proyecto(tmp_path / "cierre", doble_github, rama="chore/h1-cierre")
    issue = doble_github.issues[1]
    issue["body"] = CUERPO_SEGUIMIENTO
    verdes(p)
    decision = decide(p)
    assert (decision.action, decision.reason) == ("nada", "pr-de-cierre")
    assert aplica(p, decision).result == "nada"
    assert fusiones(doble_github) == [] and actualizaciones(doble_github) == []


@pytest.mark.parametrize("autor", ["dueno", "impostor"])
def test_un_pr_que_no_es_de_la_app_no_se_toca(proyecto: Proyecto, autor: str) -> None:
    pull = proyecto.pull
    pull["user"] = (
        {"login": "ejemplo", "type": "User", "id": 1}
        if autor == "dueno"
        else IMPOSTOR_BOT
    )
    verdes(proyecto)
    assert decide(proyecto).reason == "pr-ajeno"


@pytest.mark.parametrize("cambio", ["otro-repo", "otra-base"])
def test_un_pr_de_otro_repo_o_contra_otra_base_no_se_toca(
    proyecto: Proyecto, cambio: str
) -> None:
    if cambio == "otro-repo":
        proyecto.pull["head"]["repo"]["full_name"] = "otra/cuenta"
    else:
        proyecto.pull["base"]["ref"] = "desarrollo"
    verdes(proyecto)
    assert decide(proyecto).reason == "pr-ajeno"


def test_un_pr_cerrado_no_da_nada(proyecto: Proyecto) -> None:
    proyecto.pull["state"] = "closed"
    assert decide(proyecto).reason == "pr-cerrado"


def test_un_pr_sin_tarea_reconocida_no_da_nada(proyecto: Proyecto) -> None:
    proyecto.pull["body"] = "Sin closes."
    verdes(proyecto)
    assert decide(proyecto).reason == "sin-identidad"


def test_con_necesita_pedro_no_da_nada(proyecto: Proyecto) -> None:
    proyecto.doble.add_label("necesita-pedro")
    proyecto.doble.issues[1]["labels"].append({"name": "necesita-pedro"})
    verdes(proyecto)
    assert decide(proyecto).reason == "necesita-pedro"


def test_una_cabeza_que_no_esta_en_el_checkout_espera(proyecto: Proyecto) -> None:
    proyecto.pull["head"]["sha"] = "f" * 40
    assert decide(proyecto).reason == "cabeza-nueva"


def test_la_fusion_no_lee_la_pausa(
    proyecto: Proyecto, monkeypatch: pytest.MonkeyPatch
) -> None:
    """La fusión y sus correcciones siguen con MENAIROS_PAUSA (R-17 y R-18)."""
    monkeypatch.setenv("MENAIROS_PAUSA", "1")
    verdes(proyecto)
    assert aplica(proyecto, decide(proyecto)).result == "fusionado"
    texto = Path(pr_merge.__file__).read_text("utf-8")
    assert "MENAIROS_PAUSA" not in texto


# ── Justo antes del PUT ─────────────────────────────────────────────────────


def critico(tmp_path: Path, doble: FakeGitHub) -> Proyecto:
    p = Proyecto(
        tmp_path / "critico",
        doble,
        tareas=TAREAS.replace('titulo: "Publicador"', CRITICA),
    )
    p.aprueba(hora(10))
    verdes(p)
    return p


def test_con_la_aprobacion_vigente_fusiona_una_critica(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    p = critico(tmp_path, doble_github)
    assert aplica(p, decide(p)).result == "fusionado"


def test_un_unlabeled_entre_los_checks_y_el_put_no_fusiona(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    """El check politica sigue verde, pero la aprobación ya no está (R-25)."""
    p = critico(tmp_path, doble_github)
    decision = decide(p)
    assert decision.action == "fusionar"
    p.quita(hora(20))
    resultado = aplica(p, decision)
    assert (resultado.result, resultado.reason) == ("nada", "sin-aprobacion")
    assert fusiones(doble_github) == []


def test_un_unlabeled_durante_la_escritura_tampoco(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    """Llega cuando la App ya relee el PR: lo ve el recálculo de antes del PUT."""
    p = critico(tmp_path, doble_github)
    decision = decide(p)

    def quitar(llamada: Call) -> None:
        if llamada.method == "GET" and llamada.path.endswith(f"pulls/{p.pr}"):
            doble_github.before = None
            p.quita(hora(20))

    doble_github.before = quitar
    assert aplica(p, decision).reason == "sin-aprobacion"
    assert fusiones(doble_github) == []


def test_la_cabeza_que_cambia_antes_de_escribir_no_se_fusiona(
    proyecto: Proyecto,
) -> None:
    verdes(proyecto)
    decision = decide(proyecto)
    proyecto.cambia({"b.txt": "otra\n"})
    resultado = aplica(proyecto, decision)
    assert (resultado.result, resultado.reason) == ("nada", "cabeza-cambiada")
    assert fusiones(proyecto.doble) == []


@pytest.mark.parametrize("codigo", [405, 409])
def test_un_405_o_un_409_no_son_error_y_no_hacen_nada(
    proyecto: Proyecto, codigo: int
) -> None:
    verdes(proyecto)
    proyecto.doble.fail(codigo, method="PUT", path=f"repos/{REPO}/pulls/2/merge")
    resultado = aplica(proyecto, decide(proyecto))
    assert (resultado.result, resultado.reason) == ("nada", f"no-fusionable-{codigo}")
    assert len(fusiones(proyecto.doble)) == 1


@pytest.mark.parametrize("codigo", [403, 422, 500])
def test_otro_error_al_fusionar_es_un_error(proyecto: Proyecto, codigo: int) -> None:
    verdes(proyecto)
    proyecto.doble.fail(codigo, method="PUT", path=f"repos/{REPO}/pulls/2/merge")
    with pytest.raises(GitHubError):
        aplica(proyecto, decide(proyecto))
    assert len(fusiones(proyecto.doble)) == 1


def test_dos_jobs_a_la_vez_fusionan_una_vez(proyecto: Proyecto) -> None:
    """Dos checks que acaban a la vez: el segundo ve el PR cerrado o un 405."""
    verdes(proyecto)
    primera, segunda = decide(proyecto), decide(proyecto)
    assert aplica(proyecto, primera).result == "fusionado"
    assert aplica(proyecto, segunda).reason == "cabeza-cambiada"
    assert len(fusiones(proyecto.doble)) == 1


# ── El título del squash ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("titulo", "esperado"),
    [
        ("Publicador", "feat: Publicador (T-05) (#2)"),
        ("Publicador  con\\nsaltos", "feat: Publicador con saltos (T-05) (#2)"),
        ("Arregla, closes #3", "T-05 (#2)"),
        ("Fixes: #3 y más", "T-05 (#2)"),
    ],
)
def test_el_titulo_sale_del_yaml_de_main_sin_palabras_de_cierre(
    tmp_path: Path, doble_github: FakeGitHub, titulo: str, esperado: str
) -> None:
    tareas = TAREAS.replace('titulo: "Publicador"', f'titulo: "{titulo}"')
    p = Proyecto(tmp_path / "titulo", doble_github, tareas=tareas)
    verdes(p)
    aplica(p, decide(p))
    (llamada,) = fusiones(doble_github)
    assert llamada.body["commit_title"] == esperado
    assert llamada.body["commit_message"] == ""


def test_el_titulo_del_pr_del_modelo_no_llega_a_main(proyecto: Proyecto) -> None:
    proyecto.pull["title"] = "feat: closes #9"
    verdes(proyecto)
    aplica(proyecto, decide(proyecto))
    (llamada,) = fusiones(proyecto.doble)
    assert "#9" not in llamada.body["commit_title"]


# ── La rama desfasada ───────────────────────────────────────────────────────


def test_una_rama_desfasada_se_actualiza_con_la_cabeza_esperada(
    proyecto: Proyecto,
) -> None:
    verdes(proyecto)
    proyecto.avanza_main()
    decision = decide(proyecto)
    assert (decision.action, decision.reason) == ("actualizar", "desfasada")
    proyecto.doble.on_update = lambda pull: proyecto.actualiza()
    resultado = aplica(proyecto, decision)
    assert resultado.result == "actualizada"
    (llamada,) = actualizaciones(proyecto.doble)
    assert llamada.body == {"expected_head_sha": decision.sha}
    assert fusiones(proyecto.doble) == []


@pytest.mark.parametrize("nombre", list(ORIGEN))
def test_no_se_actualiza_sin_los_cuatro_en_verde(
    proyecto: Proyecto, nombre: str
) -> None:
    verdes(proyecto, **{nombre: None})
    proyecto.avanza_main()
    assert decide(proyecto).reason == "esperando"
    assert actualizaciones(proyecto.doble) == []


def test_la_cabeza_que_cambia_en_la_actualizacion_no_es_un_conflicto(
    proyecto: Proyecto,
) -> None:
    verdes(proyecto)
    proyecto.avanza_main()
    decision = decide(proyecto)

    def mover(llamada: Call) -> None:
        if llamada.method == "PUT":
            proyecto.doble.before = None
            proyecto.cambia({"b.txt": "otra\n"})

    proyecto.doble.before = mover
    resultado = aplica(proyecto, decision)
    assert (resultado.result, resultado.reason) == ("nada", "cabeza-cambiada")


def test_un_conflicto_se_reconoce_por_mergeable(proyecto: Proyecto) -> None:
    verdes(proyecto)
    proyecto.avanza_main()
    proyecto.doble.update_refusal = "conflicto"
    resultado = aplica(proyecto, decide(proyecto))
    assert (resultado.result, resultado.reason) == ("conflicto", "corregir-pendiente")


def test_sin_saber_si_hay_conflicto_se_relee_y_espera(proyecto: Proyecto) -> None:
    verdes(proyecto)
    proyecto.avanza_main()
    decision = decide(proyecto)
    proyecto.doble.update_refusal = "otro"
    proyecto.pull["mergeable"] = None
    resultado = aplica(proyecto, decision)
    assert (resultado.result, resultado.reason) == (
        "nada",
        "sin-saber-si-hay-conflicto",
    )
    lecturas = proyecto.doble.calls_to("GET", rf"repos/{REPO}/pulls/2")
    assert len(lecturas) >= 4  # la de antes y las relecturas (1, 2 y 4 s)
    assert proyecto.doble.sleeps[-3:] == [1, 2, 4]


def test_un_422_sin_conflicto_ni_cabeza_nueva_es_un_error(proyecto: Proyecto) -> None:
    verdes(proyecto)
    proyecto.avanza_main()
    proyecto.doble.update_refusal = "otro"
    with pytest.raises(pr_merge.MergeError):
        aplica(proyecto, decide(proyecto))


def test_un_403_al_actualizar_es_un_error(proyecto: Proyecto) -> None:
    verdes(proyecto)
    proyecto.avanza_main()
    proyecto.doble.update_refusal = "prohibido"
    with pytest.raises(GitHubError):
        aplica(proyecto, decide(proyecto))


def test_un_workflow_en_main_deja_la_rama_a_pedro(proyecto: Proyecto) -> None:
    """Sin el permiso workflows (añadido 1 de Pedro): ni reintento ni permiso."""
    verdes(proyecto)
    proyecto.avanza_main()
    proyecto.doble.update_refusal = "workflow"
    decision = decide(proyecto)
    resultado = aplica(proyecto, decision)
    assert (resultado.result, resultado.reason) == ("rama-a-mano", "workflow-en-main")
    assert len(actualizaciones(proyecto.doble)) == 1
    assert [a["login"] for a in proyecto.doble.issues[2]["assignees"]] == ["ejemplo"]
    (aviso,) = proyecto.doble.comments[2]
    marca = ac.read_mark(aviso["body"])
    assert marca is not None and (marca.kind, marca.role) == ("fusion", "fusion")
    assert pr_merge.MANUAL_UPDATE in aviso["body"]
    # Otra vez con la misma cabeza: ni otro comentario ni otra asignación.
    aplica(proyecto, decide(proyecto))
    assert len(proyecto.doble.comments[2]) == 1
    assert len(actualizaciones(proyecto.doble)) == 2


# ── El veredicto conservado ─────────────────────────────────────────────────


def _actualizada(p: Proyecto, veredicto: str = "aprobado") -> str:
    """Una revisión de la cabeza, y después el update-branch sin cambios propios."""
    revisada = p.cabeza
    revisa(p, revisada, veredicto)
    p.avanza_main()
    p.actualiza()
    for nombre in ("ci", "politica", "CodeQL"):
        p.doble.add_check(nombre, "success", sha=p.cabeza, app=ORIGEN[nombre])
    return revisada


def test_tras_actualizar_la_app_vuelve_a_crear_revision_y_fusiona(
    proyecto: Proyecto,
) -> None:
    revisada = _actualizada(proyecto)
    decision = decide(proyecto)
    assert decision.kept == Kept(revisada, "success")
    assert decision.action == "fusionar"
    resultado = aplica(proyecto, decision)
    assert (resultado.result, resultado.kept) == ("fusionado", True)
    (nuevo,) = [
        c
        for c in proyecto.doble.check_runs
        if c["name"] == "revision" and c["head_sha"] == proyecto.cabeza
    ]
    assert nuevo["conclusion"] == "success"
    assert nuevo["app"]["id"] == APP_ID
    assert nuevo["external_id"] == f"conservado-{revisada}"
    # No tiene la forma ejecucion.intento.huella del publicador (pendiente de T-05).
    assert not re.fullmatch(
        r"[1-9][0-9]*\.[1-9][0-9]*\.[0-9a-f]{16}", nuevo["external_id"]
    )


def test_se_conserva_tambien_un_veredicto_de_cambios(proyecto: Proyecto) -> None:
    revisada = _actualizada(proyecto, "cambios")
    decision = decide(proyecto)
    assert decision.kept == Kept(revisada, "failure")
    assert decision.reason == "corregir-pendiente"


def test_con_un_cambio_propio_no_se_conserva(proyecto: Proyecto) -> None:
    revisa(proyecto, proyecto.cabeza)
    proyecto.cambia({"b.txt": "otra\n"})
    for nombre in ("ci", "politica", "CodeQL"):
        proyecto.doble.add_check(
            nombre, "success", sha=proyecto.cabeza, app=ORIGEN[nombre]
        )
    decision = decide(proyecto)
    assert decision.kept is None
    assert decision.reason == "esperando"


@pytest.mark.parametrize("orden", ["revisar-antes", "revisar-despues"])
def test_los_dos_ordenes_dan_una_sola_fuente_del_veredicto(
    proyecto: Proyecto, orden: str
) -> None:
    """La puerta de revisar y el job hacen la misma comparación (R-08)."""
    from menairos import session_review

    _actualizada(proyecto)
    # CodeQL aún en marcha: el job conserva el veredicto y no fusiona.
    proyecto.doble.add_check("CodeQL", None, sha=proyecto.cabeza, app=GHAS)

    def puerta() -> session_review.Gate:
        return session_review.prepare(
            proyecto.raiz, REPO, proyecto.pr, proyecto.cabeza, client=lector(proyecto)
        )

    if orden == "revisar-antes":
        assert puerta().reason == "sin-cambios-propios"
        aplica(proyecto, decide(proyecto))
    else:
        aplica(proyecto, decide(proyecto))
        assert puerta().reason == "ya-revisada"
    assert fusiones(proyecto.doble) == []
    revisiones = [
        c
        for c in proyecto.doble.check_runs
        if c["name"] == "revision" and c["head_sha"] == proyecto.cabeza
    ]
    assert len(revisiones) == 1
    assert revisiones[0]["external_id"].startswith("conservado-")


def test_no_se_vuelve_a_crear_si_la_cabeza_ya_tiene_revision(
    proyecto: Proyecto,
) -> None:
    _actualizada(proyecto)
    decision = decide(proyecto)
    proyecto.doble.add_check("revision", "success", sha=proyecto.cabeza, app=LA_APP)
    aplica(proyecto, decision)
    creados = proyecto.doble.calls_to("POST", rf"repos/{REPO}/check-runs")
    assert creados == []


# ── La decisión como fichero ────────────────────────────────────────────────


def test_la_decision_va_y_vuelve_por_json(proyecto: Proyecto) -> None:
    _actualizada(proyecto)
    decision = decide(proyecto)
    assert pr_merge.checked(decision.as_json()) == Decision(
        decision.action,
        decision.reason,
        decision.pull,
        decision.sha,
        decision.main,
        decision.issue,
        decision.task,
        decision.milestone,
        decision.branch,
        kept=decision.kept,
    )


@pytest.mark.parametrize(
    "cambio",
    [
        {"accion": "borrar"},
        {"motivo": "otro"},
        {"pr": 0},
        {"pr": True},
        {"sha": "abc"},
        {"main": None},
        {"tarea": "x"},
        {"rama": "sin barra"},
        {"issue": "1"},
        {"hito": -1},
        {"conservar": {"desde": "abc", "conclusion": "success"}},
        {"conservar": {"desde": "a" * 40, "conclusion": "rara"}},
        {"motivo": "desfasada"},
        {"tarea": "cierre"},  # la identidad de cierre, sin su motivo
        {"motivo": "pr-de-cierre"},  # el motivo, con una tarea
        {  # la identidad de cierre con la tarea de otro PR, para conservar
            "accion": "nada",
            "motivo": "pr-de-cierre",
            "rama": "chore/h1-cierre",
            "conservar": {"desde": "a" * 40, "conclusion": "success"},
        },
    ],
)
def test_una_decision_rara_no_se_aplica(
    proyecto: Proyecto, cambio: dict[str, Any]
) -> None:
    verdes(proyecto)
    datos = decide(proyecto).as_json() | cambio
    with pytest.raises(pr_merge.MergeError):
        pr_merge.checked(datos)


def test_el_cuerpo_del_pr_de_la_app_es_el_de_los_tests() -> None:
    assert "## Closes #1" in CUERPO_PR


# ── La orden ────────────────────────────────────────────────────────────────


def _orden(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    codigo = cli.main(["fusion", *argv])
    salida = capsys.readouterr()
    return codigo, salida.out, salida.err


def test_la_orden_da_el_json_de_la_decision_sin_escribir(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    verdes(proyecto)
    proyecto.pull["title"] = "::error::inyectado"
    codigo, salida, _ = _orden(
        capsys, str(proyecto.pr), "--repo", REPO, "--raiz", str(proyecto.raiz)
    )
    assert codigo == 0
    assert json.loads(salida) == decide(proyecto).as_json()
    assert "inyectado" not in salida
    assert not [c for c in proyecto.doble.calls if c.method != "GET"]


def test_la_orden_aplica_una_decision_con_su_ejecucion(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    _actualizada(proyecto)
    fichero = tmp_path / "decision.json"
    fichero.write_text(json.dumps(decide(proyecto).as_json()), encoding="utf-8")
    proyecto.doble.writer = APP_BOT
    codigo, salida, _ = _orden(
        capsys,
        str(proyecto.pr),
        "--repo",
        REPO,
        "--raiz",
        str(proyecto.raiz),
        "--aplicar",
        str(fichero),
        "--ejecucion",
        "4242",
    )
    assert codigo == 0
    assert json.loads(salida) == {
        "resultado": "fusionado",
        "motivo": "lista",
        "pr": proyecto.pr,
        "sha": proyecto.cabeza,
        "conservado": True,
        "correccion": None,
    }
    (conservado,) = [
        c
        for c in proyecto.doble.check_runs
        if c["head_sha"] == proyecto.cabeza and c["name"] == "revision"
    ]
    assert conservado["details_url"].endswith("/actions/runs/4242")


def test_la_orden_no_aplica_la_decision_de_otro_pr(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    verdes(proyecto)
    fichero = tmp_path / "decision.json"
    fichero.write_text(json.dumps(decide(proyecto).as_json()), encoding="utf-8")
    codigo, salida, error = _orden(
        capsys, "99", "--repo", REPO, "--aplicar", str(fichero), "--ejecucion", "1"
    )
    assert (codigo, salida) == (2, "")
    assert "otro PR" in error
    assert fusiones(proyecto.doble) == []


@pytest.mark.parametrize(
    "argv",
    [
        ["0", "--repo", REPO],
        ["1", "--repo", "no-es-un-repo"],
        ["1", "--repo", REPO, "--aplicar", "x.json"],
        ["1", "--repo", REPO, "--ejecucion", "3"],
        ["1", "--repo", REPO, "--aplicar", "x.json", "--ejecucion", "0"],
        ["1", "--repo", REPO, "--aplicar", "no-existe.json", "--ejecucion", "3"],
    ],
)
def test_la_orden_mal_usada_sale_con_2_sin_llamar_a_github(
    doble_github: FakeGitHub, capsys: pytest.CaptureFixture[str], argv: list[str]
) -> None:
    codigo, salida, _ = _orden(capsys, *argv)
    assert (codigo, salida) == (2, "")
    assert doble_github.calls == []


def test_un_error_inesperado_sale_con_2(
    proyecto: Proyecto,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def revienta(*_: Any, **__: Any) -> Any:
        raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr(pr_merge, "decide", revienta)
    codigo, salida, error = _orden(capsys, str(proyecto.pr), "--repo", REPO)
    assert (codigo, salida) == (2, "")
    assert "error inesperado: RecursionError" in error


def test_el_cliente_de_la_app_solo_puede_fusionar_y_actualizar_con_sus_guardas() -> (
    None
):
    cliente = pr_merge.writer()
    with pytest.raises(ForbiddenRequest):
        cliente.put(f"repos/{REPO}/pulls/2/merge", {"merge_method": "merge"})
    with pytest.raises(ForbiddenRequest):
        cliente.put(f"repos/{REPO}/pulls/2/update-branch", {})


# ── Huecos que encontraron las versiones incorrectas ────────────────────────


def test_no_se_conserva_en_una_cabeza_que_ya_cambio(proyecto: Proyecto) -> None:
    _actualizada(proyecto)
    decision = decide(proyecto)
    assert decision.kept is not None
    proyecto.cambia({"b.txt": "otra\n"})
    resultado = aplica(proyecto, decision)
    assert resultado.reason == "cabeza-cambiada"
    assert proyecto.doble.calls_to("POST", rf"repos/{REPO}/check-runs") == []


def test_la_cabeza_que_cambia_justo_antes_del_put_no_se_fusiona(
    proyecto: Proyecto,
) -> None:
    """Entre la relectura de apply y la de pr_policy.decide: ni PUT con la vieja."""
    verdes(proyecto)
    decision = decide(proyecto)
    lecturas = 0

    def mover(llamada: Call) -> None:
        nonlocal lecturas
        if llamada.method == "GET" and llamada.path == f"repos/{REPO}/pulls/2":
            lecturas += 1
            if lecturas == 2:
                proyecto.doble.before = None
                proyecto.cambia({"b.txt": "otra\n"})

    proyecto.doble.before = mover
    resultado = aplica(proyecto, decision)
    assert (resultado.result, resultado.reason) == ("nada", "cabeza-cambiada")
    assert fusiones(proyecto.doble) == []


def test_una_accion_desconocida_no_se_acepta_ni_con_un_motivo_valido(
    proyecto: Proyecto,
) -> None:
    verdes(proyecto, CodeQL=None)
    datos = decide(proyecto).as_json() | {"accion": "borrar", "sha": proyecto.cabeza}
    with pytest.raises(pr_merge.MergeError):
        pr_merge.checked(datos)


# ── Hallazgos de /code-review ───────────────────────────────────────────────


@pytest.mark.parametrize("ramal", ["fusionar", "actualizar"])
def test_un_necesita_pedro_puesto_tras_decidir_para_la_escritura(
    proyecto: Proyecto, ramal: str
) -> None:
    verdes(proyecto)
    if ramal == "actualizar":
        proyecto.avanza_main()
    decision = decide(proyecto)
    assert decision.action == ramal
    proyecto.doble.issues[1]["labels"].append({"name": "necesita-pedro"})
    resultado = aplica(proyecto, decision)
    assert (resultado.result, resultado.reason) == ("nada", "necesita-pedro")
    assert fusiones(proyecto.doble) == [] and actualizaciones(proyecto.doble) == []


def test_un_pr_cerrado_al_actualizar_no_es_un_error(proyecto: Proyecto) -> None:
    verdes(proyecto)
    proyecto.avanza_main()
    decision = decide(proyecto)

    def cerrar(llamada: Call) -> None:
        if llamada.method == "PUT":
            proyecto.doble.before = None
            proyecto.pull["state"] = "closed"

    proyecto.doble.before = cerrar
    resultado = aplica(proyecto, decision)
    assert (resultado.result, resultado.reason) == ("nada", "pr-cerrado")


def test_un_check_en_rojo_no_se_esconde_tras_la_espera(proyecto: Proyecto) -> None:
    verdes(proyecto, ci="failure", CodeQL=None)
    assert decide(proyecto).reason == "checks-en-rojo"


@pytest.mark.parametrize("conclusion", ["cancelled", "timed_out", "neutral"])
def test_un_revision_que_no_es_failure_no_son_cambios_pedidos(
    proyecto: Proyecto, conclusion: str
) -> None:
    verdes(proyecto, revision=conclusion)
    decision = decide(proyecto)
    assert decision.reason == "revision-fallida"
    assert dict(decision.checks)["revision"] == "rojo"


def test_revision_en_failure_son_cambios_pedidos(proyecto: Proyecto) -> None:
    verdes(proyecto, revision="failure", ci="failure")
    decision = decide(proyecto)
    assert decision.reason == "corregir-pendiente"
    assert dict(decision.checks)["revision"] == "cambios"


def test_el_aviso_llega_aunque_falle_la_asignacion(proyecto: Proyecto) -> None:
    verdes(proyecto)
    proyecto.avanza_main()
    proyecto.doble.update_refusal = "workflow"
    proyecto.doble.ignore_assignees = True
    with pytest.raises(pr_policy.PolicyError):
        aplica(proyecto, decide(proyecto))
    (aviso,) = proyecto.doble.comments[2]
    assert pr_merge.MANUAL_UPDATE in aviso["body"]


def test_una_tarea_que_la_marca_no_relee_no_se_acepta(proyecto: Proyecto) -> None:
    verdes(proyecto)
    datos = decide(proyecto).as_json() | {"tarea": "T-010"}
    with pytest.raises(pr_merge.MergeError):
        pr_merge.checked(datos)


# ── El PR de cierre tras un «Update branch» (T-19, P15) ─────────────────────


@pytest.mark.parametrize("conclusion", ["success", "neutral"])
def test_el_pr_de_cierre_recibe_su_veredicto_conservado_y_no_se_fusiona(
    tmp_path: Path, doble_github: FakeGitHub, conclusion: str
) -> None:
    """Sin cambio propio, revisar no abre sesión: sin esto, el ruleset estricto
    retendría el PR de cierre para siempre. ``neutral`` es «cambios» en él (R-37)."""
    p = Proyecto(tmp_path / "cierre", doble_github, rama="chore/h1-cierre")
    doble_github.issues[1]["body"] = CUERPO_SEGUIMIENTO
    revisada = _actualizada(p)
    [revision] = [c for c in doble_github.check_runs if c["name"] == "revision"]
    revision["conclusion"] = conclusion
    decision = decide(p)
    assert (decision.action, decision.reason) == ("nada", "pr-de-cierre")
    assert decision.kept == Kept(revisada, conclusion)
    # Como en el workflow: la decisión pasa por su JSON entre decidir y escribir
    # (en la prueba real de T-19, «la decisión no es válida: tarea»).
    vuelta = pr_merge.checked(json.loads(json.dumps(decision.as_json())))
    assert vuelta == decision
    resultado = aplica(p, vuelta)
    assert (resultado.result, resultado.kept) == ("nada", True)
    (nuevo,) = [
        c
        for c in doble_github.check_runs
        if c["name"] == "revision" and c["head_sha"] == p.cabeza
    ]
    assert nuevo["conclusion"] == conclusion
    assert fusiones(doble_github) == [] and actualizaciones(doble_github) == []


def test_el_pr_de_cierre_con_un_cambio_propio_no_conserva(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    p = Proyecto(tmp_path / "cierre", doble_github, rama="chore/h1-cierre")
    doble_github.issues[1]["body"] = CUERPO_SEGUIMIENTO
    revisa(p, p.cabeza)
    p.cambia({"b.txt": "otra\n"})
    decision = decide(p)
    assert (decision.reason, decision.kept) == ("pr-de-cierre", None)


# ── Un check obligatorio ausente (#193) ─────────────────────────────────────


def sin(p: Proyecto, *ausentes: str, minuto: int = 0, **conclusiones: Any) -> None:
    """Los checks de la cabeza, empezados a las 10:``minuto``, menos ``ausentes``."""
    for nombre, app in ORIGEN.items():
        if nombre not in ausentes:
            p.doble.add_check(
                nombre,
                conclusiones.get(nombre, "success"),
                sha=p.cabeza,
                app=app,
                started_at=hora(minuto),
            )


def decide_a(p: Proyecto, minuto: int, segundo: int = 0) -> Decision:
    """La fusión a las 10:``minuto``:``segundo`` del día de ``hora``."""
    ahora = datetime.fromisoformat(hora(minuto, segundo).replace("Z", "+00:00"))
    return pr_merge.decide(p.raiz, REPO, p.pr, client=lector(p), now=ahora)


def ida_y_vuelta(decision: Decision) -> Decision:
    """Como en el workflow: la decisión pasa por su JSON entre decidir y escribir."""
    return pr_merge.checked(json.loads(json.dumps(decision.as_json())))


def relanzamientos(doble: FakeGitHub) -> list[Call]:
    return doble.calls_to("PATCH", r"repos/.+/git/refs/heads/.+")


@pytest.mark.parametrize(
    ("minuto", "segundo", "accion", "motivo"),
    [
        (19, 59, "nada", "esperando"),
        (20, 0, "nada", "esperando"),
        (20, 1, "relanzar", "check-ausente"),
    ],
)
def test_el_check_ausente_cuenta_desde_mas_de_20_min_tras_el_push(
    proyecto: Proyecto, minuto: int, segundo: int, accion: str, motivo: str
) -> None:
    sin(proyecto, "CodeQL")
    decision = decide_a(proyecto, minuto, segundo)
    assert (decision.action, decision.reason) == (accion, motivo)
    assert dict(decision.checks)["CodeQL"] == "falta"


def test_el_push_es_el_check_que_empezo_antes(proyecto: Proyecto) -> None:
    sin(proyecto, "CodeQL", "politica", minuto=15)
    proyecto.doble.add_check(
        "politica", "success", sha=proyecto.cabeza, app=LA_APP, started_at=hora(1)
    )
    decision = decide_a(proyecto, 22)
    assert (decision.action, decision.absent, decision.minutes) == (
        "relanzar",
        ("CodeQL",),
        21,
    )
    vuelta = ida_y_vuelta(decision)
    assert (vuelta.action, vuelta.absent, vuelta.minutes) == (
        "relanzar",
        ("CodeQL",),
        21,
    )


@pytest.mark.parametrize("conclusion", ["failure", "neutral", "cancelled", None])
def test_un_check_en_rojo_o_en_marcha_no_es_ausente(
    proyecto: Proyecto, conclusion: str | None
) -> None:
    sin(proyecto, "ci", CodeQL=conclusion)
    decision = decide_a(proyecto, 50)
    assert decision.action == "nada"
    assert decision.reason == ("esperando" if conclusion is None else "checks-en-rojo")


def test_sin_revision_no_es_un_check_ausente(proyecto: Proyecto) -> None:
    """revision ausente sigue la política de T-16: el repaso relanza revisar."""
    sin(proyecto, "revision", "CodeQL")
    decision = decide_a(proyecto, 50)
    assert (decision.action, decision.reason) == ("nada", "esperando")


def test_sin_fechas_de_los_checks_espera(proyecto: Proyecto) -> None:
    verdes(proyecto, CodeQL=None)
    assert decide_a(proyecto, 59).reason == "esperando"


def test_relanzar_sube_un_commit_vacio_una_sola_vez(proyecto: Proyecto) -> None:
    sin(proyecto, "CodeQL")
    vieja = proyecto.cabeza
    decision = ida_y_vuelta(decide_a(proyecto, 30))
    resultado = aplica(proyecto, decision)
    assert (resultado.result, resultado.reason) == ("relanzado", "check-ausente")
    ((nueva, commit),) = proyecto.doble.git_commits.items()
    arbol = git(proyecto.raiz, "rev-parse", f"{vieja}^{{tree}}").strip()
    assert commit["tree"] == arbol and commit["parents"] == [vieja]
    assert not ac.has_closing_keyword(commit["message"])
    (movida,) = relanzamientos(proyecto.doble)
    assert movida.path.endswith(f"git/refs/heads/{proyecto.rama}")
    assert movida.body == {"sha": nueva, "force": False}
    assert proyecto.pull["head"]["sha"] == nueva
    (registro,) = proyecto.doble.comments[proyecto.pr]
    assert "`CodeQL`" in registro["body"] and vieja in registro["body"]
    # Otra vez la misma decisión (el repaso y el despertar a la vez): nada.
    otra = aplica(proyecto, decision)
    assert (otra.result, otra.reason) == ("nada", "cabeza-cambiada")
    assert len(proyecto.doble.git_commits) == 1
    assert len(relanzamientos(proyecto.doble)) == 1
    assert len(proyecto.doble.comments[proyecto.pr]) == 1


def registro(p: Proyecto, desde: str, escalado: int = 0) -> None:
    """El registro de un relanzamiento desde ``desde``, como lo deja la App."""
    marca = ac.Mark(
        "fusion", 1, "T-05", "fusion", 1, 999, pr_merge.relaunch_digest(desde, escalado)
    )
    p.doble.add_comment(p.pr, f"{marca.text}\nRelanzado.", APP_BOT)


def test_cortado_antes_de_mover_la_rama_relanza_sin_otro_registro(
    proyecto: Proyecto,
) -> None:
    sin(proyecto, "CodeQL")
    registro(proyecto, proyecto.cabeza)  # el job anterior se cortó aquí
    decision = decide_a(proyecto, 30)
    assert decision.action == "relanzar"
    assert aplica(proyecto, decision).result == "relanzado"
    assert len(proyecto.doble.comments[proyecto.pr]) == 1
    assert len(relanzamientos(proyecto.doble)) == 1


def test_si_github_no_deja_mover_la_rama_escala(proyecto: Proyecto) -> None:
    """Hallazgo de /code-review: sin esto, relanzaría para siempre sin avisar."""
    sin(proyecto, "CodeQL")
    vieja = proyecto.cabeza
    decision = decide_a(proyecto, 30)
    rama = proyecto.pull["head"]["ref"]
    proyecto.pull["head"]["ref"] = "otra/rama"  # el PATCH da 422; la cabeza, igual
    resultado = aplica(proyecto, decision)
    proyecto.pull["head"]["ref"] = rama
    assert (resultado.result, resultado.reason) == ("escalado", "check-ausente")
    assert proyecto.pull["head"]["sha"] == vieja
    assert "necesita-pedro" in {e["name"] for e in proyecto.doble.issues[1]["labels"]}
    (escalado,) = proyecto.doble.comments[1]
    assert "nodejóalaAppmoverlarama" in re.sub(r"\s", "", escalado["body"])


def test_sin_ninguna_ejecucion_cuenta_desde_la_fecha_del_commit(
    proyecto: Proyecto,
) -> None:
    """Hallazgo de /code-review: en el commit vacío, solo con la revision
    conservada (sin ejecución), los 20 min salen de la fecha de su commit."""
    revisa(proyecto, proyecto.cabeza)
    vieja = proyecto.cabeza
    nueva = proyecto.vacio(hora(31))
    fecha = git(proyecto.raiz, "show", "-s", "--format=%cI", nueva).strip()
    ahora = datetime.fromisoformat(fecha) + timedelta(minutes=21)

    def a_las(momento: datetime) -> Decision:
        return pr_merge.decide(
            proyecto.raiz, REPO, proyecto.pr, client=lector(proyecto), now=momento
        )

    assert a_las(ahora - timedelta(minutes=2)).reason == "esperando"
    decision = a_las(ahora)
    # Todos los obligatorios menos revision, calculados (los pone T-10).
    otros = {c["context"] for c in AUTOMATIC_CHECKS} - {"revision"}
    assert (decision.action, set(decision.absent), decision.minutes) == (
        "relanzar",
        otros,
        21,
    )
    assert decision.kept == Kept(vieja, "success")
    registro(proyecto, vieja)
    assert a_las(ahora).action == "escalar"


def test_si_sigue_faltando_en_el_commit_vacio_escala(proyecto: Proyecto) -> None:
    sin(proyecto, "CodeQL")
    vieja = proyecto.cabeza
    assert aplica(proyecto, decide_a(proyecto, 30)).result == "relanzado"
    nueva = proyecto.vacio(hora(31))  # el commit vacío, de verdad en git
    sin(proyecto, "CodeQL", minuto=31)
    assert decide_a(proyecto, 51).reason == "esperando"
    decision = ida_y_vuelta(decide_a(proyecto, 52))
    assert (decision.action, decision.reason, decision.sha) == (
        "escalar",
        "check-ausente",
        nueva,
    )
    assert aplica(proyecto, decision).result == "escalado"
    assert "necesita-pedro" in {e["name"] for e in proyecto.doble.issues[1]["labels"]}
    (escalado,) = proyecto.doble.comments[1]
    assert ac.read_mark(escalado["body"]) is not None
    assert "check-ausente" in escalado["body"] and "`CodeQL`" in escalado["body"]
    texto = re.sub(r"\s", "", escalado["body"])  # el texto va cortado
    assert nueva in texto and vieja in texto
    # Con otro escalado en vigor (Pedro respondió), cabe otro relanzamiento.
    lector_ = lector(proyecto)
    assert pr_merge.relaunched_head(lector_, REPO, proyecto.raiz, proyecto.pr, nueva, 0)
    assert not pr_merge.relaunched_head(
        lector_, REPO, proyecto.raiz, proyecto.pr, nueva, 12345
    )


def test_un_commit_propio_no_es_un_relanzamiento(proyecto: Proyecto) -> None:
    """Solo el commit vacío sobre una cabeza relanzada cuenta (otro árbol no)."""
    sin(proyecto, "CodeQL")
    aplica(proyecto, decide_a(proyecto, 30))
    proyecto.cambia({"b.txt": "otra\n"}, hora(31))
    sin(proyecto, "CodeQL", minuto=31)
    assert decide_a(proyecto, 52).action == "relanzar"


def test_el_commit_vacio_conserva_revision_y_politica(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    """El diff propio no cambia: el veredicto y el aprobado-pedro siguen."""
    p = Proyecto(
        tmp_path / "critico",
        doble_github,
        tareas=TAREAS.replace('titulo: "Publicador"', CRITICA),
    )
    p.aprueba(hora(10))
    revisa(p, p.cabeza)
    revisada = p.cabeza
    nueva = p.vacio(hora(31))
    assert pr_merge.kept_verdict(lector(p), REPO, p.raiz, p.pr, p.main, nueva) == Kept(
        revisada, "success"
    )
    assert p.decide().action == pr_policy.PASS


def test_checked_no_admite_un_relanzar_sin_ausentes(proyecto: Proyecto) -> None:
    sin(proyecto, "CodeQL")
    datos = decide_a(proyecto, 30).as_json()
    for cambio in ({"ausentes": []}, {"ausentes": ["revision"]}, {"minutos": 20 - 1}):
        with pytest.raises(pr_merge.MergeError):
            pr_merge.checked({**datos, **cambio})
    lista = {**datos, "accion": "fusionar", "motivo": "lista"}
    with pytest.raises(pr_merge.MergeError):
        pr_merge.checked(lista)


def test_la_cli_nunca_fuerza_una_rama(proyecto: Proyecto) -> None:
    cliente = escritor(proyecto)
    ruta = f"repos/{REPO}/git/refs/heads/{proyecto.rama}"
    for cuerpo in ({"sha": "a" * 40, "force": True}, {"sha": "a" * 40, "force": 1}):
        with pytest.raises(ForbiddenRequest):
            cliente.patch(ruta, cuerpo)
    assert relanzamientos(proyecto.doble) == []
