"""Las comprobaciones deliberadas que GitHub atrapa (T-13, hito-0.md 3.6).

No se provocan: se leen por la API con el cliente de solo lectura. El doble de
ajustes trae un ruleset real (el de Menairos, leído una vez por la API) y cada
test lo estropea de una forma.
"""

import copy
from pathlib import Path
from typing import Any

import pytest
from ayuda_comprobaciones import herramientas_falsas
from ayuda_entorno import estados, git, paso, proyecto_con_commit
from doble_ajustes import SIN_PRO, FakeSettingsGitHub, cuerpo
from doble_sistema import FakeSystem
from test_entorno_github_ajustes import LIMITE

from menairos import github
from menairos.environment import Report, deliberate, run_checks

REMOTAS = ("check-obligatorio", "push-a-main")
REPO = "repos/ejemplo/demo-proyecto"


@pytest.fixture
def raiz(doble_sistema: FakeSystem) -> Path:
    return proyecto_con_commit(doble_sistema)


@pytest.fixture
def temporal(tmp_path: Path) -> Path:
    carpeta = tmp_path / "temporal"
    carpeta.mkdir()
    return carpeta


@pytest.fixture
def github_real(doble_ajustes: FakeSettingsGitHub) -> FakeSettingsGitHub:
    doble_ajustes.load_real()
    return doble_ajustes


def _correr(raiz: Path, sistema: FakeSystem, temporal: Path) -> Report:
    herramientas_falsas(sistema)
    return run_checks(raiz, system=sistema, parent=temporal)


def _estados(informe: Report) -> dict[str, str]:
    return {n: e for (_, n), e in estados(informe).items() if n in REMOTAS}


def _ruleset(doble: FakeSettingsGitHub) -> dict[str, Any]:
    return doble.rulesets[0]


def _regla(ruleset: dict[str, Any], tipo: str) -> dict[str, Any]:
    return next(r for r in ruleset["rules"] if r["type"] == tipo)


def test_con_el_ruleset_de_menairos_las_dos_se_verifican(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    github_real: FakeSettingsGitHub,
) -> None:
    informe = _correr(raiz, doble_sistema, temporal)
    assert _estados(informe) == dict.fromkeys(REMOTAS, "ok")
    obligatorio = paso(informe, "comprobaciones", "check-obligatorio")
    assert obligatorio.detail.startswith("leído, no provocado:")
    assert 'Required status check "ci" is expected' in obligatorio.detail
    assert "GH013" in paso(informe, "comprobaciones", "push-a-main").detail
    assert informe.ok


def test_leerlas_no_escribe_nada_en_github(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    github_real: FakeSettingsGitHub,
) -> None:
    _correr(raiz, doble_sistema, temporal)
    assert github_real.calls
    assert github_real.writes() == []


