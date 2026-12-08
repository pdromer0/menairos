"""La marca del issue de seguimiento y quién la exige (T-12).

Con la tarea ``cierre``, el publicador, la puerta de ``revisar``, ``politica`` y
la fusión exigen que el issue sea el de seguimiento de su hito. El PR de una
tarea normal sigue igual en los cuatro: ni siquiera llegan a mirar la marca.
Datos sintéticos.
"""

from pathlib import Path
from typing import Any

import pytest
from ayuda_politica import Proyecto
from ayuda_publicar import (
    CUERPO_ISSUE,
    CUERPO_SEGUIMIENTO,
    ISSUE,
    MARCA_SEGUIMIENTO,
    RAMA,
    REPO,
    crea,
    salida,
)
from doble_github import APP_BOT, IMPOSTOR_BOT, FakeGitHub, user
from test_fusion import decide as decide_fusion
from test_fusion import verdes

from menairos import app_comments as ac
from menairos import publisher, session_review, tracking
from menairos.github import GitHub

CIERRE = "chore/h1-cierre"
HITO_2 = (
    "<!-- menairos:comentario tipo=seguimiento hito=2 tarea=cierre "
    "papel=seguimiento intento=1 ejecucion=5 huella=fe4bb75637f4657e -->\n"
)


def _issue(cuerpo: str, autor: Any = APP_BOT, **extra: Any) -> dict[str, Any]:
    return {"number": 7, "body": cuerpo, "user": autor, **extra}


# ── La marca ────────────────────────────────────────────────────────────────


def test_la_marca_es_la_primera_linea_y_no_cambia() -> None:
    assert tracking.tracking_mark(1, 5).text == MARCA_SEGUIMIENTO
    assert ac.read_mark(CUERPO_SEGUIMIENTO) == tracking.tracking_mark(1, 5)
    assert tracking.tracked_milestone(CUERPO_SEGUIMIENTO) == 1
    assert tracking.tracked_milestone(HITO_2) == 2


@pytest.mark.parametrize(
    "cuerpo",
    [
        None,
        "",
        "Seguimiento del hito 1.\n",
        f"Antes.\n{MARCA_SEGUIMIENTO}\n",
        f"```\n{MARCA_SEGUIMIENTO}\n```\n",
        MARCA_SEGUIMIENTO.replace("hito=1", "hito=2"),  # la huella es del 1
        MARCA_SEGUIMIENTO.replace("tipo=seguimiento", "tipo=metricas"),
        MARCA_SEGUIMIENTO.replace("papel=seguimiento", "papel=cerrar"),
        MARCA_SEGUIMIENTO.replace("tarea=cierre", "tarea=T-05"),
    ],
    ids=[
        "sin-cuerpo",
        "vacio",
        "sin-marca",
        "segunda-linea",
        "en-codigo",
        "huella-de-otro-hito",
        "otro-tipo",
        "otro-papel",
        "con-tarea",
    ],
)
def test_lo_que_no_es_la_marca(cuerpo: str | None) -> None:
    assert tracking.tracked_milestone(cuerpo) is None


def test_el_seguimiento_es_de_la_app_o_del_dueno() -> None:
    dueno = REPO.split("/")[0]
    assert tracking.is_tracking(_issue(CUERPO_SEGUIMIENTO), dueno, 1)
    assert tracking.is_tracking(_issue(CUERPO_SEGUIMIENTO, user(dueno)), dueno, 1)
    crlf = CUERPO_SEGUIMIENTO.replace("\n", "\r\n")
    assert tracking.is_tracking(_issue(crlf), dueno, 1)


@pytest.mark.parametrize(
    "issue",
    [
        _issue(CUERPO_SEGUIMIENTO, user("otra-persona")),
        _issue(CUERPO_SEGUIMIENTO, IMPOSTOR_BOT),
        _issue(CUERPO_SEGUIMIENTO, None),
        _issue(CUERPO_SEGUIMIENTO, pull_request={"url": "x"}),
        _issue(CUERPO_SEGUIMIENTO + CUERPO_ISSUE),
        _issue(HITO_2),
    ],
    ids=["ajeno", "impostor", "sin-autor", "es-un-pr", "con-tarea", "otro-hito"],
)
def test_lo_que_no_es_el_seguimiento_del_hito(issue: dict[str, Any]) -> None:
    assert not tracking.is_tracking(issue, REPO.split("/")[0], 1)


