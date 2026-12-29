"""``menairos contexto N``: all a session needs about a task (hito-0.md 5.3).

:func:`build_context` reads ``menairos.toml``, the issue, its «blocked by»
relations and its comments (only with ``GET``), the task's entry in the
milestone's YAML, found by the hidden marker, and the linked sections of the
specification.

Only issues and comments whose author is the owner of ``proyecto.repo`` or the
App reach the output (ADR 0014), by :func:`is_trusted`; of the App's comments,
only those with its mark (:func:`menairos.app_comments.read_mark`, T-03). GitHub
gives the author, not who edited the text later, so an edit by somebody with
permission on the repository is not seen. Of an ignored comment nothing comes
out but the count. No text of a blocking issue comes out either, because
anyone may have written it.

An error stops the task (exit code 1 in the CLI). All the reasons found come
out together, and the long texts (the body, the comments and the
specification) are withheld: Claude Code cuts the middle out of the long
output of a command that fails, and the reason could be lost. In the output,
``None`` means «not given».
"""

import os
import posixpath
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from menairos import (
    annex,
    app_comments,
    labels,
    markdown,
    stacks,
    task_files,
    third_party,
)
from menairos.environment.github_settings import APP_BOT_ID, APP_ID, APP_NAME
from menairos.github import API_ROOT, ForbiddenRequest, GitHub, GitHubError
from menairos.inert_keys import inert_keys
from menairos.models import COMMAND_MODES, cap_effort, launch_command, model_choice
from menairos.schemas import apply_defaults, load_document
from menairos.session_place import (
    ACTIONS_VARIABLE as ACTIONS_VARIABLE,
)
from menairos.session_place import CLOUD, LOCAL, place
from menairos.session_place import (
    CLOUD_VARIABLE as CLOUD_VARIABLE,
)
from menairos.spec_publication import Item, notice
from menairos.spec_validation import (
    CONFIG_FILE,
    UsageError,
    load_required,
    read_markdown,
    target_problem,
)
from menairos.task_issues import (
    Marker,
    changed_parts,
    edited_by_hand,
    find_markers,
    normalize_body,
    render,
)

APP_LOGIN = f"{APP_NAME}[bot]"
"""The login of the App's bot user; :func:`is_app` checks its id too."""


SPEC_MAX = 20_000
"""Characters of specification given as text, all the sections together.

Claude Code shows inline up to some 30,000 characters of a command's output;
the rest is for the issue, the comments and the JSON itself."""

REVIEWING_STATES = ("activo", "piloto")
"""The states of ``modulos.revisor_plan`` in which the reviewer runs."""


@dataclass
class Context:
    """The context of a task; ``None`` is something not given.

    ``warnings`` and ``errors`` have a ``codigo`` and a ``mensaje``.
    """

    repo: str
    issue: Item | None = None
    task: Item | None = None
    dependencies: list[Item] | None = None
    comments: Item | None = None
    specification: list[Item] | None = None
    mode: Item | None = None
    environment: Item | None = None
    drift: Item | None = None
    models: Item | None = None
    review: Item | None = None
    escalation: Item | None = None
    """The escalation in force and Pedro's answer (T-14, :func:`escalation_item`)."""
    attempts: Item | None = None
    """The policy of attempts for the next ``implementar`` (T-16,
    :mod:`menairos.attempts`); ``None`` if the task has an open pull request."""
    continuation: Item | None = None
    """Where the next ``implementar`` starts from (#212,
    :meth:`_Builder._continuation`); ``None`` with no saved branch and no branch
    on GitHub, or with an open pull request."""
    warnings: list[Item] = field(default_factory=list[Item])
    errors: list[Item] = field(default_factory=list[Item])

    @property
    def ok(self) -> bool:
        """True if the task can go on (warnings do not count)."""
        return not self.errors

    def withhold_texts(self) -> None:
        """Take the long texts out."""
        if self.issue is not None:
            self.issue["cuerpo"] = None
        self.comments = None
        self.specification = None
        self.escalation = None


CONTINUES, AHEAD, GONE, REWRITTEN, UNRECORDED = (
    "continua",
    "avanzada",
    "borrada",
    "reescrita",
    "sin-registro",
)
"""The states of ``continuacion`` (#212)."""


