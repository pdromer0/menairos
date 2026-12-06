"""Tests del workflow ``sesion.yml`` (T-06, hito-1.md 1.6).

La sesión del modelo corre sin token de escritura, con la barrera que genera la
CLI de Menairos fuera del proyecto y sin leer los ajustes del proyecto, con la
CLI y el plugin del commit del workflow, y el job falla si el ``init`` no trae
el plugin y la skill. Se comprueba sobre el YAML y sobre el texto, sin lanzarlo:
las ejecuciones reales son las verificaciones de T-06 en menairos-prueba.
"""

import re
import shlex
from pathlib import Path
from typing import Any

import pytest
import yaml

from menairos import cli

WORKFLOW = Path(__file__).parents[1] / ".github" / "workflows" / "sesion.yml"
ACCIONES = {
    "actions/checkout": ("3d3c42e5aac5ba805825da76410c181273ba90b1", "v7.0.1"),
    "astral-sh/setup-uv": ("36300bab3f61b84e19f32b6bd26b7897f3c7e951", "v10.4.2"),
    "anthropics/claude-code-action": (
        "d305b0f28abc435c6c13fb5a49abec683fbfc74f",
        "v1.0.296",
    ),
}
"""Las acciones, con el SHA y la versión verificados con ``git ls-remote`` (T-06)."""
AJUSTES = "$RUNNER_TEMP/menairos-ajustes.json"


def _workflow() -> dict[Any, Any]:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _job() -> dict[str, Any]:
    [job] = _workflow()["jobs"].values()
    return job


def _pasos() -> list[dict[str, Any]]:
    return _job()["steps"]


def _de(accion: str) -> list[dict[str, Any]]:
    return [p for p in _pasos() if str(p.get("uses", "")).startswith(f"{accion}@")]


def _paso(nombre: str) -> dict[str, Any]:
    [paso] = [p for p in _pasos() if p.get("name") == nombre]
    return paso


def _sesion() -> dict[str, Any]:
    [sesion] = _de("anthropics/claude-code-action")
    return sesion


def _junta(texto: str) -> str:
    """``${{ a }}`` como ``${{a}}``, para que una expresión sea una sola palabra."""
    return texto.replace("${{ ", "${{").replace(" }}", "}}")


def _argumentos() -> list[str]:
    return shlex.split(_junta(_sesion()["with"]["claude_args"]))


# ── Disparo, permisos y tokens ──────────────────────────────────────────────


def test_solo_lo_llama_otro_workflow_y_solo_con_el_secreto_de_claude() -> None:
    disparadores = _workflow()[True]  # «on», que YAML 1.1 lee como True
    assert list(disparadores) == ["workflow_call"]
    llamada = disparadores["workflow_call"]
    assert set(llamada["secrets"]) == {"CLAUDE_CODE_OAUTH_TOKEN"}
    assert {"prompt", "skill", "issue", "ref"} <= set(llamada["inputs"])


def test_el_job_solo_lee() -> None:
    assert _workflow()["permissions"] == {}
    job = _job()
    assert job["permissions"] == {
        "contents": "read",
        "issues": "read",
        "pull-requests": "read",
    }
    assert job["runs-on"] == "ubuntu-24.04"
    assert job["timeout-minutes"] == "${{ inputs.timeout_min }}"


def test_la_clave_de_la_app_no_entra_en_el_job() -> None:
    """Decisión de Pedro (P0, b): la sesión usa GITHUB_TOKEN en lectura."""
    texto = WORKFLOW.read_text(encoding="utf-8")
    assert "MENAIROS_APP_PRIVATE_KEY" not in texto
    assert "create-github-app-token" not in texto
    assert "id-token" not in texto
    assert "secrets." not in texto.replace("secrets.CLAUDE_CODE_OAUTH_TOKEN", "")


def test_el_token_solo_llega_a_la_sesion_y_al_contexto() -> None:
    sesion = _sesion()
    assert sesion["with"]["github_token"] == "${{ github.token }}"
    assert _paso("Contexto de la tarea")["env"]["GH_TOKEN"] == "${{ github.token }}"
    for paso in _pasos():
        if paso.get("name") in (sesion["name"], "Contexto de la tarea"):
            continue
        texto = str(paso)
        assert "github.token" not in texto and "GH_TOKEN" not in texto, paso
        assert "GITHUB_TOKEN" not in texto and "secrets." not in texto, paso


