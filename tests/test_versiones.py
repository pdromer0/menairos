"""Tests de `docs/versiones.md`: una sección por versión, la más reciente arriba."""

import json
import re
import tomllib
from pathlib import Path

import pytest

from menairos.schemas import SCHEMA_NAMES, SchemaName, load_schema

RAIZ = Path(__file__).resolve().parents[1]
VERSIONES = RAIZ / "docs" / "versiones.md"
RELEASE_3_0_0 = "https://github.com/pdromer0/menairos/releases/tag/v3.0.0"


def _texto() -> str:
    return VERSIONES.read_text(encoding="utf-8")


def _secciones() -> dict[str, str]:
    partes = re.split(r"^## (v\d+\.\d+\.\d+)\n", _texto(), flags=re.MULTILINE)
    return dict(zip(partes[1::2], partes[2::2], strict=True))


def _clave(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in version.removeprefix("v").split("."))


def test_una_seccion_por_version_y_la_mas_reciente_arriba() -> None:
    versiones = list(_secciones())
    assert len(versiones) == len(set(versiones))
    assert versiones == sorted(versiones, key=_clave, reverse=True)
    assert {"v3.1.0", "v3.0.1", "v3.0.0"} <= set(versiones)


def test_la_v3_0_0_enlaza_su_release() -> None:
    assert RELEASE_3_0_0 in _secciones()["v3.0.0"]


def test_la_v3_0_1_lleva_las_lineas_del_pr_71_y_las_de_este_parche() -> None:
    parche = _secciones()["v3.0.1"]
    for frase in (
        "hacen el push solo en su llamada",
        "crea la rama y pone `en-curso` en órdenes separadas",
        "con un 2xx que no es JSON ya no se da por fallida",
        "se reintenta como el que agota el tiempo",
        "sustituye sin preguntar un `.gitignore`",
        "admite `nota: …` en una 👁 marcada `[x]` (#63)",
        "no escapa el código del título de un ADR",
        "abre sola el PR que marca la especificación como publicada",
        "no deja ficheros sin seguimiento",
        "la sesión tiene que abrirse en la carpeta del proyecto (#61)",
        "Seis reglas `deny` nuevas para el push",
        "`docs/manual.md`",
        "lo que verificó T-26",
    ):
        assert frase in parche, frase


def test_el_readme_enlaza_versiones_md() -> None:
    readme = (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "(docs/versiones.md)" in readme


def _version_del_paquete() -> str:
    texto = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    encontrada = re.search(r'^version = "([^"]+)"', texto, re.MULTILINE)
    assert encontrada is not None
    return encontrada[1]


def test_la_version_mas_reciente_es_la_del_paquete() -> None:
    assert next(iter(_secciones())) == f"v{_version_del_paquete()}"


def test_menairos_toml_del_repo_lleva_la_version_del_paquete() -> None:
    """El repo usa la versión publicada que construye (T-01 del H1, T-01-D3).

    Entre la subida del paquete y su publicación, también la anterior, la última
    publicada: la segunda sección de ``versiones.md`` (P8 de T-21).
    """
    texto = (RAIZ / "menairos.toml").read_text(encoding="utf-8")
    encontrada = re.search(r'^version = "([^"]+)"', texto, re.MULTILINE)
    assert encontrada is not None
    publicada = list(_secciones())[1].removeprefix("v")
    assert encontrada[1] in {_version_del_paquete(), publicada}


def test_el_manual_describe_la_version_del_paquete() -> None:
    manual = (RAIZ / "docs" / "manual.md").read_text(encoding="utf-8")
    version = _version_del_paquete()
    assert manual.startswith(f"# Menairos v{version} — manual de usuario")
    assert f"menairos@v{version}" in manual
    assert f"menairos#v{version}" in manual
    assert not re.search(r"@v(?!" + re.escape(version) + r")\d", manual)


def test_el_lock_lleva_la_version_del_paquete() -> None:
    lock = (RAIZ / "uv.lock").read_text(encoding="utf-8")
    assert f'name = "menairos"\nversion = "{_version_del_paquete()}"' in lock


@pytest.mark.parametrize("esquema", SCHEMA_NAMES)
def test_el_id_de_cada_esquema_apunta_a_la_etiqueta_de_la_version(
    esquema: SchemaName,
) -> None:
    """Con el `$id` ligado a la versión, al subirla cambian juntos `pyproject.toml`,
    `plugin.json`, `menairos.toml` y el `$id` de los esquemas (T-02 del H1)."""
    esperado = (
        "https://raw.githubusercontent.com/pdromer0/menairos/"
        f"v{_version_del_paquete()}/src/menairos/esquemas/{esquema}.schema.json"
    )
    assert load_schema(esquema)["$id"] == esperado


def test_el_manual_y_el_diseno_dicen_que_el_id_sube_con_la_version() -> None:
    manual = (RAIZ / "docs" / "manual.md").read_text(encoding="utf-8")
    diseno = (RAIZ / "docs" / "diseno.md").read_text(encoding="utf-8")
    for texto in (manual, diseno):
        assert "`$id` de los esquemas" in texto


def test_la_primera_seccion_es_la_version_de_pyproject_y_de_plugin_json() -> None:
    """T-20: los tres sitios de la versión a publicar dicen lo mismo."""
    pyproject = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    plugin = json.loads(
        (RAIZ / "plugin" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    version = pyproject["project"]["version"]
    assert plugin["version"] == version
    assert next(iter(_secciones())) == f"v{version}"


def test_la_v3_1_0_avisa_del_e15_de_las_paradas_y_de_que_no_lleva_licencia() -> None:
    texto = _secciones()["v3.1.0"]
    for frase in (
        "https://github.com/pdromer0/menairos/releases/tag/v3.1.0",
        "el aviso **E15 cubre también las paradas**",
        "una parada `abierto` pone en rojo `menairos spec validar` (y la N3)",
        "sin `license` ni `LICENSE`",
        "antes de abrirlo a otros usuarios",
        "`menairos entorno actions`",
    ):
        assert frase in texto, frase
    proyecto = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    if proyecto["project"]["version"] == "3.1.0":
        # Solo mientras la versión es la 3.1.0: la licencia se decide después.
        assert not (RAIZ / "LICENSE").exists()
        assert "license" not in proyecto["project"]
