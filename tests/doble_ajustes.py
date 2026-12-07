"""Doble de GitHub para la capa github de ``menairos entorno`` (T-12).

``FakeSettingsGitHub`` amplía ``FakeGitHub`` con el usuario de la sesión, el
repo y sus ajustes: ramas, rulesets, Dependabot, informe privado, PR de forks,
lenguajes, CodeQL y ``POST user/repos``. Un repo nuevo nace como los de verdad
(los valores de ``menairos-prueba`` antes de T-12) y vacío.

Comprobado con ``GET`` en T-12: los 404 de las alertas desactivadas y de «no
analysis found», ``automated-security-fixes`` con 200 y ``enabled``, que la
lista de rulesets no trae las reglas y lo que GitHub añade a ``pull_request``.
Sin comprobar, porque no hay un repo así: las respuestas de un repo privado y
las de uno vacío.
"""

import copy
import json
from pathlib import Path
from typing import Any

from doble_github import (
    Call,
    FakeGitHub,
    UnsupportedRoute,
    _error_body,  # pyright: ignore[reportPrivateUsage]
    _Reply,  # pyright: ignore[reportPrivateUsage]
)

from menairos import __version__
from menairos.github import Response
from menairos.spec_new import semver
from menairos.stacks import MARKETPLACE_REPO

AJUSTES_REALES: dict[str, Any] = json.loads(
    (Path(__file__).parent / "data" / "entorno_github" / "ajustes_menairos.json")
    .read_text(encoding="utf-8")
)  # fmt: skip

USER_ID = 1001
CI = ".github/workflows/ci.yml"
MENAIROS_SHA = "5e" * 20
"""El commit de la etiqueta de esta CLI en el Menairos del doble."""
REUTILIZABLES = (
    "ci.yml",
    "preparar.yml",
    "preparar-revision.yml",
    "sesion.yml",
    "publicar.yml",
)
SIN_PRO = "Upgrade to GitHub Pro or make this repository public to enable this feature."
SIN_GHAS = "Advanced Security must be enabled for this repository to use code scanning."
SIN_SECRETOS = "Secret scanning is not available for this repository."
CLAVE_POR_DEFECTO = "dynamic/github-code-scanning/codeql:analyze"

NUEVO: dict[str, Any] = {
    "archived": False,
    "default_branch": "main",
    "allow_squash_merge": True,
    "allow_merge_commit": True,
    "allow_rebase_merge": True,
    "allow_auto_merge": False,
    "delete_branch_on_merge": False,
    "permissions": {"admin": True, "push": True, "pull": True},
    "security_and_analysis": {
        "secret_scanning": {"status": "disabled"},
        "secret_scanning_push_protection": {"status": "disabled"},
        "dependabot_security_updates": {"status": "disabled"},
    },
}
_EDITABLE = (
    "allow_squash_merge",
    "allow_merge_commit",
    "allow_rebase_merge",
    "allow_auto_merge",
    "delete_branch_on_merge",
    "security_and_analysis",
)
_PR_REQUIRED = {
    "dismiss_stale_reviews_on_push",
    "require_code_owner_review",
    "require_last_push_approval",
    "required_approving_review_count",
    "required_review_thread_resolution",
}


def respuesta(status: int, mensaje: str) -> _Reply:
    """Una respuesta de error con el mensaje de GitHub."""
    reply = _Reply(status)
    reply.response = Response(status, {}, cuerpo(status, mensaje))
    return reply


def cuerpo(status: int, mensaje: str) -> dict[str, Any]:
    """El cuerpo de un error, para ``fail(..., body=...)``."""
    return _error_body(status) | {"message": mensaje}


