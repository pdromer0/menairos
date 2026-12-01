"""Tests de la tabla `[mvp]` del estado de /crear-spec (T-16, hito-0.md 4.2).

La fase 0 del modo MVP decide dónde va la especificación y qué encontró gitleaks en
la historia; el estado lo guarda para retomarlo tras un /clear. Datos sintéticos.
"""

import json
import tomllib
from pathlib import Path

import pytest
from ayuda_spec import proyecto, rellenar

from menairos import spec_state
from menairos.cli import main
from menairos.spec_state import Mvp, StateError
from menairos.spec_validation import validate_spec

MVP = Mvp("/tmp/agua", spec_state.EVOLVE, spec_state.WITH_FINDINGS)
FICHERO = spec_state.STATE_FILE


def _leer(texto: str) -> spec_state.State:
    return spec_state.parse(tomllib.loads(texto))


def _con_mvp(cambio: str) -> str:
    """El estado de un MVP en TOML, con `cambio` aplicado al texto."""
    base = spec_state.dump(spec_state.new_state(MVP))
    assert cambio.split("|")[0] in base
    antes, despues = cambio.split("|")
    return base.replace(antes, despues)


def test_un_estado_sin_mvp_no_cambia() -> None:
    estado = spec_state.new_state()
    assert estado.mvp is None
    assert "[mvp]" not in spec_state.dump(estado)


def test_el_modo_mvp_se_escribe_antes_de_las_fases_y_se_lee_igual() -> None:
    texto = spec_state.dump(spec_state.new_state(MVP))
    assert texto.index("[mvp]") < texto.index("[fase.1]")
    assert 'origen = "/tmp/agua"' in texto
    assert 'destino = "evolucionar"' in texto
    assert 'secretos = "con_hallazgos"' in texto
    assert _leer(texto).mvp == MVP


def test_escribir_y_leer_en_disco(tmp_path: Path) -> None:
    spec_state.write(tmp_path, spec_state.new_state(MVP))
    assert spec_state.read(tmp_path).mvp == MVP


def test_cerrar_y_reabrir_conservan_el_modo_mvp() -> None:
    estado = spec_state.new_state(MVP)
    cerrada = spec_state.close(estado, 1, "visión")
    assert cerrada.mvp == MVP
    assert spec_state.reopen(cerrada, 1, "cambio").mvp == MVP


def test_el_modo_mvp_sobrevive_a_todo_el_ciclo_en_disco(tmp_path: Path) -> None:
    spec_state.write(tmp_path, spec_state.new_state(MVP))
    for fase in range(1, 5):
        estado = spec_state.read(tmp_path)
        spec_state.write(tmp_path, spec_state.close(estado, fase, f"f{fase}"))
    estado = spec_state.read(tmp_path)
    spec_state.write(tmp_path, spec_state.reopen(estado, 2))
    assert spec_state.read(tmp_path).mvp == MVP


def test_el_origen_con_comillas_y_tildes_se_conserva() -> None:
    mvp = Mvp('/tmp/mi "mvp" ñ', spec_state.NEW, spec_state.CLEAN)
    assert _leer(spec_state.dump(spec_state.new_state(mvp))).mvp == mvp


@pytest.mark.parametrize(
    ("cambio", "frase"),
    [
        ('destino = "evolucionar"|destino = "otro"', "«mvp.destino» tiene que ser"),
        ('secretos = "con_hallazgos"|secretos = "tal vez"', "«mvp.secretos» tiene"),
        ('origen = "/tmp/agua"|origen = ""', "«mvp.origen» está vacío"),
        ('origen = "/tmp/agua"|origen = 3', "«mvp.origen» tiene que ser un texto"),
        ('origen = "/tmp/agua"|origen = "a\\nb"', "saltos de línea"),
        ('destino = "evolucionar"|', "«mvp» no tiene «destino»"),
        ('secretos = "con_hallazgos"|extra = 1', "clave desconocida: «extra»"),
    ],
)
def test_una_tabla_mvp_mal_escrita_se_dice(cambio: str, frase: str) -> None:
    with pytest.raises(StateError, match=frase):
        _leer(_con_mvp(cambio))


