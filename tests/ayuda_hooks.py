"""Ayudas de los tests de los hooks (T-20).

- ``proyecto``: un repo git sintético con ``menairos.toml``, un commit y, si se
  pide, la plantilla python-uv compuesta (``scripts/`` y ``plantillas.txt``).
- ``evento``: el JSON de un evento de Claude Code, como lo recibe un hook.
- ``ejecutar``: ``menairos.hooks.run`` con el evento y un entorno cerrado.
"""

import json
from pathlib import Path
from typing import Any

from ayuda_stacks import git

from menairos import hooks

TOML = """[menairos]
version = "3.0.0-dev"

[proyecto]
nombre = "demo"
repo = "ejemplo/demo"

[stack]
plantillas = ["base", "python-uv"]
"""


def proyecto(raiz: Path, toml: str = TOML) -> Path:
    """Un repo git con ``menairos.toml`` y un commit, en ``raiz``."""
    raiz.mkdir(parents=True, exist_ok=True)
    git(raiz, "init", "-q", "-b", "main")
    (raiz / "menairos.toml").write_text(toml, encoding="utf-8")
    git(raiz, "add", "-A")
    git(raiz, "commit", "-q", "-m", "inicio")
    return raiz


def evento(raiz: Path, nombre: str, **campos: Any) -> str:
    """El JSON de un evento ``nombre`` en ``raiz``."""
    return json.dumps(
        {
            "session_id": "s1",
            "cwd": str(raiz),
            "permission_mode": "default",
            "hook_event_name": nombre,
            **campos,
        }
    )


def ejecutar(nombre: str, crudo: str, entorno: dict[str, str] | None = None):
    """``hooks.run`` con un entorno cerrado (sin ``CLAUDE_PROJECT_DIR``)."""
    return hooks.run(nombre, crudo, entorno or {})
