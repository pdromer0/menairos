"""Capa nube de menairos entorno (T-12): el script en disco y las instrucciones."""

from pathlib import Path

import pytest
from ayuda_entorno import foto, proyecto
from doble_sistema import preparado

from menairos import stacks
from menairos.environment import cloud, read_config
from menairos.environment.cloud import cloud_layer
from menairos.environment.core import Layer

SCRIPT = "scripts/entorno-nube.sh"


def _nube(raiz: Path, tmp: Path, *, check_only: bool = False) -> Layer:
    return cloud_layer(raiz, read_config(raiz), preparado(tmp), check_only)


def test_escribe_el_script_y_la_segunda_vez_esta_ok(tmp_path: Path) -> None:
    raiz = proyecto(preparado(tmp_path))
    primera = _nube(raiz, tmp_path)
    assert [p.state for p in primera.steps] == ["hecho", "manual", "manual", "manual"]
    assert primera.steps[0].warnings == [f"{SCRIPT} aún no está en un commit"]
    compuesto = stacks.compose(read_config(raiz))[SCRIPT]
    assert (raiz / SCRIPT).read_text(encoding="utf-8") == compuesto.text
    assert (raiz / SCRIPT).stat().st_mode & 0o111
    antes = foto(raiz)
    segunda = _nube(raiz, tmp_path)
    assert [p.state for p in segunda.steps] == ["ok", "manual", "manual", "manual"]
    assert segunda.green
    assert foto(raiz) == antes


def test_lo_que_se_pega_es_manual_y_no_verificable(tmp_path: Path) -> None:
    capa = _nube(proyecto(preparado(tmp_path)), tmp_path)
    _, claude, codex = capa.steps[1:]
    assert (claude.name, codex.name) == ("Claude Code", "Codex")
    assert not claude.verifiable and not codex.verifiable
    for paso, plataforma in ((claude, "claude"), (codex, "codex")):
        pasos, mirar = paso.lists["pasos"], paso.lists["que_mirar"]
        assert any(f"export MENAIROS_NUBE={plataforma}»" in p for p in pasos)
        assert any(cloud.PYTHON_HOST in p.split() for p in pasos)
        assert any("scripts/n3.sh" in p for p in mirar)
    assert any("BASH_MAX_TIMEOUT_MS=900000" in p for p in claude.lists["que_mirar"])
    # La skill hola se retiró en T-28: lo que demuestra que el plugin está cargado.
    mirar_claude = " ".join(claude.lists["que_mirar"])
    assert "«claude plugin list» muestra «menairos@menairos» habilitado" in mirar_claude
    assert "hola" not in mirar_claude


def test_la_app_de_claude_es_manual_y_no_verificable(tmp_path: Path) -> None:
    """Hallazgo de T-24: sin la app de Claude en el repo, la nube da 403 al escribir."""
    raiz = proyecto(preparado(tmp_path))
    capa = _nube(raiz, tmp_path)
    assert [p.name for p in capa.steps] == [
        "script",
        cloud.CLAUDE_APP,
        "Claude Code",
        "Codex",
    ]
    app = capa.steps[1]
    assert (app.state, app.verifiable) == ("manual", False)
    repo = read_config(raiz)["proyecto"]["repo"]
    pasos = " ".join(app.lists["pasos"])
    mirar = " ".join(app.lists["que_mirar"])
    assert cloud.CLAUDE_APP_URL == "https://github.com/apps/claude"
    assert cloud.CLAUDE_APP_URL in pasos and repo in pasos
    assert "403" in app.detail and repo in app.detail
    assert "https://github.com/settings/installations" in mirar and repo in mirar
    assert "en-curso" in mirar
    # Los textos de la web de GitHub no están verificados: no se citan como ciertos.
    assert "«Configure»" not in pasos and "«Repository access»" not in pasos
    assert "no están verificados" in pasos


