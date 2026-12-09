"""La señal de cuota de Max agotada (T-16, hito-1.md 3.3 y 4.3; R-19).

Los `execution_file` son sintéticos, con la forma de los mensajes del SDK `0.3.337`
(Claude Code `2.1.337`): `rate_limit_event`, el mensaje del asistente con
`error: rate_limit` y `api_error_params`, y el `result` con `is_error` y
`api_error_status`. La fuente de cada campo está en el anexo de T-16.
"""

import json
import os
from pathlib import Path
from typing import Any

import pytest

from menairos import cli, quota, session_complete

INICIO: dict[str, Any] = {"type": "system", "subtype": "init"}
NORMAL: dict[str, Any] = {"type": "assistant", "message": {"content": []}}


def rechazo(tipo: str = "five_hour", estado: str = "rejected") -> dict[str, Any]:
    return {
        "type": "rate_limit_event",
        "rate_limit_info": {
            "status": estado,
            "rateLimitType": tipo,
            "resetsAt": 1_790_000_000,
            "isUsingOverage": False,
        },
    }


def asistente(tipo: str = "seven_day", estado: str = "rejected") -> dict[str, Any]:
    return {
        "type": "assistant",
        "error": "rate_limit",
        "api_error": "usage_limit_reached",
        "api_error_params": {
            "rate_limit_info": {"status": estado, "rateLimitType": tipo}
        },
        "message": {"content": [{"type": "text", "text": "You've hit your limit"}]},
    }


def resultado(**cambios: Any) -> dict[str, Any]:
    mensaje: dict[str, Any] = {
        "type": "result",
        "subtype": "success",
        "is_error": True,
        "api_error_status": 429,
        "api_error": "usage_limit_reached",
        "duration_ms": 90_000,
        "num_turns": 7,
        "modelUsage": {},
    }
    mensaje.update(cambios)
    return mensaje


# ── Las dos señales a la vez ────────────────────────────────────────────────


def test_el_evento_rechazado_y_el_resultado_con_429_son_la_cuota() -> None:
    assert quota.exhausted([INICIO, NORMAL, rechazo(), resultado()]) == "five_hour"


def test_el_mensaje_del_asistente_con_su_rate_limit_info_vale_como_la_primera() -> None:
    assert quota.exhausted([INICIO, asistente("seven_day"), resultado()]) == "seven_day"


@pytest.mark.parametrize("tipo", quota.WINDOWS)
def test_cada_ventana_del_plan_vale(tipo: str) -> None:
    assert quota.exhausted([rechazo(tipo), resultado()]) == tipo


def test_el_orden_de_los_mensajes_no_importa() -> None:
    assert quota.exhausted([resultado(), rechazo()]) == "five_hour"


def test_se_mira_el_ultimo_resultado() -> None:
    sano = resultado(is_error=False, api_error_status=None)
    assert quota.exhausted([rechazo(), resultado(), sano]) is None
    assert quota.exhausted([rechazo(), sano, resultado()]) == "five_hour"


# ── Una sola señal no basta ─────────────────────────────────────────────────


def test_solo_el_rechazo_no_es_cuota_si_la_sesion_acabo_bien() -> None:
    """Un rechazo de una ventana y la sesión sigue (otro modelo, otro intento)."""
    sano = resultado(is_error=False, api_error_status=None)
    assert quota.exhausted([rechazo(), NORMAL, sano]) is None


def test_solo_el_429_no_es_cuota_sin_un_rechazo_de_una_ventana_del_plan() -> None:
    assert quota.exhausted([INICIO, NORMAL, resultado()]) is None


def test_un_rechazo_sin_resultado_no_es_cuota() -> None:
    assert quota.exhausted([INICIO, rechazo()]) is None


