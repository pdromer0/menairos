"""Tests de `menairos decisiones validar` (T-21): D01–D05, resumen y códigos de salida.

Cada test construye un proyecto mínimo en una carpeta temporal (el YAML de tareas
del hito 1 y sus ficheros de decisiones) y le cambia lo que prueba. Los datos son
sintéticos.
"""

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from menairos.cli import main
from menairos.decision_validation import validate_decisions
from menairos.spec_validation import UsageError

TAREAS = "docs/specs/hito-1.tareas.yaml"
CARPETA = "docs/specs/hito-1/decisiones"


def _tarea(numero: int) -> dict[str, Any]:
    return {
        "id": f"T-{numero:02d}",
        "titulo": f"Tarea {numero}",
        "rama": f"feat/h1-tarea-{numero}",
        "especificacion": ["hito-1.md"],
        "criterios_aceptacion": ["Funciona"],
    }


def _decision(
    tarea: str,
    numero: int,
    *,
    reversibilidad: str = "reversible",
    impacto: str = "bajo",
    por: str = "pedro",
    **cambios: Any,
) -> dict[str, Any]:
    decision: dict[str, Any] = {
        "id": f"{tarea}-D{numero}",
        "decision": f"Decisión {numero}",
        "motivo": "Un motivo",
        "alternativas": ["Otra"],
        "reversibilidad": reversibilidad,
        "impacto": impacto,
        "decidido_por": por,
    }
    if por == "agente":
        decision["por_que_no_escalo"] = "Era reversible y de impacto bajo"
    return decision | cambios


def _fichero(tarea: str, *decisiones: dict[str, Any]) -> dict[str, Any]:
    return {"tarea": tarea, "decisiones": list(decisiones)}


def _yaml(documento: Any) -> str:
    return yaml.safe_dump(documento, allow_unicode=True, sort_keys=False)


def _t01() -> dict[str, Any]:
    """Cuatro decisiones: 2 de pedro y 2 del agente; marcadas, la 1, la 3 y la 4."""
    return _fichero(
        "T-01",
        _decision("T-01", 1, reversibilidad="dificil"),
        _decision("T-01", 2),
        _decision("T-01", 3, impacto="alto", por="agente"),
        _decision("T-01", 4, reversibilidad="dificil", por="agente"),
    )


def _t02() -> dict[str, Any]:
    """Una decisión de pedro, de impacto alto: marcada."""
    return _fichero("T-02", _decision("T-02", 1, impacto="alto"))


def _proyecto(
    raiz: Path,
    ficheros: dict[str, Any] | None = None,
    *,
    tareas: Any = None,
    hito: int = 1,
) -> Path:
    """Escribe un proyecto con T-01 y T-02 y devuelve su raíz.

    ``ficheros`` va de nombre a documento (o a texto, que se escribe tal cual).
    """
    specs = raiz / "docs" / "specs"
    specs.mkdir(parents=True, exist_ok=True)
    documento = {
        "hito": hito,
        "titulo": "Ejemplo",
        "tareas": [_tarea(1), _tarea(2)] if tareas is None else tareas,
    }
    (specs / f"hito-{hito}.tareas.yaml").write_text(_yaml(documento), encoding="utf-8")
    if ficheros is None:
        ficheros = {"T-01.yaml": _t01(), "T-02.yaml": _t02()}
    carpeta = specs / f"hito-{hito}" / "decisiones"
    carpeta.mkdir(parents=True, exist_ok=True)
    for nombre, contenido in ficheros.items():
        texto = contenido if isinstance(contenido, str) else _yaml(contenido)
        (carpeta / nombre).write_text(texto, encoding="utf-8")
    return raiz


def _codigos(raiz: Path, *tareas: str) -> list[tuple[str, str, str]]:
    informe = validate_decisions(raiz, None, tareas)
    return [(e.code, e.file, e.path) for e in informe.errors]


def _cli(capsys: pytest.CaptureFixture[str], *argumentos: str) -> tuple[int, str, str]:
    codigo = main(["decisiones", "validar", *argumentos])
    salida = capsys.readouterr()
    return codigo, salida.out, salida.err


# ── Proyecto válido, resumen y repo ─────────────────────────────────────────


