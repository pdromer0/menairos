"""``menairos entorno comprobaciones``: la orden, su salida y sus códigos (T-13).

Las herramientas y GitHub son los dobles; git, el de verdad.
"""

import json
import tempfile
from pathlib import Path

import pytest
from ayuda_comprobaciones import herramientas_falsas
from ayuda_entorno import foto_git, proyecto_con_commit
from doble_ajustes import FakeSettingsGitHub
from doble_sistema import FakeSystem

from menairos.cli import main
from menairos.environment import CHECKS, LAYERS
from menairos.environment.worktree import GUARD


@pytest.fixture(autouse=True)
def _entorno_de_prueba(
    doble_ajustes: FakeSettingsGitHub, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    doble_ajustes.load_real()
    carpeta = tmp_path / "temporal"
    carpeta.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(carpeta))


@pytest.fixture
def raiz(doble_sistema: FakeSystem) -> Path:
    herramientas_falsas(doble_sistema)
    return proyecto_con_commit(doble_sistema)


def _main(capsys: pytest.CaptureFixture[str], *argumentos: str) -> tuple[int, str, str]:
    codigo = main(["entorno", CHECKS, *argumentos])
    salida = capsys.readouterr()
    return codigo, salida.out, salida.err


def test_no_es_una_capa_y_las_cuatro_no_la_ejecutan() -> None:
    assert CHECKS not in LAYERS


def test_las_seis_saltan_y_sale_con_0(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo, salida, errores = _main(capsys, "--raiz", str(raiz))
    assert codigo == 0, salida
    assert "Capa comprobaciones" in salida
    assert "Solo se comprueba: no se escribe nada." in salida
    for nombre in ("formato", "tipos", "clave-falsa", "test-que-falla"):
        assert f"  ok     {nombre}" in salida
    assert "  ok     check-obligatorio" in salida and "  ok     push-a-main" in salida
    assert salida.rstrip().endswith("Resultado: todo en verde.")
    assert "provocando «clave-falsa»" in errores  # el aviso va por stderr


def test_el_json_lleva_los_pasos_y_ninguna_clave(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo, salida, _ = _main(capsys, "--json", "--raiz", str(raiz))
    datos = json.loads(salida)
    assert codigo == 0 and datos["ok"] is True and datos["comprobar"] is True
    [capa] = datos["capas"]
    assert capa["capa"] == "comprobaciones" and capa["sin_ejecutar"] == []
    assert {p["paso"]: p["estado"] for p in capa["pasos"]} == {
        "worktree": "ok",
        "clave-falsa": "ok",
        "formato": "ok",
        "tipos": "ok",
        "test-que-falla": "ok",
        "check-obligatorio": "ok",
        "push-a-main": "ok",
    }
    assert "ghp_" not in salida


def test_sale_con_1_si_alguna_no_salta(
    doble_sistema: FakeSystem, capsys: pytest.CaptureFixture[str]
) -> None:
    herramientas_falsas(doble_sistema, ciegas={"tipos"})
    raiz = proyecto_con_commit(doble_sistema)
    codigo, salida, _ = _main(capsys, "--raiz", str(raiz))
    assert codigo == 1
    assert "  error  tipos" in salida and "no saltó" in salida
    assert salida.rstrip().endswith("Resultado: 1 error.")


def test_sale_con_2_sin_menairos_toml(
    doble_sistema: FakeSystem, capsys: pytest.CaptureFixture[str]
) -> None:
    carpeta = doble_sistema.home() / "proyectos" / "vacia"
    carpeta.mkdir()
    codigo, salida, errores = _main(capsys, "--raiz", str(carpeta))
    assert (codigo, salida) == (2, "")
    assert "menairos entorno: error: no hay menairos.toml" in errores


def test_sale_con_2_si_ya_se_estan_ejecutando(
    raiz: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(GUARD, "1")
    codigo, salida, errores = _main(capsys, "--raiz", str(raiz))
    assert (codigo, salida) == (2, "")
    assert "ya se están ejecutando" in errores


def test_con_comprobar_da_lo_mismo_porque_nunca_escribe(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sin = _main(capsys, "--json", "--raiz", str(raiz))
    con = _main(capsys, "--json", "--comprobar", "--raiz", str(raiz))
    assert sin[0] == con[0] == 0
    assert json.loads(sin[1]) == json.loads(con[1])


def test_no_toca_el_proyecto_ni_escribe_en_github(
    raiz: Path,
    doble_ajustes: FakeSettingsGitHub,
    capsys: pytest.CaptureFixture[str],
) -> None:
    antes = foto_git(raiz)
    _main(capsys, "--raiz", str(raiz))
    assert foto_git(raiz) == antes
    assert doble_ajustes.writes() == []
    assert doble_ajustes.calls


def test_la_orden_de_las_cuatro_capas_no_ejecuta_las_comprobaciones(
    doble_sistema: FakeSystem,
    raiz: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    inicio = len(doble_sistema.calls)
    main(["entorno", "--comprobar", "--raiz", str(raiz)])
    capsys.readouterr()
    nuevas = [argv for argv, _ in doble_sistema.calls[inicio:]]
    assert not any(argv[:2] == ("git", "worktree") for argv in nuevas)
    assert not any("pre-commit" in argv for argv in nuevas)


def test_la_ayuda_la_explica(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["entorno", "--help"])
    ayuda = " ".join(capsys.readouterr().out.split())
    assert "comprobaciones" in ayuda and "no es una capa" in ayuda
    assert "Nunca escribe en el proyecto ni en GitHub" in ayuda
