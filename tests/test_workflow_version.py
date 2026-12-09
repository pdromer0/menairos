"""La versión de Menairos en los tres reutilizables (T-07, hito-1.md 1.7 y 1.8).

``preparar.yml``, ``sesion.yml`` y ``publicar.yml`` escriben su
``job.workflow_sha`` en el log lo primero y, antes de nada del proyecto,
comprueban con ``menairos sesion version`` que es el de la etiqueta de la
versión de ``menairos.toml``. Se mira el YAML y se ejecuta el bash del paso con
una CLI falsa y un ``PATH`` cerrado, en los tres casos del criterio.
"""

import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from menairos.cli import build_parser

WORKFLOWS = Path(__file__).parents[1] / ".github" / "workflows"
FICHEROS = ("preparar.yml", "sesion.yml", "publicar.yml")
VERSION = "La versión de Menairos (job.workflow_sha)"
COMMIT = "Commit de Menairos"
CLI_EN_EL_RUNNER = "$GITHUB_WORKSPACE/menairos/.venv/bin/menairos"
CLI = {
    "preparar.yml": CLI_EN_EL_RUNNER,
    "sesion.yml": "$MENAIROS_CLI",
    "publicar.yml": CLI_EN_EL_RUNNER,
}
FUENTE = {
    "preparar.yml": "--raiz proyecto",
    "sesion.yml": '--raiz "$GITHUB_WORKSPACE"',
    "publicar.yml": '--repo "$GITHUB_REPOSITORY" --commit "$ENTRADA_MAIN"',
}
"""De dónde lee cada uno el menairos.toml: siempre el del proyecto."""
ANTES_DE = {
    "preparar.yml": ("El main del que parte la sesión", "La tarea (menairos contexto)"),
    "sesion.yml": (
        "Dependencias del proyecto (antes de la sesión, que no tiene red)",
        "Sesión",
    ),
    "publicar.yml": ("Artefacto de la sesión", "Token de la App"),
}
"""Lo primero del proyecto, de la sesión o del token, que va después del paso."""
DESPUES_DE = {
    "preparar.yml": "CLI de Menairos, con su uv.lock",
    "sesion.yml": "Menairos de root, fuera de lo que la sesión puede escribir",
    "publicar.yml": "CLI de Menairos, con su uv.lock",
}
"""El paso que instala la CLI que lo comprueba."""


def _pasos(fichero: str) -> list[dict[str, Any]]:
    flujo = yaml.safe_load((WORKFLOWS / fichero).read_text(encoding="utf-8"))
    jobs = flujo["jobs"]
    # sesion.yml tiene además el job tope (T-11), que solo lee: la versión la
    # comprueba el job sesion antes de la sesión.
    job = jobs["sesion"] if "sesion" in jobs else next(iter(jobs.values()))
    assert len(jobs) == 1 or set(jobs) == {"tope", "sesion"}
    return job["steps"]


def _nombres(fichero: str) -> list[str]:
    return [str(p.get("name")) for p in _pasos(fichero)]


def _paso(fichero: str, nombre: str) -> dict[str, Any]:
    [paso] = [p for p in _pasos(fichero) if p.get("name") == nombre]
    return paso


# ── El YAML ─────────────────────────────────────────────────────────────────


def test_los_tres_escriben_el_commit_lo_primero_y_con_el_mismo_paso() -> None:
    """publicar no lo escribía (anexo de T-06)."""
    primeros = [_pasos(fichero)[0] for fichero in FICHEROS]
    assert all(p["name"] == COMMIT for p in primeros)
    assert primeros[0] == primeros[1] == primeros[2]
    assert 'echo "job.workflow_sha: $MENAIROS_SHA"' in primeros[0]["run"]


@pytest.mark.parametrize("fichero", FICHEROS)
def test_los_tres_comprueban_la_version_una_vez_y_sin_atajos(fichero: str) -> None:
    assert _nombres(fichero).count(VERSION) == 1
    paso = _paso(fichero, VERSION)
    assert "if" not in paso and "continue-on-error" not in paso
    assert "shell" not in paso and "working-directory" not in paso
    assert paso["env"]["GH_TOKEN"] == "${{ github.token }}"
    assert paso["env"]["MENAIROS_SHA"] == "${{ job.workflow_sha }}"
    assert paso["env"]["MENAIROS_REPO"] == "${{ job.workflow_repository }}"
    assert "${{" not in paso["run"]


