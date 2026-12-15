"""Demo del H1, paso 8: el cierre se aprueba y el N.1 corrige la comprobación (T-20).

«`--aprobar` fusiona el PR de cierre, publica la versión y crea el N.1; el N.1 corrige
la comprobación sembrada sin Pedro, y en `main` solo entra el ajuste aceptado»
(``hito-1.md``, «Validación funcional»). Es una prueba externa: lee ``menairos-demo-h1``
en GitHub de verdad y se lanza con
``MENAIROS_PRUEBAS_EXTERNAS=1 uv run pytest tests/demo/test_h1_n1.py``.

La tarea del N.1 solo enlaza ``#validación-funcional`` (P7): estas pruebas exigen que
implemente ``agrupar`` y que la comprobación sembrada siga como la dejó la semilla.
"""

import base64
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest
from ayuda_h1 import (
    APP_LOGIN,
    CHECKS,
    DUENO,
    REPO,
    checks,
    cliente,
    ejecuciones,
    eventos,
    momento,
    pr_de,
    trabajos,
)

from menairos.github import GitHub

pytestmark = pytest.mark.externa

RAMA_CIERRE = "chore/h1-cierre"
RAMA_N1 = "fix/h1.1-v4"
MILESTONE = "Hito 1.1 — Corrección"
VERSION = "v0.1.0"
SEMILLA = (
    Path(__file__).parent
    / "datos"
    / "menairos-demo-h1"
    / "aceptacion"
    / "test_agrupar.py.plantilla"
)


def _fichero(gh: GitHub, ruta: str, ref: str = "main") -> str:
    datos = gh.get(f"repos/{REPO}/contents/{ruta}", {"ref": ref})
    return base64.b64decode(datos["content"]).decode("utf-8")


def _milestone(gh: GitHub) -> dict[str, Any]:
    todos = gh.get_all(f"repos/{REPO}/milestones", {"state": "all"})
    [n1] = [m for m in todos if m["title"] == MILESTONE]
    return n1


def test_aprobar_fusiona_el_pr_de_cierre_por_squash_y_lo_hace_pedro() -> None:
    gh = cliente()
    pr = pr_de(gh, RAMA_CIERRE)
    assert pr["merged"] is True
    assert pr["merged_by"]["login"] == DUENO
    assert pr["merge_commit_sha"]
    cabeza = gh.get(f"repos/{REPO}/commits/{pr['merge_commit_sha']}")
    assert len(cabeza["parents"]) == 1, "fusión por squash: un solo padre"
    assert cabeza["commit"]["message"].startswith("chore: cierre del hito 1 (#")


def test_aprobar_publica_la_etiqueta_y_la_release_de_la_version_del_proyecto() -> None:
    gh = cliente()
    pr = pr_de(gh, RAMA_CIERRE)
    etiqueta = gh.get(f"repos/{REPO}/git/ref/tags/{VERSION}")
    assert etiqueta["object"]["sha"] == pr["merge_commit_sha"]
    release = gh.get(f"repos/{REPO}/releases/tags/{VERSION}")
    assert release["draft"] is False
    assert release["target_commitish"] in (pr["merge_commit_sha"], "main")
    pyproject = tomllib.loads(_fichero(gh, "pyproject.toml"))
    assert pyproject["project"]["version"] == VERSION.removeprefix("v")


def test_aprobar_crea_el_n1_completo_con_la_marca_de_publicacion() -> None:
    gh = cliente()
    n1 = _milestone(gh)
    assert "menairos:publicado hito=1" in n1["description"]
    tareas = [
        i
        for i in gh.get_all(
            f"repos/{REPO}/issues", {"milestone": n1["number"], "state": "all"}
        )
        if "pull_request" not in i
    ]
    assert [t["title"] for t in tareas] == ["T-08 · Corregir la comprobación V4"]
    etiquetas = {e["name"] for e in tareas[0]["labels"]}
    assert {"tipo:tarea", "modo:automatico", "area:correccion"} <= etiquetas


