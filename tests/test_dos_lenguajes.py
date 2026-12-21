"""Repos con dos lenguajes: base, python-uv y typescript-node (T-15 del H2).

- **Una sola dueña:** la regla de T-10 del H0 (extensión y, si ninguna, carpeta). Dos
  plantillas que reclaman un fichero en el mismo nivel, o ninguna, es un error que se
  dice: al componer, al leer ``scripts/stack/plantillas.txt`` y en la N1.
- **La N1 y la N3** se ejecutan con las partes de verdad y un ``uv`` y un ``npm`` falsos
  en un ``PATH`` cerrado: apuntan lo que se les pide y fallan en lo que diga el test.
- **Los permisos:** Claude Code mira deny, ask y allow en ese orden, así que la decisión
  del proyecto sobre una orden es la más estricta de las plantillas por separado.
- **``menairos entorno``:** la capa repo y las comprobaciones deliberadas, con el
  sistema falso (git de verdad; uv, npm y pre-commit del doble).
"""

import json
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from importlib.resources.abc import Traversable
from pathlib import Path

import pytest
import yaml
from ayuda_entorno import estados, git, paso, proyecto
from ayuda_stacks import (
    RAICES,
    configuracion,
    escribir,
    manifiesto_lenguaje,
    partes,
    plantilla,
)
from doble_sistema import FakeSystem, preparado
from test_stacks import _casa

from menairos import session_settings, stacks
from menairos.environment import Report, provocations, read_config, run_environment
from menairos.environment.core import Result, Step
from menairos.environment.deliberate import local_steps
from menairos.environment.repo import FIRST_COMMIT
from menairos.schemas import apply_defaults

PY, TS = "python-uv", "typescript-node"
DOS = ("base", PY, TS)
BASH = shutil.which("bash") or "/bin/bash"
LISTA = stacks.OWNERSHIP_FILE


def _config(*plantillas: str) -> dict[str, object]:
    return configuracion(*(plantillas or DOS))


def _pila(*plantillas: str) -> tuple[stacks.Template, ...]:
    return stacks.resolve(apply_defaults("menairos", _config(*plantillas)))


# ── La composición y las dueñas ─────────────────────────────────────────────


def test_las_tres_plantillas_se_componen_con_lo_de_las_dos() -> None:
    ficheros = stacks.compose(_config())
    traidos = {
        ruta.replace("{{paquete}}", "demo_proyecto")
        for nombre in DOS
        for ruta in stacks.load(nombre).files
    }
    assert set(ficheros) == traidos | set(stacks.GENERATED)
    assert ficheros[LISTA].text.splitlines()[3:] == [
        "python-uv .py .pyi src/ tests/",
        "typescript-node .ts .tsx .mts .cts .js .jsx .mjs .cjs web/",
    ]
    hooks = [
        hook["id"]
        for repo in yaml.safe_load(ficheros[".pre-commit-config.yaml"].text)["repos"]
        for hook in repo["hooks"]
    ]
    assert len(hooks) == 11
    assert hooks[-6:] == [
        "ruff-format",
        "ruff-check",
        "pyright",
        "biome-format",
        "biome-check",
        "tsc",
    ]
    agentes = ficheros["AGENTS.md"].text
    assert agentes.index("## Python (python-uv)") < agentes.index(
        "## TypeScript (typescript-node)"
    )
    ignorados = set(ficheros[".gitignore"].text.splitlines())
    for nombre in DOS:
        propias = stacks.load(nombre).files[".gitignore"].splitlines()
        assert {linea for linea in propias if linea.strip()} <= ignorados, nombre


def test_cada_fichero_con_duena_es_de_la_plantilla_que_lo_trae() -> None:
    contrato = stacks.contract(_config())
    con_duena: dict[str, str] = {}
    for ruta in stacks.compose(_config()):
        duena = contrato.owner(ruta)
        if duena is not None:
            con_duena[ruta] = duena.name
    assert con_duena == {
        "playwright.config.ts": TS,
        "src/demo_proyecto/__init__.py": PY,
        "tests/test_humo.py": PY,
        "vite.config.ts": TS,
        "web/.env.example": TS,
        "web/e2e/captura.ts": TS,
        "web/e2e/humo.spec.ts": TS,
        "web/index.html": TS,
        "web/src/main.ts": TS,
        "web/src/saludo.test.ts": TS,
        "web/src/saludo.ts": TS,
    }
    for ruta, duena in con_duena.items():
        traen = [
            nombre
            for nombre in (PY, TS)
            if ruta.replace("demo_proyecto", "{{paquete}}") in stacks.load(nombre).files
        ]
        assert traen == [duena], ruta


