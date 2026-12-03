"""Tests del estado de las fases de /crear-spec (T-15, hito-0.md 4.2 y 4.6).

Es el modelo puro y su fichero `.menairos/estado-spec.toml`: dependencias entre
fases, cerrar, reabrir y leer y escribir con las mismas reglas. Datos sintéticos.
"""

import os
import tomllib
from pathlib import Path
from typing import Any

import pytest

from menairos import spec_state
from menairos.spec_state import (
    CLOSED,
    DONE,
    PENDING,
    STATE_FILE,
    TO_REVIEW,
    State,
    StateError,
)

# El cierre transitivo de DEPENDS_ON, calculado a mano y por separado (plan de T-15).
DEPENDIENTES = {
    1: (2, 3, 4, 5, 6, 7, 8),
    2: (3, 4, 5, 6, 7, 8),
    3: (4, 5, 6, 7, 8),
    4: (5, 6, 7, 8),
    5: (6, 7, 8),
    6: (8,),
    7: (8,),
    8: (),
}


def _cerradas(hasta: int = 8) -> State:
    estado = spec_state.new_state()
    for fase in range(1, hasta + 1):
        estado = spec_state.close(estado, fase, f"decidido en la fase {fase}")
    return estado


def _fases(estado: State, situacion: str) -> tuple[int, ...]:
    return estado.numbers(situacion)


# ── Dependencias ────────────────────────────────────────────────────────────


@pytest.mark.parametrize(("fase", "esperadas"), DEPENDIENTES.items())
def test_dependientes_de_cada_fase(fase: int, esperadas: tuple[int, ...]) -> None:
    assert spec_state.dependents(fase) == esperadas


def test_cambiar_el_stack_afecta_a_la_arquitectura_y_a_lo_que_se_apoya_en_ella() -> (
    None
):
    assert 5 in spec_state.dependents(4)


def test_ninguna_fase_depende_de_una_posterior() -> None:
    for fase, necesita in spec_state.DEPENDS_ON.items():
        assert all(n < fase for n in necesita)


def test_hay_ocho_fases_con_nombre_y_dependencias() -> None:
    assert set(spec_state.NAMES) == set(spec_state.DEPENDS_ON) == set(range(1, 9))


# ── Cerrar ──────────────────────────────────────────────────────────────────


def test_un_estado_nuevo_esta_en_la_fase_1_sin_nada_cerrado() -> None:
    estado = spec_state.new_state()
    assert estado.current == 1
    assert _fases(estado, PENDING) == tuple(range(1, 9))


def test_cerrar_avanza_la_fase_actual_y_guarda_el_resumen() -> None:
    estado = spec_state.close(spec_state.new_state(), 1, "una app de listas")
    assert estado.current == 2
    assert estado.phases[1].state == CLOSED
    assert estado.phases[1].summary == "una app de listas"


def test_cerradas_las_ocho_la_actual_es_la_nueve() -> None:
    assert _cerradas().current == DONE == 9


def test_no_se_puede_cerrar_una_fase_que_no_es_la_actual() -> None:
    with pytest.raises(StateError, match="la actual es la 1"):
        spec_state.close(spec_state.new_state(), 3, "salto")


def test_no_se_puede_cerrar_una_fase_ya_cerrada() -> None:
    with pytest.raises(StateError, match="ya está cerrada"):
        spec_state.close(_cerradas(2), 2, "otra vez")


@pytest.mark.parametrize("fase", [0, 9, -1, 100])
def test_una_fase_que_no_existe_es_un_error(fase: int) -> None:
    with pytest.raises(StateError, match="no existe"):
        spec_state.close(spec_state.new_state(), fase, "x")
    with pytest.raises(StateError, match="no existe"):
        spec_state.reopen(_cerradas(), fase)


@pytest.mark.parametrize(
    "resumen", ["", "   ", "dos\nlíneas", "con\x00nul", "con\tpestaña", "a\u2028b"]
)
def test_el_resumen_tiene_que_ser_una_linea_con_texto(resumen: str) -> None:
    with pytest.raises(StateError):
        spec_state.close(spec_state.new_state(), 1, resumen)


