"""Tests de las tablas de estados de la especificación y de E17 (T-05).

Una tabla de estados es la que tiene una primera cabecera que empieza por «Estado»:
una celda vacía, o con solo un guion, es un error con su documento, su línea y su
columna. Las demás tablas no se miran. Datos sintéticos.
"""

from pathlib import Path

import pytest
from ayuda_spec import proyecto, rellenar

from menairos import markdown, spec_state, spec_tables
from menairos.spec_validation import validate_spec

TABLA = """\
| Estado | Llega un pedido | Se cancela |
| --- | --- | --- |
| Libre | Ocupado | no ocurre |
| Ocupado | igual | Libre |
"""


def _vacias(texto: str) -> list[tuple[int, int, str, str]]:
    return [
        (c.line, c.column, c.header, c.row)
        for c in spec_tables.empty_cells(markdown.parse(texto))
    ]


# ── Qué es una celda vacía ──────────────────────────────────────────────────


def test_una_tabla_completa_no_da_nada() -> None:
    assert _vacias(TABLA) == []


@pytest.mark.parametrize("vacia", ["", " ", "-", " - ", "–", "—"])
def test_una_celda_vacia_o_con_solo_un_guion_da_su_linea_y_su_columna(
    vacia: str,
) -> None:
    texto = TABLA.replace("| Ocupado | no ocurre |", f"| Ocupado |{vacia}|")
    assert _vacias(texto) == [(3, 3, "Se cancela", "Libre")]


def test_la_primera_celda_y_las_demas_se_miran_todas() -> None:
    texto = TABLA.replace("| Libre | Ocupado |", "| - | |")
    assert _vacias(texto) == [
        (3, 1, "Estado", "-"),
        (3, 2, "Llega un pedido", "-"),
    ]


def test_una_fila_con_menos_celdas_que_la_cabecera_tiene_las_que_faltan_vacias() -> (
    None
):
    texto = TABLA.replace("| Ocupado | igual | Libre |", "| Ocupado | igual |")
    assert _vacias(texto) == [(4, 3, "Se cancela", "Ocupado")]


def test_una_celda_con_texto_y_un_guion_dentro_no_esta_vacia() -> None:
    texto = TABLA.replace("no ocurre", "no-ocurre — nunca")
    assert _vacias(texto) == []


def test_una_barra_escapada_es_texto_de_la_celda() -> None:
    texto = TABLA.replace("| Libre | Ocupado | no ocurre |", "| Libre | a \\| b | x |")
    assert _vacias(texto) == []


def test_una_fila_con_solo_barras_escapadas_es_una_celda_con_su_texto() -> None:
    texto = TABLA.replace("| Libre | Ocupado | no ocurre |", "Libre \\| parcial")
    assert _vacias(texto) == [
        (3, 2, "Llega un pedido", "Libre | parcial"),
        (3, 3, "Se cancela", "Libre | parcial"),
    ]


def test_una_tabla_sin_barras_en_los_extremos_se_lee_igual() -> None:
    texto = "Estado | Evento\n--- | ---\nLibre | -\n"
    assert _vacias(texto) == [(3, 2, "Evento", "Libre")]


def test_con_la_cabecera_en_negrita_se_lee_su_texto_visible() -> None:
    texto = "| **Estado** del pedido | Evento |\n| --- | --- |\n| Libre |  |\n"
    assert _vacias(texto) == [(3, 2, "Evento", "Libre")]


# ── Qué no se mira ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "cabecera",
    ["| Pieza | Evento |", "| estado | Evento |", "| Qué Estado | Evento |"],
)
def test_una_tabla_que_no_es_de_estados_no_se_mira(cabecera: str) -> None:
    assert _vacias(f"{cabecera}\n| --- | --- |\n| Libre |  |\n") == []


def test_una_tabla_dentro_de_un_bloque_de_codigo_no_se_mira() -> None:
    texto = "```\n| Estado | Evento |\n| --- | --- |\n| Libre |  |\n```\n"
    assert _vacias(texto) == []


def test_sin_fila_de_delimitadores_no_es_una_tabla() -> None:
    assert _vacias("| Estado | Evento |\n| Libre |  |\n") == []


def test_los_delimitadores_con_otro_numero_de_columnas_no_hacen_una_tabla() -> None:
    assert _vacias("| Estado | Evento |\n| --- |\n| Libre |  |\n") == []


def test_la_tabla_acaba_en_la_primera_linea_en_blanco() -> None:
    texto = TABLA + "\nDespués | |\n"
    assert _vacias(texto) == []


def test_la_tabla_acaba_en_la_primera_linea_sin_barras() -> None:
    assert _vacias(TABLA + "Un párrafo.\n| x | |\n") == []