@pytest.mark.parametrize(
    ("ruta", "duena"),
    [
        ("web/x.py", PY),
        ("tests/x.ts", TS),
        ("src/x.tsx", TS),
        ("web/datos.json", TS),
        ("tests/datos.json", PY),
        ("package.json", None),
        ("pyproject.toml", None),
    ],
)
def test_la_extension_gana_a_la_carpeta_de_la_otra(
    ruta: str, duena: str | None
) -> None:
    """La regla de T-10: no es que la reclamen dos, la decide la extensión."""
    encontrada = stacks.contract(_config()).owner(ruta)
    assert (encontrada.name if encontrada else None) == duena


@pytest.fixture
def raices(tmp_path: Path) -> tuple[Traversable, ...]:
    """Las plantillas del paquete y otra que reclama lo de typescript-node."""
    carpeta = tmp_path / "plantillas"
    plantilla(
        carpeta,
        "ts-bis",
        manifiesto_lenguaje("ts-bis", extensiones='[".ts"]', carpetas='["otra/"]'),
        partes("ts-bis"),
    )
    plantilla(
        carpeta,
        "web-bis",
        manifiesto_lenguaje("web-bis", extensiones='[".wb"]', carpetas='["web/sub/"]'),
        partes("web-bis"),
    )
    plantilla(
        carpeta,
        "con-package",
        manifiesto_lenguaje("con-package", extensiones='[".cp"]', carpetas='["cp/"]'),
        {**partes("con-package"), "package.json.plantilla": "{}\n"},
    )
    return (stacks.PACKAGE_ROOT, carpeta)


@pytest.mark.parametrize(
    ("otra", "error"),
    [
        ("ts-bis", "la extensión «.ts» es de «typescript-node» y de «ts-bis»"),
        (
            "web-bis",
            "las carpetas «web/» de «typescript-node» y «web/sub/» de «web-bis» se "
            "solapan",
        ),
        (
            "con-package",
            "«package.json» lo traen «typescript-node» y «con-package», y ",
        ),
    ],
)
def test_lo_que_reclaman_dos_plantillas_es_un_error_que_lo_nombra(
    raices: tuple[Traversable, ...], otra: str, error: str
) -> None:
    with pytest.raises(stacks.StackError) as fallo:
        stacks.compose(_config(*DOS, otra), raices)
    assert any(p.startswith(error) for p in fallo.value.problems), fallo.value.problems


# ── La N1 y la N3, con un uv y un npm falsos ────────────────────────────────


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """El proyecto de las tres plantillas y un ``PATH`` con ``uv`` y ``npm`` falsos.

    Cada uno apunta lo que se le pide y sale con 1 si el primer argumento de lo que
    ejecuta está en ``falla.json`` (``pytest`` o ``ruff`` en uv; un script en npm).
    """
    return _repo(tmp_path, DOS)


