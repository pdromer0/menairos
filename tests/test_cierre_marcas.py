"""Tests de las marcas del «Request changes» de Pedro en el PR de cierre (T-18).

La gramática (todo o nada, R-27), y su aplicación al informe, al YAML del N.1 y a
``menairos.toml`` (R-04 y R-05). Los textos se escriben como los escribiría
Pedro, con sus espacios. Los datos son sintéticos.
"""

import json
import os
import time
from pathlib import Path

import pytest
import yaml

from menairos import closing_adjustments as ca
from menairos import closing_checks as cc
from menairos import closing_marks as cm
from menairos.cli import main

RESULTADOS = {
    "V1": cc.Record("V1", "pasa"),
    "V2": cc.Record("V2", "falla"),
    "V3": cc.Record("V3", "no-ejecutada"),
    "V11": cc.Record("V11", "falla"),
}
AJUSTES: dict[str, str | None] = {"A1": None, "A2": None}


def _marcas(cuerpo: str) -> cm.Marks:
    return cm.parse(cuerpo, RESULTADOS, AJUSTES)


def _problemas(cuerpo: str) -> tuple[str, ...]:
    with pytest.raises(cm.MarksError) as error:
        _marcas(cuerpo)
    return error.value.problems


# ── La gramática ────────────────────────────────────────────────────────────


def test_una_marca() -> None:
    assert _marcas("V2: al siguiente hito").checks == {"V2": "siguiente"}


def test_varias_marcas_con_texto_libre_entre_ellas() -> None:
    cuerpo = (
        "Revisado. Cambia también el título del informe.\n"
        "\n"
        "- V2: al siguiente hito\n"
        "* `V11` · al siguiente hito.\n"
        "1. v3 — Relanzar\n"
        "A1: acepto\n"
        "A2 - rechazo\n"
        "Gracias.\n"
    )
    marcas = _marcas(cuerpo)
    assert marcas.checks == {"V2": "siguiente", "V11": "siguiente", "V3": "relanzar"}
    assert marcas.adjustments == {"A1": True, "A2": False}


def test_v1_no_es_v11() -> None:
    """Dos comprobaciones de id parecido: cada marca va solo a la suya."""
    assert _marcas("V11: al siguiente hito").checks == {"V11": "siguiente"}
    problemas = _problemas("V1: al siguiente hito")
    assert "V1 es «pasa»" in problemas[0]


def test_v1_sin_v1_no_se_aplica_a_v11() -> None:
    """Con solo V11 en el informe, «V1» es una referencia desconocida."""
    with pytest.raises(cm.MarksError) as error:
        cm.parse("V1: al siguiente hito", {"V11": cc.Record("V11", "falla")}, {})
    assert "V1 no es ninguna ✅ del informe" in error.value.problems[0]


def test_una_referencia_desconocida_no_se_aplica_a_ninguna_otra() -> None:
    for cuerpo in ("V4: al siguiente hito", "V01: al siguiente hito", "V111: falla"):
        (problema,) = _problemas(cuerpo)
        assert "no es ninguna ✅ del informe" in problema
    (problema,) = _problemas("A3: acepto")
    assert "A3 no es ningún ajuste del informe" in problema


@pytest.mark.parametrize(
    "linea",
    [
        "V2 al siguiente hito",  # sin separador
        "V2: al siguiente",  # orden incompleta
        "V2: siguiente hito",
        "- V2 siguiente",
        "A1: sí",
        "V2:",
    ],
)
def test_una_marca_mal_escrita_es_un_error_y_no_texto_libre(linea: str) -> None:
    assert _problemas(f"Algo libre.\n{linea}\n")


def test_las_citas_y_el_codigo_no_son_marcas() -> None:
    cuerpo = (
        "> V2: al siguiente hito\n\n```\nV3: pasa\n```\n\n~~~\nV9 lo que sea\n~~~\n"
    )
    assert _marcas(cuerpo) == cm.Marks()


