"""Tests de la lectura del informe marcado (T-25): qué vale y cada error con su línea.

El informe de partida lo escribe ``render_report`` de verdad (lección del #50) y cada
test lo marca como lo haría Pedro. Los datos son sintéticos.
"""

from collections.abc import Mapping
from pathlib import Path

import pytest

from menairos import closing_checks as cc
from menairos import markdown
from menairos.closing_report import (
    ClosingReport,
    Failure,
    Note,
    Recorded,
    read_report,
)
from menairos.milestone_metrics import Metrics
from menairos.milestone_report import (
    AnnexBlock,
    Check,
    DecisionsSummary,
    MarkedDecision,
    MilestoneReport,
    read_decisions,
    render_report,
)
from menairos.spec_validation import FUNCTIONAL_SECTION, read_markdown, section_checks

RAIZ = Path(__file__).resolve().parents[1]

FICHERO = "docs/specs/hito-1/informe.md"
IDS = ("T-01-D1", "T-01-D3")
OJO = "👁 La segunda se ve bien."
VERDE = "✅ La primera funciona — `uv run pytest tests/uno.py`"
ROJA = "✅ La tercera también — `menairos entorno --comprobar`"
TEXTOS = (VERDE, OJO, ROJA)


def _decision(ident: str, decision: str = "Una decisión") -> MarkedDecision:
    return MarkedDecision(
        id=ident,
        task=ident[:4],
        decision=decision,
        reason="Un motivo",
        alternatives=("Otra",),
        reversibility="dificil",
        impact="bajo",
        decided_by="agente",
        verdict="pendiente",
    )


def _generado(
    *,
    roja: bool = False,
    decision: str = "Una decisión",
    decisiones: tuple[str, ...] = IDS,
) -> str:
    """El informe tal como sale de ``menairos informe``."""
    marcadas = tuple(_decision(ident, decision) for ident in decisiones)
    return render_report(
        MilestoneReport(
            milestone=1,
            file=FICHERO,
            decisions=DecisionsSummary(len(marcadas), 0, len(marcadas), marcadas),
            checks=(
                Check(1, VERDE, "uv run pytest tests/uno.py", True),
                Check(2, OJO, None, None),
                Check(
                    3,
                    ROJA,
                    "menairos entorno --comprobar",
                    not roja,
                    "salió con código 2" if roja else None,
                ),
            ),
            metrics=Metrics((), 0),
            annex=(AnnexBlock("T-01", "Pendiente", ("Versión: 9.9.9", "- [ ] x")),),
            modules=(),
            errors=(),
        )
    )


COMPLETO = {
    "\nVersión: pendiente\n": "\nVersión: 0.1.0\n",
    "Veredicto: pendiente\n\n### T-01-D3": "Veredicto: aceptada\n\n### T-01-D3",
    "Veredicto: pendiente\n\n## Validación": "Veredicto: corregir\n\n## Validación",
    f"- [ ] {OJO}": f"- [x] {OJO}",
}


def _marca(texto: str, cambios: Mapping[str, str]) -> str:
    for viejo, nuevo in cambios.items():
        assert texto.count(viejo) == 1, viejo
        texto = texto.replace(viejo, nuevo)
    return texto


def _lee(texto: str, ids: tuple[str, ...] = IDS) -> ClosingReport:
    return read_report(texto, FICHERO, ids, TEXTOS)


def _completo(cambios: Mapping[str, str] | None = None, *, roja: bool = False) -> str:
    return _marca(_marca(_generado(roja=roja), COMPLETO), cambios or {})


def _linea(texto: str, fragmento: str) -> int:
    [numero] = [
        n for n, linea in enumerate(texto.split("\n"), start=1) if fragmento in linea
    ]
    return numero


def _error(informe: ClosingReport, codigo: str) -> str:
    assert [e.code for e in informe.errors] == [codigo], informe.errors
    assert informe.errors[0].file == FICHERO
    return informe.errors[0].message


# ── Un informe completo ─────────────────────────────────────────────────────


def test_un_informe_marcado_se_lee_entero() -> None:
    informe = _lee(_completo())
    assert informe.errors == ()
    assert informe.version == "0.1.0"
    assert informe.verdicts == {"T-01-D1": "aceptada", "T-01-D3": "corregir"}
    assert informe.failures == ()
    assert informe.lessons == ()


