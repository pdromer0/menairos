"""Capa github de menairos entorno (T-12): los pasos previos a los ajustes.

Raíz, sesión, repo y main, y la publicación. GitHub es el doble, y git, el de
verdad en tmp_path, con el único push permitido a un repo --bare.
"""

import re
import shlex
from collections.abc import Callable
from pathlib import Path

import pytest
from ayuda_entorno import foto, git, proyecto, proyecto_con_commit
from doble_ajustes import CI, FakeSettingsGitHub
from doble_sistema import PUSH, FakeSystem, preparado

from menairos import github
from menairos.environment import read_config, run_environment
from menairos.environment.core import CheckOnlyWrite, Layer, Result, Step, write
from menairos.environment.github_layer import github_layer, redact
from menairos.github import GitHub

URL = "https://github.com/ejemplo/demo-proyecto.git"
R = "repos/ejemplo/demo-proyecto"


def capa(
    sistema: FakeSystem,
    doble: FakeSettingsGitHub,
    raiz: Path,
    *,
    check_only: bool = False,
    publish: bool = True,
) -> Layer:
    """La capa github; por defecto, como «menairos entorno github»."""
    return github_layer(
        raiz,
        read_config(raiz),
        sistema,
        check_only,
        publish,
        client=GitHub(doble, read_only=check_only, sleep=doble.sleeps.append),
    )


def pasos(resultado: Layer) -> dict[str, Step]:
    return {paso.name: paso for paso in resultado.steps}


def permitir_push(
    sistema: FakeSystem, doble: FakeSettingsGitHub, tmp: Path, url: str = URL
) -> Path:
    bare = tmp / "github.git"
    sistema.allow_push(url, bare, lambda: doble.pushed(CI))
    return bare


def enlazado(sistema: FakeSystem) -> Path:
    raiz = proyecto_con_commit(sistema)
    git(sistema, raiz, "remote", "add", "origin", URL)
    return raiz


def nada_escrito(sistema: FakeSystem, doble: FakeSettingsGitHub, antes: int) -> None:
    """Ni una escritura en GitHub, ni una orden de git que escriba desde ``antes``."""
    assert doble.writes() == []
    assert len(sistema.acting_calls()) == antes


# ── Raíz y sesión ───────────────────────────────────────────────────────────


