"""Los ajustes de la capa github (T-12): lo que escriben, lo que comparan y sus fallos.

El test de equivalencia compara en los dos sentidos con los ajustes reales de
Menairos (tests/data/entorno_github), leídos una vez por la API.
"""

import copy
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from ayuda_entorno import git, proyecto_con_commit
from doble_ajustes import (
    AJUSTES_REALES,
    CI,
    CLAVE_POR_DEFECTO,
    SIN_PRO,
    SIN_SECRETOS,
    USER_ID,
    FakeSettingsGitHub,
    cuerpo,
)
from doble_sistema import FakeSystem, preparado
from test_entorno_github import URL, capa, pasos

from menairos.environment.github_ruleset import ruleset_body, ruleset_differences
from menairos.environment.github_settings import SETTINGS
from menairos.labels import BASE_LABELS

R = "repos/ejemplo/demo-proyecto"
NOMBRES = [ajuste.name for ajuste in SETTINGS]


@pytest.fixture
def sistema(tmp_path: Path) -> FakeSystem:
    return preparado(tmp_path)


def enlazado(sistema: FakeSystem, *, visibilidad: str = "publico") -> Path:
    raiz = proyecto_con_commit(sistema, visibilidad=visibilidad)
    git(sistema, raiz, "remote", "add", "origin", URL)
    return raiz


def estados_de(resultado: Any) -> dict[str, str]:
    return {p.name: p.state for p in resultado.steps if p.name in NOMBRES}


# ── Equivalencia con Menairos ───────────────────────────────────────────────

# Lo que tiene Menairos y la capa no gestiona, con su valor: son los valores por
# defecto de GitHub, que nadie cambió en T-01 ni en T-02.
SIN_GESTIONAR = {
    ("repo", "private"): False,  # la visibilidad se comprueba, no se cambia
    ("repo", "visibility"): "public",
    ("repo", "archived"): False,
    ("repo", "default_branch"): "main",  # se comprueba, no se cambia
    ("repo", "disabled"): False,
    ("repo", "fork"): False,
    ("repo", "is_template"): False,
    ("repo", "topics"): [],
    ("repo", "allow_forking"): True,
    ("repo", "allow_update_branch"): False,
    ("repo", "has_discussions"): False,
    ("repo", "has_downloads"): False,
    ("repo", "has_issues"): True,
    ("repo", "has_pages"): False,
    ("repo", "has_projects"): True,
    ("repo", "has_pull_requests"): True,
    ("repo", "has_wiki"): True,
    ("repo", "merge_commit_message"): "PR_TITLE",
    ("repo", "merge_commit_title"): "MERGE_MESSAGE",
    ("repo", "pull_request_creation_policy"): "all",
    ("repo", "squash_merge_commit_message"): "COMMIT_MESSAGES",
    ("repo", "squash_merge_commit_title"): "COMMIT_OR_PR_TITLE",
    ("repo", "use_squash_pr_title_as_default"): False,
    ("repo", "web_commit_signoff_required"): False,
    ("seguridad", "secret_scanning_non_provider_patterns"): {"status": "disabled"},
    ("seguridad", "secret_scanning_validity_checks"): {"status": "disabled"},
    # Lo elige GitHub al activar la configuración por defecto.
    ("codeql", "query_suite"): "default",
    ("codeql", "threat_model"): "remote",
    ("codeql", "schedule"): "weekly",
    ("codeql", "runner_type"): "standard",
    ("codeql", "runner_label"): "",
}
# Etiquetas que no son de BASE_LABELS: las de GitHub y las áreas de spec publicar.
ETIQUETAS_DE_GITHUB = {
    "accessibility",
    "bug",
    "documentation",
    "duplicate",
    "enhancement",
    "good first issue",
    "help wanted",
    "invalid",
    "question",
    "wontfix",
}


def _plano(datos: dict[str, Any]) -> dict[tuple[str, str], Any]:
    """Los ajustes de unas respuestas como ``{(grupo, campo): valor}``."""
    repo = dict(datos["repo"])
    seguridad = repo.pop("security_and_analysis")
    grupos = {
        "repo": repo,
        "seguridad": seguridad,
        "ruleset": datos["ruleset"],
        "alertas": {"codigo": datos["vulnerability-alerts"]},
        "actualizaciones": datos["automated-security-fixes"],
        "informe": datos["private-vulnerability-reporting"],
        "forks": datos["fork-pr-contributor-approval"],
        "codeql": datos["default-setup"],
        "etiquetas": {
            e["name"]: (e["color"], e["description"]) for e in datos["labels"]
        },
    }
    return {
        (g, c): valor for g, campos in grupos.items() for c, valor in campos.items()
    }


def _leido(doble: FakeSettingsGitHub) -> dict[str, Any]:
    """Cómo quedó el doble, con la forma de los datos reales y sin metadatos."""
    repo = {
        k: v
        for k, v in doble.repo_data.items()
        if k
        not in ("full_name", "permissions", "private", "archived", "default_branch")
    }
    (ruleset,) = doble.rulesets
    return {
        "repo": repo,
        "ruleset": {k: v for k, v in ruleset.items() if k not in ("id", "source")},
        "vulnerability-alerts": 204 if doble.alerts else 404,
        "automated-security-fixes": doble.fixes,
        "private-vulnerability-reporting": {"enabled": doble.reporting},
        "fork-pr-contributor-approval": {"approval_policy": doble.fork_policy},
        "default-setup": doble.codeql,
        "labels": doble.labels,
    }