def test_el_orquestador_lanza_el_n1_con_el_dispatch_de_pedro_tras_el_cierre() -> None:
    gh = cliente()
    fusion = momento(pr_de(gh, RAMA_CIERRE)["merged_at"])
    lanzadas = [
        e
        for e in ejecuciones(gh, "orquestador.yml", event="workflow_dispatch")
        if momento(e["created_at"]) >= fusion
        and e["triggering_actor"]["login"] == DUENO
    ]
    assert lanzadas, "ningún workflow_dispatch del orquestador tras el cierre"
    primera = min(lanzadas, key=lambda e: e["created_at"])
    assert trabajos(gh, primera["id"])["sesion / sesion"]["conclusion"] == "success"


def test_el_n1_se_fusiona_solo_con_los_tres_checks_y_sin_pedro() -> None:
    gh = cliente()
    pr = pr_de(gh, RAMA_N1)
    assert pr["merged"] is True
    assert pr["user"]["login"] == APP_LOGIN
    assert pr["merged_by"]["login"] == APP_LOGIN
    for nombre, integracion in CHECKS.items():
        hecho = checks(gh, pr["head"]["sha"])[nombre]
        assert hecho["conclusion"] == "success", nombre
        assert hecho["app"]["id"] == integracion, nombre
    lista = eventos(gh, pr["number"])
    assert [e for e in lista if e["actor"]["login"] == DUENO] == []
    assert not [e for e in lista if e["event"] in ("labeled", "assigned")]


def test_el_n1_implementa_agrupar_sin_tocar_la_comprobacion_sembrada() -> None:
    gh = cliente()
    assert _fichero(gh, "aceptacion/test_agrupar.py") == SEMILLA.read_text("utf-8")
    pr = pr_de(gh, RAMA_N1)
    ficheros = [
        f["filename"] for f in gh.get_all(f"repos/{REPO}/pulls/{pr['number']}/files")
    ]
    assert "src/menairos_demo_h1/agrupar.py" in ficheros
    assert "aceptacion/test_agrupar.py" not in ficheros


def test_la_comprobacion_sembrada_pasa_con_el_agrupar_de_main(tmp_path: Path) -> None:
    """V4 pasa de verdad: se ejecuta la sembrada con el `agrupar` que hay en `main`."""
    gh = cliente()
    paquete = tmp_path / "src" / "menairos_demo_h1"
    paquete.mkdir(parents=True)
    for ruta in ("__init__.py", "agrupar.py"):
        (paquete / ruta).write_text(
            _fichero(gh, f"src/menairos_demo_h1/{ruta}"), encoding="utf-8"
        )
    (tmp_path / "aceptacion").mkdir()
    prueba = tmp_path / "aceptacion" / "test_agrupar.py"
    prueba.write_text(_fichero(gh, "aceptacion/test_agrupar.py"), encoding="utf-8")
    # `-I` ignora PYTHONPATH y el directorio actual: se añade a mano el paquete.
    orden = (
        "import sys, pytest; sys.path.insert(0, 'src'); "
        "sys.exit(pytest.main(['-q', '-p', 'no:cacheprovider', 'aceptacion']))"
    )
    hecho = subprocess.run(
        [sys.executable, "-I", "-c", orden],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert hecho.returncode == 0, hecho.stdout + hecho.stderr
    assert "2 passed" in hecho.stdout


def test_en_main_solo_entro_el_ajuste_aceptado_y_no_los_rechazados() -> None:
    config = tomllib.loads(_fichero(cliente(), "menairos.toml"))
    guardarrailes = config["guardarrailes"]
    assert guardarrailes["max_turnos"] == {"implementacion": 82}
    assert "timeout_min" not in guardarrailes, "A3 y A4 estaban rechazados"
    assert set(guardarrailes) == {"max_turnos"}
