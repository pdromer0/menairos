"""Tests de lo que el workflow ve de una sesión, `metricas.json` (T-15, hito-1.md 4.2).

Los `execution_file` son sintéticos, con los campos de los tipos del SDK fijado
(`sdk.d.ts` de claude-agent-sdk 0.3.337); no hay una muestra real de un token caducado.
"""

import json
import os
from pathlib import Path
from typing import Any

import pytest

from menairos import session_facts
from menairos.session_facts import FACTS_FILE, Facts

METRICAS = {
    "duracion_ms": 5,
    "turnos": 1,
    "modelos": [
        {
            "modelo": "claude-sonnet-5-5",
            "tokens_entrada": 1,
            "tokens_salida": 2,
            "tokens_cache_lectura": 3,
            "tokens_cache_creacion": 4,
        }
    ],
}


def _result(**cambios: Any) -> dict[str, Any]:
    mensaje: dict[str, Any] = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "duration_ms": 2000,
        "num_turns": 1,
        "total_cost_usd": 0,
        "permission_denials": [],
    }
    mensaje.update(cambios)
    return mensaje


def _error(nombre: str) -> dict[str, Any]:
    return {"type": "assistant", "error": nombre}


# ── Denegaciones ────────────────────────────────────────────────────────────


def test_cuenta_las_denegaciones_por_herramienta_sin_su_entrada() -> None:
    result = _result(
        permission_denials=[
            {"tool_name": "Bash", "tool_input": {"command": "curl secreto"}},
            {"tool_name": "Write", "tool_input": {"file_path": "/etc/secreto"}},
            {"tool_name": "Bash", "tool_input": {}},
        ]
    )
    facts = session_facts.observe([result], None)
    assert facts.denials == {"Bash": 2, "Write": 1}
    assert "secreto" not in json.dumps(facts.as_json())


@pytest.mark.parametrize(
    "nombre", ["a b", "x\n::error::y", "a`b", "x" * 65, "", None, 3, "ñ"]
)
def test_un_nombre_de_herramienta_raro_va_como_otra(nombre: Any) -> None:
    result = _result(permission_denials=[{"tool_name": nombre}])
    assert session_facts.denials(result) == {"otra": 1}


def test_como_mucho_veinte_herramientas() -> None:
    listed = [{"tool_name": f"h{i}"} for i in range(30)]
    found = session_facts.denials(_result(permission_denials=listed))
    assert len(found) == 20
    assert found["otra"] == 11
    assert sum(found.values()) == 30


@pytest.mark.parametrize("raro", [None, "Bash", {"a": 1}, [1, "x", None]])
def test_unas_denegaciones_que_no_son_una_lista_no_rompen(raro: Any) -> None:
    assert session_facts.denials(_result(permission_denials=raro)) == {}


def test_error_max_turns_marca_el_tope_de_turnos() -> None:
    facts = session_facts.observe(
        [_result(subtype="error_max_turns", is_error=True, total_cost_usd=0.4)], None
    )
    assert facts.end == "max_turnos"
    assert session_facts.observe([_result()], None).end is None


# ── La sesión que muere al arrancar (token caducado) ────────────────────────


@pytest.mark.parametrize(
    "mensajes",
    [
        # El caso visto en T-10: 2 s, is_error, coste 0, sin decir por qué.
        [_result(is_error=True)],
        [_error("unknown"), _result(is_error=True)],
        [_error("authentication_failed"), _result(is_error=True, duration_ms=60000)],
        [_error("oauth_org_not_allowed"), _result(is_error=True, duration_ms=60000)],
        [_result(is_error=True, api_error_status=401, duration_ms=60000)],
        [_result(is_error=True, duration_ms=9999)],
        [_result(is_error=True, total_cost_usd=0.0)],
    ],
)
def test_una_sesion_que_no_arranca(mensajes: list[dict[str, Any]]) -> None:
    assert session_facts.never_started(mensajes)


