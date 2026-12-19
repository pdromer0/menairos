"""Tests del resultado del run (T-01 del hito 2, «El resultado del run»).

La sesión deja su job en verde aunque la corten, y es ``menairos publicar`` quien
sabe si la tarea se entregó: su código de salida pone el run en rojo o en verde.
"""

import json
from pathlib import Path

import pytest
from ayuda_publicar import (
    ISSUE,
    METRICAS,
    RAMA,
    Escenario,
    crea,
    salida,
    salida_revision,
)
from doble_github import FakeGitHub

from menairos import app_comments as ac
from menairos.session_facts import FACTS_FILE, Facts

SOLA = Facts(METRICAS, {})
TOPE = Facts(METRICAS, {}, "max_turnos", cut="tope")
"""Claude Code paró en ``--max-turns``."""
TOPE_DE_LA_ACCION = Facts({**METRICAS, "turnos": 229}, {}, cut="tope")
"""Acabó bien, pero la acción la dio por fallida (el 229 del piloto)."""
FALLO = Facts(None, {}, cut="fallo")
"""El tope de tiempo del paso, u otro fallo: sin ``result``."""


@pytest.fixture
def esc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, doble_github: FakeGitHub
) -> Escenario:
    return crea(tmp_path, monkeypatch, doble_github)


def _hechos(esc: Escenario, facts: Facts) -> None:
    (esc.artefacto / FACTS_FILE).write_text(
        json.dumps(facts.as_json()), encoding="utf-8"
    )


def _entrega(esc: Escenario) -> None:
    esc.commit(esc.main, "a.txt")
    esc.bundle(f"refs/heads/{RAMA}", excluye=esc.main)
    esc.escribe(salida())


CORTES = pytest.mark.parametrize(
    "facts",
    [TOPE, TOPE_DE_LA_ACCION, FALLO],
    ids=["tope", "tope-de-la-accion", "otro-fallo"],
)


# ── Las seis celdas de la tabla ─────────────────────────────────────────────


def test_entregada_y_acaba_sola_es_verde(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _entrega(esc)
    _hechos(esc, SOLA)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 0 and informe is not None
    assert informe["ok"] and informe["entregada"] is True


@CORTES
def test_entregada_y_cortada_es_verde(
    esc: Escenario, capsys: pytest.CaptureFixture[str], facts: Facts
) -> None:
    _entrega(esc)
    _hechos(esc, facts)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 0 and informe is not None
    assert informe["ok"] and informe["entregada"] is True
    assert len(esc.doble.pulls) == 1


def test_sin_entregar_y_acaba_sola_es_rojo(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.escribe(salida("fallo"))
    _hechos(esc, SOLA)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1 and informe is not None
    assert (informe["ok"], informe["entregada"]) == (False, False)


@CORTES
@pytest.mark.parametrize("resultado", [None, "fallo", "plan-rechazado", "escalado"])
def test_sin_entregar_y_cortada_es_rojo(
    esc: Escenario,
    capsys: pytest.CaptureFixture[str],
    facts: Facts,
    resultado: str | None,
) -> None:
    """También si llegó a dejar un escalado o un plan rechazado: como hasta ahora,
    cuando el rojo lo ponía el job de la sesión."""
    if resultado is not None:
        esc.escribe(salida(resultado))
    _hechos(esc, facts)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1 and informe is not None and informe["entregada"] is False
    assert informe["motivo"] == ("sin-salida" if resultado is None else None)


# ── Lo que sigue como estaba ────────────────────────────────────────────────


@pytest.mark.parametrize("resultado", ["plan-rechazado", "escalado"])
def test_un_escalado_o_un_plan_rechazado_que_acaba_solo_es_verde(
    esc: Escenario, capsys: pytest.CaptureFixture[str], resultado: str
) -> None:
    esc.escribe(salida(resultado))
    _hechos(esc, SOLA)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 0 and informe is not None and informe["entregada"] is False


@CORTES
def test_una_revision_cortada_no_cambia_el_publicador(
    esc: Escenario, capsys: pytest.CaptureFixture[str], facts: Facts
) -> None:
    """El rojo de ``revisar`` lo sigue poniendo el job de la sesión."""
    cabeza = esc.commit(esc.main, "a.txt")
    esc.sube(RAMA, cabeza)
    esc.doble.add_pull(RAMA, "cuerpo", head_sha=cabeza)
    esc.escribe(salida_revision(cabeza))
    _hechos(esc, facts)
    codigo, informe, _ = esc.publica(capsys, papel="revisar")
    assert codigo == 0 and informe is not None and informe["entregada"] is None


def test_un_metricas_json_de_la_v3_1_1_con_su_tope_tambien_cuenta(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.escribe(salida("escalado"))
    _hechos(esc, Facts(METRICAS, {}, "max_turnos"))
    assert esc.publica(capsys)[0] == 1


# ── corregir ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "facts",
    [SOLA, TOPE, TOPE_DE_LA_ACCION, FALLO],
    ids=["sola", "tope", "tope-de-la-accion", "otro-fallo"],
)
def test_una_correccion_que_actualiza_su_pr_es_verde(
    esc: Escenario, capsys: pytest.CaptureFixture[str], facts: Facts
) -> None:
    cabeza = esc.commit(esc.main, "a.txt")
    esc.sube(RAMA, cabeza)
    cuerpo = ac.pull_body(salida()["pr"]["cuerpo"], ISSUE, "2026-12-01T09:00:00Z")
    esc.doble.add_pull(RAMA, cuerpo, head_sha=cabeza)
    esc.commit(cabeza, "b.txt")
    esc.bundle(f"refs/heads/{RAMA}", excluye=cabeza)
    esc.escribe(salida(papel="corregir"))
    _hechos(esc, facts)
    codigo, informe, _ = esc.publica(capsys, "corregir", cabeza=cabeza)
    assert codigo == 0 and informe is not None and informe["entregada"] is True
