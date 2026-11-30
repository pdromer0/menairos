"""The deliberate checks of ``menairos entorno comprobaciones`` (hito-0.md 3.6).

Each check of the manifests provokes a fault on purpose and asks that the right
tool catches it, with its message. The local ones (pre-commit and the N3) are
provoked in a temporary worktree (:mod:`menairos.environment.worktree`), so that
the project, its index and its ``.git`` are never touched; the remote ones are
not provoked but read from GitHub's API (:mod:`menairos.environment.remote_checks`).

A check counts only if two things happen. First, the same order passes with the
right version of the file (the control): otherwise a hook that was already red
would look like it had caught the fault. Second, it fails with the wrong version
and prints the expected message (and, for the N3, names the provoked test). A
green hook does not say what it checked: this is how it is made to say it.
"""

import re
from collections.abc import Callable, Sequence
from pathlib import Path

from menairos.environment import provocations
from menairos.environment.core import Layer, Result, Step, System, maker
from menairos.environment.provocations import RUNNERS, Fault, Runner
from menairos.environment.remote_checks import reader, remote_steps
from menairos.environment.worktree import (
    Copy,
    CopyError,
    NoCommit,
    temporary_worktree,
    uncommitted,
)
from menairos.github import GitHub
from menairos.stacks import Check, Template

LAYER = "comprobaciones"
LOCAL = frozenset({"pre-commit", "n3"})
RERUN_REPO = "menairos entorno repo"
N3 = "scripts/n3.sh"
PRE_COMMIT_TIMEOUT = 1800
"""The first run compiles gitleaks, like the first commit of the repo layer."""
N3_TIMEOUT = 900
"""15 minutes, like ``timeout-minutes`` of the CI."""
PREPARE_TIMEOUT = 900
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

Pending = tuple[Template, Check]


def local_steps(
    root: Path,
    system: System,
    stack: Sequence[Template],
    say: Callable[[str], None],
    parent: Path | None = None,
) -> tuple[list[Step], list[str]]:
    """The steps of the local checks and the names of the ones not run.

    Everything is provoked in a worktree of ``HEAD`` that is deleted at the end;
    without a commit, they are ``manual``.
    """
    pending = [(t, c) for t in stack for c in t.checks if c.caught_by in LOCAL]
    if not pending:
        return [], []
    names = [check.name for _, check in pending]
    make = maker(LAYER, "worktree")
    runner = next((RUNNERS[t.name] for t in stack if t.name in RUNNERS), None)
    if runner is None:
        return [
            make("error", "no sé preparar ninguna plantilla de lenguaje del stack")
        ], names
    try:
        with temporary_worktree(root, system, parent) as copy:
            steps, not_run = _in_copy(root, system, copy, runner, pending, say)
    except NoCommit:
        detail = "el proyecto no tiene ningún commit: no hay nada que copiar"
        return [maker(LAYER, name)("manual", detail, RERUN_REPO) for name in names], []
    except CopyError as error:
        return [make("error", str(error))], names
    steps[0].warnings += copy.leftovers
    return steps, not_run


def _in_copy(
    root: Path,
    system: System,
    copy: Copy,
    runner: Runner,
    pending: Sequence[Pending],
    say: Callable[[str], None],
) -> tuple[list[Step], list[str]]:
    make = maker(LAYER, "worktree")
    changed = uncommitted(root, system)
    say("comprobaciones: preparando la copia temporal (la primera vez tarda)…")
    done = system.run(list(runner.prepare), copy.path, PREPARE_TIMEOUT, copy.env)
    if done.code != 0:
        step = make(
            "error", f"{' '.join(runner.prepare)} falló en la copia:\n{_tail(done)}"
        )
        return [step], [check.name for _, check in pending]
    head = make("ok", "copia temporal de HEAD; el proyecto no se toca")
    if changed:
        head.warnings.append(
            f"hay {len(changed)} cambios sin commit: se prueba lo que está en HEAD"
        )
    steps = [head]
    for template, check in pending:
        steps.append(_check(system, copy, runner, template, check, say))
    return steps, []


def _check(
    system: System,
    copy: Copy,
    runner: Runner,
    template: Template,
    check: Check,
    say: Callable[[str], None],
) -> Step:
    make = maker(LAYER, check.name)
    fault = provocations.fault_for(template.name, check.name)
    if fault is None:
        return make(
            "error",
            f"no sé provocar «{check.name}»: la tabla de provocaciones no la tiene "
            f"para {template.name}",
        )
    hidden = [fault.secret] if fault.secret else []
    pre_commit = check.caught_by == "pre-commit"
    command = [*runner.pre_commit, fault.path] if pre_commit else [N3]
    timeout = PRE_COMMIT_TIMEOUT if pre_commit else N3_TIMEOUT
    say(f"comprobaciones: provocando «{check.name}» ({check.provokes})…")
    try:
        if pre_commit:
            control = _launch(system, copy, fault, fault.good, command, timeout)
            if control.code != 0:
                return make(
                    "error",
                    "el control falla sin provocar nada: la orden ya estaba en rojo\n"
                    + provocations.hide(_tail(control), hidden),
                )
        done = _launch(system, copy, fault, fault.bad, command, timeout)
    finally:
        _remove(system, copy, fault)
    text = _plain(done)
    shown = provocations.hide(_tail(done), hidden)
    where = f"«{' '.join(command)}»"
    if done.code == 0:
        return make("error", f"no saltó: {check.provokes} y {where} sale con 0")
    if check.message not in text:
        return make("error", f"falló, pero no con «{check.message}»:\n{shown}")
    if fault.evidence is not None and fault.evidence not in text:
        return make(
            "error", f"falló, pero no por lo provocado ({fault.evidence}):\n{shown}"
        )
    return make("ok", f"saltó en {check.caught_by} con «{check.message}»")


def _launch(
    system: System,
    copy: Copy,
    fault: Fault,
    text: str,
    command: Sequence[str],
    timeout: float,
) -> Result:
    """Write ``text`` as the faulty file, stage it (gitleaks only reads the index)."""
    target = copy.path / fault.path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    system.run(["git", "add", "--", fault.path], copy.path, 60, copy.env)
    return system.run(list(command), copy.path, timeout, copy.env)


def _remove(system: System, copy: Copy, fault: Fault) -> None:
    """Leave the copy as it was for the next check: out of the index and the disk."""
    system.run(["git", "rm", "-q", "-f", "--", fault.path], copy.path, 60, copy.env)
    (copy.path / fault.path).unlink(missing_ok=True)


def _plain(result: Result) -> str:
    """Its whole output without colours, which gitleaks prints even to a pipe."""
    return _ANSI.sub("", result.out + "\n" + result.err)


def _tail(result: Result) -> str:
    return _ANSI.sub("", result.tail())


def deliberate_layer(
    root: Path,
    repo: str,
    stack: Sequence[Template],
    system: System,
    say: Callable[[str], None],
    client: GitHub | None = None,
    parent: Path | None = None,
) -> Layer:
    """The layer of the deliberate checks of ``stack``: the local ones, then the
    ones GitHub catches, which are read with a client that cannot write."""
    steps, not_run = local_steps(root, system, stack, say, parent)
    remote = [c for t in stack for c in t.checks if c.caught_by == "github"]
    api = client if client is not None else reader()
    steps += remote_steps(repo, remote, system, api)
    return Layer(LAYER, steps, not_run)