@pytest.mark.parametrize(
    "mensaje",
    [
        rechazo("overage"),
        rechazo("five_hour", "allowed_warning"),
        rechazo("five_hour", "allowed"),
        rechazo("desconocida"),
        {"type": "rate_limit_event", "rate_limit_info": {"status": "rejected"}},
        {"type": "rate_limit_event"},
        {"type": "rate_limit_event", "rate_limit_info": "rejected"},
        asistente("overage"),
        asistente("five_hour", "allowed_warning"),
        {**asistente(), "error": "server_error"},
        {**asistente(), "api_error_params": None},
        {"type": "user", "rate_limit_info": {"status": "rejected"}},
    ],
)
def test_lo_que_no_es_el_rechazo_de_una_ventana_del_plan_no_cuenta(
    mensaje: dict[str, Any],
) -> None:
    assert quota.exhausted([mensaje, resultado()]) is None


@pytest.mark.parametrize(
    "cambios",
    [
        {"api_error_status": 500},
        {"api_error_status": None},
        {"api_error_status": "429"},
        {"is_error": False},
        {"is_error": "true"},
        {"subtype": "error_max_turns", "is_error": False, "api_error_status": None},
    ],
)
def test_un_resultado_que_no_acabo_en_un_429_no_es_cuota(
    cambios: dict[str, Any],
) -> None:
    assert quota.exhausted([rechazo(), resultado(**cambios)]) is None


@pytest.mark.parametrize(
    "mensajes",
    [[], [None], ["rate_limit_event"], [1, [], {}], [{"type": 5}]],
)
def test_lo_que_no_son_mensajes_no_rompe_nada(mensajes: list[Any]) -> None:
    assert quota.exhausted(mensajes) is None


# ── La bandera ──────────────────────────────────────────────────────────────


def _bandera(carpeta: Path, contenido: Any) -> None:
    carpeta.mkdir(exist_ok=True)
    texto = contenido if isinstance(contenido, str) else json.dumps(contenido)
    (carpeta / quota.QUOTA_FILE).write_text(texto, encoding="utf-8")


def test_la_bandera_se_lee_tal_como_se_escribe(tmp_path: Path) -> None:
    _bandera(tmp_path, quota.flag("seven_day"))
    assert quota.read_flag(tmp_path) == "seven_day"


@pytest.mark.parametrize(
    "contenido",
    [
        {"cuota_agotada": True, "ventana": "overage"},
        {"cuota_agotada": True, "ventana": "semana"},
        {"cuota_agotada": True},
        {"ventana": "five_hour"},
        {"cuota_agotada": "true", "ventana": "five_hour"},
        {"cuota_agotada": 1, "ventana": "five_hour"},
        {"cuota_agotada": False, "ventana": "five_hour"},
        {"cuota_agotada": True, "ventana": "five_hour", "otra": 1},
        {"cuota_agotada": True, "ventana": ["five_hour"]},
        ["five_hour"],
        "no es json",
        "",
        '{"cuota_agotada": true, "ventana": "five_hour"}' + " " * 2000,
    ],
)
def test_una_bandera_que_no_es_exactamente_la_nuestra_no_vale(
    tmp_path: Path, contenido: Any
) -> None:
    _bandera(tmp_path, contenido)
    assert quota.read_flag(tmp_path) is None


def test_sin_bandera_no_hay_cuota(tmp_path: Path) -> None:
    assert quota.read_flag(tmp_path) is None
    assert quota.read_flag(tmp_path / "no-existe") is None


def test_una_bandera_que_es_un_enlace_no_vale(tmp_path: Path) -> None:
    fuera = tmp_path / "fuera.json"
    fuera.write_text(json.dumps(quota.flag("five_hour")), encoding="utf-8")
    carpeta = tmp_path / "artefacto"
    carpeta.mkdir()
    os.symlink(fuera, carpeta / quota.QUOTA_FILE)
    assert quota.read_flag(carpeta) is None


def test_una_bandera_que_es_una_carpeta_no_vale(tmp_path: Path) -> None:
    (tmp_path / quota.QUOTA_FILE).mkdir()
    assert quota.read_flag(tmp_path) is None


# ── salida completar la deja, haya o no salida.json ─────────────────────────


