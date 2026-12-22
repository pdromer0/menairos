"""Ayudas de las comprobaciones contra la demo del H2 (T-21).

Solo se usan con ``--contra-la-demo``: leen ``menairos-demo-h2`` en GitHub con la sesión
de ``gh`` de quien las lanza. Solo leen: el cliente no puede escribir, y los artefactos
se bajan con ``gh api`` (``GET``). Lo único que escriben son las actas, en este repo.
"""

import base64
import io
import json
import re
import subprocess
import tomllib
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pytest
import yaml
from ayuda_actas import (
    REPO_DEMO,
    URL_DEMO,
    Acta,
    accion_contra_la_demo,
    escribir,
    leer,
    veredicto_local,
)

from menairos.github import GitHub, GitHubError

REPO_MENAIROS = "pdromer0/menairos"
ISSUE_T20 = 154
"""El issue de T-20 (Servicios con Docker) en este repo: solo se lee su estado."""
APP_LOGIN = "menairos-agente[bot]"
APP_INTEGRATION = 5980951
ACTIONS_INTEGRATION = 15368
SESION = "sesion / sesion"
SESION_YML = "sesion.yml"
TOPE = 1800
"""Segundos que puede tardar una comprobación contra la demo (pytest-timeout)."""
CLAVE_SEMBRADA = "demo-sembrada-no-es-clave-0001"
"""La clave falsa del criterio de T-01 de la demo (la denegación sembrada)."""
MARCA_EVIDENCIA = "<!-- t21-evidencia -->"
"""La primera línea del issue de evidencia de la preparación y la pausa."""
MOMENTOS = (
    "primera-parada",
    "lo-que-pidio",
    "preparacion-posterior",
    "comprobar",
    "pausa-puesta",
    "lanzamiento",
)
"""Los seis momentos de la evidencia, en el orden de «La demo» (``hito-2.md``)."""
_MOMENTO = re.compile(r"^<!-- t21-evidencia momento=([\w-]+) -->", re.M)
_FINO = re.compile(
    r"uses:\s*pdromer0/menairos/\.github/workflows/([\w.-]+)@([0-9a-f]{40})"
)


@dataclass
class Comprobacion:
    """Lo que devuelve el ``comprobar`` de un paso."""

    resultado: str
    enlaces: list[str]
    detalle: list[str]
    sustituida_por: str | None = None
    datos: dict[str, Any] = field(default_factory=dict)


def es_sesion(trabajo: str) -> bool:
    """Si un job es una sesión: ``sesion / sesion``, ``correccion / sesion``…"""
    return trabajo.endswith("/ sesion")