def test_sin_repo_de_git_es_manual(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    resultado = capa(sistema, doble, proyecto(sistema))
    assert [p.state for p in resultado.steps] == ["manual"]
    assert resultado.steps[0].order == "menairos entorno repo"
    assert "clónalo" in resultado.steps[0].detail
    assert resultado.not_run[:3] == ["sesión", "repo", "main en GitHub"]
    assert resultado.not_run[-1] == "GitHub App"
    assert doble.calls == []


def test_la_raiz_dentro_de_otro_repo_no_escribe_nada(tmp_path: Path) -> None:
    """git busca el repo hacia arriba: sin esto se subiría el main del de fuera."""
    sistema = preparado(tmp_path)
    doble = FakeSettingsGitHub()
    doble.branches = []
    fuera = proyecto_con_commit(sistema)
    raiz = fuera / "dentro"
    raiz.mkdir()
    (raiz / "menairos.toml").write_bytes((fuera / "menairos.toml").read_bytes())
    permitir_push(sistema, doble, tmp_path)
    antes = len(sistema.acting_calls())
    resultado = capa(sistema, doble, raiz)
    assert [p.state for p in resultado.steps] == ["error"]
    assert "está dentro del repo" in resultado.steps[0].detail
    nada_escrito(sistema, doble, antes)


@pytest.mark.parametrize("login", ["otra-persona", "ejemplo2"])
def test_con_otro_usuario_no_se_escribe_nada(tmp_path: Path, login: str) -> None:
    """También es el caso de un repo de una organización: el dueño es otro."""
    sistema = preparado(tmp_path)
    doble = FakeSettingsGitHub(exists=False)
    doble.user["login"] = login
    raiz = proyecto_con_commit(sistema)
    antes = len(sistema.acting_calls())
    resultado = capa(sistema, doble, raiz)
    assert pasos(resultado)["sesión"].state == "error"
    assert login in pasos(resultado)["sesión"].detail
    nada_escrito(sistema, doble, antes)


def test_el_dueno_se_compara_sin_mayusculas(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    doble.user["login"] = "Ejemplo"
    assert pasos(capa(sistema, doble, enlazado(sistema)))["sesión"].state == "ok"


def test_sin_sesion_y_sin_la_cli_de_github(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    raiz = enlazado(sistema)
    sistema.answer(github.AUTH_STATUS, code=1)
    paso = pasos(capa(sistema, doble, raiz))["sesión"]
    assert (paso.state, paso.order) == ("manual", github.AUTH_LOGIN)
    sistema.remove(github.PROGRAM)
    paso = pasos(capa(sistema, doble, raiz))["sesión"]
    assert (paso.state, paso.order) == ("manual", None)
    assert doble.calls == []


def test_una_credencial_que_github_no_acepta_es_un_error(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    doble.fail(401, path="user")
    paso = pasos(capa(sistema, doble, enlazado(sistema)))["sesión"]
    assert paso.state == "error"
    assert "HTTP 401" in paso.detail


# ── El repo que ya existe ───────────────────────────────────────────────────


def test_un_repo_renombrado_es_un_error(tmp_path: Path) -> None:
    """GitHub redirige al nombre nuevo: se escribiría en un repo distinto."""
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    doble.repo_data["full_name"] = "ejemplo/otro-nombre"
    resultado = capa(sistema, doble, enlazado(sistema))
    assert pasos(resultado)["repo"].state == "error"
    assert "ejemplo/otro-nombre" in pasos(resultado)["repo"].detail
    assert doble.writes() == []


def test_las_mayusculas_del_repo_no_importan(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    raiz = proyecto_con_commit(sistema, repo="Ejemplo/Demo-Proyecto")
    git(sistema, raiz, "remote", "add", "origin", URL)
    assert pasos(capa(sistema, doble, raiz))["main en GitHub"].state == "ok"


@pytest.mark.parametrize(
    ("cambio", "texto"),
    [
        ({"archived": True}, "archivado"),
        ({"permissions": {"admin": False}}, "no puede cambiar los ajustes"),
        ({"permissions": None}, "no puede cambiar los ajustes"),
    ],
)
def test_un_repo_que_no_se_puede_cambiar_es_un_error(
    tmp_path: Path, cambio: dict[str, object], texto: str
) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    doble.repo_data |= cambio
    paso = pasos(capa(sistema, doble, enlazado(sistema)))["repo"]
    assert paso.state == "error"
    assert texto in paso.detail
    assert doble.writes() == []


@pytest.mark.parametrize("privado", [True, False])
def test_otra_visibilidad_es_manual_y_no_cambia_nada(
    tmp_path: Path, privado: bool
) -> None:
    sistema = preparado(tmp_path)
    doble = FakeSettingsGitHub(private=privado)
    doble.branches = []
    raiz = proyecto_con_commit(sistema, visibilidad="publico" if privado else "privado")
    permitir_push(sistema, doble, tmp_path)
    antes = len(sistema.acting_calls())
    resultado = capa(sistema, doble, raiz)
    assert pasos(resultado)["repo"].state == "manual"
    assert "no cambia la visibilidad" in pasos(resultado)["repo"].detail
    assert "main en GitHub" in resultado.not_run
    nada_escrito(sistema, doble, antes)


def test_otra_rama_por_defecto_es_manual(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    doble.repo_data["default_branch"] = "master"
    resultado = capa(sistema, doble, enlazado(sistema))
    assert pasos(resultado)["main en GitHub"].state == "manual"
    assert resultado.not_run[0] == "fusión"
    assert doble.writes() == []
    assert doble.sleeps == []  # no se ha subido nada: no hay nada que esperar


# ── origin ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "url",
    [
        URL,
        "https://github.com/ejemplo/demo-proyecto",
        "https://github.com/Ejemplo/Demo-Proyecto.git",
        "https://ejemplo@github.com/ejemplo/demo-proyecto.git",
        "git@github.com:ejemplo/demo-proyecto.git",
        "ssh://git@github.com/ejemplo/demo-proyecto.git",
    ],
)
def test_las_formas_de_la_url_de_origin(tmp_path: Path, url: str) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    raiz = proyecto_con_commit(sistema)
    git(sistema, raiz, "remote", "add", "origin", url)
    assert pasos(capa(sistema, doble, raiz))["repo"].state == "ok"


OTRA = "https://github.com/otro/demo-proyecto.git"


@pytest.mark.parametrize(
    "ordenes",
    [
        [["remote", "add", "origin", OTRA]],
        [["remote", "add", "origin", "https://gitlab.com/ejemplo/demo-proyecto"]],
        [["remote", "add", "origin", "https://github.com.example/ejemplo/demo-proyecto"]],
        [["remote", "add", "origin", "https://github.com/x/ejemplo/demo-proyecto"]],
        [
            ["remote", "add", "origin", URL],
            ["remote", "set-url", "--add", "origin", OTRA],
        ],
        [
            ["remote", "add", "origin", URL],
            ["remote", "set-url", "--push", "origin", OTRA],
        ],
        [
            ["remote", "add", "origin", URL],
            ["remote", "set-url", "--push", "origin", URL],
            ["remote", "set-url", "--push", "--add", "origin", OTRA],
        ],
    ],
    ids=[
        "otro-dueno",
        "otro-servidor",
        "servidor-parecido",
        "ruta-de-mas",
        "segunda-url",
        "pushurl",
        "segunda-pushurl",
    ],
)  # fmt: skip
@pytest.mark.parametrize("existe", [True, False], ids=["vacio", "no-existe"])
def test_origin_de_otro_repo_no_escribe_nada(
    tmp_path: Path, ordenes: list[list[str]], existe: bool
) -> None:
    """Un push va a todas las URL, y get-url sin --all solo enseña la primera."""
    sistema = preparado(tmp_path)
    doble = FakeSettingsGitHub(exists=existe)
    doble.branches = []
    raiz = proyecto_con_commit(sistema)
    for orden in ordenes:
        git(sistema, raiz, *orden)
    antes = len(sistema.acting_calls())
    resultado = capa(sistema, doble, raiz)
    assert pasos(resultado)["repo"].state == "error"
    assert "origin apunta a" in pasos(resultado)["repo"].detail
    nada_escrito(sistema, doble, antes)


def test_la_url_de_origin_no_ensena_su_contrasena(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    raiz = proyecto_con_commit(sistema)
    url = "https://ejemplo:secreto-inventado@github.com/ejemplo/demo-proyecto.git"
    git(sistema, raiz, "remote", "add", "origin", url)
    detalle = pasos(capa(sistema, doble, raiz))["repo"].detail
    assert "secreto-inventado" not in detalle
    assert "«https://…@github.com/ejemplo/demo-proyecto.git»" in detalle


@pytest.mark.parametrize("usuario", ["ghp_inventado", "otra-persona"])
def test_con_un_usuario_ajeno_en_la_url_de_origin_no_hay_push(
    tmp_path: Path, usuario: str
) -> None:
    """Puede ser un token; y con otro usuario, gh no daría su credencial."""
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    doble.branches = []
    raiz = proyecto_con_commit(sistema)
    url = f"https://{usuario}@github.com/ejemplo/demo-proyecto.git"
    git(sistema, raiz, "remote", "add", "origin", url)
    permitir_push(sistema, doble, tmp_path, url)
    antes = len(sistema.acting_calls())
    paso = pasos(capa(sistema, doble, raiz))["main en GitHub"]
    assert paso.state == "error"
    assert usuario not in paso.detail
    assert paso.detail.endswith(f"git remote set-url origin {URL}")
    nada_escrito(sistema, doble, antes)


def test_un_usuario_ajeno_no_impide_los_ajustes_si_no_hay_push(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    doble.load_real()
    raiz = proyecto_con_commit(sistema)
    url = "https://x-access-token@github.com/ejemplo/demo-proyecto.git"
    git(sistema, raiz, "remote", "add", "origin", url)
    assert capa(sistema, doble, raiz).green


@pytest.mark.parametrize(
    ("texto", "oculto"),
    [
        ("https://ejemplo:secreto@github.com/a/b", "https://…@github.com/a/b"),
        ("https://u:sec@reto@github.com/a/b", "https://…@github.com/a/b"),
        ("https://u:sec/reto@github.com/a/b", "https://…@github.com/a/b"),
        ("ghp_secreto@github.com:a/b.git", "…@github.com:a/b.git"),
        ("ssh://secreto@github.com/a/b", "ssh://…@github.com/a/b"),
        (
            "fatal: 'https://secreto@github.com/a': 403\notra",
            "fatal: 'https://…@github.com/a': 403\notra",
        ),
        (
            "https://github.com/a/b.git no existe",
            "https://github.com/a/b.git no existe",
        ),
    ],
)
def test_redact_oculta_todo_lo_que_va_antes_de_la_arroba(
    texto: str, oculto: str
) -> None:
    assert redact(texto) == oculto


def test_el_error_del_push_no_ensena_lo_que_lleva_la_url(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    doble.branches = []
    fallo = "fatal: could not read Password for 'https://ghp_inventado@github.com'"
    sistema.answer(PUSH, code=128, err=fallo)
    paso = pasos(capa(sistema, doble, enlazado(sistema)))["main en GitHub"]
    assert paso.state == "error"
    assert "ghp_inventado" not in paso.detail
    assert "could not read Password for 'https://…@github.com'" in paso.detail


# ── Crear el repo y subir main ──────────────────────────────────────────────


def test_el_primer_push_no_sube_etiquetas(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema)
    git(sistema, raiz, "config", "push.followTags", "true")
    git(sistema, raiz, "tag", "-a", "privada", "-m", "un mensaje privado")
    bare = permitir_push(sistema, doble, tmp_path)
    assert pasos(capa(sistema, doble, raiz))["main en GitHub"].state == "hecho"
    assert git(sistema, bare, "tag", "--list") == ""


def test_crea_el_repo_y_sube_main(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema)
    bare = permitir_push(sistema, doble, tmp_path)
    resultado = pasos(capa(sistema, doble, raiz))
    assert resultado["repo"].state == "hecho"
    assert resultado["main en GitHub"].state == "hecho"
    creado = doble.calls_to("POST", "user/repos")
    assert [c.body for c in creado] == [{"name": "demo-proyecto", "private": False}]
    assert git(sistema, raiz, "remote", "get-url", "origin") == URL + "\n"
    assert git(sistema, bare, "rev-parse", "main") == (
        git(sistema, raiz, "rev-parse", "main")
    )
    # El ruleset se crea después de subir main: antes, el push se rechazaría.
    escrituras = doble.writes()
    assert escrituras.index("POST user/repos") == 0
    assert f"POST {R}/rulesets" in escrituras


@pytest.mark.parametrize("visibilidad", ["publico", "privado"])
def test_se_crea_con_la_visibilidad_de_menairos_toml(
    tmp_path: Path, visibilidad: str
) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema, visibilidad=visibilidad)
    permitir_push(sistema, doble, tmp_path)
    assert pasos(capa(sistema, doble, raiz))["main en GitHub"].state == "hecho"
    assert doble.repo_data["private"] is (visibilidad == "privado")


def test_el_push_usa_solo_la_credencial_de_gh(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema)
    permitir_push(sistema, doble, tmp_path)
    capa(sistema, doble, raiz)
    subidas = [argv for argv, _ in sistema.calls if "push" in argv]
    assert subidas == [
        (
            "git",
            "-c",
            "credential.helper=",
            "-c",
            "credential.helper=!gh auth git-credential",
            *PUSH[1:],
        )
    ]


@pytest.mark.parametrize("con_origin", [True, False])
@pytest.mark.parametrize("codigo", [200, 409])
def test_un_repo_vacio_recibe_main(
    tmp_path: Path, con_origin: bool, codigo: int
) -> None:
    """Es como queda una creación a medias; GitHub da [] o un 409 si está vacío."""
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    doble.branches, doble.empty_status = [], codigo
    raiz = proyecto_con_commit(sistema)
    if con_origin:
        git(sistema, raiz, "remote", "add", "origin", URL)
    permitir_push(sistema, doble, tmp_path)
    resultado = pasos(capa(sistema, doble, raiz))
    assert (resultado["repo"].state, resultado["main en GitHub"].state) == (
        "ok",
        "hecho",
    )
    assert doble.calls_to("POST", "user/repos") == []


def test_un_repo_vacio_con_master_por_defecto_recibe_main(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    doble.branches = []
    doble.repo_data["default_branch"] = "master"
    permitir_push(sistema, doble, tmp_path)
    resultado = pasos(capa(sistema, doble, proyecto_con_commit(sistema)))
    assert resultado["main en GitHub"].state == "hecho"


@pytest.mark.parametrize("origin", [URL, None])
def test_un_repo_con_ramas_nunca_recibe_un_push(
    tmp_path: Path, origin: str | None
) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    raiz = proyecto_con_commit(sistema)
    if origin:
        git(sistema, raiz, "remote", "add", "origin", origin)
    permitir_push(sistema, doble, tmp_path)
    antes = len(sistema.acting_calls())
    paso = pasos(capa(sistema, doble, raiz))["main en GitHub"]
    assert len(sistema.acting_calls()) == antes
    if origin:
        assert paso.state == "ok"
    else:
        assert paso.state == "manual"
        assert paso.order == f"git remote add origin {URL} && git fetch origin"


def test_en_github_no_esta_pero_origin_ya_apunta_a_el(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    paso = pasos(capa(sistema, doble, enlazado(sistema)))["repo"]
    assert (paso.state, paso.order) == ("manual", "git remote remove origin")
    assert doble.writes() == []


def _sin_commits(sistema: FakeSystem, raiz: Path) -> None:
    git(sistema, raiz, "update-ref", "-d", "refs/heads/main")


def _sin_main(sistema: FakeSystem, raiz: Path) -> None:
    git(sistema, raiz, "branch", "-m", "main", "trabajo")


def _otra_rama(sistema: FakeSystem, raiz: Path) -> None:
    git(sistema, raiz, "switch", "-q", "-c", "trabajo")


def _head_separado(sistema: FakeSystem, raiz: Path) -> None:
    git(sistema, raiz, "switch", "-q", "--detach")


@pytest.mark.parametrize(
    ("preparar", "orden"),
    [
        (_sin_commits, "menairos entorno repo"),
        (_sin_main, "git switch -c main"),
        (_otra_rama, "git switch main"),
        (_head_separado, "git switch main"),
    ],
)
@pytest.mark.parametrize("existe", [True, False], ids=["vacio", "no-existe"])
def test_en_otra_rama_no_se_crea_el_repo(
    tmp_path: Path,
    preparar: Callable[[FakeSystem, Path], None],
    orden: str,
    existe: bool,
) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=existe)
    doble.branches = []
    raiz = proyecto_con_commit(sistema)
    preparar(sistema, raiz)
    permitir_push(sistema, doble, tmp_path)
    antes = len(sistema.acting_calls())
    resultado = capa(sistema, doble, raiz)
    assert resultado.steps[-1].state == "manual"
    assert resultado.steps[-1].order == orden
    nada_escrito(sistema, doble, antes)


# ── Antes de publicar ───────────────────────────────────────────────────────


def test_tras_crear_spec_no_se_publica_sin_el_ci(tmp_path: Path) -> None:
    """/crear-spec deja historia, así que la capa repo no hace el primer commit."""
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto(sistema)
    git(sistema, raiz, "init", "-q", "-b", "main")
    git(sistema, raiz, "add", "menairos.toml")
    git(sistema, raiz, "commit", "-q", "-m", "fase 1")
    assert run_environment(raiz, "repo", system=sistema).ok
    permitir_push(sistema, doble, tmp_path)
    paso = None
    for _ in range(2):  # el aviso de la capa repo no sale la segunda vez
        run_environment(raiz, "repo", system=sistema)
        antes = len(sistema.acting_calls())
        paso = pasos(capa(sistema, doble, raiz))["repo"]
        assert paso.state == "manual"
        assert {CI, "uv.lock"} <= set(paso.lists["sin_commit"])
        nada_escrito(sistema, doble, antes)
    # La orden que da es la que hace falta.
    assert paso is not None and paso.order is not None
    anadir, commit = paso.order.split(" && ")
    git(sistema, raiz, *shlex.split(anadir)[1:])
    git(sistema, raiz, *shlex.split(commit)[1:])
    assert pasos(capa(sistema, doble, raiz))["main en GitHub"].state == "hecho"


@pytest.mark.parametrize("como", ["cambiado", "preparado"])
@pytest.mark.parametrize("fichero", [CI, "menairos.toml", "uv.lock"])
def test_un_fichero_necesario_con_cambios_no_se_publica(
    tmp_path: Path, fichero: str, como: str
) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema)
    with (raiz / fichero).open("a", encoding="utf-8") as abierto:
        abierto.write("# un cambio\n")
    if como == "preparado":
        git(sistema, raiz, "add", fichero)
    paso = pasos(capa(sistema, doble, raiz))["repo"]
    assert (paso.state, paso.lists) == ("manual", {"sin_commit": [fichero]})
    assert doble.writes() == []


def test_sin_menairos_toml_en_el_commit_no_se_publica(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema)
    git(sistema, raiz, "rm", "-q", "--cached", "menairos.toml")
    git(sistema, raiz, "commit", "-q", "-m", "sin configuración")
    paso = pasos(capa(sistema, doble, raiz))["repo"]
    assert (paso.state, paso.lists) == ("manual", {"sin_commit": ["menairos.toml"]})
    assert doble.writes() == []


def test_un_fichero_que_falta_se_escribe_antes_del_commit(tmp_path: Path) -> None:
    """git add de un fichero borrado commitearía su borrado."""
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema)
    (raiz / CI).unlink()
    paso = pasos(capa(sistema, doble, raiz))["repo"]
    assert (paso.state, paso.order) == ("manual", "menairos entorno repo")
    assert paso.lists == {"sin_commit": [CI], "faltan": [CI]}
    assert doble.writes() == []
    assert run_environment(raiz, "repo", system=sistema).ok
    assert not git(sistema, raiz, "status", "--porcelain")


def test_si_solo_falta_uv_lock_la_orden_es_uv_lock(tmp_path: Path) -> None:
    """Con un conflicto, la capa repo para antes de uv sync y no lo escribe."""
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema)
    (raiz / "uv.lock").unlink()
    paso = pasos(capa(sistema, doble, raiz))["repo"]
    assert (paso.state, paso.order) == ("manual", "uv lock")
    (raiz / CI).unlink()
    paso = pasos(capa(sistema, doble, raiz))["repo"]
    assert paso.order == "menairos entorno repo"


def test_la_orden_del_commit_deja_fuera_lo_que_ya_estaba_preparado(
    tmp_path: Path,
) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema)
    (raiz / "clientes.csv").write_text("inventado\n", encoding="utf-8")
    git(sistema, raiz, "add", "clientes.csv")
    (raiz / CI).write_text("name: otro\n", encoding="utf-8")
    orden = pasos(capa(sistema, doble, raiz))["repo"].order
    assert orden is not None
    for parte in orden.split(" && "):
        git(sistema, raiz, *shlex.split(parte)[1:])
    subidos = git(sistema, raiz, "show", "--name-only", "--format=", "HEAD")
    assert subidos.split() == [CI]
    assert git(sistema, raiz, "diff", "--cached", "--name-only") == "clientes.csv\n"


def test_lo_que_no_es_de_las_plantillas_no_impide_publicar(tmp_path: Path) -> None:
    """Un push solo sube commits: un fichero suelto se queda en local."""
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema)
    (raiz / "notas.txt").write_text("suelto\n", encoding="utf-8")
    bare = permitir_push(sistema, doble, tmp_path)
    assert pasos(capa(sistema, doble, raiz))["main en GitHub"].state == "hecho"
    subidos = git(sistema, bare, "ls-tree", "-r", "--name-only", "main")
    assert "notas.txt" not in subidos.split()


def test_los_ejemplos_borrados_no_impiden_publicar(tmp_path: Path) -> None:
    """Son del proyecto tras el primer commit: si no, «entorno repo» no los
    escribiría y la publicación pediría lanzarla en bucle (#175)."""
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema, plantillas=("base", "typescript-node"))
    git(sistema, raiz, "rm", "-q", "web/index.html", "web/src/saludo.ts")
    git(sistema, raiz, "commit", "-q", "-m", "sin ejemplos")
    permitir_push(sistema, doble, tmp_path)
    assert pasos(capa(sistema, doble, raiz))["main en GitHub"].state == "hecho"


@pytest.mark.parametrize("existe", [True, False], ids=["vacio", "no-existe"])
def test_sin_permiso_no_se_publica_y_se_ensena_lo_que_se_publicaria(
    tmp_path: Path, existe: bool
) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=existe)
    doble.branches = []
    raiz = proyecto_con_commit(sistema)
    permitir_push(sistema, doble, tmp_path)
    antes = len(sistema.acting_calls())
    paso = capa(sistema, doble, raiz, publish=False).steps[-1]
    assert (paso.state, paso.order) == ("manual", "menairos entorno github")
    assert "como público (commits: 1; " in paso.detail
    assert len(paso.lists["commits"]) == 1
    assert {CI, "menairos.toml"} <= set(paso.lists["ficheros"])
    assert paso.warnings == []
    nada_escrito(sistema, doble, antes)


@pytest.mark.parametrize(("visibilidad", "avisos"), [("publico", 1), ("privado", 0)])
def test_con_historia_y_publico_recuerda_gitleaks(
    tmp_path: Path, visibilidad: str, avisos: int
) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema, visibilidad=visibilidad)
    for numero in range(60):
        git(sistema, raiz, "commit", "-q", "--allow-empty", "-m", f"cambio {numero}")
    paso = capa(sistema, doble, raiz, publish=False).steps[-1]
    assert [bool(re.search("gitleaks", a)) for a in paso.warnings] == [True] * avisos
    assert len(paso.lists["commits"]) == 51
    assert paso.lists["commits"][-1] == "… y 11 más"


