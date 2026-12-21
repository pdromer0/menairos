"""The github layer of ``menairos entorno`` (hito-0.md 3.4).

First, the steps the rest depend on, before anything is written: the root is
the top of its git repo, the session is the owner's, the repository on GitHub
is the one of ``menairos.toml`` (and so is every URL of ``origin``) and its
``main`` is there. Then, the settings of
:mod:`menairos.environment.github_settings`.

Publishing (creating the repository with ``POST user/repos`` and the first
push) cannot be undone by the CLI, so it only happens when the layer is named
(``publish``), with the templates committed on ``main``; a repository that has
branches never gets a push. Visibility is never changed. The layer stops at a
first step that is not green and at any ``error``; a ``manual`` setting does
not stop it, because the settings do not depend on each other.
"""

import re
import shlex
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any

from menairos import github, spec_state, stacks
from menairos.environment import github_settings, local
from menairos.environment import repo as repo_module
from menairos.environment.core import (
    GREEN,
    Layer,
    Result,
    Step,
    System,
    automatic_in_actions,
    maker,
    write,
)
from menairos.github import ForbiddenRequest, GitHub, GitHubError
from menairos.schemas import apply_defaults

LAYER = github_settings.LAYER
RERUN = github_settings.RERUN
MAIN = repo_module.MAIN
MAIN_REF = f"refs/heads/{MAIN}"
PUSH = (
    "push",
    "--no-follow-tags",
    "--recurse-submodules=no",
    "-u",
    "origin",
    f"{MAIN_REF}:{MAIN_REF}",
)
"""Only ``main``, whatever ``push.followTags`` or ``push.recurseSubmodules`` say."""
WRITE_INTERVAL = 1.0
EMPTY_REPO = "Git Repository is empty."
SHOWN = 50
"""How many commits or files are listed before publishing."""

_GITHUB_URL = re.compile(
    r"(?:https://(?:(?P<user>[^/@:]+)@)?github\.com/|git@github\.com:"
    r"|ssh://git@github\.com/)(?P<repo>[^/]+/[^/]+?)(?:\.git)?/?",
    re.IGNORECASE,
)
_USERINFO = re.compile(r"((?:[A-Za-z+]+://)?)[^\s'\"«»]*@")


@dataclass
class Remote:
    """The project and its repository on GitHub, as the layer learns them."""

    root: Path
    config: Mapping[str, Any]
    system: System
    client: GitHub
    check_only: bool
    publish: bool
    roots: Sequence[Traversable]
    say: Callable[[str], None]
    user_id: int = 0
    private: bool = False
    origin: list[str] = field(default_factory=list[str])
    created: bool = False

    @property
    def repo(self) -> str:
        return self.config["proyecto"]["repo"]

    @property
    def base(self) -> str:
        return f"repos/{self.repo}"

    @property
    def wants_private(self) -> bool:
        return self.config["proyecto"]["visibilidad"] == "privado"

    def git(self, *args: str, timeout: float = 60) -> Result:
        return self.system.run(["git", *args], self.root, timeout)


