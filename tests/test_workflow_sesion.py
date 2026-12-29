"""Tests del workflow ``sesion.yml`` (T-06, hito-1.md 1.6).

La sesión del modelo corre sin token de escritura, con la barrera que genera la
CLI de Menairos fuera del proyecto y sin leer los ajustes del proyecto, con la
CLI y el plugin del commit del workflow, y el job falla si el ``init`` no trae
el plugin y la skill. Se comprueba sobre el YAML y sobre el texto, sin lanzarlo:
las ejecuciones reales son las verificaciones de T-06 en menairos-prueba.
"""

import json
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_capturas import _bloque, png

from menairos import cli, publisher, session_settings

WORKFLOW = Path(__file__).parents[1] / ".github" / "workflows" / "sesion.yml"
WORKFLOWS = sorted(WORKFLOW.parent.glob("*.yml"))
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
BASH = shutil.which("bash") or "/bin/bash"
RUN_SH = Path(__file__).parents[1] / "plugin" / "hooks" / "run.sh"


def _workflow() -> dict[Any, Any]:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _job() -> dict[str, Any]:
    return _workflow()["jobs"]["sesion"]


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
        "checks": "read",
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
CAMBIOS = "Lo que pidió la revisión (menairos sesion cambios)"
PEDRO = "Lo que pidió Pedro (menairos sesion cambios --revision)"
DATOS = "Los datos del informe (menairos informe --recoger)"


def test_el_token_solo_llega_a_la_sesion_al_contexto_y_a_la_version() -> None:
    """Y, con corregir, a lo que pidió la revisión (T-10) o Pedro, y con cerrar, a
    los datos del informe (T-18): todos de lectura."""
    sesion = _sesion()
    assert sesion["with"]["github_token"] == "${{ github.token }}"
    lectores = ("Contexto de la tarea", VERSION, CAMBIOS, PEDRO, DATOS)
    for nombre in lectores:
        assert _paso(nombre)["env"]["GH_TOKEN"] == "${{ github.token }}", nombre
    for paso in _pasos():
        if paso.get("name") in (sesion["name"], *lectores):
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
    """Los marketplaces y los plugins los da el paso de terceros: sin plugins de
    terceros, solo el de Menairos, como en la v3.1.1 (test de abajo)."""
    con = _sesion()["with"]
    assert con["plugin_marketplaces"] == "${{ steps.terceros.outputs.mercados }}"
    assert con["plugins"] == "${{ steps.terceros.outputs.plugins }}"
    # La regla que deja leer el plugin apunta a esa misma carpeta (T-06-D35).
    assert RAIZ == session_settings.ROOT_INSTALL
    assert session_settings.PLUGIN_READ == f"Read(/{RAIZ}/repo/plugin/**)"
    assert session_settings.THIRD_PARTY_READ == f"Read(/{RAIZ}/terceros/**)"
    assert con["allowed_bots"] == "menairos-agente[bot]"


# ── Plugins de terceros (T-13 del H2) ───────────────────────────────────────

TERCEROS = "Plugins de terceros"
CLI_FALSA = """#!{python}
import json, os, sys
args = sys.argv[1:]
with open(os.environ["REGISTRO"], "a") as f:
    f.write(json.dumps(args) + "\\n")
informe = json.loads(os.environ["INFORME"])
if informe["cargan"]:
    os.mkdir(args[args.index("--salida") + 1])
print(json.dumps(informe))
sys.exit(int(os.environ.get("CODIGO", "0")))
"""
CARGA = {
    "cargan": [
        {
            "nombre": "diseno",
            "repo": "dueno/plugins",
            "commit": "c9308d8f85c0dd11919e9c9620743e5246980241",
            "ruta": "plugins/diseno",
        },
        {"nombre": "probar", "repo": "dueno/skills", "commit": "c" * 40, "ruta": "."},
    ],
    "bloqueados": [],
    "omitidos": ["solo-manual"],
}


def test_el_paso_de_terceros_va_tras_la_version_y_sin_token() -> None:
    nombres = [p.get("name") for p in _pasos()]
    assert (
        nombres.index(VERSION)
        < nombres.index(TERCEROS)
        < nombres.index(
            "Dependencias del proyecto (antes de la sesión, que no tiene red)"
        )
        < nombres.index("Ajustes de la sesión (la barrera)")
    )
    paso = _paso(TERCEROS)
    assert paso["id"] == "terceros"
    assert "if" not in paso, "corre siempre: con revisar da solo menairos@menairos"
    assert paso["env"] == {"ENTRADA_PAPEL": "${{ inputs.papel }}"}
    assert "continue-on-error" not in paso