def test_un_texto_que_empieza_por_una_v_sin_cifra_es_libre() -> None:
    assert _marcas("Vale, y además: revisa el anexo.\nAhora sí.") == cm.Marks()


def test_la_misma_marca_dos_veces_vale_y_dos_distintas_no() -> None:
    assert _marcas("V3: pasa\nV3: pasa").checks == {"V3": "pasa"}
    assert "dos órdenes distintas" in _problemas("V3: pasa\nV3: falla")[0]
    assert "a la vez" in _problemas("A1: acepto\nA1: rechazo")[0]


@pytest.mark.parametrize(
    ("cuerpo", "motivo"),
    [
        ("V3: al siguiente hito", "V3 es «no-ejecutada»"),
        ("V2: relanzar", "V2 es «falla»"),
        ("V2: pasa", "V2 es «falla»"),
        ("V1: falla", "V1 es «pasa»"),
    ],
)
def test_cada_orden_solo_vale_para_su_resultado(cuerpo: str, motivo: str) -> None:
    assert motivo in _problemas(cuerpo)[0]


def test_una_marca_ya_aplicada_se_puede_repetir() -> None:
    """Una revisión puede copiar la anterior: lo que ya está igual no es error."""
    hechos = {
        "V2": cc.Record("V2", "falla", next_milestone=True),
        "V3": cc.Record("V3", "pasa", by_pedro=True),
    }
    marcas = cm.parse("V2: al siguiente hito\nV3: pasa", hechos, {})
    assert marcas.checks == {"V2": "siguiente", "V3": "pasa"}
    with pytest.raises(cm.MarksError, match="V3 es «pasa»"):
        cm.parse("V3: falla", hechos, {})
    with pytest.raises(cm.MarksError, match="V3 es «pasa»"):
        cm.parse("V3: relanzar", hechos, {})


def test_un_ajuste_aceptado_no_se_puede_rechazar_despues() -> None:
    estados = {"A1": ca.ACCEPTED, "A2": ca.REJECTED}
    assert cm.parse("A1: acepto\nA2: acepto", RESULTADOS, estados).adjustments == {
        "A1": True,
        "A2": True,
    }
    with pytest.raises(cm.MarksError, match="no se puede rechazar después"):
        cm.parse("A1: rechazo", RESULTADOS, estados)


def test_todo_o_nada() -> None:
    problemas = _problemas("V2: al siguiente hito\nV9: falla\nV3 pasa\n")
    assert len(problemas) == 2


# ── La aplicación ───────────────────────────────────────────────────────────

TOML = """\
[menairos]
version = "3.0.0"

[proyecto]
nombre = "ejemplo"
repo = "ejemplo/ejemplo"

[stack]
plantillas = ["base"]

[modo]
defecto = "automatico"  # el del piloto
"""
UNO = "✅ La primera funciona — `uv run pytest tests/uno.py`"
DOS = "✅ La primera funciona bien — `uv run pytest tests/dos.py`"
TRES = "✅ La tercera — `menairos entorno --comprobar`"
HITO_MD = f"""\
# Hito 1 — Ejemplo

## Validación funcional

- {UNO}
- 👁 La segunda se ve bien.
- {DOS}
- {TRES}
"""
AJUSTE_1 = ca.Adjustment("A1", "guardarrailes.sesiones_por_tarea", 10)
AJUSTE_2 = ca.Adjustment("A2", "modo.defecto", "manual")


