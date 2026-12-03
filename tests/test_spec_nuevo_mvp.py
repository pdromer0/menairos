"""Tests de `menairos spec nuevo --mvp` y `--evolucionar` (T-16, hito-0.md 4.2 y 4.4).

El git es el de verdad, dentro de tmp_path y con la configuración del doble de
sistema; gitleaks es un doble (el de verdad lo prueba test_spec_secretos). El MVP
de ejemplo está en tests/data/mvp_ejemplo. Datos sintéticos.
"""

import json
import shutil
from pathlib import Path

import pytest
from ayuda_entorno import foto
from doble_sistema import FakeSystem
from test_spec_secretos import _informe, _orden

from menairos import spec_new, spec_state
from menairos.cli import main
from menairos.spec_validation import validate_spec

DATOS = Path(__file__).parent / "data" / "mvp_ejemplo"
GITLEAKS = "/usr/bin/gitleaks"
FICHEROS = {
    "menairos.toml",
    "docs/producto.md",
    "docs/diseno.md",
    "docs/hitos.md",
    "docs/abiertas.md",
    "docs/inventario-mvp.md",
    "docs/decisiones/README.md",
    "docs/specs/hito-1.md",
    "docs/specs/hito-1.tareas.yaml",
    ".menairos/estado-spec.toml",
}
ORIGINALES = {"README.md", "vasos.py", "almacen.py"}


def _git(doble: FakeSystem, carpeta: Path, *argumentos: str) -> str:
    hecho = doble.run(["git", *argumentos], carpeta)
    assert hecho.code == 0, hecho.err
    return hecho.out


def _nuevo(
    capsys: pytest.CaptureFixture[str], *argumentos: str
) -> tuple[int, str, str]:
    codigo = main(["spec", "nuevo", *argumentos])
    fuera = capsys.readouterr()
    return codigo, fuera.out, fuera.err


def _ficheros(carpeta: Path) -> set[str]:
    return {
        p.relative_to(carpeta).as_posix()
        for p in carpeta.rglob("*")
        if p.is_file() and ".git" not in p.relative_to(carpeta).parts
    }


@pytest.fixture
def mvp(doble_sistema: FakeSystem, tmp_path: Path) -> Path:
    """El MVP de ejemplo como repo de git con un commit."""
    carpeta = tmp_path / "origen" / "agua"
    shutil.copytree(DATOS / "mvp", carpeta)
    _git(doble_sistema, carpeta, "init", "-q", "-b", "main")
    _git(doble_sistema, carpeta, "add", "--", ".")
    _git(doble_sistema, carpeta, "commit", "-q", "-m", "el MVP")
    return carpeta


@pytest.fixture
def gitleaks(doble_sistema: FakeSystem) -> FakeSystem:
    doble_sistema.install("gitleaks")
    doble_sistema.programs[GITLEAKS] = GITLEAKS
    return doble_sistema


def _limpio(doble: FakeSystem, raiz: Path) -> None:
    doble.answer(_orden(GITLEAKS, raiz))


def _con_clave(doble: FakeSystem, raiz: Path) -> None:
    doble.answer(_orden(GITLEAKS, raiz), code=42, out=_informe())


@pytest.fixture
def destino(tmp_path: Path) -> Path:
    carpeta = tmp_path / "proyectos"
    carpeta.mkdir()
    return carpeta


def _llamadas_a_gitleaks(doble: FakeSystem) -> list[tuple[str, ...]]:
    return [argv for argv, _ in doble.calls if argv[0] == GITLEAKS]


# ── Carpeta nueva: --mvp RUTA ───────────────────────────────────────────────


