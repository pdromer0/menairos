"""``menairos sincronizar [PR]``: what is left to do once a pull request is merged.

It follows ``hito-0.md`` 5.6. :func:`synchronize` checks **by REST** that the
pull request is merged (``GET pulls/{n}`` and ``merged`` is ``True``: the list
of pull requests has no ``merged``, and ``state`` or ``merged_at`` are not the
same thing) and only then touches anything. In this order:

1. ``pr``: which pull request, and whether it is merged, of this repository's
   own branch and by someone trusted (:func:`menairos.task_context.is_trusted`);
2. ``arbol``: the working tree must be clean;
3. ``main``: ``git switch main`` if needed (never if ``main`` is in another
   worktree) and ``git pull --ff-only origin main``;
4. ``rama``: the local branch is deleted only if its tip is an ancestor of the
   pull request's head, because the merge is a squash and ``git branch -d``
   would always refuse;
5. ``dependencias``: ``uv sync`` if ``main`` changed ``pyproject.toml`` or
   ``uv.lock`` and the stack is ``python-uv``. It goes before the label because
   it is the only step that cannot be seen again on a second run (``main`` is
   then up to date);
6. ``etiqueta``: ``en-curso`` is taken off the issue the pull request closes,
   with the one ``DELETE`` that ``menairos.github`` allows for it;
7. ``siguiente``: the tasks of the milestone that are now unblocked.

A step that fails stops the next ones, and running the command again is safe:
each step looks first at what is left to do. With ``dry_run`` nothing is
written in git or in GitHub. Everything that comes from GitHub and reaches a
git command or a path is checked first: nothing written by somebody else is
shown.
"""

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from menairos import labels
from menairos.environment import core
from menairos.environment.core import Result, System
from menairos.github import ForbiddenRequest, GitHub, GitHubError
from menairos.schemas import apply_defaults
from menairos.spec_publication import Item, notice
from menairos.spec_validation import (
    CONFIG_FILE,
    SPECS_DIR,
    UsageError,
    load_required,
)
from menairos.task_context import is_trusted
from menairos.task_issues import find_markers, normalize_body

MAIN = "main"
OK, DONE, UNCHANGED, WOULD, WARNING, ERROR, SKIPPED = (
    "ok",
    "hecho",
    "sin cambios",
    "haría",
    "aviso",
    "error",
    "omitido",
)
"""The state of a step. ``OK`` is a check that passed, ``UNCHANGED`` a write
that was not needed, and ``WOULD`` what a dry run says instead of ``DONE``."""

STEPS = ("pr", "arbol", "main", "rama", "dependencias", "etiqueta")
"""The steps, in the order they run; ``siguiente`` is not a step but a section."""

DEPENDENCY_FILES: Mapping[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "python-uv": (("pyproject.toml", "uv.lock"), ("uv", "sync")),
}
"""Per stack template: the files whose change asks for it, and the command."""

_BRANCH = re.compile(
    r"(?:feat|fix|docs|refactor|test|chore|ci)/[a-z0-9][a-z0-9._-]*"
    r"(?:/[a-z0-9][a-z0-9._-]*)*"
)
_SHA = re.compile(r"[0-9a-f]{40}")
_CLOSES = re.compile(
    r"^[ \t]*(?:#{1,6}[ \t]+)?closes[ \t]+#([1-9][0-9]*)[ \t]*$",
    re.IGNORECASE | re.M,
)
_GIT_TIMEOUT = 120
_SYNC_TIMEOUT = 900


def is_branch_name(name: str) -> bool:
    """Whether ``name`` is a branch of the method (``AGENTS.md``) and safe for git.

    A prefix, then lower-case letters, digits, dots, ``_`` and hyphens. No
    segment starts with a symbol, so there is no ``-x`` and no ``..``, and the
    name cannot end in ``.lock`` or in a dot.
    """
    return (
        _BRANCH.fullmatch(name) is not None
        and ".." not in name
        and not name.endswith((".lock", "."))
    )