def test_el_proyecto_minimo_es_valido(tmp_path: Path) -> None:
    informe = validate_decisions(_proyecto(tmp_path))
    assert informe.ok
    assert informe.milestone == 1
    assert informe.checked == 2
    assert [f.file for f in informe.files] == [
        f"{CARPETA}/T-01.yaml",
        f"{CARPETA}/T-02.yaml",
    ]


def test_el_resumen_cuenta_quien_decidio_y_las_marcadas(tmp_path: Path) -> None:
    """A mano: T-01 tiene 2 de pedro y 2 del agente; marcadas, D1 (difícil), D3
    (alto) y D4 (difícil). T-02, 1 de pedro, marcada. Total: 5, pedro 3, agente 2 y
    4 marcadas."""
    informe = validate_decisions(_proyecto(tmp_path))
    uno, dos = informe.files
    assert (uno.task, uno.total, uno.by_pedro, uno.by_agent) == ("T-01", 4, 2, 2)
    assert uno.marked == ("T-01-D1", "T-01-D3", "T-01-D4")
    assert (dos.task, dos.total, dos.by_pedro, dos.by_agent) == ("T-02", 1, 1, 0)
    assert dos.marked == ("T-02-D1",)
    assert (informe.total, informe.by_pedro, informe.by_agent) == (5, 3, 2)
    assert informe.marked == ("T-01-D1", "T-01-D3", "T-01-D4", "T-02-D1")


def test_una_decision_facil_y_de_impacto_bajo_no_esta_marcada(tmp_path: Path) -> None:
    fichero = _fichero("T-01", _decision("T-01", 1), _decision("T-01", 2, por="agente"))
    informe = validate_decisions(_proyecto(tmp_path, {"T-01.yaml": fichero}))
    assert informe.files[0].marked == ()
    assert (informe.files[0].by_pedro, informe.files[0].by_agent) == (1, 1)


def test_un_fichero_con_la_lista_vacia_es_valido(tmp_path: Path) -> None:
    informe = validate_decisions(_proyecto(tmp_path, {"T-01.yaml": _fichero("T-01")}))
    assert informe.ok
    assert informe.files[0].total == 0


def test_con_tareas_solo_se_validan_esas(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, {"T-01.yaml": _t01(), "T-02.yaml": "no es: [un yaml"})
    assert _codigos(raiz, "T-01") == []
    informe = validate_decisions(raiz, None, ("T-01",))
    assert [f.task for f in informe.files] == ["T-01"]
    assert informe.checked == 1
    assert [code for code, _, _ in _codigos(raiz)] == ["D01"]


def test_una_tarea_repetida_se_valida_una_vez(tmp_path: Path) -> None:
    informe = validate_decisions(_proyecto(tmp_path), None, ("T-02", "T-02", "T-01"))
    assert [f.task for f in informe.files] == ["T-02", "T-01"]
    assert informe.checked == 2


def test_sin_carpeta_de_decisiones_no_hay_nada_que_validar(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, {})
    (raiz / CARPETA).rmdir()
    informe = validate_decisions(raiz)
    assert informe.ok
    assert (informe.checked, informe.files) == (0, ())


def test_solo_cuentan_los_yaml_de_la_carpeta(tmp_path: Path) -> None:
    raiz = _proyecto(
        tmp_path, {"T-01.yaml": _t01(), "notas.md": "# notas", "T-02.yml": "x: ["}
    )
    (raiz / CARPETA / "T-03.yaml").mkdir()
    (raiz / CARPETA / "sub").mkdir()
    (raiz / CARPETA / "sub" / "T-04.yaml").write_text("x: [", encoding="utf-8")
    informe = validate_decisions(raiz)
    assert informe.ok
    assert informe.checked == 1


def test_bom_y_crlf(tmp_path: Path) -> None:
    texto = chr(0xFEFF) + _yaml(_t01()).replace("\n", "\r\n")
    informe = validate_decisions(_proyecto(tmp_path, {"T-01.yaml": texto}))
    assert informe.ok
    assert informe.files[0].total == 4


# ── Hito y raíz ─────────────────────────────────────────────────────────────


