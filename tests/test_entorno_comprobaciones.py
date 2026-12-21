"""Las comprobaciones deliberadas locales (T-13, hito-0.md 3.6).

Git es el de verdad, en ``tmp_path``; pre-commit, uv y la N3 son falsos, y
deciden por el contenido del fichero que se les provoca. Lo que se vigila: cada
comprobación necesita su control y su mensaje, el proyecto no se toca y la clave
falsa no sale de la copia.
"""

import re
from pathlib import Path

import pytest
from ayuda_comprobaciones import PRE_COMMIT, herramientas_falsas, textos
from ayuda_entorno import (
    estados,
    foto,
    foto_git,
    git,
    menairos_toml,
    paso,
    proyecto_con_commit,
)
from ayuda_stacks import manifiesto
from doble_ajustes import FakeSettingsGitHub
from doble_sistema import FakeSystem

from menairos.environment import UsageError, provocations, run_checks
from menairos.environment.core import Result
from menairos.environment.worktree import GUARD

LOCALES = ("formato", "tipos", "clave-falsa", "test-que-falla")
REMOTAS = ("check-obligatorio", "push-a-main")


@pytest.fixture(autouse=True)
def _github_con_su_ruleset(doble_ajustes: FakeSettingsGitHub) -> None:
    """Las remotas también corren: GitHub, con los ajustes reales de Menairos."""
    doble_ajustes.load_real()


@pytest.fixture
def raiz(doble_sistema: FakeSystem) -> Path:
    return proyecto_con_commit(doble_sistema)


@pytest.fixture
def temporal(tmp_path: Path) -> Path:
    carpeta = tmp_path / "temporal"
    carpeta.mkdir()
    return carpeta


def _estados(raiz: Path, sistema: FakeSystem, temporal: Path) -> dict[str, str]:
    informe = run_checks(raiz, system=sistema, parent=temporal)
    return {nombre: estado for (_, nombre), estado in estados(informe).items()}


