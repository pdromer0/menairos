"""Las mejoras que decide el solucionador en una revisión que sale sin bloqueantes y
no tiene otra detrás, la revisión corta y la revisión de los cambios de la pasada, se
escriben, con la capa 1 en verde, y el informe y el JSON de la CLI dicen que nadie las
revisó (#213). Datos sintéticos."""

from pathlib import Path
from typing import Any

import pytest
from ayuda_bucle import (
    DOC,
    arreglar,
    crear_raiz,
    de_pedro,
    empezar,
    en_informe,
    estado_bucle,
    estados,
    guardar,
    hallazgo,
    informe,
    limpio,
    orden,
    responder,
    respuesta,
    revision,
    siguiente,
    solucion,
    suyo,
    ultimo_mensaje,
    vuelta,
)
from ayuda_informe2 import hallazgo as hallazgo_informe

from menairos.spec_validation import validate_spec

MEJORA = "Una frase evita un fallo probable."


@pytest.fixture
def raiz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return crear_raiz(tmp_path, monkeypatch)


def _hasta_la_corta(raiz: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """El caso peor: cuatro vueltas con bloqueantes y la revisión corta en marcha."""
    empezar(raiz, capsys)
    piezas = ["Objetivo", "Bloque de trabajo"]
    cuentan = [3, 2, 1, 1]
    datos: dict[str, Any] = {}
    for numero, total in enumerate(cuentan):
        primero = 1 + sum(cuentan[:numero])
        ids = [f"V1-R-{primero + i:02d}" for i in range(total)]
        texto = revision(
            [hallazgo(primero + i, piezas[numero % 2]) for i in range(total)]
        )
        datos = vuelta(
            raiz, capsys, texto, [suyo(n) for n in ids], f"Arreglo {numero}."
        )
    assert (datos["estado"], datos["paso"]) == ("corta", "revisar")


# ── La revisión corta ───────────────────────────────────────────────────────


def test_la_revision_corta_sin_bloqueantes_escribe_sus_mejoras_y_lo_dice(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_la_corta(raiz, capsys)
    mejora = hallazgo(8, "Objetivo", MEJORA)
    datos = vuelta(
        raiz,
        capsys,
        revision([], [mejora]),
        [suyo("V1-R-08", clase="mejora")],
        "Mejora 8.",
    )
    # Se aplicó, sin abrir otra vuelta, y con nada pendiente el bucle se cierra.
    assert (datos["estado"], datos["paso"]) == ("cerrado", None)
    assert "Mejora 8." in (raiz / DOC).read_text(encoding="utf-8")
    assert estados(raiz)["V1-R-08"] == "resuelto"
    assert [v["estado"] for v in estado_bucle(raiz)["vueltas"]][-1] == "corta"
    assert len(estado_bucle(raiz)["vueltas"]) == 5
    assert ultimo_mensaje(raiz) == "docs: arreglos de la revisión corta (V1) del hito 1"
    assert limpio(raiz)
    # El informe y la CLI dicen que nadie la revisó.
    assert datos["avisos"] == [
        "Se escribieron sin otra revisión (revisión corta): V1-R-08. "
        "Míralas antes de aprobar."
    ]
    assert (
        "- V1: se escribieron sin otra revisión, en la revisión corta: V1-R-08."
        in informe(raiz).summary
    )
    assert [e for e in validate_spec(raiz, 1).errors if e.code != "E15"] == []


def test_la_revision_corta_con_bloqueantes_no_escribe_mejoras(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_la_corta(raiz, capsys)
    texto = revision([hallazgo(8)], [hallazgo(9, "Objetivo", MEJORA)])
    datos = vuelta(
        raiz,
        capsys,
        texto,
        [suyo("V1-R-08"), suyo("V1-R-09", clase="mejora")],
    )
    assert (datos["estado"], datos["paso"]) == ("informe", None)
    assert estados(raiz)["V1-R-09"] != "resuelto"
    assert datos["avisos"] == []
    assert "Mejora" not in (raiz / DOC).read_text(encoding="utf-8")


def test_la_revision_corta_limpia_no_pide_aplicar_ni_avisa(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_la_corta(raiz, capsys)
    datos = vuelta(raiz, capsys, revision(), [])
    assert (datos["estado"], datos["paso"], datos["avisos"]) == ("cerrado", None, [])
    assert not any("sin otra revisión" in linea for linea in informe(raiz).summary)


def test_una_mejora_de_la_corta_con_la_capa_1_en_rojo_se_deshace_y_para(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_la_corta(raiz, capsys)
    texto = revision([], [hallazgo(8, "Objetivo", MEJORA)])
    orden(raiz, capsys, "siguiente")
    guardar(raiz, capsys, "revision", texto)
    guardar(raiz, capsys, "solucion", respuesta(suyo("V1-R-08", clase="mejora")))
    tareas = raiz / "docs/specs/hito-1.tareas.yaml"
    tareas.write_text(
        tareas.read_text(encoding="utf-8").replace('titulo: "Primer hito"\n', ""),
        encoding="utf-8",
    )
    codigo, datos = guardar(
        raiz, capsys, "solucion", respuesta(suyo("V1-R-08", clase="mejora"))
    )
    assert (codigo, datos["motivo"]) == (1, "capa-1")
    assert estado_bucle(raiz)["paso"] == "aplicar"


# ── La pasada ───────────────────────────────────────────────────────────────

PREGUNTA = hallazgo_informe(1, 1, "de-pedro", clase="duda")


def _hasta_la_revision_de_la_pasada(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA])
    responder(raiz, capsys, "V1-R-01: b")
    arreglar(raiz, "Lo que decidió Pedro.")
    pedro = suyo("V1-R-01", clase="duda")
    assert solucion(raiz, capsys, pedro)["paso"] == "revisar"
    assert siguiente(raiz, capsys)["accion"] == "revisar"


def test_la_revision_de_los_cambios_de_la_pasada_escribe_sus_mejoras_y_cierra_avisando(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_la_revision_de_la_pasada(raiz, capsys)
    texto = revision([], [hallazgo(2, "Objetivo", MEJORA)])
    codigo, datos = guardar(raiz, capsys, "revision", texto)
    assert (codigo, datos["paso"]) == (0, "clasificar")
    codigo, datos = guardar(
        raiz, capsys, "solucion", respuesta(suyo("V1-R-02", clase="mejora"))
    )
    assert (codigo, datos["paso"]) == (0, "aplicar")
    arreglar(raiz, "Mejora 2.")
    codigo, datos = guardar(
        raiz, capsys, "solucion", respuesta(suyo("V1-R-02", clase="mejora"))
    )
    assert codigo == 0, datos
    # Sin abrir otra ronda: la pasada tuvo dos (decidir y cambios), y se cierra.
    assert (datos["estado"], datos["paso"]) == ("cerrado", None)
    assert len(estado_bucle(raiz)["vueltas"]) == 2
    assert "Mejora 2." in (raiz / DOC).read_text(encoding="utf-8")
    assert estados(raiz)["V1-R-02"] == "resuelto"
    assert datos["avisos"] == [
        "Se escribieron sin otra revisión (pasada): V1-R-02. Míralas antes de aprobar."
    ]
    assert (
        "- V1: se escribieron sin otra revisión, en la pasada: V1-R-02."
        in informe(raiz).summary
    )
    assert [e for e in validate_spec(raiz, 1).errors if e.code == "E15"] == []
    assert orden(raiz, capsys, "siguiente")[1]["accion"] == "cerrado"


def test_si_al_aplicarlas_el_solucionador_pasa_una_a_pedro_el_bucle_no_se_cierra(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_la_revision_de_la_pasada(raiz, capsys)
    texto = revision([], [hallazgo(2, "Objetivo", MEJORA)])
    guardar(raiz, capsys, "revision", texto)
    guardar(raiz, capsys, "solucion", respuesta(suyo("V1-R-02", clase="mejora")))
    # Al escribirla, ya no la ve clara: es de Pedro.
    codigo, datos = guardar(
        raiz, capsys, "solucion", respuesta(de_pedro("V1-R-02", "duda"))
    )
    assert codigo == 0, datos
    assert (datos["estado"], datos["paso"]) == ("informe", None)
    assert datos["avisos"] == []
    assert estados(raiz)["V1-R-02"] == "de-pedro"
    assert orden(raiz, capsys, "siguiente")[1]["accion"] == "informe"


def test_una_pasada_con_un_bloqueante_nuevo_no_escribe_mejoras(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_la_revision_de_la_pasada(raiz, capsys)
    texto = revision([hallazgo(2)], [hallazgo(3, "Objetivo", MEJORA)])
    guardar(raiz, capsys, "revision", texto)
    codigo, datos = guardar(
        raiz,
        capsys,
        "solucion",
        respuesta(suyo("V1-R-02"), suyo("V1-R-03", clase="mejora")),
    )
    assert (codigo, datos["estado"], datos["paso"]) == (0, "informe", None)
    assert estados(raiz)["V1-R-03"] != "resuelto"
    assert datos["avisos"] == []
