"""Tests de la orden menairos sincronizar (T-23): salida, JSON y códigos de salida.

Lo que hace cada paso está en test_sincronizar.py; aquí solo se mira lo que la CLI
enseña y con qué código sale. Git es de verdad y GitHub es el doble.
"""

import json
from pathlib import Path

import pytest
from ayuda_sincronizar import RAMA, Escenario, crear, git
from doble_github import FakeGitHub

from menairos.cli import main
from menairos.environment import core


@pytest.fixture
def escenario(
    tmp_path: Path, doble_github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> Escenario:
    e = crear(tmp_path, doble_github)
    monkeypatch.setattr(core, "default_system", lambda: e.sistema)
    return e


def _cli(
    capsys: pytest.CaptureFixture[str], e: Escenario, *argumentos: str
) -> tuple[int, str, str]:
    codigo = main(["sincronizar", *argumentos, "--raiz", str(e.raiz)])
    salida = capsys.readouterr()
    return codigo, salida.out, salida.err


def test_sincroniza_el_pr_de_la_rama_y_lo_cuenta(
    escenario: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo, salida, error = _cli(capsys, escenario)
    assert (codigo, error) == (0, "")
    assert "menairos sincronizar · pdromer0/menairos-prueba · PR #5" in salida
    for linea in (
        "pr           ok          el PR #5 está fusionado en main",
        "arbol        ok          el árbol está limpio",
        "main         hecho       main avanza de",
        "rama         hecho       rama «feat/h0-datos» borrada",
        "dependencias sin cambios las dependencias no cambiaron",
        "etiqueta     hecho       «en-curso» quitada de #1",
    ):
        assert linea in salida
    assert (
        "siguiente" in salida
        and "T-02  #2  Lectura de los datos (feat/h0-lectura)" in (salida)
    )
    assert "también" in salida and "T-03  #3  Entorno local" in salida
    assert salida.rstrip().endswith("Resultado: sincronizado.")
    assert "En seco" not in salida


def test_con_el_numero_del_pr(
    escenario: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    git(escenario.raiz, "switch", "-q", "main")
    codigo, salida, _ = _cli(capsys, escenario, str(escenario.pr))
    assert codigo == 0 and "PR #5" in salida


def test_con_json_da_los_campos_y_sale_con_0(
    escenario: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo, salida, error = _cli(capsys, escenario, "--json")
    datos = json.loads(salida)
    assert (codigo, error) == (0, "")
    assert list(datos) == [
        "ok",
        "seco",
        "repo",
        "pr",
        "pasos",
        "siguientes",
        "avisos",
        "errores",
    ]
    assert datos["ok"] is True and datos["seco"] is False
    assert datos["repo"] == "pdromer0/menairos-prueba"
    assert datos["pr"]["fusionado"] is True and datos["pr"]["rama"] == RAMA
    assert [paso["paso"] for paso in datos["pasos"]] == [
        "pr",
        "arbol",
        "main",
        "rama",
        "dependencias",
        "etiqueta",
    ]
    assert set(datos["pasos"][0]) == {"paso", "estado", "mensaje"}
    assert [t["tarea"] for t in datos["siguientes"]] == ["T-02", "T-03"]
    assert datos["avisos"] == [] and datos["errores"] == []


def test_un_pr_sin_fusionar_sale_con_1_y_dice_por_que(
    tmp_path: Path,
    doble_github: FakeGitHub,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    e = crear(tmp_path, doble_github, estado_pr="abierto")
    monkeypatch.setattr(core, "default_system", lambda: e.sistema)
    codigo, salida, error = _cli(capsys, e)
    assert (codigo, error) == (1, "")
    assert "pr-sin-fusionar" in salida and "sigue abierto" in salida
    assert "omitido" in salida and "Tareas desbloqueadas" not in salida
    assert salida.rstrip().endswith("Resultado: hay que parar.")
    assert e.escrituras() == []


def test_en_json_un_pr_sin_fusionar_trae_el_error_y_pr_nulo(
    tmp_path: Path,
    doble_github: FakeGitHub,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    e = crear(tmp_path, doble_github, estado_pr="cerrado")
    monkeypatch.setattr(core, "default_system", lambda: e.sistema)
    codigo, salida, _ = _cli(capsys, e, "--json")
    datos = json.loads(salida)
    assert codigo == 1 and datos["ok"] is False
    assert datos["pr"] is None and datos["siguientes"] is None
    assert [error["codigo"] for error in datos["errores"]] == ["pr-sin-fusionar"]


def test_en_seco_lo_dice_y_no_cambia_nada(
    escenario: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    e = escenario
    antes = git(e.raiz, "for-each-ref", "--format=%(refname) %(objectname)")
    codigo, salida, _ = _cli(capsys, e, "--seco")
    assert codigo == 0
    assert "En seco: no se escribe nada" in salida
    assert "haría" in salida
    assert salida.rstrip().endswith("Resultado: esto es lo que haría.")
    assert git(e.raiz, "for-each-ref", "--format=%(refname) %(objectname)") == antes
    assert e.actual() == RAMA and e.escrituras() == []


def test_en_seco_con_json_marca_seco(
    escenario: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _, salida, _ = _cli(capsys, escenario, "--json", "--seco")
    assert json.loads(salida)["seco"] is True


def test_una_rama_que_se_queda_es_un_aviso_y_sale_con_0(
    escenario: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    e = escenario
    (e.raiz / "despues.txt").write_text("posterior\n", encoding="utf-8")
    git(e.raiz, "add", "-A")
    git(e.raiz, "commit", "-q", "-m", "feat: algo que el PR no tiene")
    codigo, salida, _ = _cli(capsys, e)
    assert codigo == 0
    assert "Avisos (1):" in salida and "rama-se-queda" in salida


@pytest.mark.parametrize("texto", ["0", "x", "007", "-3", "1.5", "9" * 30])
def test_un_numero_de_pr_que_no_lo_es_es_un_error_de_uso(
    texto: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as salida:
        main(["sincronizar", texto])
    assert salida.value.code == 2
    assert "no es el número de un PR" in capsys.readouterr().err


def test_sin_numero_en_main_sale_con_2_y_solo_por_stderr(
    escenario: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    git(escenario.raiz, "switch", "-q", "main")
    codigo, salida, error = _cli(capsys, escenario)
    assert (codigo, salida) == (2, "")
    assert error.startswith("menairos sincronizar: error: estás en main")


def test_una_raiz_sin_proyecto_sale_con_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["sincronizar", "5", "--raiz", str(tmp_path)]) == 2
    salida = capsys.readouterr()
    assert salida.out == ""
    assert "menairos.toml" in salida.err


def test_la_ayuda_dice_que_nunca_hace_push_ni_borra_por_la_api(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as salida:
        main(["sincronizar", "-h"])
    assert salida.value.code == 0
    ayuda = " ".join(capsys.readouterr().out.split())
    assert "Nunca hace push, merge, rebase ni reset" in ayuda
    assert "--seco" in ayuda and "--json" in ayuda and "--raiz" in ayuda
