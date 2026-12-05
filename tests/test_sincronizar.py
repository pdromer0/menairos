"""Tests de menairos sincronizar (T-23): el PR fusionado, la rama y la etiqueta.

Git es de verdad (un repo y su origen en carpetas temporales, con la fusión por
squash que hace Pedro) y GitHub es el doble. ``uv`` no se lanza: ``SistemaGit``
lo anota.
"""

import shutil
from pathlib import Path
from typing import Any

import pytest
from ayuda_sincronizar import (
    EJEMPLO,
    RAMA,
    REPO,
    Escenario,
    SistemaGit,
    crear,
    git,
    git_ok,
    publica,
)
from doble_github import IMPOSTOR_BOT, FakeGitHub, user

from menairos import labels
from menairos.github import GitHub
from menairos.spec_validation import UsageError
from menairos.synchronization import (
    STEPS,
    Synchronization,
    closing_issue,
    is_branch_name,
    synchronize,
)

AJENO = user("otra-persona")
DELETE_ETIQUETA = ("DELETE", f"repos/{REPO}/issues/1/labels/en-curso")


@pytest.fixture
def escenario(tmp_path: Path, doble_github: FakeGitHub) -> Escenario:
    return crear(tmp_path, doble_github)


def _sincroniza(
    e: Escenario, numero: int | None = None, *, seco: bool = False
) -> Synchronization:
    return synchronize(e.raiz, numero, dry_run=seco, system=e.sistema)


def _estados(resultado: Synchronization) -> dict[str, str]:
    return {paso["paso"]: paso["estado"] for paso in resultado.steps}


def _codigos(avisos: list[dict[str, Any]]) -> list[str]:
    return [aviso["codigo"] for aviso in avisos]


def _no_toca_nada(e: Escenario, antes: dict[str, str]) -> None:
    """Ni git ni GitHub cambiaron."""
    assert e.escrituras() == []
    assert e.sistema.escritura_en_git() == []
    assert e.sistema.otras == []
    assert _foto(e) == antes


def _foto(e: Escenario) -> dict[str, str]:
    return {
        "refs": git(e.raiz, "for-each-ref", "--format=%(refname) %(objectname)"),
        "rama": e.actual(),
        "estado": git(e.raiz, "status", "--porcelain"),
    }


# ── El flujo completo ───────────────────────────────────────────────────────


def test_tras_la_fusion_actualiza_main_borra_la_rama_y_quita_en_curso(
    escenario: Escenario,
) -> None:
    e = escenario
    asi = _sincroniza(e)
    assert asi.ok and asi.errors == [] and asi.warnings == []
    assert list(_estados(asi)) == list(STEPS)
    assert _estados(asi) == {
        "pr": "ok",
        "arbol": "ok",
        "main": "hecho",
        "rama": "hecho",
        "dependencias": "sin cambios",
        "etiqueta": "hecho",
    }
    assert e.actual() == "main"
    assert e.ramas() == ["main"]
    assert git(e.raiz, "rev-parse", "main") == git(e.raiz, "rev-parse", "origin/main")
    assert e.etiquetas() == ["tipo:tarea"]
    assert e.escrituras() == [DELETE_ETIQUETA]
    assert e.sistema.otras == []
    assert asi.pull == {
        "numero": 5,
        "url": "https://github.com/pdromer0/menairos-prueba/pull/5",
        "rama": RAMA,
        "fusionado": True,
    }


def test_el_mensaje_de_la_rama_borrada_dice_como_recuperarla(
    escenario: Escenario,
) -> None:
    mensaje = _sincroniza(escenario).steps[3]["mensaje"]
    assert f"git branch {RAMA} {escenario.tip[:7]}" in mensaje


def test_la_rama_no_es_ascendiente_de_main_pero_entro(escenario: Escenario) -> None:
    """Es un squash: la comprobación es contra la cabeza del PR, no contra main."""
    e = escenario
    assert not git_ok(e.raiz, "merge-base", "--is-ancestor", e.tip, "origin/main")
    asi = _sincroniza(e)
    assert _estados(asi)["rama"] == "hecho" and RAMA not in e.ramas()


