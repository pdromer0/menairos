"""La plantilla typescript-node con Node, npm y el navegador de verdad (T-14 del H2).

Necesitan Node 26, la red y el navegador de Playwright, así que no entran en la N3 de
Menairos: se saltan salvo con su variable. La orden, también en el anexo::

    MENAIROS_PRUEBAS_NODE=1 uv run pytest -m node

- Un proyecto nuevo pasa los cinco scripts y sus N1 y N3 lanzan los de la tabla de
  ``diseno.md``. Su nombre lleva mayúsculas, que npm no admite en un paquete.
- Las seis comprobaciones deliberadas saltan con las herramientas de verdad, y sin
  navegador la del e2e no se da por buena.
- npm da por bueno un script vacío; la N3, no.
- Sin navegador, la N3 da la orden para instalarlo; las capturas solo se hacen con
  ``MENAIROS_CAPTURAS``, y el navegador de los tests solo llega al servidor local
  (T-16).
"""

import itertools
import json
import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest
from ayuda_entorno import foto_git
from ayuda_stacks import configuracion, entorno_git, escribir, git

from menairos import captures, stacks
from menairos.environment import core, deliberate
from menairos.schemas import apply_defaults

pytestmark = [pytest.mark.node, pytest.mark.timeout(1800)]

PLANTILLA = "typescript-node"
CONFIG = configuracion("base", PLANTILLA, nombre="Demo-Web")
CINCO = ("lint", "typecheck", "test", "build", "test:e2e")
NAVEGADOR = ("node_modules/.bin/playwright", "install", "chromium-headless-shell")


def _lanza(
    raiz: Path, *orden: str, espera: float = 900, **entorno: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        orden,
        cwd=raiz,
        env=entorno_git() | entorno,
        capture_output=True,
        text=True,
        check=False,
        timeout=espera,
    )


def _bien(raiz: Path, *orden: str, espera: float = 900) -> str:
    hecho = _lanza(raiz, *orden, espera=espera)
    assert hecho.returncode == 0, f"{orden}\n{hecho.stdout}\n{hecho.stderr}"
    return hecho.stdout


def _resumen(salida: str, script: str) -> list[str]:
    titulo = f"Resumen {script} (typescript-node):\n"
    lineas = salida.split(titulo)[1].splitlines()
    return list(itertools.takewhile(lambda linea: linea.startswith("  "), lineas))