class FakeSettingsGitHub(FakeGitHub):
    """Un GitHub con un solo repo, que puede no existir (``exists=False``).

    ``ignored`` son los cambios que GitHub acepta y no guarda: un campo del
    repo o el final de la ruta (``vulnerability-alerts``). ``stale`` es cuántas
    lecturas de una ruta, tras escribir en ella, dan aún el valor anterior (lo
    visto en T-12 con los PR de forks). ``codeql_after`` es
    cómo queda CodeQL tras activarlo: ``sin-lenguajes`` (lo visto en T-02
    hasta que termina el primer análisis), ``sin-estado`` o ``listo``.
    """

    def __init__(
        self,
        repo: str = "ejemplo/demo-proyecto",
        *,
        exists: bool = True,
        private: bool = False,
        pro: bool = False,
        ghas: bool = False,
        limit: int = 300,
    ) -> None:
        super().__init__(repo, limit=limit)
        self.user: dict[str, Any] = {
            "login": repo.split("/")[0],
            "id": USER_ID,
            "type": "User",
        }
        self.pro = pro
        self.ghas = ghas
        self.exists = exists
        self.repo_data = self._new_repo(repo, private)
        self.branches: list[str] = ["main"] if exists else []
        self.empty_status = 200
        self.contents: set[str] = {CI} if exists else set()
        self.languages: dict[str, int] = {"Python": 100} if exists else {}
        self.rulesets: list[dict[str, Any]] = []
        self.alerts = False
        self.fixes: dict[str, Any] | None = {"enabled": False, "paused": False}
        self.reporting = False
        self.fork_policy = "first_time_contributors"
        self.codeql: dict[str, Any] = {"state": "not-configured", "languages": []}
        self.codeql_after = "sin-lenguajes"
        self.analyses: list[dict[str, Any]] = []
        self.ignored: set[str] = set()
        self.stale: dict[str, int] = {}
        self._old: dict[str, Response] = {}
        self.menairos = self.add_repo(MARKETPLACE_REPO)
        """Menairos, con la etiqueta de esta CLI y sus reutilizables (capa actions)."""
        self.menairos.add_tag(f"v{semver(__version__)}", MENAIROS_SHA)
        self.menairos.add_commit(MENAIROS_SHA, MENAIROS_SHA)
        self.menairos.add_commit("main", MENAIROS_SHA)
        self.menairos.heads = {"main": MENAIROS_SHA}.get
        self.menairos.add_folder(MENAIROS_SHA, ".github/workflows", list(REUTILIZABLES))

    @staticmethod
    def _new_repo(repo: str, private: bool) -> dict[str, Any]:
        return {"full_name": repo, "private": private, **copy.deepcopy(NUEVO)}

    # ── Estado ──

    def pushed(self, *files: str) -> None:
        """Lo que cambia en GitHub cuando llega el primer push de ``main``."""
        self.branches = ["main"]
        self.repo_data["default_branch"] = "main"
        self.contents = set(files)
        self.languages = {"Python": 100}

    def finish_codeql(self) -> None:
        """Termina el primer análisis de la configuración por defecto."""
        self.codeql = {"state": "configured", "languages": ["actions", "python"]}

    def load_real(self) -> None:
        """Deja el repo con los ajustes reales de Menairos."""
        real = copy.deepcopy(AJUSTES_REALES)
        self.repo_data |= real["repo"]
        self.rulesets = [
            {"id": 77, "source_type": "Repository", "source": self.repo}
            | real["ruleset"]
        ]
        self.alerts = real["vulnerability-alerts"] == 204
        self.fixes = real["automated-security-fixes"]
        self.reporting = real["private-vulnerability-reporting"]["enabled"]
        self.fork_policy = real["fork-pr-contributor-approval"]["approval_policy"]
        self.codeql = real["default-setup"]
        for label in real["labels"]:
            self.add_label(label["name"], label["color"], label["description"] or "")

    def writes(self) -> list[str]:
        """Las llamadas que no son ``GET``."""
        return [c.describe() for c in self.calls if c.method != "GET"]

    # ── Rutas ──

    def _normalize(self, path: str) -> str:
        path = super()._normalize(path)
        base = f"repos/{self.repo}"
        # GitHub does not tell upper from lower case in the owner nor the repo.
        if path.lower() == base.lower() or path.lower().startswith(f"{base}/".lower()):
            return base + path[len(base) :]
        return path

    def _answer(self, call: Call) -> Response:
        left = self.stale.get(call.path, 0)
        if call.method != "GET":
            if left and call.path not in self._old:
                read = Call("GET", call.path, {}, None)
                self._old[call.path] = super()._answer(read)
        elif left and call.path in self._old:
            self.stale[call.path] = left - 1
            return copy.deepcopy(self._old[call.path])
        return super()._answer(call)

    def _route(self, call: Call) -> Response:
        if call.path == "user" and call.method == "GET":
            return Response(200, {}, dict(self.user))
        if call.path == "user/repos" and call.method == "POST":
            return self._create_repo(call)
        base = f"repos/{self.repo}"
        if not self.exists and (call.path + "/").startswith(f"{base}/"):
            raise _Reply(404)
        if call.path == base and call.method == "GET":
            return Response(200, {}, copy.deepcopy(self.repo_data))
        if call.path == base and call.method == "PATCH":
            return self._update_repo(call)
        return super()._route(call)

    def _routes(self) -> list[tuple[str, dict[str, Any]]]:
        return [
            *super()._routes(),
            ("branches", {"GET": self._list_branches}),
            ("contents/(.+)", {"GET": self._get_contents}),
            ("languages", {"GET": self._get_languages}),
            (
                "rulesets",
                {"GET": self._list_rulesets, "POST": self._create_ruleset},
            ),
            (
                "rulesets/([0-9]+)",
                {"GET": self._get_ruleset, "PUT": self._update_ruleset},
            ),
            (
                "vulnerability-alerts",
                {"GET": self._get_alerts, "PUT": self._put_alerts},
            ),
            ("automated-security-fixes", {"GET": self._get_fixes}),
            (
                "private-vulnerability-reporting",
                {"GET": self._get_reporting, "PUT": self._put_reporting},
            ),
            (
                "actions/permissions/fork-pr-contributor-approval",
                {"GET": self._get_forks, "PUT": self._put_forks},
            ),
            (
                "code-scanning/default-setup",
                {"GET": self._get_codeql, "PATCH": self._patch_codeql},
            ),
            ("code-scanning/analyses", {"GET": self._list_analyses}),
        ]

    @property
    def _private(self) -> bool:
        return bool(self.repo_data["private"])

    def _create_repo(self, call: Call) -> Response:
        body = self._body(call, "name", "private")
        owner = self.repo.split("/")[0]
        name = f"{self.user['login']}/{body.get('name')}"
        if name.lower() != self.repo.lower():
            raise UnsupportedRoute(f"el doble no crea «{name}», que no es de {owner}")
        if self.exists:
            raise respuesta(422, "Repository creation failed.")
        self.exists = True
        self.repo_data = self._new_repo(self.repo, bool(body.get("private", False)))
        self.branches, self.contents, self.languages = [], set(), {}
        return Response(201, {}, copy.deepcopy(self.repo_data))

    def _update_repo(self, call: Call) -> Response:
        body = self._body(call, *_EDITABLE)
        security = body.get("security_and_analysis")
        if security is not None:
            if self._private and not self.ghas:
                raise respuesta(422, SIN_SECRETOS)
            for name, value in security.items():
                if name not in self.repo_data["security_and_analysis"]:
                    raise UnsupportedRoute(f"el doble no modela {name}")
                if name not in self.ignored:
                    self.repo_data["security_and_analysis"][name] = dict(value)
        for name, value in body.items():
            paid = name == "allow_auto_merge" and self._private and not self.pro
            if name == "security_and_analysis" or name in self.ignored or paid:
                continue
            self.repo_data[name] = value
        return Response(200, {}, copy.deepcopy(self.repo_data))

    def _list_branches(self, call: Call) -> Response:
        self._only(call)
        if not self.branches and self.empty_status != 200:
            raise respuesta(self.empty_status, "Git Repository is empty.")
        return self._page(call, [{"name": name} for name in self.branches])

    def _get_contents(self, call: Call, path: str) -> Response:
        self._only(call, "ref")
        if path not in self.contents:
            raise _Reply(404)
        return Response(200, {}, {"type": "file", "path": path})

    def _get_languages(self, call: Call) -> Response:
        self._only(call)
        return Response(200, {}, dict(self.languages))

    def _rulesets_available(self) -> None:
        if self._private and not self.pro:
            raise respuesta(403, SIN_PRO)

    def _list_rulesets(self, call: Call) -> Response:
        self._rulesets_available()
        self._only(call, "includes_parents")
        hidden = ("rules", "conditions", "bypass_actors")
        return self._page(
            call,
            [{k: v for k, v in r.items() if k not in hidden} for r in self.rulesets],
        )

    def _get_ruleset(self, call: Call, ident: str) -> Response:
        self._rulesets_available()
        self._only(call)
        for ruleset in self.rulesets:
            if ruleset["id"] == int(ident):
                return Response(200, {}, copy.deepcopy(ruleset))
        raise _Reply(404)

    def _update_ruleset(self, call: Call, ident: str) -> Response:
        """``PUT rulesets/{id}``: the whole writable ruleset replaces the old one.

        As on GitHub, ``id``, ``source`` and ``source_type`` stay; the
        ``pull_request`` rule needs all its required parameters.
        """
        self._rulesets_available()
        body = self._body(
            call,
            "name",
            "target",
            "enforcement",
            "bypass_actors",
            "conditions",
            "rules",
        )
        for index, ruleset in enumerate(self.rulesets):
            if ruleset["id"] != int(ident):
                continue
            for rule in body.get("rules") or []:
                if rule["type"] == "pull_request" and not (
                    set(rule["parameters"]) >= _PR_REQUIRED
                ):
                    raise _Reply(422)
            kept = {
                k: ruleset[k] for k in ("id", "source", "source_type") if k in ruleset
            }
            updated = copy.deepcopy(body) | kept
            if "rulesets" not in self.ignored:
                self.rulesets[index] = updated
            return Response(200, {}, copy.deepcopy(updated))
        raise _Reply(404)

    def _create_ruleset(self, call: Call) -> Response:
        self._rulesets_available()
        body = self._body(
            call,
            "name",
            "target",
            "enforcement",
            "bypass_actors",
            "conditions",
            "rules",
        )
        if any(r["name"] == body.get("name") for r in self.rulesets):
            raise respuesta(422, "Validation Failed: Name must be unique")
        ruleset = copy.deepcopy(body)
        for rule in ruleset["rules"]:
            if rule["type"] != "pull_request":
                continue
            if not set(rule["parameters"]) >= _PR_REQUIRED:
                raise _Reply(422)
            rule["parameters"] |= {
                "required_reviewers": [],
                "require_extra_approval_for_unattributed_changes": True,
            }
        ruleset |= {
            "id": next(self._ids),
            "source_type": "Repository",
            "source": self.repo,
        }
        if "rulesets" not in self.ignored:
            self.rulesets.append(ruleset)
        return Response(201, {}, copy.deepcopy(ruleset))

    def _get_alerts(self, call: Call) -> Response:
        self._only(call)
        if self.alerts:
            return Response(204)
        raise respuesta(404, "Vulnerability alerts are disabled.")

    def _put_alerts(self, call: Call) -> Response:
        self._body(call)
        self.alerts = "vulnerability-alerts" not in self.ignored
        return Response(204)

    def _get_fixes(self, call: Call) -> Response:
        self._only(call)
        if self.fixes is None:
            raise _Reply(404)
        return Response(200, {}, dict(self.fixes))

    def _get_reporting(self, call: Call) -> Response:
        self._only(call)
        if self._private:
            raise _Reply(422)
        return Response(200, {}, {"enabled": self.reporting})

    def _put_reporting(self, call: Call) -> Response:
        self._body(call)
        if self._private:
            raise _Reply(422)
        self.reporting = "private-vulnerability-reporting" not in self.ignored
        return Response(204)

    def _get_forks(self, call: Call) -> Response:
        self._only(call)
        if self._private:
            raise _Reply(422)
        return Response(200, {}, {"approval_policy": self.fork_policy})

    def _put_forks(self, call: Call) -> Response:
        body = self._body(call, "approval_policy")
        if self._private:
            raise _Reply(422)
        if "fork-pr-contributor-approval" not in self.ignored:
            self.fork_policy = body["approval_policy"]
        return Response(204)

    def _codeql_available(self) -> None:
        if self._private and not self.ghas:
            raise respuesta(403, SIN_GHAS)

    def _get_codeql(self, call: Call) -> Response:
        self._codeql_available()
        self._only(call)
        return Response(200, {}, copy.deepcopy(self.codeql))

    def _patch_codeql(self, call: Call) -> Response:
        self._codeql_available()
        body = self._body(call, "state")
        if self.codeql_after == "listo":
            self.finish_codeql()
        elif self.codeql_after == "sin-lenguajes":
            self.codeql = {"state": body["state"], "languages": []}
        return Response(202, {}, {"run_id": 5, "run_url": "https://example.invalid/5"})

    def _list_analyses(self, call: Call) -> Response:
        self._codeql_available()
        self._only(call, "tool_name")
        if not self.analyses:
            raise respuesta(404, "no analysis found")
        return self._page(call, self.analyses)
