"""Las sesiones del día y el tope diario (T-11, hito-1.md 3.1).

Las ejecuciones y sus jobs están en el doble de GitHub, con las formas de la API
(``total_count`` y la lista). Datos sintéticos.
"""

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from doble_github import FakeGitHub

from menairos import cli, consumption
from menairos.github import GitHub

REPO = "ejemplo/ejemplo"
DIA = date(2026, 12, 8)
TOML = f"""[menairos]
version = "3.1.0-dev"

[proyecto]
nombre = "ejemplo"
repo = "{REPO}"

[stack]
plantillas = ["base"]
"""

_ids = iter(range(5000, 100000))


def ejecucion(
    doble: FakeGitHub,
    fino: str,
    jobs: list[dict[str, Any]],
    *,
    creada: str = "2026-12-08T10:00:00Z",
    actualizada: str = "2026-12-08T11:00:00Z",
    conclusion: str | None = "success",
) -> int:
    ident = next(_ids)
    doble.workflow_runs.setdefault(fino, []).insert(
        0,
        {
            "id": ident,
            "created_at": creada,
            "updated_at": actualizada,
            "status": "completed",
            "conclusion": conclusion,
        },
    )
    doble.run_jobs[ident] = jobs
    return ident


def job(
    nombre: str = "sesion / sesion",
    arranque: str | None = "2026-12-08T10:01:00Z",
    *,
    estado: str = "completed",
    conclusion: str | None = "success",
    intento: int = 1,
    ident: int | None = None,
    pasos: bool = True,
) -> dict[str, Any]:
    return {
        "id": ident if ident is not None else next(_ids),
        "name": nombre,
        "status": estado,
        "conclusion": conclusion,
        "started_at": arranque,
        "run_attempt": intento,
        "steps": [{"name": "Set up job", "status": "completed"}] if pasos else [],
    }


def vacio(doble: FakeGitHub) -> None:
    for fino in consumption.session_workflows():
        doble.workflow_runs.setdefault(fino, [])


def cuenta(doble: FakeGitHub, tope: int = 15, dia: date = DIA) -> consumption.Count:
    return consumption.count(GitHub(doble), REPO, dia, tope)


def test_los_finos_que_cuentan_son_los_que_llaman_a_sesion() -> None:
    finos = consumption.session_workflows()
    assert {"implementar.yml", "revisar.yml", "fusion.yml"} <= set(finos)
    assert "politica.yml" not in finos
    assert "seguimiento.yml" not in finos
    assert len(finos) == len(set(finos))


def test_cuenta_los_jobs_sesion_que_arrancaron_ese_dia(
    doble_github: FakeGitHub,
) -> None:
    vacio(doble_github)
    ejecucion(
        doble_github,
        "implementar.yml",
        [job("preparar / preparar"), job(), job("publicar / publicar")],
    )
    ejecucion(doble_github, "revisar.yml", [job(), job("sesion / tope")])
    ejecucion(doble_github, "fusion.yml", [job("fusionar / decidir")])
    assert cuenta(doble_github).sessions == 2


@pytest.mark.parametrize("conclusion", ["failure", "cancelled", "timed_out"])
def test_una_sesion_cortada_cuenta(doble_github: FakeGitHub, conclusion: str) -> None:
    vacio(doble_github)
    ejecucion(doble_github, "implementar.yml", [job(conclusion=conclusion)])
    assert cuenta(doble_github).sessions == 1


def test_una_sesion_en_marcha_cuenta_y_una_en_cola_no(doble_github: FakeGitHub) -> None:
    vacio(doble_github)
    ejecucion(
        doble_github,
        "implementar.yml",
        [job(estado="in_progress", conclusion=None)],
    )
    ejecucion(
        doble_github,
        "revisar.yml",
        [job(estado="queued", conclusion=None, arranque="2026-12-08T10:00:00Z")],
    )
    assert cuenta(doble_github).sessions == 1


def test_un_job_saltado_no_cuenta_ni_se_leen_las_ejecuciones_saltadas(
    doble_github: FakeGitHub,
) -> None:
    vacio(doble_github)
    ejecucion(doble_github, "fusion.yml", [job(conclusion="skipped")])
    saltada = ejecucion(doble_github, "fusion.yml", [job()], conclusion="skipped")
    assert cuenta(doble_github).sessions == 0
    assert not doble_github.calls_to("GET", f"repos/{REPO}/actions/runs/{saltada}/jobs")


