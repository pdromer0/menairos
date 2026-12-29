"""Tests del repaso en Actions (T-13, hito-1.md 3.3 y 3.4).

``repasar.yml`` (decide y escribe en la plaza, y lo del seguimiento en su grupo)
y el fino ``repaso``. Se comprueban sobre el YAML y ejecutando sus pasos con bash
y un ``menairos`` falso, sin lanzarlos: las ejecuciones reales van al anexo.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from menairos import launches
from menairos.environment import actions

WORKFLOWS = Path(__file__).parents[1] / ".github" / "workflows"
REPASAR = WORKFLOWS / "repasar.yml"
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
SHA_FINO = "e7" * 20
CABEZA = "c" * 40
[REPASO] = [w for w in actions.THIN_WORKFLOWS if w.name == "repaso"]


def _yaml(ruta: Path) -> dict[Any, Any]:
    return yaml.safe_load(ruta.read_text(encoding="utf-8"))


def _paso(job: dict[str, Any], nombre: str) -> dict[str, Any]:
    [paso] = [
        p for p in job["steps"] if p.get("id") == nombre or p.get("name") == nombre
    ]
    return paso


REP = _yaml(REPASAR)
JOB = REP["jobs"]["repasar"]
SEG = REP["jobs"]["seguimiento"]
FINO = yaml.safe_load(
    actions.render(REPASO, "3.1.0-dev", SHA_FINO, cron="23 */3 * * *")
)


# ── El reutilizable ─────────────────────────────────────────────────────────


def test_lo_llama_otro_workflow_con_la_pausa_el_evento_y_la_clave_de_la_app() -> None:
    llamada = REP[True]["workflow_call"]
    assert set(llamada["inputs"]) == {"pausa", "evento", "terminada", "app-client-id"}
    assert llamada["inputs"]["terminada"]["default"] == 0
    # Sin la entrada, la pausa no se puede leer: falla cerrado (T-11-D2).
    assert llamada["inputs"]["pausa"]["default"] == "(sin leer)"
    assert llamada["secrets"] == {"MENAIROS_APP_PRIVATE_KEY": {"required": True}}
    assert list(REP["jobs"]) == ["repasar", "seguimiento"]
    assert REP["permissions"] == {}


def test_las_salidas_son_las_de_su_job() -> None:
    salidas = REP[True]["workflow_call"]["outputs"]
    for nombre, salida in salidas.items():
        assert salida["value"] == f"${{{{ jobs.repasar.outputs.{nombre} }}}}"
        assert nombre in JOB["outputs"]


def test_repasar_va_en_la_plaza_y_el_seguimiento_en_su_grupo() -> None:
    """T-11 (la plaza compartida) y T-12 (quien escribe en el seguimiento)."""
    assert JOB["concurrency"] == {
        "group": "menairos-plaza",
        "cancel-in-progress": False,
        "queue": "max",
    }
    assert SEG["concurrency"] == {
        "group": "menairos-seguimiento",
        "cancel-in-progress": False,
        "queue": "max",
    }
    assert SEG["needs"] == "repasar"
    # Aunque falle algo de las tareas después de decidir (hallazgo de
    # /code-review de la 2.ª parte).
    assert SEG["if"] == "!cancelled() && needs.repasar.outputs.seguimiento == 'true'"


def test_lee_y_solo_escribe_issues_con_la_app() -> None:
    """§1.5: el repaso escribe con issues, y nada más (criterio 9)."""
    assert JOB["permissions"] == LECTURA
    assert SEG["permissions"] == {"contents": "read", "issues": "read"}
    for job, condicion in (
        (JOB, "steps.decidir.outputs.tareas == 'true'"),
        (SEG, None),
    ):
        assert job["env"] == SIN_HOOKS
        token = _paso(job, "token")
        assert token.get("if") == condicion
        assert {k for k in token["with"] if k.startswith("permission-")} == {
            "permission-issues"
        }
        assert token["with"]["permission-issues"] == "write"
    ids = [p.get("id") for p in JOB["steps"]]
    # Decide, pide el token y escribe en el mismo job, antes de soltar la plaza.
    assert ids.index("decidir") < ids.index("token") < ids.index("aplicar")
    texto = REPASAR.read_text(encoding="utf-8")
    assert texto.count("secrets.") == 2  # los dos pasos del token
    assert "permission-contents" not in texto
    assert "permission-pull-requests" not in texto


PROYECTO_EJECUTA = (
    r"(scripts/|uv run|uv sync --frozen|make |npm |pytest"
    r"|bash proyecto|proyecto/[^ ]*\.sh)"
)
"""Lo que ejecutaría algo del proyecto: sus scripts, su entorno o sus tests."""


@pytest.mark.parametrize("job", [JOB, SEG], ids=["repasar", "seguimiento"])
def test_no_ejecuta_nada_del_proyecto(job: dict[str, Any]) -> None:
    """Criterio 9 (2.ª validación, R-15 y R-16)."""
    for paso in job["steps"]:
        if str(paso.get("uses", "")).startswith("actions/checkout@"):
            assert paso["with"]["persist-credentials"] is False
        if "run" in paso:
            assert not re.search(PROYECTO_EJECUTA, paso["run"]), paso["name"]
            # Ninguna expresión dentro del script: todo entra por env.
            assert "${{" not in paso["run"], paso["name"]


def test_saca_la_rama_por_defecto_con_schedule_tambien() -> None:
    proyecto = _paso(JOB, "El proyecto, en su rama por defecto")
    assert proyecto["with"]["ref"] == (
        "${{ github.event.repository.default_branch || github.ref_name }}"
    )
    # menairos fusion decide con los commits de los PR como objetos de git.
    assert proyecto["with"]["fetch-depth"] == 0
    otro = _paso(SEG, "El proyecto, en su rama por defecto")
    assert otro["with"]["ref"] == proyecto["with"]["ref"]


def test_la_cli_sale_del_commit_del_workflow() -> None:
    for job in (JOB, SEG):
        paso = _paso(job, "Menairos en el commit de este workflow")
        assert paso["with"]["ref"] == "${{ job.workflow_sha }}"
        assert paso["with"]["repository"] == "${{ job.workflow_repository }}"


# ── Los pasos, con un menairos falso ────────────────────────────────────────


FALSO = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$FALSO_LLAMADAS"
cat "$FALSO_SALIDA"
exit "$FALSO_CODIGO"
"""


