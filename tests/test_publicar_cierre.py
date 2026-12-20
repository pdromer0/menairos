"""Tests de ``menairos publicar`` con la identidad de cierre (T-05, 2.ª parte).

``--tarea cierre`` con el issue de seguimiento del hito: ``cerrar`` sube la rama
de cierre y abre el PR de cierre, y ``revisar`` y ``corregir`` actúan sobre ese
PR. Los comentarios y las métricas van al issue de seguimiento (criterios 1, 9,
10 y 11; R-03 y R-25). Datos sintéticos.
"""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from ayuda_publicar import (
    CUERPO_SEGUIMIENTO,
    EJECUCION,
    ISSUE,
    METRICAS,
    PLANTILLA,
    RAMA,
    REPO,
    Escenario,
    crea,
    salida_revision,
    sin_metricas,
)
from doble_github import APP_BOT, FakeGitHub, user

from menairos import app_comments as ac
from menairos import cli, publisher
from menairos.synchronization import closing_issue

CIERRE = "chore/h1-cierre"
INFORME = "docs/specs/hito-1/informe.md"
CORRECCION = "docs/specs/hito-1/correccion.tareas.yaml"
"""Lo que la rama de cierre puede tocar (T-16)."""
RUN_URL = f"https://github.com/{REPO}/actions/runs/{EJECUCION}"


@pytest.fixture
def esc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, doble_github: FakeGitHub
) -> Escenario:
    monkeypatch.setattr(
        publisher, "_utc_now", lambda: datetime(2026, 12, 5, 18, 0, 0, tzinfo=UTC)
    )
    return _con_seguimiento(crea(tmp_path, monkeypatch, doble_github))


def _con_seguimiento(esc: Escenario) -> Escenario:
    """El issue de seguimiento del hito 1 (el 2), de la App y con su marca."""
    issue = esc.doble.add_issue(
        "Seguimiento del hito 1", CUERPO_SEGUIMIENTO, author=APP_BOT
    )
    assert issue["number"] == SEGUIMIENTO
    return esc


SEGUIMIENTO = 2


def salida_cierre(
    papel: str = "cerrar", resultado: str = "pr-listo", **cambios: Any
) -> dict[str, Any]:
    """Un ``salida.json`` válido con la identidad de cierre."""
    base: dict[str, Any] = {
        "version": 1,
        "tarea": "cierre",
        "issue": SEGUIMIENTO,
        "papel": papel,
        "intento": 1,
        "resultado": resultado,
        "metricas": METRICAS,
    }
    if resultado == "pr-listo":
        cuerpo = PLANTILLA.replace("## Closes #N", f"## Closes #{SEGUIMIENTO}")
        base["pr"] = {"titulo": "chore: cierre del hito 1", "cuerpo": cuerpo}
    else:
        base["motivo"] = "Las comprobaciones no se pudieron ejecutar."
    return base | cambios


def _publica(
    esc: Escenario,
    capsys: pytest.CaptureFixture[str],
    papel: str = "cerrar",
    **mas: str,
) -> tuple[int, dict[str, Any] | None, str]:
    opciones = {"tarea": "cierre", "issue": str(SEGUIMIENTO)} | mas
    return esc.publica(capsys, papel, **opciones)


def _de(esc: Escenario, numero: int) -> list[str]:
    return [c["body"] for c in esc.doble.comments.get(numero, [])]


def _tipos(cuerpos: list[str]) -> list[str | None]:
    marcas = [ac.read_mark(cuerpo) for cuerpo in cuerpos]
    return [marca.kind if marca else None for marca in marcas]


def _escrituras(doble: FakeGitHub) -> list[str]:
    return [c.describe() for c in doble.calls if c.method != "GET"]


def _rama_de_cierre(esc: Escenario, *ficheros: str) -> str:
    """La rama de cierre desde ``main``, con su bundle; su punta."""
    punta = esc.commit(esc.main, *(ficheros or (INFORME,)), rama=CIERRE)
    esc.bundle(f"refs/heads/{CIERRE}")
    return punta


