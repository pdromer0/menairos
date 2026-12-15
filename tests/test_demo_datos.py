"""Tests de la semilla de la demo del H1 (T-20): el mini-hito sintético de 4 tareas.

La semilla vive en ``tests/demo/datos/menairos-demo-h1`` y se superpone al esqueleto de
``menairos spec nuevo``. Aquí se comprueba que valida, que cubre los cuatro casos de la
demo y que, con el consumo de un mini-hito de ese tamaño, el cierre propone dos ajustes
de umbrales (R-21): ni de política ni de ``[modelos]``. Datos sintéticos y literales.
"""

import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
from ayuda_demo import (
    HITO,
    SEMBRADA,
    SEMILLA,
    SUFIJO,
    con_semilla,
    configuracion,
    tareas,
)

from menairos import closing_proposals
from menairos.app_comments import SessionMetrics
from menairos.cli import main
from menairos.closing_data import Consumption, SessionRow
from menairos.schemas import apply_defaults

SONNET = ("claude-sonnet-4-5", 10, 900, 0, 0)


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    return con_semilla(tmp_path / "demo")


def test_la_semilla_pasa_spec_validar(raiz: Path) -> None:
    assert main(["spec", "validar", "--raiz", str(raiz)]) == 0


def test_la_configuracion_es_la_de_un_repo_automatico_con_version_dev(
    raiz: Path,
) -> None:
    config = configuracion(raiz)
    assert config["menairos"]["version"] == "3.1.0-dev"
    assert config["proyecto"]["repo"] == "pdromer0/menairos-demo-h1"
    assert config["modo"]["defecto"] == "automatico"
    assert config["revisores"]["spec"] == "claude"
    assert config["stack"]["plantillas"] == ["base", "python-uv"]


def test_las_cuatro_tareas_van_en_cadena_y_solo_la_segunda_es_critica(
    raiz: Path,
) -> None:
    lista = tareas(raiz)
    assert [t["id"] for t in lista] == ["T-01", "T-02", "T-03", "T-04"]
    # R-37: con paralelismo 1, cada una depende de la anterior.
    assert [t["depende_de"] for t in lista] == [[], ["T-01"], ["T-02"], ["T-03"]]
    assert [bool(t.get("critica")) for t in lista] == [False, True, False, False]
    assert lista[1]["motivo_critica"]


def test_el_escalado_lo_provoca_un_criterio_que_solo_decide_pedro(raiz: Path) -> None:
    tercera = tareas(raiz)[2]
    criterios = " ".join(tercera["criterios_aceptacion"])
    assert "Pedro" in criterios
    assert "escala" in criterios
    texto = (raiz / HITO).read_text(encoding="utf-8")
    assert "lo decide Pedro" in texto


def test_la_comprobacion_sembrada_es_la_cuarta_y_nadie_la_implementa(
    raiz: Path,
) -> None:
    texto = (raiz / HITO).read_text(encoding="utf-8")
    comprobaciones = re.findall(r"^- ✅ .* — `(.+)`$", texto, flags=re.MULTILINE)
    assert len(comprobaciones) == 4
    assert comprobaciones[3] == f"uv run pytest {SEMBRADA}"
    # Fuera de ``testpaths``: el ``ci`` de la demo (su N3) no la recoge y puede pasar.
    assert SEMBRADA.startswith("aceptacion/")
    assert not any(c.startswith("uv run pytest tests/") for c in comprobaciones[3:])
    assert (raiz / SEMBRADA).is_file()
    # Ninguna tarea pide implementar ``agrupar``: la cuarta lo excluye de forma expresa.
    for tarea in tareas(raiz):
        criterios = " ".join(tarea["criterios_aceptacion"])
        if "agrupar" in criterios:
            assert tarea["id"] == "T-04"
            assert "no se implementa" in criterios


def test_la_semilla_tiene_la_comprobacion_sembrada_con_los_dos_casos() -> None:
    texto = (SEMILLA / f"{SEMBRADA}{SUFIJO}").read_text(encoding="utf-8")
    assert "from menairos_demo_h1.agrupar import agrupar" in texto
    assert texto.count("def test_") == 2


