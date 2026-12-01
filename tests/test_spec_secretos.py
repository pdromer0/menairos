"""Tests de `menairos spec secretos` (T-16, hito-0.md 4.2, fase 0 del modo MVP).

gitleaks por toda la historia de un MVP. En los tests normales gitleaks es un doble
(un programa falso que da un informe JSON); el test lento usa el de verdad, si hay
uno, con un repo de juguete y una clave falsa hecha en el momento. Datos sintéticos.
"""

import json
import os
from pathlib import Path

import pytest
from doble_sistema import FakeSystem

from menairos import spec_secrets
from menairos.cli import main
from menairos.environment.core import RealSystem
from menairos.environment.provocations import fake_key

COMMIT = "1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d"
AUTOR = "Fulana de Prueba"
CORREO = "fulana@example.invalid"
CLAVE = "ghp_" + "Ab1" * 12


def _informe(*hallazgos: dict[str, object]) -> str:
    """Un informe de gitleaks con --redact, con lo que no se debe enseñar incluido."""
    return json.dumps(
        [
            {
                "RuleID": "github-pat",
                "File": "config.py",
                "StartLine": 3,
                "Commit": COMMIT,
                "Secret": "REDACTED",
                "Match": 'token = "REDACTED"',
                "Author": AUTOR,
                "Email": CORREO,
                "Fingerprint": f"{COMMIT}:config.py:github-pat:3",
            }
            | dict(h)
            for h in (hallazgos or ({},))
        ]
    )


def _orden(programa: str, raiz: Path) -> list[str]:
    return [
        programa,
        "git",
        "--no-banner",
        "--no-color",
        "--redact",
        "--ignore-gitleaks-allow",
        "-l",
        "error",
        "--report-format",
        "json",
        "--report-path",
        "-",
        "--exit-code",
        "42",
        str(raiz),
    ]


def _git(doble: FakeSystem, carpeta: Path, *argumentos: str) -> str:
    hecho = doble.run(["git", *argumentos], carpeta)
    assert hecho.code == 0, hecho.err
    return hecho.out


def _repo(doble: FakeSystem, carpeta: Path, commits: int = 2) -> Path:
    carpeta.mkdir(parents=True)
    _git(doble, carpeta, "init", "-q", "-b", "main")
    for n in range(commits):
        (carpeta / f"f{n}.txt").write_text(f"{n}\n", encoding="utf-8")
        _git(doble, carpeta, "add", "--", ".")
        _git(doble, carpeta, "commit", "-q", "-m", f"commit {n}")
    return carpeta


@pytest.fixture
def gitleaks(doble_sistema: FakeSystem) -> FakeSystem:
    doble_sistema.install("gitleaks")
    # run() busca el programa por la palabra con que se lanza: la ruta de which().
    doble_sistema.programs["/usr/bin/gitleaks"] = "/usr/bin/gitleaks"
    return doble_sistema


def _con_respuesta(
    doble: FakeSystem, raiz: Path, code: int, out: str = "", err: str = ""
) -> None:
    doble.answer(_orden("/usr/bin/gitleaks", raiz), code=code, out=out, err=err)


# ── Dónde está gitleaks ─────────────────────────────────────────────────────


def _binario(cache: Path, repo: str, tiempo: int, ejecutable: bool = True) -> Path:
    ruta = cache / repo / "golangenv-default" / "bin" / "gitleaks"
    ruta.parent.mkdir(parents=True)
    ruta.write_text("#!/bin/sh\n", encoding="utf-8")
    ruta.chmod(0o755 if ejecutable else 0o644)
    os.utime(ruta, (tiempo, tiempo))
    return ruta


def test_el_del_path_gana_a_la_cache(doble_sistema: FakeSystem, tmp_path: Path) -> None:
    doble_sistema.install("gitleaks")
    _binario(tmp_path / "cache", "repoaaaa", 100)
    assert spec_secrets.find_gitleaks(doble_sistema, tmp_path / "cache") == (
        "/usr/bin/gitleaks"
    )


