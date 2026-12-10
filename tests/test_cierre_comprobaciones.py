"""Tests del id y el resultado de cada ✅ (T-18, R-07 y R-27).

El registro de cada ✅ en el informe, la ejecución de una sola comprobación con
el origen de su resultado, lo que se guarda para el informe y cómo lo lee el
`--aprobar` del H0. Los datos son sintéticos.
"""

import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from menairos import closing_checks as cc
from menairos.cli import main
from menairos.closing_report import Failure, read_report
from menairos.environment.core import Result
from menairos.milestone_metrics import Metrics
from menairos.milestone_report import (
    Check,
    DecisionsSummary,
    MilestoneReport,
    render_report,
)

FICHERO = "docs/specs/hito-1/informe.md"
VERDE = "✅ La primera funciona — `uv run pytest tests/uno.py`"
OJO = "👁 La segunda se ve bien."
ROJA = "✅ La tercera también — `menairos entorno --comprobar`"

HITO_MD = f"""\
# Hito 1 — Ejemplo

## Validación funcional

- {VERDE}
- {OJO}
- {ROJA}
"""


class _Maquina:
    """Da un ``Result`` fijo por orden y anota las llamadas."""

    def __init__(self, respuestas: Mapping[str, Result] | None = None) -> None:
        self.respuestas = dict(respuestas or {})
        self.llamadas: list[tuple[str, ...]] = []
        self.error: OSError | None = None

    def run(
        self,
        argv: Sequence[str],
        cwd: Path | None = None,
        timeout: float = 120,
        env: Mapping[str, str] | None = None,
    ) -> Result:
        del cwd, timeout, env
        self.llamadas.append(tuple(argv))
        if self.error is not None:
            raise self.error
        return self.respuestas.get(" ".join(argv), Result(0))


# ── El registro ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("registro", "linea"),
    [
        (
            cc.Record("V1", "pasa"),
            "  Comprobación `V1`: pasa <!-- menairos:comprobacion id=V1 "
            "resultado=pasa -->",
        ),
        (
            cc.Record("V2", "falla"),
            "  Comprobación `V2`: falla <!-- menairos:comprobacion id=V2 "
            "resultado=falla -->",
        ),
        (
            cc.Record("V3", "no-ejecutada"),
            "  Comprobación `V3`: no-ejecutada <!-- menairos:comprobacion id=V3 "
            "resultado=no-ejecutada -->",
        ),
        (
            cc.Record("V12", "falla", next_milestone=True),
            "  Comprobación `V12`: falla · al siguiente hito <!-- "
            "menairos:comprobacion id=V12 resultado=falla siguiente=si -->",
        ),
        (
            cc.Record("V4", "pasa", by_pedro=True),
            "  Comprobación `V4`: pasa · juzgada por Pedro <!-- "
            "menairos:comprobacion id=V4 resultado=pasa origen=pedro -->",
        ),
    ],
)
def test_el_formato_del_registro_y_su_lectura(registro: cc.Record, linea: str) -> None:
    assert registro.line() == linea
    assert cc.read_record(linea) == registro
    assert cc.read_record(linea.strip()) == registro


@pytest.mark.parametrize(
    "linea",
    [
        # El texto dice V1 y la marca, V2.
        "Comprobación `V1`: pasa <!-- menairos:comprobacion id=V2 resultado=pasa -->",
        # El texto no es el que da la marca.
        "Comprobación `V1`: pasa <!-- menairos:comprobacion id=V1 resultado=falla -->",
        "Comprobación `V1`: falla <!-- menairos:comprobacion id=V1 resultado=falla "
        "siguiente=si -->",
        # Combinaciones que no valen.
        "Comprobación `V1`: pasa · al siguiente hito <!-- menairos:comprobacion "
        "id=V1 resultado=pasa siguiente=si -->",
        "Comprobación `V1`: no-ejecutada · juzgada por Pedro <!-- "
        "menairos:comprobacion id=V1 resultado=no-ejecutada origen=pedro -->",
        # Ids y resultados que no existen.
        "Comprobación `V0`: pasa <!-- menairos:comprobacion id=V0 resultado=pasa -->",
        "Comprobación `V1`: rota <!-- menairos:comprobacion id=V1 resultado=rota -->",
        "Comprobación `V1`: pasa",
    ],
)
def test_un_registro_que_no_cuadra_es_un_error(linea: str) -> None:
    assert cc.is_record(linea)
    with pytest.raises(cc.BadRecord):
        cc.read_record(linea)