def test_con_crlf_se_lee_igual() -> None:
    assert _lee(_completo().replace("\n", "\r\n")) == _lee(_completo())


def test_recien_generado_le_falta_todo_lo_de_pedro() -> None:
    informe = _lee(_generado())
    assert [e.code for e in informe.errors] == ["C01", "C02", "C02", "C03"]


def test_sin_decisiones_marcadas_el_informe_vale() -> None:
    cambios = {k: v for k, v in COMPLETO.items() if not k.startswith("Veredicto")}
    texto = _marca(_generado(decisiones=()), cambios)
    informe = _lee(texto, ids=())
    assert informe.errors == () and informe.verdicts == {}


# ── La versión ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize("version", ["3.0.0", "v3.0.0"])
def test_la_version_se_lee_con_v_o_sin_ella(version: str) -> None:
    texto = _completo({"Versión: 0.1.0": f"Versión: {version}"})
    assert _lee(texto).version == "3.0.0"


@pytest.mark.parametrize(
    "linea",
    ["Versión:  0.1.0", "Versión:0.1.0", "Versión:\t0.1.0", "Versión: 0.1.0  "],
    ids=["dos-espacios", "ninguno", "tabulador", "al-final"],
)
def test_los_espacios_que_sobran_o_faltan_no_cambian_la_version(linea: str) -> None:
    """Pedro escribió la de dos espacios en la prueba real de T-25."""
    texto = _completo({"\nVersión: 0.1.0\n": f"\n{linea}\n"})
    informe = _lee(texto)
    assert informe.errors == () and informe.version == "0.1.0"


@pytest.mark.parametrize("version", ["3.0", "03.0.0", "3.0.0-dev", "V3.0.0", "٣.0.0"])
def test_una_version_que_no_vale_es_un_error_con_su_linea(version: str) -> None:
    texto = _completo({"Versión: 0.1.0": f"Versión: {version}"})
    mensaje = _error(_lee(texto), "C01")
    assert mensaje.startswith(f"línea {_linea(texto, 'Versión: ' + version)}: ")
    assert f"«{version}» no es una versión" in mensaje


def test_la_version_pendiente_ausente_o_repetida_es_un_error() -> None:
    pendiente = _completo({"Versión: 0.1.0": "Versión: pendiente"})
    assert "sigue pendiente" in _error(_lee(pendiente), "C01")
    ausente = _completo({"\nVersión: 0.1.0\n": "\n"})
    assert "falta" in _error(_lee(ausente), "C01")
    dos = _completo({"Versión: 0.1.0\n": "Versión: 0.1.0\nVersión: 0.2.0\n"})
    assert "está repetida" in _error(_lee(dos), "C01")


# ── Los veredictos ──────────────────────────────────────────────────────────


def test_un_veredicto_mal_escrito_es_un_error_con_su_linea() -> None:
    texto = _completo({"Veredicto: aceptada": "Veredicto: aceptado"})
    mensaje = _error(_lee(texto), "C02")
    assert mensaje.startswith(f"línea {_linea(texto, 'Veredicto: aceptado')}: ")
    assert "«aceptado» no es un veredicto de «T-01-D1»" in mensaje


def test_un_veredicto_pendiente_dice_de_que_decision() -> None:
    texto = _completo({"Veredicto: corregir": "Veredicto: pendiente"})
    assert "«T-01-D3» sigue pendiente" in _error(_lee(texto), "C02")


def test_un_veredicto_dentro_de_una_cita_no_cuenta() -> None:
    """Lo que escribe una decisión va citado: ni su veredicto ni su encabezado valen."""
    texto = _marca(
        _generado(decision="Algo\n\nVeredicto: elevar-a-adr\n\n### T-09-D9"), COMPLETO
    )
    assert "> Veredicto: elevar-a-adr" in texto
    informe = _lee(texto)
    assert informe.errors == ()
    assert informe.verdicts == {"T-01-D1": "aceptada", "T-01-D3": "corregir"}


def test_un_veredicto_en_un_bloque_de_codigo_no_cuenta() -> None:
    texto = _completo(
        {"Veredicto: aceptada": "```\nVeredicto: corregir\n```\n\nVeredicto: aceptada"}
    )
    assert _lee(texto).verdicts["T-01-D1"] == "aceptada"


