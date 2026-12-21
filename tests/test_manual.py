"""Tests de `docs/manual.md`: que no contradiga el código (parche 3.0.1).

El manual se escribió en un doc y se exportó. Estos tests no juzgan su prosa: vigilan
lo que el código puede desmentir (las órdenes y los comandos que cita, el diagrama del
ciclo y la cifra de las comprobaciones deliberadas).
"""

import re
import shlex
from pathlib import Path

import pytest

from menairos import stacks
from menairos.cli import build_parser
from menairos.environment.local import node_order

RAIZ = Path(__file__).resolve().parents[1]
MANUAL = RAIZ / "docs" / "manual.md"


def _texto() -> str:
    return MANUAL.read_text(encoding="utf-8")


def _seccion(titulo: str) -> str:
    return _texto().split(f"## {titulo}\n", 1)[1].split("\n## ", 1)[0]


def test_no_quedan_marcadores_del_export() -> None:
    texto = _texto()
    assert "embedded content" not in texto
    assert "&#91;" not in texto
    assert not re.search(r"^[A-Z][a-z]{2} \d{1,2}, \d{4} · @", texto, re.MULTILINE)


def test_el_ciclo_es_un_diagrama_mermaid_de_ocho_pasos_con_la_vuelta() -> None:
    diagrama = re.search(r"```mermaid\n(.*?)```", _texto(), re.DOTALL)
    assert diagrama is not None
    codigo = diagrama[1]
    assert codigo.startswith("flowchart ")
    assert re.findall(r'\["(\d) · ', codigo) == [str(n) for n in range(1, 9)]
    # La vuelta del cierre al siguiente hito, y la de «sincronizar» a «implementar».
    assert re.search(r"\bH -->\|\"el hito siguiente\"\| A\b", codigo)
    assert re.search(r"\bG -->\|\"quedan tareas\"\| E\b", codigo)


def test_los_comandos_del_manual_son_las_skills_del_plugin() -> None:
    comandos = set(re.findall(r"^### /([a-z-]+)", _texto(), re.MULTILINE))
    skills = {p.parent.name for p in (RAIZ / "plugin" / "skills").glob("*/SKILL.md")}
    assert comandos == skills


def _ordenes_de_la_tabla() -> list[str]:
    tabla = _seccion("Las órdenes de la CLI")
    filas = [f for f in tabla.splitlines() if f.startswith("| `menairos ")]
    assert len(filas) >= 14
    ordenes: list[str] = []
    for fila in filas:
        celda = fila.split("|")[1]
        for codigo in re.findall(r"`([^`]+)`", celda):
            ordenes.append(codigo)
    # Las formas «a / b» de la tabla: la segunda va en otra celda con código.
    return [*ordenes, "menairos spec fase reabrir N", "menairos cierre N --aprobar"]


def test_cada_orden_de_la_tabla_existe_en_la_cli() -> None:
    for orden in _ordenes_de_la_tabla():
        if not orden.startswith("menairos "):  # «reabrir N», «--aprobar»…
            continue
        quitadas = re.sub(r"\[[^\]]*\]", "", orden)
        palabras = [
            {
                "N": "1",
                "NOMBRE": "x",
                "RUTA": "x",
                "T-xx": "T-01",
                "PR": "1",
                "R": "ejemplo/ejemplo",
            }.get(p, p)
            for p in shlex.split(quitadas)[1:]
            if p != "…"
        ]
        if palabras[:2] == ["spec", "revision"] and len(palabras) == 2:
            palabras.append("preparar")  # la tabla abrevia «spec revision …»
        if palabras[:3] == ["spec", "fase", "cerrar"]:
            palabras += ["--resumen", "x"]
        if palabras[:3] == ["spec", "fase", "reabrir"]:
            palabras += ["--motivo", "x"]
        try:
            build_parser().parse_args(palabras)
        except SystemExit as error:  # pragma: no cover - el mensaje ayuda a ver cuál
            pytest.fail(f"{orden}: la CLI no la acepta (salida {error.code})")


def test_las_comprobaciones_deliberadas_son_las_de_los_manifiestos() -> None:
    """Cuatro las provoca y dos las lee de GitHub: seis, no siete (hito-0.md, 3.6)."""
    total = sum(len(stacks.load(n).checks) for n in ("base", "python-uv"))
    assert total == 6
    manual = _texto()
    assert "seis comprobaciones deliberadas" in manual
    assert "siete comprobaciones" not in manual


def test_codex_no_lleva_version_minima() -> None:
    """`required_tools` lo añade sin versión: 0.166.0 es solo con la que se probó."""
    assert "| Codex | Opcional, sin versión mínima (se probó con 0.166.0) |" in _texto()


@pytest.mark.parametrize(
    ("herramienta", "minima"),
    [("git", "2.43.0"), ("gh", "2.103.3"), ("claude", "2.1.326")],
)
def test_los_minimos_del_manual_son_los_de_la_plantilla_base(
    herramienta: str, minima: str
) -> None:
    assert stacks.load("base").tools[herramienta] == f">={minima}"
    fila = {"git": "| git |", "gh": "| gh |", "claude": "| Claude Code |"}[herramienta]
    linea = next(x for x in _texto().splitlines() if x.startswith(fila))
    assert minima in linea


def test_el_manual_cuenta_lo_que_prepara_entorno_en_web() -> None:
    """T-19: las órdenes que cita son las del código, y lo de sudo es de Pedro."""
    texto = " ".join(_texto().split())
    assert f"te da `{node_order('26')}`, que no pide administrador" in texto
    assert (
        "las dependencias con `npm ci`, desde `package-lock.json`, sin los scripts"
        in texto
    )
    assert "nunca con `--with-deps`" in texto
    assert "instalarlos pide `sudo` y no lo hace" in texto
    assert "el script también instala las dependencias de Node con `npm ci`" in texto
