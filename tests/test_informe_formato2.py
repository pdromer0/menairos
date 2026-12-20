"""Tests del informe de /validar-spec en formato 2: lector y escritor (T-05).

El formato está en `diseno.md` («Informe de revisión de la especificación, formato 2»).
Cada hallazgo lleva todos sus campos, y uno al que le falte alguno, con un estado o una
clase que no existen, un id repetido o un «depende de» que no existe es un error que
dice cuál (criterio 2). Datos sintéticos.
"""

from dataclasses import replace
from datetime import date

import pytest
from ayuda_informe2 import (
    CABECERA,
    CLASES_DE_PEDRO,
    DOCUMENTO,
    hallazgo,
    informe2,
)

from menairos import spec_report, spec_review

PERMITIDOS = (*spec_review.documents(1), spec_review.report_file(1))
HOY = date(2026, 12, 19)


def _leer(texto: str) -> tuple[spec_report.Report, list[str]]:
    return spec_report.parse(texto, PERMITIDOS)


def _problemas(texto: str) -> list[str]:
    return _leer(texto)[1]


def _uno(informe: spec_report.Report, id: str) -> spec_report.Finding:
    encontrado = informe.find(id)
    assert encontrado is not None, f"{id} no está en el informe"
    return encontrado


# ── Lo que se lee ───────────────────────────────────────────────────────────


def test_un_informe_correcto_se_lee_entero_con_todos_sus_campos() -> None:
    texto = informe2(
        hallazgo(1, 1, "abierto", caso="B1"),
        hallazgo(1, 2, "resuelto", clase="detalle"),
        hallazgo(1, 3, "descartado", clase="ya-cubierto"),
        hallazgo(1, 4, "de-pedro", clase="riesgo", caso="B3"),
        hallazgo(1, 5, "aparcado", depende=("V1-R-04",)),
        hallazgo(1, 6, "sin-resolver", caso="B2"),
    )
    leido, problemas = _leer(texto)
    assert problemas == []
    assert (leido.title, leido.validations, leido.in_progress, leido.updated) == (
        "Revisión del hito 1 — Primer hito",
        1,
        False,
        "2026-12-19",
    )
    assert leido.summary == ("Una validación, sin más.",)
    # En el orden del fichero: primero las secciones, y en cada una, como vienen (lo
    # resuelto, agrupado por clase: «ya-cubierto» va antes que «detalle»).
    assert [
        (f.id, f.kind, f.case, f.state, f.decided_by, f.seen) for f in leido.findings
    ] == [
        ("V1-R-04", "riesgo", "B3", "de-pedro", "sin-decidir", None),
        ("V1-R-05", "refuerza", "no", "aparcado", "sin-decidir", None),
        ("V1-R-03", "ya-cubierto", "no", "descartado", "solucionador", False),
        ("V1-R-02", "detalle", "no", "resuelto", "solucionador", False),
        ("V1-R-01", "refuerza", "B1", "abierto", "sin-decidir", None),
        ("V1-R-06", "refuerza", "B2", "sin-resolver", "sin-decidir", None),
    ]
    primero = _uno(leido, "V1-R-01")
    assert (primero.document, primero.heading) == (DOCUMENTO, "Objetivo")
    assert primero.problem == "Algo no cuadra."
    assert primero.change == "Decirlo igual en los dos sitios."
    assert primero.support == "La regla 3 de las reglas de contenido."
    assert primero.depends_on == ()
    assert _uno(leido, "V1-R-05").depends_on == ("V1-R-04",)
    assert _uno(leido, "V1-R-03").reason == "ya está cubierto"


