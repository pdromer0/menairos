"""Ayudas de los tests de ``menairos entorno`` (T-11).

- ``proyecto``: una carpeta en el ``~/proyectos/`` del doble con un
  ``menairos.toml`` sintético (``modo``, su ``[modo] defecto``).
- ``proyecto_con_commit``: lo mismo, con la capa repo ya hecha.
- ``git``: una orden de git que tiene que salir bien.
- ``PASOS_WEB`` y ``pasos_tras``: los pasos de la capa repo de typescript-node, en su
  orden, y los que van detrás de uno. Quien añade un paso cambia solo esta lista.
- ``estados``: los pasos de un informe como ``{(capa, paso): estado}``.
- ``foto_git``: lo que hay en ``.git``, carpetas incluidas, con su huella.
- ``foto``: el contenido, el modo y la fecha de cada fichero de una carpeta, y
  la configuración, el HEAD y las refs de su ``.git``, para comprobar que nada
  cambió.
"""

import hashlib
import stat
from collections.abc import Sequence
from pathlib import Path

from doble_sistema import FakeSystem

from menairos import __version__
from menairos.environment import Report, Step, run_environment
from menairos.spec_new import semver

_GIT = ("config", "HEAD", "packed-refs", "refs")
PASOS_WEB = [
    "git",
    "plantillas",
    "npm ci",
    "navegadores",
    "pre-commit",
    "primer commit",
    # typescript-node recomienda plugins de terceros (T-13): su paso va al final.
    "plugins de terceros",
]


def pasos_tras(nombre: str) -> list[str]:
    """Los pasos web que van detrás de ``nombre``."""
    return PASOS_WEB[PASOS_WEB.index(nombre) + 1 :]


def menairos_toml(
    plantillas: Sequence[str] = ("base", "python-uv"),
    *,
    nombre: str = "demo-proyecto",
    extra: str = "",
    version: str = semver(__version__),
    repo: str | None = None,
    visibilidad: str = "publico",
    modo: str | None = None,
) -> str:
    """El ``menairos.toml``; sin ``modo``, sin ``[modo]`` (el manual por defecto)."""
    tabla_modo = f'\n[modo]\ndefecto = "{modo}"\n' if modo is not None else ""
    listadas = ", ".join(f'"{p}"' for p in plantillas)
    return (
        f'[menairos]\nversion = "{version}"\n\n'
        f'[proyecto]\nnombre = "{nombre}"\nrepo = "{repo or f"ejemplo/{nombre}"}"\n'
        f'visibilidad = "{visibilidad}"\n\n'
        f"[stack]\nplantillas = [{listadas}]\n{extra}{tabla_modo}"
    )


def proyecto(
    sistema: FakeSystem,
    nombre: str = "demo-proyecto",
    *,
    plantillas: Sequence[str] = ("base", "python-uv"),
    extra: str = "",
    version: str = semver(__version__),
    repo: str | None = None,
    visibilidad: str = "publico",
    modo: str | None = None,
) -> Path:
    raiz = sistema.home() / "proyectos" / nombre
    raiz.mkdir(parents=True, exist_ok=True)
    texto = menairos_toml(
        plantillas,
        nombre=nombre,
        extra=extra,
        version=version,
        repo=repo,
        visibilidad=visibilidad,
        modo=modo,
    )
    (raiz / "menairos.toml").write_text(texto, encoding="utf-8")
    return raiz


def git(sistema: FakeSystem, raiz: Path, *argumentos: str) -> str:
    resultado = sistema.run(["git", *argumentos], raiz)
    assert resultado.code == 0, resultado.err
    return resultado.out


def proyecto_con_commit(
    sistema: FakeSystem,
    *,
    repo: str | None = None,
    visibilidad: str = "publico",
    modo: str | None = None,
    plantillas: Sequence[str] = ("base", "python-uv"),
) -> Path:
    """Un proyecto con la capa repo hecha: todo lo compuesto, en un commit de main."""
    raiz = proyecto(
        sistema, repo=repo, visibilidad=visibilidad, modo=modo, plantillas=plantillas
    )
    assert run_environment(raiz, "repo", system=sistema).ok
    return raiz


def estados(informe: Report) -> dict[tuple[str, str], str]:
    return {(paso.layer, paso.name): paso.state for paso in informe.steps()}


def paso(informe: Report, capa: str, nombre: str) -> Step:
    return next(p for p in informe.steps() if (p.layer, p.name) == (capa, nombre))


def foto(raiz: Path) -> dict[str, tuple[bytes, int, int]]:
    """Cada fichero bajo ``raiz``: bytes, modo y ``mtime_ns``.

    De ``.git``, solo lo que cambia una orden que escribe (``remote add``, un
    commit o un push); el índice lo refresca también un ``git status``.
    """
    resultado: dict[str, tuple[bytes, int, int]] = {}
    for ruta in sorted(raiz.rglob("*")):
        relativa = ruta.relative_to(raiz)
        if ruta.is_dir() or ruta.is_symlink():
            continue
        if relativa.parts[0] == ".git" and relativa.parts[1] not in _GIT:
            continue
        datos = ruta.stat()
        resultado[relativa.as_posix()] = (
            ruta.read_bytes(),
            datos.st_mode,
            datos.st_mtime_ns,
        )
    return resultado


def foto_git(raiz: Path) -> dict[str, tuple[int, str]]:
    """Todo lo que hay en ``.git``: carpetas y ficheros, con su modo y su huella.

    Es más estricta que ``foto``: ve un objeto suelto nuevo o la carpeta
    ``worktrees`` que deja un worktree, que ``foto`` no mira.
    """
    resultado: dict[str, tuple[int, str]] = {}
    for ruta in sorted((raiz / ".git").rglob("*")):
        datos = ruta.lstat()
        huella = ""
        if stat.S_ISREG(datos.st_mode):
            huella = hashlib.sha256(ruta.read_bytes()).hexdigest()
        resultado[ruta.relative_to(raiz).as_posix()] = (datos.st_mode, huella)
    return resultado
