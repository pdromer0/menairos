"""Tests del formato del informe de /validar-spec y de E15 (T-18, 4.3 y 4.5).

Cada test parte de un proyecto con las ocho fases escritas y le pone un informe
sintético. Los casos parametrizados son literales.
"""

import json
from pathlib import Path

import pytest
from ayuda_revision import INFORME, escribir, hallazgo, informe, secciones
from ayuda_spec import proyecto, rellenar
from doble_github import FakeGitHub

from menairos import markdown, spec_review, spec_state, templates
from menairos.cli import main
from menairos.spec_publication import publish_spec
from menairos.spec_validation import validate_spec

PERMITIDOS = spec_review.documents(1)


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    """Un proyecto válido, con las ocho fases escritas y las siete primeras cerradas."""
    raiz = proyecto(tmp_path / "ejemplo")
    estado = spec_state.new_state()
    for fase in range(1, 9):
        rellenar(raiz, fase)
        if fase < 8:
            estado = spec_state.close(estado, fase, f"f{fase}")
    spec_state.write(raiz, estado)
    return raiz


def _e15(raiz: Path) -> list[tuple[str, str]]:
    return [
        (e.path, e.message) for e in validate_spec(raiz, 1).errors if e.code == "E15"
    ]


def _problemas(texto: str, *, titulo: bool = False) -> list[str]:
    return spec_review.parse(texto, PERMITIDOS, title=titulo)[1]


# ── El formato ──────────────────────────────────────────────────────────────


def test_un_informe_correcto_se_lee_entero() -> None:
    texto = informe(
        [hallazgo(1), hallazgo(2, "resuelto"), hallazgo(3, "descartado: ya está")],
        [hallazgo(4)],
        [hallazgo(5)],
    )
    leido, problemas = spec_review.parse(texto, PERMITIDOS, title=True)
    assert problemas == []
    assert leido.round == 1
    assert [(i.id, i.section, i.state) for i in leido.items] == [
        ("R-01", "Bloqueantes", "abierto"),
        ("R-02", "Bloqueantes", "resuelto"),
        ("R-03", "Bloqueantes", "descartado: ya está"),
        ("R-04", "Mejoras", "abierto"),
        ("R-05", "Preguntas para Pedro", "abierto"),
    ]
    assert leido.next_number == 6
    assert leido.items[0].document == "docs/specs/hito-1.md"
    assert leido.items[0].heading == "Objetivo"
    assert [i.id for i in spec_review.open_blockers(leido)] == ["R-01"]


def test_los_ids_siguen_tras_el_99() -> None:
    leido, problemas = spec_review.parse(
        secciones([hallazgo(99)]), PERMITIDOS, title=False
    )
    assert problemas == []
    assert spec_review.finding_id(leido.next_number) == "R-100"


@pytest.mark.parametrize(
    "texto",
    [
        informe([hallazgo(1)]).replace("\n", "\r\n"),
        "﻿" + informe([hallazgo(1)]),
        informe([hallazgo(1).replace("**Estado:** ", "**Estado:**  ") + "  "]),
        informe([hallazgo(1).replace("\n  ", " ")]),
        informe([hallazgo(1) + "\n  - una nota anidada"]).replace(
            "**Estado:** abierto\n  - una nota anidada",
            "**Estado:** abierto",
        ),
        informe([hallazgo(1), "", hallazgo(2)]),
        informe([hallazgo(1).replace("Algo no cuadra.", "El `<!--` no cuenta.")]),
    ],
    ids=[
        "crlf",
        "bom",
        "espacios-de-mas",
        "una-linea",
        "continuacion",
        "hueco",
        "comentario-citado",
    ],
)
def test_formas_que_valen(texto: str) -> None:
    leido, problemas = spec_review.parse(texto.removeprefix("﻿"), PERMITIDOS, title=True)
    assert problemas == []
    assert [i.state for i in leido.items][:1] == ["abierto"]


