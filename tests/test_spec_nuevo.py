"""Tests de `menairos spec nuevo` (T-15, hito-0.md 4.2 y 4.4).

El git es el de verdad, dentro de tmp_path y con la configuración del doble de
sistema (sin la de la máquina). Datos sintéticos.
"""

import json
import tomllib
from datetime import date
from pathlib import Path

import pytest
from doble_sistema import FakeSystem

from menairos import __version__, spec_new, spec_state
from menairos.cli import main
from menairos.schemas import validate
from menairos.spec_validation import validate_spec

FICHEROS = {
    "menairos.toml",
    "docs/producto.md",
    "docs/diseno.md",
    "docs/hitos.md",
    "docs/abiertas.md",
    "docs/decisiones/README.md",
    "docs/specs/hito-1.md",
    "docs/specs/hito-1.tareas.yaml",
    ".menairos/estado-spec.toml",
    ".gitignore",
}


def _git(carpeta: Path, doble: FakeSystem, *argumentos: str) -> str:
    resultado = doble.run(["git", *argumentos], carpeta)
    assert resultado.code == 0, resultado.err
    return resultado.out


def _nuevo(
    capsys: pytest.CaptureFixture[str], *argumentos: str
) -> tuple[int, str, str]:
    codigo = main(["spec", "nuevo", *argumentos])
    fuera = capsys.readouterr()
    return codigo, fuera.out, fuera.err


@pytest.fixture
def donde(tmp_path: Path) -> Path:
    carpeta = tmp_path / "proyectos"
    carpeta.mkdir()
    return carpeta


def _ficheros(carpeta: Path) -> set[str]:
    return {
        p.relative_to(carpeta).as_posix()
        for p in carpeta.rglob("*")
        if p.is_file() and ".git" not in p.relative_to(carpeta).parts
    }


# ── Lo que crea ─────────────────────────────────────────────────────────────


def test_crea_la_carpeta_con_git_el_esqueleto_y_el_primer_commit(
    capsys: pytest.CaptureFixture[str], doble_sistema: FakeSystem, donde: Path
) -> None:
    codigo, fuera, error = _nuevo(capsys, "mi-app", "--en", str(donde))
    carpeta = donde / "mi-app"
    assert (codigo, error) == (0, "")
    assert f"Creada la especificación «mi-app» en {carpeta.resolve()}" in fuera
    assert "10 ficheros" in fuera
    assert _ficheros(carpeta) == FICHEROS
    assert (
        _git(carpeta, doble_sistema, "symbolic-ref", "--short", "HEAD").strip()
        == "main"
    )
    assert _git(carpeta, doble_sistema, "log", "--format=%s").splitlines() == [
        spec_new.FIRST_COMMIT
    ]
    assert _git(carpeta, doble_sistema, "status", "--porcelain") == ""
    versionados = set(_git(carpeta, doble_sistema, "ls-files").split())
    assert versionados == FICHEROS


def test_la_cache_de_menairos_no_entra_en_los_commits(
    capsys: pytest.CaptureFixture[str], doble_sistema: FakeSystem, donde: Path
) -> None:
    """#58: antes de /preparar-entorno, .cache/menairos entraba en dos commits."""
    _nuevo(capsys, "mi-app", "--en", str(donde))
    carpeta = donde / "mi-app"
    assert (carpeta / ".gitignore").read_text(encoding="utf-8") == ".cache/\n"
    (carpeta / ".cache" / "menairos").mkdir(parents=True)
    (carpeta / ".cache" / "menairos" / "plan-1").write_text("x\n", encoding="utf-8")
    assert _git(carpeta, doble_sistema, "status", "--porcelain") == ""


def test_el_borrador_de_menairos_toml_es_valido(
    capsys: pytest.CaptureFixture[str], doble_sistema: FakeSystem, donde: Path
) -> None:
    _nuevo(capsys, "mi-app", "--en", str(donde))
    datos = tomllib.loads((donde / "mi-app/menairos.toml").read_text(encoding="utf-8"))
    assert validate("menairos", datos) == []
    assert datos == {
        "menairos": {"version": spec_new.semver(__version__)},
        "proyecto": {"nombre": "mi-app", "repo": "pendiente/mi-app"},
        "stack": {"plantillas": ["base"]},
    }


