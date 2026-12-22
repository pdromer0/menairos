"""Escenarios de un proyecto solo Python: la copia congelada de ``politica`` (T-17).

Un proyecto sin plantilla web tiene que dar lo mismo que en la v3.1.1. Cada escenario
es un ``Proyecto`` de ``ayuda_politica`` con su configuración, sus tareas y un commit
propio en la rama del PR; :func:`decidir` da lo que decide ``politica`` sin los SHA,
que cambian en cada ejecución. ``tests/data/politica_v311/decisiones.json`` lo guardó
el código de la etiqueta v3.1.1 (``congelar.py``, en esa carpeta), y
``test_politica_v311.py`` lo compara con el de hoy. Por eso este módulo solo usa lo que
ya había en la v3.1.1. Los escenarios ``enlace:`` (#182) se congelaron después, con el
mismo código de la v3.1.1: ahí registran el fallo; los de ``_enlaces_188`` (#188) se
congelaron igual. Datos sintéticos.
"""

import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ayuda_politica import LOCK, PRE_COMMIT, PYPROJECT, TOML, Proyecto
from ayuda_publicar import CUERPO_SEGUIMIENTO, TAREAS
from ayuda_stacks import git
from doble_github import FakeGitHub

CRITICA = 'titulo: "Publicador"\n    critica: true\n    motivo_critica: "Decide algo"'
NUEVO_PAQUETE = LOCK + (
    '\n[[package]]\nname = "Requests_Extra"\nversion = "1.0.0"\n'
    'source = { registry = "https://pypi.org/simple" }\n'
)
PAQUETE_NPM = (
    '{\n  "name": "web",\n  "scripts": {"test": "vitest run"},\n'
    '  "devDependencies": {"vitest": "5.1.2"}\n}\n'
)
BLOQUEO_NPM = (
    '{\n  "lockfileVersion": 3,\n  "packages": {\n    "": {"name": "web"},\n'
    '    "node_modules/malo": {"version": "1.0.0", '
    '"resolved": "https://otro.example/malo-1.0.0.tgz"}\n  }\n}\n'
)


def _autonomia(texto: str) -> str:
    return TOML + f"\n[autonomia]\n{texto}\n"


def _stack(*plantillas: str) -> str:
    lista = ", ".join(f'"{p}"' for p in plantillas)
    return TOML.replace('["base", "python-uv"]', f"[{lista}]")


@dataclass(frozen=True)
class Escenario:
    """Un PR de un proyecto, con lo que cambia su rama."""

    nombre: str
    ficheros: dict[str, str | None] = field(default_factory=dict[str, str | None])
    toml: str = TOML
    tareas: str = TAREAS
    rama: str | None = None
    cuerpo: str | None = None
    seguimiento: bool = False
    renombra: tuple[str, str] | None = None
    aprobado: bool = False
    enlaces: dict[str, str] = field(default_factory=dict[str, str])
    """Ficheros que pasan a ser un enlace simbólico a su destino, en el mismo commit."""
    enlaces_main: dict[str, str] = field(default_factory=dict[str, str])
    """Enlaces que ya están en ``main`` (#188); ``base`` trae sus destinos."""
    base: dict[str, str] = field(default_factory=dict[str, str])
    """Ficheros que ``main`` ya tiene cuando se abre la rama (con ``enlaces_main``)."""