def test_cada_hallazgo_va_a_la_seccion_de_su_estado() -> None:
    texto = informe2(
        hallazgo(1, 1, "abierto"),
        hallazgo(1, 2, "sin-resolver"),
        hallazgo(1, 3, "de-pedro", clase="duda"),
        hallazgo(1, 4, "aparcado"),
        hallazgo(1, 5, "resuelto"),
        hallazgo(1, 6, "descartado"),
    )
    leido, problemas = _leer(texto)
    assert problemas == []
    assert {
        seccion: sorted(f.id for f in leido.of(seccion))
        for seccion in ("De Pedro", "Resuelto", "Sin resolver")
    } == {
        "De Pedro": ["V1-R-03", "V1-R-04"],
        "Resuelto": ["V1-R-05", "V1-R-06"],
        "Sin resolver": ["V1-R-01", "V1-R-02"],
    }


@pytest.mark.parametrize("clase", CLASES_DE_PEDRO)
def test_un_hallazgo_de_pedro_lleva_opciones_con_consecuencia_y_recomendacion(
    clase: str,
) -> None:
    leido, problemas = _leer(informe2(hallazgo(1, 1, "de-pedro", clase=clase)))
    assert problemas == []
    (uno,) = leido.findings
    assert uno.of_pedro
    assert [(o.letter, o.text, o.consequence) for o in uno.options] == [
        ("a", "Dejarlo así.", "sigue como está"),
        ("b", "Cambiarlo.", "hay que repasar la tarea"),
    ]
    assert uno.recommendation == "b"


def test_los_ids_siguen_tras_el_99_y_el_siguiente_numero_es_de_cada_validacion() -> (
    None
):
    leido, problemas = _leer(
        informe2(
            hallazgo(1, 99, "resuelto"),
            hallazgo(2, 3, "resuelto"),
            validaciones=2,
        )
    )
    assert problemas == []
    assert leido.next_number(1) == 100
    assert leido.next_number(2) == 4
    assert leido.next_number(3) == 1
    assert spec_report.finding_id(2, 100) == "V2-R-100"


@pytest.mark.parametrize("fin", ["\n", "\r\n"])
def test_acepta_los_dos_finales_de_linea_y_el_bom(fin: str) -> None:
    texto = "﻿" + informe2(hallazgo(1, 1, "resuelto")).replace("\n", fin)
    assert _problemas(texto) == []


def test_el_formato_se_distingue_por_su_cabecera() -> None:
    assert spec_report.is_format2(informe2(hallazgo()))
    assert spec_report.is_format2("﻿" + informe2(hallazgo()))
    assert not spec_report.is_format2("# Revisión\n\n> **Estado:** hoy, ronda 1.\n")
    # Una mención más abajo no cuenta: la cabecera va antes de las secciones.
    assert not spec_report.is_format2("## Bloqueantes\n\n> **Formato:** 2\n")
    assert not spec_report.is_format2("")


# ── Lo que se escribe ───────────────────────────────────────────────────────


def test_escribir_lo_leido_da_el_mismo_texto() -> None:
    texto = informe2(
        hallazgo(1, 1, "abierto", caso="B1"),
        hallazgo(1, 2, "descartado"),
        hallazgo(1, 3, "de-pedro", clase="duda"),
        hallazgo(1, 4, "resuelto", visto="sí"),
    )
    leido, problemas = _leer(texto)
    assert problemas == []
    assert spec_report.render(leido) == texto


def test_un_hallazgo_leido_conserva_sus_lineas_aunque_no_sean_las_de_la_cli() -> None:
    raro = hallazgo(1, 1, "resuelto").replace(
        "**Estado:** resuelto", "**Estado:**   resuelto"
    )
    raro = raro.replace("  **Clase:** refuerza\n", "  **Clase:**  refuerza\n")
    texto = informe2(raro)
    leido, problemas = _leer(texto)
    assert problemas == []
    assert spec_report.render(leido) == texto