def test_por_defecto_el_hito_mayor_y_con_hito_el_pedido(tmp_path: Path) -> None:
    _proyecto(tmp_path, {"T-01.yaml": _fichero("T-01")}, hito=1)
    _proyecto(tmp_path, {"T-01.yaml": _t01()}, hito=2)
    assert validate_decisions(tmp_path).milestone == 2
    assert validate_decisions(tmp_path).files[0].total == 4
    assert validate_decisions(tmp_path, 1).files[0].total == 0


def test_el_hito_pedido_sin_tareas_es_un_error_de_uso(tmp_path: Path) -> None:
    with pytest.raises(UsageError, match="hito-7.tareas.yaml"):
        validate_decisions(_proyecto(tmp_path), 7)


@pytest.mark.parametrize("tarea", ["../T-01", "a/b", "T-1", "T-01\n", ""])
def test_la_libreria_rechaza_un_id_de_tarea_mal_formado(
    tmp_path: Path, tarea: str
) -> None:
    with pytest.raises(UsageError, match="no es el id de una tarea"):
        validate_decisions(_proyecto(tmp_path), None, (tarea,))


def test_una_raiz_que_no_existe_es_un_error_de_uso(tmp_path: Path) -> None:
    with pytest.raises(UsageError, match="no existe"):
        validate_decisions(tmp_path / "no-existe")


@pytest.mark.parametrize("texto", ["tareas: [", "hito: 1\n", "- uno\n- dos\n"])
def test_un_yaml_de_tareas_que_no_sirve_es_un_error_de_uso(
    tmp_path: Path, texto: str
) -> None:
    raiz = _proyecto(tmp_path)
    (raiz / TAREAS).write_text(texto, encoding="utf-8")
    with pytest.raises(UsageError, match="spec validar"):
        validate_decisions(raiz)


# ── D01: lectura y esquema ──────────────────────────────────────────────────


def test_d01_falta_el_fichero_de_una_tarea_pedida(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, {"T-01.yaml": _t01()})
    assert _codigos(raiz, "T-02") == [("D01", f"{CARPETA}/T-02.yaml", "")]
    assert validate_decisions(raiz, None, ("T-02",)).checked == 0


def test_d01_clave_desconocida_y_falta_por_que_no_escalo(tmp_path: Path) -> None:
    sin_motivo = _decision("T-01", 2, por="agente")
    del sin_motivo["por_que_no_escalo"]
    fichero = _fichero("T-01", _decision("T-01", 1, extra="x"), sin_motivo)
    raiz = _proyecto(tmp_path, {"T-01.yaml": fichero})
    assert _codigos(raiz) == [
        ("D01", f"{CARPETA}/T-01.yaml", "decisiones[0].extra"),
        ("D01", f"{CARPETA}/T-01.yaml", "decisiones[1].por_que_no_escalo"),
    ]


@pytest.mark.parametrize(
    "texto",
    [
        "tarea: T-01\ndecisiones: [",
        "tarea: T-01\ntarea: T-02\ndecisiones: []\n",
    ],
    ids=["sintaxis", "clave repetida"],
)
def test_d01_yaml_ilegible(tmp_path: Path, texto: str) -> None:
    informe = validate_decisions(_proyecto(tmp_path, {"T-01.yaml": texto}))
    assert [e.code for e in informe.errors] == ["D01"]
    assert "no se puede leer el YAML" in informe.errors[0].message


def test_d01_no_utf8(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, {})
    (raiz / CARPETA / "T-01.yaml").write_bytes(b"tarea: T-01\n# \xff\xfe\n")
    informe = validate_decisions(raiz)
    assert [e.code for e in informe.errors] == ["D01"]
    assert "UTF-8" in informe.errors[0].message


def test_un_fichero_que_rompe_el_esquema_no_tiene_resumen(tmp_path: Path) -> None:
    fichero = _fichero("T-01", _decision("T-01", 1, impacto="enorme"))
    informe = validate_decisions(
        _proyecto(tmp_path, {"T-01.yaml": fichero, "T-02.yaml": _t02()})
    )
    assert [f.task for f in informe.files] == ["T-02"]
    assert informe.checked == 2
    assert (informe.total, informe.by_pedro) == (1, 1)


# ── D02: coherencias ────────────────────────────────────────────────────────