class ContinuationUnreadable(UsageError):
    """GitHub did not say where the task's branch is: ``contexto`` exits with 2.

    Never taken for a branch that is gone: the session would redo the work from
    ``main``.
    """


def is_trusted(item: Any, owner: str) -> bool:
    """Whether ``item`` (an issue, comment, pull request or review, as GitHub
    gives it) was written by the owner or by the App (:func:`is_app`).

    It takes the whole object, not its ``user``: the App's id may be only in its
    ``performed_via_github_app``. The owner is its whole login, whatever its
    case, with type ``User``.
    """
    return is_app(item) or _login(_field(item, "user")) == (owner.lower(), "User")


def is_app(item: Any) -> bool:
    """Whether ``item`` (an issue, comment, pull request or review) is the App's.

    Its ``user`` has the App's login, whatever its case, and type ``Bot``, and
    either that user's ``id`` is the bot's or the item's
    ``performed_via_github_app.id`` is the App's (hito-1.md 1.3). The name of a
    deleted App can be taken by another one, whose bot has the same login and
    another id. The ids are compared as integers only (``True`` and
    ``362780672.0`` are not ids).
    """
    user = _field(item, "user")
    if _login(user) != (APP_LOGIN, "Bot"):
        return False
    via = _field(item, "performed_via_github_app")
    return _is_id(_field(user, "id"), APP_BOT_ID) or _is_id(_field(via, "id"), APP_ID)


def _field(value: Any, key: str) -> Any:
    """``value[key]`` if ``value`` is a dict, or ``None``."""
    return value.get(key) if isinstance(value, dict) else None  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]


def _login(user: Any) -> tuple[str, Any] | None:
    """The login of ``user`` in lower case, with its type; ``None`` if unusable.

    A login that is not ASCII is refused first: lower-casing could turn it into
    another one (the Kelvin sign becomes ``k``). ``None``, which GitHub's schema
    allows for a deleted user, is nobody.
    """
    login = _field(user, "login")
    if not isinstance(login, str) or not login.isascii():
        return None
    return login.lower(), _field(user, "type")


def _is_id(value: Any, expected: int) -> bool:
    return type(value) is int and value == expected


def build_context(
    root: Path,
    number: int,
    *,
    mode: str | None = None,
    client: GitHub | None = None,
    environ: Mapping[str, str] | None = None,
) -> Context:
    """The context of issue ``number`` of ``proyecto.repo``.

    ``mode`` is the one asked for in the command (``--modo``): it goes before
    the issue's label, the task's mode and ``modo.defecto``.

    Raises :class:`menairos.spec_validation.UsageError` (exit code 2 in the CLI)
    if ``menairos.toml`` or the YAML of the task's milestone is missing or
    invalid. A failed call to GitHub is one of the ``errors``.
    """
    if not root.is_dir():
        raise UsageError(f"la raíz «{root}» no existe o no es una carpeta")
    root = Path(os.path.normpath(root))  # as validate_spec does
    config = apply_defaults("menairos", load_required(root, CONFIG_FILE, "menairos"))
    context = Context(config["proyecto"]["repo"])
    builder = _Builder(
        context,
        root,
        config,
        mode,
        client if client is not None else GitHub(read_only=True),
        os.environ if environ is None else environ,
    )
    try:
        builder.run(number)
    except GitHubError as error:
        context.errors.append(notice("github", error.message))
    except ForbiddenRequest as error:
        message = f"La CLI rechazó una petición antes de enviarla: {error}"
        context.errors.append(notice("github", message))
    if not context.ok:
        context.withhold_texts()
    return context


def read_comments(
    client: GitHub, repo: str, number: int, listed: Sequence[Any] | None = None
) -> Item:
    """The trusted comments of an issue, and how many others were ignored.

    A comment of the App counts as somebody else's unless it starts with its
    mark (hito-1.md 1.3): the App writes nothing else in an issue. ``listed``
    are the issue's comments, if they were already read.
    """
    owner = repo.split("/")[0]
    trusted: list[Item] = []
    ignored = 0
    if listed is None:
        listed = list(client.get_all(f"repos/{repo}/issues/{number}/comments"))
    for comment in listed:
        if not is_trusted(comment, owner) or (
            is_app(comment) and app_comments.read_mark(comment.get("body")) is None
        ):
            ignored += 1
            continue
        trusted.append(
            {
                "autor": comment["user"]["login"],
                "fecha": comment["created_at"],
                "url": comment["html_url"],
                "texto": normalize_body(comment.get("body")),
            }
        )
    return {"validos": trusted, "ignorados": ignored}