def test_lo_que_se_construye_se_escribe_y_se_vuelve_a_leer_igual() -> None:
    opciones = (
        spec_report.Option("a", "Una cosa.", "pasa esto"),
        spec_report.Option("b", "Otra.", "pasa aquello"),
    )
    base = spec_report.Finding(
        validation=2,
        number=1,
        document=DOCUMENTO,
        heading="Objetivo",
        kind="duda",
        case="B1",
        problem="Hay una duda.\nEn dos líneas.",
        change="Preguntar.",
        support="Regla 2.",
        depends_on=(),
        decided_by="sin-decidir",
        state="de-pedro",
        options=opciones,
        recommendation="a: es lo menos arriesgado",
    )
    otro = replace(
        base,
        number=2,
        kind="detalle",
        case="no",
        depends_on=("V2-R-01",),
        decided_by="solucionador",
        state="descartado",
        reason="ya está",
        seen=False,
        options=(),
        recommendation="",
    )
    vacio = spec_report.empty_report("Revisión del hito 1 — Primer hito", HOY, 2)
    escrito = spec_report.render(replace(vacio, findings=(base, otro)))
    leido, problemas = _leer(escrito)
    assert problemas == []
    assert [f.id for f in leido.findings] == ["V2-R-01", "V2-R-02"]
    assert leido.findings[0].problem == "Hay una duda. En dos líneas."
    assert leido.findings[0].options == opciones
    assert leido.findings[1].reason == "ya está"
    assert leido.findings[1].depends_on == ("V2-R-01",)
    assert spec_report.render(leido) == escrito


# ── Los errores del formato ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    "campo",
    [
        "Clase",
        "Bloqueante",
        "Qué pasa",
        "Cambio",
        "Apoyo",
        "Depende de",
        "Decidido por",
        "Estado",
    ],
)
def test_un_campo_que_falta_es_un_error_que_dice_cual(campo: str) -> None:
    quitado = "\n".join(
        linea
        for linea in hallazgo(1, 1, "resuelto").splitlines()
        if not linea.strip().startswith(f"**{campo}:**")
    )
    (problema,) = _problemas(informe2(quitado))
    assert ", línea " in problema
    assert problema.endswith(f"V1-R-01 no tiene «**{campo}:**»")


@pytest.mark.parametrize(
    "campo", ["Clase", "Bloqueante", "Qué pasa", "Cambio", "Apoyo", "Depende de"]
)
def test_un_campo_vacio_es_un_error(campo: str) -> None:
    vacio = "\n".join(
        f"  **{campo}:**" if linea.strip().startswith(f"**{campo}:**") else linea
        for linea in hallazgo(1, 1, "resuelto").splitlines()
    )
    (problema,) = _problemas(informe2(vacio))
    assert f"V1-R-01: «**{campo}:**» está vacío" in problema


def test_falta_la_revision_completa_en_lo_que_decidio_el_solucionador() -> None:
    texto = hallazgo(1, 1, "resuelto").replace("  **Revisión completa:** no\n", "")
    (problema,) = _problemas(informe2(texto))
    assert (
        "lo que decidió el solucionador tiene «**Revisión completa:** sí»" in problema
    )


def test_sobra_la_revision_completa_en_lo_que_decidio_pedro() -> None:
    texto = hallazgo(1, 1, "resuelto", decidido="pedro", visto="no")
    (problema,) = _problemas(informe2(texto))
    assert "«**Revisión completa:**» solo va en lo que decidió el solucionador" in (
        problema
    )


