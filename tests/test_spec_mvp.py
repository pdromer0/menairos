"""Tests del inventario del MVP y de E14 (T-16, hito-0.md 4.2 y 4.5).

E14 avisa de cada elemento de `docs/inventario-mvp.md` que no tiene decisión. Solo
corre en un proyecto en modo MVP, que es el que tiene ese fichero.
"""

import json
import tomllib
from pathlib import Path

import pytest
from ayuda_spec import TOML, proyecto, rellenar

from menairos import markdown, spec_mvp, templates
from menairos.cli import main
from menairos.spec_validation import validate_spec

DATOS = Path(__file__).parent / "data" / "mvp_ejemplo"
INVENTARIO = "docs/inventario-mvp.md"
ENCABEZADOS = "".join(f"## {s}\n\n" for s in spec_mvp.SECTIONS)


def _documento(cuerpo: str) -> markdown.Document:
    """Un inventario con las seis secciones; `cuerpo` va bajo «Funcionalidades»."""
    texto = "# agua\n\n"
    for seccion in spec_mvp.SECTIONS:
        texto += f"## {seccion}\n\n"
        if seccion == "Funcionalidades":
            texto += cuerpo
    return markdown.parse(texto)


def _problemas(cuerpo: str) -> list[str]:
    return [p.message for p in spec_mvp.check(_documento(cuerpo))]


def _elemento(decision: str) -> str:
    return f"- **Apuntar** — suma un vaso. **Decisión:** {decision}\n"


def _con_inventario(raiz: Path, nombre: str) -> Path:
    proyecto(raiz)
    for fase in range(1, 9):
        rellenar(raiz, fase)
    destino = raiz / INVENTARIO
    destino.write_text(
        (DATOS / nombre).read_text(encoding="utf-8"), encoding="utf-8", newline="\n"
    )
    return raiz


def _e14(raiz: Path) -> list[tuple[str, str]]:
    informe = validate_spec(raiz, 1)
    return [(e.path, e.message) for e in informe.errors if e.code == "E14"]


# ── Las decisiones válidas y las que no ─────────────────────────────────────


@pytest.mark.parametrize(
    "decision",
    ["mantener", "cambiar: pasa a otra base", "descartar: ya no hace falta"],
)
def test_una_decision_valida_no_da_problemas(decision: str) -> None:
    assert _problemas(_elemento(decision)) == []


def test_mantener_con_motivo_tambien_vale() -> None:
    assert _problemas(_elemento("mantener: funciona")) == []


def test_pendiente_es_un_elemento_sin_decidir() -> None:
    assert _problemas(_elemento("pendiente")) == [
        "el elemento «Apuntar — suma un vaso.» (línea 9) está sin decidir: "
        "mantener, cambiar: motivo o descartar: motivo"
    ]


def test_un_hueco_vacio_es_un_elemento_sin_decidir() -> None:
    assert "está sin decidir" in _problemas("- **Apuntar** — suma. **Decisión:**\n")[0]


@pytest.mark.parametrize("decision", ["cambiar", "descartar", "cambiar:", "cambiar:  "])
def test_cambiar_y_descartar_piden_motivo(decision: str) -> None:
    mensajes = _problemas(_elemento(decision))
    assert len(mensajes) == 1
    assert "sin motivo" in mensajes[0]


@pytest.mark.parametrize("decision", ["quizá", "Mantener", "mantener todo", "TODO"])
def test_un_valor_ajeno_no_vale(decision: str) -> None:
    mensajes = _problemas(_elemento(decision))
    assert len(mensajes) == 1
    assert "una decisión que no vale" in mensajes[0]


def test_un_elemento_sin_hueco_se_dice() -> None:
    mensajes = _problemas("- **Apuntar** — suma un vaso.\n")
    assert mensajes == [
        "el elemento «Apuntar — suma un vaso.» (línea 9) no tiene su hueco "
        "«**Decisión:**»"
    ]


def test_dos_huecos_en_un_elemento_se_dicen() -> None:
    texto = "- **A** — x. **Decisión:** mantener **Decisión:** mantener\n"
    assert "tiene 2 huecos" in _problemas(texto)[0]


def test_el_hueco_puede_ir_en_una_linea_de_continuacion() -> None:
    texto = "- **Apuntar** — suma un vaso\n  y lo guarda. **Decisión:** mantener\n"
    assert _problemas(texto) == []


def test_cada_elemento_se_comprueba_por_separado_y_en_orden() -> None:
    texto = _elemento("mantener") + _elemento("pendiente") + _elemento("quizá")
    lineas = [m.split("línea ")[1].split(")")[0] for m in _problemas(texto)]
    assert lineas == ["10", "11"]


# ── Qué es un elemento ──────────────────────────────────────────────────────


def test_un_punto_anidado_no_es_un_elemento() -> None:
    texto = _elemento("mantener") + "  - detalle sin hueco\n  - otro detalle\n"
    assert _problemas(texto) == []
    assert len(spec_mvp.elements(_documento(texto))) == 1


