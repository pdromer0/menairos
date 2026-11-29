"""Tests del núcleo de los hooks: entrada, raíz del proyecto y errores (T-20)."""

import json
import sys
from pathlib import Path

import pytest
from ayuda_hooks import ejecutar, evento, proyecto

from menairos import hooks
from menairos.cli import main
from menairos.hooks import common


def test_los_nombres_son_los_cuatro_hooks() -> None:
    assert hooks.NAMES == ("session-start", "stop", "format", "anti-bucle")


def test_sin_menairos_toml_no_hace_nada(tmp_path: Path) -> None:
    resultado = ejecutar("session-start", evento(tmp_path, "SessionStart"))
    assert (resultado.code, resultado.out, resultado.err) == (0, "", "")


@pytest.mark.parametrize("crudo", ["", "no es json", "[1, 2]", "null", '"texto"'])
def test_una_entrada_que_no_es_un_objeto_json_no_hace_nada(crudo: str) -> None:
    resultado = ejecutar("session-start", crudo)
    assert (resultado.code, resultado.out) == (0, "")


def test_la_raiz_sale_del_cwd_y_si_no_de_claude_project_dir(tmp_path: Path) -> None:
    raiz = proyecto(tmp_path / "p")
    subcarpeta = raiz / "docs"
    subcarpeta.mkdir()
    assert common.project_root({"cwd": str(raiz)}, {}) == raiz
    assert common.project_root({"cwd": str(subcarpeta)}, {}) == raiz
    assert common.project_root({"cwd": str(tmp_path)}, {}) is None
    entorno = {"CLAUDE_PROJECT_DIR": str(raiz)}
    assert common.project_root({"cwd": str(subcarpeta)}, entorno) == raiz
    assert common.project_root({}, entorno) == raiz
    assert common.project_root({"cwd": 3}, {}) is None


def test_un_error_interno_sale_con_1_y_nunca_con_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = proyecto(tmp_path / "p")

    def roto(contexto: common.Context) -> common.Result:
        raise RuntimeError("fallo inventado")

    monkeypatch.setitem(hooks.HOOKS, "session-start", roto)
    resultado = ejecutar("session-start", evento(raiz, "SessionStart"))
    assert resultado.code == 1
    assert resultado.out == ""
    assert "fallo inventado" in resultado.err


def test_la_cli_lee_stdin_y_escribe_el_json(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    raiz = proyecto(tmp_path / "p")
    ruta = tmp_path / "evento.json"
    ruta.write_text(evento(raiz, "SessionStart"), encoding="utf-8")
    with ruta.open("rb") as entrada:
        monkeypatch.setattr(
            sys,
            "stdin",
            type("E", (), {"isatty": lambda s: False, "buffer": entrada})(),
        )
        codigo = main(["hook", "session-start"])
    assert codigo == 0
    salida = json.loads(capsys.readouterr().out)
    assert salida["hookSpecificOutput"]["hookEventName"] == "SessionStart"


def test_la_cli_rechaza_un_nombre_que_no_existe(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as salida:
        main(["hook", "otro"])
    assert salida.value.code == 2
    assert "orden no válida: 'otro'" in capsys.readouterr().err
