"""Tests del diff propio y de la última revisión de un PR (T-08, hito-1.md 2.3).

El diff propio, con git de verdad en un repositorio de juguete; la última
revisión, con el doble de GitHub. Datos sintéticos.
"""

from pathlib import Path

import pytest
from ayuda_stacks import git
from doble_github import APP_BOT, APP_ID, IMPOSTOR_BOT, FakeGitHub

from menairos import app_comments as ac
from menairos import pr_diff
from menairos.github import GitHub
from menairos.pr_diff import DiffError, Review

DOCE = "".join(f"{n}\n" for n in range(1, 13))


class Repo:
    """Un repositorio con ``main`` y la rama ``feat`` del PR."""

    def __init__(self, raiz: Path) -> None:
        self.raiz = raiz
        raiz.mkdir(parents=True)
        git(raiz, "init", "-q", "-b", "main", str(raiz))
        self.escribe("a.txt", DOCE)
        self.escribe("b.txt", "b\n")
        self.main = self.commit("chore: inicio")

    def escribe(self, nombre: str, texto: str | bytes) -> None:
        ruta = self.raiz / nombre
        if isinstance(texto, bytes):
            ruta.write_bytes(texto)
        else:
            ruta.write_text(texto, encoding="utf-8")

    def lee(self, nombre: str) -> str:
        return (self.raiz / nombre).read_text(encoding="utf-8")

    def commit(self, mensaje: str) -> str:
        git(self.raiz, "add", "-A")
        git(self.raiz, "commit", "-q", "-m", mensaje)
        return git(self.raiz, "rev-parse", "HEAD").strip()

    def en(self, rama: str) -> None:
        git(self.raiz, "switch", "-q", rama)

    def rama(self, nombre: str, desde: str) -> None:
        git(self.raiz, "switch", "-q", "-c", nombre, desde)

    def trae_main(self) -> str:
        """``main`` en ``feat`` con un merge (lo que hace «Update branch»)."""
        self.en("feat")
        git(self.raiz, "merge", "-q", "--no-edit", "main")
        return git(self.raiz, "rev-parse", "HEAD").strip()

    def en_main(self, nombre: str, texto: str) -> str:
        self.en("main")
        self.escribe(nombre, texto)
        self.main = self.commit(f"chore: {nombre} en main")
        return self.main


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path / "repo")


def _pr(repo: Repo) -> str:
    """La rama ``feat``: una línea nueva tras la 3 de ``a.txt``; su cabeza."""
    repo.rama("feat", repo.main)
    repo.escribe("a.txt", DOCE.replace("3\n", "3\nnueva\n"))
    return repo.commit("feat: nueva")


def _huella(repo: Repo, cabeza: str) -> str:
    return pr_diff.own_fingerprint(repo.raiz, repo.main, cabeza)


# ── El diff propio ──────────────────────────────────────────────────────────


def test_traer_main_que_toca_otro_fichero_no_cambia_el_diff_propio(
    repo: Repo,
) -> None:
    h0 = _pr(repo)
    antes = _huella(repo, h0)
    repo.en_main("b.txt", "b2\n")
    h1 = repo.trae_main()
    assert _huella(repo, h1) == antes
    assert pr_diff.same_own_diff(repo.raiz, repo.main, h0, h1)


def test_traer_main_que_toca_el_mismo_fichero_lejos_no_lo_cambia(repo: Repo) -> None:
    """Las líneas ``index`` cambian (otro blob) y se quitan."""
    h0 = _pr(repo)
    repo.en_main("a.txt", DOCE.replace("12\n", "doce\n"))
    h2 = repo.trae_main()
    assert "doce" in repo.lee("a.txt")
    assert pr_diff.same_own_diff(repo.raiz, repo.main, h0, h2)


def test_main_que_mueve_el_trozo_obliga_a_revisar_de_nuevo(repo: Repo) -> None:
    """Los números de línea de ``@@`` se quedan (decisión de Pedro, P2)."""
    h0 = _pr(repo)
    repo.en_main("a.txt", "cero\n" + DOCE)
    h3 = repo.trae_main()
    assert not pr_diff.same_own_diff(repo.raiz, repo.main, h0, h3)


def test_un_cambio_propio_de_un_espacio_cambia_el_diff_propio(repo: Repo) -> None:
    h0 = _pr(repo)
    repo.escribe("a.txt", repo.lee("a.txt").replace("nueva\n", "nueva \n"))
    h4 = repo.commit("fix: espacio")
    assert not pr_diff.same_own_diff(repo.raiz, repo.main, h0, h4)


