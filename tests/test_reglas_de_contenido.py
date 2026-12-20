"""Tests de las reglas de contenido de la especificación (T-04, hito 2).

Las cinco reglas tienen que decir lo mismo para quien redacta (`/crear-spec`), para
quien revisa (el agente `revisor-spec` de Claude y el prompt que lleva Codex) y,
desde T-06, para quien arregla (el agente `solucionador-spec`);
el encargo del revisor pide el caso de cada bloqueante; y las plantillas de un
proyecto nuevo explican dónde va cada cosa y cómo es una tabla de estados.
"""

import re
from pathlib import Path

import pytest
from ayuda_revision import hallazgo, secciones
from ayuda_spec import proyecto, rellenar
from doble_codex import DobleCodex, instalar

from menairos import markdown, spec_review, spec_review_rounds
from menairos.cli import main

RAIZ = Path(__file__).resolve().parents[1]
REGLAS_CREAR_SPEC = RAIZ / "plugin" / "skills" / "crear-spec" / "reglas.md"
SKILL_CREAR_SPEC = REGLAS_CREAR_SPEC.with_name("SKILL.md")
AGENTE = RAIZ / "plugin" / "agents" / "revisor-spec.md"
SOLUCIONADOR = RAIZ / "plugin" / "agents" / "solucionador-spec.md"
PROMPT_CLI = RAIZ / "src" / "menairos" / "plantillas" / "revisor" / "revisor-spec.md"
PLANTILLAS = RAIZ / "src" / "menairos" / "plantillas" / "docs"

TITULOS = (
    "**Nivel de detalle.**",
    "**Bloqueante, solo en cuatro casos:**",
    "**Mejoras:**",
    "**Tabla de estados**",
    "**Tarea «grande»:**",
)
SITIOS = {
    "reglas de /crear-spec": REGLAS_CREAR_SPEC,
    "agente revisor-spec (Claude)": AGENTE,
    "prompt de la CLI (Codex)": PROMPT_CLI,
    "agente solucionador-spec (quien arregla, T-06)": SOLUCIONADOR,
}


def _normalizado(texto: str) -> str:
    return " ".join(texto.split())


def _reglas(texto: str) -> list[str]:
    """Las cinco reglas numeradas de «## Reglas de contenido», sin saltos de línea."""
    seccion = texto.split("\n## Reglas de contenido\n", 1)[1]
    seccion = re.split(r"\n#{1,2} ", seccion, maxsplit=1)[0]
    reglas = re.findall(r"^[1-9]\. .*(?:\n {3}\S.*)*", seccion, flags=re.MULTILINE)
    return [_normalizado(regla) for regla in reglas]


# ── Las cinco reglas dicen lo mismo en todos los sitios ─────────────────────


@pytest.mark.parametrize("sitio", SITIOS)
def test_cada_sitio_tiene_las_cinco_reglas_en_orden(sitio: str) -> None:
    reglas = _reglas(SITIOS[sitio].read_text(encoding="utf-8"))
    assert len(reglas) == 5
    for numero, (regla, titulo) in enumerate(zip(reglas, TITULOS, strict=True), 1):
        assert regla.startswith(f"{numero}. {titulo}")


def test_el_texto_de_las_reglas_es_el_mismo_en_todos_los_sitios() -> None:
    reglas = {
        sitio: _reglas(ruta.read_text(encoding="utf-8"))
        for sitio, ruta in SITIOS.items()
    }
    de_referencia = reglas["reglas de /crear-spec"]
    for sitio, texto in reglas.items():
        assert texto == de_referencia, sitio


def test_las_reglas_dicen_lo_que_pide_la_especificacion() -> None:
    texto = " ".join(_reglas(REGLAS_CREAR_SPEC.read_text(encoding="utf-8")))
    for parte in (
        "la especificación dice qué debe pasar; el cómo lo decide quien implementa",
        "B1, con lo escrito no se puede hacer bien",
        "B2, saldría otro producto",
        "B3, se pierden datos o se abre un riesgo de seguridad",
        "B4, un criterio es imposible o contradictorio",
        "cinco aceptadas por vuelta como mucho",
        "estado × evento → qué pasa y a qué estado va, sin celdas vacías",
        "más de 8 criterios o más de una pieza con estados nueva",
        "Si el revisor la marca dos vueltas seguidas, se parte",
    ):
        assert parte.lower() in texto.lower(), parte


