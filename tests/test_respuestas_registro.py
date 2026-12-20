"""Tests del registro de las respuestas de Pedro (T-08): «Decisiones de Pedro» de
`hito-N.md` y el enlace en `especificacion` de las tareas a las que afectan.

«Informe y respuestas» (hito-2.md): cada respuesta queda en «Decisiones de Pedro»,
enlazada en las tareas a las que afecta. Datos sintéticos.
"""

from datetime import date
from pathlib import Path

import pytest
from ayuda_informe2 import hallazgo, informe2
from ayuda_spec import proyecto, rellenar

from menairos import (
    markdown,
    spec_answers,
    spec_answers_record,
    spec_report,
    spec_review,
)
from menairos.spec_validation import validate_spec

HOY = date(2026, 12, 20)
HITO = "docs/specs/hito-1.md"
TAREAS = "docs/specs/hito-1.tareas.yaml"
PERMITIDOS = (*spec_review.documents(1), spec_review.report_file(1))
DECISIONES = (
    "## Decisiones de Pedro\n\nTomadas al especificar.\n\n"
    "- **P1.** Algo que decidió antes.\n\n"
)


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    carpeta = proyecto(tmp_path / "mi ejemplo")
    for fase in range(1, 9):
        rellenar(carpeta, fase)
    return carpeta


def _con_decisiones(raiz: Path) -> None:
    """`hito-1.md` con su sección de decisiones, antes del anexo."""
    ruta = raiz / HITO
    texto = ruta.read_text(encoding="utf-8")
    assert "## Anexo" in texto
    ruta.write_text(texto.replace("## Anexo", f"{DECISIONES}## Anexo", 1), "utf-8")


def _antes(*hallazgos: str) -> spec_report.Report:
    informe, problemas = spec_report.parse(informe2(*hallazgos), PERMITIDOS)
    assert problemas == []
    return informe


def _respuesta(
    numero: int, tipo: str = "opcion", antes: str = "de-pedro"
) -> spec_answers.Applied:
    return spec_answers.Applied(
        f"V1-R-{numero:02d}",
        tipo,
        antes,
        "opción b) Cambiarlo." if tipo == "opcion" else "Lo que decide Pedro",
        "" if tipo == "opcion" else "Lo que decide Pedro",
        "b" if tipo == "opcion" else "",
    )


def _escribir(raiz: Path, plan: spec_answers_record.Plan) -> None:
    for nombre, texto in plan.files:
        (raiz / nombre).write_text(texto, encoding="utf-8")


def _tareas(raiz: Path) -> str:
    return (raiz / TAREAS).read_text(encoding="utf-8")


# ── «Decisiones de Pedro» ───────────────────────────────────────────────────


def test_cada_respuesta_va_a_decisiones_de_pedro_con_un_ancla_propia(
    raiz: Path,
) -> None:
    _con_decisiones(raiz)
    antes = (raiz / HITO).read_text(encoding="utf-8")
    plan = spec_answers_record.plan(
        raiz,
        1,
        [_respuesta(1), _respuesta(2, "texto"), _respuesta(3, "revoca", "resuelto")],
        _antes(
            hallazgo(1, 1, "de-pedro", clase="duda"),
            hallazgo(1, 2, "sin-resolver", caso="B2"),
            hallazgo(1, 3, "resuelto"),
        ),
        HOY,
    )
    nombre, nuevo = plan.files[0]
    assert nombre == HITO
    documento = markdown.parse(nuevo)
    nombres = {h.text: h for h in documento.headings}
    decisiones = nombres["Decisiones de Pedro"]
    # Dentro de la sección, tras lo que ya había y antes del anexo.
    textos = [h.text for h in documento.headings]
    assert textos[textos.index("Decisiones de Pedro") + 1 :][:4] == [
        "V1-R-01, respuesta de Pedro",
        "V1-R-02, respuesta de Pedro",
        "V1-R-03, revocación de Pedro",
        "Anexo",
    ]
    assert all(
        nombres[t].level == decisiones.level + 1
        for t in textos
        if t.startswith("V1-R-")
    )
    assert "- **P1.** Algo que decidió antes." in nuevo
    assert antes.split("## Anexo")[1] == nuevo.split("## Anexo")[1]
    assert (
        "2026-12-20. Sobre `docs/specs/hito-1.md` § Objetivo. Elige la opción b) "
        "Cambiarlo." in nuevo
    )
    assert "Su respuesta: Lo que decide Pedro" in nuevo
    assert (
        "Revoca la decisión del solucionador (estaba «resuelto»): Lo que decide Pedro"
        in nuevo
    )
    assert [e.link for e in plan.entries] == [
        "hito-1.md#v1-r-01-respuesta-de-pedro",
        "hito-1.md#v1-r-02-respuesta-de-pedro",
        "hito-1.md#v1-r-03-revocación-de-pedro",
    ]
    assert all(e.link.split("#")[1] == nombres[e.heading].anchor for e in plan.entries)


