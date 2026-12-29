"""The ``politica`` decision of a pull request of the App (hito-1.md 2.2, T-09).

``politica`` holds a pull request that needs Pedro until he approves its head.
:func:`decide` is the one function that decides it: ``menairos politica``, the
merge job right before its ``PUT`` (T-10) and ``cierre --aprobar`` (T-19) use
it. Everything that decides comes from the default branch that is checked out
(``main``, trusted) or from GitHub; the commits of the pull request are only
read as git objects (:mod:`menairos.pr_diff`), never run.

**What needs Pedro** (:func:`reasons`), each a code of :data:`REASONS`:

- the closing pull request (``closing_branch``), always, whatever
  ``[autonomia]`` says (R-36);
- a pull request whose task cannot be told (``sin-identidad``), failing closed;
- a critical task (``critica`` in the tasks file of ``main``), with
  ``autonomia.criticas_pasan_por_pedro``;
- a path of its own diff under ``autonomia.rutas_protegidas``, ignoring the
  case of ASCII letters (it can only hold more): a rule is a path from the
  root (without its ``./``) or a folder, or a glob (``*``, ``?``, ``[``) that
  matches a whole path or a folder above it, where ``**/`` also matches at the
  root (:func:`protected`);
- with ``autonomia.dependencias_nuevas_pasan_por_pedro``, a new dependency, as
  each stack template reads it (:data:`READERS`). A file that cannot be read
  (also a symbolic link, whose text git gives instead of what the tools
  follow, #182; and, with ``python-uv`` or ``typescript-node``, any link of the
  own diff or called like a file of dependencies, #188 and #213), or a template
  with no reader, holds too.
- what a template of the stack protects on its own (T-17 of the H2), whatever
  ``[autonomia]`` says: its paths (:data:`TEMPLATE_PATHS`), on top of
  ``rutas_protegidas``, and what changes what runs or how the package manager
  installs (:data:`SETTINGS`), shown as ``package.json[scripts]``. Only
  ``typescript-node`` has them: a project with no web template decides what it
  decided in v3.1.1 (``tests/data/politica_v311/``), but for a dependency
  file that is a symbolic link, which v3.1.1 read as its target's text (#182).

**The approval** (:func:`current_approval`), from the events, not from the
label being there. Of the ``labeled`` and ``unlabeled`` events of
``aprobado-pedro`` of the pull request, the last one has to be a ``labeled`` by
Pedro's account: the owner of the repository, by login, type ``User`` and id
(a repository of an organisation always holds). The events of the pull
request do not say when its head changed (no event for a plain push, and the
date of a commit is its author's), so the head at the time of the label is the
``after`` of the branch's last activity strictly before it
(``GET repos/R/activity``: ``push``, ``force_push`` or ``branch_creation``;
the same second counts as after). The approval holds for the current head if
that is the head, or if it is an ancestor with the same own diff against this
``main`` (a branch update that only brought ``main``): what Pedro approved is
what is there (T-09, P6). Anything unclear holds.
"""

import fnmatch
import json
import re
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from menairos import pr_diff, session_review, task_files
from menairos.closing_names import closing_branch
from menairos.github import GitHub, reread
from menairos.schemas import apply_defaults
from menairos.session_output import CLOSING_TASK
from menairos.session_review import Refused
from menairos.spec_validation import CONFIG_FILE, UsageError, load_required
from menairos.task_context import is_app

LABEL = "aprobado-pedro"
CHECK = "politica"
"""The check of ``politica``, which the ruleset requires from the App."""
HOLD, PASS, NOTHING = "retener", "pasar", "nada"

CLOSING, NO_IDENTITY, CRITICAL, PROTECTED, NEW_DEPENDENCY = (
    "cierre",
    "sin-identidad",
    "critica",
    "rutas-protegidas",
    "dependencia-nueva",
)
UNREADABLE, NO_READER = "dependencias-ilegibles", "dependencias-sin-lector"
REASONS = {
    CLOSING: "es el PR de cierre del hito: siempre pasa por Pedro",
    NO_IDENTITY: "no se reconoce la tarea del PR",
    CRITICAL: "la tarea es crítica",
    PROTECTED: "toca rutas protegidas",
    NEW_DEPENDENCY: "añade una dependencia nueva",
    UNREADABLE: "no se pueden leer sus ficheros de dependencias",
    NO_READER: "una plantilla del stack no sabe leer sus dependencias",
}
"""Every reason to hold, in the order the check lists them."""
_HEAD_CHANGES = ("push", "force_push", "branch_creation")
_SHA = re.compile(r"[0-9a-f]{40}")


@dataclass(frozen=True)
class Approval:
    """Pedro's approval that holds for the head: his event and its head."""

    event: int
    at: str
    head: str
    kept: bool
    """True if it was given to an earlier head with the same own diff."""


@dataclass(frozen=True)
class Decision:
    """What ``politica`` decided for one head of a pull request."""

    action: str
    pull: int
    sha: str | None
    main: str
    reasons: tuple[str, ...] = ()
    paths: tuple[str, ...] = ()
    packages: tuple[str, ...] = ()
    identity: str | None = None
    approval: Approval | None = None

    def as_json(self) -> dict[str, Any]:
        """The keys ``menairos politica`` prints, in Spanish, in this order."""
        approval = self.approval
        return {
            "accion": self.action,
            "pr": self.pull,
            "sha": self.sha,
            "main": self.main,
            "motivos": list(self.reasons),
            "rutas": list(self.paths),
            "dependencias": list(self.packages),
            "identidad": self.identity,
            "aprobacion": None
            if approval is None
            else {
                "evento": approval.event,
                "fecha": approval.at,
                "cabeza": approval.head,
                "conservada": approval.kept,
            },
        }


