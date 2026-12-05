"""Tests de `menairos salida validar` (T-04): lectura del JSON, salidas y --sesion.

Los casos del esquema, uno por regla, están en tests/data/esquemas/salida y los
recorre test_esquemas.py. Aquí se escribe JSON de verdad en una carpeta temporal.
Los datos son sintéticos.
"""

import copy
import json
import os
from pathlib import Path
from typing import Any

import pytest

from menairos.cli import main
from menairos.schemas import load_schema
from menairos.session_output import _REFUSED_BY_ROLE, SIZE_MAX

SHA = "0123456789abcdef0123456789abcdef01234567"
METRICAS = {
    "duracion_ms": 1500000,
    "turnos": 42,
    "modelos": [
        {
            "modelo": "claude-opus-5-5",
            "tokens_entrada": 1200,
            "tokens_salida": 3400,
            "tokens_cache_lectura": 50000,
            "tokens_cache_creacion": 8000,
        }
    ],
}
PR = {"titulo": "feat: algo (T-07)", "cuerpo": "## Resumen\n\nAlgo.\n"}
ESCALADO = {
    "contexto": "Falta un dato.",
    "pregunta": "¿Qué hago?",
    "opciones": [
        {"texto": "Esto", "consecuencia": "Pasa esto."},
        {"texto": "Aquello", "consecuencia": "Pasa aquello."},
    ],
    "recomendacion": "A.",
    "bloquea": [],
}
REVISION = {
    "veredicto": "cambios",
    "informe": "Un hallazgo.",
    "decisiones": ["T-07-D2"],
    "sha": SHA,
}


def _salida(papel: str = "implementar", resultado: str = "pr-listo", **extra: Any):
    documento: dict[str, Any] = {
        "version": 1,
        "tarea": "T-07",
        "issue": 7,
        "papel": papel,
        "intento": 1,
        "resultado": resultado,
        "metricas": copy.deepcopy(METRICAS),
    }
    return documento | extra


# Un fichero válido por cada valor de resultado (y por cada papel).
VALIDOS: dict[str, dict[str, Any]] = {
    "implementar-pr-listo": _salida(pr=PR, plan="El plan."),
    "implementar-escalado": _salida(
        resultado="escalado", motivo="Una duda.", escalado=ESCALADO
    ),
    "implementar-plan-rechazado": _salida(
        resultado="plan-rechazado",
        motivo="Segundo rechazo.",
        plan="El plan.",
        revision_plan={"informe": "No cubre R-03.", "ronda": 2},
    ),
    "implementar-fallo": _salida(resultado="fallo", motivo="La N3 falló."),
    "corregir-pr-listo": _salida(papel="corregir", pr=PR),
    "revisar-revisado": _salida(
        papel="revisar", resultado="revisado", revision=REVISION
    ),
    "cerrar-pr-listo": _salida(papel="cerrar", tarea="cierre", issue=40, pr=PR),
}


def _escribe(tmp_path: Path, contenido: Any, nombre: str = "salida.json") -> Path:
    ruta = tmp_path / nombre
    if isinstance(contenido, bytes):
        ruta.write_bytes(contenido)
    elif isinstance(contenido, str):
        ruta.write_text(contenido, encoding="utf-8")
    else:
        ruta.write_text(json.dumps(contenido, ensure_ascii=False), encoding="utf-8")
    return ruta


def _valida(ruta: Path, *opciones: str) -> int:
    return main(["salida", "validar", str(ruta), *opciones])


def _errores(capsys: pytest.CaptureFixture[str], ruta: Path, *opciones: str):
    """Valida con --json y devuelve (código de salida, errores como (ruta, código))."""
    codigo = _valida(ruta, "--json", *opciones)
    informe = json.loads(capsys.readouterr().out)
    assert informe["ok"] == (codigo == 0)
    return codigo, [(e["ruta"], e["codigo"]) for e in informe["errores"]]


# ── Salida 0 y 1 ────────────────────────────────────────────────────────────


@pytest.mark.parametrize("caso", VALIDOS)
def test_un_fichero_valido_sale_con_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], caso: str
) -> None:
    assert _valida(_escribe(tmp_path, VALIDOS[caso])) == 0
    salida = capsys.readouterr().out
    assert "Resultado: ningún error." in salida