@pytest.mark.parametrize("fichero", FICHEROS)
def test_la_version_va_tras_la_cli_y_antes_de_nada_del_proyecto(fichero: str) -> None:
    nombres = _nombres(fichero)
    donde = nombres.index(VERSION)
    assert nombres.index(DESPUES_DE[fichero]) < donde
    for despues in ANTES_DE[fichero]:
        assert donde < nombres.index(despues), despues


def _normalizado(fichero: str) -> str:
    texto = _paso(fichero, VERSION)["run"]
    assert texto.count(CLI[fichero]) == 1 and texto.count(FUENTE[fichero]) == 1
    return texto.replace(CLI[fichero], "CLI").replace(FUENTE[fichero], "FUENTE")


def test_el_paso_es_el_mismo_en_los_tres_salvo_la_cli_y_la_fuente() -> None:
    assert _normalizado("preparar.yml") == _normalizado("sesion.yml")
    assert _normalizado("sesion.yml") == _normalizado("publicar.yml")
    env = {f: dict(_paso(f, VERSION)["env"]) for f in FICHEROS}
    assert env["publicar.yml"].pop("ENTRADA_MAIN") == "${{ inputs.main }}"
    assert env["preparar.yml"] == env["sesion.yml"] == env["publicar.yml"]


def test_cada_uno_lee_el_menairos_toml_del_proyecto() -> None:
    """preparar saca el proyecto en «proyecto»; sesion, en la raíz del workspace
    (Menairos va en /usr/local/lib/menairos); publicar no lo saca y lo lee en el
    main del que partió la sesión, no en la rama por defecto."""
    preparar = _pasos("preparar.yml")
    [proyecto] = [p for p in preparar if p.get("with", {}).get("path") == "proyecto"]
    assert "repository" not in proyecto["with"]
    [sacado] = [
        p
        for p in _pasos("sesion.yml")
        if str(p.get("uses", "")).startswith("actions/checkout@")
        and "path" not in p["with"]
    ]
    assert "repository" not in sacado["with"]
    assert all(
        "repository" in p["with"]
        for p in _pasos("publicar.yml")
        if str(p.get("uses", "")).startswith("actions/checkout@")
    )


@pytest.mark.parametrize("fichero", FICHEROS)
def test_las_opciones_que_pasa_las_acepta_la_cli(fichero: str) -> None:
    [linea] = [
        linea
        for linea in _paso(fichero, VERSION)["run"].splitlines()
        if "sesion version --sha" in linea
    ]
    valores = {
        "$MENAIROS_SHA": "a" * 40,
        "$MENAIROS_REPO": "pdromer0/menairos",
        "$GITHUB_WORKSPACE": "/w",
        "$GITHUB_REPOSITORY": "ejemplo/proyecto",
        "$ENTRADA_MAIN": "b" * 40,
    }
    orden = linea.split(">", 1)[0].replace(CLI[fichero], "menairos")
    for nombre, valor in valores.items():
        orden = orden.replace(nombre, valor)
    _, *argumentos = shlex.split(orden)
    build_parser().parse_args(argumentos)  # un valor que no admite sale con 2


# ── El bash del paso, con una CLI falsa ─────────────────────────────────────


JQ = shutil.which("jq")
BASH = shutil.which("bash") or "/bin/bash"
CAMINO = os.pathsep.join(
    dict.fromkeys([str(Path(JQ or "/usr/bin/jq").parent), str(Path(BASH).parent)])
)
"""Solo las carpetas de jq y bash: la CLI va por su ruta, nunca por el PATH."""
SHA = "7e" * 20