def test_d02_id_de_otra_tarea_y_id_repetido(tmp_path: Path) -> None:
    fichero = _fichero(
        "T-01",
        _decision("T-01", 1),
        _decision("T-01", 1),
        _decision("T-02", 3),
    )
    assert _codigos(_proyecto(tmp_path, {"T-01.yaml": fichero})) == [
        ("D02", f"{CARPETA}/T-01.yaml", "decisiones[1].id"),
        ("D02", f"{CARPETA}/T-01.yaml", "decisiones[2].id"),
    ]


def test_d02_dificil_alto_y_del_agente(tmp_path: Path) -> None:
    fichero = _fichero(
        "T-01",
        _decision("T-01", 1, reversibilidad="dificil", impacto="alto", por="agente"),
    )
    informe = validate_decisions(_proyecto(tmp_path, {"T-01.yaml": fichero}))
    assert [(e.code, e.path) for e in informe.errors] == [
        ("D02", "decisiones[0].decidido_por")
    ]
    assert "tenía que haber parado" in informe.errors[0].message
    assert informe.files[0].marked == ("T-01-D1",)


def test_d02_dificil_alto_y_de_pedro_es_valido(tmp_path: Path) -> None:
    fichero = _fichero(
        "T-01", _decision("T-01", 1, reversibilidad="dificil", impacto="alto")
    )
    assert validate_decisions(_proyecto(tmp_path, {"T-01.yaml": fichero})).ok


# ── D05: un « #» sin comillas que YAML toma por comentario ──────────────────

# Líneas del texto de `_con_valores`: la decisión, el motivo y la alternativa.
_LINEA = {"decision": 4, "motivo": 5, "alternativa": 7}
_RUTA = {
    "decision": "decisiones[0].decision",
    "motivo": "decisiones[0].motivo",
    "alternativa": "decisiones[0].alternativas[0]",
}


def _con_valores(
    decision: str = "Una decisión",
    motivo: str = "Un motivo",
    alternativa: str = "Otra",
    resto: str = "",
) -> str:
    """El texto de T-01 con una decisión cuyos tres valores se escriben tal cual."""
    return (
        "tarea: T-01\n"
        "decisiones:\n"
        "  - id: T-01-D1\n"
        f"    decision: {decision}\n"
        f"    motivo: {motivo}\n"
        "    alternativas:\n"
        f"      - {alternativa}\n"
        "    reversibilidad: reversible\n"
        "    impacto: bajo\n"
        "    decidido_por: pedro\n"
    ) + resto


def _d05(tmp_path: Path, texto: str) -> list[tuple[str, str, str]]:
    return _codigos(_proyecto(tmp_path, {"T-01.yaml": texto}))


@pytest.mark.parametrize("donde", ["decision", "motivo", "alternativa"])
@pytest.mark.parametrize(
    "valor",
    [
        "Sale en la lista del #72",
        "Un valor # con nota",
        "Un valor #",
        "Un valor  # nota",
    ],
    ids=[
        "número",
        "comentario con espacio",
        "almohadilla final",
        "dos espacios",
    ],
)
def test_d05_un_escalar_plano_con_espacio_y_almohadilla(
    tmp_path: Path, donde: str, valor: str
) -> None:
    texto = _con_valores(**{donde: valor})
    assert _d05(tmp_path, texto) == [("D05", f"{CARPETA}/T-01.yaml", _RUTA[donde])]


def test_d05_el_mensaje_da_la_linea_la_decision_y_lo_que_se_pierde(
    tmp_path: Path,
) -> None:
    texto = _con_valores(alternativa="Dejarlo y sacarlo de la lista del #72")
    informe = validate_decisions(_proyecto(tmp_path, {"T-01.yaml": texto}))
    (error,) = informe.errors
    assert error.message == (
        "línea 7, decisión T-01-D1: YAML toma «#72» por un comentario y lo quita "
        "del texto: pon el valor entre comillas"
    )
    assert (error.file, error.path) == (
        f"{CARPETA}/T-01.yaml",
        "decisiones[0].alternativas[0]",
    )


def test_d05_un_comentario_largo_se_acorta_en_el_mensaje(tmp_path: Path) -> None:
    texto = _con_valores(decision="Algo #" + "x" * 80)
    (error,) = validate_decisions(_proyecto(tmp_path, {"T-01.yaml": texto})).errors
    assert "«#" + "x" * 39 + "…»" in error.message