def test_cerrar_no_cambia_el_estado_de_partida() -> None:
    inicial = spec_state.new_state()
    spec_state.close(inicial, 1, "x")
    assert inicial.current == 1


# ── Reabrir ─────────────────────────────────────────────────────────────────


def test_reabrir_la_4_deja_la_4_pendiente_y_marca_5_a_8() -> None:
    estado = spec_state.reopen(_cerradas(), 4)
    assert estado.current == 4
    assert _fases(estado, PENDING) == (4,)
    assert _fases(estado, TO_REVIEW) == (5, 6, 7, 8)
    assert _fases(estado, CLOSED) == (1, 2, 3)
    assert all(estado.phases[n].because == (4,) for n in (5, 6, 7, 8))


def test_reabrir_conserva_lo_decidido_como_resumen_previo_y_el_motivo() -> None:
    estado = spec_state.reopen(_cerradas(), 4, "cambia el stack")
    fase = estado.phases[4]
    assert fase.previous_summary == "decidido en la fase 4"
    assert fase.reason == "cambia el stack"
    assert fase.summary == ""


@pytest.mark.parametrize(("fase", "marcadas"), DEPENDIENTES.items())
def test_reabrir_marca_exactamente_los_dependientes(
    fase: int, marcadas: tuple[int, ...]
) -> None:
    estado = spec_state.reopen(_cerradas(), fase)
    assert _fases(estado, TO_REVIEW) == marcadas
    assert _fases(estado, PENDING) == (fase,)


def test_solo_se_reabre_la_nombrada_las_dependientes_se_marcan() -> None:
    estado = spec_state.reopen(_cerradas(), 4)
    assert estado.phases[5].state == TO_REVIEW
    assert estado.phases[5].summary == "decidido en la fase 5"


def test_las_dependientes_pendientes_siguen_pendientes() -> None:
    estado = spec_state.reopen(_cerradas(5), 4)
    assert _fases(estado, TO_REVIEW) == (5,)
    assert _fases(estado, PENDING) == (4, 6, 7, 8)


def test_no_se_puede_reabrir_una_fase_pendiente() -> None:
    with pytest.raises(StateError, match="no hay nada que reabrir"):
        spec_state.reopen(_cerradas(3), 4)


def test_dos_reaperturas_acumulan_sus_causas() -> None:
    estado = spec_state.reopen(_cerradas(), 4)
    estado = spec_state.reopen(spec_state.close(estado, 4, "otra pila"), 3)
    assert estado.phases[5].because == (3, 4)
    assert estado.phases[4].state == TO_REVIEW
    assert estado.phases[4].because == (3,)
    assert estado.current == 3


def test_reabrir_una_fase_a_revisar_la_deja_pendiente() -> None:
    estado = spec_state.reopen(_cerradas(), 4)
    estado = spec_state.reopen(spec_state.close(estado, 4, "x"), 5)
    assert estado.phases[5].state == PENDING
    assert estado.phases[5].because == ()
    assert estado.phases[5].previous_summary == "decidido en la fase 5"
    assert _fases(estado, TO_REVIEW) == (6, 7, 8)


def test_reabrir_la_ultima_no_marca_nada() -> None:
    estado = spec_state.reopen(_cerradas(), 8)
    assert _fases(estado, TO_REVIEW) == ()
    assert estado.current == 8


def test_volver_a_cerrar_una_fase_a_revisar_limpia_la_marca() -> None:
    estado = spec_state.reopen(_cerradas(), 4)
    estado = spec_state.close(estado, 4, "nuevo stack")
    assert estado.current == 5
    estado = spec_state.close(estado, 5, "nueva arquitectura")
    assert estado.phases[5].state == CLOSED
    assert estado.phases[5].because == ()
    assert _fases(estado, TO_REVIEW) == (6, 7, 8)


def test_hay_que_revisar_las_fases_en_orden() -> None:
    estado = spec_state.close(spec_state.reopen(_cerradas(), 4), 4, "x")
    with pytest.raises(StateError, match="la actual es la 5"):
        spec_state.close(estado, 7, "salto")


