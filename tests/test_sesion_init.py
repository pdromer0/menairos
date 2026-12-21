"""Tests de ``menairos sesion init`` (T-06, hito-1.md 1.6, criterio 7).

Sin el plugin, una sesión de claude-code-action acaba en verde (T-26): el
workflow mira el ``init`` del ``execution_file`` y falla si no trae el plugin,
la skill pedida y el modo ``dontAsk``. Los ficheros son sintéticos, con la
forma de los mensajes del SDK que leyó T-26 (``plugins`` con ``name`` y
``path``; ``skills`` y ``slash_commands`` como textos).
"""

import json
import os
from pathlib import Path
from typing import Any

import pytest

from menairos import cli

PLUGIN = {"name": "menairos", "path": "/home/runner/.claude/plugins/cache/menairos"}


def _init(**cambios: Any) -> dict[str, Any]:
    mensaje: dict[str, Any] = {
        "type": "system",
        "subtype": "init",
        "model": "claude-sonnet-5-5",
        "claude_code_version": "2.1.332",
        "permissionMode": "dontAsk",
        "plugins": [PLUGIN],
        "skills": ["menairos:implementar", "menairos:sincronizar"],
        "slash_commands": ["code-review"],
    }
    mensaje.update(cambios)
    return mensaje


def _fichero(tmp_path: Path, mensajes: Any) -> Path:
    ruta = tmp_path / "claude-execution-output.json"
    ruta.write_text(json.dumps(mensajes), encoding="utf-8")
    return ruta


def _ejecuta(ruta: Path, skill: str = "implementar", *extra: str) -> int:
    return cli.main(["sesion", "init", str(ruta), "--skill", skill, *extra])


def test_con_el_plugin_la_skill_y_dontask_sale_con_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = _fichero(tmp_path, [{"type": "user"}, _init(), {"type": "result"}])
    assert _ejecuta(ruta) == 0
    salida = capsys.readouterr().out
    assert "Plugins: menairos" in salida
    assert "la sesión arrancó bien" in salida


def test_default_tambien_vale(tmp_path: Path) -> None:
    """La acción pasa dontAsk a la CLI y el SDK informa default; sin nadie que
    conteste, los dos deniegan lo que no está en allow (V4, decisión de Pedro)."""
    assert _ejecuta(_fichero(tmp_path, [_init(permissionMode="default")])) == 0


def test_la_skill_tambien_vale_como_slash_command(tmp_path: Path) -> None:
    mensaje = _init(skills=[], slash_commands=["menairos:implementar"])
    assert _ejecuta(_fichero(tmp_path, [mensaje])) == 0


@pytest.mark.parametrize(
    ("cambios", "motivo"),
    [
        ({"plugins": []}, "sin el plugin «menairos»"),
        ({"plugins": None}, "sin el plugin «menairos»"),
        ({"plugins": [{"name": "otro", "path": "/x"}]}, "sin el plugin «menairos»"),
        ({"plugins": [{"name": "menairos-falso"}]}, "sin el plugin «menairos»"),
        ({"skills": ["menairos:sincronizar"]}, "sin la skill «menairos:implementar»"),
        ({"skills": ["otro:implementar"]}, "sin la skill «menairos:implementar»"),
        ({"skills": ["implementar"]}, "sin la skill «menairos:implementar»"),
        ({"permissionMode": "acceptEdits"}, "en el modo «acceptEdits»"),
        ({"permissionMode": "auto"}, "en el modo «auto»"),
        ({"permissionMode": "bypassPermissions"}, "en el modo «bypassPermissions»"),
        ({"permissionMode": "plan"}, "en el modo «plan»"),
        ({"permissionMode": "DontAsk"}, "en el modo «DontAsk»"),
        ({"permissionMode": None}, "en el modo «None»"),
    ],
)
def test_lo_que_falta_sale_con_1_y_su_motivo(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    cambios: dict[str, Any],
    motivo: str,
) -> None:
    assert _ejecuta(_fichero(tmp_path, [_init(**cambios)])) == 1
    assert motivo in capsys.readouterr().out


