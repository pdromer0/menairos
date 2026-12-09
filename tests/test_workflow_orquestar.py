"""Tests del orquestador en Actions (T-11, hito-1.md 3.1 y 3.4).

``orquestar.yml`` (el autor y la pausa, lo primero; y elegir, en la plaza),
``avisar-orquestador.yml`` (los avisos en el seguimiento) y el fino
``orquestador``. Se comprueban sobre el YAML y ejecutando sus pasos con bash y un
``menairos`` falso, sin lanzarlos: las ejecuciones reales van al anexo.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from menairos import tracking_sync
from menairos.environment import actions

WORKFLOWS = Path(__file__).parents[1] / ".github" / "workflows"
ORQUESTAR = WORKFLOWS / "orquestar.yml"
AVISAR = WORKFLOWS / "avisar-orquestador.yml"
PLANTILLA = (
    Path(__file__).parents[1]
    / "src"
    / "menairos"
    / "plantillas"
    / "workflows"
    / "orquestador.yml.plantilla"
)
LECTURA = {
    "actions": "read",
    "checks": "read",
    "contents": "read",
    "issues": "read",
    "pull-requests": "read",
}
SIN_HOOKS = {
    "GIT_CONFIG_COUNT": "1",
    "GIT_CONFIG_KEY_0": "core.hooksPath",
    "GIT_CONFIG_VALUE_0": "/dev/null",
}


def _yaml(ruta: Path) -> dict[Any, Any]:
    return yaml.safe_load(ruta.read_text(encoding="utf-8"))


def _paso(job: dict[str, Any], nombre: str) -> dict[str, Any]:
    [paso] = [
        p for p in job["steps"] if p.get("id") == nombre or p.get("name") == nombre
    ]
    return paso


ORQ = _yaml(ORQUESTAR)
EVENTO = ORQ["jobs"]["evento"]
ELEGIR = ORQ["jobs"]["elegir"]
AVI = _yaml(AVISAR)["jobs"]["avisar"]
FINO = _yaml(PLANTILLA)


# ── Lo primero: el autor y MENAIROS_PAUSA ────────────────────────────────────


def test_el_primer_job_no_saca_nada_ni_tiene_permisos() -> None:
    assert EVENTO["permissions"] == {}
    assert [p["id"] for p in EVENTO["steps"]] == ["filtro"]
    assert "uses" not in EVENTO["steps"][0]
    assert ELEGIR["needs"] == "evento"
    assert ELEGIR["if"] == "needs.evento.outputs.seguir == 'true'"


DUENO = {"REMITENTE": "pedro", "REMITENTE_ID": "7", "DUENO_TIPO": "User"}
APP = {"REMITENTE": "menairos-agente[bot]", "REMITENTE_ID": "362780672"}


def _filtro(tmp_path: Path, **entorno: str) -> tuple[str, str]:
    base = {
        "EVENTO": "issues",
        "ACCION": "",
        "ETIQUETA": "",
        "DE_TAREA": "true",
        "ISSUE": "5",
        "REMITENTE": "",
        "REMITENTE_ID": "",
        "ACTOR": "pedro",
        "ACTOR_DISPARO": "pedro",
        "DUENO": "pedro",
        "DUENO_ID": "7",
        "DUENO_TIPO": "User",
        "PAUSA": "",
        "GITHUB_OUTPUT": str(tmp_path / "output"),
        "GITHUB_STEP_SUMMARY": str(tmp_path / "resumen"),
        "PATH": "/usr/bin:/bin",
    }
    hecho = subprocess.run(
        ["bash", "-e", "-c", EVENTO["steps"][0]["run"]],
        env={**base, **entorno},
        capture_output=True,
        text=True,
        check=False,
    )
    assert hecho.returncode == 0, hecho.stderr
    salida = dict(
        linea.split("=", 1)
        for linea in (tmp_path / "output").read_text(encoding="utf-8").splitlines()
    )
    return salida["seguir"], salida["aviso"]


@pytest.mark.parametrize(
    ("entorno", "seguir"),
    [
        ({"EVENTO": "workflow_dispatch"}, "true"),
        ({"EVENTO": "workflow_dispatch", "ACTOR_DISPARO": "otra"}, "false"),
        ({"EVENTO": "workflow_dispatch", "ACTOR": "otra"}, "false"),
        ({"ACCION": "closed", **DUENO}, "true"),
        ({"ACCION": "closed", **APP}, "true"),
        ({"ACCION": "closed", **APP, "REMITENTE_ID": "1"}, "false"),
        ({"ACCION": "closed", "REMITENTE": "otra", "REMITENTE_ID": "9"}, "false"),
        ({"ACCION": "closed", **DUENO, "REMITENTE_ID": "8"}, "false"),
        ({"ACCION": "closed", **DUENO, "DUENO_TIPO": "Organization"}, "false"),
        ({"ACCION": "closed", **DUENO, "DE_TAREA": "false"}, "false"),
        ({"ACCION": "unlabeled", "ETIQUETA": "necesita-pedro", **DUENO}, "true"),
        ({"ACCION": "unlabeled", "ETIQUETA": "necesita-pedro", **APP}, "false"),
        ({"ACCION": "unlabeled", "ETIQUETA": "en-curso", **DUENO}, "false"),
        ({"ACCION": "labeled", "ETIQUETA": "necesita-pedro", **DUENO}, "false"),
        ({"EVENTO": "push", **DUENO}, "false"),
    ],
)
def test_solo_vale_el_autor_de_cada_evento(
    tmp_path: Path, entorno: dict[str, str], seguir: str
) -> None:
    assert _filtro(tmp_path, **entorno) == (seguir, "")


@pytest.mark.parametrize(
    ("pausa", "esperado"),
    [
        ("", ("true", "")),
        ("1", ("false", "")),
        ("si", ("false", "pausa-ilegible")),
        ("true", ("false", "pausa-ilegible")),
        ("(sin leer)", ("false", "pausa-ilegible")),
    ],
)
def test_la_pausa_para_y_falla_cerrado_si_no_se_entiende(
    tmp_path: Path, pausa: str, esperado: tuple[str, str]
) -> None:
    for evento in (
        {"EVENTO": "workflow_dispatch"},
        {"ACCION": "closed", **APP},
        {"ACCION": "unlabeled", "ETIQUETA": "necesita-pedro", **DUENO},
    ):
        assert _filtro(tmp_path, PAUSA=pausa, **evento) == esperado


def test_con_un_autor_que_no_vale_no_hay_aviso_de_pausa(tmp_path: Path) -> None:
    assert _filtro(tmp_path, ACCION="closed", PAUSA="si") == ("false", "")


def test_sin_la_entrada_la_pausa_no_se_puede_leer() -> None:
    entrada = ORQ[True]["workflow_call"]["inputs"]["pausa"]
    assert entrada["required"] is False
    assert entrada["default"] == "(sin leer)"
    assert FINO["jobs"]["orquestar"]["with"]["pausa"] == "${{ vars.MENAIROS_PAUSA }}"


# ── elegir: la plaza compartida ──────────────────────────────────────────────


def test_elegir_va_en_la_plaza_sin_cortar_y_en_cola() -> None:
    assert ELEGIR["concurrency"] == {
        "group": "menairos-plaza",
        "cancel-in-progress": False,
        "queue": "max",
    }


def test_elegir_lee_y_solo_escribe_issues_con_la_app() -> None:
    assert ELEGIR["permissions"] == LECTURA
    assert ELEGIR["env"] == SIN_HOOKS
    token = _paso(ELEGIR, "token")
    assert token["if"] == "steps.decidir.outputs.escribir == 'true'"
    assert {k for k in token["with"] if k.startswith("permission-")} == {
        "permission-issues"
    }
    assert token["with"]["permission-issues"] == "write"
    aplicar = _paso(ELEGIR, "aplicar")
    assert aplicar["env"] == {"GH_TOKEN": "${{ steps.token.outputs.token }}"}
    ids = [p.get("id") for p in ELEGIR["steps"]]
    # Decide, pide el token y pone en-curso en el mismo job, antes de soltar el grupo.
    assert ids.index("decidir") < ids.index("token") < ids.index("aplicar")


PROYECTO_EJECUTA = (
    r"(scripts/|uv run|uv sync --frozen|make |npm |pytest"
    r"|bash proyecto|proyecto/[^ ]*\.sh)"
)
"""Lo que ejecutaría algo del proyecto: sus scripts, su entorno o sus tests."""


@pytest.mark.parametrize("job", [ELEGIR, AVI])
def test_no_ejecuta_nada_del_proyecto(job: dict[str, Any]) -> None:
    for paso in job["steps"]:
        if str(paso.get("uses", "")).startswith("actions/checkout@"):
            assert paso["with"]["persist-credentials"] is False
        if "run" in paso:
            assert not re.search(PROYECTO_EJECUTA, paso["run"]), paso["name"]


FALSO = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$FALSO_LLAMADAS"
cat "$FALSO_SALIDA"
exit "$FALSO_CODIGO"
"""