@pytest.mark.parametrize(
    ("contenido", "parte"),
    [
        (secciones([hallazgo(1), hallazgo(1)]), "R-01 está repetido"),
        (secciones([hallazgo(1)], [hallazgo(1)]), "R-01 está repetido"),
        (secciones([hallazgo(1, "cerrado")]), "no es un estado"),
        (secciones([hallazgo(1, "descartado")]), "no es un estado"),
        (secciones([hallazgo(1, "descartado: ")]), "no es un estado"),
        (secciones([hallazgo(1, "abierto, creo")]), "no es un estado"),
        (
            secciones([hallazgo(1, documento="README.md")]),
            "no es uno de los documentos",
        ),
        (secciones([hallazgo(1).replace("**R-01**", "**1**")]), "no empieza como"),
        (secciones([hallazgo(1).replace(" § Objetivo", "")]), "no empieza como"),
        (secciones([hallazgo(1).replace("Algo no cuadra.", "")]), "no dice qué pasa"),
        (
            secciones([hallazgo(1).replace("Decirlo igual en los dos sitios.", "")]),
            "no propone ningún cambio",
        ),
        (secciones([hallazgo(1).replace("**Cambio:**", "")]), "una vez cada uno"),
        (secciones([hallazgo(1) + " **Estado:** resuelto"]), "una vez cada uno"),
        (
            secciones([hallazgo(1).replace("\n  **Cambio", "\n\n  **Cambio")]),
            "sobra",
        ),
        (secciones([hallazgo(1), "Y además, texto suelto."]), "sobra"),
        (secciones([hallazgo(1), "### Otra cosa"]), "sobra"),
        (secciones([hallazgo(1), "```\ncódigo\n```"]), "sobra"),
        (secciones([hallazgo(1), "<!--\n" + hallazgo(2) + "\n-->"]), "sobra"),
        (secciones([hallazgo(1), "<!-- una nota -->"]), "sobra"),
        (secciones([hallazgo(1, "resuelto <!-- nota")]), "no es un estado"),
        (
            secciones([hallazgo(1, "resuelto <!-- nota") + "\n  sigue -->"]),
            "no es un estado",
        ),
        (secciones().replace("Ninguno.", "Ninguno.\n\n# Otro", 1), "sobra"),
        (secciones([hallazgo(1), "", "Ninguno."]), "solo va una vez"),
        (secciones().replace("## Mejoras\n\nNinguno.", "## Mejoras"), "está vacía"),
        (secciones().replace("## Mejoras", "## Otras"), "las secciones tienen que ser"),
        (secciones() + "\n## Mejoras\n\nNinguno.\n", "las secciones tienen que ser"),
        ("Aquí va el informe.\n\n" + secciones(), "sobra texto antes"),
        ("", "las secciones tienen que ser"),
    ],
)
def test_formas_que_no_valen(contenido: str, parte: str) -> None:
    problemas = _problemas(contenido)
    assert any(parte in p for p in problemas), problemas


def test_un_hallazgo_dentro_de_un_bloque_de_codigo_no_cuenta() -> None:
    texto = secciones([f"```\n{hallazgo(1)}\n```"])
    leido, problemas = spec_review.parse(texto, PERMITIDOS, title=False)
    assert leido.items == ()
    assert problemas


@pytest.mark.parametrize(
    ("donde", "texto"),
    [
        (
            "tras-un-titulo-suelto",
            secciones().replace("Ninguno.", f"Ninguno.\n\n# Otro\n\n{hallazgo(1)}", 1),
        ),
        (
            "antes-de-la-primera-seccion",
            informe().replace("## Bloqueantes", f"{hallazgo(1)}\n\n## Bloqueantes"),
        ),
        (
            "bajo-un-titulo-en-la-cabecera",
            informe().replace(
                "## Bloqueantes", f"# Más\n\n{hallazgo(1)}\n\n## Bloqueantes"
            ),
        ),
    ],
)
def test_ningun_hallazgo_queda_sin_mirar(raiz: Path, donde: str, texto: str) -> None:
    """Un bloqueante abierto fuera de su sitio no se puede saltar E15."""
    if not texto.startswith("# Revisión"):
        texto = informe().split("## Bloqueantes")[0] + texto
    escribir(raiz, texto)
    assert _e15(raiz), donde


@pytest.mark.parametrize(
    "texto",
    [
        informe().replace("# Revisión del hito 1 — Primer hito\n", ""),
        informe().replace(", ronda 1", ""),
        informe(ronda=3),
        informe().replace("> **Estado:**", "> Estado:"),
        informe().replace("## Bloqueantes", "Una nota.\n\n## Bloqueantes"),
    ],
    ids=["sin-titulo", "sin-ronda", "ronda-3", "sin-estado", "texto-de-mas"],
)
def test_el_fichero_necesita_titulo_y_ronda(texto: str) -> None:
    assert _problemas(texto, titulo=True)


def test_la_plantilla_tiene_las_secciones_y_la_cabecera_del_informe() -> None:
    texto = templates.read("revision-hito-N.md")
    for nombre in spec_review.SECTIONS:
        assert f"\n## {nombre}\n" in texto
    assert "{{fecha}}, ronda 1." in texto
    assert "**Estado:** abierto" in texto


def test_el_revisor_recibe_solo_los_documentos_de_4_3() -> None:
    assert spec_review.documents(2) == (
        "docs/producto.md",
        "docs/diseno.md",
        "docs/hitos.md",
        "docs/specs/hito-2.md",
        "docs/specs/hito-2.tareas.yaml",
        "docs/abiertas.md",
    )


# ── E15 ─────────────────────────────────────────────────────────────────────


def test_sin_informe_no_hay_e15(raiz: Path) -> None:
    assert validate_spec(raiz, 1).ok


