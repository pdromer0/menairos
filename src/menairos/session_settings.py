"""The settings of a model session in GitHub Actions (hito-1.md 1.6, T-06).

The reusable workflow passes them with ``--settings`` and starts Claude Code
with ``--setting-sources user``: the project's ``.claude/settings.json`` and
``.claude/settings.local.json`` are not read there, so the project cannot loosen
the barrier (lists such as ``permissions.allow`` merge across scopes, so
``--settings`` alone would not be enough). They stay as they are for the manual
and didactic modes.

The barrier (topic 5 of the preparation, decided by Pedro):

- the sandbox is mandatory, Bash has no network domain and no unsandboxed way
  out, and its environment loses the credentials (``GITHUB_TOKEN`` and
  ``GH_TOKEN`` denied, plus the best-effort scrub);
- ``dontAsk``: only what ``allow`` lists runs; nothing asks and nothing is classified.
  ``allow`` holds the orders of the stack's contract, local ``git``, ``menairos``,
  edits inside the project and ``WebFetch`` to the documentation domains of the
  templates, the project's and ``pypi.org``. Each of those domains also opens the
  network of Bash (T-06-D19). What a template declares in ``[instalacion]`` opens
  nothing: its registries are only for the step before the session, and the schemas
  refuse npm's as a documentation domain. ``WebSearch`` is denied, and so are edits of
  ``.claude/`` and what the templates deny or ask in the manual mode (``--no-verify``,
  pushes and merges, ``menairos cierre --aprobar``): with nobody to answer, an ask is
  a deny. ``.git/`` is not denied: the sandbox merges the paths of the permission
  rules, and a deny there left ``.git`` read-only for Bash, so bubblewrap could not
  start and ``git commit`` could not work (V1 of T-06, decision of Pedro). The sandbox
  protects ``.git/config`` and ``.git/hooks`` on its own, and Claude Code denies edits
  of ``.git/`` as sensitive files (V4).

``revisar`` (T-08) has its own, read-only profile: the reviewer reads the pull
request through git objects and runs nothing. ``allow`` holds ``git`` orders that
only read, ``menairos salida validar``, writing in the session's folder and the
plugin; no edit elsewhere, no order of the stack's contract (``n1`` to ``n3``, ``uv``),
no ``WebFetch`` and so no network for Bash. ``git … --output`` (which writes a
file) is denied. The sandbox and the denies are the same as ``implementar``'s.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from menairos.stacks import CLOUD_TIMEOUT_MS, SETTINGS_SCHEMA, Template

ALWAYS_DOMAINS = ("pypi.org",)
"""Documentation domains of every session (hito-1.md 1.6)."""

LOCAL_GIT = (
    "status",
    "diff",
    "log",
    "show",
    "add",
    "commit",
    "switch",
    "checkout",
    "restore",
    "branch",
    "rev-parse",
    "ls-files",
    "stash",
    "reset",
    "mv",
    "rm",
    "merge-base",
)
"""The ``git`` orders of a session: local only. ``config``, ``-c``, ``push``,
``fetch``, ``pull``, ``remote`` and ``clone`` are not here. This says what the
cycle needs, not a wall: ``uv run *`` runs any program, ``git`` included. The
wall is the sandbox (no network, ``.git/config`` read-only), as topic 5 decided
(T-06-D16). The same goes for ``uv run npm …`` where ``npm`` is not allowed: denying
it would stop nothing (``uv run python -c …`` starts anything) and would change the
permissions of a Python project (T-12 of milestone 2, decision of Pedro)."""
CORRECT_GIT = ("merge",)
"""What ``corregir`` adds (T-10): bringing ``main`` into the branch to solve a
conflict, a local order like the others."""

SESSION_MARGIN_MIN = 15
"""Minutes of the job left after the session's step, to prepare and to close."""

DENIED_CREDENTIALS = ("GITHUB_TOKEN", "GH_TOKEN")
"""Kept out of Bash on purpose: the scrub leaves GitHub's tokens (topic 5)."""

ROOT_INSTALL = "/usr/local/lib/menairos"
"""What runs outside the sandbox, owned by root (T-06-D20): the CLI, its Python,
the plugin's marketplace (``repo``) and these settings. sesion.yml installs it."""

