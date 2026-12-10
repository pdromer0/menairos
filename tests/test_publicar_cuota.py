"""El publicador y la cuota de Max agotada (T-16, hito-1.md 4.3; R-19).

El workflow deja `cuota.json` junto a `salida.json` (`salida completar`, con las dos
señales a la vez); el publicador lo lee y escribe el fallo con el motivo
`cuota-agotada`, que la política de intentos no cuenta. Con una salida válida que
publica (`pr-listo`, `escalado`), la bandera no cambia nada.
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from ayuda_publicar import (
    EJECUCION,
    ISSUE,
    REPO,
    Escenario,
    crea,
    salida,
    sin_metricas,
)
from doble_github import FakeGitHub

from menairos import app_comments as ac
from menairos import attempts, publisher, quota

RUN_URL = f"https://github.com/{REPO}/actions/runs/{EJECUCION}"


@pytest.fixture
def esc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, doble_github: FakeGitHub
) -> Escenario:
    monkeypatch.setattr(
        publisher, "_utc_now", lambda: datetime(2026, 12, 5, 17, 46, 56, tzinfo=UTC)
    )
    return crea(tmp_path, monkeypatch, doble_github)


def _bandera(esc: Escenario, ventana: str = "five_hour") -> None:
    (esc.artefacto / quota.QUOTA_FILE).write_text(
        json.dumps(quota.flag(ventana)), encoding="utf-8"
    )


def _motivos(esc: Escenario) -> list[str | None]:
    return [ac.failure_reason(c) for c in sin_metricas(esc.comentarios())]


def _historia(esc: Escenario) -> attempts.History:
    return attempts.history(
        esc.doble.comments.get(ISSUE, []), milestone=1, task="T-05", role="implementar"
    )


def test_sin_salida_y_con_la_bandera_el_fallo_es_la_cuota(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """La sesión cortada por la cuota casi nunca deja su salida.json."""
    _bandera(esc)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == ac.QUOTA_REASON
    assert _motivos(esc) == [ac.QUOTA_REASON]
    assert esc.etiquetas() == ["tipo:tarea", "en-curso"]
    assert esc.doble.pulls == {}
    assert _historia(esc).attempts[0].outcome == attempts.QUOTA


def test_con_una_salida_invalida_y_la_bandera_tambien(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.escribe("{roto")
    _bandera(esc, "seven_day")
    assert esc.publica(capsys)[0] == 1
    assert _motivos(esc) == [ac.QUOTA_REASON]


def test_sin_la_bandera_el_motivo_es_el_de_siempre(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    assert esc.publica(capsys)[0] == 1
    assert _motivos(esc) == ["sin-salida"]
    assert _historia(esc).attempts[0].outcome == attempts.FAILED


@pytest.mark.parametrize(
    "contenido",
    [
        '{"cuota_agotada": true}',
        '{"cuota_agotada": true, "ventana": "overage"}',
        '{"cuota_agotada": "si", "ventana": "five_hour"}',
        "no es json",
    ],
)
def test_una_bandera_que_no_es_la_nuestra_no_cambia_el_motivo(
    esc: Escenario, capsys: pytest.CaptureFixture[str], contenido: str
) -> None:
    (esc.artefacto / quota.QUOTA_FILE).write_text(contenido, encoding="utf-8")
    assert esc.publica(capsys)[0] == 1
    assert _motivos(esc) == ["sin-salida"]


def test_con_un_fallo_de_la_sesion_y_la_bandera_deja_el_fallo_de_cuota_ademas(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """La sesión llegó a escribir su `fallo` provisional: se publica, y se anota
    que fue la cuota; la política cuenta un solo intento, sin gastarlo."""
    esc.escribe(salida("fallo"))
    _bandera(esc)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 0 and informe is not None and informe["motivo"] is None
    marcas = [m.kind if m else None for m in map(ac.read_mark, esc.comentarios())]
    assert marcas == ["sesion", "metricas", "fallo"]
    assert _motivos(esc)[-1] == ac.QUOTA_REASON
    [intento] = _historia(esc).attempts
    assert intento.outcome == attempts.QUOTA
    assert esc.etiquetas() == ["tipo:tarea", "en-curso"]


def test_repetir_el_publicador_no_repite_el_fallo_de_cuota(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.escribe(salida("fallo"))
    _bandera(esc)
    esc.publica(capsys)
    esc.publica(capsys)
    assert len(esc.comentarios()) == 3


@pytest.mark.parametrize("resultado", ["escalado", "plan-rechazado"])
def test_un_resultado_que_no_es_un_fallo_de_la_sesion_se_publica_como_siempre(
    esc: Escenario, capsys: pytest.CaptureFixture[str], resultado: str
) -> None:
    esc.escribe(salida(resultado))
    _bandera(esc)
    esc.publica(capsys)
    assert ac.QUOTA_REASON not in _motivos(esc)
    [intento] = _historia(esc).attempts
    assert intento.outcome != attempts.QUOTA


def test_un_pr_listo_con_la_bandera_se_publica_y_no_es_cuota(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """La sesión terminó su trabajo y la cuota se acabó después: vale su PR."""
    esc.commit(esc.main, "a.txt")
    esc.bundle()
    esc.escribe(salida())
    _bandera(esc)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 0 and informe is not None and informe["ok"]
    assert len(esc.doble.pulls) == 1
    assert ac.QUOTA_REASON not in _motivos(esc)


def test_la_cuota_no_gasta_intento_y_dos_fallos_de_verdad_si(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """De punta a punta con el publicador: cuota, fallo y fallo."""
    _bandera(esc)
    esc.publica(capsys)  # intento 1: cuota
    base: dict[str, Any] = {"modelo": "sonnet", "esfuerzo": "high"}
    uno = attempts.decide(_historia(esc), base)
    assert (uno.action, uno.failures, uno.attempt) == ("lanzar", 0, 2)
    (esc.artefacto / quota.QUOTA_FILE).unlink()
    esc.publica(capsys, intento="2")  # intento 2: fallo de verdad
    dos = attempts.decide(_historia(esc), base)
    assert (dos.action, dos.failures, dos.step) == (
        "lanzar",
        1,
        attempts.Step("opus", "high"),
    )


# ── Los hallazgos de /code-review de T-16 ───────────────────────────────────


def test_un_rechazo_que_no_es_de_una_sesion_cortada_conserva_su_motivo(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """Una rama ajena es un rechazo de seguridad: la cuota no lo disfraza ni lo
    deja pasar sin gastar intento."""
    punta = esc.commit(esc.main, "a.txt", rama="feat/h1-otra")
    del punta
    esc.bundle("refs/heads/feat/h1-otra")
    esc.escribe(salida())
    _bandera(esc)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "rama-ajena"
    assert _motivos(esc) == ["rama-ajena"]
    assert _historia(esc).attempts[0].outcome == attempts.FAILED


def test_una_salida_cortada_a_medias_con_la_bandera_es_la_cuota(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.escribe('{"version": 1, "tarea": "T-05", "res')
    _bandera(esc)
    assert esc.publica(capsys)[0] == 1
    assert _motivos(esc) == [ac.QUOTA_REASON]
