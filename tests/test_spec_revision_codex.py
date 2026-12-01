"""Tests de `menairos spec revision codex` (T-18, 4.3 y 4.6), con un doble.

El `codex` de verdad no se lanza nunca: `conftest.py` pone uno falso primero en
el `PATH` y aquí el `PATH` solo tiene el doble.
"""

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from ayuda_revision import INFORME, escribir, hallazgo, informe, secciones
from ayuda_spec import proyecto, rellenar
from doble_codex import DobleCodex, instalar

from menairos import spec_review, spec_review_codex, spec_review_rounds
from menairos.cli import main

BIEN = secciones([hallazgo(1)], [hallazgo(2)])


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    raiz = proyecto(tmp_path / "mi ejemplo")
    for fase in range(1, 9):
        rellenar(raiz, fase)
    return raiz


@pytest.fixture
def codex(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> DobleCodex:
    doble = instalar(tmp_path / "bin", monkeypatch)
    doble.guion({"informe": BIEN})
    return doble


def _orden(raiz: Path, *extra: str) -> int:
    return main(["spec", "revision", "codex", "--raiz", str(raiz), *extra])


def test_el_doble_es_el_unico_codex_del_path(codex: DobleCodex) -> None:
    assert shutil.which("codex") == str(codex.carpeta / "codex")


def test_lanza_codex_en_solo_lectura_y_con_la_salida_a_un_fichero(
    raiz: Path, codex: DobleCodex
) -> None:
    assert _orden(raiz) == 0
    assert codex.ordenes() == [["login", "status"], ["exec", "--sandbox"]]
    llamada = codex.revisiones()[0]
    argv = llamada["argv"]
    salida = argv[argv.index("--output-last-message") + 1]
    assert argv == [
        "exec",
        "--sandbox",
        "read-only",
        "--ephemeral",
        "--ignore-user-config",
        "-c",
        'approval_policy="never"',
        "--cd",
        str(raiz.resolve()),
        "--output-last-message",
        salida,
        "-",
    ]
    assert llamada["cwd"] == str(raiz.resolve())
    assert not Path(salida).is_relative_to(raiz)
    assert not Path(salida).exists()  # la carpeta temporal se borra


def test_el_prompt_son_las_instrucciones_y_el_encargo(
    raiz: Path, codex: DobleCodex
) -> None:
    encargo = spec_review_rounds.prepare(raiz).text
    assert _orden(raiz) == 0
    entrada = codex.revisiones()[0]["entrada"]
    assert entrada == f"{spec_review_rounds.prompt()}\n## Encargo\n\n{encargo}"


def test_guarda_el_informe_y_solo_el_informe(
    raiz: Path, codex: DobleCodex, capsys: pytest.CaptureFixture[str]
) -> None:
    antes = {p for p in raiz.rglob("*") if p.is_file()}
    assert _orden(raiz) == 0
    assert {p for p in raiz.rglob("*") if p.is_file()} - antes == {raiz / INFORME}
    leido, problemas = spec_review.read_report(raiz, 1)
    assert problemas == [] and [i.id for i in leido.items] == ["R-01", "R-02"]
    assert f"Informe guardado en {INFORME} (ronda 1)." in capsys.readouterr().out


def test_la_ronda_2_con_codex(raiz: Path, codex: DobleCodex) -> None:
    escribir(raiz, informe([hallazgo(1, "resuelto")]))
    codex.guion({"informe": secciones([hallazgo(2)])})
    assert _orden(raiz) == 0
    assert "ronda 2." in codex.revisiones()[0]["entrada"]
    assert spec_review.read_report(raiz, 1)[0].round == 2


@pytest.mark.parametrize(
    ("respuesta", "parte"),
    [
        ({"codigo": 1, "error": "usage limit reached"}, "usage limit reached"),
        ({"codigo": 1, "informe": BIEN, "error": "stream error"}, "salió con 1"),
        ({"codigo": 0}, "sin escribir ningún informe"),
        ({"codigo": 0, "informe": " \n"}, "sin escribir ningún informe"),
    ],
    ids=["sin-cuota", "falla-con-informe", "sin-salida", "salida-vacia"],
)
def test_si_codex_falla_lo_dice_ofrece_claude_y_no_guarda(
    raiz: Path,
    codex: DobleCodex,
    capsys: pytest.CaptureFixture[str],
    respuesta: dict[str, Any],
    parte: str,
) -> None:
    codex.guion(respuesta)
    assert _orden(raiz) == 2
    error = capsys.readouterr().err
    assert "Codex no está disponible" in error and parte in error
    assert "revisar con Claude" in error
    assert not (raiz / INFORME).exists()
    assert len(codex.revisiones()) == 1


def test_sin_sesion_no_llega_a_revisar(
    raiz: Path, codex: DobleCodex, capsys: pytest.CaptureFixture[str]
) -> None:
    codex.guion(sesion=1, sesion_texto="Not logged in")
    assert _orden(raiz, "--json") == 2
    salida = json.loads(capsys.readouterr().out)
    assert salida["motivo"] == "codex"
    assert "Not logged in" in salida["errores"][0]
    assert codex.revisiones() == []


def test_sin_codex_instalado(
    raiz: Path,
    codex: DobleCodex,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (codex.carpeta / "codex").unlink()
    assert _orden(raiz) == 2
    assert "no está instalado" in capsys.readouterr().err


def test_si_tarda_demasiado(
    raiz: Path,
    codex: DobleCodex,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(spec_review_codex, "TIMEOUT", 0.5)
    codex.guion({"informe": BIEN, "tarda": 5})
    assert _orden(raiz) == 2
    assert "no terminó en 0.5 s" in capsys.readouterr().err


def test_un_informe_mal_formado_se_pide_una_vez_mas(
    raiz: Path, codex: DobleCodex
) -> None:
    mal = secciones([hallazgo(1, "resuelto")])
    codex.guion({"informe": mal}, {"informe": BIEN})
    assert _orden(raiz) == 0
    primera, segunda = codex.revisiones()
    assert segunda["entrada"].startswith(primera["entrada"])
    assert "no cumple el formato" in segunda["entrada"]
    assert "solo escribe «abierto»" in segunda["entrada"]
    assert mal in segunda["entrada"]
    assert (raiz / INFORME).is_file()


def test_si_falla_dos_veces_se_informa_y_no_hay_una_tercera(
    raiz: Path, codex: DobleCodex, capsys: pytest.CaptureFixture[str]
) -> None:
    codex.guion(
        {"informe": "primero mal"}, {"informe": "segundo mal"}, {"informe": BIEN}
    )
    assert _orden(raiz) == 1
    error = capsys.readouterr().err
    assert "El informe no cumple el formato" in error
    assert "falló dos veces" in error and "segundo mal" in error
    assert len(codex.revisiones()) == 2
    assert not (raiz / INFORME).exists()


def test_en_json_tambien_sale_el_segundo_informe(
    raiz: Path, codex: DobleCodex, capsys: pytest.CaptureFixture[str]
) -> None:
    codex.guion({"informe": "primero mal"}, {"informe": "segundo mal"})
    assert _orden(raiz, "--json") == 1
    salida = json.loads(capsys.readouterr().out)
    assert salida["motivo"] == "formato" and salida["errores"]
    assert salida["informe_devuelto"] == "segundo mal"


def test_si_en_el_reintento_no_escribe_no_vale_el_primero(
    raiz: Path, codex: DobleCodex
) -> None:
    codex.guion({"informe": "mal"}, {"codigo": 0})
    assert _orden(raiz) == 2
    assert not (raiz / INFORME).exists()


@pytest.mark.parametrize("anterior", [informe([hallazgo(1)]), informe(ronda=2)])
def test_cuando_no_toca_otra_ronda_no_se_llama_a_codex(
    raiz: Path, codex: DobleCodex, anterior: str
) -> None:
    escribir(raiz, anterior)
    assert _orden(raiz) == 1
    assert codex.llamadas == []


def test_con_errores_de_la_capa_1_no_se_llama_a_codex(
    raiz: Path, codex: DobleCodex
) -> None:
    (raiz / "docs/abiertas.md").write_text("### ¿Algo?\n", encoding="utf-8")
    assert _orden(raiz) == 1
    assert codex.llamadas == []