def test_hay_un_fichero_valido_por_cada_resultado() -> None:
    resultados = set(load_schema("salida")["properties"]["resultado"]["enum"])
    assert {d["resultado"] for d in VALIDOS.values()} == resultados
    papeles = set(load_schema("salida")["properties"]["papel"]["enum"])
    assert {d["papel"] for d in VALIDOS.values()} == papeles


def test_una_clave_desconocida_sale_con_1_y_su_motivo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = _escribe(tmp_path, VALIDOS["implementar-pr-listo"] | {"comentario": "x"})
    assert _valida(ruta) == 1
    salida = capsys.readouterr().out
    assert "comentario  additionalProperties" in salida
    assert "clave desconocida «comentario»" in salida
    assert "Resultado: 1 error." in salida


@pytest.mark.parametrize("donde", ["raiz", "pr"])
def test_un_campo_de_rama_se_rechaza(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], donde: str
) -> None:
    documento = copy.deepcopy(VALIDOS["implementar-pr-listo"])
    (documento if donde == "raiz" else documento["pr"])["rama"] = "feat/h1-algo"
    ruta = _escribe(tmp_path, documento)
    esperada = "rama" if donde == "raiz" else "pr.rama"
    assert _errores(capsys, ruta) == (1, [(esperada, "additionalProperties")])