def _repo(tmp_path: Path, pila: Sequence[str]) -> Path:
    raiz = tmp_path / "proyecto"
    raiz.mkdir()
    escribir(stacks.compose(_config(*pila)), raiz)
    programas = tmp_path / "bin"
    programas.mkdir()
    for nombre in ("dirname", "realpath"):
        (programas / nombre).symlink_to(shutil.which(nombre) or f"/usr/bin/{nombre}")
    (programas / "bash").symlink_to(BASH)
    (tmp_path / "falla.json").write_text("[]", encoding="utf-8")
    cabecera = (
        f"#!{sys.executable} -I\n"
        "import json, pathlib, sys\n"
        f"aqui = pathlib.Path({str(tmp_path)!r})\n"
        "falla = json.loads((aqui / 'falla.json').read_text())\n"
        "def apunta(programa, argumentos):\n"
        "    with (aqui / 'llamadas.jsonl').open('a') as f:\n"
        "        f.write(json.dumps([programa, *argumentos]) + '\\n')\n"
    )
    uv = programas / "uv"
    uv.write_text(
        cabecera + "assert sys.argv[1:3] == ['run', '--frozen'], sys.argv\n"
        "apunta('uv', sys.argv[3:])\n"
        "sys.exit(sys.argv[3] in falla)\n",
        encoding="utf-8",
    )
    npm = programas / "npm"
    npm.write_text(
        cabecera + "orden, *resto = sys.argv[1:]\n"
        "scripts = json.loads(pathlib.Path('package.json').read_text())['scripts']\n"
        "if orden == 'pkg':\n"
        "    print(json.dumps(scripts.get(resto[1].removeprefix('scripts.'), {})))\n"
        "    sys.exit(0)\n"
        "assert orden == 'run', orden\n"
        "apunta('npm', resto)\n"
        "sys.exit(resto[0] in falla)\n",
        encoding="utf-8",
    )
    uv.chmod(0o755)
    npm.chmod(0o755)
    return raiz