def test_los_ids_son_solo_de_las_automaticas_y_en_orden() -> None:
    textos = [VERDE, OJO, ROJA, OJO, VERDE]
    assert cc.check_ids(textos) == ["V1", None, "V2", None, "V3"]


def test_solo_cuenta_para_el_n1_una_falla_no_marcada() -> None:
    assert cc.Record("V1", "falla").counts
    assert not cc.Record("V1", "falla", next_milestone=True).counts
    assert not cc.Record("V1", "no-ejecutada").counts
    assert not cc.Record("V1", "pasa").counts


# ── La ejecución y el origen del resultado ──────────────────────────────────


@pytest.mark.parametrize(
    ("resultado", "esperado"),
    [
        (Result(0), cc.Outcome("pasa")),
        (Result(1), cc.Outcome("falla", "salió con código 1")),
        # La propia orden sale con 127 o 124: se ejecutó, y falla.
        (Result(127), cc.Outcome("falla", "salió con código 127")),
        (Result(124), cc.Outcome("falla", "salió con código 124")),
        # El sistema no la llegó a terminar.
        (
            Result(127, ran=False),
            cc.Outcome("no-ejecutada", "no se encontró el programa «uv»"),
        ),
        (Result(124, ran=False), cc.Outcome("no-ejecutada", "no terminó en 600 s")),
        (Result(9, ran=False), cc.Outcome("no-ejecutada", "no llegó a terminar")),
    ],
)
def test_el_resultado_depende_de_si_la_orden_llego_a_ejecutarse(
    tmp_path: Path, resultado: Result, esperado: cc.Outcome
) -> None:
    maquina = _Maquina({"uv run pytest": resultado})
    assert cc.run("uv run pytest", tmp_path, maquina) == esperado


def test_lo_que_no_se_puede_lanzar_es_no_ejecutada(tmp_path: Path) -> None:
    maquina = _Maquina()
    assert cc.run("echo 'sin cerrar", tmp_path, maquina).result == "no-ejecutada"
    assert cc.run("   ", tmp_path, maquina) == cc.Outcome(
        "no-ejecutada", "la orden está vacía"
    )
    maquina.error = PermissionError(13, "Permission denied")
    assert cc.run("uv run pytest", tmp_path, maquina) == cc.Outcome(
        "no-ejecutada", "no se pudo ejecutar: Permission denied"
    )


# ── El resultado guardado ───────────────────────────────────────────────────


def test_un_resultado_guardado_se_lee_si_es_de_la_misma_orden(tmp_path: Path) -> None:
    salida = cc.Outcome("falla", "salió con código 1")
    ruta = cc.save(tmp_path, 1, "V2", "menairos entorno --comprobar", salida)
    assert ruta == tmp_path / ".cache/menairos/comprobaciones/hito-1/V2.json"
    assert cc.load(tmp_path, 1, "V2", "menairos entorno --comprobar") == salida
    otra = cc.load(tmp_path, 1, "V2", "otra orden")
    assert otra == cc.Outcome(
        "no-ejecutada", "su resultado guardado no es de esta orden"
    )


def test_sin_resultado_guardado_la_comprobacion_no_se_ejecuto(tmp_path: Path) -> None:
    assert cc.load(tmp_path, 1, "V1", "x") == cc.Outcome(
        "no-ejecutada", "no se ejecutó en esta sesión"
    )


@pytest.mark.parametrize(
    "contenido",
    [
        "no es json",
        json.dumps({"id": "V1", "orden": "x", "resultado": "rota", "nota": None}),
        json.dumps({"id": "V1", "orden": "x", "resultado": "pasa", "nota": "algo"}),
        json.dumps({"id": "V1", "orden": "x", "resultado": "falla", "nota": None}),
    ],
)
def test_un_resultado_guardado_ilegible_es_no_ejecutada(
    tmp_path: Path, contenido: str
) -> None:
    ruta = cc.result_path(tmp_path, 1, "V1")
    ruta.parent.mkdir(parents=True)
    ruta.write_text(contenido, encoding="utf-8")
    assert cc.load(tmp_path, 1, "V1", "x").result == "no-ejecutada"


# ── `menairos informe N --comprobacion Vk` ──────────────────────────────────


def _proyecto(raiz: Path) -> Path:
    specs = raiz / "docs" / "specs"
    specs.mkdir(parents=True)
    (specs / "hito-1.md").write_text(HITO_MD, encoding="utf-8")
    return raiz