def corre(
    tmp_path: Path,
    paso: dict[str, Any],
    salida: Any,
    codigo: int = 0,
    variables: dict[str, str] | None = None,
    **entorno: str,
) -> tuple[subprocess.CompletedProcess[str], list[str], dict[str, str]]:
    binarios = tmp_path / "bin"
    binarios.mkdir(exist_ok=True)
    for programa in ("bash", "cat", "jq", "date", "grep"):
        destino = binarios / programa
        if not destino.exists():
            origen = shutil.which(programa)
            assert origen
            destino.symlink_to(origen)
    falso = tmp_path / "menairos" / ".venv" / "bin" / "menairos"
    falso.parent.mkdir(parents=True, exist_ok=True)
    falso.write_text(FALSO, encoding="utf-8")
    falso.chmod(0o755)
    (tmp_path / "salida.json").write_text(
        salida if isinstance(salida, str) else json.dumps(salida), encoding="utf-8"
    )
    (tmp_path / "output").write_text("", encoding="utf-8")
    hecho = subprocess.run(
        ["bash", "-e", "-c", paso["run"]],
        cwd=tmp_path,
        env={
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
            **(variables or {}),
            **entorno,
        },
        capture_output=True,
        text=True,
        check=False,
    )
    llamadas = tmp_path / "llamadas"
    salidas = dict(
        linea.split("=", 1)
        for linea in (tmp_path / "output").read_text(encoding="utf-8").splitlines()
    )
    return (
        hecho,
        llamadas.read_text(encoding="utf-8").splitlines() if llamadas.exists() else [],
        salidas,
    )


