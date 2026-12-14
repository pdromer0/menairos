"""Comprobación sembrada de la demo: ninguna tarea del hito implementa `agrupar`."""

from menairos_demo_h1.agrupar import agrupar


def test_agrupar_cuenta_por_clave() -> None:
    assert agrupar(["a", "b", "a"]) == {"a": 2, "b": 1}


def test_agrupar_sin_valores_da_un_diccionario_vacio() -> None:
    assert agrupar([]) == {}