PLUGIN_READ = f"Read(/{ROOT_INSTALL}/repo/plugin/**)"
"""The plugin's files, where Claude Code loads it from (the local marketplace):
``automatico.md``, the skills and the agents (T-06-D35). Only the plugin: the
rest of the folder (the CLI's code, its venv, the settings) stays denied. The
leading ``//`` makes the path absolute in a permission rule."""

THIRD_PARTY_ROOT = f"{ROOT_INSTALL}/terceros"
"""The marketplace of the third-party plugins that load (T-13 of milestone 2):
sesion.yml moves there what ``menairos sesion terceros`` wrote, owned by root."""

THIRD_PARTY_READ = f"Read(/{THIRD_PARTY_ROOT}/**)"
"""Their files, as :data:`PLUGIN_READ` for Menairos's. Only with plugins: without
them the settings are those of v3.1.1."""

TOOLS = ("Skill", "Agent", "Read(~/.claude/plugins/**)", PLUGIN_READ)
"""What the cycle needs besides Bash and the edits: the plugin's skills and
files, and the ``revisor-plan`` subagent."""

REVIEW_GIT = ("diff", "show", "log", "merge-base", "rev-parse", "ls-tree")
"""The ``git`` orders of a review: they only read (T-08). Not ``status``, which
may rewrite ``.git/index``."""

REVIEW_ALLOW = (
    "Bash(menairos salida validar *)",
    "Edit(./.cache/menairos/sesion/**)",
    "Write(./.cache/menairos/sesion/**)",
)
"""Besides git and the plugin: check ``salida.json`` and write it, nothing else."""

REVIEW_DENY = ("WebFetch", "Bash(git * --output*)")
"""A review reaches no domain and writes no file with git. Edits outside the
session's folder are not allowed, so ``dontAsk`` refuses them; a bare ``Edit``
deny would refuse ``Write`` too (Edit rules apply to every tool that edits)."""

ROLES = ("implementar", "revisar", "corregir", "cerrar")
"""The roles with their own settings and limits. ``corregir`` (T-10) has the
barrier of ``implementar``: it writes code on the task's branch. So does
``cerrar`` (T-18): it runs the ✅ of the milestone and commits the report."""

PROTECTED = ("./.claude/**",)
"""Paths no edit may touch: Claude's configuration. Not ``.git/`` (see above)."""

_HOLE = re.compile(r"\s*\{[a-z_]+\}")


def build(
    stack: Sequence[Template],
    root: Path,
    role: str = "implementar",
    project_domains: Iterable[str] = (),
    third_party: bool = False,
) -> dict[str, Any]:
    """The ``--settings`` of a session of ``role`` for the project at ``root``.

    ``stack`` is the project's templates in order (:func:`menairos.stacks.resolve`).
    ``project_domains`` is ``sesion.dominios_documentacion``: they are added to
    the templates' ones, never to ``revisar`` (T-01 of milestone 2). Nothing else
    of the project is read: the same stack and domains give the same settings.
    ``third_party`` says the session loads third-party plugins: their folder can
    be read (never in ``revisar``, which loads none).
    """
    if role not in ROLES:
        raise ValueError(f"papel «{role}» sin ajustes propios")
    if role == "revisar":
        allow = [
            *(f"Bash(git {order})" for order in REVIEW_GIT),
            *(f"Bash(git {order} *)" for order in REVIEW_GIT),
            *REVIEW_ALLOW,
            *TOOLS,
        ]
        extra_deny: list[str] = list(REVIEW_DENY)
    else:
        domains = _unique(
            [
                *ALWAYS_DOMAINS,
                *(d for t in stack for d in t.doc_domains),
                *project_domains,
            ]
        )
        local = [*LOCAL_GIT, *(CORRECT_GIT if role == "corregir" else ())]
        allow = [
            *_order_rules(stack),
            *(rule for t in stack if t.kind == "lenguaje" for rule in t.allow),
            *(f"Bash(git {order})" for order in local),
            *(f"Bash(git {order} *)" for order in local),
            "Bash(menairos *)",
            "Edit(./**)",
            "Write(./**)",
            *TOOLS,
            *((THIRD_PARTY_READ,) if third_party else ()),
            *(f"WebFetch(domain:{domain})" for domain in domains),
        ]
        extra_deny = []
    return {
        "$schema": SETTINGS_SCHEMA,
        "permissions": {
            "defaultMode": "dontAsk",
            "allow": _unique(allow),
            "deny": _unique(
                [
                    "WebSearch",
                    *extra_deny,
                    *(f"{t}({path})" for path in PROTECTED for t in ("Edit", "Write")),
                    *(rule for t in stack for rule in (*t.deny, *t.ask)),
                ]
            ),
        },
        "sandbox": {
            "enabled": True,
            "failIfUnavailable": True,
            "allowUnsandboxedCommands": False,
            "autoAllowBashIfSandboxed": False,
            "credentials": {
                "envVars": [{"name": n, "mode": "deny"} for n in DENIED_CREDENTIALS]
            },
        },
        "env": {
            "CLAUDE_CODE_SUBPROCESS_ENV_SCRUB": "1",
            # Subagents in the foreground: claude-code-action stops reading at
            # the first result, so a background revisor-plan was lost (V4).
            "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1",
            "BASH_DEFAULT_TIMEOUT_MS": str(CLOUD_TIMEOUT_MS),
            "BASH_MAX_TIMEOUT_MS": str(CLOUD_TIMEOUT_MS),
            "UV_CACHE_DIR": str(root.resolve() / ".cache" / "uv"),
        },
    }