@pytest.mark.parametrize(
    ("cambio", "fragmento"),
    [
        (
            ("**Clase:** refuerza", "**Clase:** inventada"),
            "«inventada» no es una clase",
        ),
        (
            ("**Bloqueante:** no", "**Bloqueante:** B5"),
            "«B5» no es un caso de bloqueante",
        ),
        (
            ("**Bloqueante:** no", "**Bloqueante:** sí"),
            "«sí» no es un caso de bloqueante",
        ),
        (("**Estado:** abierto", "**Estado:** Abierto"), "«Abierto» no es un estado"),
        (
            ("**Estado:** abierto", "**Estado:** descartado"),
            "«descartado» tiene que decir su motivo",
        ),
        (
            ("**Estado:** abierto", "**Estado:** abierto: porque sí"),
            "«abierto: porque sí» no es un estado",
        ),
        (
            ("**Decidido por:** sin-decidir", "**Decidido por:** nadie"),
            "«nadie» no es quién lo decidió",
        ),
        (
            ("**Depende de:** ninguno", "**Depende de:** el otro"),
            "«el otro» no es un id",
        ),
        (
            ("**Depende de:** ninguno", "**Depende de:** V1-R-02,, V1-R-03"),
            "«» no es un id",
        ),
    ],
)
def test_un_valor_que_no_existe_es_un_error_que_dice_cual(
    cambio: tuple[str, str], fragmento: str
) -> None:
    texto = hallazgo(1, 1, "abierto").replace(*cambio)
    (problema,) = _problemas(informe2(texto))
    assert "V1-R-01" in problema and fragmento in problema


def test_un_estado_cerrado_con_sin_decidir_no_cuadra() -> None:
    texto = hallazgo(1, 1, "resuelto", decidido="sin-decidir")
    (problema,) = _problemas(informe2(texto))
    assert "«resuelto» con «sin-decidir» no cuadra" in problema


def test_un_estado_abierto_con_quien_lo_decidio_no_cuadra() -> None:
    (problema,) = _problemas(informe2(hallazgo(1, 1, "abierto", decidido="pedro")))
    assert "«abierto» con «pedro» no cuadra" in problema


def test_el_solucionador_no_decide_una_clase_de_pedro() -> None:
    (problema,) = _problemas(informe2(hallazgo(1, 1, "resuelto", clase="riesgo")))
    assert "es de Pedro (riesgo) y no lo decide el solucionador" in problema


def test_pedro_si_puede_decidir_una_clase_suya() -> None:
    texto = informe2(hallazgo(1, 1, "resuelto", clase="riesgo", decidido="pedro"))
    assert _problemas(texto) == []


def test_un_hallazgo_de_pedro_sin_opciones_ni_recomendacion_es_un_error() -> None:
    quitado = "\n".join(
        linea
        for linea in hallazgo(1, 1, "de-pedro", clase="duda").splitlines()
        if not any(
            parte in linea for parte in ("Opciones", "**a)**", "**b)**", "Recomend")
        )
    )
    (problema,) = _problemas(informe2(quitado))
    assert "de Pedro (duda) lleva «**Opciones:**» y «**Recomendación:**»" in problema


@pytest.mark.parametrize("clase", ["refuerza", "no-converge"])
def test_lo_que_espera_a_pedro_lleva_opciones_aunque_su_clase_no_sea_de_pedro(
    clase: str,
) -> None:
    quitado = "\n".join(
        linea
        for linea in hallazgo(1, 1, "de-pedro", clase=clase).splitlines()
        if not any(
            parte in linea for parte in ("Opciones", "**a)**", "**b)**", "Recomend")
        )
    )
    (problema,) = _problemas(informe2(quitado))
    assert (
        f"lo que espera a Pedro ({clase}) lleva «**Opciones:**» y «**Recomendación:**»"
        in problema
    )


def test_un_aparcado_de_clase_del_solucionador_no_necesita_opciones() -> None:
    quitado = "\n".join(
        linea
        for linea in hallazgo(1, 1, "aparcado", clase="refuerza").splitlines()
        if not any(
            parte in linea for parte in ("Opciones", "**a)**", "**b)**", "Recomend")
        )
    )
    assert _problemas(informe2(quitado)) == []


