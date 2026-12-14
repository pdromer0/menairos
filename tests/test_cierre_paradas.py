"""Tests de ``menairos cierre`` (T-25): cuándo para y qué no llega a escribir.

La mayoría comprueba dos cosas: el motivo exacto (su código) y que no se escribió
nada en GitHub ni en git. git es de verdad y GitHub es el doble.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from ayuda_cierre import (
    BACKLOG,
    INFORME,
    METODO,
    OJO,
    RAMA,
    REPO,
    T01,
    T02,
    VEREDICTOS,
    Escenario,
    crear,
)
from ayuda_sincronizar import git
from doble_github import IMPOSTOR_BOT, user

from menairos import cli, milestone_closing
from menairos.github import GitHub, Request, Response, TimedOut
from menairos.milestone_closing import Closing, close_milestone
from menairos.spec_validation import UsageError

OTRO_SHA = "c" * 40


def _pasos(cierre: Closing) -> dict[str, str]:
    return {paso["paso"]: paso["estado"] for paso in cierre.steps}


def _codigos(cierre: Closing) -> list[str]:
    return [error["codigo"] for error in cierre.errors]


def _para_sin_escribir(e: Escenario, codigo: str) -> str:
    """Para con ese código, sin escribir en GitHub ni en git; da el mensaje."""
    estado = git(e.raiz, "status", "--porcelain")
    punta = git(e.raiz, "rev-parse", "HEAD")
    cierre = e.cierra()
    assert codigo in _codigos(cierre), cierre.errors
    assert not cierre.ok
    assert e.escrituras() == []
    assert all("fetch" in orden for orden in e.sistema.escriben())
    assert git(e.raiz, "status", "--porcelain") == estado
    assert git(e.raiz, "rev-parse", "HEAD") == punta
    return cierre.errors[0]["mensaje"]


def _a_main(e: Escenario) -> None:
    """Pone la copia en ``main``, al día."""
    git(e.raiz, "fetch", "-q", "origin", "main")
    git(e.raiz, "switch", "-q", "-C", "main", "FETCH_HEAD")


# ── El informe ──────────────────────────────────────────────────────────────


def test_un_veredicto_mal_escrito_para_con_su_linea(tmp_path: Path) -> None:
    e = crear(tmp_path, veredictos=VEREDICTOS | {"T-01-D1": "aceptado"})
    lineas = (e.raiz / INFORME).read_text("utf-8").split("\n")
    mensaje = _para_sin_escribir(e, "C02")
    assert mensaje.startswith(f"línea {lineas.index('Veredicto: aceptado') + 1}: ")


def test_un_informe_sin_marcar_para_y_dice_todo_lo_que_falta(tmp_path: Path) -> None:
    e = crear(tmp_path, marcar=False)
    _para_sin_escribir(e, "C01")
    assert _codigos(e.cierra()) == ["C01", "C02", "C02", "C02", "C02", "C03"]


def test_una_automatica_que_no_pasa_para_el_cierre(tmp_path: Path) -> None:
    assert "una ✅ que no pasa" in _para_sin_escribir(crear(tmp_path, roja=True), "C03")


def test_sin_informe_en_el_commit_para_aunque_este_en_el_disco(tmp_path: Path) -> None:
    e = crear(tmp_path)
    git(e.raiz, "rm", "-q", "--cached", INFORME)
    git(e.raiz, "commit", "-qm", "sin informe")
    git(e.raiz, "push", "-q", "origin", "HEAD")
    _para_sin_escribir(e, "sin-informe")


def test_unas_marcas_sin_commit_paran_por_eso_y_no_por_incompleto(
    tmp_path: Path,
) -> None:
    e = crear(tmp_path, marcar=False)
    e.marca({"\nVersión: pendiente\n": "\nVersión: 0.1.0\n"})
    assert "haz su commit y su push" in _para_sin_escribir(e, "informe-distinto")


def test_decisiones_invalidas_en_el_commit_paran(tmp_path: Path) -> None:
    e = crear(tmp_path)
    (e.raiz / T02).write_text("tarea: T-02\n", "utf-8")
    e.sube()
    _para_sin_escribir(e, "D01")


# ── B1: nada que Pedro no haya visto en el PR ───────────────────────────────


def test_un_commit_local_que_no_esta_en_el_pr_para(tmp_path: Path) -> None:
    e = crear(tmp_path)
    (e.raiz / "colado.py").write_text("x = 1\n", "utf-8")
    git(e.raiz, "add", "-A")
    git(e.raiz, "commit", "-qm", "algo que Pedro no ha visto")
    mensaje = _para_sin_escribir(e, "commits-sin-subir")
    assert "algo que Pedro no ha visto" in mensaje


def test_el_commit_del_cierre_con_otro_detras_para(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.sistema.corta = {"push": "antes"}
    assert not e.cierra().ok
    escritas = e.escrituras()
    (e.raiz / "colado.py").write_text("x = 1\n", "utf-8")
    git(e.raiz, "add", "-A")
    git(e.raiz, "commit", "-qm", "otro")
    assert _codigos(e.cierra()) == ["commits-sin-subir"]
    assert e.escrituras() == escritas


@pytest.mark.parametrize("fichero", [T01, "colado.py"], ids=["mismo-yaml", "otro"])
def test_un_commit_del_cierre_con_algo_mas_dentro_para(
    tmp_path: Path, fichero: str
) -> None:
    """Los mismos ficheros no bastan: el contenido tiene que ser el calculado."""
    e = crear(tmp_path)
    e.sistema.corta = {"push": "antes"}
    assert not e.cierra().ok
    escritas = e.escrituras()
    ruta = e.raiz / fichero
    antes = ruta.read_text("utf-8") if ruta.exists() else ""
    ruta.write_text(antes + "# Un cambio más.\n", "utf-8")
    git(e.raiz, "add", "-A")
    git(e.raiz, "commit", "-q", "--amend", "--no-edit")
    assert _codigos(e.cierra()) == ["commits-sin-subir"]
    assert e.escrituras() == escritas


def test_un_yaml_con_otro_cambio_en_el_disco_para(tmp_path: Path) -> None:
    e = crear(tmp_path)
    ruta = e.raiz / T01
    ruta.write_text(ruta.read_text("utf-8") + "# Otro cambio.\n", "utf-8")
    assert T01 in _para_sin_escribir(e, "fichero-distinto")


def test_un_fichero_ajeno_sin_commit_para(tmp_path: Path) -> None:
    e = crear(tmp_path)
    (e.raiz / "con ñ y espacio.txt").write_text("x", "utf-8")
    assert "con ñ y espacio.txt" in _para_sin_escribir(e, "arbol-sucio")


# ── La copia y la rama ──────────────────────────────────────────────────────


def test_hay_que_estar_en_la_rama_del_cierre(tmp_path: Path) -> None:
    e = crear(tmp_path)
    git(e.raiz, "switch", "-q", "--detach")
    assert "sin rama" in _para_sin_escribir(e, "otra-rama")
    git(e.raiz, "switch", "-q", "-c", "feat/otra")
    assert "«feat/otra»" in _para_sin_escribir(e, "otra-rama")


def test_una_rama_por_detras_del_pr_para(tmp_path: Path) -> None:
    e = crear(tmp_path)
    git(e.raiz, "commit", "-q", "--allow-empty", "-m", "nuevo")
    git(e.raiz, "push", "-q", "origin", "HEAD")
    git(e.raiz, "reset", "-q", "--hard", "HEAD~1")
    _para_sin_escribir(e, "rama-distinta")
    git(e.raiz, "commit", "-q", "--allow-empty", "-m", "divergente")
    _para_sin_escribir(e, "rama-distinta")


def test_si_esta_copia_no_tiene_la_cabeza_del_pr_lo_dice(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.doble.heads = lambda rama: OTRO_SHA
    assert "git pull --ff-only" in _para_sin_escribir(e, "rama-antigua")


@pytest.mark.parametrize("cual", ["url", "url_push"])
def test_un_origin_que_no_es_del_proyecto_para(tmp_path: Path, cual: str) -> None:
    e = crear(tmp_path)
    setattr(e.sistema, cual, "https://secreto@github.com/otra/cosa.git")
    assert "secreto" not in _para_sin_escribir(e, "origin")


def test_con_el_pr_fusionado_origin_se_mira_antes_del_fetch(tmp_path: Path) -> None:
    """El fetch usa la sesión de gh, que no da nada a otro usuario."""
    e = crear(tmp_path)
    e.fusiona()
    _a_main(e)
    e.sistema.git.clear()
    e.sistema.url = f"https://otra-persona@github.com/{REPO}.git"
    cierre = e.cierra()
    assert _codigos(cierre) == ["origin"]
    assert "git remote set-url origin" in cierre.errors[0]["mensaje"]
    assert e.sistema.escriben() == [] and e.escrituras() == []


def test_otro_repo_en_el_commit_para(tmp_path: Path) -> None:
    e = crear(tmp_path)
    ruta = e.raiz / "menairos.toml"
    bueno = ruta.read_text("utf-8")
    ruta.write_text(bueno.replace(f'"{REPO}"', '"otra/cosa"'), "utf-8")
    e.sube()
    ruta.write_text(bueno, "utf-8")
    _para_sin_escribir(e, "otro-repo")


def test_una_copia_que_convierte_los_saltos_de_linea_tambien_cierra(
    tmp_path: Path,
) -> None:
    """Con autocrlf, el disco va en CRLF y los commits en LF."""
    e = crear(tmp_path)
    git(e.raiz, "config", "core.autocrlf", "true")
    for ruta in (e.raiz / "docs").rglob("*.*"):
        ruta.unlink()
    git(e.raiz, "checkout", "-q", "--", ".")
    assert b"\r\n" in (e.raiz / T01).read_bytes()
    e.sistema.corta = {"push": "antes"}
    assert _codigos(e.cierra()) == ["push"]
    cierre = e.cierra()
    assert cierre.ok, cierre.errors
    assert "\r" not in e.en_main(T01)


def test_la_raiz_tiene_que_ser_la_del_repositorio(tmp_path: Path) -> None:
    e = crear(tmp_path)
    cliente = GitHub(e.doble, read_only=True)
    dentro = e.raiz / "dentro"
    dentro.mkdir()
    (dentro / "menairos.toml").write_bytes((e.raiz / "menairos.toml").read_bytes())
    with pytest.raises(UsageError, match="no es la raíz"):
        close_milestone(dentro, 1, dry_run=True, client=cliente, system=e.sistema)
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    (fuera / "menairos.toml").write_bytes((e.raiz / "menairos.toml").read_bytes())
    with pytest.raises(UsageError, match="no es un repositorio git"):
        close_milestone(fuera, 1, dry_run=True, client=cliente, system=e.sistema)


# ── El PR ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "datos",
    [
        {"author": user("otra-persona")},
        {"author": None},
        {"author": IMPOSTOR_BOT},
        {"head_repo": "ejemplo/otro"},
        {"base": "desarrollo"},
    ],
    ids=["ajeno", "sin-autor", "bot-con-otro-id", "otro-repo", "otra-base"],
)
def test_un_pr_que_no_es_el_del_cierre_no_cuenta(
    tmp_path: Path, datos: dict[str, Any]
) -> None:
    e = crear(tmp_path)
    del e.doble.pulls[e.pr]
    e.doble.add_pull(RAMA, **datos)
    assert "no existe" in _para_sin_escribir(e, "sin-pr")


def test_un_pr_cerrado_sin_fusionar_o_en_borrador_para(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.doble.pulls[e.pr]["draft"] = True
    _para_sin_escribir(e, "pr-borrador")
    e.doble.pulls[e.pr] |= {"draft": False, "state": "closed"}
    assert "cerrado sin fusionar" in _para_sin_escribir(e, "sin-pr")


def test_uno_abierto_y_otro_fusionado_para(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.doble.add_pull(RAMA, merged=True)
    _para_sin_escribir(e, "pr-ambiguo")


def test_un_pr_por_detras_de_main_para_antes_de_escribir(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.doble.behind_by = 1
    _para_sin_escribir(e, "rama-por-detras")


# ── Los checks ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize("final", ["failure", "cancelled", "skipped", "neutral"])
def test_un_ci_que_no_acaba_en_success_para_antes_de_escribir(
    tmp_path: Path, final: str
) -> None:
    e = crear(tmp_path)
    e.doble.add_check(conclusion=final)
    assert f"acabó en «{final}»" in _para_sin_escribir(e, "ci-rojo")


def test_el_ci_se_exige_aunque_el_ruleset_no_lo_pida(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.doble.required_checks = []
    e.doble.add_check(conclusion="failure")
    _para_sin_escribir(e, "ci-rojo")


def test_otro_check_exigido_en_rojo_para_y_en_neutral_o_skipped_vale(
    tmp_path: Path,
) -> None:
    """En el camino del H0 (sin «politica» en el ruleset, T-19)."""
    e = crear(tmp_path)
    e.doble.required_checks = ["ci", "revision", "CodeQL"]
    e.doble.add_check("revision", "failure")
    assert "«revision»" in _para_sin_escribir(e, "ci-rojo")
    e.doble.add_check("revision", "neutral")
    e.doble.add_check("CodeQL", "skipped")
    assert e.cierra().ok


def test_un_check_exigido_puede_ser_un_commit_status(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.doble.required_checks = ["ci", "externo"]
    estado = {"sha": "*", "context": "externo", "state": "failure"}
    e.doble.statuses.append(estado)
    assert "«externo» ha fallado" in _para_sin_escribir(e, "ci-rojo")
    estado["state"] = "success"
    assert e.cierra().ok


@pytest.mark.parametrize(
    "final",
    ["failure", "cancelled", "timed_out", "action_required", "stale"],
)
def test_un_check_que_el_ruleset_no_exige_tambien_para_en_rojo(
    tmp_path: Path, final: str
) -> None:
    """P14: el #51 se fusionó con CodeQL en rojo, porque solo se exige ``ci``."""
    e = crear(tmp_path)
    e.doble.add_check("CodeQL", final)
    mensaje = _para_sin_escribir(e, "ci-rojo")
    assert f"«CodeQL» acabó en «{final}»" in mensaje
    for vale in ("skipped", "neutral", "success"):
        e.doble.add_check("CodeQL", vale)
        assert e.cierra(seco=True).ok
    assert e.cierra().ok


