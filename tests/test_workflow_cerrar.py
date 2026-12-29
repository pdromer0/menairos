"""Tests de los workflows del cierre (T-18): preparar-cierre, la corrección del PR
de cierre y los finos cerrar y repaso.

La forma de cada uno (permisos, grupos, filtros y entradas) y sus pasos con bash
y un ``menairos`` y un ``git`` falsos. Los datos son sintéticos.
"""

import json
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
PREPARAR = WORKFLOWS / "preparar-cierre.yml"
CORRECCION = WORKFLOWS / "preparar-correccion-cierre.yml"
PEDIR = WORKFLOWS / "pedir-correccion-cierre.yml"
SHA_FINO = "c3" * 20
MAIN = "0123456789abcdef0123456789abcdef01234567"
CABEZA = "fedcba9876543210fedcba9876543210fedcba98"
ACCIONES = {
    "actions/checkout": ("3d3c42e5aac5ba805825da76410c181273ba90b1", "v7.0.1"),
    "astral-sh/setup-uv": ("36300bab3f61b84e19f32b6bd26b7897f3c7e951", "v10.4.2"),
    "actions/create-github-app-token": (
        "f418cff399f7aef4c2f0ad47e25ca7a6abbdd6fc",
        "v3.4.0",
    ),
}
LECTURA = {
    "actions": "read",
    "contents": "read",
    "issues": "read",
    "pull-requests": "read",
}


def _yaml(ruta: Path) -> dict[Any, Any]:
    return yaml.safe_load(ruta.read_text(encoding="utf-8"))


def _fino(nombre: str) -> dict[Any, Any]:
    [fino] = [f for f in actions.THIN_WORKFLOWS if f.name == nombre]
    texto = actions.render(fino, "3.1.0-dev", SHA_FINO, cron="23 */3 * * *")
    return yaml.safe_load(texto)


def _paso(job: dict[str, Any], nombre: str) -> dict[str, Any]:
    [paso] = [
        p for p in job["steps"] if p.get("name") == nombre or p.get("id") == nombre
    ]
    return paso


def _entradas(nombre: str) -> dict[str, Any]:
    return _yaml(WORKFLOWS / nombre)[True]["workflow_call"]["inputs"]


P = _yaml(PREPARAR)
HITO, DECIDIR = P["jobs"]["hito"], P["jobs"]["decidir"]
C = _yaml(CORRECCION)
PUERTA = C["jobs"]["preparar"]
PEDIDO = _yaml(PEDIR)["jobs"]["pedir"]
CERRAR = _fino("cerrar")
REPASO = _fino("repaso")


# ── preparar-cierre: la forma ───────────────────────────────────────────────


def test_preparar_cierre_solo_lee_salvo_la_marca_con_la_app() -> None:
    assert P["permissions"] == {} and C["permissions"] == {}
    assert HITO["permissions"] == LECTURA
    assert DECIDIR["permissions"] == LECTURA
    [token] = [
        p for p in DECIDIR["steps"] if "create-github-app-token" in p.get("uses", "")
    ]
    assert token["if"] == "steps.decidir.outputs.lanzar == 'true'"
    claves = {k for k in token["with"] if k.startswith("permission-")}
    assert claves == {"permission-issues"}
    assert token["with"]["permission-issues"] == "write"
    assert not [
        p for p in HITO["steps"] if "create-github-app-token" in p.get("uses", "")
    ]


def test_decidir_va_en_el_grupo_del_hito_en_cola() -> None:
    """R-02: dos cierres a la vez entran uno tras otro; el segundo ve la marca."""
    assert DECIDIR["needs"] == "hito"
    assert DECIDIR["if"] == "needs.hito.outputs.hito != ''"
    assert DECIDIR["concurrency"] == {
        "group": "menairos-cierre-h${{ needs.hito.outputs.hito }}",
        "cancel-in-progress": False,
        "queue": "max",
    }