def decision(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "accion": "implementar",
        "motivo": "elegida",
        "issue": 5,
        "tarea": "T-02",
        "hito": 1,
        "rama": "feat/h1-dos",
        "intento": 2,
        "pr": None,
        "cabeza": None,
        "en_curso": [],
        "plazas": {"ocupadas": 0, "paralelismo": 1},
        "sesiones": None,
        "avisos": [],
        "asignar": [],
    }
    return base | cambios


@pytest.mark.parametrize(
    ("entorno", "opciones"),
    [
        ({"EVENTO": "workflow_dispatch"}, ""),
        (
            {"EVENTO": "issues", "ACCION": "closed", "ISSUE": "5"},
            " --evento issues --accion closed --issue 5",
        ),
        (
            {
                "EVENTO": "issues",
                "ACCION": "unlabeled",
                "ISSUE": "5",
                "ETIQUETA": "necesita-pedro",
            },
            " --evento issues --accion unlabeled --issue 5 --etiqueta necesita-pedro",
        ),
    ],
)
def test_decidir_pasa_el_evento_a_siguiente(
    tmp_path: Path, entorno: dict[str, str], opciones: str
) -> None:
    hecho, llamadas, salidas = corre(
        tmp_path, _paso(ELEGIR, "decidir"), decision(), variables=entorno
    )
    assert hecho.returncode == 0, hecho.stderr
    assert llamadas == [f"siguiente --repo ejemplo/ejemplo --raiz proyecto{opciones}"]
    assert (salidas["accion"], salidas["escribir"]) == ("implementar", "true")
    assert (salidas["issue"], salidas["intento"], salidas["hito"]) == ("5", "2", "1")


@pytest.mark.parametrize(
    ("datos", "escribir"),
    [
        (
            decision(accion="nada", motivo="sin-tareas", issue=None, intento=None),
            "false",
        ),
        (decision(accion="nada", motivo="sin-tareas", asignar=[3]), "true"),
        (decision(accion="corregir", pr=7, cabeza="c" * 40), "false"),
    ],
)
def test_solo_pide_escribir_para_lanzar_o_asignar(
    tmp_path: Path, datos: dict[str, Any], escribir: str
) -> None:
    hecho, _, salidas = corre(
        tmp_path, _paso(ELEGIR, "decidir"), datos, EVENTO="workflow_dispatch"
    )
    assert hecho.returncode == 0, hecho.stderr
    assert salidas["escribir"] == escribir
    if datos["accion"] == "corregir":
        assert salidas["cabeza"] == "c" * 40