def test_cortada_la_sesion_se_retoma_desde_la_ultima_fase_cerrada() -> None:
    # 4.6: lo cerrado no se pierde; la actual es la primera sin cerrar.
    estado = _cerradas(4)
    assert estado.current == 5
    assert _fases(estado, CLOSED) == (1, 2, 3, 4)


def test_el_motivo_tambien_tiene_que_ser_una_linea() -> None:
    with pytest.raises(StateError, match="el motivo"):
        spec_state.reopen(_cerradas(), 4, "dos\nlíneas")


# ── Leer y escribir ─────────────────────────────────────────────────────────


def test_el_texto_del_fichero_es_toml_y_se_lee_igual(tmp_path: Path) -> None:
    estado = spec_state.reopen(_cerradas(), 4, 'motivo con "comillas" y \\ y ñ')
    texto = spec_state.dump(estado)
    datos = tomllib.loads(texto)
    assert datos["version"] == 1
    assert datos["fase_actual"] == 4
    assert datos["fase"]["5"] == {
        "estado": "a_revisar",
        "resumen": "decidido en la fase 5",
        "por": [4],
    }
    spec_state.write(tmp_path, estado)
    assert spec_state.read(tmp_path) == estado


def test_el_estado_nuevo_se_escribe_y_se_lee(tmp_path: Path) -> None:
    spec_state.write(tmp_path, spec_state.new_state())
    assert (tmp_path / STATE_FILE).read_text(encoding="utf-8").endswith("\n")
    assert spec_state.read(tmp_path) == spec_state.new_state()
    assert spec_state.exists(tmp_path)


def test_sin_fichero_se_dice_que_lo_crea_spec_nuevo(tmp_path: Path) -> None:
    assert not spec_state.exists(tmp_path)
    with pytest.raises(StateError, match="spec nuevo"):
        spec_state.read(tmp_path)


# ── La sesión abierta en otra carpeta (#61) ─────────────────────────────────


def _proyecto(carpeta: Path) -> Path:
    carpeta.mkdir(parents=True)
    spec_state.write(carpeta, spec_state.new_state())
    return carpeta


def _mensaje(raiz: Path) -> str:
    with pytest.raises(StateError) as error:
        spec_state.read(raiz)
    return str(error.value)


SIN_PROYECTO = f"no existe {STATE_FILE}: lo crea «menairos spec nuevo»"


def test_sin_proyecto_cerca_el_mensaje_es_el_de_siempre(tmp_path: Path) -> None:
    (tmp_path / "otra").mkdir()
    assert _mensaje(tmp_path) == SIN_PROYECTO


def test_la_sesion_en_la_carpeta_padre_dice_donde_esta_el_proyecto(
    tmp_path: Path,
) -> None:
    """Lo que pasa tras `spec nuevo NOMBRE` si no se entra en la carpeta."""
    proyecto = _proyecto(tmp_path / "mi-producto")
    mensaje = _mensaje(tmp_path)
    assert mensaje.startswith(SIN_PROYECTO + ". El proyecto está en ")
    assert f"«{proyecto.resolve()}» (dentro de esta carpeta)" in mensaje
    assert "abre Claude Code dentro de esa carpeta o usa --raiz" in mensaje


def test_la_sesion_dentro_del_proyecto_pero_en_otra_carpeta_tambien(
    tmp_path: Path,
) -> None:
    proyecto = _proyecto(tmp_path / "mi-producto")
    (proyecto / "docs").mkdir()
    mensaje = _mensaje(proyecto / "docs")
    assert f"«{proyecto.resolve()}» (la carpeta que contiene esta)" in mensaje


def test_la_carpeta_con_su_estado_no_da_pista_ni_error(tmp_path: Path) -> None:
    proyecto = _proyecto(tmp_path / "mi-producto")
    assert spec_state.read(proyecto) == spec_state.new_state()


def test_las_carpetas_ocultas_no_cuentan(tmp_path: Path) -> None:
    _proyecto(tmp_path / ".oculta")
    assert _mensaje(tmp_path) == SIN_PROYECTO


