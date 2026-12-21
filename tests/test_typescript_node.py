"""Tests de la plantilla typescript-node sin Node ni red (T-14 del H2).

Las partes de la N1 y la N3 se ejecutan con un ``npm`` falso y un ``PATH`` cerrado; lo
demás se mira en los ficheros compuestos. Lo que necesita Node de verdad está en
``test_typescript_node_real.py``, fuera de la N3 de Menairos.

Datos congelados, en ``tests/data/typescript_node/``:

- ``npm-ordenes-11.21.3.json``: cada orden de npm y todo lo que npm entiende por ella
  (sus alias y sus abreviaturas), sacado de su ``deref`` (``lib/utils/cmd-list.js``).
- ``ci-python-v3.1.1.yml``: el CI de un proyecto solo Python, compuesto con el código
  de esa etiqueta.
"""

import json
import re
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pytest
import yaml
from ayuda_stacks import RAIZ, configuracion, escribir
from test_stacks import _casa

from menairos import captures, session_install, stacks
from menairos.environment import local, provocations

NOMBRE = "typescript-node"
DATOS = RAIZ / "tests" / "data" / "typescript_node"
CINCO = ("lint", "typecheck", "test", "build", "test:e2e")
BASH = shutil.which("bash") or "/bin/bash"
TS = stacks.load(NOMBRE)


def _compuesto(*plantillas: str) -> dict[str, stacks.StackFile]:
    return stacks.compose(configuracion("base", *plantillas, nombre="Demo-Web"))


# ── La N1 y la N3 ───────────────────────────────────────────────────────────


@pytest.fixture
def proyecto(tmp_path: Path) -> Path:
    """El proyecto compuesto, con un ``npm`` falso como único programa de Node.

    Apunta cada ``npm run``, imprime lo que diga ``dice.json`` para su script y sale
    con 1 en los de ``falla.json``. Como el de verdad, un script que falta da error y
    uno vacío sale con 0.
    """
    raiz = tmp_path / "proyecto"
    raiz.mkdir()
    escribir(_compuesto(NOMBRE), raiz)
    programas = tmp_path / "bin"
    programas.mkdir()
    (programas / "dirname").symlink_to(shutil.which("dirname") or "/usr/bin/dirname")
    (programas / "bash").symlink_to(BASH)
    (programas / "realpath").symlink_to(shutil.which("realpath") or "/usr/bin/realpath")
    (tmp_path / "falla.json").write_text("[]", encoding="utf-8")
    (tmp_path / "dice.json").write_text("{}", encoding="utf-8")
    npm = programas / "npm"
    npm.write_text(
        f"#!{sys.executable} -I\n"
        "import json, pathlib, sys\n"
        f"aqui = pathlib.Path({str(tmp_path)!r})\n"
        "orden, *resto = sys.argv[1:]\n"
        "try:\n"
        "    datos = json.loads(pathlib.Path('package.json').read_text())\n"
        "    scripts = datos['scripts']\n"
        "except (OSError, ValueError):\n"
        "    sys.exit('npm error: no se puede leer package.json')\n"
        "if orden == 'pkg':\n"
        "    nombre = resto[1].removeprefix('scripts.')\n"
        "    print(json.dumps(scripts.get(nombre, {})))\n"
        "    sys.exit(0)\n"
        "assert orden == 'run', orden\n"
        "with (aqui / 'npm.jsonl').open('a') as f:\n"
        "    f.write(json.dumps(resto) + '\\n')\n"
        "if resto[0] not in scripts:\n"
        "    sys.exit('npm error Missing script')\n"
        "print(json.loads((aqui / 'dice.json').read_text()).get(resto[0], ''))\n"
        "sys.exit(resto[0] in json.loads((aqui / 'falla.json').read_text()))\n",
        encoding="utf-8",
    )
    npm.chmod(0o755)
    return raiz