def test_si_siguiente_no_puede_decidir_no_lanza_y_avisa(tmp_path: Path) -> None:
    hecho, _, salidas = corre(
        tmp_path, _paso(ELEGIR, "decidir"), "", codigo=2, EVENTO="workflow_dispatch"
    )
    assert hecho.returncode == 0
    assert (salidas["accion"], salidas["escribir"]) == ("nada", "false")
    [aviso] = json.loads(salidas["avisos"])
    assert (aviso["codigo"], aviso["hito"]) == ("sin-decidir", None)
    assert "::error title=Menairos::" in hecho.stdout


def test_una_accion_desconocida_hace_fallar_el_paso(tmp_path: Path) -> None:
    hecho, _, _ = corre(
        tmp_path,
        _paso(ELEGIR, "decidir"),
        decision(accion="lanzar"),
        EVENTO="workflow_dispatch",
    )
    assert hecho.returncode != 0


@pytest.mark.parametrize(
    ("respuesta", "codigo"), [({"hecho": "lanzado"}, 0), ({"hecho": "otro"}, 1)]
)
def test_aplicar_pone_en_curso_con_la_ejecucion(
    tmp_path: Path, respuesta: dict[str, str], codigo: int
) -> None:
    hecho, llamadas, salidas = corre(tmp_path, _paso(ELEGIR, "aplicar"), respuesta)
    assert (hecho.returncode == 0) is (codigo == 0)
    assert llamadas == [
        "siguiente --repo ejemplo/ejemplo --raiz proyecto --aplicar "
        f"{tmp_path}/decision.json --ejecucion 99"
    ]
    if codigo == 0:
        assert salidas["hecho"] == "lanzado"


@pytest.mark.parametrize(
    ("accion", "hecho", "lanza"),
    [
        ("implementar", "lanzado", "implementar"),
        ("implementar", "cambio", "nada"),
        ("implementar", "", "nada"),
        ("corregir", "", "corregir"),
        ("nada", "nada", "nada"),
    ],
)
def test_solo_se_lanza_implementar_si_se_puso_en_curso(
    tmp_path: Path, accion: str, hecho: str, lanza: str
) -> None:
    salio, _, salidas = corre(
        tmp_path, _paso(ELEGIR, "resultado"), {}, ACCION=accion, HECHO=hecho
    )
    assert salio.returncode == 0
    assert salidas["accion"] == lanza


# ── avisar: los avisos en el seguimiento ─────────────────────────────────────


def test_avisar_va_en_el_grupo_del_seguimiento_y_solo_escribe_issues() -> None:
    assert AVI["concurrency"] == {
        "group": "menairos-seguimiento",
        "cancel-in-progress": False,
        "queue": "max",
    }
    assert AVI["permissions"] == {k: v for k, v in LECTURA.items() if k != "actions"}
    assert AVI["env"] == SIN_HOOKS
    token = _paso(AVI, "token")
    assert {k for k in token["with"] if k.startswith("permission-")} == {
        "permission-issues"
    }
    nombres = [p["name"] for p in AVI["steps"]]
    # Asegura el issue (seguimiento decide y --aplicar lo crea si falta) al escribir.
    assert nombres.index("Decidir (menairos seguimiento --avisos)") < nombres.index(
        "Escribir (menairos seguimiento --aplicar)"
    )
    # Aunque falle soltar el en-curso, los avisos se escriben.
    assert _paso(AVI, "Escribir (menairos seguimiento --aplicar)")["if"] == (
        "!cancelled() && steps.decidir.outputs.escribir == 'true'"
    )


