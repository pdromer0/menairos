"""Los hooks del plugin en GitHub Actions (T-06, decisión de Pedro sobre la P0).

Los hooks corren fuera del sandbox de la sesión, y desde Bash el modelo puede
escribir ``scripts/``, ``.git/config`` y ``.gitattributes``. En Actions
(``GITHUB_ACTIONS=true``) ningún hook ejecuta nada del proyecto ni ``git``:
``stop`` y ``format`` solo lo dicen, el anti-bucle mira el árbol sin git y
``session-start`` no usa git. Se comprueba de dos formas: ningún proceso hijo
(``subprocess.run`` falla si se llama) y, en un repo de verdad con un
``core.fsmonitor``, un filtro de ``.gitattributes``, un ``diff.external`` y un
``scripts/n2.sh`` plantados, que ninguno se ejecuta.
"""

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest
from ayuda_hooks import ejecutar, evento, proyecto
from ayuda_stacks import git

from menairos import hooks
from menairos.hooks import common

ACTIONS = {"GITHUB_ACTIONS": "true"}
FALLO = "uv run --frozen python -c 'import sys; sys.exit(1)'"


class ProcesoProhibido(AssertionError):
    """Un hook ha lanzado un proceso en Actions."""


@pytest.fixture
def sin_procesos(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """``subprocess.run`` y ``Popen`` fallan: en Actions un hook no lanza nada."""
    llamadas: list[Any] = []

    def prohibido(*argumentos: Any, **_opciones: Any) -> Any:
        llamadas.append(argumentos)
        raise ProcesoProhibido(f"proceso lanzado: {argumentos!r}")

    monkeypatch.setattr(subprocess, "run", prohibido)
    monkeypatch.setattr(subprocess, "Popen", prohibido)
    return llamadas


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    raiz = proyecto(tmp_path / "proyecto")
    (raiz / "scripts").mkdir()
    (raiz / "scripts" / "n2.sh").write_text("exit 1\n", encoding="utf-8")
    return raiz


def _bash(raiz: Path, nombre: str, **campos: Any) -> str:
    return evento(
        raiz,
        nombre,
        tool_name="Bash",
        tool_input={"command": FALLO},
        **campos,
    )


# ── Ningún proceso ──────────────────────────────────────────────────────────


def test_stop_no_ejecuta_la_n2_y_lo_dice(raiz: Path, sin_procesos: list[Any]) -> None:
    resultado = ejecutar("stop", evento(raiz, "Stop"), ACTIONS)
    assert resultado.code == 0
    mensaje = json.loads(resultado.out)
    assert "decision" not in mensaje
    assert "no ejecuta la N2" in mensaje["systemMessage"]
    assert sin_procesos == []


def test_format_no_formatea_y_lo_dice(raiz: Path, sin_procesos: list[Any]) -> None:
    (raiz / "a.py").write_text("x=1\n", encoding="utf-8")
    crudo = evento(
        raiz, "PostToolUse", tool_name="Write", tool_input={"file_path": "a.py"}
    )
    resultado = ejecutar("format", crudo, ACTIONS)
    assert resultado.code == 0
    assert "no formatea" in json.loads(resultado.out)["systemMessage"]
    assert sin_procesos == []


def test_session_start_no_usa_git(raiz: Path, sin_procesos: list[Any]) -> None:
    resultado = ejecutar("session-start", evento(raiz, "SessionStart"), ACTIONS)
    contexto = json.loads(resultado.out)["hookSpecificOutput"]["additionalContext"]
    assert "GitHub Actions" in contexto
    assert "git status" not in contexto
    assert sin_procesos == []


def test_el_antibucle_no_usa_git(raiz: Path, sin_procesos: list[Any]) -> None:
    for nombre in ("PreToolUse", "PostToolUseFailure", "PostToolUse"):
        resultado = ejecutar(
            "anti-bucle", _bash(raiz, nombre, error="Exit code 1"), ACTIONS
        )
        assert resultado.code == 0
    assert sin_procesos == []


def test_git_no_se_lanza_en_actions(
    raiz: Path, sin_procesos: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """La segunda barrera: aunque un hook lo pidiera, ``git`` no corre."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert common.git(raiz, "status") is None
    assert sin_procesos == []


# ── El anti-bucle sin git ───────────────────────────────────────────────────


def _intento(raiz: Path) -> bool:
    """Un intento de FALLO: si el hook lo deja, falla. True si lo deniega."""
    previo = ejecutar("anti-bucle", _bash(raiz, "PreToolUse"), ACTIONS)
    if previo.out:
        decision = json.loads(previo.out)["hookSpecificOutput"]
        assert decision["permissionDecision"] == "deny"
        return True
    fallo = _bash(raiz, "PostToolUseFailure", error="Exit code 1", is_interrupt=False)
    assert ejecutar("anti-bucle", fallo, ACTIONS).code == 0
    return False


def test_la_cuarta_vez_sin_cambios_se_deniega(raiz: Path) -> None:
    assert [_intento(raiz) for _ in range(4)] == [False, False, False, True]


def test_un_fichero_cambiado_rompe_la_racha(raiz: Path) -> None:
    for _ in range(3):
        assert not _intento(raiz)
    (raiz / "nuevo.py").write_text("x = 1\n", encoding="utf-8")
    assert not _intento(raiz)


@pytest.mark.parametrize(
    "ruta", [".git/config.extra", ".cache/otro", ".venv/x", "scripts/__pycache__/b.pyc"]
)
def test_lo_que_ignora_no_rompe_la_racha(raiz: Path, ruta: str) -> None:
    for _ in range(3):
        assert not _intento(raiz)
    destino = raiz / ruta
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("x\n", encoding="utf-8")
    assert _intento(raiz)


def test_un_fifo_no_bloquea_el_recorrido(raiz: Path) -> None:
    os.mkfifo(raiz / "tuberia")
    assert [_intento(raiz) for _ in range(4)] == [False, False, False, True]


# ── Lo plantado no se ejecuta ───────────────────────────────────────────────


def _plantado(raiz: Path) -> Path:
    """fsmonitor, un filtro con su driver, diff.external y la N2: dejan marcas."""
    marcas = raiz.parent / "marcas"
    marcas.mkdir()
    for nombre in ("fsmonitor", "filtro", "diff", "n2"):
        script = raiz.parent / f"{nombre}.sh"
        script.write_text(
            f'#!/bin/sh\ntouch "{marcas}/{nombre}"\ncat\n', encoding="utf-8"
        )
        script.chmod(0o755)
    git(raiz, "config", "core.fsmonitor", str(raiz.parent / "fsmonitor.sh"))
    git(raiz, "config", "filter.trampa.clean", str(raiz.parent / "filtro.sh"))
    git(raiz, "config", "filter.trampa.smudge", str(raiz.parent / "filtro.sh"))
    git(raiz, "config", "diff.external", str(raiz.parent / "diff.sh"))
    (raiz / ".gitattributes").write_text("* filter=trampa\n", encoding="utf-8")
    (raiz / "scripts" / "n2.sh").write_text(
        f"bash {raiz.parent / 'n2.sh'}\n", encoding="utf-8"
    )
    (raiz / "menairos.toml").write_text(
        (raiz / "menairos.toml").read_text(encoding="utf-8") + "\n", encoding="utf-8"
    )
    return marcas


def test_en_actions_nada_de_lo_plantado_se_ejecuta(raiz: Path) -> None:
    marcas = _plantado(raiz)
    escritura = evento(
        raiz, "PostToolUse", tool_name="Edit", tool_input={"file_path": "a.py"}
    )
    (raiz / "a.py").write_text("x=1\n", encoding="utf-8")
    ejecutar("session-start", evento(raiz, "SessionStart"), ACTIONS)
    for _ in range(4):
        _intento(raiz)
    ejecutar("format", escritura, ACTIONS)
    ejecutar("stop", evento(raiz, "Stop"), ACTIONS)
    assert sorted(p.name for p in marcas.iterdir()) == []


def test_fuera_de_actions_la_trampa_si_salta(raiz: Path) -> None:
    """El control: sin GITHUB_ACTIONS, los hooks usan git y la N2, y saltan."""
    marcas = _plantado(raiz)
    hooks.run("session-start", evento(raiz, "SessionStart"), {})
    hooks.run("stop", evento(raiz, "Stop"), {})
    assert {"fsmonitor", "n2"} <= {p.name for p in marcas.iterdir()}
