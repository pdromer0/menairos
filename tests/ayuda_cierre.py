"""Ayudas de los tests de ``menairos cierre`` (T-25).

- ``SistemaCierre``: git de verdad en las carpetas del test. Solo se inventa las URL de
  ``origin`` (en realidad es una carpeta) y puede cortar un ``commit`` o un ``push``.
- ``crear``: un proyecto con el hito 1, su ``origin``, la rama de cierre con el informe
  que genera ``build_report``, ya marcado y subido, y su PR en el doble. Al fusionar, el
  doble hace el squash en ese ``origin`` y borra la rama, como GitHub.
- ``marca_como_pedro``: las marcas de Pedro en el informe; ``crear`` las pone salvo con
  ``marcar=False`` (la demo de T-27 las pone después de generar el informe).

Los datos son sintéticos.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from ayuda_sincronizar import SistemaGit, git
from doble_github import APP_BOT, FakeGitHub

from menairos import app_comments as ac
from menairos.environment.core import Result
from menairos.github import GitHub
from menairos.milestone_closing import Closing, close_milestone
from menairos.milestone_report import (
    LESSONS_HELP,
    NO_LESSONS,
    build_report,
    write_report,
)

REPO = "ejemplo/ejemplo"
METODO = "pdromer0/menairos"
RAMA = "chore/h1-cierre"
INFORME = "docs/specs/hito-1/informe.md"
T01 = "docs/specs/hito-1/decisiones/T-01.yaml"
T02 = "docs/specs/hito-1/decisiones/T-02.yaml"
OJO = "👁 La segunda se ve bien."
ROJA = "✅ La tercera también — `menairos entorno --comprobar`"
LECCION = "Una lección de prueba."
SIN_LECCIONES = f"{LESSONS_HELP}\n\n{NO_LESSONS}\n"
BACKLOG = "Backlog"
MINI = "Hito 1.1 — Corrección"

TOML = """\
[menairos]
version = "3.0.0"

[proyecto]
nombre = "ejemplo"
repo = "ejemplo/ejemplo"

[stack]
plantillas = ["base"]
"""
HITO_MD = f"""\
# Hito 1 — Ejemplo

## Validación funcional

- ✅ La primera funciona — `uv run pytest tests/uno.py`
- {OJO}
- {ROJA}
"""
INDICE = """\
# Decisiones (ADRs)

