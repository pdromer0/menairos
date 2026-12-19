"""Tests de los datos del informe fuera de la sesión (T-18, B1 y A3).

``informe N --recoger`` lee GitHub antes de la sesión de ``cerrar`` y solo guarda
lo que escribió un autor de confianza o lleva la marca de la App; ``informe N
--datos`` escribe el informe con eso, sin ninguna llamada y con los resultados
que guardó ``--comprobacion``. Los datos son sintéticos.
"""

import json
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml
from doble_github import APP_BOT, IMPOSTOR_BOT, FakeGitHub, user

from menairos import app_comments as ac
from menairos import closing_checks as cc
from menairos import closing_data, notices
from menairos.app_comments import Observed, Trip
from menairos.cli import main
from menairos.environment.core import Result
from menairos.github import ForbiddenRequest, GitHub
from menairos.milestone_report import build_report, render_report
from menairos.task_issues import Fingerprint, marker_text
from menairos.tracking import tracking_mark

REPO = "ejemplo/ejemplo"
HUELLA = Fingerprint("a" * 16, "b" * 16, "c" * 16)
TOML = """\
[menairos]
version = "3.0.0"

[proyecto]
nombre = "ejemplo"
repo = "ejemplo/ejemplo"

[stack]
plantillas = ["base"]
"""
HITO_MD = """\
# Hito 1 — Ejemplo

## Validación funcional

- ✅ La primera funciona — `uv run pytest tests/uno.py`
- 👁 La segunda se ve bien.
- ✅ La tercera también — `menairos entorno --comprobar`
"""


