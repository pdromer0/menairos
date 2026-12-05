"""Tests de `docs/diseno.md` (T-01 del H1): sigue la plantilla que comprueba la CLI.

Lección de la especificación del H1: con «1. Arquitectura», «8. Riesgos»… y sin
«Datos» ni «Entornos», `/crear-spec` no podía reabrir sus fases 4 a 6.
"""

import re
import subprocess
from pathlib import Path

import pytest

from menairos.spec_phases import check_phase

RAIZ = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("fase", [4, 5, 6])
def test_las_fases_del_diseno_cierran_sobre_el_repo(fase: int) -> None:
    assert check_phase(RAIZ, fase, 1) == []


# Una cita de diseno.md por el número de sección que tenía antes de T-01 (con o
# sin «§», o un ancla que empieza por un número): ahora se citan por su nombre. Solo ve
# el número detrás del nombre; «los comandos de 2.1 de diseno.md» se revisa a mano.
_CITA_POR_NUMERO = re.compile(
    r"dise(?:no\.md|ño)`*\)?,? ?(?:§ ?|sección |secciones )?\d+(?:\.\d+)?(?!\d)"
    r"|diseno\.md#\d"
)

# Registros históricos y la especificación del H1: dicen lo que valía cuando se
# escribieron, y editarlos movería las huellas de sus tareas. El ADR 0017, sustituido,
# solo cambió su estado.
_HISTORICOS = (
    "docs/specs/hito-0/",
    "docs/specs/hito-0.tareas.yaml",
    "docs/specs/hito-1.md",
    "docs/specs/hito-1.tareas.yaml",
    "docs/specs/hito-1-notas.md",
    "docs/specs/hito-1-preparacion.md",
    "docs/specs/revision-hito-1.md",
    "docs/decisiones/0017-",
)
_EXTENSIONES = {".md", ".py", ".yaml", ".yml", ".toml", ".json", ".sh"}


def _ficheros_vivos() -> list[Path]:
    salida = subprocess.run(
        ["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True
    ).stdout
    rutas = [r for r in salida.splitlines() if Path(r).suffix in _EXTENSIONES]
    return [RAIZ / r for r in rutas if not r.startswith(_HISTORICOS)]


def test_nadie_cita_diseno_por_un_numero_de_seccion() -> None:
    citas = [
        f"{ruta.relative_to(RAIZ)}:{n}: {encontrada[0]}"
        for ruta in _ficheros_vivos()
        if ruta.is_file()
        for n, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), 1)
        if (encontrada := _CITA_POR_NUMERO.search(linea))
    ]
    assert citas == []