def _lanza(
    raiz: Path, script: str, *argumentos: str
) -> tuple[int, list[str], list[list[str]]]:
    """El código, el resumen de la plantilla y los ``npm run`` que se lanzaron."""
    registro = raiz.parent / "npm.jsonl"
    registro.unlink(missing_ok=True)
    hecho = subprocess.run(
        [raiz / "scripts" / f"{script}.sh", *argumentos],
        cwd=raiz,
        env={"PATH": str(raiz.parent / "bin"), "LANG": "C.UTF-8"},
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    titulo = f"Resumen {script.upper()} ({NOMBRE}):\n"
    assert titulo in hecho.stdout, hecho.stdout + hecho.stderr
    resumen = [
        linea.strip()
        for linea in hecho.stdout.split(titulo)[1].split("\nResumen")[0].splitlines()
        if linea.startswith("  ")
    ]
    lineas = registro.read_text("utf-8").splitlines() if registro.exists() else []
    return hecho.returncode, resumen, [json.loads(linea) for linea in lineas]


def _scripts(raiz: Path, **cambios: object) -> None:
    ruta = raiz / "package.json"
    datos = json.loads(ruta.read_text("utf-8"))
    for nombre, valor in cambios.items():
        if valor is None:
            datos["scripts"].pop(nombre)
        else:
            datos["scripts"][nombre] = valor
    ruta.write_text(json.dumps(datos), encoding="utf-8")


def test_la_n3_ejecuta_los_cinco_scripts(proyecto: Path) -> None:
    codigo, resumen, lanzados = _lanza(proyecto, "n3")
    assert codigo == 0
    assert lanzados == [[script] for script in CINCO]
    assert resumen == [f"OK     npm run {script}" for script in CINCO]


def test_la_n1_ejecuta_lint_tipos_y_tests_sin_navegador(proyecto: Path) -> None:
    codigo, resumen, lanzados = _lanza(proyecto, "n1")
    assert codigo == 0
    assert lanzados == [["lint"], ["typecheck"], ["test"]]
    assert resumen == [f"OK     npm run {s}" for s in ("lint", "typecheck", "test")]


@pytest.mark.parametrize("script", CINCO)
def test_la_n3_falla_si_un_script_falla_y_lo_nombra(
    proyecto: Path, script: str
) -> None:
    """Los demás se ejecutan igual: el resumen dice todo lo que falla."""
    (proyecto.parent / "falla.json").write_text(json.dumps([script]), encoding="utf-8")
    codigo, resumen, lanzados = _lanza(proyecto, "n3")
    assert codigo == 1
    assert [ll[0] for ll in lanzados] == list(CINCO)
    assert [r for r in resumen if r.startswith("FALLO")] == [f"FALLO  npm run {script}"]


@pytest.mark.parametrize("script", CINCO)
@pytest.mark.parametrize("valor", [None, "", "  ", "\t\n", 7])
def test_la_n3_falla_si_un_script_falta_o_esta_vacio_y_lo_nombra(
    proyecto: Path, script: str, valor: object
) -> None:
    """npm sale con 0 con un script vacío: no basta con su código."""
    _scripts(proyecto, **{script: valor})
    codigo, resumen, lanzados = _lanza(proyecto, "n3")
    assert codigo == 1
    assert f"FALLO  npm run {script} (falta en package.json o está vacío)" in resumen
    assert [ll[0] for ll in lanzados] == [s for s in CINCO if s != script]


@pytest.mark.parametrize("texto", ['"a"', 'sh -c "x y"', "x", "a && b"])
def test_un_script_con_texto_no_se_da_por_vacio(proyecto: Path, texto: str) -> None:
    _scripts(proyecto, lint=texto)
    assert _lanza(proyecto, "n3")[0] == 0


@pytest.mark.parametrize("script", ["n1", "n3"])
@pytest.mark.parametrize("que", ["sin npm", "package.json roto"])
def test_sin_npm_o_sin_package_json_es_rojo_con_su_motivo(
    proyecto: Path, script: str, que: str
) -> None:
    if que == "sin npm":
        (proyecto.parent / "bin" / "npm").unlink()
    else:
        (proyecto / "package.json").write_text("{", encoding="utf-8")
    codigo, resumen, lanzados = _lanza(proyecto, script)
    assert (codigo, lanzados) == (1, [])
    assert resumen
    assert all(r.endswith("(npm no puede leer package.json)") for r in resumen)


@pytest.mark.parametrize(
    ("rutas", "tests"),
    [
        (["web/src/a.test.ts"], ["test", "--", "web/src/a.test.ts"]),
        (["web/src/a b.test.ts"], ["test", "--", "web/src/a b.test.ts"]),
        (["web/src", "web/e2e/x.spec.ts"], ["test", "--", "web/src"]),
        (["web/e2e2/a.test.ts"], ["test", "--", "web/e2e2/a.test.ts"]),
        (["web/e2e/x.spec.ts"], None),
        (["web/e2e", "web/e2e/"], None),
    ],
)
def test_la_n1_no_ejecuta_los_tests_de_navegador(
    proyecto: Path, rutas: list[str], tests: list[str] | None
) -> None:
    codigo, resumen, lanzados = _lanza(proyecto, "n1", *rutas)
    assert codigo == 0
    assert lanzados == [["lint"], ["typecheck"], *([tests] if tests else [])]
    if tests is None:
        assert resumen[-1].endswith("(solo rutas de navegador, que son de la N3)")


def test_la_n1_sin_rutas_propias_no_lanza_tests(proyecto: Path) -> None:
    hecho = subprocess.run(
        [proyecto / "scripts" / "stack" / NOMBRE / "n1.sh", "--sin-tests"],
        env={"PATH": str(proyecto.parent / "bin"), "LANG": "C.UTF-8"},
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert hecho.returncode == 0
    assert "--     npm run test (ninguna ruta de typescript-node)" in hecho.stdout


def test_las_ordenes_son_las_de_sus_partes() -> None:
    """Los scripts del contrato, en el manifiesto, en las partes y en package.json."""
    partes = {n: TS.files[f"scripts/stack/{NOMBRE}/{n}.sh"] for n in ("n1", "n3")}
    lanzan = {n: re.findall(r"^ *paso (\S+)", t, re.M) for n, t in partes.items()}
    assert lanzan == {"n1": ["lint", "typecheck", "test"], "n3": list(CINCO)}
    assert TS.orders == {
        "formato": "npm run format",
        "formato_fichero": "npm run format -- {fichero}",
        "lint": "npm run lint",
        "tipos": "npm run typecheck",
        "tests_area": "npm run test -- {rutas}",
    }
    scripts = json.loads(TS.files["package.json"])["scripts"]
    assert {*CINCO, "format"} <= set(scripts)


# ── test:e2e: el navegador, el tiempo y las capturas (T-16) ──────────────────

NAVEGADOR = "node_modules/.bin/playwright install chromium-headless-shell"
SIN_NAVEGADOR = (
    "Error: browserType.launch: Executable doesn't exist at /x/chrome-headless-shell\n"
    "    ║     npx playwright install    ║"
)


def _dice(proyecto: Path, **textos: str) -> None:
    (proyecto.parent / "dice.json").write_text(json.dumps(textos), encoding="utf-8")


def _salida_n3(proyecto: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [proyecto / "scripts" / "n3.sh"],
        cwd=proyecto,
        env={"PATH": str(proyecto.parent / "bin"), "LANG": "C.UTF-8"},
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


def test_sin_navegador_la_n3_es_roja_y_da_la_orden(proyecto: Path) -> None:
    _dice(proyecto, **{"test:e2e": SIN_NAVEGADOR})
    (proyecto.parent / "falla.json").write_text('["test:e2e"]', encoding="utf-8")
    codigo, resumen, lanzados = _lanza(proyecto, "n3")
    assert codigo == 1
    assert [ll[0] for ll in lanzados] == list(CINCO)
    assert resumen[-1] == f"FALLO  npm run test:e2e (falta el navegador: {NAVEGADOR})"
    salida = _salida_n3(proyecto).stdout
    assert f"Falta el navegador de Playwright. Instálalo con: {NAVEGADOR}" in salida
    assert "Executable doesn't exist" in salida  # lo de Playwright se ve igual


@pytest.mark.parametrize(
    ("texto", "falla"),
    [(SIN_NAVEGADOR, False), ("Error: un test que falla", True), ("", True)],
)
def test_solo_un_fallo_por_el_navegador_da_la_orden(
    proyecto: Path, texto: str, falla: bool
) -> None:
    _dice(proyecto, **{"test:e2e": texto})
    if falla:
        (proyecto.parent / "falla.json").write_text('["test:e2e"]', encoding="utf-8")
    resumen = _lanza(proyecto, "n3")[1]
    assert resumen[-1] == ("FALLO" if falla else "OK   ") + "  npm run test:e2e"


def _umbral(proyecto: Path, segundos: int) -> None:
    parte = proyecto / "scripts" / "stack" / NOMBRE / "n3.sh"
    texto = parte.read_text("utf-8")
    assert texto.count("\numbral_e2e=60\n") == 1
    parte.write_text(texto.replace("umbral_e2e=60", f"umbral_e2e={segundos}"), "utf-8")


def test_la_n3_avisa_sin_fallar_si_los_e2e_tardan(proyecto: Path) -> None:
    _umbral(proyecto, 0)
    codigo, resumen, _ = _lanza(proyecto, "n3")
    assert codigo == 0
    assert re.fullmatch(
        r"OK     npm run test:e2e \(aviso: \d+,\d s, más de 0 s\)", resumen[-1]
    )
    assert "los e2e son de humo, pocos flujos clave" in _salida_n3(proyecto).stdout


def test_un_e2e_que_falla_no_avisa_del_tiempo(proyecto: Path) -> None:
    _umbral(proyecto, 0)
    (proyecto.parent / "falla.json").write_text('["test:e2e"]', encoding="utf-8")
    assert _lanza(proyecto, "n3")[1][-1] == "FALLO  npm run test:e2e"


def test_por_debajo_del_umbral_no_avisa_y_dice_lo_que_tarda(proyecto: Path) -> None:
    assert _lanza(proyecto, "n3")[1][-1] == "OK     npm run test:e2e"
    assert re.search(
        r"N3 · npm run test:e2e tardó \d+,\d s", _salida_n3(proyecto).stdout
    )


def test_sin_reloj_de_bash_5_la_n3_sigue_sin_medir_ni_avisar(proyecto: Path) -> None:
    """Un bash 4 no tiene ``EPOCHREALTIME``: con ``set -u`` no puede tumbar la N3."""
    _umbral(proyecto, 0)
    parte = proyecto / "scripts" / "stack" / NOMBRE / "n3.sh"
    texto = parte.read_text("utf-8")
    parte.write_text(
        texto.replace("\numbral_e2e=0\n", "\numbral_e2e=0\nunset EPOCHREALTIME\n"),
        "utf-8",
    )
    codigo, resumen, _ = _lanza(proyecto, "n3")
    assert codigo == 0
    assert resumen[-1] == "OK     npm run test:e2e"
    assert "tardó" not in _salida_n3(proyecto).stdout


def test_el_umbral_es_un_minuto() -> None:
    assert "\numbral_e2e=60\n" in TS.files[f"scripts/stack/{NOMBRE}/n3.sh"]


def test_la_orden_del_navegador_es_la_del_manifiesto() -> None:
    assert TS.install is not None
    assert TS.install.browsers == ("chromium-headless-shell",)
    parte = TS.files[f"scripts/stack/{NOMBRE}/n3.sh"]
    navegador = TS.install.browsers[0]
    assert f'navegador="node_modules/.bin/playwright install {navegador}"' in parte
    assert NAVEGADOR in TS.files["AGENTS.md"]


def test_ni_la_n1_ni_la_n2_lanzan_los_e2e() -> None:
    """La N2 de base solo llama a la N1, y la N1 de la plantilla no lanza test:e2e."""
    n2 = stacks.load("base").files["scripts/n2.sh"]
    llama = set(re.findall(r"scripts/\S+\.sh", n2)) - {"scripts/n2.sh"}
    assert llama == {"scripts/n1.sh"}
    assert "paso test:e2e" not in TS.files[f"scripts/stack/{NOMBRE}/n1.sh"]


def test_la_captura_usa_el_mismo_nombre_que_la_cli() -> None:
    captura = TS.files["web/e2e/captura.ts"]
    patron = re.search(r"const NOMBRE = /\^(.+)\$/;", captura)
    assert patron is not None
    assert patron.group(1) + r"\.png" == captures.NAME.pattern
    assert f"process.env.{captures.VARIABLE}" in captura
    assert 'await captura(page, "inicio")' in TS.files["web/e2e/humo.spec.ts"]


def test_el_navegador_de_los_tests_solo_llega_al_servidor_local() -> None:
    config = TS.files["playwright.config.ts"]
    assert 'const url = "http://127.0.0.1:4173";' in config
    proxy = 'proxy: { server: "http://127.0.0.1:9", bypass: new URL(url).host }'
    assert proxy in config


# ── El bloqueo y las versiones ──────────────────────────────────────────────


def _bloqueo() -> dict[str, Any]:
    return json.loads(_compuesto(NOMBRE)["package-lock.json"].text)


def test_el_bloqueo_de_la_plantilla_se_puede_instalar() -> None:
    """La comprobación de T-12: del registro declarado y con su huella sha512."""
    assert TS.install is not None
    [registro] = TS.install.registries
    paquetes = _bloqueo()["packages"]
    assert session_install.lock_problems(paquetes, registro) == []
    assert session_install.PLAYWRIGHT in paquetes
    assert len(paquetes) > 50


def test_un_paquete_sin_huella_no_pasa() -> None:
    paquetes = _bloqueo()["packages"]
    del paquetes["node_modules/vite"]["integrity"]
    assert session_install.lock_problems(paquetes, "registry.npmjs.org") != []


def test_package_json_casa_con_su_bloqueo_y_fija_versiones_exactas() -> None:
    """``npm ci`` falla si no casan; y sin ``^`` ni ``~``, las del ADR 0036."""
    manifiesto = json.loads(_compuesto(NOMBRE)["package.json"].text)
    bloqueo = _bloqueo()
    raiz = bloqueo["packages"][""]
    for clave in ("name", "version", "engines", "devDependencies"):
        assert raiz[clave] == manifiesto[clave], clave
    assert raiz["name"] == bloqueo["name"]
    assert manifiesto["private"] is True
    for nombre, version in manifiesto["devDependencies"].items():
        assert re.fullmatch(r"\d+\.\d+\.\d+", version), nombre
        instalado = bloqueo["packages"][f"node_modules/{nombre}"]["version"]
        assert instalado == version


def test_los_scripts_de_los_paquetes_van_desactivados() -> None:
    ajustes = TS.files[".npmrc"].splitlines()
    assert "ignore-scripts=true" in ajustes
    assert "save-exact=true" in ajustes
    assert "min-release-age=7" in ajustes
    assert "npm ci --ignore-scripts" in TS.files["AGENTS.md"]


SECRETOS = (
    ".env",
    ".env.local",
    ".envrc",
    "web/.env",
    "web/.env.local",
    "web/.env.production",
    "web/.env.production.local",
    "web/.env.development",
    "web/ajustes.local",
)
"""Los ficheros de secretos locales: Vite lee los de ``web/`` (T-17)."""


@pytest.mark.parametrize("pila", [(NOMBRE,), ("python-uv", NOMBRE)])
def test_git_ignora_los_secretos_locales_y_no_el_ejemplo(
    tmp_path: Path, pila: tuple[str, ...]
) -> None:
    """Con git de verdad, sobre el ``.gitignore`` compuesto (base y las de lenguaje)."""
    (tmp_path / ".gitignore").write_text(_compuesto(*pila)[".gitignore"].text, "utf-8")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)

    def ignorado(ruta: str) -> bool:
        orden = ["git", "-C", str(tmp_path), "check-ignore", "-q", "--no-index", ruta]
        return subprocess.run(orden, check=False).returncode == 0

    assert {r: ignorado(r) for r in SECRETOS} == dict.fromkeys(SECRETOS, True)
    assert not ignorado("web/.env.example")


def test_el_ejemplo_de_variables_no_lleva_valores() -> None:
    lineas = [
        linea
        for linea in TS.files["web/.env.example"].splitlines()
        if linea.strip() and not linea.startswith("#")
    ]
    assert lineas
    assert all(re.fullmatch(r"[A-Z][A-Z0-9_]*=", linea) for linea in lineas)
    assert "web/.env.example" in TS.files["AGENTS.md"]


@pytest.mark.slow
@pytest.mark.parametrize(
    ("fichero", "texto"),
    [
        ("web/src/main.ts", 'export const clave = "{clave}";\n'),
        ("web/.env.example", "VITE_CLAVE={clave}\n"),
    ],
)
def test_gitleaks_detecta_una_clave_falsa_en_el_front(
    tmp_path: Path, fichero: str, texto: str
) -> None:
    """Con el gitleaks de verdad y la orden del hook de pre-commit (sobre lo preparado).

    El ``.env.example`` es el único de ``web/`` con variables que git no ignora: el
    sitio donde un descuido sube una clave.
    """
    from menairos import spec_secrets
    from menairos.environment.core import RealSystem

    gitleaks = spec_secrets.find_gitleaks(RealSystem())
    if gitleaks is None:
        pytest.skip("no hay gitleaks en el PATH ni en la caché de pre-commit")
    clave = provocations.fake_key()
    escribir(_compuesto(NOMBRE), tmp_path)
    (tmp_path / fichero).write_text(texto.format(clave=clave), encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    orden = [gitleaks, "git", "--pre-commit", "--redact", "--staged", "--no-banner"]
    orden += ["--report-format", "json", "--report-path", "-", str(tmp_path)]
    hecho = subprocess.run(orden, capture_output=True, text=True, check=False)
    assert hecho.returncode == 1, hecho.stderr
    hallazgos = json.loads(hecho.stdout)
    assert [(h["RuleID"], h["File"]) for h in hallazgos] == [("github-pat", fichero)]
    assert clave not in hecho.stdout


def test_node_es_la_misma_en_todas_partes() -> None:
    """Solo «26»: una versión exacta pararía la sesión si el runner no la guarda."""
    pedida = TS.files[".node-version"].strip()
    assert pedida == TS.tools["node"] == "26"
    motores = json.loads(TS.files["package.json"])["engines"]
    assert motores == {"node": ">=26 <27"}


def test_pre_commit_es_la_que_usa_menairos() -> None:
    """Decisión de Pedro (P2): versión fija, la del ``uv.lock`` de este repo."""
    bloqueo = tomllib.loads((RAIZ / "uv.lock").read_text("utf-8"))
    [version] = [p["version"] for p in bloqueo["package"] if p["name"] == "pre-commit"]
    assert TS.tools["pre-commit"] == version
    assert f"uv tool install pre-commit=={version}" == local.PRE_COMMIT_INSTALL


# ── Los permisos ────────────────────────────────────────────────────────────

NPM: dict[str, list[str]] = json.loads(
    (DATOS / "npm-ordenes-11.21.3.json").read_text("utf-8")
)
PROHIBIDAS = (
    *("publish", "stage", "dist-tag", "unpublish", "deprecate"),  # publicar y borrar
    *("exec", "init", "link"),  # ejecutar o traer lo que no está en el bloqueo
)
CAMBIAN_EL_BLOQUEO = (
    *("install", "install-test", "update"),
    *("uninstall", "dedupe", "shrinkwrap"),
)
OTROS_PROGRAMAS = ("npx", "pnpx", "bunx", "pnpm", "yarn", "bun", "corepack")
FORMAS = (
    "npm {} a",
    "npm --silent {} a",
    "npm -w web {} a",
    "uv run npm {} a",
    "uv run --frozen npm --silent {} a",
)


def _formas(ordenes: Iterable[str]) -> list[str]:
    return [
        forma.format(escrita)
        for orden in ordenes
        for escrita in NPM[orden]
        for forma in FORMAS
    ]


def test_publicar_borrar_y_ejecutar_sin_fijar_esta_denegado() -> None:
    """Con todas las abreviaturas y alias de npm: ``npm pu`` es ``publish``."""
    todas = _formas(PROHIBIDAS)
    assert len(todas) == 210
    assert {"npm cr a", "npm ln a", "uv run npm pu a", "npm distTag a"} <= set(todas)
    assert [orden for orden in todas if not _casa(TS.deny, orden)] == []


@pytest.mark.parametrize("programa", OTROS_PROGRAMAS)
@pytest.mark.parametrize("forma", ["{}", "{} dlx a", "uv run --frozen {} dlx a"])
def test_los_otros_gestores_estan_denegados(programa: str, forma: str) -> None:
    assert _casa(TS.deny, forma.format(programa))


def test_cambiar_las_dependencias_pregunta() -> None:
    """Decisión de Pedro (P3). ``ask`` gana a ``allow``, también a ``uv run``."""
    todas = _formas(CAMBIAN_EL_BLOQUEO)
    assert len(todas) == 325
    assert [orden for orden in todas if not _casa(TS.ask, orden)] == []
    for orden in ("audit fix --force", "audit --omit=dev fix", "audi fix"):
        for forma in FORMAS:
            assert _casa(TS.ask, forma.format(orden)), orden


@pytest.mark.parametrize(
    ("orden", "permitida"),
    [
        ("npm run lint", True),
        ("npm run test:e2e", True),
        ("npm run test -- web/src/publish.test.ts", True),
        ("npm ci --ignore-scripts", True),
        ("npm ci", False),
        ("npm ci --ignore-scripts=false", False),
        ("npm ls", False),
        ("npm audit", False),
        ('git commit -m "feat: npm puede publicar con npx"', False),
        ('git commit -m "docs: npm exige npm install"', False),
        ("uv run --frozen pytest tests/test_x.py", False),
    ],
)
def test_lo_demas_ni_se_deniega_ni_pregunta(orden: str, permitida: bool) -> None:
    assert not _casa(TS.deny, orden)
    assert not _casa(TS.ask, orden)
    assert _casa(TS.allow, orden) is permitida


def test_ninguna_otra_orden_de_npm_se_deniega_de_mas() -> None:
    otras = [f"npm {e} a" for o, es in NPM.items() if o not in PROHIBIDAS for e in es]
    assert [orden for orden in otras if _casa(TS.deny, orden)] == []


# Lo que publica, borra o ejecuta paquetes sin fijar, en el mundo de cada plantilla.
REGLA: dict[str, list[str]] = {
    NOMBRE: [*_formas(PROHIBIDAS), *(f"{p} a" for p in OTROS_PROGRAMAS)],
    "python-uv": ["uv publish", "uvx ruff", "uv tool run ruff", "uv tool install ruff"],
}
EXCEPCIONES: dict[str, list[str]] = {
    # «uv run» está permitido y lanza cualquier programa (T-12-D3): un proyecto solo
    # Python no cambia en el H2. El anexo de T-14 lleva el texto de su issue.
    "python-uv": ["uv run --with cowsay cowsay", "uv run twine upload dist/*"],
}


def test_todas_las_plantillas_siguen_la_misma_regla() -> None:
    """Nada de eso está permitido en ninguna; en la de npm está además denegado."""
    lenguajes = {n for n in stacks.available() if stacks.load(n).kind == "lenguaje"}
    assert set(REGLA) == lenguajes
    for nombre, ordenes in REGLA.items():
        plantilla = stacks.load(nombre)
        assert [o for o in ordenes if _casa(plantilla.allow, o)] == [], nombre
    for nombre, ordenes in EXCEPCIONES.items():
        plantilla = stacks.load(nombre)
        assert all(_casa(plantilla.allow, o) for o in ordenes), (
            f"{nombre}: la excepción ya no hace falta"
        )


@pytest.mark.parametrize("pila", [(NOMBRE,), ("python-uv", NOMBRE)])
def test_al_componer_no_se_pierde_ninguna_denegacion(pila: tuple[str, ...]) -> None:
    ajustes = json.loads(_compuesto(*pila)[stacks.SETTINGS_FILE].text)["permissions"]
    assert {*stacks.load("base").deny, *TS.deny} <= set(ajustes["deny"])
    assert {*stacks.load("base").ask, *TS.ask} <= set(ajustes["ask"])


# ── El CI ───────────────────────────────────────────────────────────────────

NODE_EN_EL_CI = [
    "Setup Node",
    "Install dependencies",
    "Install the browser of the end-to-end tests",
]


def _pasos(*plantillas: str) -> list[dict[str, Any]]:
    flujo = yaml.safe_load(_compuesto(*plantillas)[stacks.CI_FILE].text)
    assert set(flujo["jobs"]) == {"ci"}
    return flujo["jobs"]["ci"]["steps"]


EJEMPLOS = (
    "web/.env.example",
    "web/e2e/humo.spec.ts",
    "web/index.html",
    "web/src/main.ts",
    "web/src/saludo.test.ts",
    "web/src/saludo.ts",
)


@pytest.mark.parametrize("pila", [(NOMBRE,), ("python-uv", NOMBRE)])
def test_los_ejemplos_y_el_bloqueo_de_typescript(pila: tuple[str, ...]) -> None:
    """Solo el código de web/ es de ejemplo; la configuración es contrato (#175)."""
    compuesto = _compuesto(*pila)
    ejemplos = tuple(r for r, f in compuesto.items() if f.example_of)
    assert ejemplos == EJEMPLOS
    assert {compuesto[r].example_of for r in ejemplos} == {NOMBRE}
    bloqueos = {r: f.lock_for for r, f in compuesto.items() if f.lock_for}
    assert bloqueos == {"package-lock.json": "package.json"}


def test_un_proyecto_solo_python_no_tiene_ejemplos_ni_bloqueos() -> None:
    compuesto = _compuesto("python-uv")
    assert len(compuesto) == 23
    assert not any(f.example_of or f.lock_for for f in compuesto.values())


def test_el_ci_de_un_proyecto_solo_python_no_cambia() -> None:
    congelado = (DATOS / "ci-python-v3.1.1.yml").read_text("utf-8")
    assert _compuesto("python-uv")[stacks.CI_FILE].text == congelado


@pytest.mark.parametrize(
    ("pila", "nombres"),
    [
        ((NOMBRE,), ["Checkout", *NODE_EN_EL_CI, "N3"]),
        (
            ("python-uv", NOMBRE),
            ["Checkout", "Setup uv", "Sync dependencies", *NODE_EN_EL_CI, "N3"],
        ),
    ],
)
def test_el_ci_con_typescript(pila: tuple[str, ...], nombres: list[str]) -> None:
    pasos = _pasos(*pila)
    assert [p["name"] for p in pasos] == nombres
    node, dependencias, navegador = [p for p in pasos if p["name"] in NODE_EN_EL_CI]
    assert re.fullmatch(r"actions/setup-node@[0-9a-f]{40}", node["uses"])
    assert node["with"] == {"node-version-file": ".node-version", "cache": "npm"}
    assert dependencias["run"] == "npm ci --ignore-scripts"
    assert navegador["run"] == (
        "node_modules/.bin/playwright install chromium-headless-shell"
    )
    assert TS.install is not None
    assert navegador["run"].split()[2:] == list(TS.install.browsers)


# ── La propiedad y las comprobaciones deliberadas ───────────────────────────


@pytest.mark.parametrize(
    ("ruta", "duena"),
    [
        ("web/src/main.ts", NOMBRE),
        ("web/index.html", NOMBRE),
        ("web/src/estilo.css", NOMBRE),
        ("vite.config.ts", NOMBRE),
        ("src/paquete/a.py", "python-uv"),
        ("tests/data/x.json", "python-uv"),
        ("tests/data/pagina.html", "python-uv"),
        ("package.json", None),
        ("docs/x.md", None),
    ],
)
def test_cada_fichero_tiene_una_sola_duena(ruta: str, duena: str | None) -> None:
    contrato = stacks.contract(configuracion("base", "python-uv", NOMBRE))
    owner = contrato.owner(ruta)
    assert (owner.name if owner else None) == duena


def test_cada_provocacion_cae_en_lo_que_mira_su_herramienta() -> None:
    biome = json.loads(TS.files["biome.json"])["files"]["includes"]
    assert "web/**" in biome
    assert "web" in json.loads(TS.files["tsconfig.json"])["include"]
    assert 'include: ["src/**/*.test.{ts,tsx}"]' in TS.files["vite.config.ts"]
    assert 'testDir: "web/e2e"' in TS.files["playwright.config.ts"]
    donde = {
        "formato": r"web/src/[\w-]+\.ts",
        "lint": r"web/src/[\w-]+\.ts",
        "tipos": r"web/src/[\w-]+\.ts",
        "test-que-falla": r"web/src/[\w-]+\.test\.ts",
        "build": r"vite\.config\.js",
        "e2e": r"web/e2e/[\w-]+\.spec\.ts",
    }
    assert {c.name for c in TS.checks} == set(donde)
    for comprobacion in TS.checks:
        fallo = provocations.fault_for(NOMBRE, comprobacion.name)
        assert fallo is not None
        assert re.fullmatch(donde[comprobacion.name], fallo.path), comprobacion.name
        if comprobacion.caught_by == "n3":
            # La N3 no tiene control: la salida tiene que llevar algo del fallo.
            assert fallo.evidence, comprobacion.name


def test_la_prueba_del_e2e_no_sale_en_el_codigo_que_ensena_el_fallo() -> None:
    """Sin navegador, Playwright imprime el test entero: eso no vale como señal."""
    fallo = provocations.fault_for(NOMBRE, "e2e")
    assert fallo is not None and fallo.evidence is not None
    assert fallo.evidence not in fallo.bad
    assert "page.goto" in fallo.bad


# ── Nada de esto necesita Node ──────────────────────────────────────────────


def test_las_pruebas_con_node_van_marcadas() -> None:
    """Sin la marca, la N3 de Menairos pediría Node y la red (criterio 7)."""
    reales = (RAIZ / "tests" / "test_typescript_node_real.py").read_text("utf-8")
    assert re.search(r"^pytestmark = \[pytest\.mark\.node, ", reales, re.M)
    assert "MENAIROS_PRUEBAS_NODE=1 uv run pytest -m node" in reales
