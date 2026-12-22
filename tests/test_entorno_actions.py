"""La capa actions de ``menairos entorno``: los workflows finos (T-07, hito-1.md 1.7).

Cada fino llama a los reutilizables de Menairos fijados a un commit: el de la
etiqueta ``v<versión>`` de ``menairos.toml``, resuelto por la API; con una
versión ``-dev``, el de ``--ref``, el que ya tiene el fichero o, si falta, el de
la cabeza de ``main``, con un aviso. Un fino que existe se comprueba siempre;
uno que falta solo se exige con el modo automático en Actions (T-07-D19). Todo
contra los dobles de GitHub y del sistema.
"""

import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from ayuda_entorno import foto
from ayuda_entorno import proyecto as proyecto_con_modo
from doble_github import FakeGitHub
from doble_sistema import FakeSystem

from menairos import stacks
from menairos.cli import main
from menairos.environment import UsageError, actions, run_environment
from menairos.environment.core import Layer
from menairos.environment.github_settings import APP_BOT_ID
from menairos.task_context import APP_LOGIN

MENAIROS = stacks.MARKETPLACE_REPO
ETIQUETA = "e7" * 20
"""El commit de la etiqueta de esta CLI."""
CABEZA = "c4" * 20
"""La cabeza de main de Menairos."""
RAMA = "b5" * 20
"""Un commit de una rama, fuera de la historia de main."""
VIEJO = "0a" * 20
"""Un commit de main sin los reutilizables (como v3.0.1)."""
FINO = ".github/workflows/implementar.yml"
REUTILIZABLES = [
    "ci.yml",
    "preparar.yml",
    "preparar-revision.yml",
    "sesion.yml",
    "publicar.yml",
    "calcular-politica.yml",
    "fusionar.yml",
    "regenerar-seguimiento.yml",
    "orquestar.yml",
    "avisar-orquestador.yml",
    "repasar.yml",
    "preparar-cierre.yml",
    "preparar-correccion-cierre.yml",
    "pedir-correccion-cierre.yml",
]
REVISAR = ".github/workflows/revisar.yml"
POLITICA = ".github/workflows/politica.yml"
FUSION = ".github/workflows/fusion.yml"
SEGUIMIENTO = ".github/workflows/seguimiento.yml"
ORQUESTADOR = ".github/workflows/orquestador.yml"
REPASO = ".github/workflows/repaso.yml"
CERRAR = ".github/workflows/cerrar.yml"
DEV = "3.1.0-dev"
PROYECTO = "ejemplo/demo-proyecto"
"""El repo de los proyectos de ayuda_entorno."""
PUBLICADA = "3.4.5"
"""La versión publicada de los casos con etiqueta, que es también la de la CLI."""
CRON = "23 */1 * * *"
"""El cron del repaso con repaso_horas por defecto (1, #193): cada hora."""


@pytest.fixture(autouse=True)
def _cli_publicada(monkeypatch: pytest.MonkeyPatch) -> None:
    """La CLI es la PUBLICADA, sea cual sea la de pyproject.toml (también -dev)."""
    monkeypatch.setattr(actions, "CLI_VERSION", PUBLICADA)


@pytest.fixture
def menairos(doble_github: FakeGitHub) -> FakeGitHub:
    """El doble con Menairos: la etiqueta de esta CLI, main y una rama."""
    repo = doble_github.add_repo(MENAIROS)
    repo.add_tag(f"v{PUBLICADA}", ETIQUETA)
    repo.heads = {"main": CABEZA}.get
    repo.add_commit(ETIQUETA, ETIQUETA)
    repo.add_commit("main", CABEZA)
    repo.add_commit("feat/h1-workflows-finos", RAMA, in_main=False)
    repo.add_commit("viejo", VIEJO)
    for sha in (ETIQUETA, CABEZA, RAMA):
        repo.add_folder(sha, ".github/workflows", REUTILIZABLES)
    repo.add_folder(VIEJO, ".github/workflows", ["ci.yml"])
    # El proyecto, con la política de Actions de revisar (T-08-D18).
    doble_github.add_repo(PROYECTO).add_policy()
    return doble_github


def proyecto(sistema: FakeSystem, **opciones: Any) -> Path:
    """Un proyecto en modo automático, como menairos-prueba, salvo otro ``modo``."""
    opciones.setdefault("modo", "automatico")
    return proyecto_con_modo(sistema, **opciones)


def _capa(raiz: Path, *, comprobar: bool = False, ref: str | None = None) -> Layer:
    informe = run_environment(raiz, "actions", check_only=comprobar, ref=ref)
    [capa] = informe.layers
    assert capa.name == "actions"
    return capa


def _unico(capa: Layer) -> Any:
    """El paso de implementar; el de revisar (T-08) tiene sus propios tests."""
    implementar, revisar, *_ = capa.steps
    assert (implementar.name, revisar.name) == ("implementar", "revisar")
    return implementar


def _fino(raiz: Path) -> str:
    return (raiz / FINO).read_text(encoding="utf-8")


def _escrituras(doble: FakeGitHub) -> list[Any]:
    return [c for c in doble.calls if c.method != "GET"]


# ── Versión publicada ───────────────────────────────────────────────────────


