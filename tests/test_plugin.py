"""Tests del marketplace y del manifiesto del plugin."""

import json
from importlib.metadata import version
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
MARKETPLACE = RAIZ / ".claude-plugin" / "marketplace.json"
PLUGIN = RAIZ / "plugin" / ".claude-plugin" / "plugin.json"


def _leer_json(ruta: Path) -> dict[str, Any]:
    """Lee un fichero JSON y comprueba que su raíz es un objeto."""
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    assert isinstance(datos, dict), f"{ruta} no es un objeto JSON"
    return datos


def test_marketplace_es_json_valido_con_sus_campos_obligatorios() -> None:
    """marketplace.json tiene name, owner.name y plugins, cada uno con name y source."""
    marketplace = _leer_json(MARKETPLACE)
    assert marketplace["name"]
    assert marketplace["owner"]["name"]
    plugins = marketplace["plugins"]
    assert isinstance(plugins, list) and plugins
    for entrada in plugins:
        assert entrada["name"]
        assert entrada["source"]


def test_plugin_json_es_json_valido_con_sus_campos_obligatorios() -> None:
    """plugin.json tiene name, description y author.name."""
    plugin = _leer_json(PLUGIN)
    assert plugin["name"]
    assert plugin["description"]
    assert plugin["author"]["name"]


def test_la_entrada_del_marketplace_se_llama_como_el_plugin() -> None:
    """La entrada del marketplace lleva el mismo name que plugin.json."""
    entrada = _leer_json(MARKETPLACE)["plugins"][0]
    assert entrada["name"] == _leer_json(PLUGIN)["name"]


def test_el_source_de_la_entrada_existe_y_contiene_el_plugin() -> None:
    """El source es relativo (./), existe y contiene .claude-plugin/plugin.json."""
    source = _leer_json(MARKETPLACE)["plugins"][0]["source"]
    assert isinstance(source, str) and source.startswith("./")
    carpeta = RAIZ / source
    assert carpeta.is_dir()
    assert (carpeta / ".claude-plugin" / "plugin.json").resolve() == PLUGIN


def test_la_version_del_plugin_es_la_del_paquete() -> None:
    """plugin.json fija la versión del paquete, y el marketplace no fija ninguna (T-28).

    Con una fija, Claude Code solo actualiza el plugin de un proyecto cuando sube
    (code.claude.com/docs/en/plugins/loading, «Versions and updates»): cada versión
    nueva la sube en pyproject.toml y en plugin.json. Hasta la 3.0.0 no la llevaba,
    y la versión era el commit (T-22).
    """
    assert _leer_json(PLUGIN)["version"] == version("menairos")
    assert "version" not in _leer_json(MARKETPLACE)["plugins"][0]