# ── Fallos a mitad de la publicación ────────────────────────────────────────


@pytest.mark.parametrize("guardado", [True, False])
def test_un_fallo_al_crear_el_repo_se_completa_despues(
    tmp_path: Path, guardado: bool
) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema)
    permitir_push(sistema, doble, tmp_path)
    doble.fail(502, method="POST", path="user/repos", apply=guardado)
    primera = capa(sistema, doble, raiz)
    assert primera.steps[-1].state == "error"
    assert "Puede que GitHub guardara el cambio" in primera.steps[-1].detail
    assert primera.not_run[0] == "main en GitHub"
    segunda = pasos(capa(sistema, doble, raiz))
    assert segunda["repo"].state == ("ok" if guardado else "hecho")
    assert segunda["main en GitHub"].state == "hecho"
    assert len(doble.calls_to("POST", "user/repos")) == (1 if guardado else 2)


def test_el_repo_creado_con_un_2xx_ilegible_se_da_por_creado(tmp_path: Path) -> None:
    """#70: la relectura del repo ya dice que existe."""
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema)
    permitir_push(sistema, doble, tmp_path)
    doble.fail(201, method="POST", path="user/repos", apply=True, text="<html>")
    primera = pasos(capa(sistema, doble, raiz))
    assert primera["repo"].state == "hecho", primera["repo"].detail
    assert primera["main en GitHub"].state == "hecho"
    assert len(doble.calls_to("POST", "user/repos")) == 1