def closing_issue(body: str | None) -> tuple[int | None, int]:
    """The issue a pull request closes: ``(number, count)``.

    ``number`` is the issue of the only different ``Closes #N`` line, or
    ``None`` if there is none or there are several (``count`` says how many).
    The line may be a Markdown heading (``## Closes #N``, one to six ``#``):
    it is what the pull request template becomes once the number is filled in.
    """
    found = sorted({int(n) for n in _CLOSES.findall(normalize_body(body))})
    return (found[0] if len(found) == 1 else None), len(found)


@dataclass
class Synchronization:
    """What ``sincronizar`` did, or would do (``dry_run``).

    ``steps`` has a ``paso``, an ``estado`` and a ``mensaje`` each. ``next_tasks``
    is ``None`` if it could not be worked out. ``warnings`` and ``errors`` have a
    ``codigo`` and a ``mensaje``.
    """

    repo: str
    dry_run: bool = False
    pull: Item | None = None
    steps: list[Item] = field(default_factory=list[Item])
    next_tasks: list[Item] | None = None
    warnings: list[Item] = field(default_factory=list[Item])
    errors: list[Item] = field(default_factory=list[Item])

    @property
    def ok(self) -> bool:
        """True if no step failed (a branch that stays is only a warning)."""
        return not self.errors


def synchronize(
    root: Path,
    number: int | None = None,
    *,
    dry_run: bool = False,
    client: GitHub | None = None,
    system: System | None = None,
) -> Synchronization:
    """Synchronize the project in ``root`` after the pull request is merged.

    ``number`` is the pull request; without it, the one of the current branch.
    Raises :class:`menairos.spec_validation.UsageError` (exit code 2 in the CLI)
    if ``menairos.toml`` is missing or invalid, ``root`` is not a git repository,
    or no pull request is given and the current branch does not say which.
    """
    if not root.is_dir():
        raise UsageError(f"la raíz «{root}» no existe o no es una carpeta")
    root = Path(os.path.normpath(root))
    config = apply_defaults("menairos", load_required(root, CONFIG_FILE, "menairos"))
    result = Synchronization(config["proyecto"]["repo"], dry_run)
    if client is None:
        client = GitHub(read_only=dry_run)
    runner = _Runner(
        result,
        root,
        config,
        client,
        system if system is not None else core.default_system(),
    )
    try:
        runner.run(number)
    except GitHubError as error:
        runner.fail("github", error.message)
    except ForbiddenRequest as error:
        message = f"La CLI rechazó una petición antes de enviarla: {error}"
        runner.fail("github", message)
    runner.finish()
    return result


class _Stop(Exception):
    """A step failed: the next ones are not run."""


@dataclass
class _Worktree:
    path: Path
    branch: str | None


