"""Tests de la versión en ``menairos cierre`` (T-02 del H1).

La etiqueta es ``v`` + la versión del informe, y tiene que ser la de los ficheros de
versión que tenga el proyecto (``pyproject.toml`` y ``plugin.json``): si no, para sin
escribir nada. Un proyecto sin alguno de ellos (la demo, el piloto) no falla por eso.
git es de verdad y GitHub es el doble. Datos sintéticos.
"""

import json
from pathlib import Path

import pytest
from ayuda_cierre import Escenario, crear
from ayuda_sincronizar import SistemaGit, git
from test_cierre_paradas import _a_main, _codigos, _para_sin_escribir

from menairos.closing_git import Checkout, GitProblem
from menairos.closing_versions import (
    VersionFileError,
    check_versions,
    read_version,
)

PYPROJECT = "pyproject.toml"
PLUGIN = "plugin/.claude-plugin/plugin.json"
PLUGIN_RAIZ = ".claude-plugin/plugin.json"


def _pyproject(version: str = "0.1.0") -> str:
    return f'[project]\nname = "ejemplo"\nversion = "{version}"\n'


def _plugin(version: str = "0.1.0") -> str:
    return json.dumps({"name": "ejemplo", "version": version}) + "\n"


def _pasos(e: Escenario) -> dict[str, str]:
    cierre = e.cierra()
    assert not cierre.errors, cierre.errors
    return {paso["paso"]: paso["mensaje"] for paso in cierre.steps}


# ── Con los ficheros de versión iguales a la etiqueta ───────────────────────


def test_los_dos_ficheros_con_la_version_de_la_etiqueta_pasan(tmp_path: Path) -> None:
    e = crear(tmp_path, cambios={PYPROJECT: _pyproject(), PLUGIN: _plugin()})
    version = _pasos(e)["version"]
    assert version == f"la versión es v0.1.0 (igual en {PYPROJECT}, {PLUGIN})"
    assert "v0.1.0" in e.doble.tags


def test_un_proyecto_sin_ficheros_de_version_pasa_como_antes(tmp_path: Path) -> None:
    e = crear(tmp_path)
    assert _pasos(e)["version"] == "la versión es v0.1.0"


def test_sin_plugin_json_solo_se_mira_pyproject(tmp_path: Path) -> None:
    """La demo y el piloto no tienen plugin.json (2.ª validación, R-09)."""
    e = crear(tmp_path, cambios={PYPROJECT: _pyproject()})
    assert _pasos(e)["version"] == f"la versión es v0.1.0 (igual en {PYPROJECT})"
    assert "v0.1.0" in e.doble.tags


def test_sin_plugin_json_y_con_otra_version_en_pyproject_para(tmp_path: Path) -> None:
    e = crear(tmp_path, cambios={PYPROJECT: _pyproject("0.2.0")})
    mensaje = _para_sin_escribir(e, "version-distinta")
    assert f"«{PYPROJECT}» dice 0.2.0" in mensaje and "v0.1.0" in mensaje


def test_sin_pyproject_solo_se_mira_plugin_json(tmp_path: Path) -> None:
    e = crear(tmp_path, cambios={PLUGIN: _plugin()})
    assert _pasos(e)["version"] == f"la versión es v0.1.0 (igual en {PLUGIN})"


def test_un_plugin_json_en_la_raiz_del_proyecto_tambien_se_mira(tmp_path: Path) -> None:
    e = crear(tmp_path, cambios={PLUGIN_RAIZ: _plugin("0.3.0")})
    mensaje = _para_sin_escribir(e, "version-distinta")
    assert f"«{PLUGIN_RAIZ}» dice 0.3.0" in mensaje


# ── Con alguno distinto ─────────────────────────────────────────────────────


def test_un_pyproject_con_otra_version_para_sin_escribir(tmp_path: Path) -> None:
    e = crear(tmp_path, cambios={PYPROJECT: _pyproject("0.2.0"), PLUGIN: _plugin()})
    mensaje = _para_sin_escribir(e, "version-distinta")
    assert f"«{PYPROJECT}» dice 0.2.0" in mensaje
    assert PLUGIN not in mensaje and "v0.1.0" in mensaje


def test_un_plugin_json_con_otra_version_para_sin_escribir(tmp_path: Path) -> None:
    e = crear(tmp_path, cambios={PYPROJECT: _pyproject(), PLUGIN: _plugin("0.1.1")})
    mensaje = _para_sin_escribir(e, "version-distinta")
    assert f"«{PLUGIN}» dice 0.1.1" in mensaje and PYPROJECT not in mensaje


def test_si_los_dos_difieren_el_mensaje_los_nombra_a_los_dos(tmp_path: Path) -> None:
    e = crear(
        tmp_path, cambios={PYPROJECT: _pyproject("1.0.0"), PLUGIN: _plugin("2.0")}
    )
    mensaje = _para_sin_escribir(e, "version-distinta")
    assert f"«{PYPROJECT}» dice 1.0.0" in mensaje
    assert f"«{PLUGIN}» dice 2.0" in mensaje


