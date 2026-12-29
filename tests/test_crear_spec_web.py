"""Tests del texto de /crear-spec para proyectos web (T-18).

Comprueban su contrato: que la skill lea `web.md` solo con una plantilla web en el
stack, qué pide y en qué documento va cada cosa, que la fase 4 parta del framework de
la plantilla y pida un ADR para apartarse, que las tablas de estados del ejemplo pasen
`menairos spec validar` y que el encargo del revisor pida los estados de cada página
y un mismo contrato. No comprueban que el modelo lo siga: eso es la prueba real
(anexo de T-18).
"""

import re
from pathlib import Path

import pytest
from ayuda_revision import hallazgo, secciones
from ayuda_spec import proyecto, rellenar
from doble_codex import DobleCodex, instalar

from menairos import (
    markdown,
    spec_metrics,
    spec_review_rounds,
    spec_state,
    spec_tables,
    stacks,
)
from menairos.cli import main
from menairos.spec_validation import validate_spec

RAIZ = Path(__file__).resolve().parents[1]
CARPETA = RAIZ / "plugin" / "skills" / "crear-spec"
SKILL = CARPETA / "SKILL.md"
WEB = CARPETA / "web.md"
ADR = RAIZ / "docs" / "decisiones" / "0036-plantilla-typescript-node.md"
PLANTILLAS = RAIZ / "src" / "menairos" / "plantillas" / "docs"
AGENTE = RAIZ / "plugin" / "agents" / "revisor-spec.md"
PROMPT_CLI = RAIZ / "src" / "menairos" / "plantillas" / "revisor" / "revisor-spec.md"

PUNTERO = "`${CLAUDE_PLUGIN_ROOT}/skills/crear-spec/web.md`"
FRAMEWORK = "React 19 con React Router 8 en modo SPA"
ESTADOS = ("Vacía", "Cargando", "Con datos", "Con error")


def _una_linea(texto: str) -> str:
    return re.sub(r"\s+", " ", texto)


def _web() -> str:
    return WEB.read_text(encoding="utf-8")


def _seccion(texto: str, nombre: str) -> str:
    resto = texto.split(f"## {nombre}\n", 1)[1]
    return re.split(r"^## ", resto, flags=re.MULTILINE)[0]


def _tablas(texto: str) -> list[list[list[str]]]:
    """Las tablas de un texto, cada una con sus filas y las celdas sin espacios."""
    tablas: list[list[list[str]]] = []
    actual: list[list[str]] = []
    for linea in [*texto.splitlines(), ""]:
        if linea.startswith("|"):
            celdas = [c.strip() for c in linea.strip().strip("|").split("|")]
            if not set("".join(celdas)) <= set("-: "):
                actual.append(celdas)
        elif actual:
            tablas.append(actual)
            actual = []
    return tablas


def _tablas_de_estados() -> list[str]:
    """Las tablas de estados de web.md, tal como están escritas."""
    bloques = re.findall(r"(?:^\|.*\n)+", _web(), flags=re.MULTILINE)
    return [b for b in bloques if b.startswith("| Estado |")]


# ── Cuándo la skill lee web.md ──────────────────────────────────────────────


def test_la_skill_manda_leer_web_solo_con_typescript_node_en_el_stack() -> None:
    texto = _una_linea(SKILL.read_text(encoding="utf-8"))
    siempre = texto.split("## Siempre", 1)[1].split("## Empezar o reanudar", 1)[0]
    assert "**Web.** Con `typescript-node` en el stack" in siempre
    assert f"Con `typescript-node` en el stack, lee {PUNTERO}." in siempre
    assert WEB.is_file()


def test_typescript_node_es_la_unica_plantilla_web_de_esta_version() -> None:
    """Web = la plantilla instala navegadores para `test:e2e`: solo esa."""
    con_navegador = {
        nombre
        for nombre in stacks.available()
        if (instalacion := stacks.load(nombre).install) and instalacion.browsers
    }
    assert con_navegador == {"typescript-node"}
    assert "`typescript-node`, la única plantilla web de esta versión" in _una_linea(
        _web()
    )


def test_sin_web_no_se_pregunta_ni_se_escribe_nada_de_esto() -> None:
    web = _una_linea(_web())
    assert "**Sin web no preguntas ni escribes nada de esto**" in web
    assert "y este fichero no se lee" in web
    assert "`stack.plantillas` de `menairos.toml` lleva `typescript-node`" in web