def test_la_capa_aplica_los_ajustes_de_menairos(sistema: FakeSystem) -> None:
    """Un repo como los nuevos queda igual que Menairos, salvo lo declarado."""
    doble = FakeSettingsGitHub()
    doble.codeql_after = "listo"
    assert capa(sistema, doble, enlazado(sistema)).green
    real, aplicado = _plano(AJUSTES_REALES), _plano(_leido(doble))
    for clave in [k for k in real if k[0] == "etiquetas"]:
        if clave[1] in ETIQUETAS_DE_GITHUB or clave[1].startswith("area:"):
            del real[clave]
    solo_real = {k: v for k, v in real.items() if k not in aplicado}
    distintos = {k for k in real if k in aplicado and real[k] != aplicado[k]}
    assert solo_real == SIN_GESTIONAR
    assert distintos == set()
    assert set(aplicado) - set(real) == set()


def test_con_los_ajustes_reales_todo_esta_ok_y_no_se_escribe(
    sistema: FakeSystem,
) -> None:
    doble = FakeSettingsGitHub()
    doble.load_real()
    resultado = capa(sistema, doble, enlazado(sistema))
    assert estados_de(resultado) == dict.fromkeys(NOMBRES, "ok")
    assert [p.warnings for p in resultado.steps if p.warnings] == []
    assert doble.writes() == []
    assert resultado.green


def test_cada_ajuste_envia_su_ruta_y_su_cuerpo(sistema: FakeSystem) -> None:
    """Las rutas y los cuerpos del plan, escritos aquí y no tomados del código."""
    doble = FakeSettingsGitHub()
    for label in BASE_LABELS[1:]:
        doble.add_label(label.name)
    capa(sistema, doble, enlazado(sistema))
    enviado = [(c.method, c.path, c.body) for c in doble.calls if c.method != "GET"]
    activado = {"status": "enabled"}
    assert enviado == [
        (
            "PATCH",
            R,
            {
                "allow_merge_commit": False,
                "allow_rebase_merge": False,
                "delete_branch_on_merge": True,
            },
        ),
        (
            "POST",
            f"{R}/rulesets",
            {
                "name": "Proteger main",
                "target": "branch",
                "enforcement": "active",
                "bypass_actors": [
                    {
                        "actor_id": USER_ID,
                        "actor_type": "User",
                        "bypass_mode": "pull_request",
                    }
                ],
                "conditions": {
                    "ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}
                },
                "rules": [
                    {"type": "deletion"},
                    {"type": "non_fast_forward"},
                    {
                        "type": "pull_request",
                        "parameters": {
                            "required_approving_review_count": 0,
                            "dismiss_stale_reviews_on_push": False,
                            "require_code_owner_review": False,
                            "require_last_push_approval": False,
                            "required_review_thread_resolution": False,
                            "allowed_merge_methods": ["squash"],
                        },
                    },
                    {
                        "type": "required_status_checks",
                        "parameters": {
                            "strict_required_status_checks_policy": True,
                            "do_not_enforce_on_create": False,
                            "required_status_checks": [{"context": "ci"}],
                        },
                    },
                ],
            },
        ),
        ("PATCH", R, {"allow_auto_merge": True}),
        (
            "PATCH",
            R,
            {
                "security_and_analysis": {
                    "secret_scanning": activado,
                    "secret_scanning_push_protection": activado,
                }
            },
        ),
        ("PUT", f"{R}/vulnerability-alerts", None),
        ("PUT", f"{R}/private-vulnerability-reporting", None),
        (
            "PUT",
            f"{R}/actions/permissions/fork-pr-contributor-approval",
            {"approval_policy": "all_external_contributors"},
        ),
        (
            "POST",
            f"{R}/labels",
            {
                "name": "tipo:tarea",
                "color": "1d76db",
                "description": "Unidad de trabajo planificada del método",
            },
        ),
        ("PATCH", f"{R}/code-scanning/default-setup", {"state": "configured"}),
    ]