def test_el_secreto_de_claude_solo_llega_a_la_sesion() -> None:
    sesion = _sesion()
    secreto = "${{ secrets.CLAUDE_CODE_OAUTH_TOKEN }}"
    assert sesion["with"]["claude_code_oauth_token"] == secreto
    assert WORKFLOW.read_text(encoding="utf-8").count("CLAUDE_CODE_OAUTH_TOKEN }}") == 1


def test_cada_accion_va_fijada_por_su_sha_con_su_version() -> None:
    texto = WORKFLOW.read_text(encoding="utf-8")
    usadas = re.findall(r"^\s*uses:\s*(\S+)(.*)$", texto, flags=re.MULTILINE)
    assert usadas
    for uso, resto in usadas:
        accion, _, sha = uso.partition("@")
        assert accion in ACCIONES, accion
        assert (sha, resto.strip()) == (ACCIONES[accion][0], f"# {ACCIONES[accion][1]}")


def test_ningun_checkout_deja_credenciales() -> None:
    sacados = _de("actions/checkout")
    assert len(sacados) == 2
    for paso in sacados:
        assert paso["with"]["persist-credentials"] is False


# ── Un solo commit de Menairos ──────────────────────────────────────────────


def test_el_commit_de_menairos_va_al_log_lo_primero() -> None:
    primero = _pasos()[0]
    assert primero["env"]["MENAIROS_SHA"] == "${{ job.workflow_sha }}"
    assert 'echo "job.workflow_sha: $MENAIROS_SHA"' in primero["run"]
    assert "$GITHUB_STEP_SUMMARY" in primero["run"]


def test_menairos_sale_del_commit_del_workflow_y_queda_fuera_del_proyecto() -> None:
    [_, menairos] = _de("actions/checkout")
    assert menairos["with"]["repository"] == "${{ job.workflow_repository }}"
    assert menairos["with"]["ref"] == "${{ job.workflow_sha }}"
    carpeta = menairos["with"]["path"]
    movido = _paso("Menairos fuera del proyecto")["run"]
    assert movido == f'mv "$GITHUB_WORKSPACE/{carpeta}" "$RUNNER_TEMP/menairos"'
    cli_paso = _paso("CLI de Menairos, con su uv.lock")["run"]
    assert (
        '--directory "$RUNNER_TEMP/menairos" --locked --no-dev --no-config' in cli_paso
    )
    assert '"$RUNNER_TEMP/menairos/.venv/bin" >> "$GITHUB_PATH"' in cli_paso


def test_el_plugin_llega_por_ruta_local_desde_ese_commit() -> None:
    con = _sesion()["with"]
    assert con["plugin_marketplaces"] == "${{ runner.temp }}/menairos"
    assert con["plugins"] == "menairos@menairos"
    assert con["allowed_bots"] == "menairos-agente[bot]"


# ── La barrera ──────────────────────────────────────────────────────────────


def test_los_ajustes_los_genera_la_cli_fuera_del_proyecto() -> None:
    orden = _paso("Ajustes de la sesión (la barrera)")["run"]
    assert orden == (
        f'menairos sesion ajustes --raiz "$GITHUB_WORKSPACE" --salida "{AJUSTES}"'
    )


def test_la_sesion_usa_esos_ajustes_y_no_lee_los_del_proyecto() -> None:
    argumentos = _argumentos()
    assert argumentos[argumentos.index("--settings") + 1] == _junta(
        "${{ runner.temp }}/menairos-ajustes.json"
    )
    assert argumentos[argumentos.index("--setting-sources") + 1] == "user"
    assert argumentos.count("--setting-sources") == 1
    assert argumentos[argumentos.index("--permission-mode") + 1] == "dontAsk"
    assert "--strict-mcp-config" in argumentos
    assert "--dangerously-skip-permissions" not in argumentos


def test_los_topes_y_el_modelo_salen_de_las_entradas() -> None:
    argumentos = _argumentos()
    for opcion, entrada in (
        ("--max-turns", "max_turnos"),
        ("--model", "modelo"),
        ("--effort", "esfuerzo"),
    ):
        valor = argumentos[argumentos.index(opcion) + 1]
        assert valor == _junta(f"${{{{ inputs.{entrada} }}}}"), opcion
    assert _sesion()["timeout-minutes"] == "${{ inputs.timeout_sesion_min }}"
    entradas = _workflow()[True]["workflow_call"]["inputs"]
    assert entradas["timeout_min"]["default"] == 20 + 90
    assert entradas["max_turnos"]["default"] == 25 + 100
    assert entradas["timeout_sesion_min"]["default"] == 110 - 15


