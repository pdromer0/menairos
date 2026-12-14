"""Tests del YAML del N.1 en el PR de cierre (T-18, R-06; P3 y P14).

Una tarea por ✅ que falla, sin las no-ejecutadas ni las marcadas «al siguiente
hito»; sin fallos, no hay fichero. Los datos son sintéticos.
"""

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from menairos import closing_checks as cc
from menairos import closing_data, closing_n1
from menairos.cli import main
from menairos.environment.core import Result
from menairos.schemas import validate
from menairos.spec_validation import milestones_with_tasks, target_problem

TOML = """\
[menairos]
version = "3.0.0"

[proyecto]
nombre = "ejemplo"
repo = "ejemplo/ejemplo"

[stack]
plantillas = ["base"]
"""
UNO = "✅ La primera funciona — `uv run pytest tests/uno.py`"
DOS = "✅ La primera funciona bien — `uv run pytest tests/dos.py`"
TRES = "✅ La tercera — `menairos entorno --comprobar`"
TAREAS = [{"id": "T-01"}, {"id": "T-07"}, {"id": "T-03"}]


def _fallo(ident: str, texto: str, resultado: str = "falla", **marcas: Any) -> Any:
    return closing_n1.Failed(ident, texto, cc.Record(ident, resultado, **marcas))


def test_sin_fallos_no_hay_n1() -> None:
    comprobaciones = [
        _fallo("V1", UNO, "pasa"),
        _fallo("V2", DOS, "no-ejecutada"),
        _fallo("V3", TRES, next_milestone=True),
    ]
    assert closing_n1.correction(1, TAREAS, comprobaciones) is None


def test_una_tarea_por_cada_falla_con_su_id_estable() -> None:
    """V2 y V3 fallan: T-(7+2) y T-(7+3), aunque V1 no falle; cumple el esquema."""
    comprobaciones = [
        _fallo("V1", UNO, "pasa"),
        _fallo("V2", DOS),
        _fallo("V3", TRES),
    ]
    documento = closing_n1.correction(1, TAREAS, comprobaciones)
    assert documento is not None
    assert validate("tareas", documento) == []
    assert documento["hito"] == 1
    assert documento["titulo"] == "Hito 1.1 — Corrección"
    assert documento["tareas"][0] == {
        "id": "T-09",
        "titulo": "Corregir la comprobación V2",
        "rama": "fix/h1.1-v2",
        "area": "correccion",
        "modo": "automatico",
        "especificacion": ["../hito-1.md#validación-funcional"],
        "criterios_aceptacion": [
            "La comprobación V2 de la validación funcional del hito 1 pasa: La "
            "primera funciona bien — `uv run pytest tests/dos.py`"
        ],
        "comprobacion": "V2",
    }
    assert [t["id"] for t in documento["tareas"]] == ["T-09", "T-10"]


def test_dos_comprobaciones_de_texto_parecido_son_dos_tareas_distintas() -> None:
    documento = closing_n1.correction(1, TAREAS, [_fallo("V1", UNO), _fallo("V2", DOS)])
    assert documento is not None
    tareas = documento["tareas"]
    assert [(t["comprobacion"], t["rama"]) for t in tareas] == [
        ("V1", "fix/h1.1-v1"),
        ("V2", "fix/h1.1-v2"),
    ]


def test_las_marcadas_al_siguiente_hito_no_entran() -> None:
    comprobaciones = [_fallo("V2", DOS, next_milestone=True), _fallo("V3", TRES)]
    documento = closing_n1.correction(1, TAREAS, comprobaciones)
    assert documento is not None
    assert [t["comprobacion"] for t in documento["tareas"]] == ["V3"]


def test_escribir_nada_borra_el_que_habia(tmp_path: Path) -> None:
    documento = closing_n1.correction(1, TAREAS, [_fallo("V1", UNO)])
    ruta = closing_n1.write(tmp_path, 1, documento)
    assert ruta == tmp_path / "docs/specs/hito-1/correccion.tareas.yaml"
    assert yaml.safe_load(ruta.read_text(encoding="utf-8")) == documento
    closing_n1.write(tmp_path, 1, None)
    assert not ruta.exists()


