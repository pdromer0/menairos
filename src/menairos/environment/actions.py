"""The actions layer of ``menairos entorno``: the thin workflows (hito-1.md 1.7, T-07).

Each thin workflow calls the reusable workflows of Menairos pinned by one
commit: the one of the tag ``v<version>`` of ``menairos.toml``, resolved by the
API. A version with no tag (a prerelease, ``3.1.0-dev``) takes the commit of
``--ref`` or, without it, the head of ``main``, with a warning.
:data:`THIN_WORKFLOWS` is the common mechanism: each workflow task adds its own
entry and template.

A thin workflow that exists is always checked, whatever the mode of the
project: a manual project can send single tasks to the automatic mode, and a
thin workflow with a wrong commit is the risk T-07 closes. The mode only
decides a missing one (T-07-D19): with the automatic mode in Actions
(``modo.defecto`` and ``entornos.automatico``) it is written; otherwise the
step is ``ok`` with «no aplica», and nothing is read from GitHub.

A file is written if it is missing and regenerated if it carries the mark of
the generator; one without the mark that differs is a conflict, never touched.
With ``--comprobar`` nothing is written. A prerelease without ``--ref`` keeps
the commit the file already has (T-07-D18): only ``--ref`` moves it, and a
missing file takes the head of ``main``. A kept commit is never combined with
a template that changed (T-07-D20): that asks for ``--ref``. The reusable
workflows have to exist at that commit.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any

from menairos import __version__, menairos_ref, stacks
from menairos.environment import actions_policy
from menairos.environment.core import (
    GREEN,
    Layer,
    Step,
    System,
    automatic_in_actions,
    maker,
    write,
)
from menairos.environment.repo import CHANGED, placement_problem, replace, write_new
from menairos.github import GitHub, GitHubError
from menairos.schemas import apply_defaults

LAYER = "actions"
RERUN = "menairos entorno actions"
MENAIROS = stacks.MARKETPLACE_REPO
MARK = "# Lo genera «menairos entorno»"
"""The first line of a generated thin workflow: the generator may regenerate it."""
PLACEHOLDER = "@SHA"
CRON = "@CRON"
"""Where the cron of a scheduled thin workflow goes (the repaso, T-13)."""
CRON_MINUTE = 23
"""The minute of the repaso: not the start of the hour, when GitHub delays
scheduled runs the most («Events that trigger workflows», ``schedule``)."""
_CRON_LINE = re.compile(r'^\s*- cron: "([^"]*)"\s*$', re.MULTILINE)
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
KEPT = "el que ya tiene el fichero"
"""Where the commit comes from when a prerelease keeps the one of the file."""
CHOOSE = ". Elige el commit con --ref (main, una rama o un SHA)"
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
    ThinWorkflow(
        "revisar",
        ".github/workflows/revisar.yml",
        "revisar.yml.plantilla",
        ("preparar-revision.yml", "sesion.yml", "publicar.yml"),
    ),
    ThinWorkflow(
        "politica",
        ".github/workflows/politica.yml",
        "politica.yml.plantilla",
        ("calcular-politica.yml",),
    ),
    ThinWorkflow(
        "fusion",
        ".github/workflows/fusion.yml",
        "fusion.yml.plantilla",
        ("fusionar.yml", "sesion.yml", "publicar.yml"),
    ),
    ThinWorkflow(
        "seguimiento",
        ".github/workflows/seguimiento.yml",
        "seguimiento.yml.plantilla",
        ("regenerar-seguimiento.yml",),
    ),
    ThinWorkflow(
        "orquestador",
        ".github/workflows/orquestador.yml",
        "orquestador.yml.plantilla",
        (
            "orquestar.yml",
            "preparar.yml",
            "sesion.yml",
            "publicar.yml",
            "fusionar.yml",
            "sesion.yml",
            "publicar.yml",
            "avisar-orquestador.yml",
        ),
    ),
    ThinWorkflow(
        "repaso",
        ".github/workflows/repaso.yml",
        "repaso.yml.plantilla",
        (
            "repasar.yml",
            "preparar.yml",
            "sesion.yml",
            "publicar.yml",
            "preparar-revision.yml",
            "sesion.yml",
            "publicar.yml",
            "fusionar.yml",
            "sesion.yml",
            "publicar.yml",
            "preparar-cierre.yml",
            "sesion.yml",
            "publicar.yml",
            "avisar-orquestador.yml",
        ),
    ),
    ThinWorkflow(
        "despertar",
        ".github/workflows/despertar.yml",
        "despertar.yml.plantilla",
        (
            "despertar-prs.yml",
            "fusionar.yml",
            "fusionar.yml",
            "sesion.yml",
            "publicar.yml",
        ),
    ),
    ThinWorkflow(
        "cerrar",
        ".github/workflows/cerrar.yml",
        "cerrar.yml.plantilla",
        (
            "preparar-cierre.yml",
            "sesion.yml",
            "publicar.yml",
            "pedir-correccion-cierre.yml",
            "preparar-correccion-cierre.yml",
            "sesion.yml",
            "publicar.yml",
        ),
    ),
)
"""The thin workflows, the last one cerrar (T-18). A reusable called more than
once (``sesion.yml``, ``publicar.yml`` and ``fusionar.yml``) is listed once per
call, in their order. ``despertar`` (#193) goes after the ``seguimiento`` of a
push to the default branch."""


def repaso_cron(config: Mapping[str, Any]) -> tuple[str, str | None]:
    """The cron of the repaso from ``guardarrailes.repaso_horas``, and a warning.

    Every ``h`` hours from midnight UTC at minute :data:`CRON_MINUTE` while ``h``
    is below 24, and once a day from 24 on (cron cannot say «every 30 hours»).
    An ``h`` that does not divide 24 leaves one shorter gap before midnight.
    """
    hours = int(apply_defaults("menairos", config)["guardarrailes"]["repaso_horas"])
    if hours >= 24:
        warning = (
            None
            if hours == 24
            else f"repaso_horas = {hours}: el cron no lo puede decir, y el repaso "
            "corre una vez al día"
        )
        return f"{CRON_MINUTE} 0 * * *", warning
    warning = (
        None
        if 24 % hours == 0
        else f"repaso_horas = {hours} no divide 24: el último hueco del día es más "
        "corto"
    )
    return f"{CRON_MINUTE} */{hours} * * *", warning


class _Stop(Exception):
    """A step ends here, with this state and detail."""

    def __init__(self, state: str, detail: str) -> None:
        super().__init__(detail)
        self.state = state
        self.detail = detail


def render(
    workflow: ThinWorkflow,
    version: str,
    sha: str,
    root: Traversable = TEMPLATES,
    cron: str | None = None,
) -> str:
    """``workflow`` pinned to ``sha``, with the mark of the generator; a
    template with :data:`CRON` takes ``cron`` (the repaso, T-13)."""
    body = (root / workflow.template).read_text(encoding="utf-8")
    if body.count(PLACEHOLDER) != len(workflow.reusables):
        raise ValueError(
            f"{workflow.template}: {PLACEHOLDER} no sale una vez por llamada"
        )
    if CRON in body:
        if cron is None:
            raise ValueError(f"{workflow.template}: lleva un cron y no se le da")
        body = body.replace(CRON, cron)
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
    unused = _unused_reason(config)
    if unused is not None and ref is not None:
        unused += f"; --ref {ref} no se usa"
    steps = {
        workflow.name: maker(LAYER, workflow.name)(
            "ok", f"{workflow.path}: no aplica: {unused}"
        )
        for workflow in thin_workflows
        if unused is not None and not _present(where, workflow.path)
    }
    checked = [f for f in thin_workflows if f.name not in steps]
    if not checked:
        return Layer(LAYER, list(steps.values()))
    policy: Step | None = None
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
        for workflow in checked:
            steps[workflow.name] = maker(LAYER, workflow.name)("manual", detail, order)
    else:
        pins = _Pins(client or GitHub(read_only=check_only), version, ref)
        cron, cron_warning = repaso_cron(config)
        for workflow in checked:
            steps[workflow.name] = thin_workflow_step(
                where, workflow, pins, check_only, rerun, templates, cron
            )
            step = steps[workflow.name]
            # Only on a pin that holds, as the step's own warnings; in green the
            # template was read already, so reading it again cannot fail.
            if (
                cron_warning is not None
                and step.state in GREEN
                and _has_cron(workflow, templates)
            ):
                step.warnings.append(cron_warning)
        # revisar and politica run on pull_request_target: their Actions policy
        # (T-08-D19, T-09).
        needed = [w.path for w in checked if w.path in actions_policy.WORKFLOWS]
        if needed:
            policy = actions_policy.policy_step(where, config, pins.client, needed)
    ordered = [steps[workflow.name] for workflow in thin_workflows]
    return Layer(LAYER, ordered if policy is None else [*ordered, policy])


def _unused_reason(config: Mapping[str, Any]) -> str | None:
    """Why the project does not use the automatic mode in Actions, if it does not.

    The condition is :func:`~menairos.environment.core.automatic_in_actions`.
    """
    settings = apply_defaults("menairos", config)
    if automatic_in_actions(settings):
        return None
    mode = settings["modo"]["defecto"]
    where = settings["entornos"]["automatico"]
    change = [
        f'{key} = "{value}"'
        for key, value, now in (
            ("modo.defecto", "automatico", mode),
            ("entornos.automatico", "actions", where),
        )
        if now != value
    ]
    return (
        "falta, y el proyecto no usa el modo automático en Actions "
        f"(modo.defecto = «{mode}», entornos.automatico = «{where}»); si manda "
        f"tareas al automático en Actions, pon {' y '.join(change)} y repite"
    )


def _present(root: Path, path: str) -> bool:
    """Whether something is at ``path`` itself: a file, a link or a folder.

    Only ``lstat``, without reading it: a file that cannot be read counts as
    present, and the step reports it.
    """
    try:
        (root / path).lstat()
    except FileNotFoundError, NotADirectoryError:
        return False
    except OSError:
        return True
    return True


def _has_cron(workflow: ThinWorkflow, templates: Traversable) -> bool:
    return CRON in (templates / workflow.template).read_text(encoding="utf-8")


def thin_workflow_step(
    root: Path,
    workflow: ThinWorkflow,
    pins: _Pins,
    check_only: bool,
    rerun: str = RERUN,
    templates: Traversable = TEMPLATES,
    cron: str | None = None,
) -> Step:
    """One thin workflow: ``ok``, written, regenerated or a conflict."""
    make = maker(LAYER, workflow.name)
    warnings: list[str] = []
    try:
        seen = _existing(root, workflow.path)
        sha, source = _commit_for(pins, seen)
        if pins.dev:
            moved = ": se cambia con --ref" if source == KEPT else ""
            warnings.append(
                f"Menairos {pins.version} no tiene etiqueta: {workflow.path} va "
                f"fijado a {sha} ({source}{moved}), y el reutilizable lo acepta con "
                "un aviso"
            )
            if not pins.on_main(sha):
                warnings.append(
                    f"{sha} no está en la historia de main de {MENAIROS}: comprueba "
                    "que es el commit que quieres (GitHub también sirve con ese "
                    "nombre los commits de un fork)"
                )
        # The orquestador calls sesion.yml and publicar.yml twice: each name once.
        missing = [
            name
            for name in dict.fromkeys(workflow.reusables)
            if name not in pins.has(sha)
        ]
        if missing:
            raise _Stop(
                "manual",
                f"en {sha} ({source}) Menairos no tiene {', '.join(missing)}: esa "
                "versión no trae los workflows reutilizables"
                + (CHOOSE if source == KEPT else ""),
            )
        wanted = render(workflow, pins.version, sha, templates, cron)
        if (
            source == KEPT
            and seen != wanted.encode("utf-8")
            and not _only_cron(workflow, pins.version, sha, templates, seen)
        ):
            raise _Stop(
                "manual",
                f"no es el que se generaría con el commit que ya tiene ({sha}), y "
                "no se regenera con él: la plantilla de esta CLI puede no casar "
                "con sus reutilizables (T-07-D20)" + CHOOSE,
            )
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


def _only_cron(
    workflow: ThinWorkflow,
    version: str,
    sha: str,
    templates: Traversable,
    seen: bytes | None,
) -> bool:
    """Whether ``seen`` is this template at ``sha`` with another cron: only
    ``repaso_horas`` changed, not the template (T-07-D20 holds; T-13)."""
    if seen is None or not _has_cron(workflow, templates):
        return False
    text = seen.decode("utf-8", errors="replace")
    found = _CRON_LINE.findall(text)
    if len(found) != 1:
        return False
    return render(workflow, version, sha, templates, found[0]) == text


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


def _commit_for(pins: _Pins, seen: bytes | None) -> tuple[str, str]:
    """The commit to compare or write.

    A prerelease without ``--ref`` keeps the one the generated file has, also
    when writing (T-07-D18): ``menairos entorno`` is repeatable and does not
    undo a ``--ref`` chosen on purpose, and comparing with the head of
    ``main`` would turn ``--comprobar`` red at every merge in Menairos.
    """
    if pins.dev and pins.ref is None and seen and _marked(seen):
        found = pinned_commits(seen.decode("utf-8", errors="replace"))
        if len(found) != 1 or not menairos_ref.SHA.fullmatch(next(iter(found))):
            raise _Stop(
                "manual",
                "sus llamadas no van fijadas a un solo commit "
                f"({', '.join(sorted(found))}): elige uno con --ref",
            )
        return next(iter(found)), KEPT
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