def _lanza(
    raiz: Path, script: str, *argumentos: str, falla: Sequence[str] = ()
) -> tuple[int, str, list[list[str]]]:
    """El código, la salida y lo que se pidió a ``uv`` y a ``npm``, en orden."""
    (raiz.parent / "falla.json").write_text(json.dumps(list(falla)), encoding="utf-8")
    registro = raiz.parent / "llamadas.jsonl"
    registro.unlink(missing_ok=True)
    hecho = subprocess.run(
        [raiz / "scripts" / f"{script}.sh", *argumentos],
        cwd=raiz,
        env={"PATH": str(raiz.parent / "bin"), "LANG": "C.UTF-8"},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    lineas = registro.read_text("utf-8").splitlines() if registro.exists() else []
    return (
        hecho.returncode,
        hecho.stdout + hecho.stderr,
        [json.loads(x) for x in lineas],
    )


def _resumen(salida: str, script: str) -> list[str]:
    final = salida.rsplit(f"Resumen {script.upper()}:\n", 1)[1]
    return [linea.strip() for linea in final.splitlines() if linea.startswith("  ")]


RUFF = [["uv", "ruff", "format", "--check", "."], ["uv", "ruff", "check", "."]]
PYRIGHT = [["uv", "pyright"]]
LINT_TIPOS = [["npm", "lint"], ["npm", "typecheck"]]
CINCO = [["npm", s] for s in ("lint", "typecheck", "test", "build", "test:e2e")]


@pytest.mark.parametrize(
    ("rutas", "pytest_", "vitest"),
    [
        (
            ["tests/test_humo.py", "web/src/saludo.test.ts"],
            ["tests/test_humo.py"],
            ["web/src/saludo.test.ts"],
        ),
        (["web/src/saludo.test.ts", "tests"], ["tests"], ["web/src/saludo.test.ts"]),
        (["tests/test_humo.py"], ["tests/test_humo.py"], None),
        (["web/src"], None, ["web/src"]),
        (["web/x.py", "tests/x.ts"], ["web/x.py"], ["tests/x.ts"]),
    ],
)
def test_la_n1_reparte_cada_ruta_a_su_plantilla(
    repo: Path, rutas: list[str], pytest_: list[str] | None, vitest: list[str] | None
) -> None:
    codigo, salida, llamadas = _lanza(repo, "n1", *rutas)
    assert codigo == 0, salida
    pytest_llamada = [["uv", "pytest", "-m", "not slow", *pytest_]] if pytest_ else []
    vitest_llamada = [["npm", "test", "--", *vitest]] if vitest else []
    assert llamadas == [*RUFF, *PYRIGHT, *pytest_llamada, *LINT_TIPOS, *vitest_llamada]
    assert _resumen(salida, "n1") == ["OK     python-uv", "OK     typescript-node"]


def test_una_ruta_de_ninguna_plantilla_es_un_error_que_la_nombra(repo: Path) -> None:
    codigo, salida, llamadas = _lanza(repo, "n1", "tests/test_humo.py", "docs/x.md")
    assert (codigo, llamadas) == (1, [])
    assert (
        f"N1 · la ruta «docs/x.md» no es de ninguna plantilla (ver {LISTA})" in salida
    )
    with pytest.raises(stacks.StackError, match="«docs/x.md» no es de ninguna"):
        stacks.contract(_config(), repo).split(["tests/test_humo.py", "docs/x.md"])


PY_LINEA = "python-uv .py .pyi src/ tests/"
TS_LINEA = "typescript-node .ts .tsx .mts .cts .js .jsx .mjs .cjs web/"


@pytest.mark.parametrize(
    ("lista", "ruta", "error"),
    [
        (
            [f"{PY_LINEA} .ts", TS_LINEA],
            "web/src/saludo.test.ts",
            "la extensión «.ts» es de «python-uv» y de «typescript-node»",
        ),
        (
            [PY_LINEA, f"{TS_LINEA} tests/unit/"],
            "tests/unit/datos.json",
            "las carpetas «tests/» de «python-uv» y «tests/unit/» de «typescript-node» "
            "se solapan",
        ),
        (
            [PY_LINEA, f"{TS_LINEA} tests/unit/"],
            "tests/unit",
            "las carpetas «tests/» de «python-uv» y «tests/unit/» de «typescript-node» "
            "se solapan",
        ),
        (
            [PY_LINEA, f"{TS_LINEA} src/"],
            "src/datos.json",
            "las carpetas «src/» de «python-uv» y «src/» de «typescript-node» se "
            "solapan",
        ),
    ],
)
def test_una_ruta_de_dos_plantillas_en_la_lista_es_un_error_que_la_nombra(
    repo: Path, lista: list[str], ruta: str, error: str
) -> None:
    """Con la lista editada a mano, la N1 no da la ruta a la primera."""
    (repo / LISTA).write_text("\n".join(lista) + "\n", encoding="utf-8")
    codigo, salida, llamadas = _lanza(repo, "n1", ruta)
    assert (codigo, llamadas) == (1, [])
    assert (
        f"N1 · la ruta «{ruta}» es de «python-uv» y de «typescript-node» a la vez "
        f"(ver {LISTA}): cada fichero tiene una sola dueña"
    ) in salida
    with pytest.raises(stacks.StackError) as fallo:
        stacks.contract(_config(), repo)
    assert fallo.value.problems == (f"«{LISTA}»: {error}",)


def test_con_carpetas_solapadas_una_ruta_de_una_sola_pasa(repo: Path) -> None:
    (repo / LISTA).write_text(f"{PY_LINEA}\n{TS_LINEA} tests/unit/\n", "utf-8")
    codigo, salida, llamadas = _lanza(repo, "n1", "tests/otra/datos.json")
    assert codigo == 0, salida
    assert ["uv", "pytest", "-m", "not slow", "tests/otra/datos.json"] in llamadas


@pytest.mark.parametrize("rutas", [[], ["tests/test_humo.py"]])
def test_una_plantilla_repetida_en_la_lista_es_un_error(
    repo: Path, rutas: list[str]
) -> None:
    (repo / LISTA).write_text(f"{PY_LINEA}\n{TS_LINEA}\npython-uv .pyx\n", "utf-8")
    codigo, salida, llamadas = _lanza(repo, "n1", *rutas)
    assert (codigo, llamadas) == (1, [])
    assert (
        f"N1 · {LISTA} repite la plantilla «python-uv»: cada una va en una sola línea"
    ) in salida
    with pytest.raises(stacks.StackError) as fallo:
        stacks.contract(_config(), repo)
    assert fallo.value.problems == (
        f"«{LISTA}» repite la plantilla «python-uv»: cada una va en una sola línea",
    )


@pytest.mark.parametrize(
    ("falla", "resumen"),
    [
        ([], ["OK     python-uv", "OK     typescript-node"]),
        (["pytest"], ["FALLO  python-uv", "OK     typescript-node"]),
        (["ruff"], ["FALLO  python-uv", "OK     typescript-node"]),
        (["build"], ["OK     python-uv", "FALLO  typescript-node"]),
        (["pytest", "test:e2e"], ["FALLO  python-uv", "FALLO  typescript-node"]),
    ],
)
def test_la_n3_ejecuta_las_dos_aunque_falle_una(
    repo: Path, falla: list[str], resumen: list[str]
) -> None:
    codigo, salida, llamadas = _lanza(repo, "n3", falla=falla)
    assert codigo == (1 if falla else 0), salida
    assert llamadas == [*RUFF, *PYRIGHT, ["uv", "pytest"], *CINCO]
    assert _resumen(salida, "n3") == resumen


@pytest.mark.parametrize("falla", [["lint"], []])
def test_con_typescript_primero_la_n3_sigue_tras_su_fallo(
    tmp_path: Path, falla: list[str]
) -> None:
    raiz = _repo(tmp_path, ("base", TS, PY))
    codigo, salida, llamadas = _lanza(raiz, "n3", falla=falla)
    assert codigo == (1 if falla else 0)
    assert llamadas == [*CINCO, *RUFF, *PYRIGHT, ["uv", "pytest"]]
    primera = "FALLO  typescript-node" if falla else "OK     typescript-node"
    assert _resumen(salida, "n3") == [primera, "OK     python-uv"]


# ── Los permisos ────────────────────────────────────────────────────────────

ESTRICTO = {None: 0, "allow": 1, "ask": 2, "deny": 3}
"""Sin regla, permitir, preguntar y denegar, de menos a más estricto."""

A_MANO = [
    "uv run pytest",
    'uv run --frozen pytest -m "not slow" tests',
    "uv run ruff check .",
    "uv sync --frozen",
    "uv run npx cowsay",
    "uv run npm publish",
    "uv run npm install a",
    "uv run --with cowsay cowsay",
    "npm run test",
    "npm run test -- web/src",
    "npm ci --ignore-scripts",
    "npm install",
    "npm i a",
    "npm publish",
    "npx cowsay",
    "pnpm install",
    "scripts/n1.sh tests",
    "scripts/n3.sh",
    "git status",
    "git push --force origin feat/x",
    "git push -u origin refs/heads/feat/x:refs/heads/feat/x",
    "git push -u origin refs/heads/main:refs/heads/main",
    "menairos cierre 3 --aprobar",
    "uv run menairos cierre 3 --aprobar",
]


def _ordenes() -> list[str]:
    """Las escritas a mano y una por regla de cada plantilla (cada ``*`` por ``a``)."""
    reglas = [
        regla
        for nombre in DOS
        for lista in ("deny", "ask", "allow")
        for regla in getattr(stacks.load(nombre), lista)
    ]
    hechas = [
        r.removeprefix("Bash(").removesuffix(")").replace("*", "a") for r in reglas
    ]
    return [*A_MANO, *dict.fromkeys(hechas)]


def _decide(permisos: Mapping[str, Sequence[str]], orden: str) -> str | None:
    """La primera lista que casa, en el orden de Claude Code: deny, ask y allow."""
    return next(
        (
            lista
            for lista in ("deny", "ask", "allow")
            if _casa(permisos.get(lista, ()), orden)
        ),
        None,
    )


def _de(plantilla_: stacks.Template) -> dict[str, tuple[str, ...]]:
    return {"deny": plantilla_.deny, "ask": plantilla_.ask, "allow": plantilla_.allow}


def _ajustes(*plantillas: str) -> dict[str, list[str]]:
    texto = stacks.compose(_config(*plantillas))[stacks.SETTINGS_FILE].text
    return json.loads(texto)["permissions"]


def test_los_permisos_son_los_de_las_tres_plantillas_sin_quitar_ni_anadir() -> None:
    permisos = _ajustes()
    for lista, cuantas in (("deny", 85), ("ask", 46), ("allow", 17)):
        reglas = permisos[lista]
        assert len(reglas) == len(set(reglas)) == cuantas, lista
        assert set(reglas) == {r for n in DOS for r in getattr(stacks.load(n), lista)}


@pytest.mark.parametrize("pila", [DOS, ("base", TS, PY)])
def test_la_decision_es_la_mas_estricta_de_las_plantillas(
    pila: tuple[str, ...],
) -> None:
    """Ninguna plantilla levanta lo que otra deniega o pregunta."""
    permisos = _ajustes(*pila)
    por_plantilla = [_de(stacks.load(nombre)) for nombre in pila]
    distintas: list[tuple[str, str | None, str | None]] = []
    for orden in _ordenes():
        sueltas = [_decide(p, orden) for p in por_plantilla]
        esperada = max(sueltas, key=ESTRICTO.__getitem__)
        if _decide(permisos, orden) != esperada:
            distintas.append((orden, _decide(permisos, orden), esperada))
    assert distintas == []


@pytest.mark.parametrize(
    ("orden", "python", "typescript", "proyecto_"),
    [
        ("uv run npx cowsay", "allow", "deny", "deny"),
        ("uv run npm publish", "allow", "deny", "deny"),
        ("uv run npm install a", "allow", "ask", "ask"),
        ("uv run pytest", "allow", None, "allow"),
        ("npm run test", None, "allow", "allow"),
    ],
)
def test_lo_que_python_permite_y_typescript_deniega_queda_denegado(
    orden: str, python: str | None, typescript: str | None, proyecto_: str
) -> None:
    """Los casos que hacen falsa la propiedad si se suman las listas al revés."""
    assert _decide(_de(stacks.load(PY)), orden) == python
    assert _decide(_de(stacks.load(TS)), orden) == typescript
    assert _decide(_ajustes(), orden) == proyecto_


def test_en_la_sesion_de_actions_nada_de_lo_que_una_deniega_o_pregunta_pasa(
    tmp_path: Path,
) -> None:
    pila = _pila()
    permisos = session_settings.build(pila, tmp_path)["permissions"]
    prohibidas = {r for t in pila for r in (*t.deny, *t.ask)}
    assert prohibidas <= set(permisos["deny"])
    assert not prohibidas & set(permisos["allow"])
    for orden in _ordenes():
        if any(_decide(_de(t), orden) in ("deny", "ask") for t in pila):
            assert _decide(permisos, orden) == "deny", orden
    assert _decide(permisos, "uv run pytest") == "allow"
    assert _decide(permisos, "npm run test -- web/src") == "allow"


# ── menairos entorno ────────────────────────────────────────────────────────


def _repo_entorno(sistema: FakeSystem, raiz: Path, comprobar: bool = False) -> Report:
    return run_environment(raiz, "repo", check_only=comprobar, system=sistema)


def _pasos_solo(tmp: Path, lenguaje: str) -> list[str]:
    """Los pasos de la capa repo con una sola plantilla de lenguaje.

    Sin el de plugins de terceros (T-13), que va siempre el último: quien llama
    lo espera aparte.
    """
    sistema = preparado(tmp / lenguaje)
    raiz = proyecto(sistema, plantillas=("base", lenguaje))
    pasos = [p.name for p in _repo_entorno(sistema, raiz).steps()]
    return [n for n in pasos if n != "plugins de terceros"]


def test_entorno_repo_prepara_los_dos_y_comprobar_sale_en_verde(tmp_path: Path) -> None:
    py, ts = (_pasos_solo(tmp_path, n) for n in (PY, TS))
    # Los comunes van una vez, donde los pone la primera; el primer commit, al final.
    pasos = [*dict.fromkeys([*py[:-1], *ts[:-1]]), py[-1]]
    # Si una plantilla dejara de preparar lo suyo, faltaría también en lo esperado.
    assert {"uv sync", "npm ci", "navegadores"} <= set(pasos)

    sistema = preparado(tmp_path)
    raiz = proyecto(sistema, plantillas=DOS)
    primera = _repo_entorno(sistema, raiz)
    # typescript-node recomienda plugins de terceros (T-13): su paso da avisos, en ok.
    assert [(p.name, p.state) for p in primera.steps()] == [
        *((n, "hecho") for n in pasos),
        ("plugins de terceros", "ok"),
    ], estados(primera)
    assert git(sistema, raiz, "log", "--format=%s").splitlines() == [FIRST_COMMIT]
    compuestos = stacks.compose(read_config(raiz))
    versionados = set(git(sistema, raiz, "ls-files").splitlines())
    assert versionados == {*compuestos, "uv.lock", "menairos.toml"}
    for ruta, fichero in compuestos.items():
        assert (raiz / ruta).read_bytes() == fichero.text.encode(), ruta
    # Tras el primer commit, los ejemplos son del proyecto y no cuentan (#175).
    ejemplos = sum(len(stacks.load(nombre).examples) for nombre in DOS)
    total = len(compuestos) - ejemplos
    for _ in range(2):
        informe = _repo_entorno(sistema, raiz, comprobar=True)
        assert [(p.name, p.state) for p in informe.steps()] == [
            (n, "ok") for n in (*pasos, "plugins de terceros")
        ], estados(informe)
        assert informe.ok
        plantillas = paso(informe, "repo", "plantillas")
        assert plantillas.detail == f"los {total} ficheros están y son iguales"


def _comprobaciones_falsas(
    sistema: FakeSystem, pila: Sequence[stacks.Template], npm_falla: bool = False
) -> None:
    """Preparar y provocar, con lo que dirían pre-commit y la N3 de verdad.

    Cada pre-commit solo contesta con el *runner* de su plantilla (las de base, con
    el de la primera): con otro, el doble no conoce la orden y el test falla.
    """
    sistema.install("npm")
    sistema.install("pre-commit")
    sistema.install("scripts/n3.sh")
    sistema.answer(["uv", "sync", "--frozen"])
    sistema.answer(
        ["npm", "ci", "--ignore-scripts"],
        code=1 if npm_falla else 0,
        err="npm error falta package-lock.json" if npm_falla else "",
    )
    corredores = [provocations.RUNNERS[t.name] for t in pila if t.kind == "lenguaje"]
    del_n3: list[tuple[stacks.Check, provocations.Fault]] = []
    for plantilla_ in pila:
        corredor = provocations.RUNNERS.get(plantilla_.name, corredores[0])
        for comprobacion in plantilla_.checks:
            if comprobacion.caught_by == "github":
                continue  # las remotas se leen de GitHub, no se provocan
            fallo = provocations.fault_for(plantilla_.name, comprobacion.name)
            assert fallo is not None
            if comprobacion.caught_by == "n3":
                del_n3.append((comprobacion, fallo))
            elif comprobacion.caught_by == "pre-commit":
                sistema.respond(
                    [*corredor.pre_commit, fallo.path],
                    _pre_commit(comprobacion, fallo),
                )

    def n3(cwd: Path | None) -> Result:
        assert cwd is not None
        for comprobacion, fallo in del_n3:
            ruta = cwd / fallo.path
            if ruta.is_file() and ruta.read_text("utf-8") == fallo.bad:
                return Result(1, f"{comprobacion.message}\n{fallo.evidence}\n")
        return Result(0, "Resumen N3:\n")

    sistema.respond(["scripts/n3.sh"], n3)


def _pre_commit(
    comprobacion: stacks.Check, fallo: provocations.Fault
) -> Callable[[Path | None], Result]:
    def lanzar(cwd: Path | None) -> Result:
        assert cwd is not None
        texto = (cwd / fallo.path).read_text("utf-8")
        malo = "ghp_" in texto if fallo.secret else texto == fallo.bad
        return (
            Result(1, f"- {comprobacion.message}\n") if malo else Result(0, "Passed\n")
        )

    return lanzar


def _comprobar(
    tmp_path: Path, pila_: Sequence[str], npm_falla: bool = False
) -> tuple[FakeSystem, list[Step], list[str]]:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema, plantillas=pila_)
    assert _repo_entorno(sistema, raiz).ok
    pila = _pila(*pila_)
    _comprobaciones_falsas(sistema, pila, npm_falla)
    temporal = tmp_path / "temporal"
    temporal.mkdir()
    sistema.calls.clear()
    pasos, sin_ejecutar = local_steps(raiz, sistema, pila, lambda _: None, temporal)
    return sistema, pasos, sin_ejecutar


