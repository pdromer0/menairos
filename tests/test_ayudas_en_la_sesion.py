"""Las ayudas de los tests, en el entorno de la sesión automática (#160).

La sesión de Actions se distingue de una máquina normal en dos cosas que los tests
notan: ``claude-code-action`` pone ``safe.bareRepository=explicit`` en la
configuración global de git, y el *sandbox* no deja llegar a
``files.pythonhosted.org``.
"""

import shutil
from pathlib import Path

import pytest
from ayuda_publicar import RAMA, Escenario, crea
from doble_github import FakeGitHub


@pytest.fixture
def escenario(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, doble_github: FakeGitHub
) -> Escenario:
    """El de ``menairos publicar``, con la configuración global de la sesión."""
    configuracion = tmp_path / "gitconfig"
    configuracion.write_text("[safe]\n\tbareRepository = explicit\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(configuracion))
    return crea(tmp_path / "escenario", monkeypatch, doble_github)


# ── La punta de una rama en el origin ───────────────────────────────────────


def test_la_punta_de_una_rama_subida(escenario: Escenario) -> None:
    sha = escenario.commit(escenario.main, "a.txt")
    escenario.sube(RAMA, sha)
    assert escenario.punta() == sha


def test_la_punta_de_una_rama_que_no_existe(escenario: Escenario) -> None:
    assert escenario.punta() is None


def test_un_error_de_git_no_parece_una_rama_que_no_existe(
    escenario: Escenario,
) -> None:
    shutil.rmtree(escenario.origen)
    with pytest.raises(AssertionError, match="not a git repository"):
        escenario.punta()