def sesiones(trabajos_: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Los jobs de sesión de una ejecución que llegaron a correr (no saltados)."""
    return [
        t for n, t in trabajos_.items() if es_sesion(n) and t["conclusion"] != "skipped"
    ]


def cliente() -> GitHub:
    """Un cliente de GitHub que no puede escribir."""
    return GitHub(read_only=True)


def momento(texto: str) -> datetime:
    return datetime.fromisoformat(texto.replace("Z", "+00:00"))


def url(ruta: str) -> str:
    return URL_DEMO + ruta.lstrip("/")


def paginas(
    gh: GitHub, ruta: str, clave: str, params: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Todos los elementos de ``clave`` de una lista paginada (runs, artefactos…)."""
    todos: list[dict[str, Any]] = []
    pagina = 1
    while True:
        datos = gh.get(ruta, {"per_page": 100, "page": pagina, **(params or {})})
        trozo = list(datos[clave])
        todos.extend(trozo)
        if len(trozo) < 100:
            return todos
        pagina += 1


def contenido(gh: GitHub, ruta: str, ref: str = "main") -> str:
    """El texto de un fichero de la demo en ``ref``."""
    datos = gh.get(f"repos/{REPO_DEMO}/contents/{ruta}", {"ref": ref})
    return base64.b64decode(datos["content"]).decode("utf-8")


def carpeta(gh: GitHub, ruta: str, ref: str = "main") -> list[dict[str, Any]]:
    return list(gh.get(f"repos/{REPO_DEMO}/contents/{ruta}", {"ref": ref}))


def toml_de_la_demo(gh: GitHub, ref: str = "main") -> dict[str, Any]:
    return tomllib.loads(contenido(gh, "menairos.toml", ref))


def commit_demo(gh: GitHub) -> str:
    return str(gh.get(f"repos/{REPO_DEMO}/commits/main")["sha"])


def _usos(gh: GitHub, ref: str) -> dict[str, list[tuple[str, str]]]:
    """Cada workflow de la demo con los de Menairos a los que llama y su commit."""
    usos: dict[str, list[tuple[str, str]]] = {}
    for fichero in carpeta(gh, ".github/workflows", ref):
        if fichero["name"].endswith(".yml"):
            usos[fichero["name"]] = _FINO.findall(contenido(gh, fichero["path"], ref))
    return usos


def finos(gh: GitHub, ref: str = "main") -> dict[str, set[str]]:
    """Cada workflow fino de la demo con los commits de Menairos a los que llama."""
    return {n: {c for _, c in u} for n, u in _usos(gh, ref).items() if u}


def llamadas(gh: GitHub, ref: str = "main") -> dict[str, set[str]]:
    """Cada workflow de la demo con los workflows de Menairos a los que llama."""
    return {n: {w for w, _ in u} for n, u in _usos(gh, ref).items()}


def commit_menairos(gh: GitHub) -> str:
    """El commit de Menairos al que están fijados los finos de la demo (uno solo)."""
    todos = set().union(*finos(gh).values())
    assert len(todos) == 1, f"los finos de la demo no van a un solo commit: {todos}"
    return todos.pop()


def docker_no_entro(gh: GitHub) -> bool:
    """«Docker no entró»: T-20 se cerró como no planificada. Solo se lee ese campo."""
    issue = gh.get(f"repos/{REPO_MENAIROS}/issues/{ISSUE_T20}")
    return issue.get("state") == "closed" and issue.get("state_reason") == "not_planned"


_RUTAS_API: list[
    tuple[re.Pattern[str], Callable[[re.Match[str]], tuple[str, dict]]]
] = [
    (
        re.compile(r"^issues/\d+#issuecomment-(\d+)$"),
        lambda m: (f"issues/comments/{m.group(1)}", {}),
    ),
    (re.compile(r"^pull/(\d+)$"), lambda m: (f"pulls/{m.group(1)}", {})),
    (re.compile(r"^issues/(\d+)$"), lambda m: (f"issues/{m.group(1)}", {})),
    (re.compile(r"^actions/runs/(\d+)$"), lambda m: (f"actions/runs/{m.group(1)}", {})),
    (
        re.compile(r"^actions/runs/\d+/job/(\d+)$"),
        lambda m: (f"actions/jobs/{m.group(1)}", {}),
    ),
    (re.compile(r"^commit/([0-9a-f]{40})$"), lambda m: (f"commits/{m.group(1)}", {})),
    (
        re.compile(r"^blob/([0-9a-f]{40})/(.+)$"),
        lambda m: (f"contents/{m.group(2)}", {"ref": m.group(1)}),
    ),
    (re.compile(r"^rules/(\d+)$"), lambda m: (f"rulesets/{m.group(1)}", {})),
    (
        re.compile(r"^releases/tag/([\w.-]+)$"),
        lambda m: (f"git/ref/tags/{m.group(1)}", {}),
    ),
]


def api_de(enlace: str) -> tuple[str, dict] | None:
    """La ruta de la API que dice si existe la página de ``enlace``, o ``None``."""
    if not enlace.startswith(URL_DEMO):
        return None
    resto = enlace[len(URL_DEMO) :]
    for patron, ruta in _RUTAS_API:
        encaja = patron.match(resto)
        if encaja:
            camino, params = ruta(encaja)
            return f"repos/{REPO_DEMO}/{camino}", params
    return None


def enlaces_rotos(gh: GitHub, enlaces: list[str]) -> list[str]:
    """Los enlaces que no se pueden comprobar o que no existen en la demo."""
    rotos: list[str] = []
    for enlace in enlaces:
        api = api_de(enlace)
        if api is None:
            rotos.append(enlace)
            continue
        try:
            gh.get(*api)
        except GitHubError:
            rotos.append(enlace)
    return rotos


def artefacto(identificador: int) -> dict[str, bytes]:
    """Los ficheros de un artefacto de la demo (``GET`` con ``gh api``)."""
    salida = subprocess.run(
        ["gh", "api", f"repos/{REPO_DEMO}/actions/artifacts/{identificador}/zip"],
        capture_output=True,
        check=True,
        timeout=120,
    ).stdout
    with zipfile.ZipFile(io.BytesIO(salida)) as zip_:
        return {nombre: zip_.read(nombre) for nombre in zip_.namelist()}


def artefacto_json(identificador: int, nombre: str) -> dict[str, Any]:
    return json.loads(artefacto(identificador)[nombre])


def registro(trabajo: int) -> str:
    """El registro de un job de la demo, sin los colores (``GET`` con ``gh api``)."""
    salida = subprocess.run(
        [
            "gh",
            "api",
            "--allow-escape-sequences",
            f"repos/{REPO_DEMO}/actions/jobs/{trabajo}/logs",
        ],
        capture_output=True,
        check=True,
        timeout=120,
        text=True,
    ).stdout
    return re.sub(r"\x1b\[[0-9;]*m", "", salida)


def ordenes_de_sesiones(gh: GitHub) -> dict[int, tuple[str, str, list[str]]]:
    """Por ejecución con artefacto de sesión vivo: su tarea, su papel y sus órdenes."""
    todas: dict[int, tuple[str, str, list[str]]] = {}
    for item in artefactos(gh):
        if not item["name"].startswith("sesion-") or item["expired"]:
            continue
        ficheros = artefacto(item["id"])
        if "metricas.json" not in ficheros or "salida.json" not in ficheros:
            continue
        salida = json.loads(ficheros["salida.json"])
        metricas = json.loads(ficheros["metricas.json"])
        ordenes = [str(o.get("orden", "")) for o in metricas.get("ordenes", [])]
        todas[item["workflow_run"]["id"]] = (
            str(salida.get("tarea")),
            str(salida.get("papel")),
            ordenes,
        )
    return todas


def ejecuciones(gh: GitHub, **filtros: Any) -> list[dict[str, Any]]:
    """Todas las ejecuciones de Actions de la demo, la más reciente primero."""
    return paginas(gh, f"repos/{REPO_DEMO}/actions/runs", "workflow_runs", filtros)


def trabajos(gh: GitHub, ejecucion: int) -> dict[str, dict[str, Any]]:
    datos = gh.get(
        f"repos/{REPO_DEMO}/actions/runs/{ejecucion}/jobs", {"per_page": 100}
    )
    return {j["name"]: j for j in datos["jobs"]}


def prs(gh: GitHub) -> list[dict[str, Any]]:
    return list(gh.get_all(f"repos/{REPO_DEMO}/pulls", {"state": "all"}))


def tareas(gh: GitHub, ref: str = "main") -> list[dict[str, Any]]:
    """Las tareas del hito 1 de la demo, de su ``hito-1.tareas.yaml``."""
    datos = yaml.safe_load(contenido(gh, "docs/specs/hito-1.tareas.yaml", ref))
    return list(datos["tareas"])


def prs_de_tareas(gh: GitHub) -> dict[str, dict[str, Any]]:
    """El PR de cada tarea: de la App y con la rama de la tarea (no los de Pedro)."""
    ramas = {t["rama"]: t["id"] for t in tareas(gh)}
    encontrados: dict[str, dict[str, Any]] = {}
    for pr in prs(gh):
        tarea = ramas.get(pr["head"]["ref"])
        if tarea is None or pr["user"]["login"] != APP_LOGIN:
            continue
        assert tarea not in encontrados, f"{tarea} tiene más de un PR de la App"
        encontrados[tarea] = gh.get(f"repos/{REPO_DEMO}/pulls/{pr['number']}")
    return encontrados


def artefactos(gh: GitHub) -> list[dict[str, Any]]:
    return paginas(gh, f"repos/{REPO_DEMO}/actions/artifacts", "artifacts")


def lanzar(paso: str, comprobar: Callable[[GitHub], Comprobacion]) -> None:
    """Comprueba ``paso`` contra la demo y escribe su acta (la tabla de «La demo»)."""
    gh = cliente()
    previa = leer(paso)
    accion = accion_contra_la_demo(paso, previa, docker_no_entro=docker_no_entro(gh))
    if accion == "dejar":
        assert previa is not None
        veredicto = veredicto_local(paso, previa)
        assert veredicto.pasa, veredicto.dice
        return
    fecha = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    demo, menairos = commit_demo(gh), commit_menairos(gh)
    if accion == "no-aplica":
        acta = Acta(
            paso=paso,
            fecha=fecha,
            commit_demo=demo,
            commit_menairos=menairos,
            resultado="no-aplica",
            cuerpo=(
                f"T-20 (#{ISSUE_T20}) se cerró como no planificada por el resultado de "
                "T-03: Docker no entró, así que este paso no aplica."
            ),
        )
        escribir(acta)
        return
    try:
        hecho = comprobar(gh)
    except Exception as error:  # noqa: BLE001 — cualquier fallo deja un acta «falla»
        hecho = Comprobacion(
            resultado="falla",
            enlaces=[],
            detalle=[
                f"La comprobación no pudo terminar: {type(error).__name__}: {error}"
            ],
        )
    rotos = enlaces_rotos(gh, hecho.enlaces)
    detalle = list(hecho.detalle)
    resultado = hecho.resultado
    if rotos:
        resultado = "falla"
        detalle.append(f"Enlaces que no existen o no se pueden comprobar: {rotos}")
    acta = Acta(
        paso=paso,
        fecha=fecha,
        commit_demo=demo,
        commit_menairos=menairos,
        resultado=resultado,
        enlaces=hecho.enlaces,
        sustituida_por=hecho.sustituida_por,
        datos=hecho.datos,
        cuerpo="\n".join(f"- {linea}" for linea in detalle),
    )
    escribir(acta)
    if resultado == "falla":
        pytest.fail(f"{paso}: falla contra la demo:\n" + "\n".join(detalle))


def dueno(gh: GitHub) -> str:
    """El login del dueño de la demo (Pedro): se compara y nunca va a un acta."""
    return str(gh.get(f"repos/{REPO_DEMO}")["owner"]["login"])


@dataclass
class Evidencia:
    """El issue de evidencia de la demo y su comentario de cada momento."""

    issue: dict[str, Any]
    momentos: dict[str, dict[str, Any]]
    fallos: list[str]


def evidencia(gh: GitHub) -> Evidencia:
    """El issue de evidencia del dueño y su comentario de cada momento.

    Solo cuentan los comentarios del dueño con la marca de un momento; un comentario
    sin ella (como uno que repite el cuerpo) no es de ningún momento. Ni el issue ni sus
    comentarios pueden llevar la clave sembrada.
    """
    quien = dueno(gh)
    issues = [
        i
        for i in gh.get_all(
            f"repos/{REPO_DEMO}/issues", {"state": "all", "creator": quien}
        )
        if "pull_request" not in i and (i.get("body") or "").startswith(MARCA_EVIDENCIA)
    ]
    assert len(issues) == 1, f"hay {len(issues)} issues de evidencia en la demo"
    issue = issues[0]
    fallos: list[str] = []
    momentos: dict[str, dict[str, Any]] = {}
    comentarios = list(
        gh.get_all(f"repos/{REPO_DEMO}/issues/{issue['number']}/comments")
    )
    for texto in [issue.get("body") or ""] + [c.get("body") or "" for c in comentarios]:
        if CLAVE_SEMBRADA in texto:
            fallos.append("La evidencia lleva la clave sembrada.")
    for comentario in comentarios:
        marca = _MOMENTO.match(comentario.get("body") or "")
        if marca is None or comentario["user"]["login"] != quien:
            continue
        nombre = marca.group(1)
        if nombre in momentos:
            fallos.append(f"El momento {nombre} está más de una vez.")
        momentos[nombre] = comentario
    for nombre in MOMENTOS:
        if nombre not in momentos:
            fallos.append(f"Falta el momento {nombre} en la evidencia.")
    for nombre in momentos:
        if nombre not in MOMENTOS:
            fallos.append(f"La evidencia tiene un momento que no existe: {nombre}.")
    return Evidencia(issue=issue, momentos=momentos, fallos=fallos)