@pytest.fixture(scope="module")
def proyecto(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Un proyecto nuevo, instalado como el CI y con su primer commit."""
    raiz = tmp_path_factory.mktemp("web") / "Demo-Web"
    raiz.mkdir()
    escribir(stacks.compose(CONFIG), raiz)
    git(raiz, "init", "-q", "-b", "main")
    _bien(raiz, "npm", "ci", "--ignore-scripts")
    _bien(raiz, *NAVEGADOR, espera=1700)
    git(raiz, "add", "-A")
    git(raiz, "commit", "-q", "-m", "base")
    return raiz


def _cambia_scripts(raiz: Path, **scripts: str | None) -> None:
    ruta = raiz / "package.json"
    datos = json.loads(ruta.read_text("utf-8"))
    for nombre, valor in scripts.items():
        if valor is None:
            del datos["scripts"][nombre]
        else:
            datos["scripts"][nombre] = valor
    ruta.write_text(json.dumps(datos, indent=2) + "\n", encoding="utf-8")


def test_un_proyecto_nuevo_pasa_los_cinco_scripts(proyecto: Path) -> None:
    for script in CINCO:
        _bien(proyecto, "npm", "run", script)


def test_su_n1_y_su_n3_ejecutan_los_de_la_tabla(proyecto: Path) -> None:
    n1 = _bien(proyecto, "scripts/n1.sh")
    assert _resumen(n1, "N1") == [
        f"  OK     npm run {s}" for s in ("lint", "typecheck", "test")
    ]
    una = _bien(proyecto, "scripts/n1.sh", "web/src/saludo.test.ts", "web/e2e")
    assert "  OK     npm run test -- web/src/saludo.test.ts" in una
    assert "N1 · web/e2e es un test de navegador: lo ejecuta la N3" in una
    n3 = _bien(proyecto, "scripts/n3.sh")
    assert _resumen(n3, "N3") == [f"  OK     npm run {s}" for s in CINCO]
    assert git(proyecto, "status", "--porcelain") == ""


def test_el_formato_de_un_fichero_solo_da_formato(proyecto: Path) -> None:
    """Un import que aún no se usa se queda: el hook corre tras cada edición."""
    contrato = stacks.contract(CONFIG, proyecto)
    fichero = proyecto / "web" / "src" / "a medias.ts"
    fichero.write_text('import { saludo }   from "./saludo"\n', encoding="utf-8")
    try:
        orden = contrato.format_command("web/src/a medias.ts")
        assert orden is not None
        _bien(proyecto, "bash", "-c", orden)
        assert fichero.read_text("utf-8") == 'import { saludo } from "./saludo";\n'
    finally:
        fichero.unlink()
    _bien(proyecto, "npm", "run", "format", "--", "AGENTS.md")


def test_npm_da_por_bueno_un_script_vacio_y_la_n3_no(proyecto: Path) -> None:
    try:
        _cambia_scripts(proyecto, build="", typecheck=None)
        assert _lanza(proyecto, "npm", "run", "build").returncode == 0
        n3 = _lanza(proyecto, "scripts/n3.sh")
    finally:
        git(proyecto, "checkout", "-q", "--", "package.json")
    assert n3.returncode == 1
    resumen = _resumen(n3.stdout, "N3")
    for script in ("build", "typecheck"):
        falta = f"  FALLO  npm run {script} (falta en package.json o está vacío)"
        assert falta in resumen
    assert "  OK     npm run lint" in resumen


def _comprobaciones(
    raiz: Path, temporal: Path, nombres: Sequence[str]
) -> dict[str, core.Step]:
    stack = stacks.resolve(apply_defaults("menairos", CONFIG))
    recortado = [
        # Solo las pedidas: cada una de la N3 es una N3 entera.
        stacks.Template(
            **{
                **vars(plantilla),
                "checks": tuple(c for c in plantilla.checks if c.name in nombres),
            }
        )
        for plantilla in stack
    ]
    temporal.mkdir()
    pasos, sin_ejecutar = deliberate.local_steps(
        raiz, core.RealSystem(), recortado, lambda _: None, temporal
    )
    assert sin_ejecutar == []
    assert not any(temporal.iterdir())
    return {paso.name: paso for paso in pasos}


def test_las_comprobaciones_saltan_con_las_herramientas_de_verdad(
    proyecto: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    antes = foto_git(proyecto)
    nombres = [c.name for c in stacks.load(PLANTILLA).checks]
    pasos = _comprobaciones(proyecto, tmp_path / "t", ["clave-falsa", *nombres])
    assert {n: p.state for n, p in pasos.items()} == dict.fromkeys(
        ["worktree", "clave-falsa", *nombres], "ok"
    ), {n: p.detail for n, p in pasos.items() if p.state != "ok"}
    assert foto_git(proyecto) == antes


def test_sin_navegador_el_e2e_no_cuenta_como_detectado(
    proyecto: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sin él, la N3 ya está en rojo: no ha saltado por lo provocado."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path / "vacia"))
    pasos = _comprobaciones(proyecto, tmp_path / "t", ["e2e"])
    assert pasos["e2e"].state == "error"
    assert "falló, pero no por lo provocado" in pasos["e2e"].detail


# ── test:e2e: el navegador, las capturas y la red (T-16) ────────────────────


def test_sin_navegador_la_n3_es_roja_y_da_la_orden(
    proyecto: Path, tmp_path: Path
) -> None:
    hecho = _lanza(
        proyecto, "scripts/n3.sh", PLAYWRIGHT_BROWSERS_PATH=str(tmp_path / "vacia")
    )
    assert hecho.returncode == 1
    orden = " ".join(NAVEGADOR)
    assert f"  FALLO  npm run test:e2e (falta el navegador: {orden})" in _resumen(
        hecho.stdout, "N3"
    )
    assert f"Falta el navegador de Playwright. Instálalo con: {orden}" in hecho.stdout


def _pngs(raiz: Path) -> list[str]:
    """Los PNG del proyecto, fuera de node_modules."""
    encontrados: list[str] = []
    for carpeta, carpetas, nombres in os.walk(raiz):
        carpetas[:] = [c for c in carpetas if c != "node_modules"]
        base = Path(carpeta).relative_to(raiz)
        encontrados += [str(base / n) for n in nombres if n.endswith(".png")]
    return encontrados


def test_las_capturas_solo_se_hacen_con_su_variable(
    proyecto: Path, tmp_path: Path
) -> None:
    _bien(proyecto, "npm", "run", "test:e2e")
    assert _pngs(proyecto) == []
    con = tmp_path / "con"
    con.mkdir()
    hecho = _lanza(proyecto, "npm", "run", "test:e2e", MENAIROS_CAPTURAS=str(con))
    assert hecho.returncode == 0, hecho.stdout + hecho.stderr
    leidas = captures.read_folder(con)
    assert [c.name for c in leidas.accepted] == ["inicio.png"]
    assert leidas.rejected == ()
    assert git(proyecto, "status", "--porcelain") == ""


RED = """\
import { createServer } from "node:http";
import { expect, test } from "@playwright/test";

test("solo llega al servidor local", async ({ page }) => {
  const otro = createServer((_q, r) => r.end("<h1>otro</h1>"));
  otro.listen(4199, "127.0.0.1");
  try {
    await page.goto("/");
    await expect(page.getByRole("heading")).toHaveText("Hola, web");
    for (const url of ["http://127.0.0.1:4199/", "http://localhost:4173/"]) {
      await expect(page.goto(url)).rejects.toThrow("ERR_PROXY_CONNECTION_FAILED");
    }
  } finally {
    otro.close();
  }
});
"""


def test_el_navegador_de_los_tests_solo_llega_al_servidor_local(proyecto: Path) -> None:
    """Sin el *proxy* de la plantilla, el ``goto`` a otro puerto daría 200."""
    prueba = proyecto / "web" / "e2e" / "red.spec.ts"
    prueba.write_text(RED, encoding="utf-8")
    try:
        hecho = _lanza(proyecto, "npm", "run", "test:e2e", "--", "red")
    finally:
        prueba.unlink()
    assert hecho.returncode == 0, hecho.stdout + hecho.stderr
    assert "1 passed" in hecho.stdout