def corre(
    tmp_path: Path,
    paso: dict[str, Any],
    salida: Any = "{}",
    codigo: int = 0,
    **entorno: str,
) -> tuple[subprocess.CompletedProcess[str], list[str], dict[str, str]]:
    binarios = tmp_path / "bin"
    binarios.mkdir(exist_ok=True)
    for programa in ("bash", "cat", "jq", "date", "printf"):
        destino = binarios / programa
        origen = shutil.which(programa)
        if not destino.exists() and origen:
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


requiere_jq = pytest.mark.skipif(shutil.which("jq") is None, reason="sin jq")


def decision(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "pausa": "sin-pausa",
        "recordatorios": [],
        "escalados": [],
        "sesion": None,
        "siguiente": None,
        "fusion": None,
        "cierres": [],
        "cierre": None,
        "avisos": [],
        "espera": [],
    }
    return base | cambios


RECORDATORIO = {"issue": 3, "evento": 7, "hito": 1, "tarea": "T-01", "desde": "x"}
SESION = {
    "papel": "implementar",
    "issue": 3,
    "hito": 1,
    "tarea": "T-01",
    "intento": 2,
    "modelo": "opus",
    "esfuerzo": "high",
    "otro_enfoque": False,
    "pr": None,
    "sha": None,
    "motivo": "otro-intento",
    "rama": "feat/h1-uno",
}


