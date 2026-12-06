"""Where a session runs: on the laptop, in a cloud session or in GitHub Actions.

``menairos contexto`` reports it, and the plugin's hooks use it: in Actions they
run nothing of the project and no ``git`` (hito-1.md 1.6, T-06).
"""

from collections.abc import Mapping

CLOUD_VARIABLE = "CLAUDE_CODE_REMOTE"
"""``true`` in the cloud sessions of Claude Code and never ``true`` locally
(code.claude.com/docs/en/cloud-environments, checked in T-19)."""

ACTIONS_VARIABLE = "GITHUB_ACTIONS"
"""``true`` in every step of a GitHub Actions workflow (hito-1.md 1.6)."""

LOCAL = "local"
CLOUD = "nube"
ACTIONS = "actions"


def place(environ: Mapping[str, str]) -> str:
    """``actions``, ``nube`` or ``local``; Actions wins over the cloud variable."""
    if environ.get(ACTIONS_VARIABLE) == "true":
        return ACTIONS
    if environ.get(CLOUD_VARIABLE) == "true":
        return CLOUD
    return LOCAL


def in_actions(environ: Mapping[str, str]) -> bool:
    """Whether this process runs in a GitHub Actions workflow."""
    return place(environ) == ACTIONS