def test_el_cliente_que_usan_las_remotas_no_puede_escribir(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    github_real: FakeSettingsGitHub,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vistos: list[github.GitHub] = []
    original = deliberate.remote_steps

    def espiar(
        repo: str,
        pendientes: Any,
        sistema: Any,
        cliente: github.GitHub,
        automatico: bool = False,
    ) -> Any:
        vistos.append(cliente)
        return original(repo, pendientes, sistema, cliente, automatico)

    monkeypatch.setattr(deliberate, "remote_steps", espiar)
    _correr(raiz, doble_sistema, temporal)
    assert len(vistos) == 1
    with pytest.raises(github.ForbiddenRequest):
        vistos[0].post(f"{REPO}/rulesets", {"name": "x"})
    with pytest.raises(github.ForbiddenRequest):
        vistos[0].request("DELETE", f"{REPO}/rulesets/77")
    assert github_real.writes() == []


def test_sin_ruleset_ninguna_de_las_dos_pasa(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    doble_ajustes: FakeSettingsGitHub,
) -> None:
    informe = _correr(raiz, doble_sistema, temporal)
    assert _estados(informe) == dict.fromkeys(REMOTAS, "error")
    assert (
        "no existe el ruleset «Proteger main»"
        in paso(informe, "comprobaciones", "push-a-main").detail
    )
    assert paso(informe, "comprobaciones", "push-a-main").order == (
        "menairos entorno github"
    )


def test_dos_rulesets_con_el_mismo_nombre_no_se_adivinan(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    github_real: FakeSettingsGitHub,
) -> None:
    github_real.rulesets.append(copy.deepcopy(_ruleset(github_real)) | {"id": 78})
    informe = _correr(raiz, doble_sistema, temporal)
    assert _estados(informe) == dict.fromkeys(REMOTAS, "error")
    assert "hay 2 rulesets" in paso(informe, "comprobaciones", "push-a-main").detail


@pytest.mark.parametrize("enforcement", ["disabled", "evaluate"])
def test_un_ruleset_que_no_esta_activo_no_protege(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    github_real: FakeSettingsGitHub,
    enforcement: str,
) -> None:
    _ruleset(github_real)["enforcement"] = enforcement
    informe = _correr(raiz, doble_sistema, temporal)
    assert _estados(informe) == dict.fromkeys(REMOTAS, "error")
    assert (
        f"está en «{enforcement}»"
        in paso(informe, "comprobaciones", "push-a-main").detail
    )


def test_un_ruleset_que_no_se_aplica_a_main_no_protege(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    github_real: FakeSettingsGitHub,
) -> None:
    _ruleset(github_real)["conditions"]["ref_name"]["include"] = ["refs/heads/otra"]
    informe = _correr(raiz, doble_sistema, temporal)
    assert _estados(informe) == dict.fromkeys(REMOTAS, "error")
    assert (
        "no se aplica a la rama por defecto"
        in paso(informe, "comprobaciones", "check-obligatorio").detail
    )


def test_sin_el_check_ci_falla_solo_el_check_obligatorio(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    github_real: FakeSettingsGitHub,
) -> None:
    regla = _regla(_ruleset(github_real), "required_status_checks")
    regla["parameters"]["required_status_checks"] = [{"context": "otro"}]
    informe = _correr(raiz, doble_sistema, temporal)
    assert _estados(informe) == {"check-obligatorio": "error", "push-a-main": "ok"}
    assert (
        "el check «ci»: falta"
        in paso(informe, "comprobaciones", "check-obligatorio").detail
    )


def test_un_ci_ligado_a_una_app_no_vale(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    github_real: FakeSettingsGitHub,
) -> None:
    regla = _regla(_ruleset(github_real), "required_status_checks")
    regla["parameters"]["required_status_checks"] = [
        {"context": "ci", "integration_id": 15368}
    ]
    informe = _correr(raiz, doble_sistema, temporal)
    assert _estados(informe)["check-obligatorio"] == "error"
    assert (
        "solo vale si lo da la app 15368"
        in paso(informe, "comprobaciones", "check-obligatorio").detail
    )


@pytest.mark.parametrize("regla", ["pull_request", "non_fast_forward", "deletion"])
def test_sin_una_de_las_reglas_del_push_falla_solo_push_a_main(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    github_real: FakeSettingsGitHub,
    regla: str,
) -> None:
    ruleset = _ruleset(github_real)
    ruleset["rules"] = [r for r in ruleset["rules"] if r["type"] != regla]
    informe = _correr(raiz, doble_sistema, temporal)
    assert _estados(informe) == {"check-obligatorio": "ok", "push-a-main": "error"}
    assert (
        f"la regla {regla}: falta"
        in paso(informe, "comprobaciones", "push-a-main").detail
    )


def test_una_excepcion_que_se_salta_el_ruleset_sin_pr_no_vale(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    github_real: FakeSettingsGitHub,
) -> None:
    _ruleset(github_real)["bypass_actors"][0]["bypass_mode"] = "always"
    informe = _correr(raiz, doble_sistema, temporal)
    assert _estados(informe) == {"check-obligatorio": "ok", "push-a-main": "error"}
    assert (
        "se saltan el ruleset sin PR"
        in paso(informe, "comprobaciones", "push-a-main").detail
    )


def test_un_ruleset_distinto_pero_que_protege_es_solo_un_aviso(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    github_real: FakeSettingsGitHub,
) -> None:
    regla = _regla(_ruleset(github_real), "required_status_checks")
    regla["parameters"]["required_status_checks"].append({"context": "extra"})
    _regla(_ruleset(github_real), "pull_request")["parameters"][
        "required_approving_review_count"
    ] = 1
    informe = _correr(raiz, doble_sistema, temporal)
    assert _estados(informe) == dict.fromkeys(REMOTAS, "ok")
    avisos = paso(informe, "comprobaciones", "push-a-main").warnings
    assert avisos and "difiere del de Menairos" in avisos[0]


def test_un_repo_privado_sin_pro_no_se_puede_verificar_y_no_cuenta(
    doble_sistema: FakeSystem, temporal: Path, tmp_path: Path
) -> None:
    raiz = proyecto_con_commit(doble_sistema, visibilidad="privado")
    doble = FakeSettingsGitHub(private=True, pro=False)
    original = github.default_transport
    github.default_transport = lambda: doble  # type: ignore[assignment]
    try:
        informe = _correr(raiz, doble_sistema, temporal)
    finally:
        github.default_transport = original
    for nombre in REMOTAS:
        remota = paso(informe, "comprobaciones", nombre)
        assert (remota.state, remota.verifiable) == ("manual", False)
        assert "no ofrece rulesets" in remota.detail
    assert informe.ok  # no cuentan para el verde
    assert cuerpo(403, SIN_PRO)  # el 403 es el de GitHub: sin Pro


def test_si_el_repo_no_existe_en_github_son_manuales_con_su_orden(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doble = FakeSettingsGitHub(exists=False)
    monkeypatch.setattr(github, "default_transport", lambda: doble)
    informe = _correr(raiz, doble_sistema, temporal)
    assert _estados(informe) == dict.fromkeys(REMOTAS, "manual")
    assert paso(informe, "comprobaciones", "push-a-main").order == (
        "menairos entorno github"
    )
    assert (
        "no existe en GitHub" in paso(informe, "comprobaciones", "push-a-main").detail
    )


def test_sin_sesion_de_gh_son_manuales(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    github_real: FakeSettingsGitHub,
) -> None:
    doble_sistema.answer(github.AUTH_STATUS, code=1)
    informe = _correr(raiz, doble_sistema, temporal)
    assert _estados(informe) == dict.fromkeys(REMOTAS, "manual")
    assert paso(informe, "comprobaciones", "push-a-main").order == github.AUTH_LOGIN
    assert github_real.calls == []


def test_sin_gh_son_manuales(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    github_real: FakeSettingsGitHub,
) -> None:
    doble_sistema.remove(github.PROGRAM)
    informe = _correr(raiz, doble_sistema, temporal)
    assert _estados(informe) == dict.fromkeys(REMOTAS, "manual")
    assert github_real.calls == []


@pytest.mark.parametrize(
    ("estado", "mensaje", "cabeceras"),
    [
        ("limite", SIN_PRO, LIMITE),
        ("sin permiso", "Resource not accessible by personal access token", {}),
    ],
)
def test_un_limite_de_uso_o_un_token_sin_permiso_no_es_un_repo_sin_pro(
    doble_sistema: FakeSystem,
    temporal: Path,
    monkeypatch: pytest.MonkeyPatch,
    estado: str,
    mensaje: str,
    cabeceras: dict[str, str],
) -> None:
    raiz = proyecto_con_commit(doble_sistema, visibilidad="privado")
    doble = FakeSettingsGitHub(private=True)
    doble.fail(
        403, path=f"{REPO}/rulesets", headers=cabeceras, body=cuerpo(403, mensaje)
    )
    monkeypatch.setattr(github, "default_transport", lambda: doble)
    monkeypatch.setattr(github, "default_sleep", doble.sleeps.append)
    informe = _correr(raiz, doble_sistema, temporal)
    assert _estados(informe) == dict.fromkeys(REMOTAS, "manual"), estado
    assert all(p.verifiable for p in informe.steps())
    assert (
        "no se pudo leer GitHub"
        in paso(informe, "comprobaciones", "push-a-main").detail
    )
    assert not informe.ok


def test_las_remotas_corren_aunque_las_locales_no_puedan(
    doble_sistema: FakeSystem,
    temporal: Path,
    github_real: FakeSettingsGitHub,
) -> None:
    sin_commit = doble_sistema.home() / "proyectos" / "demo-proyecto"
    sin_commit.mkdir(parents=True)
    from ayuda_entorno import menairos_toml

    (sin_commit / "menairos.toml").write_text(menairos_toml(), encoding="utf-8")
    git(doble_sistema, sin_commit, "init", "-q", "-b", "main")
    informe = _correr(sin_commit, doble_sistema, temporal)
    hallado = {n: e for (_, n), e in estados(informe).items()}
    assert hallado["push-a-main"] == "ok" and hallado["formato"] == "manual"