def _llamadas_de(sistema: FakeSystem, *inicio: str) -> list[tuple[str, ...]]:
    return [argv for argv, _ in sistema.calls if argv[: len(inicio)] == inicio]


NOMBRES_PY_TS = [
    "clave-falsa",
    "formato (python-uv)",
    "tipos (python-uv)",
    "test-que-falla (python-uv)",
    "formato (typescript-node)",
    "lint",
    "tipos (typescript-node)",
    "test-que-falla (typescript-node)",
    "build",
    "e2e",
]


def test_las_comprobaciones_preparan_las_dos_y_cada_una_va_con_su_plantilla(
    tmp_path: Path,
) -> None:
    sistema, pasos, sin_ejecutar = _comprobar(tmp_path, DOS)
    assert sin_ejecutar == []
    assert [(p.name, p.state) for p in pasos] == [
        ("worktree", "ok"),
        *((nombre, "ok") for nombre in NOMBRES_PY_TS),
    ], [(p.name, p.state, p.detail) for p in pasos]
    preparaciones = [
        argv
        for argv, _ in sistema.calls
        if argv in (("uv", "sync", "--frozen"), ("npm", "ci", "--ignore-scripts"))
    ]
    assert preparaciones == [
        ("uv", "sync", "--frozen"),
        ("npm", "ci", "--ignore-scripts"),
    ]
    uv = {
        argv[-1]
        for argv in _llamadas_de(sistema, "uv", "run", "--frozen", "pre-commit")
    }
    solo = {argv[-1] for argv in _llamadas_de(sistema, "pre-commit", "run")}
    assert uv == {
        "comprobacion_clave_falsa.txt",
        "src/comprobacion_formato.py",
        "src/comprobacion_tipos.py",
    }
    assert solo == {
        "web/src/comprobacion-formato.ts",
        "web/src/comprobacion-lint.ts",
        "web/src/comprobacion-tipos.ts",
    }