def test_revocar_lo_que_decidio_pedro_dice_que_era_suyo(raiz: Path) -> None:
    _con_decisiones(raiz)
    plan = spec_answers_record.plan(
        raiz,
        1,
        [_respuesta(1, "revoca", "resuelto")],
        _antes(hallazgo(1, 1, "resuelto", decidido="pedro")),
        HOY,
    )
    assert "Revoca la decisión suya (estaba «resuelto»)" in plan.files[0][1]


def test_sin_la_seccion_se_crea_antes_del_anexo(raiz: Path) -> None:
    antes = (raiz / HITO).read_text(encoding="utf-8")
    assert "Decisiones de Pedro" not in antes
    plan = spec_answers_record.plan(
        raiz, 1, [_respuesta(1)], _antes(hallazgo(1, 1, "de-pedro")), HOY
    )
    documento = markdown.parse(plan.files[0][1])
    textos = [(h.level, h.text) for h in documento.headings]
    assert textos[-3:] == [
        (2, "Decisiones de Pedro"),
        (3, "V1-R-01, respuesta de Pedro"),
        (2, "Anexo"),
    ]
    assert "Decisiones de Pedro" in documento.anchors or "decisiones-de-pedro" in (
        documento.anchors
    )


def test_sin_la_seccion_ni_anexo_se_crea_al_final(raiz: Path) -> None:
    ruta = raiz / HITO
    texto = ruta.read_text(encoding="utf-8").split("## Anexo")[0].rstrip() + "\n"
    ruta.write_text(texto, encoding="utf-8")
    plan = spec_answers_record.plan(
        raiz, 1, [_respuesta(1)], _antes(hallazgo(1, 1, "de-pedro")), HOY
    )
    nuevo = plan.files[0][1]
    assert nuevo.startswith(texto)
    assert [h.text for h in markdown.parse(nuevo).headings][-2:] == [
        "Decisiones de Pedro",
        "V1-R-01, respuesta de Pedro",
    ]
    assert nuevo.endswith("Elige la opción b) Cambiarlo.\n")


def test_la_misma_respuesta_otra_vez_tiene_su_propia_ancla(raiz: Path) -> None:
    _con_decisiones(raiz)
    informe = _antes(hallazgo(1, 1, "de-pedro"))
    primero = spec_answers_record.plan(raiz, 1, [_respuesta(1)], informe, HOY)
    _escribir(raiz, primero)
    segundo = spec_answers_record.plan(raiz, 1, [_respuesta(1)], informe, HOY)
    assert primero.entries[0].link == "hito-1.md#v1-r-01-respuesta-de-pedro"
    assert segundo.entries[0].link == "hito-1.md#v1-r-01-respuesta-de-pedro-1"


# ── Las tareas a las que afecta ─────────────────────────────────────────────


def test_el_enlace_va_en_la_especificacion_de_las_tareas_que_citan_su_seccion(
    raiz: Path,
) -> None:
    _con_decisiones(raiz)
    # T-01 enlaza «hito-1.md#objetivo»: lo que se responde sobre «Objetivo» le toca.
    plan = spec_answers_record.plan(
        raiz, 1, [_respuesta(1)], _antes(hallazgo(1, 1, "de-pedro")), HOY
    )
    assert plan.entries[0].tasks == ("T-01",)
    assert [nombre for nombre, _ in plan.files] == [HITO, TAREAS]
    assert (
        'especificacion: ["hito-1.md#objetivo", "hito-1.md#v1-r-01-respuesta-de-pedro"]'
        in plan.files[1][1]
    )
    _escribir(raiz, plan)
    # La capa 1 ve el enlace: el ancla existe.
    errores = [e for e in validate_spec(raiz, 1).errors if e.code != "E15"]
    assert errores == []


def test_un_hallazgo_de_una_tarea_enlaza_esa_tarea(raiz: Path) -> None:
    _con_decisiones(raiz)
    texto = informe2(hallazgo(1, 1, "de-pedro", documento=TAREAS)).replace(
        f"`{TAREAS}` § Objetivo", f"`{TAREAS}` § T-01"
    )
    informe, problemas = spec_report.parse(texto, PERMITIDOS)
    assert problemas == []
    plan = spec_answers_record.plan(raiz, 1, [_respuesta(1)], informe, HOY)
    assert plan.entries[0].tasks == ("T-01",)
    assert 'hito-1.md#v1-r-01-respuesta-de-pedro"]' in plan.files[1][1]


def test_una_seccion_que_ninguna_tarea_cita_no_se_enlaza_en_ninguna(raiz: Path) -> None:
    _con_decisiones(raiz)
    texto = informe2(hallazgo(1, 1, "de-pedro")).replace(
        f"`{HITO}` § Objetivo", f"`{HITO}` § Bloque de trabajo"
    )
    informe, problemas = spec_report.parse(texto, PERMITIDOS)
    assert problemas == []
    plan = spec_answers_record.plan(raiz, 1, [_respuesta(1)], informe, HOY)
    assert plan.entries[0].tasks == ()
    assert plan.unlinked == ("V1-R-01",)
    assert [nombre for nombre, _ in plan.files] == [HITO]


