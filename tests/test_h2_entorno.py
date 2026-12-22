"""App, ruleset y requisitos del automático: respuestas de GitHub, sin red."""

import copy

import pytest
from doble_ajustes import USER_ID, FakeSettingsGitHub, cuerpo

from menairos.environment.github_ruleset import ruleset_body
from menairos.environment.github_settings import (
    APP_MISSING,
    SETTINGS,
    Target,
    automatic_credentials,
    run_setting,
)
from menairos.github import GitHub


@pytest.mark.parametrize("instalada", [False, True])
@pytest.mark.parametrize("existe", [False, True])
def test_las_cuatro_celdas_app_ruleset(instalada: bool, existe: bool) -> None:
    doble = FakeSettingsGitHub()
    if existe:
        doble.rulesets.append(ruleset_body(USER_ID) | {"id": 77})
    antes = copy.deepcopy(doble.rulesets)
    path = f"repos/{doble.repo}/rulesets" + ("/77" if existe else "")
    if not instalada:
        doble.fail(
            422,
            method="PUT" if existe else "POST",
            path=path,
            body=cuerpo(422, "Invalid integration ids"),
        )
    target = Target(GitHub(doble), doble.repo, USER_ID, False, False, True)
    ajuste = next(s for s in SETTINGS if s.name == "ruleset")
    paso = run_setting(ajuste, target)
    if instalada:
        assert paso.state == "hecho", paso.detail
        assert doble.rulesets != antes
    else:
        assert paso.state == "manual"
        assert paso.detail.startswith(APP_MISSING)
        assert doble.rulesets == antes


@pytest.mark.parametrize(
    "mensaje", ["Validation Failed", "Invalid integration ids extra"]
)
def test_otro_422_no_se_confunde_con_la_app(mensaje: str) -> None:
    doble = FakeSettingsGitHub()
    doble.fail(
        422,
        method="POST",
        path=f"repos/{doble.repo}/rulesets",
        body=cuerpo(422, mensaje),
    )
    target = Target(GitHub(doble), doble.repo, USER_ID, False, False, True)
    paso = run_setting(next(s for s in SETTINGS if s.name == "ruleset"), target)
    assert paso.state == "error"


@pytest.mark.parametrize(
    "ausente",
    [
        None,
        "MENAIROS_APP_PRIVATE_KEY",
        "CLAUDE_CODE_OAUTH_TOKEN",
        "MENAIROS_APP_CLIENT_ID",
    ],
)
def test_requisitos_por_nombre(ausente: str | None) -> None:
    doble = FakeSettingsGitHub()
    doble.secret_names = {"MENAIROS_APP_PRIVATE_KEY", "CLAUDE_CODE_OAUTH_TOKEN"}
    doble.variables["MENAIROS_APP_CLIENT_ID"] = "no mostrar"
    if ausente in doble.secret_names:
        doble.secret_names.remove(ausente)
    elif ausente:
        del doble.variables[ausente]
    target = Target(
        GitHub(doble, read_only=True), doble.repo, USER_ID, False, True, True
    )
    lectura = automatic_credentials(target)
    assert lectura.state == ("manual" if ausente else "ok")
    if ausente:
        assert ausente in lectura.detail
    assert "no mostrar" not in lectura.detail
    assert all(c.method == "GET" for c in doble.calls)


def test_los_nombres_se_buscan_en_todas_las_paginas() -> None:
    doble = FakeSettingsGitHub()
    doble.secret_names = {f"A_{n:03}" for n in range(102)} | {
        "MENAIROS_APP_PRIVATE_KEY",
        "CLAUDE_CODE_OAUTH_TOKEN",
    }
    doble.variables = {f"A_{n:03}": "x" for n in range(102)}
    doble.variables["MENAIROS_APP_CLIENT_ID"] = "no mostrar"
    target = Target(
        GitHub(doble, read_only=True), doble.repo, USER_ID, False, True, True
    )
    assert automatic_credentials(target).state == "ok"
    assert len(doble.calls) == 4


@pytest.mark.parametrize("automatico", [False, True])
def test_los_requisitos_solo_se_piden_en_automatico_actions(
    tmp_path, automatico
) -> None:
    from ayuda_entorno import git, proyecto_con_commit
    from doble_sistema import preparado
    from test_entorno_github import URL, capa

    sistema = preparado(tmp_path)
    raiz = proyecto_con_commit(sistema, modo="automatico" if automatico else "manual")
    git(sistema, raiz, "remote", "add", "origin", URL)
    doble = FakeSettingsGitHub()
    resultado = capa(sistema, doble, raiz, check_only=True)
    nombres = [p.name for p in resultado.steps]
    assert ("credenciales del automático" in nombres) == automatico
    llamadas = [c for c in doble.calls if c.path.endswith("/actions/secrets")]
    assert bool(llamadas) == automatico


