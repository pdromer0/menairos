"""Tests del workflow ``fusionar.yml`` y del fino ``fusion`` (T-10).

El reutilizable no ejecuta nada del proyecto (ni su ``uv sync``, ni sus scripts,
ni sus hooks), decide con ``github.token`` de solo lectura y pide el token de la
App al final, con ``contents``, ``pull_requests``, ``checks`` e ``issues`` en
escritura (§1.5). Un grupo por PR, sin cortar y con cola. Los pasos con lógica
se ejecutan con bash, con un ``gh`` y un ``menairos`` falsos.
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

from menairos import attempts, cli, pr_merge, pr_rounds
from menairos.environment import actions, github_apps

WORKFLOWS = Path(__file__).parents[1] / ".github" / "workflows"
WORKFLOW = WORKFLOWS / "fusionar.yml"
SESION = WORKFLOWS / "sesion.yml"
PUBLICAR = WORKFLOWS / "publicar.yml"
SHA_FINO = "b5" * 20
[FUSION] = [w for w in actions.THIN_WORKFLOWS if w.name == "fusion"]
FINO = yaml.safe_load(actions.render(FUSION, "3.1.0-dev", SHA_FINO))
ACCIONES = {
    "actions/checkout": ("3d3c42e5aac5ba805825da76410c181273ba90b1", "v7.0.1"),
    "astral-sh/setup-uv": ("36300bab3f61b84e19f32b6bd26b7897f3c7e951", "v10.4.2"),
    "actions/create-github-app-token": (
        "f418cff399f7aef4c2f0ad47e25ca7a6abbdd6fc",
        "v3.4.0",
    ),
}
BUSCAR = "El PR de la App al que va el evento"
DECIDIR = "Decidir (menairos fusion)"
PREPARAR = "Lo que necesita la corrección (menairos contexto y sesion topes)"
TOKEN = "Token de la App"
APLICAR = "Escribir (menairos fusion --aplicar)"
VERSION = "La versión de Menairos (job.workflow_sha)"
CABEZA = "89abcdef0123456789abcdef0123456789abcdef"
MAIN = "0123456789abcdef0123456789abcdef01234567"
LOGIN = "menairos-agente[bot]"


def _workflow() -> dict[Any, Any]:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _job(nombre: str = "decidir") -> dict[str, Any]:
    return _workflow()["jobs"][nombre]


def _pasos(job: str = "decidir") -> list[dict[str, Any]]:
    return _job(job)["steps"]


def _paso(nombre: str, job: str = "decidir") -> dict[str, Any]:
    [paso] = [p for p in _pasos(job) if p.get("name") == nombre]
    return paso


# ── Forma del reutilizable ──────────────────────────────────────────────────


def test_solo_lo_llama_otro_workflow_con_la_clave_de_la_app() -> None:
    llamada = _workflow()[True]["workflow_call"]
    assert set(llamada["inputs"]) == {
        "evento",
        "rama",
        "sha",
        "app-client-id",
        "relanzar",
    }
    assert llamada["inputs"]["relanzar"] == {
        "description": llamada["inputs"]["relanzar"]["description"],
        "required": False,
        "type": "boolean",
        "default": False,
    }
    assert llamada["secrets"] == {"MENAIROS_APP_PRIVATE_KEY": {"required": True}}
    assert list(_workflow()["jobs"]) == ["pr", "decidir"]
    texto = WORKFLOW.read_text(encoding="utf-8")
    assert texto.count("secrets.") == 1  # solo en el paso del token


def test_ningun_job_se_llama_como_un_check_obligatorio() -> None:
    """Un check de GitHub Actions con ese nombre confundiría al obligatorio."""
    obligatorios = {"ci", "revision", "politica", "CodeQL"}
    for nombre, job in _workflow()["jobs"].items():
        assert nombre not in obligatorios and job["name"] not in obligatorios


def test_las_salidas_salen_de_sus_jobs() -> None:
    salidas = _workflow()[True]["workflow_call"]["outputs"]
    decidir = _job()["outputs"]
    for nombre, salida in salidas.items():
        if nombre == "pr":
            assert salida["value"] == "${{ jobs.pr.outputs.pr }}"
            continue
        assert salida["value"] == f"${{{{ jobs.decidir.outputs.{nombre} }}}}", nombre
        assert nombre in decidir, nombre


def test_pr_solo_lee_y_no_saca_nada() -> None:
    job = _job("pr")
    assert job["permissions"] == {"contents": "read", "pull-requests": "read"}
    assert all("uses" not in paso for paso in job["steps"])
    assert _paso(BUSCAR, "pr")["env"]["GH_TOKEN"] == "${{ github.token }}"


def test_decidir_solo_lee_con_github_token_y_no_corre_hooks() -> None:
    assert _workflow()["permissions"] == {}
    assert _job()["permissions"] == {
        "actions": "read",
        "checks": "read",
        "contents": "read",
        "issues": "read",
        "pull-requests": "read",
    }
    assert _job()["env"] == {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "core.hooksPath",
        "GIT_CONFIG_VALUE_0": "/dev/null",
    }


def test_un_grupo_por_pr_sin_cortar_y_con_cola() -> None:
    """El grupo que comparten la fusión, el orquestador y el repaso (P7)."""
    assert _job()["needs"] == "pr"
    assert _job()["if"] == "needs.pr.outputs.pr != ''"
    assert _job()["concurrency"] == {
        "group": "menairos-pr-${{ needs.pr.outputs.pr }}",
        "cancel-in-progress": False,
        "queue": "max",
    }
    assert "concurrency" not in _workflow()
    assert "concurrency" not in _job("pr")


def test_el_token_de_la_app_solo_con_los_permisos_de_la_fusion() -> None:
    """§1.5: contents, pull_requests, checks e issues; nunca workflows (V4)."""
    con = _paso(TOKEN)["with"]
    permisos = {k: v for k, v in con.items() if k.startswith("permission-")}
    assert permisos == {
        "permission-contents": "write",
        "permission-pull-requests": "write",
        "permission-checks": "write",
        "permission-issues": "write",
    }
    assert con["private-key"] == "${{ secrets.MENAIROS_APP_PRIVATE_KEY }}"
    assert con["client-id"] == "${{ inputs.app-client-id }}"


def test_el_token_de_la_app_va_despues_de_decidir_y_de_preparar() -> None:
    nombres = [p.get("name") for p in _pasos()]
    assert nombres[0] == "Commit de Menairos"
    assert nombres.index(VERSION) < nombres.index(DECIDIR)
    assert nombres.index(DECIDIR) < nombres.index(PREPARAR) < nombres.index(TOKEN)
    assert nombres.index(TOKEN) < nombres.index(APLICAR) == len(nombres) - 1


def test_el_token_de_la_app_solo_llega_a_escribir() -> None:
    app = "${{ steps.token.outputs.token }}"
    con_app = [p["name"] for p in _pasos() if p.get("env", {}).get("GH_TOKEN") == app]
    assert con_app == [APLICAR]
    lectura = "${{ github.token }}"
    con_lectura = [
        p["name"] for p in _pasos() if p.get("env", {}).get("GH_TOKEN") == lectura
    ]
    assert con_lectura == [VERSION, DECIDIR, PREPARAR]


def test_el_token_solo_se_pide_con_algo_que_escribir() -> None:
    assert _paso(TOKEN)["if"] == (
        "steps.decidir.outputs.accion != 'nada' "
        "|| steps.decidir.outputs.conservar == 'true'"
    )
    assert _paso(APLICAR)["if"] == "steps.token.outcome == 'success'"
    assert _paso(PREPARAR)["if"] == "steps.decidir.outputs.lanzar == 'true'"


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
        # Con schedule (el repaso, T-13), GITHUB_REF ya es la rama por defecto.
        "ref": "${{ github.event.repository.default_branch || github.ref_name }}",
        "path": "proyecto",
        "fetch-depth": 0,
        "persist-credentials": False,
    }
    assert menairos["with"]["ref"] == "${{ job.workflow_sha }}"
    assert menairos["with"]["persist-credentials"] is False
    assert "pull_request.head" not in WORKFLOW.read_text(encoding="utf-8")
    assert "inputs." not in str(proyecto) and "inputs." not in str(menairos)


def test_no_ejecuta_nada_del_proyecto() -> None:
    """Nota 1 de Pedro: nada de la rama del PR (ni de main) se ejecuta aquí."""
    for job in ("pr", "decidir"):
        for paso in _pasos(job):
            orden = str(paso.get("run", ""))
            assert "scripts/" not in orden and "uv run" not in orden, paso["name"]
            assert "proyecto/" not in orden, paso["name"]
            # git solo para leer qué main sacó el checkout.
            assert set(re.findall(r"\bgit [^)\n]*", orden)) <= {
                "git -C proyecto rev-parse HEAD"
            }, paso["name"]
            if "uv sync" in orden:
                assert '--directory "$GITHUB_WORKSPACE/menairos"' in orden
                assert "--locked --no-dev --no-config" in orden
            ruta = '"$GITHUB_WORKSPACE/menairos/.venv/bin/menairos"'
            if '"$menairos"' in orden:
                assert f"menairos={ruta}\n" in orden, paso["name"]
            todas = re.findall(r'menairos" (?:fusion|sesion|contexto)', orden)
            buenas = re.findall(
                r'(?:"\$GITHUB_WORKSPACE/menairos/\.venv/bin/menairos"|"\$menairos") '
                r"(?:fusion|sesion|contexto)",
                orden,
            )
            assert len(todas) == len(buenas), paso["name"]


def test_ningun_run_interpola_expresiones() -> None:
    for job in ("pr", "decidir"):
        for paso in _pasos(job):
            if "run" in paso:
                assert "${{" not in paso["run"], paso["name"]


def test_la_fusion_no_lee_la_pausa() -> None:
    """§3.1, R-17 y R-18: la fusión y sus correcciones no leen MENAIROS_PAUSA."""
    for texto in (
        WORKFLOW.read_text(encoding="utf-8"),
        actions.render(FUSION, "3.1.0-dev", SHA_FINO),
    ):
        lineas = [x for x in texto.splitlines() if not x.strip().startswith("#")]
        assert "PAUSA" not in "\n".join(lineas)
    for modulo in (pr_merge, pr_rounds):
        assert "PAUSA" not in Path(str(modulo.__file__)).read_text(encoding="utf-8")


def _opciones(capsys: pytest.CaptureFixture[str], *orden: str) -> set[str]:
    with pytest.raises(SystemExit):
        cli.main([*orden, "--help"])
    return set(re.findall(r"(?<![\w-])--[a-z]+", capsys.readouterr().out))


def test_las_opciones_que_pasa_existen(capsys: pytest.CaptureFixture[str]) -> None:
    fusion = _opciones(capsys, "fusion")
    for nombre in (DECIDIR, APLICAR):
        pasadas = set(re.findall(r"(?<![\w-])--[a-z]+", _paso(nombre)["run"]))
        assert pasadas <= fusion, nombre
    preparar = _paso(PREPARAR)["run"]
    contexto = _opciones(capsys, "contexto")
    topes = _opciones(capsys, "sesion", "topes")
    escalon = _opciones(capsys, "sesion", "modelo")
    pasadas = set(re.findall(r"(?<![\w-])--[a-z]+", preparar))
    assert pasadas <= contexto | topes | escalon
    assert "--papel corregir" in preparar


def test_las_acciones_que_admite_son_las_de_menairos_fusion() -> None:
    orden = _paso(DECIDIR)["run"]
    [patron] = re.findall(r"\^\(([a-z|]+)\)\$", orden)
    assert tuple(patron.split("|")) == pr_merge.ACTIONS
    assert f'.ronda.plan == "{pr_rounds.LAUNCH}"' in orden


def test_el_bot_de_la_app_es_el_de_github_apps() -> None:
    orden = _paso(BUSCAR, "pr")["run"]
    assert f'.user.login == "{LOGIN}"' in orden
    assert f".user.id == {github_apps.APP_BOT_ID}" in orden


# ── Pasos ejecutados ────────────────────────────────────────────────────────

JQ = shutil.which("jq")
BASH = shutil.which("bash") or "/bin/bash"
requiere_jq = pytest.mark.skipif(JQ is None, reason="sin jq en esta máquina")


def _camino(falsos: Path) -> str:
    return os.pathsep.join(
        dict.fromkeys(
            [
                str(falsos),
                str(Path(JQ or "/usr/bin/jq").parent),
                str(Path(BASH).parent),
                "/usr/bin",
                "/bin",
            ]
        )
    )


def _ejecuta(
    tmp_path: Path, orden: str, entorno: dict[str, str]
) -> tuple[int, dict[str, str], str]:
    salida, resumen, temporal = (
        tmp_path / "salida",
        tmp_path / "resumen",
        tmp_path / "t",
    )
    temporal.mkdir(exist_ok=True)
    falsos = tmp_path / "falsos"
    falsos.mkdir(exist_ok=True)
    hecho = subprocess.run(
        [BASH, "--noprofile", "--norc", "-eo", "pipefail", "-c", orden],
        cwd=tmp_path,
        env={
            "PATH": _camino(falsos),
            "HOME": str(tmp_path),
            "GITHUB_WORKSPACE": str(tmp_path),
            "GITHUB_OUTPUT": str(salida),
            "GITHUB_STEP_SUMMARY": str(resumen),
            "GITHUB_REPOSITORY": "ejemplo/ejemplo",
            "GITHUB_RUN_ID": "4242",
            "GITHUB_RUN_ATTEMPT": "1",
            "RUNNER_TEMP": str(temporal),
            **entorno,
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


def _pr(numero: int = 22, **cambios: Any) -> dict[str, Any]:
    datos: dict[str, Any] = {
        "number": numero,
        "state": "open",
        "user": {"login": LOGIN, "id": github_apps.APP_BOT_ID},
        "head": {"sha": CABEZA, "repo": {"full_name": "ejemplo/ejemplo"}},
        "base": {"ref": "main"},
    }
    for clave, valor in cambios.items():
        datos[clave] = valor
    return datos


def _gh_falso(tmp_path: Path, respuestas: dict[str, Any]) -> Path:
    """Un gh que responde a «gh api RUTA» y apunta las rutas que le piden."""
    falsos = tmp_path / "falsos"
    falsos.mkdir(exist_ok=True)
    (tmp_path / "respuestas").mkdir(exist_ok=True)
    casos = []
    for i, (ruta, respuesta) in enumerate(respuestas.items()):
        fichero = tmp_path / "respuestas" / f"{i}.json"
        fichero.write_text(json.dumps(respuesta), encoding="utf-8")
        casos.append(f'  "api {ruta}") cat "{fichero}" ;;')
    gh = falsos / "gh"
    gh.write_text(
        "#!/bin/sh\n"
        f'echo "$*" >> "{tmp_path}/llamadas"\n'
        'case "$*" in\n' + "\n".join(casos) + "\n  *) echo nada >&2; exit 1 ;;\nesac\n",
        encoding="utf-8",
    )
    gh.chmod(0o755)
    return tmp_path / "llamadas"


def _buscar(
    tmp_path: Path, respuestas: dict[str, Any], rama: str = "", sha: str = CABEZA
) -> tuple[int, dict[str, str], str]:
    _gh_falso(tmp_path, respuestas)
    return _ejecuta(
        tmp_path,
        _paso(BUSCAR, "pr")["run"],
        {"ENTRADA_RAMA": rama, "ENTRADA_SHA": sha, "POR_DEFECTO": "main"},
    )


POR_CABEZA = f"repos/ejemplo/ejemplo/commits/{CABEZA}/pulls"


@requiere_jq
def test_pr_encuentra_el_de_la_app_por_su_cabeza(tmp_path: Path) -> None:
    codigo, salidas, _ = _buscar(tmp_path, {POR_CABEZA: [_pr()]})
    assert (codigo, salidas) == (0, {"pr": "22"})


@requiere_jq
@pytest.mark.parametrize(
    "cambio",
    [
        {"state": "closed"},
        {"user": {"login": "pdromer0", "id": github_apps.APP_BOT_ID}},
        {"user": {"login": LOGIN, "id": 1}},
        {"head": {"sha": CABEZA, "repo": {"full_name": "otro/ejemplo"}}},
        {"head": {"sha": "f" * 40, "repo": {"full_name": "ejemplo/ejemplo"}}},
        {"base": {"ref": "otra"}},
    ],
)
def test_pr_ignora_lo_que_no_es_un_pr_abierto_de_la_app_con_esa_cabeza(
    tmp_path: Path, cambio: dict[str, Any]
) -> None:
    """Sin PR, decidir no corre (y el job sale en verde)."""
    codigo, salidas, salida = _buscar(tmp_path, {POR_CABEZA: [_pr(**cambio)]})
    assert (codigo, salidas) == (0, {})
    assert "nada que decidir" in salida


@requiere_jq
def test_pr_con_codeql_lo_saca_de_refs_pull(tmp_path: Path) -> None:
    """El workflow dinámico de CodeQL: su cabeza puede ser la de la fusión."""
    otra = {"head": {"sha": "f" * 40, "repo": {"full_name": "ejemplo/ejemplo"}}}
    codigo, salidas, _ = _buscar(
        tmp_path,
        {"repos/ejemplo/ejemplo/pulls/31": _pr(31, **otra)},
        rama="refs/pull/31/head",
        sha="e" * 40,
    )
    assert (codigo, salidas) == (0, {"pr": "31"})


@requiere_jq
def test_pr_con_codeql_de_un_pr_ajeno_no_da_nada(tmp_path: Path) -> None:
    ajeno = _pr(31, user={"login": "pdromer0", "id": 115772852})
    codigo, salidas, _ = _buscar(
        tmp_path, {"repos/ejemplo/ejemplo/pulls/31": ajeno}, rama="refs/pull/31/head"
    )
    assert (codigo, salidas) == (0, {})


@requiere_jq
@pytest.mark.parametrize(
    ("rama", "sha"),
    [("", ""), ("feat/x", "abc"), ("refs/pull/0/head", ""), ("refs/pull/x/head", "")],
)
def test_pr_sin_cabeza_ni_refs_pull_falla(tmp_path: Path, rama: str, sha: str) -> None:
    codigo, salidas, salida = _buscar(tmp_path, {}, rama=rama, sha=sha)
    assert codigo != 0 and salidas == {}
    assert "no trae una cabeza" in salida


@requiere_jq
def test_pr_con_dos_de_la_app_falla(tmp_path: Path) -> None:
    codigo, salidas, salida = _buscar(tmp_path, {POR_CABEZA: [_pr(22), _pr(23)]})
    assert codigo != 0 and salidas == {}
    assert "más de un PR" in salida


def _menairos_falso(tmp_path: Path, salidas: dict[str, tuple[Any, int]]) -> Path:
    """Un menairos que responde según su primer argumento (o los dos primeros)."""
    cli_falsa = tmp_path / "menairos" / ".venv" / "bin" / "menairos"
    cli_falsa.parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / "respuestas").mkdir(exist_ok=True)
    casos = []
    for i, (clave, (datos, codigo)) in enumerate(salidas.items()):
        fichero = tmp_path / "respuestas" / f"m{i}.json"
        texto = datos if isinstance(datos, str) else json.dumps(datos)
        fichero.write_text(texto, encoding="utf-8")
        casos.append(f'  "{clave}"*) cat "{fichero}"; exit {codigo} ;;')
    cli_falsa.write_text(
        "#!/bin/sh\n"
        f'echo "$*" >> "{tmp_path}/llamadas"\n'
        'case "$*" in\n' + "\n".join(casos) + "\n  *) exit 3 ;;\nesac\n",
        encoding="utf-8",
    )
    cli_falsa.chmod(0o755)
    return tmp_path / "llamadas"


DECISION: dict[str, Any] = {
    "accion": "corregir",
    "motivo": "cambios-pedidos",
    "mensaje": "la revisión pide cambios",
    "pr": 22,
    "sha": CABEZA,
    "main": MAIN,
    "issue": 19,
    "tarea": "T-01",
    "hito": 2,
    "rama": "feat/h2-saludo",
    "checks": {},
    "conservar": None,
    "ronda": {
        "plan": "lanzar",
        "motivo": "cambios",
        "ronda": 1,
        "intento": 1,
        "fallos": 0,
    },
    "escalado": 0,
    "sesion": True,
}


def _git_falso(tmp_path: Path, main: str = MAIN) -> None:
    """Un git que solo sabe dar el commit del checkout del proyecto."""
    falsos = tmp_path / "falsos"
    falsos.mkdir(exist_ok=True)
    git = falsos / "git"
    git.write_text(
        f'#!/bin/sh\n[ "$*" = "-C proyecto rev-parse HEAD" ] && echo {main}\n',
        encoding="utf-8",
    )
    git.chmod(0o755)


def _decidir(
    tmp_path: Path, datos: dict[str, Any] | str, codigo: int = 0, main: str = MAIN
) -> tuple[int, dict[str, str], str]:
    _menairos_falso(tmp_path, {"fusion": (datos, codigo)})
    _git_falso(tmp_path, main)
    return _ejecuta(
        tmp_path,
        _paso(DECIDIR)["run"],
        {"ENTRADA_PR": "22", "ENTRADA_EVENTO": "workflow_run"},
    )


@requiere_jq
def test_decidir_pasa_el_evento_y_da_la_accion(tmp_path: Path) -> None:
    codigo, salidas, _ = _decidir(tmp_path, DECISION)
    assert (codigo, salidas) == (
        0,
        {"accion": "corregir", "conservar": "false", "lanzar": "true"},
    )
    llamadas = (tmp_path / "llamadas").read_text(encoding="utf-8")
    assert llamadas.strip() == (
        "fusion 22 --repo ejemplo/ejemplo --raiz proyecto --evento workflow_run"
    )


@requiere_jq
@pytest.mark.parametrize(
    ("cambio", "lanzar"),
    [
        ({"sesion": False}, "false"),
        ({"ronda": None}, "false"),
        ({"ronda": {"plan": "esperar"}}, "false"),
        ({"ronda": {"plan": "escalar"}}, "false"),
        ({"accion": "actualizar", "motivo": "desfasada"}, "true"),
    ],
)
def test_solo_se_prepara_la_sesion_con_una_ronda_que_lanzar_y_un_evento_que_la_admite(
    tmp_path: Path, cambio: dict[str, Any], lanzar: str
) -> None:
    """Un conflicto al actualizar también lanza (con la ronda que trae decidir)."""
    codigo, salidas, _ = _decidir(tmp_path, DECISION | cambio)
    assert codigo == 0 and salidas["lanzar"] == lanzar


@requiere_jq
def test_decidir_escribe_en_el_log_la_cabeza_y_los_checks_que_vio(
    tmp_path: Path,
) -> None:
    """El log dice con qué decidió: un ci en marcha no es su verde viejo."""
    checks = {
        "ci": "en-marcha",
        "revision": "verde",
        "politica": "verde",
        "CodeQL": "falta",
    }
    codigo, _, log = _decidir(tmp_path, DECISION | {"accion": "nada", "checks": checks})
    esperado = json.dumps(
        {"cabeza": CABEZA, "main": MAIN, "checks": checks}, separators=(",", ":")
    )
    assert codigo == 0 and esperado in log.splitlines()


@requiere_jq
@pytest.mark.parametrize(
    "cambio",
    [
        {"issue": None},
        {"tarea": "T-1"},
        {"hito": None},
        {"rama": "rama sin prefijo"},
        {"sha": "c" * 39},
        {"main": "d" * 40},
        {"ronda": {"plan": "lanzar", "motivo": "cambios", "ronda": 3, "intento": 1}},
        {"ronda": {"plan": "lanzar", "motivo": "cambios", "ronda": 1, "intento": 0}},
    ],
)
def test_una_correccion_con_datos_que_no_valen_para_antes_del_token(
    tmp_path: Path, cambio: dict[str, Any]
) -> None:
    """Sin salidas, el token y la reserva no llegan: no queda una reserva sin sesión."""
    codigo, salidas, _ = _decidir(tmp_path, DECISION | cambio)
    assert codigo != 0 and salidas == {}


@requiere_jq
def test_sin_correccion_posible_los_datos_de_la_correccion_no_se_miran(
    tmp_path: Path,
) -> None:
    datos = DECISION | {"accion": "fusionar", "motivo": "lista", "ronda": None}
    codigo, salidas, _ = _decidir(tmp_path, datos | {"hito": None}, main="d" * 40)
    assert codigo == 0 and salidas["accion"] == "fusionar"


@requiere_jq
def test_decidir_da_si_hay_que_conservar(tmp_path: Path) -> None:
    datos = DECISION | {
        "accion": "nada",
        "motivo": "esperando",
        "ronda": None,
        "conservar": {"desde": "a" * 40, "conclusion": "success"},
    }
    codigo, salidas, _ = _decidir(tmp_path, datos)
    assert (codigo, salidas) == (
        0,
        {"accion": "nada", "conservar": "true", "lanzar": "false"},
    )


@requiere_jq
def test_sin_poder_decidir_el_job_falla_sin_salidas(tmp_path: Path) -> None:
    codigo, salidas, _ = _decidir(tmp_path, "", codigo=2)
    assert codigo != 0 and salidas == {}


@requiere_jq
@pytest.mark.parametrize(
    "cambio",
    [
        {"accion": "bypass"},
        {"accion": "fusionar; echo x"},
        {"pr": 23},
        {"motivo": "$(id)"},
        {"motivo": "Lista"},
    ],
)
def test_una_decision_rara_no_llega_a_las_salidas(
    tmp_path: Path, cambio: dict[str, Any]
) -> None:
    codigo, salidas, _ = _decidir(tmp_path, DECISION | cambio)
    assert codigo != 0 and salidas == {}


CONTEXTO: dict[str, Any] = {
    "ok": False,
    "modelo": {"implementacion": {"modelo": "opus", "esfuerzo": "high"}},
}
TOPES = {"timeout_min": 105, "timeout_sesion_min": 90, "max_turnos": 100}


def _preparar(
    tmp_path: Path,
    contexto: dict[str, Any] | str,
    codigo: int = 1,
    fallos: int = 0,
) -> tuple[int, dict[str, str], str]:
    respuestas: dict[str, tuple[Any, int]] = {
        "contexto 19": (contexto, codigo),
        "sesion topes --papel corregir": (TOPES, 0),
    }
    if isinstance(contexto, dict):
        # El escalón de verdad (attempts.retry_step), con el modelo base ya
        # rebajado a high: el falso solo responde a esos argumentos.
        base = contexto["modelo"]["implementacion"]
        esfuerzo = "high" if base["esfuerzo"] in ("xhigh", "max") else base["esfuerzo"]
        paso = attempts.retry_step(
            "corregir", fallos, {"modelo": base["modelo"], "esfuerzo": esfuerzo}
        )
        orden = (
            f"sesion modelo --papel corregir --fallos {fallos} "
            f"--modelo {base['modelo']} --esfuerzo {esfuerzo}"
        )
        respuestas[orden] = (
            {
                "modelo": paso.model,
                "esfuerzo": paso.effort,
                "otro_enfoque": paso.other_approach,
            },
            0,
        )
    _menairos_falso(tmp_path, respuestas)
    temporal = tmp_path / "t"
    temporal.mkdir(exist_ok=True)
    ronda = {**DECISION["ronda"], "fallos": fallos}
    decision = DECISION | {"ronda": ronda}
    (temporal / "decision.json").write_text(json.dumps(decision), encoding="utf-8")
    return _ejecuta(tmp_path, _paso(PREPARAR)["run"], {})


@requiere_jq
def test_la_correccion_lleva_el_modelo_de_implementacion_y_los_topes_de_corregir(
    tmp_path: Path,
) -> None:
    """Con contexto en 1 (la tarea ya tiene su PR) el modelo sale igual (P9)."""
    codigo, salidas, _ = _preparar(tmp_path, CONTEXTO)
    assert (codigo, salidas) == (
        0,
        {
            "modelo": "opus",
            "esfuerzo": "high",
            "timeout_min": "105",
            "timeout_sesion_min": "90",
            "max_turnos": "100",
            "artefacto": "sesion-4242-1",
        },
    )
    llamadas = (tmp_path / "llamadas").read_text(encoding="utf-8").splitlines()
    assert llamadas == [
        "contexto 19 --json --raiz proyecto",
        "sesion modelo --papel corregir --fallos 0 --modelo opus --esfuerzo high",
        "sesion topes --papel corregir --raiz proyecto",
    ]


@requiere_jq
@pytest.mark.parametrize("esfuerzo", ["xhigh", "max"])
def test_ninguna_correccion_pasa_de_high(tmp_path: Path, esfuerzo: str) -> None:
    contexto = {"modelo": {"implementacion": {"modelo": "opus", "esfuerzo": esfuerzo}}}
    codigo, salidas, salida = _preparar(tmp_path, contexto)
    assert codigo == 0 and salidas["esfuerzo"] == "high"
    assert "se rebaja a high" in salida


@requiere_jq
def test_sin_contexto_no_se_reserva(tmp_path: Path) -> None:
    """Falla antes del token: no queda una reserva sin sesión."""
    codigo, salidas, _ = _preparar(tmp_path, "", codigo=2)
    assert codigo != 0 and salidas == {}


@requiere_jq
@pytest.mark.parametrize("modelo", ["", "Opus;id", "--model"])
def test_un_modelo_raro_no_llega_a_la_sesion(tmp_path: Path, modelo: str) -> None:
    contexto = {"modelo": {"implementacion": {"modelo": modelo, "esfuerzo": "high"}}}
    codigo, salidas, _ = _preparar(tmp_path, contexto)
    assert codigo != 0 and salidas == {}


CORRECCION: dict[str, Any] = {
    "issue": 19,
    "tarea": "T-01",
    "hito": 2,
    "rama": "feat/h2-saludo",
    "cabeza": CABEZA,
    "main": MAIN,
    "ronda": 1,
    "intento": 1,
    "motivo": "cambios",
    "escalado": 0,
}
RESULTADO: dict[str, Any] = {
    "resultado": "corregir",
    "motivo": "cambios",
    "pr": 22,
    "sha": CABEZA,
    "conservado": False,
    "correccion": CORRECCION,
}


def _aplicar(
    tmp_path: Path,
    datos: dict[str, Any] | str,
    codigo: int = 0,
    lanzar: str = "true",
    main: str = MAIN,
) -> tuple[int, dict[str, str], str]:
    _menairos_falso(tmp_path, {"fusion": (datos, codigo)})
    _git_falso(tmp_path, main)
    return _ejecuta(
        tmp_path, _paso(APLICAR)["run"], {"ENTRADA_PR": "22", "LANZAR": lanzar}
    )


@requiere_jq
def test_aplicar_con_corregir_da_la_reserva_a_la_sesion(tmp_path: Path) -> None:
    codigo, salidas, _ = _aplicar(tmp_path, RESULTADO)
    assert codigo == 0
    assert salidas == {
        "issue": "19",
        "tarea": "T-01",
        "hito": "2",
        "rama": "feat/h2-saludo",
        "cabeza": CABEZA,
        "main": MAIN,
        "ronda": "1",
        "intento": "1",
        "motivo": "cambios",
        "resultado": "corregir",
    }
    llamadas = (tmp_path / "llamadas").read_text(encoding="utf-8").strip()
    assert llamadas == (
        "fusion 22 --repo ejemplo/ejemplo --raiz proyecto --aplicar "
        f"{tmp_path}/t/decision.json --ejecucion 4242"
    )


@requiere_jq
@pytest.mark.parametrize(
    "resultado", ["nada", "fusionado", "actualizado", "escalado", "conflicto"]
)
def test_aplicar_sin_corregir_solo_da_el_resultado(
    tmp_path: Path, resultado: str
) -> None:
    datos = RESULTADO | {"resultado": resultado, "correccion": None}
    codigo, salidas, _ = _aplicar(tmp_path, datos, lanzar="false")
    assert (codigo, salidas) == (0, {"resultado": resultado})


@requiere_jq
def test_una_correccion_sin_sus_datos_de_sesion_falla(tmp_path: Path) -> None:
    codigo, salidas, salida = _aplicar(tmp_path, RESULTADO, lanzar="false")
    assert codigo != 0 and "resultado" not in salidas
    assert "sin sus datos de sesión" in salida


@requiere_jq
def test_una_correccion_con_otro_main_falla(tmp_path: Path) -> None:
    """main es el ref de la sesión: tiene que ser el del checkout que decidió."""
    codigo, salidas, salida = _aplicar(tmp_path, RESULTADO, main="f" * 40)
    assert codigo != 0 and "resultado" not in salidas
    assert "main no es el del checkout" in salida


@requiere_jq
@pytest.mark.parametrize(
    ("cambio", "mensaje"),
    [
        ({"issue": 0}, "issue no válido"),
        ({"tarea": "cierre"}, "tarea no válida"),
        ({"hito": "2; x"}, "hito no válido"),
        ({"rama": "main"}, "rama no válida"),
        ({"rama": "feat/x y"}, "rama no válida"),
        ({"cabeza": CABEZA[:39]}, "cabeza no válida"),
        ({"main": "HEAD"}, "main no válido"),
        ({"ronda": 3}, "ronda no válida"),
        ({"intento": 0}, "intento no válido"),
        ({"motivo": "otro"}, "motivo no válido"),
    ],
)
def test_una_correccion_rara_no_llega_a_la_sesion(
    tmp_path: Path, cambio: dict[str, Any], mensaje: str
) -> None:
    datos = RESULTADO | {"correccion": CORRECCION | cambio}
    codigo, salidas, salida = _aplicar(tmp_path, datos)
    assert codigo != 0 and "resultado" not in salidas
    assert mensaje in salida


@requiere_jq
def test_aplicar_que_no_puede_escribir_falla(tmp_path: Path) -> None:
    codigo, salidas, _ = _aplicar(tmp_path, "", codigo=2)
    assert codigo != 0 and salidas == {}


@requiere_jq
@pytest.mark.parametrize("cambio", [{"pr": 23}, {"resultado": "$(id)"}])
def test_un_resultado_raro_no_llega_a_las_salidas(
    tmp_path: Path, cambio: dict[str, Any]
) -> None:
    codigo, salidas, _ = _aplicar(tmp_path, RESULTADO | cambio)
    assert codigo != 0 and salidas == {}


# ── El fino ─────────────────────────────────────────────────────────────────


def test_el_fino_se_lanza_al_acabar_cada_check_obligatorio() -> None:
    """Sin eventos de PR: corregir nunca corre con uno (nota 1)."""
    assert FINO[True] == {
        "workflow_run": {
            "workflows": ["ci", "revisar", "politica", "CodeQL"],
            "types": ["completed"],
        },
        "check_run": {"types": ["completed"]},
    }
    assert FINO["permissions"] == {}
    assert "concurrency" not in FINO
    assert list(FINO["jobs"]) == ["fusionar", "sesion", "publicar"]


def _condicion() -> str:
    return " ".join(FINO["jobs"]["fusionar"]["if"].split())


def test_el_fino_solo_atiende_los_checks_de_su_origen() -> None:
    """revision y politica de la App, y CodeQL de GitHub Advanced Security."""
    condicion = _condicion()
    app = github_apps.APP_ID
    codeql = github_apps.CODE_SCANNING_APP_ID
    assert (
        f"(github.event.check_run.app.id == {app} "
        "&& (github.event.check_run.name == 'revision' "
        "|| github.event.check_run.name == 'politica'))"
    ) in condicion
    assert (
        f"(github.event.check_run.app.id == {codeql} "
        "&& github.event.check_run.name == 'CodeQL')"
    ) in condicion


def test_el_fino_solo_atiende_ejecuciones_de_prs_de_este_repo() -> None:
    condicion = _condicion()
    assert (
        "github.event.workflow_run.head_repository.full_name == github.repository"
        in condicion
    )
    assert (
        "github.event.workflow_run.head_branch "
        "!= github.event.repository.default_branch"
    ) in condicion
    eventos = re.findall(
        r"github\.event\.workflow_run\.event == '([a-z_]+)'", condicion
    )
    assert eventos == ["pull_request", "pull_request_target", "dynamic"]
    assert "push" not in condicion


def test_el_fino_llama_a_fusionar_con_el_evento_la_rama_y_la_cabeza() -> None:
    job = FINO["jobs"]["fusionar"]
    assert job["uses"] == (
        f"pdromer0/menairos/.github/workflows/fusionar.yml@{SHA_FINO}"
    )
    entradas = _workflow()[True]["workflow_call"]["inputs"]
    # relanzar es solo del repaso (T-13): el fino de la fusión no la pasa.
    assert set(job["with"]) == set(entradas) - {"relanzar"}
    assert job["with"]["evento"] == "${{ github.event_name }}"
    assert job["with"]["rama"] == "${{ github.event.workflow_run.head_branch }}"
    assert job["with"]["sha"] == (
        "${{ github.event.workflow_run.head_sha || github.event.check_run.head_sha }}"
    )
    assert job["secrets"] == {
        "MENAIROS_APP_PRIVATE_KEY": "${{ secrets.MENAIROS_APP_PRIVATE_KEY }}"
    }
    assert job["permissions"] == _job()["permissions"]
    assert set(_job("pr")["permissions"].items()) <= set(job["permissions"].items())


def _entradas(fichero: Path) -> dict[str, Any]:
    return yaml.safe_load(fichero.read_text(encoding="utf-8"))[True]["workflow_call"][
        "inputs"
    ]


def test_la_sesion_es_corregir_en_main_y_solo_tras_una_reserva() -> None:
    job = FINO["jobs"]["sesion"]
    assert job["needs"] == "fusionar"
    assert job["if"] == "needs.fusionar.outputs.resultado == 'corregir'"
    assert job["uses"] == f"pdromer0/menairos/.github/workflows/sesion.yml@{SHA_FINO}"
    con = job["with"]
    assert set(con) <= set(_entradas(SESION))
    assert con["papel"] == "corregir"
    assert con["skill"] == "implementar"
    assert con["prompt"] == "/menairos:implementar ${{ needs.fusionar.outputs.issue }}"
    # ref y main son el main del checkout que decidió: nunca la cabeza del PR.
    assert con["ref"] == con["main"] == "${{ needs.fusionar.outputs.main }}"
    assert con["cabeza"] == "${{ needs.fusionar.outputs.cabeza }}"
    for nombre in ("tarea", "rama", "motivo", "modelo", "esfuerzo", "artefacto"):
        assert con[nombre] == f"${{{{ needs.fusionar.outputs.{nombre} }}}}", nombre
    for nombre in ("issue", "intento", "pr", "ronda", "timeout_min", "max_turnos"):
        assert con[nombre] == (
            f"${{{{ fromJSON(needs.fusionar.outputs.{nombre}) }}}}"
        ), nombre
    assert "sha" not in con and "ver_todo" not in con
    assert job["secrets"] == {
        "CLAUDE_CODE_OAUTH_TOKEN": "${{ secrets.CLAUDE_CODE_OAUTH_TOKEN }}"
    }
    sesion = yaml.safe_load(SESION.read_text(encoding="utf-8"))
    pedidos = [j["permissions"] for j in sesion["jobs"].values()]
    assert job["permissions"] == {k: v for p in pedidos for k, v in p.items()}


def test_publicar_sube_la_correccion_sobre_la_cabeza() -> None:
    job = FINO["jobs"]["publicar"]
    assert job["needs"] == ["fusionar", "sesion"]
    assert job["if"] == (
        "always() && needs.fusionar.result == 'success' "
        "&& needs.fusionar.outputs.resultado == 'corregir'"
    )
    con = job["with"]
    assert set(con) <= set(_entradas(PUBLICAR))
    assert con["papel"] == "corregir"
    assert con["cabeza"] == "${{ needs.fusionar.outputs.cabeza }}"
    assert con["main"] == "${{ needs.fusionar.outputs.main }}"
    assert con["artefacto"] == "${{ needs.fusionar.outputs.artefacto }}"
    assert "revisada" not in con
    publicar = yaml.safe_load(PUBLICAR.read_text(encoding="utf-8"))
    assert job["permissions"] == publicar["jobs"]["publicar"]["permissions"]


def test_la_clave_de_claude_solo_va_a_la_sesion() -> None:
    texto = actions.render(FUSION, "3.1.0-dev", SHA_FINO)
    assert texto.count("CLAUDE_CODE_OAUTH_TOKEN }}") == 1
    assert texto.count("secrets.MENAIROS_APP_PRIVATE_KEY") == 2


# ── T-13: relanzar, el escalón de corregir y el intento ≥ 1 ─────────────────


@requiere_jq
def test_con_relanzar_decidir_pasa_relanzar(tmp_path: Path) -> None:
    _menairos_falso(tmp_path, {"fusion": (DECISION, 0)})
    _git_falso(tmp_path)
    codigo, _, _ = _ejecuta(
        tmp_path,
        _paso(DECIDIR)["run"],
        {
            "ENTRADA_PR": "22",
            "ENTRADA_EVENTO": "schedule",
            "ENTRADA_RELANZAR": "true",
        },
    )
    assert codigo == 0
    llamadas = (tmp_path / "llamadas").read_text(encoding="utf-8").strip()
    assert llamadas == (
        "fusion 22 --repo ejemplo/ejemplo --raiz proyecto --evento schedule --relanzar"
    )


@requiere_jq
def test_el_intento_3_de_una_ronda_con_cuota_pasa(tmp_path: Path) -> None:
    ronda = DECISION["ronda"] | {"motivo": "otro-intento", "intento": 3, "fallos": 1}
    codigo, salidas, _ = _decidir(tmp_path, DECISION | {"ronda": ronda})
    assert codigo == 0 and salidas["lanzar"] == "true"


@requiere_jq
def test_la_correccion_relanzada_sube_un_escalon(tmp_path: Path) -> None:
    contexto = {"modelo": {"implementacion": {"modelo": "sonnet", "esfuerzo": "high"}}}
    codigo, salidas, salida = _preparar(tmp_path, contexto, fallos=1)
    assert codigo == 0, salida
    assert (salidas["modelo"], salidas["esfuerzo"]) == ("opus", "high")
    assert "sonnet/high pasa a opus/high" in salida


def test_el_aplicar_admite_cualquier_intento_y_la_ronda_hasta_2() -> None:
    orden = _paso(APLICAR)["run"]
    assert '[[ "$intento" =~ ^[1-9][0-9]*$ ]]' in orden
    assert '[[ "$ronda" =~ ^[12]$ ]]' in orden
