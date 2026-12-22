"""Tests del workflow ``regenerar-seguimiento.yml`` y del fino (T-12).

El reutilizable no ejecuta nada del proyecto, decide con ``github.token`` de
solo lectura y pide el token de la App al final, solo con ``issues`` y solo si
hay algo que escribir. Los pasos que deciden y escriben se ejecutan con bash y
un ``menairos`` falso.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from menairos.environment import actions, actions_policy

WORKFLOWS = Path(__file__).parents[1] / ".github" / "workflows"
WORKFLOW = WORKFLOWS / "regenerar-seguimiento.yml"
SHA_FINO = "c7" * 20
[SEGUIMIENTO] = [w for w in actions.THIN_WORKFLOWS if w.name == "seguimiento"]
TEXTO_FINO = actions.render(SEGUIMIENTO, "3.1.0-dev", SHA_FINO)
FINO = yaml.safe_load(TEXTO_FINO)
ACCIONES = {
    "actions/checkout": ("3d3c42e5aac5ba805825da76410c181273ba90b1", "v7.0.1"),
    "astral-sh/setup-uv": ("36300bab3f61b84e19f32b6bd26b7897f3c7e951", "v10.4.2"),
    "actions/create-github-app-token": (
        "f418cff399f7aef4c2f0ad47e25ca7a6abbdd6fc",
        "v3.4.0",
    ),
}
VERSION = "La versión de Menairos (job.workflow_sha)"
DECIDIR = "Decidir (menairos seguimiento)"
TOKEN = "Token de la App"
ESCRIBIR = "Escribir (menairos seguimiento --aplicar)"
LECTURA = {
    "checks": "read",
    "contents": "read",
    "issues": "read",
    "pull-requests": "read",
}


def _workflow() -> dict[Any, Any]:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _job() -> dict[str, Any]:
    return _workflow()["jobs"]["seguimiento"]


def _pasos() -> list[dict[str, Any]]:
    return _job()["steps"]


def _paso(nombre: str) -> dict[str, Any]:
    [paso] = [p for p in _pasos() if p.get("name") == nombre]
    return paso


# ── El reutilizable ─────────────────────────────────────────────────────────


def test_solo_lo_llama_otro_workflow_con_la_clave_de_la_app() -> None:
    llamada = _workflow()[True]["workflow_call"]
    assert set(llamada["inputs"]) == {"hito", "app-client-id"}
    assert llamada["secrets"] == {"MENAIROS_APP_PRIVATE_KEY": {"required": True}}
    assert list(_workflow()["jobs"]) == ["seguimiento"]
    assert WORKFLOW.read_text(encoding="utf-8").count("secrets.") == 1


def test_una_a_la_vez_y_sin_perder_ninguna() -> None:
    assert _job()["concurrency"] == {
        "group": "menairos-seguimiento",
        "cancel-in-progress": False,
        "queue": "max",
    }


def test_el_github_token_solo_lee_y_no_corre_hooks() -> None:
    assert _workflow()["permissions"] == {}
    assert _job()["permissions"] == LECTURA
    assert _job()["env"] == {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "core.hooksPath",
        "GIT_CONFIG_VALUE_0": "/dev/null",
    }


def test_el_token_de_la_app_solo_con_issues_y_solo_si_hay_que_escribir() -> None:
    paso = _paso(TOKEN)
    assert paso["if"] == "steps.decidir.outputs.escribir == 'true'"
    permisos = {k: v for k, v in paso["with"].items() if k.startswith("permission-")}
    assert permisos == {"permission-issues": "write"}
    assert "repositories" not in paso["with"] and "owner" not in paso["with"]
    assert _paso(ESCRIBIR)["if"] == paso["if"]


def test_el_token_de_la_app_solo_llega_a_escribir() -> None:
    nombres = [p.get("name") for p in _pasos()]
    assert nombres.index(VERSION) < nombres.index(DECIDIR) < nombres.index(TOKEN)
    assert nombres.index(TOKEN) < nombres.index(ESCRIBIR)
    app = "${{ steps.token.outputs.token }}"
    con_app = [p["name"] for p in _pasos() if p.get("env", {}).get("GH_TOKEN") == app]
    assert con_app == [ESCRIBIR]
    lectura = "${{ github.token }}"
    con_lectura = [
        p["name"] for p in _pasos() if p.get("env", {}).get("GH_TOKEN") == lectura
    ]
    assert con_lectura == [VERSION, DECIDIR]


def test_no_ejecuta_nada_del_proyecto() -> None:
    """Solo la CLI del commit de Menairos; el proyecto, solo como --raiz."""
    ordenes = "\n".join(p.get("run", "") for p in _pasos())
    assert "scripts/" not in ordenes and "pre-commit" not in ordenes
    sincroniza = re.findall(r"uv (?:sync|run)[^\n]*", ordenes)
    assert sincroniza == [
        'uv sync --directory "$GITHUB_WORKSPACE/menairos" --locked --no-dev --no-config'
    ]
    for linea in ordenes.split("\n"):
        if "proyecto" in linea and not linea.strip().startswith("#"):
            assert "--raiz proyecto" in linea, linea
    for paso in _pasos():
        assert "working-directory" not in paso
        assert "${{" not in paso.get("run", "")


def test_cada_accion_va_fijada_por_su_sha_con_su_version() -> None:
    texto = WORKFLOW.read_text(encoding="utf-8")
    usadas = re.findall(r"^\s*uses:\s*(\S+)(.*)$", texto, flags=re.MULTILINE)
    assert usadas
    for uso, comentario in usadas:
        accion, sha = uso.split("@")
        assert ACCIONES[accion] == (sha, comentario.strip().removeprefix("# "))
    [proyecto, menairos] = [
        p for p in _pasos() if "uses" in p and "checkout" in p["uses"]
    ]
    assert proyecto["with"] == {
        "ref": "${{ github.event.repository.default_branch }}",
        "path": "proyecto",
        "persist-credentials": False,
    }
    assert menairos["with"]["ref"] == "${{ job.workflow_sha }}"
    assert menairos["with"]["persist-credentials"] is False


# ── El fino ─────────────────────────────────────────────────────────────────


def test_los_eventos_del_fino_sin_nada_de_pull_request() -> None:
    eventos = FINO[True]
    assert set(eventos) == {"issues", "workflow_run", "workflow_dispatch", "push"}
    # Cada fusión en main (#193): de ese seguimiento sale el fino despertar.
    assert eventos["push"] == {"branches": ["main"]}
    assert eventos["issues"] == {
        "types": ["labeled", "unlabeled", "closed", "reopened"]
    }
    assert eventos["workflow_run"] == {
        "workflows": [
            "ci",
            "implementar",
            "revisar",
            "politica",
            "fusion",
            "orquestador",
            "repaso",
        ],
        "types": ["completed"],
    }
    assert set(eventos["workflow_dispatch"]["inputs"]) == {"hito"}
    assert SEGUIMIENTO.path not in actions_policy.WORKFLOWS


def test_el_fino_filtra_quien_lo_lanza() -> None:
    [job] = FINO["jobs"].values()
    condicion = " ".join(job["if"].split())
    assert condicion == (
        "(github.event_name == 'workflow_dispatch' "
        "&& github.actor == github.repository_owner) "
        "|| (github.event_name == 'issues' "
        "&& (github.event.sender.login == github.repository_owner "
        "|| (github.event.sender.login == 'menairos-agente[bot]' "
        "&& github.event.sender.id == 362780672))) "
        "|| (github.event_name == 'workflow_run' "
        "&& github.event.workflow_run.conclusion != 'skipped' "
        "&& github.event.workflow_run.head_repository.full_name == github.repository) "
        "|| (github.event_name == 'push' "
        "&& github.ref_name == github.event.repository.default_branch)"
    )


def test_el_fino_llama_al_reutilizable_fijado_y_solo_con_lectura() -> None:
    assert FINO["name"] == "seguimiento" and FINO["permissions"] == {}
    [job] = FINO["jobs"].values()
    assert job["permissions"] == LECTURA
    assert job["uses"] == (
        f"pdromer0/menairos/.github/workflows/regenerar-seguimiento.yml@{SHA_FINO}"
    )
    assert set(job["with"]) == {"hito", "app-client-id"}
    assert job["secrets"] == {
        "MENAIROS_APP_PRIVATE_KEY": "${{ secrets.MENAIROS_APP_PRIVATE_KEY }}"
    }


# ── Los pasos, con bash y un menairos falso ─────────────────────────────────

FALSO = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$FALSO_LLAMADAS"
cat "$FALSO_SALIDA"
exit "$FALSO_CODIGO"
"""