def test_con_el_numero_desde_main_no_cambia_de_rama(escenario: Escenario) -> None:
    e = escenario
    git(e.raiz, "switch", "-q", "main")
    asi = _sincroniza(e, e.pr)
    assert asi.ok and _estados(asi)["rama"] == "hecho"
    assert "switch" not in e.sistema.subcomandos()
    assert e.ramas() == ["main"]


def test_el_pr_se_lee_suelto_porque_el_listado_no_trae_merged(
    escenario: Escenario,
) -> None:
    _sincroniza(escenario)
    lecturas = [c.path for c in escenario.doble.calls if c.method == "GET"]
    assert f"repos/{REPO}/pulls/{escenario.pr}" in lecturas


def test_solo_usa_estas_ordenes_de_git(escenario: Escenario) -> None:
    """Nunca push, merge, rebase ni reset: la skill y AGENTS.md los prohíben."""
    _sincroniza(escenario)
    permitidas = {
        "rev-parse",
        "symbolic-ref",
        "status",
        "worktree",
        "switch",
        "pull",
        "cat-file",
        "merge-base",
        "branch",
        "diff",
        "rev-list",
        "fetch",
    }
    assert set(escenario.sistema.subcomandos()) <= permitidas
    assert ["git", "pull", "--ff-only", "origin", "main"] in escenario.sistema.git
    assert ["git", "branch", "-D", "--", RAMA] in escenario.sistema.git


def test_la_rama_se_borra_despues_de_comprobar_que_entro(
    escenario: Escenario,
) -> None:
    _sincroniza(escenario)
    subs = escenario.sistema.subcomandos()
    assert subs.index("merge-base") < subs.index("branch")


def test_dos_ejecuciones_la_segunda_no_cambia_nada(escenario: Escenario) -> None:
    e = escenario
    _sincroniza(e)
    antes, escrituras = _foto(e), len(e.escrituras())
    segunda = _sincroniza(e, e.pr)
    assert segunda.ok and segunda.errors == [] and segunda.warnings == []
    assert _estados(segunda) == {
        "pr": "ok",
        "arbol": "ok",
        "main": "sin cambios",
        "rama": "sin cambios",
        "dependencias": "sin cambios",
        "etiqueta": "sin cambios",
    }
    assert len(e.escrituras()) == escrituras
    assert _foto(e) == antes


# ── Un PR que no está fusionado ─────────────────────────────────────────────


@pytest.mark.parametrize(
    ("estado", "dice"),
    [("abierto", "sigue abierto"), ("cerrado", "cerrado sin fusionar")],
)
def test_un_pr_sin_fusionar_no_se_da_por_fusionado_ni_se_toca_nada(
    tmp_path: Path, doble_github: FakeGitHub, estado: str, dice: str
) -> None:
    e = crear(tmp_path, doble_github, estado_pr=estado)
    antes = _foto(e)
    asi = _sincroniza(e)
    assert not asi.ok
    assert _codigos(asi.errors) == ["pr-sin-fusionar"]
    assert dice in asi.errors[0]["mensaje"]
    assert asi.pull is None and asi.next_tasks is None
    assert _estados(asi) == {
        "pr": "error",
        "arbol": "omitido",
        "main": "omitido",
        "rama": "omitido",
        "dependencias": "omitido",
        "etiqueta": "omitido",
    }
    assert RAMA in e.ramas()
    assert "en-curso" in e.etiquetas()
    _no_toca_nada(e, antes)


