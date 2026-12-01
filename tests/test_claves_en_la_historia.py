"""Claves en la historia del MVP y repo público (T-16, hito-0.md 4.2 y 4.6).

Lo que se borró después de un commit se publica con el repo, y publicar no se
deshace. Por eso no lo deja en manos de la skill: `spec fase cerrar 6` no cierra y
`entorno github` no crea ni publica un repo público si el estado de /crear-spec dice
`mvp.secretos = con_hallazgos`. Datos sintéticos.
"""

from pathlib import Path

import pytest
from ayuda_entorno import proyecto_con_commit
from ayuda_spec import TOML, proyecto, rellenar
from doble_ajustes import CI, FakeSettingsGitHub
from doble_sistema import FakeSystem, preparado

from menairos import spec_phases, spec_state
from menairos.cli import main
from menairos.environment import read_config
from menairos.environment.core import Layer, Step
from menairos.environment.github_layer import github_layer
from menairos.github import GitHub
from menairos.spec_state import Mvp

URL = "https://github.com/ejemplo/demo-proyecto.git"
PRIVADO = TOML.replace(
    'repo = "pendiente/ejemplo"', 'repo = "pendiente/ejemplo"\nvisibilidad = "privado"'
)
PUBLICO = TOML.replace(
    'repo = "pendiente/ejemplo"', 'repo = "pendiente/ejemplo"\nvisibilidad = "publico"'
)


def _mvp(secretos: str) -> Mvp:
    return Mvp("~/proyectos/agua", spec_state.NEW, secretos)


# ── spec fase cerrar 6 ──────────────────────────────────────────────────────


def _proyecto_mvp(raiz: Path, secretos: str | None, toml: str = TOML) -> Path:
    """Un proyecto con las fases 1 a 5 cerradas y la 6 escrita, listo para cerrarla."""
    proyecto(raiz)
    (raiz / "menairos.toml").write_text(toml, encoding="utf-8")
    estado = spec_state.new_state(None if secretos is None else _mvp(secretos))
    for fase in range(1, 6):
        rellenar(raiz, fase)
        estado = spec_state.close(estado, fase, f"f{fase}")
    spec_state.write(raiz, estado)
    rellenar(raiz, 6)
    return raiz


def _cerrar_6(capsys: pytest.CaptureFixture[str], raiz: Path) -> tuple[int, str, str]:
    codigo = main(
        ["spec", "fase", "cerrar", "6", "--resumen", "f6", "--raiz", str(raiz)]
    )
    fuera = capsys.readouterr()
    return codigo, fuera.out, fuera.err


@pytest.mark.parametrize("toml", [TOML, PUBLICO], ids=["por defecto", "explicito"])
def test_la_fase_6_no_cierra_publica_con_claves_en_la_historia(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, toml: str
) -> None:
    raiz = _proyecto_mvp(tmp_path / "agua", spec_state.WITH_FINDINGS, toml)
    antes = (raiz / spec_state.STATE_FILE).read_bytes()
    codigo, fuera, error = _cerrar_6(capsys, raiz)
    assert (codigo, fuera) == (1, "")
    assert "La fase 6 · Entornos y modo no se puede cerrar todavía (1):" in error
    assert (
        "proyecto.visibilidad es «publico» y la historia del MVP tiene claves" in error
    )
    assert "mvp.secretos = con_hallazgos" in error
    assert "Pon proyecto.visibilidad = «privado», o deja la historia limpia" in error
    assert "`menairos spec secretos --anotar`" in error
    assert "a mano" not in error
    assert (raiz / spec_state.STATE_FILE).read_bytes() == antes  # no cambió nada
    assert spec_state.read(raiz).current == 6