def test_con_typescript_primero_la_clave_falsa_va_con_su_pre_commit(
    tmp_path: Path,
) -> None:
    sistema, pasos, _ = _comprobar(tmp_path, ("base", TS, PY))
    assert all(p.state == "ok" for p in pasos), [(p.name, p.detail) for p in pasos]
    assert ("pre-commit", "run", "--files", "comprobacion_clave_falsa.txt") in [
        argv for argv, _ in sistema.calls
    ]
    assert [
        argv
        for argv, _ in sistema.calls
        if argv in (("uv", "sync", "--frozen"), ("npm", "ci", "--ignore-scripts"))
    ] == [("npm", "ci", "--ignore-scripts"), ("uv", "sync", "--frozen")]


def test_si_una_preparacion_falla_no_se_provoca_nada(tmp_path: Path) -> None:
    sistema, pasos, sin_ejecutar = _comprobar(tmp_path, DOS, npm_falla=True)
    assert [(p.name, p.state) for p in pasos] == [("worktree", "error")]
    assert "npm ci --ignore-scripts falló en la copia" in pasos[0].detail
    assert sin_ejecutar == NOMBRES_PY_TS
    assert _llamadas_de(sistema, "pre-commit") == []
    assert _llamadas_de(sistema, "scripts/n3.sh") == []