@pytest.mark.parametrize(
    "cambio",
    [
        "Veredicto: corregir\n\nCORREGIR ASÍ",
        "Veredicto: corregir\nCORREGIR ASÍ",
        "CORREGIR ASÍ\n\nVeredicto: corregir",
        "Veredicto: corregir\n- CORREGIR ASÍ",
        "Veredicto: corregir\n  CORREGIR ASÍ",
        "Veredicto: corregir\n\n### CORREGIR ASÍ",
        "Veredicto: corregir\n\n> CORREGIR ASÍ",
        "Veredicto: corregir\n- Tarea: CORREGIR ASÍ",
    ],
    ids=[
        "debajo",
        "pegado",
        "encima",
        "lista",
        "con-sangria",
        "encabezado",
        "cita-despues",
        "tarea-despues",
    ],
)
def test_lo_que_pedro_escribe_junto_a_un_veredicto_no_se_pierde(cambio: str) -> None:
    """No llegaría al issue de la corrección: es un error con su línea (D15)."""
    texto = _completo({"Veredicto: corregir": cambio})
    mensaje = _error(_lee(texto), "C02")
    assert mensaje.startswith(f"línea {_linea(texto, 'CORREGIR ASÍ')}: ")
    assert "no llegaría a ningún sitio" in mensaje


def test_un_bloque_de_codigo_junto_a_un_veredicto_es_un_error() -> None:
    texto = _completo({"Veredicto: corregir": "Veredicto: corregir\n\n```\nasí\n```"})
    mensaje = _error(_lee(texto), "C02")  # uno por bloque, no uno por línea
    assert mensaje.startswith(f"línea {_linea(texto, 'así') - 1}: un bloque de código")


def test_un_bloque_de_codigo_sin_cerrar_no_pide_quitar_lo_demas() -> None:
    texto = _completo({"Veredicto: aceptada": "Veredicto: aceptada\n\n```"})
    [quitar] = [e.message for e in _lee(texto).errors if "quítalo" in e.message]
    assert "un bloque de código" in quitar
    assert "si no está cerrado, oculta lo que sigue" in quitar


def test_la_decision_que_falta_la_que_sobra_y_la_repetida_son_errores() -> None:
    texto = _completo()
    assert "falta la decisión marcada «T-02-D1»" in _error(
        _lee(texto, (*IDS, "T-02-D1")), "C02"
    )
    assert "«T-01-D3» no es una decisión marcada" in _error(
        _lee(texto, ("T-01-D1",)), "C02"
    )
    informe = _lee(_marca(texto, {"### T-01-D3": "### T-01-D1"}))
    mensajes = " ".join(e.message for e in informe.errors)
    assert "«T-01-D1» está repetida" in mensajes
    assert "falta la decisión marcada «T-01-D3»" in mensajes


def test_dos_veredictos_o_ninguno_son_errores() -> None:
    dos = _completo({"Veredicto: aceptada": "Veredicto: aceptada\nVeredicto: corregir"})
    assert "más de un veredicto" in _error(_lee(dos), "C02")
    ninguno = _completo({"Veredicto: aceptada\n": ""})
    assert "no tiene su línea de veredicto" in _error(_lee(ninguno), "C02")


# ── Las comprobaciones ──────────────────────────────────────────────────────


def test_una_casilla_de_pedro_sin_marcar_es_un_error_con_su_linea() -> None:
    texto = _completo({f"- [x] {OJO}": f"- [ ] {OJO}"})
    mensaje = _error(_lee(texto), "C03")
    assert mensaje == f"línea {_linea(texto, OJO)}: una 👁 sin marcar"


def test_la_x_mayuscula_vale_y_otra_marca_no() -> None:
    assert _lee(_completo({f"- [x] {OJO}": f"- [X] {OJO}"})).ok
    otra = _completo({f"- [x] {OJO}": f"- [?] {OJO}"})
    assert "«[?]» no es una casilla" in _error(_lee(otra), "C03")


