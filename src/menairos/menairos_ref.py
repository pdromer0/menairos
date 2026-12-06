"""The commit of Menairos that a project's thin workflows call (hito-1.md 1.7, T-07).

``menairos entorno`` writes the thin workflows with the commit of the tag
``v<version>`` of ``menairos.toml``, resolved by the API; with a prerelease
(``3.1.0-dev``), with the commit of ``--ref`` or of the head of ``main``. The
reusable workflows check their ``job.workflow_sha`` against the same tag
(``menairos sesion version``). Everything here only reads, and every commit the
API gives is checked to be a full SHA.
"""

import base64
import binascii
import re
from typing import Any
from urllib.parse import quote

from menairos import stacks
from menairos.github import GitHub, GitHubError

SHA = re.compile(r"[0-9a-f]{40}")
"""A full commit SHA, as the API and ``job.workflow_sha`` give it."""
REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}")
"""What ``--ref`` accepts: a branch, a tag or a SHA of Menairos."""
MAIN = "main"
WORKFLOWS = ".github/workflows"


class RefError(Exception):
    """GitHub gave something that is not a commit where one was expected."""


def is_prerelease(version: str) -> bool:
    """Whether ``version`` has no tag: any prerelease, like ``3.1.0-dev``."""
    return not stacks.release_ref(version)


def tag_of(version: str) -> str:
    """``v<version>``, the tag of a published version."""
    return f"v{version}"


def ref_problem(ref: str) -> str | None:
    """Why ``ref`` cannot be a ``--ref``, or ``None``."""
    if not REF.fullmatch(ref) or ".." in ref:
        return (
            f"«{ref}» no es una referencia válida: una rama, una etiqueta o un SHA, "
            "con letras, cifras, «.», «_», «/» y «-», sin «..»"
        )
    return None


def _get(client: GitHub, path: str, params: dict[str, str] | None = None) -> Any:
    """The answer of a ``GET``, or ``None`` if GitHub says it does not exist."""
    try:
        return client.get(path, params)
    except GitHubError as error:
        if error.status in (404, 422):  # commits/{ref} gives 422 for an unknown ref
            return None
        raise


def _commit(sha: Any, where: str) -> str:
    if not isinstance(sha, str) or not SHA.fullmatch(sha):
        raise RefError(f"GitHub no dio un SHA de commit para {where}: «{sha}»")
    return sha


def tag_commit(client: GitHub, repo: str, tag: str) -> str | None:
    """The commit of ``tag`` in ``repo``, or ``None`` if the tag does not exist.

    ``git/ref`` (singular) matches the whole name, never a prefix. An annotated
    tag points to its own object, which is peeled once: it has to give a commit.
    """
    found = _get(client, f"repos/{repo}/git/ref/tags/{quote(tag, safe='')}")
    if found is None:
        return None
    target = found.get("object") or {}
    if target.get("type") == "tag":
        tag_object = _get(
            client, f"repos/{repo}/git/tags/{_commit(target.get('sha'), tag)}"
        )
        target = (tag_object or {}).get("object") or {}
    if target.get("type") != "commit":
        raise RefError(f"la etiqueta {tag} de {repo} no apunta a un commit")
    return _commit(target.get("sha"), f"la etiqueta {tag}")


def ref_commit(client: GitHub, repo: str, ref: str) -> str | None:
    """The commit of a branch, tag or SHA of ``repo``, or ``None`` if there is none."""
    found = _get(client, f"repos/{repo}/commits/{quote(ref, safe='')}")
    if found is None:
        return None
    return _commit(found.get("sha"), f"«{ref}»")


def main_commit(client: GitHub, repo: str) -> str:
    """The head of ``main`` of ``repo``."""
    found = _get(client, f"repos/{repo}/git/ref/heads/{MAIN}")
    if found is None:
        raise RefError(f"{repo} no tiene rama {MAIN}")
    return _commit((found.get("object") or {}).get("sha"), f"la cabeza de {MAIN}")


def in_main(client: GitHub, repo: str, sha: str) -> bool:
    """Whether ``sha`` is in the history of ``main`` of ``repo``.

    ``compare/{sha}...main`` is ``ahead`` (``main`` has more) or ``identical``
    then. A commit of a fork, which GitHub also serves by the name of ``repo``,
    is not (P11 of T-07).
    """
    found = _get(client, f"repos/{repo}/compare/{sha}...{MAIN}")
    return found is not None and found.get("status") in ("ahead", "identical")


def workflows_at(client: GitHub, repo: str, sha: str) -> set[str]:
    """The names of the files in ``.github/workflows`` of ``repo`` at ``sha``."""
    found = _get(client, f"repos/{repo}/contents/{WORKFLOWS}", {"ref": sha})
    if not isinstance(found, list):
        return set()
    return {
        str(item.get("name"))
        for item in found  # pyright: ignore[reportUnknownVariableType]
        if isinstance(item, dict) and item.get("type") == "file"  # pyright: ignore[reportUnknownMemberType]
    }


def read_file(client: GitHub, repo: str, path: str, ref: str) -> bytes | None:
    """The bytes of ``path`` in ``repo`` at ``ref``, or ``None`` if it is not there."""
    found = _get(client, f"repos/{repo}/contents/{quote(path)}", {"ref": ref})
    if not isinstance(found, dict) or found.get("type") != "file":  # pyright: ignore[reportUnknownMemberType]
        return None
    try:
        return base64.b64decode(str(found.get("content", "")), validate=False)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    except binascii.Error, ValueError:
        raise RefError(f"GitHub dio {path} en un formato que no se lee") from None