@pytest.mark.parametrize("final", ["failure", "error"])
def test_un_estado_que_el_ruleset_no_exige_tambien_para_en_rojo(
    tmp_path: Path, final: str
) -> None:
    e = crear(tmp_path)
    estado = {"sha": "*", "context": "externo", "state": final}
    e.doble.statuses.append(estado)
    assert "«externo» ha fallado" in _para_sin_escribir(e, "ci-rojo")
    estado["state"] = "success"
    assert e.cierra().ok


@pytest.mark.parametrize("clase", ["check", "estado"])
def test_lo_no_exigido_que_sigue_en_marcha_se_espera_20_minutos(
    tmp_path: Path, clase: str
) -> None:
    e = crear(tmp_path)
    estado = {"sha": "*", "context": "lento", "state": "pending"}
    if clase == "check":
        e.doble.add_check("lento", None)
    else:
        e.doble.statuses.append(estado)
    cierre = e.cierra()
    assert _codigos(cierre) == ["ci-en-marcha"]
    assert "sin terminar: «lento»" in cierre.errors[0]["mensaje"]
    assert sum(e.doble.sleeps) == 1200
    assert e.doble.calls_to("PUT", ".*/merge") == []
    estado["state"] = "success"
    e.doble.add_check("lento")
    assert e.cierra().ok