def _proyecto(raiz: Path) -> Path:
    """Un hito con V1 que pasa, V2 que falla y V3 que no se ejecutó, y su informe."""
    specs = raiz / "docs" / "specs"
    (specs / "hito-1" / "decisiones").mkdir(parents=True)
    (raiz / "menairos.toml").write_text(TOML, encoding="utf-8")
    tareas = {
        "hito": 1,
        "titulo": "Ejemplo",
        "tareas": [
            {
                "id": "T-04",
                "titulo": "Tarea",
                "rama": "feat/h1-tarea",
                "especificacion": ["hito-1.md"],
                "criterios_aceptacion": ["Funciona"],
            }
        ],
    }
    (specs / "hito-1.tareas.yaml").write_text(yaml.safe_dump(tareas), encoding="utf-8")
    (specs / "hito-1.md").write_text(HITO_MD, encoding="utf-8")
    decision = {
        "id": "T-04-D1",
        "decision": "Una",
        "motivo": "Uno",
        "alternativas": ["Otra"],
        "reversibilidad": "reversible",
        "impacto": "bajo",
        "decidido_por": "pedro",
    }
    (specs / "hito-1" / "decisiones" / "T-04.yaml").write_text(
        yaml.safe_dump({"tarea": "T-04", "decisiones": [decision]}), encoding="utf-8"
    )
    datos = {
        "version": 3,
        "hito": 1,
        "metricas": {"tareas": [], "descartados": 0},
        "revisor": {},
        "consumo": {
            "tareas_publicadas": 1,
            "sesiones": [],
            "avisos": [],
            "cierre_previo": False,
        },
    }
    (raiz / "datos.json").write_text(json.dumps(datos), encoding="utf-8")
    cc.save(raiz, 1, "V1", "uv run pytest tests/uno.py", cc.Outcome("pasa"))
    cc.save(
        raiz, 1, "V2", "uv run pytest tests/dos.py", cc.Outcome("falla", "código 1")
    )
    argv = ["informe", "1", "--raiz", str(raiz), "--datos", str(raiz / "datos.json")]
    assert main(argv) == 1
    # Los ajustes que propondrá el script de T-19.
    informe = cm.report_path(raiz, 1)
    texto = informe.read_text(encoding="utf-8")
    seccion = "## Ajustes propuestos\n"
    antes, despues = texto.split(seccion)
    despues = despues.replace(
        f"\n{ca.NONE}\n", f"\n{AJUSTE_1.line()}\n{AJUSTE_2.line()}\n", 1
    )
    informe.write_text(antes + seccion + despues, encoding="utf-8")
    return raiz


def _ficheros(raiz: Path) -> dict[str, str]:
    return {
        str(p.relative_to(raiz)): p.read_text(encoding="utf-8")
        for p in sorted(raiz.rglob("*"))
        if p.is_file()
    }


def _n1(raiz: Path) -> list[str] | None:
    ruta = raiz / "docs/specs/hito-1/correccion.tareas.yaml"
    if not ruta.exists():
        return None
    return [t["comprobacion"] for t in yaml.safe_load(ruta.read_text())["tareas"]]