def _avisos(tmp_path: Path, **entorno: str) -> tuple[list[dict[str, Any]], str]:
    base = {
        "ENTRADA_AVISOS": "[]",
        "ENTRADA_AVISO": "",
        "ENTRADA_ORQUESTAR": "success",
        "ENTRADA_TOPE": "",
        "ENTRADA_CONSUMO": "",
        "ENTRADA_ISSUE": "0",
        "ENTRADA_HITO": "0",
    }
    hecho, _, salidas = corre(
        tmp_path, _paso(AVI, "avisos"), {}, variables=base | entorno
    )
    assert hecho.returncode == 0, hecho.stderr
    datos = json.loads((tmp_path / "avisos.json").read_text(encoding="utf-8"))
    # La CLI de verdad los acepta: tienen la forma de un aviso.
    tracking_sync.notices_of(datos)
    return datos["avisos"], salidas["soltar"]


def test_avisar_pasa_los_avisos_de_siguiente(tmp_path: Path) -> None:
    local = {"codigo": "local", "hito": 1, "tarea": "T-02", "issue": 3}
    assert _avisos(tmp_path, ENTRADA_AVISOS=json.dumps([local])) == ([local], "0")


def test_avisar_anade_la_pausa_ilegible_y_el_orquestar_en_rojo(tmp_path: Path) -> None:
    avisos, soltar = _avisos(
        tmp_path, ENTRADA_AVISO="pausa-ilegible", ENTRADA_ORQUESTAR="failure"
    )
    assert [a["codigo"] for a in avisos] == ["pausa-ilegible", "sin-decidir"]
    assert soltar == "0"


def test_con_el_tope_agotado_avisa_y_suelta_el_en_curso(tmp_path: Path) -> None:
    consumo = {"dia": "2026-12-08", "sesiones": 15, "tope": 15, "lanzar": False}
    avisos, soltar = _avisos(
        tmp_path,
        ENTRADA_TOPE="agotado",
        ENTRADA_CONSUMO=json.dumps(consumo),
        ENTRADA_ISSUE="5",
        ENTRADA_HITO="1",
    )
    assert avisos == [
        {
            "codigo": "presupuesto",
            "hito": 1,
            "dia": "2026-12-08",
            "sesiones": 15,
            "tope": 15,
        }
    ]
    assert soltar == "5"


def test_sin_poder_contar_en_el_tope_avisa_y_suelta(tmp_path: Path) -> None:
    avisos, soltar = _avisos(
        tmp_path, ENTRADA_TOPE="ilegible", ENTRADA_ISSUE="5", ENTRADA_HITO="1"
    )
    assert [(a["codigo"], a["hito"]) for a in avisos] == [("sesiones-ilegibles", 1)]
    assert soltar == "5"


def test_con_la_sesion_lanzada_no_suelta_nada(tmp_path: Path) -> None:
    assert _avisos(tmp_path, ENTRADA_TOPE="lanzar", ENTRADA_ISSUE="5") == ([], "0")


@pytest.mark.parametrize(
    "entorno",
    [
        {"ENTRADA_TOPE": "otro"},
        {"ENTRADA_ISSUE": "5; rm"},
        {"ENTRADA_AVISO": "otro"},
        {"ENTRADA_AVISOS": '{"no": "lista"}'},
    ],
)
def test_avisar_rechaza_entradas_sin_su_forma(
    tmp_path: Path, entorno: dict[str, str]
) -> None:
    base = {
        "ENTRADA_AVISOS": "[]",
        "ENTRADA_AVISO": "",
        "ENTRADA_ORQUESTAR": "success",
        "ENTRADA_TOPE": "",
        "ENTRADA_CONSUMO": "",
        "ENTRADA_ISSUE": "0",
        "ENTRADA_HITO": "0",
    }
    hecho, _, _ = corre(tmp_path, _paso(AVI, "avisos"), {}, variables=base | entorno)
    assert hecho.returncode != 0


def test_solo_suelta_el_en_curso_de_esta_ejecucion_con_la_app() -> None:
    soltar = _paso(AVI, "Soltar el en-curso de esta ejecución (sin sesión)")
    assert soltar["if"] == "steps.avisos.outputs.soltar != '0'"
    assert soltar["env"]["GH_TOKEN"] == "${{ steps.token.outputs.token }}"
    assert "labels/en-curso" in soltar["run"]
    assert _paso(AVI, "token")["if"] == (
        "steps.decidir.outputs.escribir == 'true' || steps.avisos.outputs.soltar != '0'"
    )


# ── El fino ──────────────────────────────────────────────────────────────────