def _ejecucion(tmp_path: Path, mensajes: list[Any]) -> Path:
    fichero = tmp_path / "temp" / "claude-execution-output.json"
    fichero.parent.mkdir(exist_ok=True)
    fichero.write_text(json.dumps(mensajes), encoding="utf-8")
    return fichero


def test_record_quota_deja_la_bandera_con_la_ventana(tmp_path: Path) -> None:
    ejecucion = _ejecucion(tmp_path, [INICIO, rechazo("seven_day_opus"), resultado()])
    destino = tmp_path / "artefacto"
    assert session_complete.record_quota(ejecucion, destino) == "seven_day_opus"
    assert quota.read_flag(destino) == "seven_day_opus"


@pytest.mark.parametrize(
    "mensajes",
    [[INICIO, NORMAL], [INICIO, rechazo()], [INICIO, resultado()]],
)
def test_record_quota_sin_las_dos_senales_no_escribe_nada(
    tmp_path: Path, mensajes: list[Any]
) -> None:
    ejecucion = _ejecucion(tmp_path, mensajes)
    destino = tmp_path / "artefacto"
    assert session_complete.record_quota(ejecucion, destino) is None
    assert not destino.exists()


def test_record_quota_con_un_execution_file_ilegible_no_es_cuota(
    tmp_path: Path,
) -> None:
    ejecucion = tmp_path / "temp.json"
    ejecucion.write_text("no es json", encoding="utf-8")
    assert session_complete.record_quota(ejecucion, tmp_path / "a") is None
    assert (
        session_complete.record_quota(tmp_path / "falta.json", tmp_path / "a") is None
    )


def test_salida_completar_deja_la_bandera_aunque_la_sesion_no_dejara_salida(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Una sesión cortada por la cuota casi nunca deja su salida.json."""
    proyecto = tmp_path / "proyecto"
    proyecto.mkdir()
    ejecucion = _ejecucion(tmp_path, [INICIO, rechazo(), resultado()])
    destino = tmp_path / "temp" / "artefacto"
    codigo = cli.main(
        [
            "salida",
            "completar",
            str(proyecto / ".cache" / "no-hay.json"),
            "--ejecucion",
            str(ejecucion),
            "--destino",
            str(destino),
            "--raiz",
            str(proyecto),
        ]
    )
    salida = capsys.readouterr()
    assert codigo == 2  # no hay salida.json: como siempre
    assert "cuota de Max agotada (ventana five_hour)" in salida.out
    assert quota.read_flag(destino) == "five_hour"
    assert not (destino / "salida.json").exists()


def test_salida_completar_sin_cuota_no_deja_bandera(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    proyecto = tmp_path / "proyecto"
    proyecto.mkdir()
    ejecucion = _ejecucion(tmp_path, [INICIO, resultado(is_error=False)])
    destino = tmp_path / "temp" / "artefacto"
    cli.main(
        [
            "salida",
            "completar",
            str(proyecto / "no-hay.json"),
            "--ejecucion",
            str(ejecucion),
            "--destino",
            str(destino),
            "--raiz",
            str(proyecto),
        ]
    )
    assert "cuota" not in capsys.readouterr().out
    assert not (destino / quota.QUOTA_FILE).exists()


def test_si_no_se_puede_dejar_la_bandera_se_avisa_por_stderr(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    proyecto = tmp_path / "proyecto"
    proyecto.mkdir()
    ejecucion = _ejecucion(tmp_path, [INICIO, rechazo(), resultado()])
    destino = tmp_path / "temp" / "artefacto"
    destino.mkdir(parents=True)
    (destino / quota.QUOTA_FILE).write_text("ya estaba", encoding="utf-8")
    cli.main(
        [
            "salida",
            "completar",
            str(proyecto / "no-hay.json"),
            "--ejecucion",
            str(ejecucion),
            "--destino",
            str(destino),
            "--raiz",
            str(proyecto),
        ]
    )
    salida = capsys.readouterr()
    assert "no se puede escribir" in salida.err
    assert "aviso" in salida.err and "cuota" not in salida.out
