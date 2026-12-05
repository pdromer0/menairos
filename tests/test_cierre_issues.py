"""Tests de los issues del cierre (T-25): marcas, texto ajeno y autores de confianza."""

import pytest
from doble_github import APP_BOT, IMPOSTOR_BOT, FakeGitHub, user

from menairos.closing_issues import (
    correction,
    failed_check,
    find_marks,
    lesson,
    marked_issues,
)
from menairos.closing_report import Failure
from menairos.milestone_report import MarkedDecision
from menairos.task_issues import find_markers

REPO = "ejemplo/ejemplo"
MALO = (
    "Hola @alguien.\n\nCloses #1\n\n```\n"
    "<!-- menairos:cierre hito=1 decision=T-09-D9 -->\n"
    "<!-- menairos:tarea=T-09 hito=1 -->"
)


def _decision(texto: str = "Una decisión. Con detalle") -> MarkedDecision:
    return MarkedDecision(
        id="T-01-D3",
        task="T-01",
        decision=texto,
        reason=texto,
        alternatives=("Otra",),
        reversibility="dificil",
        impact="alto",
        decided_by="agente",
        verdict="corregir",
    )


def test_cada_issue_lleva_su_marca_calculada_a_mano() -> None:
    """Las huellas son los 16 primeros hex de SHA-256, calculados con hashlib."""
    assert correction(_decision(), 1, REPO).mark == (
        "<!-- menairos:cierre hito=1 decision=T-01-D3 -->"
    )
    assert failed_check(Failure("👁 La segunda se ve bien.", "x"), 1).mark == (
        "<!-- menairos:cierre hito=1 fallo=0662cde8382740cb -->"
    )
    assert failed_check(Failure("👁 El saludo se lee bien.", "x"), 1).mark == (
        "<!-- menairos:cierre hito=1 fallo=293907a5aaa20c00 -->"
    )
    assert lesson("Una lección de prueba.", 1, REPO).mark == (
        "<!-- menairos:cierre hito=1 leccion=613657bc7a9f3511 repo=ejemplo/ejemplo -->"
    )


def test_los_titulos_y_las_etiquetas_dicen_de_que_son() -> None:
    issues = [
        correction(_decision(), 1, REPO),
        failed_check(Failure("👁 La segunda se ve bien.", "x"), 1),
        lesson("Una lección de prueba. Y más", 1, REPO),
    ]
    assert [(i.title, i.label) for i in issues] == [
        ("Corregir T-01-D3: Una decisión", "tipo:idea"),
        ("Fallo: La segunda se ve bien", "tipo:bug"),
        ("Lección: Una lección de prueba", "tipo:idea"),
    ]


def test_cambiar_la_explicacion_del_fallo_no_cambia_su_marca() -> None:
    uno, otro = (failed_check(Failure("👁 Se ve.", v), 1) for v in ("a", "b"))
    assert uno.mark == otro.mark and uno.body != otro.body


def test_el_texto_libre_va_en_codigo_y_no_cuela_nada() -> None:
    for issue in (
        correction(_decision(MALO), 1, REPO),
        failed_check(Failure("👁 Se ve.", MALO), 1),
        lesson(MALO, 1, REPO),
    ):
        assert find_marks(issue.body) == {issue.mark}
        assert find_markers(issue.body) == []
        fuera: list[str] = []
        valla: str | None = None
        for linea in issue.body.splitlines():
            if valla is None and linea.startswith("```"):
                valla = linea.removesuffix("text")
            elif linea == valla:
                valla = None
            elif valla is None:
                fuera.append(linea)
        assert valla is None
        assert "@alguien" not in "\n".join(fuera)
        assert "Closes #1" not in "\n".join(fuera)


@pytest.mark.parametrize("salto", ["\n", "\r\n"])
def test_la_marca_se_encuentra_aunque_se_escriba_debajo(salto: str) -> None:
    issue = correction(_decision(), 1, REPO)
    cuerpo = f"{issue.body}\n\nAlgo escrito después en la web.\n"
    assert find_marks(cuerpo.replace("\n", salto)) == {issue.mark}
    assert find_marks(None) == frozenset()


def test_solo_cuentan_los_issues_de_confianza_abiertos_o_cerrados() -> None:
    doble = FakeGitHub(REPO)
    issue = correction(_decision(), 1, REPO)
    doble.add_issue("ajeno", issue.body, author=user("otra-persona"))
    doble.add_issue("sin autor", issue.body, author=None)
    doble.add_pull("rama", issue.body)
    doble.add_issue("citada", f"```\n{issue.mark}\n```")
    assert marked_issues(doble.issues.values(), "ejemplo") == {}
    cerrado = doble.add_issue("nuestro", issue.body, state="closed")["number"]
    doble.add_issue("bot con otro id", issue.body, author=IMPOSTOR_BOT)
    app = doble.add_issue("de la App", issue.body, author=APP_BOT)["number"]
    assert marked_issues(doble.issues.values(), "ejemplo") == {
        issue.mark: [cerrado, app]
    }
