"""The nube layer of ``menairos entorno`` (hito-0.md 3.4).

It checks ``scripts/entorno-nube.sh``, which is part of the composition
(:func:`menairos.stacks.cloud_script`), and writes it if it is missing, but
never over another one. Pasting it in the cloud has no API: those steps are
``manual`` and not verifiable, with the instructions and what to look at.
"""

from collections.abc import Mapping, Sequence
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any

from menairos import stacks
from menairos.environment.core import GREEN, Layer, Step, System, maker, write
from menairos.environment.repo import add_exec_bit, placement_problem, write_new

LAYER = "nube"
RERUN = "menairos entorno nube"
PYTHON_HOST = "releases.astral.sh"
"""Where uv downloads Python 3.14 from; neither cloud allows it by default."""
CLAUDE_APP = "App de Claude"
"""The name of the manual step that gives the Claude app access to the repo."""
CLAUDE_APP_URL = "https://github.com/apps/claude"
"""The Claude app for GitHub: without access to the repo, a cloud session gets a 403."""


def cloud_layer(
    root: Path,
    config: Mapping[str, Any],
    system: System,
    check_only: bool = False,
    roots: Sequence[Traversable] = (stacks.PACKAGE_ROOT,),
) -> Layer:
    """The nube layer: the script, and how to paste it in each cloud."""
    layer = Layer(LAYER, [script_step(system.resolve(root), config, check_only, roots)])
    if layer.steps[0].state in GREEN:
        repo = str(config["proyecto"]["repo"])
        layer.steps += [claude_app_step(repo), claude_step(), codex_step()]
    else:
        layer.not_run = [CLAUDE_APP, "Claude Code", "Codex"]
    return layer


def script_step(
    root: Path,
    config: Mapping[str, Any],
    check_only: bool,
    roots: Sequence[Traversable] = (stacks.PACKAGE_ROOT,),
) -> Step:
    """The script is there and is the one of this ``menairos.toml``."""
    make = maker(LAYER, "script")
    path = stacks.CLOUD_FILE
    try:
        wanted = stacks.compose(config, roots)[path]
    except stacks.StackError as error:
        return make("error", "no se puede componer: " + "; ".join(error.problems))
    try:
        problem = placement_problem(root, path, wanted)
        if problem is None:
            return make("ok", path)
        if problem not in ("falta", "bit"):
            return make(
                "manual",
                f"{path}: {problem}, y menairos no lo sobrescribe: si no tiene "
                "cambios tuyos (por ejemplo, es de otra versión), bórralo y repite "
                "la orden",
                RERUN,
            )
        if check_only:
            missing = "falta" if problem == "falta" else "no tiene el bit de ejecución"
            return make("manual", f"{path}: {missing}", RERUN)
        if problem == "falta":
            failed = write(check_only, lambda: write_new(root, path, wanted))
            if failed is not None:
                return make("error", f"{path}: {failed}")
        write(check_only, lambda: add_exec_bit(root / path))
        left = placement_problem(root, path, wanted)
    except OSError as error:
        return make("error", f"{path}: {error.strerror}")
    if left is not None:
        return make("error", f"{path}: tras escribirlo, {left}")
    step = make("hecho", path)
    step.warnings.append(f"{path} aún no está en un commit")
    return step


def claude_app_step(repo: str) -> Step:
    """The Claude app needs access to the repo, or a cloud session cannot write to it.

    Found in T-24: a session on claude.ai/code gets a 403 on ``git push`` and on the
    labels when the app has no access. The API of the user's session cannot read the
    installations of an App, so it is not verifiable.
    """
    return maker(LAYER, CLAUDE_APP)(
        "manual",
        f"da acceso a {repo} a la app de Claude para GitHub: sin él, una sesión en la "
        "nube da 403 al hacer push y al poner etiquetas (la API no deja verlo con tu "
        "sesión)",
        lists={
            "pasos": [
                f"abre {CLAUDE_APP_URL} e instala la app, o configura su instalación, "
                f"en la cuenta de {repo.split('/')[0]}",
                f"en el acceso a repositorios, da acceso a {repo} (o a todos) y guarda",
                "los nombres exactos de los botones de GitHub no están verificados: "
                "si no coinciden, vale lo que ofrezca la página",
            ],
            "que_mirar": [
                "https://github.com/settings/installations: «Claude» está instalada "
                f"y con acceso a {repo}",
                "en una sesión nueva de la nube, poner la etiqueta «en-curso» a un "
                "issue no da 403",
            ],
        },
        verifiable=False,
    )


def claude_step() -> Step:
    """How to paste the script in a Claude Code cloud environment."""
    milliseconds = stacks.CLOUD_TIMEOUT_MS
    return maker(LAYER, "Claude Code")(
        "manual",
        "pega el script en el entorno de la nube (la API no deja verlo)",
        lists={
            "pasos": [
                "en https://claude.ai/code, abre el selector de entorno y crea o "
                "edita el del proyecto",
                f"en «Setup script», pega {stacks.CLOUD_FILE} y añade tú una línea "
                "justo después de la primera (#!/usr/bin/env bash): «export "
                "MENAIROS_NUBE=claude». El script no la trae, porque la plataforma la "
                "dices tú, y sin ella no hace nada",
                "en «Network access», elige «Custom», deja marcada la lista por "
                f"defecto y añade {PYTHON_HOST} a «Allowed domains»",
                "guarda y abre una sesión nueva",
            ],
            "que_mirar": [
                "«claude plugin list» muestra «menairos@menairos» habilitado, y "
                "«menairos --version» y «gh --version» responden",
                f"«echo $BASH_DEFAULT_TIMEOUT_MS» da {milliseconds}; si no, añade "
                f"BASH_DEFAULT_TIMEOUT_MS={milliseconds} y "
                f"BASH_MAX_TIMEOUT_MS={milliseconds} en «Environment variables»",
                "«scripts/n3.sh» termina",
            ],
        },
        verifiable=False,
    )


def codex_step() -> Step:
    """How to paste the script in a Codex cloud environment."""
    return maker(LAYER, "Codex")(
        "manual",
        "si usas Codex en la nube, pega el script en su entorno (la API no deja verlo)",
        lists={
            "pasos": [
                "en Settings > Codex Cloud > Environments, crea o edita el del "
                "proyecto",
                f"en «Install script» («Setup script» en Legacy), pega "
                f"{stacks.CLOUD_FILE} y añade tú una línea justo después de la "
                "primera: «export MENAIROS_NUBE=codex» (el script no la trae, y sin "
                "ella no hace nada)",
                "permite los gestores de paquetes y añade "
                f"{PYTHON_HOST} a «Additional allowed domains» (en Legacy, revisa "
                "también el acceso a internet del agente)",
                "guarda, publica el entorno y abre una tarea nueva",
            ],
            "que_mirar": [
                "«menairos --version» responde",
                "«scripts/n3.sh» termina: el script no amplía el tiempo máximo de "
                "los comandos en Codex",
            ],
        },
        verifiable=False,
    )
