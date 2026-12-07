"""Tests del workflow ``publicar.yml`` (T-05, criterios 3 y 4).

El job del publicador no ejecuta nada del proyecto y pide el token de la App al
final, solo con los permisos de §1.5. Se comprueba sobre el YAML y sobre el
texto, sin lanzarlo: la primera ejecución real es de T-06.
"""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from menairos import cli

WORKFLOW = Path(__file__).parents[1] / ".github" / "workflows" / "publicar.yml"
ACCIONES = {
    "actions/checkout": ("3d3c42e5aac5ba805825da76410c181273ba90b1", "v7.0.1"),
    "astral-sh/setup-uv": ("36300bab3f61b84e19f32b6bd26b7897f3c7e951", "v10.4.2"),
    "actions/download-artifact": (
        "9000827ccba6bdab643e8b6fd33ac0654aef8333",
        "v8.0.2",
    ),
    "actions/create-github-app-token": (
        "f418cff399f7aef4c2f0ad47e25ca7a6abbdd6fc",
        "v3.4.0",
    ),
}
"""Las acciones, con el SHA y la versión verificados con ``git ls-remote`` (T-05)."""
HOOKS = {
    "GIT_CONFIG_COUNT": "1",
    "GIT_CONFIG_KEY_0": "core.hooksPath",
    "GIT_CONFIG_VALUE_0": "/dev/null",
}
PERMISOS_DEL_TOKEN = {
    "permission-contents": "write",
    "permission-pull-requests": "write",
    "permission-issues": "write",
    "permission-checks": "write",
}
CLI = "$GITHUB_WORKSPACE/menairos/.venv/bin/menairos"
INSTALACION = (
    'uv sync --directory "$GITHUB_WORKSPACE/menairos" --locked --no-dev --no-config'
)
PROHIBIDAS = re.compile(
    r"scripts/|\bmake\b|\bnpm\b|\bnpx\b|\bpip\b|\buv run\b|\buvx\b|\bgit\b"
    r"|\bbash\b|\bsh\b|\bsource\b|(?<![\w/])\./"
)
"""Órdenes del proyecto o que podrían ejecutar algo suyo."""


def _workflow() -> dict[Any, Any]:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _job() -> dict[str, Any]:
    [job] = _workflow()["jobs"].values()
    return job


def _pasos() -> list[dict[str, Any]]:
    return _job()["steps"]


def _de(accion: str) -> list[dict[str, Any]]:
    return [p for p in _pasos() if str(p.get("uses", "")).startswith(f"{accion}@")]


def test_solo_lo_llama_otro_workflow() -> None:
    disparadores = _workflow()[True]  # «on», que YAML 1.1 lee como True
    assert list(disparadores) == ["workflow_call"]
    llamada = disparadores["workflow_call"]
    assert set(llamada["inputs"]) == {
        "issue",
        "tarea",
        "papel",
        "intento",
        "hito",
        "main",
        "cabeza",
        "revisada",
        "artefacto",
        "app-client-id",
    }
    assert llamada["secrets"] == {"MENAIROS_APP_PRIVATE_KEY": {"required": True}}


def test_un_solo_job_con_permisos_de_lectura_y_sin_hooks_de_git() -> None:
    assert _workflow()["permissions"] == {}
    job = _job()
    assert job["permissions"] == {"contents": "read"}
    assert job["runs-on"] == "ubuntu-24.04" and job["timeout-minutes"] == 20
    assert job["env"] == HOOKS
    assert "if" not in job


def test_cada_accion_va_fijada_por_su_sha_con_su_version() -> None:
    texto = WORKFLOW.read_text(encoding="utf-8")
    usadas = re.findall(r"^\s*uses:\s*(\S+)(.*)$", texto, flags=re.MULTILINE)
    assert len(usadas) == len(ACCIONES)
    for uso, resto in usadas:
        accion, _, sha = uso.partition("@")
        assert accion in ACCIONES, accion
        assert (sha, resto.strip()) == (ACCIONES[accion][0], f"# {ACCIONES[accion][1]}")


def test_solo_saca_menairos_en_el_commit_del_workflow() -> None:
    [checkout] = _de("actions/checkout")
    assert checkout["with"] == {
        "repository": "${{ job.workflow_repository }}",
        "ref": "${{ job.workflow_sha }}",
        "path": "menairos",
        "persist-credentials": False,
    }