def test_el_hueco_de_un_punto_anidado_no_decide_al_padre() -> None:
    texto = "- **Apuntar** — suma.\n  - **Decisión:** mantener\n"
    assert "no tiene su hueco" in _problemas(texto)[0]


def test_una_lista_dentro_de_un_bloque_de_codigo_no_cuenta() -> None:
    texto = _elemento("mantener") + "\n```\n- **X** — sin hueco\n```\n"
    assert _problemas(texto) == []


def test_una_lista_dentro_de_un_comentario_html_no_cuenta() -> None:
    texto = _elemento("mantener") + "\n<!--\n- **X** — sin hueco\n-->\n"
    assert _problemas(texto) == []


def test_un_comentario_en_una_sola_linea_no_cuenta() -> None:
    assert _problemas(_elemento("mantener") + "<!-- - **X** — sin hueco -->\n") == []


def test_un_comentario_de_varias_lineas_no_cuenta_ni_mueve_las_lineas() -> None:
    comentario = "<!-- nota\n- elemento\n\nfin --> resto\n"
    texto = _elemento("mantener") + comentario + _elemento("mantener")
    elementos = spec_mvp.elements(_documento(texto))
    assert [(e.line, e.text) for e in elementos] == [
        (9, "**Apuntar** — suma un vaso."),
        (14, "**Apuntar** — suma un vaso."),
    ]


def test_un_comentario_sin_cerrar_tapa_el_resto_de_la_seccion() -> None:
    texto = _elemento("mantener") + "<!-- sin cerrar\n- elemento\n"
    assert _problemas(texto) == []
    assert len(spec_mvp.elements(_documento(texto))) == 1


def test_un_comentario_abierto_en_un_bloque_de_codigo_no_tapa_nada() -> None:
    codigo = "\n```\n<!--\n```\n"
    texto = _elemento("mantener") + codigo + _elemento("mantener")
    assert [e.line for e in spec_mvp.elements(_documento(texto))] == [9, 14]


def test_el_texto_de_un_parrafo_no_es_un_elemento() -> None:
    assert _problemas(_elemento("mantener") + "\nUn párrafo sin lista.\n") == []


def test_una_seccion_sin_elementos_es_valida_si_otra_los_tiene() -> None:
    documento = _documento(_elemento("mantener"))
    assert spec_mvp.check(documento) == []
    assert [e.section for e in spec_mvp.elements(documento)] == ["Funcionalidades"]


def test_las_listas_de_fuera_de_las_seis_secciones_no_cuentan() -> None:
    texto = "# agua\n\n- **Fuera** — sin hueco\n\n## Notas\n\n- otra\n\n" + ENCABEZADOS
    texto += _elemento("mantener")
    assert spec_mvp.check(markdown.parse(texto)) == []


# ── Las secciones ───────────────────────────────────────────────────────────


def test_un_inventario_sin_ningun_elemento_es_un_problema() -> None:
    assert [p.message for p in spec_mvp.check(markdown.parse(ENCABEZADOS))] == [
        "el inventario no tiene ningún elemento: un punto de lista con su hueco "
        "«**Decisión:** pendiente» bajo cada sección"
    ]


def test_falta_una_seccion() -> None:
    texto = ENCABEZADOS.replace("## Datos\n\n", "") + _elemento("mantener")
    assert [p.message for p in spec_mvp.check(markdown.parse(texto))] == [
        "falta la sección «Datos»"
    ]


def test_una_seccion_repetida_se_dice_con_su_ancla() -> None:
    texto = ENCABEZADOS + "## Datos\n\n" + _elemento("mantener")
    [problema] = spec_mvp.check(markdown.parse(texto))
    assert problema.anchor == "datos-1"
    assert "la sección «Datos» está repetida: líneas 7 y 13" in problema.message


def test_un_elemento_de_una_seccion_repetida_se_comprueba() -> None:
    texto = ENCABEZADOS + "## Datos\n\n" + _elemento("pendiente")
    assert any(
        "sin decidir" in p.message for p in spec_mvp.check(markdown.parse(texto))
    )


def test_el_problema_de_un_elemento_lleva_el_ancla_de_su_seccion() -> None:
    [problema] = spec_mvp.check(_documento(_elemento("pendiente")))
    assert problema.anchor == "funcionalidades"


def test_el_nombre_largo_se_acorta() -> None:
    texto = f"- **{'x' * 80}** — a. **Decisión:** pendiente\n"
    mensaje = _problemas(texto)[0]
    assert "x" * 49 + "…»" in mensaje
    assert "x" * 50 not in mensaje


# ── La plantilla ────────────────────────────────────────────────────────────


def test_la_plantilla_recien_escrita_solo_pide_elementos() -> None:
    valores = templates.values(tomllib.loads(TOML), {"fecha": "2026-11-30"})
    texto = templates.render("inventario-mvp.md", valores)
    problemas = [p.message for p in spec_mvp.check(markdown.parse(texto))]
    assert problemas == [
        "el inventario no tiene ningún elemento: un punto de lista con su hueco "
        "«**Decisión:** pendiente» bajo cada sección"
    ]