@dataclass
class _Needs:
    reasons: list[str] = field(default_factory=list[str])
    paths: list[str] = field(default_factory=list[str])
    packages: list[str] = field(default_factory=list[str])
    identity: str | None = None


def decide(
    root: Path,
    repo: str,
    number: int,
    *,
    client: GitHub | None = None,
    head_of: Callable[[Path], str] | None = None,
) -> Decision:
    """The decision of ``politica`` for pull request ``number`` at its head now.

    ``root`` is the default branch checked out, with every branch as git
    objects. A closed pull request is :data:`NOTHING`. Raises :class:`Refused`
    for a pull request that is not the App's, from this repository, against the
    default branch (exit code 1), and :class:`UsageError`,
    :class:`~menairos.github.GitHubError` or
    :class:`~menairos.pr_diff.DiffError` if it cannot decide (exit code 2).
    """
    if number < 1:
        raise UsageError("el PR tiene que ser 1 o más")
    config = apply_defaults("menairos", load_required(root, CONFIG_FILE, "menairos"))
    if config["proyecto"]["repo"].lower() != repo.lower():
        raise UsageError(
            f"--repo «{repo}» no es el proyecto de «{CONFIG_FILE}» "
            f"(«{config['proyecto']['repo']}»)"
        )
    main = (head_of or session_review.checked_out)(root)
    reader = client if client is not None else GitHub(read_only=True)
    pull = reader.get(f"repos/{repo}/pulls/{number}")
    if not isinstance(pull, dict):
        raise UsageError(f"#{number} no es un PR")
    if pull.get("state") != "open":  # pyright: ignore[reportUnknownMemberType]
        return Decision(NOTHING, number, None, main)
    if not is_app(pull):
        raise Refused("autor")
    if str(_dig(pull, "head", "repo", "full_name")).lower() != repo.lower():
        raise Refused("otro-repo")
    default = _dig(pull, "base", "repo", "default_branch")
    if not isinstance(default, str) or _dig(pull, "base", "ref") != default:
        raise Refused("otra-base")
    sha = _dig(pull, "head", "sha")
    if not isinstance(sha, str) or not _SHA.fullmatch(sha):
        raise UsageError(f"la cabeza del PR #{number} no es un SHA")
    if not pr_diff.has_commit(root, sha):
        raise pr_diff.DiffError(
            f"la cabeza {sha[:7]} del PR no está en el repositorio: el checkout "
            "no la trajo"
        )
    needs = reasons(reader, repo, root, config, main, pull)  # pyright: ignore[reportUnknownArgumentType]
    approval = None
    if needs.reasons:
        approval = current_approval(reader, repo, root, main, pull)  # pyright: ignore[reportUnknownArgumentType]
    return Decision(
        HOLD if needs.reasons and approval is None else PASS,
        number,
        sha,
        main,
        tuple(needs.reasons),
        tuple(needs.paths),
        tuple(needs.packages),
        needs.identity,
        approval,
    )


# ── What needs Pedro ────────────────────────────────────────────────────────


def reasons(
    client: GitHub,
    repo: str,
    root: Path,
    config: Mapping[str, Any],
    main: str,
    pull: dict[str, Any],
) -> _Needs:
    """Why the pull request needs Pedro; see the module. Empty: it does not."""
    autonomy = config["autonomia"]
    sha: str = pull["head"]["sha"]
    branch = str(_dig(pull, "head", "ref"))
    needs = _Needs()
    closing = False
    try:
        _issue, task, milestone = session_review.identity(
            client, repo, root, pull, branch
        )
    except Refused as refused:
        needs.reasons.append(NO_IDENTITY)
        needs.identity = refused.reason
    else:
        closing = branch == closing_branch(milestone) and task == CLOSING_TASK
        if closing:
            needs.reasons.append(CLOSING)
        elif autonomy["criticas_pasan_por_pedro"] and _is_critical(
            root, milestone, task
        ):
            needs.reasons.append(CRITICAL)
    files = pr_diff.own_files(root, main, sha)
    templates: list[str] = config["stack"]["plantillas"]
    rules = [*autonomy["rutas_protegidas"]]
    for template in templates:
        rules.extend(TEMPLATE_PATHS.get(template, ()))
    needs.paths = protected(files, rules)
    guarded = [template for template in templates if template in SETTINGS]
    if guarded:
        base = pr_diff.merge_base(root, main, sha)
        for template in guarded:
            try:
                changed = SETTINGS[template](root, base, sha, files)
            except _Unreadable:
                if UNREADABLE not in needs.reasons:
                    needs.reasons.append(UNREADABLE)
                continue
            needs.paths.extend(p for p in changed if p not in needs.paths)
    if needs.paths:
        needs.reasons.append(PROTECTED)
    if autonomy["dependencias_nuevas_pasan_por_pedro"]:
        base = pr_diff.merge_base(root, main, sha)
        found = new_dependencies(root, templates, base, sha, files)
        needs.packages = found.packages
        needs.reasons.extend(r for r in found.reasons if r not in needs.reasons)
    order = list(REASONS)
    needs.reasons.sort(key=order.index)
    return needs


def _is_critical(root: Path, milestone: int, task: str) -> bool:
    own = [t for t in task_files.all_tasks(root, milestone) if t["id"] == task]
    # identity() already found exactly one; anything else holds.
    return len(own) != 1 or bool(own[0].get("critica", False))


def protected(files: list[str], rules: list[str]) -> list[str]:
    """The ``files`` under a protected path; see the module.

    A rule is a path from the root (a leading ``./`` is dropped) or a folder,
    or a glob (``*``, ``?``, ``[``) that matches the whole path or a folder
    above it; a leading ``**/`` also matches at the root. A rule that is only
    ``/`` protects nothing.
    """
    wanted: list[str] = []
    for rule in rules:
        clean = rule.strip()
        while clean.startswith("./"):
            clean = clean[2:]
        clean = clean.strip("/").lower()
        if clean:
            wanted.append(clean)
    found: list[str] = []
    for name in files:
        lower = name.lower()
        if any(_matches(lower, rule) for rule in wanted):
            found.append(name)
    return found


