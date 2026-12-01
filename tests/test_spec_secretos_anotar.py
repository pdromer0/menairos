"""`menairos spec secretos --anotar` (T-16, ajustes de la revisión).

Vuelve a escanear y escribe el resultado (limpio, con_hallazgos o no_comprobado) en
`mvp.secretos` del estado de /crear-spec. No hace commit: propone el que hay que hacer.
gitleaks es un doble; el git es el de verdad en tmp_path. Datos sintéticos.
"""

import json
from pathlib import Path

import pytest
from doble_sistema import FakeSystem
from test_spec_secretos import _con_respuesta, _git, _informe, _repo

from menairos import spec_state
from menairos.cli import main
from menairos.spec_state import Mvp

GITLEAKS = "/usr/bin/gitleaks"
ESTADO = spec_state.STATE_FILE


@pytest.fixture
def gitleaks(doble_sistema: FakeSystem) -> FakeSystem:
    doble_sistema.install("gitleaks")
    doble_sistema.programs[GITLEAKS] = GITLEAKS
    return doble_sistema


def _estado(raiz: Path, secretos: str, origen: str = ".") -> None:
    spec_state.write(
        raiz, spec_state.new_state(Mvp(origen, spec_state.EVOLVE, secretos))
    )


def _anotar(
    capsys: pytest.CaptureFixture[str], *argumentos: str
) -> tuple[int, str, str]:
    codigo = main(["spec", "secretos", "--anotar", *argumentos])
    fuera = capsys.readouterr()
    return codigo, fuera.out, fuera.err


def _commits(doble: FakeSystem, raiz: Path) -> str:
    return _git(doble, raiz, "rev-list", "--all", "--count").strip()


# ── Qué escribe ─────────────────────────────────────────────────────────────