def test_el_paso_de_claude_code_sigue_lo_visto_en_la_prueba_real(
    tmp_path: Path,
) -> None:
    """T-14: red en «Custom» con la lista por defecto; y la línea de la plataforma."""
    pasos = _nube(proyecto(preparado(tmp_path)), tmp_path).steps[2].lists["pasos"]
    texto = " ".join(pasos)
    assert "«Custom»" in texto and "«Limited»" not in texto
    assert "deja marcada la lista por defecto" in texto
    assert "añade tú una línea justo después de la primera" in texto
    assert "«export MENAIROS_NUBE=claude». El script no la trae" in texto


def test_el_paso_de_codex_dice_que_la_linea_de_la_plataforma_la_anade_pedro(
    tmp_path: Path,
) -> None:
    """#62: en la demo no quedó claro que esa línea no viene en el script."""
    pasos = _nube(proyecto(preparado(tmp_path)), tmp_path).steps[3].lists["pasos"]
    texto = " ".join(pasos)
    assert "añade tú una línea justo después de la primera" in texto
    assert "«export MENAIROS_NUBE=codex» (el script no la trae" in texto


@pytest.mark.parametrize("bit", [True, False])
def test_comprobar_dos_veces_no_escribe_el_script(tmp_path: Path, bit: bool) -> None:
    raiz = proyecto(preparado(tmp_path))
    if not bit:
        _nube(raiz, tmp_path)
        (raiz / SCRIPT).chmod(0o644)
    antes = foto(raiz)
    primera = _nube(raiz, tmp_path, check_only=True)
    assert primera == _nube(raiz, tmp_path, check_only=True)
    paso = primera.steps[0]
    assert (paso.state, paso.order) == ("manual", "menairos entorno nube")
    assert primera.not_run == ["App de Claude", "Claude Code", "Codex"]
    assert foto(raiz) == antes
    assert (raiz / SCRIPT).exists() is (not bit)


def test_pone_el_bit_de_ejecucion_que_falta(tmp_path: Path) -> None:
    raiz = proyecto(preparado(tmp_path))
    _nube(raiz, tmp_path)
    (raiz / SCRIPT).chmod(0o644)
    assert _nube(raiz, tmp_path).steps[0].state == "hecho"
    assert (raiz / SCRIPT).stat().st_mode & 0o111


def test_un_script_de_la_nube_distinto_no_se_toca(tmp_path: Path) -> None:
    raiz = proyecto(preparado(tmp_path))
    (raiz / "scripts").mkdir()
    (raiz / SCRIPT).write_text("mío\n", encoding="utf-8")
    capa = _nube(raiz, tmp_path)
    assert capa.steps[0].state == "manual"
    assert "existe con otro contenido" in capa.steps[0].detail
    assert capa.not_run == ["App de Claude", "Claude Code", "Codex"]
    assert (raiz / SCRIPT).read_text(encoding="utf-8") == "mío\n"


def test_un_enlace_en_el_camino_no_se_sigue(tmp_path: Path) -> None:
    raiz = proyecto(preparado(tmp_path))
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    (raiz / "scripts").symlink_to(fuera)
    paso = _nube(raiz, tmp_path).steps[0]
    assert paso.state == "manual"
    assert "enlace simbólico" in paso.detail
    assert list(fuera.iterdir()) == []


def test_si_no_se_puede_escribir_es_un_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sin permisos de verdad: root, como en la nube, escribe igual."""

    def write_new(root: Path, path: str, wanted: stacks.StackFile) -> str:
        return "no se pudo escribir: sin permiso"

    monkeypatch.setattr(cloud, "write_new", write_new)
    paso = _nube(proyecto(preparado(tmp_path)), tmp_path).steps[0]
    assert (paso.state, "sin permiso" in paso.detail) == ("error", True)


def test_con_una_plantilla_que_no_existe_es_un_error(tmp_path: Path) -> None:
    raiz = proyecto(preparado(tmp_path), plantillas=("base", "no-existe"))
    paso = _nube(raiz, tmp_path).steps[0]
    assert paso.state == "error"
    assert "«no-existe» no existe" in paso.detail