def test_la_segunda_ejecucion_no_escribe(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    raiz = enlazado(sistema)
    primera = capa(sistema, doble, raiz)
    assert estados_de(primera) == dict.fromkeys(NOMBRES, "hecho") | {
        "actualizaciones": "ok",
        "CodeQL": "manual",
    }
    doble.finish_codeql()
    doble.calls.clear()
    segunda = capa(sistema, doble, raiz)
    assert estados_de(segunda) == dict.fromkeys(NOMBRES, "ok")
    assert doble.writes() == []
    # user; repo, ramas y rama por defecto; fusión; ruleset (lista, uno y ci.yml);
    # y uno por cada uno de los otros ocho ajustes.
    assert len(doble.calls) == 1 + 3 + 1 + 3 + 8
    assert segunda.green


def test_la_excepcion_es_del_usuario_de_la_sesion(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.user["id"] = 2002
    raiz = enlazado(sistema)
    capa(sistema, doble, raiz)
    (ruleset,) = doble.rulesets
    assert [a["actor_id"] for a in ruleset["bypass_actors"]] == [2002]
    doble.user["id"] = 3003
    assert pasos(capa(sistema, doble, raiz))["ruleset"].state == "manual"


def test_la_github_app_es_manual_y_no_verificable(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.load_real()
    app = capa(sistema, doble, enlazado(sistema)).steps[-1]
    assert (app.name, app.state, app.verifiable) == ("GitHub App", "manual", False)
    assert "menairos-agente" in app.detail
    assert len(app.lists["que_mirar"]) == 2
    # Sin permisos, GitHub solo deja instalarla en la cuenta (prueba real de T-14).
    assert "en la cuenta" in app.detail and "T-26" in app.lists["que_mirar"][1]


# ── Fallos ──────────────────────────────────────────────────────────────────

ESCRITURAS = [
    ("PATCH", R, "fusión"),
    ("POST", f"{R}/rulesets", "ruleset"),
    ("PUT", f"{R}/vulnerability-alerts", "alertas"),
    ("PUT", f"{R}/private-vulnerability-reporting", "informe privado"),
    (
        "PUT",
        f"{R}/actions/permissions/fork-pr-contributor-approval",
        "PR de forks",
    ),
    ("POST", f"{R}/labels", "etiquetas"),
    ("PATCH", f"{R}/code-scanning/default-setup", "CodeQL"),
]


@pytest.mark.parametrize("guardado", [True, False], ids=["guardado", "sin-guardar"])
@pytest.mark.parametrize(("metodo", "ruta", "nombre"), ESCRITURAS)
def test_un_fallo_a_mitad_se_completa_en_la_siguiente(
    sistema: FakeSystem, metodo: str, ruta: str, nombre: str, guardado: bool
) -> None:
    doble = FakeSettingsGitHub()
    raiz = enlazado(sistema)
    doble.fail(502, method=metodo, path=ruta, apply=guardado)
    primera = capa(sistema, doble, raiz)
    assert primera.steps[-1].name == nombre
    assert primera.steps[-1].state == "error"
    assert "Puede que GitHub guardara el cambio" in primera.steps[-1].detail
    assert primera.not_run == [*NOMBRES[NOMBRES.index(nombre) + 1 :], "GitHub App"]
    capa(sistema, doble, raiz)
    doble.finish_codeql()
    assert capa(sistema, doble, raiz).green
    nombres = [label["name"] for label in doble.labels]
    assert len(nombres) == len(set(nombres)) == len(BASE_LABELS)
    assert len(doble.rulesets) == 1


@pytest.mark.parametrize(("metodo", "ruta", "nombre"), ESCRITURAS)
def test_una_escritura_con_un_2xx_ilegible_se_da_por_hecha(
    sistema: FakeSystem, metodo: str, ruta: str, nombre: str
) -> None:
    """#70: la relectura ya dice si se guardó; la respuesta no hace falta."""
    raiz = enlazado(sistema)

    def pasos_y_escrituras(ilegible: bool) -> tuple[list[str], int]:
        doble = FakeSettingsGitHub()
        if ilegible:
            doble.fail(200, method=metodo, path=ruta, apply=True, text="<html>")
        pasos = capa(sistema, doble, raiz).steps
        escrituras = [c for c in doble.calls if c.method != "GET"]
        return [f"{p.name}: {p.state}" for p in pasos], len(escrituras)

    limpio, ilegible = pasos_y_escrituras(False), pasos_y_escrituras(True)
    assert ilegible == limpio
    assert f"{nombre}: error" not in ilegible[0]


@pytest.mark.parametrize("numero", [2, 3])
def test_los_otros_dos_patch_del_repo_tambien_se_completan(
    sistema: FakeSystem, numero: int
) -> None:
    """Los tres van a la misma ruta: aquí fallan auto-merge y secretos."""
    doble = FakeSettingsGitHub()
    raiz = enlazado(sistema)
    original = doble.send
    vistos: list[int] = []

    def send(request: Any, timeout: float) -> Any:
        if request.method == "PATCH" and request.path == R:
            vistos.append(1)
            if len(vistos) == numero:
                doble.fail(500, method="PATCH", path=R)
        return original(request, timeout)

    doble.send = send  # pyright: ignore[reportAttributeAccessIssue]
    primera = capa(sistema, doble, raiz)
    assert primera.steps[-1].name == ("auto-merge" if numero == 2 else "secretos")
    assert primera.steps[-1].state == "error"
    capa(sistema, doble, raiz)
    doble.finish_codeql()
    assert capa(sistema, doble, raiz).green


def test_tras_un_error_no_se_escribe_nada_mas(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.fail(500, method="PUT", path=f"{R}/vulnerability-alerts")
    capa(sistema, doble, enlazado(sistema))
    assert doble.writes()[-1] == f"PUT {R}/vulnerability-alerts"


@pytest.mark.parametrize(
    ("ignorado", "nombre"),
    [
        ("delete_branch_on_merge", "fusión"),
        ("rulesets", "ruleset"),
        ("allow_auto_merge", "auto-merge"),
        ("secret_scanning_push_protection", "secretos"),
        ("vulnerability-alerts", "alertas"),
        ("private-vulnerability-reporting", "informe privado"),
        ("fork-pr-contributor-approval", "PR de forks"),
    ],
)
def test_un_cambio_que_github_no_guarda_es_un_error(
    sistema: FakeSystem, ignorado: str, nombre: str
) -> None:
    doble = FakeSettingsGitHub()
    doble.ignored.add(ignorado)
    ultimo = capa(sistema, doble, enlazado(sistema)).steps[-1]
    assert (ultimo.name, ultimo.state) == (nombre, "error")
    assert "GitHub aceptó el cambio, pero" in ultimo.detail
    assert doble.sleeps == [1.0, 2.0, 4.0]


# ── GitHub tarda en mostrar algunos cambios (P14) ───────────────────────────

FORKS = f"{R}/actions/permissions/fork-pr-contributor-approval"


@pytest.mark.parametrize("lecturas", [1, 2, 3])
@pytest.mark.parametrize(
    ("metodo", "ruta", "nombre"),
    [
        ("PATCH", R, "fusión"),
        ("POST", f"{R}/rulesets", "ruleset"),
        ("PUT", f"{R}/vulnerability-alerts", "alertas"),
        ("PUT", FORKS, "PR de forks"),
    ],
)
def test_un_cambio_que_tarda_en_verse_se_relee_y_no_se_reescribe(
    sistema: FakeSystem, metodo: str, ruta: str, nombre: str, lecturas: int
) -> None:
    """Lo que pasó en la prueba real: el PUT se guardó y el GET daba lo anterior."""
    doble = FakeSettingsGitHub()
    raiz = enlazado(sistema)
    doble.stale[ruta] = lecturas
    resultado = capa(sistema, doble, raiz)
    assert pasos(resultado)[nombre].state == "hecho"
    assert doble.sleeps == [1.0, 2.0, 4.0][:lecturas]
    # A la ruta del repo van dos PATCH más, de otros ajustes: se mira el cuerpo.
    escrituras = [
        call
        for call in doble.calls_to(metodo, re.escape(ruta))
        if ruta != R or "delete_branch_on_merge" in call.body
    ]
    assert len(escrituras) == 1
    assert resultado.not_run == []


def test_un_cambio_que_no_llega_a_verse_es_un_error(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.stale[FORKS] = 4
    ultimo = capa(sistema, doble, enlazado(sistema)).steps[-1]
    assert (ultimo.name, ultimo.state) == ("PR de forks", "error")
    assert doble.sleeps == [1.0, 2.0, 4.0]
    assert len(doble.calls_to("GET", FORKS)) == 1 + 1 + 3
    assert len(doble.calls_to("PUT", FORKS)) == 1


def test_sin_escribir_o_si_se_ve_a_la_primera_no_se_espera(
    sistema: FakeSystem,
) -> None:
    doble = FakeSettingsGitHub()
    raiz = enlazado(sistema)
    assert capa(sistema, doble, raiz, check_only=True).not_run == []
    assert doble.sleeps == []
    capa(sistema, doble, raiz)  # CodeQL: configurado, y aún sin lenguajes
    capa(sistema, doble, raiz)
    assert doble.sleeps == []


def test_un_manual_no_para_los_demas_ajustes(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.rulesets = [_ruleset(enforcement="disabled")]
    resultado = capa(sistema, doble, enlazado(sistema))
    assert pasos(resultado)["ruleset"].state == "manual"
    assert pasos(resultado)["etiquetas"].state == "hecho"
    assert resultado.not_run == []
    assert not resultado.green


# ── Repos privados ──────────────────────────────────────────────────────────


def test_en_privado_sin_pro_lo_que_no_hay_es_un_aviso(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub(private=True)
    resultado = capa(sistema, doble, enlazado(sistema, visibilidad="privado"))
    estados = estados_de(resultado)
    avisados = {p.name for p in resultado.steps if p.warnings}
    assert avisados == {"ruleset", "auto-merge", "secretos", "CodeQL"}
    assert {estados[nombre] for nombre in avisados} == {"ok"}
    assert SIN_PRO in pasos(resultado)["ruleset"].warnings[0]
    assert estados["fusión"] == estados["alertas"] == estados["etiquetas"] == "hecho"
    rutas = {call.path for call in doble.calls}
    assert f"{R}/private-vulnerability-reporting" not in rutas
    assert not [ruta for ruta in rutas if "fork-pr" in ruta]
    assert resultado.green
    segunda = capa(sistema, doble, enlazado_ya(sistema))
    assert set(estados_de(segunda).values()) == {"ok"}


def test_en_privado_comprobar_puede_quedar_en_verde(sistema: FakeSystem) -> None:
    """Sin escribir no se sabe si el plan lo tiene: es manual no verificable."""
    doble = FakeSettingsGitHub(private=True)
    raiz = enlazado(sistema, visibilidad="privado")
    assert capa(sistema, doble, raiz).green
    escrituras = doble.writes()
    comprobado = capa(sistema, doble, raiz, check_only=True)
    assert comprobado.green
    dudosos = {p.name for p in comprobado.steps if not p.verifiable}
    assert dudosos == {"auto-merge", "secretos", "GitHub App"}
    assert pasos(comprobado)["secretos"].order == "menairos entorno github"
    assert doble.writes() == escrituras


@pytest.mark.parametrize(
    "apagado", ["secret_scanning", "secret_scanning_push_protection"]
)
def test_en_privado_con_secretos_a_medias_comprobar_no_queda_en_verde(
    sistema: FakeSystem, apagado: str
) -> None:
    """Si uno de los dos está activado, el plan los tiene: sí se puede comprobar."""
    doble = FakeSettingsGitHub(private=True, pro=True, ghas=True)
    doble.codeql_after = "listo"
    raiz = enlazado(sistema, visibilidad="privado")
    assert capa(sistema, doble, raiz).green
    doble.repo_data["security_and_analysis"][apagado] = {"status": "disabled"}
    comprobado = capa(sistema, doble, raiz, check_only=True)
    paso = pasos(comprobado)["secretos"]
    assert (paso.state, paso.verifiable) == ("manual", True)
    assert not comprobado.green


def test_un_404_del_ruleset_recien_creado_se_relee(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.fail(404, method="GET", path=re.compile(rf"{R}/rulesets/[0-9]+"))
    resultado = capa(sistema, doble, enlazado(sistema))
    assert pasos(resultado)["ruleset"].state == "hecho"
    assert doble.sleeps == [1.0]
    assert len(doble.calls_to("POST", f"{R}/rulesets")) == 1


def test_en_publico_comprobar_no_da_por_bueno_lo_que_falta(
    sistema: FakeSystem,
) -> None:
    doble = FakeSettingsGitHub()
    comprobado = capa(sistema, doble, enlazado(sistema), check_only=True)
    for nombre in ("auto-merge", "secretos"):
        paso = pasos(comprobado)[nombre]
        assert (paso.state, paso.verifiable) == ("manual", True)
    assert not comprobado.green


def enlazado_ya(sistema: FakeSystem) -> Path:
    return sistema.home() / "proyectos" / "demo-proyecto"


def test_en_privado_con_pro_y_ghas_se_aplica_todo(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub(private=True, pro=True, ghas=True)
    doble.codeql_after = "listo"
    resultado = capa(sistema, doble, enlazado(sistema, visibilidad="privado"))
    assert resultado.green
    assert [p.name for p in resultado.steps if p.warnings] == []
    assert len(doble.rulesets) == 1


def test_el_ruleset_de_un_privado_tambien_avisa_si_falla_el_post(
    sistema: FakeSystem,
) -> None:
    doble = FakeSettingsGitHub(private=True, pro=True, ghas=True)
    doble.fail(
        403, method="POST", path=f"{R}/rulesets", body=cuerpo(403, "cambia de plan")
    )
    resultado = capa(sistema, doble, enlazado(sistema, visibilidad="privado"))
    paso = pasos(resultado)["ruleset"]
    assert paso.state == "ok"
    assert "«cambia de plan»" in paso.warnings[0]


def test_un_422_del_ruleset_en_privado_es_un_error(sistema: FakeSystem) -> None:
    """Un 422 puede ser un cuerpo no válido: main quedaría sin proteger y en verde."""
    doble = FakeSettingsGitHub(private=True, pro=True, ghas=True)
    doble.fail(422, method="POST", path=f"{R}/rulesets")
    resultado = capa(sistema, doble, enlazado(sistema, visibilidad="privado"))
    assert pasos(resultado)["ruleset"].state == "error"


def test_un_403_al_leer_el_ci_no_cuenta_como_sin_pro(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub(private=True, pro=True, ghas=True)
    doble.fail(403, path=f"{R}/contents/{CI}")
    resultado = capa(sistema, doble, enlazado(sistema, visibilidad="privado"))
    assert pasos(resultado)["ruleset"].state == "error"


LIMITE = {"x-ratelimit-remaining": "0"}


@pytest.mark.parametrize("ruta", [f"{R}/rulesets", f"{R}/code-scanning/default-setup"])
def test_el_limite_de_uso_en_privado_es_un_error(
    sistema: FakeSystem, ruta: str
) -> None:
    doble = FakeSettingsGitHub(private=True)
    doble.fail(403, path=ruta, headers=LIMITE, body=cuerpo(403, SIN_PRO))
    ultimo = capa(sistema, doble, enlazado(sistema, visibilidad="privado")).steps[-1]
    assert ultimo.state == "error"
    assert "Límite de uso" in ultimo.detail


def test_un_token_sin_permiso_en_privado_es_un_error(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub(private=True)
    mensaje = "Resource not accessible by personal access token"
    doble.fail(403, path=f"{R}/rulesets", body=cuerpo(403, mensaje))
    ultimo = capa(sistema, doble, enlazado(sistema, visibilidad="privado")).steps[-1]
    assert (ultimo.name, ultimo.state) == ("ruleset", "error")


@pytest.mark.parametrize(
    ("ruta", "nombre"),
    [
        (f"{R}/rulesets", "ruleset"),
        (f"{R}/code-scanning/default-setup", "CodeQL"),
    ],
)
def test_un_403_en_publico_es_un_error(
    sistema: FakeSystem, ruta: str, nombre: str
) -> None:
    doble = FakeSettingsGitHub()
    doble.fail(403, path=ruta, body=cuerpo(403, SIN_PRO))
    ultimo = capa(sistema, doble, enlazado(sistema)).steps[-1]
    assert (ultimo.name, ultimo.state) == (nombre, "error")


def _falla_el_patch_con(
    doble: FakeSettingsGitHub, campo: str, codigo: int, mensaje: str
) -> None:
    """Falla solo el PATCH del repo que lleva ``campo``."""
    original = doble.send

    def send(request: Any, timeout: float) -> Any:
        if request.method == "PATCH" and campo in (request.body or {}):
            doble.fail(codigo, method="PATCH", path=R, body=cuerpo(codigo, mensaje))
        return original(request, timeout)

    doble.send = send  # pyright: ignore[reportAttributeAccessIssue]


@pytest.mark.parametrize("codigo", [None, 403, 422])
def test_en_privado_el_auto_merge_no_impide_llegar_al_ruleset(
    sistema: FakeSystem, codigo: int | None
) -> None:
    """No se sabe si GitHub lo rechaza o lo ignora: los dos son un aviso."""
    doble = FakeSettingsGitHub(private=True)
    if codigo is not None:
        _falla_el_patch_con(doble, "allow_auto_merge", codigo, "no en tu plan")
    resultado = capa(sistema, doble, enlazado(sistema, visibilidad="privado"))
    assert NOMBRES.index("ruleset") < NOMBRES.index("auto-merge")
    assert pasos(resultado)["fusión"].state == "hecho"
    assert pasos(resultado)["ruleset"].warnings
    paso = pasos(resultado)["auto-merge"]
    assert (paso.state, len(paso.warnings)) == ("ok", 1)
    # Si no hay error, primero se descarta que solo tarde en verse.
    assert doble.sleeps == ([1.0, 2.0, 4.0] if codigo is None else [])
    assert pasos(resultado)["etiquetas"].state == "hecho"


@pytest.mark.parametrize("codigo", [403, 422])
def test_en_publico_un_fallo_del_auto_merge_es_un_error(
    sistema: FakeSystem, codigo: int
) -> None:
    doble = FakeSettingsGitHub()
    _falla_el_patch_con(doble, "allow_auto_merge", codigo, "no en tu plan")
    ultimo = capa(sistema, doble, enlazado(sistema)).steps[-1]
    assert (ultimo.name, ultimo.state) == ("auto-merge", "error")


@pytest.mark.parametrize(
    ("privado", "codigo", "mensaje", "estado"),
    [
        (True, 422, SIN_SECRETOS, "ok"),
        (True, 422, "Validation Failed", "error"),
        (True, 403, SIN_SECRETOS, "error"),
        (False, 422, SIN_SECRETOS, "error"),
    ],
)
def test_el_escaneo_de_secretos_que_no_hay(
    sistema: FakeSystem, privado: bool, codigo: int, mensaje: str, estado: str
) -> None:
    doble = FakeSettingsGitHub(private=privado, pro=True, ghas=True)
    _falla_el_patch_con(doble, "security_and_analysis", codigo, mensaje)
    visibilidad = "privado" if privado else "publico"
    resultado = capa(sistema, doble, enlazado(sistema, visibilidad=visibilidad))
    assert pasos(resultado)["secretos"].state == estado


# ── Ruleset ─────────────────────────────────────────────────────────────────


def _ruleset(**cambios: Any) -> dict[str, Any]:
    """El ruleset real con otros valores de primer nivel."""
    real = copy.deepcopy(AJUSTES_REALES["ruleset"])
    return {"id": 77, "source": "ejemplo/demo-proyecto", **real, **cambios}


def _regla(ruleset: dict[str, Any], tipo: str) -> dict[str, Any]:
    (regla,) = [r for r in ruleset["rules"] if r["type"] == tipo]
    return regla["parameters"]


def _pr(**valores: Any) -> Callable[[dict[str, Any]], None]:
    return lambda r: _regla(r, "pull_request").update(valores)


def _checks(**valores: Any) -> Callable[[dict[str, Any]], None]:
    return lambda r: _regla(r, "required_status_checks").update(valores)


YO = {"actor_id": USER_ID, "actor_type": "User", "bypass_mode": "pull_request"}
ROL = {"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "pull_request"}

DISTINTOS: dict[str, tuple[Callable[[dict[str, Any]], Any], str]] = {
    "disabled": (lambda r: r.update(enforcement="disabled"), "el estado"),
    "evaluate": (lambda r: r.update(enforcement="evaluate"), "el estado"),
    "etiquetas": (lambda r: r.update(target="tag"), "a qué se aplica"),
    "otra-rama": (
        lambda r: r["conditions"]["ref_name"].update(include=["refs/heads/dev"]),
        "las ramas",
    ),
    "exclude": (
        lambda r: r["conditions"]["ref_name"].update(exclude=["refs/heads/main"]),
        "las ramas",
    ),
    "always": (
        lambda r: r.update(bypass_actors=[YO | {"bypass_mode": "always"}]),
        "las excepciones",
    ),
    "exempt": (
        lambda r: r.update(bypass_actors=[YO | {"bypass_mode": "exempt"}]),
        "las excepciones",
    ),
    "otra-excepcion": (
        lambda r: r.update(bypass_actors=[YO, ROL]),
        "las excepciones",
    ),
    "sin-excepcion": (lambda r: r.update(bypass_actors=[]), "las excepciones"),
    "excepciones-ocultas": (
        lambda r: r.pop("bypass_actors"),
        "las excepciones: GitHub no lo muestra",
    ),
    "una-aprobacion": (
        _pr(required_approving_review_count=1),
        "pull_request.required_approving_review_count",
    ),
    "otra-fusion": (
        _pr(allowed_merge_methods=["squash", "merge"]),
        "pull_request.allowed_merge_methods",
    ),
    "revisores": (
        _pr(required_reviewers=[{"minimum_approvals": 1}]),
        "pull_request.required_reviewers",
    ),
    "parametro-nuevo": (_pr(algo_nuevo=True), "pull_request.algo_nuevo"),
    "parametro-ausente": (
        lambda r: _regla(r, "pull_request").pop("allowed_merge_methods"),
        "pull_request.allowed_merge_methods: falta",
    ),
    "sin-strict": (
        _checks(strict_required_status_checks_policy=False),
        "required_status_checks.strict_required_status_checks_policy",
    ),
    "no-al-crear": (
        _checks(do_not_enforce_on_create=True),
        "required_status_checks.do_not_enforce_on_create",
    ),
    "sin-ci": (
        _checks(required_status_checks=[{"context": "otro"}]),
        "el check «ci»: falta",
    ),
    "ci-de-una-app": (
        _checks(required_status_checks=[{"context": "ci", "integration_id": 9}]),
        "solo vale el de la app 9",
    ),
    "ci-repetido": (
        _checks(
            required_status_checks=[
                {"context": "ci"},
                {"context": "ci", "integration_id": 9},
            ]
        ),
        "el check «ci»: repetido",
    ),
    "sin-una-regla": (lambda r: r["rules"].pop(0), "la regla deletion: falta"),
    "regla-repetida": (
        lambda r: r["rules"].append({"type": "deletion"}),
        "la regla deletion: está repetida",
    ),
    "regla-desconocida": (
        lambda r: r["rules"].append({"type": "merge_queue"}),
        "la regla merge_queue: no es de Menairos",
    ),
    "sin-reglas": (lambda r: r.pop("rules"), "la regla deletion: falta"),
}


@pytest.mark.parametrize("caso", DISTINTOS)
def test_un_ruleset_distinto_es_manual_con_sus_diferencias(
    sistema: FakeSystem, caso: str
) -> None:
    cambiar, diferencia = DISTINTOS[caso]
    doble = FakeSettingsGitHub()
    doble.load_real()
    ruleset = _ruleset()
    cambiar(ruleset)
    doble.rulesets = [ruleset]
    antes = copy.deepcopy(ruleset)
    resultado = capa(sistema, doble, enlazado(sistema))
    paso = pasos(resultado)["ruleset"]
    assert paso.state == "manual"
    assert paso.lists["diferencias"][0].startswith(diferencia) or (
        diferencia in paso.lists["diferencias"][0]
    )
    if caso != "sin-reglas":
        assert len(paso.lists["diferencias"]) == 1
    assert doble.writes() == []
    assert doble.rulesets == [antes]


def test_un_check_de_mas_es_ok_con_aviso(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.load_real()
    ruleset = _ruleset()
    _checks(
        required_status_checks=[
            {"context": "ci"},
            {"context": "politica", "integration_id": 9},
        ]
    )(ruleset)
    doble.rulesets = [ruleset]
    paso = pasos(capa(sistema, doble, enlazado(sistema)))["ruleset"]
    assert (paso.state, paso.warnings) == ("ok", ["exige también el check «politica»"])


def test_el_ruleset_se_busca_en_todas_las_paginas(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.load_real()
    otros = [_ruleset(id=1000 + n, name=f"otro {n}") for n in range(120)]
    doble.rulesets = [*otros, *doble.rulesets]
    assert pasos(capa(sistema, doble, enlazado(sistema)))["ruleset"].state == "ok"
    consulta = doble.calls_to("GET", f"{R}/rulesets")[0].query
    assert consulta["includes_parents"] == "false"


def test_dos_rulesets_con_el_mismo_nombre_es_manual(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.load_real()
    doble.rulesets.append(_ruleset(id=78))
    assert pasos(capa(sistema, doble, enlazado(sistema)))["ruleset"].state == "manual"


def test_sin_ci_en_main_el_ruleset_avisa(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.contents = set()
    paso = pasos(capa(sistema, doble, enlazado(sistema)))["ruleset"]
    assert paso.state == "hecho"
    assert "ningún PR se podrá fusionar" in paso.warnings[0]


def test_el_ruleset_real_no_tiene_diferencias() -> None:
    real = AJUSTES_REALES["ruleset"]
    assert ruleset_differences(real, ruleset_body(USER_ID)) == ([], [])


# ── Dependabot y etiquetas ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("respuesta", "estado"),
    [
        ({"enabled": False, "paused": False}, "ok"),
        ({"enabled": True, "paused": False}, "manual"),
        ({"enabled": True, "paused": True}, "manual"),
        ({}, "manual"),
        (None, "ok"),
    ],
)
def test_las_actualizaciones_se_leen_de_enabled(
    sistema: FakeSystem, respuesta: dict[str, Any] | None, estado: str
) -> None:
    doble = FakeSettingsGitHub()
    doble.load_real()
    doble.fixes = respuesta
    paso = pasos(capa(sistema, doble, enlazado(sistema)))["actualizaciones"]
    assert paso.state == estado
    assert doble.writes() == []
    if estado == "manual":
        ajustes = "https://github.com/ejemplo/demo-proyecto/settings/security_analysis"
        assert paso.detail.endswith(ajustes)


def test_otro_404_de_las_alertas_es_un_error(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.fail(404, method="GET", path=f"{R}/vulnerability-alerts")
    ultimo = capa(sistema, doble, enlazado(sistema)).steps[-1]
    assert (ultimo.name, ultimo.state) == ("alertas", "error")
    assert doble.calls_to("PUT", f"{R}/vulnerability-alerts") == []


def test_las_etiquetas_se_leen_de_todas_las_paginas(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    for numero in range(120):
        doble.add_label(f"otra-{numero}")
    for label in BASE_LABELS:
        doble.add_label(label.name.upper(), "000000", "cambiada a mano")
    paso = pasos(capa(sistema, doble, enlazado(sistema)))["etiquetas"]
    assert paso.state == "ok"
    assert doble.calls_to("POST", f"{R}/labels") == []
    assert doble.labels[-1]["description"] == "cambiada a mano"


# ── CodeQL ──────────────────────────────────────────────────────────────────


def _codeql(sistema: FakeSystem, doble: FakeSettingsGitHub) -> Any:
    return pasos(capa(sistema, doble, enlazado(sistema)))["CodeQL"]


def _patches(doble: FakeSettingsGitHub) -> int:
    return len(doble.calls_to("PATCH", f"{R}/code-scanning/default-setup"))


def test_codeql_configurado_sin_lenguajes_es_manual(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.codeql = {"state": "configured", "languages": []}
    paso = _codeql(sistema, doble)
    assert (paso.state, paso.order) == ("manual", "menairos entorno github")
    assert _patches(doble) == 0


@pytest.mark.parametrize("despues", ["sin-lenguajes", "sin-estado"])
def test_codeql_que_aun_se_esta_activando_es_manual(
    sistema: FakeSystem, despues: str
) -> None:
    doble = FakeSettingsGitHub()
    doble.codeql_after = despues
    paso = _codeql(sistema, doble)
    assert paso.state == "manual"
    assert "repite la orden" in paso.detail
    assert _patches(doble) == 1


def test_codeql_sin_codigo_no_se_activa(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.languages = {}
    paso = _codeql(sistema, doble)
    assert paso.state == "manual"
    assert "no ve código" in paso.detail
    assert _patches(doble) == 0


def test_codeql_avanzado_no_se_toca(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    propio = ".github/workflows/codeql.yml:analyze"
    doble.analyses = [{"analysis_key": CLAVE_POR_DEFECTO}, {"analysis_key": propio}]
    paso = _codeql(sistema, doble)
    assert paso.state == "manual"
    assert propio in paso.detail
    assert _patches(doble) == 0


def test_codeql_con_analisis_antiguos_por_defecto_se_activa(
    sistema: FakeSystem,
) -> None:
    doble = FakeSettingsGitHub()
    doble.analyses = [{"analysis_key": CLAVE_POR_DEFECTO}]
    doble.codeql_after = "listo"
    assert _codeql(sistema, doble).state == "hecho"


def test_si_no_se_pueden_leer_los_analisis_no_se_activa(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.fail(404, path=re.compile(r".*/code-scanning/analyses"))
    assert _codeql(sistema, doble).state == "error"
    assert _patches(doble) == 0


@pytest.mark.parametrize("codigo", [409, 422])
@pytest.mark.parametrize("privado", [True, False])
def test_codeql_que_github_aun_no_puede_activar_es_manual(
    sistema: FakeSystem, codigo: int, privado: bool
) -> None:
    doble = FakeSettingsGitHub(private=privado, pro=True, ghas=True)
    ruta = f"{R}/code-scanning/default-setup"
    doble.fail(codigo, method="PATCH", path=ruta, body=cuerpo(codigo, "en marcha"))
    visibilidad = "privado" if privado else "publico"
    raiz = enlazado(sistema, visibilidad=visibilidad)
    paso = pasos(capa(sistema, doble, raiz))["CodeQL"]
    assert (paso.state, paso.order) == ("manual", "menairos entorno github")
    assert "«en marcha»" in paso.detail
