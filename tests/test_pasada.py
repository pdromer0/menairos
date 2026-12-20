"""Tests de la pasada que sigue a las respuestas de Pedro (T-08, «El bucle»).

La pasada decide primero lo desbloqueado o reabierto, escribe lo que decidió Pedro,
revisa solo lo que cambió y, con un bloqueante nuevo, vuelve al informe sin arreglarlo.
El bucle se deja en el informe con los hallazgos de cada test; el revisor y el
solucionador son los textos del test. Datos sintéticos.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from ayuda_bucle import (
    DOC,
    arreglar,
    crear_raiz,
    de_pedro,
    en,
    en_informe,
    encargo_solucionador,
    estado_bucle,
    estados,
    guardar,
    hallazgo,
    informe,
    limpio,
    orden,
    pregunta,
    responder,
    revision,
    siguiente,
    solucion,
    suyo,
    ultimo_mensaje,
)
from ayuda_informe2 import hallazgo as hallazgo_informe

from menairos import spec_report
from menairos.spec_validation import validate_spec

PREGUNTA = hallazgo_informe(1, 1, "de-pedro", clase="duda")
EN_BLOQUE = "Bloque de trabajo"


@pytest.fixture
def raiz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return crear_raiz(tmp_path, monkeypatch)


def _hallazgos_del_encargo(datos: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {h["id"]: h for h in encargo_solucionador(datos)}


def _de_pedro_resuelto(numero: str, clase: str = "duda") -> dict[str, Any]:
    """Lo que devuelve el solucionador al escribir lo que Pedro decidió."""
    return suyo(numero, "resuelto", clase)


# ── Empieza por lo desbloqueado y reabierto ─────────────────────────────────


def test_lo_desbloqueado_se_decide_antes_de_escribir_nada(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(
        raiz, [PREGUNTA, hallazgo_informe(1, 2, "aparcado", depende=("V1-R-01",))]
    )
    cabeza = ultimo_mensaje(raiz)
    codigo, datos = responder(raiz, capsys, "V1-R-01: b")
    assert codigo == 0, datos
    assert datos["desbloqueadas"] == ["V1-R-02"]
    # 1. Se clasifica solo lo desbloqueado: lo de Pedro todavía no se escribe.
    assert (datos["estado"], datos["paso"]) == ("pasada", "clasificar")
    paso = siguiente(raiz, capsys)
    assert (paso["accion"], paso["vuelta"]) == ("clasificar", "pasada")
    assert list(_hallazgos_del_encargo(paso)) == ["V1-R-02"]
    assert "Modo: clasificar" in paso["encargo"]
    assert "decision_de_pedro" not in paso["encargo"]
    assert ultimo_mensaje(raiz) != cabeza
    # 2. Tras clasificar, se aplica lo desbloqueado y lo que decidió Pedro.
    datos = solucion(raiz, capsys, suyo("V1-R-02"))
    assert (datos["estado"], datos["paso"]) == ("pasada", "aplicar")
    paso = siguiente(raiz, capsys)
    por_id = _hallazgos_del_encargo(paso)
    assert list(por_id) == ["V1-R-02", "V1-R-01"]
    assert "decision_de_pedro" not in por_id["V1-R-02"]
    assert "opción b)" in por_id["V1-R-01"]["decision_de_pedro"]
    assert "Modo: aplicar" in paso["encargo"]
    # 3. Después, la revisión de lo que cambió.
    arreglar(raiz, "Escrito en la pasada.")
    datos = solucion(raiz, capsys, suyo("V1-R-02"), _de_pedro_resuelto("V1-R-01"))
    assert (datos["estado"], datos["paso"]) == ("pasada", "revisar")
    assert estados(raiz) == {"V1-R-01": "resuelto", "V1-R-02": "resuelto"}


def test_clasificar_en_la_pasada_no_puede_cambiar_los_documentos(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(
        raiz, [PREGUNTA, hallazgo_informe(1, 2, "aparcado", depende=("V1-R-01",))]
    )
    responder(raiz, capsys, "V1-R-01: b")
    arreglar(raiz, "Antes de tiempo.")
    codigo, datos = guardar(raiz, capsys, "solucion", '{"hallazgos": []}')
    assert (codigo, datos["motivo"]) == (1, "cambios")
    assert limpio(raiz)


def test_lo_reabierto_por_una_revocacion_se_decide_primero(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(
        raiz,
        [
            hallazgo_informe(1, 1, "resuelto"),
            hallazgo_informe(1, 2, "resuelto", depende=("V1-R-01",)),
        ],
    )
    codigo, datos = responder(raiz, capsys, "revoco V1-R-01: de otra manera")
    assert codigo == 0, datos
    assert (datos["reabiertas"], datos["paso"]) == (["V1-R-02"], "clasificar")
    assert estados(raiz)["V1-R-02"] == "abierto"
    paso = siguiente(raiz, capsys)
    assert list(_hallazgos_del_encargo(paso)) == ["V1-R-02"]
    solucion(raiz, capsys, suyo("V1-R-02"))
    assert estado_bucle(raiz)["paso"] == "aplicar"
    arreglar(raiz, "Rehecho.")
    solucion(raiz, capsys, suyo("V1-R-02"), _de_pedro_resuelto("V1-R-01", "refuerza"))
    leido = informe(raiz)
    nuevo = leido.find("V1-R-02")
    assert nuevo is not None
    assert (nuevo.state, nuevo.decided_by) == ("resuelto", "solucionador")
    # Lo que decidió Pedro no cambia con que el solucionador lo escriba.
    revocado = leido.find("V1-R-01")
    assert revocado is not None
    assert (revocado.state, revocado.decided_by) == ("resuelto", "pedro")


def test_lo_reabierto_que_sigue_bajo_una_pregunta_sin_responder_se_aparca_otra_vez(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    otra = en(hallazgo_informe(1, 2, "de-pedro", clase="riesgo"), EN_BLOQUE)
    # V1-R-03 esperaba a V1-R-01 pero toca la pieza de V1-R-02, que sigue sin respuesta.
    aparcado = en(hallazgo_informe(1, 3, "aparcado", depende=("V1-R-01",)), EN_BLOQUE)
    en_informe(raiz, [PREGUNTA, otra, aparcado])
    responder(raiz, capsys, "V1-R-01: b")
    solucion(raiz, capsys, suyo("V1-R-03"))
    leido = informe(raiz)
    tercero = leido.find("V1-R-03")
    assert tercero is not None
    assert (tercero.state, tercero.depends_on) == ("aparcado", ("V1-R-02",))
    # Solo queda escribir lo que decidió Pedro.
    assert estado_bucle(raiz)["paso"] == "aplicar"
    assert list(_hallazgos_del_encargo(siguiente(raiz, capsys))) == ["V1-R-01"]


def test_lo_reabierto_puede_volver_a_ser_de_pedro(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(
        raiz, [PREGUNTA, hallazgo_informe(1, 2, "aparcado", depende=("V1-R-01",))]
    )
    responder(raiz, capsys, "V1-R-01: a")
    solucion(raiz, capsys, de_pedro("V1-R-02"))
    leido = informe(raiz)
    segundo = leido.find("V1-R-02")
    assert segundo is not None
    assert segundo.state == "de-pedro"
    assert [o.letter for o in segundo.options] == ["a", "b"]


# ── Escribe lo que decidió Pedro y revisa solo los cambios ──────────────────


def test_la_revision_de_la_pasada_ve_lo_que_escribio_el_solucionador_y_no_lo_de_pedro(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA])
    responder(raiz, capsys, "V1-R-01: otra cosa: texto de Pedro")
    arreglar(raiz, "Lo escrito por el solucionador.")
    datos = solucion(raiz, capsys, _de_pedro_resuelto("V1-R-01"))
    assert datos["paso"] == "revisar"
    paso = siguiente(raiz, capsys)
    assert (paso["accion"], paso["vuelta"]) == ("revisar", "pasada")
    encargo = paso["encargo"]
    assert "Revisión de cambios: no leas los documentos enteros." in encargo
    assert "+Texto de «Objetivo». Lo escrito por el solucionador." in encargo
    # Ni el registro de la respuesta ni el resto del documento.
    assert "respuesta de Pedro" not in encargo
    assert "texto de Pedro" not in encargo
    assert "- docs/producto.md" not in encargo
    assert "Empieza los ids en R-02." in encargo


def test_sin_cambios_que_revisar_la_pasada_no_llama_al_revisor(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA])
    responder(raiz, capsys, "V1-R-01: a")
    # El solucionador no tiene nada que escribir: «descartado» con su motivo.
    datos = solucion(raiz, capsys, suyo("V1-R-01", "descartado", "duda"))
    assert datos["paso"] == "revisar"
    paso = siguiente(raiz, capsys)
    assert paso["accion"] == "cerrado"
    assert "la pasada no tenía cambios que revisar" in paso["avisos"][0]
    assert estados(raiz) == {"V1-R-01": "resuelto"}
    assert informe(raiz).findings[0].decided_by == "pedro"


def test_un_bloqueante_nuevo_vuelve_al_informe_sin_arreglarlo(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA])
    responder(raiz, capsys, "V1-R-01: b")
    arreglar(raiz, "Lo que decidió Pedro.")
    solucion(raiz, capsys, _de_pedro_resuelto("V1-R-01"))
    siguiente(raiz, capsys)
    codigo, datos = guardar(
        raiz, capsys, "revision", revision([hallazgo(2, "Objetivo")])
    )
    assert (codigo, datos["paso"]) == (0, "clasificar")
    antes = (raiz / DOC).read_bytes()
    paso = siguiente(raiz, capsys)
    assert "no_converge" not in _hallazgos_del_encargo(paso)["V1-R-02"]
    datos = solucion(raiz, capsys, suyo("V1-R-02"))
    # No se aplica: va al informe sin resolver, y el documento queda como estaba.
    assert (datos["estado"], datos["paso"]) == ("informe", None)
    assert (datos["evento"], datos["cuentan"]) == ("con bloqueantes que cuentan", 1)
    assert (raiz / DOC).read_bytes() == antes
    assert estados(raiz) == {"V1-R-01": "resuelto", "V1-R-02": "sin-resolver"}
    leido = informe(raiz)
    assert leido.in_progress is False
    assert leido.validations == 1
    assert any(
        "pasada tras las respuestas de Pedro" in linea for linea in leido.summary
    )
    assert [f.id for f in spec_report.blocking(leido)] == ["V1-R-02"]
    assert limpio(raiz)


def test_una_pregunta_nueva_de_pedro_en_la_pasada_deja_el_informe_con_ella(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA])
    responder(raiz, capsys, "V1-R-01: b")
    arreglar(raiz, "Lo que decidió Pedro.")
    solucion(raiz, capsys, _de_pedro_resuelto("V1-R-01"))
    siguiente(raiz, capsys)
    guardar(raiz, capsys, "revision", revision((), (), [pregunta(2)]))
    siguiente(raiz, capsys)
    datos = solucion(raiz, capsys, de_pedro("V1-R-02"))
    assert (datos["estado"], datos["paso"]) == ("informe", None)
    assert estados(raiz) == {"V1-R-01": "resuelto", "V1-R-02": "de-pedro"}


def test_sin_nada_nuevo_ni_pendiente_la_pasada_cierra_el_bucle(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA])
    responder(raiz, capsys, "V1-R-01: b")
    arreglar(raiz, "Lo que decidió Pedro.")
    solucion(raiz, capsys, _de_pedro_resuelto("V1-R-01"))
    siguiente(raiz, capsys)
    codigo, datos = guardar(raiz, capsys, "revision", revision())
    assert (codigo, datos["estado"], datos["paso"]) == (0, "cerrado", None)
    leido = informe(raiz)
    assert (leido.in_progress, spec_report.blocking(leido)) == (False, ())
    # La capa 1 ya no ve nada pendiente, y la CLI sigue en «cerrado».
    assert [e for e in validate_spec(raiz, 1).errors if e.code == "E15"] == []
    assert orden(raiz, capsys, "siguiente")[1]["accion"] == "cerrado"


def test_si_aun_queda_algo_de_pedro_la_pasada_no_cierra(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    otra = en(hallazgo_informe(1, 2, "de-pedro", clase="riesgo"), EN_BLOQUE)
    en_informe(raiz, [PREGUNTA, otra])
    responder(raiz, capsys, "V1-R-01: b")
    arreglar(raiz, "Lo que decidió Pedro.")
    solucion(raiz, capsys, _de_pedro_resuelto("V1-R-01"))
    siguiente(raiz, capsys)
    codigo, datos = guardar(raiz, capsys, "revision", revision())
    assert (codigo, datos["estado"]) == (0, "informe")
    assert estados(raiz)["V1-R-02"] == "de-pedro"
    # Y puede contestar el resto en otro mensaje: otra pasada.
    codigo, datos = responder(raiz, capsys, "V1-R-02: a")
    assert (codigo, datos["estado"]) == (0, "pasada")
    assert ultimo_mensaje(raiz).startswith("docs: respuestas de Pedro")


# ── Cortes y errores ────────────────────────────────────────────────────────


def test_un_arreglo_de_la_pasada_que_deja_la_capa_1_en_rojo_se_deshace_y_para(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA])
    responder(raiz, capsys, "V1-R-01: b")
    tareas = raiz / "docs/specs/hito-1.tareas.yaml"
    tareas.write_text(
        tareas.read_text(encoding="utf-8").replace('titulo: "Primer hito"\n', ""),
        encoding="utf-8",
    )
    codigo, datos = guardar(
        raiz,
        capsys,
        "solucion",
        '{"hallazgos": [' + _json(_de_pedro_resuelto("V1-R-01")) + "]}",
    )
    assert (codigo, datos["motivo"]) == (1, "capa-1")
    assert limpio(raiz)
    # Al reanudar se repite el paso, con lo mismo.
    assert siguiente(raiz, capsys)["accion"] == "aplicar"


def _json(dato: dict[str, Any]) -> str:
    return json.dumps(dato, ensure_ascii=False)


def test_una_decision_de_pedro_no_vuelve_a_pedro(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA])
    responder(raiz, capsys, "V1-R-01: b")
    codigo, datos = guardar(
        raiz,
        capsys,
        "solucion",
        '{"hallazgos": [' + _json(de_pedro("V1-R-01", "duda")) + "]}",
    )
    assert (codigo, datos["motivo"]) == (1, "respuesta")
    assert "Pedro ya lo decidió" in datos["errores"][0]


def test_se_retoma_la_pasada_donde_se_cortó(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(
        raiz, [PREGUNTA, hallazgo_informe(1, 2, "aparcado", depende=("V1-R-01",))]
    )
    responder(raiz, capsys, "V1-R-01: b")
    # La sesión se corta: otra sesión pregunta qué toca y recibe el mismo paso.
    primero = siguiente(raiz, capsys)
    segundo = siguiente(raiz, capsys)
    assert (primero["accion"], primero["encargo"]) == (
        segundo["accion"],
        segundo["encargo"],
    )
    solucion(raiz, capsys, suyo("V1-R-02"))
    assert siguiente(raiz, capsys)["accion"] == "aplicar"