@pytest.mark.parametrize(
    ("cambio", "fragmento"),
    [
        (
            ("  - **b)** Cambiarlo. **Consecuencia:** hay que repasar la tarea\n", ""),
            "dos opciones o más",
        ),
        (("**b)**", "**c)**"), "como a), b), c)…, seguidas"),
        (("  **Recomendación:** b", "  **Recomendación:** c"), "empieza por la letra"),
        (("**Consecuencia:** sigue como está", "sigue como está"), "no es una opción"),
        (("  **Opciones:**\n", "  **Opciones:** sí\n"), "va sola en su línea"),
    ],
)
def test_las_opciones_mal_escritas_son_un_error(
    cambio: tuple[str, str], fragmento: str
) -> None:
    texto = hallazgo(1, 1, "de-pedro", clase="duda").replace(*cambio)
    (problema,) = _problemas(informe2(texto))
    assert fragmento in problema


def test_un_id_repetido_es_un_error() -> None:
    problemas = _problemas(informe2(hallazgo(1, 1), hallazgo(1, 1, "resuelto")))
    assert problemas == ["el id V1-R-01 está repetido"]


def test_el_mismo_numero_en_otra_validacion_no_es_repetido() -> None:
    texto = informe2(hallazgo(1, 1, "resuelto"), hallazgo(2, 1), validaciones=2)
    assert _problemas(texto) == []


def test_un_depende_de_que_no_existe_es_un_error_que_dice_cual() -> None:
    problemas = _problemas(informe2(hallazgo(1, 1, depende=("V1-R-09",))))
    assert problemas == ["V1-R-01 depende de V1-R-09, que no existe"]


def test_depender_de_si_mismo_es_un_error() -> None:
    problemas = _problemas(informe2(hallazgo(1, 1, depende=("V1-R-01",))))
    assert problemas == ["V1-R-01 depende de sí mismo"]


def test_depender_de_un_hallazgo_de_otra_validacion_vale() -> None:
    texto = informe2(
        hallazgo(1, 1, "resuelto"),
        hallazgo(2, 1, depende=("V1-R-01",)),
        validaciones=2,
    )
    assert _problemas(texto) == []


def test_el_prefijo_no_puede_pasar_de_las_validaciones_del_informe() -> None:
    problemas = _problemas(informe2(hallazgo(3, 1), validaciones=2))
    assert problemas == ["V3-R-01: el informe dice 2 validaciones y este es de la 3"]


def test_un_documento_que_el_revisor_no_recibe_es_un_error() -> None:
    (problema,) = _problemas(informe2(hallazgo(1, 1, documento="docs/otro.md")))
    assert "V1-R-01: «docs/otro.md» no es uno de los documentos revisados" in problema


def test_un_hallazgo_en_una_seccion_que_no_es_la_de_su_estado_es_un_error() -> None:
    texto = informe2(("Sin resolver", hallazgo(1, 1, "resuelto")))
    (problema,) = _problemas(texto)
    assert problema.endswith("V1-R-01 está «resuelto», que va en «Resuelto»")
    assert problema.startswith("«Sin resolver», línea ")


def test_un_campo_repetido_o_desconocido_es_un_error() -> None:
    doble = hallazgo(1, 1).replace("  **Cambio:**", "  **Cambio:** otra\n  **Cambio:**")
    (problema,) = _problemas(informe2(doble))
    assert "V1-R-01 tiene dos «**Cambio:**»" in problema
    raro = hallazgo(1, 1).replace("  **Cambio:**", "  **Nota:** x\n  **Cambio:**")
    (problema,) = _problemas(informe2(raro))
    assert "V1-R-01: «**Nota:**» no es un campo" in problema


def test_un_texto_suelto_es_un_error() -> None:
    suelto = informe2(hallazgo(1, 1)).replace("Ninguno.", "Algo suelto.", 1)
    assert any("sobra «Algo suelto.»" in p for p in _problemas(suelto))


def test_un_hallazgo_sin_id_no_es_un_hallazgo() -> None:
    sin_id = informe2(hallazgo(1, 1, "resuelto")).replace("**V1-R-01**", "V1-R-01")
    (problema,) = _problemas(sin_id)
    assert "no empieza como un hallazgo" in problema


