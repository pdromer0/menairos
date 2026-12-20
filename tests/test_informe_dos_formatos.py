"""Tests de los dos formatos del informe de /validar-spec (T-05, criterios 3 y 6).

Un informe del formato anterior se lee igual que en la v3.1.1 y no se convierte ni se
borra: una validación nueva lo aparta, sin cambiarlo, en `revision-hito-N-anterior.md`
y empieza en formato 2 con el prefijo `V2`. Una validación nueva en un informe de
formato 2 sigue con el prefijo siguiente y no cambia lo anterior. Los informes de
este repo son los de las pruebas. Datos sintéticos aparte de ellos.
"""

import os
from datetime import date
from pathlib import Path

import pytest
from ayuda_informe2 import (
    ANTERIOR,
    INFORME,
    escribir2,
    hallazgo,
    informe2,
)
from ayuda_revision import escribir
from ayuda_revision import hallazgo as hallazgo1
from ayuda_revision import informe as informe1
from ayuda_spec import proyecto, rellenar

from menairos import (
    spec_report,
    spec_report_files,
    spec_review,
    spec_review_rounds,
    spec_state,
)
from menairos.spec_report_files import ReportError, start_validation
from menairos.spec_review_rounds import ReviewRefused
from menairos.spec_validation import validate_spec

REPO = Path(__file__).resolve().parents[1]
SPECS = REPO / "docs" / "specs"
HOY = date(2026, 12, 19)
TITULO = "Revisión del hito 1 — Primer hito"

# Lo que da el lector del formato anterior con los informes de este repo: ronda,
# hallazgos por sección con sus estados, primer y último id, y el siguiente número.
LEIDOS = [
    (
        "revision-hito-1.md",
        1,
        2,
        {
            "Bloqueantes": (11, {"resuelto": 9, "descartado": 2}, "R-01", "R-25"),
            "Mejoras": (8, {"descartado": 3, "resuelto": 5}, "R-10", "R-26"),
            "Preguntas para Pedro": (
                5,
                {"resuelto": 3, "descartado": 2},
                "R-17",
                "R-27",
            ),
            "Predicción de paradas": (3, {"resuelto": 3}, "R-21", "R-23"),
        },
        28,
    ),
    (
        "revision-hito-2.md",
        2,
        2,
        {
            "Bloqueantes": (12, {"resuelto": 12}, "R-01", "R-30"),
            "Mejoras": (11, {"resuelto": 10, "descartado": 1}, "R-10", "R-32"),
            "Preguntas para Pedro": (5, {"resuelto": 5}, "R-19", "R-23"),
            "Predicción de paradas": (4, {"resuelto": 4}, "R-24", "R-27"),
        },
        33,
    ),
    (
        "revision-hito-2-anterior.md",
        2,
        2,
        {
            "Bloqueantes": (19, {"resuelto": 19}, "R-01", "R-37"),
            "Mejoras": (8, {"resuelto": 8}, "R-13", "R-40"),
            "Preguntas para Pedro": (
                11,
                {"resuelto": 10, "descartado": 1},
                "R-18",
                "R-43",
            ),
            "Predicción de paradas": (7, {"resuelto": 7}, "R-26", "R-45"),
        },
        46,
    ),
]


# ── Criterio 3: el formato anterior se lee igual ────────────────────────────


@pytest.mark.parametrize(
    ("nombre", "hito", "ronda", "secciones", "siguiente"),
    LEIDOS,
    ids=[caso[0] for caso in LEIDOS],
)
def test_un_informe_del_formato_anterior_se_lee_como_en_la_v3_1_1(
    nombre: str,
    hito: int,
    ronda: int,
    secciones: dict[str, tuple[int, dict[str, int], str, str]],
    siguiente: int,
) -> None:
    texto = (SPECS / nombre).read_text(encoding="utf-8")
    assert not spec_report.is_format2(texto)
    permitidos = (*spec_review.documents(hito), f"docs/specs/{nombre}")
    leido, problemas = spec_review.parse(texto, permitidos, title=True)
    assert problemas == []
    assert leido.round == ronda
    assert leido.next_number == siguiente
    assert spec_review.open_blockers(leido) == ()
    assert spec_review.open_stops(leido) == ()
    for seccion, (cuantos, estados, primero, ultimo) in secciones.items():
        suyos = leido.of(seccion)
        contados: dict[str, int] = {}
        for item in suyos:
            nombre_estado = item.state.split(":")[0]
            contados[nombre_estado] = contados.get(nombre_estado, 0) + 1
        assert (len(suyos), contados, suyos[0].id, suyos[-1].id) == (
            cuantos,
            estados,
            primero,
            ultimo,
        )


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    """Un proyecto con las ocho fases cerradas."""
    raiz = proyecto(tmp_path / "ejemplo")
    estado = spec_state.new_state()
    for fase in range(1, 9):
        rellenar(raiz, fase)
        estado = spec_state.close(estado, fase, f"f{fase}")
    spec_state.write(raiz, estado)
    return raiz