def _fila(tarea: str, papel: str, intento: int, turnos: int, ms: int) -> SessionRow:
    return SessionRow(
        tarea, papel, intento, 1, SessionMetrics(ms, turnos, (SONNET,), None, None)
    )


def _propone(raiz: Path, *filas: SessionRow) -> list[tuple[str, Any, bool]]:
    texto = (raiz / "menairos.toml").read_text(encoding="utf-8")
    config = apply_defaults("menairos", tomllib.loads(texto))
    (raiz / "docs" / "specs" / "hito-1" / "decisiones").mkdir(parents=True)
    uso = Consumption(len(filas), filas, (), False)
    con_defectos = [
        {"critica": False, "complejidad": "normal", **t} for t in tareas(raiz)
    ]
    hechos = closing_proposals.propose(raiz, 1, config, texto, con_defectos, uso)
    return [(a.key, a.value, a.pilot) for a in hechos]


MS_12_MIN = 12 * 60_000
MS_5_MIN = 5 * 60_000
IMPLEMENTACION = (
    ("T-01", "implementar", 1, 30),
    ("T-02", "implementar", 1, 25),
    ("T-03", "implementar", 1, 20),  # la sesión que escala
    ("T-03", "implementar", 2, 28),  # la relanzada tras la respuesta de Pedro
    ("T-04", "implementar", 1, 22),
)
REVISION = tuple((t, "revisar", 1, 8) for t in ("T-01", "T-02", "T-03", "T-04"))


def _sesiones(*datos: tuple[str, str, int, int]) -> list[SessionRow]:
    return [
        _fila(
            t, papel, intento, turnos, MS_12_MIN if papel == "implementar" else MS_5_MIN
        )
        for t, papel, intento, turnos in datos
    ]


def test_cinco_sesiones_de_implementacion_dan_dos_ajustes_a_la_baja(
    raiz: Path,
) -> None:
    # up(30) - 25 = 11 turnos y up(12) + 15 - 20 = 10 minutos (100 y 90 de serie).
    hecho = _propone(raiz, *_sesiones(*IMPLEMENTACION, *REVISION))
    assert hecho == [
        ("guardarrailes.max_turnos.implementacion", 11, False),
        ("guardarrailes.timeout_min.implementacion", 10, False),
    ]


def test_con_cuatro_sesiones_de_implementacion_no_baja_ningun_umbral(
    raiz: Path,
) -> None:
    # Versión incorrecta: sin el quinto dato no se propone nada (P7, MIN_DOWN = 5).
    assert _propone(raiz, *_sesiones(*IMPLEMENTACION[:4], *REVISION)) == []


def test_la_revision_con_cuatro_sesiones_no_propone_nada(raiz: Path) -> None:
    # Cuatro ``revisar`` (una por tarea) no llegan a 5: solo los dos de implementación.
    hecho = _propone(raiz, *_sesiones(*IMPLEMENTACION, *REVISION))
    assert not [k for k, _, _ in hecho if k.endswith(".revision")]


def test_cuatro_tareas_no_llegan_a_los_minimos_de_politica_ni_de_modelos(
    raiz: Path,
) -> None:
    hecho = _propone(raiz, *_sesiones(*IMPLEMENTACION, *REVISION))
    claves = [k for k, _, _ in hecho]
    assert closing_proposals.POLICY_KEY not in claves
    assert closing_proposals.MODELS_KEY not in claves
    assert "guardarrailes.sesiones_por_tarea" not in claves


def test_el_n1_implementa_agrupar_y_la_especificacion_lo_define(raiz: Path) -> None:
    # R-03, R-11 y R-13: sin esta definición, el N.1 no sabría qué dejar en verde.
    texto = (raiz / HITO).read_text(encoding="utf-8")
    assert "## Agrupar (el N.1)" in texto
    assert "El N.1 implementa `agrupar` y no toca esa" in texto
    assert "agrupar(valores)" in (raiz / "docs" / "diseno.md").read_text("utf-8")