def test_uv_va_sin_cache_y_la_cli_con_su_lock() -> None:
    [uv] = _de("astral-sh/setup-uv")
    assert uv["with"] == {"version": "0.13.10", "enable-cache": False}
    ordenes = [p["run"].strip() for p in _pasos() if "run" in p]
    assert ordenes[1] == INSTALACION  # tras «Commit de Menairos»


def test_sin_artefacto_el_publicador_corre_igual() -> None:
    [descarga] = _de("actions/download-artifact")
    assert descarga["continue-on-error"] is True
    assert descarga["with"] == {
        "name": "${{ inputs.artefacto }}",
        "path": "${{ runner.temp }}/artefacto",
    }


def test_el_token_se_pide_al_final_solo_con_los_permisos_de_la_seccion_1_5() -> None:
    pasos = _pasos()
    [token] = _de("actions/create-github-app-token")
    assert pasos.index(token) == len(pasos) - 2
    assert token["with"] == {
        "client-id": "${{ inputs.app-client-id }}",
        "private-key": "${{ secrets.MENAIROS_APP_PRIVATE_KEY }}",
        **PERMISOS_DEL_TOKEN,
    }
    texto = WORKFLOW.read_text(encoding="utf-8")
    assert texto.count("secrets.MENAIROS_APP_PRIVATE_KEY") == 1


VERSION = "La versión de Menairos (job.workflow_sha)"


def test_el_token_solo_llega_al_paso_de_publicar() -> None:
    """El de la App, solo en publicar; antes, solo el github.token de lectura del
    job, y solo en el paso de versión, que lee menairos.toml por la API (T-07)."""
    *antes, publicar = _pasos()
    assert publicar["env"]["GH_TOKEN"] == "${{ steps.token.outputs.token }}"
    assert "if" not in publicar and "continue-on-error" not in publicar
    for paso in antes:
        assert "GITHUB_TOKEN" not in str(paso) and "steps.token" not in str(paso)
        if paso.get("name") == VERSION:
            assert paso["env"]["GH_TOKEN"] == "${{ github.token }}"
        else:
            assert "GH_TOKEN" not in str(paso) and "github.token" not in str(paso)
    assert [p.get("name") for p in antes].count(VERSION) == 1
    assert _job()["permissions"] == {"contents": "read"}


def test_ningun_run_interpola_expresiones_ni_lanza_nada_del_proyecto() -> None:
    for paso in _pasos():
        if "run" not in paso:
            continue
        orden = paso["run"]
        assert "${{" not in orden
        sin_rutas = orden.replace(INSTALACION, "").replace(CLI, "")
        assert not PROHIBIDAS.search(sin_rutas), sin_rutas
        assert "working-directory" not in paso


def _opciones_de_publicar(capsys: pytest.CaptureFixture[str]) -> set[str]:
    with pytest.raises(SystemExit):
        cli.main(["publicar", "--help"])
    return set(re.findall(r"(?<![\w-])--[a-z]+", capsys.readouterr().out))


def test_las_opciones_que_pasa_existen_en_publicar_y_estan_todas(
    capsys: pytest.CaptureFixture[str],
) -> None:
    publicar = _pasos()[-1]["run"]
    assert f'"{CLI}" publicar "${{opciones[@]}}"' in publicar
    pasadas = set(re.findall(r"(?<![\w-])--[a-z]+", publicar))
    existentes = _opciones_de_publicar(capsys)
    assert pasadas <= existentes
    obligatorias = {
        "--repo",
        "--issue",
        "--tarea",
        "--papel",
        "--intento",
        "--hito",
        "--main",
        "--ejecucion",
        "--artefacto",
    }
    assert pasadas == obligatorias | {"--cabeza", "--revisada"}
    assert 'if [ -n "$ENTRADA_CABEZA" ]' in publicar
    assert 'if [ -n "$ENTRADA_REVISADA" ]' in publicar


@pytest.mark.parametrize(
    "entrada",
    ["issue", "tarea", "papel", "intento", "hito", "main", "cabeza", "revisada"],
)
def test_cada_entrada_llega_por_env(entrada: str) -> None:
    publicar = _pasos()[-1]
    variable = f"ENTRADA_{entrada.upper()}"
    assert publicar["env"][variable] == f"${{{{ inputs.{entrada} }}}}"
    assert f'"${variable}"' in publicar["run"]
