"""Ayudas de los tests del bucle de /validar-spec (T-07) y de las respuestas (T-08).

El revisor y el solucionador son textos escritos en el test, y lo que «arregla» el
solucionador lo escribe el test en los documentos: así se recorre el bucle entero sin
modelo. Datos sintéticos.
"""

import json
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from ayuda_informe2 import informe2
from ayuda_respuesta import bloques
from ayuda_revision import secciones
from ayuda_spec import proyecto, rellenar
from ayuda_stacks import git

from menairos import spec_loop_run, spec_report_files
from menairos.cli import main

DOC = "docs/specs/hito-1.md"
TAREAS = "docs/specs/hito-1.tareas.yaml"
INFORME = "docs/specs/revision-hito-1.md"
ESTADO = ".menairos/bucle-hito-1.json"
OBJETIVO = "Texto de «Objetivo»."


def crear_raiz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Un proyecto con su especificación entera, en un repo con un commit."""
    casa = tmp_path / "casa"
    casa.mkdir()
    # La CLI quita las GIT_*: la configuración de git es la de este HOME y la del repo.
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(casa))
    raiz = proyecto(tmp_path / "mi ejemplo")
    for fase in range(1, 9):
        rellenar(raiz, fase)
    crear_repo(raiz)
    return raiz


def crear_repo(carpeta: Path) -> None:
    """``carpeta``, un repo de git con todo en un commit."""
    git(carpeta, "init", "--quiet", "--initial-branch=main")
    for clave, valor in (
        ("user.name", "Prueba"),
        ("user.email", "prueba@example.invalid"),
        ("commit.gpgsign", "false"),
    ):
        git(carpeta, "config", clave, valor)
    git(carpeta, "add", "--all")
    git(carpeta, "commit", "--quiet", "--message", "inicio")


# ── Ayudas ──────────────────────────────────────────────────────────────────


def orden(
    raiz: Path, capsys: pytest.CaptureFixture[str], *argumentos: str
) -> tuple[int, dict[str, Any]]:
    codigo = main(["spec", "bucle", *argumentos, "--raiz", str(raiz), "--json"])
    return codigo, json.loads(capsys.readouterr().out)


def hallazgo(
    numero: int,
    seccion: str = "Objetivo",
    problema: str = "(B1) Algo no cuadra.",
    documento: str = DOC,
    cambio: str = "Decirlo claro.",
) -> str:
    return (
        f"- **R-{numero:02d}** · `{documento}` § {seccion} — {problema}\n"
        f"  **Cambio:** {cambio} **Estado:** abierto"
    )


def pregunta(numero: int, seccion: str = "Objetivo") -> str:
    return hallazgo(
        numero, seccion, "No se sabe qué quiere Pedro.", cambio="Preguntar."
    )


def revision(
    bloqueantes: Sequence[str] = (),
    mejoras: Sequence[str] = (),
    preguntas: Sequence[str] = (),
) -> str:
    return secciones(bloqueantes, mejoras, preguntas)


def suyo(
    numero: str, estado: str = "resuelto", clase: str = "refuerza"
) -> dict[str, Any]:
    return {
        "id": numero,
        "clase": clase,
        "estado": estado,
        "decision": f"Lo que hace el solucionador con {numero}.",
        "apoyo": "La regla 4 de las reglas de contenido.",
    }


def de_pedro(numero: str, clase: str = "opciones") -> dict[str, Any]:
    return {
        "id": numero,
        "clase": clase,
        "estado": "de-pedro",
        "decision": "¿Qué prefiere Pedro?",
        "apoyo": "Dos opciones con efecto distinto.",
        "contexto": "La sección no lo dice.\nLas dos valen.",
        "opciones": [
            {"texto": "a) Una", "consecuencia": "pasa una cosa"},
            {"texto": "b) Otra", "consecuencia": "pasa otra"},
        ],
        "recomendacion": "a), porque es más simple.",
    }


def no_converge(numero: str, toca: Sequence[str] = ()) -> dict[str, Any]:
    datos = suyo(numero, clase="no-converge") | {"toca": list(toca)}
    if toca:
        datos = de_pedro(numero, "no-converge") | {"toca": list(toca)}
    return datos


def respuesta(*veredictos: dict[str, Any]) -> str:
    return bloques(*veredictos)


def ruta_de_respuesta(raiz: Path) -> Path:
    """El fichero donde va la respuesta del paso en curso: el que dio `siguiente`, o,
    si el paso ya la tiene (se repite) o no se entregó encargo, el de otro intento."""
    bucle = spec_loop_run.read_state(raiz, 1)
    assert bucle is not None
    ultimo = spec_loop_run.current_files(raiz, bucle)
    if ultimo is None or (raiz / ultimo.answer).exists():
        ultimo = spec_loop_run.hand_over(raiz, bucle, f"{time.monotonic_ns()}\n")
    return raiz / ultimo.answer


def guardar(
    raiz: Path, capsys: pytest.CaptureFixture[str], que: str, texto: str
) -> tuple[int, dict[str, Any]]:
    """`spec bucle revision` o `spec bucle solucion` con ``texto`` en el fichero de
    respuesta del paso; `responder`, en uno fuera del repo."""
    if que == "responder":
        fichero = raiz.parent / f"{que}.txt"
    else:
        fichero = ruta_de_respuesta(raiz)
    fichero.write_text(texto, encoding="utf-8")
    return orden(raiz, capsys, que, "--de", str(fichero))


def arreglar(raiz: Path, texto: str, documento: str = DOC) -> None:
    """Lo que escribe el solucionador al aplicar."""
    ruta = raiz / documento
    contenido = ruta.read_text(encoding="utf-8")
    ruta.write_text(
        contenido.replace(OBJETIVO, f"{OBJETIVO} {texto}", 1), encoding="utf-8"
    )


def estado_bucle(raiz: Path) -> dict[str, Any]:
    return json.loads((raiz / ESTADO).read_text(encoding="utf-8"))


def informe(raiz: Path) -> spec_report_files.spec_report.Report:
    leido = spec_report_files.read_format2(raiz, 1)
    assert leido is not None
    report, problemas = leido
    assert problemas == []
    return report


def estados(raiz: Path) -> dict[str, str]:
    return {f.id: f.state for f in informe(raiz).findings}


def limpio(raiz: Path) -> bool:
    """Sin cambios, salvo la carpeta de trabajo del bucle (un proyecto la ignora)."""
    estado = git(
        raiz, "status", "--porcelain", "--untracked-files=all", "--", ".", ":!.cache"
    )
    return estado == ""


def ultimo_mensaje(raiz: Path) -> str:
    return git(raiz, "log", "-1", "--format=%s").strip()


def encargo_solucionador(datos: dict[str, Any]) -> list[dict[str, Any]]:
    texto = datos["encargo"]
    return json.loads(texto[texto.index("{\n") :])["hallazgos"]


def vuelta(
    raiz: Path,
    capsys: pytest.CaptureFixture[str],
    texto_revision: str,
    clasificacion: Sequence[dict[str, Any]],
    arreglo: str | None = None,
    aplicacion: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Una vuelta entera: revisión, clasificación y, si toca, aplicación."""
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["accion"]) == (0, "revisar"), datos
    codigo, datos = guardar(raiz, capsys, "revision", texto_revision)
    assert codigo == 0, datos
    if datos["paso"] != "clasificar":
        return datos
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(*clasificacion))
    assert codigo == 0, datos
    if datos["paso"] != "aplicar":
        return datos
    if arreglo is not None:
        arreglar(raiz, arreglo)
    veredictos = aplicacion if aplicacion is not None else clasificacion
    aplicar = [v for v in veredictos if v["estado"] == "resuelto"] or list(veredictos)
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(*aplicar))
    assert codigo == 0, datos
    return datos