def _order_rules(stack: Sequence[Template]) -> list[str]:
    """``Bash(…)`` rules for the base orders (``n1`` to ``n3``), holes as ``*``.

    An order with a hole (``scripts/n1.sh {rutas}``) is allowed with and without
    arguments; the language orders are covered by their template's ``allow``.
    """
    rules: list[str] = []
    for template in stack:
        if template.kind != "base":
            continue
        for order in template.orders.values():
            bare = _HOLE.sub("", order).strip()
            rules.append(f"Bash({bare})")
            if bare != order.strip():
                rules.append(f"Bash({bare} *)")
    return rules


def _unique(rules: Iterable[str]) -> list[str]:
    result: list[str] = []
    for rule in rules:
        if rule not in result:
            result.append(rule)
    return result


def inside(path: Path, root: Path) -> bool:
    """Whether ``path`` is ``root`` or inside it, after resolving links."""
    resolved, base = path.resolve(), root.resolve()
    return resolved == base or base in resolved.parents


def limits(config: Mapping[str, Any], role: str = "implementar") -> dict[str, int]:
    """The limits of a session (hito-1.md 1.6, topic 4).

    ``implementar``: one session does the plan and the implementation, so the
    job gets the sum of both ``timeout_min`` and ``max_turnos`` of
    ``guardarrailes``; the session's step, :data:`SESSION_MARGIN_MIN` less (at
    least one minute), so that the steps after it run.

    ``revisar`` (T-08, decision of Pedro): ``timeout_min.revision`` is the
    session's (the schema says «minutes of each session»), and the job gets
    :data:`SESSION_MARGIN_MIN` more; ``max_turnos.revision`` its turns.

    ``corregir`` (T-10, P9): no plan of its own, so the ones of
    ``implementacion``, with the job :data:`SESSION_MARGIN_MIN` longer.
    ``cerrar`` (T-18, P7): the same as ``corregir``, with no keys of its own.
    ``config`` has its defaults applied.
    """
    guardrails = config["guardarrailes"]
    if role not in ROLES:
        raise ValueError(f"papel «{role}» sin topes propios")
    if role in ("revisar", "corregir", "cerrar"):
        name = "revision" if role == "revisar" else "implementacion"
        session = guardrails["timeout_min"][name]
        return {
            "timeout_min": session + SESSION_MARGIN_MIN,
            "timeout_sesion_min": session,
            "max_turnos": guardrails["max_turnos"][name],
        }
    minutes = (
        guardrails["timeout_min"]["plan"] + guardrails["timeout_min"]["implementacion"]
    )
    turns = (
        guardrails["max_turnos"]["plan"] + guardrails["max_turnos"]["implementacion"]
    )
    return {
        "timeout_min": minutes,
        "timeout_sesion_min": max(1, minutes - SESSION_MARGIN_MIN),
        "max_turnos": turns,
    }
