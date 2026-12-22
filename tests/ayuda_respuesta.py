"""La respuesta del solucionador en bloques, escrita a partir de sus campos (#191).

Los tests describen cada veredicto como un diccionario, con las claves de la
respuesta, y esta ayuda lo escribe como lo escribiría el solucionador: un bloque
«## V1-R-01» por veredicto y una línea «clave: valor» por campo. No usa el código que
se prueba. Datos sintéticos.
"""

from collections.abc import Mapping
from typing import Any


def bloque(veredicto: Mapping[str, Any]) -> str:
    """Un veredicto: las líneas que siguen a un campo van sangradas con dos espacios."""
    lineas = [f"## {veredicto['id']}"]
    for clave, valor in veredicto.items():
        if clave == "id":
            continue
        if clave == "opciones":
            for opcion in valor:
                for parte, nombre in (
                    ("texto", "opcion"),
                    ("consecuencia", "consecuencia"),
                ):
                    if parte in opcion:
                        lineas += _campo(nombre, str(opcion[parte]))
        elif clave == "toca":
            lineas.append(f"toca: {', '.join(valor) or 'ninguna'}")
        else:
            lineas += _campo(clave, str(valor))
    return "\n".join(lineas)


def bloques(*veredictos: Mapping[str, Any]) -> str:
    """La respuesta entera: los bloques separados por una línea en blanco."""
    return "\n\n".join(bloque(v) for v in veredictos) + "\n"


def _campo(clave: str, valor: str) -> list[str]:
    primera, *resto = valor.split("\n")
    return [f"{clave}: {primera}".rstrip(), *(f"  {linea}" for linea in resto)]
