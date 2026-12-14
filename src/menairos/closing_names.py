"""The names of a milestone's closing: its branch and its title.

:func:`closing_branch` is the one function that tells the closing branch
(2.ª validación, R-10): the publisher, ``politica``, the merge job, the
orchestrator and ``cierre --aprobar`` use it. It lives here, with no imports,
so that any module can use it; :mod:`menairos.milestone_closing` re-exports it.
"""


def closing_branch(milestone: int) -> str:
    """The branch of the closing pull request."""
    return f"chore/h{milestone}-cierre"


def closing_title(milestone: int) -> str:
    """The title of the closing pull request and of its commits."""
    return f"chore: cierre del hito {milestone}"