@pytest.mark.parametrize(
    "marcada",
    [
        f"- [!] {OJO} fallo: no carga",
        f"- [!] {OJO} — fallo: no carga",
        f"- [!] {OJO}\n  fallo: no carga",
        f"- [!] {OJO}\n  fallo: no\n  carga",
        "- [!] fallo: no carga",
    ],
    ids=["misma-linea", "con-raya", "debajo", "dos-lineas", "sin-el-texto"],
)
def test_un_fallo_de_pedro_se_lee_en_todas_sus_formas(marcada: str) -> None:
    informe = _lee(_completo({f"- [x] {OJO}": marcada}))
    assert informe.errors == ()
    assert informe.failures == (Failure(OJO, "no carga"),)


@pytest.mark.parametrize(
    "marcada", [f"- [!] {OJO}", f"- [!] {OJO} fallo:", f"- [!] {OJO} no carga"]
)
def test_un_fallo_sin_explicar_es_un_error(marcada: str) -> None:
    mensaje = _error(_lee(_completo({f"- [x] {OJO}": marcada})), "C03")
    assert "tiene que decir qué falla" in mensaje


def test_una_automatica_que_no_pasa_para_el_cierre() -> None:
    texto = _completo(roja=True)
    assert "  No pasa: salió con código 2." in texto
    mensaje = _error(_lee(texto), "C03")
    assert mensaje.startswith(f"línea {_linea(texto, ROJA)}: una ✅ que no pasa")


@pytest.mark.parametrize(
    "marcada",
    [
        f"- [!] {ROJA}\n  No pasa: salió con código 2.\n  fallo: no arranca",
        f"- [!] {ROJA} fallo: no arranca\n  No pasa: salió con código 2.",
        "- [!] fallo: no arranca\n  No pasa: salió con código 2.",
    ],
    ids=["debajo", "misma-linea", "sin-el-texto"],
)
def test_una_automatica_que_no_pasa_se_puede_cambiar_a_fallo(marcada: str) -> None:
    """La línea «No pasa» la escribe ``informe``: no es parte de la comprobación."""
    generada = f"- [ ] {ROJA}\n  No pasa: salió con código 2."
    informe = _lee(_completo({generada: marcada}, roja=True))
    assert informe.errors == ()
    assert informe.failures == (Failure(ROJA, "no arranca"),)


@pytest.mark.parametrize("marca", ["x", "X"])
def test_una_automatica_marcada_con_su_no_pasa_debajo_es_un_error(marca: str) -> None:
    """El informe dice que falló: se arregla y se regenera, o se pasa a [!]."""
    debajo = "\n  No pasa: salió con código 2."
    cambio = {f"- [ ] {ROJA}{debajo}": f"- [{marca}] {ROJA}{debajo}"}
    texto = _completo(cambio, roja=True)
    mensaje = _error(_lee(texto), "C03")
    assert mensaje.startswith(f"línea {_linea(texto, ROJA)}: una ✅ que no pasa")


def test_una_comprobacion_que_cambio_despues_es_un_error() -> None:
    otra = _completo({f"- [x] {OJO}": "- [x] 👁 La segunda se ve."})
    assert "no coincide con la comprobación del hito" in _error(_lee(otra), "C03")
    fallo = _completo({f"- [x] {OJO}": "- [!] 👁 Otra cosa. fallo: x"})
    assert "no coincide con la comprobación del hito" in _error(_lee(fallo), "C03")
    una_menos = _completo({f"- [x] {OJO}\n": ""})
    assert "tiene 2 comprobaciones y el hito, 3" in _error(_lee(una_menos), "C03")


def test_dos_comprobaciones_iguales_en_el_hito_son_un_error() -> None:
    texto = _completo({f"- [x] {ROJA}": f"- [x] {OJO}"})
    informe = read_report(texto, FICHERO, IDS, (VERDE, OJO, OJO))
    assert f"«{OJO}» está repetida" in _error(informe, "C03")


def test_un_texto_que_se_perderia_es_un_error_con_su_linea() -> None:
    suelto = _completo({f"- [x] {OJO}\n": f"- [x] {OJO}\n\nfallo: no carga\n\n"})
    mensaje = _error(_lee(suelto), "C03")
    assert mensaje.startswith(f"línea {_linea(suelto, 'fallo: no carga')}: ")
    nota = _completo({f"- [x] {OJO}\n": f"- [x] {OJO}\n  aunque va lenta\n"})
    assert "no coincide" in _error(_lee(nota), "C03")


# ── Una nota en una 👁 marcada (#63) ────────────────────────────────────────