def escalation_item(
    client: GitHub, repo: str, number: int, listed: Sequence[Any]
) -> Item | None:
    """The escalation in force of an issue and Pedro's answer, for the session.

    ``None`` with no escalation. The answer (R-12, :mod:`menairos.escalation`)
    goes apart from the comments, marked as Pedro's: it is the only thing the
    session may take as his decision, and only with ``respondido``. With
    ``editada`` the answer comes without its text: it was edited after the
    label was taken off, so it is not taken. If what is needed cannot be read,
    the state is ``ilegible``: the session does not decide, it asks again.
    """
    from menairos import escalation as esc  # it reads is_app from this module

    try:
        found = esc.escalations(listed)
    except esc.EscalationError:
        return {**_NO_ESCALATION, "estado": esc.UNREADABLE}
    if not found:
        return None
    newest, mark = found[-1]
    item: Item = {
        "estado": esc.UNREADABLE,
        "comentario": {
            "id": newest.get("id"),
            "url": newest.get("html_url"),
            "fecha": newest.get("created_at"),
            "papel": mark.role,
            "intento": mark.attempt,
        },
        "textos": _escalation_texts(newest.get("body")),
        "retirada": None,
        "respuesta": None,
    }
    try:
        current = esc.current(esc.read(client, repo, number, comments=listed))
    except esc.EscalationError, GitHubError:
        return item
    if current is None or current.id != newest.get("id"):
        return item  # cannot be, but it fails closed
    item["estado"] = current.state
    item["retirada"] = current.removal
    answer = current.answer
    if answer is not None and current.state in (esc.ANSWERED, esc.EDITED):
        item["respuesta"] = {
            "autor": repo.split("/")[0],
            "id": answer.id,
            "url": answer.url,
            "fecha": answer.created_at,
            "editado_en": answer.updated_at,
            "texto": normalize_body(answer.body)
            if current.state == esc.ANSWERED
            else None,
        }
    return item


_NO_ESCALATION: Item = {
    "comentario": None,
    "textos": None,
    "retirada": None,
    "respuesta": None,
}


def _escalation_texts(body: Any) -> Item:
    """The texts of an escalation comment, by name, as the App cut them."""
    texts = app_comments.texts(normalize_body(body if isinstance(body, str) else ""))
    options: list[Item] = []
    for letter in app_comments.LETTERS:
        text = texts.get(f"opcion_{letter.lower()}")
        if text is None:
            break
        options.append(
            {
                "letra": letter,
                "texto": text,
                "consecuencia": texts.get(f"consecuencia_{letter.lower()}"),
            }
        )
    return {
        "pregunta": texts.get("pregunta"),
        "opciones": options,
        "recomendacion": texts.get("recomendacion"),
        "contexto": texts.get("contexto"),
    }