def test_d05_un_escalar_de_varias_lineas_da_la_linea_de_la_almohadilla(
    tmp_path: Path,
) -> None:
    texto = _con_valores(decision="primera línea\n      segunda línea #72")
    (error,) = validate_decisions(_proyecto(tmp_path, {"T-01.yaml": texto})).errors
    assert error.message.startswith("línea 5, decisión T-01-D1: ")
    assert error.path == "decisiones[0].decision"


def test_d05_da_un_error_por_valor_en_orden_del_fichero(tmp_path: Path) -> None:
    texto = _con_valores(decision="Uno #1", motivo="Dos #2", alternativa="Tres #3")
    assert [p for _, _, p in _d05(tmp_path, texto)] == list(_RUTA.values())


@pytest.mark.parametrize(
    "valor",
    [
        "a#b",
        "versión v#3 y c#",
        "'Entre comillas simples # con nota #72'",
        '"Entre comillas dobles # con nota #72"',
        "'Entre comillas' # un comentario de verdad",
        '"Entre comillas" # un comentario de verdad',
        ">-\n      Un bloque plegado con #72 y # nota",
        "|-\n      Un bloque literal con #72 y # nota",
    ],
    ids=[
        "pegado",
        "pegado y final",
        "simples",
        "dobles",
        "plegado",
        "literal",
        "simples y comentario",
        "dobles y comentario",
    ],
)
def test_d05_lo_que_yaml_lee_entero_no_es_error(tmp_path: Path, valor: str) -> None:
    informe = validate_decisions(
        _proyecto(tmp_path, {"T-01.yaml": _con_valores(decision=valor)})
    )
    assert informe.ok


def test_d05_un_comentario_de_linea_completa_o_tras_una_clave_no_es_error(
    tmp_path: Path,
) -> None:
    texto = "# Cabecera # con almohadillas\n" + _con_valores(
        resto="  # nota al final\n"
    ).replace("    alternativas:\n", "    alternativas:  # lista\n")
    assert validate_decisions(_proyecto(tmp_path, {"T-01.yaml": texto})).ok


def test_d05_con_el_esquema_roto_sale_tambien_y_sigue_sin_resumen(
    tmp_path: Path,
) -> None:
    texto = _con_valores(decision="Algo #72").replace(
        "impacto: bajo", "impacto: enorme"
    )
    informe = validate_decisions(_proyecto(tmp_path, {"T-01.yaml": texto}))
    assert [(e.code, e.path) for e in informe.errors] == [
        ("D01", "decisiones[0].impacto"),
        ("D05", "decisiones[0].decision"),
    ]
    assert informe.files == ()


def test_d05_con_el_esquema_bien_deja_el_resumen(tmp_path: Path) -> None:
    informe = validate_decisions(
        _proyecto(tmp_path, {"T-01.yaml": _con_valores(decision="Algo #72")})
    )
    assert not informe.ok
    assert [(f.task, f.total) for f in informe.files] == [("T-01", 1)]


def test_d05_sin_id_el_mensaje_no_nombra_decision(tmp_path: Path) -> None:
    texto = _con_valores(decision="Algo #72").replace("  - id: T-01-D1\n    ", "  - ")
    informe = validate_decisions(_proyecto(tmp_path, {"T-01.yaml": texto}))
    d05 = [e for e in informe.errors if e.code == "D05"]
    assert [e.message.split(":")[0] for e in d05] == ["línea 3"]


def test_d05_con_bom_y_saltos_crlf_da_la_misma_linea(tmp_path: Path) -> None:
    texto = _con_valores(motivo="Algo #72").replace("\n", "\r\n")
    raiz = _proyecto(tmp_path, {})
    (raiz / CARPETA / "T-01.yaml").write_bytes(("\ufeff" + texto).encode())
    (error,) = validate_decisions(raiz).errors
    assert error.message.startswith("línea 5, decisión T-01-D1: ")


def test_d05_un_alias_recursivo_no_cuelga_ni_rompe(tmp_path: Path) -> None:
    texto = _con_valores(decision="&a [*a]", motivo="Algo #72")
    informe = validate_decisions(_proyecto(tmp_path, {"T-01.yaml": texto}))
    assert [e.code for e in informe.errors].count("D05") == 1


