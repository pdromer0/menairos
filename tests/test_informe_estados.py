"""Tests de la tabla de estados del informe de formato 2 (T-05, criterio 4).

La tabla es la de `diseno.md` («Informe de revisión de la especificación, formato 2»):
seis estados por siete eventos, 42 celdas, y cada una tiene su test, con un caso por
cada rama de las que dependen de un dato. Una celda «no ocurre» se rechaza; una «igual»
da el mismo hallazgo, sin tocar. Datos sintéticos.
"""

import itertools
import re
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

import pytest

from menairos import spec_report
from menairos.spec_report import Finding
from menairos.spec_report_states import (
    Event,
    TransitionRefused,
    add_notices,
    apply,
    begin_validation,
    finish_validation,
)

DISENO = Path(__file__).resolve().parents[1] / "docs" / "diseno.md"
HOY = date(2026, 12, 19)
IGUAL = "igual"
NO_OCURRE = "no ocurre"


def _h(
    estado: str,
    *,
    clase: str = "refuerza",
    caso: str = "no",
    decidido: str | None = None,
    numero: int = 1,
    validacion: int = 1,
    opciones: bool = False,
) -> Finding:
    cerrado = estado in ("resuelto", "descartado")
    decidido = decidido or ("solucionador" if cerrado else "sin-decidir")
    elegir: tuple[spec_report.Option, ...] = ()
    recomendacion = ""
    if opciones or clase in (
        "contradice-pedro",
        "alcance-coste-autonomia",
        "riesgo",
        "duda",
    ):
        elegir = (
            spec_report.Option("a", "Una.", "pasa esto"),
            spec_report.Option("b", "Otra.", "pasa aquello"),
        )
        recomendacion = "a"
    return Finding(
        validation=validacion,
        number=numero,
        document="docs/specs/hito-1.md",
        heading="Objetivo",
        kind=clase,
        case=caso,
        problem="Algo no cuadra.",
        change="Arreglarlo.",
        support="La regla 3.",
        depends_on=(),
        decided_by=decidido,
        state=estado,
        reason="ya está" if estado == "descartado" else "",
        seen=False if decidido == "solucionador" else None,
        options=elegir,
        recommendation=recomendacion,
        raw=("- una línea tal como se leyó",),
    )


@dataclass(frozen=True)
class Caso:
    """Una celda (o una rama de ella): qué se da y qué debe salir."""

    estado: str
    evento: Event
    hallazgo: Finding
    pasa: dict[str, object]
    espera: tuple[str, str, bool | None, str] | str
    """``(estado, decidido por, visto, motivo)``, ``IGUAL`` o ``NO_OCURRE``."""
    avisos: tuple[str, ...] = ()


def _caso(
    hallazgo: Finding,
    evento: Event,
    espera: tuple[str, str, bool | None, str] | str,
    avisos: tuple[str, ...] = (),
    **pasa: object,
) -> Caso:
    return Caso(hallazgo.state, evento, hallazgo, pasa, espera, avisos)


E = Event
ABIERTO = ("abierto", "sin-decidir", None, "")
SIN_RESOLVER = ("sin-resolver", "sin-decidir", None, "")
POR_SOLUCIONADOR = ("resuelto", "solucionador", False, "")
POR_PEDRO = ("resuelto", "pedro", None, "")
DESCARTADO_POR_PEDRO = ("descartado", "pedro", None, "no hace falta")
RAMAS_DE_CERRADO = [
    _caso(_h(estado), E.REVOKES, resultado, to=a, reason="no hace falta")
    for estado, (a, resultado) in itertools.product(
        ("resuelto", "descartado"),
        [("resuelto", POR_PEDRO), ("descartado", DESCARTADO_POR_PEDRO)],
    )
]


def _cerrado(estado: str) -> list[Caso]:
    """Las celdas de `resuelto` y `descartado`, que son iguales."""
    ya = _h(estado)
    de_pedro = _h(estado, decidido="pedro")
    return [
        _caso(ya, E.DECIDES, IGUAL, to="resuelto"),
        _caso(ya, E.IS_PEDRO, NO_OCURRE),
        _caso(ya, E.DEPENDS, IGUAL),
        _caso(ya, E.ANSWERS, NO_OCURRE, to="resuelto"),
        _caso(ya, E.REVOKES, POR_PEDRO, to="resuelto"),
        _caso(
            ya, E.REVOKES, DESCARTADO_POR_PEDRO, to="descartado", reason="no hace falta"
        ),
        _caso(ya, E.DEPENDENCY_REVOKED, ABIERTO, revoked="V1-R-09"),
        _caso(
            de_pedro,
            E.DEPENDENCY_REVOKED,
            IGUAL,
            ("V1-R-01 dependía de V1-R-09, revocado",),
            revoked="V1-R-09",
        ),
        _caso(ya, E.ENDS, IGUAL),
    ]