class _Builder:
    def __init__(
        self,
        context: Context,
        root: Path,
        config: Mapping[str, Any],
        asked_mode: str | None,
        client: GitHub,
        environ: Mapping[str, str],
    ) -> None:
        self.out = context
        self.root = root
        self.config = config
        self.asked_mode = asked_mode
        self.client = client
        self.environ = environ
        self.repo = context.repo
        self._pull_open: bool | None = None

    def run(self, number: int) -> None:
        for _key, message in inert_keys(
            self.config, load_document(self.root / CONFIG_FILE).get("modulos", {})
        ):
            self._warn("clave-sin-efecto", message)
        path = f"repos/{self.repo}/issues/{number}"
        issue: dict[str, Any] = self.client.get(path)
        if not self._issue(issue):
            return
        body = normalize_body(issue.get("body"))
        tasks_file, task = self._task(body)
        # What needs no call goes first: a failed one must not hide its reasons.
        names = [label["name"] for label in issue["labels"]]
        self._mode(names, task)
        if task is not None or not find_markers(body):
            # Otherwise the marker does not say which task it is.
            self._models(number, names, task)
        self._environment(task)
        self._third_party(number, task)
        self._specification(tasks_file, task)
        self._dependencies(self.client.get_all(f"{path}/dependencies/blocked_by"))
        if self.out.ok:
            listed = list(self.client.get_all(f"{path}/comments"))
            self.out.comments = read_comments(self.client, self.repo, number, listed)
            self.out.escalation = escalation_item(
                self.client, self.repo, number, listed
            )
            self._attempts(number, listed)
            self._continuation(listed)

    def _attempts(self, number: int, listed: Sequence[Any]) -> None:
        """The policy of attempts, and the model of this attempt (T-16).

        Only while the task has no open pull request of its branch: that is
        when ``implementar`` is launched. With one, the sessions are
        ``corregir`` and ``revisar``, whose attempts the rounds count
        (:mod:`menairos.pr_rounds`) and which keep their model. A failed
        attempt moves ``modelo.implementacion`` one step up the ladder; a
        policy that waits or escalates leaves it and warns.
        """
        from menairos import attempts  # lazy: it reads is_app from this module

        task, models = self.out.task, self.out.models
        if task is None or models is None:
            return
        if self._own_pull(str(task["rama"])):
            return
        try:
            found = attempts.read(
                self.client,
                self.repo,
                number,
                milestone=task["hito"],
                task=task["id"],
                comments=listed,
            )
        except attempts.AttemptsError as error:
            self._warn("intentos-ilegibles", f"no se cuentan los intentos: {error}")
            return
        verdict = attempts.decide(found, models["implementacion"])
        self.out.attempts = verdict.as_json()
        if verdict.action == attempts.LAUNCH and verdict.step is not None:
            models["implementacion"] = {
                "modelo": verdict.step.model,
                "esfuerzo": verdict.step.effort,
            }
        else:
            self._warn(
                "intentos-agotados"
                if verdict.action == attempts.ESCALATE
                else "intentos-en-espera",
                f"la política de intentos dice «{verdict.action}» "
                f"({verdict.reason}; {verdict.failures} de {attempts.ATTEMPTS} "
                "intentos fallidos): ninguna sesión automática sigue sin Pedro",
            )

    def _own_pull(self, branch: str) -> bool:
        """Whether ``branch`` has an open pull request of its own (read once)."""
        from menairos.milestone_metrics import is_own_pull

        if self._pull_open is None:
            owner = self.repo.split("/")[0]
            pulls = self.client.get_all(
                f"repos/{self.repo}/pulls",
                {"state": "open", "head": f"{owner}:{branch}"},
            )
            self._pull_open = any(is_own_pull(p, self.repo, branch) for p in pulls)
        return self._pull_open

    def _continuation(self, listed: Sequence[Any]) -> None:
        """Where the next ``implementar`` starts from (#212).

        Only with no open pull request of the task's branch, as the attempts.
        The saved branch is the one the newest escalation of ``implementar``
        says (:func:`menairos.escalation.saved`), at ``S``; GitHub's branch is
        ``R``. ``cabeza`` is the commit the session starts from, or ``None``
        (``main``):

        - ``continua``: ``R`` is ``S``; ``avanzada``: ``R`` contains ``S``
          (somebody added commits on it, P1 of Pedro), and the session starts
          from ``R``;
        - ``borrada``: there is no ``R`` (404): from ``main``;
        - ``reescrita``: ``R`` does not contain ``S``, or GitHub no longer has
          ``S`` (404 of the comparison): the session escalates;
        - ``sin-registro``: no escalation saved the branch, but ``R`` exists
          (a publisher cut after its push): the session escalates.

        Any other error of GitHub is :class:`ContinuationUnreadable`.
        """
        from menairos import escalation as esc  # it reads is_app from this module

        task = self.out.task
        if task is None:
            return
        branch = str(task["rama"])
        if self._own_pull(branch):
            return
        saved = esc.saved(listed, str(task["id"]), branch)
        tip = self._branch_tip(branch)
        if saved is None and tip is None:
            return
        state, head = UNRECORDED, None
        if saved is not None:
            if tip is None:
                state = GONE
            elif tip == saved.sha:
                state, head = CONTINUES, tip
            elif self._contains(tip, saved.sha):
                state, head = AHEAD, tip
            else:
                state = REWRITTEN
        self.out.continuation = {
            "estado": state,
            "rama": branch,
            "guardada": saved.sha if saved is not None else None,
            "punta": tip,
            "cabeza": head,
        }

    def _branch_tip(self, branch: str) -> str | None:
        """The commit of ``branch`` on GitHub, or ``None`` if there is none (404)."""
        try:
            found = self.client.get(f"repos/{self.repo}/git/ref/heads/{branch}")
        except GitHubError as error:
            if error.status == 404:
                return None
            raise ContinuationUnreadable(
                f"no se puede leer la rama «{branch}» en GitHub: {error.message}"
            ) from None
        sha = _field(_field(found, "object"), "sha")
        if not isinstance(sha, str) or len(sha) != 40:
            raise ContinuationUnreadable(f"GitHub no da el commit de «{branch}»")
        return sha

    def _contains(self, tip: str, saved: str) -> bool:
        """Whether ``tip`` has ``saved`` in its history; a 404 (GitHub no longer
        has one of them) is no."""
        try:
            found = self.client.get(f"repos/{self.repo}/compare/{saved}...{tip}")
        except GitHubError as error:
            if error.status == 404:
                return False
            raise ContinuationUnreadable(
                f"no se puede comparar la rama guardada con GitHub: {error.message}"
            ) from None
        return _field(found, "status") in ("ahead", "identical")

    def _warn(self, code: str, message: str) -> None:
        self.out.warnings.append(notice(code, message))

    def _stop(self, code: str, message: str) -> None:
        self.out.errors.append(notice(code, message))

    # ── The issue and its dependencies ──────────────────────────────────

    def _issue(self, issue: Mapping[str, Any]) -> bool:
        """Fill ``issue``; False for a pull request or somebody else's issue."""
        number = issue["number"]
        owner = self.repo.split("/")[0]
        trusted = is_trusted(issue, owner)
        self.out.issue = {
            "numero": number,
            "url": issue["html_url"],
            "titulo": issue["title"] if trusted else None,
            "estado": issue["state"],
            "etiquetas": [label["name"] for label in issue["labels"]],
            "cuerpo": normalize_body(issue.get("body")) if trusted else None,
        }
        pull_request = bool(issue.get("pull_request"))
        if pull_request:
            self._stop("pr", f"#{number} es un PR, no un issue")
        if not trusted:
            self._stop(
                "issue-ajeno",
                f"#{number} no lo abrió {owner} ni {APP_LOGIN}: su texto no se lee. "
                "Si interesa lo que cuenta, abre un issue propio",
            )
        if issue["state"] != "open":
            self._stop("issue-cerrado", f"el issue #{number} está cerrado")
        return trusted and not pull_request

    def _dependencies(self, blocking: Sequence[Mapping[str, Any]]) -> None:
        self.out.dependencies = [
            {
                "repo": issue["repository_url"].removeprefix(f"{API_ROOT}repos/"),
                "numero": issue["number"],
                "estado": issue["state"],
                "url": issue["html_url"],
            }
            for issue in blocking
        ]
        pending = [
            f"{item['repo']}#{item['numero']}"
            for item in self.out.dependencies
            if item["estado"] != "closed"
        ]
        if pending:
            self._stop(
                "dependencias-abiertas",
                f"depende de issues que siguen abiertos: {', '.join(pending)}",
            )
        self._unpublished_dependencies(blocking)

    def _unpublished_dependencies(self, blocking: Iterable[Mapping[str, Any]]) -> None:
        """Warn of each ``depende_de`` without its relation on GitHub.

        ``spec publicar`` writes the relations last and the fingerprint does not
        cover them. The blocking issues are matched by their marker, only in
        this repository and by a trusted author.
        """
        task = self.out.task
        if task is None:
            return
        owner = self.repo.split("/")[0]
        here = f"{API_ROOT}repos/{self.repo}".lower()
        linked = {
            marker.task
            for issue in blocking
            if issue["repository_url"].lower() == here and is_trusted(issue, owner)
            for marker in find_markers(normalize_body(issue.get("body")))
            if marker.milestone == task["hito"]
        }
        missing = [dep for dep in task["depende_de"] if dep not in linked]
        if missing:
            self._warn(
                "dependencias-sin-publicar",
                f"en el YAML depende de {', '.join(missing)}, pero el issue no tiene "
                "esa relación «blocked by», así que no se sabe si siguen abiertas: "
                "ejecuta menairos spec publicar",
            )

    # ── The task, its drift, mode and environment ───────────────────────

    def _task(self, body: str) -> tuple[str, Item | None]:
        """The YAML's path and the task's entry, found by the marker."""
        markers = find_markers(body)
        if not markers:
            self._warn(
                "sin-marca",
                "el issue no lleva la marca de una tarea: solo se usa su cuerpo, sin "
                "el YAML ni la especificación",
            )
            return "", None
        if len(markers) > 1:
            listed = ", ".join(f"{m.task} del hito {m.milestone}" for m in markers)
            self._stop(
                "marca-repetida",
                f"el issue lleva {len(markers)} marcas ({listed}): deja solo una",
            )
            return "", None
        [marker] = markers
        # The milestone's file and, if there is one, the N.1's (T-19): each task
        # keeps its own file, which its links and its body depend on.
        files = task_files.load(self.root, marker.milestone)
        tasks_file = files[0].path
        if files[0].document["hito"] != marker.milestone:
            raise UsageError(
                f"«{tasks_file}» dice que es del hito {files[0].document['hito']}: "
                "ejecuta menairos spec validar"
            )
        found: list[tuple[str, Item]] = [
            (f.path, t) for f in files for t in f.tasks if t["id"] == marker.task
        ]
        if len(found) > 1:
            raise UsageError(
                f"«{marker.task}» está repetida en «{tasks_file}»: "
                "ejecuta menairos spec validar"
            )
        if not found:
            shown = " ni en ".join(f"«{f.path}»" for f in files)
            self._stop(
                "tarea-borrada",
                f"la marca es de {marker.task}, que no está en {shown}: o se "
                "borró, o tu rama va por detrás de main",
            )
            return tasks_file, None
        [(tasks_file, task)] = found
        self.out.task = {
            "hito": marker.milestone,
            **task,
            "anexo": annex.entry_file(self.root, marker.milestone, task["id"]),
        }
        self._drift(body, marker, tasks_file, task)
        return tasks_file, task

    def _drift(self, body: str, marker: Marker, tasks_file: str, task: Item) -> None:
        rendered = render(
            task, milestone=marker.milestone, repo=self.repo, tasks_file=tasks_file
        )
        changes = changed_parts(marker.fingerprint, rendered.fingerprint)
        edited = edited_by_hand(body, marker)
        self.out.drift = {
            "hay": bool(changes),
            "cambios": list(changes),
            "editado": edited,
        }
        if marker.fingerprint is None:
            self._warn(
                "marca-ilegible",
                "la marca del issue no se puede leer, así que cuenta como cambiado "
                "entero: ejecuta menairos spec publicar",
            )
        elif changes:
            self._warn(
                "desfase",
                f"el issue no coincide con «{tasks_file}» ({', '.join(changes)}): "
                "ejecuta menairos spec publicar, o actualiza tu rama si va por "
                "detrás de main",
            )
        if edited:
            self._warn(
                "cuerpo-editado",
                "el cuerpo del issue se editó a mano después de publicarlo",
            )

    def _mode(self, names: Iterable[str], task: Item | None) -> None:
        """The command's, else the label, the task's mode or ``modo.defecto``."""
        names = list(names)
        known, unknown_modes = labels.mode_labels(names)
        for unknown in unknown_modes:
            self._warn(
                "modo-desconocido",
                f"la etiqueta «{labels.MODE_PREFIX}{unknown}» no es de ningún modo: "
                "no se tiene en cuenta",
            )
        if self.asked_mode is not None:
            self.out.mode = {"efectivo": self.asked_mode, "origen": "comando"}
            return
        mode, origin = labels.effective_mode(
            names,
            task["modo"] if task is not None else None,
            self.config["modo"]["defecto"],
        )
        if mode is None:
            listed = ", ".join(labels.mode_label(m) for m in known)
            self._stop(
                "modo-ambiguo",
                f"el issue tiene varias etiquetas de modo ({listed}): deja solo una "
                "o elige el modo con --modo",
            )
        else:
            self.out.mode = {"efectivo": mode, "origen": origin}

    def _models(self, number: int, names: Iterable[str], task: Item | None) -> None:
        """The recommended models, the command to launch and how to review.

        With a task, the YAML says if it is critical; without one (an issue
        without a marker), its label. ``delicada`` only changes the models.
        """
        if task is not None:
            critical = task["critica"]
            delicate = task["complejidad"] == "delicada"
        else:
            critical = labels.CRITICAL in {name.lower() for name in names}
            delicate = False
        key = "critica" if critical or delicate else "normal"
        reason = "critica" if critical else "delicada" if delicate else "normal"
        models = self.config["modelos"]
        plan = self._capped(models["plan"][key], f"plan.{key}")
        # /implementar does not work in the automatic mode: it would only stop.
        mode = self.out.mode["efectivo"] if self.out.mode is not None else None
        launchable = mode is None or mode in COMMAND_MODES
        self.out.models = {
            "clave": key,
            "motivo": reason,
            "plan": plan,
            "implementacion": self._capped(
                models["implementacion"][key], f"implementacion.{key}"
            ),
            "revisor_plan": self._capped(models["revisor_plan"], "revisor_plan"),
            "orden": launch_command(
                plan,
                repo=self.repo,
                number=number,
                task=task["id"] if task is not None else None,
                mode=self.asked_mode,
            )
            if launchable
            else None,
        }
        reviewer = self.config["modulos"]["revisor_plan"] in REVIEWING_STATES
        self.out.review = {
            "critica": critical,
            "revisor_plan": critical and reviewer,
            "code_review": "high" if critical else "medium",
            "lista_web": stacks.web_review(self.config),
        }

    def _capped(self, value: str | Mapping[str, Any], where: str) -> dict[str, str]:
        """The model of ``[modelos]`` with its effort at most ``high``, warning."""
        choice, warning = cap_effort(model_choice(value), where)
        if warning is not None:
            self._warn("esfuerzo-rebajado", warning)
        return choice

    def _environment(self, task: Item | None) -> None:
        session = place(self.environ)
        where = task["donde"] if task is not None else None
        clash = session != LOCAL and where == "local"
        self.out.environment = {"sesion": session, "donde": where, "choca": clash}
        if clash:
            away = "en la nube" if session == CLOUD else "en GitHub Actions"
            self._stop(
                "donde-local",
                f"la tarea es «donde: local» y esta sesión está {away}: hazla en "
                "el portátil",
            )

    def _third_party(self, number: int, task: Item | None) -> None:
        """The third-party plugins of a manual or didactic session (T-13 of H2).

        Only when there is a command to give: in Actions every session is
        automatic and gets them from the workflow. The list is that of
        ``origin/main`` (P9), and each plugin goes as a ``--plugin-dir`` only if
        its copy in the cache is exactly its commit and it is admitted in this
        mode; no network. In the cloud they are not loaded (P6).
        """
        models, mode = self.out.models, self.out.mode
        if models is None or models["orden"] is None or mode is None:
            return
        effective = mode["efectivo"]
        if effective not in third_party.LOCAL_MODES:
            return
        config, notes = third_party.main_config(
            third_party.read_main(third_party.git_in(self.root)), self.config
        )
        wanted = [p for p in third_party.plugins(config) if effective in p.modes]
        if not wanted and not self.config["plugins_terceros"]:
            return
        for note in notes:
            self._warn("plugins-de-main", note)
        if not wanted:
            return
        if place(self.environ) == CLOUD:
            self._warn(
                "plugin-sin-habilitar",
                "en la nube no se cargan los plugins de terceros: "
                + ", ".join(p.name for p in wanted),
            )
            return
        home = Path(self.environ.get("HOME") or Path.home())
        folders, problems = third_party.local_dirs(
            config, effective, third_party.cache_root(home)
        )
        for problem in problems:
            self._warn("plugin-sin-habilitar", problem)
        if folders:
            models["orden"] = launch_command(
                models["plan"],
                repo=self.repo,
                number=number,
                task=task["id"] if task is not None else None,
                mode=self.asked_mode,
                plugin_dirs=[str(f) for f in folders],
            )

    # ── The specification ───────────────────────────────────────────────

    def _specification(self, tasks_file: str, task: Item | None) -> None:
        self.out.specification = []
        if task is None:
            return
        left = SPEC_MAX
        for link in task["especificacion"]:
            found = self._section(tasks_file, link)
            if isinstance(found, str):
                self._stop(
                    "enlace-roto",
                    f"la especificación «{link}» no se puede leer ({found}): ejecuta "
                    "menairos spec validar",
                )
                continue
            lines, starts = found
            text = "\n".join(line.text for line in lines)
            fits = len(text) <= left
            if fits:
                left -= len(text)
            self.out.specification.append(
                {
                    "enlace": link,
                    "fichero": _linked_file(tasks_file, link),
                    "desde": lines[0].number,
                    "hasta": lines[-1].number,
                    "caracteres": len(text),
                    "texto": text if fits else None,
                    "rangos": []
                    if fits
                    else [
                        {"desde": first, "hasta": last}
                        for first, last in read_ranges(lines, starts, SPEC_MAX)
                    ],
                }
            )
        omitted = [s["enlace"] for s in self.out.specification if s["texto"] is None]
        if omitted:
            self._warn(
                "especificacion-grande",
                f"las secciones enlazadas pasan de {SPEC_MAX} caracteres: lee por "
                f"partes, con sus rangos de líneas, {', '.join(omitted)}",
            )

    def _section(
        self, tasks_file: str, link: str
    ) -> tuple[Sequence[markdown.Line], set[int]] | str:
        """The linked lines and where their headings are, or what is wrong."""
        name, _, anchor = link.partition("#")
        base = (self.root / tasks_file).parent
        problem = target_problem(self.root, self.root.resolve(), base, name)
        if problem:
            return problem
        document = read_markdown((base / name).resolve())
        if isinstance(document, str):
            return document
        lines = document.lines
        if anchor:
            heading = document.find(anchor)
            if heading is None:
                return f"el ancla «#{anchor}» no existe en «{name}»"
            lines = (lines[heading.line - 1], *document.section(heading))
        end = len(lines)
        while end and not lines[end - 1].text.strip():
            end -= 1
        if not end:
            return f"«{name}» está vacío"
        return lines[:end], {heading.line for heading in document.headings}