def test_el_sandbox_tiene_bubblewrap_y_socat_y_el_borrado_de_credenciales() -> None:
    assert (
        "bubblewrap socat" in _paso("bubblewrap y socat (el sandbox de Linux)")["run"]
    )
    assert _job()["env"]["CLAUDE_CODE_SUBPROCESS_ENV_SCRUB"] == "1"


def test_bubblewrap_solo_gana_user_namespaces_con_su_perfil() -> None:
    """Decisión de Pedro (P9): el perfil de AppArmor, nunca el sysctl."""
    orden = _paso("Perfil de AppArmor de bubblewrap")["run"]
    assert "profile bwrap /usr/bin/bwrap flags=(unconfined) {" in orden
    assert "userns," in orden
    assert "sudo systemctl reload apparmor || sudo apparmor_parser -r" in orden
    texto = WORKFLOW.read_text(encoding="utf-8")
    assert "apparmor_restrict_unprivileged_userns" not in texto
    pasos = _pasos()
    assert pasos.index(_paso("Perfil de AppArmor de bubblewrap")) < pasos.index(
        _sesion()
    )


def test_los_commits_son_del_bot_de_la_app() -> None:
    con = _sesion()["with"]
    assert con["bot_id"] == "362780672"
    assert con["bot_name"] == "menairos-agente[bot]"


def test_las_dependencias_van_antes_con_la_cache_en_el_proyecto() -> None:
    paso = _paso("Dependencias del proyecto (antes de la sesión, que no tiene red)")
    assert paso["env"]["UV_CACHE_DIR"] == "${{ github.workspace }}/.cache/uv"
    pasos = _pasos()
    assert pasos.index(paso) < pasos.index(_sesion())


def test_el_contexto_se_prepara_antes_de_la_sesion() -> None:
    paso = _paso("Contexto de la tarea")
    orden = paso["run"]
    assert "menairos contexto" in orden and "--modo automatico --json" in orden
    assert "> .cache/menairos/contexto.json" in orden
    # Con 1 la sesión lee los motivos; con 2 (sin JSON) el paso falla.
    assert orden.strip().endswith('[ "$codigo" -ne 2 ]')
    pasos = _pasos()
    assert pasos.index(paso) < pasos.index(_sesion())


# ── Después de la sesión ────────────────────────────────────────────────────


def test_lo_de_despues_corre_siempre_y_sin_tokens() -> None:
    pasos = _pasos()
    despues = pasos[pasos.index(_sesion()) + 1 :]
    assert despues
    for paso in despues:
        assert str(paso.get("if", "")).startswith("always()"), paso
        assert "token" not in str(paso.get("env", {})).lower(), paso


def test_sin_el_plugin_o_la_skill_el_job_falla() -> None:
    init = _paso("Con qué arrancó la sesión")
    assert init["continue-on-error"] is True
    assert 'menairos sesion init "$fichero" --skill "$ENTRADA_SKILL"' in init["run"]
    ultimo = _pasos()[-1]
    assert ultimo["if"] == "always() && steps.init.outcome != 'success'"
    assert ultimo["run"].strip().endswith("exit 1")


# ── El texto ────────────────────────────────────────────────────────────────


def test_ningun_run_interpola_expresiones() -> None:
    for paso in _pasos():
        if "run" in paso:
            assert "${{" not in paso["run"], paso["name"]


def _opciones(capsys: pytest.CaptureFixture[str], *orden: str) -> set[str]:
    with pytest.raises(SystemExit):
        cli.main([*orden, "--help"])
    return set(re.findall(r"(?<![\w-])--[a-z]+", capsys.readouterr().out))


@pytest.mark.parametrize(
    ("paso", "orden"),
    [
        ("Ajustes de la sesión (la barrera)", ("sesion", "ajustes")),
        ("Con qué arrancó la sesión", ("sesion", "init")),
        ("Contexto de la tarea", ("contexto",)),
    ],
)
def test_las_opciones_que_pasa_existen(
    capsys: pytest.CaptureFixture[str], paso: str, orden: tuple[str, ...]
) -> None:
    texto = _paso(paso)["run"]
    pasadas = set(re.findall(r"(?<![\w-])--[a-z]+", texto))
    assert pasadas
    assert pasadas <= _opciones(capsys, *orden)
