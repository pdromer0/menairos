"""Actas de la demo del H2 (T-21): «La demo» de ``docs/specs/hito-2.md``.

Cada ✅ de «Validación funcional» tiene su ``tests/demo/test_h2_<paso>.py`` y su acta en
``docs/specs/hito-2/actas/<paso>.md``. La comprobación **contra la demo** se pide con
``--contra-la-demo`` y escribe el acta; la **local**, la de por defecto, solo la lee.
Este módulo no usa la red: lee y escribe actas y aplica la tabla de «La demo».

Además de ``pasa``, ``falla`` y ``no-aplica``, hay dos resultados que decidió Pedro el
2026-12-22 (``T-21.yaml``), cada uno válido en un solo paso:

- ``sustituida``, en ``bucle``: el hallazgo sembrado de Pedro no le llegó en la demo,
  y la repetición la sustituye un test automático del arreglo (#191). El acta lo
  nombra en ``sustituida_por`` y, en local, ese test tiene que existir en el repo.
- ``sin-probar``, en ``plugins``: la demo no añadió ``plugins_terceros``.

Los dos llevan enlaces, como ``pasa``; ``no-aplica``, no.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml

RAIZ = Path(__file__).resolve().parents[1]
ESPECIFICACION = RAIZ / "docs" / "specs" / "hito-2.md"
ACTAS = RAIZ / "docs" / "specs" / "hito-2" / "actas"
REPO_DEMO = "pdromer0/menairos-demo-h2"
URL_DEMO = f"https://github.com/{REPO_DEMO}/"

RESULTADOS = ("pasa", "falla", "no-aplica", "sin-probar", "sustituida")
SOLO_EN = {"no-aplica": "servicios", "sin-probar": "plugins", "sustituida": "bucle"}
"""Los resultados que solo valen en un paso."""
SIN_ENLACES = frozenset({"no-aplica"})
DEJA_PASAR = {
    "pasa": "pasa",
    "no-aplica": "no aplica",
    "sin-probar": "sin probar",
    "sustituida": "sustituida",
}
"""Los resultados con los que el acta pasa en local, y lo que dice."""

_FRONTERA = "---\n"
_TEST_H2 = re.compile(r"`uv run pytest tests/demo/test_h2_(\w+)\.py`")
_NODO = re.compile(r"^(tests/[\w/]+\.py)::(\w+)$")

Accion = Literal["comprobar", "dejar", "no-aplica"]


@dataclass
class Acta:
    """Lo que se apunta de un paso: el resultado, sus enlaces y con qué commits."""

    paso: str
    fecha: str
    commit_demo: str
    commit_menairos: str
    resultado: str
    enlaces: list[str] = field(default_factory=list)
    sustituida_por: str | None = None
    datos: dict[str, Any] = field(default_factory=dict)
    cuerpo: str = ""

    def cabecera(self) -> dict[str, Any]:
        datos: dict[str, Any] = {
            "paso": self.paso,
            "fecha": self.fecha,
            "commit_demo": self.commit_demo,
            "commit_menairos": self.commit_menairos,
            "resultado": self.resultado,
            "enlaces": list(self.enlaces),
        }
        if self.sustituida_por is not None:
            datos["sustituida_por"] = self.sustituida_por
        if self.datos:
            datos["datos"] = self.datos
        return datos


@dataclass(frozen=True)
class Veredicto:
    """Lo que dice la comprobación local de un acta."""

    pasa: bool
    dice: str


def pasos_de(texto: str) -> list[str]:
    """Los pasos ✅ de «Validación funcional», en orden, por su ``test_h2_<paso>``."""
    seccion = re.split(r"^## Validación funcional\s*$", texto, maxsplit=1, flags=re.M)
    assert len(seccion) == 2, "la especificación no tiene «Validación funcional»"
    cuerpo = seccion[1].split("\n## ", 1)[0]
    pasos: list[str] = []
    for linea in cuerpo.splitlines():
        if not linea.startswith("- ✅"):
            continue
        orden = _TEST_H2.search(linea)
        assert orden, f"una ✅ sin su test_h2: {linea}"
        pasos.append(orden.group(1))
    return pasos


def pasos() -> list[str]:
    return pasos_de(ESPECIFICACION.read_text(encoding="utf-8"))


def ruta(paso: str, carpeta: Path = ACTAS) -> Path:
    return carpeta / f"{paso}.md"


def leer(paso: str, carpeta: Path = ACTAS) -> Acta | None:
    """El acta de ``paso``, o ``None`` si no existe."""
    fichero = ruta(paso, carpeta)
    if not fichero.is_file():
        return None
    texto = fichero.read_text(encoding="utf-8")
    assert texto.startswith(_FRONTERA), f"{fichero.name}: falta la cabecera YAML"
    cabecera, _, cuerpo = texto[len(_FRONTERA) :].partition(_FRONTERA)
    datos = yaml.safe_load(cabecera) or {}
    assert datos.get("paso") == paso, f"{fichero.name}: dice otro paso"
    return Acta(
        paso=paso,
        fecha=str(datos.get("fecha", "")),
        commit_demo=str(datos.get("commit_demo", "")),
        commit_menairos=str(datos.get("commit_menairos", "")),
        resultado=str(datos.get("resultado", "")),
        enlaces=[str(e) for e in datos.get("enlaces") or []],
        sustituida_por=datos.get("sustituida_por"),
        datos=dict(datos.get("datos") or {}),
        cuerpo=cuerpo.strip(),
    )


def escribir(acta: Acta, carpeta: Path = ACTAS) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    cabecera = yaml.safe_dump(
        acta.cabecera(), allow_unicode=True, sort_keys=False, width=100
    )
    cuerpo = acta.cuerpo.strip()
    texto = f"{_FRONTERA}{cabecera}{_FRONTERA}" + (f"\n{cuerpo}\n" if cuerpo else "")
    fichero = ruta(acta.paso, carpeta)
    fichero.write_text(texto, encoding="utf-8")
    return fichero


def enlace_de_la_demo(enlace: str) -> bool:
    """Si el enlace es de una página del repo de la demo (no de otro repo)."""
    return enlace.startswith(URL_DEMO) and len(enlace) > len(URL_DEMO)


def nodo_existe(nodo: str, raiz: Path = RAIZ) -> bool:
    """Si ``tests/…py::test_x`` es un test que existe en el repo."""
    partes = _NODO.match(nodo)
    if not partes:
        return False
    fichero = raiz / partes.group(1)
    if not fichero.is_file():
        return False
    definicion = re.compile(rf"^\s*def {re.escape(partes.group(2))}\(", re.MULTILINE)
    return bool(definicion.search(fichero.read_text(encoding="utf-8")))


def veredicto_local(paso: str, acta: Acta | None, raiz: Path = RAIZ) -> Veredicto:
    """La columna «Se lanza en local» de la tabla de «La demo», con los dos añadidos."""
    if acta is None:
        return Veredicto(False, f"falta el acta de {paso}")
    resultado = acta.resultado
    if resultado not in RESULTADOS:
        return Veredicto(False, f"resultado desconocido: {resultado!r}")
    if resultado == "falla":
        return Veredicto(False, f"el acta de {paso} dice que falló")
    solo = SOLO_EN.get(resultado)
    if solo is not None and solo != paso:
        return Veredicto(False, f"«{resultado}» solo vale en el paso {solo}")
    if resultado in SIN_ENLACES:
        if acta.enlaces:
            return Veredicto(False, f"un acta «{resultado}» no lleva enlaces")
        return Veredicto(True, DEJA_PASAR[resultado])
    if not acta.enlaces:
        return Veredicto(False, f"el acta de {paso} no tiene enlaces")
    ajenos = [e for e in acta.enlaces if not enlace_de_la_demo(e)]
    if ajenos:
        return Veredicto(False, f"enlaces que no son de {REPO_DEMO}: {ajenos}")
    if resultado == "sustituida":
        if not acta.sustituida_por:
            return Veredicto(False, "«sustituida» sin el test que la sustituye")
        if not nodo_existe(acta.sustituida_por, raiz):
            return Veredicto(
                False, f"no existe el test que la sustituye: {acta.sustituida_por}"
            )
    return Veredicto(True, DEJA_PASAR[resultado])


def accion_contra_la_demo(
    paso: str, acta: Acta | None, *, docker_no_entro: bool
) -> Accion:
    """La columna «Se lanza contra la demo» de la tabla de «La demo».

    En servicios, si Docker no entró, el acta se escribe (o se reescribe) como «no
    aplica», y una que ya lo es se deja como está. Si Docker entró, un acta «no
    aplica» ya no vale: se comprueba otra vez, como lo demás.
    """
    if paso == SOLO_EN["no-aplica"] and docker_no_entro:
        if acta is not None and acta.resultado == "no-aplica":
            return "dejar"
        return "no-aplica"
    return "comprobar"
