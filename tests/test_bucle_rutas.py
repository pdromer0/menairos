"""Tests de los ficheros del bucle de /validar-spec (#213): el encargo se escribe en
`.cache/menairos/bucle/` y la respuesta solo vale si viene del fichero que dio
`siguiente` para ese paso. Datos sintéticos."""

import json
from pathlib import Path
from typing import Any

import pytest
from ayuda_bucle import (
    DOC,
    arreglar,
    crear_raiz,
    de_pedro,
    empezar,
    estado_bucle,
    hallazgo,
    limpio,
    orden,
    respuesta,
    revision,
    suyo,
    ultimo_mensaje,
)

from menairos import spec_loop_run


@pytest.fixture
def raiz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return crear_raiz(tmp_path, monkeypatch)


def _siguiente(raiz: Path, capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert codigo == 0, datos
    return datos


def _escribir(raiz: Path, ruta: str, texto: str) -> Path:
    fichero = raiz / ruta
    fichero.write_text(texto, encoding="utf-8")
    return fichero


def _con_de(
    raiz: Path, capsys: pytest.CaptureFixture[str], que: str, fichero: Path
) -> tuple[int, dict[str, Any]]:
    return orden(raiz, capsys, que, "--de", str(fichero))


def _hasta_clasificar(raiz: Path, capsys: pytest.CaptureFixture[str]) -> None:
    empezar(raiz, capsys)
    datos = _siguiente(raiz, capsys)
    codigo, datos = _con_de(
        raiz,
        capsys,
        "revision",
        _escribir(raiz, datos["respuesta"], revision([hallazgo(1)])),
    )
    assert (codigo, datos["paso"]) == (0, "clasificar")


# ── Las rutas que da `siguiente` ────────────────────────────────────────────


def test_siguiente_escribe_el_encargo_y_da_la_ruta_de_su_respuesta(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    datos = _siguiente(raiz, capsys)
    assert (
        datos["encargo_fichero"] == ".cache/menairos/bucle/V1-r1-revisar-1-encargo.md"
    )
    assert datos["respuesta"] == ".cache/menairos/bucle/V1-r1-revisar-1-respuesta.md"
    escrito = (raiz / datos["encargo_fichero"]).read_text(encoding="utf-8")
    assert escrito == datos["encargo"]
    assert not (raiz / datos["respuesta"]).exists()


def test_cada_paso_de_la_vuelta_tiene_sus_rutas(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_clasificar(raiz, capsys)
    clasificar = _siguiente(raiz, capsys)
    assert clasificar["respuesta"].endswith("V1-r1-clasificar-1-respuesta.md")
    _con_de(
        raiz,
        capsys,
        "solucion",
        _escribir(raiz, clasificar["respuesta"], respuesta(suyo("V1-R-01"))),
    )
    aplicar = _siguiente(raiz, capsys)
    assert aplicar["accion"] == "aplicar"
    assert aplicar["respuesta"].endswith("V1-r1-aplicar-1-respuesta.md")
    assert aplicar["encargo_fichero"] != clasificar["encargo_fichero"]


def test_llamar_dos_veces_a_siguiente_da_las_mismas_rutas(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Un subagente que trabaja no pierde su ruta porque alguien vuelva a preguntar."""
    empezar(raiz, capsys)
    primera = _siguiente(raiz, capsys)
    segunda = _siguiente(raiz, capsys)
    assert (segunda["encargo_fichero"], segunda["respuesta"]) == (
        primera["encargo_fichero"],
        primera["respuesta"],
    )
    carpeta = raiz / spec_loop_run.SCRATCH
    assert sorted(f.name for f in carpeta.iterdir()) == ["V1-r1-revisar-1-encargo.md"]


def test_si_la_respuesta_ya_existe_siguiente_da_un_intento_nuevo(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Un paso repetido (tras un corte o una capa 1 en rojo) no reutiliza la ruta."""
    empezar(raiz, capsys)
    primera = _siguiente(raiz, capsys)
    _escribir(raiz, primera["respuesta"], "una respuesta que no se llegó a guardar\n")
    segunda = _siguiente(raiz, capsys)
    assert segunda["respuesta"].endswith("V1-r1-revisar-2-respuesta.md")
    assert segunda["encargo_fichero"].endswith("V1-r1-revisar-2-encargo.md")


def test_si_el_encargo_cambia_siguiente_da_un_intento_nuevo(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    primera = _siguiente(raiz, capsys)
    _escribir(raiz, primera["encargo_fichero"], "otro encargo\n")
    segunda = _siguiente(raiz, capsys)
    assert segunda["respuesta"].endswith("V1-r1-revisar-2-respuesta.md")
    escrito = (raiz / segunda["encargo_fichero"]).read_text(encoding="utf-8")
    assert escrito == segunda["encargo"]


def test_la_carpeta_de_trabajo_no_deja_el_arbol_sucio_para_el_bucle(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    _siguiente(raiz, capsys)
    assert limpio(raiz)
    assert _siguiente(raiz, capsys)["accion"] == "revisar"


# ── Una respuesta que no viene de esa ruta ──────────────────────────────────


def test_la_respuesta_de_clasificar_no_vale_al_aplicar(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """El caso del #213: dar por resuelto algo que nadie escribió."""
    _hasta_clasificar(raiz, capsys)
    clasificar = _siguiente(raiz, capsys)
    vieja = _escribir(raiz, clasificar["respuesta"], respuesta(suyo("V1-R-01")))
    codigo, datos = _con_de(raiz, capsys, "solucion", vieja)
    assert (codigo, datos["paso"]) == (0, "aplicar")
    antes = ultimo_mensaje(raiz)
    codigo, datos = _con_de(raiz, capsys, "solucion", vieja)  # aún sin encargo
    assert (codigo, datos["motivo"]) == (1, "ruta")
    aplicar = _siguiente(raiz, capsys)
    codigo, datos = _con_de(raiz, capsys, "solucion", vieja)
    assert (codigo, datos["motivo"]) == (1, "ruta")
    assert aplicar["respuesta"] in datos["errores"][0]
    assert "menairos spec bucle siguiente" in datos["errores"][0]
    assert ultimo_mensaje(raiz) == antes
    assert estado_bucle(raiz)["paso"] == "aplicar"


def test_la_respuesta_de_un_intento_anterior_no_vale(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    primera = _siguiente(raiz, capsys)
    vieja = _escribir(raiz, primera["respuesta"], revision([hallazgo(1)]))
    _siguiente(raiz, capsys)  # la respuesta ya existe: el intento 2
    codigo, datos = _con_de(raiz, capsys, "revision", vieja)
    assert (codigo, datos["motivo"]) == (1, "ruta")
    assert "V1-r1-revisar-2-respuesta.md" in datos["errores"][0]


def test_la_respuesta_del_revisor_tampoco_vale_desde_otra_ruta(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    datos = _siguiente(raiz, capsys)
    ajena = raiz.parent / "revision.txt"
    ajena.write_text(revision([hallazgo(1)]), encoding="utf-8")
    codigo, salida = _con_de(raiz, capsys, "revision", ajena)
    assert (codigo, salida["motivo"]) == (1, "ruta")
    assert datos["respuesta"] in salida["errores"][0]
    assert estado_bucle(raiz)["paso"] == "revisar"


def test_sin_encargo_entregado_la_respuesta_no_vale(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Un paso empezado con la v3.2.0, con la skill de entonces (`solucion.md`)."""
    empezar(raiz, capsys)
    vieja = _escribir_fuera(raiz, "solucion.md", revision([hallazgo(1)]))
    codigo, datos = _con_de(raiz, capsys, "revision", vieja)
    assert (codigo, datos["motivo"]) == (1, "ruta")
    assert "menairos spec bucle siguiente" in datos["errores"][0]
    # Con la ruta que da siguiente, el mismo bucle sigue y termina el paso.
    ruta = _siguiente(raiz, capsys)["respuesta"]
    codigo, datos = _con_de(
        raiz, capsys, "revision", _escribir(raiz, ruta, revision([hallazgo(1)]))
    )
    assert (codigo, datos["paso"]) == (0, "clasificar")


def _escribir_fuera(raiz: Path, nombre: str, texto: str) -> Path:
    fichero = raiz / spec_loop_run.SCRATCH / nombre
    fichero.parent.mkdir(parents=True, exist_ok=True)
    fichero.write_text(texto, encoding="utf-8")
    return fichero


def test_una_ruta_con_puntos_que_llega_al_mismo_fichero_vale(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    datos = _siguiente(raiz, capsys)
    _escribir(raiz, datos["respuesta"], revision([hallazgo(1)]))
    rodeo = raiz / "docs" / ".." / datos["respuesta"]
    codigo, salida = _con_de(raiz, capsys, "revision", rodeo)
    assert (codigo, salida["paso"]) == (0, "clasificar")


# ── Los reintentos, también como fichero ────────────────────────────────────


def test_una_respuesta_del_solucionador_que_no_vale_da_el_reintento_en_un_fichero(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_clasificar(raiz, capsys)
    clasificar = _siguiente(raiz, capsys)
    mala = de_pedro("V1-R-01") | {"recomendacion": "La primera."}
    codigo, datos = _con_de(
        raiz,
        capsys,
        "solucion",
        _escribir(raiz, clasificar["respuesta"], respuesta(mala)),
    )
    assert (codigo, datos["motivo"]) == (1, "respuesta")
    assert datos["reintento_fichero"].endswith("V1-r1-clasificar-2-encargo.md")
    assert datos["respuesta"].endswith("V1-r1-clasificar-2-respuesta.md")
    escrito = (raiz / datos["reintento_fichero"]).read_text(encoding="utf-8")
    assert escrito == datos["reintento"]
    assert escrito.startswith(clasificar["encargo"].rstrip("\n"))
    # La respuesta que vale va a la ruta del reintento, y la primera ya no vale.
    codigo, otra = _con_de(
        raiz,
        capsys,
        "solucion",
        _escribir(raiz, clasificar["respuesta"], respuesta(suyo("V1-R-01"))),
    )
    assert (codigo, otra["motivo"]) == (1, "ruta")
    codigo, hecho = _con_de(
        raiz,
        capsys,
        "solucion",
        _escribir(raiz, datos["respuesta"], respuesta(suyo("V1-R-01"))),
    )
    assert (codigo, hecho["paso"]) == (0, "aplicar")


def test_tras_un_rechazo_siguiente_da_las_rutas_del_reintento(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_clasificar(raiz, capsys)
    clasificar = _siguiente(raiz, capsys)
    mala = de_pedro("V1-R-01") | {"recomendacion": "La primera."}
    _, datos = _con_de(
        raiz,
        capsys,
        "solucion",
        _escribir(raiz, clasificar["respuesta"], respuesta(mala)),
    )
    otra = _siguiente(raiz, capsys)
    assert (otra["encargo_fichero"], otra["respuesta"]) == (
        datos["reintento_fichero"],
        datos["respuesta"],
    )


def test_un_informe_del_revisor_que_no_vale_da_el_reintento_en_un_fichero(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    primera = _siguiente(raiz, capsys)
    codigo, datos = _con_de(
        raiz,
        capsys,
        "revision",
        _escribir(raiz, primera["respuesta"], "esto no es un informe\n"),
    )
    assert (codigo, datos["motivo"]) == (1, "formato")
    assert datos["reintento_fichero"].endswith("V1-r1-revisar-2-encargo.md")
    assert datos["respuesta"].endswith("V1-r1-revisar-2-respuesta.md")
    escrito = (raiz / datos["reintento_fichero"]).read_text(encoding="utf-8")
    assert escrito == datos["reintento"]
    assert escrito.startswith(primera["encargo"].rstrip("\n"))
    assert "esto no es un informe" in escrito
    for error in datos["errores"]:
        assert error in escrito
    codigo, hecho = _con_de(
        raiz,
        capsys,
        "revision",
        _escribir(raiz, datos["respuesta"], revision([hallazgo(1)])),
    )
    assert (codigo, hecho["paso"]) == (0, "clasificar")


def test_un_reintento_que_tambien_falla_no_apila_el_encargo_anterior(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    primera = _siguiente(raiz, capsys)
    _, uno = _con_de(
        raiz, capsys, "revision", _escribir(raiz, primera["respuesta"], "mal uno\n")
    )
    _, dos = _con_de(
        raiz, capsys, "revision", _escribir(raiz, uno["respuesta"], "mal dos\n")
    )
    assert dos["reintento_fichero"].endswith("V1-r1-revisar-3-encargo.md")
    assert dos["reintento"].count("## Tu informe anterior no cumple el formato") == 1
    assert "mal dos" in dos["reintento"]
    assert "mal uno" not in dos["reintento"]


# ── Un arreglo que se repite no reutiliza la ruta ───────────────────────────


def test_un_arreglo_con_la_capa_1_en_rojo_se_repite_con_otra_ruta(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_clasificar(raiz, capsys)
    clasificar = _siguiente(raiz, capsys)
    _con_de(
        raiz,
        capsys,
        "solucion",
        _escribir(raiz, clasificar["respuesta"], respuesta(suyo("V1-R-01"))),
    )
    aplicar = _siguiente(raiz, capsys)
    tareas = raiz / "docs/specs/hito-1.tareas.yaml"
    tareas.write_text(
        tareas.read_text(encoding="utf-8").replace('titulo: "Primer hito"\n', ""),
        encoding="utf-8",
    )
    codigo, datos = _con_de(
        raiz,
        capsys,
        "solucion",
        _escribir(raiz, aplicar["respuesta"], respuesta(suyo("V1-R-01"))),
    )
    assert (codigo, datos["motivo"]) == (1, "capa-1")
    de_nuevo = _siguiente(raiz, capsys)
    assert de_nuevo["accion"] == "aplicar"
    assert de_nuevo["respuesta"].endswith("V1-r1-aplicar-2-respuesta.md")
    arreglar(raiz, "Arreglado.", DOC)
    codigo, hecho = _con_de(
        raiz,
        capsys,
        "solucion",
        _escribir(raiz, de_nuevo["respuesta"], respuesta(suyo("V1-R-01"))),
    )
    assert codigo == 0, hecho
    assert json.loads(json.dumps(hecho))["paso"] in (None, "revisar")
