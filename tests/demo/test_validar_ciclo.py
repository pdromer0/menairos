"""Demo funcional del hito 0: «/validar-spec: la capa 1 detecta un ciclo de
dependencias sembrado a propósito» (hito-0.md, «Validación funcional»).

Un proyecto sintético con las ocho fases escritas al que se le siembra un ciclo:
`spec validar` lo detecta, y con él no se revisa ni se publica.
"""

import json
from pathlib import Path

import pytest
from ayuda_spec import proyecto, rellenar

from menairos.cli import main

CICLO = """\
hito: 1
titulo: "Primer hito"
tareas:
  - id: T-01
    titulo: "Primera"
    rama: feat/h1-primera
    depende_de: [T-02]
    area: general
    especificacion: ["hito-1.md#objetivo"]
    criterios_aceptacion: ["Algo que se pueda comprobar"]
  - id: T-02
    titulo: "Segunda"
    rama: feat/h1-segunda
    depende_de: [T-01]
    area: general
    especificacion: ["hito-1.md#objetivo"]
    criterios_aceptacion: ["Otra cosa que se pueda comprobar"]
"""


def test_la_capa_1_detecta_un_ciclo_sembrado(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = proyecto(tmp_path / "demo")
    for fase in range(1, 9):
        rellenar(raiz, fase)
    raices = ["--raiz", str(raiz)]
    assert main(["spec", "validar", *raices]) == 0
    (raiz / "docs/specs/hito-1.tareas.yaml").write_text(CICLO, encoding="utf-8")
    capsys.readouterr()

    assert main(["spec", "validar", "--json", *raices]) == 1
    errores = json.loads(capsys.readouterr().out)["errores"]
    assert [e["codigo"] for e in errores] == ["E07"]
    assert "T-01 → T-02 → T-01" in errores[0]["mensaje"]
    assert main(["spec", "revision", "preparar", *raices]) == 1
    assert main(["spec", "publicar", "--seco", *raices]) == 1