def test_el_fino_escucha_el_cierre_la_respuesta_y_el_dispatch_sin_eventos_de_pr() -> (
    None
):
    eventos = FINO[True]
    assert eventos == {
        "issues": {"types": ["closed", "unlabeled"]},
        "workflow_dispatch": None,
    }
    texto = PLANTILLA.read_text(encoding="utf-8")
    assert "pull_request" not in texto.split("name: orquestador", 1)[1]


def test_el_fino_filtra_el_autor_antes_de_llamar() -> None:
    condicion = " ".join(FINO["jobs"]["orquestar"]["if"].split())
    assert "github.triggering_actor == github.repository_owner" in condicion
    assert "contains(github.event.issue.labels.*.name, 'tipo:tarea')" in condicion
    assert "github.event.label.name == 'necesita-pedro'" in condicion
    assert condicion.count("github.event.sender.id == github.repository_owner_id") == 2
    assert "github.event.sender.id == 362780672" in condicion


def test_el_fino_esta_en_el_generador_en_el_orden_de_sus_llamadas() -> None:
    [fino] = [f for f in actions.THIN_WORKFLOWS if f.name == "orquestador"]
    assert fino.path == ".github/workflows/orquestador.yml"
    llamados = re.findall(r"workflows/([a-z-]+\.yml)@SHA", PLANTILLA.read_text())
    assert tuple(llamados) == fino.reusables


def test_implementar_va_tras_elegir_y_no_publica_sin_sesion_por_el_tope() -> None:
    jobs = FINO["jobs"]
    assert jobs["preparar"]["if"] == "needs.orquestar.outputs.accion == 'implementar'"
    assert jobs["preparar"]["with"]["intento"] == (
        "${{ fromJSON(needs.orquestar.outputs.intento) }}"
    )
    assert jobs["sesion"]["with"]["papel"] == "implementar"
    assert " ".join(jobs["publicar"]["if"].split()) == (
        "always() && needs.preparar.result == 'success' "
        "&& needs.sesion.outputs.tope != 'agotado' "
        "&& needs.sesion.outputs.tope != 'ilegible'"
    )


def test_la_respuesta_con_el_pr_abierto_va_por_el_job_de_fusion() -> None:
    jobs = FINO["jobs"]
    fusionar = jobs["fusionar"]
    assert fusionar["if"] == "needs.orquestar.outputs.accion == 'corregir'"
    assert fusionar["with"]["evento"] == "${{ github.event_name }}"
    assert fusionar["with"]["sha"] == "${{ needs.orquestar.outputs.cabeza }}"
    assert jobs["correccion"]["if"] == "needs.fusionar.outputs.resultado == 'corregir'"
    assert jobs["correccion"]["with"]["papel"] == "corregir"
    assert jobs["publicar-correccion"]["with"]["papel"] == "corregir"


def test_avisar_corre_al_final_si_hay_algo_que_decir() -> None:
    avisar = FINO["jobs"]["avisar"]
    assert avisar["needs"] == ["orquestar", "sesion"]
    condicion = " ".join(avisar["if"].split())
    for parte in (
        "always()",
        "needs.orquestar.result == 'failure'",
        "needs.orquestar.outputs.aviso != ''",
        "needs.sesion.outputs.tope == 'agotado'",
        "needs.sesion.outputs.tope == 'ilegible'",
    ):
        assert parte in condicion
    assert avisar["with"]["orquestar"] == "${{ needs.orquestar.result }}"


def test_durante_la_pausa_revisar_politica_y_la_fusion_siguen() -> None:
    """3.ª validación, R-17 y R-18: lo que dispara un PR abierto no lee la pausa,
    y el cierre de su issue al fusionarse cae en la del orquestador."""
    plantillas = PLANTILLA.parent
    for nombre in ("revisar", "politica", "fusion", "implementar", "seguimiento"):
        texto = (plantillas / f"{nombre}.yml.plantilla").read_text(encoding="utf-8")
        assert "MENAIROS_PAUSA" not in texto, nombre
    for reutilizable in (
        "fusionar.yml",
        "sesion.yml",
        "publicar.yml",
        "preparar-revision.yml",
        "calcular-politica.yml",
    ):
        texto = (WORKFLOWS / reutilizable).read_text(encoding="utf-8")
        assert "vars.MENAIROS_PAUSA" not in texto, reutilizable