def test_una_plantilla_de_lenguaje_sin_runner_es_un_error_que_la_nombra(
    tmp_path: Path,
) -> None:
    """Sus comprobaciones no van con el runner de otra, sin sus dependencias."""
    pila = stacks.resolve(
        apply_defaults("menairos", _config("base", PY, "juguete")), RAICES
    )
    sistema = preparado(tmp_path)
    pasos, sin_ejecutar = local_steps(tmp_path, sistema, pila, lambda _: None, tmp_path)
    assert [(p.name, p.state, p.detail) for p in pasos] == [
        ("worktree", "error", "no sé preparar «juguete»: falta su runner")
    ]
    assert sin_ejecutar
    assert sistema.calls == []


def test_una_plantilla_desconocida_repetida_en_la_lista_se_dice_una_vez(
    repo: Path,
) -> None:
    (repo / LISTA).write_text(f"{PY_LINEA}\n{TS_LINEA}\nrust .rs\nrust .rs\n", "utf-8")
    with pytest.raises(stacks.StackError) as fallo:
        stacks.contract(_config(), repo)
    assert fallo.value.problems == (
        f"«{LISTA}» nombra «rust», que no es una plantilla de lenguaje de "
        "stack.plantillas",
        f"«{LISTA}» repite la plantilla «rust»: cada una va en una sola línea",
    )
