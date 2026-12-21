"""Ayudas de los tests de ``menairos sincronizar`` (T-23).

- ``git``: una orden de git de verdad, que tiene que salir bien.
- ``SistemaGit``: la máquina para ``synchronize``. Ejecuta ``git`` de verdad, en las
  carpetas temporales del test, y anota lo demás (``uv sync``) sin lanzarlo.
- ``crear``: un repo con su origen, la rama de una tarea y un PR fusionado «por squash»
  (la rama nunca llega a ser ascendiente de ``main``), con el GitHub del doble en el
  estado en que lo dejaría ``spec publicar`` y la fusión.
"""

import os
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from doble_github import FakeGitHub

from menairos.environment.core import RealSystem, Result
from menairos.schemas import apply_defaults, load_document
from menairos.task_issues import render

EJEMPLO = Path(__file__).resolve().parent / "data" / "spec_publicar" / "ejemplo"
REPO = "pdromer0/menairos-prueba"
TAREAS = "docs/specs/hito-0.tareas.yaml"
RAMA = "feat/h0-datos"
_IDENTIDAD = {
    "GIT_AUTHOR_NAME": "Ana Prueba",
    "GIT_AUTHOR_EMAIL": "ana@ejemplo.invalid",
    "GIT_COMMITTER_NAME": "Ana Prueba",
    "GIT_COMMITTER_EMAIL": "ana@ejemplo.invalid",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "LC_ALL": "C",
}


def git(carpeta: Path, *args: str) -> str:
    """Una orden de git de verdad en ``carpeta``; da su salida sin el último salto."""
    hecho = subprocess.run(
        ["git", *args],
        cwd=carpeta,
        env={**os.environ, **_IDENTIDAD},
        capture_output=True,
        text=True,
        check=False,
    )
    assert hecho.returncode == 0, f"git {' '.join(args)}: {hecho.stderr}"
    return hecho.stdout.strip()


def git_ok(carpeta: Path, *args: str) -> bool:
    """Si una orden de git sale con 0 (la que no, no hace fallar el test)."""
    return (
        subprocess.run(
            ["git", *args],
            cwd=carpeta,
            env={**os.environ, **_IDENTIDAD},
            capture_output=True,
            check=False,
        ).returncode
        == 0
    )


class SistemaGit:
    """``System`` con git de verdad; las demás órdenes se anotan en ``otras``."""

    def __init__(self, uv: int = 0) -> None:
        self._real = RealSystem()
        self.uv = uv
        self.git: list[list[str]] = []
        self.otras: list[list[str]] = []

    def which(self, program: str) -> str | None:
        return self._real.which(program)

    def run(
        self,
        argv: Sequence[str],
        cwd: Path | None = None,
        timeout: float = 120,
        env: Mapping[str, str] | None = None,
    ) -> Result:
        if argv[0] == "git":
            self.git.append(list(argv))
            return self._real.run(argv, cwd, timeout, env)
        self.otras.append(list(argv))
        return Result(self.uv, "", "uv: fallo de mentira" if self.uv else "")

    def resolve(self, path: Path) -> Path:
        return self._real.resolve(path)

    def home(self) -> Path:
        return self._real.home()

    def wsl(self) -> bool:
        return self._real.wsl()

    def getenv(self, name: str) -> str | None:
        return None

    def subcomandos(self) -> list[str]:
        """El subcomando de cada git lanzado, en orden."""
        return [
            next(a for a in orden[1:] if not a.startswith("--no-optional"))
            for orden in self.git
        ]

    def escritura_en_git(self) -> list[list[str]]:
        """Las órdenes que cambian algo (rama, cambio de rama, pull, fetch)."""
        cambian = {"switch", "pull", "fetch"}
        return [
            orden
            for orden, sub in zip(self.git, self.subcomandos(), strict=True)
            if sub in cambian or (sub == "branch" and "-D" in orden)
        ]


@dataclass
class Escenario:
    """Un repo, su origen, la rama de T-01 y su PR fusionado."""

    raiz: Path
    origen: Path
    rama: str
    tip: str
    pr: int
    issue: int
    doble: FakeGitHub
    sistema: SistemaGit

    def ramas(self) -> list[str]:
        return git(self.raiz, "branch", "--format=%(refname:short)").splitlines()

    def actual(self) -> str:
        return git(self.raiz, "branch", "--show-current")

    def escrituras(self) -> list[tuple[str, str]]:
        """Lo que se escribió en GitHub: método y ruta."""
        return [(c.method, c.path) for c in self.doble.calls if c.method != "GET"]

    def etiquetas(self, numero: int | None = None) -> list[str]:
        issue = self.doble.issues[numero or self.issue]
        return [etiqueta["name"] for etiqueta in issue["labels"]]