def test_el_formato_anterior_sigue_valiendo_en_e15(raiz: Path) -> None:
    escribir(raiz, informe1([hallazgo1(1, "resuelto")], [hallazgo1(2)], ronda=2))
    assert validate_spec(raiz, 1).ok
    escribir(raiz, informe1([hallazgo1(1)], ronda=2))
    errores = [e for e in validate_spec(raiz, 1).errors if e.code == "E15"]
    assert [e.path for e in errores] == ["#bloqueantes"]


@pytest.mark.parametrize(
    ("nombre", "hito"), [("revision-hito-1.md", 1), ("revision-hito-2.md", 2)]
)
def test_una_validacion_nueva_aparta_el_informe_de_este_repo_sin_cambiarlo(
    tmp_path: Path, nombre: str, hito: int
) -> None:
    carpeta = tmp_path / "docs" / "specs"
    carpeta.mkdir(parents=True)
    original = (SPECS / nombre).read_bytes()
    (carpeta / nombre).write_bytes(original)
    iniciada = start_validation(tmp_path, hito, HOY)
    anterior = carpeta / f"revision-hito-{hito}-anterior.md"
    assert iniciada.set_aside == f"docs/specs/revision-hito-{hito}-anterior.md"
    assert anterior.read_bytes() == original  # los mismos bytes
    nuevo = (carpeta / nombre).read_text(encoding="utf-8")
    assert spec_report.is_format2(nuevo)
    permitidos = (*spec_review.documents(hito), f"docs/specs/{nombre}")
    leido, problemas = spec_report.parse(nuevo, permitidos)
    assert problemas == []
    assert (leido.validations, leido.in_progress, leido.findings) == (2, True, ())
    assert leido.next_number(2) == 1
    assert spec_report.finding_id(2, leido.next_number(2)) == "V2-R-01"
    primera = original.decode("utf-8").splitlines()[0]
    assert leido.title == primera.removeprefix("# ")


def test_el_informe_apartado_sigue_siendo_del_formato_anterior(raiz: Path) -> None:
    escribir(raiz, informe1([hallazgo1(1, "resuelto")], [hallazgo1(2)], ronda=2))
    antes = (raiz / INFORME).read_bytes()
    iniciada = start_validation(raiz, 1, HOY)
    assert (iniciada.validation, iniciada.set_aside) == (2, ANTERIOR)
    assert (raiz / ANTERIOR).read_bytes() == antes
    leido, problemas = spec_review.parse(
        antes.decode("utf-8"), (*spec_review.documents(1), INFORME), title=True
    )
    assert problemas == [] and leido.round == 2


def test_el_apartado_conserva_hasta_el_bom_y_los_finales_de_linea(raiz: Path) -> None:
    texto = informe1([hallazgo1(1, "resuelto")], ronda=2)
    original = b"\xef\xbb\xbf" + texto.replace("\n", "\r\n").encode("utf-8")
    (raiz / INFORME).write_bytes(original)
    start_validation(raiz, 1, HOY)
    assert (raiz / ANTERIOR).read_bytes() == original


def test_con_el_informe_nuevo_en_curso_e15_no_mira_el_apartado(raiz: Path) -> None:
    escribir(raiz, informe1([hallazgo1(1, "resuelto")], ronda=2))
    start_validation(raiz, 1, HOY)
    assert validate_spec(raiz, 1).ok
    assert [e for e in validate_spec(raiz, 1).errors if e.code == "E15"] == []


@pytest.mark.parametrize(
    ("informe", "fragmento"),
    [
        (informe1([hallazgo1(1)], ronda=2), "quedan hallazgos abiertos"),
        (informe1([], [], [], [hallazgo1(1)], ronda=2), "quedan hallazgos abiertos"),
        ("# Algo\n", "no cumple el formato"),
    ],
    ids=["bloqueante-abierto", "parada-abierta", "ilegible"],
)
def test_no_se_aparta_un_informe_que_no_se_puede_leer_o_con_algo_abierto(
    raiz: Path, informe: str, fragmento: str
) -> None:
    escribir(raiz, informe)
    antes = (raiz / INFORME).read_bytes()
    with pytest.raises(ReportError) as error:
        start_validation(raiz, 1, HOY)
    assert fragmento in str(error.value)
    assert (raiz / INFORME).read_bytes() == antes
    assert not (raiz / ANTERIOR).exists()


