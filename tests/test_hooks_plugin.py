"""Tests de los hooks del plugin: `hooks.json` y el puente `run.sh` (T-20)."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from ayuda_hooks import proyecto

from menairos import hooks

RAIZ = Path(__file__).resolve().parents[1]
CARPETA = RAIZ / "plugin" / "hooks"
HOOKS_JSON = CARPETA / "hooks.json"
RUN = CARPETA / "run.sh"
ORDEN = 'bash "${CLAUDE_PLUGIN_ROOT}/hooks/run.sh" '


def _registrados() -> list[tuple[str, str | None, dict[str, Any]]]:
    """(evento, matcher, hook) de cada entrada de ``hooks.json``."""
    datos = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))
    assert list(datos) == ["hooks"], "sin la clave «hooks» el plugin no lo carga"
    return [
        (evento, grupo.get("matcher"), hook)
        for evento, grupos in datos["hooks"].items()
        for grupo in grupos
        for hook in grupo["hooks"]
    ]


def test_cada_hook_registrado_llama_a_run_sh_con_un_nombre_que_existe() -> None:
    for _, _, hook in _registrados():
        assert hook["type"] == "command"
        assert hook["command"].startswith(ORDEN)
        assert hook["command"].removeprefix(ORDEN) in hooks.NAMES
        assert isinstance(hook["timeout"], int)


def test_los_eventos_y_matchers_son_los_de_la_especificacion() -> None:
    registrados = {
        (evento, matcher, hook["command"].removeprefix(ORDEN))
        for evento, matcher, hook in _registrados()
    }
    assert registrados == {
        ("SessionStart", None, "session-start"),
        ("Stop", None, "stop"),
        ("PostToolUse", "Edit|Write", "format"),
        ("PreToolUse", "Bash", "anti-bucle"),
        ("PostToolUse", "Bash", "anti-bucle"),
        ("PostToolUseFailure", "Bash", "anti-bucle"),
    }


def test_stop_avisa_al_empezar_y_espera_mas_que_la_n2() -> None:
    from menairos.hooks import stop

    (parada,) = [h for evento, _, h in _registrados() if evento == "Stop"]
    assert "N2" in parada["statusMessage"]
    assert parada["timeout"] > stop.N2_TIMEOUT


def test_los_nombres_de_run_sh_son_los_de_la_cli() -> None:
    assert {h["command"].removeprefix(ORDEN) for _, _, h in _registrados()} == set(
        hooks.NAMES
    )


# ── run.sh con un PATH cerrado ───────────────────────────────────────────────


def _bin(tmp_path: Path, *, con_cli: bool) -> Path:
    """Una carpeta con solo lo que usa run.sh y, si se pide, una CLI falsa."""
    carpeta = tmp_path / "bin"
    carpeta.mkdir()
    for programa in ("bash", "cat", "mkdir"):
        encontrado = shutil.which(programa)
        assert encontrado is not None
        (carpeta / programa).symlink_to(encontrado)
    if con_cli:
        falsa = carpeta / "menairos"
        falsa.write_text(
            '#!/bin/sh\necho "$@" > "${0%/*}/args"\n'
            'cat > "${0%/*}/stdin"\nexit "${SALIDA_CLI:-0}"\n',
            encoding="utf-8",
        )
        falsa.chmod(0o755)
    return carpeta


def _run(
    tmp_path: Path, nombre: str, proyecto_dir: Path, *, con_cli: bool, **entorno: str
) -> subprocess.CompletedProcess[str]:
    carpeta = tmp_path / "bin"
    if not carpeta.exists():
        _bin(tmp_path, con_cli=con_cli)
    return subprocess.run(
        [str(carpeta / "bash"), str(RUN), nombre],
        input='{"hook_event_name": "x"}',
        env={"PATH": str(carpeta), "CLAUDE_PROJECT_DIR": str(proyecto_dir)} | entorno,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_con_la_cli_le_pasa_el_nombre_el_evento_y_su_codigo(tmp_path: Path) -> None:
    raiz = proyecto(tmp_path / "p")
    hecho = _run(tmp_path, "stop", raiz, con_cli=True, SALIDA_CLI="3")
    assert hecho.returncode == 3
    assert (tmp_path / "bin" / "args").read_text(encoding="utf-8") == "hook stop\n"
    assert (tmp_path / "bin" / "stdin").read_text(encoding="utf-8") == (
        '{"hook_event_name": "x"}'
    )


@pytest.mark.parametrize("nombre", hooks.NAMES)
def test_sin_la_cli_no_bloquea_nada_en_ningun_hook(tmp_path: Path, nombre: str) -> None:
    raiz = proyecto(tmp_path / "p")
    hecho = _run(tmp_path, nombre, raiz, con_cli=False)
    assert hecho.returncode == 0
    assert hecho.stderr == ""
    if nombre != "session-start":
        assert hecho.stdout == ""


def test_sin_la_cli_session_start_avisa_una_sola_vez(tmp_path: Path) -> None:
    raiz = proyecto(tmp_path / "p")
    primera = _run(tmp_path, "session-start", raiz, con_cli=False)
    aviso = json.loads(primera.stdout)["systemMessage"]
    assert "uv tool install git+https://github.com/pdromer0/menairos" in aviso
    assert (raiz / ".cache" / "menairos" / "aviso-sin-cli").is_file()
    segunda = _run(tmp_path, "session-start", raiz, con_cli=False)
    assert (segunda.returncode, segunda.stdout) == (0, "")


def test_sin_la_cli_ni_menairos_toml_no_avisa(tmp_path: Path) -> None:
    carpeta = tmp_path / "otro"
    carpeta.mkdir()
    hecho = _run(tmp_path, "session-start", carpeta, con_cli=False)
    assert (hecho.returncode, hecho.stdout) == (0, "")
    assert not (carpeta / ".cache").exists()


def test_sin_la_cli_y_sin_poder_escribir_la_marca_no_falla(tmp_path: Path) -> None:
    raiz = proyecto(tmp_path / "p")
    (raiz / ".cache").write_text("un fichero donde iría la carpeta", encoding="utf-8")
    hecho = _run(tmp_path, "session-start", raiz, con_cli=False)
    assert hecho.returncode == 0
    assert "systemMessage" in hecho.stdout


def test_run_sh_no_usa_jq() -> None:
    codigo = [
        linea
        for linea in RUN.read_text(encoding="utf-8").splitlines()
        if not linea.lstrip().startswith("#")
    ]
    assert not any("jq" in linea for linea in codigo)


def test_una_cli_antigua_sin_hook_no_bloquea(tmp_path: Path) -> None:
    """argparse sale con 2 ante una orden desconocida, y 2 bloquea Stop y PreToolUse."""
    raiz = proyecto(tmp_path / "p")
    hecho = _run(tmp_path, "stop", raiz, con_cli=True, SALIDA_CLI="2")
    assert hecho.returncode == 1


# ── run.sh en GitHub Actions (T-06-D20) ──────────────────────────────────────

CLI_DE_ROOT = Path("/usr/local/lib/menairos/repo/.venv/bin/menairos")


@pytest.mark.skipif(CLI_DE_ROOT.exists(), reason="la CLI de root está en esta máquina")
@pytest.mark.parametrize("nombre", hooks.NAMES)
def test_en_actions_no_ejecuta_un_menairos_del_path(
    tmp_path: Path, nombre: str
) -> None:
    """La sesión puede escribir en carpetas de fuera: solo vale la CLI de root."""
    raiz = proyecto(tmp_path / "p")
    hecho = _run(tmp_path, nombre, raiz, con_cli=True, GITHUB_ACTIONS="true")
    assert (hecho.returncode, hecho.stdout, hecho.stderr) == (0, "", "")
    assert not (tmp_path / "bin" / "args").exists()
    assert not (raiz / ".cache").exists()


def test_en_actions_el_path_es_de_root_y_sin_site_del_usuario() -> None:
    texto = RUN.read_text(encoding="utf-8")
    actions = texto[texto.index('if [ "${GITHUB_ACTIONS:-}" = "true" ]') :]
    actions = actions[: actions.index("elif command -v menairos")]
    assert "export PATH=/usr/bin:/bin" in actions
    assert "export PYTHONNOUSERSITE=1" in actions
    assert f"cli={CLI_DE_ROOT}" in actions
    assert "command -v" not in actions