def test_un_pr_cerrado_con_merged_at_pero_sin_merged_no_cuenta(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    """Se decide por ``merged`` del PR suelto, no por ``state`` ni por ``merged_at``."""
    e = crear(tmp_path, doble_github, estado_pr="cerrado")
    e.doble.pulls[e.pr]["merged_at"] = "2026-01-02T04:05:06Z"
    asi = _sincroniza(e)
    assert _codigos(asi.errors) == ["pr-sin-fusionar"]


def test_sin_numero_y_sin_pr_de_la_rama_se_para(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    e = crear(tmp_path, doble_github)
    git(e.raiz, "switch", "-q", "-c", "feat/otra-cosa")
    asi = _sincroniza(e)
    assert _codigos(asi.errors) == ["sin-pr"]
    assert e.escrituras() == []


@pytest.mark.parametrize(
    "cambio",
    [
        {"user": user("otra-persona")},
        {"user": None},
        {"user": IMPOSTOR_BOT},
        {"base": {"ref": "otra", "repo": {"full_name": REPO}}},
    ],
    ids=["otra-persona", "sin-autor", "bot-con-otro-id", "otra-base"],
)
def test_un_pr_ajeno_o_de_otra_base_para_sin_tocar_nada(
    escenario: Escenario, cambio: dict[str, Any]
) -> None:
    e = escenario
    e.doble.pulls[e.pr].update(cambio)
    antes = _foto(e)
    asi = _sincroniza(e, e.pr)
    assert not asi.ok
    assert _codigos(asi.errors) in (["pr-ajeno"], ["pr-otra-base"])
    _no_toca_nada(e, antes)


def test_un_pr_con_la_rama_de_un_fork_para_sin_tocar_nada(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    e = crear(tmp_path, doble_github)
    e.doble.pulls[e.pr]["head"]["repo"]["full_name"] = "intruso/menairos-prueba"
    antes = _foto(e)
    assert _codigos(_sincroniza(e, e.pr).errors) == ["pr-ajeno"]
    _no_toca_nada(e, antes)


def test_un_head_sin_commit_valido_para(escenario: Escenario) -> None:
    e = escenario
    e.doble.pulls[e.pr]["head"]["sha"] = "HEAD"
    assert _codigos(_sincroniza(e, e.pr).errors) == ["pr-sin-head"]
    assert e.escrituras() == []


def test_un_error_de_github_al_leer_el_pr_es_un_error_del_paso_pr(
    escenario: Escenario,
) -> None:
    e = escenario
    e.doble.fail(500, method="GET", path=f"repos/{REPO}/pulls/{e.pr}", times=None)
    asi = _sincroniza(e, e.pr)
    assert _codigos(asi.errors) == ["github"]
    assert _estados(asi)["pr"] == "error"
    assert e.escrituras() == []


# ── Cuándo no se sigue ──────────────────────────────────────────────────────


def test_con_cambios_sin_guardar_para_antes_de_tocar_la_rama(
    escenario: Escenario,
) -> None:
    e = escenario
    (e.raiz / "suelto.txt").write_text("sin guardar\n", encoding="utf-8")
    antes = _foto(e)
    asi = _sincroniza(e)
    assert _codigos(asi.errors) == ["arbol-sucio"]
    assert "suelto.txt" in asi.errors[0]["mensaje"]
    assert _estados(asi)["main"] == "omitido"
    _no_toca_nada(e, antes)


def test_con_head_suelto_para(escenario: Escenario) -> None:
    e = escenario
    git(e.raiz, "switch", "-q", "--detach")
    antes = _foto(e)
    asi = _sincroniza(e, e.pr)
    assert _codigos(asi.errors) == ["cabeza-suelta"]
    _no_toca_nada(e, antes)


def test_sin_numero_en_main_es_un_error_de_uso(escenario: Escenario) -> None:
    e = escenario
    git(e.raiz, "switch", "-q", "main")
    with pytest.raises(UsageError, match="estás en main: da el número del PR"):
        _sincroniza(e)


def test_sin_numero_con_head_suelto_es_un_error_de_uso(escenario: Escenario) -> None:
    e = escenario
    git(e.raiz, "switch", "-q", "--detach")
    with pytest.raises(UsageError, match="no está en una rama"):
        _sincroniza(e)


def test_una_carpeta_sin_git_es_un_error_de_uso(tmp_path: Path) -> None:
    raiz = tmp_path / "sin-git"
    shutil.copytree(EJEMPLO, raiz)
    with pytest.raises(UsageError, match="no es un repositorio git"):
        synchronize(raiz, 5, system=SistemaGit())


def test_sin_menairos_toml_es_un_error_de_uso(tmp_path: Path) -> None:
    with pytest.raises(UsageError, match="menairos.toml"):
        synchronize(tmp_path, 5, system=SistemaGit())


def test_main_en_otra_copia_para_y_dice_donde(escenario: Escenario) -> None:
    e = escenario
    otra = e.raiz.parent / "copia-de-main"
    git(e.raiz, "worktree", "add", "-q", str(otra), "main")
    antes = _foto(e)
    asi = _sincroniza(e)
    assert _codigos(asi.errors) == ["main-en-otra-copia"]
    assert str(otra) in asi.errors[0]["mensaje"]
    assert f"menairos sincronizar {e.pr}" in asi.errors[0]["mensaje"]
    _no_toca_nada(e, antes)


def test_si_main_no_avanza_en_fast_forward_no_se_borra_ni_se_quita_nada(
    escenario: Escenario,
) -> None:
    e = escenario
    git(e.raiz, "switch", "-q", "main")
    (e.raiz / "local.txt").write_text("solo aquí\n", encoding="utf-8")
    git(e.raiz, "add", "-A")
    git(e.raiz, "commit", "-q", "-m", "chore: un commit que main de origen no tiene")
    git(e.raiz, "switch", "-q", RAMA)
    asi = _sincroniza(e)
    assert _codigos(asi.errors) == ["main-no-avanza"]
    assert _estados(asi)["main"] == "error"
    assert _estados(asi)["rama"] == "omitido"
    assert RAMA in e.ramas()
    assert e.escrituras() == []
    assert "en-curso" in e.etiquetas()


# ── La rama ─────────────────────────────────────────────────────────────────


def test_una_rama_con_un_commit_que_no_entro_se_queda_con_aviso(
    escenario: Escenario,
) -> None:
    e = escenario
    (e.raiz / "despues.txt").write_text("posterior al PR\n", encoding="utf-8")
    git(e.raiz, "add", "-A")
    git(e.raiz, "commit", "-q", "-m", "feat: un commit que el PR no tiene")
    asi = _sincroniza(e)
    assert asi.ok
    assert _codigos(asi.warnings) == ["rama-se-queda"]
    assert "1 commit que no entró en el PR" in asi.warnings[0]["mensaje"]
    assert _estados(asi)["rama"] == "aviso"
    assert RAMA in e.ramas()
    assert e.actual() == "main"
    assert _estados(asi)["etiqueta"] == "hecho"


def test_una_rama_por_detras_del_pr_entro_y_se_borra(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    """El PR tiene un commit más, solo en origen: se pide ``refs/pull/N/head``."""
    e = crear(tmp_path, doble_github, pr_adelantado=True)
    head = e.doble.pulls[e.pr]["head"]["sha"]
    assert head != e.tip
    assert not git_ok(e.raiz, "cat-file", "-e", f"{head}^{{commit}}")
    asi = _sincroniza(e)
    assert asi.ok and asi.warnings == []
    assert _estados(asi)["rama"] == "hecho"
    assert RAMA not in e.ramas()
    assert ["git", "fetch", "origin", f"refs/pull/{e.pr}/head"] in e.sistema.git


def test_si_el_commit_del_pr_no_llega_la_rama_se_queda(escenario: Escenario) -> None:
    e = escenario
    e.doble.pulls[e.pr]["head"]["sha"] = "a" * 40
    asi = _sincroniza(e)
    assert asi.ok
    assert _codigos(asi.warnings) == ["rama-se-queda"]
    assert RAMA in e.ramas()
    assert _estados(asi)["etiqueta"] == "hecho"


def test_una_rama_que_ya_no_existe_no_es_un_problema(escenario: Escenario) -> None:
    e = escenario
    git(e.raiz, "switch", "-q", "main")
    git(e.raiz, "branch", "-q", "-D", RAMA)
    asi = _sincroniza(e, e.pr)
    assert asi.ok and asi.warnings == []
    assert _estados(asi)["rama"] == "sin cambios"


def test_una_rama_usada_por_otra_copia_se_queda_con_aviso(escenario: Escenario) -> None:
    e = escenario
    git(e.raiz, "switch", "-q", "main")
    otra = e.raiz.parent / "copia-de-la-tarea"
    git(e.raiz, "worktree", "add", "-q", str(otra), RAMA)
    asi = _sincroniza(e, e.pr)
    assert asi.ok
    assert _codigos(asi.warnings) == ["rama-en-uso"]
    assert str(otra) in asi.warnings[0]["mensaje"]
    assert RAMA in e.ramas()
    assert _estados(asi)["etiqueta"] == "hecho"


@pytest.mark.parametrize(
    "rama", ["-fuerza", "feat/..", "feat/a b", "main", "feat/A", "origin/feat/x", ""]
)
def test_una_rama_con_otro_nombre_no_llega_a_git(
    tmp_path: Path, doble_github: FakeGitHub, rama: str
) -> None:
    e = crear(tmp_path, doble_github)
    e.doble.pulls[e.pr]["head"]["ref"] = rama
    asi = _sincroniza(e, e.pr)
    assert asi.ok
    assert "rama-no-valida" in _codigos(asi.warnings)
    assert asi.pull is not None and asi.pull["rama"] is None
    assert "branch" not in e.sistema.subcomandos()
    assert RAMA in e.ramas()
    assert not any("-D" in orden for orden in e.sistema.git)


@pytest.mark.parametrize(
    "nombre",
    ["feat/h0-sincronizar", "fix/a.b_c-d", "docs/x/y", "ci/h0", "chore/a1"],
)
def test_nombres_de_rama_validos(nombre: str) -> None:
    assert is_branch_name(nombre)


@pytest.mark.parametrize(
    "nombre",
    [
        "",
        "main",
        "feat/",
        "feat//x",
        "feat/x/",
        "feat/-x",
        "feat/a..b",
        "feat/a.lock",
        "feat/a.",
        "feat/A",
        "feat/a b",
        "--delete",
        "otra/x",
        "feat/x\n",
        "feat/ñ",
    ],
)
def test_nombres_de_rama_no_validos(nombre: str) -> None:
    assert not is_branch_name(nombre)


# ── La etiqueta ─────────────────────────────────────────────────────────────


def test_si_el_issue_ya_no_lleva_en_curso_no_se_envia_ningun_delete(
    escenario: Escenario,
) -> None:
    e = escenario
    e.doble.issues[e.issue]["labels"] = [
        etiqueta
        for etiqueta in e.doble.issues[e.issue]["labels"]
        if etiqueta["name"] != "en-curso"
    ]
    asi = _sincroniza(e)
    assert _estados(asi)["etiqueta"] == "sin cambios"
    assert e.escrituras() == []


@pytest.mark.parametrize(
    ("cuerpo", "codigo"),
    [
        ("sin línea de cierre\n", "sin-issue"),
        ("Closes #1\nCloses #2\n", "issue-ambiguo"),
        ("Closes #1 y algo más\n", "sin-issue"),
        ("- Closes #1\n", "sin-issue"),
        ("## Closes #1 y algo más\n", "sin-issue"),
        ("## Closes #1\n## Closes #2\n", "issue-ambiguo"),
    ],
)
def test_sin_un_unico_closes_no_se_quita_ninguna_etiqueta(
    tmp_path: Path, doble_github: FakeGitHub, cuerpo: str, codigo: str
) -> None:
    e = crear(tmp_path, doble_github, cuerpo=cuerpo)
    asi = _sincroniza(e)
    assert asi.ok and codigo in _codigos(asi.warnings)
    assert _estados(asi)["etiqueta"] == "sin cambios"
    assert e.escrituras() == []
    assert "en-curso" in e.etiquetas()


@pytest.mark.parametrize(
    "cuerpo",
    ["closes #1", "Closes #1\r\n", "Texto\n\nCloses #1\n", "## Closes #1\r\n"],
)
def test_el_closes_vale_en_minusculas_con_crlf_y_entre_texto(
    tmp_path: Path, doble_github: FakeGitHub, cuerpo: str
) -> None:
    e = crear(tmp_path, doble_github, cuerpo=cuerpo)
    assert _estados(_sincroniza(e))["etiqueta"] == "hecho"
    assert e.escrituras() == [DELETE_ETIQUETA]


def test_el_mismo_closes_repetido_cuenta_como_uno(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    e = crear(tmp_path, doble_github, cuerpo="Closes #1\nCloses #1\n")
    assert _estados(_sincroniza(e))["etiqueta"] == "hecho"


@pytest.mark.parametrize(
    ("cuerpo", "numero", "cuantos"),
    [
        (None, None, 0),
        ("", None, 0),
        ("Closes #12", 12, 1),
        ("Closes #012", None, 0),
        ("Closes #0", None, 0),
        ("Closes #3\nCloses #4", None, 2),
        ("Closes #3\nCloses #3", 3, 1),
        ("closes   #7  ", 7, 1),
        ("Resolves #7", None, 0),
        # Un encabezado de Markdown delante (la plantilla del PR lo trae).
        ("## Closes #32", 32, 1),
        ("# closes   #7  ", 7, 1),
        ("  ###### Closes #5", 5, 1),
        ("## Closes #32\nCloses #32", 32, 1),
        ("## Closes #3\nCloses #4", None, 2),
        ("## Resumen\nCloses #5", 5, 1),
        # Lo que no es un encabezado de Closes no cuenta.
        ("### Resumen", None, 0),
        ("## Resolves #32", None, 0),
        ("## Decisiones #32", None, 0),
        ("## Resumen closes #32", None, 0),
        ("## Resumen. Closes #32", None, 0),
        ("####### Closes #32", None, 0),
        ("##Closes #32", None, 0),
        ("## Closes #32 ##", None, 0),
        ("## Closes #32 y algo más", None, 0),
        ("## Closes #012", None, 0),
        ("## Closes #N", None, 0),
        ("- Closes #32", None, 0),
        ("> ## Closes #32", None, 0),
        ("<!-- Closes #N del issue que cierra -->", None, 0),
    ],
)
def test_closing_issue(cuerpo: str | None, numero: int | None, cuantos: int) -> None:
    assert closing_issue(cuerpo) == (numero, cuantos)


def _plantilla_del_pr(numero: str) -> str:
    """El cuerpo de nuestra plantilla, con ``numero`` en el título de «Closes»."""
    ruta = Path(__file__).parents[1] / ".github" / "pull_request_template.md"
    plantilla = ruta.read_text(encoding="utf-8")
    assert plantilla.count("## Closes #N\n") == 1
    return plantilla.replace("## Closes #N\n", f"## Closes #{numero}\n")


def test_la_plantilla_del_pr_con_el_numero_puesto_quita_en_curso(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    """La CLI acepta lo que produce nuestra propia plantilla (fallo de #46)."""
    e = crear(tmp_path, doble_github, cuerpo=_plantilla_del_pr("1"))
    asi = _sincroniza(e)
    assert asi.ok and "sin-issue" not in _codigos(asi.warnings)
    assert _estados(asi)["etiqueta"] == "hecho"
    assert e.escrituras() == [DELETE_ETIQUETA]


def test_la_plantilla_del_pr_sin_rellenar_no_quita_ninguna_etiqueta(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    e = crear(tmp_path, doble_github, cuerpo=_plantilla_del_pr("N"))
    asi = _sincroniza(e)
    assert asi.ok and "sin-issue" in _codigos(asi.warnings)
    assert _estados(asi)["etiqueta"] == "sin cambios"
    assert e.escrituras() == []


def test_un_issue_ajeno_o_que_es_un_pr_no_se_toca(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    e = crear(tmp_path, doble_github)
    e.doble.issues[e.issue]["user"] = AJENO
    asi = _sincroniza(e)
    assert asi.ok and _codigos(asi.warnings) == ["issue-ajeno"]
    assert _estados(asi)["etiqueta"] == "aviso"
    assert e.escrituras() == []
    assert asi.next_tasks is None


def test_si_closes_apunta_a_un_pr_no_se_toca(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    e = crear(tmp_path, doble_github, cuerpo=f"Closes #{5}\n")
    asi = _sincroniza(e)
    assert _codigos(asi.warnings) == ["issue-ajeno"]
    assert e.escrituras() == []


@pytest.mark.parametrize("status", [403, 404, 500])
def test_si_falla_quitar_la_etiqueta_se_dice_y_no_se_repite(
    escenario: Escenario, status: int
) -> None:
    e = escenario
    e.doble.fail(status, method="DELETE")
    asi = _sincroniza(e)
    assert not asi.ok and _codigos(asi.errors) == ["github"]
    assert "No se repite" in asi.errors[0]["mensaje"]
    assert _estados(asi)["etiqueta"] == "error"
    assert len(e.doble.calls_to("DELETE", r".*")) == 1
    assert asi.next_tasks is None
    assert RAMA not in e.ramas()  # lo anterior ya estaba hecho


def test_la_etiqueta_que_se_quita_es_la_constante_de_etiquetas() -> None:
    assert labels.IN_PROGRESS == "en-curso"
    assert any(label.name == labels.IN_PROGRESS for label in labels.BASE_LABELS)


# ── Las dependencias ────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "cambia", [("uv.lock",), ("pyproject.toml",), ("pyproject.toml", "uv.lock")]
)
def test_si_cambian_las_dependencias_ejecuta_uv_sync(
    tmp_path: Path, doble_github: FakeGitHub, cambia: tuple[str, ...]
) -> None:
    e = crear(tmp_path, doble_github, cambia=cambia)
    asi = _sincroniza(e)
    assert asi.ok
    assert e.sistema.otras == [["uv", "sync"]]
    assert _estados(asi)["dependencias"] == "hecho"
    assert all(nombre in asi.steps[4]["mensaje"] for nombre in cambia)


def test_si_no_cambian_las_dependencias_no_ejecuta_uv(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    e = crear(tmp_path, doble_github, cambia=("src.txt", "docs.md"))
    assert _estados(_sincroniza(e))["dependencias"] == "sin cambios"
    assert e.sistema.otras == []


def test_sin_python_uv_en_el_stack_no_hay_paso_de_dependencias(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    e = crear(tmp_path, doble_github, cambia=("uv.lock",), plantillas=("base",))
    asi = _sincroniza(e)
    assert _estados(asi)["dependencias"] == "sin cambios"
    assert e.sistema.otras == []


def test_si_uv_sync_falla_se_para_antes_de_quitar_la_etiqueta(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    e = crear(tmp_path, doble_github, cambia=("uv.lock",), uv=1)
    asi = _sincroniza(e)
    assert _codigos(asi.errors) == ["dependencias"]
    assert "fallo de mentira" in asi.errors[0]["mensaje"]
    assert "ejecútalo tú" in asi.errors[0]["mensaje"]
    assert _estados(asi)["etiqueta"] == "omitido"
    assert e.escrituras() == []
    assert "en-curso" in e.etiquetas()
    assert RAMA not in e.ramas()


def test_uv_sync_va_antes_que_la_etiqueta() -> None:
    assert STEPS.index("dependencias") < STEPS.index("etiqueta")


# ── El modo seco ────────────────────────────────────────────────────────────


def test_en_seco_no_escribe_ni_en_git_ni_en_github(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    e = crear(tmp_path, doble_github, cambia=("uv.lock",))
    antes = _foto(e)
    asi = _sincroniza(e, seco=True)
    assert asi.ok and asi.dry_run
    assert _estados(asi) == {
        "pr": "ok",
        "arbol": "ok",
        "main": "haría",
        "rama": "haría",
        "dependencias": "haría",
        "etiqueta": "haría",
    }
    assert "git switch main y git pull --ff-only origin main" in asi.steps[2]["mensaje"]
    _no_toca_nada(e, antes)
    assert RAMA in e.ramas() and "en-curso" in e.etiquetas()


def test_en_seco_la_rama_de_esta_copia_no_se_cuenta_como_en_uso(
    escenario: Escenario,
) -> None:
    asi = _sincroniza(escenario, seco=True)
    assert asi.warnings == []
    assert "borraría" in asi.steps[3]["mensaje"]


def test_en_seco_el_cliente_que_se_crea_es_de_solo_lectura(
    escenario: Escenario,
) -> None:
    """Aunque el código se equivocara, el cliente rechazaría la escritura."""
    e = escenario
    cliente = GitHub(e.doble, read_only=True)
    asi = synchronize(e.raiz, dry_run=True, client=cliente, system=e.sistema)
    assert asi.ok
    assert e.escrituras() == []


def test_en_seco_con_el_commit_del_pr_solo_en_origen_no_trae_nada(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    e = crear(tmp_path, doble_github, pr_adelantado=True)
    antes = _foto(e)
    asi = _sincroniza(e, seco=True)
    assert "pediría el PR" in asi.steps[3]["mensaje"]
    _no_toca_nada(e, antes)


# ── Lo que viene ────────────────────────────────────────────────────────────


def test_las_tareas_desbloqueadas_cuentan_el_issue_del_propio_pr(
    escenario: Escenario,
) -> None:
    """T-01 se acaba de fusionar y su issue sigue abierto un momento; T-04 espera."""
    e = escenario
    asi = _sincroniza(e)
    assert e.doble.issues[e.issue]["state"] == "open"
    assert asi.next_tasks == [
        {
            "tarea": "T-02",
            "issue": 2,
            "titulo": "Lectura de los datos",
            "rama": "feat/h0-lectura",
            "en_curso": False,
        },
        {
            "tarea": "T-03",
            "issue": 3,
            "titulo": "Entorno local",
            "rama": "chore/h0-entorno",
            "en_curso": False,
        },
    ]


def test_una_tarea_cuya_dependencia_sigue_abierta_no_se_ofrece(
    escenario: Escenario,
) -> None:
    e = escenario
    asi = _sincroniza(e)
    assert "T-04" not in [t["tarea"] for t in asi.next_tasks or []]


def test_con_t02_y_t03_cerradas_sale_t04_y_una_en_curso_se_marca(
    escenario: Escenario,
) -> None:
    e = escenario
    e.doble.issues[2]["state"] = "closed"
    e.doble.issues[3]["state"] = "closed"
    e.doble.issues[4]["labels"] += [e.doble._label("en-curso")]  # pyright: ignore[reportPrivateUsage]
    asi = _sincroniza(e)
    assert asi.next_tasks == [
        {
            "tarea": "T-04",
            "issue": 4,
            "titulo": "Revisión con Codex",
            "rama": "test/h0-revision",
            "en_curso": True,
        }
    ]


def test_un_issue_de_otra_persona_no_desbloquea_nada(escenario: Escenario) -> None:
    """Un issue cerrado por alguien ajeno, con la marca de T-02, no cuenta."""
    e = escenario
    e.doble.issues[2]["user"] = AJENO
    e.doble.issues[2]["state"] = "closed"
    asi = _sincroniza(e)
    assert [t["tarea"] for t in asi.next_tasks or []] == ["T-03"]


def test_las_tareas_sin_issue_no_se_ofrecen(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    e = crear(tmp_path, doble_github)
    del e.doble.issues[3]
    asi = _sincroniza(e)
    assert [t["tarea"] for t in asi.next_tasks or []] == ["T-02"]


def test_un_issue_sin_marca_no_dice_que_desbloquea(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    e = crear(tmp_path, doble_github)
    e.doble.issues[e.issue]["body"] = "sin marca"
    asi = _sincroniza(e)
    assert asi.ok and _codigos(asi.warnings) == ["sin-marca"]
    assert asi.next_tasks is None


def test_sin_el_yaml_del_hito_se_avisa(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    e = crear(tmp_path, doble_github)
    e.doble.issues[e.issue]["body"] = e.doble.issues[e.issue]["body"].replace(
        "hito=0", "hito=7"
    )
    asi = _sincroniza(e)
    assert asi.ok and _codigos(asi.warnings) == ["sin-yaml"]
    assert asi.next_tasks is None


def test_si_el_listado_de_issues_falla_se_da_el_error_sin_tocar_los_pasos(
    escenario: Escenario,
) -> None:
    e = escenario
    e.doble.fail(500, method="GET", path=f"repos/{REPO}/issues", times=None)
    asi = _sincroniza(e)
    assert _codigos(asi.errors) == ["github"]
    assert _estados(asi)["etiqueta"] == "hecho"
    assert asi.next_tasks is None


def test_publica_ayuda_numera_como_spec_publicar(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    """Guarda de la ayuda: T-01 es el issue 1 y el PR es el 5."""
    e = crear(tmp_path, doble_github)
    assert (e.issue, e.pr) == (1, 5)
    assert publica(e.doble, e.raiz, "T-04", labels=["tipo:tarea"]) == 6


def test_una_etiqueta_con_otro_nombre_no_se_quita_ni_se_envia_el_delete(
    escenario: Escenario,
) -> None:
    """GitHub busca el nombre exacto: «En-Curso» no es «en-curso»."""
    e = escenario
    e.doble.issues[e.issue]["labels"] = [
        {**etiqueta, "name": "En-Curso"} if etiqueta["name"] == "en-curso" else etiqueta
        for etiqueta in e.doble.issues[e.issue]["labels"]
    ]
    asi = _sincroniza(e)
    assert _estados(asi)["etiqueta"] == "sin cambios"
    assert e.escrituras() == []


def test_el_error_de_traer_el_pr_sale_en_el_aviso(escenario: Escenario) -> None:
    e = escenario
    e.doble.pulls[e.pr]["head"]["sha"] = "a" * 40
    git(e.origen, "update-ref", "-d", f"refs/pull/{e.pr}/head")
    asi = _sincroniza(e)
    assert _codigos(asi.warnings) == ["rama-se-queda"]
    assert f"refs/pull/{e.pr}/head" in asi.warnings[0]["mensaje"]
