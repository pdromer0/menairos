"""Las plantillas de stack y los lectores de ``politica`` (#192).

``politica`` lee los ficheros de dependencias de cada PR con los lectores de
``pr_policy.READERS`` y ``pr_policy.SETTINGS``; un fichero que no puede leer retiene
todos los PR del proyecto. La plantilla ``typescript-node`` escribió un alias de YAML
que ``_NoAliases`` rechaza, y ningún test cruzaba las plantillas con los lectores.

Aquí se genera cada plantilla de lenguaje con ``base`` y cada combinación de ellas, y
sus ficheros se pasan por todos los lectores: ninguno puede lanzar ``_Unreadable``. Las
combinaciones salen de las plantillas que hay, sin listas ni recuentos fijos. Datos
sintéticos.
"""

import itertools
from collections.abc import Sequence
from importlib.resources.abc import Traversable
from pathlib import Path

import pytest
import yaml
from ayuda_stacks import (
    configuracion,
    escribir,
    git,
    manifiesto_lenguaje,
    partes,
    plantilla,
)

from menairos import pr_policy, stacks

BASE = "base"
PRE_COMMIT = ".pre-commit-config.yaml"
LENGUAJE = next(n for n in stacks.available() if stacks.load(n).kind == "lenguaje")


def _combinaciones() -> list[tuple[str, ...]]:
    """``base`` con cada subconjunto no vacío de las plantillas de lenguaje."""
    nombres = stacks.available()
    lenguajes = [n for n in nombres if stacks.load(n).kind == "lenguaje"]
    return [
        (BASE, *subconjunto)
        for tamano in range(1, len(lenguajes) + 1)
        for subconjunto in itertools.combinations(lenguajes, tamano)
    ]


def _cabeza(
    raiz: Path,
    plantillas: Sequence[str],
    roots: Sequence[Traversable] = (stacks.PACKAGE_ROOT,),
    cambios: dict[str, str] | None = None,
) -> tuple[str, str, list[str]]:
    """Un repo con un commit vacío (la base) y otro con el proyecto generado."""
    raiz.mkdir(parents=True, exist_ok=True)
    compuesto = stacks.compose(configuracion(*plantillas), roots)
    git(raiz, "init", "-q", "-b", "main")
    git(raiz, "commit", "-q", "--allow-empty", "-m", "base")
    base = git(raiz, "rev-parse", "HEAD").strip()
    escribir(compuesto, raiz)
    for ruta, texto in (cambios or {}).items():
        (raiz / ruta).write_text(texto, encoding="utf-8")
    git(raiz, "add", "-A")
    git(raiz, "commit", "-q", "-m", "proyecto")
    return base, git(raiz, "rev-parse", "HEAD").strip(), sorted(compuesto)


def _leer(
    raiz: Path,
    plantillas: Sequence[str],
    base: str,
    cabeza: str,
    ficheros: list[str],
) -> None:
    """Cada lector de las plantillas: una excepción es un fichero ilegible."""
    for nombre in plantillas:
        for lectores in (pr_policy.READERS, pr_policy.SETTINGS):
            lector = lectores.get(nombre)
            if lector is not None:
                lector(raiz, base, cabeza, ficheros)


@pytest.mark.parametrize("plantillas", _combinaciones(), ids="+".join)
def test_lo_que_genera_cada_combinacion_lo_lee_politica(
    tmp_path: Path, plantillas: tuple[str, ...]
) -> None:
    base, cabeza, ficheros = _cabeza(tmp_path, plantillas)
    _leer(tmp_path, plantillas, base, cabeza, ficheros)


def test_las_combinaciones_incluyen_todas_las_plantillas_de_lenguaje() -> None:
    """El cálculo no se queda corto: cada lenguaje y todos juntos salen."""
    lenguajes = {n for n in stacks.available() if stacks.load(n).kind == "lenguaje"}
    combinaciones = _combinaciones()
    assert {n for c in combinaciones for n in c} == lenguajes | {BASE}
    assert max(combinaciones, key=len) == (BASE, *sorted(lenguajes))


def test_un_alias_de_yaml_en_una_plantilla_nueva_lo_atrapa_el_test(
    tmp_path: Path,
) -> None:
    """Control: con un alias en lo generado, el mismo montaje da un fichero ilegible."""
    hooks = (
        "repos:\n  - repo: local\n    hooks:\n"
        "      - id: a\n        name: a\n        entry: a\n        language: system\n"
        "        files: &x ^x/\n"
        "      - id: b\n        name: b\n        entry: b\n        language: system\n"
        "        files: *x\n"
    )
    carpeta = tmp_path / "plantillas"
    plantilla(
        carpeta,
        "con-alias",
        manifiesto_lenguaje("con-alias", fusionables=f'["{PRE_COMMIT}"]'),
        {**partes("con-alias"), f"{PRE_COMMIT}.plantilla": hooks},
    )
    roots = (stacks.PACKAGE_ROOT, carpeta)
    plantillas = (BASE, "con-alias")
    base, cabeza, ficheros = _cabeza(tmp_path / "proyecto", plantillas, roots)
    with pytest.raises(pr_policy._Unreadable, match=PRE_COMMIT):  # pyright: ignore[reportPrivateUsage]
        _leer(tmp_path / "proyecto", plantillas, base, cabeza, ficheros)


def test_un_alias_en_el_fichero_generado_es_ilegible(tmp_path: Path) -> None:
    """Control: el fichero generado sí se lee, y un alias suyo lo rompe."""
    sano = _cabeza(tmp_path / "sano", (BASE, LENGUAJE))
    _leer(tmp_path / "sano", (BASE, LENGUAJE), *sano)
    texto = "repos:\n  - repo: local\n    hooks:\n      - id: a\n        files: &x y\n"
    texto += "      - id: b\n        files: *x\n"
    malo = _cabeza(tmp_path / "malo", (BASE, LENGUAJE), cambios={PRE_COMMIT: texto})
    with pytest.raises(pr_policy._Unreadable, match=PRE_COMMIT):  # pyright: ignore[reportPrivateUsage]
        _leer(tmp_path / "malo", (BASE, LENGUAJE), *malo)


def test_las_dos_reglas_de_biome_llevan_la_misma_lista_de_ficheros() -> None:
    """Sin ancla, la lista está escrita dos veces: que no se separen."""
    texto = stacks.load("typescript-node").files[PRE_COMMIT]
    hooks = {
        hook["id"]: hook["files"]
        for repo in yaml.safe_load(texto)["repos"]
        for hook in repo["hooks"]
        if hook["id"] in ("biome-format", "biome-check")
    }
    assert sorted(hooks) == ["biome-check", "biome-format"]
    assert hooks["biome-format"] == hooks["biome-check"]
