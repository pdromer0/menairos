"""Ayudas de los tests de ``menairos publicar`` (T-05).

- ``SistemaPublicador``: git de verdad. La URL de GitHub del repo va, con
  ``url.<carpeta>.insteadOf``, a un repo ``--bare`` del test (el ``origin``), y
  ``hooks`` planta hooks en la configuración que ve git (para ver que no corren).
  ``push`` puede contestar como GitHub cuando rechaza un push, o fallar sin
  respuesta.
- ``Escenario``: el ``origin`` con ``main`` y el YAML de tareas del hito 1, un
  clon donde se hacen las ramas, el issue de T-05 en el doble de GitHub (con
  ``en-curso``) y la carpeta del artefacto.
- ``salida``: un ``salida.json`` válido de T-05 para cada papel y resultado.

Los datos son sintéticos.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from ayuda_sincronizar import git
from doble_github import APP_BOT, FakeGitHub

from menairos import app_comments as ac
from menairos import cli
from menairos.environment import core
from menairos.environment.core import RealSystem, Result

REPO = "ejemplo/ejemplo"
URL = f"https://github.com/{REPO}.git"
RAMA = "feat/h1-publicador"
ISSUE = 1
EJECUCION = 123456
TAREAS = f"""hito: 1
titulo: "Ejemplo"
tareas:
  - id: T-04
    titulo: "Otra"
    rama: feat/h1-otra
    depende_de: []
    area: a
    especificacion: ["hito-1.md#a"]
    criterios_aceptacion: ["algo"]
  - id: T-05
    titulo: "Publicador"
    rama: {RAMA}
    depende_de: []
    area: a
    especificacion: ["hito-1.md#a"]
    criterios_aceptacion: ["algo"]