@pytest.mark.parametrize(
    "marcada",
    [
        f"- [x] {OJO} nota: con datos inventados",
        f"- [x] {OJO} — nota: con datos inventados",
        f"- [X] {OJO} Nota: con datos inventados",
        f"- [x] {OJO}\n  nota: con datos inventados",
        f"- [x] {OJO}\n  nota: con datos\n  inventados",
    ],
    ids=["misma-linea", "con-raya", "mayusculas", "debajo", "dos-lineas"],
)
def test_una_nota_en_una_ojo_marcada_se_lee(marcada: str) -> None:
    informe = _lee(_completo({f"- [x] {OJO}": marcada}))
    assert informe.errors == ()
    assert informe.notes == (Note(OJO, "con datos inventados"),)
    assert informe.failures == ()


def test_sin_notas_no_hay_notas() -> None:
    assert _lee(_completo()).notes == ()


@pytest.mark.parametrize(
    ("cambios", "motivo"),
    [
        ({f"- [x] {OJO}": f"- [x] {OJO} nota:"}, "una nota tiene que decir algo"),
        ({f"- [x] {OJO}": f"- [x] {OJO}\n  nota:  "}, "una nota tiene que decir algo"),
        ({f"- [x] {OJO}": f"- [ ] {OJO} nota: aún no"}, "una 👁 sin marcar"),
        ({f"- [x] {OJO}": "- [x] nota: con datos inventados"}, "no coincide"),
        ({f"- [x] {OJO}": f"- [x] {OJO} con datos inventados"}, "no coincide"),
        ({f"- [x] {OJO}": f"- [x] {OJO[:-1]}nota: pegada"}, "no coincide"),
        ({f"- [x] {VERDE}": f"- [x] {VERDE} nota: tarda"}, "no coincide"),
        (
            {f"- [x] {VERDE}": f"- [x] {VERDE}\n  nota: tarda"},
            "no coincide",
        ),
    ],
    ids=[
        "vacia",
        "vacia-debajo",
        "sin-marcar",
        "sin-el-texto",
        "sin-nota",
        "pegada",
        "en-una-verde",
        "en-una-verde-debajo",
    ],
)
def test_una_nota_que_no_vale_es_un_error(
    cambios: Mapping[str, str], motivo: str
) -> None:
    texto = _completo(cambios)
    mensaje = _error(_lee(texto), "C03")
    assert motivo in mensaje
    assert mensaje.startswith("línea ")


def test_el_informe_del_hito_0_se_sigue_leyendo() -> None:
    """El informe real, tal como quedó al cerrar el H0, sin errores."""
    decisiones, errores = read_decisions(RAIZ, 0)
    assert errores == []
    documento = read_markdown(RAIZ / "docs/specs/hito-0.md")
    assert isinstance(documento, markdown.Document)
    titulo = next(h for h in documento.headings if h.text == FUNCTIONAL_SECTION)
    checks = [texto for _, texto in section_checks(documento, titulo)]
    texto = (RAIZ / "docs/specs/hito-0/informe.md").read_text(encoding="utf-8")
    informe = read_report(
        texto, "docs/specs/hito-0/informe.md", [d.id for d in decisiones.marked], checks
    )
    assert informe.errors == ()
    assert informe.version == "3.0.0"
    assert (len(checks), informe.failures, informe.notes) == (7, (), ())


# ── Las lecciones y las secciones ───────────────────────────────────────────


def test_las_lecciones_son_los_elementos_de_la_lista() -> None:
    texto = _completo(
        {"\n\nNinguna.\n": "\n\n- Una lección de prueba.\n- Otra,\n  en dos líneas.\n"}
    )
    informe = _lee(texto)
    assert informe.errors == ()
    assert informe.lessons == ("Una lección de prueba.", "Otra, en dos líneas.")


@pytest.mark.parametrize(
    ("escrito", "motivo"),
    [
        ("Un párrafo suelto.", "cada lección es un elemento de lista"),
        ("Ninguna.\n\n- Una.", "quita «Ninguna.»"),
        ("- Una.\n- Una.", "una lección repetida"),
    ],
)
def test_unas_lecciones_mal_escritas_son_un_error(escrito: str, motivo: str) -> None:
    texto = _completo({"\n\nNinguna.\n": f"\n\n{escrito}\n"})
    assert motivo in _error(_lee(texto), "C04")