@requiere_jq
def test_decidir_pasa_la_pausa_el_evento_y_la_ejecucion(tmp_path: Path) -> None:
    hecho, llamadas, salidas = corre(
        tmp_path,
        _paso(JOB, "decidir"),
        decision(),
        PAUSA="",
        ENTRADA_EVENTO="schedule",
    )
    assert hecho.returncode == 0, hecho.stderr
    assert llamadas == [
        "repaso --repo ejemplo/ejemplo --raiz proyecto --pausa  --evento schedule "
        "--ejecucion 99"
    ]
    assert (salidas["tareas"], salidas["seguimiento"]) == ("false", "false")
    assert json.loads(salidas["decision"]) == decision()


@requiere_jq
@pytest.mark.parametrize(
    ("cambio", "tareas", "seguimiento"),
    [
        ({"recordatorios": [RECORDATORIO]}, "true", "false"),
        ({"recordatorios": [RECORDATORIO | {"tarea": "cierre"}]}, "false", "true"),
        ({"escalados": [{"issue": 3, "tarea": "T-01"}]}, "true", "false"),
        # El aviso del revisar del PR de cierre va al seguimiento (T-18, P6).
        ({"escalados": [{"issue": 9, "tarea": "cierre"}]}, "false", "true"),
        ({"sesion": SESION}, "true", "false"),
        ({"siguiente": {"accion": "implementar", "asignar": []}}, "true", "false"),
        ({"siguiente": {"accion": "nada", "asignar": [4]}}, "true", "false"),
        ({"siguiente": {"accion": "nada", "asignar": []}}, "false", "false"),
        (
            {"cierres": [{"hito": 1, "accion": "escalar", "motivo": "x"}]},
            "false",
            "true",
        ),
        (
            {"cierres": [{"hito": 1, "accion": "relanzar", "motivo": "x"}]},
            "false",
            "false",
        ),
        ({"fusion": {"pr": 5, "sha": CABEZA}}, "false", "false"),
    ],
)
def test_solo_pide_escribir_lo_que_toca(
    tmp_path: Path, cambio: dict[str, Any], tareas: str, seguimiento: str
) -> None:
    """La fusión no se escribe aquí: la hace su job. Un cierre que relanzar es
    para el job de T-18."""
    hecho, _, salidas = corre(
        tmp_path,
        _paso(JOB, "decidir"),
        decision(**cambio),
        PAUSA="",
        ENTRADA_EVENTO="schedule",
    )
    assert hecho.returncode == 0, hecho.stderr
    assert (salidas["tareas"], salidas["seguimiento"]) == (tareas, seguimiento)


@requiere_jq
@pytest.mark.parametrize(("cierre", "salida"), [(None, ""), (2, "2")])
def test_da_el_hito_cuyo_cerrar_se_relanza(
    tmp_path: Path, cierre: int | None, salida: str
) -> None:
    """T-18: el fino lo pasa a preparar-cierre, que decide otra vez en el grupo."""
    hecho, _, salidas = corre(
        tmp_path,
        _paso(JOB, "decidir"),
        decision(cierre=cierre),
        PAUSA="",
        ENTRADA_EVENTO="schedule",
    )
    assert hecho.returncode == 0, hecho.stderr
    assert salidas["cierre"] == salida


def test_la_salida_cierre_llega_al_fino() -> None:
    assert REP[True]["workflow_call"]["outputs"]["cierre"]["value"] == (
        "${{ jobs.repasar.outputs.cierre }}"
    )
    assert JOB["outputs"]["cierre"] == "${{ steps.decidir.outputs.cierre }}"


@requiere_jq
def test_si_no_puede_decidir_no_lanza_nada_y_avisa(tmp_path: Path) -> None:
    hecho, _, salidas = corre(
        tmp_path, _paso(JOB, "decidir"), "", 2, PAUSA="", ENTRADA_EVENTO="schedule"
    )
    assert hecho.returncode == 0
    assert (salidas["tareas"], salidas["seguimiento"]) == ("false", "false")
    [aviso] = json.loads(salidas["avisos"])
    assert aviso["codigo"] == "sin-decidir"