def test_d05_un_valor_con_alias_se_da_una_sola_vez(tmp_path: Path) -> None:
    texto = _con_valores(decision="&a Algo #72", motivo="*a")
    informe = validate_decisions(_proyecto(tmp_path, {"T-01.yaml": texto}))
    assert [(e.code, e.path) for e in informe.errors] == [
        ("D05", "decisiones[0].decision")
    ]


def test_cli_d05_sale_con_1_y_muestra_el_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path, {"T-01.yaml": _con_valores(decision="Algo #72")})
    codigo, salida, _ = _cli(capsys, "--raiz", str(raiz))
    assert codigo == 1
    assert f"  D05  {CARPETA}/T-01.yaml  decisiones[0].decision" in salida
    assert "línea 4, decisión T-01-D1: YAML toma «#72»" in salida
    assert salida.splitlines()[-1] == "Resultado: 1 fichero y 1 error."


# ── D03 y D04: nombre y tarea ───────────────────────────────────────────────


def test_d03_el_nombre_del_fichero_no_es_su_tarea(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, {"T-01.yaml": _t02(), "T-5.yaml": _t01()})
    assert _codigos(raiz) == [
        ("D03", f"{CARPETA}/T-01.yaml", "tarea"),
        ("D03", f"{CARPETA}/T-5.yaml", "tarea"),
    ]


def test_d04_la_tarea_no_esta_en_el_yaml_del_hito(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, {"T-09.yaml": _fichero("T-09", _decision("T-09", 1))})
    assert _codigos(raiz) == [("D04", f"{CARPETA}/T-09.yaml", "tarea")]


def test_d03_y_d04_a_la_vez_y_los_errores_van_por_fichero(tmp_path: Path) -> None:
    raiz = _proyecto(
        tmp_path,
        {
            "T-01.yaml": _fichero("T-08", _decision("T-08", 1)),
            "T-02.yaml": _fichero(
                "T-02",
                _decision(
                    "T-02", 1, por="agente", impacto="alto", reversibilidad="dificil"
                ),
            ),
        },
    )
    assert [(c, f.rsplit("/", 1)[1]) for c, f, _ in _codigos(raiz)] == [
        ("D03", "T-01.yaml"),
        ("D04", "T-01.yaml"),
        ("D02", "T-02.yaml"),
    ]


# ── La orden ────────────────────────────────────────────────────────────────


def test_cli_valido_sale_con_0_y_resume(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo, salida, error = _cli(capsys, "--raiz", str(_proyecto(tmp_path)))
    assert (codigo, error) == (0, "")
    lineas = salida.splitlines()
    assert lineas[0] == "Decisiones · hito 1"
    assert (
        "  T-01  4 decisiones · pedro 2 · agente 2 · marcadas (3): "
        "T-01-D1, T-01-D3, T-01-D4"
    ) in lineas
    assert "  T-02  1 decisión · pedro 1 · agente 0 · marcadas (1): T-02-D1" in lineas
    assert (
        "Total: 5 decisiones · pedro 3 · agente 2 · marcadas (4): "
        "T-01-D1, T-01-D3, T-01-D4, T-02-D1"
    ) in lineas
    assert lineas[-1] == "Resultado: 2 ficheros y ningún error."


def test_cli_sin_marcadas_no_las_lista(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path, {"T-01.yaml": _fichero("T-01", _decision("T-01", 1))})
    _, salida, _ = _cli(capsys, "--raiz", str(raiz))
    assert "  T-01  1 decisión · pedro 1 · agente 0\n" in salida
    assert "marcadas" not in salida


def test_cli_con_errores_sale_con_1_y_los_muestra(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path, {"T-01.yaml": _fichero("T-09", _decision("T-09", 1))})
    codigo, salida, _ = _cli(capsys, "--raiz", str(raiz))
    assert codigo == 1
    assert "Errores (2):" in salida
    assert f"  D03  {CARPETA}/T-01.yaml  tarea" in salida
    assert f"  D04  {CARPETA}/T-01.yaml  tarea" in salida
    assert salida.splitlines()[-1] == "Resultado: 1 fichero y 2 errores."


def test_cli_tarea_que_falta_sale_con_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path, {"T-01.yaml": _t01()})
    codigo, salida, _ = _cli(capsys, "T-02", "--raiz", str(raiz))
    assert codigo == 1
    assert f"  D01  {CARPETA}/T-02.yaml" in salida
    assert "no existe el fichero" in salida