def test_mvp_que_no_es_una_tabla() -> None:
    texto = spec_state.dump(spec_state.new_state()).replace(
        "fase_actual = 1", 'fase_actual = 1\nmvp = "si"'
    )
    with pytest.raises(StateError, match="«mvp» tiene que ser una tabla"):
        _leer(texto)


def test_un_estado_nuevo_no_acepta_un_mvp_mal_formado() -> None:
    with pytest.raises(StateError, match="«mvp.destino»"):
        spec_state.new_state(Mvp("/tmp/agua", "mal", spec_state.CLEAN))
    with pytest.raises(StateError, match="«mvp.secretos»"):
        spec_state.new_state(Mvp("/tmp/agua", spec_state.NEW, "mal"))
    with pytest.raises(StateError, match="«mvp.origen»"):
        spec_state.new_state(Mvp("  ", spec_state.NEW, spec_state.CLEAN))


# ── spec estado ─────────────────────────────────────────────────────────────


def test_spec_estado_json_lleva_el_modo_mvp(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    spec_state.write(tmp_path, spec_state.new_state(MVP))
    assert main(["spec", "estado", "--json", "--raiz", str(tmp_path)]) == 0
    datos = json.loads(capsys.readouterr().out)
    assert datos["mvp"] == {
        "origen": "/tmp/agua",
        "destino": "evolucionar",
        "secretos": "con_hallazgos",
    }


def test_spec_estado_json_sin_mvp_es_null(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    spec_state.write(tmp_path, spec_state.new_state())
    main(["spec", "estado", "--json", "--raiz", str(tmp_path)])
    assert json.loads(capsys.readouterr().out)["mvp"] is None


def test_spec_estado_en_texto_dice_el_modo_mvp(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    spec_state.write(tmp_path, spec_state.new_state(MVP))
    main(["spec", "estado", "--raiz", str(tmp_path)])
    fuera = capsys.readouterr().out
    assert (
        "Modo MVP: /tmp/agua · se evoluciona ese repo · "
        "gitleaks: hay claves en la historia"
    ) in fuera


def test_spec_estado_en_texto_sin_mvp_no_dice_nada_de_mvp(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    spec_state.write(tmp_path, spec_state.new_state())
    main(["spec", "estado", "--raiz", str(tmp_path)])
    assert "MVP" not in capsys.readouterr().out


# ── E14 sin inventario ──────────────────────────────────────────────────────


def _completo(raiz: Path, mvp: Mvp | None) -> Path:
    proyecto(raiz)
    for fase in range(1, 9):
        rellenar(raiz, fase)
    spec_state.write(raiz, spec_state.new_state(mvp))
    return raiz


def _e14(raiz: Path) -> list[tuple[str, str, str]]:
    return [
        (e.file, e.path, e.message)
        for e in validate_spec(raiz, 1).errors
        if e.code == "E14"
    ]


def test_en_modo_mvp_sin_inventario_es_e14(tmp_path: Path) -> None:
    raiz = _completo(tmp_path / "agua", MVP)
    assert _e14(raiz) == [
        (
            "docs/inventario-mvp.md",
            "",
            "el proyecto está en modo MVP y falta el inventario "
            "«docs/inventario-mvp.md»",
        )
    ]


def test_sin_modo_mvp_ni_inventario_no_hay_e14(tmp_path: Path) -> None:
    assert _e14(_completo(tmp_path / "agua", None)) == []


def test_un_estado_ilegible_no_inventa_el_modo_mvp(tmp_path: Path) -> None:
    raiz = _completo(tmp_path / "agua", MVP)
    (raiz / FICHERO).write_text("version = 9\n", encoding="utf-8")
    assert _e14(raiz) == []