def test_el_evento_y_el_repaso_llaman_al_mismo_reutilizable() -> None:
    """Así entran en el mismo grupo por hito (R-24)."""
    desde_el_evento = CERRAR["jobs"]["preparar"]
    desde_el_repaso = REPASO["jobs"]["preparar-cierre"]
    for job in (desde_el_evento, desde_el_repaso):
        assert job["uses"].startswith(
            "pdromer0/menairos/.github/workflows/preparar-cierre.yml@"
        )
    assert desde_el_evento["with"]["issue"] == "${{ github.event.issue.number }}"
    assert (
        desde_el_repaso["with"]["hito"]
        == "${{ fromJSON(needs.repasar.outputs.cierre) }}"
    )
    assert desde_el_repaso["if"] == "needs.repasar.outputs.cierre != ''"


@pytest.mark.parametrize("ruta", [PREPARAR, CORRECCION, PEDIR])
def test_cada_accion_va_fijada_por_su_sha_con_su_version(ruta: Path) -> None:
    texto = ruta.read_text(encoding="utf-8")
    usadas = re.findall(r"^\s*uses:\s*(\S+)(.*)$", texto, flags=re.MULTILINE)
    assert usadas
    for uso, comentario in usadas:
        accion, sha = uso.split("@")
        assert ACCIONES[accion] == (sha, comentario.strip().removeprefix("# "))


@pytest.mark.parametrize(
    "job", [HITO, DECIDIR, PUERTA], ids=["hito", "decidir", "puerta"]
)
def test_no_ejecuta_nada_del_proyecto_ni_interpola_en_run(job: dict[str, Any]) -> None:
    assert job["env"]["GIT_CONFIG_KEY_0"] == "core.hooksPath"
    for paso in job["steps"]:
        orden = str(paso.get("run", ""))
        assert "scripts/" not in orden and "uv run" not in orden, paso.get("name")
        assert "${{" not in orden, paso.get("name")
        if "uv sync" in orden:
            assert '--directory "$GITHUB_WORKSPACE/menairos"' in orden
        if "checkout" in paso.get("uses", ""):
            assert paso["with"]["persist-credentials"] is False
            ref = paso["with"]["ref"]
            assert ref in (
                "${{ job.workflow_sha }}",
                "${{ github.event.repository.default_branch || github.ref_name }}",
            )


def test_las_salidas_de_los_reutilizables_son_las_de_sus_jobs() -> None:
    salidas = P[True]["workflow_call"]["outputs"]
    assert set(salidas) == set(DECIDIR["outputs"])
    for nombre, salida in salidas.items():
        assert salida["value"] == f"${{{{ jobs.decidir.outputs.{nombre} }}}}"
    salidas = C[True]["workflow_call"]["outputs"]
    assert set(salidas) == set(PUERTA["outputs"])


@pytest.mark.parametrize(
    ("paso", "orden", "esperadas"),
    [
        (_paso(HITO, "hito"), ("sesion", "cerrar"), {"--repo", "--raiz", "--issue"}),
        (
            _paso(DECIDIR, "decidir"),
            ("sesion", "cerrar"),
            {"--repo", "--raiz", "--hito"},
        ),
        (
            _paso(
                DECIDIR, "La marca de lanzamiento (menairos sesion cerrar --aplicar)"
            ),
            ("sesion", "cerrar"),
            {"--repo", "--raiz", "--aplicar", "--ejecucion"},
        ),
        (
            _paso(PUERTA, "puerta"),
            ("sesion", "cambios"),
            {"--repo", "--pr", "--revision", "--raiz", "--papel"},
        ),
    ],
)
def test_las_opciones_que_pasan_existen(
    capsys: pytest.CaptureFixture[str],
    paso: dict[str, Any],
    orden: tuple[str, ...],
    esperadas: set[str],
) -> None:
    pasadas = set(re.findall(r"(?<![\w-])--[a-z]+", paso["run"]))
    assert pasadas == esperadas
    with pytest.raises(SystemExit):
        cli.main([*orden, "--help"])
    conocidas = set(re.findall(r"(?<![\w-])--[a-z]+", capsys.readouterr().out))
    # --papel es de «sesion topes», en el mismo paso.
    assert pasadas - {"--papel"} <= conocidas


