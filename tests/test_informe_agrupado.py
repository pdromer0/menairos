"""Tests del informe único de /validar-spec (T-08): lo resuelto va agrupado por clase,
con marca en lo que Pedro puede querer revocar, y lo de Pedro lleva sus opciones.

«Informe y respuestas» (hito-2.md): de lo que decidió el solucionador, el informe marca
los B3 y las decisiones que ninguna revisión completa ha visto después. Datos
sintéticos.
"""

from dataclasses import replace
from datetime import date

import pytest
from ayuda_informe2 import DOCUMENTO, hallazgo, informe2

from menairos import spec_report, spec_review

PERMITIDOS = (*spec_review.documents(1), spec_review.report_file(1))
HOY = date(2026, 12, 20)


def _leer(texto: str) -> tuple[spec_report.Report, list[str]]:
    return spec_report.parse(texto, PERMITIDOS)


def _resuelto(texto: str) -> str:
    """La sección «Resuelto» de un informe escrito."""
    return texto.split("## Resuelto\n", 1)[1].split("\n## Sin resolver")[0]


def _base(
    numero: int, clase: str = "refuerza", **cambios: object
) -> spec_report.Finding:
    hallazgo_ = spec_report.Finding(
        validation=1,
        number=numero,
        document=DOCUMENTO,
        heading="Objetivo",
        kind=clase,
        case="no",
        problem="Algo no cuadra.",
        change="Decirlo claro.",
        support="La regla 3.",
        depends_on=(),
        decided_by="solucionador",
        state="resuelto",
        seen=True,
    )
    return replace(hallazgo_, **cambios)  # type: ignore[arg-type]


def _informe(*hallazgos: spec_report.Finding) -> spec_report.Report:
    vacio = spec_report.empty_report("Revisión del hito 1 — Primer hito", HOY, 1)
    return replace(vacio, findings=tuple(hallazgos))


# ── Resuelto, agrupado por clase ────────────────────────────────────────────


def test_lo_resuelto_va_agrupado_por_clase_en_el_orden_de_las_doce() -> None:
    escrito = spec_report.render(
        _informe(
            _base(1, "mejora"),
            _base(2, "ya-cubierto", state="descartado", reason="ya está"),
            _base(3, "refuerza"),
            _base(4, "mejora"),
        )
    )
    cuerpo = _resuelto(escrito)
    encabezados = [x for x in cuerpo.splitlines() if x.startswith("### ")]
    assert encabezados == ["### ya-cubierto", "### refuerza", "### mejora"]
    # Cada hallazgo, bajo el encabezado de su clase.
    for clase, ids in (
        ("ya-cubierto", ["V1-R-02"]),
        ("refuerza", ["V1-R-03"]),
        ("mejora", ["V1-R-01", "V1-R-04"]),
    ):
        grupo = cuerpo.split(f"### {clase}\n", 1)[1].split("\n### ")[0]
        assert [
            i for i in ("V1-R-01", "V1-R-02", "V1-R-03", "V1-R-04") if i in grupo
        ] == ids


def test_lo_agrupado_se_lee_y_se_vuelve_a_escribir_igual() -> None:
    escrito = spec_report.render(
        _informe(_base(1, "mejora"), _base(2, "refuerza"), _base(3, "mejora"))
    )
    leido, problemas = _leer(escrito)
    assert problemas == []
    assert [f.id for f in leido.findings] == ["V1-R-02", "V1-R-01", "V1-R-03"]
    assert spec_report.render(leido) == escrito


def test_lo_que_se_lee_sin_agrupar_se_acepta_y_se_escribe_agrupado() -> None:
    sin_grupos = (
        informe2(
            hallazgo(1, 1, "resuelto", clase="mejora", visto="sí"),
            hallazgo(1, 2, "resuelto", clase="refuerza", visto="sí"),
        )
        .replace("### mejora\n\n", "")
        .replace("### refuerza\n\n", "")
    )
    assert "###" not in sin_grupos
    leido, problemas = _leer(sin_grupos)
    assert problemas == []
    escrito = spec_report.render(leido)
    assert [x for x in escrito.splitlines() if x.startswith("### ")] == [
        "### refuerza",
        "### mejora",
    ]


def test_un_grupo_que_no_es_una_clase_o_con_un_hallazgo_de_otra_es_un_error() -> None:
    texto = informe2(hallazgo(1, 1, "resuelto", clase="refuerza", visto="sí"))
    (problema,) = _leer(texto.replace("### refuerza", "### cualquier cosa"))[1]
    assert "«cualquier cosa» no es una clase" in problema
    (problema,) = _leer(texto.replace("### refuerza", "### mejora"))[1]
    assert "V1-R-01 es «refuerza» y está en el grupo «mejora»" in problema


