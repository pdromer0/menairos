"""Tests del workflow ``sesion.yml`` (T-06, hito-1.md 1.6).

La sesión del modelo corre sin token de escritura, con la barrera que genera la
CLI de Menairos fuera del proyecto y sin leer los ajustes del proyecto, con la
CLI y el plugin del commit del workflow, y el job falla si el ``init`` no trae
el plugin y la skill. Se comprueba sobre el YAML y sobre el texto, sin lanzarlo:
las ejecuciones reales son las verificaciones de T-06 en menairos-prueba.
"""

import re
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from menairos import cli, session_settings

WORKFLOW = Path(__file__).parents[1] / ".github" / "workflows" / "sesion.yml"
ACCIONES = {
    "actions/checkout": ("3d3c42e5aac5ba805825da76410c181273ba90b1", "v7.0.1"),
    "astral-sh/setup-uv": ("36300bab3f61b84e19f32b6bd26b7897f3c7e951", "v10.4.2"),
    "anthropics/claude-code-action": (
        "d305b0f28abc435c6c13fb5a49abec683fbfc74f",
        "v1.0.296",
    ),
    "actions/upload-artifact": ("cf430e030ddbb5b0abf93d22962f4752f3646cd9", "v7.0.2"),
}
"""Las acciones, con el SHA y la versión verificados con ``git ls-remote`` (T-06)."""
REPETIR = (
    "si cambia claude-code-action, cambia también Claude Code (la acción lo fija: "
    "2.1.337 en v1.0.296): repite V4, V11 y V12 antes de subirla (anexo de T-06)"
)
RAIZ = "/usr/local/lib/menairos"
"""Lo que corre fuera del sandbox, de root (T-06-D20)."""
CLI = f"{RAIZ}/repo/.venv/bin/menairos"
AJUSTES = f"{RAIZ}/ajustes.json"
CASA = f"{RAIZ}/casa"
RUN_SH = Path(__file__).parents[1] / "plugin" / "hooks" / "run.sh"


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


VERSION = "La versión de Menairos (job.workflow_sha)"


def test_el_token_solo_llega_a_la_sesion_al_contexto_y_a_la_version() -> None:
    sesion = _sesion()
    assert sesion["with"]["github_token"] == "${{ github.token }}"
    assert _paso("Contexto de la tarea")["env"]["GH_TOKEN"] == "${{ github.token }}"
    assert _paso(VERSION)["env"]["GH_TOKEN"] == "${{ github.token }}"
    for paso in _pasos():
        if paso.get("name") in (sesion["name"], "Contexto de la tarea", VERSION):
            assert "secrets." not in str(paso) or paso["name"] == sesion["name"]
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
        assert (sha, resto.strip()) == (
            ACCIONES[accion][0],
            f"# {ACCIONES[accion][1]}",
        ), REPETIR if accion == "anthropics/claude-code-action" else accion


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


ROOT = "Menairos de root, fuera de lo que la sesión puede escribir"


def test_menairos_sale_del_commit_del_workflow_y_queda_fuera_del_proyecto() -> None:
    [_, menairos] = _de("actions/checkout")
    assert menairos["with"]["repository"] == "${{ job.workflow_repository }}"
    assert menairos["with"]["ref"] == "${{ job.workflow_sha }}"
    carpeta = menairos["with"]["path"]
    orden = _junta_lineas(_paso(ROOT)["run"])
    assert f'mv "$GITHUB_WORKSPACE/{carpeta}" {RAIZ}/repo' in orden


def _junta_lineas(texto: str) -> str:
    return re.sub(r"\\\n\s*", "", texto)