@requiere_jq
def test_una_pausa_que_no_es_suya_hace_fallar_el_paso(tmp_path: Path) -> None:
    hecho, _, _ = corre(
        tmp_path,
        _paso(JOB, "decidir"),
        decision(pausa="quizas"),
        PAUSA="",
        ENTRADA_EVENTO="schedule",
    )
    assert hecho.returncode != 0


@requiere_jq
@pytest.mark.parametrize(
    ("evento", "terminada", "vale"),
    [
        ("schedule", "0", True),
        ("workflow_dispatch", "0", True),
        ("workflow_run", "123", True),
        ("issues", "0", False),
        # La ejecución terminada va con workflow_run, y solo con él (#210).
        ("workflow_run", "0", False),
        ("workflow_run", "1x", False),
        ("schedule", "123", False),
        ("workflow_dispatch", "123", False),
    ],
)
def test_admite_el_cron_el_dispatch_y_el_final_de_una_ejecucion(
    tmp_path: Path, evento: str, terminada: str, vale: bool
) -> None:
    hecho = corre(
        tmp_path,
        _paso(JOB, "Entradas"),
        ENTRADA_EVENTO=evento,
        ENTRADA_TERMINADA=terminada,
    )[0]
    assert (hecho.returncode == 0) is vale


@requiere_jq
def test_decidir_pasa_la_ejecucion_terminada_con_workflow_run(tmp_path: Path) -> None:
    hecho, llamadas, _ = corre(
        tmp_path,
        _paso(JOB, "decidir"),
        decision(),
        PAUSA="",
        ENTRADA_EVENTO="workflow_run",
        ENTRADA_TERMINADA="123",
    )
    assert hecho.returncode == 0, hecho.stderr
    assert llamadas == [
        "repaso --repo ejemplo/ejemplo --raiz proyecto --pausa  --evento workflow_run "
        "--terminada 123 --ejecucion 99"
    ]


@requiere_jq
def test_aplicar_escribe_las_tareas_con_la_ejecucion(tmp_path: Path) -> None:
    hecho, llamadas, _ = corre(
        tmp_path, _paso(JOB, "aplicar"), {"recordatorios": [], "escalados": []}
    )
    assert hecho.returncode == 0, hecho.stderr
    assert llamadas == [
        "repaso --repo ejemplo/ejemplo --raiz proyecto --aplicar "
        f"{tmp_path}/decision.json --ambito tareas --ejecucion 99"
    ]


def _resultado(
    tmp_path: Path, hecho: dict[str, Any] | None, fusion: Any = None
) -> tuple[subprocess.CompletedProcess[str], dict[str, str]]:
    (tmp_path / "decision.json").write_text(
        json.dumps(decision(fusion=fusion)), encoding="utf-8"
    )
    if hecho is not None:
        (tmp_path / "hecho.json").write_text(json.dumps(hecho), encoding="utf-8")
    proceso, _, salidas = corre(
        tmp_path,
        _paso(JOB, "resultado"),
        ESCRITO="success" if hecho is not None else "skipped",
    )
    return proceso, salidas


@requiere_jq
def test_lanza_el_implementar_relanzado_con_su_modelo(tmp_path: Path) -> None:
    proceso, salidas = _resultado(tmp_path, {"sesion": SESION})
    assert proceso.returncode == 0, proceso.stderr
    assert salidas == {
        "issue": "3",
        "intento": "2",
        "hito": "1",
        "modelo": "opus",
        "esfuerzo": "high",
        "pr": "0",
        "sha": "",
        "accion": "implementar",
        "fusion": "",
        "nuevo": "false",
    }


@requiere_jq
def test_la_siguiente_tarea_va_sin_modelo_y_lo_pone_contexto(tmp_path: Path) -> None:
    sesion = SESION | {"modelo": None, "esfuerzo": None, "intento": 1}
    proceso, salidas = _resultado(tmp_path, {"sesion": sesion})
    assert proceso.returncode == 0, proceso.stderr
    assert (salidas["accion"], salidas["modelo"], salidas["esfuerzo"]) == (
        "implementar",
        "",
        "",
    )


