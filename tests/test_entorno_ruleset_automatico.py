"""El ruleset del modo automático (hito-1.md 2.3, T-10): los cuatro checks con origen.

Un proyecto en automático en Actions exige ``ci`` de GitHub Actions, ``revision``
y ``politica`` de la App y ``CodeQL`` de GitHub Advanced Security; uno manual
sigue con el del H0. Un ruleset de Menairos al que solo le faltan checks o su
origen se refuerza con un ``PUT`` que no cambia nada más (P2).
"""

import copy
from pathlib import Path
from typing import Any

import pytest
from ayuda_comprobaciones import herramientas_falsas
from ayuda_entorno import estados, git, paso, proyecto_con_commit
from doble_ajustes import AJUSTES_REALES, USER_ID, FakeSettingsGitHub
from doble_sistema import FakeSystem, preparado
from test_entorno_github import URL, capa, pasos

from menairos import pr_diff, pr_policy
from menairos.environment import run_checks
from menairos.environment.github_apps import (
    ACTIONS_APP_ID,
    APP_ID,
    CODE_SCANNING_APP_ID,
)
from menairos.environment.github_ruleset import (
    AUTOMATIC_CHECKS,
    POLICY_CHECK,
    REVIEW_CHECK,
    ruleset_body,
    ruleset_differences,
    strengthened,
)
from menairos.environment.remote_checks import requires_check

R = "repos/ejemplo/demo-proyecto"
CUATRO = [
    {"context": "ci", "integration_id": 15368},
    {"context": "revision", "integration_id": 5980951},
    {"context": "politica", "integration_id": 5980951},
    {"context": "CodeQL", "integration_id": 57789},
]


@pytest.fixture
def sistema(tmp_path: Path) -> FakeSystem:
    return preparado(tmp_path)


def automatico(sistema: FakeSystem, *, visibilidad: str = "publico") -> Path:
    raiz = proyecto_con_commit(sistema, visibilidad=visibilidad, modo="automatico")
    git(sistema, raiz, "remote", "add", "origin", URL)
    return raiz


def _h0() -> dict[str, Any]:
    """El ruleset real del H0, tal como lo da GitHub (con id y source)."""
    real = copy.deepcopy(AJUSTES_REALES["ruleset"])
    return {"id": 77, "source": "ejemplo/demo-proyecto", **real}


def _checks(ruleset: dict[str, Any]) -> list[dict[str, Any]]:
    (regla,) = [r for r in ruleset["rules"] if r["type"] == "required_status_checks"]
    return regla["parameters"]["required_status_checks"]


# ── Los ids y los nombres ───────────────────────────────────────────────────


def test_los_ids_de_las_apps_son_los_verificados() -> None:
    """GET /apps/github-actions y /apps/github-advanced-security, y la App (T-26)."""
    assert (ACTIONS_APP_ID, CODE_SCANNING_APP_ID, APP_ID) == (15368, 57789, 5980951)


def test_los_nombres_de_los_checks_son_los_de_revisar_y_politica() -> None:
    assert REVIEW_CHECK == pr_diff.REVIEW_CHECK
    assert POLICY_CHECK == pr_policy.CHECK


def test_el_ruleset_automatico_exige_los_cuatro_con_su_origen() -> None:
    assert list(AUTOMATIC_CHECKS) == CUATRO
    assert _checks(ruleset_body(USER_ID, automatic=True)) == CUATRO
    assert _checks(ruleset_body(USER_ID)) == [{"context": "ci"}]


def test_el_cuerpo_no_comparte_listas_entre_llamadas() -> None:
    uno = ruleset_body(USER_ID, automatic=True)
    _checks(uno).append({"context": "otro"})
    assert _checks(ruleset_body(USER_ID, automatic=True)) == CUATRO


def test_la_app_nunca_es_excepcion() -> None:
    for automatic in (True, False):
        actores = ruleset_body(USER_ID, automatic)["bypass_actors"]
        assert actores == [
            {"actor_id": USER_ID, "actor_type": "User", "bypass_mode": "pull_request"}
        ]


# ── Las diferencias ─────────────────────────────────────────────────────────


def _con(checks: list[dict[str, Any]]) -> dict[str, Any]:
    ruleset = _h0()
    _checks(ruleset)[:] = checks
    return ruleset


@pytest.mark.parametrize(
    ("checks", "diferencia"),
    [
        (CUATRO[1:], "el check «ci»: falta"),
        (
            [{"context": "ci"}, *CUATRO[1:]],
            "el check «ci»: vale de cualquier origen, y tiene que darlo la app 15368",
        ),
        (
            [CUATRO[0], {"context": "revision", "integration_id": 9}, *CUATRO[2:]],
            "el check «revision»: lo da la app 9, y tiene que darlo la app 5980951",
        ),
        ([*CUATRO[:2], *CUATRO[3:]], "el check «politica»: falta"),
        (CUATRO[:3], "el check «CodeQL»: falta"),
        (
            [*CUATRO[:3], {"context": "CodeQL", "integration_id": 15368}],
            "el check «CodeQL»: lo da la app 15368, y tiene que darlo la app 57789",
        ),
        ([*CUATRO, CUATRO[1]], "el check «revision»: repetido"),
    ],
)
def test_en_automatico_cada_check_y_su_origen_cuentan(
    checks: list[dict[str, Any]], diferencia: str
) -> None:
    found, _ = ruleset_differences(_con(checks), ruleset_body(USER_ID, True))
    assert found == [diferencia]


