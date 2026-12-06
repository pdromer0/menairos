"""The version files of a project that ``menairos cierre --aprobar`` checks.

The tag to create is ``v`` + the version of the report. If the project has files
that say its version (``pyproject.toml`` and ``plugin.json``), they have to say
the same: a tag that differs from them publishes a Release nobody can install.
Only the files that exist are looked at: a project without ``plugin.json`` (the
demo, the pilot) does not fail for that. A file without a version (a dynamic one
in ``pyproject.toml``, a ``plugin.json`` older than the 3.0.0) has nothing to
compare and is skipped; a file that cannot be read stops the closing.

Messages are in Spanish, because they are shown to the user.
"""

import json
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass

PYPROJECT = "pyproject.toml"
PLUGIN_FILES = ("plugin/.claude-plugin/plugin.json", ".claude-plugin/plugin.json")
VERSION_FILES = (PYPROJECT, *PLUGIN_FILES)
"""Where a project can say its version, relative to its root."""


class VersionFileError(Exception):
    """A version file exists but does not say what it says in a way that can be read."""


@dataclass(frozen=True)
class VersionCheck:
    """What the version files say, against the tag."""

    same: tuple[str, ...] = ()
    """The files whose version is the tag's."""
    different: tuple[tuple[str, str], ...] = ()
    """``(file, version)`` of each file that says another version."""
    skipped: tuple[str, ...] = ()
    """The files that exist but have no version to compare."""


def read_version(path: str, raw: bytes) -> str | None:
    """The version a file says, or ``None`` if it has none.

    Raises :class:`VersionFileError` if the file cannot be read or its version is
    not a text.
    """
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise VersionFileError(f"«{path}» no está en UTF-8") from None
    try:
        if path == PYPROJECT:
            data = tomllib.loads(text)
            table = data.get("project")
            holder: object = table if isinstance(table, dict) else {}
        else:
            holder = json.loads(text)
            if not isinstance(holder, dict):
                raise VersionFileError(f"«{path}» no es un objeto JSON")
    except RecursionError:
        raise VersionFileError(f"«{path}» está anidado demasiado hondo") from None
    except ValueError as error:  # also the TOML and JSON decoding errors
        raise VersionFileError(f"«{path}» no se puede leer: {error}") from None
    assert isinstance(holder, dict)
    fields: Mapping[str, object] = holder  # pyright: ignore[reportUnknownVariableType]
    if "version" not in fields:
        return None
    value = fields["version"]
    if not isinstance(value, str):
        raise VersionFileError(f"la versión de «{path}» no es un texto")
    return value


def check_versions(files: Mapping[str, bytes], tag: str) -> VersionCheck:
    """Compare ``tag`` with ``v`` + the version of each file given (path → bytes).

    Raises :class:`VersionFileError` for the first file that cannot be read.
    """
    same: list[str] = []
    different: list[tuple[str, str]] = []
    skipped: list[str] = []
    for path in VERSION_FILES:
        if path not in files:
            continue
        found = read_version(path, files[path])
        if found is None:
            skipped.append(path)
        elif f"v{found}" == tag:
            same.append(path)
        else:
            different.append((path, found))
    return VersionCheck(tuple(same), tuple(different), tuple(skipped))
