"""The settings of a repository on GitHub (hito-0.md 1.2 and 3.4).

Each :class:`Setting` reads its state and, if something is missing, writes it;
:func:`run_setting` reads, writes and reads again, and looks at the fields of
the answers, not only at the HTTP status. GitHub takes a few seconds to show
some changes, so that last read is repeated, but never the write. Nothing is
ever weakened, deleted or replaced: a ruleset that differs is ``manual``, and
so is whatever could only be changed with a ``DELETE``.

In a private repository some settings need a paid plan. Each setting says which
answer means that; it is then a warning. In a public one it is an ``error``.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, cast

from menairos.environment.core import Step, maker
from menairos.environment.github_apps import APP_BOT_ID as APP_BOT_ID
from menairos.environment.github_apps import APP_ID as APP_ID
from menairos.environment.github_apps import APP_NAME as APP_NAME
from menairos.environment.github_ruleset import (
    CHECK,
    CODEQL_CHECK,
    RULESET,
    ruleset_body,
    ruleset_differences,
    strengthened,
)
from menairos.github import (
    ForbiddenRequest,
    GitHub,
    GitHubError,
    RateLimited,
    reread,
)
from menairos.labels import BASE_LABELS

LAYER = "github"
RERUN = "menairos entorno github"
APP = "GitHub App"

OK = "ok"
MISSING = "falta"
"""What :func:`run_setting` can write; the other states are those of a step."""

MERGE: Mapping[str, bool] = {
    "allow_squash_merge": True,
    "allow_merge_commit": False,
    "allow_rebase_merge": False,
    "delete_branch_on_merge": True,
}
SECURITY = ("secret_scanning", "secret_scanning_push_protection")
FORK_POLICY = "all_external_contributors"
ALERTS_OFF = "Vulnerability alerts are disabled."
NO_ANALYSIS = "no analysis found"
DEFAULT_SETUP_KEY = "dynamic/github-code-scanning/codeql"
"""How the ``analysis_key`` of the CodeQL default setup starts (checked in T-12)."""

CI_FILE = ".github/workflows/ci.yml"


@dataclass(frozen=True)
class Target:
    """The repository whose settings are read and written."""

    client: GitHub
    repo: str
    user_id: int
    private: bool
    check_only: bool
    automatic: bool = False
    """The project uses the automatic mode in Actions: the ruleset of T-10."""

    @property
    def base(self) -> str:
        return f"repos/{self.repo}"


@dataclass
class Reading:
    """The state of a setting: ``ok``, ``falta`` (it can be written) or ``manual``.

    ``maybe_paid``: in a private repository, only the answer to the write says
    whether the plan has it, so a check cannot tell.
    """

    state: str
    detail: str
    order: str | None = None
    warnings: list[str] = field(default_factory=list[str])
    lists: dict[str, list[str]] = field(default_factory=dict[str, list[str]])
    body: Any = None
    maybe_paid: bool = False


@dataclass(frozen=True)
class Setting:
    """How a setting is read and written, and what its failures mean.

    ``refused`` turns a failed call into a :class:`Reading` (a plan limit, a
    configuration not ready yet); ``unsaved`` does it with what is read after a
    write that did not leave it ``ok``. Without them, both are an ``error``.
    """

    name: str
    read: Callable[[Target], Reading]
    write: Callable[[Target, Reading], None] | None = None
    refused: Callable[[Target, GitHubError], Reading | None] | None = None
    unsaved: Callable[[Target, Reading], Reading | None] | None = None


def run_setting(setting: Setting, target: Target) -> Step:
    """Read the setting, write what is missing and read it again."""
    make = maker(LAYER, setting.name)
    done = False
    try:
        reading = setting.read(target)
        if reading.state == MISSING:
            if target.check_only:
                if reading.maybe_paid and target.private:
                    return make(
                        "manual",
                        f"{reading.detail}. En un repo privado puede que tu plan no lo "
                        "tenga, y eso solo se sabe al activarlo: con la orden, sale "
                        "un aviso si no lo tiene",
                        RERUN,
                        verifiable=False,
                    )
                return make("manual", reading.detail, RERUN, lists=reading.lists)
            if setting.write is None:
                return make("error", f"menairos no sabe cambiarlo: {reading.detail}")
            setting.write(target, reading)
            done = True
            reading = read_again(setting, target)
            if reading.state != OK:
                expected = setting.unsaved and setting.unsaved(target, reading)
                if not expected:
                    detail = f"GitHub aceptó el cambio, pero {reading.detail}"
                    return make("error", detail, lists=reading.lists)
                reading, done = expected, False
    except GitHubError as error:
        refused = setting.refused and setting.refused(target, error)
        if not refused:
            return make("error", failure(error))
        reading, done = refused, False
    except ForbiddenRequest as error:
        return make("error", str(error))
    state = "hecho" if done and reading.state == OK else reading.state
    step = make(state, reading.detail, reading.order, lists=reading.lists)
    step.warnings += reading.warnings
    return step


def read_again(setting: Setting, target: Target) -> Reading:
    """Read after a write, and again while GitHub still shows the old value.

    Any other state shows the change, even if it is not ``ok`` (a CodeQL that
    is configured but has not ended its first analysis), so it does not wait.
    """
    return reread(
        target.client, lambda: setting.read(target), lambda r: r.state != MISSING
    )


def failure(error: GitHubError) -> str:
    """The message of a failed call; after an unknown write, GitHub may have saved."""
    unknown = error.status is None or error.status >= 500
    text = error.message
    if error.method != "GET" and unknown:
        text += " Puede que GitHub guardara el cambio."
    return f"{text} Repetir la orden lo comprueba y completa lo que falte."


def said(error: GitHubError) -> str:
    """What GitHub said in an error answer (its ``message``)."""
    detail = error.detail
    if not isinstance(detail, dict):
        return ""
    message = cast(dict[str, Any], detail).get("message")
    return message if isinstance(message, str) else ""


def plan_limit(
    target: Target, error: GitHubError, statuses: Sequence[int], part: str = ""
) -> Reading | None:
    """A warning if ``error`` says that a private repo needs a paid plan.

    Only for the route ``part`` of the repository and the given statuses, and
    never for a rate limit or a token without permission.
    """
    if (
        not target.private
        or isinstance(error, RateLimited)
        or error.status not in statuses
        or "resource not accessible" in said(error).lower()
        or not error.path.startswith(f"{target.base}{part}")
    ):
        return None
    reading = Reading(OK, "no está disponible en este repo privado")
    reading.warnings.append(
        f"sin aplicar en un repo privado: GitHub dice «{said(error)}»"
    )
    return reading


# ── Fields of the repository ────────────────────────────────────────────────


def read_merge(target: Target) -> Reading:
    data = target.client.get(target.base)
    wrong = {name: want for name, want in MERGE.items() if data.get(name) is not want}
    if not wrong:
        return Reading(OK, "solo squash, y la rama se borra al fusionar")
    return Reading(MISSING, f"hay que cambiar {', '.join(wrong)}", body=wrong)


def write_repo(target: Target, reading: Reading) -> None:
    target.client.patch(target.base, reading.body)


def read_auto_merge(target: Target) -> Reading:
    if target.client.get(target.base).get("allow_auto_merge") is True:
        return Reading(OK, "permitido")
    body = {"allow_auto_merge": True}
    return Reading(MISSING, "no está permitido", body=body, maybe_paid=True)


def auto_merge_unsaved(target: Target, reading: Reading) -> Reading | None:
    del reading
    if not target.private:
        return None
    found = Reading(OK, "no está disponible en este repo privado")
    found.warnings.append(
        "sin aplicar en un repo privado: GitHub acepta el cambio y no lo guarda "
        "(necesita un plan de pago)"
    )
    return found


def read_secrets(target: Target) -> Reading:
    found: Any = target.client.get(target.base).get("security_and_analysis")
    current = cast(dict[str, Any], found) if isinstance(found, dict) else {}
    wrong = [n for n in SECURITY if current.get(n) != {"status": "enabled"}]
    if not wrong:
        return Reading(OK, "con protección de push")
    body = {"security_and_analysis": {n: {"status": "enabled"} for n in wrong}}
    detail = f"falta activar {', '.join(wrong)}"
    # If one of them is on, the plan has them.
    none_on = len(wrong) == len(SECURITY)
    return Reading(MISSING, detail, body=body, maybe_paid=none_on)


def secrets_refused(target: Target, error: GitHubError) -> Reading | None:
    if "not available" not in said(error).lower():
        return None
    return plan_limit(target, error, (422,))


# ── Ruleset ─────────────────────────────────────────────────────────────────


APP_MISSING = "App sin instalar"
SECRET_NAMES = ("MENAIROS_APP_PRIVATE_KEY", "CLAUDE_CODE_OAUTH_TOKEN")
VARIABLE_NAME = "MENAIROS_APP_CLIENT_ID"


def app_steps(repo: str) -> str:
    """What the user does after the ruleset is refused for the App (#194).

    In a new repository this is the first time the App and the credentials can
    be put anywhere: the repository did not exist before ``entorno github``.
    """
    return (
        f"1) instala {APP_NAME} en {repo}; "
        f"2) en https://github.com/{repo}/settings/secrets/actions pon los secretos "
        f"{' y '.join(SECRET_NAMES)} y, en https://github.com/{repo}/settings/"
        f"variables/actions, la variable {VARIABLE_NAME} "
        "(nunca sus valores en el chat); "
        f"3) repite {RERUN}"
    )


def ruleset_refused(target: Target, error: GitHubError) -> Reading | None:
    """Only GitHub's specific rejection of integration ids diagnoses the App."""
    if (
        target.automatic
        and error.status == 422
        and error.method in ("POST", "PUT")
        and error.path.startswith(f"{target.base}/rulesets")
        and said(error) == "Invalid integration ids"
    ):
        return Reading(
            "manual",
            f"{APP_MISSING}: GitHub no acepta el ruleset sin ella. "
            + app_steps(target.repo),
            RERUN,
        )
    return plan_limit(target, error, (403,), "/rulesets")


def credential_names(target: Target, collection: str) -> set[str]:
    """Read paginated metadata without including values in any diagnostic."""
    path = f"{target.base}/actions/{collection}"
    names: set[str] = set()
    count = 0
    page = 1
    while True:
        data = target.client.get(path, {"per_page": 100, "page": page})
        rows = data.get(collection) if isinstance(data, dict) else None
        total = data.get("total_count") if isinstance(data, dict) else None
        if (
            not isinstance(rows, list)
            or type(total) is not int
            or any(
                not isinstance(row, dict) or not isinstance(row.get("name"), str)
                for row in rows
            )
        ):
            raise GitHubError(
                f"Respuesta ilegible en {path}", status=None, method="GET", path=path
            )
        if count < total and not rows:
            raise GitHubError(
                f"Lista incompleta en {path}", status=None, method="GET", path=path
            )
        for row in rows:
            names.add(row["name"])
        count += len(rows)
        if count >= total:
            return names
        page += 1


def automatic_credentials(target: Target) -> Reading:
    """Check only names; neither reads nor writes credential values."""
    secrets = credential_names(target, "secrets")
    variables = credential_names(target, "variables")
    missing = [n for n in SECRET_NAMES if n not in secrets]
    if VARIABLE_NAME not in variables:
        missing.append(VARIABLE_NAME)
    if missing:
        return Reading(
            "manual",
            "Faltan por su nombre: " + ", ".join(missing),
            f"https://github.com/{target.repo}/settings/secrets/actions",
        )
    return Reading(OK, "están los dos secretos y la variable (solo nombres)")


def read_ruleset(target: Target) -> Reading:
    """The ruleset of Menairos, in the mode of the project.

    One that only lacks required checks, or their origin, can be written: a
    ``PUT`` of the ruleset as read, with only its checks changed (T-10).
    """
    wanted = ruleset_body(target.user_id, target.automatic)
    listed = target.client.get_all(
        f"{target.base}/rulesets", {"includes_parents": False}
    )
    ours = [r for r in listed if r.get("name") == RULESET]
    if not ours:
        return Reading(MISSING, f"no existe el ruleset «{RULESET}»", body=wanted)
    if len(ours) > 1:
        return Reading("manual", f"hay {len(ours)} rulesets «{RULESET}»: deja uno")
    number = ours[0]["id"]
    current = target.client.get(f"{target.base}/rulesets/{number}")
    differences, notes = ruleset_differences(current, wanted)
    if differences:
        body = strengthened(current, wanted)
        if body is not None:
            return Reading(
                MISSING,
                f"a «{RULESET}» le faltan checks obligatorios o su origen: se "
                "añaden sin cambiar nada más",
                lists={"diferencias": differences},
                body=(number, body),
            )
        return Reading(
            "manual",
            f"«{RULESET}» es distinto del de Menairos, y menairos no lo reescribe: "
            "cámbialo en https://github.com/"
            f"{target.repo}/settings/rules/{number}",
            lists={"diferencias": differences},
        )
    if not has_ci(target):
        notes.append(
            f"main no tiene {CI_FILE}: ningún PR se podrá fusionar hasta que uno lo "
            f"traiga (el check «{CHECK}» corre ya en ese PR)"
        )
    return Reading(OK, f"«{RULESET}»", warnings=notes)


def has_ci(target: Target) -> bool:
    try:
        target.client.get(f"{target.base}/contents/{CI_FILE}", {"ref": "main"})
    except GitHubError as error:
        if error.status == 404:
            return False
        raise
    return True


def write_ruleset(target: Target, reading: Reading) -> None:
    """A new ruleset, or the ``PUT`` that strengthens ours (``(id, body)``)."""
    if isinstance(reading.body, tuple):
        number, body = cast(tuple[int, dict[str, Any]], reading.body)
        target.client.put(f"{target.base}/rulesets/{number}", body)
        return
    target.client.post(f"{target.base}/rulesets", reading.body)


# ── Dependabot, private reporting, forks and labels ─────────────────────────


def read_alerts(target: Target) -> Reading:
    try:
        target.client.get(f"{target.base}/vulnerability-alerts")
    except GitHubError as error:
        # Any other 404 may be a token that cannot see the setting.
        if error.status == 404 and said(error) == ALERTS_OFF:
            return Reading(MISSING, "están desactivadas")
        raise
    return Reading(OK, "activadas")


def write_alerts(target: Target, reading: Reading) -> None:
    del reading
    target.client.put(f"{target.base}/vulnerability-alerts")


def read_updates(target: Target) -> Reading:
    """GitHub answers 200 with ``enabled: false``, not the documented 404 (T-01)."""
    try:
        data = target.client.get(f"{target.base}/automated-security-fixes")
    except GitHubError as error:
        if error.status == 404:
            return Reading(OK, "desactivadas")
        raise
    if data.get("enabled") is False:
        return Reading(OK, "desactivadas")
    return Reading(
        "manual",
        "están activadas, y la API solo las desactiva con un DELETE, que menairos no "
        "envía: desactiva «Dependabot security updates» en "
        f"https://github.com/{target.repo}/settings/security_analysis",
    )


def read_reporting(target: Target) -> Reading:
    if target.private:
        return Reading(OK, "no aplica: solo existe en repos públicos")
    path = f"{target.base}/private-vulnerability-reporting"
    if target.client.get(path).get("enabled") is True:
        return Reading(OK, "activado")
    return Reading(MISSING, "está desactivado")


def write_reporting(target: Target, reading: Reading) -> None:
    del reading
    target.client.put(f"{target.base}/private-vulnerability-reporting")


def _forks_path(target: Target) -> str:
    return f"{target.base}/actions/permissions/fork-pr-contributor-approval"


def read_forks(target: Target) -> Reading:
    if target.private:
        return Reading(OK, "no aplica: solo existe en repos públicos")
    policy = target.client.get(_forks_path(target)).get("approval_policy")
    if policy == FORK_POLICY:
        return Reading(OK, "sus workflows siempre necesitan aprobación")
    return Reading(MISSING, f"la política es «{policy}», y no «{FORK_POLICY}»")


def write_forks(target: Target, reading: Reading) -> None:
    del reading
    target.client.put(_forks_path(target), {"approval_policy": FORK_POLICY})


def read_labels(target: Target) -> Reading:
    """Only the missing ones are created; an existing label is never changed."""
    listed = target.client.get_all(f"{target.base}/labels")
    present = {label["name"].lower() for label in listed}
    missing = [label for label in BASE_LABELS if label.name.lower() not in present]
    if not missing:
        return Reading(OK, f"las {len(BASE_LABELS)} del método")
    names = [label.name for label in missing]
    return Reading(
        MISSING, f"faltan {len(missing)}", lists={"faltan": names}, body=missing
    )


def write_labels(target: Target, reading: Reading) -> None:
    for label in reading.body:
        target.client.post(
            f"{target.base}/labels",
            {
                "name": label.name,
                "color": label.color,
                "description": label.description,
            },
        )


# ── CodeQL ──────────────────────────────────────────────────────────────────


def _codeql_path(target: Target) -> str:
    return f"{target.base}/code-scanning/default-setup"


def _codeql_wait(detail: str) -> Reading:
    return Reading("manual", f"{detail}: espera unos minutos y repite la orden", RERUN)


def read_codeql(target: Target) -> Reading:
    """``languages`` is empty until the first analysis ends (T-02)."""
    data = target.client.get(_codeql_path(target))
    languages: list[str] = data.get("languages") or []
    if data.get("state") == "configured":
        if languages:
            return Reading(OK, ", ".join(languages))
        return _codeql_wait("está activado y aún no ha analizado ningún lenguaje")
    if not target.client.get(f"{target.base}/languages"):
        return _codeql_wait(
            "GitHub no ve código en main (si ya lo tiene, aún lo está mirando)"
        )
    other = advanced_codeql(target)
    if other is not None:
        return Reading(
            "manual",
            f"ya hay un CodeQL avanzado («{other}»), y la configuración por defecto lo "
            "desactivaría: decide cuál quieres",
        )
    return Reading(MISSING, "la configuración por defecto no está activada")


def advanced_codeql(target: Target) -> str | None:
    """The key of a CodeQL analysis that is not from the default setup, if any.

    A workflow that has never uploaded an analysis is not seen.
    """
    params = {"tool_name": "CodeQL", "per_page": 100}
    try:
        analyses = target.client.get(f"{target.base}/code-scanning/analyses", params)
    except GitHubError as error:
        if error.status == 404 and said(error) == NO_ANALYSIS:
            return None
        raise
    for analysis in analyses:
        key = str(analysis.get("analysis_key"))
        if not key.startswith(DEFAULT_SETUP_KEY):
            return key
    return None


def write_codeql(target: Target, reading: Reading) -> None:
    """Without ``languages``: GitHub chooses them, whatever the templates are."""
    del reading
    target.client.patch(_codeql_path(target), {"state": "configured"})


def codeql_refused(target: Target, error: GitHubError) -> Reading | None:
    """A plan limit is a warning, except in the automatic mode (T-10, P15).

    There the ruleset requires the check ``CodeQL``: without CodeQL no pull
    request of the App is ever merged, so the step is ``manual``.
    """
    if error.method == "PATCH" and error.status in (409, 422):
        return _codeql_wait(f"GitHub aún no puede activarlo («{said(error)}»)")
    limit = plan_limit(target, error, (403,), "/code-scanning/default-setup")
    if limit is not None and target.automatic:
        return Reading(
            "manual",
            f"no está disponible en este repo privado, y el modo automático exige el "
            f"check «{CODEQL_CHECK}»: sin él ningún PR de la App se fusiona. Activa "
            "GitHub Code Security o usa el modo manual",
        )
    return limit


def codeql_unsaved(target: Target, reading: Reading) -> Reading | None:
    del target
    if reading.state == MISSING:
        return _codeql_wait("GitHub lo está activando")
    return reading


# ── All of them ─────────────────────────────────────────────────────────────

SETTINGS: tuple[Setting, ...] = (
    Setting("fusión", read_merge, write_repo),
    # Before the settings a private repository may lack: it must get there.
    Setting(
        "ruleset",
        read_ruleset,
        write_ruleset,
        refused=ruleset_refused,
    ),
    Setting(
        "auto-merge",
        read_auto_merge,
        write_repo,
        refused=lambda target, error: (
            plan_limit(target, error, (403, 422)) if error.method == "PATCH" else None
        ),
        unsaved=auto_merge_unsaved,
    ),
    Setting("secretos", read_secrets, write_repo, refused=secrets_refused),
    Setting("alertas", read_alerts, write_alerts),
    Setting("actualizaciones", read_updates),
    Setting("informe privado", read_reporting, write_reporting),
    Setting("PR de forks", read_forks, write_forks),
    Setting("etiquetas", read_labels, write_labels),
    # The last one: it needs code on main and takes a few minutes.
    Setting(
        "CodeQL",
        read_codeql,
        write_codeql,
        refused=codeql_refused,
        unsaved=codeql_unsaved,
    ),
)


def app_step(repo: str) -> Step:
    """The user's session cannot read the installations of a GitHub App."""
    make = maker(LAYER, APP)
    owner = repo.split("/")[0]
    return make(
        "manual",
        f"crea la GitHub App «{APP_NAME}» e instálala en la cuenta u organización "
        f"{owner} (se usa desde el hito 1). La API no deja verlo con tu sesión",
        lists={
            "que_mirar": [
                f"https://github.com/settings/apps: la App es de {owner}",
                "https://github.com/settings/installations: está instalada en "
                f"{owner}. Sin permisos, en la prueba real de T-14 (cuenta personal) "
                "GitHub no dejó elegir repos y solo ofreció instalarla en la cuenta, "
                f"con lectura de recursos públicos: la elección de {repo} aparece "
                "cuando la App tiene permisos, como en T-26",
            ]
        },
        verifiable=False,
    )