@pytest.mark.parametrize("nombre", ["SKILL.md", "bloques.md", "reglas.md"])
def test_lo_web_no_esta_en_los_textos_que_se_leen_siempre(nombre: str) -> None:
    """Sin web, los textos comunes no piden pantallas, API ni framework."""
    texto = (CARPETA / nombre).read_text(encoding="utf-8")
    for pedido in (r"\bpantallas\b", r"contrato de la API", r"\bReact\b", r"\bVite\b"):
        assert not re.search(pedido, texto), (nombre, pedido)


def test_con_siguiente_el_stack_es_el_de_menairos_toml() -> None:
    cuando = _una_linea(_seccion(_web(), "Cuándo hay web"))
    assert "Con `--siguiente` es lo único que cuenta" in cuando
    assert "no hay borrador de la fase 4" in cuando


def test_las_viñetas_de_la_skill_no_se_pegan_unas_a_otras() -> None:
    """Un recorte de texto no puede unir dos viñetas en una línea."""
    for linea in SKILL.read_text(encoding="utf-8").splitlines():
        assert not re.search(r"[.:;)]- \*\*", linea), linea
    siempre = SKILL.read_text(encoding="utf-8").split("## Siempre", 1)[1]
    assert "\n- **En bloques.**" in siempre
    assert "Si responde corto, pregunta lo que falte y sigue." in siempre


def test_si_el_stack_cambia_a_uno_sin_web_se_borra_lo_web_del_borrador() -> None:
    cuando = _una_linea(_seccion(_web(), "Cuándo hay web"))
    assert "el borrador de la fase 4" in cuando
    assert "Si su respuesta la quita, borra del borrador todo lo de aquí" in cuando
    assert "antes de cerrar ninguna fase" in cuando


# ── Qué pide y en qué documento va ──────────────────────────────────────────


def _filas_de_lo_que_se_pide() -> dict[str, list[str]]:
    tabla = _tablas(_seccion(_web(), "Qué se pide y dónde va"))[0]
    assert tabla[0] == ["Qué", "Fase y bloque", "Quién decide", "Documento"]
    return {fila[0]: fila for fila in tabla[1:]}


def test_pide_pantallas_flujos_contrato_aspecto_y_estados_por_pagina() -> None:
    filas = _filas_de_lo_que_se_pide()
    assert len(filas) == 5
    claves = list(filas)
    for parte in (
        "El framework",
        "El contrato de la API entre front y back",
        "El aspecto",
        "Las pantallas y los flujos",
        "La tabla de estados de cada página con formulario o carga de datos",
    ):
        assert any(clave.startswith(parte) for clave in claves), parte


def test_dice_en_que_documento_va_cada_cosa() -> None:
    filas = {
        clave.split(":")[0]: fila for clave, fila in _filas_de_lo_que_se_pide().items()
    }
    assert "`diseno.md` §Stack" in filas["El framework"][3]
    assert (
        "`diseno.md` §Componentes"
        in filas["El contrato de la API entre front y back"][3]
    )
    assert "`diseno.md` §Componentes" in filas["El aspecto"][3]
    assert "`hito-N.md`" in filas["Las pantallas y los flujos"][3]
    estados = next(f for c, f in filas.items() if c.startswith("La tabla de estados"))
    assert "`hito-N.md`" in estados[3]


def test_cada_documento_nombrado_tiene_la_seccion_donde_se_escribe() -> None:
    """Los sitios de la tabla existen en las plantillas de un proyecto nuevo."""
    diseno = markdown.parse((PLANTILLAS / "diseno.md").read_text(encoding="utf-8"))
    titulos = {h.text for h in diseno.headings if h.level == 2}
    assert {"Stack", "Componentes"} <= titulos
    hito = markdown.parse((PLANTILLAS / "hito-N.md").read_text(encoding="utf-8"))
    assert "Bloque de trabajo" in {h.text for h in hito.headings if h.level == 2}


def test_cada_cosa_va_en_el_bloque_y_la_fase_que_le_toca() -> None:
    fases = {
        clave.split(":")[0]: fila[1]
        for clave, fila in _filas_de_lo_que_se_pide().items()
    }
    assert fases["El framework"] == "4, técnico A"
    assert fases["El contrato de la API entre front y back"] == "5, técnico A"
    assert fases["El aspecto"] == "5, técnico A"
    assert fases["Las pantallas y los flujos"] == "8, técnico B"


def test_nada_de_esto_se_da_por_decidido_si_pedro_no_contesta() -> None:
    web = _una_linea(_web())
    assert "Nada de esto se da por decidido porque Pedro no conteste" in web
    assert "a la lista de su bloque (`bloques.md`)" in web