def test_con_repo_lo_escribe(
    capsys: pytest.CaptureFixture[str], doble_sistema: FakeSystem, donde: Path
) -> None:
    _nuevo(capsys, "mi-app", "--repo", "pdromer0/mi-app", "--en", str(donde))
    datos = tomllib.loads((donde / "mi-app/menairos.toml").read_text(encoding="utf-8"))
    assert datos["proyecto"]["repo"] == "pdromer0/mi-app"


def test_el_estado_empieza_en_la_fase_1(
    capsys: pytest.CaptureFixture[str], doble_sistema: FakeSystem, donde: Path
) -> None:
    _nuevo(capsys, "mi-app", "--en", str(donde))
    assert spec_state.read(donde / "mi-app") == spec_state.new_state()
    main(["spec", "estado", "--json", "--raiz", str(donde / "mi-app")])
    assert json.loads(capsys.readouterr().out)["fase_actual"] == 1


def test_los_documentos_llevan_el_nombre_la_fecha_y_el_hito_1(
    doble_sistema: FakeSystem, donde: Path
) -> None:
    spec_new.create("mi-app", donde, today=date(2026, 11, 30))
    producto = (donde / "mi-app/docs/producto.md").read_text(encoding="utf-8")
    assert producto.startswith("# mi-app — producto\n")
    assert "borrador (2026-11-30)" in producto
    hitos = (donde / "mi-app/docs/hitos.md").read_text(encoding="utf-8")
    assert "## Hito 1 — Primer hito" in hitos
    tareas = (donde / "mi-app/docs/specs/hito-1.tareas.yaml").read_text(
        encoding="utf-8"
    )
    assert 'hito: 1\ntitulo: "Primer hito"\ntareas: []' in tareas
    for fichero in FICHEROS:
        assert "{{" not in (donde / "mi-app" / fichero).read_text(encoding="utf-8")


def test_el_esqueleto_solo_falla_en_lo_que_las_fases_tienen_que_escribir(
    doble_sistema: FakeSystem, donde: Path
) -> None:
    spec_new.create("mi-app", donde)
    informe = validate_spec(donde / "mi-app", 1)
    # Sin tareas (E02), sin comprobaciones del hito (E10) y sin ADR de stack (E12).
    assert sorted({e.code for e in informe.errors}) == ["E02", "E10", "E12"]
    assert [w.code for w in informe.warnings] == []


def test_el_esqueleto_es_el_de_las_plantillas(
    doble_sistema: FakeSystem, donde: Path
) -> None:
    spec_new.create("mi-app", donde)
    producto = (donde / "mi-app/docs/producto.md").read_text(encoding="utf-8")
    for encabezado in (
        "## Visión",
        "## Problema",
        "## Usuarios",
        "## Casos de uso",
        "## Alcance",
        "## Restricciones",
        "## Criterios de éxito",
    ):
        assert f"\n{encabezado}\n" in producto


def test_semver_de_la_version_del_paquete() -> None:
    assert spec_new.semver("3.0.0.dev0") == "3.0.0-dev"
    assert spec_new.semver("3.0.0.dev12") == "3.0.0-dev"
    assert spec_new.semver("3.1.0") == "3.1.0"
    assert spec_new.semver(__version__) in {
        __version__,
        __version__.split(".dev")[0] + "-dev",
    }


@pytest.mark.parametrize(
    "version", ["3.0", "3.0.0rc1", "3.0.0+local", "x", "3.0.0.post1"]
)
def test_una_version_que_no_es_semver_se_dice(version: str) -> None:
    with pytest.raises(
        spec_new.UsageError, match="no se puede escribir en menairos.toml"
    ):
        spec_new.semver(version)