def test_una_seccion_vacia_es_un_error() -> None:
    vacia = informe2(hallazgo(1, 1, "resuelto")).replace("Ninguno.\n", "", 1)
    problemas = _problemas(vacia)
    assert any("está vacía: pon sus hallazgos o «Ninguno.»" in p for p in problemas)


def test_ninguno_junto_a_un_hallazgo_es_un_error() -> None:
    junto = informe2(hallazgo(1, 1, "resuelto")).replace(
        "## Resuelto\n\n", "## Resuelto\n\nNinguno.\n", 1
    )
    assert any("«Ninguno.» solo va una vez" in p for p in _problemas(junto))


@pytest.mark.parametrize(
    "cabecera",
    [
        "> **Estado:** 2026-12-19, ronda 1.",
        "> **Formato:** 2. **Validaciones:** 0. **En curso:** no. "
        "**Actualizado:** 2026-12-19.",
        "> **Formato:** 2. **Validaciones:** 1. **En curso:** quizá. "
        "**Actualizado:** 2026-12-19.",
        "> **Formato:** 2. **Validaciones:** 1. **En curso:** no. "
        "**Actualizado:** 2026-13-45.",
        "> **Formato:** 2. **Validaciones:** 1. **En curso:** no.",
    ],
)
def test_una_cabecera_mal_escrita_es_un_error(cabecera: str) -> None:
    texto = informe2(hallazgo(1, 1, "resuelto")).replace(
        CABECERA.format(n=1, curso="no"), cabecera
    )
    assert _problemas(texto)


def test_las_secciones_tienen_que_ser_las_cuatro_en_orden() -> None:
    texto = informe2(hallazgo(1, 1, "resuelto")).replace("## De Pedro", "## Para Pedro")
    (problema,) = _problemas(texto)
    assert problema.startswith("las secciones tienen que ser «## Resumen»")


def test_un_resumen_vacio_es_un_error() -> None:
    (problema,) = _problemas(informe2(hallazgo(1, 1, "resuelto"), resumen=""))
    assert problema == "«Resumen» está vacía: pon su texto"


# ── Los avisos «dependía de …, revocado» de De Pedro ────────────────────────

AVISO = "- V1-R-02 dependía de V1-R-01, revocado"


def _con_aviso(*avisos: str) -> str:
    """Un informe con lo que Pedro decidió y su aviso en De Pedro."""
    return informe2(
        hallazgo(1, 1, "resuelto", decidido="pedro"),
        hallazgo(1, 2, "resuelto", decidido="pedro"),
        *(("De Pedro", aviso) for aviso in avisos),
    )


def test_un_aviso_de_algo_revocado_se_lee_y_se_escribe_como_estaba() -> None:
    texto = _con_aviso(AVISO)
    leido, problemas = _leer(texto)
    assert problemas == []
    assert leido.notices == ("V1-R-02 dependía de V1-R-01, revocado",)
    assert [f.id for f in leido.findings] == ["V1-R-01", "V1-R-02"]
    assert spec_report.render(leido) == texto


def test_un_aviso_puede_nombrar_otro_hallazgo_y_va_antes_de_los_de_pedro() -> None:
    texto = informe2(
        hallazgo(1, 1, "resuelto", decidido="pedro"),
        ("De Pedro", "- V1-R-01 dependía de otro hallazgo, revocado"),
        hallazgo(1, 2, "de-pedro", clase="duda"),
    )
    leido, problemas = _leer(texto)
    assert problemas == []
    assert leido.notices == ("V1-R-01 dependía de otro hallazgo, revocado",)
    assert [f.id for f in leido.of("De Pedro")] == ["V1-R-02"]
    escrito = spec_report.render(leido)
    assert escrito.index("dependía de otro hallazgo") < escrito.index("**V1-R-02**")
    assert _leer(escrito) == (leido, [])


