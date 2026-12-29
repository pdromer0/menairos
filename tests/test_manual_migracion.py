"""Las guías «Pasar un proyecto a la v3.2.0» y «a la v3.2.1» del manual (#213): lo que
dicen que hay que cambiar a mano es lo que la CLI y la plantilla dicen que hay."""

import re
from pathlib import Path

from menairos import inert_keys

RAIZ = Path(__file__).resolve().parents[1]
MANUAL = RAIZ / "docs" / "manual.md"
PLANTILLA_AGENTS = (
    RAIZ
    / "src"
    / "menairos"
    / "plantillas"
    / "stacks"
    / "base"
    / "ficheros"
    / "AGENTS.md.plantilla"
)


def _seccion(titulo: str) -> str:
    texto = MANUAL.read_text(encoding="utf-8")
    resto = texto.split(f"\n## {titulo}\n", 1)[1]
    return re.split(r"^## ", resto, flags=re.MULTILINE)[0]


def _una_linea(texto: str) -> str:
    return " ".join(texto.split())


def test_la_guia_de_la_v3_2_0_cubre_e17_a07_y_la_seccion_tests() -> None:
    guia = _una_linea(_seccion("Pasar un proyecto a la v3.2.0"))
    assert "(E17)" in guia and "«No ocurre»" in guia
    assert "«—»" in guia
    assert "A07" in guia
    for modulo in sorted(inert_keys.INERT_MODULES):
        assert f"`modulos.{modulo}`" in guia, modulo
    assert "sección «Tests»" in guia and "paso 6" in guia


def test_la_seccion_tests_de_la_guia_es_la_de_la_plantilla_base() -> None:
    plantilla = _una_linea(PLANTILLA_AGENTS.read_text(encoding="utf-8"))
    tests = plantilla.split("## Tests ", 1)[1].split(" ## ", 1)[0]
    regla = "lo que un test comprueba y depende de otras tareas"
    assert regla in tests.lower()
    assert regla in _una_linea(_seccion("Pasar un proyecto a la v3.2.0")).lower()


def test_la_guia_de_la_v3_2_1_va_entre_la_de_la_v3_2_0_y_los_problemas() -> None:
    titulos = re.findall(r"^## (.+)$", MANUAL.read_text(encoding="utf-8"), re.M)
    esta = titulos.index("Pasar un proyecto a la v3.2.1")
    assert titulos.index("Pasar un proyecto a la v3.2.0") < esta
    assert esta < titulos.index("Solución de problemas")


def test_la_guia_de_la_v3_2_1_pide_cli_y_plugin_juntos_la_version_y_los_finos() -> None:
    guia = _una_linea(_seccion("Pasar un proyecto a la v3.2.1"))
    assert "**CLI y plugin, juntos**" in guia
    assert '`version = "3.2.1"`' in guia
    assert "`menairos entorno actions`, y en un PR tuyo" in guia
    assert "no llega ningún arreglo del modo automático" in guia
    assert "fijados al commit anterior" in guia


def test_la_guia_de_la_v3_2_1_explica_209_210_y_212() -> None:
    guia = _una_linea(_seccion("Pasar un proyecto a la v3.2.1"))
    for numero in ("#209", "#210", "#212"):
        assert numero in guia, numero
    assert "Lo que cambia sin tocar nada" in guia
    assert "Lo que cambia al regenerar los workflows finos" in guia


def test_la_fila_del_repaso_cuenta_que_un_fallo_lo_lanza_sin_esperar_al_cron() -> None:
    lineas = MANUAL.read_text(encoding="utf-8").splitlines()
    fila = next(
        x for x in lineas if x.startswith("| El repaso tarda horas en llegar |")
    )
    assert "Desde la v3.2.1" in fila and "`failure`" in fila
    assert "`cuota-agotada` y `sin-arrancar`" in fila


def test_el_manual_ya_no_lista_los_enlaces_de_npm_como_problema_conocido() -> None:
    texto = MANUAL.read_text(encoding="utf-8")
    assert "un enlace a un miembro de workspace de npm no se retiene" not in texto


def test_publicar_un_parche_no_sube_menairos_toml_con_el_ultimo_pr() -> None:
    """Sin etiqueta, `menairos sesion version` rechaza los workflows finos (#213)."""
    paso = next(
        linea
        for linea in MANUAL.read_text(encoding="utf-8").splitlines()
        if linea.startswith("3. **El último PR sube la versión**")
    )
    assert "la versión de `menairos.toml` del repo, el `$id`" not in paso
    assert "**La versión de `menairos.toml` del repo no sube aquí:**" in paso
    assert "`menairos sesion version`" in paso