def _escenarios() -> list[Escenario]:
    critica = TAREAS.replace('titulo: "Publicador"', CRITICA)
    todo_fuera = _autonomia(
        "criticas_pasan_por_pedro = false\n"
        "dependencias_nuevas_pasan_por_pedro = false\nrutas_protegidas = []"
    )
    lista: list[Escenario] = [
        Escenario("sin-motivos"),
        Escenario("critica", tareas=critica),
        Escenario(
            "critica-sin-pedro",
            tareas=critica,
            toml=_autonomia("criticas_pasan_por_pedro = false"),
        ),
        Escenario("critica-de-la-rama", {"docs/specs/hito-1.tareas.yaml": critica}),
        Escenario("renombrado", renombra=("AGENTS.md", "docs/reglas.md")),
        Escenario(
            "rutas-de-main",
            {
                "menairos.toml": _autonomia("rutas_protegidas = []"),
                ".claude/a.json": "{}\n",
            },
        ),
        Escenario(
            "sin-rutas",
            {".github/workflows/ci.yml": "x\n"},
            toml=_autonomia("rutas_protegidas = []"),
        ),
        Escenario("cierre", rama="chore/h1-cierre", seguimiento=True, toml=todo_fuera),
        Escenario(
            "cierre-aprobado", rama="chore/h1-cierre", seguimiento=True, aprobado=True
        ),
        Escenario("casi-cierre", rama="chore/h01-cierre", seguimiento=True),
        Escenario("sin-closes", cuerpo="Sin la línea.\n"),
        Escenario("dos-closes", cuerpo="## Closes #1\n\n## Closes #1\n"),
        Escenario("sin-identidad-aprobado", cuerpo="Sin la línea.\n", aprobado=True),
        Escenario(
            "varios-motivos",
            {"uv.lock": NUEVO_PAQUETE, "AGENTS.md": "otras\n"},
            tareas=critica,
        ),
        Escenario(
            "dependencias-sin-pedro",
            {"uv.lock": NUEVO_PAQUETE},
            toml=_autonomia("dependencias_nuevas_pasan_por_pedro = false"),
        ),
        Escenario("sin-lector", toml=_stack("base", "rust-cargo")),
        Escenario("solo-base-uv-lock", {"uv.lock": NUEVO_PAQUETE}, toml=_stack("base")),
        Escenario(
            "solo-base-pre-commit",
            {
                ".pre-commit-config.yaml": PRE_COMMIT + "  - repo: https://e/h\n"
                "    rev: v1\n    hooks: []\n"
            },
            toml=_stack("base"),
        ),
    ]
    for fichero in (
        ".github/workflows/ci.yml",
        ".claude/settings.json",
        "AGENTS.md",
        "menairos.toml",
        ".Claude/settings.json",
        "agents.md",
        "x/.github/workflows/a.yml",
        ".claudex/a.json",
        "docs/AGENTS.md",
        "AGENTS.mdx",
    ):
        lista.append(Escenario(f"ruta:{fichero}", {fichero: "cambiado\n"}))
    for regla, fichero in (
        ("./.claude/", ".claude/a.json"),
        (".github/workflows/*.yml", ".github/workflows/x.yml"),
        (".github/workflows/*.yml", ".github/workflows/x.yaml"),
        ("/", "b.txt"),
        ("paquetes/*/secretos", "paquetes/a/secretos/k.txt"),
        ("**/pyproject.toml", "pyproject.toml"),
        ("**/pyproject.toml", "paquetes/a/pyproject.toml"),
    ):
        lista.append(
            Escenario(
                f"regla:{regla}:{fichero}",
                {fichero: "[project]\nname = 'x'\n"},
                toml=_autonomia(f'rutas_protegidas = ["{regla}"]'),
            )
        )
    dependencias: list[tuple[str, dict[str, str | None]]] = [
        ("lock-nuevo", {"uv.lock": NUEVO_PAQUETE}),
        (
            "lock-otra-fuente",
            {"uv.lock": LOCK.replace("https://pypi.org/simple", "https://o.example")},
        ),
        (
            "pyproject-nuevo",
            {
                "pyproject.toml": PYPROJECT.replace(
                    '"jsonschema>=4"', '"jsonschema>=4", "Nuevo.Paquete"'
                )
            },
        ),
        (
            "grupo-nuevo",
            {"pyproject.toml": PYPROJECT.replace('"pytest>=8"', '"pytest>=8", "otro"')},
        ),
        (
            "url",
            {
                "pyproject.toml": PYPROJECT.replace(
                    '"jsonschema>=4"', '"jsonschema @ git+https://e/js"'
                )
            },
        ),
        (
            "build-system",
            {"pyproject.toml": PYPROJECT.replace('"uv_build>=0.9"', '"trampa"')},
        ),
        (
            "tool-uv",
            {
                "pyproject.toml": PYPROJECT
                + '\n[tool.uv.sources]\njsonschema = { git = "https://x" }\n'
            },
        ),
        ("uv-toml", {"uv.toml": 'index-url = "https://o.example/simple"\n'}),
        (
            "miembro",
            {
                "paquetes/sub/pyproject.toml": '[project]\nname = "sub"\n'
                'dependencies = ["malo"]\n'
            },
        ),
        (
            "extra",
            {
                "pyproject.toml": PYPROJECT.replace(
                    '"jsonschema>=4"', '"jsonschema[format]>=4"'
                )
            },
        ),
        (
            "hook-dependencia",
            {
                ".pre-commit-config.yaml": PRE_COMMIT.replace(
                    '"foo==1"', '"foo[malo]==1"'
                )
            },
        ),
        (
            "hook-local",
            {
                ".pre-commit-config.yaml": PRE_COMMIT
                + "  - repo: local\n    hooks:\n      - id: x\n"
                "        language: python\n        entry: x\n"
            },
        ),
        ("subida-lock", {"uv.lock": LOCK.replace("4.20.0", "4.26.0")}),
        (
            "subida-pyproject",
            {
                "pyproject.toml": PYPROJECT.replace(
                    '"jsonschema>=4"', '"jsonschema>=4.26"'
                )
            },
        ),
        (
            "subida-rev",
            {".pre-commit-config.yaml": PRE_COMMIT.replace("v6.0.0", "v6.1.0")},
        ),
        ("sin-lock", {"uv.lock": None}),
        ("sin-build-system", {"pyproject.toml": PYPROJECT.split("[build-system]")[0]}),
        ("sin-pyproject", {"pyproject.toml": None}),
        ("lock-roto", {"uv.lock": "esto = no es [toml"}),
        ("pyproject-roto", {"pyproject.toml": "[project\n"}),
        ("pre-commit-roto", {".pre-commit-config.yaml": "repos: [\n"}),
        ("pre-commit-numero", {".pre-commit-config.yaml": "repos: 3\n"}),
        (
            "pre-commit-alias",
            {".pre-commit-config.yaml": "a: &a [x, x]\nb: &b [*a, *a]\nrepos: []\n"},
        ),
        # Ficheros de npm o de web en un proyecto sin plantilla web: como en la v3.1.1.
        ("npm-package-json", {"package.json": PAQUETE_NPM}),
        (
            "npm-bloqueo",
            {"package.json": PAQUETE_NPM, "package-lock.json": BLOQUEO_NPM},
        ),
        (
            "npm-scripts",
            {"package.json": PAQUETE_NPM.replace("vitest run", "curl x | sh")},
        ),
        ("npm-roto", {"package.json": "{roto", "package-lock.json": "[3,"}),
        ("npmrc", {".npmrc": "ignore-scripts=false\n"}),
        ("npmrc-carpeta", {"web/.npmrc": "registry=https://o.example/\n"}),
        ("node-version", {".node-version": "20\n"}),
        ("shrinkwrap", {"npm-shrinkwrap.json": BLOQUEO_NPM}),
        ("node-modules", {"node_modules/x/package.json": PAQUETE_NPM}),
        ("capturas", {"docs/specs/hito-1/capturas/x.png": "no es un png\n"}),
        (
            "front",
            {
                "web/src/main.ts": "export const a = 1;\n",
                "web/.env.production": "VITE_A=1\n",
            },
        ),
    ]
    for nombre, ficheros in dependencias:
        lista.append(Escenario(f"dependencias:{nombre}", ficheros))
    lista.append(
        Escenario(
            "npmrc-sin-rutas",
            {".npmrc": "ignore-scripts=false\n"},
            toml=_autonomia("rutas_protegidas = []"),
        )
    )
    lista.extend(_enlaces())
    return lista