def test_en_automatico_un_check_de_mas_es_solo_una_nota() -> None:
    found, notas = ruleset_differences(
        _con([*CUATRO, {"context": "otro"}]), ruleset_body(USER_ID, True)
    )
    assert (found, notas) == ([], ["exige también el check «otro»"])


def test_en_manual_los_cuatro_son_un_ci_ligado_a_una_app() -> None:
    found, notas = ruleset_differences(_con(CUATRO), ruleset_body(USER_ID))
    assert found == ["el check «ci»: solo vale el de la app 15368"]
    assert len(notas) == 3


# ── El refuerzo ─────────────────────────────────────────────────────────────


def test_al_ruleset_del_h0_se_le_anaden_los_checks_sin_tocar_nada_mas() -> None:
    actual = _h0()
    cuerpo = strengthened(actual, ruleset_body(USER_ID, True))
    assert cuerpo is not None
    assert set(cuerpo) == {
        "name",
        "target",
        "enforcement",
        "bypass_actors",
        "conditions",
        "rules",
    }
    esperado = {
        k: copy.deepcopy(v)
        for k, v in actual.items()
        if k not in ("id", "source", "source_type")
    }
    _checks(esperado)[:] = CUATRO
    assert cuerpo == esperado
    # Los campos que añade GitHub a pull_request se quedan.
    (pr,) = [r for r in cuerpo["rules"] if r["type"] == "pull_request"]
    assert pr["parameters"]["require_extra_approval_for_unattributed_changes"] is True
    assert ruleset_differences(cuerpo, ruleset_body(USER_ID, True))[0] == []
    assert _checks(actual) == [{"context": "ci"}]  # no cambia lo leído


def test_un_check_de_mas_se_queda_al_reforzar() -> None:
    cuerpo = strengthened(
        _con([{"context": "otro"}, {"context": "ci"}]), ruleset_body(USER_ID, True)
    )
    assert cuerpo is not None
    assert _checks(cuerpo) == [{"context": "otro"}, *CUATRO]


def test_en_manual_un_ruleset_sin_ci_se_refuerza_con_ci() -> None:
    cuerpo = strengthened(_con([{"context": "otro"}]), ruleset_body(USER_ID))
    assert cuerpo is not None
    assert _checks(cuerpo) == [{"context": "otro"}, {"context": "ci"}]


@pytest.mark.parametrize(
    "cambio",
    [
        "otro-estado",
        "otra-excepcion",
        "ci-de-otra-app",
        "repetido",
        "nada-que-cambiar",
        "sin-excepciones-visibles",
        "dos-reglas-de-checks",
    ],
)
def test_no_se_refuerza_si_difiere_en_algo_mas(cambio: str) -> None:
    ruleset = _h0()
    if cambio == "otro-estado":
        ruleset["enforcement"] = "evaluate"
    elif cambio == "otra-excepcion":
        ruleset["bypass_actors"].append(
            {"actor_id": APP_ID, "actor_type": "Integration", "bypass_mode": "always"}
        )
    elif cambio == "ci-de-otra-app":
        _checks(ruleset)[:] = [{"context": "ci", "integration_id": 9}]
    elif cambio == "repetido":
        _checks(ruleset)[:] = [{"context": "ci"}, {"context": "ci"}]
    elif cambio == "nada-que-cambiar":
        _checks(ruleset)[:] = copy.deepcopy(CUATRO)
    elif cambio == "sin-excepciones-visibles":
        ruleset.pop("bypass_actors")
    else:
        ruleset["rules"].append(copy.deepcopy(ruleset["rules"][-1]))
    assert strengthened(ruleset, ruleset_body(USER_ID, True)) is None


# ── La capa github ──────────────────────────────────────────────────────────


def test_en_automatico_el_ruleset_del_h0_se_refuerza_con_un_put(
    sistema: FakeSystem,
) -> None:
    doble = FakeSettingsGitHub()
    doble.load_real()
    raiz = automatico(sistema)
    (antes,) = copy.deepcopy(doble.rulesets)
    paso_ = pasos(capa(sistema, doble, raiz))["ruleset"]
    assert paso_.state == "hecho"
    escrituras = [c for c in doble.writes() if "rulesets" in c]
    assert escrituras == [f"PUT {R}/rulesets/{antes['id']}"]
    (despues,) = doble.rulesets
    esperado = copy.deepcopy(antes)
    _checks(esperado)[:] = CUATRO
    assert despues == esperado
    # La segunda vez ya está: no escribe nada.
    doble.calls.clear()
    assert pasos(capa(sistema, doble, raiz))["ruleset"].state == "ok"
    assert [c for c in doble.writes() if "rulesets" in c] == []