def test_los_avisos_sin_hallazgos_en_de_pedro_no_dejan_la_seccion_vacia() -> None:
    leido, problemas = _leer(_con_aviso(AVISO))
    assert problemas == []
    assert leido.of("De Pedro") == ()


def test_un_aviso_fuera_de_de_pedro_es_un_error() -> None:
    texto = informe2(
        hallazgo(1, 1, "resuelto", decidido="pedro"),
        hallazgo(1, 2, "resuelto", decidido="pedro"),
        ("Resuelto", AVISO),
    )
    (problema,) = _problemas(texto)
    assert "dependía de" in problema and "no empieza como un hallazgo" in problema


def test_un_aviso_de_algo_que_no_decidio_pedro_es_un_error() -> None:
    texto = informe2(
        hallazgo(1, 1, "resuelto", decidido="pedro"),
        hallazgo(1, 2, "resuelto", decidido="solucionador"),
        ("De Pedro", AVISO),
    )
    (problema,) = _problemas(texto)
    assert problema.startswith("el aviso «V1-R-02 dependía de V1-R-01, revocado»")


def test_un_aviso_de_un_hallazgo_que_no_existe_es_un_error() -> None:
    (problema,) = _problemas(_con_aviso("- V1-R-07 dependía de V1-R-01, revocado"))
    assert "V1-R-07" in problema and "que no es un hallazgo que Pedro" in problema


def test_ninguno_y_un_aviso_no_van_juntos() -> None:
    texto = _con_aviso(AVISO).replace(AVISO, f"Ninguno.\n{AVISO}")
    (problema,) = _problemas(texto)
    assert "solo va una vez y sin nada más al lado" in problema


# ── Un id se escribe como lo escribe la CLI ─────────────────────────────────


def test_un_id_con_un_cero_de_mas_no_se_lee_como_otro() -> None:
    texto = informe2(hallazgo(1, 1, "resuelto")).replace("V1-R-01", "V1-R-001")
    (problema,) = _problemas(texto)
    assert "no empieza como un hallazgo" in problema


def test_un_depende_de_con_un_cero_de_mas_es_un_error_que_dice_cual() -> None:
    texto = informe2(hallazgo(1, 1, "resuelto"), hallazgo(1, 2, depende=("V1-R-001",)))
    (problema,) = _problemas(texto)
    assert "«V1-R-001» no es un id" in problema


@pytest.mark.parametrize(
    ("aviso", "fragmento"),
    [
        ("- V1-R-02 dependía de V1-R-09, revocado", "nombra V1-R-09, que no existe"),
        ("- V1-R-02 dependía de V1-R-02, revocado", "nombra V1-R-02, que no existe"),
    ],
)
def test_un_aviso_que_nombra_lo_que_no_existe_o_a_si_mismo_es_un_error(
    aviso: str, fragmento: str
) -> None:
    (problema,) = _problemas(_con_aviso(aviso))
    assert fragmento in problema


def test_un_aviso_repetido_es_un_error() -> None:
    (problema,) = _problemas(_con_aviso(AVISO, AVISO))
    assert problema == f"el aviso «{AVISO[2:]}» está repetido"


def test_un_aviso_despues_de_un_hallazgo_es_un_error() -> None:
    texto = informe2(
        hallazgo(1, 1, "resuelto", decidido="pedro"),
        hallazgo(1, 2, "resuelto", decidido="pedro"),
        ("De Pedro", hallazgo(1, 3, "de-pedro", clase="duda") + "\n" + AVISO),
    )
    (problema,) = _problemas(texto)
    assert "los avisos van antes de los hallazgos" in problema


def test_un_aviso_con_un_punto_final_no_es_un_aviso() -> None:
    (problema,) = _problemas(_con_aviso(AVISO + "."))
    assert "no empieza como un hallazgo" in problema