def test_el_n1_no_cambia_el_hito_mas_alto(tmp_path: Path) -> None:
    specs = tmp_path / "docs" / "specs"
    specs.mkdir(parents=True)
    (specs / "hito-1.tareas.yaml").write_text("x", encoding="utf-8")
    closing_n1.write(tmp_path, 1, closing_n1.correction(1, TAREAS, [_fallo("V1", UNO)]))
    assert milestones_with_tasks(tmp_path) == [1]


# ── Desde la CLI: solo con --datos ──────────────────────────────────────────

HITO_MD = f"""\
# Hito 1 — Ejemplo

## Validación funcional

- {UNO}
- 👁 La segunda se ve bien.
- {TRES}
"""


def _proyecto(raiz: Path) -> Path:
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
    (specs / "hito-1.tareas.yaml").write_text(
        yaml.safe_dump(tareas, allow_unicode=True), encoding="utf-8"
    )
    (specs / "hito-1.md").write_text(HITO_MD, encoding="utf-8")
    decisiones = {
        "tarea": "T-04",
        "decisiones": [
            {
                "id": "T-04-D1",
                "decision": "Una",
                "motivo": "Uno",
                "alternativas": ["Otra"],
                "reversibilidad": "reversible",
                "impacto": "bajo",
                "decidido_por": "pedro",
            }
        ],
    }
    (specs / "hito-1" / "decisiones" / "T-04.yaml").write_text(
        yaml.safe_dump(decisiones, allow_unicode=True), encoding="utf-8"
    )
    datos = {
        "version": 2,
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
    return raiz


def _datos(raiz: Path, capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    argv = ["informe", "1", "--raiz", str(raiz), "--datos", str(raiz / "datos.json")]
    main([*argv, "--json"])
    return json.loads(capsys.readouterr().out)


def test_datos_escribe_el_n1_con_las_que_fallan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path)
    cc.save(raiz, 1, "V1", "uv run pytest tests/uno.py", cc.Outcome("pasa"))
    cc.save(
        raiz, 1, "V2", "menairos entorno --comprobar", cc.Outcome("falla", "código 1")
    )
    salida = _datos(raiz, capsys)
    ruta = raiz / "docs/specs/hito-1/correccion.tareas.yaml"
    assert salida["n1"] == str(ruta)
    documento = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    assert [(t["id"], t["comprobacion"]) for t in documento["tareas"]] == [
        ("T-06", "V2")
    ]
    # El enlace se resuelve desde la carpeta del YAML, como en contexto.
    (enlace,) = documento["tareas"][0]["especificacion"]
    nombre, _, ancla = enlace.partition("#")
    assert target_problem(raiz, raiz.resolve(), ruta.parent, nombre) is None
    assert ancla == "validación-funcional"


def test_datos_sin_fallos_no_deja_n1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Una no-ejecutada no es un fallo: tampoco hay N.1 (lo bloquea --aprobar)."""
    raiz = _proyecto(tmp_path)
    viejo = raiz / "docs/specs/hito-1/correccion.tareas.yaml"
    viejo.write_text("de antes", encoding="utf-8")
    cc.save(raiz, 1, "V1", "uv run pytest tests/uno.py", cc.Outcome("pasa"))
    assert _datos(raiz, capsys)["n1"] is None
    assert not viejo.exists()


class _Falla:
    """Una máquina en la que toda orden sale con 1."""

    def run(self, argv: Any, **opciones: Any) -> Result:
        del argv, opciones
        return Result(1)


def test_el_informe_local_no_escribe_el_n1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = _proyecto(tmp_path)
    datos = json.loads((raiz / "datos.json").read_text(encoding="utf-8"))

    def recoge(*argumentos: Any) -> closing_data.Collected:
        del argumentos
        return closing_data.from_json(datos, "ejemplo/ejemplo", 1)

    monkeypatch.setattr("menairos.milestone_report.collect", recoge)
    monkeypatch.setattr("menairos.environment.core.default_system", _Falla)
    assert main(["informe", "1", "--raiz", str(raiz)]) == 1
    assert not (raiz / "docs/specs/hito-1/correccion.tareas.yaml").exists()