def test_cada_tabla_se_mira_por_separado() -> None:
    otra = "| Pieza | Evento |\n| --- | --- |\n| A |  |\n"
    texto = otra + "\n" + TABLA.replace("igual", "") + "\n" + otra
    assert _vacias(texto) == [(8, 2, "Llega un pedido", "Ocupado")]


def test_una_tabla_en_una_lista_con_sangria_se_mira() -> None:
    texto = "- Algo:\n\n  | Estado | Evento |\n  | --- | --- |\n  | Libre | |\n"
    assert _vacias(texto) == [(5, 2, "Evento", "Libre")]


def test_la_seccion_de_la_tabla_es_la_ultima_cabecera_anterior() -> None:
    texto = "# Uno\n\n## Los pedidos\n\n" + TABLA.replace("igual", "")
    (celda,) = spec_tables.empty_cells(markdown.parse(texto))
    assert celda.anchor == "los-pedidos"
    assert (
        spec_tables.empty_cells(markdown.parse(TABLA.replace("igual", "")))[0].anchor
        == ""
    )


# ── E17 en spec validar ─────────────────────────────────────────────────────


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    """Un proyecto válido, con las ocho fases escritas y las siete primeras cerradas."""
    raiz = proyecto(tmp_path / "ejemplo")
    estado = spec_state.new_state()
    for fase in range(1, 9):
        rellenar(raiz, fase)
        if fase < 8:
            estado = spec_state.close(estado, fase, f"f{fase}")
    spec_state.write(raiz, estado)
    return raiz


def _e17(raiz: Path) -> list[tuple[str, str, str]]:
    return [
        (e.file, e.path, e.message)
        for e in validate_spec(raiz, 1).errors
        if e.code == "E17"
    ]


def _anadir(raiz: Path, documento: str, texto: str) -> None:
    ruta = raiz / documento
    ruta.write_text(
        ruta.read_text(encoding="utf-8") + "\n## Los pedidos\n\n" + texto,
        encoding="utf-8",
    )


def test_un_proyecto_sin_tablas_de_estados_no_da_e17(raiz: Path) -> None:
    assert _e17(raiz) == []


@pytest.mark.parametrize(
    "documento", ["docs/producto.md", "docs/diseno.md", "docs/specs/hito-1.md"]
)
def test_una_celda_vacia_da_e17_con_el_documento_la_linea_y_la_columna(
    raiz: Path, documento: str
) -> None:
    _anadir(raiz, documento, TABLA.replace("Ocupado | no ocurre", "Ocupado | -"))
    texto = (raiz / documento).read_text(encoding="utf-8").splitlines()
    linea = next(n for n, t in enumerate(texto, 1) if t.startswith("| Libre"))
    assert _e17(raiz) == [
        (
            documento,
            "#los-pedidos",
            f"línea {linea}, columna 3 («Se cancela», fila «Libre»): la celda de la "
            "tabla de estados no dice nada; escribe qué pasa y a qué estado va, "
            "«igual» o «no ocurre»",
        )
    ]


def test_da_un_error_por_cada_celda(raiz: Path) -> None:
    _anadir(raiz, "docs/diseno.md", TABLA.replace("igual", "").replace("Libre |", "|"))
    assert len(_e17(raiz)) == 3


def test_una_tabla_que_no_es_de_estados_no_da_e17(raiz: Path) -> None:
    _anadir(raiz, "docs/diseno.md", "| Pieza | Evento |\n| --- | --- |\n| A | |\n")
    assert _e17(raiz) == []


def test_un_documento_que_no_esta_no_da_e17(raiz: Path) -> None:
    (raiz / "docs/producto.md").unlink()
    assert _e17(raiz) == []


def test_las_tablas_de_otros_documentos_no_se_miran(raiz: Path) -> None:
    (raiz / "docs/notas.md").write_text(
        "| Estado | Evento |\n| --- | --- |\n| A | |\n", encoding="utf-8"
    )
    assert _e17(raiz) == []


def test_las_tablas_de_estados_de_este_repo_estan_completas() -> None:
    repo = Path(__file__).resolve().parents[1]
    errores = [e for e in validate_spec(repo).errors if e.code == "E17"]
    assert errores == []


def test_una_tabla_antes_del_primer_encabezado_da_e17_sin_ancla(raiz: Path) -> None:
    ruta = raiz / "docs/diseno.md"
    antes = ruta.read_text(encoding="utf-8")
    ruta.write_text(TABLA.replace("igual", "-") + "\n" + antes, encoding="utf-8")
    errores = [e for e in validate_spec(raiz, 1).errors if e.code == "E17"]
    assert [(e.file, e.path) for e in errores] == [("docs/diseno.md", "")]
