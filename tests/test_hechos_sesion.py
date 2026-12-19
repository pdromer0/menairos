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
from menairos.session_facts import FACTS_FILE, Facts, Order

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
    assert "secreto" not in json.dumps(facts.as_json()["denegaciones"])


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


# ── Las órdenes denegadas y sus programas (T-01 del hito 2) ─────────────────


def _bash(*ordenes: str) -> dict[str, Any]:
    return _result(
        permission_denials=[
            {"tool_name": "Bash", "tool_input": {"command": o}} for o in ordenes
        ]
    )


def test_guarda_la_orden_de_cada_denegacion_filtrada() -> None:
    result = _bash("npm ci", "API_KEY=" + "hunter2" + " ./x")
    result["permission_denials"].append(
        {"tool_name": "Write", "tool_input": {"file_path": "/a", "content": "secreto"}}
    )
    hechos = session_facts.observe([result], None).as_json()
    assert hechos["ordenes"] == [
        {"herramienta": "Bash", "orden": "npm ci"},
        {"herramienta": "Bash", "orden": "API_KEY=[oculto] ./x"},
        {"herramienta": "Write", "orden": "/a"},
    ]
    assert hechos["ordenes_omitidas"] == 0
    assert hechos["programas"] == {"npm": 1, "otro": 1}
    assert "hunter2" not in json.dumps(hechos)


def test_guarda_cincuenta_ordenes_y_cuenta_los_programas_de_todas() -> None:
    facts = session_facts.observe([_bash(*["npm ci"] * 50, *["curl x"] * 3)], None)
    assert len(facts.orders) == 50
    assert facts.omitted == 3
    assert facts.programs == {"npm": 50, "curl": 3}


def test_como_mucho_veinte_programas() -> None:
    facts = session_facts.observe([_bash(*(f"p{i} x" for i in range(30)))], None)
    assert facts.programs is not None
    assert len(facts.programs) == 20
    assert facts.programs["otro"] == 11
    assert sum(facts.programs.values()) == 30


def test_un_error_al_filtrar_no_cuesta_lo_demas(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def falla(_texto: str) -> str:
        raise RuntimeError("el filtro falla")

    monkeypatch.setattr(session_facts.redaction, "clean", falla)
    facts = session_facts.observe([_bash("npm ci")], METRICAS, "failure", 5)
    assert (facts.metrics, facts.denials, facts.cut) == (METRICAS, {"Bash": 1}, "fallo")
    assert facts.orders == ()


def test_el_peor_caso_cabe_y_se_vuelve_a_leer(tmp_path: Path) -> None:
    """Con emojis (4 bytes) y caracteres de control, que en JSON serían 6."""
    for relleno in ("\U0001f600", "\x1b", '"', "\\"):
        listed = [
            {
                "tool_name": f"{'h' * 62}{i % 20:02}" if i else "Bash",
                "tool_input": {"command": relleno * 500, "file_path": relleno * 500},
            }
            for i in range(80)
        ]
        listed += [
            {
                "tool_name": "Bash",
                "tool_input": {"command": f"{'p' * 28}{chr(97 + i)} x"},
            }
            for i in range(25)
        ]
        modelo = {**METRICAS["modelos"][0], "modelo": "m" * 100}
        metricas = {**METRICAS, "modelos": [modelo] * 10}
        facts = session_facts.observe([_result(permission_denials=listed)], metricas)
        # Los mismos bytes que escribe session_complete._write_new.
        texto = json.dumps(facts.as_json(), ensure_ascii=False, indent=2) + "\n"
        assert len(texto.encode()) < session_facts.SIZE_MAX
        (tmp_path / FACTS_FILE).write_text(texto, encoding="utf-8")
        assert session_facts.read(tmp_path) == facts


# ── Qué cortó la sesión (T-01 del hito 2) ───────────────────────────────────


@pytest.mark.parametrize(
    ("result", "fin", "tope", "esperado"),
    [
        # El caso del piloto: acaba bien, pero la acción la da por fallida.
        (_result(num_turns=229), "failure", 125, "tope"),
        (_result(num_turns=126), "failure", 125, "tope"),
        (_result(num_turns=125), "failure", 125, "fallo"),
        (_result(num_turns=229), "failure", None, "fallo"),
        (_result(num_turns=229, is_error=True), "failure", 125, "fallo"),
        (_result(num_turns=True), "failure", 0, "fallo"),
        (_result(num_turns=229), "success", 125, None),
        (_result(num_turns=229), None, 125, None),
        (_result(subtype="error_max_turns", is_error=True), "failure", 125, "tope"),
        (_result(subtype="error_max_turns", is_error=True), None, None, "tope"),
        (_result(subtype="error_during_execution"), "failure", 125, "fallo"),
        (_result(), "cancelled", 125, "fallo"),
        (_result(), "skipped", 125, "fallo"),
        (None, "failure", 125, "fallo"),  # el tope de tiempo del paso
        (None, "success", 125, None),
        (_result(), "success", 125, None),
    ],
)
def test_que_corto_la_sesion(
    result: dict[str, Any] | None, fin: str | None, tope: int | None, esperado: str
) -> None:
    mensajes = [result] if result is not None else []
    assert session_facts.observe(mensajes, None, fin, tope).cut == esperado


@pytest.mark.parametrize(
    ("facts", "salta"),
    [
        (Facts(end="max_turnos"), True),
        (Facts(cut="tope"), True),
        (Facts(cut="fallo"), False),
        (Facts(), False),
    ],
)
def test_el_tope_salta_con_cualquiera_de_los_dos_contadores(
    facts: Facts, salta: bool
) -> None:
    assert facts.hit_cap is salta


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
    facts = Facts(
        METRICAS,
        {"Bash": 2},
        "max_turnos",
        True,
        "tope",
        (Order("Bash", "npm ci"), Order("Agent", "")),
        3,
        {"npm": 1, "otro": 1},
    )
    _escribe(tmp_path, facts.as_json())
    assert session_facts.read(tmp_path) == facts


def test_lee_un_metricas_json_de_la_v3_1_1(tmp_path: Path) -> None:
    """Solo con sus cuatro claves: los programas no son cero, son desconocidos."""
    antiguo = {
        "metricas": METRICAS,
        "denegaciones": {"Bash": 2},
        "fin": "max_turnos",
        "sin_arrancar": False,
    }
    _escribe(tmp_path, antiguo)
    facts = session_facts.read(tmp_path)
    assert facts == Facts(METRICAS, {"Bash": 2}, "max_turnos", programs=None)
    assert facts is not None and facts.hit_cap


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
        {"corte": "otro"},
        {"corte": False},
        {"ordenes": {}},
        {"ordenes": [{"herramienta": "Bash"}]},
        {"ordenes": [{"herramienta": "a b", "orden": ""}]},
        {"ordenes": [{"herramienta": "Bash", "orden": "x" * 201}]},
        {"ordenes": [{"herramienta": "Bash", "orden": "x"}] * 51},
        {"ordenes_omitidas": -1},
        {"programas": []},
        {"programas": {"npm": True}},
        {"programas": {"npm ci": 1}},
        {"programas": {"TOKEN=x": 1}},
        {"programas": {"ghp_" + "a1" * 9: 1}},
        {"programas": {f"p{i}": 1 for i in range(21)}},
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


@pytest.mark.parametrize("falta", ["corte", "ordenes", "ordenes_omitidas", "programas"])
def test_ni_las_claves_de_antes_ni_las_de_ahora_no_es_dato(
    tmp_path: Path, falta: str
) -> None:
    _escribe(tmp_path, {k: v for k, v in BUENO.items() if k != falta})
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
