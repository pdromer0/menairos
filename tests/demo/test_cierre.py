"""Demo funcional del hito 0: «/cerrar-hito básico: el informe se genera y `--aprobar`
cierra, etiqueta y publica la Release» (hito-0.md, «Validación funcional»).

Un proyecto sintético con su ``origin`` (git de verdad) y GitHub en el doble, por la
CLI como lo lanza /cerrar-hito: ``menairos informe`` lo genera, Pedro lo marca y
``menairos cierre --aprobar`` fusiona el PR de cierre, pone la etiqueta y publica la
Release.
"""

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from ayuda_cierre import (
    INFORME,
    LECCION,
    OJO,
    REPO,
    SIN_LECCIONES,
    VEREDICTOS,
    crear,
    marca_como_pedro,
)
from ayuda_sincronizar import git

from menairos import github
from menairos.cli import main
from menairos.environment import core
from menairos.environment.core import Result
from menairos.milestone_report import LESSONS_HELP


class _TodasPasan:
    """La máquina de las ✅ del informe: todas salen con 0."""

    def __init__(self) -> None:
        self.ordenes: list[list[str]] = []

    def run(
        self,
        argv: Sequence[str],
        cwd: Path | None = None,
        timeout: float = 120,
        env: Mapping[str, str] | None = None,
    ) -> Result:
        self.ordenes.append(list(argv))
        return Result(0, "", "")


def _json(
    capsys: pytest.CaptureFixture[str], *argumentos: str
) -> tuple[int, dict[str, Any]]:
    codigo = main([*argumentos, "--json"])
    return codigo, json.loads(capsys.readouterr().out)


def test_el_informe_se_genera_y_aprobar_cierra_etiqueta_y_publica(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    e = crear(tmp_path, marcar=False)
    raiz = ["--raiz", str(e.raiz)]
    monkeypatch.setattr(github, "default_transport", lambda: e.doble)
    monkeypatch.setattr(github, "default_sleep", e.doble.sleeps.append)

    # /cerrar-hito genera el informe: las dos ✅ pasan y la 👁 queda para Pedro.
    # El de ``crear`` se borra: el que queda es el que escribe la orden.
    (e.raiz / INFORME).unlink()
    maquina = _TodasPasan()
    monkeypatch.setattr(core, "default_system", lambda: maquina)
    codigo, informe = _json(capsys, "informe", "1", *raiz)
    assert (codigo, informe["ok"], informe["informe"]) == (0, True, INFORME)
    assert [(c["tipo"], c["pasa"]) for c in informe["comprobaciones"]] == [
        ("✅", True),
        ("👁", None),
        ("✅", True),
    ]
    assert maquina.ordenes == [
        ["uv", "run", "pytest", "tests/uno.py"],
        ["menairos", "entorno", "--comprobar"],
    ]
    assert "\nVersión: pendiente\n" in (e.raiz / INFORME).read_text("utf-8")

    # Pedro lo marca en el PR de cierre: todo aceptado, la 👁 bien y sin lecciones.
    marca_como_pedro(e, dict.fromkeys(VEREDICTOS, "aceptada"))
    e.marca(
        {
            f"- [!] {OJO}\n  fallo: no carga": f"- [x] {OJO}",
            f"{LESSONS_HELP}\n\n- {LECCION}\n": SIN_LECCIONES,
        }
    )
    marcado = e.sube("informe marcado")

    # Y lo aprueba: fusiona, etiqueta y publica la Release.
    monkeypatch.setattr(core, "default_system", lambda: e.sistema)
    codigo, cierre = _json(capsys, "cierre", "1", "--aprobar", *raiz)
    assert (codigo, cierre["ok"], cierre["errores"]) == (0, True, [])
    assert cierre["pr"] == {
        "numero": e.pr,
        "url": f"https://github.com/{REPO}/pull/{e.pr}",
        "fusionado": True,
    }
    assert e.escrituras() == [
        ("PUT", f"{REPO}/pulls/{e.pr}/merge"),
        ("POST", f"{REPO}/git/refs"),
        ("POST", f"{REPO}/releases"),
    ]
    fusion = git(e.origen, "rev-parse", "main")
    assert fusion != marcado
    assert e.doble.tags == {"v0.1.0": {"type": "commit", "sha": fusion}}
    [release] = e.doble.releases
    assert (release["tag_name"], release["name"]) == ("v0.1.0", "v0.1.0")
    assert release["target_commitish"] == fusion
    assert "\nVersión: 0.1.0\n" in e.en_main(INFORME)