# ── El fino cerrar ──────────────────────────────────────────────────────────


def test_el_fino_escucha_el_cierre_la_revision_y_su_dispatch() -> None:
    eventos = CERRAR[True]
    assert eventos["issues"] == {"types": ["closed"]}
    assert eventos["pull_request_review"] == {"types": ["submitted"]}
    assert set(eventos["workflow_dispatch"]["inputs"]) == {"pr", "revision"}
    assert "pull_request_target" not in eventos
    assert CERRAR["permissions"] == {}


def test_el_evento_solo_vale_con_una_tarea_cerrada_por_el_duenno_o_la_app() -> None:
    condicion = CERRAR["jobs"]["preparar"]["if"]
    assert "github.event_name == 'issues'" in condicion
    assert "contains(github.event.issue.labels.*.name, 'tipo:tarea')" in condicion
    assert "github.event.sender.id == github.repository_owner_id" in condicion
    assert "github.event.sender.id == 362780672" in condicion


def test_la_sesion_se_llama_cierre_con_su_identidad() -> None:
    """launches.CALLERS: su marca busca el job «cierre / sesion»."""
    for fino, prefijo in ((CERRAR, "preparar"), (REPASO, "preparar-cierre")):
        sesion = fino["jobs"]["cierre"]["with"]
        assert (sesion["papel"], sesion["tarea"], sesion["skill"]) == (
            "cerrar",
            "cierre",
            "cerrar-hito",
        )
        assert sesion["prompt"] == (
            f"/menairos:cerrar-hito ${{{{ needs.{prefijo}.outputs.hito }}}}"
        )
    publicar = CERRAR["jobs"]["publicar"]
    assert (publicar["with"]["papel"], publicar["with"]["tarea"]) == (
        "cerrar",
        "cierre",
    )
    assert publicar["if"].startswith("always() && needs.preparar.result == 'success'")


def test_pedir_correccion_filtra_la_revision_y_llama_al_reutilizable_con_la_app() -> (
    None
):
    """T-20: el dispatch con el GITHUB_TOKEN daba el actor github-actions[bot], que
    sesion.yml no admite; ahora lo crea la App, solo con Actions en escritura."""
    job = CERRAR["jobs"]["pedir-correccion"]
    for trozo in (
        "github.event_name == 'pull_request_review'",
        "github.event.review.state == 'changes_requested'",
        "github.event.review.user.login == github.repository_owner",
        "github.event.review.user.type == 'User'",
        "github.event.review.user.id == github.repository_owner_id",
        "github.event.pull_request.head.repo.full_name == github.repository",
        "github.event.pull_request.user.login == 'menairos-agente[bot]'",
        "github.event.pull_request.user.id == 362780672",
        "startsWith(github.event.pull_request.head.ref, 'chore/h')",
        "endsWith(github.event.pull_request.head.ref, '-cierre')",
    ):
        assert trozo in job["if"], trozo
    assert job["permissions"] == {}
    assert job["uses"].startswith(
        "pdromer0/menairos/.github/workflows/pedir-correccion-cierre.yml@"
    )
    assert job["with"] == {
        "pr": "${{ github.event.pull_request.number }}",
        "revision": "${{ github.event.review.id }}",
        "app-client-id": "${{ vars.MENAIROS_APP_CLIENT_ID }}",
    }
    assert job["secrets"] == {
        "MENAIROS_APP_PRIVATE_KEY": "${{ secrets.MENAIROS_APP_PRIVATE_KEY }}"
    }
    assert "steps" not in job and "checkout" not in json.dumps(job)
    assert "github.token" not in json.dumps(job)