def test_menairos_es_de_root_y_no_esta_donde_la_sesion_escribe() -> None:
    """Decisión de Pedro (T-06-D20): V11 vio que Bash escribe en $RUNNER_TEMP y ~."""
    orden = _junta_lineas(_paso(ROOT)["run"])
    assert f"uv sync --directory {RAIZ}/repo --locked --no-dev" in orden
    for opcion in ("--no-config", "--no-editable", "--managed-python"):
        assert opcion in orden, opcion
    assert f"UV_PYTHON_INSTALL_DIR={RAIZ}/python" in orden
    assert f"mkdir {CASA}" in orden
    assert f"sudo chown -R root:root {RAIZ}" in orden
    assert f"sudo chmod -R go-w {RAIZ}" in orden
    assert orden.index("chown") > orden.index("uv sync") > orden.index("mv ")
    assert f'echo "{RAIZ}/repo/.venv/bin" >> "$GITHUB_PATH"' in orden
    assert _job()["env"]["MENAIROS_CLI"] == CLI
    texto = WORKFLOW.read_text(encoding="utf-8")
    assert "$RUNNER_TEMP/menairos/" not in texto
    assert "runner.temp }}/menairos" not in texto
    pasos = _pasos()
    assert pasos.index(_paso(ROOT)) < pasos.index(_sesion())


def test_ningun_paso_busca_la_cli_en_el_path() -> None:
    for paso in _pasos():
        orden = paso.get("run", "")
        assert not re.search(r"(^|[\s;(])menairos ", orden), paso["name"]


def test_los_hooks_llaman_a_la_misma_cli_por_su_ruta() -> None:
    texto = RUN_SH.read_text(encoding="utf-8")
    assert f"cli={CLI}" in texto
    assert "export PATH=/usr/bin:/bin" in texto
    assert "export PYTHONNOUSERSITE=1" in texto


def test_el_plugin_llega_por_ruta_local_desde_ese_commit() -> None:
    con = _sesion()["with"]
    assert con["plugin_marketplaces"] == f"{RAIZ}/repo"
    # La regla que deja leer el plugin apunta a esa misma carpeta (T-06-D35).
    assert RAIZ == session_settings.ROOT_INSTALL
    assert session_settings.PLUGIN_READ == f"Read(/{RAIZ}/repo/plugin/**)"
    assert con["plugins"] == "menairos@menairos"
    assert con["allowed_bots"] == "menairos-agente[bot]"


# ── La barrera ──────────────────────────────────────────────────────────────


def test_los_ajustes_los_genera_la_cli_fuera_del_proyecto() -> None:
    orden = _paso("Ajustes de la sesión (la barrera)")["run"]
    temporal = "$RUNNER_TEMP/menairos-ajustes.json"
    assert (
        f'"$MENAIROS_CLI" sesion ajustes --papel "$papel" --raiz "$GITHUB_WORKSPACE" '
        f'--salida "{temporal}"'
    ) in orden
    assert 'if [ "$ENTRADA_PAPEL" = revisar ]; then papel=revisar; fi' in orden
    assert f'sudo install -o root -g root -m 644 "{temporal}" {AJUSTES}' in orden
    assert orden.strip().endswith(f'rm "{temporal}"')


def test_la_sesion_usa_esos_ajustes_y_no_lee_los_del_proyecto() -> None:
    argumentos = _argumentos()
    assert argumentos[argumentos.index("--settings") + 1] == AJUSTES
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
    assert '"$MENAIROS_CLI" contexto "$ENTRADA_ISSUE" --json >' in orden
    # El modo sale de la etiqueta, la tarea o modo.defecto: --modo solo admite
    # los de la orden /implementar (manual y didactico; T-06-D33).
    assert "--modo" not in orden
    assert "> .cache/menairos/contexto.json" in orden
    # Con 1 la sesión lee los motivos; con 2 (sin JSON) el paso falla.
    assert '[ "$codigo" -ne 2 ]\n' in orden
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


def test_lo_de_despues_no_ejecuta_nada_que_la_sesion_haya_podido_escribir() -> None:
    """Decisión de Pedro (T-06-D20): bash por su ruta, PATH y HOME de root."""
    pasos = _pasos()
    despues = pasos[pasos.index(_sesion()) + 1 :]
    for paso in despues:
        if "uses" in paso:  # upload-artifact: una acción, sin bash ni PATH
            continue
        assert paso["shell"] == "/usr/bin/bash --noprofile --norc -eo pipefail {0}"
        assert paso["env"]["PATH"] == "/usr/bin:/bin", paso["name"]
        assert paso["env"]["HOME"] == CASA, paso["name"]
        orden = paso["run"]
        if "menairos" in orden:
            assert orden.startswith("export PATH=/usr/bin:/bin\n"), paso["name"]
            assert paso["env"]["PYTHONNOUSERSITE"] == "1", paso["name"]
            assert re.findall(r"\S*menairos(?= )", orden) == [CLI], paso["name"]