def test_solo_se_nombran_tres_proyectos(tmp_path: Path) -> None:
    for nombre in "abcde":
        _proyecto(tmp_path / nombre)
    mensaje = _mensaje(tmp_path)
    assert all(f"«{tmp_path.resolve() / n}»" in mensaje for n in "abc")
    assert not any(f"«{tmp_path.resolve() / n}»" in mensaje for n in "de")
    assert "y 2 más" in mensaje


def test_la_pista_no_cambia_el_codigo_de_salida(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    from menairos.cli import main

    proyecto = _proyecto(tmp_path / "mi-producto")
    assert main(["spec", "estado", "--raiz", str(tmp_path)]) == 2
    error = capsys.readouterr().err
    assert "menairos spec estado: error: no existe" in error
    assert str(proyecto.resolve()) in error
    assert main(["spec", "estado", "--raiz", str(proyecto)]) == 0


def test_un_resumen_con_unicode_se_guarda_tal_cual(tmp_path: Path) -> None:
    estado = spec_state.close(spec_state.new_state(), 1, "reseñas 📚 de «libros»")
    spec_state.write(tmp_path, estado)
    assert "📚" in (tmp_path / STATE_FILE).read_text(encoding="utf-8")
    assert spec_state.read(tmp_path).phases[1].summary == "reseñas 📚 de «libros»"


def test_escribir_no_deja_ficheros_temporales(tmp_path: Path) -> None:
    spec_state.write(tmp_path, _cerradas())
    assert sorted(p.name for p in (tmp_path / ".menairos").iterdir()) == [
        "estado-spec.toml"
    ]


def test_un_fallo_al_escribir_deja_el_fichero_anterior_y_sin_temporales(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    antes = spec_state.new_state()
    spec_state.write(tmp_path, antes)
    texto = (tmp_path / STATE_FILE).read_text(encoding="utf-8")

    def falla(origen: Any, destino: Any) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", falla)
    with pytest.raises(StateError, match="no se puede escribir"):
        spec_state.write(tmp_path, _cerradas())
    assert (tmp_path / STATE_FILE).read_text(encoding="utf-8") == texto
    assert sorted(p.name for p in (tmp_path / ".menairos").iterdir()) == [
        "estado-spec.toml"
    ]


# Dos ficheros escritos a mano, sin pasar por el código que se prueba: así una versión
# incorrecta de `spec_state` falla en un test y no al reunir los casos.
TRES_CERRADAS = """\
version = 1
fase_actual = 4

[fase.1]
estado = "cerrada"
resumen = "decidido en la fase 1"

[fase.2]
estado = "cerrada"
resumen = "decidido en la fase 2"

[fase.3]
estado = "cerrada"
resumen = "decidido en la fase 3"

[fase.4]
estado = "pendiente"

[fase.5]
estado = "pendiente"

[fase.6]
estado = "pendiente"

[fase.7]
estado = "pendiente"

[fase.8]
estado = "pendiente"
"""

CUATRO_REABIERTA = """\
version = 1
fase_actual = 4

[fase.1]
estado = "cerrada"
resumen = "decidido en la fase 1"

[fase.2]
estado = "cerrada"
resumen = "decidido en la fase 2"

[fase.3]
estado = "cerrada"
resumen = "decidido en la fase 3"

[fase.4]
estado = "pendiente"
resumen_previo = "decidido en la fase 4"

[fase.5]
estado = "a_revisar"
resumen = "decidido en la fase 5"
por = [4]

[fase.6]
estado = "a_revisar"
resumen = "decidido en la fase 6"
por = [4]

[fase.7]
estado = "a_revisar"
resumen = "decidido en la fase 7"
por = [4]

[fase.8]
estado = "a_revisar"
resumen = "decidido en la fase 8"
por = [4]
"""


def _datos(texto: str = TRES_CERRADAS) -> dict[str, Any]:
    return tomllib.loads(texto)


def test_los_datos_de_un_estado_valido_se_aceptan() -> None:
    assert spec_state.parse(_datos()).current == 4
    reabierta = spec_state.parse(_datos(CUATRO_REABIERTA))
    assert reabierta.numbers(TO_REVIEW) == (5, 6, 7, 8)


def _sin(clave: str) -> dict[str, Any]:
    datos = _datos()
    del datos[clave]
    return datos


def _con(cambio: dict[str, Any]) -> dict[str, Any]:
    datos = _datos()
    datos.update(cambio)
    return datos


def _fase(numero: int, **cambios: Any) -> dict[str, Any]:
    datos = _datos(CUATRO_REABIERTA)
    datos["fase"][str(numero)].update(cambios)
    return datos


def _sin_clave_de_fase(numero: int, clave: str) -> dict[str, Any]:
    datos = _datos(CUATRO_REABIERTA)
    del datos["fase"][str(numero)][clave]
    return datos


@pytest.mark.parametrize(
    ("datos", "mensaje"),
    [
        (_con({"extra": 1}), "clave desconocida: «extra»"),
        (_sin("version"), "«version»"),
        (_con({"version": 2}), "«version»"),
        (_con({"version": True}), "«version»"),
        (_sin("fase"), "«fase»"),
        (_con({"fase": {"1": {"estado": "pendiente"}}}), "las fases 1 a 8"),
        (_con({"fase": []}), "las fases 1 a 8"),
        (_sin("fase_actual"), "«fase_actual»"),
        (_con({"fase_actual": 2}), "tendría que ser 4"),
        (_con({"fase_actual": True}), "«fase_actual»"),
        (_con({"fase_actual": "4"}), "«fase_actual»"),
        (_fase(1, estado="abierta"), "«fase.1.estado»"),
        (_fase(1, estado=1), "«fase.1.estado»"),
        (_fase(1, extra="x"), "«fase.1»: clave desconocida"),
        (_fase(1, resumen="   "), "«fase.1.resumen»"),
        (_fase(1, resumen=3), "«fase.1.resumen» tiene que ser un texto"),
        (_sin_clave_de_fase(1, "resumen"), "«fase.1» no tiene «resumen»"),
        (_fase(1, por=[2]), "está cerrada y no lleva «por»"),
        (_sin_clave_de_fase(5, "por"), "le falta «por»"),
        (_fase(5, por=[]), "«fase.5.por»"),
        (_fase(5, por=[4, 4]), "«fase.5.por»"),
        (_fase(5, por=[8, 4]), "«fase.5.por»"),
        (_fase(5, por=[9]), "«fase.5.por»"),
        (_fase(5, por=[True]), "«fase.5.por»"),
        (_fase(5, por="4"), "«fase.5.por»"),
        (_fase(5, por=[6]), "de la que no depende"),
        (_fase(5, resumen_previo="x"), "no lleva «resumen_previo»"),
        (_fase(4, resumen="x"), "pendiente y no lleva"),
        (_fase(4, por=[3]), "pendiente y no lleva"),
        (_fase(4, motivo="a\nb"), "«fase.4.motivo»"),
    ],
)
def test_un_estado_que_rompe_una_regla_se_rechaza(
    datos: dict[str, Any], mensaje: str
) -> None:
    with pytest.raises(StateError, match=mensaje):
        spec_state.parse(datos)


def test_un_toml_roto_se_dice(tmp_path: Path) -> None:
    (tmp_path / ".menairos").mkdir()
    (tmp_path / STATE_FILE).write_text("version = [", encoding="utf-8")
    with pytest.raises(StateError, match="no es un TOML válido"):
        spec_state.read(tmp_path)


def test_un_fichero_que_no_es_utf8_se_dice(tmp_path: Path) -> None:
    (tmp_path / ".menairos").mkdir()
    (tmp_path / STATE_FILE).write_bytes(b"\xff\xfe")
    with pytest.raises(StateError, match="no es UTF-8"):
        spec_state.read(tmp_path)


def test_el_estado_no_se_puede_leer_si_es_una_carpeta(tmp_path: Path) -> None:
    (tmp_path / STATE_FILE).mkdir(parents=True)
    with pytest.raises(StateError, match="no se puede leer"):
        spec_state.read(tmp_path)
