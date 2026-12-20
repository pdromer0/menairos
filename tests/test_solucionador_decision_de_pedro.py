"""Tests de lo que el bucle le da al solucionador tras las respuestas de Pedro (T-08):
su decisión, que escribe en los documentos sin volver a decidirla. Datos sintéticos.
"""

import json
from typing import Any

import pytest

from menairos import spec_solver
from menairos.spec_review_rounds import ReviewRefused

DECISION = "Decisión de Pedro (responde): opción b) Empieza vacío."


def _hallazgo(numero: int, **extra: Any) -> dict[str, Any]:
    return {
        "id": f"V1-R-{numero:02d}",
        "bloqueante": None,
        "documento": "docs/specs/hito-1.md",
        "seccion": "Objetivo",
        "problema": "Algo no cuadra.",
        "cambio": DECISION,
        "estado": "abierto",
        **extra,
    }


def _leer(*hallazgos: dict[str, Any]) -> tuple[spec_solver.Finding, ...]:
    return spec_solver.read_findings(json.dumps({"hallazgos": list(hallazgos)}))


def _veredicto(numero: int, estado: str, clase: str = "opciones") -> dict[str, Any]:
    return {
        "id": f"V1-R-{numero:02d}",
        "clase": clase,
        "estado": estado,
        "decision": "Escrito en «Objetivo».",
        "apoyo": "Lo decidió Pedro en su respuesta.",
    }


def _comprobar(
    hallazgos: tuple[spec_solver.Finding, ...], *veredictos: dict[str, Any]
) -> spec_solver.Answer:
    texto = json.dumps({"hallazgos": list(veredictos)}, ensure_ascii=False)
    return spec_solver.check_answer(texto, hallazgos, loop=True)


def test_la_decision_de_pedro_llega_al_solucionador_y_se_lee_de_vuelta() -> None:
    (leido,) = _leer(_hallazgo(1, decision_de_pedro=DECISION))
    assert leido.pedro_decision == DECISION
    assert leido.as_json()["decision_de_pedro"] == DECISION
    (otro,) = _leer(_hallazgo(1))
    assert otro.pedro_decision is None
    assert "decision_de_pedro" not in otro.as_json()


@pytest.mark.parametrize("valor", ["", "   ", 3, None, ["x"]])
def test_una_decision_de_pedro_vacia_o_que_no_es_un_texto_es_un_error(
    valor: object,
) -> None:
    with pytest.raises(spec_solver.FindingsInvalid) as error:
        _leer(_hallazgo(1, decision_de_pedro=valor))
    assert "«decision_de_pedro» es un texto que no está vacío" in str(error.value)


@pytest.mark.parametrize("estado", ["resuelto", "descartado"])
@pytest.mark.parametrize("clase", ["opciones", "riesgo", "duda", "refuerza", "mejora"])
def test_lo_que_decidio_pedro_se_escribe_o_se_descarta_sea_cual_sea_su_clase(
    estado: str, clase: str
) -> None:
    hallazgos = _leer(_hallazgo(1, decision_de_pedro=DECISION))
    respuesta = _comprobar(hallazgos, _veredicto(1, estado, clase))
    assert respuesta.verdicts[0].state == estado


def test_lo_que_decidio_pedro_no_vuelve_a_pedro() -> None:
    hallazgos = _leer(_hallazgo(1, decision_de_pedro=DECISION))
    contexto = {
        "contexto": "Ya lo decidió.",
        "opciones": [
            {"texto": "a) Una", "consecuencia": "x"},
            {"texto": "b) Otra", "consecuencia": "y"},
        ],
        "recomendacion": "a), porque sí.",
    }
    with pytest.raises(ReviewRefused) as error:
        _comprobar(hallazgos, _veredicto(1, "de-pedro") | contexto)
    assert "Pedro ya lo decidió" in "\n".join(error.value.problems)


def test_sin_su_decision_una_clase_de_pedro_sigue_sin_poder_resolverse() -> None:
    hallazgos = _leer(_hallazgo(1))
    with pytest.raises(ReviewRefused) as error:
        _comprobar(hallazgos, _veredicto(1, "resuelto", "opciones"))
    assert "«opciones» es de Pedro" in "\n".join(error.value.problems)


def test_lo_que_decidio_pedro_no_cuenta_en_el_tope_de_mejoras() -> None:
    hallazgos = _leer(*(_hallazgo(n, decision_de_pedro=DECISION) for n in range(1, 8)))
    respuesta = _comprobar(
        hallazgos, *(_veredicto(n, "resuelto", "mejora") for n in range(1, 8))
    )
    assert respuesta.accepted_improvements == 7
    # Las suyas, en cambio, siguen topadas en cinco.
    suyos = _leer(*(_hallazgo(n) for n in range(1, 8)))
    with pytest.raises(ReviewRefused) as error:
        _comprobar(suyos, *(_veredicto(n, "resuelto", "mejora") for n in range(1, 8)))
    assert "acepta 7 mejoras" in "\n".join(error.value.problems)