@pytest.mark.parametrize("version", ["0.1.0rc1", "0.1.00", "v0.1.0", "0.1.0 ", "0.1"])
def test_la_comparacion_es_exacta_con_la_v_delante(
    tmp_path: Path, version: str
) -> None:
    e = crear(tmp_path, cambios={PYPROJECT: _pyproject(version)})
    _para_sin_escribir(e, "version-distinta")


def test_para_en_el_paso_version_y_los_demas_no_se_hacen(tmp_path: Path) -> None:
    e = crear(tmp_path, cambios={PYPROJECT: _pyproject("0.2.0")})
    cierre = e.cierra()
    estados = {paso["paso"]: paso["estado"] for paso in cierre.steps}
    assert estados["version"] == "error"
    assert estados["informe"] == "ok" and estados["veredictos"] == "omitido"
    assert estados["etiqueta"] == "omitido" and estados["fusion"] == "omitido"


def test_tambien_en_seco_para_por_la_version(tmp_path: Path) -> None:
    e = crear(tmp_path, cambios={PYPROJECT: _pyproject("0.2.0")})
    assert _codigos(e.cierra(seco=True)) == ["version-distinta"]


# ── Lo que se compara es el commit, no el disco ─────────────────────────────


def test_se_lee_el_commit_aunque_el_disco_diga_lo_que_la_etiqueta(
    tmp_path: Path,
) -> None:
    e = crear(tmp_path, cambios={PYPROJECT: _pyproject("0.2.0")})
    e.fusiona()
    _a_main(e)
    (e.raiz / PYPROJECT).write_text(_pyproject(), encoding="utf-8")
    _para_sin_escribir(e, "version-distinta")


def test_se_lee_el_commit_aunque_el_disco_diga_otra_cosa(tmp_path: Path) -> None:
    e = crear(tmp_path, cambios={PYPROJECT: _pyproject()})
    e.fusiona()
    _a_main(e)
    (e.raiz / PYPROJECT).write_text(_pyproject("9.9.9"), encoding="utf-8")
    assert _pasos(e)["version"].startswith("la versión es v0.1.0")


# ── Sin versión que comparar, o ilegible ────────────────────────────────────


@pytest.mark.parametrize(
    ("fichero", "texto"),
    [
        (PYPROJECT, '[project]\nname = "x"\ndynamic = ["version"]\n'),
        (PYPROJECT, '[tool.otra]\nclave = "valor"\n'),
        (PLUGIN, json.dumps({"name": "ejemplo"})),
    ],
    ids=["dinamica", "sin-project", "plugin-sin-version"],
)
def test_un_fichero_sin_version_no_se_compara_y_el_paso_lo_dice(
    tmp_path: Path, fichero: str, texto: str
) -> None:
    e = crear(tmp_path, cambios={fichero: texto})
    assert _pasos(e)["version"] == (
        f"la versión es v0.1.0 (sin versión que comparar en {fichero})"
    )


@pytest.mark.parametrize(
    ("fichero", "texto"),
    [
        (PYPROJECT, "[project\nversion = 1"),
        (PYPROJECT, "[project]\nversion = 1\n"),
        (PLUGIN, "{no es json"),
        (PLUGIN, "[1, 2]"),
        (PLUGIN, json.dumps({"version": 1})),
        (PLUGIN, json.dumps({"version": None})),
    ],
    ids=["toml-roto", "toml-numero", "json-roto", "json-lista", "json-numero", "null"],
)
def test_un_fichero_ilegible_para_y_no_se_ignora(
    tmp_path: Path, fichero: str, texto: str
) -> None:
    e = crear(tmp_path, cambios={fichero: texto})
    mensaje = _para_sin_escribir(e, "version-ilegible")
    assert mensaje.startswith("en el commit del cierre, ") and fichero in mensaje


def test_un_fichero_que_no_esta_en_utf_8_para(tmp_path: Path) -> None:
    e = crear(tmp_path, cambios={PYPROJECT: "[project]\nname = 'ñ'\n"})
    (e.raiz / PYPROJECT).write_bytes(b"[project]\nname = '\xff'\n")
    e.sube("pyproject en latin-1")
    _para_sin_escribir(e, "version-ilegible")


# ── Un enlace o una carpeta con ese nombre ──────────────────────────────────


