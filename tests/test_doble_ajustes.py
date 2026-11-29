"""El doble de los ajustes de GitHub y el push de mentira de git (T-12)."""

from pathlib import Path

import pytest
from ayuda_entorno import foto
from doble_ajustes import AJUSTES_REALES, USER_ID, FakeSettingsGitHub
from doble_github import UnsupportedRoute
from doble_sistema import PUSH, FakeSystem, ForbiddenPush, acts, preparado

from menairos.github import GIT_CREDENTIAL, GitHub, GitHubError

URL = "https://github.com/ejemplo/demo-proyecto.git"
R = "repos/ejemplo/demo-proyecto"


def _repo_git(sistema: FakeSystem, raiz: Path) -> None:
    raiz.mkdir()
    for orden in (
        ["init", "-q", "-b", "main"],
        ["commit", "-q", "--allow-empty", "-m", "uno"],
    ):
        assert sistema.run(["git", *orden], raiz).code == 0


def test_los_datos_reales_no_llevan_nada_personal() -> None:
    assert AJUSTES_REALES["user"]["id"] == USER_ID
    excepciones = AJUSTES_REALES["ruleset"]["bypass_actors"]
    assert [a["actor_id"] for a in excepciones] == [USER_ID]
    claves = set(AJUSTES_REALES["repo"])
    assert claves.isdisjoint({"owner", "full_name", "temp_clone_token", "permissions"})


def test_un_repo_que_no_existe_da_404_y_se_crea_vacio() -> None:
    doble = FakeSettingsGitHub(exists=False)
    cliente = GitHub(doble)
    with pytest.raises(GitHubError) as error:
        cliente.get(R)
    assert error.value.status == 404
    cliente.post("user/repos", {"name": "demo-proyecto", "private": True})
    assert cliente.get(R)["private"] is True
    assert cliente.get(f"{R}/branches") == []
    with pytest.raises(GitHubError) as error:
        cliente.post("user/repos", {"name": "demo-proyecto", "private": True})
    assert error.value.status == 422


def test_una_ruta_o_un_campo_que_no_modela_es_un_fallo_del_test() -> None:
    cliente = GitHub(FakeSettingsGitHub())
    with pytest.raises(UnsupportedRoute):
        cliente.patch(R, {"visibility": "public"})
    with pytest.raises(UnsupportedRoute):
        cliente.put(f"{R}/rulesets/1", {})


def test_acts_ve_las_ordenes_de_git_tras_sus_opciones() -> None:
    assert acts(["git", *GIT_CREDENTIAL, *PUSH[1:]])
    assert acts(["git", "remote", "add", "origin", URL])
    assert not acts(["git", "remote", "get-url", "--push", "--all", "origin"])


def test_sin_permiso_o_a_otra_url_no_hay_push(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = tmp_path / "repo"
    _repo_git(sistema, raiz)
    sistema.run(["git", "remote", "add", "origin", URL], raiz)
    with pytest.raises(ForbiddenPush):
        sistema.run(PUSH, raiz)
    otra = "https://github.com/otro/repo.git"
    sistema.allow_push(otra, tmp_path / "bare.git", lambda: None)
    with pytest.raises(ForbiddenPush):
        sistema.run(PUSH, raiz)
    sistema.allow_push(URL, tmp_path / "bare.git", lambda: None)
    with pytest.raises(ForbiddenPush):
        sistema.run(["git", "push", "--force", "origin", "main"], raiz)


def test_el_push_permitido_va_al_bare_y_avisa(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = tmp_path / "repo"
    _repo_git(sistema, raiz)
    sistema.run(["git", "remote", "add", "origin", URL], raiz)
    avisos: list[str] = []
    sistema.allow_push(URL, tmp_path / "bare.git", lambda: avisos.append("push"))
    resultado = sistema.run(["git", *GIT_CREDENTIAL, *PUSH[1:]], raiz)
    assert (resultado.code, avisos) == (0, ["push"]), resultado.err
    subido = sistema.run(["git", "rev-parse", "main"], tmp_path / "bare.git").out
    assert subido == sistema.run(["git", "rev-parse", "main"], raiz).out
    # La URL de origin sigue siendo la de GitHub.
    assert sistema.run(["git", "remote", "get-url", "origin"], raiz).out == URL + "\n"


def test_git_no_sale_a_la_red_en_los_tests(tmp_path: Path) -> None:
    resultado = preparado(tmp_path).run(["git", "ls-remote", URL], tmp_path)
    assert resultado.code != 0
    assert "not allowed" in resultado.err


def test_la_foto_ve_un_remote_add(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = tmp_path / "repo"
    _repo_git(sistema, raiz)
    antes = foto(raiz)
    sistema.run(["git", "status"], raiz)
    assert foto(raiz) == antes
    sistema.run(["git", "remote", "add", "origin", URL], raiz)
    assert foto(raiz) != antes