def _matches(path: str, rule: str) -> bool:
    if path == rule or path.startswith(rule + "/"):
        return True
    if not any(c in rule for c in "*?["):
        return False
    rules = [rule]
    while rules[-1].startswith("**/"):
        rules.append(rules[-1][3:])
    return any(
        fnmatch.fnmatchcase(path, each) or fnmatch.fnmatchcase(path, each + "/*")
        for each in rules
        if each
    )


# ── New dependencies ────────────────────────────────────────────────────────


@dataclass
class _Found:
    reasons: list[str] = field(default_factory=list[str])
    packages: list[str] = field(default_factory=list[str])


class _Unreadable(Exception):
    """A dependency file that cannot be read as its format."""


_Reader = Callable[[Path, str, str, list[str]], list[str]]


def new_dependencies(
    root: Path, templates: list[str], base: str, head: str, files: list[str]
) -> _Found:
    """The new dependencies of ``head`` over ``base``, by each template's reader.

    ``files`` is the own diff (:func:`menairos.pr_diff.own_files`).
    """
    found = _Found()
    for template in templates:
        reader = READERS.get(template)
        if reader is None:
            if NO_READER not in found.reasons:
                found.reasons.append(NO_READER)
            continue
        try:
            names = reader(root, base, head, files)
        except _Unreadable:
            if UNREADABLE not in found.reasons:
                found.reasons.append(UNREADABLE)
            continue
        found.packages.extend(n for n in names if n not in found.packages)
    if found.packages:
        found.reasons.insert(0, NEW_DEPENDENCY)
    return found


_REGULAR = ("100644", "100755")


def _read(root: Path, commit: str, path: str) -> bytes | None:
    """The bytes of ``path`` at ``commit``; ``None`` if it has no such file.

    A name :func:`~menairos.pr_diff.own_files` could not decode, or a file that
    is not regular (a symbolic link: git gives the text of its target, which
    the branch chooses, while ``uv``, ``pre-commit`` or npm follow it), is
    :class:`_Unreadable`.
    """
    if "\ufffd" in path:
        # own_files could not decode its name: git would not find it
        raise _Unreadable(path)
    data = pr_diff.read_file(root, commit, path)
    if data is None:
        return None
    if pr_diff.file_mode(root, commit, path) not in _REGULAR:
        raise _Unreadable(path)
    return data


def _parsed(root: Path, commit: str, path: str) -> Any:
    """``path`` at ``commit``, read as TOML or YAML by its name; ``None`` if absent.

    A symbolic link (:func:`_read`) and any failure of the parser (a syntax
    error, a ``RecursionError`` on a deep nesting, …) are :class:`_Unreadable`:
    the file comes from the branch.
    """
    data = _read(root, commit, path)
    if data is None:
        return None
    try:
        text = data.decode("utf-8")
        if path.endswith((".yaml", ".yml")):
            return yaml.load(text, Loader=_NoAliases)  # a SafeLoader, without aliases
        return tomllib.loads(text)
    except Exception:
        raise _Unreadable(path) from None


class _NoAliases(yaml.SafeLoader):
    """``yaml.SafeLoader`` without aliases: a few lines of anchors can expand to
    billions of values when they are turned into text."""

    def compose_node(self, parent: Any, index: Any) -> Any:  # pyright: ignore[reportIncompatibleMethodOverride]
        if self.check_event(yaml.AliasEvent):
            raise yaml.YAMLError("los alias de YAML no se admiten")
        return super().compose_node(parent, index)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]


def _toml(root: Path, commit: str, path: str) -> dict[str, Any] | None:
    document = _parsed(root, commit, path)
    if document is not None and not isinstance(document, dict):
        raise _Unreadable(path)
    return document  # pyright: ignore[reportUnknownVariableType]


_NAME = re.compile(r"\s*([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)")


def normalize(name: str) -> str:
    """A package name as PEP 503 compares it."""
    return re.sub(r"[-_.]+", "-", name).lower()


_EXTRAS = re.compile(r"\s*\[([^\]]*)\]")


def _requirement(text: Any) -> tuple[str, str, str] | None:
    """A requirement as (normalized name, its sorted extras, its direct URL).

    An extra brings packages of its own, and a direct URL another source: both
    are as new as a new name. The version is not compared.
    """
    if not isinstance(text, str):
        return None
    found = _NAME.match(text)
    if found is None:
        return None
    rest = text[found.end() :]
    extras = ""
    bracket = _EXTRAS.match(rest)
    if bracket is not None:
        names = {normalize(e.strip()) for e in bracket[1].split(",") if e.strip()}
        extras = ",".join(sorted(names))
        rest = rest[bracket.end() :]
    url = rest.split("@", 1)[1].split(";", 1)[0].strip() if "@" in rest else ""
    return normalize(found[1]), extras, url


def _requirements(document: Mapping[str, Any] | None) -> set[tuple[str, str, str]]:
    """Every requirement of ``pyproject.toml``, as :func:`_requirement` gives it."""
    if document is None:
        return set()
    lists: list[Any] = []
    project = document.get("project")
    if isinstance(project, dict):
        lists.append(project.get("dependencies"))  # pyright: ignore[reportUnknownMemberType]
        optional = project.get("optional-dependencies")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if isinstance(optional, dict):
            lists.extend(optional.values())  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    groups = document.get("dependency-groups")
    if isinstance(groups, dict):
        lists.extend(groups.values())  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    lists.append(_dig(document, "tool", "uv", "dev-dependencies"))
    found: set[tuple[str, str, str]] = set()
    for items in lists:
        if not isinstance(items, list):
            continue
        for item in items:  # pyright: ignore[reportUnknownVariableType]
            requirement = _requirement(item)
            if requirement is not None:
                found.add(requirement)
    return found