def _proyecto(raiz: Path, toml: str = TOML) -> Path:
    specs = raiz / "docs" / "specs"
    (specs / "hito-1" / "decisiones").mkdir(parents=True)
    (raiz / "menairos.toml").write_text(toml, encoding="utf-8")
    tareas = {
        "hito": 1,
        "titulo": "Ejemplo",
        "tareas": [
            {
                "id": f"T-0{n}",
                "titulo": f"Tarea {n}",
                "rama": f"feat/h1-tarea-{n}",
                "especificacion": ["hito-1.md"],
                "criterios_aceptacion": ["Funciona"],
            }
            for n in (1, 2)
        ],
    }
    (specs / "hito-1.tareas.yaml").write_text(
        yaml.safe_dump(tareas, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    (specs / "hito-1.md").write_text(HITO_MD, encoding="utf-8")
    decisiones = {
        "tarea": "T-01",
        "decisiones": [
            {
                "id": "T-01-D1",
                "decision": "Una",
                "motivo": "Uno",
                "alternativas": ["Otra"],
                "reversibilidad": "reversible",
                "impacto": "bajo",
                "decidido_por": "pedro",
            }
        ],
    }
    (specs / "hito-1" / "decisiones" / "T-01.yaml").write_text(
        yaml.safe_dump(decisiones, allow_unicode=True), encoding="utf-8"
    )
    return raiz


def _metricas(
    tarea: str,
    papel: str,
    ejecucion: int,
    turnos: int,
    avisos: tuple[str, ...] | None = (),
    programas: dict[str, int] | None = None,
) -> str:
    marca = ac.Mark("metricas", 1, tarea, papel, 1, ejecucion, f"{ejecucion:016x}")
    datos = {
        "duracion_ms": 60_000,
        "turnos": turnos,
        "modelos": [
            {
                "modelo": "claude-sonnet",
                "tokens_entrada": 10,
                "tokens_salida": 2,
                "tokens_cache_lectura": 0,
                "tokens_cache_creacion": 0,
            }
        ],
    }
    return ac.metrics_comment(
        marca,
        datos,
        Observed((Trip("sesion-turnos", turnos, 100),), {"Bash": 1}, avisos, programas),
    )


def _aviso(codigo: str, dia: date) -> str:
    aviso = notices.Notice(codigo, 1, dia.isoformat(), sessions=12, cap=15)
    return f"{aviso.mark(1, 7).text}\n{aviso.text(7)}\n"


def _github() -> FakeGitHub:
    """Dos tareas publicadas y su seguimiento, con comentarios de la App y de otros."""
    doble = FakeGitHub()
    for n in (1, 2):
        cuerpo = f"Tarea {n}\n\n{marker_text(f'T-0{n}', 1, None, HUELLA)}"
        doble.add_issue(f"T-0{n} · Tarea {n}", cuerpo)
    doble.add_comment(1, _metricas("T-01", "implementar", 11, 40), APP_BOT)
    doble.add_comment(1, _metricas("T-01", "revisar", 12, 9), APP_BOT)
    # El mismo comentario dos veces (un publicador repetido) es una sesión.
    doble.add_comment(1, _metricas("T-01", "revisar", 12, 9), APP_BOT)
    doble.add_comment(2, _metricas("T-02", "implementar", 21, 30), APP_BOT)
    # Lo que imita a la App sin serlo no entra (A3).
    doble.add_comment(2, _metricas("T-02", "corregir", 99, 999), user("otro"))
    doble.add_comment(2, _metricas("T-02", "corregir", 98, 998), IMPOSTOR_BOT)
    seguimiento = doble.add_issue(
        "Seguimiento", f"{tracking_mark(1, 5).text}\nLa tabla.\n", author=APP_BOT
    )["number"]
    doble.add_comment(seguimiento, _metricas("cierre", "cerrar", 31, 50), APP_BOT)
    doble.add_comment(
        seguimiento, _aviso(notices.BUDGET_WARNING, date(2026, 12, 9)), APP_BOT
    )
    doble.add_comment(seguimiento, _aviso(notices.BUDGET, date(2026, 12, 10)), APP_BOT)
    # Un aviso con el texto de otro día que su marca no es de verdad.
    falso = _aviso(notices.BUDGET, date(2026, 12, 11)).replace(
        "2026-12-11", "2026-12-01"
    )
    doble.add_comment(seguimiento, falso, APP_BOT)
    doble.add_comment(seguimiento, _aviso(notices.BUDGET, date(2026, 12, 3)), user("x"))
    return doble


def _recoge(raiz: Path, doble: FakeGitHub) -> closing_data.Collected:
    cliente = GitHub(doble, sleep=doble.sleeps.append, read_only=True)
    pares = [("T-01", "feat/h1-tarea-1"), ("T-02", "feat/h1-tarea-2")]
    del raiz
    return closing_data.collect(cliente, REPO, 1, pares)


# ── Lo que se recoge ────────────────────────────────────────────────────────


def test_solo_se_recogen_las_metricas_de_la_app(tmp_path: Path) -> None:
    datos = _recoge(tmp_path, _github())
    filas = [(r.task, r.role, r.run) for r in datos.consumption.sessions]
    assert filas == [
        ("T-01", "implementar", 11),
        ("T-01", "revisar", 12),
        ("T-02", "implementar", 21),
        ("cierre", "cerrar", 31),
    ]
    assert datos.consumption.published == 2
    assert datos.consumption.task_sessions == 3


def test_solo_se_recogen_los_avisos_de_presupuesto_de_la_app_con_su_dia(
    tmp_path: Path,
) -> None:
    datos = _recoge(tmp_path, _github())
    assert datos.consumption.notices == (
        closing_data.BudgetNotice("presupuesto-aviso", "2026-12-09"),
        closing_data.BudgetNotice("presupuesto", "2026-12-10"),
    )


def test_los_datos_se_guardan_y_se_leen_igual(tmp_path: Path) -> None:
    datos = _recoge(tmp_path, _github())
    ruta = closing_data.write(tmp_path / "datos.json", datos)
    assert closing_data.read(ruta, REPO, 1) == datos


def test_una_rama_con_guion_bajo_se_lee(tmp_path: Path) -> None:
    """El esquema de tareas admite «_» en la rama."""
    datos = _datos_json(tmp_path)
    datos["metricas"]["tareas"][0]["rama"] = "feat/h1_datos"
    leidos = closing_data.from_json(datos, REPO, 1)
    assert leidos.metrics.tasks[0].branch == "feat/h1_datos"


def test_recoger_con_una_peticion_rechazada_sale_con_2(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def rechaza(*argumentos: Any) -> closing_data.Collected:
        raise ForbiddenRequest("un enlace fuera de la API")

    monkeypatch.setattr(closing_data, "collect", rechaza)
    raiz = _proyecto(tmp_path)
    argv = ["informe", "1", "--raiz", str(raiz), "--recoger", str(tmp_path / "d")]
    assert main(argv) == 2
    assert "rechazó una petición" in capsys.readouterr().err


def _datos_json(tmp_path: Path) -> dict[str, Any]:
    return closing_data.to_json(_recoge(tmp_path, _github()))


@pytest.mark.parametrize(
    "cambio",
    [
        lambda d: d.update(hito=2),
        lambda d: d.update(version=2),
        lambda d: d.update(extra=1),
        lambda d: d["consumo"].update(cierre_previo=1),
        lambda d: d["consumo"].pop("cierre_previo"),
        lambda d: d["consumo"]["sesiones"][0].update(tarea="T-01; rm"),
        lambda d: d["consumo"]["sesiones"][0].update(turnos=-1),
        lambda d: d["consumo"]["sesiones"][0].update(turnos=True),
        lambda d: d["consumo"]["sesiones"][0].update(avisos=["otro"]),
        lambda d: d["consumo"]["sesiones"][0].update(avisos=[["n3-sin-dato"]]),
        lambda d: d["consumo"]["sesiones"][0].update(avisos="n3-sin-dato"),
        lambda d: d["consumo"]["sesiones"][0].pop("avisos"),
        lambda d: d["consumo"]["sesiones"][0].update(programas={"npm ci": 1}),
        lambda d: d["consumo"]["sesiones"][0].update(programas={"npm": -1}),
        lambda d: d["consumo"]["sesiones"][0].update(programas=["npm"]),
        lambda d: d["consumo"]["sesiones"][0].pop("programas"),
        lambda d: d["consumo"]["avisos"][0].update(dia="2026-13-01"),
        lambda d: d["consumo"]["avisos"][0].update(codigo="parado"),
        lambda d: d["revisor"].update({"T-01": ["no es una decisión"]}),
    ],
)
def test_unos_datos_que_no_son_los_de_recoger_se_rechazan(
    tmp_path: Path, cambio: Any
) -> None:
    datos = _datos_json(tmp_path)
    cambio(datos)
    with pytest.raises(closing_data.BadData):
        closing_data.from_json(datos, REPO, 1)


# ── El informe con los datos, sin red ───────────────────────────────────────


class _SinRed:
    """Un cliente que no deja hacer ninguna llamada."""

    def __getattr__(self, nombre: str) -> Any:
        raise AssertionError(f"llamada a GitHub: {nombre}")


class _Maquina:
    def __init__(self) -> None:
        self.llamadas: list[tuple[str, ...]] = []

    def run(
        self,
        argv: Sequence[str],
        cwd: Path | None = None,
        timeout: float = 120,
        env: Mapping[str, str] | None = None,
    ) -> Result:
        del cwd, timeout, env
        self.llamadas.append(tuple(argv))
        return Result(0)


def test_con_los_datos_no_hay_llamadas_ni_ordenes(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    datos = _recoge(raiz, _github())
    cc.save(raiz, 1, "V1", "uv run pytest tests/uno.py", cc.Outcome("pasa"))
    maquina = _Maquina()
    informe = build_report(
        raiz,
        1,
        client=_SinRed(),  # pyright: ignore[reportArgumentType]
        runner=maquina,
        data=datos,
    )
    assert informe.ok, informe.errors
    assert maquina.llamadas == []
    assert [(c.id, c.result, c.note) for c in informe.checks if c.id] == [
        ("V1", "pasa", None),
        ("V2", "no-ejecutada", "no se ejecutó en esta sesión"),
    ]


def test_la_seccion_de_consumo(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    informe = build_report(raiz, 1, runner=_Maquina(), data=_recoge(raiz, _github()))
    texto = render_report(informe)
    seccion = texto.split("## Consumo y guardarraíles\n", 1)[1].split("\n## ", 1)[0]
    assert "4 sesiones con métricas (3 de las tareas)" in seccion
    assert "| T-01 | revisar | 1 | 12 | 0:01:00 | 9 |" in seccion
    assert "| `claude-sonnet` | 40 | 8 | 0 | 0 |" in seccion
    assert "- T-02 · implementar · intento 1: `sesion-turnos` · 30 de 100" in seccion
    assert "`Bash` 4" in seccion
    assert "- 2026-12-09: cerca del tope\n- 2026-12-10: agotado" in seccion
    assert "Sin disparo: 3 sesiones de las tareas." in seccion


def _seccion(tmp_path: Path, doble: FakeGitHub) -> str:
    raiz = _proyecto(tmp_path)
    datos = _recoge(raiz, doble)
    datos = closing_data.from_json(closing_data.to_json(datos), REPO, 1)
    texto = render_report(build_report(raiz, 1, runner=_Maquina(), data=datos))
    return texto.split("## Consumo y guardarraíles\n", 1)[1].split("\n## ", 1)[0]


def test_los_avisos_de_las_sesiones_cuentan_en_el_informe(tmp_path: Path) -> None:
    """Los de un run en verde con la tarea entregada (T-01 del hito 2). Un
    comentario de la v3.1.1 no los lleva: sin dato, que no es ninguno."""
    doble = _github()
    tope = ("tope-con-entrega", "n3-sin-dato")
    doble.add_comment(2, _metricas("T-02", "corregir", 22, 9, tope), APP_BOT)
    doble.add_comment(
        2, _metricas("T-02", "corregir", 23, 9, ("n3-sin-dato",)), APP_BOT
    )
    doble.add_comment(2, _metricas("T-02", "corregir", 24, 9, None), APP_BOT)
    assert (
        "**Avisos de las sesiones**\n\n"
        "3 en total: `n3-sin-dato` 2, `tope-con-entrega` 1.\n\n"
        "- T-02 · corregir · intento 1: `tope-con-entrega`\n"
        "- T-02 · corregir · intento 1: `n3-sin-dato`\n"
        "- T-02 · corregir · intento 1: `n3-sin-dato`\n\n"
        "Sin dato en 1 sesiones.\n"
    ) in _seccion(tmp_path, doble)


def test_los_programas_denegados_llegan_al_informe(tmp_path: Path) -> None:
    """El dato de #133, sin el artefacto, que caduca a los 7 días."""
    doble = _github()
    for ejecucion, programas in (
        (22, {"npm": 3, "otro": 1}),
        (23, {"npm": 1}),
        (24, {}),
    ):
        cuerpo = _metricas("T-02", "corregir", ejecucion, 9, (), programas)
        doble.add_comment(2, cuerpo, APP_BOT)
    assert (
        "**Órdenes denegadas, por programa**\n\n"
        "`npm` (4) · `otro` (1)\n"
        "Sin dato en 4 sesiones.\n"
    ) in _seccion(tmp_path, doble)


def test_sin_avisos_el_informe_lo_dice(tmp_path: Path) -> None:
    assert "**Avisos de las sesiones**\n\nNinguno.\n" in _seccion(tmp_path, _github())


def test_el_disparo_del_hito_sale_con_sesiones_por_tarea(tmp_path: Path) -> None:
    """Con 2 tareas y sesiones_por_tarea = 1, 3 sesiones de las tareas disparan."""
    toml = TOML + "\n[guardarrailes]\nsesiones_por_tarea = 1\n"
    raiz = _proyecto(tmp_path, toml)
    informe = build_report(raiz, 1, runner=_Maquina(), data=_recoge(raiz, _github()))
    assert informe.trips == (Trip("hito-sesiones", 3, 2),)
    assert "- Disparo: `hito-sesiones` · 3 de 2" in render_report(informe)


# ── La CLI ──────────────────────────────────────────────────────────────────


def test_recoger_y_datos_desde_la_cli(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raiz = _proyecto(tmp_path)
    doble = _github()
    monkeypatch.setattr(
        "menairos.cli.GitHub", lambda **opciones: GitHub(doble, **opciones)
    )
    fichero = tmp_path / "datos.json"
    assert main(["informe", "1", "--raiz", str(raiz), "--recoger", str(fichero)]) == 0
    assert "4 sesiones" in capsys.readouterr().out
    assert json.loads(fichero.read_text(encoding="utf-8"))["hito"] == 1
    llamadas = len(doble.calls)
    argv = ["informe", "1", "--raiz", str(raiz), "--datos", str(fichero), "--json"]
    assert main(argv) == 1  # las dos ✅ quedan no-ejecutadas
    assert len(doble.calls) == llamadas
    salida = json.loads(capsys.readouterr().out)
    assert [c["resultado"] for c in salida["comprobaciones"]] == [
        "no-ejecutada",
        None,
        "no-ejecutada",
    ]
    assert (raiz / "docs/specs/hito-1/informe.md").is_file()


def test_unos_datos_que_no_existen_salen_con_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path)
    argv = ["informe", "1", "--raiz", str(raiz), "--datos", str(tmp_path / "no")]
    assert main(argv) == 2
    assert "créalo con «--recoger»" in capsys.readouterr().err


def test_las_opciones_de_informe_no_van_juntas(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["informe", "1", "--raiz", str(tmp_path), "--datos", "a", "--recoger", "b"]
    assert main(argv) == 2
    assert "--recoger y --datos no van juntas" in capsys.readouterr().err
