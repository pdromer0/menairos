"""Tests del texto de /sincronizar y del agente mutante (T-23).

Comprueban su contrato: los campos del formato de Claude Code, las órdenes y los campos
de la CLI que citan y lo que prohíben. No comprueban que el modelo lo siga: eso se ve al
usarlos (hito-0.md 5.10).
"""

import json
import re
import shlex
from pathlib import Path
from typing import Any

import pytest
import yaml
from ayuda_sincronizar import Escenario, crear
from doble_github import FakeGitHub

from menairos import synchronization
from menairos.cli import build_parser, main
from menairos.environment import core
from menairos.milestone_report import TRIGGERS
from menairos.schemas import load_schema

RAIZ = Path(__file__).resolve().parents[1]
PLUGIN = RAIZ / "plugin"
SKILL = PLUGIN / "skills" / "sincronizar" / "SKILL.md"
AGENTE = PLUGIN / "agents" / "mutante.md"
CODIGO_FUENTE = Path(synchronization.__file__)

# Al compactar, Claude Code conserva los primeros 5 000 tokens de una skill
# (code.claude.com/docs/en/skills). El tope en caracteres es un margen.
TOPE = 10_000

# Lo que admite el frontmatter de un agente de plugin y lo que ignora: hooks,
# mcpServers y permissionMode (code.claude.com/docs/en/sub-agents, «Frontmatter
# reference»).
CAMPOS_MUTANTE = {"name", "description", "model", "effort", "tools", "isolation"}


def _partes(ruta: Path) -> tuple[dict[str, Any], str]:
    """El frontmatter y el cuerpo; el primer --- tiene que ser la primera línea."""
    texto = ruta.read_text(encoding="utf-8")
    assert texto.startswith("---\n")
    _, frontmatter, cuerpo = texto.split("---\n", 2)
    return yaml.safe_load(frontmatter), cuerpo


def _en_una_linea(texto: str) -> str:
    return re.sub(r"\s+", " ", texto)


def _codigo(texto: str) -> list[str]:
    """Lo que va entre acentos graves, en una sola línea."""
    return re.findall(r"`([^`]+)`", texto)


# ── La skill ────────────────────────────────────────────────────────────────


def test_campos_de_la_skill() -> None:
    campos, cuerpo = _partes(SKILL)
    assert campos["name"] == SKILL.parent.name == "sincronizar"
    assert campos["description"]
    assert campos["argument-hint"] == "[PR]"
    assert campos["disable-model-invocation"] is True
    assert campos["allowed-tools"] == "Bash(menairos sincronizar *)"
    assert set(campos) == {
        "name",
        "description",
        "argument-hint",
        "disable-model-invocation",
        "allowed-tools",
    }
    assert cuerpo.count("$ARGUMENTS") == 1


def test_la_skill_cabe_tras_compactar_y_empieza_por_las_reglas() -> None:
    texto = SKILL.read_text(encoding="utf-8")
    assert len(texto) <= TOPE
    titulos = re.findall(r"^## (.+)$", texto, re.MULTILINE)
    assert titulos == ["Siempre", "Qué haces"]


def test_la_skill_no_ejecuta_ordenes_al_cargarse() -> None:
    """Con !`orden`, un código de salida distinto de 0 impediría cargar la skill."""
    texto = SKILL.read_text(encoding="utf-8")
    assert not re.search(r"(^|\s)!`", texto)
    assert "```!" not in texto


def test_las_ordenes_de_menairos_que_cita_existen() -> None:
    ordenes = [c for c in _codigo(_partes(SKILL)[1]) if c.startswith("menairos s")]
    assert "menairos sincronizar [PR] --json" in ordenes
    for orden in ordenes:
        palabras = ["5" if p == "[PR]" else p for p in shlex.split(orden)[1:]]
        build_parser().parse_args(palabras)  # una orden u opción falsa sale con 2


def test_la_skill_no_lanza_gh_ni_git_que_cambie_algo() -> None:
    """Las órdenes que cita son de la CLI; lo demás solo aparece para prohibirlo."""
    texto = _partes(SKILL)[1]
    ejecutables = [c for c in _codigo(texto) if c.startswith(("gh ", "git "))]
    assert set(ejecutables) <= {"git branch -D", "git worktree remove"}
    prohibido = _en_una_linea(texto.split("## Qué haces")[0])
    for palabra in (
        "fusiones",
        "cierres el issue",
        "borres por la API",
        "push",
        "reset",
    ):
        assert palabra in prohibido
    assert "no la rodees" in prohibido
    assert "git branch -D" in texto.split("## Qué haces")[0]  # prohibido, no usado