def test_lo_no_exigido_que_acaba_en_rojo_durante_la_espera_para(
    tmp_path: Path,
) -> None:
    """``ci`` ya está en verde: sin P14 no se habría esperado a ``CodeQL``."""
    e = crear(tmp_path)
    e.doble.add_check("CodeQL", None)

    def espera(segundos: float) -> None:
        e.doble.sleeps.append(segundos)
        if len(e.doble.sleeps) == 2:
            e.doble.add_check("CodeQL", "failure")

    cliente = GitHub(e.doble, sleep=espera, allow_merge=True)
    cierre = close_milestone(e.raiz, 1, client=cliente, system=e.sistema)
    assert _codigos(cierre) == ["ci-rojo"]
    assert e.doble.sleeps == [20.0, 20.0]
    assert e.doble.calls_to("PUT", ".*/merge") == []


@pytest.mark.parametrize("clase", ["check", "estado"])
def test_un_rojo_de_la_segunda_pagina_tambien_para(tmp_path: Path, clase: str) -> None:
    """GitHub da 100 por página como máximo; el rojo es el 101 o posterior."""
    e = crear(tmp_path)
    for n in range(100):
        if clase == "check":
            e.doble.add_check(f"check {n}")
        else:
            estado = {"sha": "*", "context": f"estado {n}", "state": "success"}
            e.doble.statuses.append(estado)
    if clase == "check":
        e.doble.add_check("último", "failure")
    else:
        rojo = {"sha": "*", "context": "último", "state": "failure"}
        e.doble.statuses.append(rojo)
    assert "«último»" in _para_sin_escribir(e, "ci-rojo")