def test_el_dia_es_el_utc_del_arranque(doble_github: FakeGitHub) -> None:
    vacio(doble_github)
    ejecucion(
        doble_github,
        "implementar.yml",
        [
            job(arranque="2026-12-08T23:59:59Z"),
            job(arranque="2026-12-09T00:00:00Z"),
            job(arranque="2026-12-09T00:30:00+01:00"),
            job(arranque="2026-12-07T23:59:59Z"),
        ],
        actualizada="2026-12-09T01:00:00Z",
    )
    assert cuenta(doble_github).sessions == 2
    assert cuenta(doble_github, dia=date(2026, 12, 9)).sessions == 1


def test_una_ejecucion_de_ayer_cuya_sesion_arranca_hoy_cuenta_hoy(
    doble_github: FakeGitHub,
) -> None:
    vacio(doble_github)
    ejecucion(
        doble_github,
        "implementar.yml",
        [job("preparar / preparar", "2026-12-07T23:58:00Z"), job()],
        creada="2026-12-07T23:57:00Z",
    )
    assert cuenta(doble_github).sessions == 1
    consulta = doble_github.calls_to(
        "GET", f"repos/{REPO}/actions/workflows/implementar.yml/runs"
    )[0].query
    assert consulta["created"] == ">=2026-12-07"


def test_una_ejecucion_que_no_cambio_hoy_no_se_lee(doble_github: FakeGitHub) -> None:
    vacio(doble_github)
    vieja = ejecucion(
        doble_github,
        "revisar.yml",
        [job(arranque="2026-12-07T10:00:00Z")],
        creada="2026-12-07T09:00:00Z",
        actualizada="2026-12-07T11:00:00Z",
    )
    assert cuenta(doble_github).sessions == 0
    assert not doble_github.calls_to("GET", f"repos/{REPO}/actions/runs/{vieja}/jobs")


def test_la_reejecucion_del_publicador_no_cuenta(doble_github: FakeGitHub) -> None:
    """Medido en la ejecución 48022825181: el job que no se repite se copia al
    intento nuevo con otro id y el mismo started_at."""
    vacio(doble_github)
    ejecucion(
        doble_github,
        "implementar.yml",
        [
            job("preparar / preparar", "2026-12-08T08:46:48Z"),
            job(arranque="2026-12-08T08:47:10Z"),
            job("publicar / publicar", "2026-12-08T08:48:00Z", conclusion="failure"),
            job("preparar / preparar", "2026-12-08T08:46:48Z", intento=2),
            job(arranque="2026-12-08T08:47:10Z", intento=2),
            job("publicar / publicar", "2026-12-08T11:23:23Z", intento=2),
        ],
    )
    hecho = cuenta(doble_github, tope=2)
    assert hecho.sessions == 1
    assert hecho.launch


def test_reejecutar_la_sesion_si_cuenta(doble_github: FakeGitHub) -> None:
    vacio(doble_github)
    ejecucion(
        doble_github,
        "implementar.yml",
        [
            job(arranque="2026-12-08T08:47:10Z", conclusion="failure"),
            job(arranque="2026-12-08T11:22:28Z", intento=2),
        ],
    )
    assert cuenta(doble_github).sessions == 2


def test_el_mismo_job_repetido_cuenta_una_vez(doble_github: FakeGitHub) -> None:
    vacio(doble_github)
    repetido = job(ident=4242)
    ejecucion(doble_github, "implementar.yml", [repetido, dict(repetido)])
    assert cuenta(doble_github).sessions == 1


def test_lee_todas_las_paginas(doble_github: FakeGitHub) -> None:
    vacio(doble_github)
    for _ in range(105):
        ejecucion(doble_github, "fusion.yml", [job("fusionar / decidir")])
    ejecucion(doble_github, "fusion.yml", [job()])
    grande = [job("fusionar / decidir") for _ in range(120)] + [job()]
    ejecucion(doble_github, "revisar.yml", grande)
    assert cuenta(doble_github).sessions == 2


def test_un_fino_que_no_existe_no_tiene_sesiones(doble_github: FakeGitHub) -> None:
    doble_github.workflow_runs["implementar.yml"] = []
    ejecucion(doble_github, "implementar.yml", [job()])
    assert cuenta(doble_github).sessions == 1


