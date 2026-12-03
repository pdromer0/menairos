"""Tests de `docs/versiones.md`: una sección por versión, la más reciente arriba."""

import re
from pathlib import Path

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
    assert {"v3.0.1", "v3.0.0"} <= set(versiones)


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
