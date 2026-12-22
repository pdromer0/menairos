"""Demo del H2, paso servicios: la base de datos con Docker, si entró (T-21).

«Si Docker entra, el back usa una base de datos con Docker en el CI y en la sesión; si
no, el acta dice que no aplica» (``hito-2.md``, «Validación funcional»). Docker no entra
si T-20 se cerró como no planificada por el resultado de T-03: entonces, contra la demo,
el acta se escribe como «no aplica», diga lo que diga la anterior («La demo»). Solo se
lee el estado del issue de T-20.

La comprobación con Docker no se escribe: en el H2 no entró, y la escribirá quien lo
traiga (``docs/hitos.md``, «Más adelante»). Si se llega a lanzar, el acta sale
``falla``.
"""

import ayuda_actas
import pytest
from ayuda_h2 import TOPE, Comprobacion, lanzar

from menairos.github import GitHub

PASO = "servicios"


def comprobar(gh: GitHub) -> Comprobacion:
    del gh
    return Comprobacion(
        resultado="falla",
        enlaces=[],
        detalle=[
            "T-20 no está cerrada como no planificada, y la comprobación con "
            "Docker no existe: la escribe quien traiga los servicios."
        ],
    )


@pytest.mark.contra_la_demo
@pytest.mark.timeout(TOPE)
def test_contra_la_demo() -> None:
    lanzar(PASO, comprobar)


def test_el_acta_pasa_en_local() -> None:
    veredicto = ayuda_actas.veredicto_local(PASO, ayuda_actas.leer(PASO))
    assert veredicto.pasa, veredicto.dice
