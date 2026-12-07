"""Tests de lo que escribe ``politica`` y de su orden (T-09).

El check ``politica`` de la App (uno por cabeza, que se actualiza), la
asignación del PR al dueño, que se lee después, la decisión que se valida antes
de escribir nada, ``--fallo`` y los códigos de salida de ``menairos politica``.
Datos sintéticos.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from ayuda_politica import Proyecto, hora
from ayuda_publicar import REPO
from doble_github import APP_BOT, APP_ID, FakeGitHub

from menairos import cli, pr_policy
from menairos.github import GitHub
from menairos.pr_policy import PolicyError


@pytest.fixture
def proyecto(tmp_path: Path, doble_github: FakeGitHub) -> Proyecto:
    return Proyecto(tmp_path / "proyecto", doble_github)


@pytest.fixture
def retenido(proyecto: Proyecto) -> Proyecto:
    """Un PR que toca AGENTS.md y una dependencia, sin aprobación."""
    proyecto.cambia({"AGENTS.md": "otras\n"}, hora(5))
    return proyecto


def _app(doble: FakeGitHub) -> GitHub:
    """El cliente con el token de la App: lo que escribe es de la App."""
    doble.writer = APP_BOT
    return GitHub(doble)


def _politica(doble: FakeGitHub, sha: str) -> list[dict[str, Any]]:
    return [
        c for c in doble.check_runs if c["name"] == "politica" and c["head_sha"] == sha
    ]


def _asignados(doble: FakeGitHub, numero: int) -> list[str]:
    return [a["login"] for a in doble.issues[numero]["assignees"]]


# ── Aplicar ─────────────────────────────────────────────────────────────────


def test_retener_crea_el_check_en_failure_y_asigna_el_pr_al_dueno(
    retenido: Proyecto,
) -> None:
    decision = retenido.decide().as_json()
    hecho = pr_policy.apply(_app(retenido.doble), REPO, decision)
    assert hecho == {
        "check": "creado",
        "conclusion": "failure",
        "asignacion": "asignado",
    }
    [check] = _politica(retenido.doble, retenido.cabeza)
    assert check["conclusion"] == "failure"
    assert check["app"]["id"] == APP_ID
    assert check["output"]["title"] == "Retenido: necesita a Pedro"
    assert "Toca rutas protegidas." in check["output"]["summary"]
    assert "`AGENTS.md`" in check["output"]["summary"]
    assert _asignados(retenido.doble, retenido.pr) == ["ejemplo"]
    asignar = retenido.doble.calls_to("POST", rf"repos/{REPO}/issues/\d+/assignees")
    assert [c.body for c in asignar] == [{"assignees": ["ejemplo"]}]


def test_pasar_crea_el_check_en_success_y_no_asigna(proyecto: Proyecto) -> None:
    hecho = pr_policy.apply(_app(proyecto.doble), REPO, proyecto.decide().as_json())
    assert hecho == {"check": "creado", "conclusion": "success", "asignacion": None}
    [check] = _politica(proyecto.doble, proyecto.cabeza)
    assert (check["conclusion"], check["output"]["title"]) == (
        "success",
        "No necesita a Pedro",
    )
    assert _asignados(proyecto.doble, proyecto.pr) == []


def test_con_la_aprobacion_el_check_lo_dice(retenido: Proyecto) -> None:
    retenido.aprueba(hora(10))
    pr_policy.apply(_app(retenido.doble), REPO, retenido.decide().as_json())
    [check] = _politica(retenido.doble, retenido.cabeza)
    assert check["conclusion"] == "success"
    assert "Aprobado por Pedro" in check["output"]["summary"]


def test_un_check_de_la_app_en_esa_cabeza_se_actualiza_y_no_se_duplica(
    retenido: Proyecto,
) -> None:
    """E2 y E3: retenido y, tras la aprobación, el mismo check en success."""
    cliente = _app(retenido.doble)
    pr_policy.apply(cliente, REPO, retenido.decide().as_json())
    retenido.aprueba(hora(10))
    hecho = pr_policy.apply(cliente, REPO, retenido.decide().as_json())
    assert hecho["check"] == "actualizado"
    [check] = _politica(retenido.doble, retenido.cabeza)
    assert check["conclusion"] == "success"
    assert len(retenido.doble.calls_to("POST", rf"repos/{REPO}/check-runs")) == 1
    assert len(retenido.doble.calls_to("PATCH", rf"repos/{REPO}/check-runs/\d+")) == 1


def test_el_check_de_otra_app_no_se_toca(retenido: Proyecto) -> None:
    otra = retenido.doble.add_check(
        "politica", "success", sha=retenido.cabeza, app={"id": 1234567}
    )
    pr_policy.apply(_app(retenido.doble), REPO, retenido.decide().as_json())
    assert otra["conclusion"] == "success"
    ids = [c["app"]["id"] for c in _politica(retenido.doble, retenido.cabeza)]
    assert sorted(ids) == sorted([1234567, APP_ID])


def test_si_ya_esta_asignado_no_se_vuelve_a_asignar(retenido: Proyecto) -> None:
    retenido.doble.issues[retenido.pr]["assignees"] = [
        {"login": "Ejemplo", "type": "User"}
    ]
    hecho = pr_policy.apply(_app(retenido.doble), REPO, retenido.decide().as_json())
    assert hecho["asignacion"] == "ya-asignado"
    assert not retenido.doble.calls_to("POST", rf"repos/{REPO}/issues/\d+/assignees")


def test_una_asignacion_ignorada_en_silencio_es_un_error(retenido: Proyecto) -> None:
    """GitHub ignora la asignación sin permiso: vale lo que se lee después."""
    retenido.doble.ignore_assignees = True
    decision = retenido.decide().as_json()
    retenido.doble.calls.clear()
    with pytest.raises(PolicyError, match="ignoró la asignación"):
        pr_policy.apply(_app(retenido.doble), REPO, decision)
    [check] = _politica(retenido.doble, retenido.cabeza)
    assert check["conclusion"] == "failure"  # el check ya está escrito
    lecturas = retenido.doble.calls_to("GET", rf"repos/{REPO}/issues/\d+$")
    assert len(lecturas) == 5  # antes, y después con sus tres reintentos


def test_una_asignacion_que_tarda_en_verse_se_vuelve_a_leer(
    retenido: Proyecto,
) -> None:
    retenido.doble.assignee_lag = 2
    hecho = pr_policy.apply(_app(retenido.doble), REPO, retenido.decide().as_json())
    assert hecho["asignacion"] == "asignado"
    assert retenido.doble.sleeps == [1.0, 2.0]
    assert (
        len(retenido.doble.calls_to("POST", rf"repos/{REPO}/issues/\d+/assignees")) == 1
    )


def test_nada_no_escribe_nada(proyecto: Proyecto) -> None:
    proyecto.pull["state"] = "closed"
    hecho = pr_policy.apply(_app(proyecto.doble), REPO, proyecto.decide().as_json())
    assert hecho == {"check": None, "asignacion": None}
    assert not [c for c in proyecto.doble.calls if c.method != "GET"]


@pytest.mark.parametrize(
    "valor",
    [
        "AGENTS.md](https://example.org)",
        "a`b",
        "ruta con espacios",
        "x" * 201,
        "<script>",
    ],
)
def test_una_ruta_rara_no_llega_tal_cual_al_check(valor: str) -> None:
    decision = {
        "accion": "retener",
        "pr": 1,
        "sha": "b" * 40,
        "main": "a" * 40,
        "motivos": ["rutas-protegidas"],
        "rutas": [valor],
        "dependencias": [],
        "identidad": None,
        "aprobacion": None,
    }
    _, _, resumen = pr_policy.report(pr_policy.checked(decision))
    assert valor not in resumen
    assert "(nombre con caracteres no admitidos)" in resumen


def test_los_motivos_conservan_sus_mayusculas() -> None:
    decision = {
        "accion": "retener",
        "pr": 1,
        "sha": "b" * 40,
        "main": "a" * 40,
        "motivos": ["cierre"],
        "rutas": [],
        "dependencias": [],
        "identidad": None,
        "aprobacion": None,
    }
    _, _, resumen = pr_policy.report(pr_policy.checked(decision))
    assert "- Es el PR de cierre del hito: siempre pasa por Pedro." in resumen


def test_el_check_lista_como_mucho_diez_rutas() -> None:
    rutas = [f".claude/r{n}.json" for n in range(13)]
    decision = {
        "accion": "retener",
        "pr": 1,
        "sha": "b" * 40,
        "main": "a" * 40,
        "motivos": ["rutas-protegidas"],
        "rutas": rutas,
        "dependencias": [],
        "identidad": None,
        "aprobacion": None,
    }
    _, _, resumen = pr_policy.report(pr_policy.checked(decision))
    assert "`.claude/r9.json`" in resumen and "r10" not in resumen
    assert "y 3 más" in resumen


def _valida(**cambios: Any) -> dict[str, Any]:
    decision: dict[str, Any] = {
        "accion": "retener",
        "pr": 1,
        "sha": "b" * 40,
        "main": "a" * 40,
        "motivos": ["critica"],
        "rutas": [],
        "dependencias": [],
        "identidad": None,
        "aprobacion": None,
    }
    return decision | cambios


APROBACION = {
    "evento": 7,
    "fecha": "2026-12-05T10:10:00Z",
    "cabeza": "b" * 40,
    "conservada": False,
}


@pytest.mark.parametrize(
    "decision",
    [
        _valida(sha="b" * 7),
        _valida(main="main"),
        _valida(pr=0),
        _valida(pr=True),
        _valida(accion="aprobar"),
        _valida(motivos=["otra-cosa"]),
        _valida(motivos=["critica", "critica"]),
        _valida(rutas="AGENTS.md"),
        _valida(identidad="inventada"),
        _valida(accion="pasar"),
        _valida(aprobacion=APROBACION),
        _valida(accion="pasar", aprobacion=APROBACION | {"conservada": "no"}),
        _valida(accion="pasar", aprobacion={**APROBACION, "extra": 1}),
        _valida(accion="nada"),
        {**_valida(), "extra": 1},
        [],
    ],
)
def test_una_decision_mala_no_se_aplica(decision: Any) -> None:
    with pytest.raises(PolicyError, match="la decisión no es válida"):
        pr_policy.checked(decision)


def test_una_decision_buena_se_acepta() -> None:
    assert pr_policy.checked(_valida()) == _valida()
    pasar = _valida(accion="pasar", aprobacion=APROBACION)
    assert pr_policy.checked(pasar) == pasar


# ── Fallo ───────────────────────────────────────────────────────────────────


def test_fallo_deja_el_check_en_failure_aunque_hubiera_un_success(
    proyecto: Proyecto,
) -> None:
    cliente = _app(proyecto.doble)
    pr_policy.apply(cliente, REPO, proyecto.decide().as_json())
    assert pr_policy.write_check(
        cliente, REPO, proyecto.cabeza, *pr_policy.UNKNOWN
    ) == ("actualizado")
    [check] = _politica(proyecto.doble, proyecto.cabeza)
    assert (check["conclusion"], check["output"]["title"]) == (
        "failure",
        "Retenido: no se pudo calcular",
    )


# ── La orden ────────────────────────────────────────────────────────────────


def _orden(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    codigo = cli.main(["politica", *argv])
    salida = capsys.readouterr()
    return codigo, salida.out, salida.err


def test_la_orden_da_el_json_de_la_decision(
    retenido: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    retenido.pull["title"] = "::error::inyectado"
    codigo, salida, _ = _orden(
        capsys, str(retenido.pr), "--repo", REPO, "--raiz", str(retenido.raiz)
    )
    assert codigo == 0
    assert json.loads(salida) == retenido.decide().as_json()
    assert "inyectado" not in salida
    assert not [c for c in retenido.doble.calls if c.method != "GET"]


def test_la_orden_sale_con_1_si_el_pr_no_es_de_la_app(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    proyecto.pull["user"] = {"login": "ejemplo", "type": "User"}
    codigo, salida, _ = _orden(
        capsys, str(proyecto.pr), "--repo", REPO, "--raiz", str(proyecto.raiz)
    )
    assert codigo == 1
    assert json.loads(salida) == {
        "accion": None,
        "motivo": "autor",
        "mensaje": "el PR no es de la App",
    }


def test_la_orden_aplica_una_decision(
    retenido: Proyecto, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    fichero = tmp_path / "decision.json"
    fichero.write_text(json.dumps(retenido.decide().as_json()), encoding="utf-8")
    retenido.doble.writer = APP_BOT
    codigo, salida, _ = _orden(
        capsys, str(retenido.pr), "--repo", REPO, "--aplicar", str(fichero)
    )
    assert codigo == 0
    assert json.loads(salida)["asignacion"] == "asignado"


def test_la_orden_no_aplica_la_decision_de_otro_pr(
    retenido: Proyecto, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    fichero = tmp_path / "decision.json"
    fichero.write_text(json.dumps(retenido.decide().as_json()), encoding="utf-8")
    codigo, salida, error = _orden(
        capsys, "99", "--repo", REPO, "--aplicar", str(fichero)
    )
    assert (codigo, salida) == (2, "")
    assert "otro PR" in error
    assert not retenido.doble.check_runs


def test_la_orden_con_fallo_escribe_failure(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    proyecto.doble.writer = APP_BOT
    codigo, salida, _ = _orden(
        capsys, str(proyecto.pr), "--repo", REPO, "--fallo", "--sha", proyecto.cabeza
    )
    assert codigo == 0
    assert json.loads(salida) == {"check": "creado", "conclusion": "failure"}


def test_la_orden_sale_con_2_si_la_asignacion_se_ignora(
    retenido: Proyecto, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    fichero = tmp_path / "decision.json"
    fichero.write_text(json.dumps(retenido.decide().as_json()), encoding="utf-8")
    retenido.doble.writer = APP_BOT
    retenido.doble.ignore_assignees = True
    codigo, _, error = _orden(
        capsys, str(retenido.pr), "--repo", REPO, "--aplicar", str(fichero)
    )
    assert codigo == 2
    assert "ignoró la asignación" in error


def test_un_error_inesperado_sale_con_2_y_nunca_con_1(
    proyecto: Proyecto,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def revienta(*_: Any, **__: Any) -> Any:
        raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr(pr_policy, "decide", revienta)
    codigo, salida, error = _orden(capsys, str(proyecto.pr), "--repo", REPO)
    assert (codigo, salida) == (2, "")
    assert "error inesperado: RecursionError" in error


@pytest.mark.parametrize(
    "argv",
    [
        ["0", "--repo", REPO],
        ["1", "--repo", "no-es-un-repo"],
        ["1", "--repo", REPO, "--sha", "a" * 40],
        ["1", "--repo", REPO, "--fallo"],
        ["1", "--repo", REPO, "--fallo", "--sha", "a" * 7],
        ["1", "--repo", REPO, "--aplicar", "/no/existe.json"],
    ],
)
def test_la_orden_sale_con_2_con_entradas_malas(
    capsys: pytest.CaptureFixture[str], argv: list[str], doble_github: FakeGitHub
) -> None:
    codigo, salida, error = _orden(capsys, *argv)
    assert (codigo, salida) == (2, "")
    assert "menairos politica: error:" in error
    assert not doble_github.calls