| ADR | Decisión | Origen | Tipo | Reversibilidad |
| --- | --- | --- | --- | --- |
| [0001](0001-stack.md) | El stack | 1 | stack | reversible |
"""
VEREDICTOS = {
    "T-01-D1": "aceptada",
    "T-01-D3": "corregir",
    "T-01-D4": "elevar-a-adr",
    "T-02-D1": "corregir",
}


def decision(ident: str, *, marcada: bool = True) -> dict[str, Any]:
    """Una decisión del agente; marcada si es difícil de revertir."""
    return {
        "id": ident,
        "decision": f"Decisión {ident}. Con su detalle",
        "motivo": "Un motivo",
        "alternativas": ["Otra"],
        "reversibilidad": "dificil" if marcada else "reversible",
        "impacto": "bajo",
        "decidido_por": "agente",
        "por_que_no_escalo": "Era de impacto bajo",
    }


def vuelca(datos: Any) -> str:
    """Un YAML como los del proyecto."""
    return yaml.safe_dump(datos, allow_unicode=True, sort_keys=False)


def tareas(hito: int, titulo: str) -> str:
    """El YAML de tareas de un hito, con T-01 y T-02."""
    return vuelca(
        {
            "hito": hito,
            "titulo": titulo,
            "tareas": [
                {
                    "id": f"T-0{n}",
                    "titulo": f"Tarea {n}",
                    "rama": f"feat/h{hito}-tarea-{n}",
                    "especificacion": [f"hito-{hito}.md"],
                    "criterios_aceptacion": ["Funciona"],
                }
                for n in (1, 2)
            ],
        }
    )


def ficheros_base() -> dict[str, str]:
    """Los ficheros de ``main`` antes del cierre."""
    t01 = [decision(f"T-01-D{n}", marcada=n != 2) for n in (1, 2, 3, 4)]
    return {
        "menairos.toml": TOML,
        "docs/decisiones/0001-stack.md": "# ADR 0001\n\n- **Tipo:** stack\n",
        "docs/decisiones/README.md": INDICE,
        "docs/specs/hito-1.md": HITO_MD,
        "docs/specs/hito-1.tareas.yaml": tareas(1, "Hito 1 — Ejemplo"),
        T01: "# Un comentario.\n" + vuelca({"tarea": "T-01", "decisiones": t01}),
        T02: vuelca({"tarea": "T-02", "decisiones": [decision("T-02-D1")]}),
    }


class SistemaCierre(SistemaGit):
    """git de verdad con un ``origin`` que dice ser de GitHub.

    ``corta`` hace fallar una vez un subcomando: ``"antes"`` no lo ejecuta y
    ``"despues"`` lo ejecuta y dice que ha fallado.
    """

    def __init__(self) -> None:
        super().__init__()
        self.url = f"https://github.com/{REPO}.git"
        self.url_push: str | None = None
        self.corta: dict[str, str] = {}

    def run(
        self,
        argv: Sequence[str],
        cwd: Path | None = None,
        timeout: float = 120,
        env: Mapping[str, str] | None = None,
    ) -> Result:
        if list(argv[:3]) == ["git", "remote", "get-url"]:
            es_push = "--push" in argv and self.url_push is not None
            return Result(0, f"{self.url_push if es_push else self.url}\n", "")
        nombre = next((n for n in ("commit", "push") if n in argv[:6]), None)
        modo = self.corta.pop(nombre, None) if argv[0] == "git" and nombre else None
        if modo == "antes":
            self.git.append(list(argv))
            return Result(1, "", "cortado")
        hecho = super().run(argv, cwd, timeout, env)
        return hecho if modo is None else Result(1, "", "cortado después")

    def escriben(self) -> list[list[str]]:
        """Las órdenes de git que cambian el repo, el índice o el origen."""
        cambian = {"add", "commit", "push", "fetch", "pull", "switch", "reset"}
        return [orden for orden in self.git if cambian & set(orden[1:7])]


class _Maquina:
    """Ejecuta las ✅ del informe de mentira: solo falla la que se le pide."""

    def __init__(self, roja: bool) -> None:
        self.roja = roja

    def run(
        self,
        argv: Sequence[str],
        cwd: Path | None = None,
        timeout: float = 120,
        env: Mapping[str, str] | None = None,
    ) -> Result:
        return Result(2 if self.roja and argv[0] == "menairos" else 0, "", "")


@dataclass
class Escenario:
    """Un proyecto listo para cerrar el hito 1."""

    raiz: Path
    origen: Path
    doble: FakeGitHub
    metodo: FakeGitHub
    sistema: SistemaCierre = field(default_factory=SistemaCierre)
    pr: int = 0

    def cierra(self, *, seco: bool = False) -> Closing:
        cliente = GitHub(
            self.doble,
            sleep=self.doble.sleeps.append,
            read_only=seco,
            allow_merge=not seco,
        )
        return close_milestone(
            self.raiz, 1, dry_run=seco, client=cliente, system=self.sistema
        )

    def escrituras(self) -> list[tuple[str, str]]:
        """Lo escrito en GitHub: método y ruta sin ``repos/``."""
        return [
            (c.method, c.path.removeprefix("repos/"))
            for c in self.doble.calls
            if c.method != "GET"
        ]

    def en_main(self, fichero: str) -> str:
        return git(self.origen, "show", f"main:{fichero}")

    def sube(self, mensaje: str = "cambio") -> str:
        """Hace commit de todo en la rama actual y lo sube; da su SHA."""
        git(self.raiz, "add", "-A")
        git(self.raiz, "commit", "-qm", mensaje)
        git(self.raiz, "push", "-q", "origin", "HEAD")
        return git(self.raiz, "rev-parse", "HEAD")

    def marca(self, cambios: Mapping[str, str]) -> None:
        """Cambia textos del informe en el disco; cada uno tiene que estar una vez."""
        ruta = self.raiz / INFORME
        texto = ruta.read_text("utf-8")
        for viejo, nuevo in cambios.items():
            assert texto.count(viejo) == 1, viejo
            texto = texto.replace(viejo, nuevo)
        ruta.write_text(texto, encoding="utf-8")

    def fusiona(self) -> str:
        """Pedro fusiona el PR a mano, sin la orden; da el commit."""
        pull = self.doble.pulls[self.pr]
        sha = self._squash(pull, {"commit_title": "fusión a mano"})
        pull |= {
            "state": "closed",
            "merged": True,
            "merged_at": "2026-01-02T05:06:07Z",
            "merge_commit_sha": sha,
        }
        return sha

    def _squash(self, pull: dict[str, Any], body: dict[str, Any]) -> str:
        rama = pull["head"]["ref"]
        arbol = git(self.origen, "rev-parse", f"{rama}^{{tree}}")
        mensaje = str(body.get("commit_title"))
        sha = git(self.origen, "commit-tree", arbol, "-p", "main", "-m", mensaje)
        git(self.origen, "update-ref", "refs/heads/main", sha)
        git(self.origen, "update-ref", "-d", f"refs/heads/{rama}")
        return sha

    def cabeza(self, rama: str) -> str | None:
        """La punta de una rama en ``origin``, o ``None`` si no existe."""
        ref = git(
            self.origen, "for-each-ref", "--format=%(objectname)", f"refs/heads/{rama}"
        )
        return ref or None

    def estado(self) -> dict[str, Any]:
        """Todo lo que deja el cierre, sin los SHA, para comparar dos cierres."""
        fusion = self.doble.pulls[self.pr]["merge_commit_sha"]

        def issues(doble: FakeGitHub) -> list[tuple[Any, ...]]:
            return [
                (
                    i["title"],
                    i["body"],
                    [e["name"] for e in i["labels"]],
                    i["milestone"] and i["milestone"]["title"],
                )
                for i in doble.issues.values()
                if "pull_request" not in i
            ]

        return {
            "fusionado": self.doble.pulls[self.pr]["merged"],
            "etiquetas": sorted(e["name"] for e in self.doble.labels),
            "milestones": [m["title"] for m in self.doble.milestones],
            "issues": issues(self.doble),
            "lecciones": issues(self.metodo),
            "tags": {n: t["sha"] == fusion for n, t in self.doble.tags.items()},
            "releases": [
                {k: str(v).replace(fusion, "FUSION") for k, v in r.items() if k != "id"}
                for r in self.doble.releases
            ],
            "arbol": git(self.origen, "rev-parse", "main^{tree}"),
            "commits": git(self.origen, "rev-list", "--count", "main"),
        }


def siembra_revisor(doble: FakeGitHub, ids: Sequence[str]) -> None:
    """Un PR fusionado de T-01, de la App, cuyo revisor marcó ``ids`` (T-08)."""
    numero = doble.add_pull("feat/h1-tarea-1", author=APP_BOT, merged=True)["number"]
    marca = ac.Mark("revision", 1, "T-01", "revisar", 1, 77, "0" * 16)
    revision = {
        "veredicto": "aprobado",
        "informe": "Bien.",
        "decisiones": list(ids),
        "sha": "a" * 40,
    }
    cuerpo = ac.review_comment(marca, revision, closing=False)
    doble.add_comment(numero, cuerpo, author=APP_BOT)


def crear(
    carpeta: Path,
    *,
    veredictos: Mapping[str, str] = VEREDICTOS,
    revisor: Sequence[str] = (),
    revisor_al_cerrar: bool = True,
    cambios: Mapping[str, str | None] | None = None,
    marcas: Mapping[str, str] | None = None,
    roja: bool = False,
    etiquetas: Sequence[str] = ("tipo:bug", "tipo:idea"),
    marcar: bool = True,
) -> Escenario:
    """Crea el escenario completo (4.5 del plan de T-25).

    ``cambios`` sustituye ficheros de ``main`` (``None`` quita uno) y ``marcas``,
    textos del informe. Por defecto la 👁 falla, la versión es la 0.1.0 y hay una
    lección.
    """
    origen, raiz = carpeta / "origen.git", carpeta / "proyecto"
    carpeta.mkdir(parents=True, exist_ok=True)
    git(carpeta, "init", "-q", "--bare", "-b", "main", str(origen))
    git(carpeta, "init", "-q", "-b", "main", str(raiz))
    for clave, valor in (
        ("user.name", "Ana Prueba"),
        ("user.email", "ana@ejemplo.invalid"),
        ("commit.gpgsign", "false"),
    ):
        git(raiz, "config", clave, valor)
    git(raiz, "remote", "add", "origin", str(origen))
    for nombre, texto in {**ficheros_base(), **(cambios or {})}.items():
        if texto is None:
            continue
        (raiz / nombre).parent.mkdir(parents=True, exist_ok=True)
        (raiz / nombre).write_bytes(texto.encode())
    doble = FakeGitHub(REPO, limit=1000)
    escenario = Escenario(raiz, origen, doble, doble.add_repo(METODO))
    escenario.sube("base")
    git(raiz, "switch", "-q", "--no-track", "-c", RAMA)

    del_informe = FakeGitHub(REPO)
    if revisor:
        siembra_revisor(del_informe, revisor)
        if revisor_al_cerrar:
            siembra_revisor(doble, revisor)
    informe = build_report(
        raiz, 1, client=GitHub(del_informe, read_only=True), runner=_Maquina(roja)
    )
    assert informe.ok, informe.errors
    write_report(raiz, informe)
    if marcar:
        marca_como_pedro(escenario, veredictos)
    escenario.marca(marcas or {})
    escenario.sube("informe")

    for nombre in etiquetas:
        doble.add_label(nombre)
        escenario.metodo.add_label(nombre)
    doble.add_check()
    doble.heads = escenario.cabeza
    doble.on_merge = escenario._squash  # pyright: ignore[reportPrivateUsage]
    escenario.pr = doble.add_pull(RAMA, title="chore: cierre del hito 1")["number"]
    return escenario


def marca_como_pedro(escenario: Escenario, veredictos: Mapping[str, str]) -> None:
    """Marca el informe como Pedro.

    Los veredictos que se le dan, la versión 0.1.0, la 👁 en ``[!]`` y una lección.
    """
    ruta = escenario.raiz / INFORME
    texto = ruta.read_text("utf-8")
    for ident, veredicto in veredictos.items():
        antes, despues = texto.split(f"### {ident}\n")
        despues = despues.replace("Veredicto: pendiente", f"Veredicto: {veredicto}", 1)
        texto = f"{antes}### {ident}\n{despues}"
    ruta.write_text(texto, encoding="utf-8")
    escenario.marca(
        {
            "\nVersión: pendiente\n": "\nVersión: 0.1.0\n",
            f"- [ ] {OJO}": f"- [!] {OJO}\n  fallo: no carga",
            SIN_LECCIONES: f"{LESSONS_HELP}\n\n- {LECCION}\n",
        }
    )