def test_crear_spec_manda_leer_las_reglas_antes_de_redactar() -> None:
    texto = _normalizado(SKILL_CREAR_SPEC.read_text(encoding="utf-8"))
    assert "lee `${CLAUDE_PLUGIN_ROOT}/skills/crear-spec/reglas.md`" in texto
    seccion = texto.split("## Siempre", 1)[1].split("## Empezar o reanudar", 1)[0]
    assert "**Reglas de contenido.** Antes de redactar nada" in seccion


# ── El encargo del revisor, para Claude y para Codex ────────────────────────


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    raiz = proyecto(tmp_path / "mi ejemplo")
    for fase in range(1, 9):
        rellenar(raiz, fase)
    return raiz


def test_lo_que_recibe_codex_lleva_las_reglas_y_pide_el_caso_del_bloqueante(
    raiz: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    doble: DobleCodex = instalar(tmp_path / "bin", monkeypatch)
    doble.guion({"informe": secciones([hallazgo(1)], [hallazgo(2)])})
    assert main(["spec", "revision", "codex", "--raiz", str(raiz)]) == 0
    entrada = doble.revisiones()[0]["entrada"]
    assert _reglas(entrada) == _reglas(REGLAS_CREAR_SPEC.read_text("utf-8"))
    assert "`(B1)`, `(B2)`, `(B3)` o `(B4)`" in entrada


def test_el_prompt_pide_b1_a_b4_en_cada_bloqueante_y_manda_lo_demas_a_mejoras() -> None:
    texto = _normalizado(spec_review_rounds.prompt())
    assert (
        "**Cada bloqueante dice su caso:** su texto empieza por `(B1)`, `(B2)`, "
        "`(B3)` o `(B4)`, justo después de la raya"
    ) in texto
    assert (
        "Lo que no encaja en ninguno de los cuatro casos no es un bloqueante: va a "
        "«Mejoras»"
    ) in texto
    assert "Bloqueantes** es solo lo que cae en B1, B2, B3 o B4" in texto
    assert "haría implementar mal" not in texto


def test_el_prompt_pide_no_exigir_el_como_ni_dejar_tablas_sin_hacer() -> None:
    texto = _normalizado(spec_review_rounds.prompt())
    assert "ni nombres internos, ni métodos auxiliares" in texto
    assert "escribe solo las que cumplan la regla 3" in texto
    assert "Una tabla que falta es B1 si sin ella no se puede hacer bien" in texto
    assert "**Tablas de estados:** todo lo que tenga dos estados o más" in texto
    assert (
        "Tarea «grande»:** si alguna lo es, dilo en un hallazgo de «Mejoras»" in texto
    )


@pytest.mark.parametrize("ruta", [AGENTE, PROMPT_CLI], ids=["claude", "codex"])
def test_el_revisor_sabe_que_una_revision_de_cambios_no_lista_documentos(
    ruta: Path,
) -> None:
    """T-07: el encargo de una vuelta de cambios no lista documentos, y una tarea
    grande se cita por su propio id, no por uno fijo."""
    texto = _normalizado(ruta.read_text(encoding="utf-8"))
    assert "la ronda o la vuelta" in texto
    assert "una revisión de cambios no los lista" in texto
    assert "§ T-02 (su tarea)" not in texto
    assert "con el id de esa tarea tras «§»" in texto


def test_un_informe_con_el_caso_del_bloqueante_se_guarda_y_se_lee(
    raiz: Path, tmp_path: Path
) -> None:
    con_caso = hallazgo(1).replace(" — ", " — (B1) ", 1)
    assert "(B1)" in con_caso
    fichero = tmp_path / "devuelto.md"
    fichero.write_text(secciones([con_caso]), encoding="utf-8")
    orden = ["spec", "revision", "guardar", "--de", str(fichero), "--raiz", str(raiz)]
    assert main(orden) == 0
    leido, problemas = spec_review.read_report(raiz, 1)
    assert problemas == []
    assert leido.of(spec_review.BLOCKERS)[0].id == "R-01"


# ── Las plantillas de un proyecto nuevo ─────────────────────────────────────


@pytest.mark.parametrize("nombre", ["diseno.md", "hito-N.md"])
def test_las_plantillas_explican_donde_va_cada_cosa(nombre: str) -> None:
    texto = _normalizado((PLANTILLAS / nombre).read_text(encoding="utf-8"))
    assert "los nombres internos no van en ningún documento" in texto
    assert "producto.md" in texto
    assert "lo comprobable, en los criterios de cada tarea" in texto


@pytest.mark.parametrize("nombre", ["diseno.md", "hito-N.md"])
def test_las_plantillas_explican_como_es_una_tabla_de_estados(nombre: str) -> None:
    texto = (PLANTILLAS / nombre).read_text(encoding="utf-8")
    assert "Tabla de estados: para todo lo que tenga dos estados o más" in texto
    tabla = [linea for linea in texto.splitlines() if linea.startswith("| ")]
    assert tabla[0].startswith("| Estado |")
    assert len(tabla) == 5  # cabecera, separador y tres estados
    celdas = [c.strip() for linea in tabla for c in linea.strip("|").split("|")]
    assert all(celdas)
    assert len({len(linea.strip("|").split("|")) for linea in tabla}) == 1


def test_el_ejemplo_de_tabla_no_se_lee_como_una_tabla_real() -> None:
    """Va en un bloque de código dentro del comentario: no cuenta como contenido."""
    for nombre in ("diseno.md", "hito-N.md"):
        texto = (PLANTILLAS / nombre).read_text(encoding="utf-8")
        antes, _ = texto.split("| Estado |", 1)
        assert antes.rstrip().endswith("```text"), nombre
        # Para el parser del repo, la tabla del ejemplo es código, no una tabla.
        lineas = markdown.parse(texto).lines
        filas = [linea for linea in lineas if linea.text.startswith("| ")]
        assert filas
        assert all(linea.in_code for linea in filas), nombre


@pytest.mark.parametrize("nombre", ["diseno.md", "hito-N.md", "producto.md"])
def test_los_comentarios_de_las_plantillas_no_abren_encabezados(nombre: str) -> None:
    texto = (PLANTILLAS / nombre).read_text(encoding="utf-8")
    documento = markdown.parse(texto)
    asi = [h.text for h in documento.headings if h.level >= 2]
    sin_comentarios = re.sub(r"<!--.*?-->", "", texto, flags=re.DOTALL)
    esperados = re.findall(r"^#{2,} (.+)$", sin_comentarios, flags=re.MULTILINE)
    assert asi == esperados


def test_un_proyecto_de_spec_nuevo_recibe_las_plantillas_con_las_explicaciones(
    tmp_path: Path, doble_sistema: object
) -> None:
    carpeta = tmp_path / "proyectos"
    carpeta.mkdir()
    assert main(["spec", "nuevo", "mi-app", "--en", str(carpeta)]) == 0
    raiz = carpeta / "mi-app" / "docs"
    diseno = _normalizado((raiz / "diseno.md").read_text(encoding="utf-8"))
    hito = _normalizado((raiz / "specs" / "hito-1.md").read_text(encoding="utf-8"))
    for texto in (diseno, hito):
        assert "Tabla de estados: para todo lo que tenga dos estados o más" in texto
        assert "| Estado | Se envía | Se cancela |" in texto
        assert "los nombres internos no van en ningún documento" in texto
    assert "contratos entre piezas y las invariantes" in diseno
    assert "lo que comparten varias tareas del hito" in hito