class _Runner:
    def __init__(
        self,
        out: Synchronization,
        root: Path,
        config: Mapping[str, Any],
        client: GitHub,
        system: System,
    ) -> None:
        self.out = out
        self.root = root
        self.config = config
        self.client = client
        self.system = system
        self.repo = out.repo
        self.owner = out.repo.split("/")[0]
        self.pull_number = 0
        self.head_sha = ""
        self.branch: str | None = None
        self.issue_number: int | None = None
        self.issue: Mapping[str, Any] | None = None
        self.before = ""
        self.after = ""
        self.current: str | None = None
        self.active = ""

    # ── Driver ──────────────────────────────────────────────────────────

    def run(self, number: int | None) -> None:
        self.current = self._current_branch()
        steps = (
            ("pr", lambda: self._pull(number)),
            ("arbol", self._tree),
            ("main", self._main),
            ("rama", self._branch),
            ("dependencias", self._dependencies),
            ("etiqueta", self._label),
        )
        try:
            for name, action in steps:
                self.active = name
                action()
        except _Stop:
            return
        self.active = "siguiente"
        self._next_tasks()

    def finish(self) -> None:
        """Tell the steps that did not run, in their order."""
        done = {step["paso"] for step in self.out.steps}
        failed = next((s["paso"] for s in self.out.steps if s["estado"] == ERROR), None)
        why = f"no se hizo porque falló «{failed}»" if failed else "no se llegó a él"
        for name in STEPS:
            if name not in done:
                self._step(name, SKIPPED, why)
        self.out.steps.sort(key=lambda step: STEPS.index(step["paso"]))

    def fail(self, code: str, message: str) -> None:
        """An error that came out of a call: it belongs to the step that ran."""
        self.out.errors.append(notice(code, message))
        if self.active in STEPS and self.active not in {
            step["paso"] for step in self.out.steps
        }:
            self._step(self.active, ERROR, message)

    def _step(self, name: str, state: str, message: str) -> None:
        self.out.steps.append({"paso": name, "estado": state, "mensaje": message})

    def _stop(self, step: str, code: str, message: str) -> _Stop:
        self.out.errors.append(notice(code, message))
        self._step(step, ERROR, message)
        return _Stop()

    def _warn(self, code: str, message: str) -> None:
        self.out.warnings.append(notice(code, message))

    def _git(self, *args: str, timeout: float = _GIT_TIMEOUT) -> Result:
        return self.system.run(["git", *args], self.root, timeout)

    def _would(self, name: str, message: str) -> None:
        self._step(name, WOULD, message)

    # ── 1. The pull request ─────────────────────────────────────────────

    def _current_branch(self) -> str | None:
        inside = self._git("rev-parse", "--is-inside-work-tree")
        if inside.code != 0 or inside.out.strip() != "true":
            raise UsageError(f"«{self.root}» no es un repositorio git")
        done = self._git("symbolic-ref", "--short", "-q", "HEAD")
        return (done.out.strip() or None) if done.code == 0 else None

    def _find_pull(self, number: int | None) -> int:
        if number is not None:
            return number
        if self.current is None or self.current == MAIN:
            where = "estás en main" if self.current else "HEAD no está en una rama"
            raise UsageError(f"{where}: da el número del PR (menairos sincronizar N)")
        found = self.client.get_all(
            f"repos/{self.repo}/pulls",
            {"head": f"{self.owner}:{self.current}", "state": "all"},
        )
        own = [
            pull["number"]
            for pull in found
            if is_trusted(pull.get("user"), self.owner)
            and _head_ref(pull) == self.current
            and _head_repo(pull).lower() == self.repo.lower()
        ]
        if not own:
            raise self._stop(
                "pr",
                "sin-pr",
                f"la rama «{self.current}» no tiene ningún PR en {self.repo}: "
                "da el número del PR si es otro",
            )
        return max(own)

    def _pull(self, number: int | None) -> None:
        self.pull_number = n = self._find_pull(number)
        pull: Mapping[str, Any] = self.client.get(f"repos/{self.repo}/pulls/{n}")
        if pull.get("merged") is not True:
            if pull.get("state") == "open":
                what = "sigue abierto"
            else:
                what = "está cerrado sin fusionar"
            raise self._stop(
                "pr",
                "pr-sin-fusionar",
                f"el PR #{n} {what}: no se hace nada hasta que Pedro lo fusione",
            )
        if not is_trusted(pull.get("user"), self.owner):
            raise self._stop(
                "pr",
                "pr-ajeno",
                f"el PR #{n} no lo abrió {self.owner} ni la App: no se usa su texto "
                "ni su rama",
            )
        base = (pull.get("base") or {}).get("ref")
        if base != MAIN:
            raise self._stop(
                "pr",
                "pr-otra-base",
                f"el PR #{n} no se fusionó en {MAIN} sino en otra rama",
            )
        if _head_repo(pull).lower() != self.repo.lower():
            raise self._stop(
                "pr",
                "pr-ajeno",
                f"la rama del PR #{n} no es de {self.repo}: no se toca nada",
            )
        ref, sha = _head_ref(pull), str((pull.get("head") or {}).get("sha"))
        if _SHA.fullmatch(sha) is None:
            raise self._stop(
                "pr", "pr-sin-head", f"GitHub no dio el commit de la rama del PR #{n}"
            )
        self.head_sha = sha
        self.branch = ref if is_branch_name(ref) and ref != MAIN else None
        self.issue_number, count = closing_issue(pull.get("body"))
        self.out.pull = {
            "numero": n,
            "url": f"https://github.com/{self.repo}/pull/{n}",
            "rama": self.branch,
            "fusionado": True,
        }
        if self.branch is None:
            self._warn(
                "rama-no-valida",
                f"la rama del PR #{n} no sigue el formato del método: no se borra "
                "ninguna rama",
            )
        if count == 0:
            self._warn(
                "sin-issue",
                f"el PR #{n} no tiene una línea «Closes #N»: no se sabe de qué issue "
                f"quitar «{labels.IN_PROGRESS}»",
            )
        elif count > 1:
            self._warn(
                "issue-ambiguo",
                f"el PR #{n} cierra {count} issues distintos: no se quita "
                f"«{labels.IN_PROGRESS}» de ninguno",
            )
        self._step("pr", OK, f"el PR #{n} está fusionado en {MAIN}")

    # ── 2 and 3. The tree and main ──────────────────────────────────────

    def _tree(self) -> None:
        done = self._git("--no-optional-locks", "status", "--porcelain")
        if done.code != 0:
            raise self._stop("arbol", "git", f"git status falló: {done.tail()}")
        dirty = [line for line in done.out.splitlines() if line.strip()]
        if dirty:
            shown = ", ".join(line.strip() for line in dirty[:5])
            more = f" y {len(dirty) - 5} más" if len(dirty) > 5 else ""
            raise self._stop(
                "arbol",
                "arbol-sucio",
                f"hay cambios sin guardar ({shown}{more}): haz commit o déjalos "
                "aparte y repite",
            )
        self._step("arbol", OK, "el árbol está limpio")

    def _worktrees(self) -> list[_Worktree]:
        done = self._git("worktree", "list", "--porcelain")
        found: list[_Worktree] = []
        for block in done.out.split("\n\n") if done.code == 0 else []:
            path, branch = None, None
            for line in block.splitlines():
                if line.startswith("worktree "):
                    path = Path(line.removeprefix("worktree "))
                elif line.startswith("branch refs/heads/"):
                    branch = line.removeprefix("branch refs/heads/")
            if path is not None:
                found.append(_Worktree(path, branch))
        return found

    def _here(self) -> Path:
        done = self._git("rev-parse", "--show-toplevel")
        return self.system.resolve(Path(done.out.strip() or str(self.root)))

    def _main(self) -> None:
        if self.current is None:
            raise self._stop(
                "main",
                "cabeza-suelta",
                f"HEAD no está en ninguna rama: ponte en una rama o en {MAIN} y repite",
            )
        switching = self.current != MAIN
        if switching:
            here = self._here()
            for tree in self._worktrees():
                if tree.branch == MAIN and self.system.resolve(tree.path) != here:
                    raise self._stop(
                        "main",
                        "main-en-otra-copia",
                        f"{MAIN} está en otra copia del repo ({tree.path}): "
                        "ejecuta allí «menairos sincronizar "
                        f"{self.pull_number}»",
                    )
        if self.out.dry_run:
            what = f"git switch {MAIN} y " if switching else ""
            self._would("main", f"{what}git pull --ff-only origin {MAIN}")
            return
        if switching:
            done = self._git("switch", MAIN)
            if done.code != 0:
                raise self._stop(
                    "main", "git", f"git switch {MAIN} falló: {done.tail()}"
                )
            self.current = MAIN
        self.before = self._git("rev-parse", "HEAD").out.strip()
        done = self._git("pull", "--ff-only", "origin", MAIN, timeout=_SYNC_TIMEOUT)
        if done.code != 0:
            raise self._stop(
                "main",
                "main-no-avanza",
                f"git pull --ff-only origin {MAIN} falló: {done.tail()}",
            )
        self.after = self._git("rev-parse", "HEAD").out.strip()
        if self.before == self.after:
            self._step("main", UNCHANGED, f"{MAIN} ya estaba al día")
        else:
            self._step(
                "main",
                DONE,
                f"{MAIN} avanza de {self.before[:7]} a {self.after[:7]}",
            )

    # ── 4. The branch ───────────────────────────────────────────────────

    def _have_commit(self, sha: str) -> bool:
        return self._git("cat-file", "-e", f"{sha}^{{commit}}").code == 0

    def _branch(self) -> None:
        name = self.branch
        if name is None:
            self._step("rama", UNCHANGED, "no hay rama que borrar")
            return
        tip_done = self._git("rev-parse", "--verify", "--quiet", f"refs/heads/{name}")
        tip = tip_done.out.strip()
        if tip_done.code != 0 or _SHA.fullmatch(tip) is None:
            self._step("rama", UNCHANGED, f"la rama «{name}» ya no existe en local")
            return
        here = self._here()
        for tree in self._worktrees():
            # A dry run has not switched to main: this checkout still has the branch.
            mine = self.out.dry_run and self.system.resolve(tree.path) == here
            if tree.branch == name and not mine:
                self._warn(
                    "rama-en-uso",
                    f"«{name}» está en uso en otra copia ({tree.path}): quita esa "
                    "copia con «git worktree remove» y repite",
                )
                self._step("rama", WARNING, f"«{name}» se queda: está en otra copia")
                return
        fetch_error = ""
        if not self._have_commit(self.head_sha):
            if self.out.dry_run:
                self._would(
                    "rama",
                    f"pediría el PR #{self.pull_number} a origin para comprobar "
                    f"«{name}» y la borraría si todos sus commits entraron",
                )
                return
            fetched = self._git(
                "fetch",
                "origin",
                f"refs/pull/{self.pull_number}/head",
                timeout=_SYNC_TIMEOUT,
            )
            fetch_error = "" if fetched.code == 0 else f" ({fetched.tail()})"
        if not self._have_commit(self.head_sha):
            self._stays(
                name,
                "no se pudo traer el último commit del PR para comprobarla"
                f"{fetch_error}",
            )
            return
        inside = self._git("merge-base", "--is-ancestor", tip, self.head_sha)
        if inside.code == 1:
            left = self._git("rev-list", "--count", f"{self.head_sha}..{tip}")
            count = left.out.strip() if left.code == 0 else ""
            many = "commits que no entraron" if count != "1" else "commit que no entró"
            some = f"{count} {many}" if count else "commits que no entraron"
            self._stays(name, f"tiene {some} en el PR")
            return
        if inside.code != 0:
            self._stays(name, f"git no pudo compararla con el PR: {inside.tail()}")
            return
        if self.out.dry_run:
            self._would("rama", f"borraría «{name}» (apunta a {tip[:7]})")
            return
        done = self._git("branch", "-D", "--", name)
        if done.code != 0:
            raise self._stop(
                "rama", "git", f"git branch -D {name} falló: {done.tail()}"
            )
        self._step(
            "rama",
            DONE,
            f"rama «{name}» borrada (apuntaba a {tip[:7]}: "
            f"«git branch {name} {tip[:7]}» la recupera)",
        )

    def _stays(self, name: str, why: str) -> None:
        self._warn("rama-se-queda", f"la rama «{name}» se queda: {why}")
        self._step("rama", WARNING, f"«{name}» se queda: {why}")

    # ── 5. The label ────────────────────────────────────────────────────

    def _label(self) -> None:
        number = self.issue_number
        if number is None:
            self._step("etiqueta", UNCHANGED, "no hay un issue del que quitarla")
            return
        path = f"repos/{self.repo}/issues/{number}"
        issue: Mapping[str, Any] = self.client.get(path)
        self.issue = issue
        if issue.get("pull_request") or not is_trusted(issue.get("user"), self.owner):
            self._warn(
                "issue-ajeno",
                f"#{number} es un PR o no lo abrió {self.owner} ni la App: no se toca",
            )
            self._step("etiqueta", WARNING, f"#{number} no es un issue de confianza")
            self.issue = None
            return
        names = [str(label["name"]) for label in issue.get("labels", [])]
        if labels.IN_PROGRESS not in names:
            self._step(
                "etiqueta", UNCHANGED, f"#{number} ya no lleva «{labels.IN_PROGRESS}»"
            )
            return
        if self.out.dry_run:
            self._would("etiqueta", f"quitaría «{labels.IN_PROGRESS}» de #{number}")
            return
        try:
            self.client.delete(f"{path}/labels/{labels.IN_PROGRESS}")
        except GitHubError as error:
            raise self._stop(
                "etiqueta",
                "github",
                f"{error.message} No se repite: mira si #{number} aún lleva "
                f"«{labels.IN_PROGRESS}» y repite la orden",
            ) from error
        self._step("etiqueta", DONE, f"«{labels.IN_PROGRESS}» quitada de #{number}")

    # ── 6. The dependencies ─────────────────────────────────────────────

    def _dependencies(self) -> None:
        templates = self.config["stack"]["plantillas"]
        known = [name for name in templates if name in DEPENDENCY_FILES]
        if not known:
            self._step("dependencias", UNCHANGED, "el stack no tiene este paso")
            return
        if self.out.dry_run:
            self._would(
                "dependencias",
                "ejecutaría «uv sync» solo si main cambia pyproject.toml o uv.lock",
            )
            return
        if self.before == self.after:
            self._step("dependencias", UNCHANGED, "main no cambió")
            return
        diff = self._git("diff", "--name-only", self.before, self.after)
        if diff.code != 0:
            raise self._stop("dependencias", "git", f"git diff falló: {diff.tail()}")
        changed = set(diff.out.splitlines())
        for name in known:
            files, command = DEPENDENCY_FILES[name]
            touched = sorted(changed.intersection(files))
            if not touched:
                continue
            done = self.system.run(command, self.root, _SYNC_TIMEOUT)
            if done.code != 0:
                raise self._stop(
                    "dependencias",
                    "dependencias",
                    f"«{' '.join(command)}» falló: {done.tail()}. Arréglalo y "
                    "ejecútalo tú: repetir sincronizar no lo volverá a intentar, "
                    "porque main ya está al día",
                )
            self._step(
                "dependencias",
                DONE,
                f"«{' '.join(command)}» ejecutado (cambió {', '.join(touched)})",
            )
            return
        self._step("dependencias", UNCHANGED, "las dependencias no cambiaron")

    # ── 7. The next tasks ───────────────────────────────────────────────

    def _next_tasks(self) -> None:
        issue = self.issue
        if issue is None:
            return
        markers = find_markers(normalize_body(issue.get("body")))
        if len(markers) != 1:
            self._warn(
                "sin-marca",
                f"#{issue['number']} no lleva la marca de una tarea: no se sabe "
                "qué desbloquea",
            )
            return
        [marker] = markers
        name = f"{SPECS_DIR}/hito-{marker.milestone}.tareas.yaml"
        try:
            spec = apply_defaults("tareas", load_required(self.root, name, "tareas"))
        except UsageError as error:
            self._warn("sin-yaml", f"no se puede leer las tareas del hito: {error}")
            return
        state: dict[str, str] = {}
        numbers: dict[str, int] = {}
        in_progress: set[str] = set()
        for found in self.client.get_all(
            f"repos/{self.repo}/issues",
            {"state": "all", "labels": labels.TASK},
        ):
            if found.get("pull_request") or not is_trusted(
                found.get("user"), self.owner
            ):
                continue
            for other in find_markers(normalize_body(found.get("body"))):
                if other.milestone != marker.milestone:
                    continue
                # Two issues for a task: it is open if either is.
                if state.get(other.task) != "open":
                    state[other.task] = found["state"]
                    numbers[other.task] = found["number"]
                if any(
                    label["name"] == labels.IN_PROGRESS for label in found["labels"]
                ):
                    in_progress.add(other.task)
        # GitHub closes the issue of the merged pull request a moment later.
        closed = {task for task, value in state.items() if value == "closed"}
        closed.add(marker.task)
        self.out.next_tasks = [
            {
                "tarea": task["id"],
                "issue": numbers[task["id"]],
                "titulo": task["titulo"],
                "rama": task["rama"],
                "en_curso": task["id"] in in_progress,
            }
            for task in spec["tareas"]
            if state.get(task["id"]) == "open"
            and task["id"] not in closed
            and set(task["depende_de"]) <= closed
        ]


def _head_ref(pull: Mapping[str, Any]) -> str:
    return str((pull.get("head") or {}).get("ref") or "")


def _head_repo(pull: Mapping[str, Any]) -> str:
    repo = (pull.get("head") or {}).get("repo") or {}
    return str(repo.get("full_name") or "")