@requiere_jq
def test_lanza_revisar_con_su_pr_y_su_cabeza(tmp_path: Path) -> None:
    sesion = SESION | {"papel": "revisar", "pr": 9, "sha": CABEZA}
    proceso, salidas = _resultado(tmp_path, {"sesion": sesion})
    assert proceso.returncode == 0, proceso.stderr
    assert (salidas["accion"], salidas["pr"], salidas["sha"]) == (
        "revisar",
        "9",
        CABEZA,
    )


@requiere_jq
@pytest.mark.parametrize(
    "cambio",
    [
        {"papel": "corregir"},
        {"issue": 0},
        {"modelo": "Opus 5"},
        {"esfuerzo": "max"},
        {"modelo": None},
        {"papel": "revisar", "pr": None, "sha": CABEZA},
        {"papel": "revisar", "pr": 9, "sha": "no"},
    ],
)
def test_una_sesion_sin_su_forma_hace_fallar_el_paso(
    tmp_path: Path, cambio: dict[str, Any]
) -> None:
    proceso, salidas = _resultado(tmp_path, {"sesion": SESION | cambio})
    assert proceso.returncode != 0 and "accion" not in salidas


@requiere_jq
def test_sin_escribir_no_se_lanza_sesion_pero_si_la_fusion(tmp_path: Path) -> None:
    """La red de seguridad no escribe nada aquí: la cabeza va al job de fusión."""
    proceso, salidas = _resultado(tmp_path, None, {"pr": 5, "sha": CABEZA})
    assert proceso.returncode == 0, proceso.stderr
    assert (salidas["accion"], salidas["fusion"]) == ("nada", CABEZA)


@requiere_jq
def test_una_fusion_sin_cabeza_hace_fallar_el_paso(tmp_path: Path) -> None:
    proceso, _ = _resultado(tmp_path, None, {"pr": 5, "sha": "rama"})
    assert proceso.returncode != 0


@requiere_jq
def test_el_seguimiento_escribe_la_decision_en_su_ambito(tmp_path: Path) -> None:
    datos = decision(recordatorios=[RECORDATORIO | {"tarea": "cierre"}])
    proceso, _, _ = corre(
        tmp_path, _paso(SEG, "La decisión del repaso"), DECISION=json.dumps(datos)
    )
    assert proceso.returncode == 0, proceso.stderr
    assert json.loads((tmp_path / "decision.json").read_text(encoding="utf-8")) == datos
    escribir = _paso(SEG, "Escribir (menairos repaso --aplicar, seguimiento)")
    proceso, llamadas, _ = corre(
        tmp_path, escribir, {"recordatorios": [], "escalados": []}
    )
    assert proceso.returncode == 0, proceso.stderr
    assert llamadas == [
        "repaso --repo ejemplo/ejemplo --raiz proyecto --aplicar "
        f"{tmp_path}/decision.json --ambito seguimiento --ejecucion 99"
    ]


@requiere_jq
def test_el_seguimiento_no_escribe_una_decision_que_no_es_un_objeto(
    tmp_path: Path,
) -> None:
    proceso, _, _ = corre(tmp_path, _paso(SEG, "La decisión del repaso"), DECISION="[]")
    assert proceso.returncode != 0


# ── El fino ─────────────────────────────────────────────────────────────────


def test_el_fino_se_lanza_con_el_cron_a_mano_y_al_fallar_un_orquestador() -> None:
    assert FINO[True] == {
        "schedule": [{"cron": "23 */3 * * *"}],
        "workflow_dispatch": None,
        # El fino manual implementar no escribe marca de lanzamiento (#210, D1).
        # No escucha al propio repaso: GitHub invalidaría el fichero (#217).
        "workflow_run": {
            "workflows": ["orquestador"],
            "types": ["completed"],
        },
    }
    condicion = " ".join(FINO["jobs"]["repasar"]["if"].split())
    assert "github.event_name == 'schedule'" in condicion
    assert "github.actor == github.repository_owner" in condicion
    assert "github.triggering_actor == github.repository_owner" in condicion


