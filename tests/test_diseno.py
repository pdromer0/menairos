"""Tests de `docs/diseno.md` (T-01 del H1): sigue la plantilla que comprueba la CLI.

Lección de la especificación del H1: con «1. Arquitectura», «8. Riesgos»… y sin
«Datos» ni «Entornos», `/crear-spec` no podía reabrir sus fases 4 a 6.
"""

from pathlib import Path

import pytest

from menairos.spec_phases import check_phase

RAIZ = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("fase", [4, 5, 6])
def test_las_fases_del_diseno_cierran_sobre_el_repo(fase: int) -> None:
    assert check_phase(RAIZ, fase, 1) == []
