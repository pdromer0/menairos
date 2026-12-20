"""Tests de qué impide aprobar y publicar con un informe de formato 2 (T-05, criterio 5)

E15, `spec aprobar` y `spec publicar` bloquean con un hallazgo `abierto`, `de-pedro` o
`aparcado` y con un bloqueante `sin-resolver`, y dejan pasar una mejora `sin-resolver`.
Un `sin-resolver` de una validación anterior deja de bloquear si la última acabó sin
bloqueantes `sin-resolver`, salvo que sea B3. Datos sintéticos.
"""

import json
from datetime import date
from pathlib import Path

import pytest
from ayuda_informe2 import INFORME, escribir2, hallazgo, informe2
from ayuda_spec import proyecto, rellenar
from doble_github import FakeGitHub

from menairos import (
    spec_report,
    spec_review,
    spec_review_rounds,
    spec_state,
    spec_validation,
)
from menairos.cli import main
from menairos.spec_publication import publish_spec
from menairos.spec_review_rounds import ReviewRefused
from menairos.spec_validation import validate_spec

HOY = date(2026, 12, 19)
PEDIDO = {"de-pedro": "duda", "aparcado": "refuerza", "abierto": "refuerza"}


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    """Un proyecto con las ocho fases cerradas."""
    raiz = proyecto(tmp_path / "ejemplo")
    estado = spec_state.new_state()
    for fase in range(1, 9):
        rellenar(raiz, fase)
        estado = spec_state.close(estado, fase, f"f{fase}")
    spec_state.write(raiz, estado)
    return raiz


def _e15(raiz: Path) -> list[tuple[str, str, str]]:
    return [
        (e.file, e.path, e.message)
        for e in validate_spec(raiz, 1).errors
        if e.code == "E15"
    ]


def _bloquean(texto: str) -> list[str]:
    permitidos = (*spec_review.documents(1), spec_review.report_file(1))
    informe, problemas = spec_report.parse(texto, permitidos)
    assert problemas == []
    return [f.id for f in spec_report.blocking(informe)]


# ── Qué hallazgos bloquean ──────────────────────────────────────────────────


@pytest.mark.parametrize("caso", ["no", "B1", "B3"])
@pytest.mark.parametrize("estado", ["abierto", "de-pedro", "aparcado"])
def test_un_hallazgo_pendiente_bloquea_sea_o_no_bloqueante(
    estado: str, caso: str
) -> None:
    texto = informe2(hallazgo(1, 1, estado, clase=PEDIDO[estado], caso=caso))
    assert _bloquean(texto) == ["V1-R-01"]


@pytest.mark.parametrize("estado", ["resuelto", "descartado"])
def test_lo_cerrado_no_bloquea(estado: str) -> None:
    assert _bloquean(informe2(hallazgo(1, 1, estado, caso="B1"))) == []


def test_una_mejora_sin_resolver_pasa() -> None:
    assert _bloquean(informe2(hallazgo(1, 1, "sin-resolver", caso="no"))) == []


@pytest.mark.parametrize("caso", ["B1", "B2", "B3", "B4"])
def test_un_bloqueante_sin_resolver_de_la_ultima_validacion_bloquea(caso: str) -> None:
    texto = informe2(hallazgo(1, 1, "sin-resolver", caso=caso))
    assert _bloquean(texto) == ["V1-R-01"]


@pytest.mark.parametrize("caso", ["B1", "B2", "B4"])
def test_el_de_una_validacion_anterior_deja_de_bloquear_si_la_ultima_acabo_limpia(
    caso: str,
) -> None:
    texto = informe2(
        hallazgo(1, 1, "sin-resolver", caso=caso),
        hallazgo(2, 1, "resuelto"),
        hallazgo(2, 2, "sin-resolver", caso="no"),
        validaciones=2,
    )
    assert _bloquean(texto) == []


def test_un_b3_de_una_validacion_anterior_sigue_bloqueando() -> None:
    texto = informe2(
        hallazgo(1, 1, "sin-resolver", caso="B3"),
        hallazgo(2, 1, "resuelto"),
        validaciones=2,
    )
    assert _bloquean(texto) == ["V1-R-01"]


def test_una_ultima_validacion_sin_ningun_hallazgo_tambien_cuenta_como_limpia() -> None:
    texto = informe2(hallazgo(1, 1, "sin-resolver", caso="B1"), validaciones=2)
    assert _bloquean(texto) == []


def test_si_la_ultima_sigue_en_curso_las_anteriores_siguen_bloqueando() -> None:
    texto = informe2(
        hallazgo(1, 1, "sin-resolver", caso="B1"), validaciones=2, en_curso="sí"
    )
    assert _bloquean(texto) == ["V1-R-01"]


