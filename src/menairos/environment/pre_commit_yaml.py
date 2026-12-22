"""The ``pre-commit-yaml`` step of the repo layer (#192).

``politica`` reads ``.pre-commit-config.yaml`` at the base and at the head of every
pull request with a YAML reader that does not admit aliases (``_NoAliases``: a few
lines of anchors can expand to billions of values). A file with an alias, or that does
not parse, is unreadable, and ``politica`` holds every pull request of the project
(``dependencias-ilegibles``). The step reads the file on disk (the copy of the
project, not the commit ``politica`` reads from git: a fix not yet committed counts)
and tells it; it checks what ``politica`` rejects in YAML itself, the aliases and
the syntax, and nothing of what the reader then does with the document. It never
writes. It only exists in the automatic mode in Actions, the only place where
``politica`` runs. An anchor with no alias reads fine and is not a finding.
"""

from pathlib import Path

import yaml

from menairos.environment.core import Step, maker

LAYER = "repo"
NAME = "pre-commit-yaml"
FILE = ".pre-commit-config.yaml"
ORDER_ALIASES = (
    "escribe la lista entera donde está cada alias (el texto del ancla) y quita el "
    "ancla; después repite menairos entorno --comprobar"
)
ORDER_UNREADABLE = (
    "arregla el fichero hasta que sea YAML válido en UTF-8, sin alias, y repite "
    "menairos entorno --comprobar"
)


def alias_lines(text: str) -> list[tuple[int, str]]:
    """The aliases of a YAML text, each as its line (from 1) and its name.

    An alias is an event of its own: one in a comment or inside a quoted text is not,
    and an anchor alone is not one. Raises :class:`yaml.YAMLError` if the text does
    not parse. Nothing is built from it: an alias is not expanded.
    """
    return [
        (event.start_mark.line + 1, event.anchor)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        for event in yaml.parse(text, Loader=yaml.SafeLoader)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if isinstance(event, yaml.AliasEvent)
    ]


def pre_commit_yaml_step(root: Path) -> Step:
    """Whether ``politica`` can read the ``.pre-commit-config.yaml`` of ``root``."""
    make = maker(LAYER, NAME)
    try:
        text = (root / FILE).read_text(encoding="utf-8")
    except FileNotFoundError:
        return make("ok", f"no hay {FILE}: no hay nada que leer")
    except (OSError, UnicodeDecodeError) as error:
        detail = f"politica no leerá {FILE} y retendrá todos los PR: {error}"
        return make("manual", detail, ORDER_UNREADABLE)
    try:
        found = alias_lines(text)
    except yaml.YAMLError as error:
        detail = (
            f"politica no leerá {FILE} (no es YAML válido) y retendrá todos los PR: "
            f"{next(iter(str(error).splitlines()), '')}"
        )
        return make("manual", detail, ORDER_UNREADABLE)
    if not found:
        return make("ok", f"politica puede leer {FILE}: no tiene alias de YAML")
    shown = [f"{FILE}:{line} «*{name}»" for line, name in found]
    detail = (
        f"{FILE} tiene {len(found)} alias de YAML y politica no los lee: retendrá "
        "todos los PR del proyecto"
    )
    return make("manual", detail, ORDER_ALIASES, lists={"alias_de_yaml": shown})