CASOS = [
    # ── abierto ──
    _caso(_h("abierto"), E.DECIDES, POR_SOLUCIONADOR, to="resuelto"),
    _caso(
        _h("abierto"),
        E.DECIDES,
        ("descartado", "solucionador", False, "ya está"),
        to="descartado",
        reason="ya está",
    ),
    _caso(_h("abierto", clase="riesgo"), E.DECIDES, NO_OCURRE, to="resuelto"),
    _caso(_h("abierto"), E.DECIDES, NO_OCURRE),
    _caso(_h("abierto"), E.DECIDES, NO_OCURRE, to="descartado"),
    _caso(
        _h("abierto", opciones=True),
        E.IS_PEDRO,
        ("de-pedro", "sin-decidir", None, ""),
    ),
    _caso(_h("abierto"), E.DEPENDS, ("aparcado", "sin-decidir", None, "")),
    _caso(
        _h("abierto", clase="duda"), E.DEPENDS, ("de-pedro", "sin-decidir", None, "")
    ),
    _caso(_h("abierto"), E.ANSWERS, NO_OCURRE, to="resuelto"),
    _caso(_h("abierto"), E.REVOKES, NO_OCURRE, to="resuelto"),
    _caso(_h("abierto"), E.DEPENDENCY_REVOKED, IGUAL),
    _caso(_h("abierto"), E.ENDS, SIN_RESOLVER),
    # ── de-pedro ──
    _caso(_h("de-pedro", clase="duda"), E.DECIDES, NO_OCURRE, to="resuelto"),
    _caso(_h("de-pedro", clase="duda"), E.IS_PEDRO, IGUAL),
    _caso(_h("de-pedro", clase="duda"), E.DEPENDS, IGUAL),
    _caso(_h("de-pedro", clase="duda"), E.ANSWERS, POR_PEDRO, to="resuelto"),
    _caso(
        _h("de-pedro", clase="duda"),
        E.ANSWERS,
        DESCARTADO_POR_PEDRO,
        to="descartado",
        reason="no hace falta",
    ),
    _caso(_h("de-pedro", clase="duda"), E.REVOKES, NO_OCURRE, to="resuelto"),
    _caso(_h("de-pedro", clase="duda"), E.DEPENDENCY_REVOKED, IGUAL),
    _caso(_h("de-pedro", clase="duda"), E.ENDS, IGUAL),
    # ── aparcado ──
    _caso(_h("aparcado"), E.DECIDES, NO_OCURRE, to="resuelto"),
    _caso(
        _h("aparcado", opciones=True),
        E.IS_PEDRO,
        ("de-pedro", "sin-decidir", None, ""),
    ),
    _caso(_h("aparcado"), E.DEPENDS, IGUAL),
    _caso(_h("aparcado"), E.ANSWERS, ABIERTO, still_depends=False),
    _caso(_h("aparcado"), E.ANSWERS, IGUAL, still_depends=True),
    _caso(_h("aparcado"), E.REVOKES, NO_OCURRE, to="resuelto"),
    _caso(_h("aparcado"), E.DEPENDENCY_REVOKED, IGUAL),
    _caso(_h("aparcado"), E.ENDS, IGUAL),
    # ── resuelto y descartado ──
    *_cerrado("resuelto"),
    *_cerrado("descartado"),
    # ── sin-resolver ──
    _caso(_h("sin-resolver"), E.DECIDES, NO_OCURRE, to="resuelto"),
    _caso(_h("sin-resolver"), E.IS_PEDRO, NO_OCURRE),
    _caso(_h("sin-resolver"), E.DEPENDS, NO_OCURRE),
    _caso(_h("sin-resolver"), E.ANSWERS, POR_PEDRO, to="resuelto"),
    _caso(
        _h("sin-resolver"),
        E.ANSWERS,
        DESCARTADO_POR_PEDRO,
        to="descartado",
        reason="no hace falta",
    ),
    _caso(_h("sin-resolver"), E.REVOKES, NO_OCURRE, to="resuelto"),
    _caso(_h("sin-resolver", caso="B1"), E.DEPENDENCY_REVOKED, ABIERTO),
    _caso(_h("sin-resolver"), E.DEPENDENCY_REVOKED, ABIERTO),
    _caso(_h("sin-resolver", caso="B3"), E.DEPENDENCY_REVOKED, IGUAL),
    _caso(_h("sin-resolver"), E.ENDS, IGUAL),
]