def _locked(document: Mapping[str, Any] | None) -> set[tuple[str, str]]:
    """Every package of ``uv.lock``, as (name, its source)."""
    if document is None:
        return set()
    packages = document.get("package")
    found: set[tuple[str, str]] = set()
    if not isinstance(packages, list):
        return found
    for package in packages:  # pyright: ignore[reportUnknownVariableType]
        if not isinstance(package, dict):
            continue
        name = package.get("name")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if isinstance(name, str):
            found.add((normalize(name), repr(package.get("source"))))  # pyright: ignore[reportUnknownMemberType]
    return found


def _named(files: list[str], name: str) -> list[str]:
    """``name`` at the root and every file of the own diff called ``name``."""
    return [name, *sorted(f for f in files if f.endswith("/" + name))]


LINKED_NAMES = ("pyproject.toml", "uv.lock", "uv.toml")
"""The files of dependencies of ``python-uv`` that ``uv`` reads where it finds them."""


def python_uv(root: Path, base: str, head: str, files: list[str]) -> list[str]:
    """New dependencies of the ``python-uv`` template.

    In ``pyproject.toml`` at the root and in every one of the own diff (the
    members of a workspace):

    - a requirement whose name, extras or direct URL are new (with ``uv run
      --frozen``, ``ci`` passes without the lock, and the next ``uv sync``
      installs it);
    - a change in ``[build-system]`` (``uv sync`` builds with that backend) or
      in ``[tool.uv]`` (sources, indexes, overrides, constraints…) that is
      still there at the head: taking one away adds nothing.

    And a package of a ``uv.lock`` whose name or source is new, and a
    ``uv.toml`` of the own diff that exists at the head.

    ``uv`` follows symbolic links, and git only gives the text of the target
    that the branch chose. So :class:`_Unreadable` is any link of the own diff
    (a folder linked as a workspace member adds one without a file of ours to
    read) and any link of the head's tree called like a file of dependencies,
    at any depth: one that ``main`` already has and the branch leaves alone
    still changes when the branch changes its target (#188).
    """
    for link in pr_diff.symlinks(root, head):
        if link in files or link.rpartition("/")[2] in LINKED_NAMES:
            raise _Unreadable(link)
    found: list[str] = []

    def add(name: str) -> None:
        if name not in found:
            found.append(name)

    for path in _named(files, "uv.lock"):
        old_lock, new_lock = _toml(root, base, path), _toml(root, head, path)
        for name in sorted({n for n, _ in _locked(new_lock) - _locked(old_lock)}):
            add(name)
    for path in _named(files, "pyproject.toml"):
        old, new = _toml(root, base, path), _toml(root, head, path)
        for name, _, _ in sorted(_requirements(new) - _requirements(old)):
            add(name)
        folder = path.removesuffix("pyproject.toml")
        for key in (("build-system",), ("tool", "uv")):
            now = _dig(new or {}, *key)
            if now is not None and _dig(old or {}, *key) != now:
                add(f"[{folder}{'.'.join(key)}]")
    for path in _named(files, "uv.toml")[1:] + (
        ["uv.toml"] if "uv.toml" in files else []
    ):
        if _toml(root, head, path) is not None:
            add(f"[{path}]")
    return found


