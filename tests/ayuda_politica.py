"""Ayudas de los tests de ``politica`` (T-09): el proyecto y su PR.

El proyecto es un repositorio de git de verdad en su rama por defecto, con la
rama del PR solo como commits; el PR, su issue, sus eventos, la actividad de su
rama y sus checks están en el doble de GitHub. Datos sintéticos.
"""

from pathlib import Path
from typing import Any

from ayuda_publicar import CUERPO_ISSUE, RAMA, REPO, TAREAS
from ayuda_stacks import git
from doble_github import APP_BOT, FakeGitHub

from menairos import pr_policy
from menairos.github import GitHub
from menairos.pr_policy import Decision

TOML = f"""[menairos]
version = "3.1.0-dev"

[proyecto]
nombre = "ejemplo"
repo = "{REPO}"

[stack]
plantillas = ["base", "python-uv"]

[modo]
defecto = "automatico"
"""
CUERPO_PR = "## Resumen\n\nAlgo.\n\n## Closes #1\n\n## Métricas\n\n- Plan aprobado: x\n"
PYPROJECT = """[project]
name = "ejemplo"
version = "0.1.0"
dependencies = ["jsonschema>=4"]

[dependency-groups]
dev = ["pytest>=8"]

[build-system]
requires = ["uv_build>=0.9"]
build-backend = "uv_build"
"""
LOCK = """version = 1

[[package]]
name = "ejemplo"
version = "0.1.0"
source = { editable = "." }

[[package]]
name = "jsonschema"
version = "4.20.0"
source = { registry = "https://pypi.org/simple" }

[[package]]
name = "pytest"
version = "8.0.0"
source = { registry = "https://pypi.org/simple" }
"""
PRE_COMMIT = """repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v6.0.0
    hooks:
      - id: trailing-whitespace
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.9.0
    hooks:
      - id: ruff
        language: python
        additional_dependencies: ["foo==1"]
"""
CREADA = "2026-12-05T09:00:00Z"
"""Cuando la App crea la rama del PR."""
OTRA_CUENTA: dict[str, Any] = {"login": "colaboradora", "type": "User", "id": 7}


def hora(minuto: int, segundo: int = 0) -> str:
    """Una hora del 2026-12-05 a las 10, en el formato de GitHub."""
    return f"2026-12-05T10:{minuto:02d}:{segundo:02d}Z"