def _id(caso: Caso) -> str:
    rama = ",".join(f"{k}={v}" for k, v in caso.pasa.items())
    extra = f"{caso.hallazgo.kind},{caso.hallazgo.case},{caso.hallazgo.decided_by}"
    return f"{caso.estado}|{caso.evento.name}|{extra}|{rama}"


@pytest.mark.parametrize("caso", CASOS, ids=_id)
def test_cada_celda_de_la_tabla_hace_lo_que_dice(caso: Caso) -> None:
    if caso.espera == NO_OCURRE:
        with pytest.raises(TransitionRefused) as error:
            apply(caso.hallazgo, caso.evento, **caso.pasa)  # type: ignore[arg-type]
        assert caso.hallazgo.id in str(error.value)
        return
    cambio = apply(caso.hallazgo, caso.evento, **caso.pasa)  # type: ignore[arg-type]
    assert cambio.notices == caso.avisos
    if caso.espera == IGUAL:
        assert cambio.finding is caso.hallazgo  # sin tocar: conserva sus líneas
        return
    nuevo = cambio.finding
    assert (nuevo.state, nuevo.decided_by, nuevo.seen, nuevo.reason) == caso.espera
    assert nuevo.raw is None  # lo cambiado se escribe de nuevo
    assert nuevo.section == spec_report.SECTION_OF[nuevo.state]
    # Lo demás del hallazgo no cambia.
    assert (nuevo.id, nuevo.kind, nuevo.case, nuevo.problem, nuevo.support) == (
        caso.hallazgo.id,
        caso.hallazgo.kind,
        caso.hallazgo.case,
        caso.hallazgo.problem,
        caso.hallazgo.support,
    )


@pytest.mark.parametrize("estado", ["abierto", "aparcado"])
def test_pasar_a_pedro_sin_opciones_ni_recomendacion_se_rechaza(estado: str) -> None:
    sin_opciones = _h(estado)
    with pytest.raises(TransitionRefused) as error:
        apply(sin_opciones, E.IS_PEDRO)
    mensaje = str(error.value)
    assert sin_opciones.id in mensaje
    assert "«**Opciones:**» y «**Recomendación:**»" in mensaje


def test_depender_de_una_pregunta_de_pedro_sin_opciones_se_rechaza() -> None:
    # Una clase de Pedro sin opciones no sale del lector, pero sí puede construirse.
    sin_opciones = replace(_h("abierto", clase="duda"), options=(), recommendation="")
    with pytest.raises(TransitionRefused) as error:
        apply(sin_opciones, E.DEPENDS)
    assert "«**Opciones:**» y «**Recomendación:**»" in str(error.value)


def test_pasar_a_pedro_con_una_sola_opcion_se_rechaza() -> None:
    una = replace(
        _h("abierto", opciones=True),
        options=(spec_report.Option("a", "Una.", "pasa esto"),),
    )
    with pytest.raises(TransitionRefused, match="dos opciones o más"):
        apply(una, E.IS_PEDRO)


def test_estan_las_42_celdas() -> None:
    cubiertas = {(caso.estado, caso.evento) for caso in CASOS}
    todas = set(itertools.product(spec_report.STATES, Event))
    assert len(todas) == 42
    assert cubiertas == todas


@pytest.mark.parametrize("caso", RAMAS_DE_CERRADO, ids=_id)
def test_revocar_deja_a_pedro_como_quien_decidio_y_sin_la_revision_completa(
    caso: Caso,
) -> None:
    nuevo = apply(caso.hallazgo, caso.evento, **caso.pasa).finding  # type: ignore[arg-type]
    assert nuevo.decided_by == "pedro"
    assert nuevo.seen is None


def test_un_cambio_dado_por_la_tabla_se_escribe_y_se_vuelve_a_leer() -> None:
    cerrado = apply(_h("abierto"), E.DECIDES, to="descartado", reason="ya está")
    informe = spec_report.empty_report("Revisión del hito 1 — X", HOY, 1)
    texto = spec_report.render(
        spec_report.Report(
            informe.title,
            1,
            False,
            informe.updated,
            informe.summary,
            (cerrado.finding,),
        )
    )
    leido, problemas = spec_report.parse(
        texto, ("docs/specs/hito-1.md", "docs/specs/revision-hito-1.md")
    )
    assert problemas == []
    (uno,) = leido.findings
    assert (uno.state, uno.reason, uno.decided_by, uno.seen) == (
        "descartado",
        "ya está",
        "solucionador",
        False,
    )


# ── La tabla del código es la de diseno.md ──────────────────────────────────


