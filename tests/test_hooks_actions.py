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
"""El entorno de un hook en Actions; ``RUNNER_TEMP`` lo pone ``_runner_temp``."""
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


@pytest.fixture(autouse=True)
def _runner_temp(tmp_path: Path) -> Path:
    """La carpeta temporal del runner, fuera del proyecto."""
    carpeta = tmp_path / "runner-temp"
    carpeta.mkdir()
    ACTIONS["RUNNER_TEMP"] = str(carpeta)
    return carpeta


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
    # En Actions la N2 no sirve (T-06-D21): el ciclo usa la N1 con rutas.
    assert "scripts/n1.sh RUTAS" in mensaje["systemMessage"]
    assert "scripts/n2.sh" not in mensaje["systemMessage"]
    assert sin_procesos == []


def test_format_no_formatea_y_lo_dice(raiz: Path, sin_procesos: list[Any]) -> None:
    (raiz / "scripts/stack").mkdir(parents=True, exist_ok=True)
    (raiz / "scripts/stack/plantillas.txt").touch()
    (raiz / "a.py").write_text("x=1\n", encoding="utf-8")
    crudo = evento(
        raiz, "PostToolUse", tool_name="Write", tool_input={"file_path": "a.py"}
    )
    resultado = ejecutar("format", crudo, ACTIONS)
    assert resultado.code == 0
    aviso = json.loads(resultado.out)["systemMessage"]
    assert "no formatea" in aviso
    assert "formato_fichero" in aviso and "N2" not in aviso
    assert sin_procesos == []


def test_session_start_no_usa_git(raiz: Path, sin_procesos: list[Any]) -> None:
    resultado = ejecutar("session-start", evento(raiz, "SessionStart"), ACTIONS)
    contexto = json.loads(resultado.out)["hookSpecificOutput"]["additionalContext"]
    assert "GitHub Actions" in contexto
    assert "git status" not in contexto
    assert "Tarea de esta rama" not in contexto
    assert ".cache/menairos/contexto.json" in contexto
    assert sin_procesos == []


def test_session_start_no_da_una_tarea_por_la_rama(raiz: Path) -> None:
    """Sin git no hay rama: la tarea está en el contexto que deja el workflow."""
    specs = raiz / "docs" / "specs"
    specs.mkdir(parents=True)
    (specs / "hito-1.tareas.yaml").write_text(
        "hito: 1\ntareas:\n  - id: T-01\n    titulo: Algo\n    rama: main\n",
        encoding="utf-8",
    )
    resultado = ejecutar("session-start", evento(raiz, "SessionStart"), ACTIONS)
    contexto = json.loads(resultado.out)["hookSpecificOutput"]["additionalContext"]
    assert "- Hito en curso: 1" in contexto
    assert "Tarea de esta rama" not in contexto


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


def test_en_actions_el_mensaje_manda_escalar_y_no_preguntar(raiz: Path) -> None:
    """En modo automático nadie responde en la sesión: escala (T-14)."""
    for _ in range(3):
        _intento(raiz)
    previo = ejecutar("anti-bucle", _bash(raiz, "PreToolUse"), ACTIONS)
    razon = json.loads(previo.out)["hookSpecificOutput"]["permissionDecisionReason"]
    assert "resultado: escalado" in razon
    assert "`resultado: fallo`" in razon  # revisar, cerrar y corregir del cierre
    assert "pregúntale" not in razon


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


def test_reescribir_un_fichero_igual_no_rompe_la_racha(raiz: Path) -> None:
    """Cuenta el contenido, no la hora: una orden que reescribe lo mismo no
    cambia nada."""
    (raiz / "a.py").write_text("x = 1\n", encoding="utf-8")
    for _ in range(3):
        assert not _intento(raiz)
        os.utime(raiz / "a.py", ns=(1, 1))
        (raiz / "a.py").write_text("x = 1\n", encoding="utf-8")
    assert _intento(raiz)


@pytest.mark.parametrize(
    "artefacto", [".coverage", "pkg.egg-info/PKG-INFO", "htmlcov/i"]
)
def test_los_artefactos_de_los_tests_no_rompen_la_racha(
    raiz: Path, artefacto: str
) -> None:
    destino = raiz / artefacto
    destino.parent.mkdir(parents=True, exist_ok=True)
    for vez in range(3):
        destino.write_text(f"{vez}\n", encoding="utf-8")
        assert not _intento(raiz)
    destino.write_text("otra\n", encoding="utf-8")
    assert _intento(raiz)


def test_las_notas_van_fuera_del_proyecto(raiz: Path, _runner_temp: Path) -> None:
    for _ in range(4):
        _intento(raiz)
    assert (_runner_temp / "menairos-anti-bucle.jsonl").is_file()
    assert not (raiz / ".cache" / "menairos" / "anti-bucle.jsonl").exists()


def test_un_enlace_plantado_en_el_proyecto_no_se_sigue(
    raiz: Path, tmp_path: Path
) -> None:
    """El hook corre fuera del sandbox: no puede escribir donde apunte un enlace."""
    fuera = tmp_path / "ajustes.json"
    fuera.write_text("{}\n", encoding="utf-8")
    (raiz / ".cache" / "menairos").mkdir(parents=True)
    (raiz / ".cache" / "menairos" / "anti-bucle.jsonl").symlink_to(fuera)
    for _ in range(4):
        _intento(raiz)
    assert fuera.read_text(encoding="utf-8") == "{}\n"


def test_sin_runner_temp_el_antibucle_no_hace_nada(raiz: Path) -> None:
    del ACTIONS["RUNNER_TEMP"]
    assert [_intento(raiz) for _ in range(4)] == [False, False, False, False]
    assert not (raiz / ".cache").exists()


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