# ── Lo que no hace ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "nombre",
    [
        "",
        "a/b",
        "a b",
        ".",
        "..",
        ".oculta",
        "_x",
        "ñ",
        "a\n",
        "a:b",
        "x" * 5 + "/",
    ],
)
def test_un_nombre_no_valido_sale_con_2_y_no_crea_nada(
    capsys: pytest.CaptureFixture[str],
    doble_sistema: FakeSystem,
    donde: Path,
    nombre: str,
) -> None:
    codigo, fuera, error = _nuevo(capsys, nombre, "--en", str(donde))
    assert (codigo, fuera) == (2, "")
    assert "no es un nombre válido" in error
    assert list(donde.iterdir()) == []


def test_un_nombre_que_empieza_por_guion_no_vale(
    doble_sistema: FakeSystem, donde: Path
) -> None:
    with pytest.raises(spec_new.UsageError, match="no es un nombre válido"):
        spec_new.create("-x", donde)
    assert list(donde.iterdir()) == []


@pytest.mark.parametrize("nombre", ["a", "A1", "mi-app", "mi_app", "mi.app", "9x"])
def test_nombres_validos(
    capsys: pytest.CaptureFixture[str],
    doble_sistema: FakeSystem,
    donde: Path,
    nombre: str,
) -> None:
    assert _nuevo(capsys, nombre, "--en", str(donde))[0] == 0
    assert (donde / nombre).is_dir()


@pytest.mark.parametrize(
    "repo", ["", "sin-barra", "a/b/c", "x-/y", "a/..", "a/", "/b", "a b/c", "ñ/x"]
)
def test_un_repo_mal_escrito_sale_con_2_y_no_crea_nada(
    capsys: pytest.CaptureFixture[str],
    doble_sistema: FakeSystem,
    donde: Path,
    repo: str,
) -> None:
    codigo, _, error = _nuevo(capsys, "mi-app", f"--repo={repo}", "--en", str(donde))
    assert codigo == 2
    assert "menairos.toml no es válido" in error
    assert list(donde.iterdir()) == []


def test_una_carpeta_que_existe_no_se_toca(
    capsys: pytest.CaptureFixture[str], doble_sistema: FakeSystem, donde: Path
) -> None:
    (donde / "mi-app").mkdir()
    (donde / "mi-app" / "mio.txt").write_text("mío", encoding="utf-8")
    codigo, _, error = _nuevo(capsys, "mi-app", "--en", str(donde))
    assert codigo == 2
    assert "ya existe" in error
    assert _ficheros(donde / "mi-app") == {"mio.txt"}
    assert not (donde / "mi-app" / ".git").exists()


def test_un_fichero_con_ese_nombre_tampoco_se_sobrescribe(
    capsys: pytest.CaptureFixture[str], doble_sistema: FakeSystem, donde: Path
) -> None:
    (donde / "mi-app").write_text("mío", encoding="utf-8")
    assert _nuevo(capsys, "mi-app", "--en", str(donde))[0] == 2
    assert (donde / "mi-app").read_text(encoding="utf-8") == "mío"


def test_un_enlace_roto_con_ese_nombre_cuenta_como_existente(
    capsys: pytest.CaptureFixture[str], doble_sistema: FakeSystem, donde: Path
) -> None:
    (donde / "mi-app").symlink_to(donde / "no-existe")
    assert _nuevo(capsys, "mi-app", "--en", str(donde))[0] == 2


def test_la_carpeta_donde_crear_tiene_que_existir(
    capsys: pytest.CaptureFixture[str], doble_sistema: FakeSystem, donde: Path
) -> None:
    codigo, _, error = _nuevo(capsys, "mi-app", "--en", str(donde / "no-existe"))
    assert codigo == 2
    assert "no existe" in error


def test_sin_git_sale_con_2_y_no_crea_nada(
    capsys: pytest.CaptureFixture[str], doble_sistema: FakeSystem, donde: Path
) -> None:
    doble_sistema.remove("git")
    codigo, _, error = _nuevo(capsys, "mi-app", "--en", str(donde))
    assert codigo == 2
    assert "git no está instalado" in error
    assert list(donde.iterdir()) == []


