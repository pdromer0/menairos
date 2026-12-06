"""The hooks of the plugin, as ``menairos hook <name>`` (hito-0.md 5.5).

Python and no ``jq``: each one reads the event JSON from stdin and answers with
an exit code and a JSON on stdout. They do nothing outside a Menairos project,
and an internal error never blocks (exit 1 is not blocking; only the deliberate
answers of ``stop`` and ``anti-bucle`` stop anything).

In GitHub Actions (``GITHUB_ACTIONS=true``) no hook runs anything of the project
or ``git``: hooks run outside the sandbox, and from Bash the model can write
``scripts/``, ``.git/config`` and ``.gitattributes`` (decision of Pedro, T-06).
There ``stop`` and ``format`` only say so, the anti-loop fingerprints the tree
without git and ``session-start`` leaves git out.

* :mod:`menairos.hooks.session_start`: git state and task, in the context.
* :mod:`menairos.hooks.stop`: ``scripts/n2.sh`` at the end of each turn.
* :mod:`menairos.hooks.format`: formats the file just edited.
* :mod:`menairos.hooks.loop`: the anti-loop (``PreToolUse``, ``PostToolUse`` and
  ``PostToolUseFailure`` of Bash).
"""

from collections.abc import Callable, Mapping
from pathlib import Path

from menairos.hooks.common import Context, Result, parse_event, project_root
from menairos.hooks.format import on_format
from menairos.hooks.loop import on_loop
from menairos.hooks.session_start import on_session_start
from menairos.hooks.stop import on_stop
from menairos.session_place import in_actions

HOOKS: Mapping[str, Callable[[Context], Result]] = {
    "session-start": on_session_start,
    "stop": on_stop,
    "format": on_format,
    "anti-bucle": on_loop,
}
NAMES = tuple(HOOKS)


def run(name: str, raw: str, env: Mapping[str, str]) -> Result:
    """Run hook ``name`` on the event ``raw`` (stdin) with the environment ``env``."""
    data = parse_event(raw)
    root = project_root(data, env)
    if root is None:
        return Result()
    try:
        actions = in_actions(env)
        temp = env.get("RUNNER_TEMP") if actions else None
        context = Context(root, data, actions, Path(temp) if temp else None)
        return HOOKS[name](context)
    except Exception as error:  # a hook must not break the session
        return Result(1, err=f"menairos hook {name}: error interno: {error}\n")