def test_un_nombre_que_github_no_admite_es_un_error(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    doble.fail(422, method="POST", path="user/repos")
    paso = pasos(capa(sistema, doble, proyecto_con_commit(sistema)))["repo"]
    assert paso.state == "error"
    assert "HTTP 422" in paso.detail


ESPERAS = [1.0, 2.0, 4.0]


def _tarda(
    sistema: FakeSystem, doble: FakeSettingsGitHub, tmp: Path, que: str, lecturas: int
) -> None:
    """GitHub tarda ``lecturas`` en mostrar el repo, la rama o la rama por defecto."""

    def subido() -> None:
        doble.pushed(CI)
        if que == "rama":
            doble.fail(200, path=f"{R}/branches", times=lecturas, body=[])
        elif que == "por-defecto":
            vieja = {**doble.repo_data, "default_branch": "master"}
            doble.fail(200, method="GET", path=R, times=lecturas, body=vieja)

    sistema.allow_push(URL, tmp / "github.git", subido)
    if que == "repo":  # y la primera lectura, la de antes de crearlo
        doble.fail(404, method="GET", path=R, times=1 + lecturas)


@pytest.mark.parametrize("cual", ["ramas-al-crear", "ramas-al-subir", "por-defecto"])
def test_un_404_de_lo_recien_publicado_tambien_se_relee(
    tmp_path: Path, cual: str
) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema)

    def subido() -> None:
        doble.pushed(CI)
        if cual == "ramas-al-subir":
            doble.fail(404, method="GET", path=f"{R}/branches")
        elif cual == "por-defecto":
            doble.fail(404, method="GET", path=R)

    sistema.allow_push(URL, tmp_path / "github.git", subido)
    if cual == "ramas-al-crear":
        doble.fail(404, method="GET", path=f"{R}/branches")
    resultado = pasos(capa(sistema, doble, raiz))
    assert resultado["main en GitHub"].state == "hecho"
    assert resultado["ruleset"].state == "hecho"
    assert doble.sleeps == [1.0]
    assert len(doble.calls_to("POST", "user/repos")) == _subidas(sistema) == 1