def test_no_se_pisa_un_apartado_que_ya_existe(raiz: Path) -> None:
    escribir(raiz, informe1([hallazgo1(1, "resuelto")], ronda=2))
    (raiz / ANTERIOR).write_text("el de una vez\n", encoding="utf-8")
    antes = (raiz / INFORME).read_bytes()
    with pytest.raises(
        ReportError, match="ya existe «docs/specs/revision-hito-1-anterior.md»"
    ):
        start_validation(raiz, 1, HOY)
    assert (raiz / INFORME).read_bytes() == antes
    assert (raiz / ANTERIOR).read_text(encoding="utf-8") == "el de una vez\n"


def test_si_no_se_puede_escribir_el_nuevo_el_antiguo_vuelve_a_su_sitio(
    raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    escribir(raiz, informe1([hallazgo1(1, "resuelto")], ronda=2))
    antes = (raiz / INFORME).read_bytes()
    real = os.replace
    llamadas: list[str] = []

    def falla_la_segunda(origen: str | Path, destino: str | Path) -> None:
        llamadas.append(Path(destino).name)
        if len(llamadas) == 2:
            raise OSError("disco lleno")
        real(origen, destino)

    monkeypatch.setattr(spec_report_files.os, "replace", falla_la_segunda)
    with pytest.raises(OSError, match="disco lleno"):
        start_validation(raiz, 1, HOY)
    assert (raiz / INFORME).read_bytes() == antes
    assert not (raiz / ANTERIOR).exists()
    assert not (raiz / "docs/specs/revision-hito-1.md.new").exists()


def test_empezar_retira_la_aprobacion_de_lo_no_publicado(raiz: Path) -> None:
    escribir(raiz, informe1([hallazgo1(1, "resuelto")], ronda=2))
    spec_state.write(raiz, spec_state.approve(spec_state.read(raiz), 1, HOY))
    assert spec_state.read(raiz).mark(1).approved
    assert start_validation(raiz, 1, HOY).withdrawn is True
    assert spec_state.read(raiz).mark(1) == spec_state.Mark()


def test_una_validacion_sin_informe_empieza_en_la_v1_y_pide_su_titulo(
    raiz: Path,
) -> None:
    with pytest.raises(ReportError, match="falta el título"):
        start_validation(raiz, 1, HOY)
    iniciada = start_validation(raiz, 1, HOY, TITULO)
    assert (iniciada.validation, iniciada.set_aside) == (1, None)
    leido, problemas = spec_report.parse(
        (raiz / INFORME).read_text(encoding="utf-8"),
        (*spec_review.documents(1), INFORME),
    )
    assert problemas == []
    assert (leido.title, leido.validations, leido.in_progress) == (TITULO, 1, True)


# ── Criterio 6: una validación nueva en el mismo fichero ────────────────────


def test_una_validacion_nueva_sigue_con_el_prefijo_siguiente_y_no_cambia_lo_anterior(
    raiz: Path,
) -> None:
    raro = hallazgo(1, 2, "sin-resolver", caso="B1").replace(
        "**Clase:** refuerza", "**Clase:**   refuerza"
    )
    anterior = informe2(
        hallazgo(1, 1, "resuelto", caso="B1"),
        raro,
        hallazgo(1, 3, "descartado"),
        resumen="Lo que dijo la validación 1.\n\n- Un dato.",
    )
    escribir2(raiz, anterior)
    iniciada = start_validation(raiz, 1, HOY)
    assert (iniciada.validation, iniciada.set_aside) == (2, None)
    nuevo = (raiz / INFORME).read_text(encoding="utf-8")
    # Cada hallazgo anterior, con sus líneas, y el resumen, tal cual estaban.
    for texto in (
        hallazgo(1, 1, "resuelto", caso="B1"),
        raro,
        hallazgo(1, 3, "descartado"),
        "Lo que dijo la validación 1.\n\n- Un dato.",
    ):
        assert texto in nuevo
    antes, _ = spec_report.parse(anterior, (*spec_review.documents(1), INFORME))
    despues, problemas = spec_report.parse(nuevo, (*spec_review.documents(1), INFORME))
    assert problemas == []
    assert despues.findings == antes.findings
    assert (despues.validations, despues.in_progress) == (2, True)
    assert despues.next_number(2) == 1
    assert despues.next_number(1) == 4  # los ids de antes no se reusan
    # Lo único que cambia del fichero es el contador y que la validación está en curso.
    vuelto = nuevo.replace(
        "**Validaciones:** 2. **En curso:** sí.",
        "**Validaciones:** 1. **En curso:** no.",
    )
    assert vuelto == anterior


def test_los_hallazgos_nuevos_siguen_en_el_mismo_fichero_con_su_prefijo(
    raiz: Path,
) -> None:
    escribir2(raiz, informe2(hallazgo(1, 1, "resuelto")))
    start_validation(raiz, 1, HOY)
    permitidos = (*spec_review.documents(1), INFORME)
    leido, _ = spec_report.parse(
        (raiz / INFORME).read_text(encoding="utf-8"), permitidos
    )
    nuevo = spec_report.Finding(
        validation=2,
        number=leido.next_number(2),
        document="docs/specs/hito-1.md",
        heading="Objetivo",
        kind="detalle",
        case="no",
        problem="Falta.",
        change="Añadirlo.",
        support="Regla 1.",
        depends_on=("V1-R-01",),
        decided_by="sin-decidir",
        state="abierto",
    )
    escrito = spec_report.render(
        spec_report.Report(
            leido.title, 2, True, leido.updated, leido.summary, (*leido.findings, nuevo)
        )
    )
    final, problemas = spec_report.parse(escrito, permitidos)
    assert problemas == []
    # En el orden del fichero: Resuelto va antes que Sin resolver.
    assert [f.id for f in final.findings] == ["V1-R-01", "V2-R-01"]
    assert hallazgo(1, 1, "resuelto") in escrito


def test_se_puede_empezar_una_tercera_validacion(raiz: Path) -> None:
    escribir2(raiz, informe2(hallazgo(1, 1, "resuelto"), validaciones=1))
    start_validation(raiz, 1, HOY)
    permitidos = (*spec_review.documents(1), INFORME)
    texto = (raiz / INFORME).read_text(encoding="utf-8")
    leido, _ = spec_report.parse(texto, permitidos)
    acabada = spec_report.Report(
        leido.title, 2, False, leido.updated, leido.summary, leido.findings
    )
    spec_report_files.write_text(raiz / INFORME, spec_report.render(acabada))
    assert start_validation(raiz, 1, HOY).validation == 3


@pytest.mark.parametrize(
    ("informe", "fragmento"),
    [
        (informe2(hallazgo(1, 1), en_curso="sí"), "sigue en curso"),
        (informe2(hallazgo(1, 1, "abierto")), "quedan hallazgos pendientes (V1-R-01)"),
        (
            informe2(hallazgo(1, 1, "de-pedro", clase="duda")),
            "quedan hallazgos pendientes (V1-R-01)",
        ),
        (informe2(hallazgo(1, 1, "aparcado")), "quedan hallazgos pendientes (V1-R-01)"),
        (
            informe2(hallazgo(1, 1, "resuelto")).replace("**Estado:** resuelto", "x"),
            "no cumple",
        ),
    ],
    ids=["en-curso", "abierto", "de-pedro", "aparcado", "ilegible"],
)
def test_no_se_empieza_otra_validacion_si_hay_algo_en_curso_o_pendiente(
    raiz: Path, informe: str, fragmento: str
) -> None:
    escribir2(raiz, informe)
    antes = (raiz / INFORME).read_bytes()
    with pytest.raises(ReportError) as error:
        start_validation(raiz, 1, HOY)
    assert fragmento in str(error.value)
    assert (raiz / INFORME).read_bytes() == antes


def test_con_bloqueantes_sin_resolver_si_se_puede_pedir_otra_validacion(
    raiz: Path,
) -> None:
    escribir2(raiz, informe2(hallazgo(1, 1, "sin-resolver", caso="B3")))
    assert start_validation(raiz, 1, HOY).validation == 2


# ── `spec revision` sigue siendo del formato anterior ───────────────────────


def test_spec_revision_no_sigue_las_rondas_de_un_informe_de_formato_2(
    raiz: Path,
) -> None:
    escribir2(raiz, informe2(hallazgo(1, 1, "resuelto")))
    with pytest.raises(ReviewRefused) as error:
        spec_review_rounds.prepare(raiz, 1)
    assert error.value.reason == "formato"
    assert "es del formato 2" in str(error.value)