def _ramas(condicion: str) -> list[str]:
    """Las ramas del ``||`` de más fuera de una condición del fino."""
    texto = " ".join(condicion.split())
    ramas, nivel, inicio = [], 0, 0
    for i, letra in enumerate(texto):
        nivel += {"(": 1, ")": -1}.get(letra, 0)
        if nivel == 0 and texto.startswith(" || ", i):
            ramas.append(texto[inicio:i].strip())
            inicio = i + 4
    return [*ramas, texto[inicio:].strip()]


def test_tras_un_fallo_solo_de_este_repo_y_de_su_rama_por_defecto() -> None:
    """Como el fino despertar: otra rama, otro repo o un success no hacen nada."""
    [rama] = [r for r in _ramas(FINO["jobs"]["repasar"]["if"]) if "workflow_run" in r]
    partes = {p.strip(" ()") for p in rama.split("&&")}
    assert partes == {
        "github.event_name == 'workflow_run'",
        "github.event.workflow_run.conclusion == 'failure'",
        "github.event.workflow_run.head_branch"
        " == github.event.repository.default_branch",
        "github.event.workflow_run.head_repository.full_name == github.repository",
    }


GRUPO = re.compile(r"\$\{\{(.*)\}\}", re.S)


def _grupo(evento: str, conclusion: str | None, run_id: int = 77) -> str:
    """El grupo del fino evaluado a mano: ``&&`` y ``||`` como en GitHub (dan el
    primer operando que decide) y ``format`` con su ``{0}``."""
    [expresion] = GRUPO.findall(FINO["concurrency"]["group"])
    texto = " ".join(expresion.split())
    contexto = {
        "github.event_name": evento,
        "github.event.workflow_run.conclusion": conclusion,
        "github.run_id": run_id,
    }

    def valor(termino: str) -> Any:
        termino = termino.strip()
        if m := re.fullmatch(r"(\S+) (==|!=) '([^']*)'", termino):
            igual = contexto[m[1]] == m[3]
            return igual if m[2] == "==" else not igual
        if m := re.fullmatch(r"format\('([^']*)', (\S+)\)", termino):
            return m[1].replace("{0}", str(contexto[m[2]]))
        if m := re.fullmatch(r"'([^']*)'", termino):
            return m[1]
        raise AssertionError(termino)

    resultado: Any = None
    for rama in texto.split(" || "):
        actual: Any = True
        for termino in rama.split(" && "):
            actual = valor(termino)
            if not actual:
                break
        resultado = actual
        if resultado:
            break
    return str(resultado)


@pytest.mark.parametrize(
    ("evento", "conclusion", "grupo"),
    [
        ("schedule", None, "menairos-repaso"),
        ("workflow_dispatch", None, "menairos-repaso"),
        ("workflow_run", "failure", "menairos-repaso"),
        # Las que se saltan no esperan detrás de una sesión (decisión de Pedro).
        ("workflow_run", "success", "menairos-repaso-saltado-77"),
        ("workflow_run", "skipped", "menairos-repaso-saltado-77"),
        ("workflow_run", "cancelled", "menairos-repaso-saltado-77"),
    ],
)
def test_un_repaso_a_la_vez_sin_perder_ninguno(
    evento: str, conclusion: str | None, grupo: str
) -> None:
    assert _grupo(evento, conclusion) == grupo
    # Con queue: max ninguno en espera se pierde, en orden FIFO; no se corta nada.
    assert FINO["concurrency"]["cancel-in-progress"] is False
    assert FINO["concurrency"]["queue"] == "max"
    assert FINO["permissions"] == {}


def test_el_fino_esta_en_el_generador_en_el_orden_de_sus_llamadas() -> None:
    usos = [job["uses"].split("/")[-1].split("@")[0] for job in FINO["jobs"].values()]
    assert tuple(usos) == REPASO.reusables
    assert all(job["uses"].endswith(f"@{SHA_FINO}") for job in FINO["jobs"].values())