def _pr_de_cierre(esc: Escenario) -> tuple[str, int]:
    """La rama de cierre en GitHub con su PR abierto; su cabeza y su número."""
    cabeza = esc.commit(esc.main, INFORME, rama=CIERRE)
    esc.sube(CIERRE, cabeza)
    cuerpo = ac.pull_body(
        salida_cierre()["pr"]["cuerpo"], SEGUIMIENTO, "2026-12-05T12:00:00Z"
    )
    pr = esc.doble.add_pull(
        CIERRE,
        cuerpo,
        title="chore: cierre del hito 1",
        author=APP_BOT,
        head_sha=cabeza,
    )
    return cabeza, pr["number"]


def _fallo(esc: Escenario, motivo: str, papel: str = "cerrar") -> str:
    ruta = esc.artefacto / "salida.json"
    datos = ruta.read_bytes() if ruta.is_file() else b""
    marca = ac.Mark("fallo", 1, "cierre", papel, 1, EJECUCION, ac.output_digest(datos))
    return ac.failure_comment(marca, SEGUIMIENTO, RUN_URL, motivo)


# ── cerrar (criterio 10) ────────────────────────────────────────────────────


def test_cerrar_sube_la_rama_de_cierre_y_abre_el_pr_de_cierre(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    punta = _rama_de_cierre(esc)
    esc.escribe(salida_cierre())
    codigo, informe, _ = _publica(esc, capsys)
    assert codigo == 0 and informe is not None and informe["rama"] == CIERRE
    assert esc.punta(CIERRE) == punta and esc.punta(RAMA) is None
    [pr] = esc.doble.pulls.values()
    assert pr["head"]["ref"] == CIERRE and pr["title"] == "chore: cierre del hito 1"
    assert closing_issue(pr["body"]) == (SEGUIMIENTO, 1)
    assert ac.opened_value(pr["body"]) == "2026-12-05T18:00:00Z"
    assert _tipos(_de(esc, SEGUIMIENTO)) == ["metricas"]
    marca = ac.read_mark(_de(esc, SEGUIMIENTO)[0])
    assert marca is not None and (marca.task, marca.role) == ("cierre", "cerrar")
    assert _de(esc, ISSUE) == []
    assert esc.etiquetas() == ["tipo:tarea", "en-curso"]  # la de T-05, intacta
    assert _escrituras(esc.doble) == [
        f"POST repos/{REPO}/pulls",
        f"POST repos/{REPO}/issues/{SEGUIMIENTO}/comments",
    ]
    escritas = len(_escrituras(esc.doble))
    assert _publica(esc, capsys)[0] == 0  # repetirlo no escribe nada
    assert len(_escrituras(esc.doble)) == escritas
    assert len(esc.sistema.pushes()) == 1


def test_el_pr_de_cierre_no_lleva_plan_ni_n3_ni_avisa_de_ellos(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """No tiene plan aprobado: sigue como estaba (T-01 del hito 2, P5)."""
    _rama_de_cierre(esc)
    esc.escribe(salida_cierre())
    codigo, informe, err = _publica(esc, capsys)
    assert codigo == 0 and informe is not None
    assert informe["entregada"] is True and informe["avisos"] == []
    assert "::warning" not in err
    [pr] = esc.doble.pulls.values()
    assert "sin dato" not in pr["body"]
    assert "- PR abierto: " in pr["body"]


def test_cerrar_sin_artefacto_deja_el_fallo_en_el_seguimiento(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo, informe, _ = _publica(esc, capsys)
    assert codigo == 1 and informe is not None and informe["motivo"] == "sin-salida"
    assert sin_metricas(_de(esc, SEGUIMIENTO)) == [_fallo(esc, "sin-salida")]
    assert _de(esc, ISSUE) == [] and esc.doble.pulls == {}
    assert esc.sistema.git == []


def test_cerrar_con_fallo_deja_la_sesion_y_las_metricas_en_el_seguimiento(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _rama_de_cierre(esc)
    esc.escribe(salida_cierre(resultado="fallo"))
    assert _publica(esc, capsys)[0] == 1
    assert esc.punta(CIERRE) is None and esc.doble.pulls == {}
    cuerpos = _de(esc, SEGUIMIENTO)
    assert _tipos(cuerpos) == ["sesion", "metricas"]
    assert ac.texts(cuerpos[0]) == {
        "motivo": "Las comprobaciones no se pudieron ejecutar."
    }
    assert "- Turnos: 42" in cuerpos[1]


def _limpio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[tuple[object, ...], list[int]]:
    monkeypatch.setattr("menairos.github.default_sleep", lambda segundos: None)
    otro = _con_seguimiento(crea(tmp_path / "limpio", monkeypatch, FakeGitHub()))
    monkeypatch.setattr("menairos.github.default_transport", lambda: otro.doble)
    _rama_de_cierre(otro)
    otro.escribe(salida_cierre())
    argv = otro.argv("cerrar", tarea="cierre", issue=str(SEGUIMIENTO))
    assert cli.main(argv) == 0
    numeros = [n for n, c in enumerate(otro.doble.calls, 1) if c.method != "GET"]
    return _estado(otro), numeros


def _estado(esc: Escenario) -> tuple[object, ...]:
    pulls = [(p["title"], p["body"]) for p in esc.doble.pulls.values()]
    return esc.punta(CIERRE) is not None, pulls, _tipos(_de(esc, SEGUIMIENTO))


@pytest.mark.parametrize("guardada", [False, True], ids=["rechazada", "guardada"])
@pytest.mark.parametrize("escritura", range(2))
def test_un_corte_en_cada_escritura_de_cerrar_acaba_igual(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    escritura: int,
    guardada: bool,
) -> None:
    monkeypatch.setattr(
        publisher, "_utc_now", lambda: datetime(2026, 12, 5, 18, 0, 0, tzinfo=UTC)
    )
    limpio, numeros = _limpio(tmp_path, monkeypatch)
    capsys.readouterr()
    assert len(numeros) == 2  # el PR y las métricas
    doble = FakeGitHub()
    monkeypatch.setattr("menairos.github.default_transport", lambda: doble)
    esc = _con_seguimiento(crea(tmp_path / "cortado", monkeypatch, doble))
    _rama_de_cierre(esc)
    esc.escribe(salida_cierre())
    doble.fail(502, call=numeros[escritura], apply=guardada)
    assert _publica(esc, capsys)[0] == 2
    assert _publica(esc, capsys)[0] == 0
    assert _estado(esc) == limpio


# ── Lo que no encaja en cerrar y no se sube (criterio 9) ────────────────────


def test_cerrar_con_una_rama_desde_un_main_mas_viejo_que_el_esperado(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    viejo = esc.main
    esc.main = esc.avanza_main()
    esc.commit(viejo, INFORME, rama=CIERRE)
    esc.bundle(f"refs/heads/{CIERRE}")
    esc.escribe(salida_cierre())
    codigo, informe, _ = _publica(esc, capsys)
    assert codigo == 1 and informe is not None and informe["motivo"] == "base-ajena"
    assert esc.punta(CIERRE) is None


def test_cerrar_con_un_main_esperado_que_no_esta_en_main(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.main = esc.commit(esc.main, "fuera.txt", rama="otra")
    esc.commit(esc.main, INFORME, rama=CIERRE)
    esc.bundle(f"refs/heads/{CIERRE}")
    esc.escribe(salida_cierre())
    codigo, informe, _ = _publica(esc, capsys)
    assert codigo == 1 and informe is not None and informe["motivo"] == "base-ajena"
    assert esc.punta(CIERRE) is None


def test_cerrar_sin_commits_propios(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.commit(esc.main, rama=CIERRE)
    esc.bundle(f"refs/heads/{CIERRE}")
    esc.escribe(salida_cierre())
    codigo, informe, _ = _publica(esc, capsys)
    assert codigo == 1 and informe is not None and informe["motivo"] == "sin-commits"


def test_cerrar_con_la_rama_de_cierre_ya_en_github_con_otra_punta(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    otra = esc.commit(esc.main, "docs/specs/hito-1/otro.md", rama="previa")
    esc.sube(CIERRE, otra)
    _rama_de_cierre(esc)
    esc.escribe(salida_cierre())
    codigo, informe, _ = _publica(esc, capsys)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "rama-existente"
    assert esc.punta(CIERRE) == otra


def test_cerrar_con_el_bundle_de_la_rama_de_una_tarea(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.commit(esc.main, "a.txt")
    esc.bundle()
    esc.escribe(salida_cierre())
    codigo, informe, _ = _publica(esc, capsys)
    assert codigo == 1 and informe is not None and informe["motivo"] == "rama-ajena"
    assert esc.punta(RAMA) is None and esc.punta(CIERRE) is None
    assert sin_metricas(_de(esc, SEGUIMIENTO)) == [_fallo(esc, "rama-ajena")]


# ── revisar y corregir sobre el PR de cierre (criterio 11) ──────────────────


@pytest.mark.parametrize(
    ("veredicto", "conclusion"), [("cambios", "neutral"), ("aprobado", "success")]
)
def test_revisar_el_pr_de_cierre(
    esc: Escenario,
    capsys: pytest.CaptureFixture[str],
    veredicto: str,
    conclusion: str,
) -> None:
    cabeza, numero = _pr_de_cierre(esc)
    documento = salida_revision(cabeza, veredicto, tarea="cierre", issue=SEGUIMIENTO)
    documento["revision"]["decisiones"] = []
    esc.escribe(documento)
    assert _publica(esc, capsys, "revisar")[0] == 0
    [check] = [c for c in esc.doble.check_runs if c["name"] == "revision"]
    assert (check["head_sha"], check["conclusion"]) == (cabeza, conclusion)
    [comentario] = _de(esc, numero)
    assert _tipos([comentario]) == ["revision"]
    assert (ac.CLOSING_REVIEW in comentario.split("\n")) == (veredicto == "cambios")
    assert _tipos(_de(esc, SEGUIMIENTO)) == ["metricas"]
    assert _de(esc, ISSUE) == []


def test_corregir_avanza_solo_la_rama_de_cierre(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    tarea = esc.commit(esc.main, "a.txt")
    esc.sube(RAMA, tarea)
    cabeza, numero = _pr_de_cierre(esc)
    punta = esc.commit(cabeza, CORRECCION, rama=CIERRE)
    esc.bundle(f"refs/heads/{CIERRE}")
    esc.escribe(salida_cierre("corregir"))
    codigo, _, _ = _publica(esc, capsys, "corregir", cabeza=cabeza)
    assert codigo == 0
    assert esc.punta(CIERRE) == punta and esc.punta(RAMA) == tarea
    assert closing_issue(esc.doble.pulls[numero]["body"]) == (SEGUIMIENTO, 1)
    assert ac.opened_value(esc.doble.pulls[numero]["body"]) == "2026-12-05T12:00:00Z"
    assert _tipos(_de(esc, SEGUIMIENTO)) == ["metricas"]
    assert _de(esc, numero) == [] and _de(esc, ISSUE) == []


def _aviso(esc: Escenario, motivo: str | None) -> str:
    datos = (esc.artefacto / "salida.json").read_bytes()
    marca = ac.Mark(
        "fallo", 1, "cierre", "corregir", 1, EJECUCION, ac.output_digest(datos)
    )
    return ac.closing_failure_notice(marca, SEGUIMIENTO, RUN_URL, motivo)


def test_una_correccion_del_cierre_que_no_es_avance_rapido_avisa_en_el_pr(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza, numero = _pr_de_cierre(esc)
    esc.commit(esc.main, "otra-cosa.md", rama=CIERRE)
    esc.bundle(f"refs/heads/{CIERRE}")
    esc.escribe(salida_cierre("corregir"))
    codigo, informe, _ = _publica(esc, capsys, "corregir", cabeza=cabeza)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "no-avance-rapido"
    assert esc.punta(CIERRE) == cabeza
    assert sin_metricas(_de(esc, SEGUIMIENTO)) == [
        _fallo(esc, "no-avance-rapido", "corregir")
    ]
    assert _de(esc, numero) == [_aviso(esc, "no-avance-rapido")]
    assert _publica(esc, capsys, "corregir", cabeza=cabeza)[0] == 1  # repetición
    assert len(_de(esc, numero)) == 1 and len(_de(esc, SEGUIMIENTO)) == 2


def test_una_correccion_del_cierre_con_fallo_avisa_en_el_pr(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza, numero = _pr_de_cierre(esc)
    esc.escribe(salida_cierre("corregir", "fallo"))
    assert _publica(esc, capsys, "corregir", cabeza=cabeza)[0] == 1
    assert _tipos(_de(esc, SEGUIMIENTO)) == ["sesion", "metricas"]
    assert _de(esc, numero) == [_aviso(esc, None)]
    assert "la sesión acabó en `fallo`" in _de(esc, numero)[0]


def test_una_correccion_de_una_tarea_que_falla_no_avisa_en_su_pr(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza = esc.commit(esc.main, "a.txt")
    esc.sube(RAMA, cabeza)
    pr = esc.doble.add_pull(RAMA, "cuerpo", author=APP_BOT, head_sha=cabeza)
    esc.escribe(
        {
            "version": 1,
            "tarea": "T-05",
            "issue": ISSUE,
            "papel": "corregir",
            "intento": 1,
            "resultado": "fallo",
            "motivo": "No se pudo.",
            "metricas": METRICAS,
        }
    )
    assert esc.publica(capsys, "corregir", cabeza=cabeza)[0] == 1
    assert _de(esc, pr["number"]) == []


def test_una_salida_con_el_issue_de_una_tarea_es_de_otra_ejecucion(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza, numero = _pr_de_cierre(esc)
    esc.commit(cabeza, CORRECCION, rama=CIERRE)
    esc.bundle(f"refs/heads/{CIERRE}")
    esc.escribe(salida_cierre("corregir", issue=ISSUE))
    codigo, informe, _ = _publica(esc, capsys, "corregir", cabeza=cabeza)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "otra-ejecucion"
    assert esc.punta(CIERRE) == cabeza
    assert sin_metricas(_de(esc, SEGUIMIENTO)) == [
        _fallo(esc, "otra-ejecucion", "corregir")
    ]
    assert _de(esc, ISSUE) == []


# ── Entradas de cierre que no valen: salida 2 sin escribir nada ─────────────


@pytest.mark.parametrize(
    ("papel", "tarea", "issue", "texto"),
    [
        ("cerrar", "T-05", str(SEGUIMIENTO), "--papel cerrar va con --tarea cierre"),
        ("implementar", "cierre", str(SEGUIMIENTO), "no va con --papel implementar"),
        ("cerrar", "cierre", str(ISSUE), "no es un issue de seguimiento"),
    ],
    ids=["cerrar-con-tarea", "implementar-con-cierre", "issue-de-una-tarea"],
)
def test_la_identidad_de_cierre_mal_puesta(
    esc: Escenario,
    capsys: pytest.CaptureFixture[str],
    papel: str,
    tarea: str,
    issue: str,
    texto: str,
) -> None:
    _rama_de_cierre(esc)
    esc.escribe(salida_cierre())
    codigo, informe, error = esc.publica(capsys, papel, tarea=tarea, issue=issue)
    assert (codigo, informe) == (2, None)
    assert texto in error
    assert _escrituras(esc.doble) == [] and esc.sistema.git == []


@pytest.mark.parametrize("caso", ["autor-ajeno", "sin-autor", "es-un-pr"])
def test_un_seguimiento_que_no_es_de_confianza(
    esc: Escenario, capsys: pytest.CaptureFixture[str], caso: str
) -> None:
    _rama_de_cierre(esc)
    esc.escribe(salida_cierre())
    numero = SEGUIMIENTO
    if caso == "es-un-pr":
        numero = esc.doble.add_pull("otra", "cuerpo", author=APP_BOT)["number"]
    else:
        autor = user("otra-persona") if caso == "autor-ajeno" else None
        esc.doble.issues[SEGUIMIENTO]["user"] = autor
    codigo, _, _ = esc.publica(capsys, "cerrar", tarea="cierre", issue=str(numero))
    assert codigo == 2
    assert _escrituras(esc.doble) == [] and esc.sistema.git == []
