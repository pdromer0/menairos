"""Las capturas en el informe de cierre de un proyecto web (T-16 del H2).

Un proyecto es web si su stack instala navegadores (``typescript-node``). Su informe
lleva «Capturas»: las imágenes, junto al informe, o «Sin capturas» y el motivo; el
de un proyecto sin web no cambia. Los tests de navegador los hace una máquina falsa
que deja los PNG en la carpeta de ``MENAIROS_CAPTURAS``. Datos sintéticos.
"""

import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest
from doble_github import FakeGitHub
from test_capturas import _bloque, png
from test_informe import TOML, _proyecto, _secciones

from menairos import captures, closing_captures, closing_data
from menairos.cli import main
from menairos.environment.core import Result
from menairos.github import GitHub
from menairos.milestone_report import MilestoneReport, build_report, render_report

WEB = TOML.replace('plantillas = ["base"]', 'plantillas = ["base", "typescript-node"]')
E2E = ("npm", "run", "test:e2e")
CARPETA = Path("docs/specs/hito-1/capturas")
CON_TEXTO = png(antes=(_bloque(b"tEXt", b"Comment\x00dato"),))


class _Maquina:
    """Pasa todas las ✅; ``npm run test:e2e`` deja ``capturas`` y sale con
    ``codigo``."""

    def __init__(
        self,
        capturas: Mapping[str, bytes] | None = None,
        codigo: int = 0,
        salida: str = "",
        termina: bool = True,
    ) -> None:
        self.capturas = dict({"inicio.png": png()} if capturas is None else capturas)
        self.codigo, self.salida, self.termina = codigo, salida, termina
        self.e2e: list[tuple[Path | None, float, dict[str, str]]] = []
        self.otras: list[tuple[str, ...]] = []

    def run(
        self,
        argv: Sequence[str],
        cwd: Path | None = None,
        timeout: float = 120,
        env: Mapping[str, str] | None = None,
    ) -> Result:
        if tuple(argv) != E2E:
            self.otras.append(tuple(argv))
            return Result(0)
        self.e2e.append((cwd, timeout, dict(env or {})))
        carpeta = (env or {}).get(captures.VARIABLE)
        if carpeta is not None:
            for nombre, datos in self.capturas.items():
                (Path(carpeta) / nombre).write_bytes(datos)
        if not self.termina:
            return Result(124, ran=False)
        return Result(self.codigo, self.salida, "")


def _informe(raiz: Path, maquina: _Maquina) -> MilestoneReport:
    doble = FakeGitHub()
    cliente = GitHub(doble, sleep=doble.sleeps.append, read_only=True)
    informe = build_report(raiz, 1, client=cliente, runner=maquina)
    assert informe.ok, informe.errors
    return informe


def _seccion(texto: str) -> list[str]:
    lineas = texto.split("## Capturas\n", 1)[1].split("\n## ", 1)[0]
    return [linea for linea in lineas.splitlines() if linea]


# ── Proyecto web, informe completo ──────────────────────────────────────────


def test_las_capturas_quedan_junto_al_informe_y_el_informe_las_ensena(
    tmp_path: Path,
) -> None:
    raiz = _proyecto(tmp_path, toml=WEB)
    maquina = _Maquina({"inicio.png": png(), "alta-cliente.png": png()})
    texto = render_report(_informe(raiz, maquina))
    assert sorted(p.name for p in (raiz / CARPETA).iterdir()) == [
        "alta-cliente.png",
        "inicio.png",
    ]
    assert (raiz / CARPETA / "inicio.png").read_bytes() == png()
    assert _seccion(texto)[1:] == [
        "![alta-cliente](capturas/alta-cliente.png)",
        "![inicio](capturas/inicio.png)",
    ]
    # Tras la validación funcional, que es donde Pedro mira la web.
    secciones = _secciones(texto)
    assert (
        secciones.index("## Capturas") == secciones.index("## Validación funcional") + 1
    )


def test_los_tests_se_lanzan_una_vez_con_su_variable_y_su_tope(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, toml=WEB)
    maquina = _Maquina()
    _informe(raiz, maquina)
    assert len(maquina.e2e) == 1
    cwd, tope, entorno = maquina.e2e[0]
    assert (cwd, tope) == (raiz, closing_captures.TIMEOUT)
    assert entorno == {
        captures.VARIABLE: str((raiz / closing_captures.WORK_DIR).resolve())
    }