def test_el_422_de_la_app_para_la_capa_sin_cambiar_mas_ajustes(tmp_path) -> None:
    from ayuda_entorno import git, proyecto_con_commit
    from doble_sistema import preparado
    from test_entorno_github import URL, capa

    sistema = preparado(tmp_path)
    raiz = proyecto_con_commit(sistema, modo="automatico")
    git(sistema, raiz, "remote", "add", "origin", URL)
    doble = FakeSettingsGitHub()
    doble.fail(
        422,
        method="POST",
        path=f"repos/{doble.repo}/rulesets",
        body=cuerpo(422, "Invalid integration ids"),
    )
    resultado = capa(sistema, doble, raiz)
    assert resultado.steps[-1].detail.startswith(APP_MISSING)
    assert resultado.not_run
    assert doble.calls[-1].path.endswith("/rulesets")
    assert doble.calls[-1].method == "POST"
    assert not doble.rulesets


def test_el_422_de_la_app_dice_los_tres_pasos_en_su_orden() -> None:
    """#194: instalar la App, poner los secretos y la variable, y repetir."""
    doble = FakeSettingsGitHub()
    doble.fail(
        422,
        method="POST",
        path=f"repos/{doble.repo}/rulesets",
        body=cuerpo(422, "Invalid integration ids"),
    )
    target = Target(GitHub(doble), doble.repo, USER_ID, False, False, True)
    paso = run_setting(next(s for s in SETTINGS if s.name == "ruleset"), target)
    assert paso.state == "manual"
    assert paso.order == "menairos entorno github"
    detalle = paso.detail
    posiciones = [
        detalle.index("1) instala menairos-agente en " + doble.repo),
        detalle.index(f"https://github.com/{doble.repo}/settings/secrets/actions"),
        detalle.index("MENAIROS_APP_PRIVATE_KEY"),
        detalle.index("CLAUDE_CODE_OAUTH_TOKEN"),
        detalle.index(f"https://github.com/{doble.repo}/settings/variables/actions"),
        detalle.index("la variable MENAIROS_APP_CLIENT_ID"),
        detalle.index("3) repite menairos entorno github"),
    ]
    assert posiciones == sorted(posiciones)
    assert "2) " in detalle[posiciones[0] : posiciones[-1]]
    assert "nunca sus valores en el chat" in detalle


def test_un_repo_nuevo_se_crea_para_en_la_app_y_al_repetir_pide_los_secretos(
    tmp_path,
) -> None:
    """#194: el orden que funciona, de punta a punta, con un repo que no existe."""
    from ayuda_entorno import proyecto_con_commit
    from doble_sistema import preparado
    from test_entorno_github import capa, pasos, permitir_push

    sistema = preparado(tmp_path)
    raiz = proyecto_con_commit(sistema, modo="automatico")
    doble = FakeSettingsGitHub(exists=False)
    bare = permitir_push(sistema, doble, tmp_path)
    doble.fail(
        422,
        method="POST",
        path=f"repos/{doble.repo}/rulesets",
        body=cuerpo(422, "Invalid integration ids"),
    )
    # 1.ª vez: crea el repo, sube main y para en el ruleset, antes de los secretos.
    primera = capa(sistema, doble, raiz)
    hechos = pasos(primera)
    assert hechos["repo"].state == "hecho"
    assert hechos["main en GitHub"].state == "hecho"
    assert hechos["ruleset"].detail.startswith(APP_MISSING)
    assert "credenciales del automático" not in hechos
    assert bare.is_dir()
    assert not any(c.path.endswith("/actions/secrets") for c in doble.calls)
    # 2.ª vez, con la App ya instalada pero sin secretos: la capa sigue y los pide.
    segunda = pasos(capa(sistema, doble, raiz))
    assert segunda["ruleset"].state in ("hecho", "ok")
    faltan = segunda["credenciales del automático"]
    assert faltan.state == "manual"
    for nombre in (
        "MENAIROS_APP_PRIVATE_KEY",
        "CLAUDE_CODE_OAUTH_TOKEN",
        "MENAIROS_APP_CLIENT_ID",
    ):
        assert nombre in faltan.detail
    # 3.ª vez, con todo puesto: en verde.
    doble.secret_names |= {"MENAIROS_APP_PRIVATE_KEY", "CLAUDE_CODE_OAUTH_TOKEN"}
    doble.variables["MENAIROS_APP_CLIENT_ID"] = "1"
    tercera = pasos(capa(sistema, doble, raiz))
    assert tercera["credenciales del automático"].state == "ok"
