"""Tests de `menairos hook stop` (T-20): la N2 al acabar el turno."""

import json
from pathlib import Path

import pytest
from ayuda_hooks import ejecutar, evento, proyecto

from menairos.hooks import stop as modulo_stop


def _n2(raiz: Path, cuerpo: str) -> Path:
    """Un ``scripts/n2.sh`` falso que anota que se ejecutó y hace ``cuerpo``."""
    script = raiz / "scripts" / "n2.sh"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(f"echo ejecutada >> ../n2.marca\n{cuerpo}\n", encoding="utf-8")
    return script


def _marca(raiz: Path) -> bool:
    return (raiz.parent / "n2.marca").exists()


def _parar(raiz: Path, **campos: object):
    return ejecutar("stop", evento(raiz, "Stop", **campos))


def test_con_la_n2_en_verde_no_dice_nada(tmp_path: Path) -> None:
    raiz = proyecto(tmp_path / "p")
    _n2(raiz, "echo todo bien")
    resultado = _parar(raiz, stop_hook_active=False)
    assert (resultado.code, resultado.out, resultado.err) == (0, "", "")
    assert _marca(raiz)


def test_en_modo_plan_no_ejecuta_nada(tmp_path: Path) -> None:
    raiz = proyecto(tmp_path / "p")
    _n2(raiz, "exit 1")
    resultado = _parar(raiz, permission_mode="plan")
    assert (resultado.code, resultado.out) == (0, "")
    assert not _marca(raiz)


@pytest.mark.parametrize("modo", ["default", "acceptEdits", "auto", "dontAsk"])
def test_en_los_demas_modos_la_ejecuta(tmp_path: Path, modo: str) -> None:
    raiz = proyecto(tmp_path / "p")
    _n2(raiz, "true")
    _parar(raiz, permission_mode=modo)
    assert _marca(raiz)


def test_sin_script_no_hace_nada(tmp_path: Path) -> None:
    resultado = _parar(proyecto(tmp_path / "p"))
    assert (resultado.code, resultado.out, resultado.err) == (0, "", "")


def test_con_la_n2_en_rojo_pide_arreglarlo_una_vez(tmp_path: Path) -> None:
    raiz = proyecto(tmp_path / "p")
    _n2(raiz, "echo 'falla: un test'\nexit 1")
    resultado = _parar(raiz, stop_hook_active=False)
    assert resultado.code == 0
    salida = json.loads(resultado.out)
    assert salida["decision"] == "block"
    assert "falla: un test" in salida["reason"]
    assert "scripts/n2.sh" in salida["reason"]


def test_con_stop_hook_active_no_vuelve_a_bloquear(tmp_path: Path) -> None:
    raiz = proyecto(tmp_path / "p")
    _n2(raiz, "echo 'sigue mal'\nexit 1")
    resultado = _parar(raiz, stop_hook_active=True)
    assert resultado.code == 0
    salida = json.loads(resultado.out)
    assert "decision" not in salida
    assert "sigue en rojo" in salida["systemMessage"]
    assert "sigue mal" in salida["systemMessage"]


def test_solo_cuenta_el_final_de_una_salida_larga(tmp_path: Path) -> None:
    raiz = proyecto(tmp_path / "p")
    _n2(raiz, "seq 1 500\nexit 1")
    razon = json.loads(_parar(raiz).out)["reason"]
    assert "\n500" in razon and "\n461" in razon
    assert "\n460\n" not in razon


def test_la_n2_se_ejecuta_en_la_raiz_aunque_el_cwd_sea_otro(tmp_path: Path) -> None:
    raiz = proyecto(tmp_path / "p")
    _n2(raiz, "pwd > ../donde.txt")
    ejecutar("stop", evento(raiz, "Stop"), {"CLAUDE_PROJECT_DIR": str(raiz)})
    assert (tmp_path / "donde.txt").read_text(encoding="utf-8").strip() == str(raiz)


def test_si_la_n2_tarda_demasiado_avisa_y_no_bloquea(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = proyecto(tmp_path / "p")
    _n2(raiz, "sleep 20")
    monkeypatch.setattr(modulo_stop, "N2_TIMEOUT", 1)
    resultado = _parar(raiz)
    assert resultado.code == 0
    salida = json.loads(resultado.out)
    assert "decision" not in salida
    assert "no acabó en 1 s" in salida["systemMessage"]