def test_una_rechazada_se_dice_y_las_demas_siguen(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, toml=WEB)
    maquina = _Maquina({"inicio.png": png(), "texto.png": CON_TEXTO, "Mal.png": png()})
    texto = render_report(_informe(raiz, maquina))
    assert [p.name for p in (raiz / CARPETA).iterdir()] == ["inicio.png"]
    seccion = _seccion(texto)
    assert "![inicio](capturas/inicio.png)" in seccion
    assert seccion[-3:] == [
        "Rechazadas, que no se publican:",
        f"- un fichero: {captures.REASONS['nombre']}.",
        f"- «texto.png»: {captures.REASONS['bloque']}.",
    ]
    assert "Mal.png" not in texto


@pytest.mark.parametrize(
    ("maquina", "motivo"),
    [
        (_Maquina({}), "Sin capturas: los tests de navegador no hicieron ninguna."),
        (
            _Maquina(codigo=1),
            "Sin capturas: `npm run test:e2e` salió con código 1.",
        ),
        (
            _Maquina(codigo=1, salida="Error: Executable doesn't exist at /x"),
            "Sin capturas: falta el navegador de Playwright (`npm run test:e2e` "
            "salió con error).",
        ),
        (
            _Maquina(termina=False),
            "Sin capturas: `npm run test:e2e` no terminó en 600 s.",
        ),
    ],
)
def test_sin_capturas_el_informe_lo_dice_y_se_escribe(
    tmp_path: Path, maquina: _Maquina, motivo: str
) -> None:
    raiz = _proyecto(tmp_path, toml=WEB)
    informe = _informe(raiz, maquina)
    assert _seccion(render_report(informe))[1:] == [motivo]
    assert list((raiz / CARPETA).iterdir()) == []
    assert not informe.failed  # las ✅ no cambian por las capturas


def test_si_los_tests_fallan_no_queda_ninguna_ni_las_de_antes(tmp_path: Path) -> None:
    """Las que hicieran antes de fallar podrían enseñar una pantalla rota (P5)."""
    raiz = _proyecto(tmp_path, toml=WEB)
    _informe(raiz, _Maquina())
    assert [p.name for p in (raiz / CARPETA).iterdir()] == ["inicio.png"]
    _informe(raiz, _Maquina({"otra.png": png()}, codigo=1))
    assert list((raiz / CARPETA).iterdir()) == []


def test_una_carpeta_de_trabajo_que_es_un_enlace_no_se_sigue(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, toml=WEB)
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    (fuera / "intacto.txt").write_text("x", encoding="utf-8")
    trabajo = raiz / closing_captures.WORK_DIR
    trabajo.parent.mkdir(parents=True)
    trabajo.symlink_to(fuera)
    _informe(raiz, _Maquina())
    assert (fuera / "intacto.txt").exists()
    assert not trabajo.is_symlink()


# ── Proyecto sin web ────────────────────────────────────────────────────────


