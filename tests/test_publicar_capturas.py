"""Tests del publicador con las capturas del cierre (T-16 del H2).

La rama de cierre solo puede tocar lo suyo (el informe, las tareas de la corrección
y, al corregir, ``menairos.toml``), mirado commit a commit. Las capturas no van en
el bundle: el workflow las deja en ``capturas/`` del artefacto, y el publicador, con
``cerrar``, sube las válidas que enseña el informe en un commit suyo, con la
identidad de la App y la fecha de la punta de la sesión. Git de verdad y GitHub
falso; datos sintéticos.
"""

import subprocess
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from ayuda_publicar import RAMA, Escenario, crea, salida
from ayuda_sincronizar import git
from doble_github import FakeGitHub
from test_capturas import _bloque, png
from test_publicar_cierre import (
    CIERRE,
    CORRECCION,
    INFORME,
    _con_seguimiento,
    _pr_de_cierre,
    _publica,
    salida_cierre,
)

from menairos import captures, publisher
from menairos.environment.core import Result

CARPETA = "docs/specs/hito-1/capturas"
CON_TEXTO = png(antes=(_bloque(b"tEXt", b"Comment\x00dato"),))
APP = "menairos-agente[bot] <362780672+menairos-agente[bot]@users.noreply.github.com>"


@pytest.fixture
def esc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, doble_github: FakeGitHub
) -> Escenario:
    monkeypatch.setattr(
        publisher, "_utc_now", lambda: datetime(2026, 12, 5, 18, 0, 0, tzinfo=UTC)
    )
    return _con_seguimiento(crea(tmp_path, monkeypatch, doble_github))


def _informe(esc: Escenario, *enlaces: str, desde: str | None = None) -> str:
    """La rama de cierre con un informe que enseña ``enlaces``; su punta."""
    git(esc.trabajo, "switch", "-q", "-C", CIERRE, desde or esc.main)
    ruta = esc.trabajo / INFORME
    ruta.parent.mkdir(parents=True, exist_ok=True)
    imagenes = "".join(f"![{n}](capturas/{n})\n\n" for n in enlaces)
    ruta.write_text(f"# Informe del hito 1\n\n## Capturas\n\n{imagenes}", "utf-8")
    git(esc.trabajo, "add", INFORME)
    git(esc.trabajo, "commit", "-q", "-m", "chore: cierre del hito 1")
    return git(esc.trabajo, "rev-parse", "HEAD")


def _capturas(esc: Escenario, **ficheros: bytes) -> None:
    carpeta = esc.artefacto / "capturas"
    carpeta.mkdir(exist_ok=True)
    for nombre, datos in ficheros.items():
        (carpeta / nombre).write_bytes(datos)


def _cierra(
    esc: Escenario,
    capsys: pytest.CaptureFixture[str],
    papel: str = "cerrar",
    **mas: str,
) -> tuple[int, dict[str, Any] | None]:
    esc.bundle(f"refs/heads/{CIERRE}")
    esc.escribe(salida_cierre(papel))
    codigo, informe, _ = _publica(esc, capsys, papel, **mas)
    return codigo, informe


def _origen(esc: Escenario, *argumentos: str) -> str:
    return git(esc.tmp, f"--git-dir={esc.origen}", *argumentos)


def _ficheros(esc: Escenario, commit: str, ruta: str = CARPETA) -> list[str]:
    salida = _origen(esc, "ls-tree", "--name-only", f"{commit}:{ruta}")
    return salida.splitlines()


def _cuerpo(esc: Escenario) -> str:
    [pr] = esc.doble.pulls.values()
    return pr["body"]


# ── El commit de las capturas ───────────────────────────────────────────────


