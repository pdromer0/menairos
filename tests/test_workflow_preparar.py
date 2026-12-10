"""Tests de ``preparar.yml`` y del fino de implementar (T-06, hito-1.md 1.6 y 1.8).

La sesión de implementar son tres jobs del workflow fino de cada proyecto, que
llama por @SHA a tres reutilizables de Menairos (T-06-D11): ``preparar`` (sin
modelo: main, la tarea y los topes), ``sesion`` (sesion.yml, sin token de
escritura) y ``publicar`` (publicar.yml, que corre aunque la sesión falle). El
fino lo genera ``menairos entorno actions`` (T-07): se mira el generado. Se
comprueba sobre el YAML, sin lanzarlo: la ejecución real es la E1 de T-06.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from menairos import cli
from menairos.cli import build_parser
from menairos.environment import actions
from menairos.schemas import load_schema

WORKFLOWS = Path(__file__).parents[1] / ".github" / "workflows"
WORKFLOW = WORKFLOWS / "preparar.yml"
SHA_FINO = "b5" * 20
FINO_TEXTO = actions.render(actions.THIN_WORKFLOWS[0], "3.1.0-dev", SHA_FINO)
"""El fino de implementar, como lo genera menairos entorno."""
REUTILIZABLE = re.compile(
    rf"pdromer0/menairos/\.github/workflows/(\w+)\.yml@{SHA_FINO}"
)
ACCIONES = {
    "actions/checkout": ("3d3c42e5aac5ba805825da76410c181273ba90b1", "v7.0.1"),
    "astral-sh/setup-uv": ("36300bab3f61b84e19f32b6bd26b7897f3c7e951", "v10.4.2"),
}


def _workflow() -> dict[Any, Any]:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _jobs() -> dict[str, Any]:
    """Los del fino; el de preparar, el de preparar.yml (con sus pasos)."""
    jobs = dict(yaml.safe_load(FINO_TEXTO)["jobs"])
    jobs["preparar"] = {**jobs["preparar"], **_workflow()["jobs"]["preparar"]}
    return jobs


def _paso(nombre: str) -> dict[str, Any]:
    [paso] = [p for p in _jobs()["preparar"]["steps"] if p.get("name") == nombre]
    return paso


def _entradas(nombre: str) -> dict[str, Any]:
    return yaml.safe_load((WORKFLOWS / nombre).read_text(encoding="utf-8"))[True][
        "workflow_call"
    ]["inputs"]


# ── Disparo, permisos y secretos ────────────────────────────────────────────


def test_preparar_solo_lo_llama_otro_workflow_sin_secretos() -> None:
    llamada = _workflow()[True]["workflow_call"]
    assert "secrets" not in llamada
    assert set(llamada["inputs"]) == {
        "issue",
        "intento",
        "tope_sesion_min",
        "modelo",
        "esfuerzo",
    }
    assert llamada["inputs"]["tope_sesion_min"]["default"] == 0
    # El modelo del repaso (T-13) es opcional: sin él, el de contexto.
    assert llamada["inputs"]["modelo"]["default"] == ""
    assert llamada["inputs"]["esfuerzo"]["default"] == ""
    assert list(_workflow()["jobs"]) == ["preparar"]


def test_las_salidas_de_preparar_son_las_de_su_job() -> None:
    salidas = _workflow()[True]["workflow_call"]["outputs"]
    job = _workflow()["jobs"]["preparar"]["outputs"]
    assert set(salidas) == set(job)
    for nombre, salida in salidas.items():
        assert salida["value"] == f"${{{{ jobs.preparar.outputs.{nombre} }}}}"


def test_el_fino_llama_por_sha_a_los_tres_reutilizables() -> None:
    """Un ./ anidado busca el workflow en el proyecto, no en Menairos (E1, D11)."""
    fino = yaml.safe_load(FINO_TEXTO)
    llamados = {}
    for nombre, job in fino["jobs"].items():
        hallado = REUTILIZABLE.fullmatch(job["uses"])
        assert hallado is not None, nombre
        llamados[nombre] = hallado.group(1)
    assert llamados == {
        "preparar": "preparar",
        "sesion": "sesion",
        "publicar": "publicar",
    }
    for fichero in WORKFLOWS.glob("*.yml"):
        assert "uses: ./" not in fichero.read_text(encoding="utf-8"), fichero.name


def test_el_fino_solo_entra_con_las_entradas_de_cada_reutilizable() -> None:
    jobs = _jobs()
    assert set(jobs["preparar"]["with"]) <= set(_entradas("preparar.yml"))
    assert set(jobs["sesion"]["with"]) <= set(_entradas("sesion.yml"))
    assert set(jobs["publicar"]["with"]) <= set(_entradas("publicar.yml"))


def test_ningun_job_escribe() -> None:
    assert _workflow()["permissions"] == {}
    assert yaml.safe_load(FINO_TEXTO)["permissions"] == {}
    for nombre, job in _jobs().items():
        permisos = job["permissions"]
        assert set(permisos.values()) == {"read"}, nombre
        assert "id-token" not in permisos, nombre


def test_cada_secreto_va_solo_a_su_job() -> None:
    jobs = _jobs()
    assert jobs["sesion"]["secrets"] == {
        "CLAUDE_CODE_OAUTH_TOKEN": "${{ secrets.CLAUDE_CODE_OAUTH_TOKEN }}"
    }
    assert jobs["publicar"]["secrets"] == {
        "MENAIROS_APP_PRIVATE_KEY": "${{ secrets.MENAIROS_APP_PRIVATE_KEY }}"
    }
    assert "secrets" not in jobs["preparar"]
    assert "secrets." not in WORKFLOW.read_text(encoding="utf-8")


def test_cada_accion_va_fijada_por_su_sha_con_su_version() -> None:
    texto = WORKFLOW.read_text(encoding="utf-8")
    usadas = re.findall(r"^\s*uses:\s*(\S+)(.*)$", texto, flags=re.MULTILINE)
    acciones = usadas
    assert acciones
    for uso, resto in acciones:
        accion, _, sha = uso.partition("@")
        assert (sha, resto.strip()) == (ACCIONES[accion][0], f"# {ACCIONES[accion][1]}")
    for paso in _jobs()["preparar"]["steps"]:
        if str(paso.get("uses", "")).startswith("actions/checkout@"):
            assert paso["with"]["persist-credentials"] is False


# ── preparar ────────────────────────────────────────────────────────────────


def test_preparar_saca_el_proyecto_en_la_rama_por_defecto() -> None:
    """Con workflow_dispatch desde otra rama, github.sha sería esa rama; con
    schedule (el repaso, T-13), la carga puede no traer el repositorio y
    GITHUB_REF ya es la rama por defecto."""
    paso = _paso("El proyecto, en su rama por defecto")
    assert paso["with"]["ref"] == (
        "${{ github.event.repository.default_branch || github.ref_name }}"
    )


def test_preparar_saca_menairos_del_commit_del_workflow_y_lo_dice() -> None:
    paso = _paso("Menairos en el commit de este workflow")
    assert paso["with"]["repository"] == "${{ job.workflow_repository }}"
    assert paso["with"]["ref"] == "${{ job.workflow_sha }}"
    primero = _jobs()["preparar"]["steps"][0]
    assert 'echo "job.workflow_sha: $MENAIROS_SHA"' in primero["run"]


def test_main_sale_del_proyecto_sacado_y_el_artefacto_del_intento() -> None:
    orden = _paso("El main del que parte la sesión")["run"]
    assert 'main="$(git -C proyecto rev-parse HEAD)"' in orden
    assert 'echo "main=$main" >> "$GITHUB_OUTPUT"' in orden
    assert "artefacto=sesion-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT" in orden


def test_el_contexto_decide_si_hay_sesion() -> None:
    paso = _paso("La tarea (menairos contexto)")
    orden = paso["run"]
    assert paso["env"]["GH_TOKEN"] == "${{ github.token }}"
    assert 'contexto "$ENTRADA_ISSUE" --json --raiz proyecto' in orden
    assert "--modo" not in orden  # solo admite manual y didactico (T-06-D33)
    # Con 2 (sin JSON) o sin tarea, preparar falla: no se sabe a quién publicar.
    assert '[ "$codigo" -ne 2 ]' in orden
    assert 'echo "sin tarea en el contexto"; exit 1' in orden
    assert "seguir=true; else seguir=false" in orden
    assert _jobs()["sesion"]["if"] == "needs.preparar.outputs.seguir == 'true'"


def test_el_tope_de_pruebas_solo_baja_el_de_guardarrailes() -> None:
    orden = _paso("Los topes (menairos sesion topes)")["run"]
    assert "sesion topes --raiz proyecto" in orden
    assert (
        'if [ "$ENTRADA_TOPE" -gt 0 ] && [ "$ENTRADA_TOPE" -lt "$timeout_sesion_min" ]'
        in orden
    )


def test_ningun_run_interpola_expresiones() -> None:
    for paso in _jobs()["preparar"]["steps"]:
        if "run" in paso:
            assert "${{" not in paso["run"], paso["name"]


# ── sesion y publicar ───────────────────────────────────────────────────────


def test_la_sesion_es_sesion_yml_desde_ese_main() -> None:
    sesion = _jobs()["sesion"]
    assert REUTILIZABLE.fullmatch(sesion["uses"]).group(1) == "sesion"  # type: ignore[union-attr]
    con = sesion["with"]
    assert con["prompt"] == "/menairos:implementar ${{ inputs.issue }}"
    assert con["skill"] == "implementar"
    assert con["papel"] == "implementar"
    assert con["ref"] == con["main"] == "${{ needs.preparar.outputs.main }}"
    assert con["artefacto"] == "${{ needs.preparar.outputs.artefacto }}"
    assert set(con) <= set(_entradas("sesion.yml"))


def test_los_numeros_pasan_como_numeros() -> None:
    con = _jobs()["sesion"]["with"]
    for entrada in ("timeout_min", "timeout_sesion_min", "max_turnos"):
        assert con[entrada] == f"${{{{ fromJSON(needs.preparar.outputs.{entrada}) }}}}"
    assert _jobs()["publicar"]["with"]["hito"] == (
        "${{ fromJSON(needs.preparar.outputs.hito) }}"
    )


def test_el_publicador_corre_aunque_la_sesion_falle() -> None:
    publicar = _jobs()["publicar"]
    assert REUTILIZABLE.fullmatch(publicar["uses"]).group(1) == "publicar"  # type: ignore[union-attr]
    assert publicar["needs"] == ["preparar", "sesion"]
    # Corre con la sesión en rojo y con contexto en rojo (sesion saltado, salida
    # vacía); solo no corre si el tope diario no dejó arrancar la sesión (T-11).
    assert publicar["if"] == (
        "always() && needs.preparar.result == 'success' "
        "&& needs.sesion.outputs.tope != 'agotado' "
        "&& needs.sesion.outputs.tope != 'ilegible'"
    )


def test_el_publicador_recibe_lo_de_preparar_y_la_app() -> None:
    con = _jobs()["publicar"]["with"]
    assert con["main"] == "${{ needs.preparar.outputs.main }}"
    assert con["artefacto"] == "${{ needs.preparar.outputs.artefacto }}"
    assert con["tarea"] == "${{ needs.preparar.outputs.tarea }}"
    assert con["papel"] == "implementar"
    assert con["intento"] == "${{ fromJSON(inputs.intento) }}"
    assert con["app-client-id"] == "${{ vars.MENAIROS_APP_CLIENT_ID }}"
    assert set(con) == set(_entradas("publicar.yml")) - {"cabeza", "revisada"}


def test_cada_salida_de_preparar_la_escribe_un_paso() -> None:
    salidas = _jobs()["preparar"]["outputs"]
    for nombre, valor in salidas.items():
        paso = re.fullmatch(r"\$\{\{ steps\.(\w+)\.outputs\.(\w+) \}\}", valor)
        assert paso is not None, nombre
        assert paso.group(2) == nombre
        [escribe] = [
            p for p in _jobs()["preparar"]["steps"] if p.get("id") == paso.group(1)
        ]
        assert f"{nombre}=" in escribe["run"], nombre


def _opciones(capsys: pytest.CaptureFixture[str], *orden: str) -> set[str]:
    with pytest.raises(SystemExit):
        cli.main([*orden, "--help"])
    return set(re.findall(r"(?<![\w-])--[a-z]+", capsys.readouterr().out))


@pytest.mark.parametrize(
    ("paso", "orden"),
    [
        ("La tarea (menairos contexto)", ("contexto",)),
        ("Los topes (menairos sesion topes)", ("sesion", "topes")),
    ],
)
def test_las_opciones_que_pasa_existen(
    capsys: pytest.CaptureFixture[str], paso: str, orden: tuple[str, ...]
) -> None:
    texto = _paso(paso)["run"]
    pasadas = set(re.findall(r"(?<![\w-])--[a-z]+", texto))
    assert pasadas
    assert pasadas <= _opciones(capsys, *orden)


@pytest.mark.parametrize(
    ("fichero", "paso"),
    [
        ("preparar.yml", "La tarea (menairos contexto)"),
        ("sesion.yml", "Contexto de la tarea"),
    ],
)
def test_la_orden_de_contexto_la_acepta_la_cli(fichero: str, paso: str) -> None:
    """Las opciones y sus valores, no solo sus nombres: ``--modo automatico`` no
    existe (solo manual y didactico; T-06-D33) y daba un 2 en preparar."""
    datos = yaml.safe_load((WORKFLOWS / fichero).read_text(encoding="utf-8"))
    pasos = [p for job in datos["jobs"].values() for p in job.get("steps", [])]
    [orden] = [p["run"] for p in pasos if p.get("name") == paso]
    hallado = re.search(r'contexto "\$ENTRADA_ISSUE" ([^>]*)>', orden)
    assert hallado is not None
    argumentos = ["contexto", "1", *shlex.split(hallado.group(1))]
    build_parser().parse_args(argumentos)  # un valor que no admite sale con 2


def test_toda_entrada_numerica_de_un_reutilizable_va_con_fromjson() -> None:
    """workflow_dispatch pasa sus números como texto, y un reutilizable que los
    declara number lo rechaza («Unexpected value '19'», 2.ª E1 de T-06)."""
    vistas = 0
    for nombre, job in _jobs().items():
        fichero = REUTILIZABLE.fullmatch(
            yaml.safe_load(FINO_TEXTO)["jobs"][nombre]["uses"]
        )
        assert fichero is not None
        entradas = _entradas(f"{fichero.group(1)}.yml")
        for clave, valor in job["with"].items():
            if entradas[clave]["type"] == "number":
                vistas += 1
                assert re.fullmatch(r"\$\{\{ fromJSON\([\w.]+\) \}\}", valor), (
                    nombre,
                    clave,
                )
    assert vistas == 3 + 5 + 3  # preparar; sesion (issue, intento y 3 topes); publicar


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
"""Las carpetas de jq y bash de esta máquina: en Actions están en /usr/bin."""
ESFUERZOS = next(
    v["properties"]["esfuerzo"]["enum"]
    for v in load_schema("menairos")["$defs"].values()
    if "esfuerzo" in v.get("properties", {})
)
"""Los esfuerzos que admite menairos.toml: preparar no rechaza ninguno."""
HASTA_HIGH = ("low", "medium", "high")


def _contexto(
    tmp_path: Path, esfuerzo: str, repaso: tuple[str, str] = ("", "")
) -> tuple[int, dict[str, str], str]:
    """Ejecuta con bash el paso de contexto de preparar, con un menairos falso;
    ``repaso`` son las entradas modelo y esfuerzo del repaso (T-13)."""
    datos = {
        "ok": True,
        "errores": [],
        "tarea": {"id": "T-01", "hito": 2, "rama": "feat/h2-saludo"},
        "modelo": {"implementacion": {"modelo": "opus", "esfuerzo": esfuerzo}},
    }
    cli = tmp_path / "menairos" / ".venv" / "bin" / "menairos"
    cli.parent.mkdir(parents=True)
    cli.write_text(
        f"#!/bin/sh\ncat <<'FIN'\n{json.dumps(datos)}\nFIN\n", encoding="utf-8"
    )
    cli.chmod(0o755)
    salida, resumen = tmp_path / "salida", tmp_path / "resumen"
    temporal = tmp_path / "temp"
    temporal.mkdir()
    hecho = subprocess.run(
        [
            BASH,
            "--noprofile",
            "--norc",
            "-eo",
            "pipefail",
            "-c",
            _paso("La tarea (menairos contexto)")["run"],
        ],
        cwd=tmp_path,
        env={
            "PATH": CAMINO,
            "GITHUB_WORKSPACE": str(tmp_path),
            "GITHUB_OUTPUT": str(salida),
            "GITHUB_STEP_SUMMARY": str(resumen),
            "RUNNER_TEMP": str(temporal),
            "ENTRADA_ISSUE": "19",
            "ENTRADA_MODELO": repaso[0],
            "ENTRADA_ESFUERZO": repaso[1],
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    salidas = dict(
        linea.split("=", 1)
        for linea in (
            salida.read_text(encoding="utf-8").splitlines() if salida.exists() else []
        )
    )
    texto = resumen.read_text(encoding="utf-8") if resumen.exists() else ""
    return hecho.returncode, salidas, hecho.stdout + texto


requiere_jq = pytest.mark.skipif(JQ is None, reason="sin jq en esta máquina")


@requiere_jq
@pytest.mark.parametrize("esfuerzo", [e for e in ESFUERZOS if e in HASTA_HIGH])
def test_preparar_deja_los_esfuerzos_hasta_high(tmp_path: Path, esfuerzo: str) -> None:
    codigo, salidas, texto = _contexto(tmp_path, esfuerzo)
    assert codigo == 0, texto
    assert salidas["esfuerzo"] == esfuerzo
    assert "Aviso" not in texto


@requiere_jq
@pytest.mark.parametrize("esfuerzo", [e for e in ESFUERZOS if e not in HASTA_HIGH])
def test_preparar_rebaja_a_high_y_lo_dice(tmp_path: Path, esfuerzo: str) -> None:
    """§1, tema 9: ninguna sesión pasa de high (T-06-D36)."""
    codigo, salidas, texto = _contexto(tmp_path, esfuerzo)
    assert codigo == 0, texto
    assert salidas["esfuerzo"] == "high"
    resumen = (tmp_path / "resumen").read_text(encoding="utf-8")
    assert (
        f"el esfuerzo {esfuerzo} de modelo.implementacion se rebaja a high" in resumen
    )
    assert f"Aviso: el esfuerzo {esfuerzo}" in texto


def test_los_esfuerzos_del_esquema_son_los_que_preparar_conoce() -> None:
    """Si el enum cambia, preparar no puede rechazar uno válido sin comentar."""
    orden = _paso("La tarea (menairos contexto)")["run"]
    assert f'"$esfuerzo" =~ ^({"|".join(ESFUERZOS)})$' in orden
    assert set(HASTA_HIGH) < set(ESFUERZOS)


@requiere_jq
def test_preparar_rechaza_un_esfuerzo_que_no_existe(tmp_path: Path) -> None:
    assert _contexto(tmp_path, "altisimo")[0] == 1


@requiere_jq
def test_el_modelo_del_repaso_manda_sobre_el_de_contexto(tmp_path: Path) -> None:
    """T-13-D4: el repaso calcula el escalón con los intentos que murieron sin
    comentario, que contexto no ve."""
    codigo, salidas, texto = _contexto(tmp_path, "medium", ("opus", "high"))
    assert codigo == 0, texto
    assert (salidas["modelo"], salidas["esfuerzo"]) == ("opus", "high")
    assert "modelo del repaso: opus/high (contexto: opus/medium)" in texto


def test_las_entradas_del_repaso_van_juntas_y_hasta_high() -> None:
    orden = _paso("Entradas")["run"]
    assert '[ -n "$ENTRADA_MODELO" ] || [ -n "$ENTRADA_ESFUERZO" ]' in orden
    assert '"$ENTRADA_ESFUERZO" =~ ^(low|medium|high)$' in orden