def test_si_la_ultima_deja_un_bloqueante_sin_resolver_bloquean_todos() -> None:
    texto = informe2(
        hallazgo(1, 1, "sin-resolver", caso="B2"),
        hallazgo(2, 1, "sin-resolver", caso="B1"),
        hallazgo(2, 2, "sin-resolver", caso="no"),
        validaciones=2,
    )
    assert _bloquean(texto) == ["V1-R-01", "V2-R-01"]


def test_con_tres_validaciones_vale_la_ultima() -> None:
    texto = informe2(
        hallazgo(1, 1, "sin-resolver", caso="B2"),
        hallazgo(2, 1, "sin-resolver", caso="B1"),
        validaciones=3,
    )
    assert _bloquean(texto) == []
    sucia = informe2(
        hallazgo(1, 1, "sin-resolver", caso="B2"),
        hallazgo(2, 1, "sin-resolver", caso="B1"),
        hallazgo(3, 1, "sin-resolver", caso="B1"),
        validaciones=3,
    )
    assert _bloquean(sucia) == ["V1-R-01", "V2-R-01", "V3-R-01"]


def test_un_pendiente_anterior_bloquea_aunque_la_ultima_acabe_limpia() -> None:
    texto = informe2(
        hallazgo(1, 1, "de-pedro", clase="duda"),
        hallazgo(2, 1, "resuelto"),
        validaciones=2,
    )
    assert _bloquean(texto) == ["V1-R-01"]


# ── E15 ─────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("hallazgo_pendiente", "seccion", "fragmento"),
    [
        (hallazgo(1, 1, "abierto"), "sin-resolver", "sigue abierto"),
        (
            hallazgo(1, 1, "de-pedro", clase="duda"),
            "de-pedro",
            "espera la respuesta de Pedro",
        ),
        (hallazgo(1, 1, "aparcado"), "de-pedro", "está aparcado"),
        (
            hallazgo(1, 1, "sin-resolver", caso="B2"),
            "sin-resolver",
            "es un bloqueante B2 sin resolver: falta decidirlo",
        ),
        (
            hallazgo(1, 1, "sin-resolver", caso="B3"),
            "sin-resolver",
            "es un bloqueante B3 sin resolver: lo cierra Pedro",
        ),
    ],
)
def test_e15_da_un_error_por_hallazgo_con_su_id_su_documento_y_su_seccion(
    raiz: Path, hallazgo_pendiente: str, seccion: str, fragmento: str
) -> None:
    escribir2(raiz, informe2(hallazgo_pendiente))
    ((fichero, ruta, mensaje),) = _e15(raiz)
    assert (fichero, ruta) == (INFORME, f"#{seccion}")
    assert mensaje.startswith("el hallazgo V1-R-01 («docs/specs/hito-1.md» § Objetivo)")
    assert fragmento in mensaje


def test_e15_da_uno_por_cada_pendiente(raiz: Path) -> None:
    escribir2(
        raiz,
        informe2(
            hallazgo(1, 1, "abierto"),
            hallazgo(1, 2, "aparcado"),
            hallazgo(1, 3, "resuelto"),
            hallazgo(1, 4, "sin-resolver", caso="no"),
        ),
    )
    assert [m.split(" ")[2] for _, _, m in _e15(raiz)] == ["V1-R-02", "V1-R-01"]


def test_un_informe_sin_pendientes_valida(raiz: Path) -> None:
    escribir2(
        raiz, informe2(hallazgo(1, 1, "resuelto"), hallazgo(1, 2, "sin-resolver"))
    )
    assert validate_spec(raiz, 1).ok


@pytest.mark.parametrize(
    "texto",
    [
        informe2(hallazgo(1, 1, "resuelto")).replace(
            "**Estado:** resuelto", "**Estado:** x"
        ),
        informe2(hallazgo(1, 1, "resuelto")).replace("## Resumen", "## Otra"),
        informe2(hallazgo(1, 1, "resuelto")).replace(
            "> **Formato:** 2.", "> **Formato:** 2. x"
        ),
    ],
    ids=["estado-mal", "seccion-mal", "cabecera-mal"],
)
def test_e15_si_el_informe_no_se_puede_leer_entero(raiz: Path, texto: str) -> None:
    escribir2(raiz, texto)
    e15 = _e15(raiz)
    assert e15
    assert all(
        "no se puede comprobar qué hallazgos quedan pendientes" in m for _, _, m in e15
    )


def test_e15_sale_en_la_orden(raiz: Path, capsys: pytest.CaptureFixture[str]) -> None:
    escribir2(raiz, informe2(hallazgo(1, 1, "abierto")))
    assert main(["spec", "validar", "--raiz", str(raiz), "--json"]) == 1
    salida = json.loads(capsys.readouterr().out)
    assert [(e["codigo"], e["fichero"]) for e in salida["errores"]] == [
        ("E15", INFORME)
    ]


