"""Ayudas de los tests de la demo del H1: la semilla del mini-hito sintético.

La semilla es lo que se superpone al esqueleto de ``menairos spec nuevo`` para crear la
especificación de ``menairos-demo-h1`` (T-20). Datos sintéticos.
"""

import shutil
import tomllib
from pathlib import Path
from typing import Any

import yaml
from ayuda_spec import proyecto

SEMILLA = Path(__file__).parent / "demo" / "datos" / "menairos-demo-h1"
TAREAS = "docs/specs/hito-1.tareas.yaml"
HITO = "docs/specs/hito-1.md"
SEMBRADA = "aceptacion/test_agrupar.py"
SUFIJO = ".plantilla"
"""Los ficheros de Python de la semilla llevan este sufijo: ni pytest ni pyright de
Menairos pueden verlos como suyos. ``con_semilla`` lo quita al copiarlos."""


def con_semilla(raiz: Path) -> Path:
    """Un proyecto recién creado con la semilla de la demo encima."""
    proyecto(raiz)
    shutil.copytree(SEMILLA, raiz, dirs_exist_ok=True)
    for ruta in sorted(raiz.rglob(f"*{SUFIJO}")):
        ruta.rename(ruta.with_name(ruta.name.removesuffix(SUFIJO)))
    return raiz


def tareas(raiz: Path) -> list[dict[str, Any]]:
    documento = yaml.safe_load((raiz / TAREAS).read_text(encoding="utf-8"))
    return list(documento["tareas"])


def configuracion(raiz: Path) -> dict[str, Any]:
    return tomllib.loads((raiz / "menairos.toml").read_text(encoding="utf-8"))