def github_layer(
    root: Path,
    config: Mapping[str, Any],
    system: System,
    check_only: bool = False,
    publish: bool = False,
    roots: Sequence[Traversable] = (stacks.PACKAGE_ROOT,),
    notify: Callable[[str], None] | None = None,
    client: GitHub | None = None,
) -> Layer:
    """The github layer; ``publish`` allows creating the repo and the first push."""
    remote = Remote(
        system.resolve(root),
        apply_defaults("menairos", config),
        system,
        client or GitHub(write_interval=WRITE_INTERVAL, read_only=check_only),
        check_only,
        publish,
        roots,
        notify or (lambda _: None),
    )
    first: list[tuple[str, Callable[[], Step]]] = [
        ("raíz", partial(root_step, remote)),
        ("sesión", partial(session_step, remote)),
        ("repo", partial(repo_step, remote)),
        ("main en GitHub", partial(main_step, remote)),
    ]
    names = [name for name, _ in first]
    names += [setting.name for setting in github_settings.SETTINGS]
    if automatic_in_actions(remote.config):
        names.append("credenciales del automático")
    names.append(github_settings.APP)
    layer = Layer(LAYER)
    for name, run in first:
        layer.steps.append(_guarded(name, run))
        if layer.steps[-1].state not in GREEN:
            layer.not_run = names[len(layer.steps) :]
            return layer
    target = github_settings.Target(
        remote.client,
        remote.repo,
        remote.user_id,
        remote.private,
        check_only,
        automatic_in_actions(remote.config),
    )
    for setting in github_settings.SETTINGS:
        layer.steps.append(github_settings.run_setting(setting, target))
        if layer.steps[-1].state == "error" or (
            setting.name == "ruleset"
            and layer.steps[-1].detail.startswith(github_settings.APP_MISSING)
        ):
            layer.not_run = names[len(layer.steps) :]
            return layer
    if target.automatic:
        step = github_settings.run_setting(
            github_settings.Setting(
                "credenciales del automático", github_settings.automatic_credentials
            ),
            target,
        )
        layer.steps.append(step)
        if step.state == "error":
            layer.not_run = [github_settings.APP]
            return layer
    layer.steps.append(github_settings.app_step(remote.repo))
    return layer


def _guarded(name: str, run: Callable[[], Step]) -> Step:
    """Run a first step; a failed call to GitHub is an ``error``."""
    try:
        return run()
    except GitHubError as error:
        return maker(LAYER, name)("error", github_settings.failure(error))
    except ForbiddenRequest as error:
        return maker(LAYER, name)("error", str(error))


def root_step(remote: Remote) -> Step:
    """The root is the top of its own git repo."""
    make = maker(LAYER, "raíz")
    found, problem = repo_module.git_root(remote.root, remote.system)
    if problem is not None:
        return make("error", problem)
    if not found:
        return make(
            "manual",
            "la carpeta no es un repo de git: si el proyecto ya está en GitHub, "
            "clónalo y trabaja en el clon; si es nuevo, prepáralo con la orden",
            repo_module.RERUN,
        )
    return make("ok", str(remote.root))


def session_step(remote: Remote) -> Step:
    """The session is the owner's: the ruleset lets its user bypass it."""
    make = maker(LAYER, "sesión")
    if remote.system.which(github.PROGRAM) is None:
        return make("manual", "falta la CLI de GitHub (lo dice la capa local)")
    session = local.session_step(remote.system)
    if session.state not in GREEN:
        return make(session.state, session.detail, session.order)
    user = remote.client.get("user")
    login, user_id = user.get("login"), user.get("id")
    owner = remote.repo.split("/")[0]
    if not isinstance(login, str) or not isinstance(user_id, int):
        return make("error", "GitHub no dice quién es el usuario de la sesión")
    if login.lower() != owner.lower():
        return make(
            "error",
            f"la sesión es de «{login}» y el repo es de «{owner}»: la excepción del "
            "ruleset sería para quien no es el dueño (los repos de una organización "
            "aún no se admiten)",
        )
    remote.user_id = user_id
    return make("ok", login)


# ── The repository ──────────────────────────────────────────────────────────


def repo_step(remote: Remote) -> Step:
    """The repository of ``menairos.toml``, created if it is not there."""
    make = maker(LAYER, "repo")
    problem = read_origin(remote)
    if problem is not None:
        return make("error", problem)
    data = find_repo(remote)
    if data is not None:
        return check_repo(remote, data, "ok")
    if remote.origin:
        return make(
            "manual",
            f"«{remote.repo}» no está en GitHub y origin ya apunta a él: ¿se borró, o "
            "la sesión no tiene acceso? Si hay que crearlo otra vez, quita origin y "
            "repite la orden",
            "git remote remove origin",
        )
    blocked = publication_step(remote, "repo", f"«{remote.repo}» no está en GitHub")
    if blocked is not None:
        return blocked
    name = remote.repo.split("/")[1]
    remote.client.post("user/repos", {"name": name, "private": remote.wants_private})
    remote.created = True
    data = github_settings.reread(
        remote.client, lambda: find_repo(remote), lambda found: found is not None
    )
    if data is None:
        return make(
            "error",
            f"GitHub creó «{remote.repo}» y aún no lo muestra: repite la orden, que "
            "sigue desde ahí",
        )
    return check_repo(remote, data, "hecho")