def test_el_ejemplo_de_la_plantilla_no_cuenta_como_elemento() -> None:
    """El formato va en una cita con un ejemplo entre comillas invertidas."""
    texto = (
        DATOS.parents[2] / "src/menairos/plantillas/docs/inventario-mvp.md"
    ).read_text(encoding="utf-8")
    assert spec_mvp.elements(markdown.parse(texto)) == []


# ── Los datos de test: un MVP de ejemplo ────────────────────────────────────


def test_el_inventario_completo_del_ejemplo_tiene_ocho_elementos_decididos() -> None:
    documento = markdown.parse((DATOS / "inventario-completo.md").read_text("utf-8"))
    por_seccion = [e.section for e in spec_mvp.elements(documento)]
    assert por_seccion == [
        "Estructura",
        "Estructura",
        "Stack detectado",
        "Funcionalidades",
        "Funcionalidades",
        "Datos",
        "Calidad",
        "Riesgos",
    ]
    assert spec_mvp.check(documento) == []


def test_e14_detecta_el_elemento_sin_decidir_del_mvp_de_ejemplo(tmp_path: Path) -> None:
    # Criterio 3 de T-16.
    raiz = _con_inventario(tmp_path / "agua", "inventario-sin-decidir.md")
    [(ruta, mensaje)] = _e14(raiz)
    assert ruta == "#datos"
    assert mensaje == (
        "el elemento «vasos.txt — un número por fichero, sin fecha.» (línea 21) está "
        "sin decidir: mantener, cambiar: motivo o descartar: motivo"
    )


def test_con_el_inventario_completo_no_hay_e14(tmp_path: Path) -> None:
    raiz = _con_inventario(tmp_path / "agua", "inventario-completo.md")
    assert _e14(raiz) == []
    assert validate_spec(raiz, 1).errors == ()


def test_e14_es_un_error_y_la_cli_sale_con_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _con_inventario(tmp_path / "agua", "inventario-sin-decidir.md")
    codigo = main(["spec", "validar", "--hito", "1", "--json", "--raiz", str(raiz)])
    datos = json.loads(capsys.readouterr().out)
    assert codigo == 1
    assert datos["ok"] is False
    [error] = datos["errores"]
    assert (error["codigo"], error["fichero"], error["ruta"]) == (
        "E14",
        INVENTARIO,
        "#datos",
    )


def test_e14_no_corre_sin_inventario_aunque_el_proyecto_tenga_de_todo(
    tmp_path: Path,
) -> None:
    raiz = _con_inventario(tmp_path / "agua", "inventario-sin-decidir.md")
    (raiz / INVENTARIO).unlink()
    assert _e14(raiz) == []


def test_e14_no_impide_el_resto_de_comprobaciones(tmp_path: Path) -> None:
    raiz = _con_inventario(tmp_path / "agua", "inventario-sin-decidir.md")
    (raiz / "docs/abiertas.md").write_text("# Abiertas\n\n### Un punto\n", "utf-8")
    codigos = {e.code for e in validate_spec(raiz, 1).errors}
    assert codigos == {"E11", "E14"}


def test_un_inventario_ilegible_es_e14(tmp_path: Path) -> None:
    raiz = _con_inventario(tmp_path / "agua", "inventario-completo.md")
    (raiz / INVENTARIO).write_bytes(b"\xff\xfe\x00 no es utf-8")
    [(ruta, mensaje)] = _e14(raiz)
    assert ruta == ""
    assert mensaje


def test_el_propio_repo_de_menairos_no_tiene_inventario_ni_e14() -> None:
    raiz = Path(__file__).resolve().parents[1]
    assert not (raiz / INVENTARIO).exists()
    assert not [e for e in validate_spec(raiz, 0).errors if e.code == "E14"]


def test_una_lista_numerada_tambien_son_elementos() -> None:
    """Un `1.` al principio de línea no se cuela dentro del elemento anterior."""
    texto = (
        "1. **Apuntar** — suma. **Decisión:** pendiente\n"
        "2) **Guardar** — x. **Decisión:** mantener\n"
    )
    elementos = spec_mvp.elements(_documento(texto))
    assert [e.holes for e in elementos] == [("pendiente",), ("mantener",)]
    assert len(_problemas(texto)) == 1
    assert "sin decidir" in _problemas(texto)[0]


def test_un_numerado_tras_un_punto_no_le_da_un_segundo_hueco() -> None:
    texto = _elemento("mantener") + "1. **Otro** — x. **Decisión:** mantener\n"
    assert _problemas(texto) == []


@pytest.mark.parametrize("linea", ["* * *", "- - -", "***", "---", "___", "- -  -  -"])
def test_una_linea_horizontal_no_es_un_elemento(linea: str) -> None:
    texto = _elemento("mantener") + f"\n{linea}\n"
    assert _problemas(texto) == []
    assert len(spec_mvp.elements(_documento(texto))) == 1
