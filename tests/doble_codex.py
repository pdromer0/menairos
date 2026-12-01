"""Doble de ``codex``: un programa falso en un ``PATH`` cerrado.

Responde a ``codex login status`` y a ``codex exec`` como se le diga en cada
test, y anota cada llamada con su argv, su carpeta y lo que leyó por la entrada
estándar. El ``PATH`` solo tiene su carpeta: el ``codex`` de verdad no se puede
alcanzar.
"""

import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

_PROGRAMA = """#!{python}
import json, os, sys, time
from pathlib import Path

carpeta = Path({carpeta!r})
guion = json.loads((carpeta / "guion.json").read_text(encoding="utf-8"))
registro = carpeta / "llamadas.jsonl"
argv = sys.argv[1:]
anteriores = []
if registro.exists():
    anteriores = [json.loads(l) for l in registro.read_text().splitlines()]
entrada = sys.stdin.buffer.read().decode("utf-8")
salida = argv[argv.index("--output-last-message") + 1] if "exec" in argv else None
llamada = {{"argv": argv, "cwd": os.getcwd(), "entrada": entrada}}
with registro.open("a", encoding="utf-8") as f:
    f.write(json.dumps(llamada) + "\\n")
if argv[:2] == ["login", "status"]:
    print(guion["sesion_texto"])
    sys.exit(guion["sesion"])
n = sum(1 for a in anteriores if a["argv"][:1] == ["exec"])
respuesta = guion["respuestas"][n]
time.sleep(respuesta.get("tarda", 0))
if respuesta.get("informe") is not None:
    Path(salida).write_text(respuesta["informe"], encoding="utf-8")
print(respuesta.get("error", ""), file=sys.stderr)
sys.exit(respuesta.get("codigo", 0))
"""


@dataclass
class DobleCodex:
    """El doble ya instalado; :meth:`guion` dice qué responde."""

    carpeta: Path

    def guion(
        self,
        *respuestas: Mapping[str, Any],
        sesion: int = 0,
        sesion_texto: str = "Logged in",
    ) -> None:
        """Una respuesta por cada ``codex exec``: ``informe``, ``codigo``, ``error``."""
        datos = {
            "sesion": sesion,
            "sesion_texto": sesion_texto,
            "respuestas": list(respuestas),
        }
        (self.carpeta / "guion.json").write_text(json.dumps(datos), encoding="utf-8")

    @property
    def llamadas(self) -> list[dict[str, Any]]:
        registro = self.carpeta / "llamadas.jsonl"
        if not registro.exists():
            return []
        return [json.loads(linea) for linea in registro.read_text().splitlines()]

    def revisiones(self) -> list[dict[str, Any]]:
        return [c for c in self.llamadas if c["argv"][:1] == ["exec"]]

    def ordenes(self) -> list[Sequence[str]]:
        return [c["argv"][:2] for c in self.llamadas]


def instalar(carpeta: Path, monkeypatch: pytest.MonkeyPatch) -> DobleCodex:
    """Deja en el ``PATH`` solo el doble (y las herramientas de git que hagan falta)."""
    carpeta.mkdir(parents=True, exist_ok=True)
    programa = carpeta / "codex"
    texto = _PROGRAMA.format(python=sys.executable, carpeta=str(carpeta))
    programa.write_text(texto, encoding="utf-8")
    programa.chmod(0o755)
    monkeypatch.setenv("PATH", str(carpeta))
    return DobleCodex(carpeta)
