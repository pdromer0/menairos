"""Tests del workflow ``calcular-politica.yml`` y del fino ``politica`` (T-09).

El reutilizable no ejecuta nada del proyecto (ni su ``uv sync``, ni sus scripts,
ni sus hooks), decide con ``github.token`` de solo lectura y pide el token de la
App al final, solo con ``checks`` y ``pull_requests`` en escritura (A0 de T-09).
El paso que decide se ejecuta con bash y un ``menairos`` falso.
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
WORKFLOW = WORKFLOWS / "calcular-politica.yml"
SHA_FINO = "b5" * 20
[POLITICA] = [w for w in actions.THIN_WORKFLOWS if w.name == "politica"]
FINO = yaml.safe_load(actions.render(POLITICA, "3.1.0-dev", SHA_FINO))
ACCIONES = {
    "actions/checkout": ("3d3c42e5aac5ba805825da76410c181273ba90b1", "v7.0.1"),
    "astral-sh/setup-uv": ("36300bab3f61b84e19f32b6bd26b7897f3c7e951", "v10.4.2"),
    "actions/create-github-app-token": (
        "f418cff399f7aef4c2f0ad47e25ca7a6abbdd6fc",
        "v3.4.0",
    ),
}
DECIDIR = "Decidir (menairos politica)"
TOKEN = "Token de la App"
ESCRIBIR = "Escribir (menairos politica --aplicar)"
FALLO = "Sin decisión (menairos politica --fallo)"
VERSION = "La versión de Menairos (job.workflow_sha)"
SHA = "89abcdef0123456789abcdef0123456789abcdef"


def _workflow() -> dict[Any, Any]:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _job() -> dict[str, Any]:
    return _workflow()["jobs"]["calcular"]


def _pasos() -> list[dict[str, Any]]:
    return _job()["steps"]


def _paso(nombre: str) -> dict[str, Any]:
    [paso] = [p for p in _pasos() if p.get("name") == nombre]
    return paso


# ── Forma del reutilizable ──────────────────────────────────────────────────


def test_solo_lo_llama_otro_workflow_con_la_clave_de_la_app() -> None:
    llamada = _workflow()[True]["workflow_call"]
    assert set(llamada["inputs"]) == {"pr", "sha", "app-client-id"}
    assert llamada["secrets"] == {"MENAIROS_APP_PRIVATE_KEY": {"required": True}}
    assert list(_workflow()["jobs"]) == ["calcular"]
    texto = WORKFLOW.read_text(encoding="utf-8")
    assert texto.count("secrets.") == 1  # solo en el paso del token


def test_el_job_no_se_llama_politica() -> None:
    """Un check «politica» de GitHub Actions confundiría al de la App."""
    assert _job()["name"] != "politica"


def test_el_github_token_solo_lee_y_no_corre_hooks() -> None:
    assert _workflow()["permissions"] == {}
    assert _job()["permissions"] == {
        "contents": "read",
        "issues": "read",
        "pull-requests": "read",
    }
    assert _job()["env"] == {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "core.hooksPath",
        "GIT_CONFIG_VALUE_0": "/dev/null",
    }


def test_el_token_de_la_app_solo_con_checks_y_pull_requests() -> None:
    """§1.5: pull_requests basta para asignar el PR (A0); issues da 403."""
    con = _paso(TOKEN)["with"]
    permisos = {k: v for k, v in con.items() if k.startswith("permission-")}
    assert permisos == {
        "permission-checks": "write",
        "permission-pull-requests": "write",
    }
    assert con["private-key"] == "${{ secrets.MENAIROS_APP_PRIVATE_KEY }}"


def test_el_token_de_la_app_va_despues_de_decidir() -> None:
    nombres = [p.get("name") for p in _pasos()]
    assert nombres.index(DECIDIR) < nombres.index(TOKEN)
    assert nombres.index(TOKEN) < nombres.index(ESCRIBIR) < nombres.index(FALLO)
    assert nombres.index(VERSION) < nombres.index(DECIDIR)
    assert nombres[0] == "Commit de Menairos"


def test_el_token_de_la_app_solo_llega_a_escribir() -> None:
    app = "${{ steps.token.outputs.token }}"
    con_app = [p["name"] for p in _pasos() if p.get("env", {}).get("GH_TOKEN") == app]
    assert con_app == [ESCRIBIR, FALLO]
    lectura = "${{ github.token }}"
    con_lectura = [
        p["name"] for p in _pasos() if p.get("env", {}).get("GH_TOKEN") == lectura
    ]
    assert con_lectura == [VERSION, DECIDIR]


def test_cada_accion_va_fijada_por_su_sha_con_su_version() -> None:
    texto = WORKFLOW.read_text(encoding="utf-8")
    usadas = re.findall(r"^\s*uses:\s*(\S+)(.*)$", texto, flags=re.MULTILINE)
    assert usadas
    for uso, comentario in usadas:
        accion, sha = uso.split("@")
        assert ACCIONES[accion] == (sha, comentario.strip().removeprefix("# "))


def test_saca_la_rama_por_defecto_con_todas_las_ramas_y_sin_credenciales() -> None:
    [proyecto, menairos] = [
        p for p in _pasos() if "uses" in p and "checkout" in p["uses"]
    ]
    assert proyecto["with"] == {
        "ref": "${{ github.event.repository.default_branch }}",
        "path": "proyecto",
        "fetch-depth": 0,
        "persist-credentials": False,
    }
    assert menairos["with"]["ref"] == "${{ job.workflow_sha }}"
    assert menairos["with"]["persist-credentials"] is False
    assert "pull_request.head" not in WORKFLOW.read_text(encoding="utf-8")


def test_no_ejecuta_nada_del_proyecto() -> None:
    for paso in _pasos():
        orden = str(paso.get("run", ""))
        assert "scripts/" not in orden and "uv run" not in orden, paso["name"]
        assert "proyecto/" not in orden, paso["name"]
        if "uv sync" in orden:
            assert '--directory "$GITHUB_WORKSPACE/menairos"' in orden
            assert "--locked --no-dev --no-config" in orden
        if re.search(r"\b(politica|sesion) ", orden):
            assert '"$GITHUB_WORKSPACE/menairos/.venv/bin/menairos" ' in orden


def test_ningun_run_interpola_expresiones() -> None:
    for paso in _pasos():
        if "run" in paso:
            assert "${{" not in paso["run"], paso["name"]


def test_escribir_y_el_token_dependen_de_la_decision() -> None:
    assert "steps.decidir.outputs.accion == 'retener'" in _paso(ESCRIBIR)["if"]
    assert "steps.decidir.outputs.accion == 'pasar'" in _paso(ESCRIBIR)["if"]
    assert "nada" not in _paso(ESCRIBIR)["if"] and "nada" not in _paso(TOKEN)["if"]
    assert "steps.decidir.outputs.fallo == 'true'" in _paso(TOKEN)["if"]
    assert "steps.decidir.outputs.fallo == 'true'" in _paso(FALLO)["if"]


def test_cualquier_fallo_antes_de_escribir_deja_politica_en_failure() -> None:
    """Un success viejo no se queda en la cabeza (/code-review de T-09)."""
    for nombre in (TOKEN, FALLO):
        condicion = _paso(nombre)["if"]
        assert condicion.startswith("always() && ")
        assert "failure()" in condicion
        assert "steps.decidir.outputs.rechazado != 'true'" in condicion
    assert "steps.token.outcome == 'success'" in _paso(FALLO)["if"]
    assert "always()" not in _paso(ESCRIBIR).get("if", "")


def _opciones(capsys: pytest.CaptureFixture[str], *orden: str) -> set[str]:
    with pytest.raises(SystemExit):
        cli.main([*orden, "--help"])
    return set(re.findall(r"(?<![\w-])--[a-z]+", capsys.readouterr().out))


def test_las_opciones_de_politica_existen(capsys: pytest.CaptureFixture[str]) -> None:
    validas = _opciones(capsys, "politica")
    for nombre in (DECIDIR, ESCRIBIR, FALLO):
        pasadas = set(re.findall(r"(?<![\w-])--[a-z]+", _paso(nombre)["run"]))
        assert pasadas <= validas, nombre


# ── El fino ─────────────────────────────────────────────────────────────────


def test_el_fino_se_lanza_con_cada_cabeza_y_con_las_etiquetas() -> None:
    assert FINO[True] == {
        "pull_request_target": {
            "types": ["opened", "synchronize", "reopened", "labeled", "unlabeled"]
        }
    }
    assert FINO["permissions"] == {}


def test_el_fino_solo_corre_para_la_app_y_con_aprobado_pedro() -> None:
    [job] = FINO["jobs"].values()
    condicion = " ".join(job["if"].split())
    assert "github.event.pull_request.user.login == 'menairos-agente[bot]'" in condicion
    assert "github.event.pull_request.user.id == 362780672" in condicion
    assert (
        "github.event.pull_request.head.repo.full_name == github.repository"
        in condicion
    )
    assert (
        "github.event.pull_request.base.ref == github.event.repository.default_branch"
        in condicion
    )
    assert "github.event.label.name == 'aprobado-pedro'" in condicion
    assert "github.event.action != 'labeled'" in condicion
    assert "github.event.action != 'unlabeled'" in condicion


def test_la_concurrencia_va_en_el_job_por_pr_y_sin_cortar() -> None:
    """En el job, tras su if: una etiqueta ajena no cancela la pendiente."""
    assert "concurrency" not in FINO
    [job] = FINO["jobs"].values()
    assert job["concurrency"] == {
        "group": "politica-pr-${{ github.event.pull_request.number }}",
        "cancel-in-progress": False,
    }


def test_el_fino_llama_al_reutilizable_con_sus_entradas() -> None:
    [job] = FINO["jobs"].values()
    assert job["uses"] == (
        f"pdromer0/menairos/.github/workflows/calcular-politica.yml@{SHA_FINO}"
    )
    entradas = _workflow()[True]["workflow_call"]["inputs"]
    assert set(job["with"]) == set(entradas)
    assert job["with"]["pr"] == "${{ github.event.pull_request.number }}"
    assert job["with"]["sha"] == "${{ github.event.pull_request.head.sha }}"
    assert job["secrets"] == {
        "MENAIROS_APP_PRIVATE_KEY": "${{ secrets.MENAIROS_APP_PRIVATE_KEY }}"
    }
    assert job["permissions"] == _job()["permissions"]


def test_el_fino_no_se_llama_como_el_check() -> None:
    [nombre] = FINO["jobs"]
    assert nombre != "politica"


# ── El paso que decide, ejecutado ───────────────────────────────────────────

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

RETENER: dict[str, Any] = {
    "accion": "retener",
    "pr": 22,
    "sha": SHA,
    "main": "0" * 40,
    "motivos": ["critica", "rutas-protegidas"],
    "rutas": ["AGENTS.md"],
    "dependencias": [],
    "identidad": None,
    "aprobacion": None,
}


def _decidir(
    tmp_path: Path, datos: dict[str, Any] | str, codigo: int = 0
) -> tuple[int, dict[str, str], str]:
    cli_falsa = tmp_path / "menairos" / ".venv" / "bin" / "menairos"
    cli_falsa.parent.mkdir(parents=True)
    texto = datos if isinstance(datos, str) else json.dumps(datos)
    cli_falsa.write_text(
        f"#!/bin/sh\ncat <<'FIN'\n{texto}\nFIN\nexit {codigo}\n", encoding="utf-8"
    )
    cli_falsa.chmod(0o755)
    salida, resumen, temporal = (
        tmp_path / "salida",
        tmp_path / "resumen",
        tmp_path / "t",
    )
    temporal.mkdir()
    hecho = subprocess.run(
        [BASH, "--noprofile", "--norc", "-eo", "pipefail", "-c", _paso(DECIDIR)["run"]],
        cwd=tmp_path,
        env={
            "PATH": CAMINO,
            "GITHUB_WORKSPACE": str(tmp_path),
            "GITHUB_OUTPUT": str(salida),
            "GITHUB_STEP_SUMMARY": str(resumen),
            "GITHUB_REPOSITORY": "ejemplo/ejemplo",
            "RUNNER_TEMP": str(temporal),
            "ENTRADA_PR": "22",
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
@pytest.mark.parametrize("accion", ["retener", "pasar", "nada"])
def test_la_decision_da_su_accion(tmp_path: Path, accion: str) -> None:
    datos = RETENER | {"accion": accion}
    codigo, salidas, salida = _decidir(tmp_path, datos)
    assert (codigo, salidas) == (0, {"accion": accion})
    assert "critica, rutas-protegidas" in salida


@requiere_jq
def test_sin_poder_decidir_pide_el_failure(tmp_path: Path) -> None:
    codigo, salidas, _ = _decidir(tmp_path, "", codigo=2)
    assert (codigo, salidas) == (0, {"fallo": "true"})


@requiere_jq
def test_un_pr_que_no_es_de_la_app_pone_el_job_en_rojo_sin_escribir(
    tmp_path: Path,
) -> None:
    datos = {"accion": None, "motivo": "autor", "mensaje": "el PR no es de la App"}
    codigo, salidas, salida = _decidir(tmp_path, datos, codigo=1)
    assert codigo != 0 and salidas == {"rechazado": "true"}
    assert "el PR no es de la App" in salida


@requiere_jq
@pytest.mark.parametrize(
    "cambio",
    [
        {"accion": "aprobar"},
        {"accion": "retener; echo x"},
        {"pr": 23},
        {"motivos": ["$(id)"]},
    ],
)
def test_una_decision_rara_no_llega_a_las_salidas(
    tmp_path: Path, cambio: dict[str, Any]
) -> None:
    codigo, salidas, _ = _decidir(tmp_path, RETENER | cambio)
    assert codigo != 0
    assert salidas == {}