def base_template(root: Path, base: str, head: str, files: list[str]) -> list[str]:
    """New dependencies of the ``base`` template, in ``.pre-commit-config.yaml``.

    Its hooks are downloaded and run on Pedro's machine: a new ``repo``, a new
    requirement (name, extras or URL) in the ``additional_dependencies`` of a
    hook, by its repo, ``id`` and ``language``, or a new hook of ``local`` or
    ``meta`` (``id``, ``language`` and ``entry``), shown as ``local/<id>``. A
    value that is not text is unreadable. A new ``rev`` is a new version, not
    a new dependency.
    """
    del files
    path = ".pre-commit-config.yaml"

    def text(value: Any) -> str:
        if value is None:
            return ""
        if not isinstance(value, str):
            raise _Unreadable(path)
        return value

    def entries(commit: str) -> dict[str, str]:
        """Each thing that brings code, as a key, with what the check shows."""
        document = _parsed(root, commit, path)
        if document is None:
            return {}
        items = document.get("repos") if isinstance(document, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if not isinstance(items, list):
            raise _Unreadable(path)
        found: dict[str, str] = {}
        for item in items:  # pyright: ignore[reportUnknownVariableType]
            if not isinstance(item, dict):
                raise _Unreadable(path)
            repo = text(item.get("repo"))  # pyright: ignore[reportUnknownMemberType]
            found[repo] = repo
            hooks = item.get("hooks") or []  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
            if not isinstance(hooks, list):
                raise _Unreadable(path)
            for hook in hooks:  # pyright: ignore[reportUnknownVariableType]
                if not isinstance(hook, dict):
                    raise _Unreadable(path)
                ident = text(hook.get("id"))  # pyright: ignore[reportUnknownMemberType]
                language = text(hook.get("language"))  # pyright: ignore[reportUnknownMemberType]
                where = f"{repo}\0{ident}\0{language}"
                if repo in ("local", "meta"):
                    entry = text(hook.get("entry"))  # pyright: ignore[reportUnknownMemberType]
                    found[f"{where}\0{entry}"] = f"{repo}/{ident}"
                extra = hook.get("additional_dependencies") or []  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
                if not isinstance(extra, list):
                    raise _Unreadable(path)
                for dependency in extra:  # pyright: ignore[reportUnknownVariableType]
                    name = text(dependency)
                    requirement = _requirement(name)
                    key = "\0".join(requirement) if requirement else name
                    found[f"{where}\0{key}"] = requirement[0] if requirement else name
        return found

    old = entries(base)
    new = entries(head)
    return sorted({shown for key, shown in new.items() if key not in old})


# ── npm (``typescript-node``, T-17 of the H2) ───────────────────────────────

NPM_MANIFEST = "package.json"
NPM_LOCK = "package-lock.json"
NPM_DEPENDENCIES = (
    "dependencies",
    "devDependencies",
    "optionalDependencies",
    "peerDependencies",
)
"""What npm installs from ``package.json`` (npm 7 and later installs the peers)."""
NPM_SETTINGS = (
    "scripts",
    "config",
    "overrides",
    "workspaces",
    "packageManager",
    "devEngines",
    "engines",
    "bundleDependencies",
    "bundledDependencies",
    "volta",
)
"""The keys of ``package.json`` that change what runs or how npm installs, and
``volta``, which chooses the Node of Pedro's machine."""
_NPM_LOCK_VERSIONS = (2, 3)
JSON_MAX_DEPTH = 64
"""The deepest nesting of objects and arrays a ``package.json`` or a lock may
have. Without it, how deep ``json`` gets depends on the C stack of the machine
(Python 3.14): the same file would be unreadable on one and read on another."""
_JSON_STRING = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"', re.DOTALL)
_JSON_BRACKET = re.compile(r"[\[\]{}]")
_RANGE = re.compile(r"[A-Za-z0-9 .^~<>=|*+-]*")
_ARCHIVE = re.compile(r".*\.(?:tgz|tar|tar\.gz)", re.IGNORECASE)
_TARBALL = re.compile(r"(https://[^/?#%]+/)([^?#%]+)/-/([A-Za-z0-9._+-]+)\.tgz")


def _json(root: Path, commit: str, path: str) -> Any:
    """``path`` at ``commit`` as JSON, the way npm reads it; ``None`` if absent.

    A BOM is fine (npm drops it). A repeated key, ``NaN`` or ``Infinity``,
    nesting deeper than :data:`JSON_MAX_DEPTH` or a symbolic link (whose text
    is the target the branch chose, while npm follows it) is
    :class:`_Unreadable` (:func:`_read`).
    """
    data = _read(root, commit, path)
    if data is None:
        return None

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        keys = [key for key, _ in items]
        if len(set(keys)) != len(keys):
            raise ValueError("una clave repetida")
        return dict(items)

    def constant(name: str) -> Any:
        raise ValueError(name)

    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise _Unreadable(path) from None
    if json_depth(text) > JSON_MAX_DEPTH:
        raise _Unreadable(path)
    try:
        return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    except Exception:
        raise _Unreadable(path) from None


def json_depth(text: str) -> int:
    """How deep the objects and arrays of ``text`` nest, brackets in strings aside.

    Counted on the text, before parsing, so that the limit is the same on every
    machine. Broken JSON gets a number too: :func:`json.loads` refuses it after.
    """
    deepest = depth = 0
    for bracket in _JSON_BRACKET.findall(_JSON_STRING.sub("", text)):
        if bracket in "[{":
            depth += 1
            deepest = max(deepest, depth)
        else:
            depth -= 1
    return deepest


def _npm_named(files: list[str], name: str) -> list[str]:
    """:func:`_named`, refusing ``name`` with other capitals in the own diff."""
    for path in files:
        last = path.rpartition("/")[2]
        if last != name and last.lower() == name:
            raise _Unreadable(path)
    return _named(files, name)


def _manifest(root: Path, commit: str, path: str) -> dict[str, Any] | None:
    """A ``package.json`` whose dependencies are all ``{name: text}``."""
    document = _json(root, commit, path)
    if document is None:
        return None
    if not isinstance(document, dict):
        raise _Unreadable(path)
    for key in NPM_DEPENDENCIES:
        value = document.get(key)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if value is None:
            continue
        if not isinstance(value, dict) or not all(
            isinstance(spec, str)
            for spec in value.values()  # pyright: ignore[reportUnknownVariableType, reportUnknownMemberType]
        ):
            raise _Unreadable(path)
    return document  # pyright: ignore[reportUnknownVariableType]


def npm_source(spec: str) -> str:
    """Where a dependency of ``package.json`` comes from: ``registro`` or itself.

    A range or a tag is the registry; anything else (``npm:`` aliases, git,
    ``user/repo``, URLs, ``file:``, ``link:``, ``workspace:``, a path or an
    archive such as ``x.tgz``) is its own source, so a change to it is new.
    """
    clean = spec.strip()
    if (
        _RANGE.fullmatch(spec)
        and not clean.startswith(".")
        and not _ARCHIVE.fullmatch(clean)
    ):
        return "registro"
    return spec


def _declared(document: Mapping[str, Any] | None) -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for key in NPM_DEPENDENCIES:
        for name, spec in ((document or {}).get(key) or {}).items():
            found.add((name, npm_source(spec)))
    return found


def _locked_npm(path: str, key: str, entry: Mapping[str, Any]) -> tuple[str, str]:
    """A package of ``package-lock.json`` as (its real name, its source)."""
    parts = key.split("/")
    if "node_modules" not in parts:
        return key, "carpeta"  # a folder of the repository: a workspace
    last = len(parts) - 1 - parts[::-1].index("node_modules")
    alias = entry.get("name")
    if alias is not None and not isinstance(alias, str):
        raise _Unreadable(path)
    real = alias or "/".join(parts[last + 1 :])
    resolved = entry.get("resolved")
    if resolved is None:
        return real, "enlace" if entry.get("link") else "empaquetado"
    if not isinstance(resolved, str):
        raise _Unreadable(path)
    if entry.get("link"):
        return real, f"enlace:{resolved}"
    version = entry.get("version")
    tarball = _TARBALL.fullmatch(resolved)
    if (
        tarball is not None
        and tarball[2] == real
        and isinstance(version, str)
        and tarball[3] == f"{real.rpartition('/')[2]}-{version}"
    ):
        return real, f"registro:{tarball[1]}"
    return real, resolved


def _lock(root: Path, commit: str, path: str) -> set[tuple[str, str]] | None:
    """Every package of a ``package-lock.json`` of version 2 or 3."""
    document = _json(root, commit, path)
    if document is None:
        return None
    if not isinstance(document, dict):
        raise _Unreadable(path)
    version = document.get("lockfileVersion")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    packages = document.get("packages")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if (
        type(version) is not int
        or version not in _NPM_LOCK_VERSIONS
        or not isinstance(packages, dict)
    ):
        raise _Unreadable(path)
    found: set[tuple[str, str]] = set()
    for key, entry in packages.items():  # pyright: ignore[reportUnknownVariableType]
        if not isinstance(entry, dict) or entry.get("hasShrinkwrap"):  # pyright: ignore[reportUnknownMemberType]
            raise _Unreadable(path)
        if key:
            found.add(_locked_npm(path, str(key), entry))  # pyright: ignore[reportUnknownArgumentType]
    return found


NPM_LINKED_NAMES = (NPM_MANIFEST, NPM_LOCK, "npm-shrinkwrap.json", ".npmrc")
"""The files that npm reads where it finds them: a link with one of these names, at
any depth, changes what npm installs when its target changes (#213)."""


def typescript_node(root: Path, base: str, head: str, files: list[str]) -> list[str]:
    """New dependencies of the ``typescript-node`` template.

    In ``package.json`` at the root and in every one of the own diff, a
    dependency (:data:`NPM_DEPENDENCIES`) whose name or source
    (:func:`npm_source`) is new. In ``package-lock.json`` at the root and in
    every one of the own diff, a package whose real name (its ``name``, for an
    alias) or source is new: the registry only for the tarball of that very
    name and version (which leaves no room for ``..``), anything else its
    whole ``resolved``. The version is not
    compared, as in ``python-uv``. Without ``package.json`` or its lock at the
    root of the head, the pull request holds.

    npm follows symbolic links (a folder linked as a workspace member adds one
    without a file of ours to read), and git only gives the text of the target that
    the branch chose. So, as in ``python-uv``, :class:`_Unreadable` is any link of
    the own diff and any link of the head's tree called like a file npm reads
    (:data:`NPM_LINKED_NAMES`), at any depth: one that ``main`` already has and the
    branch leaves alone still changes when the branch changes its target (#188, #213).
    """
    for link in pr_diff.symlinks(root, head):
        if link in files or link.rpartition("/")[2] in NPM_LINKED_NAMES:
            raise _Unreadable(link)
    found: list[str] = []

    def add(name: str) -> None:
        if name not in found:
            found.append(name)

    for path in _npm_named(files, NPM_LOCK):
        old, new = _lock(root, base, path), _lock(root, head, path)
        if new is None and path == NPM_LOCK:
            raise _Unreadable(path)
        for name in sorted({n for n, _ in (new or set()) - (old or set())}):
            add(name)
    for path in _npm_named(files, NPM_MANIFEST):
        old, new = _manifest(root, base, path), _manifest(root, head, path)
        if new is None and path == NPM_MANIFEST:
            raise _Unreadable(path)
        for name, _ in sorted(_declared(new) - _declared(old)):
            add(name)
    return found


def npm_settings(root: Path, base: str, head: str, files: list[str]) -> list[str]:
    """The keys of :data:`NPM_SETTINGS` that a ``package.json`` changes.

    At the root and in every one of the own diff, a key that is not what it was,
    also one taken away: without ``overrides`` a patched version can come back
    from the same registry, and without ``engines`` the Node pin goes. Shown as
    ``package.json[scripts]``.
    """
    found: list[str] = []
    for path in _npm_named(files, NPM_MANIFEST):
        old, new = _manifest(root, base, path), _manifest(root, head, path)
        for key in NPM_SETTINGS:
            if (old or {}).get(key) != (new or {}).get(key):
                found.append(f"{path}[{key}]")
    return found


READERS: dict[str, _Reader] = {
    "base": base_template,
    "python-uv": python_uv,
    "typescript-node": typescript_node,
}
"""The dependency reader of each stack template; one with none always holds."""
TEMPLATE_PATHS: dict[str, tuple[str, ...]] = {
    "typescript-node": (
        "**/.npmrc",
        "**/.node-version",
        "**/.nvmrc",
        "**/.tool-versions",
        "**/mise.toml",
        "**/.mise.toml",
        "**/npm-shrinkwrap.json",
        "**/node_modules/",
        "docs/specs/*/capturas/",
    ),
}
"""Paths a template protects, on top of ``rutas_protegidas``: ``.npmrc`` changes
what npm installs, and ``.node-version`` (the session and the CI), ``.nvmrc``,
``.tool-versions`` and ``mise.toml`` (version managers on Pedro's machine)
which Node runs outside the sandbox, npm would read a shrinkwrap instead of
the lock, a ``node_modules`` does not belong in the repository, and only the
closing brings captures."""
SETTINGS: dict[str, _Reader] = {"typescript-node": npm_settings}
"""What a template protects inside a file: :func:`npm_settings`."""


# ── The approval ────────────────────────────────────────────────────────────


def current_approval(
    client: GitHub, repo: str, root: Path, main: str, pull: dict[str, Any]
) -> Approval | None:
    """Pedro's approval that holds for the head of ``pull``; see the module."""
    number = pull["number"]
    sha: str = pull["head"]["sha"]
    owner = _dig(pull, "base", "repo", "owner")
    owner_id = _dig(owner, "id")
    if (
        _login(owner) != (repo.split("/")[0].lower(), "User")
        or type(owner_id) is not int
    ):
        return None  # an organisation, or an owner it cannot tell
    issue = client.get(f"repos/{repo}/issues/{number}")
    labels = _dig(issue, "labels")
    if not isinstance(labels, list) or not any(
        _dig(label, "name") == LABEL
        for label in labels  # pyright: ignore[reportUnknownVariableType]
    ):
        return None
    marks = [
        event
        for event in client.get_all(f"repos/{repo}/issues/{number}/events")
        if isinstance(event, dict)
        and event.get("event") in ("labeled", "unlabeled")  # pyright: ignore[reportUnknownMemberType]
        and _dig(event, "label", "name") == LABEL
    ]
    if not marks:
        return None
    try:
        marks.sort(key=lambda e: (_when(e.get("created_at")), _id(e.get("id"))))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType, reportUnknownLambdaType]
    except ValueError:
        return None
    last: dict[str, Any] = marks[-1]  # pyright: ignore[reportUnknownVariableType]
    actor = last.get("actor")
    if (
        last.get("event") != "labeled"
        or _login(actor) != (repo.split("/")[0].lower(), "User")
        or _dig(actor, "id") != owner_id
        or type(_dig(actor, "id")) is not int
    ):
        return None
    at = _when(last["created_at"])
    head = _head_at(client, repo, str(_dig(pull, "head", "ref")), at)
    if head is None:
        return None
    approval = Approval(last["id"], last["created_at"], head, kept=head != sha)
    if head == sha:
        return approval
    if not pr_diff.has_commit(root, head):
        return None
    if pr_diff.same_own_diff(root, main, head, sha):
        return approval
    return None