def test_la_skill_manda_el_pr_y_el_seco_tal_cual() -> None:
    texto = _en_una_linea(_partes(SKILL)[1])
    assert "`--seco`" in texto and "tal cual a la CLI" in texto
    assert "menairos sincronizar [PR] --json" in texto


def test_los_codigos_de_la_skill_existen_en_la_cli() -> None:
    codigos = set(re.findall(r"`([a-z]+(?:-[a-z]+)+)`", _partes(SKILL)[1]))
    fuente = CODIGO_FUENTE.read_text(encoding="utf-8")
    assert {"pr-sin-fusionar", "arbol-sucio", "main-en-otra-copia"} <= codigos
    for codigo in codigos - {"en-curso"}:
        assert f'"{codigo}"' in fuente, f"«{codigo}» no existe en synchronization.py"


@pytest.fixture
def escenario(
    tmp_path: Path, doble_github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> Escenario:
    e = crear(tmp_path, doble_github)
    monkeypatch.setattr(core, "default_system", lambda: e.sistema)
    return e


def test_los_campos_de_la_cli_que_cita_la_skill_estan_en_el_json(
    escenario: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["sincronizar", "--json", "--raiz", str(escenario.raiz)])
    datos = json.loads(capsys.readouterr().out)
    texto = _en_una_linea(_partes(SKILL)[1])
    for campo in ("errores", "avisos", "pasos", "siguientes"):
        assert f"`{campo}`" in texto and campo in datos
    for campo in ("paso", "estado", "mensaje"):
        assert campo in texto and campo in datos["pasos"][0]
    for campo in ("issue", "en_curso"):
        assert f"`{campo}`" in texto and campo in datos["siguientes"][0]
    assert "`codigo`" in texto and "errores" in datos


# ── El agente mutante ───────────────────────────────────────────────────────


def test_campos_del_agente() -> None:
    campos, _ = _partes(AGENTE)
    assert set(campos) == CAMPOS_MUTANTE
    assert campos["name"] == AGENTE.stem == "mutante"
    assert (campos["model"], campos["effort"]) == ("sonnet", "high")
    assert campos["isolation"] == "worktree"


def test_el_agente_puede_editar_pero_no_crear_ficheros_ni_llamar_a_github() -> None:
    campos, _ = _partes(AGENTE)
    herramientas = {h.strip() for h in campos["tools"].split(",")}
    assert herramientas == {"Read", "Grep", "Glob", "Bash", "Edit"}
    cuerpo = _en_una_linea(_partes(AGENTE)[1])
    for prohibido in ("commit", "push", "fetch", "gh", "MCP"):
        assert prohibido in cuerpo.split("**Nada sale de tu copia:**")[1][:200]


def test_mutante_esta_inactivo_y_dice_su_disparador() -> None:
    """Inactivo en el plugin y por defecto, con el disparador que escribe el informe."""
    campos, _ = _partes(AGENTE)
    descripcion = campos["description"]
    assert "INACTIVO" in descripcion and "modulos.mutante" in descripcion
    assert "«piloto» o «activo»" in descripcion
    disparador = TRIGGERS["mutante"].partition(" (")[0]
    assert disparador in descripcion
    esquema = load_schema("menairos")
    assert esquema["properties"]["modulos"]["properties"]["mutante"]["default"] == (
        "inactivo"
    )
    assert 'mutante = "inactivo"' in (RAIZ / "menairos.toml").read_text(
        encoding="utf-8"
    )


def test_el_agente_empieza_en_el_commit_de_la_tarea() -> None:
    """La copia aislada sale de la rama por defecto, no de la sesión que lo lanza."""
    cuerpo = _en_una_linea(_partes(AGENTE)[1])
    assert "git switch --detach SHA" in cuerpo
    assert "rama por defecto" in cuerpo


def test_el_agente_devuelve_prediccion_frente_a_observado() -> None:
    cuerpo = _partes(AGENTE)[1]
    cabecera = next(
        linea for linea in cuerpo.splitlines() if linea.startswith("| Versión")
    )
    assert [c.strip() for c in cabecera.strip("|").split("|")] == [
        "Versión incorrecta",
        "Predicción",
        "Observado",
        "Veredicto",
    ]
    assert "deshazla" in cuerpo and "git status --porcelain" in cuerpo


def test_el_agente_no_toca_los_tests_ni_arregla_nada() -> None:
    assert "No arreglas nada ni cambias tests" in _en_una_linea(_partes(AGENTE)[1])
