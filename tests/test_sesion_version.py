"""Tests de ``menairos sesion version`` (T-07, hito-1.md 1.7 y 1.8).

Los tres reutilizables la lanzan antes de nada del proyecto: su
``job.workflow_sha`` tiene que ser el commit de la etiqueta ``v<versión>`` de
``menairos.toml``. Con una versión publicada y otro SHA, falla; con una versión
``-dev``, acepta cualquier SHA y avisa. Todo contra el doble de GitHub.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from doble_github import FakeGitHub

from menairos import cli, menairos_ref

MENAIROS = "pdromer0/menairos"
PROYECTO = "ejemplo/proyecto"
ETIQUETADO = "7e" * 20
OTRO = "8f" * 20
COMMIT = "c" * 40


def _toml(version: str) -> str:
    return (
        f'[menairos]\nversion = "{version}"\n\n'
        f'[proyecto]\nnombre = "proyecto"\nrepo = "{PROYECTO}"\n\n'
        '[stack]\nplantillas = ["base"]\n'
    )


@pytest.fixture
def menairos(doble_github: FakeGitHub) -> FakeGitHub:
    """El doble, con el repo de Menairos y v3.0.1 en ETIQUETADO.

    Las llamadas y los fallos de cualquier repo se apuntan en el doble.
    """
    doble_github.add_repo(MENAIROS).add_tag("v3.0.1", ETIQUETADO)
    return doble_github


def _lanzar(
    capsys: pytest.CaptureFixture[str], *argumentos: str
) -> tuple[int, dict[str, Any] | None, str]:
    codigo = cli.main(["sesion", "version", *argumentos])
    salida = capsys.readouterr()
    datos = json.loads(salida.out) if salida.out.strip() else None
    return codigo, datos, salida.err


def _en_raiz(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], version: str, sha: str
) -> tuple[int, dict[str, Any] | None, str]:
    (tmp_path / "menairos.toml").write_text(_toml(version), encoding="utf-8")
    return _lanzar(
        capsys, "--sha", sha, "--menairos", MENAIROS, "--raiz", str(tmp_path)
    )


# ── Los tres casos del criterio ─────────────────────────────────────────────


def test_publicada_y_el_sha_de_su_etiqueta_sale_con_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], menairos: FakeGitHub
) -> None:
    codigo, datos, _ = _en_raiz(tmp_path, capsys, "3.0.1", ETIQUETADO)
    assert codigo == 0
    assert datos == {
        "aceptada": True,
        "version": "3.0.1",
        "etiqueta": "v3.0.1",
        "sha": ETIQUETADO,
        "sha_etiqueta": ETIQUETADO,
        "aviso": None,
        "mensaje": f"job.workflow_sha {ETIQUETADO} es el de la etiqueta v3.0.1",
    }
    assert [c.path for c in menairos.calls] == [f"repos/{MENAIROS}/git/ref/tags/v3.0.1"]


def test_publicada_y_otro_sha_sale_con_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], menairos: FakeGitHub
) -> None:
    codigo, datos, _ = _en_raiz(tmp_path, capsys, "3.0.1", OTRO)
    assert codigo == 1
    assert datos is not None
    assert datos["aceptada"] is False
    assert datos["sha_etiqueta"] == ETIQUETADO
    assert datos["aviso"] is None
    assert f"job.workflow_sha es {OTRO}" in datos["mensaje"]
    assert "menairos entorno actions" in datos["mensaje"]


@pytest.mark.parametrize("version", ["3.1.0-dev", "3.1.0-rc.1"])
def test_sin_etiqueta_acepta_cualquier_sha_y_avisa(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    menairos: FakeGitHub,
    version: str,
) -> None:
    """Toda prerelease es «-dev»: no tiene etiqueta (stacks.release_ref)."""
    codigo, datos, _ = _en_raiz(tmp_path, capsys, version, OTRO)
    assert codigo == 0
    assert datos is not None
    assert datos["aceptada"] is True
    assert datos["etiqueta"] is None
    assert datos["aviso"] is not None
    assert version in datos["aviso"] and OTRO in datos["aviso"]
    assert menairos.calls == []  # sin etiqueta no se resuelve nada


# ── La etiqueta ─────────────────────────────────────────────────────────────


def test_la_etiqueta_anotada_se_pela(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], doble_github: FakeGitHub
) -> None:
    repo = doble_github.add_repo(MENAIROS)
    repo.add_tag("v3.0.1", ETIQUETADO, annotated=True)
    assert _en_raiz(tmp_path, capsys, "3.0.1", ETIQUETADO)[0] == 0
    assert _en_raiz(tmp_path, capsys, "3.0.1", OTRO)[0] == 1


def test_una_etiqueta_anotada_que_no_acaba_en_commit_no_se_acepta(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], doble_github: FakeGitHub
) -> None:
    repo = doble_github.add_repo(MENAIROS)
    repo.add_tag("v3.0.1", ETIQUETADO, annotated=True)
    objeto = repo.tags["v3.0.1"]["sha"]
    doble_github.fail(
        200,
        path=f"repos/{MENAIROS}/git/tags/{objeto}",
        body={"sha": objeto, "object": {"type": "tree", "sha": ETIQUETADO}},
    )
    codigo, datos, error = _en_raiz(tmp_path, capsys, "3.0.1", ETIQUETADO)
    assert (codigo, datos) == (2, None)
    assert "no apunta a un commit" in error


def test_sin_la_etiqueta_sale_con_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], menairos: FakeGitHub
) -> None:
    codigo, datos, _ = _en_raiz(tmp_path, capsys, "3.0.2", ETIQUETADO)
    assert codigo == 1
    assert datos is not None
    assert datos["sha_etiqueta"] is None
    assert "la etiqueta v3.0.2 de menairos.toml no existe" in datos["mensaje"]


def test_la_etiqueta_casa_entera_y_no_por_prefijo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], menairos: FakeGitHub
) -> None:
    """``git/ref`` (singular) y no ``git/refs``, que casa prefijos."""
    menairos.other_repos[0].add_tag("v3.0.10", OTRO)
    assert _en_raiz(tmp_path, capsys, "3.0.1", ETIQUETADO)[0] == 0
    assert all("git/refs" not in c.path for c in menairos.calls)


@pytest.mark.parametrize(
    "sha", [ETIQUETADO[:7], ETIQUETADO.upper(), ETIQUETADO + "0", "", "z" * 40]
)
def test_el_sha_tiene_que_ser_entero_y_en_minusculas(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], menairos: FakeGitHub, sha: str
) -> None:
    codigo, datos, error = _en_raiz(tmp_path, capsys, "3.0.1", sha)
    assert (codigo, datos) == (2, None)
    assert "no es un SHA de commit" in error
    assert menairos.calls == []


def test_un_sha_raro_de_la_api_no_se_acepta(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], doble_github: FakeGitHub
) -> None:
    repo = doble_github.add_repo(MENAIROS)
    repo.add_tag("v3.0.1", ETIQUETADO.upper())
    codigo, _, error = _en_raiz(tmp_path, capsys, "3.0.1", ETIQUETADO)
    assert codigo == 2
    assert "no dio un SHA de commit" in error


def test_un_fallo_de_la_api_sale_con_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], menairos: FakeGitHub
) -> None:
    menairos.fail(403, times=None)
    codigo, datos, error = _en_raiz(tmp_path, capsys, "3.0.1", ETIQUETADO)
    assert (codigo, datos) == (2, None)
    assert "no se pudo leer de GitHub" in error


# ── De dónde sale menairos.toml ─────────────────────────────────────────────


def test_con_repo_y_commit_lee_menairos_toml_de_ese_commit(
    capsys: pytest.CaptureFixture[str], doble_github: FakeGitHub, menairos: FakeGitHub
) -> None:
    """publicar no saca el proyecto: lo lee por la API en inputs.main (P9)."""
    proyecto = doble_github.add_repo(PROYECTO)
    proyecto.add_file(COMMIT, "menairos.toml", _toml("3.0.1").encode())
    proyecto.add_file("main", "menairos.toml", _toml("3.1.0-dev").encode())
    argumentos = ("--sha", OTRO, "--menairos", MENAIROS)
    codigo, datos, _ = _lanzar(
        capsys, *argumentos, "--repo", PROYECTO, "--commit", COMMIT
    )
    assert codigo == 1  # el del commit es 3.0.1; el de main, -dev, lo aceptaría
    assert datos is not None and datos["version"] == "3.0.1"
    [lectura] = doble_github.calls_to("GET", f"repos/{PROYECTO}/contents/menairos.toml")
    assert lectura.query == {"ref": COMMIT}


def test_con_raiz_lee_el_del_proyecto(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], menairos: FakeGitHub
) -> None:
    """No el de Menairos ni el de la carpeta actual."""
    proyecto = tmp_path / "proyecto"
    proyecto.mkdir()
    (proyecto / "menairos.toml").write_text(_toml("3.0.1"), encoding="utf-8")
    (tmp_path / "menairos.toml").write_text(_toml("3.1.0-dev"), encoding="utf-8")
    codigo, _, _ = _lanzar(
        capsys, "--sha", OTRO, "--menairos", MENAIROS, "--raiz", str(proyecto)
    )
    assert codigo == 1


@pytest.mark.parametrize(
    "extra",
    [
        ["--repo", PROYECTO],
        ["--commit", COMMIT],
        ["--repo", PROYECTO, "--commit", COMMIT, "--raiz", "."],
        ["--repo", "no vale", "--commit", COMMIT],
        ["--repo", PROYECTO, "--commit", "main"],
    ],
)
def test_las_opciones_de_la_fuente_se_comprueban(
    capsys: pytest.CaptureFixture[str], menairos: FakeGitHub, extra: list[str]
) -> None:
    codigo, datos, _ = _lanzar(
        capsys, "--sha", ETIQUETADO, "--menairos", MENAIROS, *extra
    )
    assert (codigo, datos) == (2, None)
    assert menairos.calls == []


def test_menairos_tiene_que_ser_dueno_y_repo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], menairos: FakeGitHub
) -> None:
    (tmp_path / "menairos.toml").write_text(_toml("3.0.1"), encoding="utf-8")
    codigo, _, error = _lanzar(
        capsys, "--sha", ETIQUETADO, "--menairos", "../x", "--raiz", str(tmp_path)
    )
    assert codigo == 2 and "--menairos" in error


@pytest.mark.parametrize(
    "contenido", ["[menairos\n", '[menairos]\nversion = "tres"\n', ""]
)
def test_un_menairos_toml_que_no_vale_sale_con_2(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    menairos: FakeGitHub,
    contenido: str,
) -> None:
    (tmp_path / "menairos.toml").write_text(contenido, encoding="utf-8")
    codigo, datos, error = _lanzar(
        capsys, "--sha", ETIQUETADO, "--menairos", MENAIROS, "--raiz", str(tmp_path)
    )
    assert (codigo, datos) == (2, None)
    assert "menairos.toml" in error


def test_sin_menairos_toml_sale_con_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], menairos: FakeGitHub
) -> None:
    codigo, _, error = _lanzar(
        capsys, "--sha", ETIQUETADO, "--menairos", MENAIROS, "--raiz", str(tmp_path)
    )
    assert codigo == 2 and "no se puede leer" in error


def test_sin_menairos_toml_en_el_commit_sale_con_2(
    capsys: pytest.CaptureFixture[str], doble_github: FakeGitHub, menairos: FakeGitHub
) -> None:
    doble_github.add_repo(PROYECTO)
    codigo, _, error = _lanzar(
        capsys,
        *("--sha", ETIQUETADO, "--menairos", MENAIROS),
        *("--repo", PROYECTO, "--commit", COMMIT),
    )
    assert codigo == 2 and f"no tiene menairos.toml en {COMMIT}" in error


# ── Las referencias de --ref ────────────────────────────────────────────────


@pytest.mark.parametrize(
    "ref", ["main", "feat/h1-workflows-finos", "v3.1.0", "e2abd12", "a" * 40]
)
def test_referencias_validas(ref: str) -> None:
    assert menairos_ref.ref_problem(ref) is None


@pytest.mark.parametrize(
    "ref", ["", "-x", "a/../b", "..", "a..b", "a b", "a\nb", "ñ", "/a", "a" * 201]
)
def test_referencias_que_no_valen(ref: str) -> None:
    assert menairos_ref.ref_problem(ref) is not None


def test_un_sha_que_solo_comparte_el_principio_no_vale(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], menairos: FakeGitHub
) -> None:
    """Se compara entero, no por los 7 primeros ni por prefijo."""
    casi = ETIQUETADO[:39] + "0"
    assert _en_raiz(tmp_path, capsys, "3.0.1", casi)[0] == 1