def _checkout_con(tmp_path: Path, preparar: str) -> tuple[Checkout, str]:
    raiz = tmp_path / "repo"
    raiz.mkdir()
    git(raiz, "init", "-q", "-b", "main")
    (raiz / "menairos.toml").write_text("[menairos]\n", encoding="utf-8")
    (raiz / "docs/specs").mkdir(parents=True)
    (raiz / "docs/specs/a.md").write_text("a\n", encoding="utf-8")
    (raiz / "docs/decisiones").mkdir()
    (raiz / "docs/decisiones/README.md").write_text("r\n", encoding="utf-8")
    if preparar == "enlace":
        (raiz / PYPROJECT).symlink_to("/etc/hostname")
    elif preparar == "carpeta":
        (raiz / PYPROJECT).mkdir()
        (raiz / PYPROJECT / "x").write_text("x\n", encoding="utf-8")
    elif preparar == "normal":
        (raiz / PYPROJECT).write_text(_pyproject(), encoding="utf-8")
    git(raiz, "add", "-A")
    git(raiz, "-c", "commit.gpgsign=false", "commit", "-qm", "base")
    return Checkout(raiz, SistemaGit()), git(raiz, "rev-parse", "HEAD")


@pytest.mark.parametrize("preparar", ["enlace", "carpeta"])
def test_un_enlace_o_una_carpeta_no_se_leen_y_paran_el_cierre(
    tmp_path: Path, preparar: str
) -> None:
    checkout, commit = _checkout_con(tmp_path, preparar)
    with pytest.raises(GitProblem) as error:
        checkout.extract(commit, tmp_path / "base")
    assert error.value.code == "fichero-de-version"
    assert PYPROJECT in error.value.message


def test_un_fichero_normal_se_extrae_y_los_que_faltan_no_hacen_fallar_a_git(
    tmp_path: Path,
) -> None:
    checkout, commit = _checkout_con(tmp_path, "normal")
    checkout.extract(commit, tmp_path / "base")
    assert (tmp_path / "base" / PYPROJECT).read_text("utf-8") == _pyproject()
    assert not (tmp_path / "base" / PLUGIN).exists()


def test_sin_ficheros_de_version_se_extrae_igual(tmp_path: Path) -> None:
    checkout, commit = _checkout_con(tmp_path, "nada")
    checkout.extract(commit, tmp_path / "base")
    assert (tmp_path / "base" / "menairos.toml").is_file()
    assert not (tmp_path / "base" / PYPROJECT).exists()


# ── closing_versions, sin git ───────────────────────────────────────────────


@pytest.mark.parametrize(
    ("ruta", "texto", "esperado"),
    [
        (PYPROJECT, _pyproject("3.1.0"), "3.1.0"),
        (
            PYPROJECT,
            '[project]\nname = "x"\nversion = "3.1.0"\n[tool.x]\nversion="9"\n',
            "3.1.0",
        ),
        (PYPROJECT, '[tool.x]\nversion = "9"\n', None),
        (PYPROJECT, "", None),
        (PLUGIN, _plugin("3.1.0"), "3.1.0"),
        (PLUGIN_RAIZ, _plugin("3.1.0"), "3.1.0"),
        (PLUGIN, "{}", None),
    ],
)
def test_read_version_da_la_version_o_none(
    ruta: str, texto: str, esperado: str | None
) -> None:
    assert read_version(ruta, texto.encode()) == esperado


@pytest.mark.parametrize(
    ("ruta", "texto"),
    [
        (PYPROJECT, "[project"),
        (PYPROJECT, "[project]\nversion = 3\n"),
        (PLUGIN, "{"),
        (PLUGIN, "3"),
        (PLUGIN, '{"version": 3}'),
    ],
)
def test_read_version_falla_con_lo_ilegible(ruta: str, texto: str) -> None:
    with pytest.raises(VersionFileError):
        read_version(ruta, texto.encode())
    with pytest.raises(VersionFileError, match="UTF-8"):
        read_version(ruta, b"\xff\xfe")


@pytest.mark.parametrize(
    ("ruta", "texto"),
    [
        (PLUGIN, "[" * 100_000),
        (PYPROJECT, "a = " + "[" * 100_000),
        (PLUGIN, '{"version": ' + "9" * 5_000 + "}"),
    ],
    ids=["json-hondo", "toml-hondo", "json-entero-enorme"],
)
def test_read_version_no_deja_pasar_una_excepcion_de_python(
    ruta: str, texto: str
) -> None:
    """Un fichero patológico es un `version-ilegible`, no una traza."""
    with pytest.raises(VersionFileError):
        read_version(ruta, texto.encode())


def test_check_versions_reparte_los_ficheros() -> None:
    comprobado = check_versions(
        {
            PYPROJECT: _pyproject("1.0.0").encode(),
            PLUGIN: _plugin("2.0.0").encode(),
            PLUGIN_RAIZ: b"{}",
            "otro.toml": b"[project",
        },
        "v1.0.0",
    )
    assert comprobado.same == (PYPROJECT,)
    assert comprobado.different == ((PLUGIN, "2.0.0"),)
    assert comprobado.skipped == (PLUGIN_RAIZ,)