def test_el_dispatch_del_cierre_lo_crea_la_app_solo_con_actions_en_escritura() -> None:
    workflow = _yaml(PEDIR)
    assert workflow["permissions"] == {} and PEDIDO["permissions"] == {}
    entradas = _entradas("pedir-correccion-cierre.yml")
    assert set(entradas) == {"pr", "revision", "app-client-id"}
    assert [entradas[k]["type"] for k in ("pr", "revision")] == ["number", "number"]
    secretos = workflow[True]["workflow_call"]["secrets"]
    assert set(secretos) == {"MENAIROS_APP_PRIVATE_KEY"}
    [token] = [
        p for p in PEDIDO["steps"] if "create-github-app-token" in p.get("uses", "")
    ]
    assert token["id"] == "token"
    assert {k for k in token["with"] if k.startswith("permission-")} == {
        "permission-actions"
    }
    assert token["with"]["permission-actions"] == "write"
    # Sin `repositories` ni `owner`: el token es solo del repo que lo pide.
    assert set(token["with"]) == {"client-id", "private-key", "permission-actions"}
    dispatch = _paso(PEDIDO, "Pedir la corrección (workflow_dispatch)")
    assert dispatch["env"]["GH_TOKEN"] == "${{ steps.token.outputs.token }}"
    assert "github.token" not in PEDIR.read_text(encoding="utf-8").replace(
        "GITHUB_TOKEN", ""
    )
    for paso in PEDIDO["steps"]:
        assert "${{" not in str(paso.get("run", "")), paso.get("name")
        assert "checkout" not in paso.get("uses", "")


def test_ningun_workflow_admite_a_github_actions_como_actor_de_una_sesion() -> None:
    """El actor es la App; `allowed_bots` no se abre (decisión de Pedro, T-20)."""
    for ruta in sorted(WORKFLOWS.glob("*.yml")):
        texto = ruta.read_text(encoding="utf-8")
        for linea in texto.splitlines():
            if "allowed_bots" in linea and not linea.lstrip().startswith("#"):
                assert linea.split(":", 1)[1].strip() == "menairos-agente[bot]", ruta
    assert "github-actions[bot]" not in (WORKFLOWS / "sesion.yml").read_text("utf-8")


def test_la_correccion_va_con_el_dispatch_y_la_revision_de_pedro() -> None:
    jobs = CERRAR["jobs"]
    assert (
        jobs["preparar-correccion"]["if"] == "github.event_name == 'workflow_dispatch'"
    )
    assert jobs["preparar-correccion"]["with"] == {
        "pr": "${{ fromJSON(inputs.pr) }}",
        "revision": "${{ fromJSON(inputs.revision) }}",
    }
    sesion = jobs["correccion"]["with"]
    assert (sesion["papel"], sesion["tarea"], sesion["motivo"]) == (
        "corregir",
        "cierre",
        "revision-pedro",
    )
    assert sesion["revision"] == "${{ fromJSON(inputs.revision) }}"
    assert "ronda" not in sesion
    publicar = jobs["publicar-correccion"]["with"]
    assert publicar["cabeza"] == "${{ needs.preparar-correccion.outputs.cabeza }}"


def test_los_dispatch_de_un_mismo_pr_van_en_fila() -> None:
    """Un segundo dispatch de la misma revisión espera al primero y, con la cabeza
    ya movida, no pasa la puerta: no gasta otra sesión. El cierre y la revisión no
    esperan a nadie (su grupo es su propia ejecución)."""
    grupo = CERRAR["concurrency"]
    assert grupo["cancel-in-progress"] is False
    assert grupo["queue"] == "max"
    expresion = " ".join(grupo["group"].split())
    assert expresion == (
        "${{ github.event_name == 'workflow_dispatch' "
        "&& format('menairos-correccion-cierre-{0}', inputs.pr) "
        "|| format('menairos-cerrar-{0}', github.run_id) }}"
    )


