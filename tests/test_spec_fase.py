"""Tests de `menairos spec estado` y `menairos spec fase` (T-15, hito-0.md 4.2 y 4.4).

Cada test construye un proyecto con `ayuda_spec.proyecto` y llama a la CLI como
la llamaría la skill. El formato de lo que escribe cada fase es el de 4.2.
"""

import json
from pathlib import Path

import pytest
from ayuda_spec import ADR, TAREAS, TOML, proyecto, rellenar

from menairos import markdown, spec_phases, spec_state
from menairos.cli import main
from menairos.spec_state import CLOSED, PENDING, TO_REVIEW


def _cli(
    capsys: pytest.CaptureFixture[str], raiz: Path, *argumentos: str
) -> tuple[int, str, str]:
    codigo = main([*argumentos, "--raiz", str(raiz)])
    fuera = capsys.readouterr()
    return codigo, fuera.out, fuera.err


def _cerrar(
    capsys: pytest.CaptureFixture[str], raiz: Path, fase: int
) -> tuple[int, str, str]:
    return _cli(
        capsys, raiz, "spec", "fase", "cerrar", str(fase), "--resumen", f"f{fase}"
    )


def _hasta(raiz: Path, capsys: pytest.CaptureFixture[str], fase: int) -> None:
    for n in range(1, fase + 1):
        rellenar(raiz, n)
        assert _cerrar(capsys, raiz, n)[0] == 0


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    return proyecto(tmp_path / "ejemplo")


# ── spec estado ─────────────────────────────────────────────────────────────