def test_el_informe_de_un_proyecto_sin_web_no_cambia(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    maquina = _Maquina()
    informe = _informe(raiz, maquina)
    assert informe.captures is None
    assert maquina.e2e == []
    assert "Capturas" not in render_report(informe)
    assert not (raiz / CARPETA).exists()
    assert not (raiz / closing_captures.RESULT_FILE).exists()


# ── La CLI: --capturas en la sesión, después --datos ────────────────────────


def _cli(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    raiz: Path,
    *argumentos: str,
    maquina: _Maquina | None = None,
) -> tuple[int, str]:
    usada = maquina if maquina is not None else _Maquina()
    monkeypatch.setattr(closing_captures.core, "default_system", lambda: usada)
    codigo = main(["informe", "1", "--raiz", str(raiz), *argumentos])
    return codigo, capsys.readouterr().out


def _datos(raiz: Path) -> Path:
    doble = FakeGitHub()
    cliente = GitHub(doble, sleep=doble.sleeps.append, read_only=True)
    recogidos = closing_data.collect(cliente, "ejemplo/ejemplo", 1, [])
    return closing_data.write(raiz / ".cache" / "datos.json", recogidos)


def test_capturas_y_despues_datos_como_en_la_sesion_de_cerrar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path, toml=WEB)
    maquina = _Maquina({"inicio.png": png(), "texto.png": CON_TEXTO})
    codigo, salida = _cli(
        monkeypatch, capsys, raiz, "--capturas", "--json", maquina=maquina
    )
    assert codigo == 0
    hecho = json.loads(salida)["capturas"]
    assert hecho["estado"] == "hechas"
    assert hecho["aceptadas"] == ["inicio.png"]
    assert hecho["rechazadas"][0]["nombre"] == "texto.png"
    assert hecho["carpeta"] == str(CARPETA)
    assert not (raiz / "docs/specs/hito-1/informe.md").exists()  # solo capturas
    # Con --datos no se lanza nada: se lee lo guardado.
    otra = _Maquina()
    codigo, salida = _cli(
        monkeypatch, capsys, raiz, "--datos", str(_datos(raiz)), "--json", maquina=otra
    )
    assert otra.e2e == []
    assert json.loads(salida)["capturas"]["aceptadas"] == ["inicio.png"]
    texto = (raiz / "docs/specs/hito-1/informe.md").read_text(encoding="utf-8")
    seccion = _seccion(texto)
    assert "![inicio](capturas/inicio.png)" in seccion
    assert f"- «texto.png»: {captures.REASONS['bloque']}." in seccion


@pytest.mark.parametrize("maquina", [_Maquina({}), _Maquina(codigo=1)])
def test_capturas_sale_con_cero_aunque_no_haya_ninguna(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    maquina: _Maquina,
) -> None:
    raiz = _proyecto(tmp_path, toml=WEB)
    codigo, salida = _cli(monkeypatch, capsys, raiz, "--capturas", maquina=maquina)
    assert codigo == 0
    assert salida.startswith("Sin capturas: ")


def test_capturas_en_un_proyecto_sin_web_no_hace_nada(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path)
    maquina = _Maquina()
    codigo, salida = _cli(monkeypatch, capsys, raiz, "--capturas", maquina=maquina)
    assert (codigo, salida) == (0, "No es un proyecto web: no hay capturas.\n")
    assert maquina.e2e == []
    codigo, salida = _cli(monkeypatch, capsys, raiz, "--capturas", "--json")
    assert json.loads(salida) == {"capturas": None}


def test_capturas_solo_necesita_menairos_toml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "menairos.toml").write_text(WEB, encoding="utf-8")
    codigo, salida = _cli(monkeypatch, capsys, tmp_path, "--capturas")
    assert codigo == 0
    assert salida == f"1 capturas en {CARPETA}/: inicio.png\n"


def test_capturas_no_va_con_otra_opcion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path, toml=WEB)
    codigo = main(["informe", "1", "--raiz", str(raiz), "--capturas", "--datos", "x"])
    assert codigo == 2
    assert "--datos y --capturas no van juntas" in capsys.readouterr().err
    del monkeypatch


def test_datos_sin_capturas_hechas_lo_dice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path, toml=WEB)
    _cli(monkeypatch, capsys, raiz, "--datos", str(_datos(raiz)))
    texto = (raiz / "docs/specs/hito-1/informe.md").read_text(encoding="utf-8")
    assert _seccion(texto)[1:] == [
        "Sin capturas: no se hicieron en esta sesión (`menairos informe N --capturas`)."
    ]


@pytest.mark.parametrize(
    "guardado",
    [
        "no es json",
        json.dumps({"hito": 2, "orden": "npm run test:e2e", "estado": "hechas"}),
        json.dumps({"hito": 1, "orden": "otra", "estado": "hechas", "rechazadas": []}),
        json.dumps(
            {"hito": 1, "orden": "npm run test:e2e", "estado": "x", "rechazadas": []}
        ),
        json.dumps(
            {
                "hito": 1,
                "orden": "npm run test:e2e",
                "estado": "hechas",
                "nota": None,
                "rechazadas": [{"nombre": "::warning x", "motivo": "bloque"}],
            }
        ),
    ],
)
def test_un_resultado_guardado_que_no_cuadra_no_se_usa(
    tmp_path: Path, guardado: str
) -> None:
    raiz = _proyecto(tmp_path, toml=WEB)
    fichero = raiz / closing_captures.RESULT_FILE
    fichero.parent.mkdir(parents=True)
    fichero.write_text(guardado, encoding="utf-8")
    config = {"stack": {"plantillas": ["base", "typescript-node"]}}
    hecho = closing_captures.load(raiz, 1, config)
    assert hecho is not None
    assert hecho.state == closing_captures.NOT_TAKEN