@pytest.mark.parametrize("fino", [CERRAR, REPASO], ids=["cerrar", "repaso"])
def test_cada_job_llama_con_entradas_que_existen(fino: dict[Any, Any]) -> None:
    for nombre, job in fino["jobs"].items():
        if "uses" not in job:
            continue
        reutilizable = job["uses"].split("/")[-1].split("@")[0]
        entradas = _entradas(reutilizable)
        assert set(job.get("with", {})) <= set(entradas), nombre
        for clave, valor in job.get("with", {}).items():
            if entradas[clave]["type"] != "number" or not isinstance(valor, str):
                continue
            # Un número del evento; workflow_run.id con 0 si el evento es otro
            # (el repaso, #210).
            assert re.fullmatch(
                r"\$\{\{ (fromJSON\(.+\)|github\.event\.("
                r"issue\.number|pull_request\.number|review\.id"
                r"|workflow_run\.id \|\| 0)) \}\}",
                valor,
            ), (nombre, clave)


# ── Los pasos, ejecutados ───────────────────────────────────────────────────

JQ = shutil.which("jq")
BASH = shutil.which("bash") or "/bin/bash"
requiere_jq = pytest.mark.skipif(JQ is None, reason="sin jq en esta máquina")

FALSO = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$FALSO_LLAMADAS"
case "$*" in
  "sesion topes"*) cat "$FALSO_TOPES" ;;
  "rev-parse"*|"-C proyecto rev-parse"*) echo "$FALSO_MAIN" ;;
  *) cat "$FALSO_SALIDA"; exit "$FALSO_CODIGO" ;;
