"""The third-party plugins step of the repo layer (T-13 of milestone 2).

It is the last step of the layer, and only there when ``menairos.toml`` lists
``plugins_terceros`` or a template recommends some. The list that counts is the
one of ``origin/main`` (P9): see :func:`menairos.third_party.main_config`.

Each plugin is fetched in its commit (a copy in the user's cache that is still
right is not), inspected and judged in each mode of its list. The ones of the
manual and didactic modes that load are copied to the cache, where ``menairos
contexto`` finds them for ``--plugin-dir``; with ``--comprobar`` nothing is
written. A blocked plugin, in any mode, makes the step ``manual``: in Actions
the session would not start, and in local it is not enabled. A recommended
plugin missing from the list is only a warning, with its block: Menairos never
writes ``menairos.toml``.
"""

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from menairos import stacks, third_party
from menairos.environment.core import Step, maker
from menairos.schemas import apply_defaults

NAME = "plugins de terceros"
LAYER = "repo"

type Obtain = Callable[
    [third_party.Plugin],
    tuple[third_party.Files, third_party.Contents] | third_party.Unobtainable,
]


def wanted(config: Mapping[str, Any], stack: Sequence[stacks.Template]) -> bool:
    """Whether the layer has this step: plugins listed or recommended."""
    disk = config.get("plugins_terceros") or ()
    return bool(disk) or any(t.recommended for t in stack)


def plugins_step(
    root_git: Callable[..., Any],
    home: Path,
    check_only: bool,
    config: Mapping[str, Any],
    stack: Sequence[stacks.Template],
    obtain_plugin: Obtain = third_party.obtain,
) -> Step:
    """The step; ``root_git`` runs git in the project and gives a ``Result``."""
    make = maker(LAYER, NAME)
    disk = apply_defaults("menairos", dict(config))

    def git(*args: str) -> tuple[int, str]:
        done = root_git(*args)
        return done.code, done.out

    effective, notes = third_party.main_config(third_party.read_main(git), disk)
    listed = third_party.plugins(effective)
    if not listed and not disk["plugins_terceros"]:
        notes = []  # Nothing listed anywhere: no need to say where it was read.
    recommendations = _recommendations(stack, {p.name for p in listed})
    if not listed:
        step = make("ok", "sin plugins de terceros")
    else:
        cache = third_party.cache_root(home)
        try:
            reports = third_party.prepare_local(
                effective, cache, not check_only, obtain_plugin
            )
        except OSError as error:
            where = error.filename or cache
            step = make("error", f"no se pudo usar «{where}»: {error.strerror}")
            step.warnings.extend([*notes, *recommendations])
            return step
        lines = [describe(r) for r in reports]
        blocked = [r for r in reports if r.blocked]
        if blocked:
            detail = "bloqueados: " + "; ".join(
                f"{r.plugin.name} ({next(iter(r.decisions.values())).reason})"
                for r in blocked
            )
            step = make("manual", detail, lists={"plugins_terceros": lines})
        else:
            written = [r.plugin.name for r in reports if r.written]
            detail = f"{len(reports)} plugins admitidos" + (
                f"; copiados: {', '.join(written)}" if written else ""
            )
            state = "hecho" if written else "ok"
            step = make(state, detail, lists={"plugins_terceros": lines})
    step.warnings.extend(notes)
    step.warnings.extend(recommendations)
    return step


def describe(report: third_party.Report) -> str:
    """One line per plugin: where from, what it brings and each mode."""
    plugin, state = report.plugin, report.state
    head = f"{plugin.name} ({plugin.where})"
    if isinstance(state, third_party.Unobtainable):
        brings = f"sin poder obtener su commit: {state}"
    else:
        parts = [
            f"trae {', '.join(state.code)}" if state.code else "solo conocimiento",
            *(f"no se admite: {r}" for r in state.refused),
            *(f"{r} (corren por Bash, en el sandbox)" for r in state.reported),
        ]
        if state.code and plugin.reviewed == plugin.commit:
            parts.append("con codigo_revisado de este commit")
        elif not state.code and plugin.reviewed is not None:
            parts.append("codigo_revisado sin código que autorizar")
        brings = "; ".join(parts)
    modes = ", ".join(f"{m}: {d.outcome}" for m, d in report.decisions.items())
    return f"{head}: {brings}; {modes}"


def _recommendations(stack: Sequence[stacks.Template], listed: set[str]) -> list[str]:
    found: list[str] = []
    for template in stack:
        for entry in template.recommended:
            if entry["nombre"] in listed:
                continue
            found.append(
                f"la plantilla {template.name} recomienda el plugin "
                f"{entry['nombre']}; para usarlo, añade a menairos.toml:\n"
                + toml_block(entry)
            )
    return found


def toml_block(entry: Mapping[str, Any]) -> str:
    """The ``[[plugins_terceros]]`` block of a recommended plugin."""
    modes = ", ".join(f'"{m}"' for m in entry["modos"])
    return (
        "[[plugins_terceros]]\n"
        f'nombre = "{entry["nombre"]}"\n'
        f'repo = "{entry["repo"]}"\n'
        f'commit = "{entry["commit"]}"\n'
        f'ruta = "{entry["ruta"]}"\n'
        f"modos = [{modes}]"
    )