def test_publicada_escribe_el_fino_con_el_sha_de_su_etiqueta(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=PUBLICADA)
    paso = _unico(_capa(raiz))
    assert (paso.state, paso.detail) == ("hecho", FINO)
    assert paso.warnings == [f"{FINO} aún no está en un commit"]
    texto = _fino(raiz)
    assert texto.startswith(actions.MARK)
    assert actions.pinned_commits(texto) == {ETIQUETA}
    assert texto.count(f"@{ETIQUETA}") == 3 and "@SHA" not in texto
    assert texto == actions.render(actions.THIN_WORKFLOWS[0], PUBLICADA, ETIQUETA)
    rutas = [c.path for c in menairos.calls]
    assert f"repos/{MENAIROS}/git/ref/tags/v{PUBLICADA}" in rutas
    assert not any("heads/main" in r or "compare" in r for r in rutas)
    assert _escrituras(menairos) == []
    antes = foto(raiz)
    segunda = _unico(_capa(raiz))
    assert (segunda.state, segunda.warnings) == ("ok", [])
    assert foto(raiz) == antes


def test_comprobar_no_escribe_y_da_la_orden(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=PUBLICADA)
    antes = foto(raiz)
    paso = _unico(_capa(raiz, comprobar=True))
    assert (paso.state, paso.order) == ("manual", "menairos entorno actions")
    assert paso.detail == f"{FINO}: falta"
    assert foto(raiz) == antes and not (raiz / FINO).exists()
    _capa(raiz)
    assert _unico(_capa(raiz, comprobar=True)).state == "ok"


