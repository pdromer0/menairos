"""El worktree temporal de las comprobaciones deliberadas (T-13, hito-0.md 3.6).

Git es el de verdad, en ``tmp_path``. Lo que se vigila es lo que dice el módulo:
un worktree comparte el ``.git`` del proyecto, y el ``git add`` de la clave falsa
no puede dejar nada en él.
"""

import os
from pathlib import Path

import pytest
from ayuda_entorno import foto_git, git, proyecto_con_commit
from doble_sistema import FakeSystem

from menairos.environment import worktree
from menairos.environment.worktree import Copy, CopyError, NoCommit, temporary_worktree

CLAVE = "clave = valor-inventado-para-el-test-0123456789\n"


def _objetos(raiz: Path) -> list[Path]:
    return sorted(p for p in (raiz / ".git" / "objects").rglob("*") if p.is_file())


def _agregar(sistema: FakeSystem, copia: Copy, texto: str = CLAVE) -> None:
    (copia.path / "provocado.txt").write_text(texto, encoding="utf-8")
    hecho = sistema.run(["git", "add", "provocado.txt"], copia.path, env=copia.env)
    assert hecho.code == 0, hecho.err


@pytest.fixture
def raiz(doble_sistema: FakeSystem) -> Path:
    return proyecto_con_commit(doble_sistema)


@pytest.fixture
def temporal(tmp_path: Path) -> Path:
    """Donde van las copias temporales: tiene que quedar vacía al terminar."""
    carpeta = tmp_path / "temporal"
    carpeta.mkdir()
    return carpeta


