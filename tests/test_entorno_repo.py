"""Capa repo de menairos entorno (T-11, hito-0.md 3.4 y 3.7).

El git es el de verdad, dentro de tmp_path y sin la configuración de la
máquina; uv y pre-commit son del doble, que simula lo que escriben.
"""

import os
import shlex
from collections.abc import Sequence
from importlib.resources.abc import Traversable
from pathlib import Path

import pytest
from ayuda_entorno import estados, foto, menairos_toml, paso, proyecto
from ayuda_stacks import manifiesto_lenguaje, partes, plantilla
from doble_sistema import FakeSystem, preparado

from menairos import stacks
from menairos.environment import Report, read_config, run_environment
from menairos.environment.repo import FIRST_COMMIT, RERUN, lines_contained

PASOS = ("git", "plantillas", "uv sync", "pre-commit", "primer commit")


def _repo(
    sistema: FakeSystem,
    raiz: Path,
    *,
    check_only: bool = False,
    roots: Sequence[Traversable] = (stacks.PACKAGE_ROOT,),
) -> Report:
    return run_environment(
        raiz, "repo", check_only=check_only, system=sistema, roots=roots
    )


def _git(sistema: FakeSystem, raiz: Path, *argumentos: str) -> str:
    resultado = sistema.run(["git", *argumentos], raiz)
    assert resultado.code == 0, resultado.err
    return resultado.out


def _compuestos(raiz: Path) -> dict[str, stacks.StackFile]:
    return stacks.compose(read_config(raiz))


def _con_historia(sistema: FakeSystem, raiz: Path) -> None:
    _git(sistema, raiz, "init", "-q", "-b", "main")
    (raiz / "README.md").write_text("# Proyecto con historia\n", encoding="utf-8")
    _git(sistema, raiz, "add", "README.md")
    _git(sistema, raiz, "commit", "-q", "-m", "primero")


def _todos(informe: Report, estado: str) -> bool:
    return [p.name for p in informe.steps()] == list(PASOS) and all(
        p.state == estado for p in informe.steps()
    )


# ── Carpeta vacía ───────────────────────────────────────────────────────────


def test_una_carpeta_vacia_queda_hecha_y_la_segunda_vez_todo_ok(
    tmp_path: Path,
) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    primera = _repo(sistema, raiz)
    assert _todos(primera, "hecho"), estados(primera)
    assert primera.ok

    assert _git(sistema, raiz, "log", "--format=%s").splitlines() == [FIRST_COMMIT]
    assert _git(sistema, raiz, "symbolic-ref", "--short", "HEAD").strip() == "main"
    assert _git(sistema, raiz, "status", "--porcelain") == ""
    versionados = set(_git(sistema, raiz, "ls-files").splitlines())
    assert set(_compuestos(raiz)) | {"uv.lock", "menairos.toml"} == versionados
    for ruta, fichero in _compuestos(raiz).items():
        assert (raiz / ruta).read_bytes() == fichero.text.encode()
        assert bool(os.stat(raiz / ruta).st_mode & 0o111) is fichero.executable, ruta
    commit = paso(primera, "repo", "primer commit")
    assert commit.lists == {"fuera_de_las_plantillas": ["menairos.toml"]}

    hechas = len(sistema.acting_calls())
    antes = foto(raiz)
    segunda = _repo(sistema, raiz)
    assert _todos(segunda, "ok"), estados(segunda)
    assert len(sistema.acting_calls()) == hechas
    assert foto(raiz) == antes