def test_e15_uno_por_cada_bloqueante_y_parada_abiertos_y_solo_por_ellos(
    raiz: Path,
) -> None:
    escribir(
        raiz,
        informe(
            [hallazgo(1), hallazgo(2, "resuelto"), hallazgo(3, "descartado: no")],
            [hallazgo(4)],
            [hallazgo(5)],
            [hallazgo(6), hallazgo(7, "resuelto"), hallazgo(8, "descartado: no")],
        ),
    )
    e15 = _e15(raiz)
    assert [(ancla, "R-01" in m, "R-06" in m) for ancla, m in e15] == [
        ("#bloqueantes", True, False),
        (f"#{markdown.github_slug(spec_review.STOPS)}", False, True),
    ]


def test_e15_por_una_parada_abierta_sin_ningun_bloqueante(raiz: Path) -> None:
    escribir(raiz, informe([], [], [], [hallazgo(1)]))
    ((_, mensaje),) = _e15(raiz)
    assert "parada R-01" in mensaje and "Decisiones de Pedro" in mensaje


@pytest.mark.parametrize("estado", ["resuelto", "descartado: no pasará"])
def test_una_parada_resuelta_o_descartada_no_bloquea(raiz: Path, estado: str) -> None:
    escribir(raiz, informe([], [], [], [hallazgo(1, estado)]))
    assert validate_spec(raiz, 1).ok


@pytest.mark.parametrize("estado", ["Abierto", "descartado"])
def test_e15_si_el_estado_de_una_parada_no_se_entiende(raiz: Path, estado: str) -> None:
    escribir(raiz, informe([], [], [], [hallazgo(1, estado)]))
    assert ["no se puede comprobar" in m for _, m in _e15(raiz)] == [True]


def test_e15_con_dos_abiertos_da_dos(raiz: Path) -> None:
    escribir(raiz, informe([hallazgo(1), hallazgo(2)]))
    assert len(_e15(raiz)) == 2


def test_sin_bloqueantes_abiertos_valida(raiz: Path) -> None:
    escribir(raiz, informe([hallazgo(1, "resuelto")], [hallazgo(2)], [hallazgo(3)]))
    assert validate_spec(raiz, 1).ok


@pytest.mark.parametrize(
    "datos",
    [
        b"",
        b"# Informe\n",
        "# Revisión ñ\n".encode("latin-1"),
        informe([hallazgo(1, "Abierto")]).encode(),
        informe([hallazgo(1).replace("**R-01**", "R-01")]).encode(),
    ],
    ids=["vacio", "sin-secciones", "latin-1", "estado-mal", "hallazgo-mal"],
)
def test_e15_si_el_informe_no_se_puede_leer_entero(raiz: Path, datos: bytes) -> None:
    (raiz / INFORME).write_bytes(datos)
    e15 = _e15(raiz)
    assert e15
    assert all("no se puede comprobar" in mensaje for _, mensaje in e15)


def test_e15_si_el_informe_es_una_carpeta(raiz: Path) -> None:
    (raiz / INFORME).mkdir()
    assert _e15(raiz)


def test_el_informe_de_otro_hito_no_cuenta(raiz: Path) -> None:
    ruta = raiz / "docs/specs/revision-hito-2.md"
    ruta.write_text(informe([hallazgo(1)]), encoding="utf-8")
    assert validate_spec(raiz, 1).ok


def test_e15_sale_en_la_orden(raiz: Path, capsys: pytest.CaptureFixture[str]) -> None:
    escribir(raiz, informe([hallazgo(1)]))
    assert main(["spec", "validar", "--raiz", str(raiz), "--json"]) == 1
    salida = json.loads(capsys.readouterr().out)
    assert [(e["codigo"], e["fichero"]) for e in salida["errores"]] == [
        ("E15", INFORME)
    ]


@pytest.mark.parametrize("seco", [True, False])
@pytest.mark.parametrize(
    "texto",
    [informe([hallazgo(1)]), informe([], [], [], [hallazgo(1)])],
    ids=["bloqueante", "parada"],
)
def test_e15_impide_publicar_sin_llamar_a_github(
    raiz: Path, doble_github: FakeGitHub, texto: str, seco: bool
) -> None:
    escribir(raiz, texto)
    resultado = publish_spec(raiz, 1, dry_run=seco)
    assert [e["codigo"] for e in resultado.errors] == ["E15"]
    assert doble_github.calls == []


def test_la_fase_8_se_cierra_con_bloqueantes_abiertos(raiz: Path) -> None:
    """Tras la segunda ronda se vuelve a /crear-spec, que tiene que poder cerrar."""
    escribir(raiz, informe([hallazgo(1)], ronda=2))
    assert (
        main(["spec", "fase", "cerrar", "8", "--resumen", "x", "--raiz", str(raiz)])
        == 0
    )
    assert spec_state.read(raiz).current == spec_state.DONE


def test_la_fase_8_sigue_sin_cerrarse_con_otros_errores(raiz: Path) -> None:
    (raiz / "docs/abiertas.md").write_text("### ¿Algo?\n", encoding="utf-8")
    assert (
        main(["spec", "fase", "cerrar", "8", "--resumen", "x", "--raiz", str(raiz)])
        == 1
    )
