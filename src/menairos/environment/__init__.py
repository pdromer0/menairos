"""``menairos entorno``: its four layers (hito-0.md 3.4).

Every step checks, acts if it has to and checks again; running the order again
changes nothing once everything is in place. With ``check_only`` nothing is
written: what the order would do is ``manual``, with the order that does it.

Without a layer, the four run in order. The repo layer needs the local one
green; github and nube need the repo one (nube does not need github), but with
``check_only`` these two always run, because they only read. Creating the
repository on GitHub and the first push cannot be undone, so they need the
github layer to be named.

* :mod:`menairos.environment.core`: steps, report and the machine.
* :mod:`menairos.environment.local`: tools, versions, path and ``.wslconfig``.
* :mod:`menairos.environment.repo`: templates, ``uv sync``, pre-commit and the
  first commit.
* :mod:`menairos.environment.github_layer`: the repository on GitHub, with its
  settings in ``github_settings`` and its ruleset in ``github_ruleset``.
* :mod:`menairos.environment.cloud`: the script of the cloud environments.
"""

import os
from collections.abc import Callable, Sequence
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any

from menairos import stacks
from menairos.environment import core
from menairos.environment.cloud import cloud_layer
from menairos.environment.core import Layer, Report, Step, System, UsageError
from menairos.environment.deliberate import deliberate_layer
from menairos.environment.github_layer import github_layer
from menairos.environment.local import local_layer
from menairos.environment.repo import repo_layer
from menairos.environment.worktree import GUARD
from menairos.github import GitHub
from menairos.schemas import apply_defaults, load_document, validate

__all__ = [
    "CHECKS",
    "LAYERS",
    "Report",
    "Step",
    "UsageError",
    "read_config",
    "run_checks",
    "run_environment",
]

CONFIG_FILE = "menairos.toml"
LAYERS = ("local", "repo", "github", "nube")
CHECKS = "comprobaciones"
"""``menairos entorno comprobaciones``: it is not a layer, and the four never run it."""


def run_environment(
    root: Path,
    layer: str | None = None,
    *,
    check_only: bool = False,
    system: System | None = None,
    roots: Sequence[Traversable] = (stacks.PACKAGE_ROOT,),
    notify: Callable[[str], None] | None = None,
) -> Report:
    """Run ``layer`` (the four, in order, if ``None``) on the project at ``root``.

    ``notify`` is told before a long action (``uv sync``, the first commit, a
    push). Raises :class:`UsageError` if there is no project to work on.
    """
    if layer is not None and layer not in LAYERS:
        raise UsageError(
            f"la capa «{layer}» no existe; las que hay: {', '.join(LAYERS)}"
        )
    config = read_config(root)
    machine = system if system is not None else core.default_system()
    run: dict[str, Callable[[], Layer]] = {
        "local": lambda: local_layer(root, config, machine, roots),
        "repo": lambda: repo_layer(root, config, machine, check_only, roots, notify),
        "github": lambda: github_layer(
            root, config, machine, check_only, layer == "github", roots, notify
        ),
        "nube": lambda: cloud_layer(root, config, machine, check_only, roots),
    }
    if layer is not None:
        return Report(machine.resolve(root), check_only, [run[layer]()])
    done: dict[str, Layer] = {}
    for name in LAYERS:
        needed = NEEDS.get(name)
        always = check_only and name in READ_ONLY_WHEN_CHECKING
        if needed is None or done[needed].green or always:
            done[name] = run[name]()
        else:
            detail = f"no se ejecutó: antes tiene que quedar en verde la capa {needed}"
            done[name] = Layer(name, [Step(name, name, "manual", detail)])
    return Report(machine.resolve(root), check_only, list(done.values()))


def run_checks(
    root: Path,
    *,
    system: System | None = None,
    roots: Sequence[Traversable] = (stacks.PACKAGE_ROOT,),
    notify: Callable[[str], None] | None = None,
    client: GitHub | None = None,
    parent: Path | None = None,
) -> Report:
    """Provoke the deliberate checks of the manifests (hito-0.md 3.6).

    The project is never written: the local ones run in a temporary worktree.
    Raises :class:`UsageError` without a valid ``menairos.toml``, or if it is
    already running (a child of its own N3 would start it again).
    """
    if os.environ.get(GUARD):
        raise UsageError(
            "las comprobaciones ya se están ejecutando (la N3 de la copia temporal "
            "no las vuelve a lanzar)"
        )
    config = read_config(root)
    machine = system if system is not None else core.default_system()
    stack = stacks.resolve(apply_defaults("menairos", config), roots)
    where = machine.resolve(root)
    layer = deliberate_layer(
        where,
        config["proyecto"]["repo"],
        stack,
        machine,
        notify or (lambda _: None),
        client,
        parent,
    )
    return Report(where, True, [layer])


NEEDS = {"repo": "local", "github": "repo", "nube": "repo"}
"""Without a layer, the one that has to be green before each one."""
READ_ONLY_WHEN_CHECKING = frozenset({"github", "nube"})
"""With ``check_only``, the ones that run whatever the others say."""


def read_config(root: Path) -> dict[str, Any]:
    """``menairos.toml`` as read; a missing or invalid one is a :class:`UsageError`."""
    if not root.is_dir():
        raise UsageError(f"la raíz «{root}» no es una carpeta")
    path = root / CONFIG_FILE
    if not path.is_file():
        raise UsageError(
            f"no hay {CONFIG_FILE} en «{root}»: lo crea /crear-spec, que es donde se "
            "decide el stack"
        )
    try:
        config = load_document(path)
    except Exception as error:  # TOML syntax or encoding: its message says which
        raise UsageError(f"{CONFIG_FILE} no se puede leer: {error}") from None
    issues = validate("menairos", config)
    if issues:
        listed = "; ".join(f"{i.path or 'la raíz'}: {i.message}" for i in issues)
        raise UsageError(
            f"{CONFIG_FILE} no es válido ({listed}); «menairos spec validar» lo detalla"
        )
    return config
