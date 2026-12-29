"""Tests de ``menairos sesion instalar`` y de su paso en ``sesion.yml`` (T-12 del H2).

Lo que se instala antes de la sesión corre fuera del sandbox: sin los scripts de los
paquetes, sin secretos y con el fichero de bloqueo de ``main``. Un proyecto solo
Python recibe lo mismo que en la v3.1.1, congelado en ``tests/data/sesion_v311/`` con
el código de esa etiqueta. Los programas (``uv``, ``npm``, ``node`` y ``bwrap``) son
falsos y el ``PATH``, cerrado: ni Node ni red. Las pruebas de verdad, en el anexo.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from ayuda_stacks import (
    INSTALACION_NPM,
    RAIZ,
    entorno_git,
    manifiesto_lenguaje,
    partes,
    plantilla,
)

from menairos import cli, session_install, session_settings, stacks
from menairos.schemas import apply_defaults

V311 = RAIZ / "tests" / "data" / "sesion_v311"
WORKFLOW = RAIZ / ".github" / "workflows" / "sesion.yml"
PASO = "Dependencias del proyecto (antes de la sesión, que no tiene red)"
REGISTRO = "registry.npmjs.org"
URL = f"https://{REGISTRO}/"
HUELLA = {"integrity": "sha512-" + "A" * 86 + "=="}
NPM_CI = [
    "ci",
    "--ignore-scripts",
    "--script-shell=/usr/bin/false",
    "--git=/usr/bin/false",
    "--no-audit",
    "--no-fund",
    "--registry=https://registry.npmjs.org/",
]
BASH = shutil.which("bash") or "/bin/bash"
GIT = shutil.which("git")
SOLO_NPM = INSTALACION_NPM.replace('["chromium-headless-shell", "firefox"]', "[]")


# ── Ayudas ──────────────────────────────────────────────────────────────────


def _falso(carpeta: Path, nombre: str, codigo: int = 0) -> None:
    """Un programa que apunta cómo lo llaman (y el bloqueo que ve) y sale con codigo."""
    guion = (
        f"#!{sys.executable} -I\n"
        "import json, os, pathlib, sys\n"
        f"registro = pathlib.Path({str(carpeta / 'registro.jsonl')!r})\n"
        "bloqueos = {n: pathlib.Path(n).read_text() for n in"
        " ('uv.lock', 'package-lock.json') if os.path.isfile(n)}\n"
        "with registro.open('a') as f:\n"
        f"    f.write(json.dumps({{'programa': {nombre!r}, 'args': sys.argv[1:],"
        " 'carpeta': os.getcwd(), 'entorno': dict(os.environ),"
        " 'bloqueos': bloqueos}) + '\\n')\n"
        f"sys.exit({codigo})\n"
    )
    programa = carpeta / nombre
    programa.write_text(guion, encoding="utf-8")
    programa.chmod(0o755)


def _llamadas(carpeta: Path) -> list[dict[str, Any]]:
    registro = carpeta / "registro.jsonl"
    if not registro.exists():
        return []
    return [json.loads(linea) for linea in registro.read_text("utf-8").splitlines()]


def _bloqueo(**paquetes: dict[str, Any]) -> str:
    """Un package-lock.json con esos paquetes (``a`` es ``node_modules/a``)."""
    tabla: dict[str, Any] = {"": {"name": "demo"}}
    for nombre, entrada in paquetes.items():
        tabla[f"node_modules/{nombre.replace('_', '-')}"] = entrada
    return json.dumps({"lockfileVersion": 3, "packages": tabla})


def _bueno(nombre: str) -> dict[str, Any]:
    return {"resolved": f"{URL}{nombre}/-/{nombre}-1.0.0.tgz", **HUELLA}


@pytest.fixture
def programas(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Los cuatro programas, falsos, y nada más en el PATH."""
    carpeta = tmp_path / "bin"
    carpeta.mkdir()
    for nombre in ("uv", "npm", "node", "bwrap"):
        _falso(carpeta, nombre)
    monkeypatch.setenv("PATH", str(carpeta))
    return carpeta


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    carpeta = tmp_path / "proyecto"
    carpeta.mkdir()
    return carpeta


def _npm(
    tmp_path: Path, nombre: str = "web", instalacion: str = INSTALACION_NPM
) -> stacks.Template:
    plantilla(
        tmp_path / "plantillas",
        nombre,
        manifiesto_lenguaje(nombre, instalacion=instalacion),
        partes(nombre),
    )
    return stacks.load(nombre, (tmp_path / "plantillas",))


def _instala(raiz: Path, *pila: stacks.Template) -> list[str]:
    dicho: list[str] = []
    session_install.install(pila, raiz, raiz.parent / "casa", dicho.append)
    return dicho


def _falla(raiz: Path, *pila: stacks.Template) -> str:
    with pytest.raises(session_install.InstallError) as fallo:
        _instala(raiz, *pila)
    return str(fallo.value)


def _proyecto(raiz: Path, *plantillas: str) -> None:
    lista = json.dumps(list(plantillas))
    (raiz / "menairos.toml").write_text(
        '[menairos]\nversion = "3.1.1"\n\n[proyecto]\nnombre = "demo"\n'
        f'repo = "ejemplo/proyecto"\n\n[stack]\nplantillas = {lista}\n',
        encoding="utf-8",
    )


def _job() -> dict[str, Any]:
    datos: Any = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return datos["jobs"]["sesion"]


def _antes(job: dict[str, Any]) -> list[dict[str, Any]]:
    pasos: list[dict[str, Any]] = job["steps"]
    return pasos[: [p["name"] for p in pasos].index("Sesión")]


def _paso(nombre: str = PASO) -> dict[str, Any]:
    [paso] = [p for p in _job()["steps"] if p["name"] == nombre]
    return paso


# ── Un proyecto solo Python: lo mismo que en la v3.1.1 (criterio 2) ─────────


def _viejo() -> dict[str, Any]:
    return json.loads((V311 / "pasos.json").read_text(encoding="utf-8"))


