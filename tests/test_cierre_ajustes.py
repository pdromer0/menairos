"""Tests de los ajustes de menairos.toml que acepta Pedro (T-18, R-04).

El formato de la línea del informe y el escritor por líneas: cambia solo la
clave aceptada, deja el resto del fichero como estaba y nunca lo deja fuera de
su esquema. Los datos son sintéticos.
"""

import pytest

from menairos import closing_adjustments as ca

TOML = """\
# Configuración de prueba
[menairos]
version = "3.0.0"

[proyecto]
nombre = "ejemplo"
repo = "ejemplo/ejemplo"

[stack]
plantillas = ["base"]

[guardarrailes]
sesiones_por_tarea = 8  # el de siempre
repaso_horas = 3

[modo]
defecto = "automatico"
"""


def test_la_linea_del_informe_y_su_lectura() -> None:
    ajuste = ca.Adjustment("A1", "guardarrailes.sesiones_por_tarea", 10)
    linea = ajuste.line()
    assert linea == (
        "- `A1` · `guardarrailes.sesiones_por_tarea` = 10 <!-- menairos:ajuste "
        "id=A1 clave=guardarrailes.sesiones_por_tarea valor=10 -->"
    )
    assert ca.read_line(linea) == ajuste
    aceptado = ca.Adjustment("A2", "modo.defecto", "manual", ca.ACCEPTED)
    assert ca.read_line(aceptado.line()) == aceptado
    assert " · aceptado <!--" in aceptado.line()


@pytest.mark.parametrize(
    "linea",
    [
        "- `A1` · `modo.defecto` = 10 <!-- menairos:ajuste id=A1 clave=modo.defecto "
        'valor="manual" -->',
        "- `A1` · `modo.defecto` = 10 <!-- menairos:ajuste id=A2 clave=modo.defecto "
        "valor=10 -->",
        "- `A1` · `modo` = 10 <!-- menairos:ajuste id=A1 clave=modo valor=10 -->",
    ],
)
def test_una_linea_que_no_cuadra_con_su_marca_es_un_error(linea: str) -> None:
    with pytest.raises(ca.AdjustmentError):
        ca.read_line(linea)


@pytest.mark.parametrize("valor", [1.5, True, 7, "sonnet", "claude-opus-5-5"])
def test_los_valores_escalares_se_escriben_y_se_leen(valor: ca.Scalar) -> None:
    assert ca.read_value(ca.toml_value(valor)) == valor


@pytest.mark.parametrize("valor", ["con espacios", "", float("nan"), [1], {"a": 1}])
def test_lo_que_no_es_un_escalar_corto_no_se_escribe(valor: object) -> None:
    with pytest.raises(ca.AdjustmentError):
        ca.toml_value(valor)


def test_cambia_la_linea_de_su_clave_y_nada_mas() -> None:
    ajuste = ca.Adjustment("A1", "guardarrailes.sesiones_por_tarea", 10)
    assert ca.apply(TOML, [ajuste]) == TOML.replace(
        "sesiones_por_tarea = 8  # el de siempre", "sesiones_por_tarea = 10"
    )


def test_una_clave_que_falta_se_anade_al_final_de_su_tabla() -> None:
    ajuste = ca.Adjustment("A1", "guardarrailes.sesiones_dia", 12)
    assert ca.apply(TOML, [ajuste]) == TOML.replace(
        "repaso_horas = 3\n", "repaso_horas = 3\nsesiones_dia = 12\n"
    )


def test_una_tabla_que_falta_se_crea() -> None:
    ajuste = ca.Adjustment("A1", "guardarrailes.timeout_min.implementacion", 60)
    assert ca.apply(TOML, [ajuste]) == (
        TOML + "\n[guardarrailes.timeout_min]\nimplementacion = 60\n"
    )


def test_una_clave_en_una_tabla_en_linea_no_se_toca() -> None:
    toml = TOML.replace("repaso_horas = 3", "timeout_min = { implementacion = 90 }")
    ajuste = ca.Adjustment("A1", "guardarrailes.timeout_min.implementacion", 60)
    with pytest.raises(ca.AdjustmentError):
        ca.apply(toml, [ajuste])


def test_un_ajuste_que_deja_el_fichero_fuera_de_su_esquema_no_se_aplica() -> None:
    for ajuste in (
        ca.Adjustment("A1", "modo.defecto", "rapido"),
        ca.Adjustment("A1", "guardarrailes.sesiones_por_tarea", -1),
        ca.Adjustment("A1", "guardarrailes.clave_que_no_existe", 1),
    ):
        with pytest.raises(ca.AdjustmentError, match="esquema"):
            ca.apply(TOML, [ajuste])


def test_el_cambio_tiene_que_ser_exactamente_el_aceptado() -> None:
    """La comprobación que reutiliza --aprobar (T-19): ni más ni menos."""
    uno = ca.Adjustment("A1", "guardarrailes.sesiones_por_tarea", 10)
    otro = ca.Adjustment("A2", "guardarrailes.repaso_horas", 4)
    bueno = ca.apply(TOML, [uno])
    assert ca.change_problems(TOML, bueno, [uno]) == []
    de_mas = ca.apply(TOML, [uno, otro])
    assert ca.change_problems(TOML, de_mas, [uno])
    assert ca.change_problems(TOML, bueno, [uno, otro])
    assert ca.change_problems(TOML, TOML, [uno])


def test_la_nota_del_piloto_va_en_la_linea_y_en_la_marca() -> None:
    """T-19 (R-21): la propuesta de política del primer hito del piloto."""
    ajuste = ca.Adjustment(
        "A1", "autonomia.criticas_pasan_por_pedro", False, pilot=True
    )
    linea = ajuste.line()
    assert linea == (
        "- `A1` · `autonomia.criticas_pasan_por_pedro` = false · no aplicable en el "
        "piloto <!-- menairos:ajuste id=A1 clave=autonomia.criticas_pasan_por_pedro "
        "valor=false nota=piloto -->"
    )
    assert ca.read_line(linea) == ajuste
    rechazado = ca.Adjustment(
        "A1", "autonomia.criticas_pasan_por_pedro", False, ca.REJECTED, pilot=True
    )
    assert ca.read_line(rechazado.line()) == rechazado
    # La nota visible sin su marca (o al revés) no cuadra.
    with pytest.raises(ca.AdjustmentError):
        ca.read_line(linea.replace(" nota=piloto", ""))