def test_un_404_que_no_se_va_o_sin_escribir_es_un_error(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    raiz = enlazado(sistema)
    doble.fail(404, method="GET", path=f"{R}/branches")
    paso = pasos(capa(sistema, doble, raiz))["main en GitHub"]
    assert (paso.state, doble.sleeps) == ("error", [])

    doble.branches = []
    sistema.allow_push(
        URL,
        tmp_path / "github.git",
        lambda: doble.fail(404, path=f"{R}/branches", times=4),
    )
    paso = pasos(capa(sistema, doble, raiz))["main en GitHub"]
    assert (paso.state, doble.sleeps) == ("error", ESPERAS)
    assert _subidas(sistema) == 1


def _subidas(sistema: FakeSystem) -> int:
    return len([argv for argv, _ in sistema.calls if "push" in argv[:7]])


@pytest.mark.parametrize("lecturas", [1, 2, 3])
@pytest.mark.parametrize("que", ["repo", "rama", "por-defecto"])
def test_lo_recien_publicado_que_tarda_en_verse_se_relee(
    tmp_path: Path, que: str, lecturas: int
) -> None:
    """P15: solo se repiten los GET; ni el POST ni el push."""
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema)
    _tarda(sistema, doble, tmp_path, que, lecturas)
    resultado = pasos(capa(sistema, doble, raiz))
    assert resultado["repo"].state == resultado["main en GitHub"].state == "hecho"
    assert resultado["ruleset"].state == "hecho"
    assert doble.sleeps == ESPERAS[:lecturas]
    assert len(doble.calls_to("POST", "user/repos")) == 1
    assert _subidas(sistema) == 1