def test_la_orden_ejecuta_solo_esa_comprobacion_y_guarda_su_resultado(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    maquina = _Maquina({"menairos entorno --comprobar": Result(3)})
    monkeypatch.setattr("menairos.environment.core.default_system", lambda: maquina)
    raiz = _proyecto(tmp_path)
    argv = ["informe", "1", "--comprobacion", "V2", "--raiz", str(raiz), "--json"]
    assert main(argv) == 1
    salida = json.loads(capsys.readouterr().out)
    assert salida["id"] == "V2" and salida["resultado"] == "falla"
    assert maquina.llamadas == [("menairos", "entorno", "--comprobar")]
    guardado = cc.load(raiz, 1, "V2", "menairos entorno --comprobar")
    assert guardado == cc.Outcome("falla", "salió con código 3")


def test_la_orden_sale_con_0_si_la_comprobacion_pasa(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("menairos.environment.core.default_system", _Maquina)
    argv = ["informe", "1", "--comprobacion", "V1", "--raiz", str(_proyecto(tmp_path))]
    assert main(argv) == 0
    assert capsys.readouterr().out.startswith("V1: pasa")


@pytest.mark.parametrize("ident", ["V3", "V11"])
def test_una_comprobacion_que_no_existe_sale_con_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], ident: str
) -> None:
    argv = ["informe", "1", "--comprobacion", ident, "--raiz", str(_proyecto(tmp_path))]
    assert main(argv) == 2
    assert f"no tiene la comprobación ✅ «{ident}»" in capsys.readouterr().err


@pytest.mark.parametrize("ident", ["v1", "V01", "1", "V1 "])
def test_un_id_mal_escrito_lo_rechaza_la_cli(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], ident: str
) -> None:
    with pytest.raises(SystemExit) as salida:
        main(["informe", "1", "--comprobacion", ident, "--raiz", str(tmp_path)])
    assert salida.value.code == 2
    assert "no es el id de una comprobación" in capsys.readouterr().err


# ── La lectura del `--aprobar` del H0 ───────────────────────────────────────


def _informe(roja: str = "falla") -> str:
    nota = None if roja == "pasa" else "salió con código 2"
    return render_report(
        MilestoneReport(
            milestone=1,
            file=FICHERO,
            decisions=DecisionsSummary(0, 0, 0, ()),
            checks=(
                Check(1, VERDE, "uv run pytest tests/uno.py", True, None, "V1", "pasa"),
                Check(2, OJO, None, None),
                Check(
                    3,
                    ROJA,
                    "menairos entorno --comprobar",
                    roja == "pasa",
                    nota,
                    "V2",
                    roja,
                ),
            ),
            metrics=Metrics((), 0),
            annex=(),
            modules=(),
            errors=(),
        )
    )


def _lee(texto: str) -> tuple[tuple[Failure, ...], list[str]]:
    texto = texto.replace("Versión: pendiente", "Versión: 1.0.0")
    texto = texto.replace("- [ ] 👁", "- [x] 👁")
    leido = read_report(texto, FICHERO, (), (VERDE, OJO, ROJA))
    return leido.failures, [e.message for e in leido.errors]


def test_el_h0_lee_un_informe_con_registros() -> None:
    assert _lee(_informe("pasa")) == ((), [])


def test_un_registro_que_no_pasa_es_una_automatica_que_no_pasa() -> None:
    texto = _informe("falla").replace("  No pasa: salió con código 2.\n", "")
    texto = texto.replace("- [ ] ✅ La tercera", "- [x] ✅ La tercera")
    _, errores = _lee(texto)
    assert errores and "una ✅ que no pasa" in errores[0]


def test_con_su_marca_de_fallo_el_registro_no_entra_en_el_texto_del_fallo() -> None:
    texto = _informe("falla").replace(
        "- [ ] ✅ La tercera también — `menairos entorno --comprobar`",
        "- [!] ✅ La tercera también — `menairos entorno --comprobar` fallo: rompe",
    )
    fallos, errores = _lee(texto)
    assert errores == []
    assert fallos == (Failure(ROJA, "rompe"),)


def test_un_registro_roto_o_repetido_es_un_error_de_la_lectura() -> None:
    linea = cc.Record("V2", "falla").line()
    roto = _informe("falla").replace(linea, linea.replace("id=V2", "id=V3"))
    assert any("registro no válido" in e for e in _lee(roto)[1])
    doble = _informe("falla").replace(linea, f"{linea}\n{linea}")
    assert any("más de un registro" in e for e in _lee(doble)[1])