def publica(doble: FakeGitHub, raiz: Path, tid: str, **datos: Any) -> int:
    """Añade el issue de la tarea como lo dejaría spec publicar; da su número."""
    documento = apply_defaults("tareas", load_document(raiz / TAREAS))
    [tarea] = [t for t in documento["tareas"] if t["id"] == tid]
    issue = render(tarea, milestone=0, repo=REPO, tasks_file=TAREAS)
    campos: dict[str, Any] = {
        "title": issue.title,
        "body": issue.body,
        "labels": ["tipo:tarea"],
        **datos,
    }
    return doble.add_issue(**campos)["number"]


def crear(
    tmp_path: Path,
    doble: FakeGitHub,
    *,
    cambia: Sequence[str] = ("datos.txt",),
    cuerpo: str = "Closes #1\n",
    rama: str = RAMA,
    pr_adelantado: bool = False,
    estado_pr: str = "fusionado",
    uv: int = 0,
    plantillas: Sequence[str] = ("base", "python-uv"),
) -> Escenario:
    """El escenario: el repo en la rama de la tarea, con el PR #5 fusionado.

    ``cambia`` son los ficheros que toca la rama (y, por tanto, el squash).
    ``pr_adelantado``: el PR tiene un commit más que la rama local, que solo está
    en el origen (``refs/pull/5/head``). ``estado_pr``: ``fusionado``, ``abierto``
    o ``cerrado`` (sin fusionar).
    """
    raiz = tmp_path / "clon"
    shutil.copytree(EJEMPLO, raiz)
    manifiesto = raiz / "menairos.toml"
    listadas = ", ".join(f'"{nombre}"' for nombre in plantillas)
    manifiesto.write_text(
        manifiesto.read_text(encoding="utf-8").replace(
            '["base", "python-uv"]', f"[{listadas}]"
        ),
        encoding="utf-8",
    )
    for nombre in ("pyproject.toml", "uv.lock"):
        (raiz / nombre).write_text(f"{nombre} v1\n", encoding="utf-8")
    git(raiz, "init", "-q", "-b", "main")
    git(raiz, "add", "-A")
    git(raiz, "commit", "-q", "-m", "base")
    origen = tmp_path / "origen.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origen))
    git(raiz, "remote", "add", "origin", str(origen))
    git(raiz, "push", "-q", "origin", "main")

    doble.repo = REPO
    for nombre in ("tipo:tarea", "en-curso"):
        doble.add_label(nombre)
    issue = publica(doble, raiz, "T-01", labels=["tipo:tarea", "en-curso"])
    for tid in ("T-02", "T-03", "T-04"):
        publica(doble, raiz, tid)
    numero = len(doble.issues) + 1

    git(raiz, "switch", "-q", "--no-track", "-c", rama)
    for nombre in cambia:
        (raiz / nombre).write_text(f"{nombre} v2\n", encoding="utf-8")
    git(raiz, "add", "-A")
    git(raiz, "commit", "-q", "-m", "feat: la tarea")
    tip = git(raiz, "rev-parse", "HEAD")
    head = tip
    git(raiz, "push", "-q", "origin", f"{tip}:refs/pull/{numero}/head")
    if pr_adelantado:
        otro = tmp_path / "otro"
        git(tmp_path, "clone", "-q", str(origen), str(otro))
        git(otro, "fetch", "-q", "origin", f"refs/pull/{numero}/head")
        git(otro, "switch", "-q", "--detach", "FETCH_HEAD")
        (otro / "extra.txt").write_text("extra\n", encoding="utf-8")
        git(otro, "add", "-A")
        git(otro, "commit", "-q", "-m", "fix: un commit más en el PR")
        head = git(otro, "rev-parse", "HEAD")
        git(otro, "push", "-q", "origin", f"HEAD:refs/pull/{numero}/head")

    # La fusión por squash: main avanza con un commit nuevo, no con los de la rama.
    git(raiz, "switch", "-q", "main")
    git(raiz, "merge", "-q", "--squash", rama)
    git(raiz, "commit", "-q", "-m", f"feat: la tarea (#{numero})")
    git(raiz, "push", "-q", "origin", "main")
    git(raiz, "reset", "-q", "--hard", "HEAD~1")
    git(raiz, "switch", "-q", rama)

    pull = doble.add_pull(
        rama,
        cuerpo,
        merged=estado_pr == "fusionado",
        state="closed" if estado_pr == "cerrado" else "open",
        head_sha=head,
    )
    assert pull["number"] == numero
    return Escenario(raiz, origen, rama, tip, numero, issue, doble, SistemaGit(uv))
