"""Tests del workflow ``preparar-revision.yml``, la puerta de revisar (T-08).

Solo lee, saca el proyecto en su rama por defecto (la rama del PR solo como
objetos de git) y no ejecuta nada del proyecto: ni ``uv sync`` suyo, ni sus
scripts, ni sus hooks. El paso de la puerta se ejecuta con bash y un
``menairos`` falso que da el JSON de ``menairos sesion revisar``.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from menairos import cli
from menairos.environment import actions

WORKFLOWS = Path(__file__).parents[1] / ".github" / "workflows"
WORKFLOW = WORKFLOWS / "preparar-revision.yml"
SHA_FINO = "b5" * 20
FINO = yaml.safe_load(actions.render(actions.THIN_WORKFLOWS[1], "3.1.0-dev", SHA_FINO))
ACCIONES = {
    "actions/checkout": ("3d3c42e5aac5ba805825da76410c181273ba90b1", "v7.0.1"),
    "astral-sh/setup-uv": ("36300bab3f61b84e19f32b6bd26b7897f3c7e951", "v10.4.2"),
}
PUERTA = "La puerta (menairos sesion revisar)"
SHA = "89abcdef0123456789abcdef0123456789abcdef"
MAIN = "0123456789abcdef0123456789abcdef01234567"


def _workflow() -> dict[Any, Any]:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _job() -> dict[str, Any]:
    return _workflow()["jobs"]["preparar"]


def _pasos() -> list[dict[str, Any]]:
    return _job()["steps"]


def _paso(nombre: str) -> dict[str, Any]:
    [paso] = [p for p in _pasos() if p.get("name") == nombre]
    return paso


def _entradas(nombre: str) -> dict[str, Any]:
    return yaml.safe_load((WORKFLOWS / nombre).read_text(encoding="utf-8"))[True][
        "workflow_call"
    ]["inputs"]


# ── Forma ───────────────────────────────────────────────────────────────────


def test_solo_lo_llama_otro_workflow_sin_secretos() -> None:
    llamada = _workflow()[True]["workflow_call"]
    assert "secrets" not in llamada
    assert set(llamada["inputs"]) == {"pr", "sha", "modelo", "esfuerzo", "intento"}
    # El intento del repaso (T-19) también: sin él, el de esta ejecución.
    assert llamada["inputs"]["intento"]["default"] == ""
    # El modelo del repaso (T-13) es opcional: sin él, el de revisor_pr.
    assert llamada["inputs"]["modelo"]["default"] == ""
    assert list(_workflow()["jobs"]) == ["preparar"]
    assert "secrets." not in WORKFLOW.read_text(encoding="utf-8")


def test_las_salidas_son_las_de_su_job_y_las_escribe_la_puerta() -> None:
    salidas = _workflow()[True]["workflow_call"]["outputs"]
    job = _job()["outputs"]
    assert set(salidas) == set(job)
    for nombre, salida in salidas.items():
        assert salida["value"] == f"${{{{ jobs.preparar.outputs.{nombre} }}}}"
        assert job[nombre] == f"${{{{ steps.puerta.outputs.{nombre} }}}}"


def test_solo_lee_y_no_corre_hooks() -> None:
    assert _workflow()["permissions"] == {}
    assert _job()["permissions"] == {
        "contents": "read",
        "issues": "read",
        "pull-requests": "read",
        "checks": "read",
    }
    assert _job()["env"] == {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "core.hooksPath",
        "GIT_CONFIG_VALUE_0": "/dev/null",
    }


def test_cada_accion_va_fijada_por_su_sha_con_su_version() -> None:
    texto = WORKFLOW.read_text(encoding="utf-8")
    usadas = re.findall(r"^\s*uses:\s*(\S+)(.*)$", texto, flags=re.MULTILINE)
    assert usadas
    for uso, comentario in usadas:
        accion, sha = uso.split("@")
        assert ACCIONES[accion] == (sha, comentario.strip().removeprefix("# "))


def test_saca_la_rama_por_defecto_con_todas_las_ramas_y_sin_credenciales() -> None:
    """Los commits del PR solo como objetos: ningún checkout de su cabeza."""
    [proyecto, menairos] = [
        p for p in _pasos() if "uses" in p and "checkout" in p["uses"]
    ]
    assert proyecto["with"] == {
        "ref": "${{ github.event.repository.default_branch || github.ref_name }}",
        "path": "proyecto",
        "fetch-depth": 0,
        "persist-credentials": False,
    }
    assert menairos["with"]["ref"] == "${{ job.workflow_sha }}"
    assert menairos["with"]["persist-credentials"] is False
    texto = WORKFLOW.read_text(encoding="utf-8")
    assert "inputs.sha }}" not in str(proyecto) and "head" not in str(proyecto)
    assert "pull_request.head" not in texto


def test_no_ejecuta_nada_del_proyecto() -> None:
    for paso in _pasos():
        orden = str(paso.get("run", ""))
        assert "scripts/" not in orden and "uv run" not in orden, paso["name"]
        if "uv sync" in orden:
            assert '--directory "$GITHUB_WORKSPACE/menairos"' in orden
            assert "--locked --no-dev --no-config" in orden


def test_el_token_solo_llega_a_la_version_y_a_la_puerta() -> None:
    con_token = [p["name"] for p in _pasos() if "GH_TOKEN" in p.get("env", {})]
    assert con_token == ["La versión de Menairos (job.workflow_sha)", PUERTA]


def test_ningun_run_interpola_expresiones() -> None:
    for paso in _pasos():
        if "run" in paso:
            assert "${{" not in paso["run"], paso["name"]


def test_el_commit_de_menairos_va_al_log_lo_primero() -> None:
    assert _pasos()[0]["name"] == "Commit de Menairos"


def test_la_version_va_antes_que_la_puerta() -> None:
    nombres = [p.get("name") for p in _pasos()]
    assert nombres.index("La versión de Menairos (job.workflow_sha)") < nombres.index(
        PUERTA
    )


def _opciones(capsys: pytest.CaptureFixture[str], *orden: str) -> set[str]:
    with pytest.raises(SystemExit):
        cli.main([*orden, "--help"])
    return set(re.findall(r"(?<![\w-])--[a-z]+", capsys.readouterr().out))


def test_las_opciones_de_la_puerta_existen(capsys: pytest.CaptureFixture[str]) -> None:
    pasadas = set(re.findall(r"(?<![\w-])--[a-z]+", _paso(PUERTA)["run"]))
    assert pasadas == {"--repo", "--pr", "--sha", "--raiz"}
    assert pasadas <= _opciones(capsys, "sesion", "revisar")


def test_el_fino_entra_con_las_entradas_de_cada_reutilizable() -> None:
    jobs = FINO["jobs"]
    assert set(jobs["preparar"]["with"]) <= set(_entradas("preparar-revision.yml"))
    assert set(jobs["sesion"]["with"]) <= set(_entradas("sesion.yml"))
    assert set(jobs["publicar"]["with"]) <= set(_entradas("publicar.yml"))
    salidas = set(_workflow()[True]["workflow_call"]["outputs"])
    usadas = set(
        re.findall(r"needs\.preparar\.outputs\.(\w+)", json.dumps(FINO["jobs"]))
    )
    assert usadas <= salidas


def test_toda_entrada_numerica_va_con_fromjson_o_es_del_evento() -> None:
    reutilizables = {
        "preparar": "preparar-revision.yml",
        "sesion": "sesion.yml",
        "publicar": "publicar.yml",
    }
    for nombre, job in FINO["jobs"].items():
        entradas = _entradas(reutilizables[nombre])
        for clave, valor in job["with"].items():
            if entradas[clave]["type"] != "number":
                continue
            assert re.fullmatch(
                r"\$\{\{ (fromJSON\([\w.]+\)|github\.event\.pull_request\.number) \}\}",
                valor,
            ), (nombre, clave)


# ── La puerta, ejecutada ────────────────────────────────────────────────────

JQ = shutil.which("jq")
BASH = shutil.which("bash") or "/bin/bash"
CAMINO = os.pathsep.join(
    dict.fromkeys(
        [
            str(Path(JQ or "/usr/bin/jq").parent),
            str(Path(BASH).parent),
            "/usr/bin",
            "/bin",
        ]
    )
)
requiere_jq = pytest.mark.skipif(JQ is None, reason="sin jq en esta máquina")

SIGUE: dict[str, Any] = {
    "seguir": True,
    "motivo": "revisar",
    "mensaje": "se revisa",
    "pr": 22,
    "sha": SHA,
    "main": MAIN,
    "issue": 19,
    "tarea": "T-01",
    "hito": 2,
    "rama": "feat/h2-saludo",
    "anterior": None,
    "modelo": "opus",
    "esfuerzo": "high",
    "aviso": None,
    "timeout_min": 35,
    "timeout_sesion_min": 20,
    "max_turnos": 20,
}


def _puerta(
    tmp_path: Path,
    datos: dict[str, Any],
    codigo: int = 0,
    repaso: tuple[str, str] = ("", ""),
    intento: str = "",
) -> tuple[int, dict[str, str], str]:
    cli_falsa = tmp_path / "menairos" / ".venv" / "bin" / "menairos"
    cli_falsa.parent.mkdir(parents=True)
    cli_falsa.write_text(
        f"#!/bin/sh\ncat <<'FIN'\n{json.dumps(datos)}\nFIN\nexit {codigo}\n",
        encoding="utf-8",
    )
    cli_falsa.chmod(0o755)
    salida, resumen, temporal = (
        tmp_path / "salida",
        tmp_path / "resumen",
        tmp_path / "t",
    )
    temporal.mkdir()
    hecho = subprocess.run(
        [BASH, "--noprofile", "--norc", "-eo", "pipefail", "-c", _paso(PUERTA)["run"]],
        cwd=tmp_path,
        env={
            "PATH": CAMINO,
            "GITHUB_WORKSPACE": str(tmp_path),
            "GITHUB_OUTPUT": str(salida),
            "GITHUB_STEP_SUMMARY": str(resumen),
            "GITHUB_REPOSITORY": "ejemplo/ejemplo",
            "GITHUB_RUN_ID": "47",
            "GITHUB_RUN_ATTEMPT": "2",
            "RUNNER_TEMP": str(temporal),
            "ENTRADA_PR": "22",
            "ENTRADA_SHA": SHA,
            "ENTRADA_MODELO": repaso[0],
            "ENTRADA_ESFUERZO": repaso[1],
            "ENTRADA_INTENTO": intento,
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    salidas = dict(
        linea.split("=", 1)
        for linea in (salida.read_text("utf-8").splitlines() if salida.exists() else [])
    )
    return hecho.returncode, salidas, hecho.stdout + hecho.stderr


@requiere_jq
def test_con_seguir_da_lo_que_necesita_la_sesion(tmp_path: Path) -> None:
    codigo, salidas, _ = _puerta(tmp_path, SIGUE)
    assert codigo == 0
    assert salidas == {
        "seguir": "true",
        "sha": SHA,
        "main": MAIN,
        "issue": "19",
        "tarea": "T-01",
        "hito": "2",
        "modelo": "opus",
        "esfuerzo": "high",
        "timeout_min": "35",
        "timeout_sesion_min": "20",
        "max_turnos": "20",
        "artefacto": "revision-47-2",
        "intento": "2",
    }


@requiere_jq
@pytest.mark.parametrize(
    "motivo", ["ya-revisada", "sin-cambios-propios", "cabeza-cambiada"]
)
def test_sin_seguir_no_hay_sesion_y_el_job_va_bien(tmp_path: Path, motivo: str) -> None:
    datos = {"seguir": False, "motivo": motivo, "mensaje": "x", "anterior": SHA}
    codigo, salidas, salida = _puerta(tmp_path, datos)
    assert (codigo, salidas) == (0, {"seguir": "false"})
    assert motivo in salida


@requiere_jq
def test_un_pr_que_no_se_revisa_pone_el_job_en_rojo(tmp_path: Path) -> None:
    datos = {"seguir": False, "motivo": "autor", "mensaje": "el PR no es de la App"}
    codigo, salidas, salida = _puerta(tmp_path, datos, codigo=1)
    assert codigo != 0 and "seguir" not in salidas
    assert "autor" in salida


@requiere_jq
@pytest.mark.parametrize(
    "cambio",
    [
        {"sha": "f" * 40},
        {"main": "rama"},
        {"tarea": "T-1; echo x"},
        {"esfuerzo": "max"},
        {"modelo": "Opus 5"},
        {"issue": 0},
        {"max_turnos": "veinte"},
        {"hito": "007"},
    ],
)
def test_un_json_raro_no_llega_a_las_salidas(
    tmp_path: Path, cambio: dict[str, Any]
) -> None:
    codigo, salidas, _ = _puerta(tmp_path, SIGUE | cambio)
    assert codigo != 0
    assert salidas == {}  # ni siquiera seguir: se escribe el último


@requiere_jq
def test_el_hito_0_vale(tmp_path: Path) -> None:
    codigo, salidas, _ = _puerta(tmp_path, SIGUE | {"hito": 0})
    assert codigo == 0 and salidas["hito"] == "0"


@requiere_jq
def test_el_modelo_del_repaso_manda_sobre_el_de_revisor_pr(tmp_path: Path) -> None:
    """T-13-D4: el escalón de una revisión cortada lo decide el repaso."""
    codigo, salidas, salida = _puerta(
        tmp_path, SIGUE | {"esfuerzo": "medium"}, repaso=("sonnet", "high")
    )
    assert codigo == 0, salida
    assert (salidas["modelo"], salidas["esfuerzo"]) == ("sonnet", "high")
    assert "modelo del repaso: sonnet/high (revisor_pr: opus/medium)" in salida


def test_las_entradas_del_repaso_van_juntas_y_hasta_high() -> None:
    orden = _paso("Entradas")["run"]
    assert '[ -n "$ENTRADA_MODELO" ] || [ -n "$ENTRADA_ESFUERZO" ]' in orden
    assert '"$ENTRADA_ESFUERZO" =~ ^(low|medium|high)$' in orden


@requiere_jq
def test_una_revision_recuperada_lleva_el_intento_de_su_marca(tmp_path: Path) -> None:
    """T-19: el repaso la relanza como intento 3 en una ejecución nueva (attempt 2);
    el artefacto sigue siendo único por ejecución."""
    codigo, salidas, _ = _puerta(tmp_path, SIGUE, intento="3")
    assert codigo == 0
    assert (salidas["intento"], salidas["artefacto"]) == ("3", "revision-47-2")


def test_el_intento_del_repaso_se_valida_en_las_entradas() -> None:
    orden = _paso("Entradas")["run"]
    assert '[[ "$ENTRADA_INTENTO" =~ ^([1-9][0-9]*)?$ ]]' in orden


def test_el_fino_del_repaso_pasa_el_intento_de_su_marca() -> None:
    [repaso] = [w for w in actions.THIN_WORKFLOWS if w.name == "repaso"]
    fino = yaml.safe_load(
        actions.render(repaso, "3.1.0-dev", SHA_FINO, cron="23 */3 * * *")
    )
    entradas = fino["jobs"]["preparar-revision"]["with"]
    assert entradas["intento"] == "${{ needs.repasar.outputs.intento }}"


@requiere_jq
@pytest.mark.parametrize("intento", ["0", "x"])
def test_un_intento_que_no_vale_para_la_puerta(tmp_path: Path, intento: str) -> None:
    codigo, salidas, _ = _puerta(tmp_path, SIGUE, intento=intento)
    assert codigo != 0 and "intento" not in salidas
