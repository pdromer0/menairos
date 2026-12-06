"""The actions layer of ``menairos entorno``: the thin workflows (hito-1.md 1.7, T-07).

Each thin workflow calls the reusable workflows of Menairos pinned by one
commit: the one of the tag ``v<version>`` of ``menairos.toml``, resolved by the
API. A version with no tag (a prerelease, ``3.1.0-dev``) takes the commit of
``--ref`` or, without it, the head of ``main``, with a warning.
:data:`THIN_WORKFLOWS` is the common mechanism: each workflow task adds its own
entry and template.

A file is written if it is missing and regenerated if it carries the mark of
the generator; one without the mark that differs is a conflict, never touched.
With ``--comprobar`` nothing is written: a prerelease without ``--ref``
accepts the commit the file already has, as the reusable workflow does, and
compares the rest. The reusable workflows have to exist at that commit.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any

from menairos import __version__, menairos_ref, stacks
from menairos.environment.core import GREEN, Layer, Step, System, maker, write
from menairos.environment.repo import CHANGED, placement_problem, replace, write_new
from menairos.github import GitHub, GitHubError

LAYER = "actions"
RERUN = "menairos entorno actions"
MENAIROS = stacks.MARKETPLACE_REPO
MARK = "# Lo genera «menairos entorno»"
"""The first line of a generated thin workflow: the generator may regenerate it."""
PLACEHOLDER = "@SHA"
TEMPLATES: Traversable = files("menairos") / "plantillas" / "workflows"
_PEP440 = re.compile(r"([0-9]+\.[0-9]+\.[0-9]+)(\.dev[0-9]+)?")


def _semver(version: str) -> str:
    """``3.1.0.dev0`` as menairos.toml writes it (``3.1.0-dev``).

    The rule of ``spec_new.semver``, which cannot be imported here (it imports
    this package).
    """
    found = _PEP440.fullmatch(version)
    if found is None:
        return version
    return found[1] + ("-dev" if found[2] else "")


CLI_VERSION = _semver(__version__)
"""The version of this CLI, as menairos.toml writes it: its templates are the
ones of that tag."""
_USES = re.compile(r"^\s*uses:\s*\S+@(\S+)", re.MULTILINE)


@dataclass(frozen=True)
class ThinWorkflow:
    """A thin workflow: where it goes, its template and what it calls."""

    name: str
    path: str
    template: str
    reusables: tuple[str, ...]


THIN_WORKFLOWS: tuple[ThinWorkflow, ...] = (
    ThinWorkflow(
        "implementar",
        ".github/workflows/implementar.yml",
        "implementar.yml.plantilla",
        ("preparar.yml", "sesion.yml", "publicar.yml"),
    ),
)
"""The thin workflows; revisar (T-08), the merge (T-10), orquestador (T-11),
repaso (T-13) and cerrar (T-18) add theirs."""


class _Stop(Exception):
    """A step ends here, with this state and detail."""

    def __init__(self, state: str, detail: str) -> None:
        super().__init__(detail)
        self.state = state
        self.detail = detail


def render(
    workflow: ThinWorkflow, version: str, sha: str, root: Traversable = TEMPLATES
) -> str:
    """``workflow`` pinned to ``sha``, with the mark of the generator."""
    body = (root / workflow.template).read_text(encoding="utf-8")
    if body.count(PLACEHOLDER) != len(workflow.reusables):
        raise ValueError(
            f"{workflow.template}: {PLACEHOLDER} no sale una vez por llamada"
        )
    header = (
        f"{MARK} para Menairos {version}, fijado al commit\n"
        f"# {sha}.\n"
        f"# No se edita: cambiar de versión es regenerarlo ({RERUN}).\n\n"
    )
    return header + body.replace(PLACEHOLDER, f"@{sha}")


def pinned_commits(text: str) -> set[str]:
    """The commits the ``uses`` lines of a thin workflow are pinned to."""
    return set(_USES.findall(text))


@dataclass
class _Pins:
    """Resolves the commit once per run, and what each commit has."""

    client: GitHub
    version: str
    ref: str | None
    resolved: tuple[str, str] | None = None
    workflows: dict[str, set[str]] = field(default_factory=dict[str, set[str]])
    in_main: dict[str, bool] = field(default_factory=dict[str, bool])

    @property
    def dev(self) -> bool:
        return menairos_ref.is_prerelease(self.version)

    def resolve(self) -> tuple[str, str]:
        """The commit and where it comes from, or :class:`_Stop`."""
        if self.resolved is None:
            self.resolved = self._resolve()
        return self.resolved

    def _resolve(self) -> tuple[str, str]:
        if not self.dev:
            tag = menairos_ref.tag_of(self.version)
            sha = menairos_ref.tag_commit(self.client, MENAIROS, tag)
            if sha is None:
                raise _Stop("error", f"la etiqueta {tag} no existe en {MENAIROS}")
            return sha, f"la etiqueta {tag}"
        if self.ref is not None:
            sha = menairos_ref.ref_commit(self.client, MENAIROS, self.ref)
            if sha is None:
                raise _Stop("error", f"«{self.ref}» no es un commit de {MENAIROS}")
            return sha, f"--ref {self.ref}"
        return menairos_ref.main_commit(self.client, MENAIROS), "la cabeza de main"

    def has(self, sha: str) -> set[str]:
        if sha not in self.workflows:
            self.workflows[sha] = menairos_ref.workflows_at(self.client, MENAIROS, sha)
        return self.workflows[sha]

    def on_main(self, sha: str) -> bool:
        if sha not in self.in_main:
            self.in_main[sha] = menairos_ref.in_main(self.client, MENAIROS, sha)
        return self.in_main[sha]


def actions_layer(
    root: Path,
    config: Mapping[str, Any],
    system: System,
    check_only: bool = False,
    ref: str | None = None,
    client: GitHub | None = None,
    thin_workflows: tuple[ThinWorkflow, ...] = THIN_WORKFLOWS,
    templates: Traversable = TEMPLATES,
) -> Layer:
    """The actions layer: one step per thin workflow."""
    where = system.resolve(root)
    version = str(config["menairos"]["version"])
    rerun = RERUN + (f" --ref {ref}" if ref is not None else "")
    if not menairos_ref.is_prerelease(version) and version != CLI_VERSION:
        detail = (
            f"menairos.toml pide Menairos {version} y esta CLI es la {CLI_VERSION}: "
            "sus plantillas pueden no casar con los workflows de esa etiqueta. "
            "Instala la CLI de esa versión o cambia la de menairos.toml, y repite"
        )
        order = (
            "uv tool install --reinstall "
            f"git+https://github.com/{MENAIROS}@{menairos_ref.tag_of(version)}"
        )
        return Layer(
            LAYER,
            [maker(LAYER, f.name)("manual", detail, order) for f in thin_workflows],
        )
    pins = _Pins(client or GitHub(read_only=check_only), version, ref)
    steps = [
        thin_workflow_step(where, workflow, pins, check_only, rerun, templates)
        for workflow in thin_workflows
    ]
    return Layer(LAYER, steps)


def thin_workflow_step(
    root: Path,
    workflow: ThinWorkflow,
    pins: _Pins,
    check_only: bool,
    rerun: str = RERUN,
    templates: Traversable = TEMPLATES,
) -> Step:
    """One thin workflow: ``ok``, written, regenerated or a conflict."""
    make = maker(LAYER, workflow.name)
    warnings: list[str] = []
    try:
        seen = _existing(root, workflow.path)
        sha, source = _commit_for(pins, check_only, seen)
        if pins.dev:
            warnings.append(
                f"Menairos {pins.version} no tiene etiqueta: {workflow.path} va "
                f"fijado a {sha} ({source}), y el reutilizable lo acepta con un aviso"
            )
            if not pins.on_main(sha):
                warnings.append(
                    f"{sha} no está en la historia de main de {MENAIROS}: comprueba "
                    "que es el commit que quieres (GitHub también sirve con ese "
                    "nombre los commits de un fork)"
                )
        missing = [name for name in workflow.reusables if name not in pins.has(sha)]
        if missing:
            raise _Stop(
                "manual",
                f"en {sha} ({source}) Menairos no tiene {', '.join(missing)}: esa "
                "versión no trae los workflows reutilizables",
            )
        wanted = render(workflow, pins.version, sha, templates)
        step = _place(root, workflow, wanted, seen, check_only, make, rerun)
    except _Stop as stop:
        step = make(stop.state, f"{workflow.path}: {stop.detail}")
    except (GitHubError, menairos_ref.RefError) as error:
        step = make("error", f"{workflow.path}: no se pudo leer de GitHub: {error}")
    except OSError as error:
        step = make("error", f"{workflow.path}: {error.strerror}")
    if step.state in GREEN:  # only a pin that holds: ok or written
        step.warnings[:0] = warnings
    return step


def _existing(root: Path, path: str) -> bytes | None:
    """The file as it is, ``None`` if missing; anything else is a conflict."""
    problem = placement_problem(root, path, stacks.StackFile("", False))
    if problem == "falta":
        return None
    if problem not in (None, CHANGED):
        raise _Stop("manual", f"{problem}, y menairos no lo toca")
    return (root / path).read_bytes()


def _marked(seen: bytes) -> bool:
    return seen.startswith(MARK.encode("utf-8"))


def _commit_for(pins: _Pins, check_only: bool, seen: bytes | None) -> tuple[str, str]:
    """The commit to compare or write.

    Checking a prerelease without ``--ref``, the one the generated file has
    (P3 of T-07): the reusable workflow accepts any commit, and comparing with
    the head of ``main`` would turn red at every merge in Menairos.
    """
    if pins.dev and pins.ref is None and check_only and seen and _marked(seen):
        found = pinned_commits(seen.decode("utf-8", errors="replace"))
        if len(found) != 1 or not menairos_ref.SHA.fullmatch(next(iter(found))):
            raise _Stop(
                "manual",
                "sus llamadas no van fijadas a un solo commit "
                f"({', '.join(sorted(found))})",
            )
        return next(iter(found)), "el que ya tiene el fichero"
    return pins.resolve()


def _place(
    root: Path,
    workflow: ThinWorkflow,
    wanted: str,
    seen: bytes | None,
    check_only: bool,
    make: Callable[..., Step],
    rerun: str,
) -> Step:
    data = wanted.encode("utf-8")
    if seen == data:
        return make("ok", workflow.path)
    if seen is not None and not _marked(seen):
        raise _Stop(
            "manual",
            "existe sin la marca del generador y no se toca: si es un fino escrito a "
            "mano, bórralo y repite la orden",
        )
    old = pinned_commits(seen.decode("utf-8", errors="replace")) if seen else set()
    if check_only:
        what = "falta" if seen is None else "no es el que se generaría"
        return make("manual", f"{workflow.path}: {what}", rerun)
    file = stacks.StackFile(wanted, False)
    if seen is None:
        failed = write(check_only, lambda: write_new(root, workflow.path, file))
    else:
        failed = write(check_only, lambda: replace(root, workflow.path, file, seen))
    if failed is not None:
        return make("error", f"{workflow.path}: {failed}")
    if (root / workflow.path).read_bytes() != data:
        return make("error", f"{workflow.path}: tras escribirlo, no es el generado")
    detail = workflow.path if seen is None else f"{workflow.path}, regenerado"
    step = make("hecho", detail)
    now = pinned_commits(wanted)
    if old and old != now:
        step.warnings.append(f"de {', '.join(sorted(old))} a {', '.join(sorted(now))}")
    step.warnings.append(f"{workflow.path} aún no está en un commit")
    return step