def test_estado_de_un_proyecto_nuevo(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    codigo, fuera, error = _cli(capsys, raiz, "spec", "estado")
    assert (codigo, error) == (0, "")
    assert "Fase actual: 1 · Visión y problema" in fuera
    assert "Pendientes: 2, 3, 4, 5, 6, 7, 8." in fuera
    assert "Aprobada: no · Publicada: no" in fuera


def test_estado_en_json(capsys: pytest.CaptureFixture[str], raiz: Path) -> None:
    _hasta(raiz, capsys, 2)
    codigo, fuera, _ = _cli(capsys, raiz, "spec", "estado", "--json")
    datos = json.loads(fuera)
    assert codigo == 0
    assert datos["fase_actual"] == 3
    assert datos["nombre"] == "Alcance y restricciones"
    assert datos["cerradas"] == [1, 2]
    assert datos["a_revisar"] == []
    assert datos["completa"] is False
    assert (datos["aprobada"], datos["publicada"]) == (None, None)
    assert [f["estado"] for f in datos["fases"]] == [CLOSED] * 2 + [PENDING] * 6
    assert datos["fases"][0]["resumen"] == "f1"


def test_estado_con_las_ocho_cerradas(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    _hasta(raiz, capsys, 8)
    _, fuera, _ = _cli(capsys, raiz, "spec", "estado")
    assert "las ocho están cerradas" in fuera
    datos = json.loads(_cli(capsys, raiz, "spec", "estado", "--json")[1])
    assert (datos["fase_actual"], datos["nombre"], datos["completa"]) == (9, None, True)


def test_estado_sin_fichero_sale_con_2_y_no_escribe_en_la_salida(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    codigo, fuera, error = _cli(capsys, tmp_path, "spec", "estado", "--json")
    assert (codigo, fuera) == (2, "")
    assert "spec nuevo" in error


def test_estado_roto_sale_con_2(capsys: pytest.CaptureFixture[str], raiz: Path) -> None:
    (raiz / spec_state.STATE_FILE).write_text("version = 2\n", encoding="utf-8")
    codigo, fuera, error = _cli(capsys, raiz, "spec", "estado")
    assert (codigo, fuera) == (2, "")
    assert "«version»" in error


def test_estado_tras_un_clear_dice_donde_se_quedo(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    # Criterio 3: tras un /clear, spec estado da la fase y lo cerrado con su resumen.
    _hasta(raiz, capsys, 4)
    _, fuera, _ = _cli(capsys, raiz, "spec", "estado")
    assert "Fase actual: 5 · Arquitectura y datos" in fuera
    assert "Cerradas (4):" in fuera
    assert "4 · Stack y coste: f4" in fuera


# ── spec fase cerrar ────────────────────────────────────────────────────────


def test_cerrar_sin_escribir_nada_dice_que_falta_y_no_cambia_el_estado(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    antes = (raiz / spec_state.STATE_FILE).read_text(encoding="utf-8")
    codigo, fuera, error = _cerrar(capsys, raiz, 1)
    assert (codigo, fuera) == (1, "")
    assert "no se puede cerrar todavía (2)" in error
    assert "docs/producto.md: la sección «Visión» (línea" in error
    assert (raiz / spec_state.STATE_FILE).read_text(encoding="utf-8") == antes


def test_cerrar_con_lo_escrito_actualiza_el_estado(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    rellenar(raiz, 1)
    codigo, fuera, _ = _cerrar(capsys, raiz, 1)
    assert codigo == 0
    assert "Fase 1 · Visión y problema cerrada." in fuera
    assert "Sigue la fase 2 · Usuarios y casos de uso." in fuera
    assert spec_state.read(raiz).current == 2


@pytest.mark.parametrize("fase", range(1, 9))
def test_cada_fase_falla_vacia_y_pasa_con_lo_que_escribe(
    fase: int, tmp_path: Path
) -> None:
    raiz = proyecto(tmp_path / "ejemplo")
    for anterior in range(1, fase):
        rellenar(raiz, anterior)
    assert spec_phases.check_phase(raiz, fase), f"la fase {fase} vacía no debería pasar"
    rellenar(raiz, fase)
    assert spec_phases.check_phase(raiz, fase) == []


def test_el_resumen_es_obligatorio(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    with pytest.raises(SystemExit) as salida:
        main(["spec", "fase", "cerrar", "1", "--raiz", str(raiz)])
    assert salida.value.code == 2
    assert "--resumen" in capsys.readouterr().err


@pytest.mark.parametrize("resumen", ["", "  ", "a\nb"])
def test_un_resumen_malo_sale_con_2_sin_cambiar_nada(
    capsys: pytest.CaptureFixture[str], raiz: Path, resumen: str
) -> None:
    rellenar(raiz, 1)
    codigo, _, error = _cli(
        capsys, raiz, "spec", "fase", "cerrar", "1", "--resumen", resumen
    )
    assert codigo == 2
    assert "el resumen" in error
    assert spec_state.read(raiz).current == 1


@pytest.mark.parametrize("fase", ["0", "9", "x", "01", "-1"])
def test_una_fase_que_no_existe_la_rechaza_argparse(
    capsys: pytest.CaptureFixture[str], raiz: Path, fase: str
) -> None:
    with pytest.raises(SystemExit) as salida:
        main(["spec", "fase", "cerrar", fase, "--resumen", "x", "--raiz", str(raiz)])
    assert salida.value.code == 2
    assert "no es una fase de /crear-spec (1 a 8)" in capsys.readouterr().err


def test_no_se_cierra_una_fase_con_la_anterior_sin_cerrar(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    rellenar(raiz, 1)
    rellenar(raiz, 2)
    codigo, _, error = _cerrar(capsys, raiz, 2)
    assert codigo == 2
    assert "la actual es la 1" in error
    assert spec_state.read(raiz).current == 1


def test_cerrar_una_fase_ya_cerrada_no_cambia_nada(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    _hasta(raiz, capsys, 1)
    antes = (raiz / spec_state.STATE_FILE).read_bytes()
    codigo, fuera, _ = _cli(
        capsys, raiz, "spec", "fase", "cerrar", "1", "--resumen", "otro resumen"
    )
    assert (codigo, "ya está cerrada" in fuera) == (0, True)
    assert (raiz / spec_state.STATE_FILE).read_bytes() == antes


def test_cerrar_sin_estado_sale_con_2(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    codigo, _, error = _cerrar(capsys, tmp_path, 1)
    assert codigo == 2
    assert "spec nuevo" in error


# ── Qué comprueba cada fase ─────────────────────────────────────────────────


def test_un_comentario_no_cuenta_como_contenido() -> None:
    def lineas(texto: str) -> tuple[markdown.Line, ...]:
        return markdown.parse(texto).lines

    assert not spec_phases.has_content(lineas(""))
    assert not spec_phases.has_content(lineas("\n\n  \n"))
    assert not spec_phases.has_content(lineas("<!-- a -->\n<!--\nb\n-->\n"))
    assert not spec_phases.has_content(lineas("<!-- sin cerrar\ntexto"))
    assert spec_phases.has_content(lineas("<!-- a --> texto"))
    assert spec_phases.has_content(lineas("<!-- a -->\ntexto\n"))
    assert spec_phases.has_content(lineas("```\ncódigo\n```"))


def test_falta_la_seccion(raiz: Path) -> None:
    ruta = raiz / "docs/producto.md"
    ruta.write_text(
        ruta.read_text(encoding="utf-8").replace("## Problema", "## Otra cosa"),
        encoding="utf-8",
    )
    rellenar_menos = spec_phases.check_phase(raiz, 1)
    assert "docs/producto.md: falta la sección «Problema»" in rellenar_menos


def test_falta_el_fichero(raiz: Path) -> None:
    (raiz / "docs/producto.md").unlink()
    problemas = spec_phases.check_phase(raiz, 1)
    assert len(problemas) == 1
    assert problemas[0].startswith("docs/producto.md: no se puede leer")


def test_una_seccion_repetida_se_comprueba_entera(raiz: Path) -> None:
    for fase in range(1, 8):
        rellenar(raiz, fase)
    ruta = raiz / "docs/hitos.md"
    ruta.write_text(
        ruta.read_text(encoding="utf-8")
        + "\n## Hito 2 — Otro\n\n### Objetivo\n\n<!-- sin escribir -->\n",
        encoding="utf-8",
    )
    problemas = spec_phases.check_phase(raiz, 7)
    assert len(problemas) == 1
    assert "la sección «Objetivo»" in problemas[0]


def test_el_fichero_con_bom_y_crlf_se_lee(raiz: Path) -> None:
    rellenar(raiz, 1)
    ruta = raiz / "docs/producto.md"
    texto = ruta.read_text(encoding="utf-8").replace("\n", "\r\n")
    ruta.write_bytes(b"\xef\xbb\xbf" + texto.encode("utf-8"))
    assert spec_phases.check_phase(raiz, 1) == []


def test_la_fase_4_pide_un_adr_de_stack(raiz: Path) -> None:
    rellenar(raiz, 4)
    (raiz / "docs/decisiones/0001-pila.md").write_text(
        ADR.replace("- **Tipo:** stack", "- **Tipo:** proceso"), encoding="utf-8"
    )
    problemas = spec_phases.check_phase(raiz, 4)
    assert len(problemas) == 1
    assert "ningún ADR de tipo «stack»" in problemas[0]


def test_la_fase_4_sin_la_carpeta_de_adrs_lo_dice(raiz: Path) -> None:
    rellenar(raiz, 4)
    (raiz / "docs/decisiones/0001-pila.md").unlink()
    (raiz / "docs/decisiones/README.md").unlink()
    (raiz / "docs/decisiones").rmdir()
    assert any("docs/decisiones" in p for p in spec_phases.check_phase(raiz, 4))


def test_la_fase_4_pide_plantillas_que_existan(raiz: Path) -> None:
    rellenar(raiz, 4)
    (raiz / "menairos.toml").write_text(
        TOML.replace('["base"]', '["base", "no-existe"]'), encoding="utf-8"
    )
    problemas = spec_phases.check_phase(raiz, 4)
    assert len(problemas) == 1
    assert "E13" not in problemas[0]
    assert "no-existe" in problemas[0]


def test_la_fase_4_y_la_6_piden_un_menairos_toml_valido(raiz: Path) -> None:
    rellenar(raiz, 4)
    rellenar(raiz, 6)
    (raiz / "menairos.toml").write_text(
        TOML.replace('nombre = "ejemplo"', "nombre = 3"), encoding="utf-8"
    )
    for fase in (4, 6):
        problemas = spec_phases.check_phase(raiz, fase)
        assert len(problemas) == 1, problemas
        assert problemas[0].startswith("menairos.toml: proyecto.nombre")


def test_la_fase_6_no_mira_las_plantillas_de_stack(raiz: Path) -> None:
    rellenar(raiz, 6)
    (raiz / "menairos.toml").write_text(
        TOML.replace('["base"]', '["base", "no-existe"]'), encoding="utf-8"
    )
    assert spec_phases.check_phase(raiz, 6) == []


def test_sin_menairos_toml_las_fases_4_y_6_lo_dicen(raiz: Path) -> None:
    rellenar(raiz, 6)
    (raiz / "menairos.toml").unlink()
    assert spec_phases.check_phase(raiz, 6) == ["falta menairos.toml"]


def test_la_fase_8_pide_tareas_y_un_spec_validar_sin_errores(raiz: Path) -> None:
    for fase in range(1, 8):
        rellenar(raiz, fase)
    rellenar(raiz, 8)
    ruta = raiz / "docs/specs/hito-1.tareas.yaml"
    ruta.write_text(TAREAS.split("tareas:")[0] + "tareas: []\n", encoding="utf-8")
    problemas = spec_phases.check_phase(raiz, 8)
    assert problemas
    assert problemas[0].startswith("E02 docs/specs/hito-1.tareas.yaml")


def test_la_fase_8_con_un_enlace_roto_da_su_error(raiz: Path) -> None:
    for fase in range(1, 9):
        rellenar(raiz, fase)
    ruta = raiz / "docs/specs/hito-1.tareas.yaml"
    ruta.write_text(
        ruta.read_text(encoding="utf-8").replace("#objetivo", "#no-existe"),
        encoding="utf-8",
    )
    assert [p[:3] for p in spec_phases.check_phase(raiz, 8)] == ["E09"]


def test_la_fase_8_sin_ficheros_lo_dice_sin_romper(raiz: Path) -> None:
    rellenar(raiz, 8)
    (raiz / "docs/specs/hito-1.tareas.yaml").unlink()
    problemas = spec_phases.check_phase(raiz, 8)
    assert any("hito-1.tareas.yaml" in p for p in problemas)


# ── spec fase reabrir ───────────────────────────────────────────────────────


def test_reabrir_la_4_marca_la_5_y_las_que_dependen_de_ella(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    _hasta(raiz, capsys, 8)
    codigo, fuera, _ = _cli(
        capsys, raiz, "spec", "fase", "reabrir", "4", "--motivo", "cambia la pila"
    )
    assert codigo == 0
    assert "Fase 4 · Stack y coste reabierta." in fuera
    assert "A revisar: 5, 6, 7, 8." in fuera
    estado = spec_state.read(raiz)
    assert estado.numbers(TO_REVIEW) == (5, 6, 7, 8)
    assert estado.current == 4


def test_tras_reabrir_el_estado_lo_cuenta(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    _hasta(raiz, capsys, 8)
    _cli(capsys, raiz, "spec", "fase", "reabrir", "4", "--motivo", "cambia la pila")
    _, fuera, _ = _cli(capsys, raiz, "spec", "estado")
    assert "Fase actual: 4 · Stack y coste" in fuera
    assert "reabierta (cambia la pila); antes: f4" in fuera
    assert "A revisar (4):" in fuera
    assert "5 · Arquitectura y datos: f5  [por la fase 4]" in fuera


def test_reabrir_una_pendiente_sale_con_2(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    codigo, _, error = _cli(capsys, raiz, "spec", "fase", "reabrir", "3")
    assert codigo == 2
    assert "no hay nada que reabrir" in error


def test_reabrir_sin_estado_sale_con_2(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    codigo, _, error = _cli(capsys, tmp_path, "spec", "fase", "reabrir", "1")
    assert codigo == 2
    assert "spec nuevo" in error


def test_el_ciclo_completo_cerrar_reabrir_y_volver_a_cerrar(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    _hasta(raiz, capsys, 8)
    _cli(capsys, raiz, "spec", "fase", "reabrir", "4")
    assert _cerrar(capsys, raiz, 4)[0] == 0
    _, fuera, _ = _cli(capsys, raiz, "spec", "estado")
    assert "Fase actual: 5" in fuera
    for fase in (5, 6, 7):
        codigo, salida, _ = _cerrar(capsys, raiz, fase)
        assert codigo == 0, salida
    _, fuera, _ = _cerrar(capsys, raiz, 8)
    assert "Las ocho fases están cerradas." in fuera
    assert spec_state.read(raiz).numbers(TO_REVIEW) == ()


def test_reabrir_cuenta_tambien_las_que_ya_estaban_a_revisar(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    _hasta(raiz, capsys, 8)
    _cli(capsys, raiz, "spec", "fase", "reabrir", "4")
    _cerrar(capsys, raiz, 4)
    capsys.readouterr()
    _, fuera, _ = _cli(capsys, raiz, "spec", "fase", "reabrir", "3")
    assert "A revisar: 4, 5, 6, 7, 8." in fuera
