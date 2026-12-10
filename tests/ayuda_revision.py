"""Ayudas de los tests de la revisión de /validar-spec: informes sintéticos."""

from collections.abc import Sequence
from pathlib import Path

SECCIONES = (
    "Bloqueantes",
    "Mejoras",
    "Preguntas para Pedro",
    "Predicción de paradas",
)
INFORME = "docs/specs/revision-hito-1.md"


def hallazgo(
    numero: int,
    estado: str = "abierto",
    documento: str = "docs/specs/hito-1.md",
    cambio: str = "Decirlo igual en los dos sitios.",
) -> str:
    """Un hallazgo con la forma del formato, en dos líneas."""
    return (
        f"- **R-{numero:02d}** · `{documento}` § Objetivo — Algo no cuadra.\n"
        f"  **Cambio:** {cambio} **Estado:** {estado}"
    )


def parada(numero: int, estado: str = "abierto") -> str:
    """Una parada como las pide el prompt: con su pregunta para Pedro."""
    return hallazgo(
        numero, estado, cambio="¿Qué valor usamos? Recomiendo el de la especificación."
    )


def secciones(*contenidos: Sequence[str]) -> str:
    """Las cuatro secciones: cada argumento, los hallazgos de una (o «Ninguno.»)."""
    completos = [*contenidos, *([()] * (len(SECCIONES) - len(contenidos)))]
    partes = [
        f"## {nombre}\n\n" + ("\n".join(items) if items else "Ninguno.") + "\n"
        for nombre, items in zip(SECCIONES, completos, strict=True)
    ]
    return "\n".join(partes)


def informe(*contenidos: Sequence[str], ronda: int = 1) -> str:
    """El fichero del informe, con su título y su cabecera."""
    return (
        "# Revisión del hito 1 — Primer hito\n\n"
        f"> **Estado:** 2026-12-01, ronda {ronda}. La escribe el revisor.\n\n"
        + secciones(*contenidos)
    )


def escribir(raiz: Path, texto: str) -> Path:
    ruta = raiz / INFORME
    ruta.write_text(texto, encoding="utf-8")
    return ruta