def test_con_los_tests_en_rojo_no_se_ensenan_capturas_viejas(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, toml=WEB)
    _informe(raiz, _Maquina(codigo=1))
    (raiz / CARPETA / "vieja.png").write_bytes(png())
    config = {"stack": {"plantillas": ["base", "typescript-node"]}}
    hecho = closing_captures.load(raiz, 1, config)
    assert hecho is not None
    assert (hecho.state, hecho.accepted) == (closing_captures.FAILED, ())


# ── La copia para el publicador: menairos sesion capturas ───────────────────


def _copia(
    capsys: pytest.CaptureFixture[str], proyecto: Path, destino: Path
) -> tuple[int, str]:
    argumentos = ["--proyecto", str(proyecto), "--hito", "1", "--destino", str(destino)]
    codigo = main(["sesion", "capturas", *argumentos])
    return codigo, capsys.readouterr().out


def test_la_copia_lleva_solo_las_validas(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    origen = tmp_path / "p" / CARPETA
    origen.mkdir(parents=True)
    (origen / "inicio.png").write_bytes(png())
    (origen / "texto.png").write_bytes(CON_TEXTO)
    (origen / "Mal.png").write_bytes(png())
    (origen / "falsa.png").symlink_to(origen / "inicio.png")
    codigo, salida = _copia(capsys, tmp_path / "p", tmp_path / "a" / "capturas")
    assert codigo == 0
    assert [p.name for p in (tmp_path / "a" / "capturas").iterdir()] == ["inicio.png"]
    assert (tmp_path / "a" / "capturas" / "inicio.png").read_bytes() == png()
    assert salida.splitlines() == [
        "1 capturas copiadas para el publicador.",
        f"Rechazada un fichero: {captures.REASONS['nombre']}.",
        f"Rechazada «falsa.png»: {captures.REASONS['no-regular']}.",
        f"Rechazada «texto.png»: {captures.REASONS['bloque']}.",
    ]


def test_sin_carpeta_de_capturas_no_copia_nada(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Un proyecto sin web: la copia no lee menairos.toml, que la sesión pudo tocar."""
    (tmp_path / "p").mkdir()
    codigo, salida = _copia(capsys, tmp_path / "p", tmp_path / "a" / "capturas")
    assert (codigo, salida) == (0, "0 capturas copiadas para el publicador.\n")
    assert not (tmp_path / "a").exists()


@pytest.mark.parametrize("enlazada", ["docs", "docs/specs/hito-1/capturas"])
def test_una_carpeta_enlazada_no_se_sigue(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], enlazada: str
) -> None:
    fuera = tmp_path / "fuera"
    (fuera / CARPETA).mkdir(parents=True)
    (fuera / CARPETA / "secreto.png").write_bytes(png())
    (fuera / "secreto.png").write_bytes(png())
    enlace = tmp_path / "p" / enlazada
    enlace.parent.mkdir(parents=True)
    enlace.symlink_to(fuera / enlazada if enlazada == "docs" else fuera)
    codigo, salida = _copia(capsys, tmp_path / "p", tmp_path / "a" / "capturas")
    assert codigo == 0
    assert "pasa por un enlace" in salida
    assert not (tmp_path / "a").exists()


def test_si_no_puede_escribir_sale_con_dos(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    origen = tmp_path / "p" / CARPETA
    origen.mkdir(parents=True)
    (origen / "inicio.png").write_bytes(png())
    (tmp_path / "a").write_text("un fichero donde va la carpeta", encoding="utf-8")
    argumentos = ["--proyecto", str(tmp_path / "p"), "--hito", "1"]
    codigo = main(
        ["sesion", "capturas", *argumentos, "--destino", str(tmp_path / "a" / "c")]
    )
    assert codigo == 2
    assert "menairos sesion capturas: error:" in capsys.readouterr().err
