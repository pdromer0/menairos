"""Tests de las tres líneas de Métricas del PR (T-01 del hito 2, #131).

«Plan aprobado» y «N3» solo los conoce la sesión: el publicador los toma de su
cuerpo si son válidos y escribe siempre las tres líneas; sin dato, lo dice.
"""

from pathlib import Path

import pytest
from ayuda_publicar import ISSUE, RAMA, Escenario, crea, salida
from doble_github import FakeGitHub

from menairos import app_comments as ac
from menairos import markdown
from menairos.github import GitHub
from menairos.milestone_metrics import NO_DATA, collect_metrics, read_figures

HORA = "2026-12-01T08:00:00Z"
OTRA = "2026-12-02T10:00:00Z"
ABIERTO = "2026-12-01T09:00:00Z"
CRECE = "\n## Otra\n\n" + "fixes #3\n" * 5000
"""Cabe en salida.json, pero no en un PR con sus «fixes» neutralizados."""


@pytest.fixture
def esc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, doble_github: FakeGitHub
) -> Escenario:
    return crea(tmp_path, monkeypatch, doble_github)


def _cuerpo(*lineas: str) -> str:
    return "## Resumen\n\nAlgo.\n\n## Métricas\n\n" + "\n".join(lineas) + "\n"


def _lineas(cuerpo: str) -> list[str]:
    """Las de la sección Métricas, fuera de código y sin vacías."""
    documento = markdown.parse(cuerpo)
    [seccion] = [h for h in documento.headings if h.text == "Métricas"]
    return [
        linea.text
        for linea in documento.section(seccion)
        if linea.text.strip() and not linea.in_code
    ]


def _tres(plan: str, n3: str, abierto: str = ABIERTO) -> list[str]:
    return [f"- Plan aprobado: {plan}", f"- N3: {n3}", f"- PR abierto: {abierto}"]


def _abre(esc: Escenario, capsys: pytest.CaptureFixture[str], cuerpo: str) -> str:
    esc.commit(esc.main, "a.txt")
    esc.bundle(f"refs/heads/{RAMA}", excluye=esc.main)
    documento = salida()
    documento["pr"]["cuerpo"] = cuerpo
    esc.escribe(documento)
    assert esc.publica(capsys)[0] == 0
    [pr] = esc.doble.pulls.values()
    return pr["body"]


def _corrige(
    esc: Escenario, capsys: pytest.CaptureFixture[str], antes: str, nuevo: str
) -> str:
    cabeza = esc.commit(esc.main, "a.txt")
    esc.sube(RAMA, cabeza)
    esc.doble.add_pull(RAMA, antes, head_sha=cabeza)
    esc.commit(cabeza, "b.txt")
    esc.bundle(f"refs/heads/{RAMA}", excluye=cabeza)
    documento = salida(papel="corregir")
    documento["pr"]["cuerpo"] = nuevo
    esc.escribe(documento)
    assert esc.publica(capsys, "corregir", cabeza=cabeza)[0] == 0
    [pr] = esc.doble.pulls.values()
    return pr["body"]


# ── Lo que vale de lo que deja la sesión ────────────────────────────────────


@pytest.mark.parametrize(
    ("lineas", "plan", "n3"),
    [
        ([f"- Plan aprobado: {HORA}", "- N3: 4 min 12 s"], HORA, "4 min 12 s"),
        (["- Plan aprobado:", "- N3:"], None, None),
        (["- Plan aprobado: sin dato", "- N3: sin dato"], None, None),
        (["- Plan aprobado: ayer", "- N3: no ejecutada"], None, None),
        (["- Plan aprobado: 2026-13-01T00:00:00Z", "- N3: `4 min`"], None, None),
        ([f"- Plan aprobado: {HORA} <!-- x -->", "- N3: " + "4" * 41], None, None),
        (["- Plan aprobado:", f"- Plan aprobado: {HORA}"], HORA, None),
        # El publicador la escribe tal cual: cerraría otro issue al fusionar.
        (["- N3: 152 s fixes GH-12"], None, None),
        (["```", f"- Plan aprobado: {HORA}", "- N3: 4 min", "```"], None, None),
        ([], None, None),
    ],
)
def test_solo_vale_una_hora_utc_y_una_duracion_con_cifras(
    lineas: list[str], plan: str | None, n3: str | None
) -> None:
    assert read_figures(_cuerpo(*lineas)) == ac.Figures(plan, n3)


def test_fuera_de_metricas_no_vale() -> None:
    cuerpo = f"## Resumen\n\n- Plan aprobado: {HORA}\n- N3: 4 min\n\n## Métricas\n"
    assert read_figures(cuerpo) == ac.Figures(None, None)
    assert read_figures(None) == ac.Figures(None, None)


# ── Al abrir el PR ──────────────────────────────────────────────────────────


