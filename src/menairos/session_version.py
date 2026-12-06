"""``menairos sesion version``: the reusable workflow is the one of the version.

The three reusable workflows (``preparar``, ``sesion`` and ``publicar``) run it
before anything else of the project (hito-1.md 1.7, T-07). Their
``job.workflow_sha`` has to be the commit of the tag ``v<version>`` of the
project's ``menairos.toml``; with a prerelease (``-dev``) any commit is accepted,
with a warning. The code that checks is the one of that commit: this catches a
thin workflow left behind by a change of version, not a malicious commit (the
generator, which resolves by the API, and the review of its PR do that).
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from menairos import menairos_ref
from menairos.github import GitHub
from menairos.schemas import load_text, validate

CONFIG_FILE = "menairos.toml"


class VersionUnreadable(Exception):
    """``menairos.toml`` cannot be read or is not valid."""


@dataclass(frozen=True)
class Verdict:
    """Whether the commit is accepted, and why."""

    accepted: bool
    version: str
    tag: str | None
    sha: str
    tag_sha: str | None
    message: str
    warning: str | None = None

    def as_json(self) -> dict[str, Any]:
        return {
            "aceptada": self.accepted,
            "version": self.version,
            "etiqueta": self.tag,
            "sha": self.sha,
            "sha_etiqueta": self.tag_sha,
            "aviso": self.warning,
            "mensaje": self.message,
        }


def version_from_text(text: str) -> str:
    """The version of a ``menairos.toml``; a :class:`VersionUnreadable` if invalid."""
    try:
        document = load_text(text, ".toml")
    except Exception as error:  # TOML syntax: its message says which
        raise VersionUnreadable(f"{CONFIG_FILE} no se puede leer: {error}") from None
    issues = validate("menairos", document)
    if issues:
        listed = "; ".join(f"{i.path or 'la raíz'}: {i.message}" for i in issues)
        raise VersionUnreadable(f"{CONFIG_FILE} no es válido ({listed})")
    return str(document["menairos"]["version"])


def version_at_root(root: Path) -> str:
    """The version of ``menairos.toml`` in the project at ``root``."""
    path = root / CONFIG_FILE
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise VersionUnreadable(f"no se puede leer {path}: {error}") from None
    return version_from_text(text)


def version_at_commit(client: GitHub, repo: str, commit: str) -> str:
    """The version of ``menairos.toml`` of ``repo`` at ``commit``, read by the API."""
    found = menairos_ref.read_file(client, repo, CONFIG_FILE, commit)
    if found is None:
        raise VersionUnreadable(f"{repo} no tiene {CONFIG_FILE} en {commit}")
    try:
        text = found.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise VersionUnreadable(f"{CONFIG_FILE} no está en UTF-8") from None
    return version_from_text(text)


def verify(client: GitHub, menairos_repo: str, version: str, sha: str) -> Verdict:
    """Compare ``sha`` with the tag of ``version`` in ``menairos_repo``."""
    if menairos_ref.is_prerelease(version):
        warning = (
            f"Menairos {version} es una versión sin etiqueta: se acepta cualquier "
            f"commit, y este workflow es el de {sha}"
        )
        return Verdict(True, version, None, sha, None, warning, warning)
    tag = menairos_ref.tag_of(version)
    tag_sha = menairos_ref.tag_commit(client, menairos_repo, tag)
    if tag_sha is None:
        message = (
            f"la etiqueta {tag} de menairos.toml no existe en {menairos_repo}: este "
            "workflow no puede ser el de esa versión"
        )
        return Verdict(False, version, tag, sha, None, message)
    if tag_sha != sha:
        message = (
            f"job.workflow_sha es {sha} y la etiqueta {tag} de menairos.toml es "
            f"{tag_sha}: regenera los workflows finos con menairos entorno actions"
        )
        return Verdict(False, version, tag, sha, tag_sha, message)
    message = f"job.workflow_sha {sha} es el de la etiqueta {tag}"
    return Verdict(True, version, tag, sha, tag_sha, message)