def test_si_git_init_falla_lo_dice_y_deja_la_carpeta(
    capsys: pytest.CaptureFixture[str], doble_sistema: FakeSystem, donde: Path
) -> None:
    doble_sistema.answer(["git", "init", "-q", "-b", "main"], code=1, err="boom")
    codigo, _, error = _nuevo(capsys, "mi-app", "--en", str(donde))
    assert codigo == 1
    assert "git init falló: boom" in error
    assert "Bórrala a mano y repite la orden" in error
    assert _ficheros(donde / "mi-app") == set()


def test_sin_identidad_de_git_el_commit_falla_pero_los_ficheros_quedan(
    capsys: pytest.CaptureFixture[str], doble_sistema: FakeSystem, donde: Path
) -> None:
    doble_sistema.git_config.write_text(
        "[user]\n\tuseConfigOnly = true\n", encoding="utf-8"
    )
    codigo, fuera, error = _nuevo(capsys, "mi-app", "--en", str(donde))
    assert (codigo, fuera) == (1, "")
    assert "«git commit» falló" in error
    assert f"haz el primer commit a mano: {spec_new.FIRST_COMMIT}" in error
    assert _ficheros(donde / "mi-app") == FICHEROS
    assert spec_state.read(donde / "mi-app").current == 1
    assert (
        doble_sistema.run(
            ["git", "rev-parse", "--verify", "HEAD"], donde / "mi-app"
        ).code
        != 0
    )


def test_dentro_de_otro_repo_crea_el_suyo(
    capsys: pytest.CaptureFixture[str], doble_sistema: FakeSystem, donde: Path
) -> None:
    _git(donde, doble_sistema, "init", "-q", "-b", "main")
    assert _nuevo(capsys, "mi-app", "--en", str(donde))[0] == 0
    raiz = _git(donde / "mi-app", doble_sistema, "rev-parse", "--show-toplevel").strip()
    assert Path(raiz) == (donde / "mi-app").resolve()


def test_sin_argumentos_la_cli_pide_el_nombre(
    capsys: pytest.CaptureFixture[str],
) -> None:
    codigo, fuera, error = _nuevo(capsys)
    assert (codigo, fuera) == (2, "")
    assert error == (
        "menairos spec nuevo: error: falta NOMBRE: el nombre del proyecto y de su "
        "carpeta\n"
    )


# ── De punta a punta ────────────────────────────────────────────────────────


def test_de_nuevo_a_las_ocho_fases_y_reabrir_la_4(
    capsys: pytest.CaptureFixture[str], doble_sistema: FakeSystem, donde: Path
) -> None:
    from ayuda_spec import rellenar

    assert _nuevo(capsys, "mi-app", "--en", str(donde))[0] == 0
    carpeta = donde / "mi-app"
    for fase in range(1, 9):
        rellenar(carpeta, fase)
        argv = ["spec", "fase", "cerrar", str(fase), "--resumen", f"f{fase}"]
        assert main([*argv, "--raiz", str(carpeta)]) == 0, capsys.readouterr().err
        _git(carpeta, doble_sistema, "add", "-A")
        _git(carpeta, doble_sistema, "commit", "-q", "-m", f"docs: fase {fase} · x")
    capsys.readouterr()
    # 1 del esqueleto y 1 por fase.
    assert len(_git(carpeta, doble_sistema, "log", "--format=%s").splitlines()) == 9
    assert main(["spec", "validar", "--hito", "1", "--raiz", str(carpeta)]) == 0
    assert "Resultado: ningún error y ningún aviso." in capsys.readouterr().out
    assert main(["spec", "fase", "reabrir", "4", "--raiz", str(carpeta)]) == 0
    capsys.readouterr()
    assert (
        main(["spec", "validar", "--hito", "1", "--json", "--raiz", str(carpeta)]) == 0
    )
    datos = json.loads(capsys.readouterr().out)
    assert [a["ruta"] for a in datos["avisos"]] == [f"fase.{n}" for n in (5, 6, 7, 8)]