def corre(
    tmp_path: Path,
    paso: str,
    salida: Any,
    codigo: int = 0,
    **entorno: str,
) -> tuple[subprocess.CompletedProcess[str], list[str], str, str]:
    """El ``run`` de ``paso``, con un ``PATH`` cerrado (lecciones)."""
    binarios = tmp_path / "bin"
    binarios.mkdir()
    for programa in ("bash", "cat", "jq"):
        origen = shutil.which(programa)
        assert origen
        (binarios / programa).symlink_to(origen)
    falso = tmp_path / "menairos" / ".venv" / "bin" / "menairos"
    falso.parent.mkdir(parents=True)
    falso.write_text(FALSO, encoding="utf-8")
    falso.chmod(0o755)
    (tmp_path / "salida.json").write_text(json.dumps(salida), encoding="utf-8")
    entorno_final = {
        "PATH": str(binarios),
        "GITHUB_WORKSPACE": str(tmp_path),
        "GITHUB_REPOSITORY": "ejemplo/ejemplo",
        "GITHUB_RUN_ID": "99",
        "GITHUB_OUTPUT": str(tmp_path / "output"),
        "GITHUB_STEP_SUMMARY": str(tmp_path / "resumen"),
        "RUNNER_TEMP": str(tmp_path),
        "FALSO_LLAMADAS": str(tmp_path / "llamadas"),
        "FALSO_SALIDA": str(tmp_path / "salida.json"),
        "FALSO_CODIGO": str(codigo),
        **entorno,
    }
    hecho = subprocess.run(
        ["bash", "-e", "-c", _paso(paso)["run"]],
        cwd=tmp_path,
        env=entorno_final,
        capture_output=True,
        text=True,
        check=False,
    )
    leidos = []
    for nombre in ("llamadas", "output", "resumen"):
        ruta = tmp_path / nombre
        leidos.append(ruta.read_text(encoding="utf-8") if ruta.exists() else "")
    return hecho, leidos[0].splitlines(), leidos[1], leidos[2]