# ── Con cierre, los cuatro la exigen ────────────────────────────────────────


@pytest.mark.parametrize("cuerpo", ["Tabla.\n", HITO_2], ids=["sin-marca", "otro-hito"])
def test_la_puerta_politica_y_fusion_exigen_la_marca(
    tmp_path: Path, doble_github: FakeGitHub, cuerpo: str
) -> None:
    p = Proyecto(tmp_path / "cierre", doble_github, rama=CIERRE)
    doble_github.issues[1]["body"] = cuerpo
    with pytest.raises(session_review.Refused) as rechazo:
        session_review.prepare(
            p.raiz,
            REPO,
            p.pr,
            p.cabeza,
            client=GitHub(doble_github, read_only=True),
        )
    assert rechazo.value.reason == "sin-seguimiento"
    politica = p.decide()
    assert (politica.action, politica.reasons) == ("retener", ("sin-identidad",))
    assert politica.identity == "sin-seguimiento"
    verdes(p)
    fusion = decide_fusion(p)
    assert fusion.action == "nada" and fusion.reason != "pr-de-cierre"


@pytest.mark.parametrize("cuerpo", ["Tabla.\n", HITO_2], ids=["sin-marca", "otro-hito"])
def test_el_publicador_exige_la_marca(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    doble_github: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    cuerpo: str,
) -> None:
    esc = crea(tmp_path, monkeypatch, doble_github)
    numero = doble_github.add_issue("Seguimiento", cuerpo, author=APP_BOT)["number"]
    codigo, informe, error = esc.publica(
        capsys, "cerrar", tarea="cierre", issue=str(numero)
    )
    assert (codigo, informe) == (2, None)
    assert "no es un issue de seguimiento del hito 1" in error
    assert [c for c in doble_github.calls if c.method != "GET"] == []
    assert esc.sistema.git == []


# ── Una tarea normal sigue igual ────────────────────────────────────────────


@pytest.fixture
def sin_mirar_la_marca(monkeypatch: pytest.MonkeyPatch) -> None:
    """Falla si algo mira la marca de seguimiento."""

    def mira(*args: object) -> bool:
        raise AssertionError("una tarea normal no mira la marca de seguimiento")

    monkeypatch.setattr(tracking, "is_tracking", mira)
    monkeypatch.setattr(publisher, "is_tracking", mira)


def test_una_tarea_normal_se_revisa_pasa_politica_y_se_fusiona(
    tmp_path: Path, doble_github: FakeGitHub, sin_mirar_la_marca: None
) -> None:
    p = Proyecto(tmp_path / "tarea", doble_github)
    puerta = session_review.prepare(
        p.raiz, REPO, p.pr, p.cabeza, client=GitHub(doble_github, read_only=True)
    )
    assert (puerta.go, puerta.reason, puerta.issue, puerta.task) == (
        True,
        "revisar",
        1,
        "T-05",
    )
    assert (puerta.milestone, puerta.branch) == (1, RAMA)
    politica = p.decide()
    assert (politica.action, politica.reasons, politica.identity) == ("pasar", (), None)
    verdes(p)
    fusion = decide_fusion(p)
    assert (fusion.action, fusion.reason) == ("fusionar", "lista")


def test_una_tarea_normal_se_publica_igual(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    doble_github: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
    sin_mirar_la_marca: None,
) -> None:
    esc = crea(tmp_path, monkeypatch, doble_github)
    punta = esc.commit(esc.main, "a.txt")
    esc.bundle()
    esc.escribe(salida())
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 0
    assert informe is not None and informe["ok"] and informe["rama"] == RAMA
    assert esc.punta() == punta
    [pr] = doble_github.pulls.values()
    assert pr["head"]["ref"] == RAMA and f"## Closes #{ISSUE}" in pr["body"]
    assert [ac.read_mark(c) for c in esc.comentarios()] != []
    assert esc.etiquetas() == ["tipo:tarea"]