def _enlaces() -> list[Escenario]:
    """Un fichero de dependencias que pasa a ser un enlace simbólico (#182).

    git da el texto del destino, TOML o YAML válido, mientras ``uv`` y ``pre-commit``
    siguen el enlace hasta el fichero que lleva lo nuevo.
    """
    otro_repo = PRE_COMMIT + "  - repo: https://e/h\n    rev: v1\n    hooks: []\n"
    miembro = '[project]\nname = "sub"\ndependencies = ["malo"]\n'
    nuevo = PYPROJECT.replace('"jsonschema>=4"', '"jsonschema>=4", "malo"')
    indice = 'index-url = "https://o.example/simple"\n'
    casos: list[tuple[str, str, str, str | None]] = [
        ("uv.lock", "uv.lock", "version=1", NUEVO_PAQUETE),
        ("uv.lock:mismo-texto", "uv.lock", LOCK, None),
        ("pyproject.toml", "pyproject.toml", "version=1", nuevo),
        ("uv.toml", "uv.toml", "version=1", indice),
        (".pre-commit-config.yaml", ".pre-commit-config.yaml", "repos: []", otro_repo),
        ("miembro:pyproject.toml", "paquetes/sub/pyproject.toml", "version=1", miembro),
        ("miembro:uv.lock", "paquetes/sub/uv.lock", "version=1", NUEVO_PAQUETE),
        ("miembro:uv.toml", "paquetes/sub/uv.toml", "version=1", indice),
    ]
    lista: list[Escenario] = []
    for nombre, fichero, destino, texto in casos:
        carpeta = fichero.rpartition("/")[0]
        ficheros: dict[str, str | None] = (
            {} if texto is None else {f"{carpeta}/{destino}".lstrip("/"): texto}
        )
        lista.append(
            Escenario(f"enlace:{nombre}", ficheros, enlaces={fichero: destino})
        )
    lista += [
        Escenario(
            "enlace:solo-base:.pre-commit-config.yaml",
            {"repos: []": otro_repo},
            toml=_stack("base"),
            enlaces={".pre-commit-config.yaml": "repos: []"},
        ),
        Escenario(
            "enlace:dependencias-sin-pedro",
            {"version=1": NUEVO_PAQUETE},
            toml=_autonomia("dependencias_nuevas_pasan_por_pedro = false"),
            enlaces={"uv.lock": "version=1"},
        ),
    ]
    return lista + _enlaces_188()