def _head_at(client: GitHub, repo: str, branch: str, at: datetime) -> str | None:
    """The head of ``branch`` right before ``at``: its last activity before it."""
    activity = [
        item
        for item in client.get_all(
            f"repos/{repo}/activity", {"ref": f"refs/heads/{branch}"}
        )
        if isinstance(item, dict)
    ]
    try:
        before = [
            (_when(item.get("timestamp")), _id(item.get("id")), item)  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
            for item in activity  # pyright: ignore[reportUnknownVariableType]
        ]
    except ValueError:
        return None
    before = [entry for entry in before if entry[0] < at]
    if not before:
        return None
    _at, _ident, latest = max(before, key=lambda entry: (entry[0], entry[1]))
    after = latest.get("after")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if latest.get("activity_type") not in _HEAD_CHANGES:  # pyright: ignore[reportUnknownMemberType]
        return None
    if not isinstance(after, str) or not _SHA.fullmatch(after):
        return None
    return after


def _when(value: Any) -> datetime:
    """An ISO 8601 time with its zone; anything else is a ``ValueError``."""
    if not isinstance(value, str):
        raise ValueError(value)
    moment = datetime.fromisoformat(value)
    if moment.tzinfo is None:
        raise ValueError(value)
    return moment


def _id(value: Any) -> int:
    if type(value) is not int:
        raise ValueError(value)
    return value