@pytest.mark.parametrize(
    "ruta",
    [
        rf"repos/{REPO}/actions/workflows/revisar\.yml/runs",
        rf"repos/{REPO}/actions/runs/[0-9]+/jobs",
    ],
)
def test_un_error_de_github_falla_cerrado(doble_github: FakeGitHub, ruta: str) -> None:
    vacio(doble_github)
    ejecucion(doble_github, "revisar.yml", [job()])
    doble_github.fail(500, path=re.compile(ruta), times=None)
    with pytest.raises(consumption.Unreadable):
        cuenta(doble_github)


def test_una_lista_mas_corta_que_su_total_falla_cerrado(
    doble_github: FakeGitHub,
) -> None:
    vacio(doble_github)
    ejecucion(doble_github, "implementar.yml", [job()])
    doble_github.runs_hidden = 1
    with pytest.raises(consumption.Unreadable, match="sin la lista entera"):
        cuenta(doble_github)


def test_un_job_sesion_arrancado_sin_fecha_falla_cerrado(
    doble_github: FakeGitHub,
) -> None:
    vacio(doble_github)
    ejecucion(doble_github, "implementar.yml", [job(arranque=None)])
    with pytest.raises(consumption.Unreadable):
        cuenta(doble_github)


@pytest.mark.parametrize(("sesiones", "lanzar"), [(14, True), (15, False), (16, False)])
def test_el_tope_cabe_por_debajo_y_no_en_el_limite(sesiones: int, lanzar: bool) -> None:
    assert consumption.Count(DIA, sesiones, 15).launch is lanzar


def proyecto(tmp_path: Path, extra: str = "") -> Path:
    raiz = tmp_path / "proyecto"
    raiz.mkdir(parents=True)
    (raiz / "menairos.toml").write_text(TOML + extra, encoding="utf-8")
    return raiz


def test_el_tope_es_sesiones_dia_y_actua_tambien_en_observacion(
    tmp_path: Path,
) -> None:
    assert consumption.daily_cap(proyecto(tmp_path)) == 15
    raiz = proyecto(
        tmp_path / "b",
        "\n[guardarrailes]\nsesiones_dia = 3\nmodo_observacion = true\n",
    )
    tope = consumption.daily_cap(raiz)
    assert tope == 3
    assert not consumption.Count(DIA, 3, tope).launch


def test_consumo_dia_da_el_json(
    tmp_path: Path, doble_github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = proyecto(tmp_path, "\n[guardarrailes]\nsesiones_dia = 2\n")
    vacio(doble_github)
    ejecucion(doble_github, "implementar.yml", [job()])
    ejecucion(doble_github, "revisar.yml", [job()])
    codigo = cli.main(["consumo", "dia", "--raiz", str(raiz), "--dia", "2026-12-08"])
    assert codigo == 0
    assert json.loads(capsys.readouterr().out) == {
        "dia": "2026-12-08",
        "sesiones": 2,
        "tope": 2,
        "lanzar": False,
    }


def test_consumo_dia_sin_poder_contar_sale_con_2(
    tmp_path: Path, doble_github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = proyecto(tmp_path)
    vacio(doble_github)
    doble_github.runs_hidden = 1
    ejecucion(doble_github, "implementar.yml", [job()])
    codigo = cli.main(["consumo", "dia", "--raiz", str(raiz), "--dia", "2026-12-08"])
    assert codigo == 2
    salida = capsys.readouterr()
    assert salida.out == ""
    assert "no se pueden contar" in salida.err


def test_consumo_dia_rechaza_un_dia_mal_escrito(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as salida:
        cli.main(["consumo", "dia", "--raiz", str(proyecto(tmp_path)), "--dia", "8/12"])
    assert salida.value.code == 2


def test_un_job_cancelado_antes_de_arrancar_no_cuenta(doble_github: FakeGitHub) -> None:
    """GitHub le da started_at aunque ningún runner lo tomara: no tiene pasos."""
    vacio(doble_github)
    ejecucion(
        doble_github,
        "implementar.yml",
        [
            job(arranque="2026-12-08T09:00:00Z", conclusion="cancelled", pasos=False),
            job(conclusion="cancelled"),
        ],
    )
    assert cuenta(doble_github).sessions == 1