def test_el_tiempo_de_lo_web_cuenta_en_el_bloque_de_cada_fase() -> None:
    """T-11 mide cuatro bloques: lo web no abre otro, va en los mismos tramos."""
    web = _una_linea(_web())
    assert (
        "su tiempo cuenta en ese bloque con las mismas órdenes `menairos spec tiempo`"
        in web
    )
    assert "no hay un bloque web" in web
    assert {"producto", "tecnico-a", "tecnico-b", "reabiertas"} == set(
        spec_metrics.BLOCKS
    )


def test_con_siguiente_solo_se_pide_en_la_fase_8() -> None:
    web = _una_linea(_web())
    assert (
        "Con `--siguiente` solo hay fase 8: pantallas, flujos y estados del hito" in web
    )


def test_el_contrato_se_escribe_una_vez_y_los_dos_lados_lo_citan() -> None:
    contrato = _una_linea(_seccion(_web(), "El contrato y el aspecto (fase 5)"))
    assert "**El contrato**, una sola vez" in contrato
    assert "lo citan, no lo repiten con otras palabras" in contrato
    assert "los dos lados usan el mismo" in contrato


# ── La fase 4 parte del framework de la plantilla ───────────────────────────


def test_un_hito_que_anade_la_web_pregunta_como_en_un_proyecto_nuevo() -> None:
    web = _una_linea(
        _seccion(_web(), "Un hito que añade la web a un proyecto que ya existe")
    )
    assert "no lleva `typescript-node`" in web
    assert "reabrir la fase 4 junto con la 5, a la vez" in web
    assert "Solo con el OK de Pedro" in web
    assert "**como en un proyecto nuevo**, y no solo la fase 8" in web
    for pregunta in (
        "el framework (fase 4",
        "el contrato y el aspecto (fase 5)",
        "las pantallas",
    ):
        assert pregunta in web, pregunta
    # Y el aviso de arriba y el de la cabecera lo enlazan.
    assert "mira «Un hito que añade la web a un proyecto que ya existe»" in _una_linea(
        _seccion(_web(), "Cuándo hay web")
    )
    assert "cuando el hito añade la web a un proyecto que no la tiene" in _una_linea(
        _web()
    )


def test_la_fase_4_parte_del_framework_que_recomienda_la_plantilla() -> None:
    web = _una_linea(_seccion(_web(), "El framework (fase 4)"))
    assert f"**Parte del que recomienda la plantilla:** {FRAMEWORK}" in web
    assert "Va primero" in web
    assert "consultan en internet como manda la fase 4" in web


def test_el_framework_recomendado_es_el_del_adr_de_la_plantilla() -> None:
    adr = _una_linea(ADR.read_text(encoding="utf-8"))
    assert f"Framework recomendado | **{FRAMEWORK}**" in adr
    assert "- **Tipo:** stack" in adr


def test_apartarse_del_framework_pide_un_adr_con_su_motivo() -> None:
    web = _una_linea(_seccion(_web(), "El framework (fase 4)"))
    assert "**Apartarse de él pide un ADR con su motivo:**" in web
    assert "un ADR de tipo `stack` propio" in web
    assert "el recomendado en Alternativas" in web
    assert "en Contexto, por qué Pedro se aparta" in web
    assert "Sin motivo, no se escribe: se le pregunta" in web


def test_el_framework_lo_instala_una_persona() -> None:
    web = _una_linea(_seccion(_web(), "El framework (fase 4)"))
    assert "la sesión automática no instala" in web
    assert "La tarea que lo añade lleva `modo: manual`" in web
    # Sin tarea manual si sus dependencias entran en el PR que prepara el entorno.
    assert "salvo que sus dependencias entren en el PR que prepara el entorno" in web


# ── Las tablas de estados que propone ───────────────────────────────────────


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


def _errores_e17(raiz: Path) -> list[str]:
    return [e.message for e in validate_spec(raiz, 1).errors if e.code == "E17"]


def _con_pagina(raiz: Path, tabla: str) -> None:
    hito = raiz / "docs" / "specs" / "hito-1.md"
    hito.write_text(
        hito.read_text(encoding="utf-8") + "\n### Lista de pedidos\n\n" + tabla,
        encoding="utf-8",
    )


def test_el_ejemplo_trae_una_tabla_de_estados_con_los_cuatro_minimos() -> None:
    tablas = _tablas_de_estados()
    assert len(tablas) == 1
    (tabla,) = _tablas(tablas[0])
    assert [fila[0] for fila in tabla[1:]] == list(ESTADOS)
    assert tabla[0][0] == "Estado"