DECISION = {
    "escribir": True,
    "hitos": [
        {
            "hito": 2,
            "accion": "crear",
            "issue": None,
            "repetidos": [],
            "avisos": ["un aviso"],
        }
    ],
}


@pytest.mark.parametrize(("hito", "opcion"), [("", ""), ("2", " --hito 2")])
def test_decidir_pasa_el_hito_y_deja_si_hay_que_escribir(
    tmp_path: Path, hito: str, opcion: str
) -> None:
    hecho, llamadas, salida, resumen = corre(
        tmp_path, DECIDIR, DECISION, ENTRADA_HITO=hito
    )
    assert hecho.returncode == 0, hecho.stderr
    assert llamadas == [f"seguimiento --repo ejemplo/ejemplo --raiz proyecto{opcion}"]
    assert salida == "escribir=true\n"
    assert "::warning title=Seguimiento::un aviso" in hecho.stdout
    assert "- hito 2: `crear`, issue nuevo" in resumen


def test_si_la_orden_falla_el_paso_falla_sin_pedir_escritura(tmp_path: Path) -> None:
    hecho, _, salida, _ = corre(tmp_path, DECIDIR, {}, codigo=2, ENTRADA_HITO="")
    assert hecho.returncode != 0 and salida == ""


def test_escribir_aplica_la_decision_con_la_ejecucion(tmp_path: Path) -> None:
    respuesta = {"hitos": [{"hito": 2, "hecho": "creado", "issue": 5, "avisos": []}]}
    hecho, llamadas, _, resumen = corre(tmp_path, ESCRIBIR, respuesta)
    assert hecho.returncode == 0, hecho.stderr
    assert llamadas == [
        "seguimiento --repo ejemplo/ejemplo --aplicar "
        f"{tmp_path}/decision.json --ejecucion 99"
    ]
    assert "hito 2: creado, issue 5" in hecho.stdout
    assert "- hito 2: creado (#5)" in resumen


@pytest.mark.parametrize(
    ("hito", "vale"),
    [("", True), ("0", True), ("12", True), ("01", False), ("2; rm", False)],
)
def test_las_entradas(tmp_path: Path, hito: str, vale: bool) -> None:
    hecho, *_ = corre(tmp_path, "Entradas", {}, ENTRADA_HITO=hito)
    assert (hecho.returncode == 0) is vale