def test_los_ajustes_de_un_proyecto_python_son_los_de_la_v311() -> None:
    """Dominios, permisos y sandbox, en los cuatro papeles."""
    config = apply_defaults(
        "menairos",
        {
            "menairos": {"version": "3.1.1"},
            "proyecto": {"nombre": "demo", "repo": "ejemplo/proyecto"},
            "stack": {"plantillas": ["base", "python-uv"]},
        },
    )
    pila = stacks.resolve(config)
    viejos = json.loads((V311 / "ajustes.json").read_text(encoding="utf-8"))
    assert set(viejos) == set(session_settings.ROLES)
    for papel, viejo in viejos.items():
        nuevo = session_settings.build(
            pila,
            Path("/proyecto"),
            papel,
            config["sesion"]["dominios_documentacion"],
        )
        assert nuevo == _con_rutas_absolutas(viejo), papel


def _con_rutas_absolutas(viejo: dict[str, Any]) -> dict[str, Any]:
    """Lo único que cambia desde la v3.1.1 (#209): las reglas de escritura con
    ``./`` pasan a ``//proyecto/``, cada ``.claude/**`` denegado suma el de las
    subcarpetas justo detrás y Bash vuelve a la raíz tras cada orden."""
    raiz = "//proyecto/"
    esperado = json.loads(json.dumps(viejo))
    permisos = esperado["permissions"]
    cambiadas = 0

    def absoluta(regla: str) -> str:
        nonlocal cambiadas
        for herramienta in ("Edit", "Write"):
            if regla.startswith(f"{herramienta}(./"):
                cambiadas += 1
                return f"{herramienta}({raiz}{regla[len(herramienta) + 3 :]}"
        return regla

    permisos["allow"] = [absoluta(r) for r in permisos["allow"]]
    denegadas: list[str] = []
    for regla in permisos["deny"]:
        nueva = absoluta(regla)
        denegadas.append(nueva)
        if nueva != regla and nueva.endswith("/.claude/**)"):
            herramienta = nueva.split("(")[0]
            denegadas.append(f"{herramienta}({raiz}**/.claude/**)")
    # Las de .claude van juntas: primero las de la raíz y luego las de las
    # subcarpetas, cada una con Edit y Write.
    claude = [r for r in denegadas if ".claude/" in r]
    primera = denegadas.index(claude[0])
    resto = [r for r in denegadas if r not in claude]
    claude.sort(key=lambda r: ("/**/" in r, r.split("(")[0]))
    permisos["deny"] = [*resto[:primera], *claude, *resto[primera:]]
    assert cambiadas == 4
    esperado["env"]["CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR"] = "1"
    return esperado


TERCEROS = "Plugins de terceros"
"""El paso de T-13, que no estaba en la v3.1.1: sin plugins da las entradas de
entonces a la acción (sus tests, en test_workflow_sesion.py)."""


GUARDADA = "La rama guardada, sin sacarla"
"""El paso de #212, que no estaba en la v3.1.1: sin rama guardada no hace nada
(sus tests, en test_workflow_sesion.py)."""
AJUSTES = "Ajustes de la sesión (la barrera)"
CONTEXTO = "Contexto de la tarea"


def _ajustes_de_212(viejo: dict[str, Any]) -> dict[str, Any]:
    """Lo único que cambia en «Ajustes» desde la v3.1.1 (#212): con la rama
    guardada, ``--continua``."""
    nuevo = json.loads(json.dumps(viejo))
    nuevo["env"]["ENTRADA_GUARDADA"] = "${{ steps.guardada.outputs.cabeza }}"
    orden = '--salida "$RUNNER_TEMP/menairos-ajustes.json"'
    assert nuevo["run"].count(orden) == 1
    nuevo["run"] = nuevo["run"].replace(f"{orden}\n", f'{orden} "${{opciones[@]}}"\n')
    previa = '"$ENTRADA_PAPEL"; fi\n'
    assert nuevo["run"].count(previa) == 1
    nuevo["run"] = nuevo["run"].replace(
        previa,
        previa
        + "opciones=()\n"
        + 'if [ -n "$ENTRADA_GUARDADA" ]; then opciones=(--continua); fi\n',
    )
    return nuevo


CABEZA_212 = """\
# Con implementar que continúa, la cabeza de la rama guardada (#212).
if [ -n "$ENTRADA_GUARDADA" ]; then
  jq --arg cabeza "$ENTRADA_GUARDADA" '. + {cabeza: $cabeza}' \\
    .cache/menairos/sesion/entradas.json > "$RUNNER_TEMP/entradas.json"
  mv "$RUNNER_TEMP/entradas.json" .cache/menairos/sesion/entradas.json
fi
"""


def _entradas_de_212(viejo: dict[str, Any]) -> dict[str, Any]:
    """Lo único que cambia en «Entradas» desde la v3.1.1 (#212): con la rama
    guardada, su cabeza en entradas.json, antes de lo de cerrar."""
    nuevo = json.loads(json.dumps(viejo))
    nuevo["env"]["ENTRADA_GUARDADA"] = "${{ steps.guardada.outputs.cabeza }}"
    cerrar = "# Con cerrar y su corrección, el hito"
    assert nuevo["run"].count(cerrar) == 1
    nuevo["run"] = nuevo["run"].replace(cerrar, CABEZA_212 + cerrar)
    return nuevo


