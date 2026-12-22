"""``menairos entorno`` en un proyecto web (T-19 del H2), con el sistema falso.

- La capa local pide el Node de ``.node-version``, con su orden (``nvm install``).
- La capa repo instala las dependencias con ``npm ci`` sin los scripts de los
  paquetes y el navegador con el instalador de Playwright, nunca con
  ``--with-deps``; lo que pide administrador sale como paso manual y no se ejecuta.
- ``--comprobar`` lo dice sin lanzar nada que escriba.
- Un proyecto sin web no cambia.

El doble deja en disco lo que dejarían npm y Playwright (``doble_sistema``).
"""

import json
import shutil
from collections.abc import Mapping
from pathlib import Path

import pytest
from ayuda_entorno import PASOS_WEB, estados, git, paso, pasos_tras, proyecto
from doble_sistema import (
    DEPENDENCIAS as DRY_RUN,
)
from doble_sistema import (
    FALTA_ALGO,
    INSTALADOR,
    NAVEGADOR,
    REVISION,
    TODO_PRESENTE,
    FakeSystem,
    browsers_json,
    instalar_navegador,
    preparado,
)

from menairos import stacks
from menairos.environment import Report, run_environment, web
from menairos.environment.core import Result
from menairos.environment.repo import RERUN
from menairos.session_install import npm_order

TS = ("base", "typescript-node")
NPM_CI = (
    "npm",
    "ci",
    "--ignore-scripts",
    "--script-shell=/usr/bin/false",
    "--git=/usr/bin/false",
    "--no-audit",
    "--no-fund",
    "--registry=https://registry.npmjs.org/",
)
INSTALAR = (
    "node",
    "node_modules/playwright-core/cli.js",
    "install",
    "chromium-headless-shell",
)
DEPENDENCIAS = (
    "node node_modules/playwright-core/cli.js install-deps --dry-run "
    "chromium-headless-shell"
)


def _repo(sistema: FakeSystem, raiz: Path, *, check_only: bool = False) -> Report:
    return run_environment(raiz, "repo", check_only=check_only, system=sistema)


def _local(sistema: FakeSystem, raiz: Path) -> Report:
    return run_environment(raiz, "local", system=sistema)


def _creado(sistema: FakeSystem, plantillas: tuple[str, ...] = TS) -> Path:
    """Un proyecto web nuevo, con todo instalado y su primer commit."""
    raiz = proyecto(sistema, plantillas=plantillas)
    informe = _repo(sistema, raiz)
    assert informe.ok, estados(informe)
    return raiz


def _ordenes(sistema: FakeSystem) -> list[tuple[str, ...]]:
    """Lo que se lanzó que no es git."""
    return [argv for argv, _ in sistema.calls if argv[0] != "git"]


def _carpeta(sistema: FakeSystem) -> Path:
    return (
        sistema.home()
        / ".cache"
        / "ms-playwright"
        / f"chromium_headless_shell-{REVISION}"
    )


def _bloqueo(raiz: Path) -> dict[str, dict[str, object]]:
    return json.loads((raiz / "package-lock.json").read_text("utf-8"))["packages"]


def _escribir_bloqueos(
    raiz: Path,
    paquetes: Mapping[str, Mapping[str, object]],
    oculto: Mapping[str, Mapping[str, object]] | None,
) -> None:
    (raiz / "package-lock.json").write_text(
        json.dumps({"lockfileVersion": 3, "packages": {"": {}, **paquetes}}), "utf-8"
    )
    if oculto is not None:
        (raiz / "node_modules").mkdir(exist_ok=True)
        (raiz / web.HIDDEN_LOCK).write_text(json.dumps({"packages": oculto}), "utf-8")
        for nombre in oculto:
            (raiz / nombre).mkdir(parents=True, exist_ok=True)
            (raiz / nombre / "package.json").write_text("{}", "utf-8")


def test_las_ordenes_que_se_esperan_son_las_de_la_sesion() -> None:
    """Datos literales: cambian a la vez en local, en la nube y en Actions."""
    assert npm_order("registry.npmjs.org") == NPM_CI
    assert tuple(INSTALADOR) == INSTALAR


# ── Capa local: Node en la versión del proyecto ─────────────────────────────