def test_sin_path_usa_el_mas_reciente_de_la_cache_de_pre_commit(
    doble_sistema: FakeSystem, tmp_path: Path
) -> None:
    cache = tmp_path / "cache"
    _binario(cache, "repoaaaa", 100)
    nuevo = _binario(cache, "repobbbb", 200)
    _binario(cache, "repocccc", 50)
    assert spec_secrets.find_gitleaks(doble_sistema, cache) == str(nuevo)


def test_un_fichero_que_no_se_puede_ejecutar_no_vale(
    doble_sistema: FakeSystem, tmp_path: Path
) -> None:
    _binario(tmp_path / "cache", "repoaaaa", 100, ejecutable=False)
    assert spec_secrets.find_gitleaks(doble_sistema, tmp_path / "cache") is None


def test_sin_gitleaks_en_ningun_sitio_es_none(
    doble_sistema: FakeSystem, tmp_path: Path
) -> None:
    assert spec_secrets.find_gitleaks(doble_sistema, tmp_path / "no-existe") is None


def test_la_cache_sale_de_pre_commit_home_o_de_xdg_o_de_home(tmp_path: Path) -> None:
    assert spec_secrets.cache_folder({"PRE_COMMIT_HOME": "/a/b"}) == Path("/a/b")
    assert spec_secrets.cache_folder({"XDG_CACHE_HOME": "/x"}) == Path("/x/pre-commit")
    assert spec_secrets.cache_folder({}) == Path.home() / ".cache" / "pre-commit"
    antes = {"PRE_COMMIT_HOME": "/a", "XDG_CACHE_HOME": "/x"}
    assert spec_secrets.cache_folder(antes) == Path("/a")


# ── El escaneo ──────────────────────────────────────────────────────────────