def test_desde_un_mvp_crea_la_carpeta_con_el_inventario_y_el_estado(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path, destino: Path
) -> None:
    _limpio(gitleaks, mvp)
    codigo, fuera, error = _nuevo(
        capsys, "producto-agua", "--mvp", str(mvp), "--en", str(destino)
    )
    assert (codigo, error) == (0, "")
    carpeta = destino / "producto-agua"
    assert _ficheros(carpeta) == FICHEROS | {".gitignore"}  # #58; no al evolucionar
    assert "gitleaks: sin hallazgos en toda la historia (1 commits)." in fuera
    assert "docs/inventario-mvp.md está por rellenar" in fuera
    estado = spec_state.read(carpeta)
    assert estado.mvp == spec_state.Mvp(
        str(mvp.resolve()), spec_state.NEW, spec_state.CLEAN
    )
    assert estado.current == 1
    assert _git(gitleaks, carpeta, "log", "--format=%s").splitlines() == [
        spec_new.MVP_FIRST_COMMIT
    ]
    assert _git(gitleaks, carpeta, "status", "--porcelain") == ""


def test_el_mvp_no_se_toca(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path, destino: Path
) -> None:
    _limpio(gitleaks, mvp)
    antes = foto(mvp)
    assert _nuevo(capsys, "otro", "--mvp", str(mvp), "--en", str(destino))[0] == 0
    assert foto(mvp) == antes


def test_el_inventario_nuevo_es_la_plantilla_con_el_nombre_del_proyecto(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path, destino: Path
) -> None:
    _limpio(gitleaks, mvp)
    _nuevo(capsys, "producto-agua", "--mvp", str(mvp), "--en", str(destino))
    texto = (destino / "producto-agua/docs/inventario-mvp.md").read_text("utf-8")
    assert texto.startswith("# producto-agua — inventario del MVP\n")
    assert "{{" not in texto
    assert "## Funcionalidades" in texto


def test_el_inventario_sin_rellenar_es_e14_en_spec_validar(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path, destino: Path
) -> None:
    _limpio(gitleaks, mvp)
    _nuevo(capsys, "producto-agua", "--mvp", str(mvp), "--en", str(destino))
    errores = validate_spec(destino / "producto-agua", 1).errors
    e14 = [e for e in errores if e.code == "E14"]
    assert [e.message[:32] for e in e14] == ["el inventario no tiene ningún el"]


def test_con_claves_en_la_historia_lo_anota_y_lo_dice_pero_crea(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path, destino: Path
) -> None:
    _con_clave(gitleaks, mvp)
    codigo, fuera, error = _nuevo(
        capsys, "producto-agua", "--mvp", str(mvp), "--en", str(destino)
    )
    assert (codigo, error) == (0, "")
    assert "gitleaks: 1 hallazgo(s) en la historia" in fuera
    assert "hay que limpiarla antes de hacerlo público" in fuera
    estado = spec_state.read(destino / "producto-agua")
    assert estado.mvp is not None and estado.mvp.scan == spec_state.WITH_FINDINGS
    for secreto in ("REDACTED", "Fulana", "example.invalid"):
        assert secreto not in fuera