def test_anota_limpio_tras_limpiar_la_historia_y_propone_el_commit(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _estado(raiz, spec_state.WITH_FINDINGS)
    _con_respuesta(gitleaks, raiz, 0)
    commits = _commits(gitleaks, raiz)
    codigo, fuera, error = _anotar(capsys, "--raiz", str(raiz))
    assert (codigo, error) == (0, "")
    assert spec_state.read(raiz).mvp == Mvp(".", spec_state.EVOLVE, spec_state.CLEAN)
    assert "Anotado en .menairos/estado-spec.toml: mvp.secretos = «limpio»" in fuera
    assert "(antes: «con_hallazgos»)" in fuera
    assert (
        "git add -- .menairos/estado-spec.toml && "
        'git commit -m "docs: gitleaks del MVP, secretos = limpio"'
    ) in fuera
    assert _commits(gitleaks, raiz) == commits  # propone el commit, no lo hace


def test_anota_con_hallazgos(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _estado(raiz, spec_state.CLEAN)
    _con_respuesta(gitleaks, raiz, 42, _informe())
    codigo, fuera, _ = _anotar(capsys, "--raiz", str(raiz))
    assert codigo == 1
    assert spec_state.read(raiz).mvp.secrets == "con_hallazgos"  # type: ignore[union-attr]
    assert "mvp.secretos = «con_hallazgos»" in fuera
    for secreto in ("REDACTED", "Fulana", "example.invalid"):
        assert secreto not in fuera


@pytest.mark.parametrize("nombre", [".gitleaksignore", ".gitleaks.toml"])
def test_anota_no_comprobado_si_algo_puede_esconder_claves(
    capsys: pytest.CaptureFixture[str],
    gitleaks: FakeSystem,
    tmp_path: Path,
    nombre: str,
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    (raiz / nombre).write_text("", encoding="utf-8")
    _git(gitleaks, raiz, "add", "--", nombre)
    _git(gitleaks, raiz, "commit", "-q", "-m", "ignorados")
    _estado(raiz, spec_state.CLEAN)
    _con_respuesta(gitleaks, raiz, 0)
    codigo, fuera, _ = _anotar(capsys, "--raiz", str(raiz))
    assert codigo == 1  # solo 0 si es limpio: es lo que deja publicar
    assert spec_state.read(raiz).mvp.secrets == "no_comprobado"  # type: ignore[union-attr]
    assert "mvp.secretos = «no_comprobado»" in fuera


def test_si_el_resultado_es_el_mismo_no_cambia_nada_ni_propone_commit(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _estado(raiz, spec_state.CLEAN)
    antes = (raiz / ESTADO).read_bytes()
    _con_respuesta(gitleaks, raiz, 0)
    codigo, fuera, _ = _anotar(capsys, "--raiz", str(raiz))
    assert codigo == 0
    assert "mvp.secretos ya decía «limpio»: el estado no cambia." in fuera
    assert "git commit" not in fuera
    assert (raiz / ESTADO).read_bytes() == antes


def test_solo_cambia_mvp_secretos_y_conserva_las_fases(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    estado = spec_state.new_state(Mvp(".", spec_state.EVOLVE, spec_state.WITH_FINDINGS))
    estado = spec_state.close(estado, 1, "visión")
    spec_state.write(raiz, estado)
    _con_respuesta(gitleaks, raiz, 0)
    assert _anotar(capsys, "--raiz", str(raiz))[0] == 0
    despues = spec_state.read(raiz)
    assert despues.phases == estado.phases
    assert despues.mvp == Mvp(".", spec_state.EVOLVE, spec_state.CLEAN)


# ── Qué repo escanea ────────────────────────────────────────────────────────


def test_con_una_ruta_escanea_esa_y_anota_en_la_raiz(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, tmp_path: Path
) -> None:
    mvp = _repo(gitleaks, tmp_path / "otro-sitio" / "mvp")
    proyecto = tmp_path / "especificacion"
    proyecto.mkdir()
    _estado(proyecto, spec_state.WITH_FINDINGS, origen="/no/importa")
    _con_respuesta(gitleaks, mvp, 0)
    codigo, _, _ = _anotar(capsys, str(mvp), "--raiz", str(proyecto))
    assert codigo == 0
    assert spec_state.read(proyecto).mvp.secrets == "limpio"  # type: ignore[union-attr]


def test_sin_ruta_escanea_el_origen_con_tilde_del_estado(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, tmp_path: Path
) -> None:
    mvp = _repo(gitleaks, gitleaks.home() / "proyectos" / "agua")
    proyecto = tmp_path / "especificacion"
    proyecto.mkdir()
    _estado(proyecto, spec_state.WITH_FINDINGS, origen="~/proyectos/agua")
    _con_respuesta(gitleaks, mvp, 0)
    assert _anotar(capsys, "--raiz", str(proyecto))[0] == 0
    assert spec_state.read(proyecto).mvp.secrets == "limpio"  # type: ignore[union-attr]


def test_un_origen_que_ya_no_existe_pide_la_ruta_y_no_cambia_el_estado(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, tmp_path: Path
) -> None:
    proyecto = tmp_path / "especificacion"
    proyecto.mkdir()
    _estado(proyecto, spec_state.WITH_FINDINGS, origen="~/no-existe")
    antes = (proyecto / ESTADO).read_bytes()
    codigo, fuera, error = _anotar(capsys, "--raiz", str(proyecto))
    assert (codigo, fuera) == (2, "")
    assert "no existe o no es una carpeta" in error
    assert (proyecto / ESTADO).read_bytes() == antes


# ── Lo que no escribe ───────────────────────────────────────────────────────


def test_sin_gitleaks_sale_con_2_y_deja_el_estado_como_estaba(
    capsys: pytest.CaptureFixture[str],
    doble_sistema: FakeSystem,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PRE_COMMIT_HOME", str(tmp_path / "sin-cache"))
    raiz = _repo(doble_sistema, tmp_path / "mvp")
    _estado(raiz, spec_state.WITH_FINDINGS)
    antes = (raiz / ESTADO).read_bytes()
    codigo, _, error = _anotar(capsys, "--raiz", str(raiz))
    assert codigo == 2 and "gitleaks no está instalado" in error
    assert (raiz / ESTADO).read_bytes() == antes


def test_sin_modo_mvp_o_sin_estado_sale_con_2_y_no_escribe_nada(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    codigo, _, error = _anotar(capsys, "--raiz", str(raiz))
    assert codigo == 2 and "no existe .menairos/estado-spec.toml" in error
    spec_state.write(raiz, spec_state.new_state())  # sin [mvp]
    antes = (raiz / ESTADO).read_bytes()
    codigo, _, error = _anotar(capsys, "--raiz", str(raiz))
    assert codigo == 2
    assert "el proyecto no está en modo MVP" in error
    assert (raiz / ESTADO).read_bytes() == antes


def test_sin_anotar_no_toca_el_estado(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _estado(raiz, spec_state.WITH_FINDINGS)
    antes = (raiz / ESTADO).read_bytes()
    _con_respuesta(gitleaks, raiz, 0)
    codigo = main(["spec", "secretos", str(raiz)])
    assert codigo == 0
    assert "Anotado" not in capsys.readouterr().out
    assert (raiz / ESTADO).read_bytes() == antes


def test_en_json_dice_lo_anotado(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _estado(raiz, spec_state.WITH_FINDINGS)
    _con_respuesta(gitleaks, raiz, 0)
    codigo, fuera, _ = _anotar(capsys, "--raiz", str(raiz), "--json")
    datos = json.loads(fuera)
    assert codigo == 0
    assert datos["resultado"] == "limpio" and datos["ok"] is True
    assert datos["anotado"] == {
        "antes": "con_hallazgos",
        "despues": "limpio",
        "cambia": True,
    }


# ── Las piezas del estado ───────────────────────────────────────────────────


def test_mvp_path_de_cada_forma_de_origen(tmp_path: Path) -> None:
    casa, raiz = tmp_path / "casa", tmp_path / "proyecto"

    def ruta(origen: str) -> Path:
        return spec_state.mvp_path(Mvp(origen), raiz, casa)

    assert ruta(".") == raiz
    assert ruta("~") == casa
    assert ruta("~/proyectos/agua") == casa / "proyectos" / "agua"
    assert ruta("/srv/mvp") == Path("/srv/mvp")


def test_with_secrets_exige_modo_mvp_y_un_valor_valido() -> None:
    with pytest.raises(spec_state.StateError, match="no está en modo MVP"):
        spec_state.with_secrets(spec_state.new_state(), "limpio")
    estado = spec_state.new_state(Mvp(".", spec_state.NEW, spec_state.CLEAN))
    with pytest.raises(spec_state.StateError, match="«mvp.secretos»"):
        spec_state.with_secrets(estado, "tal vez")


@pytest.mark.parametrize(
    ("secretos", "bloquea"),
    [
        ("limpio", None),
        ("con_hallazgos", "con_hallazgos"),
        ("no_comprobado", "no_comprobado"),
    ],
)
def test_public_blocker(tmp_path: Path, secretos: str, bloquea: str | None) -> None:
    spec_state.write(tmp_path, spec_state.new_state(Mvp(".", spec_state.NEW, secretos)))
    assert spec_state.public_blocker(tmp_path) == bloquea


def test_public_blocker_sin_estado_o_sin_mvp_no_bloquea(tmp_path: Path) -> None:
    assert spec_state.public_blocker(tmp_path) is None
    spec_state.write(tmp_path, spec_state.new_state())
    assert spec_state.public_blocker(tmp_path) is None


@pytest.mark.parametrize("secretos", ["con_hallazgos", "no_comprobado"])
def test_el_motivo_cita_la_orden_que_lo_arregla_y_no_el_hazlo_a_mano(
    secretos: str,
) -> None:
    texto = spec_state.why_not_public(secretos)
    assert "`menairos spec secretos --anotar`" in texto
    assert "proyecto.visibilidad = «privado»" in texto
    assert "a mano" not in texto
    assert f"mvp.secretos = {secretos}" in texto


# ── Solo se anota el resultado del MVP del estado ───────────────────────────


def test_anotar_la_ruta_de_otro_repo_se_rechaza_y_no_escribe(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, tmp_path: Path
) -> None:
    """Un repo limpio cualquiera no puede dejar `limpio` el estado de otro MVP."""
    mvp = _repo(gitleaks, tmp_path / "mvp")
    otro = _repo(gitleaks, tmp_path / "otro")
    _estado(mvp, spec_state.WITH_FINDINGS)
    antes = (mvp / ESTADO).read_bytes()
    _con_respuesta(gitleaks, otro, 0)
    codigo, fuera, error = _anotar(capsys, str(otro), "--raiz", str(mvp))
    assert (codigo, fuera) == (2, "")
    assert "no es el MVP del estado (.)" in error
    assert (mvp / ESTADO).read_bytes() == antes


def test_anotar_la_ruta_del_propio_mvp_dada_a_mano_vale(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, tmp_path: Path
) -> None:
    mvp = _repo(gitleaks, tmp_path / "mvp")
    _estado(mvp, spec_state.WITH_FINDINGS)
    _con_respuesta(gitleaks, mvp, 0)
    assert _anotar(capsys, str(mvp), "--raiz", str(mvp))[0] == 0
    assert spec_state.read(mvp).mvp.secrets == "limpio"  # type: ignore[union-attr]


def test_un_origen_de_otro_usuario_no_se_adivina_y_pide_la_ruta(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, tmp_path: Path
) -> None:
    proyecto = tmp_path / "especificacion"
    proyecto.mkdir()
    _estado(proyecto, spec_state.WITH_FINDINGS, origen="~otro/mvp")
    antes = (proyecto / ESTADO).read_bytes()
    codigo, _, error = _anotar(capsys, "--raiz", str(proyecto))
    assert codigo == 2
    assert "carpeta de otro usuario (~otro/mvp)" in error and "da la ruta" in error
    assert (proyecto / ESTADO).read_bytes() == antes
    # Con la ruta explícita, se anota: no hay origen con el que compararla.
    mvp = _repo(gitleaks, tmp_path / "mvp-de-ana")
    _con_respuesta(gitleaks, mvp, 0)
    assert _anotar(capsys, str(mvp), "--raiz", str(proyecto))[0] == 0
    assert spec_state.read(proyecto).mvp.secrets == "limpio"  # type: ignore[union-attr]


def test_mvp_path_de_otro_usuario_es_un_error(tmp_path: Path) -> None:
    for origen in ("~otro", "~otro/mvp"):
        with pytest.raises(spec_state.StateError, match="otro usuario"):
            spec_state.mvp_path(Mvp(origen), tmp_path, tmp_path / "casa")