def _ejecutar(
    tmp_path: Path, fichero: str, codigo: int, datos: dict[str, Any] | None
) -> tuple[int, str, str, list[str]]:
    """Ejecuta el paso con una CLI que sale con ``codigo`` y escribe ``datos``."""
    falsa = tmp_path / "menairos" / ".venv" / "bin" / "menairos"
    falsa.parent.mkdir(parents=True)
    salida = json.dumps(datos) if datos is not None else ""
    argumentos = tmp_path / "argumentos"
    falsa.write_text(
        "#!/bin/sh\n"
        f'printf "%s\\n" "$@" > "{argumentos}"\n'
        f"cat <<'FIN'\n{salida}\nFIN\n"
        f"exit {codigo}\n",
        encoding="utf-8",
    )
    falsa.chmod(0o755)
    resumen, temporal = tmp_path / "resumen", tmp_path / "temp"
    temporal.mkdir()
    hecho = subprocess.run(
        [BASH, "--noprofile", "--norc", "-e", "-c", _paso(fichero, VERSION)["run"]],
        cwd=tmp_path,
        env={
            "PATH": CAMINO,
            "GITHUB_WORKSPACE": str(tmp_path),
            "GITHUB_STEP_SUMMARY": str(resumen),
            "GITHUB_REPOSITORY": "ejemplo/proyecto",
            "RUNNER_TEMP": str(temporal),
            "MENAIROS_CLI": str(falsa),
            "MENAIROS_SHA": SHA,
            "MENAIROS_REPO": "pdromer0/menairos",
            "ENTRADA_MAIN": "c" * 40,
            "GH_TOKEN": "falso",
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    texto = resumen.read_text(encoding="utf-8") if resumen.exists() else ""
    pasados = argumentos.read_text(encoding="utf-8").splitlines()
    return hecho.returncode, hecho.stdout + hecho.stderr, texto, pasados


def _veredicto(aceptada: bool, aviso: str | None, mensaje: str) -> dict[str, Any]:
    return {"aceptada": aceptada, "aviso": aviso, "mensaje": mensaje}


requiere_jq = pytest.mark.skipif(JQ is None, reason="sin jq en esta máquina")


@requiere_jq
@pytest.mark.parametrize("fichero", FICHEROS)
def test_publicada_con_su_sha_sigue_sin_aviso(tmp_path: Path, fichero: str) -> None:
    datos = _veredicto(True, None, f"job.workflow_sha {SHA} es el de v3.1.0")
    codigo, log, resumen, pasados = _ejecutar(tmp_path, fichero, 0, datos)
    assert codigo == 0, log
    assert f"job.workflow_sha {SHA} es el de v3.1.0" in log
    assert "::warning" not in log and "Aviso" not in resumen
    assert pasados[:5] == ["sesion", "version", "--sha", SHA, "--menairos"]


@requiere_jq
@pytest.mark.parametrize("fichero", FICHEROS)
def test_publicada_con_otro_sha_el_paso_falla(tmp_path: Path, fichero: str) -> None:
    datos = _veredicto(False, None, "job.workflow_sha es otro: regenera")
    codigo, log, resumen, _ = _ejecutar(tmp_path, fichero, 1, datos)
    assert codigo == 1, log
    assert "job.workflow_sha es otro: regenera" in log
    assert "Aviso" not in resumen


@requiere_jq
@pytest.mark.parametrize("fichero", FICHEROS)
def test_dev_sigue_y_avisa(tmp_path: Path, fichero: str) -> None:
    aviso = "Menairos 3.1.0-dev es una versión sin etiqueta"
    codigo, log, resumen, _ = _ejecutar(
        tmp_path, fichero, 0, _veredicto(True, aviso, aviso)
    )
    assert codigo == 0, log
    assert f"::warning title=Menairos::{aviso}" in log
    assert f"- **Aviso:** {aviso}" in resumen


@requiere_jq
@pytest.mark.parametrize("fichero", FICHEROS)
def test_si_no_puede_comprobarlo_el_paso_falla(tmp_path: Path, fichero: str) -> None:
    codigo, log, _, _ = _ejecutar(tmp_path, fichero, 2, None)
    assert codigo == 2, log
    assert "salió con 2" in log


@requiere_jq
@pytest.mark.parametrize("fichero", FICHEROS)
def test_la_fuente_que_recibe_la_cli(tmp_path: Path, fichero: str) -> None:
    _, _, _, pasados = _ejecutar(tmp_path, fichero, 0, _veredicto(True, None, "ok"))
    fuente = {
        "preparar.yml": ["--raiz", "proyecto"],
        "sesion.yml": ["--raiz", str(tmp_path)],
        "publicar.yml": ["--repo", "ejemplo/proyecto", "--commit", "c" * 40],
    }
    assert pasados[6:] == fuente[fichero]