def test_la_copia_es_el_head_y_se_borra_al_salir(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    antes = foto_git(raiz)
    with temporary_worktree(raiz, doble_sistema, temporal) as copia:
        assert copia.path.parent.parent == temporal
        assert copia.path.name == "tree"
        assert (copia.path / "menairos.toml").is_file()
        assert (copia.path / "scripts" / "n3.sh").is_file()
        rama = git(doble_sistema, copia.path, "branch", "--show-current")
        assert rama.strip() == ""  # HEAD suelto: no ocupa ninguna rama
        assert "worktrees" in "".join(foto_git(raiz))  # mientras vive, se ve
    assert not copia.path.exists() and not copia.path.parent.exists()
    assert copia.leftovers == []
    assert foto_git(raiz) == antes


def test_el_git_add_de_la_clave_no_deja_nada_en_el_git_real(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    antes, objetos = foto_git(raiz), _objetos(raiz)
    with temporary_worktree(raiz, doble_sistema, temporal) as copia:
        _agregar(doble_sistema, copia)
        suyos = [
            p for p in Path(copia.env["GIT_OBJECT_DIRECTORY"]).rglob("*") if p.is_file()
        ]
        assert len(suyos) == 1  # el objeto de provocado.txt está aquí
        assert copia.path.joinpath("provocado.txt").is_file()
    assert _objetos(raiz) == objetos
    assert foto_git(raiz) == antes
    assert not (raiz / "provocado.txt").exists()


def test_sin_redirigir_los_objetos_el_git_add_ensucia_el_git_real(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    """Por qué existe la redirección: sin ella, la clave queda en el repo real."""
    objetos = _objetos(raiz)
    with temporary_worktree(raiz, doble_sistema, temporal) as copia:
        sin_redirigir = Copy(copia.path, {})
        _agregar(doble_sistema, sin_redirigir)
    assert len(_objetos(raiz)) == len(objetos) + 1


def test_si_algo_lanza_la_copia_se_borra(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    antes = foto_git(raiz)
    with pytest.raises(KeyboardInterrupt):
        with temporary_worktree(raiz, doble_sistema, temporal) as copia:
            _agregar(doble_sistema, copia)
            raise KeyboardInterrupt
    assert not any(temporal.iterdir())
    assert foto_git(raiz) == antes
    assert git(doble_sistema, raiz, "worktree", "list").count("\n") == 1


def test_dos_veces_seguidas_dejan_lo_mismo(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    antes = foto_git(raiz)
    for _ in range(2):
        with temporary_worktree(raiz, doble_sistema, temporal) as copia:
            _agregar(doble_sistema, copia)
    assert foto_git(raiz) == antes


def test_sin_ningun_commit_no_hay_nada_que_copiar(
    doble_sistema: FakeSystem, temporal: Path
) -> None:
    vacio = doble_sistema.home() / "proyectos" / "vacio"
    vacio.mkdir()
    git(doble_sistema, vacio, "init", "-q", "-b", "main")
    with pytest.raises(NoCommit):
        with temporary_worktree(vacio, doble_sistema, temporal):
            pass
    assert not any(temporal.iterdir())


def test_un_repo_que_toma_prestados_sus_objetos_tambien_se_copia(
    doble_sistema: FakeSystem, raiz: Path, tmp_path: Path, temporal: Path
) -> None:
    """Con ``clone --shared`` los objetos están en otro repo (``info/alternates``)."""
    clon = tmp_path / "clon"
    git(doble_sistema, tmp_path, "clone", "-q", "--shared", str(raiz), str(clon))
    assert (clon / ".git" / "objects" / "info" / "alternates").is_file()
    antes = foto_git(clon)
    with temporary_worktree(clon, doble_sistema, temporal) as copia:
        assert (copia.path / "menairos.toml").is_file()
        _agregar(doble_sistema, copia)
    assert foto_git(clon) == antes


def test_lo_que_no_se_pudo_limpiar_se_dice(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ejecutar = doble_sistema.run

    def rota(argv, *resto, **claves):  # type: ignore[no-untyped-def]
        if "remove" in argv:
            return worktree.Result(1, "", "no puedo")
        return ejecutar(argv, *resto, **claves)

    monkeypatch.setattr(doble_sistema, "run", rota)
    with temporary_worktree(raiz, doble_sistema, temporal) as copia:
        pass
    assert any("git worktree prune" in aviso for aviso in copia.leftovers)
    assert any("no puedo" in aviso for aviso in copia.leftovers)


def test_si_git_no_puede_crear_el_worktree_se_dice_y_no_queda_nada(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ejecutar = doble_sistema.run

    def rota(argv, *resto, **claves):  # type: ignore[no-untyped-def]
        if "add" in argv and "--detach" in argv:
            return worktree.Result(128, "", "fatal: no hay sitio")
        return ejecutar(argv, *resto, **claves)

    monkeypatch.setattr(doble_sistema, "run", rota)
    with pytest.raises(CopyError, match="no hay sitio"):
        with temporary_worktree(raiz, doble_sistema, temporal):
            pass
    assert not any(temporal.iterdir())


def test_los_cambios_sin_commit_se_ven_sin_tocar_el_indice(
    doble_sistema: FakeSystem, raiz: Path
) -> None:
    assert worktree.uncommitted(raiz, doble_sistema) == []
    (raiz / "suelto.txt").write_text("hola\n", encoding="utf-8")
    antes = foto_git(raiz)
    assert worktree.uncommitted(raiz, doble_sistema) == ["?? suelto.txt"]
    assert foto_git(raiz) == antes


def test_un_clon_de_un_clon_compartido_tambien_se_copia(
    doble_sistema: FakeSystem, raiz: Path, tmp_path: Path, temporal: Path
) -> None:
    """Los alternates se encadenan: git los sigue, y el worktree los ve."""
    primero, segundo = tmp_path / "primero", tmp_path / "segundo"
    git(doble_sistema, tmp_path, "clone", "-q", "--shared", str(raiz), str(primero))
    git(doble_sistema, tmp_path, "clone", "-q", "--shared", str(primero), str(segundo))
    antes = foto_git(segundo)
    with temporary_worktree(segundo, doble_sistema, temporal) as copia:
        assert (copia.path / "menairos.toml").is_file()
        _agregar(doble_sistema, copia)
    assert foto_git(segundo) == antes


def test_los_objetos_de_prestamo_se_separan_con_el_separador_de_la_plataforma(
    doble_sistema: FakeSystem, raiz: Path, tmp_path: Path, temporal: Path
) -> None:
    clon = tmp_path / "clon"
    git(doble_sistema, tmp_path, "clone", "-q", "--shared", str(raiz), str(clon))
    with temporary_worktree(clon, doble_sistema, temporal) as copia:
        prestados = copia.env["GIT_ALTERNATE_OBJECT_DIRECTORIES"].split(os.pathsep)
    assert len(prestados) == 2 and all(Path(p).is_absolute() for p in prestados)


def test_lo_que_no_se_pudo_borrar_viaja_con_el_error_de_la_copia(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ejecutar = doble_sistema.run

    def rota(argv, *resto, **claves):  # type: ignore[no-untyped-def]
        if "add" in argv and "--detach" in argv:
            return worktree.Result(128, "", "fatal: no hay sitio")
        return ejecutar(argv, *resto, **claves)

    def no_borra(carpeta: Path) -> None:
        raise OSError(13, "permiso denegado")

    monkeypatch.setattr(doble_sistema, "run", rota)
    monkeypatch.setattr(worktree.shutil, "rmtree", no_borra)
    with pytest.raises(CopyError) as error:
        with temporary_worktree(raiz, doble_sistema, temporal):
            pass
    assert any("no se pudo borrar" in resto for resto in error.value.leftovers)