def test_cli_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    codigo, salida, _ = _cli(capsys, "--json", "--raiz", str(_proyecto(tmp_path)))
    assert codigo == 0
    assert json.loads(salida) == {
        "ok": True,
        "hito": 1,
        "comprobados": 2,
        "ficheros": [
            {
                "fichero": f"{CARPETA}/T-01.yaml",
                "tarea": "T-01",
                "decisiones": 4,
                "pedro": 2,
                "agente": 2,
                "marcadas": ["T-01-D1", "T-01-D3", "T-01-D4"],
            },
            {
                "fichero": f"{CARPETA}/T-02.yaml",
                "tarea": "T-02",
                "decisiones": 1,
                "pedro": 1,
                "agente": 0,
                "marcadas": ["T-02-D1"],
            },
        ],
        "total": {
            "decisiones": 5,
            "pedro": 3,
            "agente": 2,
            "marcadas": ["T-01-D1", "T-01-D3", "T-01-D4", "T-02-D1"],
        },
        "errores": [],
    }


def test_cli_json_con_errores(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path, {"T-09.yaml": _fichero("T-09", _decision("T-09", 1))})
    codigo, salida, _ = _cli(capsys, "--json", "--raiz", str(raiz))
    datos = json.loads(salida)
    assert codigo == 1
    assert datos["ok"] is False
    assert [(e["codigo"], e["fichero"], e["ruta"]) for e in datos["errores"]] == [
        ("D04", f"{CARPETA}/T-09.yaml", "tarea")
    ]
    assert set(datos["errores"][0]) == {"codigo", "mensaje", "fichero", "ruta"}


def test_cli_hito_pedido(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    raiz = _proyecto(tmp_path, hito=1)
    _proyecto(raiz, {"T-01.yaml": _fichero("T-01")}, hito=2)
    _, salida, _ = _cli(capsys, "--hito", "1", "--raiz", str(raiz))
    assert salida.startswith("Decisiones · hito 1\n")
    assert "5 decisiones" in salida


def test_cli_sin_ficheros_dice_que_no_hay_ninguno(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path, {})
    codigo, salida, _ = _cli(capsys, "--raiz", str(raiz))
    assert codigo == 0
    assert salida.splitlines()[-1] == "Resultado: ningún fichero y ningún error."


def test_cli_tarea_que_falta_no_cuenta_como_fichero_comprobado(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path, {"T-01.yaml": _t01()})
    _, salida, _ = _cli(capsys, "T-02", "--raiz", str(raiz))
    assert salida.splitlines()[-1] == "Resultado: ningún fichero y 1 error."


@pytest.mark.parametrize("texto", ["T-9", "T-001", "t-01", "T-01\n", "uno", "../T-01"])
def test_cli_un_id_mal_formado_es_un_error_de_uso(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], texto: str
) -> None:
    with pytest.raises(SystemExit) as salida:
        main(["decisiones", "validar", texto, "--raiz", str(_proyecto(tmp_path))])
    assert salida.value.code == 2
    assert "no es el id de una tarea" in capsys.readouterr().err


def test_cli_errores_de_uso_salen_con_2_por_stderr(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo, salida, error = _cli(capsys, "--raiz", str(tmp_path))
    assert (codigo, salida) == (2, "")
    assert error.startswith("menairos decisiones validar: error: ")
    codigo, _, error = _cli(capsys, "--hito", "7", "--raiz", str(_proyecto(tmp_path)))
    assert codigo == 2
    assert "hito-7.tareas.yaml" in error


def test_cli_sin_subcomando_es_un_error_de_uso(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as salida:
        main(["decisiones"])
    assert salida.value.code == 2
    assert "falta un argumento obligatorio: ORDEN" in capsys.readouterr().err


def test_no_modifica_ningun_fichero(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    antes = {p: p.read_bytes() for p in raiz.rglob("*") if p.is_file()}
    validate_decisions(raiz)
    assert {p: p.read_bytes() for p in raiz.rglob("*") if p.is_file()} == antes
