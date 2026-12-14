"""``menairos sesion cerrar``: si se lanza cerrar, y su marca (T-18, R-02 y R-24).

Con el hito de ``test_repaso_cierre``: sus dos tareas cerradas y su issue de
seguimiento abierto. El evento (``--issue``) y el repaso (``--hito``) deciden con
la misma función, dentro del grupo del hito; dos cierres a la vez dan una sola
sesión. Datos sintéticos.
"""

import json
from pathlib import Path

import pytest
from doble_github import APP_BOT, FakeGitHub
from test_repaso_cierre import REPO, Cierre

from menairos import cli, closing_launch
from menairos.github import GitHub
from menairos.spec_validation import UsageError


@pytest.fixture
def c(tmp_path: Path, doble_github: FakeGitHub) -> Cierre:
    return Cierre(tmp_path / "p", doble_github)


def _decide(c: Cierre, **cual: int) -> dict[str, object]:
    cliente = GitHub(c.doble, read_only=True)
    return closing_launch.decide(cliente, c.raiz, REPO, **cual)


def _aplica(c: Cierre, decision: dict[str, object], ejecucion: int) -> object:
    c.doble.writer = APP_BOT
    escritor = GitHub(c.doble, sleep=c.doble.sleeps.append)
    hecho = closing_launch.apply(escritor, REPO, decision, ejecucion)
    c.doble.writer = None
    return hecho


def test_la_ultima_tarea_cerrada_lo_lanza_con_el_seguimiento_abierto(
    c: Cierre,
) -> None:
    assert c.doble.issues[c.seguimiento]["state"] == "open"
    d = _decide(c, issue=c.tareas[1])
    assert d["lanzar"] is True
    assert (d["hito"], d["seguimiento"], d["intento"]) == (1, c.seguimiento, 1)
    assert (d["modelo"], d["esfuerzo"]) == ("sonnet", "high")


def test_el_repaso_decide_lo_mismo_que_el_evento(c: Cierre) -> None:
    assert _decide(c, milestone=1) == _decide(c, issue=c.tareas[0])


def test_con_una_tarea_abierta_no_lo_lanza(c: Cierre) -> None:
    c.doble.issues[c.tareas[0]]["state"] = "open"
    d = _decide(c, issue=c.tareas[1])
    assert (d["lanzar"], d["motivo"]) == (False, "tareas-abiertas")


@pytest.mark.parametrize("cual", ["seguimiento", "otro"])
def test_un_issue_que_no_es_una_tarea_no_lo_lanza(c: Cierre, cual: str) -> None:
    """Ni el seguimiento, que cierra la fusión del PR de cierre, ni otro issue."""
    numero = (
        c.seguimiento if cual == "seguimiento" else c.doble.add_issue("Otro")["number"]
    )
    d = _decide(c, issue=numero)
    assert (d["lanzar"], d["motivo"]) == (False, "no-es-tarea")


def test_dos_cierres_a_la_vez_dan_una_sola_sesion(c: Cierre) -> None:
    """El segundo entra en el grupo cuando el primero ya escribió su marca."""
    primero = _decide(c, issue=c.tareas[0])
    assert _aplica(c, primero, 700) == {
        "lanzado": True,
        "seguimiento": c.seguimiento,
        "intento": 1,
    }
    c.corre(700)
    segundo = _decide(c, issue=c.tareas[1])
    assert (segundo["lanzar"], segundo["motivo"]) == (False, "cerrar-vivo")


def test_con_la_rama_o_el_pr_de_cierre_no_lo_lanza(c: Cierre) -> None:
    c.ramas["chore/h1-cierre"] = "a" * 40
    d = _decide(c, issue=c.tareas[0])
    assert (d["lanzar"], d["accion"]) == (False, "escalar")
    c.ramas.clear()
    c.doble.add_pull("chore/h1-cierre", author=APP_BOT, state="closed")
    d = _decide(c, issue=c.tareas[0])
    assert (d["lanzar"], d["motivo"]) == (False, "pr-de-cierre")


def test_aplicar_sin_lanzar_no_escribe_y_aplicar_dos_veces_escribe_una(
    c: Cierre,
) -> None:
    antes = len(c.doble.comments.get(c.seguimiento, []))
    assert _aplica(c, {"lanzar": False}, 700) == {"lanzado": False}
    assert len(c.doble.comments.get(c.seguimiento, [])) == antes
    decision = _decide(c, milestone=1)
    _aplica(c, decision, 700)
    _aplica(c, decision, 700)
    assert len(c.doble.comments[c.seguimiento]) == antes + 1


def test_el_hito_0_tambien_se_lanza(c: Cierre) -> None:
    """Los workflows admiten el hito 0; la marca también (hito=0)."""
    decision = {"lanzar": True, "hito": 0, "seguimiento": c.seguimiento, "intento": 1}
    assert _aplica(c, decision, 700) == {
        "lanzado": True,
        "seguimiento": c.seguimiento,
        "intento": 1,
    }
    assert (
        "hito=0 tarea=cierre papel=cerrar"
        in c.doble.comments[c.seguimiento][-1]["body"]
    )


@pytest.mark.parametrize(
    "cambios",
    [{"hito": -1}, {"hito": True}, {"hito": "1"}, {"seguimiento": 0}, {"intento": 0}],
)
def test_aplicar_una_decision_mal_formada_no_escribe(
    c: Cierre, cambios: dict[str, object]
) -> None:
    decision = {"lanzar": True, "hito": 1, "seguimiento": c.seguimiento, "intento": 1}
    antes = len(c.doble.comments.get(c.seguimiento, []))
    with pytest.raises(UsageError, match="hito, seguimiento e intento"):
        _aplica(c, decision | cambios, 700)
    assert len(c.doble.comments.get(c.seguimiento, [])) == antes


def test_la_cli_decide_y_aplica(
    c: Cierre,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cli, "GitHub", lambda **o: GitHub(c.doble, **o))
    raiz = ["--repo", REPO, "--raiz", str(c.raiz)]
    assert cli.main(["sesion", "cerrar", *raiz, "--issue", str(c.tareas[0])]) == 0
    decision = json.loads(capsys.readouterr().out)
    assert decision["lanzar"] is True
    fichero = c.raiz / "decision.json"
    fichero.write_text(json.dumps(decision), encoding="utf-8")
    c.doble.writer = APP_BOT
    argv = ["sesion", "cerrar", *raiz, "--aplicar", str(fichero), "--ejecucion", "7"]
    assert cli.main(argv) == 0
    assert json.loads(capsys.readouterr().out)["lanzado"] is True
    assert cli.main(["sesion", "cerrar", *raiz]) == 2
    assert "--issue o --hito" in capsys.readouterr().err