@pytest.mark.parametrize(
    "mensajes",
    [
        [],
        [_result()],
        [_result(is_error=True, total_cost_usd=0.1)],
        [_result(is_error=True, total_cost_usd=None)],
        [_result(is_error=True, total_cost_usd=False)],
        [_result(is_error=True, duration_ms=10000)],
        [_result(is_error=True, duration_ms=None)],
        [_error("model_not_found"), _result(is_error=True)],
        [_error("billing_error"), _result(is_error=True)],
        [_error("overloaded"), _result(is_error=True)],
        [_result(is_error=True, api_error_status=529)],
        [_error("authentication_failed"), _result(is_error=True), _result()],
    ],
)
def test_lo_que_no_es_una_sesion_que_no_arranca(
    mensajes: list[dict[str, Any]],
) -> None:
    assert not session_facts.never_started(mensajes)


def test_la_cuota_agotada_gana_aunque_muera_en_dos_segundos() -> None:
    mensajes = [
        {
            "type": "rate_limit_event",
            "rate_limit_info": {"status": "rejected", "rateLimitType": "five_hour"},
        },
        _result(is_error=True, api_error_status=429),
    ]
    assert not session_facts.never_started(mensajes)
    # También si antes hubo un error de autenticación.
    assert not session_facts.never_started([_error("authentication_failed"), *mensajes])


def test_sin_result_no_hay_datos_pero_si_metricas() -> None:
    facts = session_facts.observe([{"type": "system"}], None)
    assert facts == Facts()


# ── La lectura, estricta ────────────────────────────────────────────────────


def _escribe(carpeta: Path, documento: Any) -> None:
    (carpeta / FACTS_FILE).write_text(json.dumps(documento), encoding="utf-8")


def test_lee_lo_que_se_escribio(tmp_path: Path) -> None:
    facts = Facts(METRICAS, {"Bash": 2}, "max_turnos", True)
    _escribe(tmp_path, facts.as_json())
    assert session_facts.read(tmp_path) == facts


BUENO = Facts(METRICAS, {"Bash": 1}).as_json()


@pytest.mark.parametrize(
    "cambios",
    [
        {"otra_clave": 1},
        {"fin": "otro"},
        {"sin_arrancar": 1},
        {"denegaciones": {"a b": 1}},
        {"denegaciones": {"Bash": True}},
        {"denegaciones": {"Bash": -1}},
        {"denegaciones": []},
        {"metricas": {"duracion_ms": 1}},
        {"metricas": {**METRICAS, "turnos": True}},
        {"metricas": {**METRICAS, "modelos": [{"modelo": "x"}]}},
        {"metricas": {**METRICAS, "modelos": METRICAS["modelos"] * 11}},
        {
            "metricas": {
                **METRICAS,
                "modelos": [{**METRICAS["modelos"][0], "modelo": "m" * 101}],
            }
        },
    ],
)
def test_un_fichero_que_no_es_el_nuestro_no_es_dato(
    tmp_path: Path, cambios: dict[str, Any]
) -> None:
    _escribe(tmp_path, {**BUENO, **cambios})
    assert session_facts.read(tmp_path) is None


@pytest.mark.parametrize("texto", ["", "{", "[1]", "null", "\ud800"])
def test_un_fichero_ilegible_no_es_dato(tmp_path: Path, texto: str) -> None:
    (tmp_path / FACTS_FILE).write_bytes(texto.encode("utf-8", "surrogatepass"))
    assert session_facts.read(tmp_path) is None


def test_sin_fichero_o_enorme_no_hay_dato(tmp_path: Path) -> None:
    assert session_facts.read(tmp_path) is None
    (tmp_path / FACTS_FILE).write_text(
        json.dumps(BUENO) + " " * session_facts.SIZE_MAX, encoding="utf-8"
    )
    assert session_facts.read(tmp_path) is None


def test_no_sigue_un_enlace(tmp_path: Path) -> None:
    real = tmp_path / "otro.json"
    real.write_text(json.dumps(BUENO), encoding="utf-8")
    carpeta = tmp_path / "artefacto"
    carpeta.mkdir()
    os.symlink(real, carpeta / FACTS_FILE)
    assert session_facts.read(carpeta) is None