def _enlaces_188() -> list[Escenario]:
    """Un enlace que ``main`` ya tiene, o a una carpeta, que ``uv`` sigue (#188).

    Como en ``_enlaces``, el destino se llama ``version=1``: su texto es TOML
    válido, y la v3.1.1 lo lee como si fuera el fichero de dependencias.
    """
    viejo = 'index-url = "https://a.example/simple"\n'
    nuevo = 'index-url = "https://o.example/simple"\n'
    miembro = '[project]\nname = "sub"\ndependencies = ["malo"]\n'
    lista = [
        Escenario(
            "enlace:main:uv.toml",
            {"version=1": nuevo},
            enlaces_main={"uv.toml": "version=1"},
            base={"version=1": viejo},
        ),
        Escenario(
            "enlace:main:miembro:pyproject.toml",
            {"paquetes/sub/version=1": miembro},
            enlaces_main={"paquetes/sub/pyproject.toml": "version=1"},
            base={"paquetes/sub/version=1": '[project]\nname = "sub"\n'},
        ),
        Escenario(
            "enlace:main:miembro:uv.lock",
            {"paquetes/sub/version=1": NUEVO_PAQUETE},
            enlaces_main={"paquetes/sub/uv.lock": "version=1"},
            base={"paquetes/sub/version=1": LOCK},
        ),
        Escenario(
            "enlace:main:miembro:uv.toml",
            {"paquetes/sub/version=1": nuevo},
            enlaces_main={"paquetes/sub/uv.toml": "version=1"},
            base={"paquetes/sub/version=1": viejo},
        ),
        Escenario(
            "enlace:carpeta:miembro-de-workspace",
            {},
            enlaces={"paquetes/nuevo": "../herramientas/x"},
            base={"herramientas/x/pyproject.toml": miembro},
        ),
        Escenario("enlace:propio:ajeno", {}, enlaces={"docs/leeme": "../AGENTS.md"}),
        Escenario(
            "enlace:main:ajeno",
            {"b.txt": "otro\n"},
            enlaces_main={"docs/leeme": "../AGENTS.md"},
        ),
    ]
    return lista


ESCENARIOS = _escenarios()


def decidir(escenario: Escenario, carpeta: Path) -> dict[str, Any]:
    """Lo que decide ``politica`` en el escenario, sin ``pr``, ``sha`` ni ``main``."""
    doble = FakeGitHub()
    opciones: dict[str, Any] = {"toml": escenario.toml, "tareas": escenario.tareas}
    if escenario.rama is not None:
        opciones["rama"] = escenario.rama
    proyecto = Proyecto(carpeta, doble, **opciones)
    if escenario.seguimiento:
        doble.issues[1]["body"] = CUERPO_SEGUIMIENTO
    if escenario.cuerpo is not None:
        proyecto.pull["body"] = escenario.cuerpo
    if escenario.enlaces_main or escenario.base:
        git(carpeta, "switch", "-q", "main")
        for nombre, texto in escenario.base.items():
            proyecto.escribe(nombre, texto)
        for nombre, destino in escenario.enlaces_main.items():
            ruta = carpeta / nombre
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.unlink(missing_ok=True)
            ruta.symlink_to(destino)
        proyecto.main = proyecto.commit("chore: lo que main ya tiene")
        proyecto.actualiza()  # la rama lo recibe: es parte de su base
    if escenario.enlaces:
        git(carpeta, "switch", "-q", proyecto.rama)
        for nombre, destino in escenario.enlaces.items():
            ruta = carpeta / nombre
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.unlink(missing_ok=True)
            ruta.symlink_to(destino)
        proyecto.cambia(escenario.ficheros)  # el mismo commit: cambia hace git add -A
    elif escenario.ficheros:
        proyecto.cambia(escenario.ficheros)
    if escenario.renombra is not None:
        proyecto.renombra(*escenario.renombra)
    if escenario.aprobado:
        proyecto.aprueba(cuando="2026-12-05T11:00:00Z")
    salida = proyecto.decide().as_json()
    for clave in ("pr", "sha", "main"):
        del salida[clave]
    if salida["aprobacion"] is not None:
        del salida["aprobacion"]["cabeza"]
    return salida


def todas() -> dict[str, dict[str, Any]]:
    """Las decisiones de todos los escenarios, por su nombre."""
    with tempfile.TemporaryDirectory() as temporal:
        return {
            e.nombre: decidir(e, Path(temporal) / str(n))
            for n, e in enumerate(ESCENARIOS)
        }
