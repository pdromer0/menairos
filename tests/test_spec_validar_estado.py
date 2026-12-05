"""Tests de A05 en `menairos spec validar` (T-15, hito-0.md 4.5).

A05 avisa de las fases de /crear-spec marcadas «a revisar» en
`.menairos/estado-spec.toml`. Es un aviso: no impide validar ni publicar.
"""

import json
from pathlib import Path

import pytest
from ayuda_spec import proyecto, rellenar

from menairos import spec_state
from menairos.cli import main
from menairos.spec_validation import validate_spec

FICHERO = ".menairos/estado-spec.toml"


@pytest.fixture
def completo(tmp_path: Path) -> Path:
    """Un proyecto con las ocho fases escritas y cerradas."""
    raiz = proyecto(tmp_path / "ejemplo")
    estado = spec_state.new_state()
    for fase in range(1, 9):
        rellenar(raiz, fase)
        estado = spec_state.close(estado, fase, f"f{fase}")
    spec_state.write(raiz, estado)
    return raiz


def _a05(raiz: Path) -> list[tuple[str, str]]:
    informe = validate_spec(raiz, 1)
    assert informe.ok, informe.errors
    return [(w.file, w.path) for w in informe.warnings if w.code == "A05"]


def test_con_todo_cerrado_no_hay_aviso(completo: Path) -> None:
    assert _a05(completo) == []


def test_sin_fichero_de_estado_no_hay_aviso(completo: Path) -> None:
    (completo / FICHERO).unlink()
    assert _a05(completo) == []


def test_las_fases_pendientes_no_son_un_aviso(tmp_path: Path) -> None:
    raiz = proyecto(tmp_path / "ejemplo")
    for fase in range(1, 9):
        rellenar(raiz, fase)
    assert _a05(raiz) == []


def test_reabrir_la_4_avisa_de_la_5_a_la_8(completo: Path) -> None:
    # Criterio 4: reabrir una fase marca «a revisar» las que dependen de ella (A05).
    spec_state.write(completo, spec_state.reopen(spec_state.read(completo), 4))
    assert _a05(completo) == [(FICHERO, f"fase.{n}") for n in (5, 6, 7, 8)]


def test_el_mensaje_dice_que_fase_y_por_que(completo: Path) -> None:
    spec_state.write(completo, spec_state.reopen(spec_state.read(completo), 4))
    avisos = [w for w in validate_spec(completo, 1).warnings if w.code == "A05"]
    assert avisos[0].message == (
        "la fase 5 (Arquitectura y datos) está a revisar: se reabrió la fase 4 y "
        "sus decisiones pueden haber cambiado"
    )


def test_reabrir_la_ultima_no_avisa(completo: Path) -> None:
    spec_state.write(completo, spec_state.reopen(spec_state.read(completo), 8))
    assert _a05(completo) == []


def test_volver_a_cerrar_la_fase_quita_el_aviso_de_la_siguiente(completo: Path) -> None:
    estado = spec_state.reopen(spec_state.read(completo), 4)
    estado = spec_state.close(estado, 4, "otra pila")
    estado = spec_state.close(estado, 5, "otra arquitectura")
    spec_state.write(completo, estado)
    assert _a05(completo) == [(FICHERO, f"fase.{n}") for n in (6, 7, 8)]


def test_un_estado_roto_es_un_aviso_no_un_error(completo: Path) -> None:
    (completo / FICHERO).write_text("version = 9\n", encoding="utf-8")
    assert _a05(completo) == [(FICHERO, "")]
    aviso = next(w for w in validate_spec(completo, 1).warnings if w.code == "A05")
    assert aviso.message.startswith("no se puede comprobar qué fases están a revisar")


def test_el_estado_no_cambia_los_errores(completo: Path) -> None:
    spec_state.write(completo, spec_state.reopen(spec_state.read(completo), 1))
    assert validate_spec(completo, 1).errors == ()


def test_la_cli_da_los_avisos_en_json_y_sale_con_0(
    completo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    spec_state.write(completo, spec_state.reopen(spec_state.read(completo), 4))
    codigo = main(["spec", "validar", "--hito", "1", "--json", "--raiz", str(completo)])
    datos = json.loads(capsys.readouterr().out)
    assert codigo == 0
    assert datos["ok"] is True
    assert [(a["codigo"], a["ruta"]) for a in datos["avisos"]] == [
        ("A05", f"fase.{n}") for n in (5, 6, 7, 8)
    ]


def test_la_cli_en_texto_lista_los_avisos(
    completo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    spec_state.write(completo, spec_state.reopen(spec_state.read(completo), 4))
    main(["spec", "validar", "--hito", "1", "--raiz", str(completo)])
    fuera = capsys.readouterr().out
    assert "Avisos (4):" in fuera
    assert "A05  .menairos/estado-spec.toml  fase.5" in fuera


def test_el_propio_repo_de_menairos_no_deja_fases_a_revisar() -> None:
    """Menairos especifica sus hitos con su propia CLI (`/crear-spec --siguiente`),
    así que puede tener estado; lo que no puede es acabar con fases «a revisar»."""
    raiz = Path(__file__).resolve().parents[1]
    hito = 0
    if spec_state.exists(raiz):
        estado = spec_state.read(raiz)
        if estado.current != spec_state.DONE:
            pytest.skip("la especificación del hito está a medias (/crear-spec)")
        hito = estado.specifying
    assert not [w for w in validate_spec(raiz, hito).warnings if w.code == "A05"]