@pytest.mark.parametrize(
    ("que", "nombre", "estado"),
    [
        ("repo", "repo", "error"),
        ("rama", "main en GitHub", "error"),
        ("por-defecto", "main en GitHub", "manual"),
    ],
)
def test_lo_recien_publicado_que_no_llega_a_verse_para_la_capa(
    tmp_path: Path, que: str, nombre: str, estado: str
) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema)
    _tarda(sistema, doble, tmp_path, que, 4)
    ultimo = capa(sistema, doble, raiz).steps[-1]
    assert (ultimo.name, ultimo.state) == (nombre, estado)
    assert doble.sleeps == ESPERAS
    # La siguiente ejecución sigue desde ahí, sin crear ni subir otra vez.
    assert pasos(capa(sistema, doble, raiz))["ruleset"].state == "hecho"
    assert len(doble.calls_to("POST", "user/repos")) == 1
    assert _subidas(sistema) == 1


def test_un_fallo_de_remote_add_o_del_push_se_completa_despues(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema)
    permitir_push(sistema, doble, tmp_path)
    orden_remote = ["git", "remote", "add", "origin", URL]
    sistema.answer(orden_remote, code=1, err="no se puede escribir")
    paso = pasos(capa(sistema, doble, raiz))["main en GitHub"]
    assert (paso.state, "git remote add falló" in paso.detail) == ("error", True)
    del sistema.answers[tuple(orden_remote)]

    sistema.answer(PUSH, code=1, err="sin red")
    paso = pasos(capa(sistema, doble, raiz))["main en GitHub"]
    assert (paso.state, "sin red" in paso.detail) == ("error", True)
    del sistema.answers[PUSH]

    resultado = pasos(capa(sistema, doble, raiz))
    assert (resultado["repo"].state, resultado["main en GitHub"].state) == (
        "ok",
        "hecho",
    )
    assert len(doble.calls_to("POST", "user/repos")) == 1