def test_con_todo_en_orden_las_cuatro_locales_saltan(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    herramientas_falsas(doble_sistema)
    informe = run_checks(raiz, system=doble_sistema, parent=temporal)
    assert {n: e for (_, n), e in estados(informe).items()} == {
        "worktree": "ok",
        **dict.fromkeys(LOCALES, "ok"),
        **dict.fromkeys(REMOTAS, "ok"),
    }
    assert paso(informe, "comprobaciones", "formato").detail == (
        "saltó en pre-commit con «hook id: ruff-format»"
    )
    assert paso(informe, "comprobaciones", "test-que-falla").detail == (
        "saltó en n3 con « failed»"
    )
    assert informe.check_only is True and informe.ok


def test_el_proyecto_queda_intacto(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    herramientas_falsas(doble_sistema)
    archivos, repo = foto(raiz), foto_git(raiz)
    run_checks(raiz, system=doble_sistema, parent=temporal)
    assert foto(raiz) == archivos
    assert foto_git(raiz) == repo
    assert not any(temporal.iterdir())
    assert git(doble_sistema, raiz, "worktree", "list").count("\n") == 1


def test_cada_orden_se_lanza_en_la_copia_con_su_guarda_y_nunca_en_el_proyecto(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    herramientas = herramientas_falsas(doble_sistema)
    inicio = len(doble_sistema.calls)
    run_checks(raiz, system=doble_sistema, parent=temporal)
    assert {nombre for nombre, _ in herramientas.lanzadas} == set(LOCALES)
    assert all(cwd is not None and cwd != raiz for _, cwd in herramientas.lanzadas)
    # Las órdenes que no son de git llevan la guarda y los objetos aparte.
    lanzadas = [
        env
        for (argv, _), env in zip(
            doble_sistema.calls[inicio:], doble_sistema.envs[inicio:], strict=True
        )
        if argv[0] in ("uv", "scripts/n3.sh")
    ]
    assert lanzadas and all(env is not None and env[GUARD] == "1" for env in lanzadas)
    assert all("GIT_OBJECT_DIRECTORY" in env for env in lanzadas if env is not None)


def test_las_de_pre_commit_se_prueban_con_su_control_y_la_n3_no(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    herramientas = herramientas_falsas(doble_sistema)
    run_checks(raiz, system=doble_sistema, parent=temporal)
    # control (texto bueno) y provocación (texto malo) por cada una de pre-commit…
    assert sum("sin-secretos" in v for v in herramientas.vistas) == 1
    assert sum("int = 1" in v for v in herramientas.vistas) == 1
    assert sum('{"a": 1}' in v for v in herramientas.vistas) == 1
    # …y la N3, una sola vez, con el test malo.
    assert sum("== 2" in v for v in herramientas.vistas) == 0
    assert sum("== 3" in v for v in herramientas.vistas) == 1
    de_pre_commit = [
        c
        for nombre in ("base", "python-uv")
        for c in manifiesto(nombre)["comprobaciones"]
        if c.get("salta") == "pre-commit"
    ]
    assert de_pre_commit
    assert len(herramientas.vistas) == 2 * len(de_pre_commit) + 1


def test_una_herramienta_que_no_salta_es_un_error(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    herramientas_falsas(doble_sistema, ciegas={"tipos", "test-que-falla"})
    informe = run_checks(raiz, system=doble_sistema, parent=temporal)
    hallado = estados(informe)
    assert hallado[("comprobaciones", "tipos")] == "error"
    assert hallado[("comprobaciones", "test-que-falla")] == "error"
    assert hallado[("comprobaciones", "formato")] == "ok"
    assert "no saltó" in paso(informe, "comprobaciones", "tipos").detail
    assert not informe.ok


def test_un_hook_que_ya_estaba_en_rojo_no_cuenta(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    herramientas_falsas(doble_sistema, rojas={"formato"})
    informe = run_checks(raiz, system=doble_sistema, parent=temporal)
    detalle = paso(informe, "comprobaciones", "formato").detail
    assert paso(informe, "comprobaciones", "formato").state == "error"
    assert detalle.startswith("el control falla sin provocar nada")


def test_si_falla_con_otro_mensaje_no_cuenta(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    herramientas_falsas(doble_sistema, otro_mensaje={"formato"})
    informe = run_checks(raiz, system=doble_sistema, parent=temporal)
    assert paso(informe, "comprobaciones", "formato").state == "error"
    assert (
        "no con «hook id: ruff-format»"
        in paso(informe, "comprobaciones", "formato").detail
    )


def test_la_n3_tiene_que_fallar_por_el_test_provocado(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    herramientas_falsas(doble_sistema, sin_evidencia={"test-que-falla"})
    informe = run_checks(raiz, system=doble_sistema, parent=temporal)
    detalle = paso(informe, "comprobaciones", "test-que-falla").detail
    assert paso(informe, "comprobaciones", "test-que-falla").state == "error"
    assert "no por lo provocado (FAILED tests/test_comprobacion.py" in detalle


def test_sin_ningun_commit_son_manuales_con_su_orden(
    doble_sistema: FakeSystem, temporal: Path
) -> None:
    herramientas_falsas(doble_sistema)
    vacio = doble_sistema.home() / "proyectos" / "vacio"
    vacio.mkdir()
    (vacio / "menairos.toml").write_text(menairos_toml(), encoding="utf-8")
    git(doble_sistema, vacio, "init", "-q", "-b", "main")
    informe = run_checks(vacio, system=doble_sistema, parent=temporal)
    assert {n: e for (_, n), e in estados(informe).items()} == {
        **dict.fromkeys(LOCALES, "manual"),
        **dict.fromkeys(REMOTAS, "ok"),
    }
    assert all(
        p.order == "menairos entorno repo" for p in informe.steps() if p.name in LOCALES
    )
    assert not informe.ok


def test_los_cambios_sin_commit_son_un_aviso_y_no_se_prueban(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    herramientas_falsas(doble_sistema)
    (raiz / "suelto.txt").write_text("hola\n", encoding="utf-8")
    informe = run_checks(raiz, system=doble_sistema, parent=temporal)
    assert paso(informe, "comprobaciones", "worktree").warnings == [
        "hay 1 cambios sin commit: se prueba lo que está en HEAD"
    ]
    assert informe.ok


def test_si_la_preparacion_falla_no_se_prueba_nada(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    herramientas = herramientas_falsas(doble_sistema, sync_falla=True)
    informe = run_checks(raiz, system=doble_sistema, parent=temporal)
    assert [p.name for p in informe.steps() if p.name not in REMOTAS] == ["worktree"]
    assert "falta uv.lock" in paso(informe, "comprobaciones", "worktree").detail
    assert sorted(informe.layers[0].not_run) == sorted(LOCALES)
    assert herramientas.lanzadas == []
    assert not informe.ok


def test_la_clave_no_sale_ni_en_el_informe_ni_en_el_disco(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    herramientas = herramientas_falsas(doble_sistema, filtra_clave=True)
    informe = run_checks(raiz, system=doble_sistema, parent=temporal)
    assert len(herramientas.claves) == 1
    clave = herramientas.claves[0]
    assert re.fullmatch(r"ghp_[0-9a-zA-Z]{36}", clave)
    assert clave not in textos(informe)
    for ruta in raiz.rglob("*"):
        if ruta.is_file():
            assert clave.encode() not in ruta.read_bytes(), ruta
    assert not any(temporal.iterdir())


def test_la_salida_que_se_enseña_lleva_la_clave_tapada(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    herramientas_falsas(doble_sistema, filtra_clave=True, otro_mensaje={"clave-falsa"})
    informe = run_checks(raiz, system=doble_sistema, parent=temporal)
    detalle = paso(informe, "comprobaciones", "clave-falsa").detail
    assert provocations.HIDDEN in detalle
    assert "ghp_" not in detalle


def test_dos_ejecuciones_dan_lo_mismo_con_claves_distintas(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    herramientas = herramientas_falsas(doble_sistema)
    antes = foto_git(raiz)
    primera = _estados(raiz, doble_sistema, temporal)
    segunda = _estados(raiz, doble_sistema, temporal)
    assert primera == segunda
    assert len(set(herramientas.claves)) == 2
    assert foto_git(raiz) == antes


def test_un_ctrl_c_a_mitad_deja_el_proyecto_como_estaba(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    herramientas_falsas(doble_sistema, lanza=KeyboardInterrupt())
    antes = foto_git(raiz)
    with pytest.raises(KeyboardInterrupt):
        run_checks(raiz, system=doble_sistema, parent=temporal)
    assert foto_git(raiz) == antes
    assert not any(temporal.iterdir())


def test_una_comprobacion_que_la_tabla_no_conoce_es_un_error(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    herramientas_falsas(doble_sistema)
    resto = {k: v for k, v in provocations.FAULTS.items() if k[1] != "tipos"}
    monkeypatch.setattr(provocations, "FAULTS", resto)
    informe = run_checks(raiz, system=doble_sistema, parent=temporal)
    assert paso(informe, "comprobaciones", "tipos").state == "error"
    assert "no sé provocar «tipos»" in paso(informe, "comprobaciones", "tipos").detail


def test_si_ya_se_estan_ejecutando_no_arranca_otra_vez(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(GUARD, "1")
    inicio = len(doble_sistema.calls)
    with pytest.raises(UsageError, match="ya se están ejecutando"):
        run_checks(raiz, system=doble_sistema, parent=temporal)
    assert doble_sistema.calls[inicio:] == []


def test_sin_menairos_toml_no_se_puede_ejecutar(
    doble_sistema: FakeSystem, temporal: Path
) -> None:
    carpeta = doble_sistema.home() / "proyectos" / "sin-config"
    carpeta.mkdir()
    with pytest.raises(UsageError, match="no hay menairos.toml"):
        run_checks(carpeta, system=doble_sistema, parent=temporal)


def test_el_pre_commit_de_la_orden_es_el_del_runner() -> None:
    assert provocations.RUNNERS["python-uv"].pre_commit == PRE_COMMIT


def test_lo_que_toca_un_formateador_no_pasa_a_la_siguiente_comprobacion(
    doble_sistema: FakeSystem, raiz: Path, temporal: Path
) -> None:
    herramientas = herramientas_falsas(doble_sistema, ensucia=True)
    informe = run_checks(raiz, system=doble_sistema, parent=temporal)
    assert herramientas.tocados == 1  # el formateador tocó menairos.toml…
    # …y lo que se lanzó después (tipos y la N3) lo encontró como en HEAD.
    assert all("# tocado" not in visto for visto in herramientas.ajenos)
    assert informe.ok


def _romper(sistema: FakeSystem, monkeypatch: pytest.MonkeyPatch, *orden: str) -> None:
    ejecutar = sistema.run

    def rota(argv, *resto, **claves):  # type: ignore[no-untyped-def]
        if tuple(argv[: len(orden) + 1]) == ("git", *orden):
            return Result(1, "", "fatal: no se pudo")
        return ejecutar(argv, *resto, **claves)

    monkeypatch.setattr(sistema, "run", rota)


def test_un_git_add_que_falla_es_un_error_de_esa_comprobacion(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    herramientas = herramientas_falsas(doble_sistema)
    _romper(doble_sistema, monkeypatch, "add")
    informe = run_checks(raiz, system=doble_sistema, parent=temporal)
    detalle = paso(informe, "comprobaciones", "clave-falsa").detail
    assert paso(informe, "comprobaciones", "clave-falsa").state == "error"
    assert detalle.startswith("git add falló en la copia")
    assert herramientas.lanzadas == []  # sin el fichero en el índice no se lanza nada
    assert not any(temporal.iterdir())


def test_si_la_copia_no_se_puede_limpiar_la_comprobacion_no_cuenta(
    doble_sistema: FakeSystem,
    raiz: Path,
    temporal: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    herramientas_falsas(doble_sistema)
    _romper(doble_sistema, monkeypatch, "reset")
    informe = run_checks(raiz, system=doble_sistema, parent=temporal)
    assert paso(informe, "comprobaciones", "clave-falsa").state == "error"
    assert (
        "no se pudo dejar limpia la copia"
        in paso(informe, "comprobaciones", "clave-falsa").detail
    )