def test_con_otra_version_que_la_cli_no_escribe_ni_llama_a_github(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    """Las plantillas de la CLI pueden no casar con los reutilizables de otra
    etiqueta (P4)."""
    raiz = proyecto(doble_sistema, version="3.0.0")
    paso = _unico(_capa(raiz))
    assert paso.state == "manual"
    assert "pide Menairos 3.0.0 y esta CLI es la" in paso.detail
    assert paso.order.endswith(f"git+https://github.com/{MENAIROS}@v3.0.0")
    assert menairos.calls == [] and not (raiz / FINO).exists()


def test_sin_la_etiqueta_es_un_error(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    del menairos.other_repos[0].tags[f"v{PUBLICADA}"]
    paso = _unico(_capa(proyecto(doble_sistema, version=PUBLICADA)))
    assert paso.state == "error"
    assert f"la etiqueta v{PUBLICADA} no existe en {MENAIROS}" in paso.detail


def test_sin_los_reutilizables_en_ese_commit_no_se_escribe(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    """Como v3.0.1, que solo tiene ci.yml: el fino no tendría a quién llamar."""
    menairos.other_repos[0].add_folder(ETIQUETA, ".github/workflows", ["ci.yml"])
    raiz = proyecto(doble_sistema, version=PUBLICADA)
    paso = _unico(_capa(raiz))
    assert paso.state == "manual"
    assert "no tiene preparar.yml, sesion.yml, publicar.yml" in paso.detail
    assert not (raiz / FINO).exists()
    # El orquestador llama dos veces a sesion.yml y a publicar.yml: cada una, una vez.
    [orquestador] = [p for p in _capa(raiz).steps if p.name == "orquestador"]
    assert orquestador.state == "manual"
    assert (
        "no tiene orquestar.yml, preparar.yml, sesion.yml, publicar.yml, "
        "fusionar.yml, avisar-orquestador.yml:" in orquestador.detail
    )


def test_un_fallo_de_github_es_un_error(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    menairos.fail(403, times=None)
    paso = _unico(_capa(proyecto(doble_sistema, version=PUBLICADA)))
    assert paso.state == "error" and "no se pudo leer de GitHub" in paso.detail


def test_un_sha_raro_de_la_api_es_un_error(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    menairos.other_repos[0].add_tag(f"v{PUBLICADA}", "corto")
    paso = _unico(_capa(proyecto(doble_sistema, version=PUBLICADA)))
    assert paso.state == "error" and "no dio un SHA de commit" in paso.detail


# ── Versión -dev ────────────────────────────────────────────────────────────


def test_dev_sin_ref_fija_la_cabeza_de_main_y_avisa(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=DEV)
    paso = _unico(_capa(raiz))
    assert paso.state == "hecho"
    assert actions.pinned_commits(_fino(raiz)) == {CABEZA}
    assert paso.warnings[0] == (
        f"Menairos {DEV} no tiene etiqueta: {FINO} va fijado a {CABEZA} (la "
        "cabeza de main), y el reutilizable lo acepta con un aviso"
    )
    assert not any("historia de main" in a for a in paso.warnings)
    assert not any("git/ref/tags" in c.path for c in menairos.calls)


def test_dev_con_ref_fija_ese_commit_y_avisa_si_no_esta_en_main(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    """Un commit de un fork también se sirve con el nombre de Menairos (P11)."""
    raiz = proyecto(doble_sistema, version=DEV)
    paso = _unico(_capa(raiz, ref="feat/h1-workflows-finos"))
    assert paso.state == "hecho"
    assert actions.pinned_commits(_fino(raiz)) == {RAMA}
    assert "(--ref feat/h1-workflows-finos)" in paso.warnings[0]
    assert f"{RAMA} no está en la historia de main de {MENAIROS}" in paso.warnings[1]
    pedidas = [c.path for c in menairos.calls]
    assert f"repos/{MENAIROS}/commits/feat%2Fh1-workflows-finos" in pedidas
    assert not any("heads/main" in r for r in pedidas)


def test_dev_con_una_ref_que_no_existe_es_un_error(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=DEV)
    paso = _unico(_capa(raiz, ref="no-existe"))
    assert paso.state == "error"
    assert f"«no-existe» no es un commit de {MENAIROS}" in paso.detail
    assert not (raiz / FINO).exists()


def test_dev_con_una_ref_vieja_sin_reutilizables_no_se_escribe(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=DEV)
    assert _unico(_capa(raiz, ref="viejo")).state == "manual"
    assert not (raiz / FINO).exists()


def test_dev_sin_ref_al_comprobar_acepta_el_commit_del_fichero(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    """La cabeza de main se mueve con cada fusión; el reutilizable acepta
    cualquier commit con -dev (P3, T-07-D18)."""
    raiz = proyecto(doble_sistema, version=DEV)
    _capa(raiz, ref="feat/h1-workflows-finos")
    menairos.calls.clear()
    paso = _unico(_capa(raiz, comprobar=True))
    assert paso.state == "ok"
    assert f"va fijado a {RAMA} (el que ya tiene el fichero:" in paso.warnings[0]
    assert not any("heads/main" in c.path for c in menairos.calls)
    # con --ref sí se compara con ese commit
    assert _unico(_capa(raiz, comprobar=True, ref="main")).state == "manual"


def test_dev_al_comprobar_un_fichero_editado_no_casa(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=DEV)
    _capa(raiz)
    with (raiz / FINO).open("a", encoding="utf-8") as fichero:
        fichero.write("# mío\n")
    paso = _unico(_capa(raiz, comprobar=True))
    assert paso.state == "manual"
    assert paso.detail.startswith(
        f"{FINO}: no es el que se generaría con el commit que ya tiene ({CABEZA})"
    )
    assert paso.detail.endswith("Elige el commit con --ref (main, una rama o un SHA)")


def test_dev_al_comprobar_llamadas_a_commits_distintos_no_valen(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=DEV)
    _capa(raiz)
    texto = _fino(raiz).replace(f"sesion.yml@{CABEZA}", f"sesion.yml@{RAMA}")
    (raiz / FINO).write_text(texto, encoding="utf-8")
    paso = _unico(_capa(raiz, comprobar=True))
    assert paso.state == "manual"
    assert "no van fijadas a un solo commit" in paso.detail


def test_dev_sin_ref_conserva_el_commit_del_fichero_al_escribir(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    """Repetir entorno no deshace un --ref elegido a propósito (T-07-D18)."""
    raiz = proyecto(doble_sistema, version=DEV)
    _capa(raiz, ref="feat/h1-workflows-finos")
    menairos.calls.clear()
    paso = _unico(_capa(raiz))
    assert paso.state == "ok"
    assert actions.pinned_commits(_fino(raiz)) == {RAMA}
    assert paso.warnings[0] == (
        f"Menairos {DEV} no tiene etiqueta: {FINO} va fijado a {RAMA} (el que ya "
        "tiene el fichero: se cambia con --ref), y el reutilizable lo acepta con "
        "un aviso"
    )
    assert not any("heads/main" in c.path for c in menairos.calls)


def test_dev_sin_ref_no_mezcla_el_commit_del_fichero_con_otra_plantilla(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    """Las plantillas de esta CLI pueden no casar con los reutilizables de ese
    commit (T-07-D20, como D4): sin --ref no se regenera."""
    raiz = proyecto(doble_sistema, version=DEV)
    _capa(raiz, ref="feat/h1-workflows-finos")
    texto = _fino(raiz).replace("timeout", "timeout-viejo", 1)
    (raiz / FINO).write_text(texto, encoding="utf-8")
    paso = _unico(_capa(raiz))
    assert paso.state == "manual" and "Elige el commit con --ref" in paso.detail
    assert _fino(raiz) == texto
    assert _unico(_capa(raiz, ref="feat/h1-workflows-finos")).state == "hecho"
    assert _fino(raiz) == actions.render(actions.THIN_WORKFLOWS[0], DEV, RAMA)


def test_dev_sin_ref_con_un_commit_sin_reutilizables_pide_ref(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=DEV)
    (raiz / FINO).parent.mkdir(parents=True)
    viejo = actions.render(actions.THIN_WORKFLOWS[0], DEV, VIEJO)
    (raiz / FINO).write_text(viejo, encoding="utf-8")
    paso = _unico(_capa(raiz))
    assert paso.state == "manual"
    assert f"en {VIEJO} (el que ya tiene el fichero) Menairos no tiene" in paso.detail
    assert paso.detail.endswith("Elige el commit con --ref (main, una rama o un SHA)")
    assert _fino(raiz) == viejo


def test_dev_con_ref_cambia_el_commit_del_fichero_y_lo_dice(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=DEV)
    _capa(raiz, ref="feat/h1-workflows-finos")
    paso = _unico(_capa(raiz, ref="main"))
    assert (paso.state, paso.detail) == ("hecho", f"{FINO}, regenerado")
    assert f"de {RAMA} a {CABEZA}" in paso.warnings
    assert actions.pinned_commits(_fino(raiz)) == {CABEZA}


def test_dev_sin_ref_con_llamadas_a_commits_distintos_no_escribe(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=DEV)
    _capa(raiz)
    texto = _fino(raiz).replace(f"sesion.yml@{CABEZA}", f"sesion.yml@{RAMA}")
    (raiz / FINO).write_text(texto, encoding="utf-8")
    paso = _unico(_capa(raiz))
    assert paso.state == "manual" and "elige uno con --ref" in paso.detail
    assert _fino(raiz) == texto


# ── El modo del proyecto (T-07-D19) ─────────────────────────────────────────


@pytest.mark.parametrize("comprobar", [False, True])
def test_un_proyecto_manual_sin_fino_no_aplica(
    doble_sistema: FakeSystem, menairos: FakeGitHub, comprobar: bool
) -> None:
    """Como Menairos o menairos-demo: se construyen en manual."""
    raiz = proyecto(doble_sistema, version=DEV, modo=None)
    antes = foto(raiz)
    paso = _unico(_capa(raiz, comprobar=comprobar))
    assert paso.state == "ok" and paso.warnings == []
    assert paso.detail.startswith(f"{FINO}: no aplica: falta, y el proyecto no usa")
    assert "modo.defecto = «manual»" in paso.detail
    assert menairos.calls == [] and foto(raiz) == antes


def test_tareas_programadas_sin_fino_no_aplica(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    extra = '\n[entornos]\nautomatico = "tareas-programadas"\n'
    raiz = proyecto(doble_sistema, version=PUBLICADA, extra=extra)
    paso = _unico(_capa(raiz))
    assert paso.state == "ok"
    assert "entornos.automatico = «tareas-programadas»" in paso.detail
    assert paso.detail.endswith('pon entornos.automatico = "actions" y repite')
    assert menairos.calls == [] and not (raiz / FINO).exists()


def test_un_proyecto_manual_dice_que_ref_no_se_usa(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=DEV, modo="manual")
    paso = _unico(_capa(raiz, ref="main"))
    assert paso.state == "ok"
    assert paso.detail.endswith(
        'pon modo.defecto = "automatico" y repite; --ref main no se usa'
    )
    assert menairos.calls == [] and not (raiz / FINO).exists()


def test_un_proyecto_manual_con_github_enlazado_y_sin_fino_no_aplica(
    doble_sistema: FakeSystem, menairos: FakeGitHub, tmp_path: Path
) -> None:
    raiz = proyecto(doble_sistema, version=DEV, modo="manual")
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    (raiz / ".github").symlink_to(fuera)
    paso = _unico(_capa(raiz, comprobar=True))
    assert paso.state == "ok" and "no aplica" in paso.detail
    assert menairos.calls == []


def test_un_proyecto_manual_con_un_fino_que_no_se_lee_da_un_error(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=DEV, modo="manual")
    (raiz / FINO).parent.mkdir(parents=True)
    (raiz / FINO).write_text("name: implementar\n", encoding="utf-8")
    (raiz / FINO).chmod(0)
    try:
        paso = _unico(_capa(raiz, comprobar=True))
    finally:
        (raiz / FINO).chmod(0o644)
    assert paso.state == "error" and "no aplica" not in paso.detail


def test_un_proyecto_manual_con_un_fino_a_mano_lo_comprueba(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    """Puede mandar tareas sueltas al automático; un fino con un SHA malo es
    el riesgo que cierra T-07."""
    raiz = proyecto(doble_sistema, version=DEV, modo="manual")
    (raiz / FINO).parent.mkdir(parents=True)
    (raiz / FINO).write_text("name: implementar\n", encoding="utf-8")
    paso = _unico(_capa(raiz, comprobar=True))
    assert paso.state == "manual" and "sin la marca del generador" in paso.detail


def test_un_proyecto_manual_con_un_fino_generado_lo_compara_y_regenera(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=PUBLICADA, modo="manual")
    (raiz / FINO).parent.mkdir(parents=True)
    viejo = actions.render(actions.THIN_WORKFLOWS[0], PUBLICADA, VIEJO)
    (raiz / FINO).write_text(viejo, encoding="utf-8")
    comprobado = _unico(_capa(raiz, comprobar=True))
    assert (comprobado.state, comprobado.detail) == (
        "manual",
        f"{FINO}: no es el que se generaría",
    )
    assert _unico(_capa(raiz)).state == "hecho"
    assert actions.pinned_commits(_fino(raiz)) == {ETIQUETA}


def test_menairos_prueba_exige_el_fino(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    """3.1.0-dev y modo automático, como su menairos.toml tras T-07."""
    menairos.add_repo("ejemplo/menairos-prueba").add_policy()
    raiz = proyecto(doble_sistema, nombre="menairos-prueba", version=DEV)
    comprobado = _unico(_capa(raiz, comprobar=True))
    assert (comprobado.state, comprobado.detail) == ("manual", f"{FINO}: falta")
    assert _unico(_capa(raiz)).state == "hecho"
    assert actions.pinned_commits(_fino(raiz)) == {CABEZA}


# ── Lo que ya hay en el proyecto ────────────────────────────────────────────


def test_un_fino_sin_la_marca_no_se_toca(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    """Como el escrito a mano de menairos-prueba: se borra a mano (P2)."""
    raiz = proyecto(doble_sistema, version=PUBLICADA)
    (raiz / FINO).parent.mkdir(parents=True)
    (raiz / FINO).write_text("name: implementar\n", encoding="utf-8")
    antes = foto(raiz)
    for comprobar in (True, False):
        paso = _unico(_capa(raiz, comprobar=comprobar))
        assert paso.state == "manual"
        assert "sin la marca del generador y no se toca" in paso.detail
    despues = foto(raiz)
    faltaban = {REVISAR, POLITICA, FUSION, SEGUIMIENTO, ORQUESTADOR, REPASO, CERRAR}
    assert faltaban <= set(despues)
    assert {k: v for k, v in despues.items() if k not in faltaban} == antes


def test_con_un_conflicto_no_avisa_de_un_commit_que_no_se_fija(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=DEV)
    (raiz / FINO).parent.mkdir(parents=True)
    (raiz / FINO).write_text("name: implementar\n", encoding="utf-8")
    paso = _unico(_capa(raiz, ref="feat/h1-workflows-finos"))
    assert paso.state == "manual"
    assert paso.warnings == []


def test_la_marca_solo_vale_en_la_primera_linea(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=PUBLICADA)
    (raiz / FINO).parent.mkdir(parents=True)
    mio = f"# mío\n{actions.render(actions.THIN_WORKFLOWS[0], '3.0.0', VIEJO)}"
    (raiz / FINO).write_text(mio, encoding="utf-8")
    paso = _unico(_capa(raiz))
    assert paso.state == "manual" and "sin la marca" in paso.detail
    assert _fino(raiz) == mio


def test_un_fino_con_la_marca_y_otro_sha_se_regenera(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    """Cambiar de versión es regenerarlo."""
    raiz = proyecto(doble_sistema, version=PUBLICADA)
    (raiz / FINO).parent.mkdir(parents=True)
    viejo = actions.render(actions.THIN_WORKFLOWS[0], "3.0.0", VIEJO)
    (raiz / FINO).write_text(viejo, encoding="utf-8")
    comprobado = _unico(_capa(raiz, comprobar=True))
    assert comprobado.state == "manual"
    assert _fino(raiz) == viejo
    paso = _unico(_capa(raiz))
    assert (paso.state, paso.detail) == ("hecho", f"{FINO}, regenerado")
    assert f"de {VIEJO} a {ETIQUETA}" in paso.warnings
    assert actions.pinned_commits(_fino(raiz)) == {ETIQUETA}


def test_un_enlace_en_el_camino_no_se_sigue(
    doble_sistema: FakeSystem, menairos: FakeGitHub, tmp_path: Path
) -> None:
    raiz = proyecto(doble_sistema, version=PUBLICADA)
    fuera = tmp_path / "fuera"
    fuera.mkdir()
    (raiz / ".github").symlink_to(fuera)
    paso = _unico(_capa(raiz))
    assert paso.state == "manual" and "enlace simbólico" in paso.detail
    assert list(fuera.iterdir()) == []


# ── --ref ───────────────────────────────────────────────────────────────────


def test_ref_con_una_version_publicada_no_vale(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    with pytest.raises(UsageError, match="solo vale con una versión sin etiqueta"):
        _capa(proyecto(doble_sistema, version=PUBLICADA), ref="main")
    assert menairos.calls == []


@pytest.mark.parametrize("capa", ["local", "repo", "github", "nube"])
def test_ref_solo_la_usa_la_capa_actions(
    doble_sistema: FakeSystem, menairos: FakeGitHub, capa: str
) -> None:
    raiz = proyecto(doble_sistema, version=DEV)
    with pytest.raises(UsageError, match="solo la usa la capa actions"):
        run_environment(raiz, capa, ref="main")


@pytest.mark.parametrize("ref", ["a/../b", "-x", "a b", ""])
def test_ref_no_valida(
    doble_sistema: FakeSystem, menairos: FakeGitHub, ref: str
) -> None:
    with pytest.raises(UsageError, match="no es una referencia válida"):
        _capa(proyecto(doble_sistema, version=DEV), ref=ref)


def test_la_cli_sale_con_2_con_una_ref_que_no_vale(
    doble_sistema: FakeSystem,
    menairos: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
) -> None:
    raiz = str(proyecto(doble_sistema, version=PUBLICADA))
    assert main(["entorno", "actions", "--ref", "main", "--raiz", raiz]) == 2
    assert "--ref solo vale" in capsys.readouterr().err
    assert main(["entorno", "comprobaciones", "--ref", "main", "--raiz", raiz]) == 2
    assert "no las comprobaciones" in capsys.readouterr().err


def test_la_cli_con_ref_escribe_y_lo_da_en_json(
    doble_sistema: FakeSystem,
    menairos: FakeGitHub,
    capsys: pytest.CaptureFixture[str],
) -> None:
    raiz = proyecto(doble_sistema, version=DEV)
    argumentos = ["entorno", "actions", "--ref", "feat/h1-workflows-finos"]
    assert main([*argumentos, "--raiz", str(raiz), "--json"]) == 0
    datos = json.loads(capsys.readouterr().out)
    [capa] = datos["capas"]
    (
        paso,
        revisar,
        fino_politica,
        fusion,
        seguimiento,
        orquestador,
        repaso,
        cerrar,
        politica,
    ) = capa["pasos"]
    assert (capa["capa"], paso["estado"]) == ("actions", "hecho")
    otros = (revisar, fino_politica, fusion, seguimiento, orquestador, repaso, cerrar)
    assert {p["estado"] for p in otros} == {"hecho"}
    assert (politica["paso"], politica["estado"]) == (
        "politica-pull-request-target",
        "ok",
    )
    assert actions.pinned_commits(_fino(raiz)) == {RAMA}
    assert main([*argumentos[:2], "--comprobar", "--raiz", str(raiz)]) == 0
    assert "aviso: Menairos 3.1.0-dev no tiene etiqueta" in capsys.readouterr().out


# ── La plantilla ────────────────────────────────────────────────────────────


def test_el_registro_tiene_un_fino_por_nombre_y_ruta() -> None:
    nombres = [f.name for f in actions.THIN_WORKFLOWS]
    rutas = [f.path for f in actions.THIN_WORKFLOWS]
    assert len(set(nombres)) == len(nombres) and len(set(rutas)) == len(rutas)
    assert all(r.startswith(".github/workflows/") for r in rutas)
    assert all(
        (actions.TEMPLATES / f.template).is_file() for f in actions.THIN_WORKFLOWS
    )


@pytest.mark.parametrize("fino", actions.THIN_WORKFLOWS, ids=lambda w: w.name)
def test_la_plantilla_llama_a_cada_reutilizable_de_menairos_por_su_sha(
    fino: actions.ThinWorkflow,
) -> None:
    texto = actions.render(fino, DEV, RAMA, cron=CRON)
    usos = re.findall(r"^\s*uses:\s*(\S+)\s*$", texto, flags=re.MULTILINE)
    esperados = [f"{MENAIROS}/.github/workflows/{r}@{RAMA}" for r in fino.reusables]
    assert usos == esperados
    assert yaml.safe_load(texto)["permissions"] == {}


@pytest.mark.parametrize("fino", actions.THIN_WORKFLOWS, ids=lambda w: w.name)
def test_cada_fino_da_a_cada_reutilizable_justo_los_permisos_que_pide(
    fino: actions.ThinWorkflow,
) -> None:
    """Un job llamado no puede pedir más de lo que le da su fino (checks, en sesion)."""
    texto = actions.render(fino, DEV, RAMA, cron=CRON)
    raiz = Path(__file__).resolve().parents[1] / ".github" / "workflows"
    for job in yaml.safe_load(texto)["jobs"].values():
        if "uses" not in job:
            continue  # un job con pasos propios (pedir-correccion, de cerrar)
        nombre = job["uses"].split("/")[-1].split("@")[0]
        llamado = yaml.safe_load((raiz / nombre).read_text(encoding="utf-8"))
        pedidos: dict[str, str] = {}
        for suyo in llamado["jobs"].values():
            pedidos |= suyo.get("permissions", {})
        assert job["permissions"] == pedidos, (fino.name, nombre)


def test_la_plantilla_con_un_placeholder_de_mas_no_se_usa(tmp_path: Path) -> None:
    (tmp_path / "x.plantilla").write_text(
        "uses: a@SHA\nuses: b@SHA\n", encoding="utf-8"
    )
    fino = actions.ThinWorkflow(
        "x", ".github/workflows/x.yml", "x.plantilla", ("a.yml",)
    )
    with pytest.raises(ValueError, match="una vez por llamada"):
        actions.render(fino, DEV, RAMA, tmp_path)  # pyright: ignore[reportArgumentType]


def test_solo_lo_lanza_el_dueno() -> None:
    """El fino de menairos-prueba lo hacía con 'pdromer0' escrito a mano (P5)."""
    jobs = yaml.safe_load(actions.render(actions.THIN_WORKFLOWS[0], DEV, RAMA))["jobs"]
    assert jobs["preparar"]["if"] == "github.actor == github.repository_owner"
    assert jobs["sesion"]["needs"] == "preparar"
    assert "needs.preparar.result == 'success'" in jobs["publicar"]["if"]


def test_la_cabecera_cabe_en_80_columnas() -> None:
    texto = actions.render(actions.THIN_WORKFLOWS[0], "3.10.10-dev.1", RAMA)
    cabecera = texto.split("\n\n", 1)[0].splitlines()
    assert cabecera[0].startswith(actions.MARK)
    assert all(len(linea) <= 80 for linea in cabecera), cabecera


@pytest.mark.parametrize(
    ("pep440", "semver"),
    [("3.1.0.dev0", "3.1.0-dev"), ("3.0.1", "3.0.1"), ("3.10.2.dev7", "3.10.2-dev")],
)
def test_la_version_de_la_cli_se_escribe_como_en_menairos_toml(
    pep440: str, semver: str
) -> None:
    assert actions._semver(pep440) == semver  # pyright: ignore[reportPrivateUsage]


def test_una_cli_dev_no_genera_para_una_version_publicada(
    doble_sistema: FakeSystem, menairos: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(actions, "CLI_VERSION", f"{PUBLICADA}-dev")
    paso = _unico(_capa(proyecto(doble_sistema, version=PUBLICADA)))
    assert paso.state == "manual" and f"esta CLI es la {PUBLICADA}-dev" in paso.detail
    assert menairos.calls == []


# ── El fino de revisar (T-08) ───────────────────────────────────────────────


def _paso_revisar(capa: Layer) -> Any:
    _, revisar, *_ = capa.steps
    assert revisar.name == "revisar"
    return revisar


def _revisar(raiz: Path) -> str:
    return (raiz / REVISAR).read_text(encoding="utf-8")


def test_el_generador_escribe_el_fino_de_revisar(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=PUBLICADA)
    paso = _paso_revisar(_capa(raiz))
    assert (paso.state, paso.detail) == ("hecho", REVISAR)
    texto = _revisar(raiz)
    assert texto == actions.render(actions.THIN_WORKFLOWS[1], PUBLICADA, ETIQUETA)
    assert actions.pinned_commits(texto) == {ETIQUETA}
    assert _paso_revisar(_capa(raiz, comprobar=True)).state == "ok"


def test_comprobar_compara_el_fino_de_revisar(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=PUBLICADA)
    _capa(raiz)
    faltante = raiz / REVISAR
    faltante.unlink()
    assert _paso_revisar(_capa(raiz, comprobar=True)).detail == f"{REVISAR}: falta"
    viejo = actions.render(actions.THIN_WORKFLOWS[1], PUBLICADA, VIEJO)
    faltante.write_text(viejo, encoding="utf-8")
    comprobado = _paso_revisar(_capa(raiz, comprobar=True))
    assert (comprobado.state, comprobado.detail) == (
        "manual",
        f"{REVISAR}: no es el que se generaría",
    )
    editado = actions.render(actions.THIN_WORKFLOWS[1], PUBLICADA, ETIQUETA)
    faltante.write_text(
        editado.replace("cancel-in-progress: false", "cancel-in-progress: true"),
        encoding="utf-8",
    )
    comprobado = _paso_revisar(_capa(raiz, comprobar=True))
    assert comprobado.state == "manual"
    assert _paso_revisar(_capa(raiz)).state == "hecho"
    assert _revisar(raiz) == editado


def _fino_revisar() -> dict[Any, Any]:
    return yaml.safe_load(actions.render(actions.THIN_WORKFLOWS[1], DEV, RAMA))


def test_revisar_se_dispara_con_pull_request_target_y_solo_para_la_app() -> None:
    """La definición sale de la rama por defecto, no del PR (T-08-D11)."""
    fino = _fino_revisar()
    assert fino[True] == {
        "pull_request_target": {"types": ["opened", "synchronize", "reopened"]}
    }
    condicion = fino["jobs"]["preparar"]["if"]
    assert f"github.event.pull_request.user.login == '{APP_LOGIN}'" in condicion
    assert f"github.event.pull_request.user.id == {APP_BOT_ID}" in condicion
    assert (
        "github.event.pull_request.head.repo.full_name == github.repository"
        in condicion
    )
    assert condicion.count("&&") == 2 and "||" not in condicion


def test_revisar_va_de_uno_en_uno_por_pr_sin_cortar_el_que_corre() -> None:
    assert _fino_revisar()["concurrency"] == {
        "group": "revisar-pr-${{ github.event.pull_request.number }}",
        "cancel-in-progress": False,
    }


def test_revisar_solo_lee_hasta_el_publicador() -> None:
    jobs = _fino_revisar()["jobs"]
    lectura = {"contents": "read", "issues": "read", "pull-requests": "read"}
    assert jobs["preparar"]["permissions"] == lectura | {"checks": "read"}
    # actions: read, para el job tope de sesion.yml (que con revisar se salta).
    assert jobs["sesion"]["permissions"] == lectura | {
        "checks": "read",
        "actions": "read",
    }
    assert jobs["publicar"]["permissions"] == {"contents": "read"}
    assert set(jobs["sesion"]["secrets"]) == {"CLAUDE_CODE_OAUTH_TOKEN"}
    assert set(jobs["publicar"]["secrets"]) == {"MENAIROS_APP_PRIVATE_KEY"}
    assert "secrets" not in jobs["preparar"]


def test_sin_sesion_no_hay_publicador_y_con_ella_publica_aunque_falle() -> None:
    jobs = _fino_revisar()["jobs"]
    assert jobs["sesion"]["if"] == "needs.preparar.outputs.seguir == 'true'"
    assert (
        jobs["publicar"]["if"] == "always() && needs.preparar.result == 'success' "
        "&& needs.preparar.outputs.seguir == 'true'"
    )
    assert jobs["publicar"]["needs"] == ["preparar", "sesion"]


def test_la_sesion_revisa_el_sha_de_la_puerta_sobre_main() -> None:
    jobs = _fino_revisar()["jobs"]
    con = jobs["sesion"]["with"]
    assert (con["papel"], con["skill"]) == ("revisar", "revisar")
    assert con["prompt"] == "/menairos:revisar ${{ needs.preparar.outputs.issue }}"
    assert con["ref"] == con["main"] == "${{ needs.preparar.outputs.main }}"
    assert con["sha"] == "${{ needs.preparar.outputs.sha }}"
    assert "rama" not in con
    # El mismo intento en los dos, aunque se relance uno solo de los jobs.
    assert con["intento"] == "${{ fromJSON(needs.preparar.outputs.intento) }}"
    publicar = jobs["publicar"]["with"]
    assert publicar["papel"] == "revisar"
    assert publicar["revisada"] == "${{ needs.preparar.outputs.sha }}"
    assert publicar["intento"] == con["intento"]
    assert jobs["preparar"]["with"] == {
        "pr": "${{ github.event.pull_request.number }}",
        "sha": "${{ github.event.pull_request.head.sha }}",
    }


def test_los_numeros_de_revisar_van_con_fromjson() -> None:
    jobs = _fino_revisar()["jobs"]
    for job in ("sesion", "publicar"):
        for clave in (
            "issue",
            "hito",
            "timeout_min",
            "timeout_sesion_min",
            "max_turnos",
        ):
            valor = jobs[job]["with"].get(clave)
            if valor is not None:
                assert valor.startswith("${{ fromJSON("), (job, clave)


def test_la_politica_solo_se_comprueba_con_los_finos_de_pull_request_target(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    """T-08-D19: un proyecto manual sin finos no tiene el paso; uno automático sí."""
    manual = proyecto(doble_sistema, version=PUBLICADA, modo="manual")
    assert [p.name for p in _capa(manual, comprobar=True).steps] == [
        "implementar",
        "revisar",
        "politica",
        "fusion",
        "seguimiento",
        "orquestador",
        "repaso",
        "cerrar",
    ]
    automatico = proyecto(doble_sistema, version=PUBLICADA)
    pasos = _capa(automatico, comprobar=True).steps
    assert [p.name for p in pasos][-1] == "politica-pull-request-target"
    assert pasos[-1].state == "ok"


def test_sin_politica_la_capa_no_sale_en_verde(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    [proyecto_doble] = [r for r in menairos.other_repos if r.repo == PROYECTO]
    proyecto_doble.actions_policies.clear()
    raiz = proyecto(doble_sistema, version=PUBLICADA)
    politica = _capa(raiz).steps[-1]
    assert (politica.name, politica.state) == ("politica-pull-request-target", "manual")
    assert all(c.method == "GET" for c in proyecto_doble.calls)


def test_la_politica_de_solo_revisar_no_cubre_el_fino_de_politica(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    """T-09: la capa exige la política también para politica.yml."""
    [proyecto_doble] = [r for r in menairos.other_repos if r.repo == PROYECTO]
    proyecto_doble.actions_policies.clear()
    proyecto_doble.add_policy(include=[REVISAR])
    raiz = proyecto(doble_sistema, version=PUBLICADA)
    politica = _capa(raiz).steps[-1]
    assert (politica.name, politica.state) == ("politica-pull-request-target", "manual")
    assert POLITICA in politica.detail


# ── El cron del repaso (T-13) ───────────────────────────────────────────────


@pytest.mark.parametrize(
    ("horas", "cron", "avisa"),
    [
        (1, "23 */1 * * *", False),
        (3, "23 */3 * * *", False),
        (5, "23 */5 * * *", True),
        (12, "23 */12 * * *", False),
        (24, "23 0 * * *", False),
        (30, "23 0 * * *", True),
    ],
)
def test_el_cron_del_repaso_sale_de_repaso_horas(
    horas: int, cron: str, avisa: bool
) -> None:
    config = {"guardarrailes": {"repaso_horas": horas}}
    hecho, aviso = actions.repaso_cron(config)
    assert hecho == cron and (aviso is not None) is avisa


def _repaso_texto(raiz: Path) -> str:
    return (raiz / REPASO).read_text(encoding="utf-8")


def test_el_fino_del_repaso_lleva_el_cron_de_menairos_toml(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    raiz = proyecto(doble_sistema, version=DEV)
    _capa(raiz, ref="feat/h1-workflows-finos")
    texto = _repaso_texto(raiz)
    assert yaml.safe_load(texto)[True]["schedule"] == [{"cron": CRON}]
    assert "@CRON" not in texto


def test_cambiar_repaso_horas_se_ve_al_comprobar_y_se_regenera(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    """Criterio 14: --comprobar lo compara. Con -dev y el commit conservado
    (T-07-D18), un cron cambiado no es una plantilla cambiada (T-07-D20)."""
    raiz = proyecto(doble_sistema, version=DEV)
    _capa(raiz, ref="feat/h1-workflows-finos")
    with (raiz / "menairos.toml").open("a", encoding="utf-8") as fichero:
        fichero.write("\n[guardarrailes]\nrepaso_horas = 2\n")
    [repaso] = [p for p in _capa(raiz, comprobar=True).steps if p.name == "repaso"]
    assert repaso.state != "ok"
    assert "plantilla" not in repaso.detail
    [repaso] = [p for p in _capa(raiz).steps if p.name == "repaso"]
    assert repaso.state in ("hecho", "ok")
    # 2 h, distinto del valor por defecto (1 h desde #193).
    assert '- cron: "23 */2 * * *"' in _repaso_texto(raiz)
    assert actions.pinned_commits(_repaso_texto(raiz)) == {RAMA}


def test_una_plantilla_cambiada_con_el_commit_conservado_sigue_pidiendo_ref(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    """El permiso del cron no abre la puerta a otra plantilla (T-07-D20)."""
    raiz = proyecto(doble_sistema, version=DEV)
    _capa(raiz, ref="feat/h1-workflows-finos")
    texto = _repaso_texto(raiz).replace("name: repaso", "name: otro")
    (raiz / REPASO).write_text(texto, encoding="utf-8")
    [repaso] = [p for p in _capa(raiz).steps if p.name == "repaso"]
    assert repaso.state == "manual" and "T-07-D20" in repaso.detail


def test_el_aviso_del_cron_solo_sale_con_el_fino_en_verde(
    doble_sistema: FakeSystem, menairos: FakeGitHub
) -> None:
    """Hallazgo de /code-review: no se avisa del cron de un fichero que no se
    escribió."""
    raiz = proyecto(doble_sistema, version=DEV)
    with (raiz / "menairos.toml").open("a", encoding="utf-8") as fichero:
        fichero.write("\n[guardarrailes]\nrepaso_horas = 5\n")
    [repaso] = [
        p
        for p in _capa(raiz, ref="feat/h1-workflows-finos").steps
        if p.name == "repaso"
    ]
    assert any("no divide 24" in aviso for aviso in repaso.warnings)
    texto = _repaso_texto(raiz).replace("name: repaso", "name: otro")
    (raiz / REPASO).write_text(texto, encoding="utf-8")
    [repaso] = [p for p in _capa(raiz).steps if p.name == "repaso"]
    assert repaso.state == "manual"
    assert not any("no divide 24" in aviso for aviso in repaso.warnings)