def test_una_sesion_sin_init_sale_con_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = _fichero(
        tmp_path, [{"type": "system", "subtype": "otro"}, {"type": "result"}]
    )
    assert _ejecuta(ruta) == 1
    assert "no tiene el mensaje «init»" in capsys.readouterr().out


def test_sin_plugin_ni_skill_da_los_dos_motivos_en_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = _fichero(tmp_path, [_init(plugins=[], skills=[])])
    assert _ejecuta(ruta, "implementar", "--json") == 1
    informe = json.loads(capsys.readouterr().out)
    assert informe["ok"] is False
    assert informe["plugins"] == []
    assert informe["modo"] == "dontAsk"
    assert len(informe["errores"]) == 2


def test_otra_skill_pedida(tmp_path: Path) -> None:
    ruta = _fichero(tmp_path, [_init()])
    assert _ejecuta(ruta, "sincronizar") == 0
    assert _ejecuta(ruta, "revisar") == 1


@pytest.mark.parametrize(
    "contenido", ["", "no es json", '{"type": "system"}', "\udcff"]
)
def test_un_fichero_que_no_se_lee_sale_con_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], contenido: str
) -> None:
    ruta = tmp_path / "x.json"
    ruta.write_bytes(contenido.encode("utf-8", "surrogateescape"))
    assert _ejecuta(ruta) == 2
    assert "menairos sesion init: error:" in capsys.readouterr().err


def test_un_fichero_que_no_existe_sale_con_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _ejecuta(tmp_path / "no.json") == 2
    assert "no se puede leer" in capsys.readouterr().err


@pytest.mark.parametrize("skill", ["", "Implementar", "menairos:implementar", "a b"])
def test_una_skill_con_otro_nombre_sale_con_2(tmp_path: Path, skill: str) -> None:
    assert _ejecuta(_fichero(tmp_path, [_init()]), skill) == 2


@pytest.mark.parametrize("forma", ["enlace", "fifo"])
def test_un_execution_file_plantado_sale_con_2(tmp_path: Path, forma: str) -> None:
    """$RUNNER_TEMP se puede escribir desde la sesión: sin enlaces ni FIFO."""
    ruta = tmp_path / "claude-execution-output.json"
    if forma == "enlace":
        otro = tmp_path / "otro.json"
        otro.write_text(json.dumps([_init()]), encoding="utf-8")
        ruta.symlink_to(otro)
    else:
        os.mkfifo(ruta)
    assert _ejecuta(ruta) == 2


# ── Plugins de terceros (T-13 del H2) ───────────────────────────────────────

DISENO = {"name": "diseno", "path": "/usr/local/lib/menairos/terceros/diseno"}


def test_con_sus_plugins_de_terceros_sale_con_0(tmp_path: Path) -> None:
    ruta = _fichero(tmp_path, [_init(plugins=[PLUGIN, DISENO])])
    assert _ejecuta(ruta, "implementar", "--terceros", "diseno") == 0


@pytest.mark.parametrize(
    "plugins",
    [
        pytest.param([PLUGIN], id="sin-el-plugin"),
        pytest.param([PLUGIN, {"name": "diseno-falso"}], id="otro-nombre"),
    ],
)
def test_sin_un_plugin_de_terceros_sale_con_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], plugins: list[Any]
) -> None:
    ruta = _fichero(tmp_path, [_init(plugins=plugins)])
    assert _ejecuta(ruta, "implementar", "--terceros", "diseno") == 1
    assert "sin el plugin de terceros «diseno»" in capsys.readouterr().out


def test_un_nombre_de_plugin_que_no_vale_sale_con_2(tmp_path: Path) -> None:
    ruta = _fichero(tmp_path, [_init()])
    assert _ejecuta(ruta, "implementar", "--terceros", "Diseno; rm") == 2