def test_una_lista_de_checks_incompleta_no_es_un_verde(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    e = crear(tmp_path)
    original = e.doble.send

    def send(request: Request, timeout: float) -> Response:
        respuesta = original(request, timeout)
        if "/check-runs" in request.path:
            respuesta.data["total_count"] += 1
        return respuesta

    monkeypatch.setattr(e.doble, "send", send)
    cierre = e.cierra()
    assert _codigos(cierre) == ["ci-en-marcha"]
    assert "no ha dado todos los checks" in cierre.errors[0]["mensaje"]
    assert e.doble.calls_to("PUT", ".*/merge") == []


def test_el_verde_del_commit_anterior_no_vale_para_el_del_cierre(
    tmp_path: Path,
) -> None:
    """Los checks son del SHA que se fusiona: el suyo acaba en rojo y no se fusiona."""
    e = crear(tmp_path)
    anterior = git(e.raiz, "rev-parse", "HEAD")
    e.doble.check_runs.clear()
    e.doble.add_check(sha=anterior)

    def espera(segundos: float) -> None:
        e.doble.sleeps.append(segundos)
        if len(e.doble.sleeps) == 2:
            e.doble.add_check(conclusion="failure", sha=e.cabeza(RAMA) or "")

    cliente = GitHub(e.doble, sleep=espera, allow_merge=True)
    cierre = close_milestone(e.raiz, 1, client=cliente, system=e.sistema)
    assert _codigos(cierre) == ["ci-rojo"]
    assert e.doble.sleeps == [20.0, 20.0]
    assert e.doble.calls_to("PUT", ".*/merge") == []


def test_un_ci_que_no_termina_se_espera_20_minutos_y_no_es_un_fallo(
    tmp_path: Path,
) -> None:
    e = crear(tmp_path)
    e.doble.check_runs.clear()
    cierre = e.cierra()
    assert _codigos(cierre) == ["ci-en-marcha"]
    assert "tras 20 minutos" in cierre.errors[0]["mensaje"]
    assert sum(e.doble.sleeps) == 1200 and len(e.doble.sleeps) == 60
    assert e.doble.calls_to("PUT", ".*/merge") == []
    e.doble.add_check()
    assert e.cierra().ok


def test_si_main_avanza_mientras_se_espera_no_se_fusiona(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.doble.check_runs.clear()

    def espera(segundos: float) -> None:
        e.doble.behind_by = 1
        e.doble.add_check()

    cliente = GitHub(e.doble, sleep=espera, allow_merge=True)
    cierre = close_milestone(e.raiz, 1, client=cliente, system=e.sistema)
    assert _codigos(cierre) == ["rama-por-detras"]
    assert e.doble.calls_to("PUT", ".*/merge") == []


def test_si_no_se_pueden_leer_las_reglas_para(tmp_path: Path) -> None:
    """T-19 (P14): sin las reglas no se sabe qué checks exige ni si hace falta la
    aprobación de Pedro. En el H0 era un aviso y se exigía solo «ci»."""
    e = crear(tmp_path)
    ruta = f"repos/{REPO}/rules/branches/main"
    e.doble.fail(403, path=ruta)
    assert "no se sabe qué checks exige" in _para_sin_escribir(e, "reglas-ocultas")


def test_un_limite_de_uso_al_leer_las_reglas_es_un_error(tmp_path: Path) -> None:
    e = crear(tmp_path)
    ruta = f"repos/{REPO}/rules/branches/main"
    e.doble.fail(403, path=ruta, headers={"x-ratelimit-remaining": "0"})
    assert "Límite de uso" in _para_sin_escribir(e, "github")


# ── El commit, el push y la fusión ──────────────────────────────────────────


def _hook(e: Escenario, texto: str) -> None:
    ruta = e.raiz / ".git" / "hooks" / "pre-commit"
    ruta.parent.mkdir(exist_ok=True)
    ruta.write_text(f"#!/bin/sh\n{texto}\n", "utf-8")
    ruta.chmod(0o755)


def test_un_hook_que_rechaza_el_commit_para_sin_push(tmp_path: Path) -> None:
    e = crear(tmp_path)
    _hook(e, "echo no pasa; exit 1")
    cierre = e.cierra()
    assert _codigos(cierre) == ["git"] and "no pasa" in cierre.errors[0]["mensaje"]
    assert _pasos(cierre)["rama"] == "error"
    assert not any("--no-verify" in orden for orden in e.sistema.git)
    assert e.cabeza(RAMA) == git(e.raiz, "rev-parse", "HEAD")
    assert e.doble.calls_to("PUT", ".*/merge") == []


def test_un_hook_que_cambia_el_commit_para_antes_del_push(tmp_path: Path) -> None:
    e = crear(tmp_path)
    subida = e.cabeza(RAMA)
    _hook(e, f"echo '# del hook' >> {T01}; git add {T01}")
    cierre = e.cierra()
    assert _codigos(cierre) == ["commit-distinto"]
    assert e.cabeza(RAMA) == subida
    assert e.doble.calls_to("PUT", ".*/merge") == []
    assert _codigos(e.cierra()) == ["commits-sin-subir"]


def test_un_push_rechazado_no_fusiona_nada(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.sistema.corta = {"push": "antes"}
    cierre = e.cierra()
    assert _codigos(cierre) == ["push"]
    assert _pasos(cierre)["fusion"] == "omitido"
    assert e.doble.calls_to("PUT", ".*/merge") == []


def test_un_fichero_que_no_se_puede_escribir_para(tmp_path: Path) -> None:
    """Sin permisos 0555, que con root no valen: una carpeta ocupa el temporal."""
    e = crear(tmp_path)
    (e.raiz / T01).with_name(".T-01.yaml.menairos").mkdir()
    cierre = e.cierra()
    assert _codigos(cierre) == ["disco"] and T01 in cierre.errors[0]["mensaje"]
    assert e.escrituras() == []


def test_si_la_cabeza_cambia_antes_de_fusionar_github_lo_rechaza(
    tmp_path: Path,
) -> None:
    e = crear(tmp_path)
    ruta = f"repos/{REPO}/pulls/{e.pr}/merge"
    e.doble.fail(409, method="PUT", path=ruta)
    cierre = e.cierra()
    assert "HTTP 409" in cierre.errors[0]["mensaje"]
    assert _pasos(cierre)["etiqueta"] == "omitido"
    assert len(e.doble.calls_to("PUT", ".*/merge")) == 1 and e.doble.tags == {}


def test_una_fusion_sin_respuesta_clara_se_lee_y_no_se_repite(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.doble.fail(502, method="PUT", apply=False)
    cierre = e.cierra()
    assert _codigos(cierre) == ["fusion-dudosa"]
    assert len(e.doble.calls_to("PUT", ".*/merge")) == 1
    assert e.doble.sleeps[-3:] == [1.0, 2.0, 4.0] and e.doble.tags == {}


def _agota(
    e: Escenario, monkeypatch: pytest.MonkeyPatch, metodo: str, *, veces: int
) -> list[Request]:
    """Agota el tiempo de las primeras ``veces`` del método, ya atendidas."""
    original = e.doble.send
    agotadas: list[Request] = []

    def send(request: Request, timeout: float) -> Response:
        respuesta = original(request, timeout)
        if request.method == metodo and len(agotadas) < veces:
            agotadas.append(request)
            raise TimedOut(
                "gh api no respondió.",
                status=None,
                method=request.method,
                path=request.path,
            )
        return respuesta

    monkeypatch.setattr(e.doble, "send", send)
    return agotadas


def test_una_lectura_que_agota_el_tiempo_no_corta_el_cierre(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pasó en la prueba real de T-25: al buscar el PR."""
    e = crear(tmp_path)
    agotadas = _agota(e, monkeypatch, "GET", veces=3)
    cierre = e.cierra()
    assert cierre.ok, cierre.errors
    assert len(agotadas) == 3 and len({r.path for r in agotadas}) == 1
    assert "/rules/branches/main" in agotadas[0].path  # la primera lectura (T-19)
    assert e.doble.sleeps == [1.0, 2.0, 4.0]


def test_una_fusion_que_agota_el_tiempo_se_lee_y_no_se_repite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GitHub la hizo, pero ``gh`` no respondió a tiempo."""
    e = crear(tmp_path)
    agotadas = _agota(e, monkeypatch, "PUT", veces=1)
    cierre = e.cierra()
    assert cierre.ok, cierre.errors
    assert len(agotadas) == len(e.doble.calls_to("PUT", ".*/merge")) == 1
    assert e.doble.sleeps == []
    assert list(e.doble.tags) == ["v0.1.0"]


def _tras_el_put(
    e: Escenario, monkeypatch: pytest.MonkeyPatch, respuesta: Response
) -> None:
    """Después del ``PUT``, leer el PR da siempre ``respuesta``."""
    original = e.doble.send

    def send(request: Request, timeout: float) -> Response:
        fusionado = bool(e.doble.calls_to("PUT", ".*/merge"))
        if fusionado and request.method == "GET" and "/pulls/" in request.path:
            return respuesta
        return original(request, timeout)

    monkeypatch.setattr(e.doble, "send", send)


LIMITE = Response(
    403, {"x-ratelimit-remaining": "0"}, {"message": "API rate limit exceeded"}
)


def test_si_no_se_puede_leer_una_fusion_dudosa_no_dice_que_no_se_hizo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """El error de la lectura no dice nada de la escritura."""
    e = crear(tmp_path)
    e.doble.fail(502, method="PUT", apply=True)
    _tras_el_put(e, monkeypatch, LIMITE)
    cierre = e.cierra()
    assert _codigos(cierre) == ["fusion-dudosa"]
    mensaje = cierre.errors[0]["mensaje"]
    assert "No se sabe si el PR #" in mensaje and "Límite de uso" in mensaje
    assert e.doble.sleeps == []  # un límite de uso no se vuelve a leer
    assert "No se guardó" not in mensaje
    assert len(e.doble.calls_to("PUT", ".*/merge")) == 1 and e.doble.tags == {}


def test_si_github_confirma_la_fusion_y_no_se_puede_leer_lo_dice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    e = crear(tmp_path)
    _tras_el_put(e, monkeypatch, LIMITE)
    cierre = e.cierra()
    sha = git(e.origen, "rev-parse", "main")
    assert _codigos(cierre) == ["fusion-dudosa"]
    mensaje = cierre.errors[0]["mensaje"]
    assert f"respondió que fusionó el PR #{e.pr} en {sha[:7]}" in mensaje
    assert "Límite de uso" in mensaje and "No se guardó" not in mensaje
    assert cierre.pull is not None and cierre.pull["fusionado"] is False

    monkeypatch.undo()
    assert e.cierra().ok
    assert len(e.doble.calls_to("PUT", ".*/merge")) == 1


@pytest.mark.parametrize(
    "mala",
    [
        Response(200, {}, None, ""),
        Response(200, {}, None, "{cortado"),
        Response(404, {}, {"message": "Not Found"}),
    ],
    ids=["vacia", "cortada", "404"],
)
@pytest.mark.parametrize("veces", [1, 4])
def test_una_lectura_mala_tras_fusionar_se_repite_y_si_no_lo_dice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mala: Response, veces: int
) -> None:
    e = crear(tmp_path)
    original = e.doble.send
    malas: list[Request] = []

    def send(request: Request, timeout: float) -> Response:
        respuesta = original(request, timeout)
        fusionado = bool(e.doble.calls_to("PUT", ".*/merge"))
        es_el_pr = request.method == "GET" and "/pulls/" in request.path
        if fusionado and es_el_pr and len(malas) < veces:
            malas.append(request)
            return mala
        return respuesta

    monkeypatch.setattr(e.doble, "send", send)
    cierre = e.cierra()
    assert len(e.doble.calls_to("PUT", ".*/merge")) == 1 and len(malas) == veces
    assert e.doble.sleeps == [1.0, 2.0, 4.0][:veces]
    if veces == 1:
        assert cierre.ok, cierre.errors
    else:
        assert _codigos(cierre) == ["fusion-dudosa"] and e.doble.tags == {}
        assert "respondió que fusionó el PR" in cierre.errors[0]["mensaje"]


def test_si_el_put_no_da_un_commit_valido_se_lee_el_pr(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.doble.fail(200, method="PUT", body={"merged": True, "sha": None}, apply=True)
    cierre = e.cierra()
    assert cierre.ok, cierre.errors
    assert len(e.doble.calls_to("PUT", ".*/merge")) == 1
    assert e.doble.tags["v0.1.0"]["sha"] == git(e.origen, "rev-parse", "main")


def test_si_el_pr_fusionado_no_da_su_commit_se_repite_la_lectura(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    e = crear(tmp_path)
    original = e.doble.send

    def send(request: Request, timeout: float) -> Response:
        respuesta = original(request, timeout)
        if request.method == "GET" and respuesta.status == 200:
            datos = respuesta.data
            if isinstance(datos, dict) and datos.get("merged") is True:
                datos["merge_commit_sha"] = None
        return respuesta

    monkeypatch.setattr(e.doble, "send", send)
    cierre = e.cierra()
    assert _codigos(cierre) == ["fusion-dudosa"]
    assert "GitHub no da el commit de la fusión" in cierre.errors[0]["mensaje"]
    assert cierre.pull is not None and cierre.pull["fusionado"] is True
    assert e.doble.sleeps == [1.0, 2.0, 4.0] and e.doble.tags == {}


def test_si_github_confirma_la_fusion_y_el_pr_no_la_enseña_lo_dice(
    tmp_path: Path,
) -> None:
    e = crear(tmp_path)
    e.doble.stale_reads = 4
    cierre = e.cierra()
    sha = git(e.origen, "rev-parse", "main")
    assert _codigos(cierre) == ["fusion-dudosa"]
    mensaje = cierre.errors[0]["mensaje"]
    assert f"respondió que fusionó el PR #{e.pr} en {sha[:7]}" in mensaje
    assert e.doble.tags == {}


def _ilegible(
    e: Escenario, monkeypatch: pytest.MonkeyPatch, metodo: str, texto: str
) -> None:
    """GitHub hace la primera escritura del método, pero su 2xx no se entiende."""
    original = e.doble.send
    cambiadas: list[Request] = []

    def send(request: Request, timeout: float) -> Response:
        respuesta = original(request, timeout)
        if request.method == metodo and not cambiadas:
            cambiadas.append(request)
            return Response(respuesta.status, {}, None, texto)
        return respuesta

    monkeypatch.setattr(e.doble, "send", send)


@pytest.mark.parametrize("texto", ["{cortado", ""], ids=["cortada", "vacia"])
def test_una_fusion_con_una_respuesta_ilegible_se_lee_y_no_se_repite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, texto: str
) -> None:
    e = crear(tmp_path)
    _ilegible(e, monkeypatch, "PUT", texto)
    cierre = e.cierra()
    assert cierre.ok, cierre.errors
    assert len(e.doble.calls_to("PUT", ".*/merge")) == 1
    assert list(e.doble.tags) == ["v0.1.0"]


@pytest.mark.parametrize("texto", ["{cortado", ""], ids=["cortada", "vacia"])
def test_una_escritura_con_una_respuesta_ilegible_no_se_da_por_no_hecha(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, texto: str
) -> None:
    e = crear(tmp_path)
    _ilegible(e, monkeypatch, "POST", texto)
    cierre = e.cierra()
    assert _codigos(cierre) == ["github"]
    mensaje = cierre.errors[0]["mensaje"]
    assert "resultado desconocido: crear el milestone" in mensaje
    assert "No se guardó" not in mensaje
    assert [m["title"] for m in e.doble.milestones] == [BACKLOG]

    monkeypatch.undo()
    assert e.cierra().ok
    assert [m["title"] for m in e.doble.milestones].count(BACKLOG) == 1


def test_una_respuesta_con_merged_false_no_es_una_fusion(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.doble.fail(200, method="PUT", body={"merged": False, "sha": OTRO_SHA})
    cierre = e.cierra()
    assert _codigos(cierre) == ["fusion-dudosa"]
    assert cierre.pull is not None and cierre.pull["fusionado"] is False
    assert e.doble.tags == {} and e.doble.releases == []


def test_si_github_tarda_en_enseñar_la_fusion_solo_se_repite_la_lectura(
    tmp_path: Path,
) -> None:
    e = crear(tmp_path)
    e.doble.stale_reads = 2
    assert e.cierra().ok
    assert e.doble.sleeps == [1.0, 2.0]
    assert len(e.doble.calls_to("PUT", ".*/merge")) == 1


def test_si_los_dos_commits_de_la_fusion_no_coinciden_no_se_etiqueta(
    tmp_path: Path,
) -> None:
    e = crear(tmp_path)
    respuesta = {"merged": True, "sha": OTRO_SHA}
    e.doble.fail(200, method="PUT", body=respuesta, apply=True)
    cierre = e.cierra()
    assert _codigos(cierre) == ["fusion-dudosa"]
    assert "no se etiqueta nada" in cierre.errors[0]["mensaje"]
    assert cierre.pull is not None and cierre.pull["fusionado"] is True
    assert e.doble.tags == {}


# ── La etiqueta y la Release ────────────────────────────────────────────────


def test_una_etiqueta_que_ya_existe_con_el_pr_abierto_para(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.doble.add_tag("v0.1.0", OTRO_SHA)
    assert OTRO_SHA[:7] in _para_sin_escribir(e, "etiqueta-previa")


def test_una_etiqueta_en_otro_commit_para_con_el_pr_fusionado(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.fusiona()
    _a_main(e)
    e.doble.add_tag("v0.1.0", OTRO_SHA)
    _para_sin_escribir(e, "etiqueta-en-otro-commit")


def test_una_etiqueta_anotada_en_la_fusion_vale(tmp_path: Path) -> None:
    e = crear(tmp_path)
    assert e.cierra().ok
    _a_main(e)
    fusion = e.doble.pulls[e.pr]["merge_commit_sha"]
    e.doble.add_tag("v0.1.0", fusion, annotated=True)
    e.doble.releases.clear()
    cierre = e.cierra()
    assert cierre.ok, cierre.errors
    assert _pasos(cierre)["etiqueta"] == "sin cambios"
    assert _pasos(cierre)["release"] == "hecho"


def test_otra_version_despues_de_publicar_no_crea_otra_etiqueta(
    tmp_path: Path,
) -> None:
    e = crear(tmp_path)
    assert e.cierra().ok
    _a_main(e)
    e.marca({"\nVersión: 0.1.0\n": "\nVersión: 0.2.0\n"})
    e.sube()
    escritas = e.escrituras()
    cierre = e.cierra()
    assert _codigos(cierre) == ["otra-etiqueta"]
    assert "v0.1.0" in cierre.errors[0]["mensaje"]
    assert e.escrituras() == escritas


def test_sin_permiso_para_la_etiqueta_deja_las_ordenes_y_sigue(tmp_path: Path) -> None:
    """Sin etiqueta no se intenta la Release, que la crearía en otro commit."""
    e = crear(tmp_path)
    e.doble.fail(403, path=f"repos/{REPO}/git/refs", times=None)
    cierre = e.cierra()
    assert cierre.errors == [] and not cierre.ok
    pasos = _pasos(cierre)
    assert pasos["etiqueta"] == pasos["release"] == "manual"
    assert pasos["lecciones"] == "hecho" and len(e.metodo.issues) == 1
    assert e.doble.calls_to("POST", ".*/releases") == []
    fusion = git(e.origen, "rev-parse", "main")
    assert cierre.commands == [
        f"gh api --method POST repos/{REPO}/git/refs "
        f"-f ref=refs/tags/v0.1.0 -f sha={fusion}",
        f"gh api --method POST repos/{REPO}/releases -f tag_name=v0.1.0 "
        f"-f target_commitish={fusion} -f name=v0.1.0 "
        "-f 'body=Cierre del hito 1: Hito 1 — Ejemplo\n\n[Informe del hito]"
        f"(https://github.com/{REPO}/blob/{fusion}/{INFORME})'",
    ]
    assert cierre.next is not None


def test_sin_permiso_para_la_release_deja_solo_su_orden(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.doble.fail(403, method="POST", path=f"repos/{REPO}/releases")
    cierre = e.cierra()
    assert _pasos(cierre)["etiqueta"] == "hecho"
    assert _pasos(cierre)["release"] == "manual"
    [orden] = cierre.commands
    assert orden.startswith(f"gh api --method POST repos/{REPO}/releases ")
    assert _pasos(cierre)["lecciones"] == "hecho"


def test_un_limite_de_uso_en_la_etiqueta_es_un_error_y_no_un_permiso(
    tmp_path: Path,
) -> None:
    e = crear(tmp_path)
    ruta = f"repos/{REPO}/git/refs"
    e.doble.fail(403, path=ruta, headers={"retry-after": "60"})
    cierre = e.cierra()
    assert _codigos(cierre) == ["github"] and cierre.commands == []
    assert "Límite de uso" in cierre.errors[0]["mensaje"]
    assert _pasos(cierre)["lecciones"] == "omitido"


# ── El PR ya estaba fusionado ───────────────────────────────────────────────


def test_si_pedro_fusiono_antes_lo_que_falta_va_por_otro_pr(tmp_path: Path) -> None:
    e = crear(tmp_path)
    fusion = e.fusiona()
    _a_main(e)
    cierre = e.cierra()
    assert cierre.errors == [] and not cierre.ok
    pasos = _pasos(cierre)
    assert pasos["veredictos"] == pasos["adrs"] == "manual"
    assert pasos["fusion"] == "sin cambios"
    assert e.doble.tags["v0.1.0"]["sha"] == fusion
    assert e.doble.calls_to("PUT", ".*/merge") == []
    assert all("fetch" in orden for orden in e.sistema.escriben())
    assert "revision: aceptada" in (e.raiz / T01).read_text("utf-8")

    escritas = e.escrituras()
    e.sube("lo que faltaba, por otro PR")
    otra = e.cierra()
    assert otra.ok, otra.errors
    assert _pasos(otra)["veredictos"] == _pasos(otra)["adrs"] == "sin cambios"
    assert e.escrituras() == escritas


def _avanza_main(e: Escenario, fichero: str, dia: str) -> None:
    """Otro PR entra en ``main`` ese día, con ese fichero."""
    git(e.raiz, "stash", "-q", "-u")
    git(e.raiz, "fetch", "-q", "origin", "main")
    git(e.raiz, "switch", "-q", "--detach", "FETCH_HEAD")
    (e.raiz / fichero).write_text("# Otro\n", encoding="utf-8")
    git(e.raiz, "add", "--", fichero)
    git(e.raiz, "commit", "-qm", "otro PR", "--date", dia)
    git(e.raiz, "push", "-q", "origin", "HEAD:main")
    git(e.raiz, "switch", "-q", "main")
    git(e.raiz, "stash", "pop", "-q")


def test_si_main_avanza_otro_dia_los_adr_ya_escritos_valen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Con el PR fusionado, la fecha es la de la fusión, no la de la punta."""
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2020-01-02T12:00:00Z")
    e = crear(tmp_path)
    e.fusiona()
    _a_main(e)
    assert e.cierra().errors == []
    adr = e.raiz / "docs/decisiones/0002-decision-t-01-d4.md"
    antes = adr.read_bytes()
    assert b"- **Fecha:** 2020-01-02\n" in antes
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2031-01-01T12:00:00Z")
    _avanza_main(e, "otro.md", "2031-01-01T12:00:00Z")
    escritas = e.escrituras()
    otra = e.cierra()
    assert otra.errors == [] and _pasos(otra)["adrs"] == "manual"
    assert adr.read_bytes() == antes and e.escrituras() == escritas


@pytest.mark.parametrize("con_indice", [True, False])
def test_si_otro_pr_ocupa_el_numero_del_adr_no_se_escribe_dos_veces(
    tmp_path: Path, con_indice: bool
) -> None:
    indice = "docs/decisiones/README.md"
    e = crear(tmp_path, cambios=None if con_indice else {indice: None})
    e.fusiona()
    _a_main(e)
    assert e.cierra().errors == []
    _avanza_main(e, "docs/decisiones/0002-otro.md", "2020-01-02T12:00:00Z")
    cierre = e.cierra()
    assert _codigos(cierre) == ["adr-en-otro-fichero"]
    mensaje = cierre.errors[0]["mensaje"]
    assert "docs/decisiones/0002-decision-t-01-d4.md" in mensaje
    assert "docs/decisiones/0003-decision-t-01-d4.md" in mensaje
    adrs = sorted(p.name for p in (e.raiz / "docs/decisiones").glob("*d4.md"))
    assert adrs == ["0002-decision-t-01-d4.md"]

    # Lo que pide el mensaje: apartar lo que escribió el cierre y traer main.
    assert "git stash -u" in mensaje and "git pull --ff-only" in mensaje
    git(e.raiz, "stash", "-q", "-u")
    git(e.raiz, "fetch", "-q", "origin", "main")
    git(e.raiz, "merge", "-q", "--ff-only", "FETCH_HEAD")
    otra = e.cierra()
    assert otra.errors == [] and _pasos(otra)["adrs"] == "manual"
    adrs = sorted(p.name for p in (e.raiz / "docs/decisiones").glob("*d4.md"))
    assert adrs == ["0003-decision-t-01-d4.md"]


def test_con_el_pr_fusionado_manda_el_informe_de_main(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.fusiona()
    _a_main(e)
    e.marca({"\nVersión: 0.1.0\n": "\nVersión: 0.2.0\n"})
    assert "git pull --ff-only" in _para_sin_escribir(e, "informe-distinto")


def test_en_seco_con_un_main_antiguo_pide_el_fetch(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.fusiona()
    cierre = e.cierra(seco=True)
    assert _codigos(cierre) == ["main-antigua"]
    assert "git fetch origin" in cierre.errors[0]["mensaje"]
    assert e.sistema.escriben() == []


# ── Issues que ya existen ───────────────────────────────────────────────────

MARCA = "<!-- menairos:cierre hito=1 decision=T-01-D3 -->"


def test_una_marca_ajena_no_evita_crear_el_issue(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.doble.add_issue("trampa", MARCA, author=user("otra-persona"))
    assert e.cierra().ok
    titulos = [i["title"] for i in e.doble.issues.values()]
    assert "Corregir T-01-D3: Decisión T-01-D3" in titulos


def test_un_issue_nuestro_cerrado_cuenta_y_dos_dan_un_aviso(tmp_path: Path) -> None:
    e = crear(tmp_path)
    for _ in range(2):
        e.doble.add_issue("ya estaba", MARCA, state="closed")
    cierre = e.cierra()
    assert cierre.ok
    assert [a["codigo"] for a in cierre.warnings] == ["marca-repetida"]
    titulos = [i["title"] for i in e.doble.issues.values()]
    assert "Corregir T-01-D3: Decisión T-01-D3" not in titulos
    assert e.estado()["milestones"][0] == BACKLOG


def test_un_yaml_del_hito_siguiente_que_no_vale_para(tmp_path: Path) -> None:
    e = crear(tmp_path, cambios={"docs/specs/hito-2.tareas.yaml": "hito: 2\n"})
    _para_sin_escribir(e, "hito-siguiente")


def test_un_fallo_al_abrir_las_lecciones_no_deshace_nada(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.doble.fail(403, method="POST", path=f"repos/{METODO}/issues")
    cierre = e.cierra()
    assert _pasos(cierre)["lecciones"] == "error"
    assert e.doble.tags and e.doble.releases
    _a_main(e)
    assert e.cierra().ok and len(e.metodo.issues) == 1


# ── La CLI ──────────────────────────────────────────────────────────────────


@pytest.fixture
def en_la_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Escenario:
    """Un escenario al que llega ``menairos cierre`` sin más argumentos."""
    e = crear(tmp_path)

    def cliente(**opciones: Any) -> GitHub:
        return GitHub(e.doble, sleep=e.doble.sleeps.append, **opciones)

    monkeypatch.setattr(milestone_closing, "GitHub", cliente)
    monkeypatch.setattr("menairos.environment.core.default_system", lambda: e.sistema)
    monkeypatch.chdir(e.raiz)
    return e


def test_la_orden_cierra_y_dice_lo_siguiente(
    en_la_cli: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["cierre", "1", "--aprobar"]) == 0
    texto = capsys.readouterr().out
    assert "menairos cierre · ejemplo/ejemplo · hito 1 · v0.1.0" in texto
    assert "Lo siguiente: el mini-hito de corrección" in texto
    assert texto.endswith("Resultado: hito cerrado.\n")
    assert en_la_cli.doble.pulls[en_la_cli.pr]["merged"]


@pytest.mark.parametrize("args", [["--seco"], ["--aprobar", "--seco"]])
def test_seco_gana_a_aprobar_y_enseña_las_escrituras(
    en_la_cli: Escenario, capsys: pytest.CaptureFixture[str], args: list[str]
) -> None:
    assert cli.main(["cierre", "1", *args]) == 0
    texto = capsys.readouterr().out
    assert "En seco" in texto and "Escrituras en GitHub (9):" in texto
    assert f"PUT repos/{REPO}/pulls/{en_la_cli.pr}/merge" in texto
    assert '"merge_method": "squash"' in texto
    assert "git commit --quiet" in texto and "+++ " + T01 in texto
    assert en_la_cli.escrituras() == [] and en_la_cli.sistema.escriben() == []


def test_el_json_lleva_los_errores_al_principio(
    en_la_cli: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    en_la_cli.doble.add_check(conclusion="failure")
    assert cli.main(["cierre", "1", "--aprobar", "--json"]) == 1
    datos = json.loads(capsys.readouterr().out)
    assert datos["ok"] is False and datos["hito"] == 1
    assert [e["codigo"] for e in datos["errores"]] == ["ci-rojo"]
    claves = list(datos)
    assert claves.index("errores") < claves.index("pasos") < claves.index("escrituras")
    assert en_la_cli.escrituras() == []


@pytest.mark.parametrize(
    ("args", "motivo"),
    [
        (["1"], "falta --aprobar o --seco"),
        (["1", "--aprob"], "argumentos no reconocidos: --aprob"),
        (["01", "--seco"], "no es un número de hito"),
        (["--seco"], "falta un argumento obligatorio"),
    ],
)
def test_los_argumentos_mal_escritos_dan_2(
    en_la_cli: Escenario,
    capsys: pytest.CaptureFixture[str],
    args: list[str],
    motivo: str,
) -> None:
    try:
        codigo = cli.main(["cierre", *args])
    except SystemExit as salida:
        codigo = salida.code
    assert codigo == 2 and motivo in capsys.readouterr().err
    assert en_la_cli.doble.calls == []


def test_solo_el_cierre_y_la_fusion_piden_permiso_para_fusionar() -> None:
    """Ningún otro módulo del paquete crea un cliente que pueda fusionar o
    actualizar la rama de un PR: el cierre y el job de fusión (T-10)."""
    paquete = Path(milestone_closing.__file__).parent
    con_permiso = {
        ruta.name
        for ruta in paquete.rglob("*.py")
        if "allow_merge=" in ruta.read_text("utf-8")
    }
    assert con_permiso == {"milestone_closing.py", "pr_merge.py"}
    actualizan = {
        ruta.name
        for ruta in paquete.rglob("*.py")
        if "allow_update_branch=" in ruta.read_text("utf-8")
    }
    assert actualizan == {"pr_merge.py"}


def test_el_texto_dice_lo_que_hay_que_lanzar_a_mano(
    en_la_cli: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    en_la_cli.doble.fail(403, path=f"repos/{REPO}/git/refs")
    assert cli.main(["cierre", "1", "--aprobar"]) == 1
    texto = capsys.readouterr().out
    assert "Para lanzar a mano, en este orden:\n  gh api --method POST" in texto
    assert texto.endswith("Resultado: queda algo por hacer a mano.\n")
    assert OJO not in texto