def test_sin_el_plugin_o_la_skill_el_job_falla() -> None:
    init = _paso("Con qué arrancó la sesión")
    assert init["continue-on-error"] is True
    assert f'{CLI} sesion init "$fichero" --skill "$ENTRADA_SKILL"' in init["run"]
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
        ("salida.json final, con las métricas", ("salida", "completar")),
        ("La rama, en un bundle", ("sesion", "bundle")),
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


# ── El artefacto para el publicador (T-06, anexo de T-05) ───────────────────

COMPLETAR = "salida.json final, con las métricas"
BUNDLE = "La rama, en un bundle"
CARPETA = "Carpeta del artefacto"
SUBIDA = "El artefacto para el publicador"


def test_las_entradas_nuevas_no_cambian_nada_por_defecto() -> None:
    """El arnés de menairos-prueba llama a sesion.yml sin ellas."""
    entradas = _workflow()[True]["workflow_call"]["inputs"]
    for nombre in ("papel", "tarea", "rama", "main", "artefacto"):
        assert entradas[nombre]["required"] is False, nombre
        assert entradas[nombre]["default"] == "", nombre
    assert entradas["intento"]["default"] == 0


def test_las_entradas_de_la_sesion_van_antes_y_solo_con_papel() -> None:
    paso = _paso("Entradas de la sesión")
    assert paso["if"] == "inputs.papel != ''"
    orden = _junta_lineas(paso["run"])
    assert "> .cache/menairos/sesion/entradas.json" in orden
    for clave in ("issue", "tarea", "papel", "intento", "rama", "main"):
        assert f"{clave}: ${clave}" in orden, clave
    pasos = _pasos()
    assert pasos.index(paso) < pasos.index(_sesion())


def test_el_artefacto_va_en_una_carpeta_nueva_fuera_del_proyecto() -> None:
    paso = _paso(CARPETA)
    assert paso["if"] == "always() && inputs.artefacto != ''"
    assert 'mktemp -d "$RUNNER_TEMP/artefacto-XXXXXXXX"' in paso["run"]
    pasos = _pasos()
    assert pasos.index(_sesion()) < pasos.index(paso) < pasos.index(_paso(COMPLETAR))


def test_completar_y_bundle_usan_las_entradas_y_esa_carpeta() -> None:
    completar = _paso(COMPLETAR)
    assert completar["env"]["CARPETA"] == "${{ steps.artefacto.outputs.carpeta }}"
    assert completar["continue-on-error"] is True
    assert (
        f"{CLI} salida completar "
        '"$GITHUB_WORKSPACE/.cache/menairos/sesion/salida.json" '
        '--ejecucion "$fichero" --destino "$CARPETA" --raiz "$GITHUB_WORKSPACE"'
    ) in completar["run"]
    bundle = _paso(BUNDLE)
    assert bundle["env"]["ENTRADA_RAMA"] == "${{ inputs.rama }}"
    assert bundle["env"]["ENTRADA_MAIN"] == "${{ inputs.main }}"
    assert bundle["env"]["CARPETA"] == "${{ steps.artefacto.outputs.carpeta }}"
    assert "inputs.rama != ''" in bundle["if"]
    assert (
        f'{CLI} sesion bundle --proyecto "$GITHUB_WORKSPACE" --rama="$ENTRADA_RAMA" '
        '--main="$ENTRADA_MAIN" --salida "$CARPETA/rama.bundle"'
    ) in bundle["run"]
    for paso in (completar, bundle):
        assert "entradas.json" not in str(paso), paso["name"]
        assert paso["if"].startswith("always() && steps.artefacto.outcome == 'success'")


def test_solo_se_sube_la_carpeta_del_artefacto() -> None:
    subida = _paso(SUBIDA)
    assert subida["with"]["path"] == "${{ steps.artefacto.outputs.carpeta }}"
    assert subida["with"]["name"] == "${{ inputs.artefacto }}"
    assert subida["with"]["include-hidden-files"] is False
    assert subida["if"] == "always() && steps.artefacto.outcome == 'success'"
    [sola] = _de("actions/upload-artifact")
    assert sola == subida
    pasos = _pasos()
    assert pasos.index(_paso(BUNDLE)) < pasos.index(subida)