def test_los_grupos_solo_valen_en_resuelto() -> None:
    texto = informe2(hallazgo(1, 1, "abierto")).replace(
        "## Sin resolver\n\n", "## Sin resolver\n\n### refuerza\n\n"
    )
    (problema,) = _leer(texto)[1]
    assert "sobra «### refuerza»" in problema


# ── Lo que Pedro debe mirar ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("caso", "visto", "marca"),
    [
        ("B3", True, "B3"),
        ("no", False, "sin revisión completa"),
        ("B3", False, "B3, sin revisión completa"),
    ],
)
def test_lo_que_decidio_el_solucionador_marca_los_b3_y_lo_que_nadie_ha_visto(
    caso: str, visto: bool, marca: str
) -> None:
    escrito = spec_report.render(_informe(_base(1, case=caso, seen=visto)))
    assert f"  **Mirar:** {marca}\n" in escrito
    leido, problemas = _leer(escrito)
    assert problemas == []
    assert spec_report.look_at(leido.findings[0]) == marca


def test_lo_visto_por_una_revision_completa_y_sin_b3_no_se_marca() -> None:
    escrito = spec_report.render(_informe(_base(1, seen=True)))
    assert "**Mirar:**" not in escrito


def test_lo_que_decidio_pedro_no_se_marca() -> None:
    suyo = _base(1, "duda", case="B3", decided_by="pedro", seen=None)
    suyo = replace(
        suyo,
        options=(
            spec_report.Option("a", "Una.", "pasa esto"),
            spec_report.Option("b", "Otra.", "pasa aquello"),
        ),
        recommendation="a",
    )
    assert spec_report.look_at(suyo) == ""
    assert "**Mirar:**" not in spec_report.render(_informe(suyo))


def test_un_hallazgo_leido_sin_la_marca_que_le_toca_se_escribe_con_ella() -> None:
    # Lo que escribió la v3.1.1 de T-07: «Revisión completa: no», sin «Mirar».
    texto = informe2(hallazgo(1, 1, "resuelto", visto="no")).replace(
        "  **Mirar:** sin revisión completa\n", ""
    )
    assert "Mirar" not in texto
    leido, problemas = _leer(texto)
    assert problemas == []
    assert "  **Mirar:** sin revisión completa\n" in spec_report.render(leido)


def test_cuando_una_revision_completa_lo_ve_la_marca_se_quita() -> None:
    escrito = spec_report.render(_informe(_base(1, seen=False)))
    leido, _ = _leer(escrito)
    visto = replace(leido.findings[0], seen=True, raw=None)
    assert "**Mirar:**" not in spec_report.render(replace(leido, findings=(visto,)))


def test_una_marca_que_ya_no_hace_falta_no_se_copia_de_sus_lineas_leidas() -> None:
    escrito = spec_report.render(_informe(_base(1, seen=False)))
    leido, _ = _leer(escrito)
    assert leido.findings[0].raw is not None
    visto = replace(leido.findings[0], seen=True)  # sin borrar sus líneas leídas
    assert "**Mirar:**" not in spec_report.render(replace(leido, findings=(visto,)))


# ── Lo de Pedro, con todo lo que necesita para responder ────────────────────


def test_una_pregunta_de_pedro_lleva_su_contexto_sus_opciones_y_una_recomendacion() -> (
    None
):
    pregunta = _base(
        1,
        "opciones",
        state="de-pedro",
        decided_by="sin-decidir",
        seen=None,
        problem="No se sabe qué ve el usuario. Contexto: hoy el filtro se pierde.",
        options=(
            spec_report.Option("a", "Guarda la búsqueda.", "hay que guardar el filtro"),
            spec_report.Option("b", "Empieza vacío.", "el usuario repite la búsqueda"),
        ),
        recommendation="a, porque se repite a menudo",
    )
    escrito = spec_report.render(_informe(pregunta))
    de_pedro = escrito.split("## De Pedro\n", 1)[1].split("\n## Resuelto")[0]
    for texto in (
        "**V1-R-01**",
        "Contexto: hoy el filtro se pierde.",
        "**Opciones:**",
        "- **a)** Guarda la búsqueda. **Consecuencia:** hay que guardar el filtro",
        "- **b)** Empieza vacío. **Consecuencia:** el usuario repite la búsqueda",
        "**Recomendación:** a, porque se repite a menudo",
    ):
        assert texto in de_pedro
    leido, problemas = _leer(escrito)
    assert problemas == []
    assert leido.findings[0].options == pregunta.options


def test_el_informe_tiene_las_cuatro_secciones_en_orden() -> None:
    escrito = spec_report.render(_informe(_base(1)))
    secciones = [x for x in escrito.splitlines() if x.startswith("## ")]
    assert secciones == [f"## {n}" for n in spec_report.SECTIONS]
    assert spec_report.SECTIONS == ("Resumen", "De Pedro", "Resuelto", "Sin resolver")
