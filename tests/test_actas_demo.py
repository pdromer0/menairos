"""La tabla de las actas de la demo del H2 (T-21), sin red.

«La demo» (``docs/specs/hito-2.md``) da, por cada estado del acta de un paso, qué hace
la comprobación contra la demo y qué la local. Los casos salen de esa tabla, más las dos
filas que añadió Pedro el 2026-12-22 (``sustituida`` y ``sin-probar``, ``T-21.yaml``):
ninguna celda se copia a mano. Con actas sintéticas en una carpeta temporal.

También: que tener un token no lanza la comprobación contra la demo (solo la opción).
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from ayuda_actas import (
    ESPECIFICACION,
    Acta,
    accion_contra_la_demo,
    escribir,
    leer,
    pasos,
    pasos_de,
    ruta,
    veredicto_local,
)

AQUI = Path(__file__).parent
DEMO = "https://github.com/pdromer0/menairos-demo-h2/"
OTRA_DEMO = "https://github.com/pdromer0/menairos-demo-h1/pull/3"
NODO = "tests/test_actas_demo.py::test_las_celdas_de_la_tabla"
"""Un test que existe, para las actas ``sustituida``."""


def tabla_de_la_demo() -> list[tuple[str, str, str]]:
    """Las filas de la tabla de «La demo»: estado, contra la demo y en local."""
    texto = ESPECIFICACION.read_text(encoding="utf-8")
    seccion = texto.split("\n### La demo\n", 1)[1].split("\n### ", 1)[0]
    filas: list[tuple[str, str, str]] = []
    for linea in seccion.splitlines():
        celdas = [c.strip() for c in linea.strip().strip("|").split("|")]
        if len(celdas) != 3 or celdas[0].startswith(("Estado", "---")):
            continue
        filas.append((celdas[0], celdas[1], celdas[2]))
    return filas


def acta(paso: str, resultado: str, enlaces: list[str], **extra: str) -> Acta:
    return Acta(
        paso=paso,
        fecha="2026-12-22T00:00:00Z",
        commit_demo="0" * 40,
        commit_menairos="1" * 40,
        resultado=resultado,
        enlaces=enlaces,
        sustituida_por=extra.get("sustituida_por"),
    )


def caso(estado: str) -> tuple[str, Acta | None]:
    """El paso y el acta sintética de cada estado de la tabla."""
    if estado == "No existe":
        return "entorno", None
    if estado.startswith("Escrita con sus enlaces"):
        return "entorno", acta("entorno", "pasa", [DEMO + "pull/1"])
    if estado.startswith("Escrita, pero sin enlaces"):
        return "entorno", acta("entorno", "pasa", [])
    if estado.startswith("Escrita, algo falló"):
        return "entorno", acta("entorno", "falla", [DEMO + "pull/1"])
    if estado.startswith("Escrita, no aplica"):
        return "servicios", acta("servicios", "no-aplica", [])
    raise AssertionError(f"una fila nueva en la tabla de «La demo»: {estado}")


AÑADIDAS = [
    (
        "Escrita, sustituida (solo en bucle, decisión de Pedro)",
        "bucle",
        acta("bucle", "sustituida", [DEMO + "pull/7"], sustituida_por=NODO),
        "comprobar",
        True,
    ),
    (
        "Escrita, sin probar (solo en plugins, decisión de Pedro)",
        "plugins",
        acta("plugins", "sin-probar", [DEMO + "blob/" + "2" * 40 + "/menairos.toml"]),
        "comprobar",
        True,
    ),
]


def casos() -> list[tuple[str, str, Acta | None, str, bool]]:
    """Cada fila con lo que tiene que dar en las dos columnas."""
    todos = []
    for estado, contra, local in tabla_de_la_demo():
        paso, sintetica = caso(estado)
        accion = "dejar" if contra.startswith("La deja") else "comprobar"
        todos.append((estado, paso, sintetica, accion, local.startswith("Pasa")))
    return todos + AÑADIDAS


def test_la_tabla_tiene_sus_cinco_filas_y_cubren_todas() -> None:
    estados = [e for e, *_ in tabla_de_la_demo()]
    assert estados, "no se encuentra la tabla de «La demo»"
    for estado in estados:
        caso(estado)


@pytest.mark.parametrize(("estado", "paso", "sintetica", "accion", "pasa"), casos())
def test_las_celdas_de_la_tabla(
    estado: str, paso: str, sintetica: Acta | None, accion: str, pasa: bool
) -> None:
    assert veredicto_local(paso, sintetica).pasa is pasa, estado
    sin_docker = "si Docker no entró" in estado
    assert accion_contra_la_demo(paso, sintetica, docker_no_entro=sin_docker) == accion


def test_son_dos_celdas_por_fila() -> None:
    assert len(casos()) == len(tabla_de_la_demo()) + len(AÑADIDAS)


def test_sin_docker_servicios_se_escribe_no_aplica_diga_lo_que_diga() -> None:
    for previa in (None, acta("servicios", "pasa", [DEMO + "pull/1"])):
        assert (
            accion_contra_la_demo("servicios", previa, docker_no_entro=True)
            == "no-aplica"
        )
    assert accion_contra_la_demo("entorno", None, docker_no_entro=True) == "comprobar"


def test_si_docker_entro_un_acta_no_aplica_se_comprueba_otra_vez() -> None:
    previa = acta("servicios", "no-aplica", [])
    assert accion_contra_la_demo("servicios", previa, docker_no_entro=False) == (
        "comprobar"
    )


@pytest.mark.parametrize(
    ("paso", "sintetica", "motivo"),
    [
        ("entorno", acta("entorno", "no-aplica", []), "no-aplica fuera de servicios"),
        (
            "bucle",
            acta("bucle", "sin-probar", [DEMO + "pull/7"]),
            "sin-probar en bucle",
        ),
        (
            "entorno",
            acta("entorno", "sustituida", [DEMO + "pull/1"], sustituida_por=NODO),
            "sustituida fuera de bucle",
        ),
        ("bucle", acta("bucle", "sustituida", [DEMO + "pull/7"]), "sin el test"),
        (
            "bucle",
            acta(
                "bucle",
                "sustituida",
                [DEMO + "pull/7"],
                sustituida_por="tests/test_actas_demo.py::test_que_no_existe",
            ),
            "con un test que no existe",
        ),
        ("plugins", acta("plugins", "sin-probar", []), "sin-probar sin enlaces"),
        ("entorno", acta("entorno", "pasa", [OTRA_DEMO]), "enlace de otro repo"),
        ("entorno", acta("entorno", "pasa", [DEMO]), "enlace a la raíz del repo"),
        (
            "servicios",
            acta("servicios", "no-aplica", [DEMO + "pull/1"]),
            "no-aplica con enlaces",
        ),
        (
            "entorno",
            acta("entorno", "rara", [DEMO + "pull/1"]),
            "resultado desconocido",
        ),
    ],
)
def test_versiones_incorrectas_fallan_en_local(
    paso: str, sintetica: Acta, motivo: str
) -> None:
    assert not veredicto_local(paso, sintetica).pasa, motivo


def test_un_acta_se_lee_como_se_escribe(tmp_path: Path) -> None:
    original = acta("bucle", "sustituida", [DEMO + "pull/7"], sustituida_por=NODO)
    original.datos = {"siembra": {"de_pedro": "V1-R-11"}}
    original.cuerpo = "- Una línea."
    escribir(original, tmp_path)
    assert leer("bucle", tmp_path) == original
    assert leer("pausa", tmp_path) is None


def test_los_pasos_salen_de_las_lineas_con_su_test() -> None:
    texto = (
        "## Validación funcional\n\n- 👁 Algo.\n"
        "- ✅ Uno — `uv run pytest tests/demo/test_h2_uno.py`\n"
        "- ✅ Dos — `uv run pytest tests/demo/test_h2_dos.py`\n\n## Anexo\n"
        "- ✅ Fuera — `uv run pytest tests/demo/test_h2_fuera.py`\n"
    )
    assert pasos_de(texto) == ["uno", "dos"]


def test_cada_paso_de_la_especificacion_tiene_su_test_y_su_acta() -> None:
    """Los ✅ salen de ``hito-2.md``: ni su número ni sus nombres se copian aquí."""
    todos = pasos()
    assert todos, "la especificación no tiene pasos ✅"
    sin_test = [p for p in todos if not (AQUI / "demo" / f"test_h2_{p}.py").is_file()]
    sin_acta = [p for p in todos if not ruta(p).is_file()]
    assert (sin_test, sin_acta) == ([], [])


PRUEBA = """\
import pytest