def test_los_pasos_anteriores_a_la_sesion_son_los_de_la_v311() -> None:
    """Los mismos 18 y con los permisos del job: solo cambia quién lanza la
    instalación (la orden que llega a uv, en el test de abajo), se suma el paso de
    los plugins de terceros y, con #212, el de la rama guardada, tras el contexto;
    «Ajustes» baja tras él y solo suma ``--continua``."""
    viejo, job = _viejo(), _job()
    assert job["permissions"] == viejo["permissions"]
    assert job["env"] == viejo["env"]
    hoy = [p for p in _antes(job) if p["name"] not in (TERCEROS, GUARDADA)]
    assert len(hoy) == len(_antes(job)) - 2
    antes = list(viejo["steps"])
    assert len(antes) == 18
    nombres = [p["name"] for p in antes]
    ajustes = antes.pop(nombres.index(AJUSTES))
    nombres.remove(AJUSTES)
    antes.insert(nombres.index(CONTEXTO) + 1, _ajustes_de_212(ajustes))
    entradas = [p["name"] for p in antes].index("Entradas de la sesión")
    antes[entradas] = _entradas_de_212(antes[entradas])
    distintos = [a["name"] for a, h in zip(antes, hoy, strict=True) if a != h]
    assert distintos == [PASO]
    nombres_hoy = [p["name"] for p in _antes(job)]
    assert nombres_hoy.index(GUARDADA) == nombres_hoy.index(CONTEXTO) + 1
    assert nombres_hoy.index(AJUSTES) == nombres_hoy.index(GUARDADA) + 1
    [paso_viejo] = [p for p in antes if p["name"] == PASO]
    assert {k: v for k, v in _paso().items() if k != "run"} == {
        k: v for k, v in paso_viejo.items() if k != "run"
    }


def _ejecuta(
    paso: dict[str, Any], raiz: Path, programas: Path, **entorno: str
) -> subprocess.CompletedProcess[str]:
    """El ``run`` del paso con bash, como el runner, y la CLI de este repo."""
    menairos = programas.parent / "menairos"
    menairos.write_text(
        f"#!{BASH}\nexec {sys.executable} -c "
        "'import sys; from menairos import cli; sys.exit(cli.main(sys.argv[1:]))' "
        '"$@"\n',
        encoding="utf-8",
    )
    menairos.chmod(0o755)
    assert paso["env"] == {"UV_CACHE_DIR": "${{ github.workspace }}/.cache/uv"}
    return subprocess.run(
        [BASH, "--noprofile", "--norc", "-e", "-c", paso["run"]],
        cwd=raiz,
        env={
            "PATH": str(programas),
            "HOME": str(raiz.parent / "casa"),
            "LANG": "C.UTF-8",
            "GITHUB_WORKSPACE": str(raiz),
            "GITHUB_ACTIONS": "true",
            "MENAIROS_CLI": str(menairos),
            "UV_CACHE_DIR": f"{raiz}/.cache/uv",
            **entorno,
        },
        capture_output=True,
        text=True,
        timeout=50,
        check=False,
    )


@pytest.mark.parametrize("con_bloqueo", [True, False])
def test_a_uv_le_llega_lo_mismo_que_en_la_v311(
    raiz: Path, programas: Path, con_bloqueo: bool
) -> None:
    """Los argumentos, la carpeta y el entorno entero, ejecutando los dos pasos."""
    _proyecto(raiz, "base", "python-uv")
    if con_bloqueo:
        (raiz / "uv.lock").write_text("main\n", encoding="utf-8")
    [viejo] = [p for p in _viejo()["steps"] if p["name"] == PASO]
    registros: list[list[dict[str, Any]]] = []
    for paso in (viejo, _paso()):
        hecho = _ejecuta(paso, raiz, programas)
        assert hecho.returncode == 0, hecho.stderr
        llamadas = _llamadas(programas)
        for llamada in llamadas:
            # Las pone bash, no el paso: la última orden y su nivel.
            for propia in ("_", "SHLVL"):
                llamada["entorno"].pop(propia, None)
        registros.append(llamadas)
        (programas / "registro.jsonl").unlink(missing_ok=True)
    assert registros[0] == registros[1]
    assert [ll["args"] for ll in registros[1]] == (
        [["sync", "--frozen"]] if con_bloqueo else []
    )


# ── El paso: sin secretos, antes de la rama y sin seguir tras un fallo ──────


def test_el_paso_de_instalacion_no_tiene_secretos_ni_tokens() -> None:
    paso = _paso()
    assert set(paso) == {"name", "if", "env", "run"}
    assert set(paso["env"]) == {"UV_CACHE_DIR"}
    for texto in (str(paso), str(_job()["env"])):
        for prohibido in ("secrets.", "token", "TOKEN", "KEY"):
            assert prohibido not in texto, prohibido


def test_si_falla_la_instalacion_la_sesion_no_empieza() -> None:
    """Sin continue-on-error ni una condición que ignore el fallo en la sesión."""
    assert "continue-on-error" not in _paso()
    nombres = [p["name"] for p in _job()["steps"]]
    assert nombres.index(PASO) < nombres.index("Sesión")
    assert "if" not in _paso("Sesión")


@pytest.mark.skipif(GIT is None, reason="sin git")
def test_en_una_correccion_se_instala_el_bloqueo_de_main(
    raiz: Path, programas: Path
) -> None:
    """Con git de verdad y los pasos en el orden del workflow: aunque la rama del PR
    traiga otro bloqueo, uv y npm ven siempre el de main."""
    assert GIT is not None
    git = GIT

    def haz(*orden: str) -> str:
        hecho = subprocess.run(
            [git, *orden],
            cwd=raiz,
            env=entorno_git(),
            check=True,
            capture_output=True,
            text=True,
        )
        return hecho.stdout.strip()

    haz("init", "-q", "-b", "main")
    _proyecto(raiz, "base", "python-uv")
    (raiz / "uv.lock").write_text("main\n", encoding="utf-8")
    haz("add", ".")
    haz("commit", "-q", "-m", "main")
    principal = haz("rev-parse", "HEAD")
    haz("switch", "-q", "-c", "otra")
    (raiz / "uv.lock").write_text("rama\n", encoding="utf-8")
    haz("commit", "-q", "-am", "rama")
    cabeza = haz("rev-parse", "HEAD")
    haz("switch", "-q", "--detach", principal)
    haz("branch", "-q", "-D", "otra")
    (programas / "git").symlink_to(git)

    rama = "La rama del PR, sin sacarla"
    for paso in _antes(_job()):
        if paso["name"] == PASO:
            assert _ejecuta(paso, raiz, programas).returncode == 0
        elif paso["name"] == rama:
            hecho = subprocess.run(
                [BASH, "--noprofile", "--norc", "-e", "-c", paso["run"]],
                cwd=raiz,
                env={
                    "PATH": str(programas),
                    "HOME": str(raiz.parent),
                    "ENTRADA_RAMA": "feat/h2-x",
                    "ENTRADA_CABEZA": cabeza,
                },
                check=False,
            )
            assert hecho.returncode == 0
    assert haz("rev-parse", "refs/heads/feat/h2-x") == cabeza
    [llamada] = _llamadas(programas)
    assert llamada["bloqueos"] == {"uv.lock": "main\n"}
    # La cabeza del PR no se saca antes: los checkout son de ref (main) y de Menairos.
    nombres = [p["name"] for p in _antes(_job())]
    assert nombres.index(PASO) < nombres.index(rama)
    for paso in _antes(_job())[: nombres.index(PASO)]:
        assert "inputs.cabeza" not in str(paso.get("with", "")), paso["name"]
        assert "inputs.rama" not in str(paso.get("with", "")), paso["name"]