def test_si_gitleaks_no_puede_ejecutarse_no_se_escribe_nada(
    capsys: pytest.CaptureFixture[str],
    doble_sistema: FakeSystem,
    mvp: Path,
    destino: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("PRE_COMMIT_HOME", str(tmp_path / "sin-cache"))
    codigo, fuera, error = _nuevo(
        capsys, "producto-agua", "--mvp", str(mvp), "--en", str(destino)
    )
    assert (codigo, fuera) == (2, "")
    assert "gitleaks no está instalado" in error
    assert not (destino / "producto-agua").exists()


def test_sin_secretos_no_lanza_gitleaks_y_lo_anota(
    capsys: pytest.CaptureFixture[str],
    doble_sistema: FakeSystem,
    mvp: Path,
    destino: Path,
) -> None:
    codigo, fuera, _ = _nuevo(
        capsys,
        "producto-agua",
        "--mvp",
        str(mvp),
        "--sin-secretos",
        "--en",
        str(destino),
    )
    assert codigo == 0
    assert "gitleaks: sin comprobar (--sin-secretos)." in fuera
    estado = spec_state.read(destino / "producto-agua")
    assert estado.mvp is not None and estado.mvp.scan == spec_state.NOT_CHECKED
    assert _llamadas_a_gitleaks(doble_sistema) == []


def test_sin_secretos_vale_con_un_mvp_sin_git_si_se_crea_una_carpeta_nueva(
    capsys: pytest.CaptureFixture[str],
    doble_sistema: FakeSystem,
    tmp_path: Path,
    destino: Path,
) -> None:
    sin_git = tmp_path / "suelto"
    shutil.copytree(DATOS / "mvp", sin_git)
    codigo, _, _ = _nuevo(
        capsys,
        "producto",
        "--mvp",
        str(sin_git),
        "--sin-secretos",
        "--en",
        str(destino),
    )
    assert codigo == 0


def test_un_mvp_sin_git_pide_git_si_se_escanea(
    capsys: pytest.CaptureFixture[str],
    doble_sistema: FakeSystem,
    tmp_path: Path,
    destino: Path,
) -> None:
    sin_git = tmp_path / "suelto"
    shutil.copytree(DATOS / "mvp", sin_git)
    codigo, _, error = _nuevo(
        capsys, "producto", "--mvp", str(sin_git), "--en", str(destino)
    )
    assert codigo == 2
    assert "no es un repo de git" in error
    assert not (destino / "producto").exists()


@pytest.mark.parametrize(
    "ruta", ["https://example.invalid/a/b.git", "git@example.invalid:a/b.git"]
)
def test_un_repo_remoto_se_rechaza_con_la_orden_de_clonarlo(
    capsys: pytest.CaptureFixture[str],
    doble_sistema: FakeSystem,
    destino: Path,
    ruta: str,
) -> None:
    codigo, _, error = _nuevo(capsys, "producto", "--mvp", ruta, "--en", str(destino))
    assert codigo == 2
    assert "es un repo remoto: clónalo antes" in error


def test_un_mvp_que_no_existe_o_es_un_fichero(
    capsys: pytest.CaptureFixture[str],
    doble_sistema: FakeSystem,
    tmp_path: Path,
    destino: Path,
) -> None:
    (tmp_path / "f.txt").write_text("x", encoding="utf-8")
    for ruta in (tmp_path / "nada", tmp_path / "f.txt"):
        codigo, _, error = _nuevo(
            capsys, "producto", "--mvp", str(ruta), "--en", str(destino)
        )
        assert codigo == 2
        assert "no existe o no es una carpeta" in error


def test_la_carpeta_nueva_que_ya_existe_no_se_sobrescribe(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path, destino: Path
) -> None:
    _limpio(gitleaks, mvp)
    (destino / "producto").mkdir()
    codigo, _, error = _nuevo(
        capsys, "producto", "--mvp", str(mvp), "--en", str(destino)
    )
    assert codigo == 2
    assert "ya existe: no se sobrescribe" in error
    assert list((destino / "producto").iterdir()) == []


def test_el_estado_dice_el_modo_mvp_en_spec_estado(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path, destino: Path
) -> None:
    _limpio(gitleaks, mvp)
    _nuevo(capsys, "producto-agua", "--mvp", str(mvp), "--en", str(destino))
    codigo = main(
        ["spec", "estado", "--json", "--raiz", str(destino / "producto-agua")]
    )
    datos = json.loads(capsys.readouterr().out)
    assert codigo == 0
    assert datos["mvp"] == {
        "origen": str(mvp.resolve()),
        "destino": "nuevo",
        "secretos": "limpio",
    }


# ── En el repo del MVP: --evolucionar ───────────────────────────────────────


def test_evolucionar_anade_el_esqueleto_al_repo_con_un_commit_encima(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path
) -> None:
    _limpio(gitleaks, mvp)
    antes = _git(gitleaks, mvp, "rev-parse", "HEAD").strip()
    codigo, fuera, error = _nuevo(capsys, "--mvp", str(mvp), "--evolucionar")
    assert (codigo, error) == (0, "")
    assert "Añadido el esqueleto de la especificación al repo del MVP" in fuera
    assert _ficheros(mvp) == FICHEROS | ORIGINALES
    assert _git(gitleaks, mvp, "rev-parse", "HEAD~1").strip() == antes
    assert _git(gitleaks, mvp, "log", "-1", "--format=%s").strip() == (
        spec_new.MVP_FIRST_COMMIT
    )
    assert _git(gitleaks, mvp, "status", "--porcelain") == ""
    assert _git(gitleaks, mvp, "branch", "--show-current").strip() == "main"
    estado = spec_state.read(mvp)
    assert estado.mvp == spec_state.Mvp(".", spec_state.EVOLVE, spec_state.CLEAN)


def test_evolucionar_no_cambia_ni_un_fichero_del_mvp(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path
) -> None:
    _limpio(gitleaks, mvp)
    antes = {n: foto(mvp)[n] for n in ORIGINALES}
    _nuevo(capsys, "--mvp", str(mvp), "--evolucionar")
    despues = foto(mvp)
    assert {n: despues[n] for n in ORIGINALES} == antes


def test_evolucionar_toma_el_nombre_de_la_carpeta_o_el_que_se_da(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path, tmp_path: Path
) -> None:
    _limpio(gitleaks, mvp)
    _nuevo(capsys, "--mvp", str(mvp), "--evolucionar")
    assert 'nombre = "agua"' in (mvp / "menairos.toml").read_text("utf-8")

    otro = tmp_path / "otro" / "mvp"
    shutil.copytree(mvp.parent / "agua", otro)  # con el esqueleto ya añadido
    for ruta in ("menairos.toml", "docs", ".menairos"):
        destino = otro / ruta
        shutil.rmtree(destino) if destino.is_dir() else destino.unlink()
    _git(gitleaks, otro, "add", "-A")
    _git(gitleaks, otro, "commit", "-q", "-m", "quita el esqueleto")
    _limpio(gitleaks, otro)
    assert _nuevo(capsys, "mi-producto", "--mvp", str(otro), "--evolucionar")[0] == 0
    assert 'nombre = "mi-producto"' in (otro / "menairos.toml").read_text("utf-8")


def test_evolucionar_con_claves_lo_anota(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path
) -> None:
    _con_clave(gitleaks, mvp)
    codigo, fuera, _ = _nuevo(capsys, "--mvp", str(mvp), "--evolucionar")
    assert codigo == 0
    assert "gitleaks: 1 hallazgo(s)" in fuera
    estado = spec_state.read(mvp)
    assert estado.mvp is not None and estado.mvp.scan == spec_state.WITH_FINDINGS


def test_evolucionar_con_el_arbol_sucio_no_escribe_nada(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path
) -> None:
    _limpio(gitleaks, mvp)
    (mvp / "nuevo.txt").write_text("sin commit\n", encoding="utf-8")
    (mvp / "vasos.py").write_text("# cambiado\n", encoding="utf-8")
    antes = foto(mvp)
    codigo, fuera, error = _nuevo(capsys, "--mvp", str(mvp), "--evolucionar")
    assert (codigo, fuera) == (2, "")
    assert "tiene cambios sin commit (" in error
    assert "nuevo.txt" in error and "vasos.py" in error
    assert foto(mvp) == antes


def test_evolucionar_no_sobrescribe_y_lista_todos_los_choques(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path
) -> None:
    _limpio(gitleaks, mvp)
    (mvp / "docs").mkdir()
    (mvp / "docs/producto.md").write_text("# lo mío\n", encoding="utf-8")
    (mvp / "menairos.toml").write_text("# lo mío\n", encoding="utf-8")
    _git(gitleaks, mvp, "add", "-A")
    _git(gitleaks, mvp, "commit", "-q", "-m", "ya tenía documentos")
    antes = foto(mvp)
    codigo, _, error = _nuevo(capsys, "--mvp", str(mvp), "--evolucionar")
    assert codigo == 2
    assert "«menairos.toml», «docs/producto.md»" in error
    assert "no se sobrescribe nada" in error
    assert foto(mvp) == antes


def test_evolucionar_una_subcarpeta_de_un_repo_no_vale(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path
) -> None:
    (mvp / "src").mkdir()
    (mvp / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    _git(gitleaks, mvp, "add", "-A")
    _git(gitleaks, mvp, "commit", "-q", "-m", "src")
    codigo, _, error = _nuevo(capsys, "--mvp", str(mvp / "src"), "--evolucionar")
    assert codigo == 2
    assert "no es su raíz" in error or "no es la raíz de un repo" in error


def test_evolucionar_con_la_head_suelta_pide_una_rama(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path
) -> None:
    _limpio(gitleaks, mvp)
    _git(gitleaks, mvp, "checkout", "-q", "--detach")
    antes = foto(mvp)
    codigo, _, error = _nuevo(capsys, "--mvp", str(mvp), "--evolucionar")
    assert codigo == 2
    assert "la HEAD suelta: ponte en una rama" in error
    assert {n for n in foto(mvp) if not n.startswith(".git/")} == set(
        n for n in antes if not n.startswith(".git/")
    )


def test_evolucionar_sin_identidad_de_git_deja_los_ficheros_y_dice_como_seguir(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path
) -> None:
    _limpio(gitleaks, mvp)
    gitleaks.git_config.write_text("[user]\n\tuseConfigOnly = true\n", encoding="utf-8")
    codigo, fuera, error = _nuevo(capsys, "--mvp", str(mvp), "--evolucionar")
    assert (codigo, fuera) == (1, "")
    assert "tiene los ficheros del esqueleto sin commit" in error
    assert f"haz el commit a mano: {spec_new.MVP_FIRST_COMMIT}" in error
    assert _ficheros(mvp) == FICHEROS | ORIGINALES


def test_si_falla_la_escritura_se_deshace_todo(
    capsys: pytest.CaptureFixture[str],
    gitleaks: FakeSystem,
    mvp: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _limpio(gitleaks, mvp)
    antes = foto(mvp)

    def falla(raiz: Path, estado: spec_state.State) -> None:
        raise spec_state.StateError("no se puede escribir el estado")

    monkeypatch.setattr(spec_state, "write", falla)
    codigo, _, error = _nuevo(capsys, "--mvp", str(mvp), "--evolucionar")
    assert codigo == 2
    assert "se deshizo lo escrito y el repo queda como estaba" in error
    assert foto(mvp) == antes
    assert not (mvp / "docs").exists() and not (mvp / ".menairos").exists()


def test_evolucionar_un_repo_sin_commits_se_rechaza(
    capsys: pytest.CaptureFixture[str], doble_sistema: FakeSystem, tmp_path: Path
) -> None:
    vacio = tmp_path / "vacio"
    vacio.mkdir()
    _git(doble_sistema, vacio, "init", "-q", "-b", "main")
    codigo, _, error = _nuevo(
        capsys, "--mvp", str(vacio), "--evolucionar", "--sin-secretos"
    )
    assert codigo == 2
    assert "no tiene ningún commit" in error


# ── Combinaciones de argumentos ─────────────────────────────────────────────


@pytest.mark.parametrize(
    ("argumentos", "frase"),
    [
        (["x", "--evolucionar"], "--evolucionar solo va con --mvp"),
        (["x", "--sin-secretos"], "--sin-secretos solo va con --mvp"),
        (["--mvp", "m"], "falta NOMBRE: la carpeta nueva de la especificación"),
        (
            ["--mvp", "m", "--evolucionar", "--en", "c"],
            "--en no va con --evolucionar",
        ),
    ],
)
def test_las_combinaciones_que_no_valen_dan_su_motivo(
    capsys: pytest.CaptureFixture[str], argumentos: list[str], frase: str
) -> None:
    codigo, fuera, error = _nuevo(capsys, *argumentos)
    assert (codigo, fuera) == (2, "")
    assert frase in error


# ── El estado no lleva el nombre de usuario ─────────────────────────────────


def test_el_origen_bajo_la_carpeta_personal_se_escribe_con_tilde(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, destino: Path
) -> None:
    """El estado se versiona y acaba publicado: sin «/home/usuario»."""
    casa = gitleaks.home()
    carpeta = casa / "proyectos" / "agua"
    shutil.copytree(DATOS / "mvp", carpeta)
    _git(gitleaks, carpeta, "init", "-q", "-b", "main")
    _git(gitleaks, carpeta, "add", "--", ".")
    _git(gitleaks, carpeta, "commit", "-q", "-m", "el MVP")
    _limpio(gitleaks, carpeta)
    assert _nuevo(capsys, "otro", "--mvp", str(carpeta), "--en", str(destino))[0] == 0
    estado = spec_state.read(destino / "otro")
    assert estado.mvp is not None and estado.mvp.origin == "~/proyectos/agua"
    texto = (destino / "otro" / spec_state.STATE_FILE).read_text("utf-8")
    assert str(casa) not in texto


def test_evolucionar_escribe_el_punto_y_ninguna_ruta(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path
) -> None:
    _limpio(gitleaks, mvp)
    _nuevo(capsys, "--mvp", str(mvp), "--evolucionar")
    texto = (mvp / spec_state.STATE_FILE).read_text("utf-8")
    assert 'origen = "."' in texto
    assert str(mvp.parent) not in texto and str(mvp) not in texto


def test_origen_de_la_propia_carpeta_personal_y_de_fuera_de_ella(
    tmp_path: Path,
) -> None:
    casa = tmp_path / "casa"
    assert spec_new._shown_origin(casa, casa) == "~"  # pyright: ignore[reportPrivateUsage]
    fuera = tmp_path / "otro" / "mvp"
    assert spec_new._shown_origin(fuera, casa) == str(fuera)  # pyright: ignore[reportPrivateUsage]


def test_evolucionar_un_repo_con_nombre_no_valido_pide_nombre(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, tmp_path: Path
) -> None:
    carpeta = tmp_path / "mi mvp"
    shutil.copytree(DATOS / "mvp", carpeta)
    _git(gitleaks, carpeta, "init", "-q", "-b", "main")
    _git(gitleaks, carpeta, "add", "--", ".")
    _git(gitleaks, carpeta, "commit", "-q", "-m", "el MVP")
    _limpio(gitleaks, carpeta)
    codigo, _, error = _nuevo(capsys, "--mvp", str(carpeta), "--evolucionar")
    assert codigo == 2
    assert "«mi mvp» no es un nombre válido" in error
    assert error.rstrip().endswith("; dalo con NOMBRE")
    assert _nuevo(capsys, "mi-mvp", "--mvp", str(carpeta), "--evolucionar")[0] == 0


# ── Lo que se comprueba antes del escaneo y lo que dijo la revisión ─────────


def test_la_carpeta_nueva_no_puede_ir_dentro_del_mvp(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path
) -> None:
    """Dejaría el repo del MVP sucio, con otro repo dentro; y no se escanea antes."""
    antes = foto(mvp)
    codigo, fuera, error = _nuevo(
        capsys, "producto", "--mvp", str(mvp), "--en", str(mvp)
    )
    assert (codigo, fuera) == (2, "")
    assert "quedaría dentro del MVP" in error
    assert _llamadas_a_gitleaks(gitleaks) == []
    assert foto(mvp) == antes and not (mvp / "producto").exists()


@pytest.mark.parametrize(
    ("argumentos", "frase"),
    [
        (["mal nombre"], "no es un nombre válido"),
        (["otro", "--en", "no-existe"], "no existe"),
    ],
)
def test_lo_barato_se_comprueba_antes_del_escaneo(
    capsys: pytest.CaptureFixture[str],
    gitleaks: FakeSystem,
    mvp: Path,
    argumentos: list[str],
    frase: str,
) -> None:
    codigo, _, error = _nuevo(capsys, *argumentos, "--mvp", str(mvp))
    assert codigo == 2 and frase in error
    assert _llamadas_a_gitleaks(gitleaks) == []


def test_la_carpeta_que_ya_existe_no_lanza_el_escaneo(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path, destino: Path
) -> None:
    (destino / "producto").mkdir()
    assert _nuevo(capsys, "producto", "--mvp", str(mvp), "--en", str(destino))[0] == 2
    assert _llamadas_a_gitleaks(gitleaks) == []


def test_un_origen_que_el_estado_no_acepta_se_dice_antes_de_crear_nada(
    capsys: pytest.CaptureFixture[str],
    doble_sistema: FakeSystem,
    tmp_path: Path,
    destino: Path,
) -> None:
    raro = tmp_path / "a\nb"
    shutil.copytree(DATOS / "mvp", raro)
    codigo, _, error = _nuevo(
        capsys, "producto", "--mvp", str(raro), "--en", str(destino)
    )
    assert codigo == 2
    assert "el estado del modo MVP no vale" in error and "saltos de línea" in error
    assert not (destino / "producto").exists()


@pytest.mark.parametrize(
    ("ruta", "esperado"),
    [
        ("/mnt/c/Users/ana/mvp", "~otro/mvp"),
        ("/mnt/d/Users/ana", "~otro"),
        ("/Users/ana/proyectos/mvp", "~otro/proyectos/mvp"),
        ("/home/otra/mvp", "~otro/mvp"),
        ("/srv/mvp", "/srv/mvp"),
        ("/mnt/c/datos/mvp", "/mnt/c/datos/mvp"),
    ],
)
def test_el_origen_fuera_de_mi_carpeta_tampoco_lleva_un_nombre_de_usuario(
    ruta: str, esperado: str, tmp_path: Path
) -> None:
    casa = tmp_path / "casa"
    assert spec_new._shown_origin(Path(ruta), casa) == esperado  # pyright: ignore[reportPrivateUsage]


def test_evolucionar_con_el_esqueleto_en_el_gitignore_no_escribe_nada(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path
) -> None:
    (mvp / ".gitignore").write_text("docs/\n.menairos/\n", encoding="utf-8")
    _git(gitleaks, mvp, "add", "--", ".gitignore")
    _git(gitleaks, mvp, "commit", "-q", "-m", "ignora docs")
    _limpio(gitleaks, mvp)
    antes = foto(mvp)
    codigo, fuera, error = _nuevo(capsys, "--mvp", str(mvp), "--evolucionar")
    assert (codigo, fuera) == (2, "")
    assert "el .gitignore del MVP excluye" in error
    assert "«.menairos/estado-spec.toml»" in error and "«docs/producto.md»" in error
    assert foto(mvp) == antes


def test_create_valida_el_estado_antes_de_crear_la_carpeta(
    doble_sistema: FakeSystem, destino: Path
) -> None:
    """También llamado directamente: un estado malo no deja una carpeta a medias."""
    malo = spec_state.Mvp("a\nb", spec_state.NEW, spec_state.CLEAN)
    with pytest.raises(spec_new.UsageError, match="el estado del modo MVP no vale"):
        spec_new.create("producto", destino, mvp=malo)
    assert not (destino / "producto").exists()


# ── Un escaneo que no es fiable no es «limpio» ──────────────────────────────


@pytest.mark.parametrize("nombre", [".gitleaksignore", ".gitleaks.toml"])
def test_un_archivo_de_ignorados_deja_el_estado_en_no_comprobado(
    capsys: pytest.CaptureFixture[str],
    gitleaks: FakeSystem,
    mvp: Path,
    destino: Path,
    nombre: str,
) -> None:
    (mvp / nombre).write_text("", encoding="utf-8")
    _git(gitleaks, mvp, "add", "--", nombre)
    _git(gitleaks, mvp, "commit", "-q", "-m", "ignorados")
    _limpio(gitleaks, mvp)
    codigo, fuera, _ = _nuevo(
        capsys, "producto", "--mvp", str(mvp), "--en", str(destino)
    )
    assert codigo == 0
    assert "sin hallazgos en 2 commits, pero el resultado no es fiable" in fuera
    assert "queda «no_comprobado»" in fuera
    assert f"Aviso: el MVP tiene {nombre}" in fuera
    estado = spec_state.read(destino / "producto")
    assert estado.mvp is not None and estado.mvp.scan == spec_state.NOT_CHECKED
    assert spec_state.public_blocker(destino / "producto") == "no_comprobado"


def test_un_clon_superficial_deja_el_estado_en_no_comprobado(
    capsys: pytest.CaptureFixture[str],
    gitleaks: FakeSystem,
    mvp: Path,
    destino: Path,
    tmp_path: Path,
) -> None:
    (mvp / "otro.txt").write_text("x\n", encoding="utf-8")
    _git(gitleaks, mvp, "add", "--", "otro.txt")
    _git(gitleaks, mvp, "commit", "-q", "-m", "segundo")
    clon = tmp_path / "clon" / "agua"
    clon.parent.mkdir()
    _git(gitleaks, tmp_path, "clone", "-q", "--depth", "1", f"file://{mvp}", str(clon))
    _limpio(gitleaks, clon)
    codigo, _, _ = _nuevo(capsys, "producto", "--mvp", str(clon), "--en", str(destino))
    assert codigo == 0
    estado = spec_state.read(destino / "producto")
    assert estado.mvp is not None and estado.mvp.scan == spec_state.NOT_CHECKED


def test_con_claves_y_archivo_de_ignorados_gana_con_hallazgos(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path, destino: Path
) -> None:
    (mvp / ".gitleaksignore").write_text("", encoding="utf-8")
    _git(gitleaks, mvp, "add", "--", ".gitleaksignore")
    _git(gitleaks, mvp, "commit", "-q", "-m", "ignorados")
    _con_clave(gitleaks, mvp)
    assert _nuevo(capsys, "producto", "--mvp", str(mvp), "--en", str(destino))[0] == 0
    estado = spec_state.read(destino / "producto")
    assert estado.mvp is not None and estado.mvp.scan == spec_state.WITH_FINDINGS


def test_sin_secretos_tambien_bloquea_lo_publico(
    capsys: pytest.CaptureFixture[str],
    doble_sistema: FakeSystem,
    mvp: Path,
    destino: Path,
) -> None:
    """`--sin-secretos` es «solo si será privado»: ahora la CLI lo hace cumplir."""
    _nuevo(
        capsys, "producto", "--mvp", str(mvp), "--sin-secretos", "--en", str(destino)
    )
    assert spec_state.public_blocker(destino / "producto") == "no_comprobado"


def test_un_nombre_dado_que_no_vale_no_dice_que_se_de(
    capsys: pytest.CaptureFixture[str], gitleaks: FakeSystem, mvp: Path
) -> None:
    _limpio(gitleaks, mvp)
    codigo, _, error = _nuevo(capsys, "mal nombre", "--mvp", str(mvp), "--evolucionar")
    assert codigo == 2
    assert "«mal nombre» no es un nombre válido" in error
    assert "dalo con NOMBRE" not in error


def test_un_fichero_a_medio_escribir_tambien_se_deshace(
    capsys: pytest.CaptureFixture[str],
    gitleaks: FakeSystem,
    mvp: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _limpio(gitleaks, mvp)
    antes = foto(mvp)
    escribir = Path.write_text

    def a_medias(self: Path, text: str, *args: object, **kwargs: object) -> int:
        if self.name == "producto.md":
            escribir(self, text[:5], encoding="utf-8")  # queda un trozo
            raise OSError(28, "No space left on device")
        return escribir(self, text, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "write_text", a_medias)
    codigo, _, error = _nuevo(capsys, "--mvp", str(mvp), "--evolucionar")
    assert codigo == 2 and "se deshizo lo escrito" in error
    monkeypatch.setattr(Path, "write_text", escribir)
    assert foto(mvp) == antes
    assert not (mvp / "docs").exists() and not (mvp / "menairos.toml").exists()