def find_repo(remote: Remote) -> dict[str, Any] | None:
    """The repository as GitHub gives it; ``None`` if it is not there."""
    try:
        return remote.client.get(remote.base)
    except GitHubError as error:
        if error.status == 404:
            return None
        raise


def check_repo(remote: Remote, data: Mapping[str, Any], state: str) -> Step:
    """It is the right repository, and the session can change its settings."""
    make = maker(LAYER, "repo")
    full_name = str(data.get("full_name"))
    if full_name.lower() != remote.repo.lower():
        return make(
            "error",
            f"en GitHub, «{remote.repo}» ahora es «{full_name}»: corrige proyecto.repo "
            "en menairos.toml",
        )
    if data.get("archived") is not False:
        return make("error", f"«{full_name}» está archivado")
    permissions: Any = data.get("permissions")
    if not isinstance(permissions, dict) or permissions.get("admin") is not True:  # pyright: ignore[reportUnknownMemberType]
        return make("error", f"la sesión no puede cambiar los ajustes de {full_name}")
    private = data.get("private")
    if private is not remote.wants_private:
        there = "privado" if private else "público"
        wanted = "privado" if remote.wants_private else "público"
        return make(
            "manual",
            f"«{full_name}» es {there} en GitHub y {wanted} en menairos.toml. menairos "
            "no cambia la visibilidad: corrige la que esté mal",
        )
    remote.private = private is True
    return make(state, f"{full_name}, {'privado' if remote.private else 'público'}")


def read_origin(remote: Remote) -> str | None:
    """Read every URL of ``origin``; returns the problem, if any.

    ``get-url`` without ``--all`` only shows the first URL, but a push goes to
    all of them.
    """
    remote.origin = []
    listed = remote.git("remote")
    if listed.code != 0:
        return f"git no da sus remotos: {listed.tail()}"
    if "origin" not in listed.out.split():
        return None
    urls: list[str] = []
    for push in ((), ("--push",)):
        found = remote.git("remote", "get-url", *push, "--all", "origin")
        if found.code != 0 or not found.out.strip():
            return f"git no da las URL de origin: {found.tail()}"
        urls += found.out.splitlines()
    for url in urls:
        match = _GITHUB_URL.fullmatch(url)
        if match is None or match["repo"].lower() != remote.repo.lower():
            return (
                f"origin apunta a «{redact(url)}», que no es «{remote.repo}» en GitHub"
            )
    remote.origin = urls
    return None


def origin_user_problem(remote: Remote) -> str | None:
    """Another user in a URL of ``origin``: it may be a token, and for that user
    the GitHub CLI would not give git its credential. It only matters to push.
    """
    owner = remote.repo.split("/")[0]
    for url in remote.origin:
        match = _GITHUB_URL.fullmatch(url)
        user = match["user"] if match is not None else None
        if user is not None and user.lower() != owner.lower():
            return (
                f"origin apunta a «{redact(url)}», con un usuario que no es «{owner}». "
                f"Cámbiala con: git remote set-url origin {origin_url(remote)}"
            )
    return None


def redact(text: str) -> str:
    """``text`` without what comes before an ``@`` in each word, but the scheme.

    It may be a token, also with another ``@`` or a ``/`` inside.
    """
    return _USERINFO.sub(r"\1…@", text)


# ── main ────────────────────────────────────────────────────────────────────