def test_con_los_dos_datos_las_tres_lineas(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cuerpo = _cuerpo(f"- Plan aprobado: {HORA}", "- N3: 4 min", "- PR abierto:")
    [plan, n3, abierto] = _lineas(_abre(esc, capsys, cuerpo))
    assert [plan, n3] == _tres(HORA, "4 min")[:2]
    assert abierto.startswith("- PR abierto: 20")


@pytest.mark.parametrize(
    "cuerpo",
    [
        "Un cuerpo sin secciones.",
        _cuerpo("- Plan aprobado:", "- N3:", "- PR abierto:"),
        _cuerpo("- N3: sin dato", "- Plan aprobado: el martes"),
        _cuerpo("```", f"- Plan aprobado: {HORA}", "```"),
        CRECE,
    ],
    ids=["sin-seccion", "plantilla", "no-validas", "en-codigo", "no-cabe"],
)
def test_si_la_sesion_no_deja_ninguna_salen_sin_dato(
    esc: Escenario, capsys: pytest.CaptureFixture[str], cuerpo: str
) -> None:
    lineas = _lineas(_abre(esc, capsys, cuerpo))
    assert [x for x in lineas if x.startswith(("- Plan", "- N3", "- PR"))] == lineas
    assert lineas[:2] == _tres(NO_DATA, NO_DATA)[:2]
    assert len(lineas) == 3 and lineas[2].startswith("- PR abierto: 20")


def test_un_cuerpo_que_no_cabe_conserva_los_datos(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cuerpo = _cuerpo(f"- Plan aprobado: {HORA}", "- N3: 4 min") + CRECE
    publicado = _abre(esc, capsys, cuerpo)
    assert ac.BODY_NOTICE in publicado
    assert _lineas(publicado)[:2] == _tres(HORA, "4 min")[:2]


def test_no_quedan_lineas_repetidas_y_lo_demas_se_conserva(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cuerpo = _cuerpo(
        "- Plan aprobado: ayer",
        "- Turnos: 12",
        f"- Plan aprobado: {HORA}",
        "- PR abierto: inventado",
        "- N3: 4 min",
    )
    lineas = _lineas(_abre(esc, capsys, cuerpo))
    # El primer valor es el que cuenta, como en el informe: «ayer» no vale.
    assert lineas[:2] == _tres(NO_DATA, "4 min")[:2]
    assert lineas[3:] == ["- Turnos: 12"]


# ── En una corrección ───────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("antes", "nuevo", "esperado"),
    [
        # La corrección solo trae la N3: el plan del PR no se pierde (el piloto).
        (_tres(HORA, "4 min"), ["- N3: 5 min"], (HORA, "5 min")),
        (
            _tres(HORA, "4 min"),
            [f"- Plan aprobado: {OTRA}", "- N3: 5 min"],
            (HORA, "5 min"),
        ),
        # La N3 del PR es la de otro commit: sin una nueva, no hay dato (P6).
        (_tres(HORA, "4 min"), ["- N3: no ejecutada"], (HORA, NO_DATA)),
        (_tres(HORA, "4 min"), [], (HORA, NO_DATA)),
        (
            _tres(NO_DATA, NO_DATA),
            [f"- Plan aprobado: {OTRA}", "- N3: 5 min"],
            (OTRA, "5 min"),
        ),
        (_tres(NO_DATA, NO_DATA), [], (NO_DATA, NO_DATA)),
    ],
)
def test_una_correccion_no_pierde_lo_que_el_pr_ya_tenia(
    esc: Escenario,
    capsys: pytest.CaptureFixture[str],
    antes: list[str],
    nuevo: list[str],
    esperado: tuple[str, str],
) -> None:
    publicado = _corrige(esc, capsys, _cuerpo(*antes), _cuerpo(*nuevo))
    assert _lineas(publicado) == _tres(*esperado)


# ── El informe lo vuelve a leer ─────────────────────────────────────────────


def test_el_informe_lee_sin_dato_como_tal_y_no_como_ilegible() -> None:
    doble = FakeGitHub()
    cuerpo = ac.pull_body("Algo.", ISSUE, ABIERTO, ac.Figures(None, None))
    doble.add_pull("feat/a", cuerpo)
    cliente = GitHub(doble, sleep=lambda _: None)
    metricas = collect_metrics(cliente, "ejemplo/ejemplo", [("T-01", "feat/a")])
    [pr] = metricas.tasks[0].pulls
    assert (pr.plan_approved, pr.n3) == (NO_DATA, NO_DATA)


def test_sin_figuras_solo_escribe_pr_abierto() -> None:
    """El PR de cierre no tiene plan: sigue como estaba (P5)."""
    cuerpo = ac.pull_body("Algo.", ISSUE, ABIERTO)
    assert _lineas(cuerpo) == [f"- PR abierto: {ABIERTO}"]