def _login(user: Any) -> tuple[str, Any] | None:
    """The login in lower case, with its type; ``None`` if it is not ASCII."""
    login = _dig(user, "login")
    if not isinstance(login, str) or not login.isascii():
        return None
    return login.lower(), _dig(user, "type")


def _dig(value: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return value  # pyright: ignore[reportUnknownVariableType]


# ── What ``politica`` writes ────────────────────────────────────────────────


class PolicyError(Exception):
    """A decision that cannot be applied, or an assignment GitHub ignored (exit 2)."""


_SAFE = re.compile(r"[A-Za-z0-9._/@+\[\]-]{1,200}")
SHOWN = 10
"""Paths or packages the check lists at most."""
_KEYS = (
    "accion",
    "pr",
    "sha",
    "main",
    "motivos",
    "rutas",
    "dependencias",
    "identidad",
    "aprobacion",
)
_APPROVAL_KEYS = ("evento", "fecha", "cabeza", "conservada")


def checked(data: Any) -> dict[str, Any]:
    """``data`` if it is a decision of :meth:`Decision.as_json`, coherent.

    The file comes from the step before, in the same job; still, nothing in it
    is used before it is checked, and its texts only go to the check through
    :func:`_shown`.
    """

    def bad(why: str) -> PolicyError:
        return PolicyError(f"la decisión no es válida: {why}")

    if not isinstance(data, dict) or list(data) != list(_KEYS):  # pyright: ignore[reportUnknownArgumentType]
        raise bad(f"tiene que tener exactamente {', '.join(_KEYS)}")
    action, number = data["accion"], data["pr"]
    if action not in (HOLD, PASS, NOTHING):
        raise bad(f"accion «{action}»")
    if type(number) is not int or number < 1:
        raise bad("pr")
    if not isinstance(data["main"], str) or not _SHA.fullmatch(data["main"]):
        raise bad("main")
    if action == NOTHING:
        if data["sha"] is not None or data["motivos"] or data["aprobacion"] is not None:
            raise bad("con nada no hay cabeza, motivos ni aprobación")
        return data  # pyright: ignore[reportUnknownVariableType]
    if not isinstance(data["sha"], str) or not _SHA.fullmatch(data["sha"]):
        raise bad("sha")
    found = data["motivos"]
    if (
        not isinstance(found, list)
        or any(r not in REASONS for r in found)  # pyright: ignore[reportUnknownVariableType]
        or len(set(found)) != len(found)  # pyright: ignore[reportUnknownArgumentType]
    ):
        raise bad("motivos")
    for key in ("rutas", "dependencias"):
        if not isinstance(data[key], list) or not all(
            isinstance(v, str)
            for v in data[key]  # pyright: ignore[reportUnknownVariableType]
        ):
            raise bad(key)
    identity = data["identidad"]
    if identity is not None and identity not in session_review.REFUSALS:
        raise bad("identidad")
    approval = data["aprobacion"]
    if approval is not None and (
        not isinstance(approval, dict)
        or list(approval) != list(_APPROVAL_KEYS)  # pyright: ignore[reportUnknownArgumentType]
        or type(approval["evento"]) is not int
        or not isinstance(approval["fecha"], str)
        or not isinstance(approval["cabeza"], str)
        or not _SHA.fullmatch(approval["cabeza"])
        or type(approval["conservada"]) is not bool
    ):
        raise bad("aprobacion")
    if (action == HOLD) != (bool(found) and approval is None):
        raise bad("la acción no casa con los motivos y la aprobación")
    return data  # pyright: ignore[reportUnknownVariableType]


def _shown(values: list[str]) -> list[str]:
    """At most :data:`SHOWN` values from the branch, only if they look harmless."""
    lines = [
        f"  - `{value}`"
        if _SAFE.fullmatch(value)
        else "  - (nombre con caracteres no admitidos)"
        for value in values[:SHOWN]
    ]
    if len(values) > SHOWN:
        lines.append(f"  - y {len(values) - SHOWN} más")
    return lines


def report(data: Mapping[str, Any]) -> tuple[str, str, str]:
    """The conclusion, title and summary of the check, written by the code."""
    lines: list[str] = []
    for reason in data["motivos"]:
        text = REASONS[reason]
        lines.append(f"- {text[:1].upper()}{text[1:]}.")
        if reason == PROTECTED:
            lines.extend(_shown(data["rutas"]))
        elif reason == NEW_DEPENDENCY:
            lines.extend(_shown(data["dependencias"]))
        elif reason == NO_IDENTITY and data["identidad"]:
            lines.append(f"  - {session_review.REFUSALS[data['identidad']]}")
    approval = data["aprobacion"]
    if data["accion"] == HOLD:
        lines += [
            "",
            f"Retenido hasta que Pedro ponga `{LABEL}` en la cabeza "
            f"`{data['sha'][:7]}`: un push nuevo lo vuelve a retener.",
        ]
        return "failure", "Retenido: necesita a Pedro", "\n".join(lines)
    if approval is None:
        return "success", "No necesita a Pedro", "Nada que aprobar en este PR."
    kept = (
        f", conservada: `{data['sha'][:7]}` solo trajo `main` sobre "
        f"`{approval['cabeza'][:7]}`"
        if approval["conservada"]
        else ""
    )
    lines += [
        "",
        f"Aprobado por Pedro con `{LABEL}` (evento {approval['evento']}{kept}).",
    ]
    return "success", "Aprobado por Pedro", "\n".join(lines)


UNKNOWN = (
    "failure",
    "Retenido: no se pudo calcular",
    "`politica` no pudo decidir sobre esta cabeza: el PR queda retenido. Mira el "
    "job en Actions; el siguiente evento del PR lo vuelve a calcular.",
)


def write_check(
    client: GitHub, repo: str, sha: str, conclusion: str, title: str, summary: str
) -> str:
    """Leave one ``politica`` of the App at ``sha``, with this conclusion.

    If the App already has one there, every one is updated (``PATCH``): GitHub
    does not document which of two checks with the same name counts. If not,
    it is created. Returns ``creado`` or ``actualizado``.
    """
    body: dict[str, Any] = {
        "status": "completed",
        "conclusion": conclusion,
        "output": {"title": title, "summary": summary},
    }
    existing = pr_diff.app_checks(client, repo, sha, CHECK)
    if not existing:
        client.post(
            f"repos/{repo}/check-runs", {"name": CHECK, "head_sha": sha, **body}
        )
        return "creado"
    for run in existing:
        ident = run.get("id")
        if type(ident) is not int:
            raise PolicyError(f"un check {CHECK} de la App sin id en {sha[:7]}")
        client.patch(f"repos/{repo}/check-runs/{ident}", body)
    return "actualizado"


def assign_owner(client: GitHub, repo: str, number: int) -> str:
    """Assign the pull request to the owner, and read it back.

    GitHub ignores in silence an assignment it does not allow, so what counts
    is what a read gives afterwards, again a few times if it lags (T-12).
    Returns ``ya-asignado`` or ``asignado``; raises :class:`PolicyError` if the
    owner is still not there.
    """
    owner = repo.split("/")[0]

    def has_owner(issue: Any) -> bool:
        assignees = _dig(issue, "assignees")
        return isinstance(assignees, list) and any(
            _login(person) == (owner.lower(), "User")
            for person in assignees  # pyright: ignore[reportUnknownVariableType]
        )

    def read() -> Any:
        return client.get(f"repos/{repo}/issues/{number}")

    if has_owner(read()):
        return "ya-asignado"
    client.post(f"repos/{repo}/issues/{number}/assignees", {"assignees": [owner]})
    if not has_owner(reread(client, read, has_owner)):
        raise PolicyError(
            f"GitHub ignoró la asignación de #{number} a {owner}: el token de la App "
            "no tiene permiso para asignar"
        )
    return "asignado"


def apply(client: GitHub, repo: str, data: Any) -> dict[str, Any]:
    """Write what a decision says: the check and, if it holds, the assignment."""
    decision = checked(data)
    if decision["accion"] == NOTHING:
        return {"check": None, "asignacion": None}
    conclusion, title, summary = report(decision)
    done = write_check(client, repo, decision["sha"], conclusion, title, summary)
    assigned = None
    if decision["accion"] == HOLD:
        assigned = assign_owner(client, repo, decision["pr"])
    return {"check": done, "conclusion": conclusion, "asignacion": assigned}
