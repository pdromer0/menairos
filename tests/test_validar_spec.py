"""Tests del texto de /validar-spec (T-18).

Comprueban su contrato: los campos del formato de Claude Code, las órdenes y los
campos de la CLI que cita, el orden de 4.3 y lo que prohíbe. No comprueban que el
modelo lo siga: eso es la prueba real (anexo de T-18).
"""

import json
import re
import shlex
from pathlib import Path
from typing import Any

import pytest
import yaml
from ayuda_spec import proyecto, rellenar

from menairos import markdown, spec_review
from menairos.cli import build_parser, main

RAIZ = Path(__file__).resolve().parents[1]
SKILL = RAIZ / "plugin" / "skills" / "validar-spec" / "SKILL.md"
OTRAS = RAIZ / "plugin" / "skills"

# Al compactar, Claude Code conserva los primeros 5 000 tokens de una skill
# (code.claude.com/docs/en/skills). El tope en caracteres es un margen.
TOPE = 10_000

# Lo que la skill puede dejar sin pedir permiso: leer, el encargo y guardar el
# informe. Nunca Codex (envía documentos fuera), aprobar, publicar ni commits.
PERMITIDAS = {
    "Bash(menairos spec validar)",
    "Bash(menairos spec validar *)",
    "Bash(menairos spec estado)",
    "Bash(menairos spec estado *)",
    "Bash(menairos spec revision preparar *)",
    "Bash(menairos spec revision guardar *)",
    "Bash(menairos spec publicar --seco)",
    "Bash(menairos spec publicar --seco *)",
    "Bash(git status *)",
    "Bash(git diff *)",
    "Bash(git log *)",
}


def _partes() -> tuple[dict[str, Any], str]:
    """El frontmatter y el cuerpo; el primer --- tiene que ser la primera línea."""
    texto = SKILL.read_text(encoding="utf-8")
    assert texto.startswith("---\n")
    _, frontmatter, cuerpo = texto.split("---\n", 2)
    return yaml.safe_load(frontmatter), cuerpo


def _texto() -> str:
    """El cuerpo en una sola línea, para buscar frases aunque se partan."""
    return re.sub(r"\s+", " ", _partes()[1])


def _seccion(nombre: str) -> str:
    resto = _partes()[1].split(f"## {nombre}\n", 1)[1]
    return re.sub(r"\s+", " ", re.split(r"^## ", resto, flags=re.MULTILINE)[0])


def _ordenes() -> list[str]:
    """Las órdenes `menairos …` citadas entre acentos graves."""
    return [
        " ".join(c.split())
        for c in re.findall(r"`([^`]+)`", _partes()[1])
        if re.match(r"menairos\s+[a-z]", c)
    ]


# ── Formato ─────────────────────────────────────────────────────────────────


def test_campos_de_la_skill() -> None:
    campos, _ = _partes()
    assert campos["name"] == SKILL.parent.name == "validar-spec"
    assert campos["description"]
    assert campos["disable-model-invocation"] is True
    assert set(campos) == {
        "name",
        "description",
        "disable-model-invocation",
        "allowed-tools",
    }


def test_sin_permiso_no_van_codex_aprobar_publicar_ni_commits() -> None:
    permitidas = set(re.findall(r"Bash\([^)]*\)", _partes()[0]["allowed-tools"]))
    assert permitidas == PERMITIDAS


def test_la_skill_cabe_tras_compactar_y_tiene_sus_secciones() -> None:
    texto = SKILL.read_text(encoding="utf-8")
    assert len(texto) <= TOPE
    assert re.findall(r"^## (.+)$", texto, re.MULTILINE) == [
        "Siempre",
        "Empezar o reanudar",
        "Capa 1",
        "Capa 2",
        "Aplicar los hallazgos",
        "Segunda ronda",
        "Aprobar y publicar",
    ]


def test_la_skill_no_ejecuta_ordenes_al_cargarse() -> None:
    """Con !`orden`, una salida con 1 impediría cargar la skill."""
    texto = SKILL.read_text(encoding="utf-8")
    assert not re.search(r"(^|\s)!`", texto) and "```!" not in texto


# ── Lo que cita de la CLI y del plugin ──────────────────────────────────────


