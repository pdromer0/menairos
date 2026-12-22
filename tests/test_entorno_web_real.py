"""Los pasos web de ``menairos entorno`` con npm y Playwright de verdad (T-19 del H2).

Necesitan Node 26, la red y el CDN de Playwright, así que no entran en la N3 de
Menairos: se saltan salvo con su variable. La orden, también en el anexo::

    MENAIROS_PRUEBAS_NODE=1 uv run pytest -m node tests/test_entorno_web_real.py

Comprueban lo que los tests con el doble dan por supuesto y en la sesión de T-19 no
se pudo probar sin red: dónde deja Playwright el navegador y su marca
(``INSTALLATION_COMPLETE``; la otra, ``DEPENDENCIES_VALIDATED``, no la escribe con
chromium, #195), que ``install-deps --dry-run`` dice si el sistema lo tiene, y que el
bloqueo oculto de ``npm ci`` casa con el de la plantilla. El navegador va a la
carpeta de Playwright de la máquina, como en ``test_typescript_node_real``.
"""

from pathlib import Path

import pytest
from ayuda_stacks import configuracion, escribir

from menairos import stacks
from menairos.environment import core, web

pytestmark = [pytest.mark.node, pytest.mark.timeout(1800)]

PLANTILLA = "typescript-node"


def test_npm_ci_y_el_navegador_de_verdad(tmp_path: Path) -> None:
    raiz = tmp_path / "web"
    raiz.mkdir()
    escribir(stacks.compose(configuracion("base", PLANTILLA)), raiz)
    plantilla = stacks.load(PLANTILLA)
    assert plantilla.install is not None
    sistema = core.RealSystem()

    def callar(_: str) -> None:
        return None

    npm = web.npm_step(raiz, sistema, False, callar, plantilla)
    assert npm.state == "hecho", npm.detail
    assert web.dependencies_in_place(raiz)
    assert web.npm_step(raiz, sistema, True, callar, plantilla).state == "ok"

    navegadores = plantilla.install.browsers
    instalar = web.browsers_step(raiz, sistema, False, callar, navegadores)
    if instalar.state == "manual":
        # Al sistema le faltan paquetes: es el paso de administrador, con su orden.
        assert instalar.order == web.dependencies_order(navegadores), instalar.detail
        return
    assert instalar.state in ("hecho", "ok"), instalar.detail
    comprobar = web.browsers_step(raiz, sistema, True, callar, navegadores)
    assert comprobar.state == "ok", comprobar.detail