def _linked_file(tasks_file: str, link: str) -> str:
    """The linked file's path from the root, with ``/``."""
    name = link.partition("#")[0]
    return posixpath.normpath(posixpath.join(posixpath.dirname(tasks_file), name))


def read_ranges(
    lines: Iterable[markdown.Line], starts: set[int], limit: int
) -> list[tuple[int, int]]:
    """Split ``lines`` into (first, last) ranges of up to ``limit`` characters.

    They are cut before a heading (``starts``). A block between two headings
    that does not fit is cut by lines, and a longer line is a range of its own.
    Each line counts its line break.
    """
    blocks: list[list[markdown.Line]] = []
    for line in lines:
        if not blocks or line.number in starts:
            blocks.append([])
        blocks[-1].append(line)
    pieces: list[list[markdown.Line]] = []
    for block in blocks:
        fits = _size(block) <= limit
        pieces += [block] if fits else _pack(([line] for line in block), limit)
    return [(piece[0].number, piece[-1].number) for piece in _pack(pieces, limit)]


def _size(lines: Iterable[markdown.Line]) -> int:
    return sum(len(line.text) + 1 for line in lines)


def _pack(
    pieces: Iterable[list[markdown.Line]], limit: int
) -> list[list[markdown.Line]]:
    """Join each piece to the one before while both fit in ``limit``."""
    packed: list[list[markdown.Line]] = []
    total = 0
    for piece in pieces:
        size = _size(piece)
        if packed and total + size <= limit:
            packed[-1].extend(piece)
            total += size
        else:
            packed.append(list(piece))
            total = size
    return packed
