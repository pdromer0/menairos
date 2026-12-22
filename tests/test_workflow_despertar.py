"""Tests del workflow ``despertar-prs.yml`` y del fino ``despertar`` (#193).

Tras cada fusión en main, el fino lanza el job de fusión de cada PR abierto de
la App con algo que hacer: sale del ``seguimiento`` de un push a la rama por
defecto (``workflow_run``), las fusiones de la matriz no admiten sesión y solo
la corrección la lleva, como el fino ``fusion``. El reutilizable solo lee. El
paso que decide se ejecuta con bash y un ``menairos`` falso.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from menairos import pr_rounds, pr_wake
from menairos.environment import actions

WORKFLOWS = Path(__file__).parents[1] / ".github" / "workflows"
WORKFLOW = WORKFLOWS / "despertar-prs.yml"
FUSIONAR = WORKFLOWS / "fusionar.yml"
SHA_FINO = "d4" * 20
[DESPERTAR] = [w for w in actions.THIN_WORKFLOWS if w.name == "despertar"]
[FUSION] = [w for w in actions.THIN_WORKFLOWS if w.name == "fusion"]
FINO = yaml.safe_load(actions.render(DESPERTAR, "3.1.0-dev", SHA_FINO))
FINO_FUSION = yaml.safe_load(actions.render(FUSION, "3.1.0-dev", SHA_FINO))
DECIDIR = "Decidir (menairos despertar)"
LECTURA = {
    "actions": "read",
    "checks": "read",
    "contents": "read",
    "issues": "read",
    "pull-requests": "read",
}
UNA = "1" * 40
OTRA = "2" * 40


def _workflow() -> dict[Any, Any]:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _paso(nombre: str) -> dict[str, Any]:
    [paso] = [
        p for p in _workflow()["jobs"]["despertar"]["steps"] if p.get("name") == nombre
    ]
    return paso


# ── El fino ─────────────────────────────────────────────────────────────────


def test_el_fino_sale_del_seguimiento_de_un_push_a_main() -> None:
    assert FINO[True] == {
        "workflow_run": {"workflows": ["seguimiento"], "types": ["completed"]}
    }
    assert FINO["permissions"] == {}
    condicion = " ".join(FINO["jobs"]["listar"]["if"].split())
    assert condicion == (
        "github.event.workflow_run.event == 'push' "
        "&& github.event.workflow_run.head_branch "
        "== github.event.repository.default_branch "
        "&& github.event.workflow_run.head_repository.full_name == github.repository"
    )
    # El seguimiento sí se lanza con ese push.
    seguimiento = yaml.safe_load(
        actions.render(
            next(w for w in actions.THIN_WORKFLOWS if w.name == "seguimiento"),
            "3.1.0-dev",
            SHA_FINO,
        )
    )
    assert "push" in seguimiento[True]


def test_el_fino_lista_y_lanza_las_fusiones_y_una_correccion() -> None:
    assert list(FINO["jobs"]) == [
        "listar",
        "fusionar",
        "corregir",
        "sesion",
        "publicar",
    ]
    listar = FINO["jobs"]["listar"]
    assert listar["uses"] == (
        f"pdromer0/menairos/.github/workflows/despertar-prs.yml@{SHA_FINO}"
    )
    assert listar["permissions"] == LECTURA
    assert "secrets" not in listar and "with" not in listar


def test_la_matriz_de_fusiones_no_admite_sesion() -> None:
    job = FINO["jobs"]["fusionar"]
    assert job["needs"] == "listar"
    assert job["strategy"] == {
        "fail-fast": False,
        "matrix": {"sha": "${{ fromJSON(needs.listar.outputs.fusiones) }}"},
    }
    # Una matriz vacía es un error de GitHub: el if la evita.
    assert job["if"] == (
        "needs.listar.outputs.fusiones != '' && needs.listar.outputs.fusiones != '[]'"
    )
    assert job["uses"] == f"pdromer0/menairos/.github/workflows/fusionar.yml@{SHA_FINO}"
    assert job["with"]["evento"] == pr_wake.NO_SESSION
    assert pr_wake.NO_SESSION not in pr_rounds.SESSION_EVENTS
    assert job["with"]["sha"] == "${{ matrix.sha }}"
    assert "relanzar" not in job["with"]
    assert job["permissions"] == FINO_FUSION["jobs"]["fusionar"]["permissions"]


def test_la_correccion_es_la_del_fino_fusion_con_su_workflow_run() -> None:
    job = FINO["jobs"]["corregir"]
    assert job["if"] == "needs.listar.outputs.correccion != ''"
    assert job["with"]["evento"] == "${{ github.event_name }}"
    assert job["with"]["sha"] == "${{ needs.listar.outputs.correccion }}"
    assert pr_wake.EVENT in pr_rounds.SESSION_EVENTS
    assert job["uses"] == FINO_FUSION["jobs"]["fusionar"]["uses"]
    assert job["secrets"] == FINO_FUSION["jobs"]["fusionar"]["secrets"]
    # sesion y publicar, los del fino fusion con corregir en vez de fusionar.
    for nombre in ("sesion", "publicar"):
        texto = json.dumps(FINO_FUSION["jobs"][nombre])
        texto = texto.replace("needs.fusionar", "needs.corregir")
        texto = texto.replace('"fusionar"', '"corregir"')
        assert FINO["jobs"][nombre] == json.loads(texto)


# ── El reutilizable ─────────────────────────────────────────────────────────


def test_el_reutilizable_solo_lee_y_no_pide_la_app() -> None:
    datos = _workflow()
    assert datos["permissions"] == {}
    llamada = datos[True]["workflow_call"]
    assert "secrets" not in llamada and "inputs" not in llamada
    assert set(llamada["outputs"]) == {"fusiones", "correccion"}
    [job] = datos["jobs"].values()
    assert job["permissions"] == LECTURA
    assert "concurrency" not in job
    texto = WORKFLOW.read_text(encoding="utf-8")
    assert "create-github-app-token" not in texto
    assert "MENAIROS_APP_PRIVATE_KEY" not in texto
    assert job["env"] == {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "core.hooksPath",
        "GIT_CONFIG_VALUE_0": "/dev/null",
    }


def test_los_pasos_comunes_son_los_de_fusionar() -> None:
    """El checkout del proyecto, la CLI y su versión, como en el job de fusión."""
    fusionar = yaml.safe_load(FUSIONAR.read_text(encoding="utf-8"))
    suyos = {p["name"]: p for p in fusionar["jobs"]["decidir"]["steps"]}
    for paso in _workflow()["jobs"]["despertar"]["steps"]:
        if paso["name"] != DECIDIR:
            assert paso == suyos[paso["name"]]


# ── El paso que decide ──────────────────────────────────────────────────────

JQ = shutil.which("jq")
BASH = shutil.which("bash") or "/bin/bash"
requiere_jq = pytest.mark.skipif(JQ is None, reason="sin jq en esta máquina")


def _decidir(
    tmp_path: Path, datos: dict[str, Any] | str
) -> tuple[int, dict[str, str], str]:
    bin_ = tmp_path / "menairos" / ".venv" / "bin"
    bin_.mkdir(parents=True)
    respuesta = tmp_path / "respuesta.json"
    respuesta.write_text(
        datos if isinstance(datos, str) else json.dumps(datos), "utf-8"
    )
    cli = bin_ / "menairos"
    cli.write_text(
        f'#!/bin/sh\necho "$*" >> "{tmp_path}/llamadas"\ncat "{respuesta}"\n',
        encoding="utf-8",
    )
    cli.chmod(0o755)
    temporal, salida = tmp_path / "t", tmp_path / "salida"
    temporal.mkdir()
    camino = os.pathsep.join(
        dict.fromkeys([str(Path(JQ or "/usr/bin/jq").parent), "/usr/bin", "/bin"])
    )
    hecho = subprocess.run(
        [BASH, "--noprofile", "--norc", "-eo", "pipefail", "-c", _paso(DECIDIR)["run"]],
        cwd=tmp_path,
        env={
            "PATH": camino,
            "GITHUB_WORKSPACE": str(tmp_path),
            "GITHUB_OUTPUT": str(salida),
            "GITHUB_STEP_SUMMARY": str(tmp_path / "resumen"),
            "GITHUB_REPOSITORY": "ejemplo/ejemplo",
            "RUNNER_TEMP": str(temporal),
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


def _candidato(sha: str, pr: int, accion: str, motivo: str) -> dict[str, Any]:
    return {"pr": pr, "sha": sha, "accion": accion, "motivo": motivo}


@requiere_jq
def test_decidir_da_las_cabezas_de_las_fusiones_y_la_correccion(
    tmp_path: Path,
) -> None:
    datos = {
        "fusiones": [
            _candidato(UNA, 3, "actualizar", "desfasada"),
            _candidato(OTRA, 4, "relanzar", "check-ausente"),
        ],
        "correccion": _candidato("3" * 40, 5, "corregir", "en-conflicto"),
        "espera": ["#6: su corrección espera"],
    }
    codigo, salidas, log = _decidir(tmp_path, datos)
    assert codigo == 0, log
    assert salidas == {
        "fusiones": json.dumps([UNA, OTRA], separators=(",", ":")),
        "correccion": "3" * 40,
    }
    assert "#6: su corrección espera" in log
    llamadas = (tmp_path / "llamadas").read_text(encoding="utf-8")
    assert llamadas.strip() == "despertar --repo ejemplo/ejemplo --raiz proyecto"


@requiere_jq
def test_sin_nada_que_hacer_no_lanza_nada(tmp_path: Path) -> None:
    datos = {"fusiones": [], "correccion": None, "espera": []}
    codigo, salidas, _ = _decidir(tmp_path, datos)
    assert (codigo, salidas) == (0, {"fusiones": "[]", "correccion": ""})


@requiere_jq
@pytest.mark.parametrize(
    "datos",
    [
        {
            "fusiones": [_candidato("x" * 40, 3, "actualizar", "desfasada")],
            "correccion": None,
            "espera": [],
        },
        {
            "fusiones": [],
            "correccion": _candidato("abc", 5, "corregir", "en-conflicto"),
            "espera": [],
        },
        "no es json",
    ],
)
def test_una_cabeza_rara_no_llega_a_las_salidas(
    tmp_path: Path, datos: dict[str, Any] | str
) -> None:
    codigo, salidas, _ = _decidir(tmp_path, datos)
    assert codigo != 0 and salidas == {}