def test_el_fino_pasa_la_pausa_el_evento_y_la_ejecucion_terminada() -> None:
    entradas = FINO["jobs"]["repasar"]["with"]
    assert entradas == {
        "pausa": "${{ vars.MENAIROS_PAUSA }}",
        "evento": "${{ github.event_name }}",
        "terminada": "${{ github.event.workflow_run.id || 0 }}",
        "app-client-id": "${{ vars.MENAIROS_APP_CLIENT_ID }}",
    }


def test_las_sesiones_se_llaman_como_las_cuenta_la_marca() -> None:
    """launches.started_session busca «<llamador> / sesion»."""
    jobs = FINO["jobs"]
    for papel, llamador in (("implementar", "sesion"), ("revisar", "revision")):
        assert launches.CALLERS[papel] == llamador
        assert jobs[llamador]["with"]["papel"] == papel
        assert jobs[llamador]["uses"].split("@")[0].endswith("/sesion.yml")


def test_implementar_y_revisar_llevan_el_modelo_del_repaso() -> None:
    jobs = FINO["jobs"]
    for job in ("preparar", "preparar-revision"):
        assert jobs[job]["with"]["modelo"] == "${{ needs.repasar.outputs.modelo }}"
        assert jobs[job]["with"]["esfuerzo"] == "${{ needs.repasar.outputs.esfuerzo }}"
    assert jobs["preparar"]["if"] == "needs.repasar.outputs.accion == 'implementar'"
    assert (
        jobs["preparar-revision"]["if"] == "needs.repasar.outputs.accion == 'revisar'"
    )


def test_la_red_de_seguridad_es_el_job_de_fusion_con_relanzar() -> None:
    """Criterio 12: el repaso no fusiona; lanza el mismo reutilizable."""
    job = FINO["jobs"]["fusionar"]
    assert job["if"] == "needs.repasar.outputs.fusion != ''"
    assert job["with"]["relanzar"] is True
    assert job["with"]["sha"] == "${{ needs.repasar.outputs.fusion }}"
    assert job["with"]["evento"] == "${{ github.event_name }}"
    assert FINO["jobs"]["correccion"]["with"]["papel"] == "corregir"


def test_el_publicador_no_publica_sin_sesion_por_el_tope() -> None:
    condicion = FINO["jobs"]["publicar"]["if"]
    assert "needs.sesion.outputs.tope != 'agotado'" in condicion
    assert "needs.sesion.outputs.tope != 'ilegible'" in condicion


def test_avisar_solo_suelta_el_en_curso_que_puso_siguiente() -> None:
    """El de un relanzamiento ya estaba: si el tope no deja arrancar, se queda y
    el repaso sigue contando sus intentos (hallazgo de /code-review)."""
    entradas = FINO["jobs"]["avisar"]["with"]
    assert "needs.repasar.outputs.nuevo == 'true'" in entradas["issue"]
    assert "needs.repasar.outputs.nuevo == 'true'" in entradas["hito"]
    assert entradas["orquestar"] == "${{ needs.repasar.result }}"


def test_el_fino_no_lee_la_pausa_mas_que_para_pasarla() -> None:
    """La decide menairos repaso; el fino solo la pasa (3.ª validación, R-17)."""
    texto = actions.render(REPASO, "3.1.0-dev", SHA_FINO, cron="23 */3 * * *")
    assert texto.count("vars.MENAIROS_PAUSA") == 1


@requiere_jq
def test_solo_es_nuevo_el_implementar_que_eligio_siguiente(tmp_path: Path) -> None:
    relanzado, salidas = _resultado(tmp_path, {"sesion": SESION})
    assert relanzado.returncode == 0 and salidas["nuevo"] == "false"
    nuevo, salidas = _resultado(
        tmp_path,
        {"sesion": SESION | {"intento": 1}, "siguiente": {"hecho": "lanzado"}},
    )
    assert nuevo.returncode == 0 and salidas["nuevo"] == "true"
    revisar, salidas = _resultado(
        tmp_path,
        {
            "sesion": SESION | {"papel": "revisar", "pr": 9, "sha": CABEZA},
            "siguiente": None,
        },
    )
    assert revisar.returncode == 0 and salidas["nuevo"] == "false"