def test_las_ordenes_de_menairos_que_cita_existen() -> None:
    ordenes = _ordenes()
    assert {
        "menairos spec validar --json",
        "menairos spec revision preparar --json",
        "menairos spec revision guardar --de FICHERO",
        "menairos spec revision codex",
        "menairos spec aprobar",
        "menairos spec publicar --seco",
        "menairos spec publicar",
    } <= set(ordenes)
    for orden in ordenes:
        if orden in {"menairos spec", "menairos spec estado"}:  # solo se nombran
            continue
        build_parser().parse_args(shlex.split(orden)[1:])  # una falsa sale con 2


def test_los_campos_del_json_que_cita_existen(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = proyecto(tmp_path / "ejemplo")
    for fase in range(1, 9):
        rellenar(raiz, fase)
    assert main(["spec", "revision", "preparar", "--json", "--raiz", str(raiz)]) == 0
    datos = json.loads(capsys.readouterr().out)
    for campo in ("ok", "revisor", "encargo", "errores", "motivo"):
        assert f"`{campo}`" in _texto(), campo
        assert campo in datos, campo


def test_cita_los_motivos_y_revisores_que_da_la_cli() -> None:
    capa2 = _seccion("Capa 2")
    for valor in ("capa-1", "ronda", "formato", "claude", "codex"):
        assert f"`{valor}`" in capa2, valor
    assert "`sin-repo`" in _seccion("Aprobar y publicar")
    assert "`publicada-sin-commit`" in _seccion("Aprobar y publicar")


def test_lanza_el_agente_del_plugin() -> None:
    assert (RAIZ / "plugin" / "agents" / "revisor-spec.md").is_file()
    assert "`menairos:revisor-spec`" in _seccion("Capa 2")


def test_los_estados_que_cita_son_los_del_informe() -> None:
    siempre = _seccion("Siempre")
    assert f"`{spec_review.SOLVED}` o `{spec_review.DISCARDED}: motivo`" in siempre


# ── El orden y las reglas de 4.3 ────────────────────────────────────────────


def test_la_capa_1_para_con_errores_pero_no_con_e15() -> None:
    capa = _seccion("Capa 1")
    assert "Con errores que no sean E15, enséñalos y para" in capa
    assert "**E15 no para aquí:** son los bloqueantes y las paradas abiertos" in capa


def test_el_revisor_recibe_solo_el_encargo() -> None:
    assert "el campo `encargo`, literal y nada más" in _seccion("Capa 2")
    siempre = _seccion("Siempre")
    assert "Recibe solo el `encargo` que da la CLI, literal" in siempre
    assert "ni la conversación, ni tu opinión" in siempre


def test_un_informe_mal_formado_se_pide_una_sola_vez_mas() -> None:
    capa = _seccion("Capa 2")
    assert "**una sola vez** más" in capa
    assert "Si vuelve a fallar, di a Pedro los problemas y para" in capa


def test_sin_codex_se_ofrece_claude_y_solo_con_ok() -> None:
    capa = _seccion("Capa 2")
    assert "**ofrece usar Claude**; solo con su OK" in capa
    assert "se envían los documentos a OpenAI" in capa


def test_las_paradas_son_preguntas_adelantadas_y_quedan_en_el_hito() -> None:
    aplicar = _seccion("Aplicar los hallazgos")
    assert "**preguntas adelantadas**, la que trae cada «Cambio»" in aplicar
    assert "se queda `abierto`, y no se aprueba ni se publica (E15)" in aplicar
    assert "`## Decisiones de Pedro`" in aplicar
    assert "sin tocar un documento antes de que Pedro decida" in aplicar


def test_las_tareas_afectadas_enlazan_las_decisiones() -> None:
    """De la prueba real: sin el enlace, quien implementa no lee las respuestas."""
    aplicar = _seccion("Aplicar los hallazgos")
    assert "solo lee las secciones que enlaza su tarea" in aplicar
    assert "`hito-N.md#decisiones-de-pedro` a la `especificacion`" in aplicar
    # El ancla que se cita es la que el título de la sección genera en GitHub.
    assert markdown.github_slug("Decisiones de Pedro") == "decisiones-de-pedro"


def test_tras_la_segunda_ronda_con_bloqueantes_se_vuelve_a_crear_spec() -> None:
    segunda = _seccion("Segunda ronda")
    assert "se vuelve a `/crear-spec`" in segunda
    assert "ni apruebes, ni publiques" in segunda
    assert "No hay tercera ronda" in segunda


def test_publica_en_seco_antes_y_con_otro_ok() -> None:
    final = _seccion("Aprobar y publicar")
    posiciones = [
        final.index(x)
        for x in (
            "pide el OK de Pedro",
            "`menairos spec aprobar`",
            "`menairos spec publicar --seco`",
            "Con otro OK de Pedro, `menairos spec publicar`",
        )
    ]
    assert posiciones == sorted(posiciones)
    assert "queda aprobada y la publica `/preparar-entorno`" in final


# ── Lo que prohíbe ──────────────────────────────────────────────────────────


def test_no_hace_push_ni_usa_gh() -> None:
    texto = _texto()
    assert "Nunca `git push`, ni `gh`, ni leer issues o PR, ni `--no-verify`" in texto
    assert "No crees el repo" in texto
    assert "No edites `.menairos/estado-spec.toml`" in texto
    cuerpo = _partes()[1].split("6. **Backlog.**")[0]
    for codigo in re.findall(r"`([^`]+)`", cuerpo):
        if codigo in {"git push", "gh"}:  # la prohibición misma
            continue
        assert not codigo.startswith(("gh ", "git push")), codigo


def test_las_unicas_ordenes_de_gh_son_las_del_cierre_de_backlog_y_las_lanza_pedro() -> (
    None
):
    """T-17: tras publicar, la skill da dos órdenes de `gh api` y no las ejecuta."""
    paso = _partes()[1].split("6. **Backlog.**")[1]
    ordenes = [c for c in re.findall(r"`([^`]+)`", paso) if c.startswith("gh ")]
    assert [o.split('"')[0] for o in ordenes] == [
        "gh api --method POST ",
        "gh api --method PATCH ",
    ]
    resto = [c for c in re.findall(r"`([^`]+)`", paso) if c not in ordenes]
    assert not any(c.startswith(("gh ", "git push")) or c == "gh" for c in resto)
    assert "**Esas órdenes no las ejecutas tú**" in re.sub(r"\s+", " ", paso)
    permitidas = _partes()[0]["allowed-tools"]
    assert "gh" not in permitidas.split()
    assert "Bash(gh" not in permitidas


# ── Las otras dos skills ────────────────────────────────────────────────────


def _otra(nombre: str) -> str:
    texto = (OTRAS / nombre / "SKILL.md").read_text(encoding="utf-8")
    return re.sub(r"\s+", " ", texto)


def test_preparar_entorno_publica_segun_la_marca() -> None:
    paso = _otra("preparar-entorno").split("7. **Especificación sin publicar.**")[1]
    assert "`menairos spec estado --json`" in paso
    assert "dile que falta `/validar-spec` y no la publiques" in paso
    assert "solo con su OK, `menairos spec publicar`" in paso


def test_crear_spec_ya_no_dice_que_validar_spec_falta() -> None:
    texto = _otra("crear-spec")
    assert "de otra tarea" not in texto
    assert "`/validar-spec`" in texto and "un E15" in texto


# ── El cierre de la ronda 2 (parche 3.1.1) ──────────────────────────────────

CIERRE = SKILL.parent / "cierre.md"


def _cierre() -> str:
    return CIERRE.read_text(encoding="utf-8")


def _cierre_texto() -> str:
    return re.sub(r"\s+", " ", _cierre())


def _encargo_de_cierre() -> list[str]:
    """Las líneas del bloque literal bajo «## Encargo»."""
    resto = _cierre().split("## Encargo\n", 1)[1]
    bloque = re.search(r"```\n(.*?)```", resto, re.DOTALL)
    assert bloque is not None
    return bloque[1].splitlines()


def test_la_segunda_ronda_manda_al_cierre_con_las_condiciones() -> None:
    segunda = _seccion("Segunda ronda")
    assert "${CLAUDE_PLUGIN_ROOT}/skills/validar-spec/cierre.md" in segunda
    assert "Si quedan 3 o menos, ninguno cambia el alcance ni contradice" in segunda
    assert "se vuelve a `/crear-spec`" in segunda
    assert "No hay tercera ronda" in segunda
    assert CIERRE.is_file()


def test_la_tabla_de_reanudar_conoce_el_commit_de_los_arreglos() -> None:
    assert "docs: arregla los bloqueantes de la ronda 2 del hito N" in _seccion(
        "Empezar o reanudar"
    )


def test_el_cierre_pide_tres_bloqueantes_o_menos_sin_alcance_y_el_ok() -> None:
    texto = _cierre_texto()
    assert "**3 bloqueantes o menos sin descartar**" in texto
    assert "**Ninguno cambia el alcance ni contradice una decisión de Pedro**" in texto
    assert "Pedro da su **OK a esta vía**" in texto
    assert "se vuelve a `/crear-spec`" in texto


def test_el_cierre_pasa_los_cambios_en_un_fichero_fuera_del_repo() -> None:
    texto = _cierre_texto()
    assert "`git diff --output=FICHERO HEAD~1 HEAD`" in texto
    assert "fuera del repo" in texto
    assert "dile a Pedro qué fichero es y para qué" in texto
    assert "`docs: arregla los bloqueantes de la ronda 2 del hito N`" in texto
    assert "Bash(git diff *)" in _partes()[0]["allowed-tools"]


def test_los_bloqueantes_no_pasan_a_resuelto_hasta_que_la_revision_sale_limpia() -> (
    None
):
    texto = _cierre_texto()
    pasos = [
        texto.index(frase)
        for frase in (
            "1. Aplica **solo** los arreglos",
            "2. Escribe los cambios en un fichero",
            "3. Lanza el subagente `menairos:revisor-spec`",
            "4. Escribe su respuesta",
            "5. **Si hay algún bloqueante**",
            "6. **Si sale limpia**",
        )
    ]
    assert pasos == sorted(pasos)
    assert "siguen `abierto` a propósito" in texto
    assert "solo ahora los bloqueantes de la ronda 2 pasan a `resuelto`" in texto
    assert "`## Decisiones de Pedro`" in texto
    assert "Se hace **una sola vez**" in texto
    # Con bloqueantes, un commit propio: la fila de reanudar deja de casar.
    assert "`docs: la revisión de cierre del hito N encontró bloqueantes`" in texto
    assert "la revisión no se repite" in texto


def test_el_cierre_no_guarda_la_revision_ni_usa_gh_ni_push() -> None:
    texto = _cierre_texto()
    assert "**No la guardes** con `menairos spec revision guardar`" in texto
    assert "guardar --de" not in texto
    for codigo in re.findall(r"`([^`]+)`", texto):
        assert not codigo.startswith(("gh ", "git push")), codigo
    assert "siempre Claude" in texto


def test_el_encargo_de_cierre_lleva_hito_ronda_raiz_documentos_e_id_inicial() -> None:
    """Lo que `revisor-spec` espera del encargo: si falta algo, para."""
    lineas = _encargo_de_cierre()
    # Como el encargo de la CLI (spec_review_rounds.prepare), con la ronda 2.
    assert (
        lineas[0] == "Revisa la especificación del hito N, ronda 2, revisión de cierre."
    )
    assert lineas[1] == "Raíz del proyecto: RAIZ"
    assert lineas[2] == "Documentos (lee solo estos, enteros):"
    documentos = [
        linea.removeprefix("- ").split(" (")[0]
        for linea in lineas[3:]
        if linea.startswith("- ")
    ]
    esperados = [d.replace("hito-7", "hito-N") for d in spec_review.documents(7)]
    informe = "docs/specs/revision-hito-N.md"
    assert documentos == ["RUTA_DIFF", informe, *esperados]
    texto = "\n".join(lineas)
    assert "Empieza los ids en R-NN." in texto
    assert "siguen «abierto» a propósito, hasta que esta revisión salga limpia" in texto
    assert "Devuelve solo bloqueantes nuevos o sin resolver" in texto


def test_el_encargo_de_cierre_tiene_el_formato_que_espera_el_agente() -> None:
    """El agente pide el hito, la ronda, la raíz, los documentos y el id."""
    agente = (RAIZ / "plugin" / "agents" / "revisor-spec.md").read_text("utf-8")
    assert "el hito, la ronda, la raíz del proyecto, los" in re.sub(r"\s+", " ", agente)
    primera = _encargo_de_cierre()[0]
    assert re.fullmatch(r"Revisa la especificación del hito N, ronda 2, .*\.", primera)