def test_un_binario_que_cambia_cambia_el_diff_propio(repo: Repo) -> None:
    h0 = _pr(repo)
    repo.escribe("dato.bin", b"\x00\x01")
    h5 = repo.commit("feat: binario")
    repo.escribe("dato.bin", b"\x00\x02")
    h6 = repo.commit("feat: otro binario")
    assert _huella(repo, h5) != _huella(repo, h6)
    assert not pr_diff.same_own_diff(repo.raiz, repo.main, h5, h6)
    assert _huella(repo, h0) != _huella(repo, h5)


def test_un_cambio_de_modo_cambia_el_diff_propio(repo: Repo) -> None:
    h0 = _pr(repo)
    git(repo.raiz, "update-index", "--chmod=+x", "a.txt")
    git(repo.raiz, "commit", "-q", "-m", "chore: ejecutable")
    h1 = git(repo.raiz, "rev-parse", "HEAD").strip()
    assert not pr_diff.same_own_diff(repo.raiz, repo.main, h0, h1)


def test_el_diff_propio_no_depende_de_cuanto_avanzo_main(repo: Repo) -> None:
    """Contra la base común, no contra la punta de ``main`` (dos puntos)."""
    h0 = _pr(repo)
    antes = _huella(repo, h0)
    repo.en_main("b.txt", "b2\n")
    assert _huella(repo, h0) == antes


def test_un_push_forzado_con_el_mismo_parche_se_revisa_de_nuevo(repo: Repo) -> None:
    h0 = _pr(repo)
    repo.en_main("b.txt", "b2\n")
    repo.rama("otra", repo.main)
    git(repo.raiz, "cherry-pick", h0)
    rebasada = git(repo.raiz, "rev-parse", "HEAD").strip()
    assert _huella(repo, rebasada) == _huella(repo, h0)
    assert not pr_diff.same_own_diff(repo.raiz, repo.main, h0, rebasada)


def test_la_misma_cabeza_tiene_el_mismo_diff_propio(repo: Repo) -> None:
    h0 = _pr(repo)
    assert pr_diff.same_own_diff(repo.raiz, repo.main, h0, h0)


def test_ni_diff_externo_ni_textconv_del_repositorio_se_ejecutan(
    repo: Repo, tmp_path: Path
) -> None:
    """Lo que configure el repositorio no ejecuta nada ni cambia el parche."""
    h0 = _pr(repo)
    antes = _huella(repo, h0)
    marca = tmp_path / "ejecutado"
    orden = f"touch {marca}"
    git(repo.raiz, "config", "diff.external", orden)
    git(repo.raiz, "config", "diff.trampa.textconv", orden)
    git(repo.raiz, "config", "diff.noprefix", "true")
    git(repo.raiz, "config", "diff.algorithm", "patience")
    (repo.raiz / ".git" / "info" / "attributes").write_text(
        "*.txt diff=trampa\n", encoding="utf-8"
    )
    assert _huella(repo, h0) == antes
    assert not marca.exists()


@pytest.mark.parametrize("sha", ["0" * 40, "1234567", "Z" * 40])
def test_un_commit_que_falta_o_mal_escrito_es_un_error(repo: Repo, sha: str) -> None:
    h0 = _pr(repo)
    with pytest.raises(DiffError):
        pr_diff.own_fingerprint(repo.raiz, repo.main, sha)
    with pytest.raises(DiffError):
        pr_diff.same_own_diff(repo.raiz, repo.main, sha, h0)


def test_has_commit(repo: Repo) -> None:
    h0 = _pr(repo)
    assert pr_diff.has_commit(repo.raiz, h0)
    assert not pr_diff.has_commit(repo.raiz, "f" * 40)


# ── La última revisión ──────────────────────────────────────────────────────

REPO = "ejemplo/ejemplo"
SHA_A, SHA_B, SHA_C = "a" * 40, "b" * 40, "c" * 40


def _comentario(sha: str, ejecucion: int, intento: int = 1) -> str:
    marca = ac.Mark("revision", 1, "T-05", "revisar", intento, ejecucion, "0" * 16)
    revision = {
        "veredicto": "aprobado",
        "informe": "Bien.",
        "decisiones": [],
        "sha": sha,
    }
    return ac.review_comment(marca, revision, closing=False)