def test_nunca_hay_push(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    _repo(sistema, proyecto(sistema))
    assert not any("push" in argv for argv, _ in sistema.calls)


def test_comprobar_en_una_carpeta_vacia_no_escribe_nada(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    antes = foto(raiz)
    resultados = [_repo(sistema, raiz, check_only=True) for _ in range(2)]
    for informe in resultados:
        git = paso(informe, "repo", "git")
        assert (git.state, git.order) == ("manual", RERUN)
        assert informe.layers[0].not_run == list(PASOS[1:])
        assert not informe.ok
    assert estados(resultados[0]) == estados(resultados[1])
    assert foto(raiz) == antes
    assert not (raiz / ".git").exists()
    assert sistema.acting_calls() == []


def test_comprobar_dos_veces_en_un_repo_completo(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _repo(sistema, raiz)
    hechas = len(sistema.acting_calls())
    antes = foto(raiz)
    for _ in range(2):
        informe = _repo(sistema, raiz, check_only=True)
        assert _todos(informe, "ok"), estados(informe)
    assert len(sistema.acting_calls()) == hechas
    assert foto(raiz) == antes


def test_comprobar_un_fichero_que_falta(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _repo(sistema, raiz)
    (raiz / "SECURITY.md").unlink()
    informe = _repo(sistema, raiz, check_only=True)
    plantillas = paso(informe, "repo", "plantillas")
    assert (plantillas.state, plantillas.order) == ("manual", RERUN)
    assert plantillas.lists == {"faltan": ["SECURITY.md"]}
    assert not (raiz / "SECURITY.md").exists()


# ── Comprobar: lo que el proyecto cambió después (#65) ──────────────────────


def test_comprobar_un_fichero_cambiado_por_el_proyecto_es_informacion(
    tmp_path: Path,
) -> None:
    """Las tareas cambian .gitignore y pyproject.toml: no es un conflicto (T-27)."""
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _repo(sistema, raiz)
    for ruta in (".gitignore", "pyproject.toml"):
        with (raiz / ruta).open("a", encoding="utf-8") as fichero:
            fichero.write("# lo cambió una tarea\n")
    antes = foto(raiz)
    informe = _repo(sistema, raiz, check_only=True)
    plantillas = paso(informe, "repo", "plantillas")
    assert plantillas.state == "ok"
    assert plantillas.lists == {
        "cambiados_por_el_proyecto": [".gitignore", "pyproject.toml"]
    }
    assert "2 cambiados por el proyecto" in plantillas.detail
    assert _todos(informe, "ok"), estados(informe)  # los pasos de después corren
    assert informe.ok
    assert foto(raiz) == antes


def test_comprobar_un_cambiado_y_uno_que_falta_es_manual_con_las_dos_listas(
    tmp_path: Path,
) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _repo(sistema, raiz)
    (raiz / "AGENTS.md").write_text("otro\n", encoding="utf-8")
    (raiz / "SECURITY.md").unlink()
    plantillas = paso(_repo(sistema, raiz, check_only=True), "repo", "plantillas")
    assert (plantillas.state, plantillas.order) == ("manual", RERUN)
    assert plantillas.lists == {
        "faltan": ["SECURITY.md"],
        "cambiados_por_el_proyecto": ["AGENTS.md"],
    }


def test_comprobar_un_sh_cambiado_sin_bit_sigue_siendo_un_conflicto(
    tmp_path: Path,
) -> None:
    """Escribir no le pondría el bit (es un conflicto): repetirla no lo arregla."""
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _repo(sistema, raiz)
    n1 = raiz / "scripts" / "n1.sh"
    n1.write_text("#!/usr/bin/env bash\necho otro\n", encoding="utf-8")
    n1.chmod(0o644)
    plantillas = paso(_repo(sistema, raiz, check_only=True), "repo", "plantillas")
    assert plantillas.state == "manual"
    assert plantillas.lists == {
        "conflictos": [
            "scripts/n1.sh: existe con otro contenido y sin el bit de ejecución "
            "(chmod +x scripts/n1.sh)"
        ]
    }


def test_comprobar_un_sh_cambiado_con_bit_es_informacion(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _repo(sistema, raiz)
    with (raiz / "scripts" / "n3.sh").open("a", encoding="utf-8") as fichero:
        fichero.write("# un paso más del proyecto\n")
    plantillas = paso(_repo(sistema, raiz, check_only=True), "repo", "plantillas")
    assert plantillas.state == "ok"
    assert plantillas.lists == {"cambiados_por_el_proyecto": ["scripts/n3.sh"]}


def test_comprobar_un_enlace_sigue_siendo_un_conflicto(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _repo(sistema, raiz)
    (raiz / "SECURITY.md").unlink()
    (raiz / "SECURITY.md").symlink_to(raiz / "AGENTS.md")
    plantillas = paso(_repo(sistema, raiz, check_only=True), "repo", "plantillas")
    assert plantillas.state == "manual"
    assert plantillas.lists == {
        "conflictos": ["SECURITY.md: «SECURITY.md» es un enlace simbólico"]
    }


# ── Ficheros sueltos y conflictos ───────────────────────────────────────────


def test_los_ficheros_sueltos_entran_en_el_commit_y_se_listan(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    (raiz / "docs").mkdir()
    (raiz / "docs" / "producto.md").write_text("# Producto\n", encoding="utf-8")
    informe = _repo(sistema, raiz)
    assert informe.ok, estados(informe)
    assert paso(informe, "repo", "primer commit").lists == {
        "fuera_de_las_plantillas": ["docs/producto.md", "menairos.toml"]
    }
    assert "docs/producto.md" in _git(sistema, raiz, "ls-files")


@pytest.mark.parametrize("ruta", ["AGENTS.md", "pyproject.toml", ".gitignore"])
def test_un_fichero_distinto_es_un_conflicto_y_no_se_toca(
    tmp_path: Path, ruta: str
) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    (raiz / ruta).write_text("lo de antes\n", encoding="utf-8")
    antes = foto(raiz)[ruta]
    informe = _repo(sistema, raiz)
    plantillas = paso(informe, "repo", "plantillas")
    assert plantillas.state == "manual"
    assert plantillas.lists["conflictos"] == [f"{ruta}: existe con otro contenido"]
    assert foto(raiz)[ruta] == antes
    assert informe.layers[0].not_run == ["uv sync", "pre-commit", "primer commit"]
    assert sistema.run(["git", "rev-parse", "-q", "--verify", "HEAD"], raiz).code != 0
    assert not (raiz / "uv.lock").exists()
    assert (raiz / "SECURITY.md").is_file()  # lo demás sí se escribe


# ── Un .gitignore que la plantilla ya contiene (#70) ────────────────────────

CONTENIDOS = {
    "spec-nuevo": b".cache/\n",
    "crlf-y-en-blanco": b".venv/\n\n.cache/\r\n",
    "vacio": b"",
}
NO_CONTENIDOS = {
    "sin-barra": b".cache\n",
    "comentario-propio": b"# mio\n.cache/\n",
    "espacio-delante": b" .cache/\n",
    "espacio-detras": b".cache/ \n",
}


@pytest.mark.parametrize("contenido", CONTENIDOS.values(), ids=CONTENIDOS.keys())
def test_un_gitignore_contenido_se_sustituye_sin_preguntar(
    tmp_path: Path, contenido: bytes
) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    (raiz / ".gitignore").write_bytes(contenido)
    informe = _repo(sistema, raiz)
    plantillas = paso(informe, "repo", "plantillas")
    assert plantillas.state == "hecho"
    assert plantillas.lists["sustituidos"] == [".gitignore"]
    assert "conflictos" not in plantillas.lists
    assert ".gitignore, sustituido por el de la plantilla" in plantillas.detail
    esperado = _compuestos(raiz)[".gitignore"].text
    assert (raiz / ".gitignore").read_text(encoding="utf-8") == esperado
    assert informe.ok, estados(informe)
    assert ".gitignore" in _git(sistema, raiz, "ls-files")
    assert not (raiz / ".gitignore.menairos").exists()  # el temporal no queda


def test_una_negacion_nunca_cuenta_como_contenida() -> None:
    """Con «!» el orden cambia lo que se ignora: siempre es conflicto."""
    assert lines_contained(b"a\n", "!a\na\n")
    assert not lines_contained(b"!a\n", "!a\na\n")
    assert not lines_contained(b"\xff\n", "a\n")


def test_el_aviso_de_un_repo_con_historia_dice_sustituido(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _con_historia(sistema, raiz)
    (raiz / ".gitignore").write_bytes(b".cache/\n")
    commit = paso(_repo(sistema, raiz), "repo", "primer commit")
    assert commit.warnings[0].startswith("ficheros escritos o sustituidos sin commit")
    assert ".gitignore" in commit.warnings[0]


@pytest.mark.parametrize("contenido", NO_CONTENIDOS.values(), ids=NO_CONTENIDOS.keys())
def test_un_gitignore_con_una_linea_propia_sigue_siendo_un_conflicto(
    tmp_path: Path, contenido: bytes
) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    (raiz / ".gitignore").write_bytes(contenido)
    plantillas = paso(_repo(sistema, raiz), "repo", "plantillas")
    assert plantillas.state == "manual"
    assert plantillas.lists["conflictos"] == [".gitignore: existe con otro contenido"]
    assert "sustituidos" not in plantillas.lists
    assert (raiz / ".gitignore").read_bytes() == contenido


def test_comprobar_un_gitignore_contenido_es_ok_y_no_lo_toca(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _repo(sistema, raiz)
    (raiz / ".gitignore").write_bytes(b".cache/\n")
    antes = foto(raiz)
    informe = _repo(sistema, raiz, check_only=True)
    plantillas = paso(informe, "repo", "plantillas")
    assert plantillas.state == "ok"
    assert plantillas.lists == {"sustituibles": [".gitignore"]}
    assert ".gitignore se sustituiría por el de la plantilla" in plantillas.detail
    assert foto(raiz) == antes


def test_un_gitignore_enlazado_sigue_siendo_un_conflicto(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    (raiz / "otro").write_bytes(b".cache/\n")
    (raiz / ".gitignore").symlink_to("otro")
    plantillas = paso(_repo(sistema, raiz), "repo", "plantillas")
    assert plantillas.lists["conflictos"] == [
        ".gitignore: «.gitignore» es un enlace simbólico"
    ]
    assert (raiz / "otro").read_bytes() == b".cache/\n"


def test_un_repo_con_historia_no_lleva_primer_commit(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _con_historia(sistema, raiz)
    informe = _repo(sistema, raiz)
    assert informe.ok, estados(informe)
    commit = paso(informe, "repo", "primer commit")
    assert commit.state == "ok"
    assert "SECURITY.md" in commit.warnings[0]
    assert "uv.lock" in commit.warnings[0]
    assert _git(sistema, raiz, "log", "--format=%s").splitlines() == ["primero"]
    assert estados(_repo(sistema, raiz))[("repo", "plantillas")] == "ok"


def test_un_repo_con_historia_y_conflictos_no_se_toca(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _con_historia(sistema, raiz)
    for ruta in (".pre-commit-config.yaml", ".github/workflows/ci.yml"):
        (raiz / ruta).parent.mkdir(parents=True, exist_ok=True)
        (raiz / ruta).write_text("repos: []\n", encoding="utf-8")
    antes = foto(raiz)
    informe = _repo(sistema, raiz)
    conflictos = paso(informe, "repo", "plantillas").lists["conflictos"]
    assert len(conflictos) == 2
    despues = foto(raiz)
    assert {r: despues[r] for r in antes} == antes
    assert _git(sistema, raiz, "rev-list", "--count", "HEAD").strip() == "1"


def test_un_sh_igual_sin_bit_de_ejecucion_se_arregla(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _repo(sistema, raiz)
    n1 = raiz / "scripts" / "n1.sh"
    n1.chmod(0o644)
    informe = _repo(sistema, raiz)
    plantillas = paso(informe, "repo", "plantillas")
    assert plantillas.state == "hecho"
    assert plantillas.lists == {"sin_bit_de_ejecucion": ["scripts/n1.sh"]}
    assert n1.stat().st_mode & 0o111


def test_comprobar_un_sh_sin_bit_no_lo_arregla(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _repo(sistema, raiz)
    n1 = raiz / "scripts" / "n1.sh"
    n1.chmod(0o644)
    assert estados(_repo(sistema, raiz, check_only=True))[("repo", "plantillas")] == (
        "manual"
    )
    assert not n1.stat().st_mode & 0o111


def test_un_enlace_que_sale_de_la_raiz_es_un_conflicto(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    (raiz / "scripts").symlink_to(fuera, target_is_directory=True)
    informe = _repo(sistema, raiz)
    conflictos = paso(informe, "repo", "plantillas").lists["conflictos"]
    assert "scripts/n1.sh: «scripts» es un enlace simbólico" in conflictos
    assert list(fuera.iterdir()) == []


def test_un_fichero_donde_va_una_carpeta_es_un_conflicto(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    (raiz / "scripts").write_text("no soy una carpeta\n", encoding="utf-8")
    conflictos = paso(_repo(sistema, raiz), "repo", "plantillas").lists["conflictos"]
    assert "scripts/n1.sh: «scripts» no es una carpeta" in conflictos


# ── git ─────────────────────────────────────────────────────────────────────


def test_la_raiz_dentro_de_otro_repo_es_un_error(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    exterior = sistema.home() / "proyectos" / "grande"
    exterior.mkdir()
    _git(sistema, exterior, "init", "-q", "-b", "main")
    raiz = exterior / "sub"
    raiz.mkdir()
    (raiz / "menairos.toml").write_text(menairos_toml(), encoding="utf-8")
    git = paso(_repo(sistema, raiz), "repo", "git")
    assert git.state == "error"
    assert "está dentro del repo" in git.detail
    assert sorted(p.name for p in raiz.iterdir()) == ["menairos.toml"]


def test_un_repo_que_git_no_reconoce_no_se_reinicia(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _git(sistema, raiz, "init", "-q", "-b", "main")
    sistema.answer(
        ["git", "rev-parse", "--show-toplevel"],
        code=128,
        err=f"fatal: detected dubious ownership in repository at '{raiz}'\n",
    )
    git = paso(_repo(sistema, raiz), "repo", "git")
    assert git.state == "error"
    assert "dubious ownership" in git.detail
    inits = [argv for argv in sistema.acting_calls() if argv[:2] == ("git", "init")]
    assert len(inits) == 1  # el del propio test


def test_un_fichero_que_no_se_puede_leer_es_un_conflicto(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    agentes = raiz / "AGENTS.md"
    agentes.write_text("mío\n", encoding="utf-8")
    agentes.chmod(0)
    try:
        if os.access(agentes, os.R_OK):
            pytest.skip("con root, los permisos no impiden leer")
        conflictos = paso(_repo(sistema, raiz), "repo", "plantillas").lists[
            "conflictos"
        ]
    finally:
        agentes.chmod(0o644)
    assert "AGENTS.md: no se puede leer: Permission denied" in conflictos


def test_un_repo_sin_commits_en_master_pasa_a_main(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _git(sistema, raiz, "init", "-q")  # defaultBranch = master en la config del doble
    assert _git(sistema, raiz, "symbolic-ref", "--short", "HEAD").strip() == "master"
    assert estados(_repo(sistema, raiz, check_only=True))[("repo", "git")] == "manual"
    informe = _repo(sistema, raiz)
    assert paso(informe, "repo", "git").state == "hecho"
    assert informe.ok
    assert _git(sistema, raiz, "symbolic-ref", "--short", "HEAD").strip() == "main"


def test_git_sin_identidad_es_manual(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    sistema.git_config.write_text("[user]\n\tuseConfigOnly = true\n", encoding="utf-8")
    raiz = proyecto(sistema)
    commit = paso(_repo(sistema, raiz), "repo", "primer commit")
    assert commit.state == "manual"
    assert commit.order is not None and "user.email" in commit.order
    assert sistema.run(["git", "rev-parse", "-q", "--verify", "HEAD"], raiz).code != 0


def test_sin_git_es_un_error(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    sistema.remove("git")
    raiz = proyecto(sistema)
    assert paso(_repo(sistema, raiz), "repo", "git").state == "error"
    assert sorted(p.name for p in raiz.iterdir()) == ["menairos.toml"]


# ── uv sync ─────────────────────────────────────────────────────────────────


def test_con_uv_lock_se_sincroniza_con_locked(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    (raiz / "uv.lock").write_text("version = 1\n# el de antes\n", encoding="utf-8")
    antes = (raiz / "uv.lock").read_bytes()
    informe = _repo(sistema, raiz)
    assert informe.ok, estados(informe)
    llamadas = [argv for argv, _ in sistema.calls]
    assert ("uv", "sync", "--locked") in llamadas
    assert ("uv", "sync") not in llamadas
    assert (raiz / "uv.lock").read_bytes() == antes


def test_un_uv_lock_desfasado_es_manual(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    sistema.answer(["uv", "lock", "--check"], code=1)
    raiz = proyecto(sistema)
    (raiz / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    uv = paso(_repo(sistema, raiz), "repo", "uv sync")
    assert (uv.state, uv.order) == ("manual", "uv lock")
    assert not any(
        argv[:2] == ("uv", "sync") and "--check" not in argv
        for argv, _ in sistema.calls
    )


def test_un_uv_sync_que_falla_es_un_error(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    sistema.answer(["uv", "sync"], code=2, err="error: sin red\n")
    informe = _repo(sistema, proyecto(sistema))
    uv = paso(informe, "repo", "uv sync")
    assert uv.state == "error"
    assert "sin red" in uv.detail
    assert informe.layers[0].not_run == ["pre-commit", "primer commit"]


# ── pre-commit ──────────────────────────────────────────────────────────────


def test_core_hooks_path_es_manual(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _git(sistema, raiz, "init", "-q", "-b", "main")
    _git(sistema, raiz, "config", "core.hooksPath", "otros-hooks")
    pre = paso(_repo(sistema, raiz), "repo", "pre-commit")
    orden = "git config --file .git/config --unset-all core.hooksPath"
    assert (pre.state, pre.order) == ("manual", orden)
    _git(sistema, raiz, *shlex.split(orden)[1:])
    assert paso(_repo(sistema, raiz), "repo", "pre-commit").state == "hecho"


def test_core_hooks_path_global_pide_quitarlo_de_la_global(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    with sistema.git_config.open("a", encoding="utf-8") as config:
        config.write("[core]\n\thooksPath = /otros/hooks\n")
    raiz = proyecto(sistema)
    pre = paso(_repo(sistema, raiz), "repo", "pre-commit")
    orden = f"git config --file {sistema.git_config} --unset-all core.hooksPath"
    assert (pre.state, pre.order) == ("manual", orden)
    assert "configuración global" in pre.detail
    _git(sistema, raiz, *shlex.split(orden)[1:])
    assert paso(_repo(sistema, raiz), "repo", "pre-commit").state == "hecho"


def test_un_hook_ajeno_es_manual_y_no_se_toca(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _git(sistema, raiz, "init", "-q", "-b", "main")
    hook = raiz / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\necho mío\n", encoding="utf-8")
    pre = paso(_repo(sistema, raiz), "repo", "pre-commit")
    assert pre.state == "manual"
    assert hook.read_text(encoding="utf-8") == "#!/bin/sh\necho mío\n"
    assert ("uv", "run", "--frozen", "pre-commit", "install") not in [
        argv for argv, _ in sistema.calls
    ]


def test_un_hook_que_falla_en_el_primer_commit_se_completa_despues(
    tmp_path: Path,
) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _repo(sistema, raiz, check_only=True)
    _git(sistema, raiz, "init", "-q", "-b", "main")
    hook = raiz / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(
        "#!/bin/sh\n# File generated by pre-commit: https://pre-commit.com\n"
        "echo 'leaks found' >&2\nexit 1\n",
        encoding="utf-8",
    )
    hook.chmod(0o755)
    primera = _repo(sistema, raiz)
    commit = paso(primera, "repo", "primer commit")
    assert commit.state == "error"
    assert "leaks found" in commit.detail

    hook.write_text(hook.read_text(encoding="utf-8").replace("exit 1", "exit 0"))
    segunda = _repo(sistema, raiz)
    assert paso(segunda, "repo", "primer commit").state == "hecho"
    assert segunda.ok


# ── Composición ─────────────────────────────────────────────────────────────


def test_una_plantilla_que_no_existe_es_un_error(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema, plantillas=("base", "no-existe"))
    plantillas = paso(_repo(sistema, raiz), "repo", "plantillas")
    assert plantillas.state == "error"
    assert "la plantilla «no-existe» no existe" in plantillas.detail
    assert sorted(p.name for p in raiz.iterdir()) == [".git", "menairos.toml"]


@pytest.mark.parametrize(
    ("ficheros", "mensaje"),
    [
        (
            {"SECURITY.md.plantilla": "otra\n"},
            "«SECURITY.md» lo traen «base» y «x», y no es fusionable",
        ),
        ({"x/a.txt.plantilla": "{{proyecto.nombr}}\n"}, "la clave «proyecto.nombr»"),
        ({"x/b.txt.plantilla": "{{ proyecto.nombre }}\n"}, "x/x/b.txt"),
    ],
    ids=["no-fusionable", "clave-que-no-existe", "hueco-mal-escrito"],
)
def test_una_composicion_que_falla_no_escribe_nada(
    tmp_path: Path, ficheros: dict[str, str], mensaje: str
) -> None:
    sistema = preparado(tmp_path)
    raices = tmp_path / "plantillas"
    plantilla(raices, "x", manifiesto_lenguaje("x"), partes("x") | ficheros)
    raiz = proyecto(sistema, plantillas=("base", "x"))
    informe = _repo(sistema, raiz, roots=(stacks.PACKAGE_ROOT, raices))
    plantillas = paso(informe, "repo", "plantillas")
    assert plantillas.state == "error"
    assert mensaje in plantillas.detail
    assert sorted(p.name for p in raiz.iterdir()) == [".git", "menairos.toml"]


def test_una_plantilla_sin_preparacion_va_directa_al_commit(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raices = tmp_path / "plantillas"
    plantilla(raices, "x", manifiesto_lenguaje("x"), partes("x"))
    raiz = proyecto(sistema, plantillas=("base", "x"))
    informe = _repo(sistema, raiz, roots=(stacks.PACKAGE_ROOT, raices))
    assert [p.name for p in informe.steps()] == ["git", "plantillas", "primer commit"]
    assert informe.ok, estados(informe)


# ── Ejemplos y bloqueo de typescript-node (#175) ────────────────────────────

TS = ("base", "typescript-node")
EJEMPLOS = [
    "web/.env.example",
    "web/e2e/humo.spec.ts",
    "web/index.html",
    "web/src/main.ts",
    "web/src/saludo.test.ts",
    "web/src/saludo.ts",
]
NPM_BLOQUEO = "npm install --package-lock-only --ignore-scripts"
PROPIO = '{\n  "name": "propio",\n  "private": true\n}\n'
AVISO = "package-lock.json no se escribe: package.json es del proyecto"


def _ts_creado(sistema: FakeSystem) -> Path:
    """Un proyecto typescript-node recién creado: plantillas y primer commit."""
    raiz = proyecto(sistema, plantillas=TS)
    assert _repo(sistema, raiz).ok
    return raiz


def _commit(sistema: FakeSystem, raiz: Path) -> None:
    _git(sistema, raiz, "add", "-A")
    _git(sistema, raiz, "commit", "-q", "-m", "cambio del proyecto")


def test_una_carpeta_vacia_con_typescript_lleva_ejemplos_y_bloqueo(
    tmp_path: Path,
) -> None:
    """Al crear se escriben todos; después los ejemplos ya no cuentan.

    Los recuentos salen de la composición: cambian cada vez que cambia una plantilla.
    """
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema, plantillas=TS)
    compuestos = _compuestos(raiz)
    total = len(compuestos)
    sin_ejemplos = total - sum(1 for f in compuestos.values() if f.example_of)
    primera = paso(_repo(sistema, raiz), "repo", "plantillas")
    assert primera.state == "hecho"
    assert f"de {total} ficheros, {total} escritos" in primera.detail
    for ruta in [*EJEMPLOS, "package-lock.json", "package.json"]:
        assert (raiz / ruta).read_bytes() == compuestos[ruta].text.encode(), ruta
    segunda = paso(_repo(sistema, raiz), "repo", "plantillas")
    assert (segunda.state, segunda.detail) == (
        "ok",
        f"los {sin_ejemplos} ficheros están y son iguales",
    )


def test_los_ejemplos_borrados_no_vuelven_y_comprobar_queda_en_verde(
    tmp_path: Path,
) -> None:
    """Un proyecto creado antes del arreglo es igual: su HEAD ya tiene la plantilla."""
    sistema = preparado(tmp_path)
    raiz = _ts_creado(sistema)
    for ruta in EJEMPLOS:
        (raiz / ruta).unlink()
    (raiz / "web" / "src" / "app.ts").write_text("export const a = 1;\n", "utf-8")
    _commit(sistema, raiz)
    comprobar = _repo(sistema, raiz, check_only=True)
    assert comprobar.ok, estados(comprobar)
    assert paso(comprobar, "repo", "plantillas").lists == {}
    informe = _repo(sistema, raiz)
    assert _todos_ok_con_preparacion_web(informe)
    # typescript-node recomienda plugins de terceros (T-13): solo avisos.
    terceros = paso(informe, "repo", "plugins de terceros")
    assert (terceros.state, terceros.detail) == ("ok", "sin plugins de terceros")
    assert [a.split(";")[0] for a in terceros.warnings] == [
        "la plantilla typescript-node recomienda el plugin frontend-design",
        "la plantilla typescript-node recomienda el plugin webapp-testing",
    ]
    assert not any((raiz / ruta).exists() for ruta in EJEMPLOS)


def test_un_ejemplo_cambiado_tras_crear_no_se_mira(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = _ts_creado(sistema)
    (raiz / "web" / "index.html").write_text("<p>propio</p>\n", encoding="utf-8")
    for check_only in (True, False):
        plantillas = paso(
            _repo(sistema, raiz, check_only=check_only), "repo", "plantillas"
        )
        assert (plantillas.state, plantillas.lists) == ("ok", {})
    assert (raiz / "web" / "index.html").read_text("utf-8") == "<p>propio</p>\n"


def test_anadir_typescript_a_un_repo_con_historia_escribe_los_ejemplos(
    tmp_path: Path,
) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema, plantillas=TS)
    _con_historia(sistema, raiz)
    plantillas = paso(_repo(sistema, raiz), "repo", "plantillas")
    assert plantillas.state == "hecho"
    assert set(EJEMPLOS) <= set(plantillas.lists["escritos"])


def test_sin_commit_de_la_plantilla_un_ejemplo_borrado_vuelve(tmp_path: Path) -> None:
    """Cuenta HEAD, no el árbol: hasta el commit, el proyecto se está creando."""
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema, plantillas=TS)
    _con_historia(sistema, raiz)
    _repo(sistema, raiz)
    (raiz / "web" / "index.html").unlink()
    comprobar = paso(_repo(sistema, raiz, check_only=True), "repo", "plantillas")
    assert (comprobar.state, comprobar.lists) == (
        "manual",
        {"faltan": ["web/index.html"]},
    )
    escribir = paso(_repo(sistema, raiz), "repo", "plantillas")
    assert escribir.lists == {"escritos": ["web/index.html"]}
    assert (raiz / "web" / "index.html").is_file()


def test_un_ejemplo_distinto_al_crear_es_informacion_y_no_se_toca(
    tmp_path: Path,
) -> None:
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema, plantillas=TS)
    main = raiz / "web" / "src" / "main.ts"
    main.parent.mkdir(parents=True)
    main.write_text("export const propio = 1;\n", encoding="utf-8")
    informe = _repo(sistema, raiz)
    assert informe.ok, estados(informe)
    plantillas = paso(informe, "repo", "plantillas")
    assert plantillas.state == "hecho"
    assert plantillas.lists["cambiados_por_el_proyecto"] == ["web/src/main.ts"]
    assert "conflictos" not in plantillas.lists
    assert main.read_text("utf-8") == "export const propio = 1;\n"
    assert "web/src/main.ts" in _git(sistema, raiz, "ls-files")


def test_un_package_json_propio_sin_bloqueo_no_recibe_el_de_la_plantilla(
    tmp_path: Path,
) -> None:
    sistema = preparado(tmp_path)
    raiz = _ts_creado(sistema)
    (raiz / "package.json").write_text(PROPIO, encoding="utf-8")
    (raiz / "package-lock.json").unlink()
    _commit(sistema, raiz)
    comprobar = paso(_repo(sistema, raiz, check_only=True), "repo", "plantillas")
    assert (comprobar.state, comprobar.order) == ("manual", NPM_BLOQUEO)
    assert comprobar.lists == {
        "cambiados_por_el_proyecto": ["package.json"],
        "bloqueo_sin_escribir": ["package-lock.json: package.json es del proyecto"],
    }
    assert comprobar.detail.startswith(AVISO)
    escribir = paso(_repo(sistema, raiz), "repo", "plantillas")
    assert escribir.state == "manual"
    assert (
        escribir.lists["bloqueo_sin_escribir"]
        == comprobar.lists["bloqueo_sin_escribir"]
    )
    assert not (raiz / "package-lock.json").exists()


def test_un_repo_nuevo_con_su_package_json_no_recibe_el_bloqueo(tmp_path: Path) -> None:
    """El caso del issue: el bloqueo de la plantilla no casaría y npm ci fallaría."""
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema, plantillas=TS)
    (raiz / "package.json").write_text(PROPIO, encoding="utf-8")
    informe = _repo(sistema, raiz)
    plantillas = paso(informe, "repo", "plantillas")
    assert (plantillas.state, plantillas.order) == ("manual", NPM_BLOQUEO)
    assert "/preparar-entorno los resuelve contigo" in plantillas.detail
    assert AVISO in plantillas.detail
    assert plantillas.lists["conflictos"] == ["package.json: existe con otro contenido"]
    assert plantillas.lists["bloqueo_sin_escribir"] == [
        "package-lock.json: package.json es del proyecto"
    ]
    assert not (raiz / "package-lock.json").exists()
    assert (raiz / "package.json").read_text("utf-8") == PROPIO


def test_comprobar_con_ficheros_que_faltan_tambien_avisa_del_bloqueo(
    tmp_path: Path,
) -> None:
    """La orden es repetir entorno repo; el detalle ya dice qué pasa con el bloqueo."""
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema, plantillas=TS)
    _con_historia(sistema, raiz)
    (raiz / "package.json").write_text(PROPIO, encoding="utf-8")
    comprobar = paso(_repo(sistema, raiz, check_only=True), "repo", "plantillas")
    assert (comprobar.state, comprobar.order) == ("manual", RERUN)
    assert AVISO in comprobar.detail
    assert comprobar.lists["bloqueo_sin_escribir"] == [
        "package-lock.json: package.json es del proyecto"
    ]
    assert "package-lock.json" not in comprobar.lists["faltan"]


def test_un_package_json_y_un_bloqueo_propios_no_se_comparan(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = _ts_creado(sistema)
    (raiz / "package.json").write_text(PROPIO, encoding="utf-8")
    (raiz / "package-lock.json").write_text('{"name": "propio"}\n', encoding="utf-8")
    _commit(sistema, raiz)
    informe = _repo(sistema, raiz, check_only=True)
    plantillas = paso(informe, "repo", "plantillas")
    assert plantillas.state == "ok"
    assert plantillas.lists == {"cambiados_por_el_proyecto": ["package.json"]}
    # Desde T-19 se instala desde el bloqueo, y este no es uno de npm (sin
    # lockfileVersion): lo para el paso npm ci, no el de las plantillas.
    npm = paso(informe, "repo", "npm ci")
    assert npm.state == "error"
    assert "lockfileVersion" in npm.detail


def test_el_bloqueo_que_falta_junto_al_package_json_de_la_plantilla_se_escribe(
    tmp_path: Path,
) -> None:
    sistema = preparado(tmp_path)
    raiz = _ts_creado(sistema)
    (raiz / "package-lock.json").unlink()
    plantillas = paso(_repo(sistema, raiz), "repo", "plantillas")
    assert (plantillas.state, plantillas.lists) == (
        "hecho",
        {"escritos": ["package-lock.json"]},
    )


def test_un_proyecto_solo_python_sigue_reclamando_sus_ficheros(tmp_path: Path) -> None:
    """python-uv no tiene ejemplos: borrar el test de humo sigue siendo que falta."""
    sistema = preparado(tmp_path)
    raiz = proyecto(sistema)
    _repo(sistema, raiz)
    (raiz / "tests" / "test_humo.py").unlink()
    _commit(sistema, raiz)
    comprobar = paso(_repo(sistema, raiz, check_only=True), "repo", "plantillas")
    assert (comprobar.state, comprobar.lists) == (
        "manual",
        {"faltan": ["tests/test_humo.py"]},
    )
    escribir = paso(_repo(sistema, raiz), "repo", "plantillas")
    assert (escribir.state, escribir.lists) == (
        "hecho",
        {"escritos": ["tests/test_humo.py"]},
    )
    assert "de 23 ficheros, 1 escritos" in escribir.detail


def _todos_ok_con_preparacion_web(informe: Report) -> bool:
    """Desde T-19, typescript-node instala dependencias, navegador y pre-commit."""
    return [(p.name, p.state) for p in informe.steps()] == [
        ("git", "ok"),
        ("plantillas", "ok"),
        ("npm ci", "ok"),
        ("navegadores", "ok"),
        ("pre-commit", "ok"),
        ("primer commit", "ok"),
        ("plugins de terceros", "ok"),
    ]