def test_con_comprobar_el_refuerzo_es_manual_y_no_escribe(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.load_real()
    raiz = automatico(sistema)
    paso_ = pasos(capa(sistema, doble, raiz, check_only=True))["ruleset"]
    assert paso_.state == "manual"
    assert paso_.order == "menairos entorno github"
    assert "el check «ci»: vale de cualquier origen" in paso_.lists["diferencias"][0]
    assert doble.writes() == []


def test_en_automatico_un_ruleset_nuevo_lleva_los_cuatro(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    raiz = automatico(sistema)
    assert pasos(capa(sistema, doble, raiz))["ruleset"].state == "hecho"
    (ruleset,) = doble.rulesets
    assert _checks(ruleset) == CUATRO


def test_en_manual_el_ruleset_del_h0_sigue_en_verde(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.load_real()
    raiz = proyecto_con_commit(sistema)
    git(sistema, raiz, "remote", "add", "origin", URL)
    assert pasos(capa(sistema, doble, raiz))["ruleset"].state == "ok"
    assert [c for c in doble.writes() if "rulesets" in c] == []


def test_un_ruleset_que_difiere_en_algo_mas_no_se_toca(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub()
    doble.load_real()
    doble.rulesets[0]["enforcement"] = "evaluate"
    raiz = automatico(sistema)
    paso_ = pasos(capa(sistema, doble, raiz))["ruleset"]
    assert paso_.state == "manual"
    assert [c for c in doble.writes() if "rulesets" in c] == []


def test_en_automatico_sin_codeql_en_un_privado_es_manual(sistema: FakeSystem) -> None:
    """P15: sin CodeQL, ningún PR de la App se fusionaría (el ruleset lo exige)."""
    doble = FakeSettingsGitHub(private=True, pro=True, ghas=False)
    raiz = automatico(sistema, visibilidad="privado")
    paso_ = pasos(capa(sistema, doble, raiz))["CodeQL"]
    assert paso_.state == "manual"
    assert "exige el check «CodeQL»" in paso_.detail


def test_en_manual_sin_codeql_en_un_privado_solo_avisa(sistema: FakeSystem) -> None:
    doble = FakeSettingsGitHub(private=True, pro=True, ghas=False)
    raiz = proyecto_con_commit(sistema, visibilidad="privado")
    git(sistema, raiz, "remote", "add", "origin", URL)
    paso_ = pasos(capa(sistema, doble, raiz))["CodeQL"]
    assert paso_.state == "ok"
    assert paso_.warnings


# ── La comprobación remota check-obligatorio ────────────────────────────────


def test_requires_check_en_automatico() -> None:
    assert requires_check(_con(CUATRO), True) is None
    assert requires_check(_con([{"context": "ci"}]), True) == (
        "el check «ci» tiene que darlo la app 15368"
    )
    assert requires_check(_con(CUATRO[:3]), True) == "el check «CodeQL»: falta"
    assert requires_check(_con([*CUATRO, CUATRO[2]]), True) == (
        "el check «politica»: está repetido"
    )
    assert requires_check(_con(CUATRO), False) == (
        "el check «ci» solo vale si lo da la app 15368"
    )


def test_las_remotas_de_un_automatico_reforzado_pasan(
    doble_sistema: FakeSystem, doble_ajustes: FakeSettingsGitHub, tmp_path: Path
) -> None:
    """Hallazgo A del revisor: tras reforzarlo, --comprobar no se queda en rojo."""
    doble_ajustes.load_real()
    _checks(doble_ajustes.rulesets[0])[:] = copy.deepcopy(CUATRO)
    raiz = proyecto_con_commit(doble_sistema, modo="automatico")
    temporal = tmp_path / "temporal"
    temporal.mkdir()
    herramientas_falsas(doble_sistema)
    informe = run_checks(raiz, system=doble_sistema, parent=temporal)
    remotas = {
        n: e for (_, n), e in estados(informe).items() if n == "check-obligatorio"
    }
    assert remotas == {"check-obligatorio": "ok"}
    detalle = paso(informe, "comprobaciones", "check-obligatorio").detail
    assert "«CodeQL» de GitHub Advanced Security" in detalle


def test_las_remotas_de_un_automatico_sin_reforzar_fallan(
    doble_sistema: FakeSystem, doble_ajustes: FakeSettingsGitHub, tmp_path: Path
) -> None:
    doble_ajustes.load_real()
    raiz = proyecto_con_commit(doble_sistema, modo="automatico")
    temporal = tmp_path / "temporal"
    temporal.mkdir()
    herramientas_falsas(doble_sistema)
    informe = run_checks(raiz, system=doble_sistema, parent=temporal)
    assert paso(informe, "comprobaciones", "check-obligatorio").state == "error"