def test_el_informe_de_partida(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    informe = cm.read_report(cm.report_path(raiz, 1).read_text(encoding="utf-8"))
    assert [(c.id, c.record.result) for c in informe.checks] == [
        ("V1", "pasa"),
        ("V2", "falla"),
        ("V3", "no-ejecutada"),
    ]
    assert [a.adjustment for a in informe.adjustments] == [AJUSTE_1, AJUSTE_2]
    assert _n1(raiz) == ["V2"]


def test_al_siguiente_hito_quita_la_tarea_del_n1(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    hecho = cm.apply_marks(raiz, 1, "V2: al siguiente hito")
    assert hecho.checks == {"V2": cc.Record("V2", "falla", next_milestone=True)}
    texto = cm.report_path(raiz, 1).read_text(encoding="utf-8")
    assert (
        f"- [ ] {DOS}\n"
        "  Comprobación `V2`: falla · al siguiente hito <!-- menairos:comprobacion "
        "id=V2 resultado=falla siguiente=si -->\n"
        "  No pasa: código 1.\n"
    ) in texto
    assert _n1(raiz) is None
    # Una relectura sigue cuadrando: aplicar otra vez la misma marca no cambia nada.
    antes = _ficheros(raiz)
    cm.apply_marks(raiz, 1, "V2: al siguiente hito")
    assert _ficheros(raiz) == antes


def test_pedro_juzga_una_no_ejecutada(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    cm.apply_marks(raiz, 1, "V3: falla")
    texto = cm.report_path(raiz, 1).read_text(encoding="utf-8")
    assert (
        f"- [ ] {TRES}\n"
        "  Comprobación `V3`: falla · juzgada por Pedro <!-- menairos:comprobacion "
        "id=V3 resultado=falla origen=pedro -->\n"
        "  No pasa: lo juzgó Pedro en su revisión.\n"
    ) in texto
    assert _n1(raiz) == ["V2", "V3"]


def test_pedro_da_por_buena_una_no_ejecutada(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    cm.apply_marks(raiz, 1, "V3: pasa")
    texto = cm.report_path(raiz, 1).read_text(encoding="utf-8")
    assert (
        f"- [x] {TRES}\n"
        "  Comprobación `V3`: pasa · juzgada por Pedro <!-- menairos:comprobacion "
        "id=V3 resultado=pasa origen=pedro -->\n\n## Métricas\n"
    ) in texto
    assert _n1(raiz) == ["V2"]


def test_relanzar_necesita_su_resultado_de_esta_sesion(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    # Un resultado de antes del informe no vale.
    viejo = cc.save(raiz, 1, "V3", "menairos entorno --comprobar", cc.Outcome("pasa"))
    informe = cm.report_path(raiz, 1)
    antes_del_informe = informe.stat().st_mtime - 60
    os.utime(viejo, (antes_del_informe, antes_del_informe))
    antes = _ficheros(raiz)
    with pytest.raises(cm.MarksError) as error:
        cm.apply_marks(raiz, 1, "V3: relanzar")
    assert "menairos informe 1 --comprobacion V3" in error.value.problems[0]
    assert _ficheros(raiz) == antes
    time.sleep(0.01)
    cc.save(raiz, 1, "V3", "menairos entorno --comprobar", cc.Outcome("falla", "c 2"))
    cm.apply_marks(raiz, 1, "V3: relanzar")
    assert _n1(raiz) == ["V2", "V3"]
    texto = cm.report_path(raiz, 1).read_text(encoding="utf-8")
    assert "id=V3 resultado=falla -->\n  No pasa: c 2.\n" in texto


def test_un_ajuste_aceptado_se_escribe_y_uno_rechazado_no(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    hecho = cm.apply_marks(raiz, 1, "A1: acepto\nA2: rechazo")
    assert (hecho.accepted, hecho.rejected) == (("A1",), ("A2",))
    toml = (raiz / "menairos.toml").read_text(encoding="utf-8")
    assert toml == TOML + "\n[guardarrailes]\nsesiones_por_tarea = 10\n"
    texto = cm.report_path(raiz, 1).read_text(encoding="utf-8")
    assert "valor=10 estado=aceptado -->" in texto
    assert 'valor="manual" estado=rechazado -->' in texto


def test_en_una_segunda_ronda_un_ajuste_aceptado_se_queda(tmp_path: Path) -> None:
    """Lo que no se cita conserva su estado; un rechazado se puede aceptar luego."""
    raiz = _proyecto(tmp_path)
    cm.apply_marks(raiz, 1, "A1: acepto")
    escrito = (raiz / "menairos.toml").read_text(encoding="utf-8")
    hecho = cm.apply_marks(raiz, 1, "V2: al siguiente hito")
    assert (hecho.accepted, hecho.rejected) == ((), ("A2",))
    assert (raiz / "menairos.toml").read_text(encoding="utf-8") == escrito
    texto = cm.report_path(raiz, 1).read_text(encoding="utf-8")
    assert "valor=10 estado=aceptado -->" in texto
    hecho = cm.apply_marks(raiz, 1, "A1: acepto\nA2: acepto")
    assert hecho.accepted == ("A2",)
    toml = (raiz / "menairos.toml").read_text(encoding="utf-8")
    assert 'defecto = "manual"' in toml and toml.count("sesiones_por_tarea") == 1


def test_un_ajuste_no_citado_queda_rechazado(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    cm.apply_marks(raiz, 1, "Sin ajustes.")
    assert (raiz / "menairos.toml").read_text(encoding="utf-8") == TOML


def test_con_un_error_no_se_escribe_nada(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    antes = _ficheros(raiz)
    with pytest.raises(cm.MarksError):
        cm.apply_marks(raiz, 1, "V2: al siguiente hito\nA1: acepto\nV9: falla")
    assert _ficheros(raiz) == antes


def test_la_cli_aplica_las_marcas_del_json_de_la_revision(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path)
    capsys.readouterr()
    cambios = raiz / "cambios.json"
    cambios.write_text(json.dumps({"cuerpo": "V2: al siguiente hito"}), "utf-8")
    argv = ["informe", "1", "--raiz", str(raiz), "--aplicar-marcas", str(cambios)]
    assert main([*argv, "--json"]) == 0
    salida = json.loads(capsys.readouterr().out)
    assert salida["comprobaciones"]["V2"]["siguiente"] is True
    assert salida["n1"] is None
    cambios.write_text(json.dumps({"cuerpo": "V7: falla"}), "utf-8")
    assert main([*argv, "--json"]) == 1
    assert "V7 no es ninguna" in json.loads(capsys.readouterr().out)["motivos"][0]


def test_sin_informe_no_hay_nada_que_marcar(tmp_path: Path) -> None:
    with pytest.raises(cm.MarksError, match="no hay informe que marcar"):
        cm.apply_marks(tmp_path, 1, "V1: pasa")


@pytest.mark.parametrize(
    ("defecto", "n1"), [("automatico", ["V2", "V3"]), ("manual", ["V2"])]
)
def test_en_un_proyecto_manual_la_cli_no_toca_el_n1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], defecto: str, n1: list[str]
) -> None:
    """T-19: el cierre en manual sigue el camino del H0, sin YAML del N.1. En
    automático, «V3: falla» lo reescribe con V2 y V3; en manual se queda como estaba."""
    raiz = _proyecto(tmp_path)
    toml = raiz / "menairos.toml"
    toml.write_text(
        TOML.replace('defecto = "automatico"', f'defecto = "{defecto}"'), "utf-8"
    )
    cambios = raiz / "cambios.json"
    cambios.write_text(json.dumps({"cuerpo": "V3: falla"}), "utf-8")
    argv = ["informe", "1", "--raiz", str(raiz), "--aplicar-marcas", str(cambios)]
    capsys.readouterr()
    assert main([*argv, "--json"]) == 0
    salida = json.loads(capsys.readouterr().out)
    assert salida["comprobaciones"]["V3"]["resultado"] == "falla"
    assert _n1(raiz) == n1
    assert (salida["n1"] is None) == (defecto == "manual")


# ── T-19: el piloto y la lectura de las revisiones de Pedro ─────────────────


def test_un_ajuste_no_aplicable_en_el_piloto_no_se_puede_aceptar() -> None:
    """P9: la política del primer hito del piloto se puede rechazar, no aceptar."""
    with pytest.raises(cm.MarksError) as error:
        cm.parse("A1: acepto", {}, {"A1": None}, {"A1"})
    assert "no aplicable en el piloto" in error.value.problems[0]
    assert cm.parse("A1: rechazo", {}, {"A1": None}, {"A1"}).adjustments == {
        "A1": False
    }
    assert cm.parse("A2: acepto", {}, {"A1": None, "A2": None}, {"A1"}).adjustments


def test_orders_lee_solo_la_gramatica_de_cada_marca() -> None:
    """Para las revisiones de Pedro: lo que pidió, se pudiera aplicar o no."""
    cuerpo = (
        "Hola.\n\n- V4: relanzar\nV2: al siguiente hito\n- a1: Acepto\n"
        "A2: rechazado\nV3: pasa\nA9: acepto\n> A3: acepto\n\n```\nA4: acepto\n```\n"
        "V5: no es nada\nV6 nada\n"
    )
    assert cm.orders(cuerpo) == [
        ("V4", "relanzar"),
        ("V2", "siguiente"),
        ("A1", "aceptado"),
        ("A2", "rechazado"),
        ("V3", "pasa"),
        ("A9", "aceptado"),
    ]
