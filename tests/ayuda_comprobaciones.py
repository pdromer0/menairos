"""Ayudas de los tests de ``menairos entorno comprobaciones`` (T-13).

- ``herramientas_falsas``: pre-commit y la N3 de mentira dentro de la copia
  temporal. Deciden por el contenido del fichero provocado, como las de verdad:
  fallan con el texto malo y pasan con el bueno, con los mensajes de los
  manifiestos. Cada opción las rompe de una forma.
- ``textos``: todo lo que enseña un informe, para buscar en él lo que no debe salir.
"""

from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path

from doble_sistema import FakeSystem

from menairos.environment import Report
from menairos.environment.core import Result
from menairos.environment.provocations import FAULTS, fault_for

PRE_COMMIT = ("uv", "run", "--frozen", "pre-commit", "run", "--files")
N3 = "scripts/n3.sh"
MALO = {
    "formato": '"a":1',
    "tipos": 'int = "uno"',
    "clave-falsa": "ghp_",
    "test-que-falla": "== 3",
}
SALIDA = {
    "formato": "- hook id: ruff-format\n- files were modified by this hook\n",
    "tipos": "- hook id: pyright\nsrc/comprobacion_tipos.py:1:15 - error\n",
    "clave-falsa": "WRN leaks found: 1\nFile: comprobacion_clave_falsa.txt\n",
    "test-que-falla": (
        "FAILED tests/test_comprobacion.py::test_comprobacion\n1 failed\n"
    ),
}


@dataclass
class Herramientas:
    """Lo que hicieron las herramientas falsas, para mirarlo después."""

    vistas: list[str] = field(default_factory=list[str])
    claves: list[str] = field(default_factory=list[str])
    lanzadas: list[tuple[str, Path | None]] = field(
        default_factory=list[tuple[str, Path | None]]
    )
    ajenos: list[str] = field(default_factory=list[str])
    tocados: int = 0


def herramientas_falsas(
    sistema: FakeSystem,
    *,
    ciegas: Collection[str] = (),
    rojas: Collection[str] = (),
    otro_mensaje: Collection[str] = (),
    sin_evidencia: Collection[str] = (),
    filtra_clave: bool = False,
    sync_falla: bool = False,
    lanza: BaseException | None = None,
    ensucia: bool = False,
) -> Herramientas:
    """Instala ``uv sync --frozen``, ``pre-commit run`` y ``scripts/n3.sh`` falsos.

    ``ciegas``: nunca fallan. ``rojas``: fallan también con el texto bueno.
    ``otro_mensaje``: fallan, pero con otro mensaje. ``sin_evidencia``: la N3
    falla por otro test. ``filtra_clave``: la salida lleva la clave entera.
    ``lanza``: lo que lanzan al ejecutarse (un Ctrl-C). ``ensucia``: el
    formateador toca otro fichero versionado (``menairos.toml``), y todas
    anotan en ``ajenos`` cómo lo encuentran.
    """
    hecho = Herramientas()
    sistema.install(N3)

    def sync(cwd: Path | None) -> Result:
        assert cwd is not None
        if sync_falla:
            return Result(1, "", "error: falta uv.lock")
        (cwd / ".venv").mkdir(exist_ok=True)
        return Result(0)

    sistema.respond(["uv", "sync", "--frozen"], sync)

    def herramienta(nombre: str, ruta: str) -> None:
        def lanzar(cwd: Path | None) -> Result:
            assert cwd is not None
            texto = (cwd / ruta).read_text(encoding="utf-8")
            hecho.vistas.append(texto)
            hecho.lanzadas.append((nombre, cwd))
            ajeno = cwd / "menairos.toml"
            hecho.ajenos.append(ajeno.read_text(encoding="utf-8"))
            if ensucia and nombre == "formato" and MALO[nombre] in texto:
                ajeno.write_text(ajeno.read_text(encoding="utf-8") + "# tocado\n")
                hecho.tocados += 1
            if lanza is not None:
                raise lanza
            malo = MALO[nombre] in texto
            if nombre == "clave-falsa" and malo:
                hecho.claves.append(texto.split('"')[1])
            if nombre in ciegas or not (malo or nombre in rojas):
                return Result(0, "Passed\n")
            salida = SALIDA[nombre]
            if nombre in otro_mensaje:
                salida = "- hook id: otro-hook\n"
            if nombre in sin_evidencia:
                salida = "FAILED tests/test_otro.py::test_otro\n1 failed\n"
            if filtra_clave and nombre == "clave-falsa" and hecho.claves:
                salida += f"Secret: {hecho.claves[-1]}\n"
            return Result(1, salida)

        argv = (N3,) if nombre == "test-que-falla" else (*PRE_COMMIT, ruta)
        sistema.respond(argv, lanzar)

    for plantilla, nombre in FAULTS:
        if plantilla not in ("base", "python-uv"):
            continue  # el proyecto de estos tests; las demás repiten nombres
        fallo = fault_for(plantilla, nombre)
        assert fallo is not None
        herramienta(nombre, fallo.path)
    return hecho


def textos(informe: Report) -> str:
    """Todo lo que enseña el informe: detalles, órdenes, avisos y listas."""
    partes: list[str] = []
    for paso in informe.steps():
        partes += [paso.name, paso.detail, paso.order or "", *paso.warnings]
        partes += [v for lista in paso.lists.values() for v in lista]
    for capa in informe.layers:
        partes += capa.not_run
    return "\n".join(partes)