def test_la_fase_6_cierra_privada_con_claves_en_la_historia(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    raiz = _proyecto_mvp(tmp_path / "agua", spec_state.WITH_FINDINGS, PRIVADO)
    assert _cerrar_6(capsys, raiz)[0] == 0
    assert spec_state.read(raiz).current == 7


def test_cambiar_a_privado_desbloquea_el_cierre(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    raiz = _proyecto_mvp(tmp_path / "agua", spec_state.WITH_FINDINGS)
    assert _cerrar_6(capsys, raiz)[0] == 1
    (raiz / "menairos.toml").write_text(PRIVADO, encoding="utf-8")
    assert _cerrar_6(capsys, raiz)[0] == 0


@pytest.mark.parametrize("antes", [spec_state.WITH_FINDINGS, spec_state.NOT_CHECKED])
def test_anotar_limpio_desbloquea_el_cierre(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, antes: str
) -> None:
    """Lo que escribe `spec secretos --anotar` tras un escaneo limpio."""
    raiz = _proyecto_mvp(tmp_path / "agua", antes)
    assert _cerrar_6(capsys, raiz)[0] == 1
    estado = spec_state.with_secrets(spec_state.read(raiz), spec_state.CLEAN)
    spec_state.write(raiz, estado)
    assert _cerrar_6(capsys, raiz)[0] == 0


def test_la_fase_6_cierra_publica_si_la_historia_esta_limpia(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    raiz = _proyecto_mvp(tmp_path / "agua", spec_state.CLEAN)
    assert _cerrar_6(capsys, raiz)[0] == 0


@pytest.mark.parametrize("toml", [TOML, PUBLICO], ids=["por defecto", "explicito"])
def test_la_fase_6_no_cierra_publica_con_la_historia_sin_comprobar(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, toml: str
) -> None:
    """`no_comprobado` bloquea igual que `con_hallazgos`: hace falta «limpio»."""
    raiz = _proyecto_mvp(tmp_path / "agua", spec_state.NOT_CHECKED, toml)
    antes = (raiz / spec_state.STATE_FILE).read_bytes()
    codigo, fuera, error = _cerrar_6(capsys, raiz)
    assert (codigo, fuera) == (1, "")
    assert (
        "proyecto.visibilidad es «publico» y la historia del MVP no se ha podido"
        in (error)
    )
    assert "mvp.secretos = no_comprobado" in error
    assert "para publicar en abierto hace falta «limpio»" in error
    assert "`menairos spec secretos --anotar`" in error
    assert (raiz / spec_state.STATE_FILE).read_bytes() == antes


def test_la_fase_6_cierra_privada_con_la_historia_sin_comprobar(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    raiz = _proyecto_mvp(tmp_path / "agua", spec_state.NOT_CHECKED, PRIVADO)
    assert _cerrar_6(capsys, raiz)[0] == 0


def test_sin_modo_mvp_la_fase_6_cierra_publica(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    raiz = _proyecto_mvp(tmp_path / "agua", None)
    assert _cerrar_6(capsys, raiz)[0] == 0


def test_solo_la_fase_6_lo_comprueba(tmp_path: Path) -> None:
    raiz = _proyecto_mvp(tmp_path / "agua", spec_state.WITH_FINDINGS)
    for fase in (1, 2, 3, 5, 7):
        rellenar(raiz, fase) if fase > 5 else None
        assert spec_phases.check_phase(raiz, fase) == [], fase


def test_un_estado_que_no_se_lee_impide_cerrar_la_fase_6(tmp_path: Path) -> None:
    raiz = _proyecto_mvp(tmp_path / "agua", spec_state.WITH_FINDINGS)
    (raiz / spec_state.STATE_FILE).write_text("version = 9\n", encoding="utf-8")
    [problema] = spec_phases.check_phase(raiz, 6)
    assert problema.startswith(
        "no se puede comprobar si el MVP tiene claves en su historia: "
    )


def test_con_un_menairos_toml_roto_solo_dice_lo_de_menairos_toml(
    tmp_path: Path,
) -> None:
    raiz = _proyecto_mvp(tmp_path / "agua", spec_state.WITH_FINDINGS)
    (raiz / "menairos.toml").write_text(
        TOML.replace('nombre = "ejemplo"', "nombre = 3"), encoding="utf-8"
    )
    [problema] = spec_phases.check_phase(raiz, 6)
    assert problema.startswith("menairos.toml: proyecto.nombre")


# ── menairos entorno github ─────────────────────────────────────────────────


def _capa(
    sistema: FakeSystem,
    doble: FakeSettingsGitHub,
    raiz: Path,
    *,
    check_only: bool = False,
    publish: bool = True,
) -> Layer:
    return github_layer(
        raiz,
        read_config(raiz),
        sistema,
        check_only,
        publish,
        client=GitHub(doble, read_only=check_only, sleep=doble.sleeps.append),
    )


def _pasos(capa: Layer) -> dict[str, Step]:
    return {paso.name: paso for paso in capa.steps}


def _con_estado(raiz: Path, secretos: str) -> Path:
    spec_state.write(raiz, spec_state.new_state(_mvp(secretos)))
    return raiz


def _preparar(
    tmp_path: Path,
    secretos: str | None,
    *,
    visibilidad: str = "publico",
    exists: bool = False,
) -> tuple[FakeSystem, FakeSettingsGitHub, Path]:
    sistema, doble = preparado(tmp_path), FakeSettingsGitHub(exists=exists)
    if exists:
        doble.branches = []
    raiz = proyecto_con_commit(sistema, visibilidad=visibilidad)
    if secretos is not None:
        _con_estado(raiz, secretos)
    bare = tmp_path / "github.git"
    sistema.allow_push(URL, bare, lambda: doble.pushed(CI))
    return sistema, doble, raiz


def _nada_escrito(sistema: FakeSystem, doble: FakeSettingsGitHub, antes: int) -> None:
    assert doble.writes() == []
    assert len(sistema.acting_calls()) == antes


@pytest.mark.parametrize("secretos", [spec_state.WITH_FINDINGS, spec_state.NOT_CHECKED])
def test_no_crea_un_repo_publico_con_claves_o_sin_comprobar(
    tmp_path: Path, secretos: str
) -> None:
    sistema, doble, raiz = _preparar(tmp_path, secretos)
    antes = len(sistema.acting_calls())
    capa = _capa(sistema, doble, raiz)
    pasos = _pasos(capa)
    assert pasos["repo"].state == "error"
    assert "se publicaría como público" in pasos["repo"].detail
    assert f"mvp.secretos = {secretos}" in pasos["repo"].detail
    assert "No se escribe nada en GitHub" in pasos["repo"].detail
    assert "proyecto.visibilidad = «privado»" in pasos["repo"].detail
    assert "`menairos spec secretos --anotar`" in pasos["repo"].detail
    assert "a mano" not in pasos["repo"].detail
    assert "main en GitHub" not in pasos and "main en GitHub" in capa.not_run
    _nada_escrito(sistema, doble, antes)  # ni el POST ni el push
    assert not doble.exists


def test_no_hace_push_a_un_repo_publico_vacio_con_claves_en_la_historia(
    tmp_path: Path,
) -> None:
    sistema, doble, raiz = _preparar(tmp_path, spec_state.WITH_FINDINGS, exists=True)
    antes = len(sistema.acting_calls())
    pasos = _pasos(_capa(sistema, doble, raiz))
    assert pasos["repo"].state == "ok"  # ya existe: no se crea nada
    assert pasos["main en GitHub"].state == "error"
    assert "mvp.secretos = con_hallazgos" in pasos["main en GitHub"].detail
    _nada_escrito(sistema, doble, antes)


@pytest.mark.parametrize(
    ("publish", "check_only"), [(False, False), (True, True), (False, True)]
)
def test_tampoco_lo_ofrece_como_manual_sin_permiso_ni_en_comprobacion(
    tmp_path: Path, publish: bool, check_only: bool
) -> None:
    """Sin permiso para publicar, el paso sería «manual»: con claves es error."""
    sistema, doble, raiz = _preparar(tmp_path, spec_state.WITH_FINDINGS)
    antes = len(sistema.acting_calls())
    paso = _capa(sistema, doble, raiz, check_only=check_only, publish=publish).steps[-1]
    assert paso.state == "error"
    assert paso.order is None
    _nada_escrito(sistema, doble, antes)


@pytest.mark.parametrize("secretos", [spec_state.WITH_FINDINGS, spec_state.NOT_CHECKED])
def test_con_claves_o_sin_comprobar_un_repo_privado_se_crea(
    tmp_path: Path, secretos: str
) -> None:
    sistema, doble, raiz = _preparar(tmp_path, secretos, visibilidad="privado")
    pasos = _pasos(_capa(sistema, doble, raiz))
    assert pasos["repo"].state == "hecho"
    assert pasos["main en GitHub"].state == "hecho"
    assert doble.repo_data["private"] is True


@pytest.mark.parametrize("secretos", [None, spec_state.CLEAN])
def test_limpio_o_sin_modo_mvp_se_publica_como_siempre(
    tmp_path: Path, secretos: str | None
) -> None:
    sistema, doble, raiz = _preparar(tmp_path, secretos)
    pasos = _pasos(_capa(sistema, doble, raiz))
    assert pasos["repo"].state == "hecho"
    assert pasos["main en GitHub"].state == "hecho"
    assert doble.repo_data["private"] is False


def test_un_repo_que_ya_tiene_ramas_no_se_publica_y_no_se_bloquea(
    tmp_path: Path,
) -> None:
    """No hay nada que publicar: el repo existe con su `main` (no se toca)."""
    sistema, doble, raiz = _preparar(tmp_path, spec_state.WITH_FINDINGS, exists=True)
    doble.branches = ["main"]
    antes = len(sistema.acting_calls())
    pasos = _pasos(_capa(sistema, doble, raiz, check_only=True))
    assert pasos["repo"].state == "ok"
    # Sin origin pide enlazarlo (manual), pero no es el bloqueo de las claves.
    assert pasos["main en GitHub"].state == "manual"
    assert "con_hallazgos" not in pasos["main en GitHub"].detail
    assert len(sistema.acting_calls()) == antes


def test_un_estado_que_no_se_lee_no_deja_publicar_un_repo_publico(
    tmp_path: Path,
) -> None:
    sistema, doble, raiz = _preparar(tmp_path, None)
    (raiz / spec_state.STATE_FILE).parent.mkdir(exist_ok=True)
    (raiz / spec_state.STATE_FILE).write_text("version = 9\n", encoding="utf-8")
    antes = len(sistema.acting_calls())
    paso = _pasos(_capa(sistema, doble, raiz))["repo"]
    assert paso.state == "error"
    assert "no se puede comprobar si el MVP tiene claves en su historia" in paso.detail
    _nada_escrito(sistema, doble, antes)


def test_un_estado_que_no_se_lee_no_impide_un_repo_privado(tmp_path: Path) -> None:
    sistema, doble, raiz = _preparar(tmp_path, None, visibilidad="privado")
    (raiz / spec_state.STATE_FILE).parent.mkdir(exist_ok=True)
    (raiz / spec_state.STATE_FILE).write_text("version = 9\n", encoding="utf-8")
    assert _pasos(_capa(sistema, doble, raiz))["repo"].state == "hecho"