def empezar(raiz: Path, capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    codigo, datos = orden(raiz, capsys, "empezar")
    assert codigo == 0, datos
    return datos


# ── Un bucle que ya llegó al informe ────────────────────────────────────────


def en_informe(
    raiz: Path,
    hallazgos: Sequence[str],
    *,
    estado: str = "informe",
    en_curso: str = "no",
) -> None:
    """Deja el bucle en el informe (o en «cerrado») con esos hallazgos, en un commit.

    Los textos de los hallazgos son los de `ayuda_informe2.hallazgo`; la sección de un
    hallazgo se cambia con `en(...)`. Así los tests de las respuestas no recorren
    antes todo el bucle.
    """
    (raiz / INFORME).write_text(
        informe2(*hallazgos, en_curso=en_curso), encoding="utf-8"
    )
    vuelta_1 = {
        "estado": "vuelta-1",
        "inicio": None,
        "revision": None,
        "cuentan": 0,
        "evento": "revisión sin bloqueantes que cuenten",
        "aplicar": [],
        "paro": False,
    }
    datos = {
        "version": 1,
        "hito": 1,
        "validacion": 1,
        "estado": estado,
        "paso": None,
        "vueltas": [vuelta_1],
    }
    (raiz / ESTADO).parent.mkdir(exist_ok=True)
    (raiz / ESTADO).write_text(json.dumps(datos, indent=2) + "\n", encoding="utf-8")
    git(raiz, "add", "--all")
    git(raiz, "commit", "--quiet", "--message", "informe de prueba")


def en(texto: str, seccion: str) -> str:
    """El hallazgo de `ayuda_informe2`, sobre otra sección del documento."""
    return texto.replace("§ Objetivo", f"§ {seccion}", 1)


def responder(
    raiz: Path, capsys: pytest.CaptureFixture[str], mensaje: str
) -> tuple[int, dict[str, Any]]:
    """`spec bucle responder` con el mensaje de Pedro en un fichero fuera del repo."""
    return guardar(raiz, capsys, "responder", mensaje)


def solucion(
    raiz: Path, capsys: pytest.CaptureFixture[str], *veredictos: dict[str, Any]
) -> dict[str, Any]:
    """`spec bucle solucion` con esos veredictos, que tienen que valer."""
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(*veredictos))
    assert codigo == 0, datos
    return datos


def siguiente(raiz: Path, capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert codigo == 0, datos
    return datos