# ── spec aprobar y spec publicar ────────────────────────────────────────────

PENDIENTES = [
    hallazgo(1, 1, "abierto"),
    hallazgo(1, 1, "de-pedro", clase="duda"),
    hallazgo(1, 1, "aparcado"),
    hallazgo(1, 1, "sin-resolver", caso="B1"),
]
IDS = ["abierto", "de-pedro", "aparcado", "bloqueante-sin-resolver"]


@pytest.mark.parametrize("pendiente", PENDIENTES, ids=IDS)
def test_aprobar_no_aprueba_con_un_pendiente(raiz: Path, pendiente: str) -> None:
    escribir2(raiz, informe2(pendiente))
    with pytest.raises(ReviewRefused) as error:
        spec_review_rounds.approve(raiz, today=HOY)
    assert error.value.reason == "capa-1"
    assert any("E15" in p and "V1-R-01" in p for p in error.value.problems)
    assert spec_state.read(raiz).mark(1) == spec_state.Mark()


@pytest.mark.parametrize("pendiente", PENDIENTES, ids=IDS)
def test_aprobar_vuelve_a_mirar_si_el_informe_cambio_tras_la_capa_1(
    raiz: Path, pendiente: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    sin_errores = spec_validation.Report(1, "docs/specs/hito-1.tareas.yaml", (), ())
    monkeypatch.setattr(spec_review_rounds, "validate_spec", lambda *_: sin_errores)
    escribir2(raiz, informe2(pendiente))
    with pytest.raises(ReviewRefused) as error:
        spec_review_rounds.approve(raiz, today=HOY)
    assert error.value.reason == "capa-1"
    assert error.value.problems[0].startswith("el hallazgo V1-R-01")
    assert spec_state.read(raiz).mark(1) == spec_state.Mark()


def test_aprobar_vuelve_a_mirar_si_el_informe_ya_no_se_lee(
    raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sin_errores = spec_validation.Report(1, "docs/specs/hito-1.tareas.yaml", (), ())
    monkeypatch.setattr(spec_review_rounds, "validate_spec", lambda *_: sin_errores)
    escribir2(raiz, informe2(hallazgo(1, 1, "resuelto")).replace("Ninguno.", "Algo", 1))
    with pytest.raises(ReviewRefused) as error:
        spec_review_rounds.approve(raiz, today=HOY)
    assert error.value.reason == "formato"


def test_aprobar_aprueba_con_una_mejora_sin_resolver_y_sin_rondas(raiz: Path) -> None:
    escribir2(
        raiz,
        informe2(hallazgo(1, 1, "resuelto", caso="B1"), hallazgo(1, 2, "sin-resolver")),
    )
    aprobacion = spec_review_rounds.approve(raiz, today=HOY)
    assert (aprobacion.day, aprobacion.new) == ("2026-12-19", True)
    assert spec_state.read(raiz).mark(1) == spec_state.Mark(approved="2026-12-19")


def test_aprobar_con_un_bloqueante_anterior_y_la_ultima_limpia(raiz: Path) -> None:
    escribir2(
        raiz,
        informe2(
            hallazgo(1, 1, "sin-resolver", caso="B1"),
            hallazgo(2, 1, "resuelto"),
            validaciones=2,
        ),
    )
    spec_review_rounds.approve(raiz, today=HOY)
    assert spec_state.read(raiz).mark(1).approved == "2026-12-19"


def test_aprobar_con_un_b3_anterior_no_aprueba(raiz: Path) -> None:
    escribir2(
        raiz,
        informe2(
            hallazgo(1, 1, "sin-resolver", caso="B3"),
            hallazgo(2, 1, "resuelto"),
            validaciones=2,
        ),
    )
    with pytest.raises(ReviewRefused):
        spec_review_rounds.approve(raiz, today=HOY)


@pytest.mark.parametrize("seco", [True, False])
@pytest.mark.parametrize("pendiente", PENDIENTES, ids=IDS)
def test_publicar_no_publica_con_un_pendiente_ni_llama_a_github(
    raiz: Path, doble_github: FakeGitHub, pendiente: str, seco: bool
) -> None:
    escribir2(raiz, informe2(pendiente))
    resultado = publish_spec(raiz, 1, dry_run=seco)
    assert [e["codigo"] for e in resultado.errors] == ["E15"]
    assert doble_github.calls == []


def test_publicar_deja_pasar_una_mejora_sin_resolver(
    raiz: Path, doble_github: FakeGitHub
) -> None:
    escribir2(raiz, informe2(hallazgo(1, 1, "sin-resolver", caso="no")))
    resultado = publish_spec(raiz, 1, dry_run=True)
    assert "E15" not in [e["codigo"] for e in resultado.errors]