def test_node_es_el_de_node_version_y_lleva_su_orden(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema, plantillas=TS)
    (raiz / ".node-version").write_text("24\n", encoding="utf-8")
    node = paso(_local(sistema, raiz), "local", "node")
    assert (node.state, node.order) == ("manual", "nvm install 24")
    assert node.detail.startswith("tiene 26.15.1 y se pide 24")
    assert node.detail.endswith("la versión es la de .node-version")

    sistema.install("node", "v24.11.0")
    node = paso(_local(sistema, raiz), "local", "node")
    assert node.state == "ok", node.detail


def test_sin_node_la_orden_no_pide_administrador(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    sistema.remove("node")
    raiz = proyecto(sistema, plantillas=TS)
    (raiz / ".node-version").write_text("26.13.1", encoding="utf-8")
    node = paso(_local(sistema, raiz), "local", "node")
    assert (node.state, node.order) == ("manual", "nvm install 26.13.1")
    assert "https://nodejs.org/en/download" in node.detail


def test_sin_node_version_vale_la_del_manifiesto(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    sistema.install("node", "v22.23.5")
    raiz = proyecto(sistema, plantillas=TS)
    node = paso(_local(sistema, raiz), "local", "node")
    assert (node.state, node.order) == ("manual", "nvm install 26")
    assert ".node-version" not in node.detail


def test_un_node_version_que_no_vale_es_un_error(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema, plantillas=TS)
    (raiz / ".node-version").write_text("lts/*\n", encoding="utf-8")
    node = paso(_local(sistema, raiz), "local", "node")
    assert node.state == "error"
    assert "tiene que ser un número de versión" in node.detail


# ── Capa repo: el camino entero ─────────────────────────────────────────────


def test_un_proyecto_web_nuevo_instala_sin_scripts_y_sin_administrador(
    tmp_path: Path,
) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema, plantillas=TS)
    informe = _repo(sistema, raiz)
    assert [(p.name, p.state) for p in informe.steps()] == [
        (nombre, "ok" if nombre == "plugins de terceros" else "hecho")
        for nombre in PASOS_WEB
    ]
    assert _ordenes(sistema) == [
        ("node", "--version"),
        NPM_CI,
        INSTALAR,
        tuple(DRY_RUN),
        ("pre-commit", "install"),
    ]
    assert (_carpeta(sistema) / web.INSTALLED_MARK).is_file()
    # node_modules no entra en el primer commit.
    assert "node_modules" not in git(sistema, raiz, "ls-files")


def test_repetir_no_lanza_nada_que_escriba(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = _creado(sistema)
    sistema.calls.clear()
    for check_only in (False, True):
        informe = _repo(sistema, raiz, check_only=check_only)
        assert [(p.name, p.state) for p in informe.steps()] == [
            (nombre, "ok") for nombre in PASOS_WEB
        ]
    assert sistema.acting_calls() == []


def test_nada_con_sudo_ni_with_deps_se_ejecuta(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    sistema.answer(DRY_RUN, code=1, out=FALTA_ALGO)
    raiz = proyecto(sistema, plantillas=TS)
    _repo(sistema, raiz)
    _repo(sistema, raiz)
    lanzadas = [" ".join(argv) for argv in _ordenes(sistema)]
    assert not any("sudo" in orden or "with-deps" in orden for orden in lanzadas)
    # Lo único de install-deps que se lanza es la simulación, y a mano la lanza Pedro.
    for orden in lanzadas:
        if "install-deps" in orden:
            assert orden == " ".join(DRY_RUN)


def test_comprobar_dice_lo_que_falta_sin_lanzar_nada_que_escriba(
    tmp_path: Path,
) -> None:
    sistema = preparado(tmp_path)
    raiz = _creado(sistema)
    for carpeta in (raiz / "node_modules", _carpeta(sistema)):
        for fichero in sorted(carpeta.rglob("*"), reverse=True):
            fichero.unlink() if fichero.is_file() else fichero.rmdir()
    sistema.calls.clear()
    informe = _repo(sistema, raiz, check_only=True)
    npm = paso(informe, "repo", "npm ci")
    assert (npm.state, npm.order) == ("manual", RERUN)
    assert "no están en node_modules" in npm.detail
    # Sin node_modules no se sabe qué navegador pide Playwright: no se mira.
    assert informe.layers[0].not_run == pasos_tras("npm ci")
    assert sistema.acting_calls() == []

    _repo(sistema, raiz)  # instala las dependencias y el navegador
    (_carpeta(sistema) / web.INSTALLED_MARK).unlink()
    sistema.calls.clear()
    navegadores = paso(_repo(sistema, raiz, check_only=True), "repo", "navegadores")
    assert (navegadores.state, navegadores.order) == ("manual", RERUN)
    assert navegadores.detail.startswith("falta chromium-headless-shell en ")
    assert sistema.acting_calls() == []


# ── npm ci ──────────────────────────────────────────────────────────────────


def test_si_npm_ci_falla_para_la_capa(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    sistema.answer(list(NPM_CI), code=1, err="npm error code EBADENGINE\n")
    raiz = proyecto(sistema, plantillas=TS)
    informe = _repo(sistema, raiz)
    npm = paso(informe, "repo", "npm ci")
    assert npm.state == "error"
    assert "EBADENGINE" in npm.detail
    assert informe.layers[0].not_run == pasos_tras("npm ci")


def test_un_npm_ci_que_no_deja_nada_no_se_da_por_hecho(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    sistema.answer(list(NPM_CI))
    raiz = proyecto(sistema, plantillas=TS)
    npm = paso(_repo(sistema, raiz), "repo", "npm ci")
    assert npm.state == "error"
    assert npm.detail.startswith("tras npm ci, node_modules sigue sin casar")
    assert "omit=dev o NODE_ENV=production" in npm.detail


def test_con_un_shrinkwrap_no_se_lanza_npm(tmp_path: Path) -> None:
    """npm lo leería en lugar del bloqueo que se comprueba, como en Actions."""
    sistema = preparado(tmp_path)
    raiz = _creado(sistema)
    (raiz / "npm-shrinkwrap.json").write_text("{}", encoding="utf-8")
    shutil.rmtree(raiz / "node_modules")
    sistema.calls.clear()
    for check_only in (True, False):
        npm = paso(_repo(sistema, raiz, check_only=check_only), "repo", "npm ci")
        assert npm.state == "error"
        assert "npm-shrinkwrap.json" in npm.detail
    assert not any(argv[0] == "npm" for argv in _ordenes(sistema))


DE_GIT = {
    "lockfileVersion": 3,
    "packages": {
        "": {},
        "node_modules/de-git": {
            "version": "1.0.0",
            "resolved": "git+ssh://git@example.invalid/a/b.git#abc",
        },
    },
}


def test_un_bloqueo_que_no_sale_del_registro_no_llega_a_npm(tmp_path: Path) -> None:
    """Las mismas comprobaciones que en Actions, antes de lanzar npm.

    El bloqueo es del proyecto, con su ``package.json`` (que al escribir es un
    conflicto del paso de las plantillas): el paso se prueba también solo.
    """
    sistema = preparado(tmp_path)
    raiz = _creado(sistema)
    (raiz / "package.json").write_text('{"name": "propio"}\n', encoding="utf-8")
    (raiz / "package-lock.json").write_text(json.dumps(DE_GIT), encoding="utf-8")
    shutil.rmtree(raiz / "node_modules")
    sistema.calls.clear()
    comprobar = paso(_repo(sistema, raiz, check_only=True), "repo", "npm ci")
    plantilla = stacks.load("typescript-node")
    solo = web.npm_step(raiz, sistema, False, lambda _: None, plantilla)
    for npm in (comprobar, solo):
        assert npm.state == "error"
        assert "no sale de https://registry.npmjs.org/" in npm.detail
    assert not any(argv[0] == "npm" for argv in _ordenes(sistema))


def test_sin_npm_da_la_orden_de_node(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    sistema.remove("npm")
    raiz = proyecto(sistema, plantillas=TS)
    npm = paso(_repo(sistema, raiz), "repo", "npm ci")
    assert (npm.state, npm.order) == ("manual", "nvm install 26")
    assert npm.detail.startswith("npm no está en el PATH")


def test_con_otro_node_no_se_lanza_npm(tmp_path: Path) -> None:
    """Sin la capa local, el paso mira Node: engine-strict es del proyecto."""
    sistema = preparado(tmp_path)
    sistema.install("node", "v24.11.0")
    raiz = proyecto(sistema, plantillas=TS)
    npm = paso(_repo(sistema, raiz), "repo", "npm ci")
    assert (npm.state, npm.order) == ("manual", "nvm install 26")
    assert npm.detail == ".node-version pide Node 26, y el del PATH es v24.11.0"
    assert not any(argv[0] == "npm" for argv in _ordenes(sistema))


# ── Cuándo casan node_modules y el bloqueo ──────────────────────────────────

A = {"version": "1.0.0", "resolved": "https://registry.npmjs.org/a/-/a-1.0.0.tgz"}
B = {"version": "2.0.0", "resolved": "https://registry.npmjs.org/b/-/b-2.0.0.tgz"}
OPCIONAL = {**B, "optional": True, "os": ["darwin"]}


@pytest.mark.parametrize(
    ("paquetes", "oculto", "casa"),
    [
        ({"node_modules/a": A}, {"node_modules/a": A}, True),
        ({"node_modules/a": A}, {"node_modules/a": {**A, "version": "1.0.1"}}, False),
        ({"node_modules/a": A}, {"node_modules/a": A, "node_modules/b": B}, False),
        ({"node_modules/a": A, "node_modules/b": B}, {"node_modules/a": A}, False),
        (
            {"node_modules/a": A, "node_modules/b": OPCIONAL},
            {"node_modules/a": A},
            True,
        ),
        ({"node_modules/a": A}, None, False),
        ({"node_modules/b": OPCIONAL}, None, True),
        ({}, None, True),
    ],
    ids=[
        "iguales",
        "otra-version",
        "sobra-una",
        "falta-una",
        "falta-una-opcional",
        "sin-bloqueo-oculto",
        "solo-opcionales-sin-node-modules",
        "sin-dependencias",
    ],
)
def test_cuando_casan_node_modules_y_el_bloqueo(
    tmp_path: Path,
    paquetes: Mapping[str, Mapping[str, object]],
    oculto: Mapping[str, Mapping[str, object]] | None,
    casa: bool,
) -> None:
    _escribir_bloqueos(tmp_path, paquetes, oculto)
    assert web.dependencies_in_place(tmp_path) is casa


def test_una_carpeta_borrada_a_mano_no_casa(tmp_path: Path) -> None:
    """El bloqueo oculto sigue diciendo que está: falta su package.json."""
    _escribir_bloqueos(tmp_path, {"node_modules/a": A}, {"node_modules/a": A})
    shutil.rmtree(tmp_path / "node_modules" / "a")
    assert web.dependencies_in_place(tmp_path) is False


def test_un_enlace_no_pide_su_package_json(tmp_path: Path) -> None:
    enlace = {"resolved": "paquetes/a", "link": True}
    _escribir_bloqueos(tmp_path, {"node_modules/a": enlace}, {"node_modules/a": enlace})
    shutil.rmtree(tmp_path / "node_modules" / "a")
    assert web.dependencies_in_place(tmp_path) is True


def test_un_bloqueo_oculto_roto_no_casa(tmp_path: Path) -> None:
    _escribir_bloqueos(tmp_path, {"node_modules/a": A}, {"node_modules/a": A})
    (tmp_path / web.HIDDEN_LOCK).write_text("{roto", encoding="utf-8")
    assert web.dependencies_in_place(tmp_path) is False


# ── Navegadores ─────────────────────────────────────────────────────────────


def test_lo_que_pide_administrador_es_un_paso_manual_que_no_se_instala(
    tmp_path: Path,
) -> None:
    sistema = preparado(tmp_path)
    sistema.answer(DRY_RUN, code=1, out=FALTA_ALGO)
    raiz = proyecto(sistema, plantillas=TS)
    informe = _repo(sistema, raiz)
    navegadores = paso(informe, "repo", "navegadores")
    assert (navegadores.state, navegadores.order) == ("manual", DEPENDENCIAS)
    assert navegadores.verifiable
    assert "pide permisos de administrador" in navegadores.detail
    assert "libuno" in navegadores.detail and "libdos" in navegadores.detail
    assert "simula apt-get" in navegadores.detail
    assert informe.layers[0].not_run == pasos_tras("navegadores")
    assert _ordenes(sistema).count(INSTALAR) == 1

    # Al repetir sin que Pedro haya hecho nada, sigue saliendo (con y sin --comprobar),
    # sin volver a lanzar el instalador: el navegador ya está.
    for check_only in (True, False):
        otra = paso(_repo(sistema, raiz, check_only=check_only), "repo", "navegadores")
        assert (otra.state, otra.order) == ("manual", DEPENDENCIAS)
    assert _ordenes(sistema).count(INSTALAR) == 1

    # Pedro instala lo del sistema: la simulación ya no echa nada en falta.
    sistema.answer(DRY_RUN, out=TODO_PRESENTE)
    informe = _repo(sistema, raiz)
    assert paso(informe, "repo", "navegadores").state == "ok"
    assert informe.ok, estados(informe)


def test_con_todo_presente_no_hace_falta_ninguna_marca(tmp_path: Path) -> None:
    """#195: Playwright 1.66 no escribe ``DEPENDENCIES_VALIDATED`` con chromium."""
    sistema = preparado(tmp_path)
    raiz = _creado(sistema)
    assert [p.name for p in _carpeta(sistema).iterdir()] == [web.INSTALLED_MARK]
    for check_only in (False, True):
        sistema.calls.clear()
        navegadores = paso(
            _repo(sistema, raiz, check_only=check_only), "repo", "navegadores"
        )
        assert (navegadores.state, navegadores.order) == ("ok", None)
        assert _ordenes(sistema).count(tuple(DRY_RUN)) == 1
        assert INSTALAR not in _ordenes(sistema)


def test_la_marca_de_playwright_no_cuenta_si_el_sistema_no_la_tiene(
    tmp_path: Path,
) -> None:
    sistema = preparado(tmp_path)
    raiz = _creado(sistema)
    (_carpeta(sistema) / "DEPENDENCIES_VALIDATED").write_text("", "utf-8")
    sistema.answer(DRY_RUN, code=1, out=FALTA_ALGO)
    navegadores = paso(_repo(sistema, raiz, check_only=True), "repo", "navegadores")
    assert (navegadores.state, navegadores.order) == ("manual", DEPENDENCIAS)


def test_la_simulacion_se_lanza_sin_sudo_y_con_tiempo_maximo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sistema = preparado(tmp_path)
    raiz = _creado(sistema)
    tiempos: list[float] = []
    original = sistema.run

    def medido(argv, cwd=None, timeout=120, env=None):  # type: ignore[no-untyped-def]
        if "install-deps" in argv:
            tiempos.append(timeout)
        return original(argv, cwd, timeout, env)

    monkeypatch.setattr(sistema, "run", medido)
    _repo(sistema, raiz, check_only=True)
    assert tiempos == [web.DEPENDENCIES_TIMEOUT]
    assert 0 < web.DEPENDENCIES_TIMEOUT <= 300
    assert web.dependencies_command([NAVEGADOR]) == DRY_RUN
    assert DRY_RUN[0] == "node" and "sudo" not in DRY_RUN


@pytest.mark.parametrize(
    ("resultado", "dice", "no_dice"),
    [
        (
            Result(124, "", "tiempo agotado", ran=False),
            "pasó el límite de",
            "no se enc",
        ),
        (
            Result(127, "", "no se encuentra «node»", ran=False),
            "no se encuentra",
            "límite",
        ),
    ],
    ids=["tiempo-agotado", "sin-node"],
)
def test_si_se_agota_el_tiempo_o_no_hay_node_es_manual(
    tmp_path: Path, resultado: Result, dice: str, no_dice: str
) -> None:
    sistema = preparado(tmp_path)
    raiz = _creado(sistema)
    sistema.respond(DRY_RUN, lambda _: resultado)
    for check_only in (True, False):
        navegadores = paso(
            _repo(sistema, raiz, check_only=check_only), "repo", "navegadores"
        )
        assert (navegadores.state, navegadores.order) == ("manual", DEPENDENCIAS)
        assert "no se pudo comprobar" in navegadores.detail
        assert dice in navegadores.detail
        assert no_dice not in navegadores.detail


def test_sin_node_modules_del_bloqueo_no_se_lanza_su_codigo(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = _creado(sistema)
    (raiz / web.HIDDEN_LOCK).write_text("{roto", encoding="utf-8")
    sistema.calls.clear()
    problema = web.system_problem(raiz, sistema, [NAVEGADOR])
    assert problema is not None and "node_modules no casa" in problema
    assert _ordenes(sistema) == []


def test_sin_el_navegador_instalado_no_se_mira_el_sistema_con_comprobar(
    tmp_path: Path,
) -> None:
    sistema = preparado(tmp_path)
    raiz = _creado(sistema)
    (_carpeta(sistema) / web.INSTALLED_MARK).unlink()
    sistema.calls.clear()
    navegadores = paso(_repo(sistema, raiz, check_only=True), "repo", "navegadores")
    assert navegadores.state == "manual"
    assert navegadores.detail.startswith("falta chromium-headless-shell en ")
    assert tuple(DRY_RUN) not in _ordenes(sistema)
    assert INSTALAR not in _ordenes(sistema)


SALTA_NPM = f"npm_config_{web.SKIP_VALIDATION.lower()}"


@pytest.mark.parametrize(
    ("variables", "estado"),
    [
        ({web.SKIP_VALIDATION: "1"}, "hecho"),
        ({SALTA_NPM: "true"}, "hecho"),
        ({web.SKIP_VALIDATION: "false"}, "manual"),
        ({web.SKIP_VALIDATION: "0"}, "manual"),
        ({web.SKIP_VALIDATION: ""}, "manual"),
        ({web.SKIP_VALIDATION: "false", SALTA_NPM: "1"}, "manual"),
    ],
    ids=["la-suya", "la-de-npm", "false", "cero", "vacia", "la-suya-manda"],
)
def test_sin_validar_el_sistema_basta_la_instalacion(
    tmp_path: Path, variables: Mapping[str, str], estado: str
) -> None:
    sistema = preparado(tmp_path)
    sistema.environ.update(variables)
    sistema.answer(DRY_RUN, code=1, out=FALTA_ALGO)
    raiz = proyecto(sistema, plantillas=TS)
    assert paso(_repo(sistema, raiz), "repo", "navegadores").state == estado


@pytest.mark.parametrize(
    ("efecto", "detalle"),
    [
        ("no-deja", "tras el instalador de Playwright, falta chromium-headless-shell"),
        ("falla", "el instalador de Playwright falló"),
    ],
)
def test_un_instalador_que_no_instala_es_un_error(
    tmp_path: Path, efecto: str, detalle: str
) -> None:
    sistema = preparado(tmp_path)
    if efecto == "falla":
        sistema.answer(INSTALADOR, code=1, err="Failed to download\n")
    else:
        sistema.respond(INSTALADOR, instalar_navegador(sistema, deja=False))
    raiz = proyecto(sistema, plantillas=TS)
    navegadores = paso(_repo(sistema, raiz), "repo", "navegadores")
    assert navegadores.state == "error"
    assert navegadores.detail.startswith(detalle)


@pytest.mark.parametrize(
    ("variables", "relativa"),
    [
        ({}, "casa/.cache/ms-playwright"),
        ({"PLAYWRIGHT_BROWSERS_PATH": ""}, "casa/.cache/ms-playwright"),
        ({"XDG_CACHE_HOME": "{tmp}/xdg"}, "xdg/ms-playwright"),
        ({"PLAYWRIGHT_BROWSERS_PATH": "{tmp}/propia"}, "propia"),
        ({"npm_config_playwright_browsers_path": "{tmp}/npmrc"}, "npmrc"),
        (
            {"PLAYWRIGHT_BROWSERS_PATH": "0"},
            "casa/proyectos/demo-proyecto/node_modules/playwright-core/.local-browsers",
        ),
        (
            {"PLAYWRIGHT_BROWSERS_PATH": "relativa"},
            "casa/proyectos/demo-proyecto/relativa",
        ),
    ],
    ids=["defecto", "vacia", "xdg", "propia", "npm-config", "cero", "relativa"],
)
def test_la_carpeta_de_los_navegadores_es_la_de_playwright(
    tmp_path: Path, variables: dict[str, str], relativa: str
) -> None:
    sistema = preparado(tmp_path)
    sistema.environ.update(
        {
            clave: valor.replace("{tmp}", str(tmp_path))
            for clave, valor in variables.items()
        }
    )
    raiz = proyecto(sistema, plantillas=TS)
    assert web.browsers_folder(raiz, sistema) == tmp_path / relativa
    assert _repo(sistema, raiz).ok
    sitio = tmp_path / relativa / f"chromium_headless_shell-{REVISION}"
    assert (sitio / web.INSTALLED_MARK).is_file()


def test_una_revision_propia_de_la_plataforma(tmp_path: Path) -> None:
    nucleo = tmp_path / "node_modules" / "playwright-core"
    nucleo.mkdir(parents=True)
    especial = {"revisionOverrides": {"ubuntu20.04-x64": "1100"}}
    (nucleo / "browsers.json").write_text(browsers_json(especial), "utf-8")
    carpetas = web.browser_folders(tmp_path, [NAVEGADOR], tmp_path / "pw")
    assert carpetas == {
        NAVEGADOR: [
            tmp_path / "pw" / f"chromium_headless_shell-{REVISION}",
            tmp_path / "pw" / "chromium_headless_shell_ubuntu20.04_x64_special-1100",
        ]
    }


@pytest.mark.parametrize(
    "navegadores",
    [
        [{"name": NAVEGADOR, "revision": "../../fuera"}],
        [{"name": NAVEGADOR, "revision": 1200}],
        [{"name": NAVEGADOR, "revision": "1", "revisionOverrides": {"a/b": "1"}}],
        [{"name": "firefox", "revision": "1"}],
    ],
    ids=["sube", "no-es-texto", "plataforma-con-barra", "no-lo-trae"],
)
def test_un_browsers_json_que_no_vale_es_un_error(
    tmp_path: Path, navegadores: list[dict[str, object]]
) -> None:
    """Viene de un paquete: ninguna ruta sale de la carpeta de los navegadores."""
    sistema = preparado(tmp_path)
    raiz = _creado(sistema)
    datos = {"browsers": navegadores}
    (raiz / web.BROWSERS_JSON).write_text(json.dumps(datos), encoding="utf-8")
    sistema.calls.clear()
    navegadores_paso = paso(_repo(sistema, raiz), "repo", "navegadores")
    assert navegadores_paso.state == "error"
    assert web.BROWSERS_JSON in navegadores_paso.detail
    assert INSTALAR not in _ordenes(sistema)


# ── pre-commit y las dos plantillas ─────────────────────────────────────────


def test_con_python_y_web_pre_commit_va_una_vez(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema, plantillas=("base", "python-uv", "typescript-node"))
    informe = _repo(sistema, raiz)
    assert informe.ok, estados(informe)
    assert [p.name for p in informe.steps()] == [
        "git",
        "plantillas",
        "uv sync",
        "pre-commit",
        "npm ci",
        "navegadores",
        "primer commit",
        "plugins de terceros",
    ]
    instalaciones = [
        a for a in _ordenes(sistema) if "pre-commit" in a and "install" in a
    ]
    assert instalaciones == [("uv", "run", "--frozen", "pre-commit", "install")]


def test_solo_web_pre_commit_va_sin_uv(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    _creado(sistema)
    assert ("pre-commit", "install") in _ordenes(sistema)
    assert not any(argv[0] == "uv" for argv in _ordenes(sistema))


# ── Sin web, lo de antes ────────────────────────────────────────────────────


def test_un_proyecto_sin_web_no_lanza_nada_de_node(tmp_path: Path) -> None:
    """Con Node y npm en la máquina, un proyecto solo python no los usa."""
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    assert [p.name for p in _local(sistema, raiz).steps()] == [
        "ruta",
        "git",
        "gh",
        "sesión de GitHub",
        "claude",
        "uv",
        "python",
        "codex",
    ]
    for check_only in (False, True):
        informe = _repo(sistema, raiz, check_only=check_only)
        assert informe.ok, estados(informe)
        assert [p.name for p in informe.steps()] == [
            "git",
            "plantillas",
            "uv sync",
            "pre-commit",
            "primer commit",
        ]
    assert not any(
        argv[0] in ("npm", "node", "pre-commit") for argv in _ordenes(sistema)
    )
