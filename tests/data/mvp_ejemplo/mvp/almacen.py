"""Guarda el total del día en un fichero de texto (MVP de ejemplo)."""

from pathlib import Path

FICHERO = Path("vasos.txt")


def guardar(total: int) -> None:
    """Escribe el total del día."""
    FICHERO.write_text(f"{total}\n", encoding="utf-8")