def main_step(remote: Remote) -> Step:
    """``main`` is on GitHub; it is only pushed to an empty repository."""
    make = maker(LAYER, "main en GitHub")
    state = "ok"
    if first_is_empty(remote):
        blocked = publication_step(remote, "main en GitHub", "el repo está vacío")
        if blocked is not None:
            return blocked
        problem = push_main(remote)
        if problem is not None:
            return make("error", problem)
        if github_settings.reread(
            remote.client, lambda: is_empty(remote), lambda empty: not empty
        ):
            return make("error", "tras el push, GitHub no muestra la rama: repite")
        state = "hecho"
    elif not remote.origin:
        return make(
            "manual",
            f"«{remote.repo}» ya tiene ramas en GitHub y aquí no hay origin: clónalo y "
            "trabaja en el clon o, si esta carpeta es la misma historia, enlázala y "
            "compara (menairos no sube nada a un repo con ramas)",
            f"git remote add origin {origin_url(remote)} && git fetch origin",
        )
    if state == "hecho":
        # An empty repository may announce another one until it gets main.
        branch = github_settings.reread(
            remote.client, lambda: default_branch(remote), lambda name: name == MAIN
        )
    else:
        branch = default_branch(remote)
    if branch != MAIN:
        return make(
            "manual", f"la rama por defecto en GitHub es «{branch}», y no {MAIN}"
        )
    return make(state, "subida" if state == "hecho" else "es la rama por defecto")


def first_is_empty(remote: Remote) -> bool:
    """:func:`is_empty`; a repository just created may still answer with a 404."""
    if not remote.created:
        return is_empty(remote)
    return github_settings.reread(
        remote.client, lambda: is_empty(remote), lambda _: True
    )


def default_branch(remote: Remote) -> Any:
    return remote.client.get(remote.base).get("default_branch")


def is_empty(remote: Remote) -> bool:
    """Whether the repository on GitHub has no branches."""
    try:
        return not remote.client.get(f"{remote.base}/branches", {"per_page": 1})
    except GitHubError as error:
        if error.status == 409 and github_settings.said(error) == EMPTY_REPO:
            return True
        raise


def origin_url(remote: Remote) -> str:
    return f"https://github.com/{remote.repo}.git"


def push_main(remote: Remote) -> str | None:
    """Add ``origin`` if it is missing and push ``main``; returns the problem.

    Nothing has to be undone after a failure: the next run finds the
    repository still empty and goes on from there.
    """
    # Read again: it decides where main is published.
    problem = read_origin(remote)
    if problem is None and not remote.origin:
        added = write(
            remote.check_only,
            lambda: remote.git("remote", "add", "origin", origin_url(remote)),
        )
        if added.code != 0:
            return f"git remote add falló: {redact(added.tail())}"
        problem = read_origin(remote)
    problem = problem or origin_user_problem(remote)
    if problem is not None:
        return problem
    remote.say(f"subiendo {MAIN} a {remote.repo}…")
    pushed = write(
        remote.check_only,
        lambda: remote.git(*github.GIT_CREDENTIAL, *PUSH, timeout=900),
    )
    if pushed.code != 0:
        return f"git push falló (repetir la orden lo completa): {redact(pushed.tail())}"
    return None


# ── Before publishing ───────────────────────────────────────────────────────


def publication_step(remote: Remote, name: str, reason: str) -> Step | None:
    """What has to be done before publishing; ``None`` if it can be done now."""
    make = maker(LAYER, name)
    keys = _public_with_keys(remote, make)
    if keys is not None:
        return keys
    branch = remote.git("symbolic-ref", "-q", "--short", "HEAD").out.strip()
    has_main = remote.git("rev-parse", "-q", "--verify", MAIN_REF).code == 0
    if not has_main:
        if remote.git("rev-parse", "-q", "--verify", "HEAD").code == 0:
            detail = f"{reason} y aquí no hay rama {MAIN}, que es la que se sube"
            return make("manual", detail, f"git switch -c {MAIN}")
        detail = f"{reason} y aquí no hay ningún commit que subir"
        return make("manual", detail, repo_module.RERUN)
    if branch != MAIN:
        here = f"la rama «{branch}»" if branch else "un HEAD separado"
        detail = f"{reason} y aquí estás en {here}: solo se publica {MAIN}"
        return make("manual", detail, f"git switch {MAIN}")
    try:
        pending = uncommitted(remote)
    except stacks.StackError as error:
        problems = "; ".join(error.problems)
        return make("error", f"no se pueden componer las plantillas: {problems}")
    if pending:
        detail = (
            f"{reason}, y antes de publicarlo menairos.toml y las plantillas tienen "
            f"que estar en un commit de {MAIN}: sin ellas no hay CI, y después {MAIN} "
            "solo cambia por un PR"
        )
        lists = {"sin_commit": pending}
        # A missing file cannot be added, and adding a deleted one deletes it.
        missing = [p for p in pending if not (remote.root / p).is_file()]
        if missing:
            lists["faltan"] = missing
            detail += ". Antes, escribe los que faltan con la orden"
            # The repo layer stops at a conflict, before uv sync writes it.
            only_lock = missing == [repo_module.LOCK]
            order = "uv lock" if only_lock else repo_module.RERUN
            return make("manual", detail, order, lists=lists)
        paths = shlex.join(pending)
        message = shlex.quote(repo_module.FIRST_COMMIT)
        # With the paths, the commit leaves out whatever else is staged.
        order = f"git add -- {paths} && git commit -m {message} -- {paths}"
        return make("manual", detail, order, lists=lists)
    if remote.publish and not remote.check_only:
        return None
    return unpublished_step(remote, name, reason)