class Proyecto:
    """El checkout de ``main`` y la rama del PR, con su PR en el doble."""

    def __init__(
        self,
        raiz: Path,
        doble: FakeGitHub,
        *,
        rama: str = RAMA,
        tareas: str = TAREAS,
        toml: str = TOML,
        iniciales: dict[str, str] | None = None,
        enlaces: dict[str, str] | None = None,
    ) -> None:
        self.raiz = raiz
        self.doble = doble
        self.rama = rama
        raiz.mkdir(parents=True)
        git(raiz, "init", "-q", "-b", "main", str(raiz))
        self.escribe("menairos.toml", toml)
        self.escribe("docs/specs/hito-1.tareas.yaml", tareas)
        self.escribe("a.txt", "".join(f"{n}\n" for n in range(1, 13)))
        self.escribe("AGENTS.md", "Reglas.\n")
        self.escribe("pyproject.toml", PYPROJECT)
        self.escribe("uv.lock", LOCK)
        self.escribe(".pre-commit-config.yaml", PRE_COMMIT)
        for nombre, texto in (iniciales or {}).items():
            self.escribe(nombre, texto)
        for nombre, destino in (enlaces or {}).items():  # enlaces que ya están en main
            enlace = raiz / nombre
            enlace.parent.mkdir(parents=True, exist_ok=True)
            enlace.unlink(missing_ok=True)
            enlace.symlink_to(destino)
        self.main = self.commit("chore: inicio")
        git(raiz, "switch", "-q", "-c", rama)
        self.escribe("b.txt", "b\n")
        self.cabeza = self.commit("feat: b")
        git(raiz, "switch", "-q", "main")
        doble.writer = None
        doble.add_issue("T-05 · Publicador", CUERPO_ISSUE)
        self.pr: int = doble.add_pull(
            rama, CUERPO_PR, author=APP_BOT, head_sha=self.cabeza
        )["number"]
        doble.add_activity(rama, "branch_creation", self.cabeza, CREADA)

    # ── git ─────────────────────────────────────────────────────────────

    def escribe(self, nombre: str, texto: str) -> None:
        ruta = self.raiz / nombre
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(texto, encoding="utf-8")

    def commit(self, mensaje: str) -> str:
        git(self.raiz, "add", "-A")
        git(self.raiz, "commit", "-q", "-m", mensaje)
        return git(self.raiz, "rev-parse", "HEAD").strip()

    def cambia(
        self,
        ficheros: dict[str, str | None],
        cuando: str = hora(30),
        ejecutables: tuple[str, ...] = (),
    ) -> str:
        """Un commit propio en la rama del PR (``None`` borra), y su push.

        Los ``ejecutables`` quedan con modo ``100755``.
        """
        git(self.raiz, "switch", "-q", self.rama)
        for nombre, texto in ficheros.items():
            if texto is None:
                git(self.raiz, "rm", "-q", nombre)
            else:
                self.escribe(nombre, texto)
        for nombre in ejecutables:
            (self.raiz / nombre).chmod(0o755)
        return self._sube(self.commit("feat: propio"), cuando)

    def enlaza(self, nombre: str, destino: str, cuando: str = hora(30)) -> str:
        """Un commit propio: ``nombre`` pasa a ser un enlace simbólico a ``destino``."""
        git(self.raiz, "switch", "-q", self.rama)
        ruta = self.raiz / nombre
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.unlink(missing_ok=True)
        ruta.symlink_to(destino)
        return self._sube(self.commit("feat: enlace"), cuando)

    def renombra(self, viejo: str, nuevo: str, cuando: str = hora(30)) -> str:
        git(self.raiz, "switch", "-q", self.rama)
        git(self.raiz, "mv", viejo, nuevo)
        return self._sube(self.commit("refactor: renombra"), cuando)

    def avanza_main(self, nombre: str = "c.txt") -> str:
        git(self.raiz, "switch", "-q", "main")
        self.escribe(nombre, "main\n")
        self.main = self.commit(f"chore: {nombre}")
        return self.main

    def actualiza(self, cuando: str = hora(30)) -> str:
        """El update-branch: un merge de ``main`` en la rama, y su push."""
        git(self.raiz, "switch", "-q", self.rama)
        git(self.raiz, "merge", "-q", "--no-edit", "main")
        return self._sube(git(self.raiz, "rev-parse", "HEAD").strip(), cuando)

    def vacio(self, cuando: str = hora(30)) -> str:
        """Un commit vacío en la rama del PR (el relanzamiento de #193), y su push."""
        git(self.raiz, "switch", "-q", self.rama)
        git(self.raiz, "commit", "-q", "--allow-empty", "-m", "chore: relanza")
        return self._sube(git(self.raiz, "rev-parse", "HEAD").strip(), cuando)

    def _sube(self, sha: str, cuando: str, tipo: str = "push") -> str:
        git(self.raiz, "switch", "-q", "main")
        self.doble.add_activity(self.rama, tipo, sha, cuando, before=self.cabeza)
        self.cabeza = sha
        self.doble.pulls[self.pr]["head"]["sha"] = sha
        return sha

    def fuerza(self, sha: str, cuando: str) -> str:
        """Un push forzado de la rama a ``sha``."""
        git(self.raiz, "branch", "-f", self.rama, sha)
        return self._sube(sha, cuando, "force_push")

    # ── GitHub ──────────────────────────────────────────────────────────

    @property
    def pull(self) -> dict[str, Any]:
        return self.doble.pulls[self.pr]

    def aprueba(self, cuando: str = hora(10), actor: Any = None) -> None:
        """``aprobado-pedro`` puesto (por Pedro, si no se dice otra cuenta)."""
        if actor is None:
            self.doble.add_event(self.pr, "labeled", created_at=cuando)
        else:
            self.doble.add_event(self.pr, "labeled", actor=actor, created_at=cuando)

    def quita(self, cuando: str = hora(20), actor: Any = None) -> None:
        if actor is None:
            self.doble.add_event(self.pr, "unlabeled", created_at=cuando)
        else:
            self.doble.add_event(self.pr, "unlabeled", actor=actor, created_at=cuando)

    def decide(self) -> Decision:
        cliente = GitHub(self.doble, read_only=True)
        return pr_policy.decide(self.raiz, REPO, self.pr, client=cliente)