def test_cerrar_sube_las_capturas_que_ensena_el_informe_en_un_commit_suyo(
    esc: Escenario, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Una punta de otro día: la fecha del commit de capturas es la suya, no la
    # del reloj.
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2026-01-02T03:04:05+0100")
    punta = _informe(esc, "alta.png", "inicio.png")
    monkeypatch.delenv("GIT_COMMITTER_DATE")
    _capturas(esc, **{"inicio.png": png(), "alta.png": png(trozos=2)})
    codigo, informe = _cierra(esc, capsys)
    assert codigo == 0 and informe is not None
    subida = esc.punta(CIERRE)
    assert subida is not None and subida != punta
    assert _origen(esc, "rev-parse", f"{subida}^") == punta
    assert _ficheros(esc, subida) == ["alta.png", "inicio.png"]
    blob = subprocess.run(
        [
            "git",
            f"--git-dir={esc.origen}",
            "cat-file",
            "blob",
            f"{subida}:{CARPETA}/inicio.png",
        ],
        capture_output=True,
        check=True,
    )
    assert blob.stdout == png()
    autor = _origen(esc, "log", "-1", "--format=%an <%ae>|%cn <%ce>|%ad|%cd", subida)
    fecha = _origen(esc, "log", "-1", "--format=%cd", punta)
    assert fecha.startswith("Fri Jan 2 03:04:05 2026")
    assert autor == f"{APP}|{APP}|{fecha}|{fecha}"
    # Solo añade las capturas: el resto del árbol es el de la sesión.
    cambios = _origen(esc, "diff", "--name-only", punta, subida).splitlines()
    assert cambios == [f"{CARPETA}/alta.png", f"{CARPETA}/inicio.png"]
    assert "Capturas que no se publican" not in _cuerpo(esc)
    pasos = {p["paso"]: p for p in informe["pasos"]}
    assert pasos["capturas"]["estado"] == "hecho"


def test_publicar_otra_vez_da_el_mismo_commit(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _informe(esc, "inicio.png")
    _capturas(esc, **{"inicio.png": png()})
    assert _cierra(esc, capsys)[0] == 0
    subida = esc.punta(CIERRE)
    codigo, informe = _cierra(esc, capsys)
    assert codigo == 0 and informe is not None
    assert esc.punta(CIERRE) == subida
    assert len(esc.sistema.pushes()) == 1
    pasos = {p["paso"]: p for p in informe["pasos"]}
    assert pasos["rama"]["estado"] == "sin cambios"


def test_una_rechazada_no_tumba_las_demas_y_el_pr_lo_dice(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _informe(esc, "inicio.png", "texto.png")
    _capturas(
        esc,
        **{
            "inicio.png": png(),
            "texto.png": CON_TEXTO,
            "suelta.png": png(),
            "Mal.png": png(),
        },
    )
    codigo, _ = _cierra(esc, capsys)
    assert codigo == 0
    subida = esc.punta(CIERRE)
    assert subida is not None
    assert _ficheros(esc, subida) == ["inicio.png"]
    cuerpo = _cuerpo(esc)
    assert "## Capturas que no se publican" in cuerpo
    assert f"- «suelta.png»: {captures.REASONS['sin-enlace']}." in cuerpo
    assert f"- «texto.png»: {captures.REASONS['bloque']}." in cuerpo
    assert f"- un fichero: {captures.REASONS['nombre']}." in cuerpo
    assert "Mal.png" not in cuerpo and "Mal.png" not in "".join(esc.salidas)


def test_sin_capturas_sube_la_punta_de_la_sesion(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """Un proyecto sin web: el artefacto no trae capturas/."""
    punta = _informe(esc)
    assert _cierra(esc, capsys)[0] == 0
    assert esc.punta(CIERRE) == punta
    assert "Capturas" not in _cuerpo(esc)


def test_una_carpeta_de_capturas_enlazada_no_se_sigue(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    punta = _informe(esc, "inicio.png")
    fuera = esc.tmp / "fuera"
    fuera.mkdir()
    (fuera / "inicio.png").write_bytes(png())
    (esc.artefacto / "capturas").symlink_to(fuera)
    assert _cierra(esc, capsys)[0] == 0
    assert esc.punta(CIERRE) == punta
    assert f"- un fichero: {captures.REASONS['no-regular']}." in _cuerpo(esc)


class _SinCommit:
    """El sistema del escenario, con ``commit-tree`` roto."""

    def __init__(self, real: Any) -> None:
        self.real = real

    def run(
        self,
        argv: Sequence[str],
        cwd: Path | None = None,
        timeout: float = 120,
        env: Mapping[str, str] | None = None,
    ) -> Result:
        if "commit-tree" in argv:
            return Result(128, "", "fatal: roto\n")
        return self.real.run(argv, cwd, timeout, env)

    def __getattr__(self, nombre: str) -> Any:
        return getattr(self.real, nombre)


def test_si_no_se_puede_hacer_el_commit_sube_la_rama_sin_capturas(
    esc: Escenario, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    punta = _informe(esc, "inicio.png")
    _capturas(esc, **{"inicio.png": png()})
    roto = _SinCommit(esc.sistema)
    monkeypatch.setattr(publisher.core, "default_system", lambda: roto)
    codigo, informe = _cierra(esc, capsys)
    assert codigo == 0 and informe is not None
    assert esc.punta(CIERRE) == punta
    assert f"- «inicio.png»: {captures.REASONS['commit']}." in _cuerpo(esc)
    pasos = {p["paso"]: p for p in informe["pasos"]}
    assert pasos["capturas"]["estado"] == "fallo"


def test_si_ya_subio_la_punta_sin_capturas_las_anade_encima(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    punta = _informe(esc, "inicio.png")
    esc.sube(CIERRE, punta)
    _capturas(esc, **{"inicio.png": png()})
    assert _cierra(esc, capsys)[0] == 0
    subida = esc.punta(CIERRE)
    assert subida is not None and subida != punta
    assert _origen(esc, "rev-parse", f"{subida}^") == punta


@pytest.mark.parametrize("papel", ["implementar", "corregir"])
def test_solo_cerrar_sube_capturas(
    esc: Escenario, capsys: pytest.CaptureFixture[str], papel: str
) -> None:
    _capturas(esc, **{"inicio.png": png()})
    if papel == "implementar":
        punta = esc.commit(esc.main, "a.txt")
        esc.bundle()
        esc.escribe(_salida_tarea())
        codigo, _, _ = esc.publica(capsys)
        assert codigo == 0 and esc.punta(RAMA) == punta
        return
    cabeza, _ = _pr_de_cierre(esc)
    punta = _informe(esc, "inicio.png", desde=cabeza)
    codigo, _ = _cierra(esc, capsys, "corregir", cabeza=cabeza)
    assert codigo == 0 and esc.punta(CIERRE) == punta


def _salida_tarea() -> dict[str, Any]:
    return salida()


# ── Lo que la rama de cierre puede tocar ────────────────────────────────────


@pytest.mark.parametrize(
    "ruta",
    [
        f"{CARPETA}/colada.png",
        "docs/specs/hito-1/otra.svg",
        "README.md",
        "menairos.toml",
        "docs/specs/hito-2/informe.md",
    ],
)
def test_cerrar_no_puede_tocar_otra_cosa(
    esc: Escenario, capsys: pytest.CaptureFixture[str], ruta: str
) -> None:
    esc.commit(esc.main, INFORME, ruta, rama=CIERRE)
    codigo, informe = _cierra(esc, capsys)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "ruta-no-permitida"
    assert esc.punta(CIERRE) is None and esc.doble.pulls == {}


def test_lo_anadido_y_borrado_despues_tambien_cuenta(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """El push sube cada blob de la historia, no solo el último árbol."""
    esc.commit(esc.main, INFORME, "secreto.txt", rama=CIERRE)
    git(esc.trabajo, "rm", "-q", "secreto.txt")
    git(esc.trabajo, "commit", "-q", "-m", "chore: fuera")
    codigo, informe = _cierra(esc, capsys)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "ruta-no-permitida"


def test_el_informe_tiene_que_ser_un_fichero(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    git(esc.trabajo, "switch", "-q", "-C", CIERRE, esc.main)
    (esc.trabajo / INFORME).parent.mkdir(parents=True)
    (esc.trabajo / INFORME).symlink_to("/etc/hostname")
    git(esc.trabajo, "add", INFORME)
    git(esc.trabajo, "commit", "-q", "-m", "chore: enlace")
    codigo, informe = _cierra(esc, capsys)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "ruta-no-permitida"


def test_cerrar_puede_escribir_el_informe_y_las_tareas_de_la_correccion(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    punta = esc.commit(esc.main, INFORME, CORRECCION, rama=CIERRE)
    assert _cierra(esc, capsys)[0] == 0
    assert esc.punta(CIERRE) == punta


def test_corregir_puede_tocar_menairos_toml_y_no_rehace_las_capturas(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _informe(esc, "inicio.png")
    _capturas(esc, **{"inicio.png": png()})
    assert _cierra(esc, capsys)[0] == 0
    cabeza = esc.punta(CIERRE)
    assert cabeza is not None
    esc.doble.add_pull(CIERRE, _cuerpo(esc), author=_autor(esc), head_sha=cabeza)
    git(esc.trabajo, "fetch", "-q", "origin", CIERRE)
    punta = esc.commit(cabeza, "menairos.toml", rama=CIERRE)
    codigo, _ = _cierra(esc, capsys, "corregir", cabeza=cabeza)
    assert codigo == 0
    assert esc.punta(CIERRE) == punta


def _autor(esc: Escenario) -> Any:
    [pr] = esc.doble.pulls.values()
    return pr["user"]


def test_corregir_no_puede_cambiar_las_capturas(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _informe(esc, "inicio.png")
    _capturas(esc, **{"inicio.png": png()})
    assert _cierra(esc, capsys)[0] == 0
    cabeza = esc.punta(CIERRE)
    assert cabeza is not None
    esc.doble.add_pull(CIERRE, _cuerpo(esc), author=_autor(esc), head_sha=cabeza)
    git(esc.trabajo, "fetch", "-q", "origin", CIERRE)
    git(esc.trabajo, "switch", "-q", "-C", CIERRE, cabeza)
    (esc.trabajo / CARPETA / "inicio.png").write_bytes(CON_TEXTO)
    git(esc.trabajo, "commit", "-q", "-am", "chore: otra captura")
    codigo, informe = _cierra(esc, capsys, "corregir", cabeza=cabeza)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "ruta-no-permitida"
    assert esc.punta(CIERRE) == cabeza


def test_corregir_puede_traer_main(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """Lo que trae un merge de main ya es público: no es de la sesión."""
    cabeza, _ = _pr_de_cierre(esc)
    nuevo = esc.avanza_main()
    esc.main = nuevo
    git(esc.trabajo, "switch", "-q", "-C", CIERRE, cabeza)
    git(esc.trabajo, "merge", "-q", "--no-edit", nuevo)
    punta = esc.commit("HEAD", CORRECCION, rama=CIERRE)
    codigo, _ = _cierra(esc, capsys, "corregir", cabeza=cabeza)
    assert codigo == 0
    assert esc.punta(CIERRE) == punta
