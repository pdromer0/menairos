"""Ayudas de los tests de las plantillas de stack (T-10).

- ``RAICES``: las plantillas del paquete y las de juguete de ``tests/data/stacks/``.
- ``configuracion``: un ``menairos.toml`` sintético.
- ``escribir``: escribe en una carpeta lo compuesto en memoria, con el bit de
  ejecución de los ``.sh``. Escribir en un repo de verdad es de T-11.
- ``entorno_git``: un entorno sin la configuración de git de la máquina ni las
  variables ``GIT_*`` heredadas, con un autor sintético.
- ``uv_sync``: el ``uv sync`` de un proyecto generado, que salta el test sin red.
- ``plantilla``: crea una plantilla de prueba en una carpeta.
- ``manifiesto``, ``traidos`` y ``hooks_de``: lo que declara y trae una plantilla del
  repo, para calcular lo que depende de ella sin pasar por la composición (#185).
"""

import os
import re
import subprocess
import tomllib
import urllib.error
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from menairos import stacks

RAIZ = Path(__file__).resolve().parents[1]
JUGUETES = RAIZ / "tests" / "data" / "stacks"
RAICES = (stacks.PACKAGE_ROOT, JUGUETES)
CARPETAS = (RAIZ / "src" / "menairos" / "plantillas" / "stacks", JUGUETES)
"""Las de ``RAICES`` como carpetas del repo, para listarlas sin el paquete."""
FICHEROS_PYPI = "https://files.pythonhosted.org/"
"""De donde baja uv los paquetes: el *sandbox* de la sesión automática lo niega."""
TRABAJO_CI = "ci"
"""El job de ``ci.yml`` (``GITHUB_JOB``): ahí ningún test se salta por la red.
``GITHUB_ACTIONS`` no vale: la sesión automática también corre en Actions."""


def manifiesto(nombre: str) -> dict[str, Any]:
    """El ``plantilla.toml`` de una plantilla del paquete, tal cual."""
    fichero = stacks.PACKAGE_ROOT / nombre / stacks.MANIFEST
    return tomllib.loads(fichero.read_text(encoding="utf-8"))


def _partes_en_disco(nombre: str) -> dict[str, Path]:
    """Los ficheros de una plantilla, listados del disco, sin ``stacks.load``."""
    raiz = next(r for r in CARPETAS if (r / nombre).is_dir())
    carpeta = raiz / nombre / stacks.FILES_DIR
    return {
        p.relative_to(carpeta).as_posix().removesuffix(".plantilla"): p
        for p in carpeta.rglob("*")
        if p.is_file()
    }


def traidos(*nombres: str) -> set[str]:
    """Las rutas que traen los ficheros de esas plantillas, en ``demo-proyecto``."""
    return {
        ruta.replace("{{paquete}}", "demo_proyecto")
        for nombre in nombres
        for ruta in _partes_en_disco(nombre)
    }


def hooks_de(*nombres: str) -> list[str]:
    """Los hooks de pre-commit que declara cada plantilla, en ese orden."""
    partes_ = (_partes_en_disco(n).get(".pre-commit-config.yaml") for n in nombres)
    return [
        hook
        for parte in partes_
        if parte is not None
        for hook in re.findall(
            r"^ *- id: (\S+)$", parte.read_text(encoding="utf-8"), re.MULTILINE
        )
    ]


def configuracion(
    *plantillas: str,
    nombre: str = "demo-proyecto",
    version: str = "3.0.0",
    modo: str = "manual",
) -> dict[str, object]:
    return {
        "menairos": {"version": version},
        "proyecto": {"nombre": nombre, "repo": "ejemplo/proyecto"},
        "stack": {"plantillas": list(plantillas)},
        "modo": {"defecto": modo},
    }


def escribir(ficheros: Mapping[str, stacks.StackFile], raiz: Path) -> None:
    for ruta, fichero in ficheros.items():
        destino = raiz / ruta
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(fichero.text, encoding="utf-8")
        if fichero.executable:
            destino.chmod(0o755)