def _public_with_keys(remote: Remote, make: Callable[..., Step]) -> Step | None:
    """An ``error`` if a public repo would be created or pushed to while the state of
    ``/crear-spec`` says the history of the MVP is not ``limpio``; nothing is written.

    What was deleted after a commit is published with the repo, a history that
    could not be checked may hold keys, and publishing cannot be undone (hito-0.md
    4.6). Without the state, or without ``[mvp]``, there is nothing to ask. A state
    that cannot be read cannot be trusted either.
    """
    if remote.wants_private:
        return None
    try:
        blocker = spec_state.public_blocker(remote.root)
    except spec_state.StateError as error:
        return make(
            "error",
            "no se puede comprobar si el MVP tiene claves en su historia "
            f"({error}): no se publica un repo público sin saberlo",
        )
    if blocker is None:
        return None
    return make(
        "error",
        f"«{remote.repo}» se publicaría como público, pero "
        + spec_state.why_not_public(blocker)
        + ". No se escribe nada en GitHub",
    )


def uncommitted(remote: Remote) -> list[str]:
    """What has to be on ``main`` and is missing from HEAD or changed since.

    It is ``menairos.toml``, the template files and, with uv, ``uv.lock``. The
    examples are not: once committed they are the project's, which may delete
    them (#175).
    """
    files = stacks.compose(remote.config, remote.roots)
    composed = ["menairos.toml", *(p for p, f in files.items() if not f.example_of)]
    if "python-uv" in remote.config["stack"]["plantillas"]:
        composed.append(repo_module.LOCK)
    committed = _paths(remote.git("ls-tree", "-r", "--name-only", "-z", "HEAD"))
    diff = remote.git("diff", "--name-only", "-z", "HEAD", "--", *composed)
    if diff.code != 0:
        return composed  # it cannot be known: nothing is published
    changed = _paths(diff)
    return [path for path in composed if path not in committed or path in changed]


def _paths(result: Result) -> list[str]:
    return [path for path in result.out.split("\0") if path]


def unpublished_step(remote: Remote, name: str, reason: str) -> Step:
    """What would be published, so that the user can look at it first."""
    commits = remote.git("log", "--format=%h %s", MAIN_REF).out.splitlines()
    files = _paths(remote.git("ls-tree", "-r", "--name-only", "-z", MAIN_REF))
    kind = "privado" if remote.wants_private else "público"
    detail = (
        f"{reason}: se publicaría como {kind} (commits: {len(commits)}; ficheros: "
        f"{len(files)}). Revísalos antes, porque menairos no puede borrar lo "
        "publicado; solo se publica con la orden"
    )
    lists = {"commits": _first(commits), "ficheros": _first(files)}
    step = maker(LAYER, name)("manual", detail, RERUN, lists=lists)
    if not remote.wants_private and len(commits) > 1:
        step.warnings.append(
            "va a ser público y ya tiene historia: pasa antes gitleaks por todos sus "
            "commits (también se publica lo que se borró después)"
        )
    return step


def _first(items: Sequence[str]) -> list[str]:
    if len(items) <= SHOWN:
        return list(items)
    return [*items[:SHOWN], f"… y {len(items) - SHOWN} más"]