@pytest.mark.contra_la_demo
def test_contra() -> None:
    print("CONTRA-CORRE")


def test_local() -> None:
    print("LOCAL-CORRE")
"""


def _lanzar(carpeta: Path, *opciones: str) -> subprocess.CompletedProcess[str]:
    """Un ``pytest`` hijo con el ``conftest.py`` de Menairos y un token puesto."""
    (carpeta / "test_hija.py").write_text(PRUEBA, encoding="utf-8")
    entorno = dict(os.environ)
    entorno |= {
        "PYTHONPATH": str(AQUI),
        "PYTHONDONTWRITEBYTECODE": "1",
        "GH_TOKEN": "token-de-prueba",
        "GITHUB_TOKEN": "token-de-prueba",
        "MENAIROS_PRUEBAS_EXTERNAS": "1",
    }
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "conftest",
            "-p",
            "no:cacheprovider",
            "-W",
            "ignore::pytest.PytestUnknownMarkWarning",
            "--rootdir",
            str(carpeta),
            "-s",
            "-rs",
            *opciones,
            str(carpeta / "test_hija.py"),
        ],
        cwd=carpeta,
        env=entorno,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def test_un_token_no_lanza_la_comprobacion_contra_la_demo(tmp_path: Path) -> None:
    hija = _lanzar(tmp_path)
    assert hija.returncode == 0, hija.stdout + hija.stderr
    assert "LOCAL-CORRE" in hija.stdout
    assert "CONTRA-CORRE" not in hija.stdout
    assert "--contra-la-demo" in hija.stdout


def test_la_opcion_si_la_lanza(tmp_path: Path) -> None:
    hija = _lanzar(tmp_path, "--contra-la-demo")
    assert hija.returncode == 0, hija.stdout + hija.stderr
    assert "CONTRA-CORRE" in hija.stdout
    assert "LOCAL-CORRE" in hija.stdout


def test_si_la_comprobacion_revienta_el_acta_sale_falla(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Un error al leer la demo no deja el acta anterior en pie (dobles, sin red)."""
    import ayuda_h2

    previa = acta("cierre", "pasa", [DEMO + "pull/16"])
    escritas: list[Acta] = []
    monkeypatch.setattr(ayuda_h2, "cliente", lambda: None)
    monkeypatch.setattr(ayuda_h2, "docker_no_entro", lambda gh: True)
    monkeypatch.setattr(ayuda_h2, "commit_demo", lambda gh: "0" * 40)
    monkeypatch.setattr(ayuda_h2, "commit_menairos", lambda gh: "1" * 40)
    monkeypatch.setattr(ayuda_h2, "enlaces_rotos", lambda gh, enlaces: [])
    monkeypatch.setattr(ayuda_h2, "leer", lambda paso: previa)
    monkeypatch.setattr(ayuda_h2, "escribir", escritas.append)

    def revienta(gh: object) -> ayuda_h2.Comprobacion:
        raise KeyError("T-04")

    with pytest.raises(pytest.fail.Exception):
        ayuda_h2.lanzar("cierre", revienta)
    assert [a.resultado for a in escritas] == ["falla"]
    assert "KeyError" in escritas[0].cuerpo