"""
CUERPO_ISSUE = "Tarea **T-05**.\n\n<!-- menairos:tarea=T-05 hito=1 -->\n"
MARCA_SEGUIMIENTO = (
    "<!-- menairos:comentario tipo=seguimiento hito=1 tarea=cierre "
    "papel=seguimiento intento=1 ejecucion=5 huella=5c610ee1a5dcf6a2 -->"
)
CUERPO_SEGUIMIENTO = f"{MARCA_SEGUIMIENTO}\nSeguimiento del hito 1.\n"
PLANTILLA = (
    Path(__file__).parents[1] / ".github" / "pull_request_template.md"
).read_text(encoding="utf-8")
METRICAS: dict[str, Any] = {
    "duracion_ms": 1500000,
    "turnos": 42,
    "modelos": [
        {
            "modelo": "claude-opus-5-5",
            "tokens_entrada": 1200,
            "tokens_salida": 3400,
            "tokens_cache_lectura": 50000,
            "tokens_cache_creacion": 8000,
        }
    ],
}
ESCALADO: dict[str, Any] = {
    "contexto": "La especificación no dice qué hacer.",
    "pregunta": "¿A o B?",
    "opciones": [
        {"texto": "A", "consecuencia": "Una cosa."},
        {"texto": "B", "consecuencia": "Otra."},
    ],
    "recomendacion": "A.",
    "bloquea": ["T-06"],
}


def salida(
    resultado: str = "pr-listo", papel: str = "implementar", **cambios: Any
) -> dict[str, Any]:
    """Un ``salida.json`` válido de T-05 (issue 1, intento 1)."""
    base: dict[str, Any] = {
        "version": 1,
        "tarea": "T-05",
        "issue": ISSUE,
        "papel": papel,
        "intento": 1,
        "resultado": resultado,
        "metricas": METRICAS,
    }
    revision_plan = {"informe": "Plan aprobado sin hallazgos.", "ronda": 1}
    match resultado:
        case "pr-listo":
            base |= {
                "plan": "## 1. Contexto\n\nEl plan.",
                "revision_plan": revision_plan,
                "pr": {
                    "titulo": "feat: publicador (T-05)",
                    "cuerpo": PLANTILLA.replace("## Closes #N", f"## Closes #{ISSUE}"),
                },
            }
        case "escalado":
            base |= {"motivo": "Falta una decisión.", "escalado": ESCALADO}
        case "plan-rechazado":
            base |= {
                "plan": "El plan.",
                "revision_plan": {"informe": "Rechazado dos veces.", "ronda": 2},
                "motivo": "El revisor lo rechazó dos veces.",
            }
        case _:
            base |= {
                "plan": "El plan aprobado.",
                "revision_plan": revision_plan,
                "motivo": "La N3 falló dos veces.",
            }
    return base | cambios


def salida_revision(
    sha: str, veredicto: str = "aprobado", **cambios: Any
) -> dict[str, Any]:
    """Un ``salida.json`` válido de ``revisar`` con ``revisado`` en ``sha``."""
    base: dict[str, Any] = {
        "version": 1,
        "tarea": "T-05",
        "issue": ISSUE,
        "papel": "revisar",
        "intento": 1,
        "resultado": "revisado",
        "revision": {
            "veredicto": veredicto,
            "informe": "El diff cumple los criterios.",
            "decisiones": ["T-05-D19"],
            "sha": sha,
        },
        "metricas": METRICAS,
    }
    return base | cambios


class SistemaPublicador:
    """``System`` con git de verdad y ``origin`` en una carpeta."""

    def __init__(self, origen: Path) -> None:
        self._real = RealSystem()
        self.origen = origen
        self.git: list[list[str]] = []
        self.envs: list[dict[str, str]] = []
        self.hooks: Path | None = None
        self.push: str | None = None
        """``"rechaza"`` contesta como GitHub al rechazar; ``"falla"``, sin
        respuesta; ``"llega"`` sube de verdad y después da el error de
        ``"falla"`` (un push que llegó, #212)."""

    def which(self, program: str) -> str | None:
        return self._real.which(program)

    def run(
        self,
        argv: Sequence[str],
        cwd: Path | None = None,
        timeout: float = 120,
        env: Mapping[str, str] | None = None,
    ) -> Result:
        assert argv[0] == "git", f"el publicador solo lanza git: {argv}"
        self.git.append(list(argv))
        self.envs.append(dict(env or {}))
        if "push" in argv and self.push == "rechaza":
            destino = argv[-1]
            return Result(
                1,
                f"To {URL}\n!\t{destino}\t[remote rejected] (refusing to allow a "
                "GitHub App to create or update workflow without `workflows` "
                "permission)\nDone\n",
                "error: failed to push some refs\n",
            )
        if "push" in argv and self.push == "falla":
            return Result(128, "", "fatal: unable to access: Could not resolve host\n")
        if "push" in argv and self.push == "llega":
            self.push = None
            self.run(argv, cwd, timeout, env)
            self.git.pop()
            self.envs.pop()
            self.push = "llega"
            return Result(128, "", "fatal: the remote end hung up unexpectedly\n")
        claves = [("url." + str(self.origen) + ".insteadOf", URL)]
        if self.hooks is not None:
            claves.append(("core.hooksPath", str(self.hooks)))
        extra = {"GIT_CONFIG_COUNT": str(len(claves))}
        for indice, (clave, valor) in enumerate(claves):
            extra[f"GIT_CONFIG_KEY_{indice}"] = clave
            extra[f"GIT_CONFIG_VALUE_{indice}"] = valor
        return self._real.run(argv, cwd, timeout, {**(env or {}), **extra})

    def resolve(self, path: Path) -> Path:
        return self._real.resolve(path)

    def home(self) -> Path:
        return self._real.home()

    def wsl(self) -> bool:
        return False

    def getenv(self, name: str) -> str | None:
        return None

    def subcomandos(self) -> list[str]:
        """El subcomando de cada git, sin las opciones ``-c``."""
        salida: list[str] = []
        for orden in self.git:
            palabras = orden[1:]
            while palabras[:1] == ["-c"]:
                palabras = palabras[2:]
            salida.append(palabras[0])
        return salida

    def pushes(self) -> list[list[str]]:
        return [
            orden
            for orden, sub in zip(self.git, self.subcomandos(), strict=True)
            if sub == "push"
        ]


@dataclass
class Escenario:
    """El ``origin``, un clon para hacer ramas, el issue y el artefacto."""

    tmp: Path
    origen: Path
    trabajo: Path
    artefacto: Path
    doble: FakeGitHub
    sistema: SistemaPublicador
    main: str = ""
    salidas: list[str] = field(default_factory=list[str])

    def commit(self, desde: str, *ficheros: str, rama: str = RAMA) -> str:
        """Una rama ``rama`` desde ``desde`` con un commit por fichero; su punta."""
        git(self.trabajo, "switch", "-q", "-C", rama, desde)
        for nombre in ficheros:
            (self.trabajo / nombre).parent.mkdir(parents=True, exist_ok=True)
            (self.trabajo / nombre).write_text(f"{nombre}\n", encoding="utf-8")
            git(self.trabajo, "add", nombre)
            git(self.trabajo, "commit", "-q", "-m", f"feat: {nombre}")
        return git(self.trabajo, "rev-parse", "HEAD")

    def sube(self, rama: str, sha: str) -> None:
        """Pone ``rama`` en ``sha`` en el ``origin`` (lo que ya estaba en GitHub)."""
        git(self.trabajo, "push", "-q", "-f", "origin", f"{sha}:refs/heads/{rama}")

    def avanza_main(self) -> str:
        """Un commit más en ``main`` del ``origin``; su punta."""
        sha = self.commit(self.main, "otro-en-main.txt", rama="main-local")
        self.sube("main", sha)
        return sha

    def bundle(self, *refs: str, excluye: str | None = None) -> Path:
        """``rama.bundle`` con esas refs del clon (``RAMA`` si no se dice)."""
        ruta = self.artefacto / "rama.bundle"
        nombres = list(refs or [f"refs/heads/{RAMA}"])
        if excluye:
            nombres.append(f"^{excluye}")
        git(self.trabajo, "bundle", "create", "-q", str(ruta), *nombres)
        return ruta

    def escribe(self, documento: Any) -> Path:
        ruta = self.artefacto / "salida.json"
        texto = (
            documento
            if isinstance(documento, str)
            else json.dumps(documento, ensure_ascii=False)
        )
        ruta.write_text(texto, encoding="utf-8")
        return ruta

    def argv(self, papel: str = "implementar", **cambios: str) -> list[str]:
        opciones = {
            "--repo": REPO,
            "--issue": str(ISSUE),
            "--tarea": "T-05",
            "--papel": papel,
            "--intento": "1",
            "--hito": "1",
            "--main": self.main,
            "--ejecucion": str(EJECUCION),
            "--artefacto": str(self.artefacto),
        } | {f"--{k}": v for k, v in cambios.items()}
        if papel == "revisar" and "revisada" not in cambios:
            opciones["--revisada"] = self.revisada()
        argv = ["publicar", "--json"]
        for clave, valor in opciones.items():
            if valor is not None:
                argv += [clave, valor]
        return argv

    def revisada(self) -> str:
        """La cabeza que sacó el workflow: la de ``salida.json``, o ``main``.

        Lo que haría el workflow, que pasa el mismo ``sha`` a ``completar`` y a
        ``publicar``; sin revisión en el fichero (un ``fallo``), cualquiera vale.
        """
        try:
            documento = json.loads(
                (self.artefacto / "salida.json").read_text(encoding="utf-8")
            )
            sha = documento["revision"]["sha"]
        except OSError, ValueError, KeyError, TypeError:
            return self.main
        return sha if isinstance(sha, str) and len(sha) == 40 else self.main

    def publica(
        self,
        capsys: pytest.CaptureFixture[str],
        papel: str = "implementar",
        **cambios: str,
    ) -> tuple[int, dict[str, Any] | None, str]:
        """``menairos publicar --json``: su código, su JSON y su stderr."""
        codigo = cli.main(self.argv(papel, **cambios))
        salida_cli = capsys.readouterr()
        self.salidas.append(salida_cli.out)
        informe = json.loads(salida_cli.out) if salida_cli.out.strip() else None
        return codigo, informe, salida_cli.err

    def punta(self, rama: str = RAMA) -> str | None:
        """La punta de ``rama`` en el ``origin``, o ``None`` si no existe.

        Con ``--git-dir``: ``claude-code-action`` pone ``safe.bareRepository=explicit``
        en la configuración global de la sesión, y git no entra sin él en un repo
        ``--bare``. Un error de git no es «la rama no existe» (que sale con 1).
        """
        hecho = self.sistema._real.run(  # pyright: ignore[reportPrivateUsage]
            [
                "git",
                f"--git-dir={self.origen}",
                "rev-parse",
                "--verify",
                "--quiet",
                f"refs/heads/{rama}",
            ]
        )
        assert hecho.code in (0, 1), hecho.err
        return hecho.out.strip() or None

    def comentarios(self) -> list[str]:
        return [c["body"] for c in self.doble.comments.get(ISSUE, [])]

    def etiquetas(self) -> list[str]:
        return [e["name"] for e in self.doble.issues[ISSUE]["labels"]]


def sin_metricas(cuerpos: list[str]) -> list[str]:
    """``cuerpos`` sin el comentario de métricas, que tiene que estar y ser uno:
    desde T-15 sale en todos los caminos, también en los de fallo."""
    resto = [
        c
        for c in cuerpos
        if (marca := ac.read_mark(c)) is None or marca.kind != "metricas"
    ]
    assert len(cuerpos) - len(resto) == 1
    return resto


def crea(tmp: Path, monkeypatch: pytest.MonkeyPatch, doble: FakeGitHub) -> Escenario:
    """El escenario de T-05: ``main`` con el YAML, el issue 1 con ``en-curso``."""
    tmp.mkdir(parents=True, exist_ok=True)
    origen = tmp / "origen.git"
    git(tmp, "init", "-q", "--bare", "-b", "main", str(origen))
    trabajo = tmp / "trabajo"
    git(tmp, "init", "-q", "-b", "main", str(trabajo))
    especificacion = trabajo / "docs" / "specs"
    especificacion.mkdir(parents=True)
    (especificacion / "hito-1.tareas.yaml").write_text(TAREAS, encoding="utf-8")
    (trabajo / "README.md").write_text("# Ejemplo\n", encoding="utf-8")
    git(trabajo, "add", ".")
    git(trabajo, "commit", "-q", "-m", "chore: inicio")
    git(trabajo, "remote", "add", "origin", str(origen))
    git(trabajo, "push", "-q", "origin", "main")
    artefacto = tmp / "artefacto"
    artefacto.mkdir()
    sistema = SistemaPublicador(origen)
    monkeypatch.setattr(core, "default_system", lambda: sistema)
    doble.writer = APP_BOT
    for nombre in ("tipo:tarea", "en-curso", "necesita-pedro"):
        doble.add_label(nombre)
    doble.add_issue(
        "T-05 · Publicador", CUERPO_ISSUE, labels=["tipo:tarea", "en-curso"]
    )
    escenario = Escenario(tmp, origen, trabajo, artefacto, doble, sistema)
    escenario.main = git(trabajo, "rev-parse", "HEAD")
    doble.heads = escenario.punta
    return escenario