def test_el_json_da_ok_fichero_sesion_y_errores(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = _escribe(tmp_path, _salida(resultado="fallo"))
    assert _valida(ruta, "--json") == 1
    assert json.loads(capsys.readouterr().out) == {
        "ok": False,
        "fichero": str(ruta),
        "sesion": False,
        "errores": [
            {
                "codigo": "required",
                "ruta": "motivo",
                "mensaje": "falta la clave obligatoria «motivo»",
            }
        ],
    }


@pytest.mark.parametrize(
    ("documento", "mensaje"),
    [
        # Claves que el papel rechaza con cualquier resultado: solo el papel.
        (
            VALIDOS["revisar-revisado"] | {"plan": "x"},
            "«plan» no va con papel «revisar»",
        ),
        (
            VALIDOS["cerrar-pr-listo"] | {"plan": "x"},
            "«plan» no va con papel «cerrar»",
        ),
        # Claves que dependen del resultado: el papel y el resultado.
        (
            VALIDOS["implementar-pr-listo"] | {"motivo": "x"},
            "«motivo» no va con papel «implementar» y resultado «pr-listo»",
        ),
        # Un resultado que el papel no admite con ninguna tarea: sin la tarea.
        (
            _salida(papel="corregir", resultado="revisado"),
            "el resultado «revisado» no va con papel «corregir»\n",
        ),
        # Uno que solo rechaza la tarea de cierre: la dice.
        (
            _salida(
                papel="corregir",
                tarea="cierre",
                resultado="escalado",
                motivo="x",
                escalado=ESCALADO,
            ),
            "el resultado «escalado» no va con papel «corregir» y la tarea de cierre",
        ),
    ],
    ids=["revisar-plan", "cerrar-plan", "motivo", "revisado", "cierre-escalado"],
)
def test_una_clave_o_un_valor_de_otra_variante_dicen_por_que(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    documento: dict[str, Any],
    mensaje: str,
) -> None:
    assert _valida(_escribe(tmp_path, documento)) == 1
    salida = capsys.readouterr().out
    assert mensaje in salida
    if mensaje.endswith("»"):
        assert f"{mensaje} y" not in salida


def test_las_claves_que_rechaza_cada_papel_son_las_del_esquema() -> None:
    """_REFUSED_BY_ROLE (para los mensajes) sale del esquema, no de memoria."""
    esquema = load_schema("salida")
    ramas = {
        "revisar": esquema["then"],
        "cerrar": esquema["else"]["then"],
        "implementar": esquema["$defs"]["implementar_o_corregir"],
        "corregir": esquema["$defs"]["implementar_o_corregir"],
    }
    del ramas["implementar"]["properties"]["resultado"]
    for papel, rama in ramas.items():
        rechazadas = {
            clave for clave, sub in rama["properties"].items() if sub == {"not": {}}
        }
        assert _REFUSED_BY_ROLE[papel] == rechazadas, papel


def test_un_valor_largo_en_un_mensaje_se_recorta(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    documento = _salida(resultado="x" * 5000, revision=REVISION)
    assert _valida(_escribe(tmp_path, documento), "--json") == 1
    salida = capsys.readouterr().out
    assert "(5002 caracteres)" in salida  # el valor, con sus comillas, recortado
    assert len(salida) < 2000


# ── Longitudes ──────────────────────────────────────────────────────────────


def _con_plan(texto: str) -> dict[str, Any]:
    return VALIDOS["implementar-pr-listo"] | {"plan": texto}


def test_un_plan_en_su_maximo_es_valido(tmp_path: Path) -> None:
    assert _valida(_escribe(tmp_path, _con_plan("p" * 40000))) == 0


def test_un_plan_de_un_caracter_de_mas_no_lo_es(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = _escribe(tmp_path, _con_plan("p" * 40001))
    assert _valida(ruta) == 1
    salida = capsys.readouterr().out
    assert "tiene 40001 caracteres; el máximo es 40000" in salida
    assert len(salida) < 1000, "el mensaje no repite el texto"


def test_la_longitud_se_mide_tambien_en_bytes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """40 000 «ñ» caben en caracteres, pero son 80 000 bytes (P5)."""
    ruta = _escribe(tmp_path, _con_plan("ñ" * 40000))
    assert _valida(ruta) == 1
    assert "ocupa 80000 bytes en UTF-8; el máximo es 40000" in capsys.readouterr().out


def test_un_valor_enorme_no_se_repite_en_el_mensaje(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    revision = REVISION | {"sha": "z" * 100000}
    ruta = _escribe(tmp_path, VALIDOS["revisar-revisado"] | {"revision": revision})
    assert _valida(ruta) == 1
    assert len(capsys.readouterr().out) < 1000


def _maximo(*ruta: str) -> int:
    esquema = load_schema("salida")
    nodo: Any = esquema
    for parte in ruta:
        nodo = nodo["properties"][parte] if "properties" in nodo else nodo[parte]
        if "$ref" in nodo and "maxLength" not in nodo and "maxItems" not in nodo:
            nodo = esquema["$defs"][nodo["$ref"].rpartition("/")[2]]
    return nodo.get("maxLength") or nodo["maxItems"]


def test_cada_grupo_de_textos_cabe_en_un_comentario_de_github() -> None:
    """Los cálculos del plan (nota 2): cada grupo que va en un comentario cabe.

    Techo: 65 535, el summary de un check (documentado), por debajo de los
    65 536 del cuerpo de un comentario o de un PR (mensaje de error de GitHub).
    """
    techo = min(65535, 65536)
    defs = load_schema("salida")["$defs"]
    opcion = defs["opcion"]["properties"]
    id_tarea = len("T-104")
    id_decision = defs["id_decision"]["maxLength"]
    motivo = _maximo("motivo")
    grupos = {
        "plan": _maximo("plan") + _maximo("revision_plan", "informe") + motivo,
        "escalado": (
            _maximo("escalado", "contexto")
            + _maximo("escalado", "pregunta")
            + _maximo("escalado", "opciones")
            * (opcion["texto"]["maxLength"] + opcion["consecuencia"]["maxLength"])
            + _maximo("escalado", "recomendacion")
            + _maximo("escalado", "bloquea") * id_tarea
            + motivo
        ),
        "revision": _maximo("revision", "informe")
        + _maximo("revision", "decisiones") * id_decision,
        "cuerpo del PR": _maximo("pr", "cuerpo"),
    }
    assert grupos == {
        "plan": 62000,
        "escalado": 42500,
        "revision": 61600,
        "cuerpo del PR": 60000,
    }
    assert all(suma <= techo - 3500 for suma in grupos.values())
    assert _maximo("pr", "titulo") == 256  # el título de un issue o un PR


# ── --sesion: los campos del workflow ───────────────────────────────────────


def _de_la_sesion(documento: dict[str, Any]) -> dict[str, Any]:
    """El fichero tal como lo deja el modelo: sin metricas ni revision.sha."""
    sesion = copy.deepcopy(documento)
    del sesion["metricas"]
    if "revision" in sesion:
        del sesion["revision"]["sha"]
    return sesion


@pytest.mark.parametrize("caso", VALIDOS)
def test_el_fichero_del_modelo_pasa_con_sesion_y_no_sin_ella(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], caso: str
) -> None:
    ruta = _escribe(tmp_path, _de_la_sesion(VALIDOS[caso]))
    assert _errores(capsys, ruta, "--sesion") == (0, [])
    faltan = [("metricas", "required")]
    if "revision" in VALIDOS[caso]:
        faltan.insert(1, ("revision.sha", "required"))
    assert _errores(capsys, ruta) == (1, faltan)


def test_con_sesion_el_modelo_no_puede_escribir_metricas(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sesion = _de_la_sesion(VALIDOS["implementar-pr-listo"]) | {"metricas": None}
    ruta = _escribe(tmp_path, sesion)
    assert _errores(capsys, ruta, "--sesion") == (1, [("metricas", "workflow")])


def test_con_sesion_el_modelo_no_puede_escribir_el_sha(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sesion = _de_la_sesion(VALIDOS["revisar-revisado"])
    sesion["revision"]["sha"] = SHA
    ruta = _escribe(tmp_path, sesion)
    assert _errores(capsys, ruta, "--sesion") == (1, [("revision.sha", "workflow")])
    assert _valida(ruta, "--sesion") == 1
    assert "lo escribe el workflow después de la sesión" in capsys.readouterr().out


# ── Salida 2: no se puede leer ──────────────────────────────────────────────


@pytest.mark.parametrize(
    ("contenido", "motivo"),
    [
        (b"\xff\xfe{}", "no está en UTF-8"),
        ('{"version": 1,', "no es JSON"),
        ('{"version": NaN}', "«NaN» no es un número de JSON"),
        ('{"version": Infinity}', "«Infinity» no es un número de JSON"),
        ('{"version": 1, "version": 1}', "clave repetida «version»"),
        ('{"plan": "a\\ud800b"}', "carácter suelto"),
        ('{"version": ' + "9" * 5000 + "}", "no se puede leer el JSON"),
        ("[" * 100000 + "]" * 100000, "anidado demasiado hondo"),
    ],
    ids=[
        "utf-16",
        "roto",
        "nan",
        "infinity",
        "repetida",
        "surrogate",
        "entero",
        "hondo",
    ],
)
def test_un_fichero_que_no_se_puede_leer_sale_con_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], contenido: Any, motivo: str
) -> None:
    assert _valida(_escribe(tmp_path, contenido)) == 2
    salida = capsys.readouterr()
    assert salida.out == ""
    assert salida.err.startswith("menairos salida validar: error: ")
    assert motivo in salida.err


def test_un_fichero_que_no_existe_o_una_carpeta_salen_con_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _valida(tmp_path / "no-esta.json") == 2
    assert "no-esta.json» no existe" in capsys.readouterr().err
    assert _valida(tmp_path) == 2
    assert "es una carpeta, no un fichero" in capsys.readouterr().err


@pytest.mark.skipif(os.geteuid() == 0, reason="root lee cualquier fichero")
def test_un_fichero_sin_permiso_de_lectura_da_el_motivo_real(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = _escribe(tmp_path, VALIDOS["implementar-pr-listo"])
    ruta.chmod(0)
    try:
        assert _valida(ruta) == 2
    finally:
        ruta.chmod(0o600)
    err = capsys.readouterr().err
    assert "no se puede abrir" in err
    assert "no existe" not in err


def test_un_anidamiento_que_se_lee_pero_no_se_valida_sale_con_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Lo que json lee sin RecursionError puede darlo al recorrerlo después."""
    anidado = "[" * 50000 + "]" * 50000
    ruta = _escribe(tmp_path, VALIDOS["implementar-pr-listo"])
    ruta.write_text(ruta.read_text()[:-1] + f', "otra": {anidado}}}')
    assert _valida(ruta) == 2
    salida = capsys.readouterr()
    assert "anidado demasiado hondo" in salida.err
    assert len(salida.out) + len(salida.err) < 2000


def test_con_bom_se_lee(tmp_path: Path) -> None:
    texto = json.dumps(VALIDOS["implementar-pr-listo"]).encode("utf-8")
    assert _valida(_escribe(tmp_path, b"\xef\xbb\xbf" + texto)) == 0


def test_un_fichero_de_mas_de_1_mib_sale_con_1_sin_leerlo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Un fichero válido no llega; con relleno sí, y no se parsea (P9)."""
    texto = json.dumps(VALIDOS["implementar-pr-listo"])
    ruta = _escribe(tmp_path, texto[:-1] + " " * SIZE_MAX + "}")
    assert _errores(capsys, ruta) == (1, [("", "tamano")])
    assert SIZE_MAX == 1048576


def test_una_lista_en_la_raiz_sale_con_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _errores(capsys, _escribe(tmp_path, [])) == (1, [("", "type")])