def test_pasa_gitleaks_por_toda_la_historia_y_sin_ensenar_nada(
    gitleaks: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _con_respuesta(gitleaks, raiz, 0)
    resultado = spec_secrets.scan(raiz, gitleaks)
    assert resultado.clean
    assert resultado.commits == 2
    ordenes = [argv for argv, _ in gitleaks.calls if argv[0] == "/usr/bin/gitleaks"]
    assert ordenes == [tuple(_orden("/usr/bin/gitleaks", raiz))]
    # La historia: el subcomando git, sin --staged ni --pre-commit (solo el árbol).
    assert "--staged" not in ordenes[0] and "--pre-commit" not in ordenes[0]
    assert "--redact" in ordenes[0]


def test_con_hallazgos_da_regla_fichero_linea_y_commit_corto(
    gitleaks: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _con_respuesta(gitleaks, raiz, 42, _informe())
    resultado = spec_secrets.scan(raiz, gitleaks)
    assert not resultado.clean
    assert resultado.leaks == (
        spec_secrets.Leak("github-pat", "config.py", 3, "1a2b3c4d"),
    )


def test_los_hallazgos_salen_ordenados_por_fichero_y_linea(
    gitleaks: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    informe = _informe(
        {"File": "z.py", "StartLine": 1},
        {"File": "a.py", "StartLine": 9},
        {"File": "a.py", "StartLine": 2},
    )
    _con_respuesta(gitleaks, raiz, 42, informe)
    vistos = [(x.file, x.line) for x in spec_secrets.scan(raiz, gitleaks).leaks]
    assert vistos == [("a.py", 2), ("a.py", 9), ("z.py", 1)]


def test_un_repo_sin_commits_no_tiene_historia_y_no_lanza_gitleaks(
    doble_sistema: FakeSystem, tmp_path: Path
) -> None:
    raiz = tmp_path / "vacio"
    raiz.mkdir()
    _git(doble_sistema, raiz, "init", "-q", "-b", "main")
    resultado = spec_secrets.scan(raiz, doble_sistema)  # ni siquiera hay gitleaks
    assert resultado.clean and resultado.commits == 0 and resultado.program is None


def test_sin_gitleaks_dice_como_instalarlo(
    doble_sistema: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(doble_sistema, tmp_path / "mvp")
    with pytest.raises(spec_secrets.UsageError, match="gitleaks no está instalado"):
        spec_secrets.scan(raiz, doble_sistema, tmp_path / "sin-cache")


def test_una_carpeta_sin_git_se_dice(doble_sistema: FakeSystem, tmp_path: Path) -> None:
    (tmp_path / "sin-git").mkdir()
    with pytest.raises(spec_secrets.UsageError, match="no es un repo de git"):
        spec_secrets.scan(tmp_path / "sin-git", doble_sistema)


def test_una_ruta_que_no_existe_se_dice(
    doble_sistema: FakeSystem, tmp_path: Path
) -> None:
    with pytest.raises(spec_secrets.UsageError, match="no existe o no es una carpeta"):
        spec_secrets.scan(tmp_path / "nada", doble_sistema)


def test_un_fichero_no_es_una_carpeta(
    doble_sistema: FakeSystem, tmp_path: Path
) -> None:
    (tmp_path / "f.txt").write_text("x", encoding="utf-8")
    with pytest.raises(spec_secrets.UsageError, match="no existe o no es una carpeta"):
        spec_secrets.scan(tmp_path / "f.txt", doble_sistema)


def test_una_subcarpeta_de_un_repo_no_es_la_raiz(
    gitleaks: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    (raiz / "src").mkdir()
    with pytest.raises(spec_secrets.UsageError, match="no es su raíz"):
        spec_secrets.scan(raiz / "src", gitleaks)


def test_un_fallo_de_gitleaks_no_es_un_hallazgo(
    gitleaks: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _con_respuesta(gitleaks, raiz, 1, err="uno\ndos\ntres\ncuatro: fallo grave\n")
    with pytest.raises(spec_secrets.UsageError) as error:
        spec_secrets.scan(raiz, gitleaks)
    assert "gitleaks falló: dos\ntres\ncuatro: fallo grave" in str(error.value)
    assert "uno" not in str(error.value)


@pytest.mark.parametrize(
    "informe", ["", "no es json", "{}", "[]", "[3]", '[{"RuleID": 1}]']
)
def test_un_informe_que_no_se_entiende_es_un_error_no_un_limpio(
    gitleaks: FakeSystem, tmp_path: Path, informe: str
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _con_respuesta(gitleaks, raiz, 42, informe)
    with pytest.raises(spec_secrets.UsageError, match="su informe no se entiende"):
        spec_secrets.scan(raiz, gitleaks)


def test_el_nombre_de_un_fichero_con_caracteres_de_control_se_limpia(
    gitleaks: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _con_respuesta(gitleaks, raiz, 42, _informe({"File": "a\x1b[31mb.py"}))
    assert spec_secrets.scan(raiz, gitleaks).leaks[0].file == "a?[31mb.py"


@pytest.mark.parametrize("nombre", [".gitleaksignore", ".gitleaks.toml"])
def test_avisa_de_lo_que_puede_esconder_hallazgos(
    gitleaks: FakeSystem, tmp_path: Path, nombre: str
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    (raiz / nombre).write_text("", encoding="utf-8")
    _con_respuesta(gitleaks, raiz, 0)
    resultado = spec_secrets.scan(raiz, gitleaks)
    assert resultado.warnings == (
        f"el MVP tiene {nombre}: lo que ignora puede esconder claves, y el resultado "
        "queda sin comprobar",
    )
    assert resultado.clean and resultado.unreliable
    assert resultado.state == "no_comprobado"


def test_una_ruta_relativa_llega_a_gitleaks_absoluta(
    gitleaks: FakeSystem, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """gitleaks se lanza dentro del repo: «mvp» relativo ya no existiría allí."""
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _con_respuesta(gitleaks, raiz, 0)
    monkeypatch.chdir(tmp_path)
    resultado = spec_secrets.scan(Path("mvp"), gitleaks)
    assert resultado.clean
    assert resultado.root == raiz
    ordenes = [argv for argv, _ in gitleaks.calls if argv[0] == "/usr/bin/gitleaks"]
    assert ordenes == [tuple(_orden("/usr/bin/gitleaks", raiz))]


def test_la_cli_con_ruta_relativa_y_con_el_punto(
    gitleaks: FakeSystem,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _con_respuesta(gitleaks, raiz, 0)
    monkeypatch.chdir(raiz)
    codigo, fuera, _ = _cli(capsys, ".")
    assert codigo == 0
    assert f"spec secretos · {raiz} ·" in fuera


# ── La CLI ──────────────────────────────────────────────────────────────────


def _cli(capsys: pytest.CaptureFixture[str], *argumentos: str) -> tuple[int, str, str]:
    codigo = main(["spec", "secretos", *argumentos])
    fuera = capsys.readouterr()
    return codigo, fuera.out, fuera.err


def test_la_cli_sale_con_0_sin_hallazgos(
    gitleaks: FakeSystem, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _con_respuesta(gitleaks, raiz, 0)
    codigo, fuera, _ = _cli(capsys, str(raiz))
    assert codigo == 0
    assert "2 commits, todas las ramas" in fuera
    assert "Sin hallazgos (gitleaks: /usr/bin/gitleaks)." in fuera


def test_la_cli_sale_con_1_con_hallazgos_y_no_ensena_la_clave_ni_al_autor(
    gitleaks: FakeSystem, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _con_respuesta(gitleaks, raiz, 42, _informe())
    codigo, fuera, error = _cli(capsys, str(raiz))
    assert codigo == 1
    assert "github-pat  config.py:3  commit 1a2b3c4d" in fuera
    assert "Hallazgos (1):" in fuera
    for secreto in (AUTOR, CORREO, "REDACTED", COMMIT):
        assert secreto not in fuera + error


def test_la_cli_en_json(
    gitleaks: FakeSystem, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _con_respuesta(gitleaks, raiz, 42, _informe())
    codigo, fuera, _ = _cli(capsys, str(raiz), "--json")
    datos = json.loads(fuera)
    assert codigo == 1
    assert datos == {
        "ok": False,
        "resultado": "con_hallazgos",
        "ruta": str(raiz),
        "gitleaks": "/usr/bin/gitleaks",
        "commits": 2,
        "hallazgos": [
            {
                "regla": "github-pat",
                "fichero": "config.py",
                "linea": 3,
                "commit": "1a2b3c4d",
            }
        ],
        "avisos": [],
        "anotado": None,
    }
    for secreto in (AUTOR, CORREO, "REDACTED"):
        assert secreto not in fuera


def test_la_cli_sale_con_2_si_no_puede_ejecutarse(
    doble_sistema: FakeSystem, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "sin-git").mkdir()
    codigo, fuera, error = _cli(capsys, str(tmp_path / "sin-git"))
    assert codigo == 2
    assert fuera == ""
    assert error.startswith("menairos spec secretos: error: ")


def test_la_cli_sin_commits_lo_dice(
    doble_sistema: FakeSystem, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = tmp_path / "vacio"
    raiz.mkdir()
    _git(doble_sistema, raiz, "init", "-q", "-b", "main")
    codigo, fuera, _ = _cli(capsys, str(raiz))
    assert codigo == 0
    assert "Sin commits: no hay historia que escanear." in fuera


# ── Con el gitleaks de verdad ───────────────────────────────────────────────


@pytest.mark.slow
def test_gitleaks_real_encuentra_la_clave_borrada_en_un_commit_antiguo(
    doble_sistema: FakeSystem, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """El árbol de HEAD está limpio y la historia no: solo la historia la tiene."""
    sistema = RealSystem()
    if spec_secrets.find_gitleaks(sistema) is None:
        pytest.skip("no hay gitleaks en el PATH ni en la caché de pre-commit")
    clave = fake_key()
    raiz = tmp_path / "mvp"
    raiz.mkdir()
    _git(doble_sistema, raiz, "init", "-q", "-b", "main")
    pasos = [
        ("vasos.py", 'print("hola")\n'),
        ("config.py", f'TOKEN = "{clave}"\n'),
    ]
    for nombre, texto in pasos:
        (raiz / nombre).write_text(texto, encoding="utf-8")
        _git(doble_sistema, raiz, "add", "--", nombre)
        _git(doble_sistema, raiz, "commit", "-q", "-m", f"añade {nombre}")
    (raiz / "config.py").write_text('TOKEN = ""\n', encoding="utf-8")
    _git(doble_sistema, raiz, "commit", "-q", "-am", "borra la clave")
    assert clave not in (raiz / "config.py").read_text(encoding="utf-8")

    resultado = spec_secrets.scan(raiz, sistema)
    assert resultado.commits == 3
    # La misma ruta, relativa: gitleaks corre dentro del repo y tiene que verla igual.
    monkeypatch.chdir(tmp_path)
    assert spec_secrets.scan(Path("mvp"), sistema).leaks == resultado.leaks
    [hallazgo] = resultado.leaks
    assert (hallazgo.rule, hallazgo.file, hallazgo.line) == (
        "github-pat",
        "config.py",
        1,
    )
    assert hallazgo.commit == _git(doble_sistema, raiz, "rev-parse", "HEAD~1")[:8]
    assert clave not in repr(resultado)


@pytest.mark.slow
def test_gitleaks_real_no_da_hallazgos_en_un_repo_limpio(
    doble_sistema: FakeSystem, tmp_path: Path
) -> None:
    sistema = RealSystem()
    if spec_secrets.find_gitleaks(sistema) is None:
        pytest.skip("no hay gitleaks en el PATH ni en la caché de pre-commit")
    raiz = _repo(doble_sistema, tmp_path / "mvp", commits=3)
    resultado = spec_secrets.scan(raiz, sistema)
    assert resultado.clean and resultado.commits == 3


@pytest.mark.parametrize(
    ("codigo", "salida"), [(0, "raro\n"), (0, ""), (128, ""), (1, "3\n")]
)
def test_si_git_no_cuenta_los_commits_no_se_da_por_limpio(
    gitleaks: FakeSystem, tmp_path: Path, codigo: int, salida: str
) -> None:
    """Un error de git no es «sin historia»: sería un limpio que nadie comprobó."""
    raiz = _repo(gitleaks, tmp_path / "mvp")
    gitleaks.answer(
        ["git", "rev-list", "--all", "--count"], code=codigo, out=salida, err="fatal"
    )
    with pytest.raises(spec_secrets.UsageError, match="git no pudo contar los commits"):
        spec_secrets.scan(raiz, gitleaks)
    assert [a for a, _ in gitleaks.calls if a[0] == "/usr/bin/gitleaks"] == []


def test_un_clon_superficial_avisa_de_que_la_historia_puede_estar_incompleta(
    gitleaks: FakeSystem, tmp_path: Path
) -> None:
    origen = _repo(gitleaks, tmp_path / "origen", commits=3)
    clon = tmp_path / "clon"
    _git(
        gitleaks, tmp_path, "clone", "-q", "--depth", "1", f"file://{origen}", str(clon)
    )
    _con_respuesta(gitleaks, clon, 0)
    resultado = spec_secrets.scan(clon, gitleaks)
    assert resultado.commits == 1
    assert len(resultado.warnings) == 1
    assert resultado.warnings[0].startswith("el MVP es un clon superficial")
    assert resultado.clean and resultado.unreliable
    assert resultado.state == "no_comprobado"


def test_un_repo_completo_no_avisa_de_clon_superficial(
    gitleaks: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _con_respuesta(gitleaks, raiz, 0)
    assert spec_secrets.scan(raiz, gitleaks).warnings == ()


# ── El resultado que se anota: limpio, con_hallazgos o no_comprobado ────────


def test_limpio_solo_si_nada_pudo_esconder_claves(
    gitleaks: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _con_respuesta(gitleaks, raiz, 0)
    resultado = spec_secrets.scan(raiz, gitleaks)
    assert (resultado.state, resultado.unreliable) == ("limpio", False)


def test_con_hallazgos_gana_a_no_fiable(gitleaks: FakeSystem, tmp_path: Path) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    (raiz / ".gitleaksignore").write_text("", encoding="utf-8")
    _con_respuesta(gitleaks, raiz, 42, _informe())
    resultado = spec_secrets.scan(raiz, gitleaks)
    assert resultado.unreliable
    assert resultado.state == "con_hallazgos"


def test_sin_historia_un_archivo_de_ignorados_no_quita_el_limpio(
    doble_sistema: FakeSystem, tmp_path: Path
) -> None:
    raiz = tmp_path / "vacio"
    raiz.mkdir()
    _git(doble_sistema, raiz, "init", "-q", "-b", "main")
    (raiz / ".gitleaksignore").write_text("", encoding="utf-8")
    resultado = spec_secrets.scan(raiz, doble_sistema)
    assert (resultado.state, resultado.unreliable) == ("limpio", False)


def test_la_cli_sin_hallazgos_pero_no_fiable_sale_con_1_y_lo_dice(
    gitleaks: FakeSystem, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    (raiz / ".gitleaks.toml").write_text("", encoding="utf-8")
    _con_respuesta(gitleaks, raiz, 0)
    codigo, fuera, _ = _cli(capsys, str(raiz))
    assert codigo == 1
    assert "pero el resultado no es fiable: queda «no_comprobado»" in fuera
    assert "para publicar en abierto hace falta «limpio»" in fuera
    codigo, fuera, _ = _cli(capsys, str(raiz), "--json")
    datos = json.loads(fuera)
    assert (codigo, datos["ok"], datos["resultado"]) == (1, False, "no_comprobado")
    assert datos["hallazgos"] == []


# ── Lo que también esconde claves ───────────────────────────────────────────


def test_gitleaks_se_lanza_sin_hacer_caso_a_los_comentarios_gitleaks_allow(
    gitleaks: FakeSystem, tmp_path: Path
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _con_respuesta(gitleaks, raiz, 0)
    spec_secrets.scan(raiz, gitleaks)
    orden = next(a for a, _ in gitleaks.calls if a[0] == "/usr/bin/gitleaks")
    assert "--ignore-gitleaks-allow" in orden


@pytest.mark.parametrize("variable", ["GITLEAKS_CONFIG", "GITLEAKS_CONFIG_TOML"])
def test_una_variable_de_configuracion_de_gitleaks_deja_el_resultado_sin_comprobar(
    gitleaks: FakeSystem,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    variable: str,
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _con_respuesta(gitleaks, raiz, 0)
    monkeypatch.setenv(variable, "/otra/configuracion.toml")
    resultado = spec_secrets.scan(raiz, gitleaks)
    assert resultado.state == "no_comprobado"
    assert resultado.warnings == (
        f"la variable {variable} cambia la configuración de gitleaks y puede esconder "
        "claves: el resultado queda sin comprobar",
    )


def test_una_variable_vacia_no_cuenta(
    gitleaks: FakeSystem, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = _repo(gitleaks, tmp_path / "mvp")
    _con_respuesta(gitleaks, raiz, 0)
    monkeypatch.setenv("GITLEAKS_CONFIG", "")
    assert spec_secrets.scan(raiz, gitleaks).state == "limpio"


def test_la_cache_de_pre_commit_se_busca_en_el_home_del_sistema(tmp_path: Path) -> None:
    assert spec_secrets.cache_folder({}, tmp_path / "casa") == (
        tmp_path / "casa" / ".cache" / "pre-commit"
    )


def test_sin_cache_dada_se_busca_en_el_home_del_sistema_y_no_en_el_real(
    doble_sistema: FakeSystem, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PRE_COMMIT_HOME", raising=False)
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    cache = doble_sistema.home() / ".cache" / "pre-commit"
    esperado = _binario(cache, "repoaaaa", 100)
    assert spec_secrets.find_gitleaks(doble_sistema) == str(esperado)