def test_el_enlace_no_se_repite_ni_aunque_ya_este(raiz: Path) -> None:
    _con_decisiones(raiz)
    informe = _antes(hallazgo(1, 1, "de-pedro"))
    plan = spec_answers_record.plan(raiz, 1, [_respuesta(1)], informe, HOY)
    _escribir(raiz, plan)
    de_nuevo = spec_answers_record.plan(raiz, 1, [_respuesta(1)], informe, HOY)
    # La segunda tiene otra ancla (`-1`): se añade; la primera no se duplica.
    enlaces = de_nuevo.files[1][1].count("hito-1.md#v1-r-01-respuesta-de-pedro")
    assert enlaces == 2  # el del plan 1 y el de «-1», que lo lleva de prefijo
    assert de_nuevo.files[1][1].count('"hito-1.md#v1-r-01-respuesta-de-pedro"') == 1


@pytest.mark.parametrize("en_bloque", [False, True])
def test_un_enlace_ya_escrito_no_se_vuelve_a_añadir(
    raiz: Path, en_bloque: bool
) -> None:
    texto = _tareas(raiz)
    if en_bloque:
        texto = texto.replace(
            'especificacion: ["hito-1.md#objetivo"]',
            "especificacion:\n      - hito-1.md#objetivo",
        )
    enlace = "hito-1.md#v1-r-01-respuesta-de-pedro"
    una_vez = spec_answers_record._add_link(texto, "T-01", enlace)  # pyright: ignore[reportPrivateUsage]
    otra = spec_answers_record._add_link(una_vez, "T-01", enlace)  # pyright: ignore[reportPrivateUsage]
    assert una_vez != texto
    assert otra == una_vez
    assert otra.count(enlace) == 1


@pytest.mark.parametrize("en_bloque", [False, True])
def test_un_enlace_que_es_el_principio_de_otro_se_añade(
    raiz: Path, en_bloque: bool
) -> None:
    texto = _tareas(raiz)
    if en_bloque:
        texto = texto.replace(
            'especificacion: ["hito-1.md#objetivo"]',
            "especificacion:\n      - hito-1.md#objetivo",
        )
    base = "hito-1.md#v1-r-01-respuesta-de-pedro"
    repetido = spec_answers_record._add_link(texto, "T-01", f"{base}-1")  # pyright: ignore[reportPrivateUsage]
    con_los_dos = spec_answers_record._add_link(repetido, "T-01", base)  # pyright: ignore[reportPrivateUsage]
    assert f"{base}-1" in con_los_dos
    assert con_los_dos.count(base) == 2  # el suyo y el de «-1», que lo lleva de prefijo
    assert con_los_dos != repetido


def test_una_lista_con_un_elemento_por_linea_tambien_se_amplia(raiz: Path) -> None:
    _con_decisiones(raiz)
    ruta = raiz / TAREAS
    ruta.write_text(
        _tareas(raiz).replace(
            'especificacion: ["hito-1.md#objetivo"]',
            "especificacion:\n      - hito-1.md#objetivo",
        ),
        encoding="utf-8",
    )
    plan = spec_answers_record.plan(
        raiz, 1, [_respuesta(1)], _antes(hallazgo(1, 1, "de-pedro")), HOY
    )
    assert (
        '      - hito-1.md#objetivo\n      - "hito-1.md#v1-r-01-respuesta-de-pedro"\n'
    ) in plan.files[1][1]
    _escribir(raiz, plan)
    assert [e for e in validate_spec(raiz, 1).errors if e.code != "E15"] == []


def test_una_lista_que_no_se_sabe_editar_se_rechaza_sin_escribir_nada(
    raiz: Path,
) -> None:
    _con_decisiones(raiz)
    antes = _tareas(raiz)
    (raiz / TAREAS).write_text(
        antes.replace(
            'especificacion: ["hito-1.md#objetivo"]',
            'especificacion: ["hito-1.md#objetivo",\n      "hito-1.md#anexo"]',
        ),
        encoding="utf-8",
    )
    with pytest.raises(spec_answers_record.RecordRefused) as error:
        spec_answers_record.plan(
            raiz, 1, [_respuesta(1)], _antes(hallazgo(1, 1, "de-pedro")), HOY
        )
    assert "no sé añadir el enlace a «especificacion» de T-01" in str(error.value)


def test_los_finales_de_linea_de_windows_se_conservan(raiz: Path) -> None:
    _con_decisiones(raiz)
    for nombre in (HITO, TAREAS):
        ruta = raiz / nombre
        ruta.write_bytes(ruta.read_bytes().replace(b"\n", b"\r\n"))
    plan = spec_answers_record.plan(
        raiz, 1, [_respuesta(1)], _antes(hallazgo(1, 1, "de-pedro")), HOY
    )
    for _, texto in plan.files:
        assert "\r\n" in texto
        assert "\n" not in texto.replace("\r\n", "")
    assert "hito-1.md#v1-r-01-respuesta-de-pedro" in plan.files[1][1]