def test_el_diagnostico_no_usa_git() -> None:
    orden = _paso("Lo que dejó la sesión en la raíz del proyecto")["run"]
    assert "find " in orden and "git" not in orden


def test_los_subagentes_van_en_primer_plano_tambien_en_el_job() -> None:
    assert _job()["env"]["CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"] == "1"


def _entradas_validas(**cambios: str) -> dict[str, str]:
    entorno = {
        "ENTRADA_SKILL": "implementar",
        "ENTRADA_MODELO": "opus",
        "ENTRADA_ESFUERZO": "high",
        "ENTRADA_REF": "0123456789abcdef0123456789abcdef01234567",
        "ENTRADA_PAPEL": "implementar",
        "ENTRADA_TAREA": "T-01",
        "ENTRADA_INTENTO": "1",
        "ENTRADA_ISSUE": "19",
        "ENTRADA_RAMA": "feat/h2-saludo",
        "ENTRADA_MAIN": "0123456789abcdef0123456789abcdef01234567",
        "ENTRADA_ARTEFACTO": "sesion-1-1",
        "ENTRADA_SHA": "",
        "ENTRADA_PR": "0",
    }
    return entorno | cambios


@pytest.mark.parametrize(
    ("esfuerzo", "codigo"),
    [("low", 0), ("medium", 0), ("high", 0), ("xhigh", 1), ("max", 1), ("", 1)],
)
def test_ninguna_sesion_pasa_de_high(esfuerzo: str, codigo: int) -> None:
    """§1, tema 9: el esfuerzo máximo es high. preparar rebaja xhigh y max, y la
    sesión no acepta otro (T-06-D36). Se ejecuta el paso con bash."""
    orden = _paso("Entradas")["run"]
    bash = shutil.which("bash") or "/bin/bash"
    hecho = subprocess.run(
        [bash, "--noprofile", "--norc", "-eo", "pipefail", "-c", orden],
        env={
            "PATH": f"{Path(bash).parent}:/usr/bin:/bin",
            **_entradas_validas(ENTRADA_ESFUERZO=esfuerzo),
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert hecho.returncode == codigo, hecho.stdout
    assert ("esfuerzo no válido" in hecho.stdout) == bool(codigo)


def test_con_papel_hacen_falta_todas_sus_entradas() -> None:
    """implementar y revisar (T-08), y con papel, la tarea, el intento, la rama
    (solo implementar), main, el artefacto y el issue."""
    orden = _paso("Entradas")["run"]
    assert '"$ENTRADA_PAPEL" =~ ^(|implementar|revisar)$' in orden
    bloque = orden[orden.index('if [ -n "$ENTRADA_PAPEL" ]') :]
    for mensaje in (
        "falta la tarea",
        "falta el intento",
        "falta la rama",
        "falta main",
        "falta el artefacto",
        "falta el issue",
    ):
        assert mensaje in bloque, mensaje


# ── revisar (T-08) ──────────────────────────────────────────────────────────

SHA = "89abcdef0123456789abcdef0123456789abcdef"


def _entradas(**cambios: str) -> subprocess.CompletedProcess[str]:
    """El paso «Entradas», ejecutado con bash."""
    orden = _paso("Entradas")["run"]
    bash = shutil.which("bash") or "/bin/bash"
    return subprocess.run(
        [bash, "--noprofile", "--norc", "-eo", "pipefail", "-c", orden],
        env={
            "PATH": f"{Path(bash).parent}:/usr/bin:/bin",
            **_entradas_validas(**cambios),
        },
        capture_output=True,
        text=True,
        timeout=30,
    )


REVISAR = {
    "ENTRADA_SKILL": "revisar",
    "ENTRADA_PAPEL": "revisar",
    "ENTRADA_RAMA": "",
    "ENTRADA_SHA": SHA,
    "ENTRADA_PR": "22",
}


@pytest.mark.parametrize(
    ("cambios", "mensaje"),
    [
        ({}, None),
        ({"ENTRADA_TAREA": "cierre"}, None),
        ({"ENTRADA_SHA": ""}, "falta el sha revisado"),
        ({"ENTRADA_SHA": SHA[:39]}, "falta el sha revisado"),
        ({"ENTRADA_PR": "0"}, "falta el PR"),
        ({"ENTRADA_RAMA": "feat/h2-saludo"}, "revisar no lleva rama"),
        ({"ENTRADA_TAREA": "T-1"}, "falta la tarea"),
    ],
)
def test_revisar_necesita_su_sha_y_su_pr_y_no_lleva_rama(
    cambios: dict[str, str], mensaje: str | None
) -> None:
    hecho = _entradas(**(REVISAR | cambios))
    assert hecho.returncode == (1 if mensaje else 0), hecho.stdout
    if mensaje:
        assert mensaje in hecho.stdout


@pytest.mark.parametrize(
    ("cambios", "mensaje"),
    [
        ({"ENTRADA_SHA": SHA}, "el sha solo va con revisar"),
        ({"ENTRADA_PR": "22"}, "el PR solo va con revisar"),
        ({"ENTRADA_TAREA": "cierre"}, "falta la tarea"),
    ],
)
def test_implementar_no_lleva_sha_ni_pr_ni_cierre(
    cambios: dict[str, str], mensaje: str
) -> None:
    hecho = _entradas(**cambios)
    assert hecho.returncode == 1 and mensaje in hecho.stdout


def test_con_revisar_no_hay_uv_sync_del_proyecto() -> None:
    """Nada de la rama que escribió el modelo se ejecuta fuera del sandbox (nota 1)."""
    paso = _paso("Dependencias del proyecto (antes de la sesión, que no tiene red)")
    assert paso["if"] == "inputs.papel != 'revisar'"
    for otro in _pasos():
        if otro["name"] == paso["name"]:
            continue
        orden = str(otro.get("run", ""))
        assert "uv sync" not in orden or "--directory /usr/local/lib/menairos" in orden
        assert "scripts/" not in orden and "uv run" not in orden, otro["name"]


def test_ningun_checkout_saca_la_cabeza_del_pr() -> None:
    """La sesión trabaja en ref (main) y lee el PR por git (T-08-D10)."""
    [proyecto] = [p for p in _de("actions/checkout") if "repository" not in p["with"]]
    assert proyecto["with"]["ref"] == "${{ inputs.ref }}"
    assert proyecto["with"]["fetch-depth"] == 0


def test_la_cabeza_revisada_tiene_que_estar_antes_de_la_sesion() -> None:
    paso = _paso("La cabeza revisada está en el repositorio")
    assert paso["if"] == "inputs.papel == 'revisar'"
    assert paso["env"]["ENTRADA_SHA"] == "${{ inputs.sha }}"
    assert (
        'git -c core.hooksPath=/dev/null cat-file -e "$ENTRADA_SHA^{commit}"'
        in paso["run"]
    )
    pasos = _pasos()
    assert pasos.index(paso) < pasos.index(_sesion())


def test_entradas_json_lleva_el_sha_y_el_pr() -> None:
    orden = _junta_lineas(_paso("Entradas de la sesión")["run"])
    assert "sha: $sha" in orden and "pr: $pr" in orden


def test_completar_escribe_el_sha_solo_con_revisar() -> None:
    completar = _paso(COMPLETAR)
    assert completar["env"]["ENTRADA_SHA"] == "${{ inputs.sha }}"
    orden = completar["run"]
    assert (
        'if [ "$ENTRADA_PAPEL" = revisar ]; then opciones=(--sha "$ENTRADA_SHA"); fi'
        in orden
    )
    assert orden.rstrip().endswith('"${opciones[@]}"')


def test_con_revisar_el_contexto_llega_sin_comentarios() -> None:
    """Los de la App los escribió la sesión que hizo el PR que se revisa (T-08)."""
    paso = _paso("Contexto de la tarea")
    assert paso["env"]["ENTRADA_PAPEL"] == "${{ inputs.papel }}"
    orden = paso["run"]
    bloque = orden[orden.index('if [ "$ENTRADA_PAPEL" = revisar ]') :]
    assert "jq '.comentarios.validos = []' .cache/menairos/contexto.json" in bloque
    assert "mv " in bloque