def entorno_git() -> dict[str, str]:
    entorno = {
        clave: valor
        for clave, valor in os.environ.items()
        if not clave.startswith("GIT_") and clave != "VIRTUAL_ENV"
    }
    entorno |= {
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Prueba",
        "GIT_AUTHOR_EMAIL": "prueba@example.invalid",
        "GIT_COMMITTER_NAME": "Prueba",
        "GIT_COMMITTER_EMAIL": "prueba@example.invalid",
    }
    return entorno


def sin_pypi() -> str | None:
    """Por qué no se llega a los ficheros de PyPI, o ``None`` si contestan."""
    peticion = urllib.request.Request(FICHEROS_PYPI, method="HEAD")
    try:
        urllib.request.urlopen(peticion, timeout=10).close()
    except urllib.error.HTTPError:
        return None  # contesta el servidor: hay red
    except OSError as error:
        return str(error)
    return None


def uv_sync(raiz: Path, timeout: float) -> None:
    """``uv sync`` en un proyecto generado, que baja sus paquetes de PyPI.

    Si falla porque no hay red, salta el test y dice por qué; en el CI, nunca: ahí,
    como con cualquier otro fallo, el test falla con el error de uv.
    """
    hecho = subprocess.run(
        ["uv", "sync"],
        cwd=raiz,
        env=entorno_git(),
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )
    if hecho.returncode == 0:
        return
    if os.environ.get("GITHUB_JOB") != TRABAJO_CI and (motivo := sin_pypi()):
        pytest.skip(f"sin red: uv sync no llega a {FICHEROS_PYPI} ({motivo})")
    raise AssertionError(f"uv sync salió con {hecho.returncode}:\n{hecho.stderr}")


def git(raiz: Path, *argumentos: str) -> str:
    resultado = subprocess.run(
        ["git", *argumentos],
        cwd=raiz,
        env=entorno_git(),
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return resultado.stdout


def plantilla(
    raiz: Path, nombre: str, manifiesto: str, ficheros: Mapping[str, str]
) -> Path:
    """Una plantilla en ``raiz/nombre``: su manifiesto y sus ficheros (con sufijo)."""
    carpeta = raiz / nombre
    carpeta.mkdir(parents=True)
    (carpeta / stacks.MANIFEST).write_text(manifiesto, encoding="utf-8")
    for ruta, texto in ficheros.items():
        destino = carpeta / stacks.FILES_DIR / ruta
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    return carpeta


INSTALACION_UV = """[instalacion]
gestor = "uv"
registros = ["pypi.org", "files.pythonhosted.org"]
navegadores = []
"""
INSTALACION_NPM = """[instalacion]
gestor = "npm"
registros = ["registry.npmjs.org"]
navegadores = ["chromium-headless-shell", "firefox"]
"""


def manifiesto_lenguaje(
    nombre: str,
    *,
    extensiones: str = '[".x"]',
    carpetas: str = '["x/"]',
    requiere: str = '["base"]',
    fusionables: str = "[]",
    instalacion: str = INSTALACION_UV,
) -> str:
    return f"""[plantilla]
nombre = "{nombre}"
version = "1.0.0"
tipo = "lenguaje"
requiere = {requiere}

[propiedad]
extensiones = {extensiones}
carpetas = {carpetas}

{instalacion}
[ordenes]
formato = "f ."
formato_fichero = "f {{fichero}}"
lint = "l ."
tipos = "t"
tests_area = "p {{rutas}}"

[ficheros]
fusionables = {fusionables}
"""


def partes(nombre: str) -> dict[str, str]:
    """Las dos partes mínimas de una plantilla de lenguaje de prueba."""
    return {
        f"scripts/stack/{nombre}/n1.sh.plantilla": "#!/usr/bin/env bash\nexit 0\n",
        f"scripts/stack/{nombre}/n3.sh.plantilla": "#!/usr/bin/env bash\nexit 0\n",
    }