def _check(doble: FakeGitHub, sha: str, app_id: int = APP_ID) -> None:
    doble.add_check("revision", "success", sha=sha, app={"id": app_id})


@pytest.fixture
def pr(doble_github: FakeGitHub) -> int:
    return doble_github.add_pull("feat/x", author=APP_BOT)["number"]


def _ultima(doble: FakeGitHub, numero: int) -> Review | None:
    return pr_diff.last_review(GitHub(doble, read_only=True), REPO, numero)


def test_la_ultima_revision_es_la_mas_reciente_con_su_check(
    doble_github: FakeGitHub, pr: int
) -> None:
    doble_github.add_comment(pr, _comentario(SHA_B, 20), author=APP_BOT)
    doble_github.add_comment(pr, _comentario(SHA_A, 10), author=APP_BOT)
    _check(doble_github, SHA_A)
    _check(doble_github, SHA_B)
    assert _ultima(doble_github, pr) == Review(SHA_B, 20, 1)


def test_el_intento_desempata_la_misma_ejecucion(
    doble_github: FakeGitHub, pr: int
) -> None:
    doble_github.add_comment(pr, _comentario(SHA_B, 10, 1), author=APP_BOT)
    doble_github.add_comment(pr, _comentario(SHA_A, 10, 2), author=APP_BOT)
    _check(doble_github, SHA_A)
    _check(doble_github, SHA_B)
    assert _ultima(doble_github, pr) == Review(SHA_A, 10, 2)


def test_sin_check_de_la_app_vale_la_anterior(
    doble_github: FakeGitHub, pr: int
) -> None:
    doble_github.add_comment(pr, _comentario(SHA_A, 10), author=APP_BOT)
    doble_github.add_comment(pr, _comentario(SHA_B, 20), author=APP_BOT)
    doble_github.add_comment(pr, _comentario(SHA_C, 30), author=APP_BOT)
    _check(doble_github, SHA_A)
    _check(doble_github, SHA_B, app_id=1234567)  # otra App
    assert _ultima(doble_github, pr) == Review(SHA_A, 10, 1)


@pytest.mark.parametrize("autor", ["dueño", "impostor"])
def test_un_comentario_que_no_es_de_la_app_no_cuenta(
    doble_github: FakeGitHub, pr: int, autor: str
) -> None:
    quien = IMPOSTOR_BOT if autor == "impostor" else None
    if quien is None:
        doble_github.add_comment(pr, _comentario(SHA_A, 10))
    else:
        doble_github.add_comment(pr, _comentario(SHA_A, 10), author=quien)
    _check(doble_github, SHA_A)
    assert _ultima(doble_github, pr) is None


def test_la_cabeza_dentro_de_un_bloque_de_codigo_no_cuenta(
    doble_github: FakeGitHub, pr: int
) -> None:
    marca = ac.Mark("revision", 1, "T-05", "revisar", 1, 10, "0" * 16)
    cuerpo = f"{marca.text}\n```text\nCabeza revisada: `{SHA_A}`.\n```\n"
    doble_github.add_comment(pr, cuerpo, author=APP_BOT)
    _check(doble_github, SHA_A)
    assert _ultima(doble_github, pr) is None


def test_otro_tipo_de_comentario_de_la_app_no_cuenta(
    doble_github: FakeGitHub, pr: int
) -> None:
    marca = ac.Mark("metricas", 1, "T-05", "revisar", 1, 10, "0" * 16)
    cuerpo = f"{marca.text}\nCabeza revisada: `{SHA_A}`.\n"
    doble_github.add_comment(pr, cuerpo, author=APP_BOT)
    _check(doble_github, SHA_A)
    assert _ultima(doble_github, pr) is None


def test_sin_comentarios_no_hay_revision(doble_github: FakeGitHub, pr: int) -> None:
    assert _ultima(doble_github, pr) is None


def test_los_checks_de_otra_app_no_cuentan(doble_github: FakeGitHub) -> None:
    _check(doble_github, SHA_A, app_id=1234567)
    cliente = GitHub(doble_github, read_only=True)
    assert pr_diff.app_review_checks(cliente, REPO, SHA_A) == []
    _check(doble_github, SHA_A)
    assert len(pr_diff.app_review_checks(cliente, REPO, SHA_A)) == 1