esac
"""


def _corre(
    tmp_path: Path,
    paso: dict[str, Any],
    salida: Any,
    codigo: int = 0,
    **entorno: str,
) -> tuple[subprocess.CompletedProcess[str], list[str], dict[str, str]]:
    binarios = tmp_path / "bin"
    binarios.mkdir(exist_ok=True)
    for programa in ("bash", "cat", "jq", "printf"):
        origen = shutil.which(programa)
        if origen and not (binarios / programa).exists():
            (binarios / programa).symlink_to(origen)
    falso = tmp_path / "menairos" / ".venv" / "bin" / "menairos"
    falso.parent.mkdir(parents=True, exist_ok=True)
    falso.write_text(FALSO, encoding="utf-8")
    falso.chmod(0o755)
    git = binarios / "git"
    git.write_text(FALSO, encoding="utf-8")
    git.chmod(0o755)
    (tmp_path / "salida.json").write_text(json.dumps(salida), encoding="utf-8")
    (tmp_path / "topes.json").write_text(
        json.dumps({"timeout_min": 105, "timeout_sesion_min": 90, "max_turnos": 100}),
        encoding="utf-8",
    )
    (tmp_path / "output").write_text("", encoding="utf-8")
    hecho = subprocess.run(
        [BASH, "-e", "-c", paso["run"]],
        cwd=tmp_path,
        env={
            "PATH": str(binarios),
            "GITHUB_WORKSPACE": str(tmp_path),
            "GITHUB_REPOSITORY": "ejemplo/ejemplo",
            "GITHUB_RUN_ID": "99",
            "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_OUTPUT": str(tmp_path / "output"),
            "GITHUB_STEP_SUMMARY": str(tmp_path / "resumen"),
            "RUNNER_TEMP": str(tmp_path),
            "FALSO_LLAMADAS": str(tmp_path / "llamadas"),
            "FALSO_SALIDA": str(tmp_path / "salida.json"),
            "FALSO_TOPES": str(tmp_path / "topes.json"),
            "FALSO_CODIGO": str(codigo),
            "FALSO_MAIN": MAIN,
            **entorno,
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    llamadas = (
        (tmp_path / "llamadas").read_text("utf-8").splitlines()
        if (tmp_path / "llamadas").exists()
        else []
    )
    salidas = dict(
        linea.split("=", 1)
        for linea in (tmp_path / "output").read_text("utf-8").splitlines()
        if "=" in linea
    )
    return hecho, llamadas, salidas


@requiere_jq
def test_el_hito_del_repaso_no_pregunta_nada(tmp_path: Path) -> None:
    hecho, llamadas, salidas = _corre(
        tmp_path, _paso(HITO, "hito"), {}, ENTRADA_ISSUE="0", ENTRADA_HITO="2"
    )
    assert hecho.returncode == 0, hecho.stderr
    assert (llamadas, salidas) == ([], {"hito": "2"})


@requiere_jq
def test_el_hito_del_evento_sale_de_la_tarea_cerrada(tmp_path: Path) -> None:
    datos = {"lanzar": True, "hito": 2, "motivo": "primer-intento", "mensaje": "x"}
    hecho, llamadas, salidas = _corre(
        tmp_path, _paso(HITO, "hito"), datos, ENTRADA_ISSUE="38", ENTRADA_HITO="0"
    )
    assert hecho.returncode == 0, hecho.stderr
    assert llamadas == [
        "sesion cerrar --repo ejemplo/ejemplo --raiz proyecto --issue 38"
    ]
    assert salidas == {"hito": "2"}


@requiere_jq
def test_un_issue_que_no_es_tarea_no_da_hito(tmp_path: Path) -> None:
    datos = {"lanzar": False, "hito": None, "motivo": "no-es-tarea", "mensaje": "x"}
    hecho, _, salidas = _corre(
        tmp_path, _paso(HITO, "hito"), datos, ENTRADA_ISSUE="53", ENTRADA_HITO="0"
    )
    assert hecho.returncode == 0, hecho.stderr
    assert salidas == {}


DECISION = {
    "lanzar": True,
    "hito": 2,
    "accion": "relanzar",
    "motivo": "primer-intento",
    "mensaje": "x",
    "seguimiento": 53,
    "rama": "chore/h2-cierre",
    "intento": 1,
    "modelo": "sonnet",
    "esfuerzo": "high",
}


@requiere_jq
def test_lo_que_se_lanza_tiene_la_rama_de_su_hito(tmp_path: Path) -> None:
    (tmp_path / "decision.json").write_text(json.dumps(DECISION), encoding="utf-8")
    hecho, _, salidas = _corre(tmp_path, _paso(DECIDIR, "resultado"), DECISION)
    assert hecho.returncode == 0, hecho.stderr
    assert salidas == {
        "hito": "2",
        "issue": "53",
        "intento": "1",
        "rama": "chore/h2-cierre",
        "main": MAIN,
        "modelo": "sonnet",
        "esfuerzo": "high",
        "timeout_min": "105",
        "timeout_sesion_min": "90",
        "max_turnos": "100",
        "artefacto": "cierre-99-1",
        "seguir": "true",
    }
    otra = DECISION | {"rama": "chore/h3-cierre"}
    (tmp_path / "decision.json").write_text(json.dumps(otra), encoding="utf-8")
    (tmp_path / "output").write_text("", encoding="utf-8")
    hecho, _, salidas = _corre(tmp_path, _paso(DECIDIR, "resultado"), otra)
    assert hecho.returncode != 0 and "seguir" not in salidas


@requiere_jq
@pytest.mark.parametrize(("lanzar", "valor"), [(True, "true"), (False, "false")])
def test_decidir_da_si_se_lanza(tmp_path: Path, lanzar: bool, valor: str) -> None:
    hecho, llamadas, salidas = _corre(
        tmp_path,
        _paso(DECIDIR, "decidir"),
        DECISION | {"lanzar": lanzar},
        ENTRADA_HITO="2",
    )
    assert hecho.returncode == 0, hecho.stderr
    assert llamadas == ["sesion cerrar --repo ejemplo/ejemplo --raiz proyecto --hito 2"]
    assert salidas == {"lanzar": valor}


CAMBIOS = {
    "pr": 60,
    "cabeza": CABEZA,
    "rama": "chore/h2-cierre",
    "issue": 53,
    "tarea": "cierre",
    "hito": 2,
    "revision": 4567,
    "cuerpo": "V1: al siguiente hito",
    "modelo": "sonnet",
    "esfuerzo": "high",
}


@requiere_jq
def test_la_puerta_de_la_correccion_da_lo_que_necesita_la_sesion(
    tmp_path: Path,
) -> None:
    hecho, llamadas, salidas = _corre(
        tmp_path,
        _paso(PUERTA, "puerta"),
        CAMBIOS,
        ENTRADA_PR="60",
        ENTRADA_REVISION="4567",
    )
    assert hecho.returncode == 0, hecho.stderr
    assert llamadas[0] == (
        "sesion cambios --repo ejemplo/ejemplo --pr 60 --revision 4567 --raiz proyecto"
    )
    assert (salidas["seguir"], salidas["cabeza"], salidas["issue"]) == (
        "true",
        CABEZA,
        "53",
    )
    assert salidas["artefacto"] == "correccion-cierre-99-1"


@requiere_jq
def test_una_revision_que_no_vale_no_lanza_la_sesion(tmp_path: Path) -> None:
    """A2: un dispatch a mano con una revisión de otra cuenta sale con 1."""
    hecho, _, salidas = _corre(
        tmp_path,
        _paso(PUERTA, "puerta"),
        {"cambios": None, "motivo": "la revisión 4567 no es de la cuenta del dueño"},
        1,
        ENTRADA_PR="60",
        ENTRADA_REVISION="4567",
    )
    assert hecho.returncode == 0, hecho.stderr
    assert salidas == {"seguir": "false"}


@requiere_jq
def test_sin_poder_leerla_el_job_falla(tmp_path: Path) -> None:
    hecho, _, salidas = _corre(
        tmp_path, _paso(PUERTA, "puerta"), {}, 2, ENTRADA_PR="60", ENTRADA_REVISION="1"
    )
    assert hecho.returncode != 0 and "seguir" not in salidas


def test_el_cierre_del_repaso_no_cuenta_para_avisar() -> None:
    """El aviso del tope diario es de implementar: el cierre no lo cambia."""
    assert REPASO["jobs"]["avisar"]["needs"] == ["repasar", "sesion"]


GH_FALSO = """#!/usr/bin/env bash
printf '%s|%s\\n' "$GH_TOKEN" "$*" >> "$FALSO_LLAMADAS"
"""


def _con_gh_falso(tmp_path: Path) -> None:
    (tmp_path / "bin").mkdir(exist_ok=True)
    gh = tmp_path / "bin" / "gh"
    gh.write_text(GH_FALSO, encoding="utf-8")
    gh.chmod(0o755)


def test_el_dispatch_va_con_el_token_de_la_app_y_las_entradas_del_pr(
    tmp_path: Path,
) -> None:
    _con_gh_falso(tmp_path)
    hecho, llamadas, _ = _corre(
        tmp_path,
        _paso(PEDIDO, "Pedir la corrección (workflow_dispatch)"),
        {},
        GH_TOKEN="token-de-la-app",
        RAMA_DEFECTO="main",
        PR="12",
        REVISION="345",
    )
    assert hecho.returncode == 0, hecho.stderr
    assert llamadas == [
        "token-de-la-app|api --method POST "
        "repos/ejemplo/ejemplo/actions/workflows/cerrar.yml/dispatches "
        "-f ref=main -f inputs[pr]=12 -f inputs[revision]=345"
    ]


@pytest.mark.parametrize(
    ("pr", "revision"), [("0", "345"), ("12", "x"), ("1;id", "345"), ("", "345")]
)
def test_unas_entradas_que_no_son_numeros_no_piden_nada(
    tmp_path: Path, pr: str, revision: str
) -> None:
    _con_gh_falso(tmp_path)
    hecho, llamadas, _ = _corre(
        tmp_path,
        _paso(PEDIDO, "Entradas"),
        {},
        ENTRADA_PR=pr,
        ENTRADA_REVISION=revision,
    )
    assert hecho.returncode == 1
    assert llamadas == []
