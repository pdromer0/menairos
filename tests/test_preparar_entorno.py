"""Tests del texto de /preparar-entorno (T-14).

Comprueban su contrato: los campos del formato de Claude Code, las órdenes y los
campos de la CLI que cita, el orden de los siete pasos de 3.5 y lo que prohíbe. No
comprueban que el modelo lo siga: eso es la prueba real (anexo de T-14).
"""

import re
import shlex
from pathlib import Path
from typing import Any

import pytest
import yaml

from menairos.cli import build_parser
from menairos.environment import cloud

RAIZ = Path(__file__).resolve().parents[1]
SKILL = RAIZ / "plugin" / "skills" / "preparar-entorno" / "SKILL.md"

# Al compactar, Claude Code conserva los primeros 5 000 tokens de una skill
# (code.claude.com/docs/en/skills). El tope en caracteres es un margen.
TOPE = 10_000

# Las únicas órdenes que la skill puede dejar sin pedir permiso: leen y no escriben.
SOLO_LECTURA = {
    "Bash(menairos entorno --comprobar *)",
    "Bash(menairos entorno comprobaciones *)",
    "Bash(menairos spec publicar --seco)",
    "Bash(menairos spec publicar --seco *)",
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


def _pasos() -> dict[int, str]:
    """El texto de cada uno de los siete pasos, por su número."""
    seccion = _partes()[1].split("## Los siete pasos\n", 1)[1]
    partes = re.split(r"^(\d)\. \*\*", seccion, flags=re.MULTILINE)
    return {
        int(n): re.sub(r"\s+", " ", t)
        for n, t in zip(partes[1::2], partes[2::2], strict=True)
    }


def _ordenes() -> list[str]:
    """Las órdenes `menairos …` citadas entre acentos graves."""
    cuerpo = _partes()[1]
    return [
        c for c in re.findall(r"`([^`]+)`", cuerpo) if re.match(r"menairos [a-z]", c)
    ]


# ── Formato ─────────────────────────────────────────────────────────────────


def test_campos_de_la_skill() -> None:
    campos, _ = _partes()
    assert campos["name"] == SKILL.parent.name == "preparar-entorno"
    assert campos["description"]
    assert campos["disable-model-invocation"] is True
    assert set(campos) == {
        "name",
        "description",
        "disable-model-invocation",
        "allowed-tools",
    }


def test_solo_las_ordenes_de_lectura_van_sin_permiso() -> None:
    """`allowed-tools` dura un turno y salta el aviso: no puede incluir escribir."""
    permitidas = set(re.findall(r"Bash\([^)]*\)", _partes()[0]["allowed-tools"]))
    assert permitidas == SOLO_LECTURA


def test_la_skill_cabe_tras_compactar_y_empieza_por_las_reglas() -> None:
    texto = SKILL.read_text(encoding="utf-8")
    assert len(texto) <= TOPE
    assert re.findall(r"^## (.+)$", texto, re.MULTILINE) == [
        "Siempre",
        "Los siete pasos",
    ]


def test_la_skill_no_ejecuta_ordenes_al_cargarse() -> None:
    """Con !`orden`, una salida con 1 impediría cargar la skill."""
    texto = SKILL.read_text(encoding="utf-8")
    assert not re.search(r"(^|\s)!`", texto) and "```!" not in texto


# ── Lo que cita de la CLI ───────────────────────────────────────────────────


def test_las_ordenes_de_menairos_que_cita_existen() -> None:
    ordenes = _ordenes()
    assert {
        "menairos entorno --comprobar --json",
        "menairos entorno repo",
        "menairos entorno github",
        "menairos entorno nube",
        "menairos entorno comprobaciones --json",
        "menairos spec publicar --seco",
        "menairos spec publicar",
    } <= set(ordenes)
    for orden in ordenes:
        build_parser().parse_args(shlex.split(orden)[1:])  # una falsa sale con 2


def test_los_campos_del_json_que_cita_existen() -> None:
    from menairos.cli import _environment_json  # el JSON de `entorno --json`
    from menairos.environment import Layer, Report, Step

    paso = Step("repo", "x", "manual", "d", "o", lists={"conflictos": ["a"]})
    informe = Report(RAIZ, True, [Layer("repo", [paso])])
    datos = _environment_json(informe)
    citados = set(
        re.findall(r"`(\w+)(?:\[\])?\.(\w+)`", " ".join(_partes()[1].split()))
    )
    assert citados >= {("capas", "capa"), ("pasos", "paso"), ("pasos", "estado")}
    assert ("pasos", "orden") in citados and ("pasos", "verificable") in citados
    claves_paso = set(datos["capas"][0]["pasos"][0])  # type: ignore[index]
    for tabla, campo in citados:
        if tabla == "pasos":
            assert campo in claves_paso, campo
        elif tabla == "capas":
            assert campo in datos["capas"][0], campo  # type: ignore[index]
    assert {"ok", "capas"} <= set(datos)
    assert "conflictos" in claves_paso


# ── Los siete pasos de 3.5 ──────────────────────────────────────────────────


def test_hay_siete_pasos_en_orden() -> None:
    pasos = _pasos()
    assert list(pasos) == [1, 2, 3, 4, 5, 6, 7]
    assert pasos[1].startswith("`menairos.toml`.")
    assert pasos[2].startswith("Qué hay.")
    assert pasos[7].startswith("Especificación sin publicar.")


def test_sin_menairos_toml_para_y_pide_crear_spec() -> None:
    uno = _pasos()[1]
    assert "Si no existe" in uno and "para y pide `/crear-spec`" in uno
    assert "sale con 2" in uno and "da su error y para" in uno


def test_el_paso_2_no_escribe_nada() -> None:
    assert "`menairos entorno --comprobar --json` no escribe nada" in _pasos()[2]


def test_pide_permiso_antes_de_escribir_en_github_en_todos_los_modos() -> None:
    """3.5 lo exige en manual y didáctico; en el resto es lo seguro (P1 del plan)."""
    siempre = _partes()[1].split("## Los siete pasos", 1)[0]
    siempre = re.sub(r"\s+", " ", siempre)
    assert (
        "**Antes de escribir en GitHub, pide permiso a Pedro y espera su OK**, en "
        "cualquier modo"
    ) in siempre
    assert "`modo.defecto` de `menairos.toml`" in siempre
    tres = _pasos()[3]
    assert "Pide permiso una vez" in tres
    assert tres.index("Pide permiso") < tres.index("`menairos entorno repo`")


def test_el_paso_3_sigue_el_orden_repo_commit_github_nube() -> None:
    tres = _pasos()[3]
    posiciones = [
        tres.index(x)
        for x in (
            "`menairos entorno repo`",
            "enseña `git status`",
            "`menairos entorno github`",
            "`menairos entorno nube`",
        )
    ]
    assert posiciones == sorted(posiciones)
    assert "chore: plantillas de Menairos" in tres
    # Para en un `manual` verificable, no en los de Pedro (los que tienen false).
    assert "`manual` con `pasos[].verificable` en true" in tres
    assert "`AGENTS.md` del proyecto" in tres
    assert "no commitees en `main`" in tres and "PR por REST" in tres


def test_en_web_explica_npm_los_navegadores_y_que_sudo_es_de_pedro() -> None:
    """T-19: la capa repo de un proyecto web instala más, y lo de sudo no lo lanza."""
    tres = " ".join(_pasos()[3].split())
    repo = tres.split("`menairos entorno repo`", 1)[1].split("2. ", 1)[0]
    assert "en web, `npm ci` sin scripts y los navegadores" in repo
    assert "Lo que pide `sudo` lo lanza Pedro, nunca tú: dale la orden del paso" in repo


def test_lo_cambiado_por_el_proyecto_es_informacion_y_no_un_conflicto() -> None:
    """#65: la clave es la que da la capa repo (la prueba test_entorno_repo)."""
    dos = " ".join(_pasos()[2].split())
    assert "La lista `cambiados_por_el_proyecto` es información, no un fallo" in dos
    assert "`conflictos` en el paso 4" in dos


def test_los_conflictos_se_resuelven_uno_a_uno_y_sin_sobrescribir() -> None:
    cuatro = _pasos()[4]
    assert "**uno a uno**" in cuatro
    assert "Nunca sobrescribas sin su OK" in cuatro
    assert "`conflictos`" in cuatro


def test_las_comprobaciones_deliberadas_van_antes_de_los_pasos_manuales() -> None:
    pasos = _pasos()
    assert "`menairos entorno comprobaciones --json`" in pasos[5]
    assert "copia temporal" in pasos[5] and "no toca el árbol" in pasos[5]


def test_los_pasos_manuales_incluyen_la_app_de_claude_y_se_repite_hasta_verde() -> None:
    seis = _pasos()[6]
    assert "menairos-agente" in seis
    assert "**dar acceso al repo a la app de Claude**" in seis
    assert "403" in seis
    assert "menairos entorno --comprobar --json" in seis
    assert "los no verificables no cuentan" in seis
    # El paso lo trae la CLI: la skill y la capa nube hablan de lo mismo.
    assert cloud.CLAUDE_APP_URL.endswith("/apps/claude")


def test_publicar_la_especificacion_pasa_siempre_por_el_seco_y_el_ok() -> None:
    siete = _pasos()[7]
    assert siete.index("`menairos spec publicar --seco`") < siete.index(
        "`menairos spec publicar`."
    )
    assert "solo con su OK" in siete
    assert "Sin `tareas.yaml`, salta el paso" in siete


def test_la_marca_publicada_va_en_un_pr_que_abre_la_skill() -> None:
    """#59: tras publicar, `main` ya está protegida, y la marca no queda sin PR."""
    siete = _pasos()[7]
    assert "`publicada-sin-commit`" in siete
    assert "en un PR que abres tú, sin más preguntas" in siete
    assert "Pide ese OK diciendo que incluye el PR de la marca" in siete
    assert "cada orden en **su propia llamada** (nunca con `&&`, `;` ni `|`)" in siete
    posiciones = [
        siete.index(orden)
        for orden in (
            "`git switch --no-track -c chore/hN-spec-publicada origin/main`",
            '`git commit -m "docs: hito N publicado"`',
            "`git push -u origin refs/heads/chore/hN-spec-publicada:"
            "refs/heads/chore/hN-spec-publicada`",
            'gh api --method POST "repos/REPO/pulls"',
        )
    ]
    assert posiciones == sorted(posiciones)
    assert "no lo rodees: dásela a Pedro para que la lance con `!`" in siete
    assert "**lo fusiona Pedro** (nunca tú)" in siete


def test_la_marca_publicada_solo_lleva_su_fichero_y_el_script_de_la_nube() -> None:
    siete = _pasos()[7]
    assert "solo puede salir `.menairos/estado-spec.toml`" in siete
    assert "`scripts/entorno-nube.sh`" in siete
    assert "si hay otra cosa, dilo y para" in siete
    assert "Si esa rama o su PR ya existen, para y pregunta" in siete


def test_en_didactico_explica_cada_pieza() -> None:
    texto = _texto()
    assert "En `didactico`, antes de cada pieza" in texto
    for pieza in ("ruleset", "pre-commit", "gitleaks", "CodeQL"):
        assert pieza in texto, pieza


# ── Lo que prohíbe ──────────────────────────────────────────────────────────


def test_no_lee_issues_ni_pr_y_no_usa_graphql_ni_ordenes_prohibidas() -> None:
    texto = _texto()
    regla = re.search(r"\*\*No leas issues ni PR\*\* por ninguna vía \(.*?\)", texto)
    assert regla is not None
    for via in ("`gh`", "herramientas de GitHub", "MCP", "la web", "`curl`"):
        assert via in regla.group(), via
    assert "Nunca fusiones, cierres issues, borres por la API" in texto
    assert "ni uses `--no-verify`" in texto
    assert "No uses `gh repo create`" in texto
    for codigo in re.findall(r"`([^`]+)`", _partes()[1]):
        if codigo.startswith(("gh pr", "gh issue")):
            pytest.fail(codigo)
        if codigo.startswith("gh api "):
            assert codigo.startswith("gh api --method "), codigo
        if codigo.startswith("git "):
            assert not re.search(r"--force|--no-verify|:main\b|\b-f\b", codigo)
            assert not re.match(r"git (rebase|reset|merge)\b", codigo), codigo
        assert "DELETE" not in codigo and "graphql" not in codigo


def test_no_repite_una_escritura_dudosa_ni_rodea_un_error() -> None:
    texto = _texto()
    assert "No repitas una escritura de resultado dudoso" in texto
    assert "dilo y para; no lo rodees" in texto


def test_el_repo_se_crea_antes_de_pedir_la_app_y_sus_tres_requisitos() -> None:
    """#194: con un repo nuevo, App y secretos solo se pueden poner tras crearlo."""
    texto = SKILL.read_text(encoding="utf-8")
    paso = texto.split("3. **`menairos entorno github`, y la App después.**", 1)[1]
    paso = paso.split("4. `menairos entorno nube`", 1)[0]
    # Primero la orden que crea el repo; el 422 es lo esperado; luego, la App.
    marcas = [
        "Crea el repo, sube `main`",
        "Invalid\n      integration ids",
        "instalar `menairos-agente`",
        "`MENAIROS_APP_PRIVATE_KEY`",
        "`CLAUDE_CODE_OAUTH_TOKEN`",
        "`MENAIROS_APP_CLIENT_ID`",
        "**repetir `menairos entorno github`**",
    ]
    plano = " ".join(paso.split())
    posiciones = [plano.index(" ".join(m.split())) for m in marcas]
    assert posiciones == sorted(posiciones)
    assert "es lo esperado, no un fallo" in plano
    assert "nunca pidas sus valores en el chat" in plano
    # Y ningún paso anterior al repo pide la App ni los secretos.
    antes = texto.split("3. **`menairos entorno github`", 1)[0]
    antes = antes.split("## Los siete pasos", 1)[1]
    assert "menairos-agente" not in antes
    assert "MENAIROS_APP_PRIVATE_KEY" not in antes
    assert "Antes del ruleset, la App" not in texto