def test_ninguna_celda_del_ejemplo_esta_vacia_ni_es_un_guion() -> None:
    (tabla,) = _tablas(_tablas_de_estados()[0])
    assert all(len(fila) == len(tabla[0]) for fila in tabla)
    assert all(celda not in {"", "-", "–", "—"} for fila in tabla for celda in fila)
    for fila in tabla[1:]:
        for celda in fila[1:]:
            assert re.search(r"(pasa a|sigue en) ", celda), celda
    assert spec_tables.empty_cells(markdown.parse(_tablas_de_estados()[0])) == []


def test_las_tablas_del_ejemplo_pasan_spec_validar_en_un_proyecto(raiz: Path) -> None:
    assert not validate_spec(raiz, 1).errors
    for tabla in _tablas_de_estados():
        _con_pagina(raiz, tabla)
    assert _errores_e17(raiz) == []
    assert not validate_spec(raiz, 1).errors


def test_la_cli_valida_el_proyecto_con_la_tabla_del_ejemplo(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _con_pagina(raiz, _tablas_de_estados()[0])
    assert main(["spec", "validar", "--raiz", str(raiz)]) == 0
    assert "E17" not in capsys.readouterr().out


def test_una_celda_vacia_del_ejemplo_si_da_e17(raiz: Path) -> None:
    """Versión incorrecta: la misma tabla con una celda vacía no pasa."""
    tabla = _tablas_de_estados()[0]
    rota = tabla.replace("| Se ignora; sigue en Vacía |", "| |", 1)
    assert rota != tabla
    _con_pagina(raiz, rota)
    mensajes = _errores_e17(raiz)
    assert len(mensajes) == 1
    assert "Vacía" in mensajes[0]


def test_la_tabla_dice_como_es_y_que_una_pagina_sin_ella_no_esta_especificada() -> None:
    paginas = _una_linea(_seccion(_web(), "Las páginas (fase 8)"))
    assert "con al menos **Vacía, Cargando, Con datos y Con error**" in paginas
    assert "La primera cabecera es «Estado» y ninguna celda queda vacía" in paginas
    assert (
        "Una página con formulario o carga de datos sin su tabla no está especificada"
        in paginas
    )


# ── El encargo del revisor ──────────────────────────────────────────────────

PUNTO = (
    "9. **Web (solo si la especificación tiene un front):** cada página con "
    "formulario o carga de datos tiene su tabla de estados (al menos Vacía, Cargando, "
    "Con datos y Con error), y el front y el back usan el mismo contrato de la API: "
    "está escrito una vez en `diseno.md` y las tareas de los dos lados lo citan sin "
    "cambiarlo."
)


def _punto_9(texto: str) -> str:
    qué_revisas = texto.split("\n## Qué revisas\n", 1)[1]
    qué_revisas = re.split(r"\n## ", qué_revisas, maxsplit=1)[0]
    return _una_linea(qué_revisas.split("\n9. ", 1)[1].split("\n\n", 1)[0])


@pytest.mark.parametrize("ruta", [AGENTE, PROMPT_CLI], ids=["claude", "codex"])
def test_el_revisor_comprueba_estados_por_pagina_y_el_mismo_contrato(
    ruta: Path,
) -> None:
    texto = ruta.read_text(encoding="utf-8")
    assert _una_linea(PUNTO) in _una_linea(texto)
    assert re.findall(r"^[1-9]\. \*\*", texto, flags=re.MULTILINE)[-1].startswith("9. ")


def test_los_dos_revisores_piden_lo_mismo_de_la_web() -> None:
    assert _punto_9(AGENTE.read_text("utf-8")) == _punto_9(
        PROMPT_CLI.read_text("utf-8")
    )


def test_el_punto_de_la_web_dice_cuando_es_bloqueante() -> None:
    punto = _punto_9(PROMPT_CLI.read_text("utf-8"))
    assert (
        "Lo que falta es B1 si sin ello no se puede hacer bien; si no, una mejora"
        in punto
    )


def test_lo_que_recibe_codex_incluye_el_punto_de_la_web(
    raiz: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    doble: DobleCodex = instalar(tmp_path / "bin", monkeypatch)
    doble.guion({"informe": secciones([hallazgo(1)])})
    assert main(["spec", "revision", "codex", "--raiz", str(raiz)]) == 0
    entrada = _una_linea(doble.revisiones()[0]["entrada"])
    assert _una_linea(PUNTO) in entrada
    assert _una_linea(PUNTO) in _una_linea(spec_review_rounds.prompt())