def _terceros(
    tmp_path: Path, informe: dict[str, Any], papel: str = "implementar", codigo: int = 0
) -> tuple[subprocess.CompletedProcess[str], dict[str, str], list[list[str]], str]:
    programas = tmp_path / "bin"
    programas.mkdir()
    for nombre in ("jq", "od", "tr", "mkdir"):
        ruta = shutil.which(nombre)
        assert ruta, nombre
        (programas / nombre).symlink_to(ruta)
    sudo = programas / "sudo"
    sudo.write_text(f'#!{BASH}\necho "$*" >> "$REGISTRO_SUDO"\n', encoding="utf-8")
    sudo.chmod(0o755)
    cli_falsa = tmp_path / "menairos"
    cli_falsa.write_text(CLI_FALSA.format(python=sys.executable), encoding="utf-8")
    cli_falsa.chmod(0o755)
    temporal = tmp_path / "temp"
    temporal.mkdir()
    salida, resumen = tmp_path / "salida", tmp_path / "resumen"
    salida.touch()
    resumen.touch()
    hecho = subprocess.run(
        [BASH, "--noprofile", "--norc", "-e", "-c", _paso(TERCEROS)["run"]],
        cwd=tmp_path,
        env={
            "PATH": str(programas),
            "RUNNER_TEMP": str(temporal),
            "GITHUB_WORKSPACE": str(tmp_path / "proyecto"),
            "GITHUB_OUTPUT": str(salida),
            "GITHUB_STEP_SUMMARY": str(resumen),
            "MENAIROS_CLI": str(cli_falsa),
            "ENTRADA_PAPEL": papel,
            "INFORME": json.dumps(informe),
            "CODIGO": str(codigo),
            "REGISTRO": str(tmp_path / "registro"),
            "REGISTRO_SUDO": str(tmp_path / "sudo"),
        },
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    registro = tmp_path / "registro"
    llamadas = [json.loads(linea) for linea in registro.read_text().splitlines()]
    sudo_hecho = (tmp_path / "sudo").read_text() if (tmp_path / "sudo").exists() else ""
    return (
        hecho,
        _salidas(salida.read_text()),
        llamadas,
        sudo_hecho + resumen.read_text(),
    )


def _salidas(texto: str) -> dict[str, str]:
    """Lee GITHUB_OUTPUT como el runner: ``clave=valor`` o ``clave<<FIN``."""
    salidas: dict[str, str] = {}
    lineas = iter(texto.splitlines())
    for linea in lineas:
        if "<<" in linea:
            clave, fin = linea.split("<<", 1)
            valor: list[str] = []
            for siguiente in lineas:
                if siguiente == fin:
                    break
                valor.append(siguiente)
            salidas[clave] = "\n".join(valor)
        else:
            clave, _, valor_simple = linea.partition("=")
            salidas[clave] = valor_simple
    return salidas


@pytest.mark.skipif(shutil.which("jq") is None, reason="sin jq")
@pytest.mark.parametrize("papel", ["implementar", "revisar", ""])
def test_sin_plugins_de_terceros_la_accion_recibe_lo_de_la_v311(
    tmp_path: Path, papel: str
) -> None:
    vacio = {"cargan": [], "bloqueados": [], "omitidos": []}
    hecho, salidas, llamadas, otros = _terceros(tmp_path, vacio, papel)
    assert hecho.returncode == 0, hecho.stderr
    assert salidas == {
        "mercados": f"{RAIZ}/repo",
        "plugins": "menairos@menairos",
        "nombres": "",
    }
    assert otros == "", "ni sudo ni resumen"
    [llamada] = llamadas
    assert llamada[: llamada.index("--raiz")] == [
        "sesion",
        "terceros",
        "--papel",
        "revisar" if papel == "revisar" else "implementar",
    ]


@pytest.mark.skipif(shutil.which("jq") is None, reason="sin jq")
def test_con_plugins_de_terceros_van_de_root_y_a_la_accion(tmp_path: Path) -> None:
    hecho, salidas, _, otros = _terceros(tmp_path, CARGA)
    assert hecho.returncode == 0, hecho.stderr
    assert salidas == {
        "mercados": f"{RAIZ}/repo\n{RAIZ}/terceros",
        "plugins": "menairos@menairos\ndiseno@menairos-terceros\n"
        "probar@menairos-terceros",
        "nombres": "diseno probar",
    }
    assert f"mv {tmp_path}/temp/terceros {RAIZ}/terceros" in otros
    assert f"chown -R root:root {RAIZ}/terceros" in otros
    assert f"chmod -R go-w {RAIZ}/terceros" in otros
    assert (
        "- `diseno`: `dueno/plugins@c9308d8f85c0dd11919e9c9620743e5246980241`, "
        "ruta `plugins/diseno`"
    ) in otros
    assert "Carga probar: dueno/skills@" + "c" * 40 + " (.)" in hecho.stdout
    assert "Omitido solo-manual: no tiene el modo automatico" in hecho.stdout


@pytest.mark.skipif(shutil.which("jq") is None, reason="sin jq")
def test_con_un_plugin_bloqueado_el_paso_falla_y_no_da_salidas(tmp_path: Path) -> None:
    bloqueado = {
        "cargan": [],
        "bloqueados": [{"nombre": "guardia", "motivo": "trae hooks"}],
        "omitidos": [],
    }
    hecho, salidas, _, otros = _terceros(tmp_path, bloqueado, codigo=1)
    assert hecho.returncode == 1
    assert salidas == {}
    assert otros == ""


def test_init_exige_los_plugins_de_terceros_que_cargan() -> None:
    init = _paso("Con qué arrancó la sesión")
    assert init["env"]["TERCEROS"] == "${{ steps.terceros.outputs.nombres }}"
    assert 'terceros+=(--terceros "$nombre")' in init["run"]
    assert '"${terceros[@]}" --json' in init["run"]


# ── La barrera ──────────────────────────────────────────────────────────────


def test_los_ajustes_los_genera_la_cli_fuera_del_proyecto() -> None:
    orden = _paso("Ajustes de la sesión (la barrera)")["run"]
    temporal = "$RUNNER_TEMP/menairos-ajustes.json"
    assert (
        f'"$MENAIROS_CLI" sesion ajustes --papel "$papel" --raiz "$GITHUB_WORKSPACE" '
        f'--salida "{temporal}"'
    ) in orden
    assert (
        'if [[ "$ENTRADA_PAPEL" =~ ^(revisar|corregir|cerrar)$ ]]; then '
        'papel="$ENTRADA_PAPEL"; fi'
    ) in orden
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
    assert entradas["max_turnos"]["default"] == 25 + 250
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


ULTIMO = "Sin el plugin, la skill o metricas.json, el job falla"


def test_sin_el_plugin_o_la_skill_el_job_falla() -> None:
    init = _paso("Con qué arrancó la sesión")
    assert init["continue-on-error"] is True
    assert f'{CLI} sesion init "$fichero" --skill "$ENTRADA_SKILL"' in init["run"]
    ultimo = _pasos()[-1]
    assert ultimo["name"] == ULTIMO
    assert ultimo["if"] == (
        "always() && (steps.init.outcome != 'success' "
        "|| steps.claude.outcome != 'success')"
    )
    assert "continue-on-error" not in ultimo


def test_solo_un_papel_que_entrega_deja_el_color_al_publicador() -> None:
    """Con revisar o sin papel, una sesión que falla es un job en rojo (T-01, H2)."""
    assert _sesion()["continue-on-error"] is True
    [casos] = re.findall(
        r'case "\$ENTRADA_PAPEL" in (.+)\) entrega=si', _paso(ULTIMO)["run"]
    )
    assert casos.split(" | ") == list(publisher.DELIVERS)


@pytest.mark.parametrize("ruta", WORKFLOWS, ids=lambda ruta: ruta.name)
def test_continue_on_error_nunca_es_una_expresion(ruta: Path) -> None:
    """El runner la evalúa al acabar el paso, con los ``inputs`` ya cambiados por la
    acción compuesta (visto con el 2.338.2): las pruebas reales R3 y R4 de T-01 del
    H2 quedaron en rojo. Ejecutar los pasos con programas falsos no lo ve."""
    trabajos = yaml.safe_load(ruta.read_text(encoding="utf-8"))["jobs"]
    for trabajo in trabajos.values():
        for paso in [trabajo, *trabajo.get("steps", [])]:
            assert paso.get("continue-on-error", True) is True, paso.get("name")


def test_tras_la_sesion_todos_los_pasos_corren_aunque_falle() -> None:
    pasos = _pasos()
    for paso in pasos[pasos.index(_sesion()) + 1 :]:
        assert paso["if"].startswith("always()"), paso["name"]


def _ultimo(tmp_path: Path, papel: str, **casos: Any) -> tuple[int, str]:
    """El último paso, ejecutado: ``init`` y ``sesion`` son sus outcome; con
    ``ejecucion`` o ``metricas``, existe ese fichero."""
    carpeta = tmp_path / "artefacto"
    carpeta.mkdir()
    ejecucion = tmp_path / "claude-execution-output.json"
    if casos.get("ejecucion", True):
        ejecucion.write_text("[]", encoding="utf-8")
    if casos.get("metricas", True):
        (carpeta / "metricas.json").write_text("{}", encoding="utf-8")
    paso = _paso(ULTIMO)
    hecho = subprocess.run(
        [
            "/usr/bin/bash",
            "--noprofile",
            "--norc",
            "-eo",
            "pipefail",
            "-c",
            paso["run"],
        ],
        env={
            "PATH": "/usr/bin:/bin",
            "RUNNER_TEMP": str(tmp_path),
            "EJECUCION": "",
            "CARPETA": str(carpeta) if papel else "",
            "ENTRADA_PAPEL": papel,
            "FIN_INIT": casos.get("init", "success"),
            "FIN_SESION": casos.get("sesion", "success"),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    return hecho.returncode, hecho.stdout


@pytest.mark.parametrize("papel", publisher.DELIVERS)
@pytest.mark.parametrize(
    ("casos", "codigo"),
    [
        ({"sesion": "failure"}, 0),  # cortada: lo dice el publicador
        ({"sesion": "failure", "init": "failure", "ejecucion": False}, 0),  # tiempo
        ({"sesion": "failure", "metricas": False}, 1),
        ({"sesion": "failure", "init": "failure"}, 1),  # sin el plugin
        ({"init": "failure"}, 1),
        ({"init": "failure", "ejecucion": False}, 1),
    ],
)
def test_cuando_falla_el_job_de_una_sesion_que_entrega(
    tmp_path: Path, papel: str, casos: dict[str, Any], codigo: int
) -> None:
    assert _ultimo(tmp_path, papel, **casos)[0] == codigo


@pytest.mark.parametrize("papel", ["revisar", ""])
@pytest.mark.parametrize("ejecucion", [True, False])
@pytest.mark.parametrize(
    "casos",
    [{"sesion": "failure"}, {"init": "failure"}]
    + [{"sesion": "failure", "init": "failure"}],
)
def test_con_revisar_o_sin_papel_todo_fallo_es_rojo(
    tmp_path: Path, papel: str, ejecucion: bool, casos: dict[str, Any]
) -> None:
    assert _ultimo(tmp_path, papel, ejecucion=ejecucion, **casos)[0] == 1


def test_completar_recibe_como_acabo_la_sesion_y_su_tope() -> None:
    paso = _paso("salida.json final, con las métricas")
    assert paso["env"]["FIN_SESION"] == "${{ steps.claude.outcome }}"
    assert paso["env"]["ENTRADA_TOPE"] == "${{ inputs.max_turnos }}"
    assert '--fin-sesion "$FIN_SESION" --max-turnos "$ENTRADA_TOPE"' in paso["run"]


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
        (TERCEROS, ("sesion", "terceros")),
        ("salida.json final, con las métricas", ("salida", "completar")),
        ("La rama, en un bundle", ("sesion", "bundle")),
        ("Contexto de la tarea", ("contexto",)),
        (CAMBIOS, ("sesion", "cambios")),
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
        "ENTRADA_CABEZA": "",
        "ENTRADA_MOTIVO": "",
        "ENTRADA_RONDA": "0",
        "ENTRADA_REVISION": "0",
        "EVENTO": "workflow_dispatch",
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
    """implementar, revisar (T-08), corregir (T-10) y cerrar (T-18), y con papel,
    la tarea, el intento, la rama (implementar, corregir y cerrar), main, el
    artefacto y el issue."""
    orden = _paso("Entradas")["run"]
    assert '"$ENTRADA_PAPEL" =~ ^(|implementar|revisar|corregir|cerrar)$' in orden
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
        ({"ENTRADA_PR": "22"}, "el PR solo va con revisar y corregir"),
        ({"ENTRADA_CABEZA": SHA}, "la cabeza solo va con corregir"),
        ({"ENTRADA_MOTIVO": "cambios"}, "el motivo solo va con corregir"),
        ({"ENTRADA_RONDA": "1"}, "la ronda solo va con corregir"),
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
        'if [ "$ENTRADA_PAPEL" = revisar ]; then opciones+=(--sha "$ENTRADA_SHA"); fi'
        in orden
    )
    assert orden.rstrip().endswith('"${opciones[@]}"')


def test_con_revisar_el_contexto_llega_sin_comentarios_ni_escalado() -> None:
    """Los de la App los escribió la sesión que hizo el PR que se revisa (T-08);
    los textos del escalado también (T-14)."""
    paso = _paso("Contexto de la tarea")
    assert paso["env"]["ENTRADA_PAPEL"] == "${{ inputs.papel }}"
    orden = paso["run"]
    bloque = orden[orden.index('if [ "$ENTRADA_PAPEL" = revisar ]') :]
    filtro = "'.comentarios.validos = [] | .escalado = null'"
    assert f"jq {filtro} .cache/menairos/contexto.json" in bloque
    assert "mv " in bloque
    contexto = {
        "comentarios": {"validos": [{"texto": "del modelo"}], "ignorados": 0},
        "escalado": {"textos": {"pregunta": "del modelo"}},
        "issue": {"numero": 3},
    }
    hecho = subprocess.run(
        ["jq", "-c", filtro.strip("'")],
        input=json.dumps(contexto),
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(hecho.stdout) == {
        "comentarios": {"validos": [], "ignorados": 0},
        "escalado": None,
        "issue": {"numero": 3},
    }


# ── corregir (T-10) ─────────────────────────────────────────────────────────

CABEZA = "fedcba9876543210fedcba9876543210fedcba98"
CORREGIR = {
    "ENTRADA_PAPEL": "corregir",
    "ENTRADA_TAREA": "T-01",
    "ENTRADA_RAMA": "feat/h2-saludo",
    "ENTRADA_PR": "22",
    "ENTRADA_CABEZA": CABEZA,
    "ENTRADA_MOTIVO": "cambios",
    "ENTRADA_RONDA": "1",
    "EVENTO": "workflow_run",
}
RAMA_LOCAL = "La rama del PR, sin sacarla"


@pytest.mark.parametrize(
    ("cambios", "mensaje"),
    [
        ({}, None),
        ({"ENTRADA_MOTIVO": "conflicto", "ENTRADA_RONDA": "2"}, None),
        ({"EVENTO": "workflow_dispatch"}, None),
        ({"EVENTO": "schedule"}, None),
        ({"EVENTO": "issues"}, None),
        ({"EVENTO": "pull_request"}, "corregir no corre con el evento pull_request"),
        (
            {"EVENTO": "pull_request_target"},
            "corregir no corre con el evento pull_request_target",
        ),
        ({"EVENTO": "check_run"}, "corregir no corre con el evento check_run"),
        ({"EVENTO": "issue_comment"}, "corregir no corre con el evento issue_comment"),
        ({"ENTRADA_CABEZA": ""}, "falta la cabeza"),
        ({"ENTRADA_CABEZA": CABEZA[:39]}, "falta la cabeza"),
        ({"ENTRADA_PR": "0"}, "falta el PR"),
        ({"ENTRADA_MOTIVO": ""}, "motivo no válido"),
        ({"ENTRADA_MOTIVO": "otro"}, "motivo no válido"),
        ({"ENTRADA_RONDA": "0"}, "ronda no válida"),
        ({"ENTRADA_RONDA": "3"}, "ronda no válida"),
        ({"ENTRADA_RAMA": ""}, "falta la rama"),
        ({"ENTRADA_TAREA": "cierre"}, "falta la tarea"),
        ({"ENTRADA_SHA": SHA}, "el sha solo va con revisar"),
    ],
)
def test_corregir_necesita_su_cabeza_su_motivo_y_un_evento_que_no_es_de_pr(
    cambios: dict[str, str], mensaje: str | None
) -> None:
    """Nota 1 de Pedro: con un evento de PR la acción copia ficheros en
    .claude-pr/; corregir no corre con él."""
    hecho = _entradas(**(CORREGIR | cambios))
    assert hecho.returncode == (1 if mensaje else 0), hecho.stdout
    if mensaje:
        assert mensaje in hecho.stdout


def test_corregir_saca_main_y_sus_dependencias_son_las_de_main() -> None:
    """La cabeza del PR no se saca: ref es main (la del fino) y uv sync es el de
    ese checkout, no el de la rama que escribió el modelo."""
    paso = _paso("Dependencias del proyecto (antes de la sesión, que no tiene red)")
    assert paso["if"] == "inputs.papel != 'revisar'"
    [proyecto] = [p for p in _de("actions/checkout") if "repository" not in p["with"]]
    assert proyecto["with"]["ref"] == "${{ inputs.ref }}"
    pasos = _pasos()
    assert pasos.index(paso) < pasos.index(_paso(RAMA_LOCAL)) < pasos.index(_sesion())


def test_la_rama_del_pr_se_crea_sin_sacarla_y_sin_hooks() -> None:
    paso = _paso(RAMA_LOCAL)
    assert paso["if"] == "inputs.papel == 'corregir'"
    assert paso["env"] == {
        "ENTRADA_RAMA": "${{ inputs.rama }}",
        "ENTRADA_CABEZA": "${{ inputs.cabeza }}",
    }
    for linea in paso["run"].strip().splitlines():
        assert "git -c core.hooksPath=/dev/null " in linea, linea
    for palabra in ("checkout", "switch", "reset", "merge", "fetch", "worktree"):
        assert palabra not in paso["run"], palabra


def _git(raiz: Path, *orden: str) -> str:
    return subprocess.run(
        ["git", "-C", str(raiz), *orden],
        check=True,
        capture_output=True,
        text=True,
        env={"PATH": "/usr/bin:/bin", "HOME": str(raiz), "GIT_CONFIG_NOSYSTEM": "1"},
    ).stdout.strip()


@pytest.mark.skipif(shutil.which("git") is None, reason="sin git")
def test_la_rama_del_pr_queda_en_la_cabeza_y_el_arbol_en_main(tmp_path: Path) -> None:
    """Ejecutado con bash y git: el árbol sigue en main, la rama apunta a la
    cabeza y el hook trampa del repositorio no corre."""
    raiz = tmp_path / "proyecto"
    raiz.mkdir()
    _git(raiz, "init", "-q", "-b", "main")
    _git(raiz, "config", "user.email", "prueba@example.com")
    _git(raiz, "config", "user.name", "Prueba")
    (raiz / "a.txt").write_text("main\n", encoding="utf-8")
    _git(raiz, "add", "a.txt")
    _git(raiz, "commit", "-q", "-m", "main")
    main = _git(raiz, "rev-parse", "HEAD")
    _git(raiz, "switch", "-q", "-c", "otra")
    (raiz / "a.txt").write_text("rama\n", encoding="utf-8")
    _git(raiz, "commit", "-q", "-am", "rama")
    cabeza = _git(raiz, "rev-parse", "HEAD")
    _git(raiz, "switch", "-q", "--detach", main)
    _git(raiz, "branch", "-q", "-D", "otra")
    trampa = tmp_path / "TRAMPA"
    hook = raiz / ".git" / "hooks" / "reference-transaction"
    hook.write_text(f"#!/bin/sh\necho hook >> {trampa}\n", encoding="utf-8")
    hook.chmod(0o755)
    bash = shutil.which("bash") or "/bin/bash"
    hecho = subprocess.run(
        [
            bash,
            "--noprofile",
            "--norc",
            "-eo",
            "pipefail",
            "-c",
            _paso(RAMA_LOCAL)["run"],
        ],
        cwd=raiz,
        env={
            "PATH": "/usr/bin:/bin",
            "HOME": str(tmp_path),
            "ENTRADA_RAMA": "feat/h2-saludo",
            "ENTRADA_CABEZA": cabeza,
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert hecho.returncode == 0, hecho.stderr
    assert _git(raiz, "rev-parse", "refs/heads/feat/h2-saludo") == cabeza
    assert _git(raiz, "rev-parse", "HEAD") == main
    assert (raiz / "a.txt").read_text(encoding="utf-8") == "main\n"
    assert not trampa.exists()


def test_los_ajustes_de_corregir_son_los_suyos() -> None:
    """La barrera de implementar más git merge (session_settings, T-10)."""
    assert "corregir" in session_settings.ROLES
    orden = _paso("Ajustes de la sesión (la barrera)")["run"]
    assert '--papel "$papel"' in orden


def test_entradas_json_de_corregir_lleva_la_cabeza_el_motivo_y_la_ronda() -> None:
    paso = _paso("Entradas de la sesión")
    for nombre in ("CABEZA", "MOTIVO", "RONDA"):
        assert paso["env"][f"ENTRADA_{nombre}"] == f"${{{{ inputs.{nombre.lower()} }}}}"
    orden = _junta_lineas(paso["run"])
    bloque = orden[orden.index('if [ "$ENTRADA_PAPEL" = corregir ]') :]
    assert "{cabeza: $cabeza, motivo: $motivo, ronda: $ronda}" in bloque
    assert "--argjson ronda" in bloque


def test_lo_que_pidio_la_revision_llega_antes_de_la_sesion() -> None:
    paso = _paso(CAMBIOS)
    assert paso["if"] == "inputs.papel == 'corregir' && inputs.motivo == 'cambios'"
    orden = paso["run"]
    assert (
        '"$MENAIROS_CLI" sesion cambios --repo "$GITHUB_REPOSITORY" --pr "$ENTRADA_PR" '
        '--cabeza "$ENTRADA_CABEZA" > "$RUNNER_TEMP/cambios.json"'
    ) in orden
    assert orden.strip().endswith(
        'mv "$RUNNER_TEMP/cambios.json" .cache/menairos/sesion/cambios.json'
    )
    pasos = _pasos()
    entradas = pasos.index(_paso("Entradas de la sesión"))
    assert entradas < pasos.index(paso) < pasos.index(_sesion())


@pytest.mark.parametrize(
    ("codigo", "aviso"),
    [(0, False), (1, True), (2, False)],
)
def test_sin_revision_que_pida_cambios_falla_con_su_motivo(
    tmp_path: Path, codigo: int, aviso: bool
) -> None:
    """Ejecutado con bash: con 0 deja cambios.json; con 1 o 2 sale con ese código, y
    con 1 dice por qué."""
    cli = tmp_path / "menairos"
    cli.write_text(f"#!/bin/sh\necho '{{}}'\nexit {codigo}\n", encoding="utf-8")
    cli.chmod(0o755)
    (tmp_path / ".cache" / "menairos" / "sesion").mkdir(parents=True)
    (tmp_path / "t").mkdir()
    bash = shutil.which("bash") or "/bin/bash"
    hecho = subprocess.run(
        [bash, "--noprofile", "--norc", "-e", "-c", _paso(CAMBIOS)["run"]],
        cwd=tmp_path,
        env={
            "PATH": "/usr/bin:/bin",
            "HOME": str(tmp_path),
            "MENAIROS_CLI": str(cli),
            "GITHUB_REPOSITORY": "ejemplo/ejemplo",
            "RUNNER_TEMP": str(tmp_path / "t"),
            "ENTRADA_PR": "22",
            "ENTRADA_CABEZA": "c" * 40,
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert hecho.returncode == codigo
    destino = tmp_path / ".cache" / "menairos" / "sesion" / "cambios.json"
    assert destino.exists() is (codigo == 0)
    assert ("no tiene una revisión de la App que pida cambios" in hecho.stdout) is aviso


def test_el_bundle_de_corregir_va_desde_la_cabeza() -> None:
    bundle = _paso(BUNDLE)
    # Con implementar que continúa, la de la rama guardada (#212).
    assert bundle["env"]["ENTRADA_CABEZA"] == (
        "${{ inputs.cabeza || steps.guardada.outputs.cabeza }}"
    )
    orden = bundle["run"]
    assert (
        'if [ -n "$ENTRADA_CABEZA" ]; then opciones=(--cabeza="$ENTRADA_CABEZA"); fi'
        in orden
    )
    assert orden.rstrip().endswith('"${opciones[@]}"')


def test_tras_el_switch_la_sesion_no_lee_el_claude_de_la_rama() -> None:
    """Añadido 3 de Pedro: con corregir la sesión carga solo --setting-sources
    user (no el .claude/ que trae la rama), con los ajustes de root."""
    argumentos = _argumentos()
    assert argumentos[argumentos.index("--setting-sources") + 1] == "user"
    assert argumentos[argumentos.index("--settings") + 1] == AJUSTES
    assert "corregir" not in str(_sesion()["with"])  # los mismos argumentos


EJECUTA = re.compile(
    r"(?<![\w/.-])(git|uv|python3?|make|npm|npx|pip|sh|bash|source|scripts/)(?![\w.-])"
)


def test_tras_la_sesion_ningun_paso_ejecuta_nada_del_arbol() -> None:
    """Añadido 3 de Pedro: después de la sesión (y del git switch del modelo),
    fuera del sandbox solo corre la CLI de root por su ruta, nunca git, uv, los
    scripts del proyecto ni un intérprete."""
    pasos = _pasos()
    despues = pasos[pasos.index(_sesion()) + 1 :]
    for paso in despues:
        if "uses" in paso:
            assert paso["uses"].startswith("actions/upload-artifact@"), paso["name"]
            continue
        orden = paso["run"].replace("/usr/bin/bash", "")
        sin_cli = orden.replace(CLI, "")
        assert not EJECUTA.search(sin_cli), (paso["name"], EJECUTA.search(sin_cli))
        assert "$GITHUB_WORKSPACE/" not in sin_cli or paso["name"] in (
            COMPLETAR,
            "Lo que dejó la sesión en la raíz del proyecto",
        ), paso["name"]


def test_sin_papel_no_hay_pr_ni_cabeza() -> None:
    """El arnés de menairos-prueba llama a sesion.yml sin papel: sin PR."""
    hecho = _entradas(ENTRADA_PAPEL="", ENTRADA_PR="22")
    assert hecho.returncode == 1
    assert "el PR solo va con revisar y corregir" in hecho.stdout


# ── El tope diario (T-11): el job tope, antes de la sesión de implementar ──


def _tope() -> dict[str, Any]:
    return _workflow()["jobs"]["tope"]


def test_tope_solo_con_implementar_y_solo_lee() -> None:
    tope = _tope()
    assert tope["if"] == "inputs.papel == 'implementar'"
    assert tope["permissions"] == {"actions": "read", "contents": "read"}
    assert tope["env"] == {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "core.hooksPath",
        "GIT_CONFIG_VALUE_0": "/dev/null",
    }
    texto = yaml.safe_dump(tope)
    assert "secrets" not in texto and "create-github-app-token" not in texto
    for paso in tope["steps"]:
        if "uses" in paso and paso["uses"].startswith("actions/checkout@"):
            assert paso["with"]["persist-credentials"] is False
    corre = [p["run"] for p in tope["steps"] if "run" in p]
    # Nada del proyecto: solo la CLI de Menairos, uv sync de Menairos y jq.
    assert not any(
        re.search(r"(scripts/|uv run|make |npm |pytest|proyecto/)", r) for r in corre
    )


def test_la_sesion_espera_al_tope_y_solo_arranca_con_lanzar_o_sin_tope() -> None:
    sesion = _job()
    assert sesion["needs"] == "tope"
    assert sesion["if"] == (
        "!cancelled() && (needs.tope.result == 'skipped' || "
        "(needs.tope.result == 'success' && needs.tope.outputs.estado == 'lanzar'))"
    )


def test_el_reutilizable_da_el_estado_del_tope() -> None:
    salidas = _workflow()[True]["workflow_call"]["outputs"]
    # Un job tope caído (sin estado) con implementar cuenta como ilegible: ni
    # publicar ni el en-curso puesto; con los demás papeles, vacía.
    assert salidas["tope"]["value"] == (
        "${{ jobs.tope.outputs.estado "
        "|| (inputs.papel == 'implementar' && 'ilegible' || '') }}"
    )
    assert salidas["consumo"]["value"] == "${{ jobs.tope.outputs.consumo }}"
    assert _tope()["outputs"] == {
        "estado": "${{ steps.contar.outputs.estado }}",
        "consumo": "${{ steps.contar.outputs.consumo }}",
    }


FALSO_CONSUMO = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$FALSO_LLAMADAS"
printf '%s' "$FALSO_SALIDA"
exit "$FALSO_CODIGO"
"""


def _cuenta(tmp_path: Path, salida: str, codigo: int) -> tuple[int, str, str, str]:
    binarios = tmp_path / "bin"
    binarios.mkdir()
    for programa in ("bash", "jq", "cat"):
        origen = shutil.which(programa)
        assert origen
        (binarios / programa).symlink_to(origen)
    falso = tmp_path / "menairos" / ".venv" / "bin" / "menairos"
    falso.parent.mkdir(parents=True)
    falso.write_text(FALSO_CONSUMO, encoding="utf-8")
    falso.chmod(0o755)
    [paso] = [p for p in _tope()["steps"] if p.get("id") == "contar"]
    hecho = subprocess.run(
        ["bash", "-e", "-c", paso["run"]],
        cwd=tmp_path,
        env={
            "PATH": str(binarios),
            "GITHUB_WORKSPACE": str(tmp_path),
            "GITHUB_REPOSITORY": "ejemplo/ejemplo",
            "GITHUB_OUTPUT": str(tmp_path / "output"),
            "GITHUB_STEP_SUMMARY": str(tmp_path / "resumen"),
            "RUNNER_TEMP": str(tmp_path),
            "FALSO_LLAMADAS": str(tmp_path / "llamadas"),
            "FALSO_SALIDA": salida,
            "FALSO_CODIGO": str(codigo),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    llamadas = (tmp_path / "llamadas").read_text(encoding="utf-8")
    return (
        hecho.returncode,
        (tmp_path / "output").read_text(encoding="utf-8"),
        llamadas,
        hecho.stdout,
    )


@pytest.mark.parametrize(
    ("salida", "codigo", "estado"),
    [
        (
            '{"dia": "2026-12-08", "sesiones": 14, "tope": 15, "lanzar": true}',
            0,
            "lanzar",
        ),
        (
            '{"dia": "2026-12-08", "sesiones": 15, "tope": 15, "lanzar": false}',
            0,
            "agotado",
        ),
        ("", 2, "ilegible"),
        ("no es json", 0, "ilegible"),
        ('{"dia": "2026-12-08"}', 0, "ilegible"),
    ],
)
def test_el_tope_nunca_acaba_en_rojo_y_dice_su_estado(
    tmp_path: Path, salida: str, codigo: int, estado: str
) -> None:
    salio, output, llamadas, stdout = _cuenta(tmp_path, salida, codigo)
    assert salio == 0
    assert f"estado={estado}\n" in output
    assert llamadas == "consumo dia --repo ejemplo/ejemplo --raiz proyecto\n"
    if estado == "lanzar":
        assert "::error" not in stdout
        assert (
            'consumo={"dia":"2026-12-08","sesiones":14,"tope":15,"lanzar":true}'
            in output
        )
    else:
        assert "::error title=Menairos::" in stdout


# ── La cuota de Max agotada (T-16, R-19) ────────────────────────────────────


def test_la_senal_de_cuota_la_deja_el_paso_de_confianza_en_la_carpeta_que_se_sube() -> (
    None
):
    """`cuota.json` lo escribe `salida completar`, fuera del sandbox y después de
    la sesión, en la carpeta que solo escribe el workflow y que es la que se sube.
    El paso corre también si la sesión murió, y su fallo no tumba el job."""
    completar = _paso(COMPLETAR)
    assert completar["if"].startswith("always() && steps.artefacto.outcome")
    assert completar["continue-on-error"] is True
    assert completar["env"]["EJECUCION"] == "${{ steps.claude.outputs.execution_file }}"
    assert completar["env"]["CARPETA"] == _paso(SUBIDA)["with"]["path"]
    pasos = _pasos()
    assert pasos.index(_sesion()) < pasos.index(completar) < pasos.index(_paso(SUBIDA))
    # Ningún otro paso escribe la bandera (solo la escribe la CLI, desde completar).
    otros = [p["name"] for p in pasos if "cuota.json" in str(p.get("run", ""))]
    assert otros == []


def test_el_paso_que_deja_la_cuota_corre_sin_perfiles_ni_el_path_de_la_sesion() -> None:
    completar = _paso(COMPLETAR)
    assert completar["shell"].startswith("/usr/bin/bash --noprofile --norc")
    assert completar["env"]["PATH"] == "/usr/bin:/bin"
    assert completar["env"]["HOME"] == CASA


def test_completar_cita_la_cuota_en_su_ayuda(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        cli.main(["salida", "completar", "--help"])
    ayuda = " ".join(capsys.readouterr().out.split())
    assert "cuota.json" in ayuda and "no gasta el intento" in ayuda


# ── cerrar y el corregir del PR de cierre (T-18) ────────────────────────────

CERRAR = {
    "ENTRADA_SKILL": "cerrar-hito",
    "ENTRADA_PAPEL": "cerrar",
    "ENTRADA_TAREA": "cierre",
    "ENTRADA_ISSUE": "53",
    "ENTRADA_RAMA": "chore/h2-cierre",
    "EVENTO": "issues",
}


@pytest.mark.parametrize(
    ("cambios", "mensaje"),
    [
        ({}, None),
        ({"EVENTO": "schedule"}, None),
        ({"ENTRADA_TAREA": "T-01"}, "cerrar va con la tarea cierre"),
        ({"ENTRADA_RAMA": "feat/h2-saludo"}, "cerrar va con la rama de cierre"),
        ({"ENTRADA_RAMA": "chore/h02-cierre"}, "cerrar va con la rama de cierre"),
        ({"ENTRADA_RAMA": ""}, "cerrar va con la rama de cierre"),
        ({"ENTRADA_PR": "22"}, "el PR solo va con revisar y corregir"),
        ({"ENTRADA_CABEZA": CABEZA}, "la cabeza solo va con corregir"),
        ({"ENTRADA_REVISION": "7"}, "la revisión solo va con revision-pedro"),
    ],
)
def test_cerrar_va_con_la_identidad_de_cierre(
    cambios: dict[str, str], mensaje: str | None
) -> None:
    hecho = _entradas(**(CERRAR | cambios))
    assert hecho.returncode == (1 if mensaje else 0), hecho.stdout
    if mensaje:
        assert mensaje in hecho.stdout


CORREGIR_CIERRE = CORREGIR | {
    "ENTRADA_SKILL": "cerrar-hito",
    "ENTRADA_TAREA": "cierre",
    "ENTRADA_ISSUE": "53",
    "ENTRADA_RAMA": "chore/h2-cierre",
    "ENTRADA_MOTIVO": "revision-pedro",
    "ENTRADA_RONDA": "0",
    "ENTRADA_REVISION": "4567",
    "EVENTO": "workflow_dispatch",
}


@pytest.mark.parametrize(
    ("cambios", "mensaje"),
    [
        ({}, None),
        ({"EVENTO": "pull_request_review"}, "corregir no corre con el evento"),
        ({"ENTRADA_TAREA": "T-01"}, "revision-pedro va con la tarea cierre"),
        ({"ENTRADA_RONDA": "1"}, "revision-pedro va sin ronda"),
        ({"ENTRADA_REVISION": "0"}, "falta la revisión de Pedro"),
        ({"ENTRADA_MOTIVO": "cambios"}, "falta la tarea"),
    ],
)
def test_el_corregir_del_cierre_sigue_la_revision_de_pedro_sin_ronda(
    cambios: dict[str, str], mensaje: str | None
) -> None:
    """Lo lanza un workflow_dispatch, nunca el evento pull_request_review (T-10)."""
    hecho = _entradas(**(CORREGIR_CIERRE | cambios))
    assert hecho.returncode == (1 if mensaje else 0), hecho.stdout
    if mensaje:
        assert mensaje in hecho.stdout


def test_con_cerrar_los_datos_del_informe_se_recogen_antes_de_la_sesion() -> None:
    """La sesión no tiene red (B1): el paso, con el token del job, antes de ella."""
    paso = _paso(DATOS)
    assert paso["if"] == "inputs.papel == 'cerrar'"
    assert 'informe "$hito" --raiz "$GITHUB_WORKSPACE" --recoger' in paso["run"]
    assert ".cache/menairos/sesion/datos-informe.json" in paso["run"]
    pasos = _pasos()
    assert pasos.index(paso) < pasos.index(_sesion())
    assert _paso("Contexto de la tarea")["if"] == (
        "inputs.issue != 0 && (inputs.tarea != 'cierre' || inputs.papel == 'revisar')"
    )


def test_el_revisar_del_pr_de_cierre_si_tiene_contexto() -> None:
    """Su skill para sin contexto.json y espera los sin-marca del seguimiento."""
    condicion = _paso("Contexto de la tarea")["if"]
    assert "inputs.papel == 'revisar'" in condicion


def _entradas_sesion(
    tmp_path: Path, **cambios: str
) -> tuple[subprocess.CompletedProcess[str], dict[str, Any] | None]:
    """El paso «Entradas de la sesión», ejecutado con bash y jq."""
    (tmp_path / "t").mkdir()
    bash = shutil.which("bash") or "/bin/bash"
    entorno = {
        "ENTRADA_ISSUE": "53",
        "ENTRADA_TAREA": "cierre",
        "ENTRADA_PAPEL": "revisar",
        "ENTRADA_INTENTO": "1",
        "ENTRADA_RAMA": "",
        "ENTRADA_MAIN": "a" * 40,
        "ENTRADA_SHA": "b" * 40,
        "ENTRADA_PR": "60",
        "ENTRADA_CABEZA": "",
        "ENTRADA_MOTIVO": "",
        "ENTRADA_RONDA": "0",
        "ENTRADA_REVISION": "0",
    } | cambios
    hecho = subprocess.run(
        [
            bash,
            "--noprofile",
            "--norc",
            "-eo",
            "pipefail",
            "-c",
            _paso("Entradas de la sesión")["run"],
        ],
        cwd=tmp_path,
        env={"PATH": "/usr/bin:/bin", "RUNNER_TEMP": str(tmp_path / "t"), **entorno},
        capture_output=True,
        text=True,
        timeout=30,
    )
    destino = tmp_path / ".cache" / "menairos" / "sesion" / "entradas.json"
    datos = json.loads(destino.read_text("utf-8")) if destino.exists() else None
    return hecho, datos


@pytest.mark.skipif(shutil.which("jq") is None, reason="sin jq")
def test_el_revisar_del_pr_de_cierre_no_tiene_rama_ni_hito(tmp_path: Path) -> None:
    """Con revisar no hay rama: sacar de ella el hito rompía el paso."""
    hecho, datos = _entradas_sesion(tmp_path)
    assert hecho.returncode == 0, hecho.stderr
    assert datos is not None
    assert datos["papel"] == "revisar" and datos["tarea"] == "cierre"
    assert "hito" not in datos and "revision" not in datos


@pytest.mark.skipif(shutil.which("jq") is None, reason="sin jq")
@pytest.mark.parametrize(
    ("cambios", "revision"),
    [
        ({"ENTRADA_PAPEL": "cerrar"}, 0),
        (
            {
                "ENTRADA_PAPEL": "corregir",
                "ENTRADA_CABEZA": "c" * 40,
                "ENTRADA_MOTIVO": "revision-pedro",
                "ENTRADA_REVISION": "4567",
            },
            4567,
        ),
    ],
)
def test_cerrar_y_su_correccion_llevan_el_hito_de_la_rama(
    tmp_path: Path, cambios: dict[str, str], revision: int
) -> None:
    hecho, datos = _entradas_sesion(
        tmp_path, ENTRADA_RAMA="chore/h2-cierre", ENTRADA_PR="0", **cambios
    )
    assert hecho.returncode == 0, hecho.stderr
    assert datos is not None
    assert datos["hito"] == 2 and datos["revision"] == revision


def test_la_revision_de_pedro_se_vuelve_a_leer_y_su_cabeza_es_la_de_la_puerta() -> None:
    paso = _paso(PEDRO)
    assert paso["if"] == (
        "inputs.papel == 'corregir' && inputs.motivo == 'revision-pedro'"
    )
    assert '--revision "$ENTRADA_REVISION"' in paso["run"]
    assert (
        '[ "$(jq -r \'.cabeza\' "$RUNNER_TEMP/cambios.json")" = "$ENTRADA_CABEZA" ]'
        in paso["run"]
    )
    assert _paso(CAMBIOS)["if"] == (
        "inputs.papel == 'corregir' && inputs.motivo == 'cambios'"
    )


# ── Las capturas del cierre (T-16) ──────────────────────────────────────────

CAPTURAS = "Las capturas del cierre"


def test_las_capturas_solo_se_copian_con_cerrar_y_no_tumban_el_job() -> None:
    paso = _paso(CAPTURAS)
    assert paso["if"] == (
        "always() && steps.artefacto.outcome == 'success' && inputs.papel == 'cerrar'"
    )
    assert paso["continue-on-error"] is True
    assert paso["shell"] == "/usr/bin/bash --noprofile --norc -eo pipefail {0}"
    assert paso["env"]["PATH"] == "/usr/bin:/bin"
    assert paso["env"]["PYTHONNOUSERSITE"] == "1"
    assert paso["env"]["CARPETA"] == "${{ steps.artefacto.outputs.carpeta }}"
    assert (
        f'{CLI} sesion capturas --proyecto "$GITHUB_WORKSPACE" --hito "$hito" '
        '--destino "$CARPETA/capturas"'
    ) in paso["run"]
    pasos = _pasos()
    assert pasos.index(_paso(BUNDLE)) < pasos.index(paso) < pasos.index(_paso(SUBIDA))


def _capturas(tmp_path: Path, rama: str) -> subprocess.CompletedProcess[str]:
    """El paso, ejecutado con bash y la CLI de este repo en lugar de la de root."""
    cli_real = Path(cli.__file__).parents[2] / ".venv" / "bin" / "menairos"
    if not cli_real.exists():
        pytest.skip("sin la CLI instalada en .venv")
    proyecto, carpeta = tmp_path / "proyecto", tmp_path / "artefacto"
    carpeta.mkdir()
    origen = proyecto / "docs" / "specs" / "hito-2" / "capturas"
    origen.mkdir(parents=True)
    (origen / "inicio.png").write_bytes(png())
    (origen / "texto.png").write_bytes(png(antes=(_bloque(b"tEXt", b"x\x00y"),)))
    return subprocess.run(
        [
            "/usr/bin/bash",
            "--noprofile",
            "--norc",
            "-eo",
            "pipefail",
            "-c",
            _paso(CAPTURAS)["run"].replace(CLI, str(cli_real)),
        ],
        env={
            "PATH": "/usr/bin:/bin",
            "GITHUB_WORKSPACE": str(proyecto),
            "ENTRADA_RAMA": rama,
            "CARPETA": str(carpeta),
        },
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_el_paso_de_las_capturas_copia_solo_las_validas_del_hito_de_la_rama(
    tmp_path: Path,
) -> None:
    hecho = _capturas(tmp_path, "chore/h2-cierre")
    assert hecho.returncode == 0, hecho.stderr
    assert [p.name for p in (tmp_path / "artefacto" / "capturas").iterdir()] == [
        "inicio.png"
    ]
    assert "Rechazada «texto.png»" in hecho.stdout


def test_el_paso_de_las_capturas_falla_con_una_rama_que_no_es_de_cierre(
    tmp_path: Path,
) -> None:
    hecho = _capturas(tmp_path, "chore/h2-cierre; rm -rf x")
    assert hecho.returncode != 0
    assert hecho.stderr == ""  # lo para el paso, sin llegar a la CLI
    assert not (tmp_path / "artefacto" / "capturas").exists()


# ── implementar que continúa desde la rama guardada (#212) ──────────────────

GUARDADA = "La rama guardada, sin sacarla"
AJUSTES_PASO = "Ajustes de la sesión (la barrera)"


def test_la_rama_guardada_va_tras_el_contexto_y_antes_de_ajustes_y_sesion() -> None:
    pasos = _pasos()
    assert (
        pasos.index(_paso("Contexto de la tarea"))
        < pasos.index(_paso(GUARDADA))
        < pasos.index(_paso(AJUSTES_PASO))
        < pasos.index(_paso("Entradas de la sesión"))
        < pasos.index(_sesion())
    )


def test_la_rama_guardada_solo_con_implementar_sin_token_ni_checkout() -> None:
    paso = _paso(GUARDADA)
    assert paso["id"] == "guardada"
    assert paso["if"] == "inputs.papel == 'implementar'"
    assert paso["env"] == {"ENTRADA_RAMA": "${{ inputs.rama }}"}
    for linea in paso["run"].splitlines():
        if linea.strip().startswith("git"):
            assert "git -c core.hooksPath=/dev/null " in linea, linea
    for palabra in ("checkout", "switch", "reset", "fetch", "worktree", "GH_TOKEN"):
        assert palabra not in paso["run"], palabra


def test_los_ajustes_llevan_continua_solo_con_la_rama_guardada() -> None:
    paso = _paso(AJUSTES_PASO)
    assert paso["env"]["ENTRADA_GUARDADA"] == "${{ steps.guardada.outputs.cabeza }}"
    orden = paso["run"]
    assert 'if [ -n "$ENTRADA_GUARDADA" ]; then opciones=(--continua); fi' in orden
    assert '"${opciones[@]}"' in orden


def test_entradas_json_lleva_la_cabeza_guardada() -> None:
    paso = _paso("Entradas de la sesión")
    assert paso["env"]["ENTRADA_GUARDADA"] == "${{ steps.guardada.outputs.cabeza }}"
    assert "'. + {cabeza: $cabeza}'" in paso["run"]


def _repo_con_guardada(tmp_path: Path) -> tuple[Path, str, str, str]:
    """Un repo en main con dos commits de la rama, que se borra: su main, la
    guardada (S) y un commit encima (X)."""
    raiz = tmp_path / "proyecto"
    raiz.mkdir()
    _git(raiz, "init", "-q", "-b", "main")
    _git(raiz, "config", "user.email", "prueba@example.com")
    _git(raiz, "config", "user.name", "Prueba")
    (raiz / "a.txt").write_text("main\n", encoding="utf-8")
    _git(raiz, "add", "a.txt")
    _git(raiz, "commit", "-q", "-m", "main")
    main = _git(raiz, "rev-parse", "HEAD")
    _git(raiz, "switch", "-q", "-c", "otra")
    _git(raiz, "commit", "-q", "--allow-empty", "-m", "S")
    guardada = _git(raiz, "rev-parse", "HEAD")
    _git(raiz, "commit", "-q", "--allow-empty", "-m", "X")
    encima = _git(raiz, "rev-parse", "HEAD")
    _git(raiz, "switch", "-q", "--detach", main)
    _git(raiz, "tag", "conserva", encima)
    _git(raiz, "branch", "-q", "-D", "otra")
    return raiz, main, guardada, encima


def _corre_guardada(
    raiz: Path, tmp_path: Path, continuacion: Any, rama: str = "feat/h2-saludo"
) -> tuple[subprocess.CompletedProcess[str], str]:
    (raiz / ".cache" / "menairos").mkdir(parents=True, exist_ok=True)
    (raiz / ".cache" / "menairos" / "contexto.json").write_text(
        json.dumps({"ok": True, "continuacion": continuacion}), encoding="utf-8"
    )
    salida = tmp_path / "salida.txt"
    salida.write_text("", encoding="utf-8")
    jq = shutil.which("jq") or "/usr/bin/jq"
    hecho = subprocess.run(
        [
            BASH,
            "--noprofile",
            "--norc",
            "-eo",
            "pipefail",
            "-c",
            _paso(GUARDADA)["run"],
        ],
        cwd=raiz,
        env={
            "PATH": f"{Path(jq).parent}:/usr/bin:/bin",
            "HOME": str(tmp_path),
            "ENTRADA_RAMA": rama,
            "GITHUB_OUTPUT": str(salida),
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    return hecho, salida.read_text(encoding="utf-8")


def _continuacion(estado: str, guardada: str | None, cabeza: str | None) -> Any:
    return {
        "estado": estado,
        "rama": "feat/h2-saludo",
        "guardada": guardada,
        "punta": cabeza,
        "cabeza": cabeza,
    }


@pytest.mark.skipif(
    shutil.which("git") is None or shutil.which("jq") is None, reason="sin git o jq"
)
@pytest.mark.parametrize("estado", ["continua", "avanzada"])
def test_la_rama_local_queda_en_la_cabeza_y_el_arbol_en_main(
    tmp_path: Path, estado: str
) -> None:
    raiz, main, guardada, encima = _repo_con_guardada(tmp_path)
    cabeza = guardada if estado == "continua" else encima
    hecho, salida = _corre_guardada(
        raiz, tmp_path, _continuacion(estado, guardada, cabeza)
    )
    assert hecho.returncode == 0, hecho.stderr
    assert salida == f"cabeza={cabeza}\n"
    assert _git(raiz, "rev-parse", "refs/heads/feat/h2-saludo") == cabeza
    assert _git(raiz, "rev-parse", "HEAD") == main


@pytest.mark.skipif(
    shutil.which("git") is None or shutil.which("jq") is None, reason="sin git o jq"
)
@pytest.mark.parametrize(
    "continuacion",
    [
        None,
        {
            "estado": "borrada",
            "rama": "feat/h2-saludo",
            "guardada": "1" * 40,
            "punta": None,
            "cabeza": None,
        },
        {
            "estado": "reescrita",
            "rama": "feat/h2-saludo",
            "guardada": "1" * 40,
            "punta": "2" * 40,
            "cabeza": None,
        },
        {
            "estado": "sin-registro",
            "rama": "feat/h2-saludo",
            "guardada": None,
            "punta": "2" * 40,
            "cabeza": None,
        },
    ],
)
def test_sin_continua_ni_avanzada_la_sesion_parte_de_main(
    tmp_path: Path, continuacion: Any
) -> None:
    raiz, _, _, _ = _repo_con_guardada(tmp_path)
    hecho, salida = _corre_guardada(raiz, tmp_path, continuacion)
    assert hecho.returncode == 0, hecho.stderr
    assert salida == ""
    assert "feat/h2-saludo" not in _git(raiz, "branch", "--list")


@pytest.mark.skipif(
    shutil.which("git") is None or shutil.which("jq") is None, reason="sin git o jq"
)
def test_una_cabeza_que_no_contiene_la_guardada_para_el_job(tmp_path: Path) -> None:
    raiz, main, guardada, encima = _repo_con_guardada(tmp_path)
    hecho, salida = _corre_guardada(
        raiz, tmp_path, _continuacion("avanzada", encima, guardada)
    )
    assert hecho.returncode != 0 and salida == ""
    assert "feat/h2-saludo" not in _git(raiz, "branch", "--list")
    del main


@pytest.mark.skipif(
    shutil.which("git") is None or shutil.which("jq") is None, reason="sin git o jq"
)
def test_otra_rama_en_continuacion_para_el_job(tmp_path: Path) -> None:
    raiz, _, guardada, _ = _repo_con_guardada(tmp_path)
    hecho, salida = _corre_guardada(
        raiz, tmp_path, _continuacion("continua", guardada, guardada), rama="feat/otra"
    )
    assert hecho.returncode != 0 and salida == ""
