"""Tests de `menairos hook session-start` (T-20)."""

import json
from pathlib import Path

from ayuda_hooks import ejecutar, evento, proyecto
from ayuda_stacks import git

TAREAS = """hito: 0
titulo: "Hito de prueba"
tareas:
  - id: T-20
    titulo: "Hooks de prueba"
    rama: feat/h0-hooks
    depende_de: []
    area: implementar
    especificacion: []
    criterios_aceptacion: ["uno"]
"""


def _contexto(raiz: Path) -> str:
    resultado = ejecutar(
        "session-start", evento(raiz, "SessionStart", source="startup")
    )
    assert resultado.code == 0
    salida = json.loads(resultado.out)["hookSpecificOutput"]
    assert salida["hookEventName"] == "SessionStart"
    return salida["additionalContext"]


def test_cuenta_la_rama_la_etiqueta_el_hito_la_tarea_y_el_estado(
    tmp_path: Path,
) -> None:
    raiz = proyecto(tmp_path / "p")
    tareas = raiz / "docs" / "specs"
    tareas.mkdir(parents=True)
    (tareas / "hito-0.tareas.yaml").write_text(TAREAS, encoding="utf-8")
    (tareas / "hito-3.tareas.yaml").write_text(TAREAS, encoding="utf-8")
    git(raiz, "tag", "v1.2.3")
    git(raiz, "checkout", "-q", "-b", "feat/h0-hooks")
    (raiz / "nuevo.txt").write_text("x\n", encoding="utf-8")
    texto = _contexto(raiz)
    assert "- Rama: feat/h0-hooks" in texto
    assert "- Última etiqueta: v1.2.3" in texto
    assert "- Hito en curso: 3" in texto
    assert "- Tarea de esta rama: T-20 · Hooks de prueba" in texto
    assert "## feat/h0-hooks" in texto
    assert "?? docs/" in texto and "?? nuevo.txt" in texto


def test_sin_etiquetas_ni_hitos_lo_dice_y_no_falla(tmp_path: Path) -> None:
    texto = _contexto(proyecto(tmp_path / "p"))
    assert "- Rama: main" in texto
    assert "- Última etiqueta: ninguna" in texto
    assert "- Hito en curso: ninguno" in texto
    assert "Tarea de esta rama" not in texto


def test_una_rama_sin_tarea_o_un_yaml_ilegible_omiten_la_tarea(tmp_path: Path) -> None:
    raiz = proyecto(tmp_path / "p")
    carpeta = raiz / "docs" / "specs"
    carpeta.mkdir(parents=True)
    (carpeta / "hito-0.tareas.yaml").write_text(TAREAS, encoding="utf-8")
    assert "- Tarea de esta rama: ninguna" in _contexto(raiz)
    (carpeta / "hito-0.tareas.yaml").write_text("a: [sin cerrar", encoding="utf-8")
    assert "no se pudo leer hito-0.tareas.yaml" in _contexto(raiz)


def test_con_head_suelto_no_hay_rama(tmp_path: Path) -> None:
    raiz = proyecto(tmp_path / "p")
    git(raiz, "checkout", "-q", "--detach")
    assert "- Rama: (HEAD suelto o sin repo)" in _contexto(raiz)


def test_sin_repo_git_cuenta_lo_que_puede(tmp_path: Path) -> None:
    raiz = tmp_path / "sin-git"
    raiz.mkdir()
    (raiz / "menairos.toml").write_text("x = 1\n", encoding="utf-8")
    texto = _contexto(raiz)
    assert "(HEAD suelto o sin repo)" in texto
    assert "(no disponible)" in texto
