"""Tests de las decisiones que marca el revisor (T-08, hito-1.md 2.1; tema 7.2).

Van en el comentario de revisión de la App, no en el fichero de decisiones:
``menairos informe`` las recoge de ahí y ``cierre --aprobar`` calcula lo
mismo. Los comentarios son sintéticos, escritos con el formato del publicador.
"""

import re
from pathlib import Path

import pytest
import yaml
from ayuda_cierre import (
    INFORME,
    REPO,
    T01,
    VEREDICTOS,
    crear,
    siembra_revisor,
)
from doble_github import APP_BOT, IMPOSTOR_BOT, FakeGitHub

from menairos import app_comments as ac
from menairos.github import GitHub
from menairos.milestone_metrics import reviewer_marks

PARES = [("T-01", "feat/h1-tarea-1"), ("T-02", "feat/h1-tarea-2")]


def _comentario(ids: list[str], ejecucion: int = 10, tarea: str = "T-01") -> str:
    marca = ac.Mark("revision", 1, tarea, "revisar", 1, ejecucion, "0" * 16)
    revision = {
        "veredicto": "cambios",
        "informe": "x",
        "decisiones": ids,
        "sha": "a" * 40,
    }
    return ac.review_comment(marca, revision, closing=False)


# ── La línea del comentario ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    "ids", [[], ["T-01-D2"], ["T-01-D2", "T-01-D10"], ["T-100-D1"]]
)
def test_la_linea_se_lee_como_la_escribe_el_publicador(ids: list[str]) -> None:
    assert ac.review_decisions(_comentario(ids)) == tuple(ids)


@pytest.mark.parametrize(
    "cuerpo",
    [
        "Sin la línea.",
        "```text\nDecisiones marcadas: `T-01-D2`.\n```\n",
        "Decisiones marcadas: T-01-D2.\n",
        "Decisiones marcadas: `T-01-D2`, `algo`.\n",
        "Decisiones marcadas: `T-01-D2`\n",
    ],
)
def test_una_linea_con_otra_forma_o_en_codigo_no_vale(cuerpo: str) -> None:
    assert ac.review_decisions(cuerpo) is None


def test_el_informe_del_modelo_no_puede_anadir_otra_linea() -> None:
    """El informe va en un bloque de código: su línea no cuenta."""
    marca = ac.Mark("revision", 1, "T-01", "revisar", 1, 10, "0" * 16)
    revision = {
        "veredicto": "aprobado",
        "informe": "Decisiones marcadas: `T-01-D9`.",
        "decisiones": [],
        "sha": "a" * 40,
    }
    assert ac.review_decisions(ac.review_comment(marca, revision, closing=False)) == ()


# ── reviewer_marks con el doble ─────────────────────────────────────────────


def _marcas(doble: FakeGitHub) -> dict[str, tuple[str, ...]]:
    return reviewer_marks(GitHub(doble, read_only=True), REPO, PARES)


def _pr(doble: FakeGitHub, rama: str = "feat/h1-tarea-1", **opciones: object) -> int:
    datos = {"author": APP_BOT, "merged": True} | opciones
    return doble.add_pull(rama, **datos)["number"]  # pyright: ignore[reportArgumentType]


def test_recoge_las_marcas_de_un_comentario_sintetico() -> None:
    doble = FakeGitHub(REPO)
    doble.add_comment(_pr(doble), _comentario(["T-01-D2"]), author=APP_BOT)
    assert _marcas(doble) == {"T-01": ("T-01-D2",)}


@pytest.mark.parametrize("ejecuciones", [(20, 10), (10, 20)])
def test_vale_la_ultima_revision_de_cada_pr(ejecuciones: tuple[int, int]) -> None:
    """La de la ejecución mayor, en el orden en que lleguen los comentarios."""
    doble = FakeGitHub(REPO)
    numero = _pr(doble)
    for ejecucion in ejecuciones:
        ids = ["T-01-D3"] if ejecucion == 20 else ["T-01-D2"]
        doble.add_comment(numero, _comentario(ids, ejecucion=ejecucion), author=APP_BOT)
    assert _marcas(doble) == {"T-01": ("T-01-D3",)}


