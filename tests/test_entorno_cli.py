"""La orden menairos entorno en la CLI y la barrera del sistema real (T-11)."""

import json
import os
from pathlib import Path

import pytest
from ayuda_entorno import estados, foto, git, paso, proyecto, proyecto_con_commit
from doble_ajustes import CI, FakeSettingsGitHub
from doble_sistema import FakeSystem, RealSystemCall

from menairos import github
from menairos.cli import main
from menairos.environment import core, run_environment


def _main(capsys: pytest.CaptureFixture[str], *argumentos: str) -> tuple[int, str, str]:
    codigo = main(["entorno", *argumentos])
    salida = capsys.readouterr()
    return codigo, salida.out, salida.err


URL = "https://github.com/ejemplo/demo-proyecto.git"


def test_sin_capa_no_se_publica_nada(
    doble_sistema: FakeSystem,
    doble_ajustes: FakeSettingsGitHub,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """El primer commit lleva todo lo suelto: se mira antes de publicarlo (P13)."""
    doble_ajustes.exists = False
    raiz = proyecto(doble_sistema)
    (raiz / "clientes.csv").write_text("inventado\n", encoding="utf-8")
    doble_sistema.allow_push(
        URL, tmp_path / "github.git", lambda: doble_ajustes.pushed(CI)
    )
    for _ in range(2):
        codigo, salida, errores = _main(capsys, "--raiz", str(raiz))
        assert codigo == 1
        assert doble_ajustes.writes() == []
        assert not [a for a in doble_sistema.acting_calls() if "push" in a]
        assert "se publicaría como público" in salida
        assert "           clientes.csv\n" in salida
        assert "orden: menairos entorno github" in salida
        assert "\nCapa nube\n  ok     script" in salida
        if "primer commit" in errores:
            assert "gitleaks se compila" in errores  # el aviso, antes del commit

    codigo, salida, _ = _main(capsys, "github", "--raiz", str(raiz))
    assert codigo == 1, salida  # CodeQL aún no ha terminado
    assert "  hecho  main en GitHub" in salida
    assert "CodeQL" in salida
    doble_ajustes.finish_codeql()
    codigo, salida, _ = _main(capsys, "--raiz", str(raiz))
    assert codigo == 0, salida


def test_lo_no_verificable_sale_con_0(
    doble_sistema: FakeSystem,
    doble_ajustes: FakeSettingsGitHub,
    capsys: pytest.CaptureFixture[str],
) -> None:
    doble_ajustes.load_real()
    raiz = proyecto_con_commit(doble_sistema)
    git(doble_sistema, raiz, "remote", "add", "origin", URL)
    for opciones in ((), ("--comprobar",)):
        codigo, salida, _ = _main(capsys, "--raiz", str(raiz), *opciones)
        assert codigo == 0, salida
        assert salida.endswith(
            "\nResultado: todo en verde; 4 pasos que solo puedes comprobar tú.\n"
        )
        codigo, salida, _ = _main(capsys, "--raiz", str(raiz), "--json", *opciones)
        datos = json.loads(salida)
        assert (codigo, datos["ok"]) == (0, True)
        assert "despues" not in datos
        assert [c["capa"] for c in datos["capas"]] == [
            "local",
            "repo",
            "github",
            "nube",
            "actions",
        ]
        pasos = [p for c in datos["capas"] for p in c["pasos"]]
        assert {p["estado"] for p in pasos if p["verificable"]} == {"ok"}
        assert [(p["paso"], p["estado"]) for p in pasos if not p["verificable"]] == [
            ("GitHub App", "manual"),
            ("App de Claude", "manual"),
            ("Claude Code", "manual"),
            ("Codex", "manual"),
        ]
    assert doble_ajustes.writes() == []


def test_un_manual_verificable_sale_con_1(
    doble_sistema: FakeSystem,
    doble_ajustes: FakeSettingsGitHub,
    capsys: pytest.CaptureFixture[str],
) -> None:
    doble_ajustes.load_real()
    doble_ajustes.fixes = {"enabled": True}
    raiz = proyecto_con_commit(doble_sistema)
    git(doble_sistema, raiz, "remote", "add", "origin", URL)
    codigo, salida, _ = _main(capsys, "--raiz", str(raiz))
    assert codigo == 1
    assert salida.endswith(
        "\nResultado: 1 manual; 4 pasos que solo puedes comprobar tú.\n"
    )


def test_solo_un_manual_puede_no_ser_verificable() -> None:
    for estado in ("ok", "hecho", "error"):
        with pytest.raises(ValueError, match="no verificable"):
            core.Step("nube", "x", estado, "", verifiable=False)


def test_con_una_capa_solo_se_ejecuta_esa(
    doble_sistema: FakeSystem, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = str(proyecto(doble_sistema))
    codigo, salida, _ = _main(capsys, "local", "--raiz", raiz)
    assert codigo == 0
    assert "Capa repo" not in salida and "Capa github" not in salida
    codigo, salida, _ = _main(capsys, "nube", "--raiz", raiz)
    assert codigo == 0
    assert "Capa local" not in salida
    assert "3 pasos que solo puedes comprobar tú" in salida


# ── El orden de las capas (P7) ──────────────────────────────────────────────


def test_github_espera_a_repo(
    doble_sistema: FakeSystem, doble_ajustes: FakeSettingsGitHub
) -> None:
    raiz = proyecto(doble_sistema)
    (raiz / "AGENTS.md").write_text("mío\n", encoding="utf-8")
    informe = run_environment(raiz)
    for capa in ("github", "nube", "actions"):
        unico = paso(informe, capa, capa)
        assert unico.state == "manual"
        assert unico.detail.endswith("quedar en verde la capa repo")
    assert doble_ajustes.calls == []


def test_sin_local_en_verde_no_corre_ninguna_otra(
    doble_sistema: FakeSystem, doble_ajustes: FakeSettingsGitHub
) -> None:
    doble_sistema.remove("claude")
    informe = run_environment(proyecto(doble_sistema))
    assert [len(capa.steps) for capa in informe.layers[1:]] == [1, 1, 1, 1]
    assert doble_ajustes.calls == []


def test_con_comprobar_github_nube_y_actions_corren_siempre(
    doble_sistema: FakeSystem, doble_ajustes: FakeSettingsGitHub
) -> None:
    doble_ajustes.load_real()
    raiz = proyecto_con_commit(doble_sistema, modo="automatico")
    git(doble_sistema, raiz, "remote", "add", "origin", URL)
    (raiz / "AGENTS.md").write_text("mío\n", encoding="utf-8")
    doble_sistema.remove("claude")
    antes = foto(raiz)
    informe = run_environment(raiz, check_only=True)
    assert not informe.ok
    assert paso(informe, "repo", "repo").state == "manual"
    # Automático: al ruleset del H0 le faltan los checks de T-10, que no se escriben.
    ruleset = paso(informe, "github", "ruleset")
    assert ruleset.state == "manual"
    assert "faltan checks obligatorios" in ruleset.detail
    assert paso(informe, "nube", "script").state == "ok"
    fino = paso(informe, "actions", "implementar")
    assert fino.detail == ".github/workflows/implementar.yml: falta"
    assert informe == run_environment(raiz, check_only=True)
    assert doble_ajustes.writes() == []
    assert foto(raiz) == antes


def test_nube_corre_con_codeql_pendiente(
    doble_sistema: FakeSystem, doble_ajustes: FakeSettingsGitHub
) -> None:
    raiz = proyecto_con_commit(doble_sistema)
    git(doble_sistema, raiz, "remote", "add", "origin", URL)
    informe = run_environment(raiz)
    assert estados(informe)[("github", "CodeQL")] == "manual"
    assert estados(informe)[("nube", "script")] == "ok"
    assert not informe.ok


# ── El resto de la orden ────────────────────────────────────────────────────


def test_comprobar_sale_con_1_y_da_la_orden(
    doble_sistema: FakeSystem, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = proyecto(doble_sistema)
    codigo, salida, _ = _main(
        capsys, "repo", "--comprobar", "--json", "--raiz", str(raiz)
    )
    datos = json.loads(salida)
    assert codigo == 1
    assert datos["comprobar"] is True
    git = datos["capas"][0]["pasos"][0]
    assert (git["estado"], git["orden"]) == ("manual", "menairos entorno repo")
    assert datos["capas"][0]["sin_ejecutar"] == [
        "plantillas",
        "uv sync",
        "pre-commit",
        "primer commit",
    ]
    assert not (raiz / ".git").exists()


def test_un_paso_manual_sale_con_1_aunque_no_haya_errores(
    doble_sistema: FakeSystem,
    doble_ajustes: FakeSettingsGitHub,
    capsys: pytest.CaptureFixture[str],
) -> None:
    doble_sistema.answer(github.AUTH_STATUS, code=1)
    raiz = proyecto(doble_sistema)
    codigo, salida, _ = _main(capsys, "--raiz", str(raiz))
    assert codigo == 1
    assert f"orden: {github.AUTH_LOGIN}" in salida
    assert "no se ejecutó: antes tiene que quedar en verde la capa local" in salida
    assert salida.endswith("\nResultado: 5 manuales.\n")
    assert not (raiz / ".git").exists()
    assert doble_ajustes.calls == []


def test_un_conflicto_se_lista_en_el_texto(
    doble_sistema: FakeSystem, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = proyecto(doble_sistema)
    (raiz / "AGENTS.md").write_text("mío\n", encoding="utf-8")
    codigo, salida, _ = _main(capsys, "repo", "--raiz", str(raiz))
    assert codigo == 1
    assert "conflictos:\n           AGENTS.md: existe con otro contenido\n" in salida
    assert "Sin ejecutar: uv sync, pre-commit, primer commit." in salida


def test_sin_menairos_toml_sale_con_2(
    doble_sistema: FakeSystem, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    codigo, salida, errores = _main(capsys, "--raiz", str(tmp_path))
    assert (codigo, salida) == (2, "")
    assert "no hay menairos.toml" in errores and "/crear-spec" in errores
    assert doble_sistema.calls == []


def test_un_menairos_toml_no_valido_sale_con_2(
    doble_sistema: FakeSystem, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = proyecto(doble_sistema, extra='\n[modo]\ndefecto = "rapido"\n')
    codigo, _, errores = _main(capsys, "--raiz", str(raiz))
    assert codigo == 2
    assert "menairos.toml no es válido (modo.defecto" in errores


def test_una_raiz_que_no_existe_sale_con_2(
    doble_sistema: FakeSystem, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    codigo, _, errores = _main(capsys, "--raiz", str(tmp_path / "no-existe"))
    assert codigo == 2
    assert "no es una carpeta" in errores


def test_una_capa_que_no_existe_sale_con_2(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as salida:
        main(["entorno", "otra"])
    assert salida.value.code == 2
    error = capsys.readouterr().err
    assert "orden no válida" in error
    assert all(capa in error for capa in ("local", "repo", "github", "nube", "actions"))


# ── La barrera ──────────────────────────────────────────────────────────────


def test_sin_doble_la_orden_no_llega_al_sistema_real(tmp_path: Path) -> None:
    (tmp_path / "menairos.toml").write_text(
        '[menairos]\nversion = "3.0.0"\n[proyecto]\nnombre = "demo"\n'
        'repo = "ejemplo/demo"\n[stack]\nplantillas = ["base", "python-uv"]\n',
        encoding="utf-8",
    )
    with pytest.raises(RealSystemCall):
        run_environment(tmp_path, "local")
    with pytest.raises(RealSystemCall):
        core.default_system()


def test_el_entorno_de_los_programas_no_lleva_otro_repo_ni_otro_venv() -> None:
    padre = {
        "PATH": "/usr/bin",
        "GIT_DIR": "/otro/.git",
        "GIT_INDEX_FILE": "/otro/.git/index",
        "GIT_WORK_TREE": "/otro",
        "GIT_AUTHOR_NAME": "Prueba",
        "VIRTUAL_ENV": "/otro/.venv",
    }
    assert core.environment_for_children(padre) == {
        "PATH": "/usr/bin",
        "GIT_AUTHOR_NAME": "Prueba",
        **github.GH_ENV,
    }


def test_git_habla_en_ingles_para_que_se_lean_sus_mensajes() -> None:
    padre = {"LANG": "es_ES.UTF-8", "LANGUAGE": "es"}
    assert core.environment_for_children(padre, "git")["LC_ALL"] == "C"
    assert "LC_ALL" not in core.environment_for_children(padre, "uv")


def test_git_nunca_pregunta_por_la_contrasena_en_la_terminal() -> None:
    padre = {"GIT_ASKPASS": "/de/vscode/askpass.sh"}
    entorno = core.environment_for_children(padre, "git")
    assert entorno["GIT_TERMINAL_PROMPT"] == "0"


@pytest.mark.parametrize("con_credencial", [True, False])
def test_solo_el_push_va_sin_asistentes_de_contrasenas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, con_credencial: bool
) -> None:
    """VS Code define GIT_ASKPASS: con él, git se quedaba esperando (T-12).

    Los hooks de un commit sí lo conservan: pueden bajar algo de un repo privado.
    """
    anotado = tmp_path / "lanzado"
    asistente = tmp_path / "askpass"
    asistente.write_text(f'#!/bin/sh\ntouch "{anotado}"\necho x\n', encoding="utf-8")
    asistente.chmod(0o755)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_ASKPASS", str(asistente))
    monkeypatch.setenv("SSH_ASKPASS", str(asistente))
    # «git credential fill» lee la petición de un alias, porque RealSystem no da stdin.
    peticion = "printf 'protocol=https\\nhost=example.invalid\\n\\n'"
    alias = f"alias.pide=!{peticion} | git credential fill"
    credencial = github.GIT_CREDENTIAL if con_credencial else ()
    sin_helper = () if con_credencial else ("-c", "credential.helper=")
    orden = ["git", *credencial, *sin_helper, "-c", f"core.askPass={asistente}"]
    hecho = core.RealSystem().run([*orden, "-c", alias, "pide"], tmp_path, 20)
    assert anotado.exists() is (not con_credencial), hecho
    assert (hecho.code == 0) is (not con_credencial)


def test_la_raiz_del_json_es_la_ruta_real(
    doble_sistema: FakeSystem,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raiz = proyecto(doble_sistema)
    monkeypatch.chdir(raiz)
    _, salida, _ = _main(capsys, "local", "--json")
    assert json.loads(salida)["raiz"] == str(raiz.resolve())


def test_el_sistema_real_no_lanza_lo_que_no_existe(tmp_path: Path) -> None:
    sistema = core.RealSystem()
    resultado = sistema.run(["programa-que-no-existe-en-ninguna-parte"], tmp_path)
    assert resultado.code == 127
    assert sistema.which("programa-que-no-existe-en-ninguna-parte") is None


def test_el_sistema_real_anade_el_entorno_que_se_le_pide(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``env`` llega al hijo aunque el padre tenga otro valor de una variable de git."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    sistema = core.RealSystem()
    assert sistema.run(["git", "init", "-q", str(tmp_path)]).code == 0
    orden = ["git", "rev-parse", "--git-path", "objects"]

    # El de un padre dentro de un repo ajeno (GIT_OBJECT_DIRECTORY) no llega al hijo…
    monkeypatch.setenv("GIT_OBJECT_DIRECTORY", str(tmp_path / "del-padre"))
    assert sistema.run(orden, tmp_path).out.strip() == ".git/objects"
    # …y el que se pide expresamente, sí.
    (tmp_path / "pedido").mkdir()  # sin la carpeta, git no reconoce el repo
    pedido = {"GIT_OBJECT_DIRECTORY": str(tmp_path / "pedido")}
    hecho = sistema.run(orden, tmp_path, env=pedido)
    assert hecho.out.strip() == pedido["GIT_OBJECT_DIRECTORY"], hecho


def test_el_doble_pasa_el_entorno_pedido_a_git(doble_sistema: FakeSystem) -> None:
    carpeta = doble_sistema.home() / "r"
    carpeta.mkdir()
    doble_sistema.run(["git", "init", "-q", str(carpeta)])
    (carpeta / "otros").mkdir()
    pedido = {"GIT_OBJECT_DIRECTORY": str(carpeta / "otros")}
    hecho = doble_sistema.run(
        ["git", "rev-parse", "--git-path", "objects"], carpeta, env=pedido
    )
    assert hecho.out.strip() == pedido["GIT_OBJECT_DIRECTORY"]
    assert doble_sistema.envs[-1] == pedido


def test_un_paso_de_nombre_largo_no_se_pega_a_su_detalle(tmp_path: Path) -> None:
    """politica-pull-request-target pasa de la columna (T-09)."""
    import io

    from menairos import cli

    paso_largo = core.maker("actions", "politica-pull-request-target")("ok", "bien")
    informe = core.Report(tmp_path, True, [core.Layer("actions", [paso_largo])])
    salida = io.StringIO()
    cli._print_environment(informe, salida)  # pyright: ignore[reportPrivateUsage]
    assert "  ok     politica-pull-request-target bien" in salida.getvalue()
