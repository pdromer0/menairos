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
CUERPO = (
    "## Resumen\n\nAlgo.\n\n## Métricas\n\n"
    "- Plan aprobado: 2026-12-01T08:00:00Z\n- N3: 4 min\n- PR abierto:\n"
)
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
    documento = salida()
    documento["pr"]["cuerpo"] = CUERPO
    esc.escribe(documento)


def _avisos(esc: Escenario) -> tuple[str, ...] | None:
    """Los del comentario de métricas, que es el que cuenta el informe."""
    [cuerpo] = [
        c
        for c in esc.comentarios()
        if (marca := ac.read_mark(c)) is not None and marca.kind == "metricas"
    ]
    return ac.read_metrics(cuerpo).warnings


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
    codigo, informe, err = esc.publica(capsys)
    assert codigo == 0 and informe is not None
    assert informe["ok"] and informe["entregada"] is True
    assert informe["avisos"] == [] and err == ""
    assert _avisos(esc) == ()


@CORTES
def test_entregada_y_cortada_es_verde(
    esc: Escenario, capsys: pytest.CaptureFixture[str], facts: Facts
) -> None:
    _entrega(esc)
    _hechos(esc, facts)
    codigo, informe, err = esc.publica(capsys)
    assert codigo == 0 and informe is not None
    assert informe["ok"] and informe["entregada"] is True
    assert len(esc.doble.pulls) == 1
    aviso = "fallo-con-entrega" if facts is FALLO else "tope-con-entrega"
    assert informe["avisos"] == [aviso]
    assert err == f"::warning title=Menairos::{ac.WARNINGS[aviso]}\n"
    assert _avisos(esc) == (aviso,)
    # Al repetirlo, el comentario no cambia, pero el aviso vuelve a salir.
    assert esc.publica(capsys)[2] == err
    assert _avisos(esc) == (aviso,)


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
    assert informe["avisos"] == [] and _avisos(esc) == ()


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


# ── Los avisos de las líneas de Métricas ────────────────────────────────────


@pytest.mark.parametrize(
    ("viejo", "nuevo", "avisos"),
    [
        ("- N3: 4 min", "- N3:", ["n3-sin-dato"]),
        ("- N3: 4 min", "- N3: sin dato", ["n3-sin-dato"]),
        ("2026-12-01T08:00:00Z", "ayer", ["plan-sin-dato"]),
        (CUERPO, "Sin secciones.", ["plan-sin-dato", "n3-sin-dato"]),
    ],
)
def test_un_dato_que_falta_avisa_y_sigue_en_verde(
    esc: Escenario,
    capsys: pytest.CaptureFixture[str],
    viejo: str,
    nuevo: str,
    avisos: list[str],
) -> None:
    _entrega(esc)
    documento = salida()
    documento["pr"]["cuerpo"] = CUERPO.replace(viejo, nuevo)
    esc.escribe(documento)
    _hechos(esc, SOLA)
    codigo, informe, err = esc.publica(capsys)
    assert codigo == 0 and informe is not None and informe["avisos"] == avisos
    assert err.count("::warning title=Menairos::") == len(avisos)
    assert _avisos(esc) == tuple(avisos)


def test_el_tope_va_el_primero_y_no_tapa_los_demas(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _entrega(esc)
    documento = salida()
    documento["pr"]["cuerpo"] = "Sin secciones."
    esc.escribe(documento)
    _hechos(esc, TOPE)
    esc.publica(capsys)
    assert _avisos(esc) == ("tope-con-entrega", "plan-sin-dato", "n3-sin-dato")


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
    cuerpo = ac.pull_body(CUERPO, ISSUE, "2026-12-01T09:00:00Z")
    esc.doble.add_pull(RAMA, cuerpo, head_sha=cabeza)
    esc.commit(cabeza, "b.txt")
    esc.bundle(f"refs/heads/{RAMA}", excluye=cabeza)
    esc.escribe(salida(papel="corregir"))
    _hechos(esc, facts)
    codigo, informe, _ = esc.publica(capsys, "corregir", cabeza=cabeza)
    assert codigo == 0 and informe is not None and informe["entregada"] is True
    # Conserva el plan del PR, pero no su N3, que es la de otro commit (P6).
    assert informe["avisos"][-1] == "n3-sin-dato"
    assert len(informe["avisos"]) == (1 if facts is SOLA else 2)