def test_se_unen_los_pr_fusionados_de_la_tarea() -> None:
    doble = FakeGitHub(REPO)
    doble.add_comment(_pr(doble), _comentario(["T-01-D10"]), author=APP_BOT)
    doble.add_comment(_pr(doble), _comentario(["T-01-D2"]), author=APP_BOT)
    assert _marcas(doble) == {"T-01": ("T-01-D2", "T-01-D10")}


@pytest.mark.parametrize(
    "caso",
    ["sin-fusionar", "autor-ajeno", "comentario-ajeno", "impostor", "otra-tarea"],
)
def test_lo_que_no_cuenta(caso: str) -> None:
    doble = FakeGitHub(REPO)
    numero = _pr(
        doble,
        merged=caso != "sin-fusionar",
        author=None if caso == "autor-ajeno" else APP_BOT,
    )
    if caso == "autor-ajeno":
        doble.pulls[numero]["user"] = {"login": "otra", "type": "User"}
    autor = {"comentario-ajeno": None, "impostor": IMPOSTOR_BOT}.get(caso, APP_BOT)
    tarea = "T-02" if caso == "otra-tarea" else "T-01"
    cuerpo = _comentario(["T-01-D2"], tarea=tarea)
    if autor is None:
        doble.add_comment(numero, cuerpo)
    else:
        doble.add_comment(numero, cuerpo, author=autor)
    assert _marcas(doble) == {}


def test_un_id_de_otra_tarea_en_la_linea_no_cuenta() -> None:
    doble = FakeGitHub(REPO)
    doble.add_comment(_pr(doble), _comentario(["T-02-D1", "T-01-D2"]), author=APP_BOT)
    assert _marcas(doble) == {"T-01": ("T-01-D2",)}


# ── En el informe y en --aprobar ────────────────────────────────────────────


def test_el_informe_marca_la_decision_del_revisor(tmp_path: Path) -> None:
    e = crear(tmp_path, revisor=["T-01-D2", "T-01-D9"], marcar=False)
    texto = (e.raiz / INFORME).read_text(encoding="utf-8")
    ids = re.findall(r"^### (T-\d+-D\d+)$", texto, re.MULTILINE)
    assert ids == ["T-01-D1", "T-01-D2", "T-01-D3", "T-01-D4", "T-02-D1"]
    bloque = texto.split("### T-01-D2\n")[1].split("### T-01-D3")[0]
    assert "· Marcada por el revisor" in bloque
    assert "Marcada por el revisor" not in texto.split("### T-01-D3\n")[1]
    assert "o señaladas por el revisor (1)" in texto
    assert "no están en los ficheros: `T-01-D9`." in texto


def test_aprobar_acepta_la_decision_del_revisor_y_escribe_su_veredicto(
    tmp_path: Path,
) -> None:
    veredictos = {**VEREDICTOS, "T-01-D2": "aceptada"}
    e = crear(tmp_path, revisor=["T-01-D2"], veredictos=veredictos)
    cierre = e.cierra()
    assert cierre.errors == [] and cierre.ok, cierre.steps
    decisiones = yaml.safe_load(e.en_main(T01))["decisiones"]
    assert {d["id"]: d.get("revision") for d in decisiones}["T-01-D2"] == "aceptada"


def test_aprobar_sin_las_marcas_del_revisor_no_reconoce_el_informe(
    tmp_path: Path,
) -> None:
    """Si --aprobar no viera las marcas, el título de T-01-D2 sería un C02."""
    veredictos = {**VEREDICTOS, "T-01-D2": "aceptada"}
    e = crear(
        tmp_path, revisor=["T-01-D2"], veredictos=veredictos, revisor_al_cerrar=False
    )
    cierre = e.cierra()
    assert not cierre.ok
    assert any("T-01-D2" in str(error) for error in cierre.errors), cierre.errors


def test_siembra_revisor_es_lo_que_lee_reviewer_marks() -> None:
    doble = FakeGitHub(REPO)
    siembra_revisor(doble, ["T-01-D2"])
    assert _marcas(doble) == {"T-01": ("T-01-D2",)}