def test_un_push_que_github_no_muestra_es_un_error(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    doble.branches = []
    sistema.allow_push(URL, tmp_path / "github.git", lambda: None)
    paso = pasos(capa(sistema, doble, proyecto_con_commit(sistema)))["main en GitHub"]
    assert paso.state == "error"


def test_otro_409_al_leer_las_ramas_es_un_error(tmp_path: Path) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    doble.fail(409, path=f"{R}/branches")
    paso = pasos(capa(sistema, doble, enlazado(sistema)))["main en GitHub"]
    assert paso.state == "error"


# ── --comprobar ─────────────────────────────────────────────────────────────


def _todo_listo(sistema: FakeSystem, doble: FakeSettingsGitHub, raiz: Path) -> None:
    git(sistema, raiz, "remote", "add", "origin", URL)
    doble.load_real()


def _ajustes_pendientes(
    sistema: FakeSystem, doble: FakeSettingsGitHub, raiz: Path
) -> None:
    git(sistema, raiz, "remote", "add", "origin", URL)


def _no_existe(sistema: FakeSystem, doble: FakeSettingsGitHub, raiz: Path) -> None:
    doble.exists = False


def _vacio(sistema: FakeSystem, doble: FakeSettingsGitHub, raiz: Path) -> None:
    doble.branches = []


def _vacio_con_origin(
    sistema: FakeSystem, doble: FakeSettingsGitHub, raiz: Path
) -> None:
    doble.branches = []
    git(sistema, raiz, "remote", "add", "origin", URL)


@pytest.mark.parametrize(
    ("preparar", "verde"),
    [
        (_todo_listo, True),
        (_ajustes_pendientes, False),
        (_no_existe, False),
        (_vacio, False),
        (_vacio_con_origin, False),
    ],
    ids=["en-orden", "ajustes", "no-existe", "vacio", "vacio-con-origin"],
)
def test_comprobar_dos_veces_da_lo_mismo_y_no_escribe(
    tmp_path: Path,
    preparar: Callable[[FakeSystem, FakeSettingsGitHub, Path], None],
    verde: bool,
) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub()
    raiz = proyecto_con_commit(sistema)
    preparar(sistema, doble, raiz)
    permitir_push(sistema, doble, tmp_path)
    antes, ordenes = foto(raiz), len(sistema.acting_calls())
    # Un cliente sin su barrera, para ver que el código tampoco lo intenta.
    primera, segunda = (
        github_layer(raiz, read_config(raiz), sistema, True, True, client=GitHub(doble))
        for _ in range(2)
    )
    assert primera == segunda
    assert primera.green is verde
    assert "error" not in {paso.state for paso in primera.steps}
    assert "hecho" not in {paso.state for paso in primera.steps}
    assert foto(raiz) == antes
    nada_escrito(sistema, doble, ordenes)


def test_por_defecto_el_cliente_de_comprobar_es_de_solo_lectura(
    tmp_path: Path,
    doble_ajustes: FakeSettingsGitHub,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    creados: list[dict[str, object]] = []
    original = GitHub.__init__

    def anota(self: GitHub, *args: object, **kwargs: object) -> None:
        creados.append(kwargs)
        original(self, *args, **kwargs)  # pyright: ignore[reportArgumentType]

    monkeypatch.setattr(GitHub, "__init__", anota)
    sistema = preparado(tmp_path)
    raiz = enlazado(sistema)
    for comprobar in (True, False):
        github_layer(raiz, read_config(raiz), sistema, comprobar)
    assert creados == [
        {"write_interval": 1.0, "read_only": True},
        {"write_interval": 1.0, "read_only": False},
    ]
    assert set(doble_ajustes.sleeps) == {1.0}


def test_la_barrera_de_escritura_lanza_con_comprobar() -> None:
    hechas: list[str] = []
    write(False, lambda: hechas.append("una"))
    with pytest.raises(CheckOnlyWrite):
        write(True, lambda: hechas.append("dos"))
    assert hechas == ["una"]


def test_si_git_no_puede_comparar_no_se_publica(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=False)
    raiz = proyecto_con_commit(sistema)
    original = FakeSystem.run

    def run(
        self: FakeSystem, argv: list[str], cwd: Path | None = None, timeout: float = 120
    ) -> Result:
        if tuple(argv[:2]) == ("git", "diff"):
            return Result(128, "", "fatal")
        return original(self, argv, cwd, timeout)

    monkeypatch.setattr(FakeSystem, "run", run)
    assert pasos(capa(sistema, doble, raiz))["repo"].state == "manual"
    assert doble.writes() == []