def test_una_seccion_ausente_o_repetida_es_un_error() -> None:
    sin = _completo().split("## Lecciones del método")[0]
    assert "falta la sección «Lecciones del método»" in _error(_lee(sin), "C05")
    dos = _completo() + "\n## Lecciones del método\n"
    assert "está repetida" in _error(_lee(dos), "C05")


# ── Los registros de las ✅ en los dos caminos (T-19) ───────────────────────

VERDE_REG = cc.Record("V1", "pasa").line()


def _con_registros(roja: cc.Record, casilla: str = " ") -> str:
    """El informe completo con el registro de cada ✅, como lo deja T-18."""
    generada = f"- [ ] {ROJA}\n  No pasa: salió con código 2."
    nueva = f"- [{casilla}] {ROJA}\n{roja.line()}"
    if roja.result != cc.PASS:
        nueva += "\n  No pasa: salió con código 2."
    return _completo(
        {generada: nueva, f"- [x] {VERDE}": f"- [x] {VERDE}\n{VERDE_REG}"}, roja=True
    )


def _lee_auto(texto: str) -> ClosingReport:
    return read_report(texto, FICHERO, IDS, TEXTOS, automatic=True)


@pytest.mark.parametrize(
    "registro",
    [
        cc.Record("V2", "falla"),
        cc.Record("V2", "falla", next_milestone=True),
        cc.Record("V2", "falla", by_pedro=True),
    ],
    ids=["falla", "al-siguiente-hito", "juzgada"],
)
def test_en_el_automatico_una_falla_con_su_registro_vale_sin_c03(
    registro: cc.Record,
) -> None:
    informe = _lee_auto(_con_registros(registro))
    assert informe.errors == ()
    assert informe.failures == ()
    assert informe.records == (
        Recorded("V1", VERDE, cc.Record("V1", "pasa")),
        Recorded("V2", ROJA, registro),
    )


def test_en_el_automatico_una_valida_no_se_marca_con_fallo() -> None:
    texto = _con_registros(cc.Record("V2", "falla"), "!").replace(
        "  No pasa: salió con código 2.", "  No pasa: salió con código 2.\n  fallo: x"
    )
    assert "no se marca con [!]" in _error(_lee_auto(texto), "C03")


def test_en_el_automatico_una_que_pasa_sin_marcar_es_un_error() -> None:
    texto = _con_registros(cc.Record("V2", "pasa"), " ")
    assert "una ✅ que no pasa" in _error(_lee_auto(texto), "C03")


def test_en_el_h0_al_siguiente_hito_vale_sin_c03_y_sin_issue() -> None:
    """Lo que dejó T-18 para T-19: el lector del H0 daba C03."""
    informe = _lee(_con_registros(cc.Record("V2", "falla", next_milestone=True)))
    assert informe.errors == ()
    assert informe.failures == ()


def test_en_el_h0_una_falla_sin_marcar_sigue_pidiendo_su_fallo() -> None:
    mensaje = _error(_lee(_con_registros(cc.Record("V2", "falla"))), "C03")
    assert "cámbiala a [!]" in mensaje
    juzgada = _lee(_con_registros(cc.Record("V2", "falla", by_pedro=True)))
    assert [e.code for e in juzgada.errors] == ["C03"]


@pytest.mark.parametrize("automatico", [True, False], ids=["automatico", "h0"])
def test_una_no_ejecutada_para_el_cierre_en_los_dos_caminos(automatico: bool) -> None:
    texto = _con_registros(cc.Record("V2", "no-ejecutada"))
    informe = read_report(texto, FICHERO, IDS, TEXTOS, automatic=automatico)
    mensaje = _error(informe, "no-ejecutada")
    assert mensaje.startswith(f"línea {_linea(texto, ROJA)}: la comprobación V2")
    assert "«V2: relanzar»" in mensaje


@pytest.mark.parametrize(
    "registro",
    [cc.Record("V2", "pasa", by_pedro=True), cc.Record("V2", "falla", by_pedro=True)],
    ids=["pasa", "falla"],
)
def test_una_no_ejecutada_juzgada_por_pedro_ya_no_para(registro: cc.Record) -> None:
    casilla = "x" if registro.result == cc.PASS else " "
    informe = _lee_auto(_con_registros(registro, casilla))
    assert informe.errors == ()
