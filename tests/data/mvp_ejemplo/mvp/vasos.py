"""Apunta los vasos de agua de cada día (MVP de ejemplo)."""

import sys


def apuntar(total: int, cantidad: int = 1) -> int:
    """El total de vasos tras apuntar ``cantidad`` más."""
    return total + cantidad


if __name__ == "__main__":
    print(apuntar(0, int(sys.argv[1]) if len(sys.argv) > 1 else 1))