def _filas_de_la_tabla() -> list[list[str]]:
    texto = DISENO.read_text(encoding="utf-8")
    inicio = texto.index("### Informe de revisión de la especificación, formato 2")
    fin = texto.index("\n### ", inicio + 1)
    return [
        [celda.strip() for celda in linea.strip().strip("|").split(" | ")]
        for linea in texto[inicio:fin].splitlines()
        if linea.startswith("| ") and "---" not in linea
    ]


def test_los_estados_y_eventos_son_los_de_la_tabla_de_diseno() -> None:
    cabecera, *filas = _filas_de_la_tabla()
    assert [c.lower() for c in cabecera[1:]] == [e.value.lower() for e in Event]
    assert [f[0].strip("`") for f in filas] == list(spec_report.STATES)


def test_las_celdas_no_ocurre_son_las_de_diseno() -> None:
    from menairos import spec_report_states

    _, *filas = _filas_de_la_tabla()
    for fila in filas:
        estado = fila[0].strip("`")
        for evento, texto in zip(Event, fila[1:], strict=True):
            es_no_ocurre = (
                spec_report_states._TABLE[estado][evento] is spec_report_states._NEVER
            )
            assert texto.startswith(NO_OCURRE) == es_no_ocurre, (estado, evento)


def test_las_doce_clases_son_las_de_diseno() -> None:
    texto = DISENO.read_text(encoding="utf-8")
    filas = [
        linea.strip()
        for linea in texto.splitlines()
        if linea.strip().startswith(("| Solucionador |", "| Pedro |", "| Pedro si la"))
    ]
    assert len(filas) == 3
    nombres = [re.findall(r"`([a-z-]+)`", f.split("|")[2]) for f in filas]
    assert tuple(nombres[0]) == spec_report.SOLVER_CLASSES
    assert tuple(nombres[1]) == spec_report.PEDRO_CLASSES
    assert nombres[2] == [spec_report.NO_CONVERGE]
    assert len(spec_report.CLASSES) == 12


# ── Empezar y acabar una validación ─────────────────────────────────────────


def _informe(*hallazgos: Finding, validaciones: int = 1, en_curso: bool = False):
    base = spec_report.empty_report("Revisión del hito 1 — X", HOY, validaciones)
    return spec_report.Report(
        base.title, validaciones, en_curso, "2026-01-01", base.summary, hallazgos
    )


def test_empezar_una_validacion_sube_el_contador_y_no_toca_lo_escrito() -> None:
    antes = _informe(_h("resuelto"), _h("sin-resolver", numero=2))
    despues = begin_validation(antes, HOY)
    assert (despues.validations, despues.in_progress, despues.updated) == (
        2,
        True,
        "2026-12-19",
    )
    assert despues.findings == antes.findings
    assert despues.next_number(2) == 1
    assert all(a is b for a, b in zip(despues.findings, antes.findings, strict=True))


def test_no_se_empieza_otra_validacion_con_una_en_curso() -> None:
    with pytest.raises(TransitionRefused, match="la validación 1 sigue en curso"):
        begin_validation(_informe(en_curso=True), HOY)


@pytest.mark.parametrize("estado", ["abierto", "de-pedro", "aparcado"])
def test_no_se_empieza_otra_validacion_con_algo_pendiente(estado: str) -> None:
    with pytest.raises(TransitionRefused, match="quedan hallazgos pendientes"):
        begin_validation(_informe(_h(estado, clase="duda")), HOY)


def test_acabar_una_validacion_deja_sin_resolver_lo_que_seguia_abierto() -> None:
    antes = _informe(
        _h("abierto", numero=1),
        _h("resuelto", numero=2),
        _h("de-pedro", numero=3, clase="duda"),
        _h("aparcado", numero=4),
        en_curso=True,
    )
    despues = finish_validation(antes, HOY)
    assert [f.state for f in despues.findings] == [
        "sin-resolver",
        "resuelto",
        "de-pedro",
        "aparcado",
    ]
    assert despues.in_progress is False
    assert despues.findings[1] is antes.findings[1]


def test_no_se_acaba_una_validacion_que_no_esta_en_curso() -> None:
    with pytest.raises(TransitionRefused, match="no está en curso"):
        finish_validation(_informe(), HOY)


def test_los_avisos_de_un_cambio_se_anaden_a_de_pedro_una_sola_vez() -> None:
    cambio = apply(
        _h("resuelto", decidido="pedro"), Event.DEPENDENCY_REVOKED, revoked="V1-R-09"
    )
    antes = _informe(cambio.finding)
    una = add_notices(antes, cambio.notices)
    dos = add_notices(una, cambio.notices)
    assert una.notices == ("V1-R-01 dependía de V1-R-09, revocado",)
    assert dos == una
    assert una.findings == antes.findings