# ── El fallo dice qué plantilla (criterio 6) ────────────────────────────────


def test_si_uv_falla_el_paso_sale_con_1_y_nombra_la_plantilla(
    raiz: Path, programas: Path
) -> None:
    _proyecto(raiz, "base", "python-uv")
    (raiz / "uv.lock").write_text("main\n", encoding="utf-8")
    _falso(programas, "uv", codigo=2)
    hecho = _ejecuta(_paso(), raiz, programas)
    assert hecho.returncode == 1
    assert hecho.stderr.splitlines()[-1] == (
        "::error title=Menairos::la plantilla «python-uv» no se pudo instalar: "
        "«uv sync --frozen» salió con 2"
    )


def test_fuera_de_actions_el_fallo_va_sin_anotacion(
    raiz: Path,
    programas: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    _proyecto(raiz, "base", "python-uv")
    (raiz / "uv.lock").write_text("main\n", encoding="utf-8")
    (programas / "uv").unlink()
    assert cli.main(["sesion", "instalar", "--raiz", str(raiz)]) == 1
    error = capsys.readouterr().err
    assert "la plantilla «python-uv»" in error and "falta el programa uv" in error
    assert "::error" not in error


@pytest.mark.parametrize("plantillas", [None, ["base", "no-existe"]])
def test_sin_configuracion_valida_sale_con_2(
    raiz: Path,
    programas: Path,
    plantillas: list[str] | None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    if plantillas is not None:
        _proyecto(raiz, *plantillas)
    (raiz / "uv.lock").write_text("main\n", encoding="utf-8")
    assert cli.main(["sesion", "instalar", "--raiz", str(raiz)]) == 2
    assert "menairos sesion instalar: error:" in capsys.readouterr().err
    assert _llamadas(programas) == []


def test_tras_un_fallo_no_se_instala_la_siguiente(
    tmp_path: Path, raiz: Path, programas: Path
) -> None:
    (raiz / "uv.lock").write_text("main\n", encoding="utf-8")
    (raiz / "package.json").write_text("{}", encoding="utf-8")
    (raiz / "package-lock.json").write_text(_bloqueo(), encoding="utf-8")
    web = _npm(tmp_path, instalacion=SOLO_NPM)
    base, python = stacks.load("base"), stacks.load("python-uv")
    _instala(raiz, base, python, web)
    assert [ll["programa"] for ll in _llamadas(programas)] == ["uv", "npm"]
    (programas / "registro.jsonl").unlink()
    _falso(programas, "uv", codigo=1)
    assert "«python-uv»" in _falla(raiz, base, python, web)
    assert [ll["programa"] for ll in _llamadas(programas)] == ["uv"]


# ── npm: los estados del proyecto ───────────────────────────────────────────


def test_npm_ci_va_sin_scripts_y_al_registro(
    tmp_path: Path, raiz: Path, programas: Path
) -> None:
    (raiz / "package.json").write_text("{}", encoding="utf-8")
    bloqueo = _bloqueo(a=_bueno("a"))
    (raiz / "package-lock.json").write_text(bloqueo, encoding="utf-8")
    _instala(raiz, _npm(tmp_path, instalacion=SOLO_NPM))
    [llamada] = _llamadas(programas)
    assert (llamada["programa"], llamada["args"]) == ("npm", NPM_CI)
    assert llamada["carpeta"] == str(raiz)
    assert llamada["bloqueos"] == {"package-lock.json": bloqueo}


def test_sin_package_json_ni_bloqueo_no_se_instala_nada(
    tmp_path: Path, raiz: Path, programas: Path
) -> None:
    """Ni los navegadores: no hay un Playwright que los instale."""
    assert _instala(raiz, _npm(tmp_path)) == [
        "web: sin package.json, no hay nada que instalar"
    ]
    assert _llamadas(programas) == []


@pytest.mark.parametrize(
    ("ficheros", "motivo"),
    [
        ({"package.json": "{}"}, "falta package-lock.json"),
        ({"package-lock.json": _bloqueo()}, "falta package.json"),
        (
            {
                "package.json": "{}",
                "package-lock.json": _bloqueo(),
                "npm-shrinkwrap.json": _bloqueo(),
            },
            "hay un npm-shrinkwrap.json",
        ),
        ({"npm-shrinkwrap.json": _bloqueo()}, "hay un npm-shrinkwrap.json"),
        ({"package.json": "{}", "package-lock.json": "{"}, "no se puede leer"),
        ({"package.json": "{}", "package-lock.json": "[]"}, "versión 2 o 3"),
        (
            {"package.json": "{}", "package-lock.json": '{"lockfileVersion": 1}'},
            "versión 2 o 3",
        ),
        (
            {"package.json": "{}", "package-lock.json": '{"lockfileVersion": 3}'},
            "no tiene la tabla packages",
        ),
        (
            {
                "package.json": "{}",
                "package-lock.json": '{"lockfileVersion": 3, "packages": {"": 1}}',
            },
            "no tiene la tabla packages",
        ),
        (
            {
                "package.json": "{}",
                "package-lock.json": _bloqueo(a={"resolved": "http://x.example/a"}),
            },
            "package-lock.json no vale: «node_modules/a», no sale de "
            "https://registry.npmjs.org/: «http://x.example/a»",
        ),
    ],
)
def test_lo_que_no_se_puede_instalar_para_antes_de_npm(
    tmp_path: Path,
    raiz: Path,
    programas: Path,
    ficheros: dict[str, str],
    motivo: str,
) -> None:
    for nombre, texto in ficheros.items():
        (raiz / nombre).write_text(texto, encoding="utf-8")
    error = _falla(raiz, _npm(tmp_path))
    assert error.startswith("la plantilla «web» no se pudo instalar: ")
    assert motivo in error
    assert _llamadas(programas) == []


@pytest.mark.parametrize("version", [2, 3])
@pytest.mark.parametrize(
    ("nombre", "entrada", "motivo"),
    [
        ("", {}, None),
        ("node_modules/a", _bueno("a"), None),
        ("node_modules/@x/a", {"resolved": f"{URL}@x/a/-/a-1.tgz", **HUELLA}, None),
        ("node_modules/a", {"resolved": f"{URL}a/-/a-1.0.0.tgz"}, "integrity"),
        (
            "node_modules/a",
            {"resolved": "https://registry.npmjs.org.evil.example/a.tgz", **HUELLA},
            "no sale de",
        ),
        (
            "node_modules/a",
            {"resolved": "https://registry.npmjs.org@evil.example/a.tgz", **HUELLA},
            "no sale de",
        ),
        (
            "node_modules/a",
            {"resolved": "https://registry.npmjs.org:444/a.tgz", **HUELLA},
            "no sale de",
        ),
        (
            "node_modules/a",
            {"resolved": "http://registry.npmjs.org/a.tgz", **HUELLA},
            "no sale de",
        ),
        (
            "node_modules/a",
            {"resolved": "git+ssh://git@github.com/x/a.git#" + "a" * 40},
            "no sale de",
        ),
        ("node_modules/a", {"resolved": "file:trampa-1.0.0.tgz", **HUELLA}, None),
        ("node_modules/a", {"resolved": "file:trampa-1.0.0.tgz"}, "integrity"),
        ("node_modules/a", {"resolved": "file:../trampa.tgz", **HUELLA}, "de fuera"),
        (
            "node_modules/a",
            {"resolved": "file:packages/../../x.tgz", **HUELLA},
            "de fuera",
        ),
        ("node_modules/a", {"resolved": "file:/tmp/x.tgz", **HUELLA}, "de fuera"),
        ("node_modules/a", {"resolved": "packages/a", "link": True}, None),
        ("node_modules/a", {"resolved": "../a", "link": True}, "enlaza fuera"),
        ("node_modules/a", {"link": True}, "enlaza fuera"),
        ("packages/a", {"version": "1.0.0"}, None),
        ("../a", {"version": "1.0.0"}, "está fuera del repo"),
        ("node_modules/a", {"inBundle": True}, "no dice de dónde sale"),
        ("node_modules/b/node_modules/a", {"inBundle": True}, "no dice de dónde sale"),
        ("node_modules/a", {**_bueno("a"), "hasShrinkwrap": True}, "npm-shrinkwrap"),
        ("node_modules/a", {**_bueno("a"), "integrity": "x"}, "sha512"),
        ("node_modules/a", {**_bueno("a"), "integrity": "sha512-x"}, "sha512"),
        (
            "node_modules/a",
            {**_bueno("a"), "integrity": "sha1-" + "A" * 27 + "="},
            "sha512",
        ),
        ("node_modules/a", {**_bueno("a"), "integrity": ["sha512"]}, "sha512"),
        (
            "node_modules/a",
            {"resolved": "file:p/%2e%2e/%2e%2e/x.tgz", **HUELLA},
            "no valen",
        ),
        ("node_modules/a", {"resolved": "file:~/x.tgz", **HUELLA}, "no valen"),
        ("node_modules/a", {"resolved": "file:.\t./x.tgz", **HUELLA}, "no valen"),
        (
            "node_modules/a",
            {"inBundle": True, "resolved": "https://evil.example/a.tgz", **HUELLA},
            "no sale de",
        ),
        ("node_modules/a", {"version": "1.0.0"}, "no dice de dónde sale"),
        ("packages/a/node_modules/b", {"version": "1.0.0"}, "no dice de dónde sale"),
        ("node_modules/a", {"resolved": 1, **HUELLA}, "no es un texto"),
    ],
)
def test_de_donde_sale_cada_paquete_del_bloqueo(
    tmp_path: Path,
    raiz: Path,
    programas: Path,
    version: int,
    nombre: str,
    entrada: dict[str, Any],
    motivo: str | None,
) -> None:
    """Los casos del plan, calculados a mano antes, y por la orden entera."""
    tabla = {"": {"name": "demo"}, nombre: entrada}
    (raiz / "package.json").write_text("{}", encoding="utf-8")
    (raiz / "package-lock.json").write_text(
        json.dumps({"lockfileVersion": version, "packages": tabla}), encoding="utf-8"
    )
    web = _npm(tmp_path, instalacion=SOLO_NPM)
    if motivo is None:
        _instala(raiz, web)
        assert [ll["args"] for ll in _llamadas(programas)] == [NPM_CI]
    else:
        assert motivo in _falla(raiz, web)
        assert _llamadas(programas) == []


@pytest.mark.parametrize(
    ("padre", "vale"),
    [
        ({**_bueno("b"), "bundleDependencies": ["a"]}, True),
        (_bueno("b"), False),
        ({"version": "1.0.0", "bundleDependencies": ["a"]}, False),
    ],
)
def test_un_paquete_empaquetado_necesita_quien_lo_empaquete(
    padre: dict[str, Any], vale: bool
) -> None:
    """También a dos niveles: lo que trae b dentro de su propio .tgz."""
    hijo = {"version": "1.0.0", "inBundle": True}
    tabla = {
        "node_modules/b": padre,
        "node_modules/b/node_modules/a": hijo,
        "node_modules/b/node_modules/a/node_modules/c": hijo,
    }
    problemas = session_install.lock_problems(tabla, REGISTRO)
    assert (problemas == []) is vale


def test_la_carpeta_de_un_workspace_no_empaqueta_nada() -> None:
    """No sale de ningún .tgz: npm bajaría ese paquete, y sin huella."""
    tabla: dict[str, dict[str, Any]] = {
        "packages/b": {"version": "1.0.0", "bundleDependencies": ["a"]},
        "packages/b/node_modules/a": {"version": "1.0.0", "inBundle": True},
    }
    assert session_install.lock_problems(tabla, REGISTRO) == [
        "«packages/b/node_modules/a», no dice de dónde sale (resolved)"
    ]


def test_el_runner_no_obedece_lo_que_escriben_los_programas(
    raiz: Path, programas: Path
) -> None:
    """La salida va entre stop-commands y su cierre, también si el programa falla."""
    _proyecto(raiz, "base", "python-uv")
    (raiz / "uv.lock").write_text("main\n", encoding="utf-8")
    for codigo in (0, 2):
        _falso(programas, "uv", codigo=codigo)
        guion = (programas / "uv").read_text(encoding="utf-8")
        (programas / "uv").write_text(
            guion.replace("sys.exit(", "print('::error::x', flush=True)\nsys.exit("),
            encoding="utf-8",
        )
        lineas = _ejecuta(_paso(), raiz, programas).stdout.splitlines()
        i = lineas.index("::error::x")
        abre, cierra = lineas[i - 1], lineas[i + 1]
        assert abre.startswith("::stop-commands::")
        clave = abre.removeprefix("::stop-commands::")
        assert len(clave) == 32 and cierra == f"::{clave}::"


def test_el_error_del_bloqueo_va_en_una_linea_y_recortado(
    tmp_path: Path, raiz: Path, programas: Path
) -> None:
    """Es una anotación del run: un salto de línea abriría otra orden de Actions."""
    malos = {
        f"a{i}": {"resolved": "x\n::set-output name=a::" + "b" * 500} for i in range(8)
    }
    (raiz / "package.json").write_text("{}", encoding="utf-8")
    (raiz / "package-lock.json").write_text(_bloqueo(**malos), encoding="utf-8")
    error = _falla(raiz, _npm(tmp_path))
    assert "\n" not in error and "y 3 más" in error
    assert len(error) < 1500


# ── Los navegadores, dentro de bubblewrap (P1) ──────────────────────────────


def _con_playwright(raiz: Path) -> None:
    (raiz / "package.json").write_text("{}", encoding="utf-8")
    (raiz / "package-lock.json").write_text(
        _bloqueo(playwright_core=_bueno("playwright-core")), encoding="utf-8"
    )


@pytest.fixture
def node_del_sistema(monkeypatch: pytest.MonkeyPatch) -> str:
    """node está en /usr, como en el runner: el falso no se llega a ejecutar."""
    ruta = "/usr/local/bin/node"
    monkeypatch.setattr(session_install.shutil, "which", lambda _: ruta)
    monkeypatch.setattr(session_install, "RESOLV", Path("/etc/hosts"))
    return str(Path(ruta).resolve())


def test_los_navegadores_los_instala_el_playwright_del_bloqueo_encerrado(
    tmp_path: Path, raiz: Path, programas: Path, node_del_sistema: str
) -> None:
    """Después de npm ci, con la orden exacta: sin --with-deps ni más carpetas."""
    _con_playwright(raiz)
    _instala(raiz, _npm(tmp_path))
    npm, bwrap = _llamadas(programas)
    assert (npm["programa"], npm["args"]) == ("npm", NPM_CI)
    navegadores = str(tmp_path / "casa" / ".cache" / "ms-playwright")
    assert Path(navegadores).is_dir()
    assert bwrap["programa"] == "bwrap"
    assert bwrap["args"] == [
        "--unshare-all",
        "--share-net",
        "--die-with-parent",
        "--new-session",
        "--clearenv",
        *("--tmpfs", "/tmp"),
        *("--tmpfs", "/run"),
        *("--proc", "/proc"),
        *("--dev", "/dev"),
        *("--ro-bind", "/usr", "/usr"),
        *("--symlink", "usr/bin", "/bin"),
        *("--symlink", "usr/sbin", "/sbin"),
        *("--symlink", "usr/lib", "/lib"),
        *("--symlink", "usr/lib64", "/lib64"),
        *("--ro-bind", "/etc", "/etc"),
        *("--ro-bind", str(raiz), str(raiz)),
        *("--bind", navegadores, navegadores),
        *("--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin"),
        *("--setenv", "HOME", "/tmp"),
        *("--setenv", "PLAYWRIGHT_BROWSERS_PATH", navegadores),
        *("--chdir", str(raiz)),
        "--",
        node_del_sistema,
        "node_modules/playwright-core/cli.js",
        "install",
        "chromium-headless-shell",
        "firefox",
    ]


def test_del_dns_solo_se_ve_su_fichero() -> None:
    """En el runner, /etc/resolv.conf enlaza a /run: se monta él, nunca /run."""
    resolv = Path("/run/systemd/resolve/stub-resolv.conf")
    orden = session_install.confined(Path("/p"), Path("/n"), resolv)
    i = orden.index("--ro-bind-try")
    assert orden[i + 1 : i + 3] == (str(resolv), str(resolv))
    assert orden.index("/run") < i
    montado = {
        orden[j + 1]
        for j, palabra in enumerate(orden)
        if palabra in ("--bind", "--ro-bind", "--ro-bind-try")
    }
    assert montado == {"/usr", "/etc", "/p", "/n", str(resolv)}


def test_sin_playwright_en_el_bloqueo_no_se_instala_nada(
    tmp_path: Path, raiz: Path, programas: Path
) -> None:
    (raiz / "package.json").write_text("{}", encoding="utf-8")
    (raiz / "package-lock.json").write_text(_bloqueo(a=_bueno("a")), encoding="utf-8")
    assert "playwright-core no está" in _falla(raiz, _npm(tmp_path))
    assert _llamadas(programas) == []


def test_si_fallan_los_navegadores_se_dice_la_orden_de_dentro(
    tmp_path: Path, raiz: Path, programas: Path, node_del_sistema: str
) -> None:
    _con_playwright(raiz)
    _falso(programas, "bwrap", codigo=7)
    assert _falla(raiz, _npm(tmp_path)).endswith(
        f"«{node_del_sistema} node_modules/playwright-core/cli.js install "
        "chromium-headless-shell firefox» salió con 7"
    )


def test_un_node_fuera_de_usr_se_dice(
    tmp_path: Path, raiz: Path, programas: Path
) -> None:
    """El node falso está en la carpeta del test, que el instalador no vería."""
    _con_playwright(raiz)
    assert "solo ve los programas de /usr" in _falla(raiz, _npm(tmp_path))
    (programas / "node").unlink()
    assert "falta el programa node" in _falla(raiz, _npm(tmp_path, "otra"))


# ── El Node de .node-version (T-14) ─────────────────────────────────────────


def _node(carpeta: Path, version: str) -> None:
    """Un ``node`` falso que solo sabe decir su versión."""
    carpeta.mkdir(parents=True, exist_ok=True)
    programa = carpeta / "node"
    programa.write_text(f"#!{BASH}\necho v{version}\n", encoding="utf-8")
    programa.chmod(0o755)


@pytest.fixture
def runner(
    tmp_path: Path, raiz: Path, programas: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """Un runner con Node 22 en el PATH y su caché; ``sudo`` apunta y ejecuta."""
    cache = tmp_path / "cache"
    for version in ("22.23.5", "24.22.3", "26.9.0", "26.13.1"):
        carpeta = cache / "node" / version / "x64"
        _node(carpeta / "bin", version)
        (carpeta / "bin" / "npm").symlink_to("../lib/npm.js")
        (carpeta / "lib").mkdir()
        (carpeta / "lib" / "npm.js").write_text("npm\n", encoding="utf-8")
        (carpeta / "lib").chmod(0o777)
        (carpeta.parent / "x64.complete").touch()
    _node(programas, "22.23.5")
    sudo = programas / "sudo"
    sudo.write_text(
        f'#!{BASH}\necho "$*" >> "{programas}/sudo.txt"\n'
        'PATH=/usr/bin:/bin exec "$@"\n',
        encoding="utf-8",
    )
    sudo.chmod(0o755)
    (raiz / "package.json").write_text("{}", encoding="utf-8")
    (raiz / "package-lock.json").write_text(_bloqueo(a=_bueno("a")), encoding="utf-8")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_PATH", str(tmp_path / "github_path"))
    monkeypatch.setenv("RUNNER_TOOL_CACHE", str(cache))
    monkeypatch.setattr(session_install, "NODE_HOME", tmp_path / "root" / "node")
    monkeypatch.setattr(session_install.platform, "machine", lambda: "x86_64")
    return cache


def _pide(raiz: Path, version: str) -> None:
    (raiz / ".node-version").write_text(version, encoding="utf-8")


@pytest.mark.parametrize(
    ("pedida", "elegida"),
    [
        ("26\n", "26.13.1"),  # por orden alfabético saldría la 26.9.0
        ("v26", "26.13.1"),
        ("26.9", "26.9.0"),
        ("24.22.3", "24.22.3"),
    ],
)
def test_la_sesion_recibe_el_node_de_node_version(
    tmp_path: Path,
    raiz: Path,
    programas: Path,
    runner: Path,
    pedida: str,
    elegida: str,
) -> None:
    """De la caché del runner, copiado: lo usa npm y lo ven los pasos siguientes."""
    _pide(raiz, pedida)
    dicho = _instala(raiz, _npm(tmp_path, instalacion=SOLO_NPM))
    destino = tmp_path / "root" / "node"
    assert (tmp_path / "github_path").read_text("utf-8") == f"{destino}/bin\n"
    [npm] = _llamadas(programas)
    assert npm["entorno"]["PATH"].split(":")[0] == f"{destino}/bin"
    visto = subprocess.run(
        [destino / "bin" / "node"], capture_output=True, text=True, check=True
    )
    assert visto.stdout == f"v{elegida}\n"
    assert (destino / "bin" / "npm").is_symlink()  # su npm, no una copia suelta
    assert any(f"Node {elegida}, de la caché" in linea for linea in dicho)


def test_la_copia_de_node_es_de_root_y_nadie_mas_la_escribe(
    tmp_path: Path, raiz: Path, programas: Path, runner: Path
) -> None:
    """Todo con sudo y sin conservar el dueño: Bash escribe en la caché (/opt)."""
    _pide(raiz, "26")
    _instala(raiz, _npm(tmp_path, instalacion=SOLO_NPM))
    destino = tmp_path / "root" / "node"
    origen = runner / "node" / "26.13.1" / "x64"
    assert (programas / "sudo.txt").read_text("utf-8").splitlines() == [
        f"install -d -m 755 {destino}",
        f"cp -R --preserve=mode,links {origen}/. {destino}",
        f"chmod -R go-w {destino}",
    ]
    for ruta in (destino, *destino.rglob("*")):
        assert ruta.is_symlink() or not ruta.stat().st_mode & 0o022, ruta


def test_el_node_de_la_sesion_esta_donde_lo_ve_el_instalador() -> None:
    """Dentro de /usr y de la carpeta de root de Menairos (T-06-D20 del H1)."""
    casa = Path(session_settings.ROOT_INSTALL)
    assert session_install.NODE_HOME.is_relative_to(casa)
    assert casa.is_relative_to("/usr")
    assert session_install.TOOL_CACHE_VARIABLE == "RUNNER_TOOL_CACHE"
    assert session_install.PATH_FILE_VARIABLE == "GITHUB_PATH"


@pytest.mark.parametrize("pedida", [None, "22", "22.23.5"])
def test_sin_node_version_o_con_el_que_ya_hay_no_se_toca_nada(
    tmp_path: Path, raiz: Path, programas: Path, runner: Path, pedida: str | None
) -> None:
    if pedida is not None:
        _pide(raiz, pedida)
    _instala(raiz, _npm(tmp_path, instalacion=SOLO_NPM))
    assert not (programas / "sudo.txt").exists()
    assert not (tmp_path / "github_path").exists()
    assert [ll["programa"] for ll in _llamadas(programas)] == ["npm"]


def _para(raiz: Path, programas: Path, plantilla_npm: stacks.Template) -> str:
    """El error, sin haber copiado nada ni lanzado npm con otro Node."""
    error = _falla(raiz, plantilla_npm)
    assert not (programas / "sudo.txt").exists()
    assert _llamadas(programas) == []
    return error


@pytest.mark.parametrize("pedida", ["25", "26.14", "26.1"])
def test_un_node_que_el_runner_no_guarda_para_y_dice_los_que_hay(
    tmp_path: Path, raiz: Path, programas: Path, runner: Path, pedida: str
) -> None:
    """Nunca se sigue con el 22: los tests de la sesión serían otros."""
    _pide(raiz, pedida)
    error = _para(raiz, programas, _npm(tmp_path, instalacion=SOLO_NPM))
    assert f".node-version pide Node {pedida}, el del PATH es 22.23.5" in error
    assert error.endswith("guarda 22.23.5, 24.22.3, 26.9.0, 26.13.1")


def test_una_version_a_medio_bajar_no_cuenta(
    tmp_path: Path, raiz: Path, programas: Path, runner: Path
) -> None:
    (runner / "node" / "26.13.1" / "x64.complete").unlink()
    (runner / "node" / "26.9.0" / "x64" / "bin" / "node").unlink()
    _pide(raiz, "26")
    error = _para(raiz, programas, _npm(tmp_path, instalacion=SOLO_NPM))
    assert error.endswith("guarda 22.23.5, 24.22.3")


@pytest.mark.parametrize("texto", ["", "lts/*", "26.x", ">=26", "26.1.2.3", "26\n24"])
def test_un_node_version_que_no_es_un_numero_para(
    tmp_path: Path, raiz: Path, programas: Path, runner: Path, texto: str
) -> None:
    _pide(raiz, texto)
    error = _para(raiz, programas, _npm(tmp_path, instalacion=SOLO_NPM))
    assert ".node-version tiene que ser un número de versión" in error
    assert "\n" not in error


def test_fuera_de_actions_no_se_copia_nada(
    tmp_path: Path,
    raiz: Path,
    programas: Path,
    runner: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS")
    _pide(raiz, "26")
    error = _para(raiz, programas, _npm(tmp_path, instalacion=SOLO_NPM))
    assert error.endswith(".node-version pide Node 26 y el del PATH es 22.23.5")


def test_sin_ningun_node_en_el_path_tambien_sale_de_la_cache(
    tmp_path: Path, raiz: Path, programas: Path, runner: Path
) -> None:
    (programas / "node").unlink()
    _pide(raiz, "26")
    _instala(raiz, _npm(tmp_path, instalacion=SOLO_NPM))
    assert (tmp_path / "github_path").exists()


# ── La red de la sesión no cambia (criterio 5) ──────────────────────────────


@pytest.mark.parametrize("papel", session_settings.ROLES)
def test_lo_que_se_instala_no_abre_la_red_de_la_sesion(
    tmp_path: Path, papel: str
) -> None:
    """Con npm y navegadores, los mismos ajustes que sin ellos: ni un dominio más."""
    web = _npm(tmp_path)
    assert web.install is not None and web.install.browsers
    sin = stacks.Template(**{**vars(web), "install": None})  # type: ignore[arg-type]
    base, python = stacks.load("base"), stacks.load("python-uv")
    con_todo = session_settings.build([base, python, web], Path("/p"), papel)
    assert con_todo == session_settings.build([base, python, sin], Path("/p"), papel)
    solo_python = session_settings.build([base, python], Path("/p"), papel)
    assert con_todo == solo_python
    assert "network" not in con_todo["sandbox"]
    reglas = " ".join(con_todo["permissions"]["allow"])
    for ajeno in ("npmjs", "playwright", "files.pythonhosted"):
        assert ajeno not in reglas


def test_el_registro_de_npm_no_vale_como_documentacion(
    tmp_path: Path, raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ni en el proyecto ni en una plantilla (P4): abriría la red de Bash hacia él."""
    _proyecto(raiz, "base", "python-uv")
    with (raiz / "menairos.toml").open("a", encoding="utf-8") as fichero:
        fichero.write(f'\n[sesion]\ndominios_documentacion = ["{REGISTRO}"]\n')
    salida = tmp_path / "ajustes.json"
    argv = ["sesion", "ajustes", "--raiz", str(raiz), "--salida", str(salida)]
    assert cli.main(argv) == 2
    assert f'"{REGISTRO}" no admitido aquí' in capsys.readouterr().err
    assert not salida.exists()

    manifiesto = f'dominios_documentacion = ["{REGISTRO}"]\n' + manifiesto_lenguaje("x")
    plantilla(tmp_path / "otras", "x", manifiesto, partes("x"))
    with pytest.raises(stacks.StackError, match="no admitido aquí"):
        stacks.load("x", (tmp_path / "otras",))
