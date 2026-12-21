"""Tests de los plugins de terceros fijados a un commit (T-13 del H2).

Los repos de los plugins son repos de git de verdad en una carpeta temporal, que se
sirven por ``file://`` en lugar de GitHub: el test cambia ``GITHUB_URL`` y
``PROTOCOL`` del módulo, y un test aparte comprueba que fuera de los tests son los de
GitHub y ``https``. Las barreras de git se prueban con un git falso en un ``PATH``
cerrado, que apunta los argumentos y el entorno de cada orden.
"""

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from menairos import third_party as tp
from menairos.third_party import (
    BLOCK,
    LOAD,
    SKIP,
    Contents,
    File,
    Plugin,
    Unobtainable,
)

COMMIT = "c9308d8f85c0dd11919e9c9620743e5246980241"
OTRO = "c82f95bc9d46711013adb11f692bcd915f559ce0"
MANIFIESTO = b'{"name": "diseno", "version": "1.0.0"}\n'
SKILL = b"---\nname: probar\ndescription: Probar una web.\n---\n\n# Probar\n"
ENTORNO_GIT = {
    "PATH": os.environ["PATH"],
    "HOME": "/nonexistent",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_AUTHOR_NAME": "Prueba",
    "GIT_AUTHOR_EMAIL": "prueba@example.com",
    "GIT_COMMITTER_NAME": "Prueba",
    "GIT_COMMITTER_EMAIL": "prueba@example.com",
}


def _plugin(**cambios: object) -> Plugin:
    datos: dict[str, object] = {
        "name": "diseno",
        "repo": "dueno/plugins",
        "commit": COMMIT,
        "path": "plugins/diseno",
        "modes": ("automatico", "manual", "didactico"),
        "reviewed": None,
    }
    datos.update(cambios)
    return Plugin(**datos)  # pyright: ignore[reportArgumentType]


# ── La tabla de admisión: un test por celda ────────────────────────────────

SIN_CODIGO = Contents((), (), ())
CON_HOOKS = Contents((tp.HOOKS,), (), ())
SIN_COMMIT = Unobtainable("no se pudo obtener el commit")

# (estado, codigo_revisado, modo de la sesión, modos del plugin, resultado)
CELDAS = [
    ("sin-codigo", SIN_CODIGO, None, "automatico", ("automatico",), LOAD),
    ("sin-codigo", SIN_CODIGO, None, "manual", ("manual", "didactico"), LOAD),
    ("sin-codigo", SIN_CODIGO, None, "didactico", ("manual",), SKIP),
    ("autorizado", CON_HOOKS, COMMIT, "automatico", ("automatico",), LOAD),
    ("autorizado", CON_HOOKS, COMMIT, "didactico", ("didactico",), LOAD),
    ("autorizado", CON_HOOKS, COMMIT, "automatico", ("manual",), SKIP),
    ("sin-autorizar", CON_HOOKS, None, "automatico", ("automatico",), BLOCK),
    ("sin-autorizar", CON_HOOKS, None, "manual", ("manual",), BLOCK),
    ("sin-autorizar", CON_HOOKS, None, "manual", ("automatico",), SKIP),
    ("sin-commit", SIN_COMMIT, None, "automatico", ("automatico",), BLOCK),
    ("sin-commit", SIN_COMMIT, None, "didactico", ("didactico",), BLOCK),
    ("sin-commit", SIN_COMMIT, None, "automatico", ("didactico",), SKIP),
]


@pytest.mark.parametrize(
    ("estado", "revisado", "modo", "modos", "esperado"),
    [pytest.param(*c[1:], id=f"{c[0]}-{c[3]}-{'-'.join(c[4])}") for c in CELDAS],
)
def test_cada_celda_de_la_tabla_de_admision(
    estado: Contents | Unobtainable,
    revisado: str | None,
    modo: str,
    modos: tuple[str, ...],
    esperado: str,
) -> None:
    plugin = _plugin(modes=modos, reviewed=revisado)
    decision = tp.admit(plugin, estado, modo)
    assert decision.outcome == esperado
    if esperado == BLOCK:
        assert decision.reason


def test_codigo_autorizado_en_otro_commit_no_carga_en_ningun_modo() -> None:
    plugin = _plugin(reviewed=OTRO)
    for modo in tp.MODES:
        decision = tp.admit(plugin, CON_HOOKS, modo)
        assert decision.outcome == BLOCK
        assert "otro commit" in decision.reason and OTRO in decision.reason


def test_el_motivo_dice_que_trae() -> None:
    estado = Contents((tp.HOOKS, tp.MCP), (), ())
    decision = tp.admit(_plugin(), estado, "manual")
    assert decision.reason == ("trae hooks y servidores MCP y no tiene codigo_revisado")


def test_lo_que_nunca_se_admite_no_lo_salva_codigo_revisado() -> None:
    estado = Contents((), ("declara dependencies: instalaría otros plugins",), ())
    decision = tp.admit(_plugin(reviewed=COMMIT), estado, "automatico")
    assert decision.outcome == BLOCK
    assert decision.reason.startswith("no se admite: declara dependencies")


# ── Lo que trae un plugin ──────────────────────────────────────────────────


def _ficheros(**extra: bytes) -> dict[str, File]:
    ficheros = {tp.PLUGIN_MANIFEST: File(MANIFIESTO)}
    ficheros.update({ruta: File(datos) for ruta, datos in extra.items()})
    return ficheros


def _con(ruta: str, datos: bytes) -> dict[str, File]:
    return {tp.PLUGIN_MANIFEST: File(MANIFIESTO), ruta: File(datos)}


def _manifiesto(**claves: object) -> dict[str, File]:
    datos = {"name": "diseno", **claves}
    return {tp.PLUGIN_MANIFEST: File(json.dumps(datos).encode())}


@pytest.mark.parametrize(
    ("ficheros", "codigo"),
    [
        pytest.param(_con("hooks/hooks.json", b"{}"), (tp.HOOKS,), id="hooks-fichero"),
        pytest.param(_manifiesto(hooks="./h.json"), (tp.HOOKS,), id="hooks-manifiesto"),
        pytest.param(
            _con("agents/a.md", b"---\nname: a\nhooks:\n  Stop: []\n---\n"),
            (tp.HOOKS,),
            id="hooks-frontmatter-fuera-de-skills",
        ),
        pytest.param(
            _con("skills/x/SKILL.md", b"---\r\nname: x\r\nhooks: {}\r\n---\r\n"),
            (tp.HOOKS,),
            id="hooks-frontmatter-crlf",
        ),
        pytest.param(_con(".mcp.json", b"{}"), (tp.MCP,), id="mcp-fichero"),
        pytest.param(_manifiesto(mcpServers={}), (tp.MCP,), id="mcp-manifiesto"),
        pytest.param(_con(".lsp.json", b"{}"), (tp.LSP,), id="lsp-fichero"),
        pytest.param(_manifiesto(lspServers={}), (tp.LSP,), id="lsp-manifiesto"),
        pytest.param(
            _con("monitors/monitors.json", b"[]"), (tp.MONITORS,), id="monitores"
        ),
        pytest.param(
            _manifiesto(experimental={"monitors": "./m.json"}),
            (tp.MONITORS,),
            id="monitores-experimental",
        ),
        pytest.param(
            _con("commands/c.md", b"---\nallowed-tools: Bash(curl *)\n---\nHaz"),
            (tp.ALLOWED_TOOLS,),
            id="allowed-tools",
        ),
        pytest.param(
            _con("skills/x/SKILL.md", b"# Sin frontmatter\nhooks: no cuenta\n"),
            (),
            id="hooks-fuera-del-frontmatter-no-cuenta",
        ),
        pytest.param(_ficheros(), (), id="solo-conocimiento"),
    ],
)
def test_inspeccion_de_lo_que_corre_fuera_del_sandbox(
    ficheros: dict[str, File], codigo: tuple[str, ...]
) -> None:
    contenido = tp.inspect(_plugin(), ficheros)
    assert contenido.code == codigo
    assert contenido.refused == ()


@pytest.mark.parametrize(
    ("ficheros", "motivo"),
    [
        pytest.param(_manifiesto(dependencies=["otro"]), "dependencies", id="deps"),
        pytest.param(_con("settings.json", b"{}"), "settings.json", id="settings"),
        pytest.param(
            {tp.PLUGIN_MANIFEST: File(b'{"name": "otro"}')}, "«otro»", id="nombre"
        ),
        pytest.param({tp.PLUGIN_MANIFEST: File(b"[1]")}, "objeto JSON", id="json"),
    ],
)
def test_lo_que_no_se_admite_nunca(ficheros: dict[str, File], motivo: str) -> None:
    contenido = tp.inspect(_plugin(), ficheros)
    assert any(motivo in r for r in contenido.refused), contenido.refused


def test_las_ordenes_inyectadas_solo_se_dicen() -> None:
    ficheros = _ficheros(**{"skills/x/SKILL.md": b"Mira: !`git status`\n"})
    contenido = tp.inspect(_plugin(), ficheros)
    assert contenido.code == ()
    assert contenido.reported == (tp.INJECTED,)


@pytest.mark.parametrize("ruta", ["bin/git", "Bin/git", "bin/sub/herramienta"])
def test_bin_pide_codigo_revisado(ruta: str) -> None:
    """Un bin/git suplantaría una orden permitida (decisión de Pedro, T-13-D15)."""
    ficheros = _ficheros()
    ficheros[ruta] = File(b"#!/bin/sh\n", executable=True)
    contenido = tp.inspect(_plugin(), ficheros)
    assert contenido.code == (tp.BIN,)
    assert contenido.reported == ()
    assert tp.admit(_plugin(), contenido, "automatico").reason == (
        "trae ejecutables en bin/ y no tiene codigo_revisado"
    )
    assert tp.admit(_plugin(reviewed=COMMIT), contenido, "manual").outcome == LOAD


def test_un_fichero_que_solo_empieza_por_bin_no_cuenta() -> None:
    ficheros = _ficheros(**{"binario.md": b"# texto\n", "skills/bin/x.md": b"x"})
    assert tp.inspect(_plugin(), ficheros).code == ()


def test_una_skill_suelta_va_dentro_de_un_plugin_con_su_nombre() -> None:
    plugin = _plugin(name="probar", path="skills/probar")
    ficheros = {"SKILL.md": File(SKILL), "scripts/s.py": File(b"x", True)}
    dispuesto = tp.layout(plugin, ficheros)
    assert set(dispuesto) == {
        tp.PLUGIN_MANIFEST,
        "skills/probar/SKILL.md",
        "skills/probar/scripts/s.py",
    }
    assert dispuesto["skills/probar/scripts/s.py"].executable
    manifiesto = json.loads(dispuesto[tp.PLUGIN_MANIFEST].data)
    assert manifiesto["name"] == "probar"
    assert tp.inspect(plugin, dispuesto) == Contents((), (), ())


def test_un_plugin_se_queda_como_esta_aunque_traiga_skill_md() -> None:
    ficheros = _ficheros(**{"SKILL.md": SKILL})
    assert tp.layout(_plugin(), ficheros) == ficheros


def test_ni_plugin_ni_skill() -> None:
    with pytest.raises(Unobtainable, match="no es un plugin"):
        tp.layout(_plugin(), {"README.md": File(b"hola")})


# ── Obtener con git de verdad ──────────────────────────────────────────────


def _git(carpeta: Path, *args: str, entrada: bytes | None = None) -> str:
    hecho = subprocess.run(
        ["git", "-C", str(carpeta), *args],
        input=entrada,
        capture_output=True,
        env=ENTORNO_GIT,
        check=True,
    )
    return hecho.stdout.decode().strip()


def _repo(servidor: Path, nombre: str = "dueno/plugins") -> Path:
    carpeta = servidor / f"{nombre}.git"
    carpeta.mkdir(parents=True)
    _git(carpeta, "init", "-q", "-b", "main")
    _git(carpeta, "config", "uploadpack.allowFilter", "true")
    _git(carpeta, "config", "uploadpack.allowAnySHA1InWant", "true")
    return carpeta


def _commit(repo: Path, ficheros: dict[str, bytes], mensaje: str = "c") -> str:
    for ruta, datos in ficheros.items():
        destino = repo / ruta
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(datos)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", mensaje)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def servidor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    raiz = tmp_path / "servidor"
    raiz.mkdir()
    monkeypatch.setattr(tp, "GITHUB_URL", f"file://{raiz}/")
    monkeypatch.setattr(tp, "PROTOCOL", "file")
    return raiz


DISENO = {
    "plugins/diseno/.claude-plugin/plugin.json": MANIFIESTO,
    "plugins/diseno/skills/diseno/SKILL.md": b"---\nname: diseno\n---\n# Diseno\n",
    "plugins/otro/README.md": b"otro plugin del mismo repo",
}


def test_obtiene_la_carpeta_del_commit(servidor: Path, tmp_path: Path) -> None:
    repo = _repo(servidor)
    commit = _commit(repo, DISENO)
    _commit(repo, {"plugins/diseno/skills/diseno/SKILL.md": b"cambiado"})
    trabajo = tmp_path / "trabajo"
    trabajo.mkdir()
    ficheros = tp.fetch(_plugin(commit=commit), trabajo)
    assert ficheros == {
        ".claude-plugin/plugin.json": File(MANIFIESTO),
        "skills/diseno/SKILL.md": File(b"---\nname: diseno\n---\n# Diseno\n"),
    }


def test_la_raiz_del_repo_y_el_bit_de_ejecucion(servidor: Path, tmp_path: Path) -> None:
    repo = _repo(servidor, "dueno/solo")
    (repo / "bin").mkdir()
    (repo / "bin" / "h").write_bytes(b"#!/bin/sh\n")
    (repo / "bin" / "h").chmod(0o755)
    commit = _commit(repo, {".claude-plugin/plugin.json": MANIFIESTO})
    trabajo = tmp_path / "t"
    trabajo.mkdir()
    plugin = _plugin(repo="dueno/solo", path=".", commit=commit)
    ficheros = tp.fetch(plugin, trabajo)
    assert set(ficheros) == {".claude-plugin/plugin.json", "bin/h"}
    assert ficheros["bin/h"].executable
    assert not ficheros[".claude-plugin/plugin.json"].executable


@pytest.mark.parametrize(
    ("caso", "mensaje"),
    [
        ("commit-inexistente", "no se pudo obtener el commit"),
        ("ruta-inexistente", "no está en el commit"),
        ("repo-inexistente", "no se pudo obtener el commit"),
    ],
)
def test_sin_poder_obtener_su_commit(
    servidor: Path, tmp_path: Path, caso: str, mensaje: str
) -> None:
    repo = _repo(servidor)
    commit = _commit(repo, DISENO)
    plugin = {
        "commit-inexistente": _plugin(commit="0" * 39 + "1"),
        "ruta-inexistente": _plugin(commit=commit, path="plugins/nada"),
        "repo-inexistente": _plugin(commit=commit, repo="dueno/nada"),
    }[caso]
    trabajo = tmp_path / "t"
    trabajo.mkdir()
    with pytest.raises(Unobtainable, match=mensaje):
        tp.fetch(plugin, trabajo)


def test_un_commit_fuera_de_la_rama_por_defecto_no_se_admite(
    servidor: Path, tmp_path: Path
) -> None:
    """Como un commit de un fork, que GitHub sirve por SHA desde el repo padre."""
    repo = _repo(servidor)
    _commit(repo, DISENO)
    _git(repo, "switch", "-q", "-c", "fork")
    del_fork = _commit(repo, {"plugins/diseno/x.md": b"del fork"})
    _git(repo, "switch", "-q", "main")
    trabajo = tmp_path / "t"
    trabajo.mkdir()
    with pytest.raises(Unobtainable, match="no está en la rama por defecto"):
        tp.fetch(_plugin(commit=del_fork), trabajo)


def test_un_commit_antiguo_de_la_rama_por_defecto_si(
    servidor: Path, tmp_path: Path
) -> None:
    repo = _repo(servidor)
    antiguo = _commit(repo, DISENO)
    _commit(repo, {"plugins/diseno/x.md": b"despues"})
    trabajo = tmp_path / "t"
    trabajo.mkdir()
    assert "x.md" not in tp.fetch(_plugin(commit=antiguo), trabajo)


@pytest.mark.parametrize(
    ("modo", "que"), [("120000", "un enlace simbólico"), ("160000", "un submódulo")]
)
def test_enlaces_y_submodulos_no_se_admiten(
    servidor: Path, tmp_path: Path, modo: str, que: str
) -> None:
    repo = _repo(servidor)
    _commit(repo, DISENO)
    objeto = _git(repo, "hash-object", "-w", "--stdin", entrada=b"/etc/passwd")
    if modo == "160000":
        objeto = _git(repo, "rev-parse", "HEAD")
    _git(
        repo,
        "update-index",
        "--add",
        "--cacheinfo",
        f"{modo},{objeto},plugins/diseno/raro",
    )
    _git(repo, "commit", "-q", "-m", "raro")
    commit = _git(repo, "rev-parse", "HEAD")
    trabajo = tmp_path / "t"
    trabajo.mkdir()
    with pytest.raises(Unobtainable, match=f"«raro» es {que}"):
        tp.fetch(_plugin(commit=commit), trabajo)


def test_el_tope_de_ficheros(
    servidor: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(servidor)
    commit = _commit(repo, DISENO)
    monkeypatch.setattr(tp, "FILES_MAX", 1)
    trabajo = tmp_path / "t"
    trabajo.mkdir()
    with pytest.raises(Unobtainable, match="el máximo es 1"):
        tp.fetch(_plugin(commit=commit), trabajo)


def test_el_tope_de_bytes(
    servidor: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(servidor)
    commit = _commit(repo, DISENO)
    monkeypatch.setattr(tp, "BYTES_MAX", 10)
    trabajo = tmp_path / "t"
    trabajo.mkdir()
    with pytest.raises(Unobtainable, match="el máximo es 10"):
        tp.fetch(_plugin(commit=commit), trabajo)


# ── Las barreras de git, con un git falso ──────────────────────────────────

GIT_FALSO = """#!{python}
import json, os, sys
registro = {registro!r}
with open(registro, "a") as f:
    f.write(json.dumps({{"args": sys.argv[1:], "env": dict(os.environ)}}) + "\\n")
args = sys.argv[1:]
orden = next(a for a in args[args.index("-C") + 2:] if not a.startswith("-"))
respuestas = {respuestas!r}
salida, codigo = respuestas.get(orden, ("", 0))
sys.stdout.write(salida)
sys.exit(codigo)
"""


def _git_falso(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, respuestas: dict[str, object]
) -> Path:
    carpeta = tmp_path / "bin"
    carpeta.mkdir()
    registro = tmp_path / "registro.jsonl"
    falso = carpeta / "git"
    falso.write_text(
        GIT_FALSO.format(
            python=sys.executable, registro=str(registro), respuestas=respuestas
        )
    )
    falso.chmod(falso.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(carpeta))
    monkeypatch.setenv("GH_TOKEN", "secreto")
    monkeypatch.setenv("GIT_ASKPASS", "/usr/bin/askpass-de-vscode")
    return registro


def _ordenes(registro: Path) -> list[dict[str, object]]:
    return [json.loads(linea) for linea in registro.read_text().splitlines()]


def test_cada_orden_de_git_lleva_sus_barreras(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registro = _git_falso(tmp_path, monkeypatch, {"fetch": ("", 128)})
    trabajo = tmp_path / "t"
    trabajo.mkdir()
    with pytest.raises(Unobtainable):
        tp.fetch(_plugin(), trabajo)
    ordenes = _ordenes(registro)
    assert [o["args"][o["args"].index("-C") + 2] for o in ordenes] == [  # type: ignore[union-attr, index]
        "init",
        "remote",
        "fetch",
    ]
    for orden in ordenes:
        args = orden["args"]
        env = orden["env"]
        assert isinstance(args, list) and isinstance(env, dict)
        configuracion = args[: args.index("-C")]
        for valor in (
            "core.hooksPath=/dev/null",
            "credential.helper=",
            "protocol.allow=never",
            "protocol.https.allow=always",
            "core.fsmonitor=false",
        ):
            assert ["-c", valor] in [
                configuracion[i : i + 2] for i in range(len(configuracion))
            ], valor
        assert env["GIT_CONFIG_GLOBAL"] == os.devnull
        assert env["GIT_CONFIG_NOSYSTEM"] == "1"
        assert env["GIT_TERMINAL_PROMPT"] == "0"
        assert env["GIT_ASKPASS"] == ""
        assert env["GIT_LFS_SKIP_SMUDGE"] == "1"
        assert "GH_TOKEN" not in env
        assert env["HOME"] == str(trabajo / "casa")
    remoto = ordenes[1]["args"]
    assert isinstance(remoto, list)
    assert remoto[-1] == "https://github.com/dueno/plugins.git"


def test_fuera_de_los_tests_solo_github_y_https() -> None:
    assert tp.GITHUB_URL == "https://github.com/"
    assert tp.PROTOCOL == "https"


def test_si_git_trae_otro_commit_no_se_usa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _git_falso(tmp_path, monkeypatch, {"rev-parse": (OTRO + "\n", 0)})
    trabajo = tmp_path / "t"
    trabajo.mkdir()
    with pytest.raises(Unobtainable, match=f"git trajo {OTRO}"):
        tp.fetch(_plugin(), trabajo)


# ── Copias, marketplace y los tres usos ────────────────────────────────────


def _obtener(
    estados: dict[str, tuple[dict[str, File], Contents] | Unobtainable],
):
    vistos: list[str] = []

    def obtener(plugin: Plugin) -> tuple[dict[str, File], Contents] | Unobtainable:
        vistos.append(plugin.name)
        return estados[plugin.name]

    return obtener, vistos


def _entrada(nombre: str, modos: list[str], **mas: str) -> dict[str, object]:
    return {
        "nombre": nombre,
        "repo": "dueno/plugins",
        "commit": COMMIT,
        "ruta": f"plugins/{nombre}",
        "modos": modos,
        **mas,
    }


def _manif(nombre: str) -> dict[str, File]:
    return {tp.PLUGIN_MANIFEST: File(json.dumps({"name": nombre}).encode())}


def test_la_sesion_automatica_escribe_su_marketplace(tmp_path: Path) -> None:
    config = {
        "plugins_terceros": [
            _entrada("diseno", ["automatico"]),
            _entrada("solo-manual", ["manual"]),
        ]
    }
    obtener, vistos = _obtener({"diseno": (_manif("diseno"), Contents((), (), ()))})
    destino = tmp_path / "terceros"
    hecho = tp.prepare_session(config, destino, obtener)
    assert [p.name for p in hecho.loaded] == ["diseno"]
    assert [p.name for p in hecho.skipped] == ["solo-manual"]
    assert vistos == ["diseno"], "un plugin de otro modo ni se descarga"
    mercado = json.loads((destino / ".claude-plugin" / "marketplace.json").read_text())
    assert mercado == {
        "name": "menairos-terceros",
        "owner": {"name": "Menairos"},
        "plugins": [{"name": "diseno", "source": "./diseno"}],
    }
    assert tp.read_copy(tp.plugins(config)[0], destino / "diseno") is not None


def test_con_un_bloqueado_la_sesion_no_arranca_y_no_se_escribe_nada(
    tmp_path: Path,
) -> None:
    config = {
        "plugins_terceros": [
            _entrada("diseno", ["automatico"]),
            _entrada("guardia", ["automatico"]),
        ]
    }
    obtener, _ = _obtener(
        {
            "diseno": (_manif("diseno"), Contents((), (), ())),
            "guardia": (_manif("guardia"), Contents((tp.HOOKS,), (), ())),
        }
    )
    destino = tmp_path / "terceros"
    hecho = tp.prepare_session(config, destino, obtener)
    assert hecho.loaded == ()
    assert [(p.name, r) for p, r in hecho.blocked] == [
        ("guardia", "trae hooks y no tiene codigo_revisado")
    ]
    assert not destino.exists()


def test_sin_plugins_no_se_escribe_nada(tmp_path: Path) -> None:
    hecho = tp.prepare_session({"plugins_terceros": []}, tmp_path / "t")
    assert hecho == tp.SessionPlugins((), (), ())
    assert not (tmp_path / "t").exists()


def test_una_copia_cambiada_no_vale(tmp_path: Path) -> None:
    plugin = _plugin()
    ficheros = _ficheros(**{"skills/d/SKILL.md": b"# D\n"})
    carpeta = tmp_path / "copia"
    tp.write_plugin(plugin, ficheros, carpeta)
    assert tp.read_copy(plugin, carpeta) == ficheros
    assert tp.read_copy(_plugin(commit=OTRO), carpeta) is None
    (carpeta / "skills" / "d" / "SKILL.md").write_bytes(b"# Cambiada\n")
    assert tp.read_copy(plugin, carpeta) is None


@pytest.mark.parametrize("cambio", ["borrado", "de-mas", "enlace"])
def test_una_copia_a_medias_o_con_algo_de_mas_no_vale(
    tmp_path: Path, cambio: str
) -> None:
    plugin = _plugin()
    carpeta = tmp_path / "copia"
    tp.write_plugin(plugin, _ficheros(**{"a.md": b"a"}), carpeta)
    if cambio == "borrado":
        (carpeta / "a.md").unlink()
    elif cambio == "de-mas":
        (carpeta / "b.md").write_bytes(b"b")
    else:
        (carpeta / "c.md").symlink_to(carpeta / "a.md")
    assert tp.read_copy(plugin, carpeta) is None


def test_en_local_se_copian_los_admitidos_y_se_reutilizan(tmp_path: Path) -> None:
    config = {
        "plugins_terceros": [
            _entrada("diseno", ["manual", "automatico"]),
            _entrada("guardia", ["didactico"]),
            _entrada("solo-auto", ["automatico"]),
        ]
    }
    estados: dict[str, tuple[dict[str, File], Contents] | Unobtainable] = {
        "diseno": (_manif("diseno"), Contents((), (), ())),
        "guardia": (_manif("guardia"), Contents((tp.MCP,), (), ())),
        "solo-auto": (_manif("solo-auto"), Contents((tp.HOOKS,), (), ())),
    }
    obtener, vistos = _obtener(estados)
    raiz = tmp_path / "cache"
    hechos = tp.prepare_local(config, raiz, True, obtener)
    assert [
        (h.plugin.name, {m: d.outcome for m, d in h.decisions.items()}, h.written)
        for h in hechos
    ] == [
        ("diseno", {"manual": LOAD, "automatico": LOAD}, True),
        ("guardia", {"didactico": BLOCK}, False),
        ("solo-auto", {"automatico": BLOCK}, False),
    ]
    assert vistos == ["diseno", "guardia", "solo-auto"]
    plugins = tp.plugins(config)
    assert tp.cache_folder(plugins[0], raiz).is_dir()
    assert not tp.cache_folder(plugins[1], raiz).exists()
    assert not tp.cache_folder(plugins[2], raiz).exists(), "solo automatico: sin copia"
    # Otra vez: la copia buena no se vuelve a descargar.
    obtener, vistos = _obtener(estados)
    hechos = tp.prepare_local(config, raiz, True, obtener)
    assert vistos == ["guardia", "solo-auto"]
    assert not hechos[0].written


def test_con_comprobar_no_se_escribe_nada(tmp_path: Path) -> None:
    config = {"plugins_terceros": [_entrada("diseno", ["manual"])]}
    obtener, vistos = _obtener({"diseno": (_manif("diseno"), Contents((), (), ()))})
    raiz = tmp_path / "cache"
    [hecho] = tp.prepare_local(config, raiz, False, obtener)
    assert hecho.decisions["manual"].outcome == LOAD and not hecho.written
    assert vistos == ["diseno"]
    assert not raiz.exists()


def test_una_copia_vieja_se_sustituye(tmp_path: Path) -> None:
    config = {"plugins_terceros": [_entrada("diseno", ["manual"])]}
    raiz = tmp_path / "cache"
    carpeta = tp.cache_folder(tp.plugins(config)[0], raiz)
    carpeta.mkdir(parents=True)
    (carpeta / "a-medias.md").write_text("x")
    obtener, _ = _obtener({"diseno": (_manif("diseno"), Contents((), (), ()))})
    [hecho] = tp.prepare_local(config, raiz, True, obtener)
    assert hecho.written
    assert tp.read_copy(tp.plugins(config)[0], carpeta) == _manif("diseno")
    assert [p.name for p in raiz.iterdir()] == [carpeta.name], "sin restos"


def test_la_orden_de_cada_modo_solo_lleva_lo_suyo(tmp_path: Path) -> None:
    config = {
        "plugins_terceros": [
            _entrada("diseno", ["manual", "didactico"]),
            _entrada("probar", ["manual"]),
            _entrada("guardia", ["didactico"], codigo_revisado=OTRO),
            _entrada("sin-copia", ["didactico"]),
        ]
    }
    raiz = tmp_path / "cache"
    plugins = tp.plugins(config)
    tp.write_plugin(plugins[0], _manif("diseno"), tp.cache_folder(plugins[0], raiz))
    tp.write_plugin(plugins[1], _manif("probar"), tp.cache_folder(plugins[1], raiz))
    guardia = {**_manif("guardia"), ".mcp.json": File(b"{}")}
    tp.write_plugin(plugins[2], guardia, tp.cache_folder(plugins[2], raiz))
    manual, avisos_manual = tp.local_dirs(config, "manual", raiz)
    assert manual == [tp.cache_folder(p, raiz) for p in plugins[:2]]
    assert avisos_manual == []
    didactico, avisos = tp.local_dirs(config, "didactico", raiz)
    assert didactico == [tp.cache_folder(plugins[0], raiz)]
    assert avisos[0].startswith("guardia no se habilita: trae servidores MCP")
    assert (
        avisos[1].startswith("sin-copia (dueno/plugins@")
        and "sin preparar" in avisos[1]
    )
    assert tp.local_dirs(config, "automatico", raiz) == ([], [])


def test_la_marca_va_dentro_de_la_copia(tmp_path: Path) -> None:
    carpeta = tmp_path / "c"
    tp.write_plugin(_plugin(), _ficheros(), carpeta)
    marca = json.loads((carpeta / tp.MARK).read_text())
    assert marca["commit"] == COMMIT and marca["ruta"] == "plugins/diseno"
    assert marca["ficheros"] == {tp.PLUGIN_MANIFEST: tp.blob_hash(MANIFIESTO)}
    # Lo que da «printf 'hola\n' | git hash-object --stdin».
    assert tp.blob_hash(b"hola\n") == "5c1b14949828006ed75a3e8858957f86a2f7e2eb"


# ── La configuración que vale en local: la de origin/main ──────────────────

TOML = """[menairos]
version = "3.2.0"

[proyecto]
nombre = "p"
repo = "dueno/p"

[stack]
plantillas = ["base"]
"""
PLUGIN_TOML = """
[[plugins_terceros]]
nombre = "diseno"
repo = "dueno/plugins"
commit = "{commit}"
ruta = "plugins/diseno"
modos = ["manual"]
"""


def _proyecto(tmp_path: Path, main: str | None) -> Path:
    raiz = tmp_path / "proyecto"
    raiz.mkdir()
    _git(raiz, "init", "-q", "-b", "main")
    if main is not None:
        (raiz / "menairos.toml").write_text(main)
        _git(raiz, "add", "menairos.toml")
        _git(raiz, "commit", "-q", "-m", "main")
        _git(raiz, "update-ref", "refs/remotes/origin/main", "HEAD")
    return raiz


def test_en_local_vale_el_de_origin_main(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, TOML + PLUGIN_TOML.format(commit=COMMIT))
    disco = tp.apply_defaults(
        "menairos",
        tp.tomllib.loads(TOML + PLUGIN_TOML.format(commit=COMMIT)),
    )
    config, avisos = tp.main_config(tp.read_main(tp.git_in(raiz)), disco)
    assert avisos == []
    assert config["plugins_terceros"][0]["commit"] == COMMIT
    rama = tp.apply_defaults(
        "menairos",
        tp.tomllib.loads(
            TOML
            + PLUGIN_TOML.format(commit=COMMIT)[:-1]
            + '\ncodigo_revisado = "'
            + COMMIT
            + '"\n'
        ),
    )
    config, avisos = tp.main_config(tp.read_main(tp.git_in(raiz)), rama)
    assert "codigo_revisado" not in config["plugins_terceros"][0]
    assert avisos == [
        "plugins_terceros del disco no es el de origin/main: vale el de main"
    ]


def test_sin_origin_main_vale_el_del_disco_con_aviso(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, None)
    disco = {"plugins_terceros": [_entrada("diseno", ["manual"])]}
    config, avisos = tp.main_config(tp.read_main(tp.git_in(raiz)), disco)
    assert config is disco
    assert avisos and "no hay origin/main" in avisos[0]


def test_un_main_que_no_vale_no_habilita_nada(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, TOML + PLUGIN_TOML.format(commit="main"))
    config, avisos = tp.main_config(
        tp.read_main(tp.git_in(raiz)), {"plugins_terceros": []}
    )
    assert config == {"plugins_terceros": []}
    assert "no es válido" in avisos[0]


# ── menairos sesion terceros y sesion ajustes ─────────────────────────────


def _proyecto_con(tmp_path: Path, plugins: str) -> Path:
    raiz = tmp_path / "proyecto"
    raiz.mkdir()
    (raiz / "menairos.toml").write_text(TOML + plugins, encoding="utf-8")
    return raiz


def _plugin_toml(commit: str, modos: str = '["automatico"]', **mas: str) -> str:
    extra = "".join(f'{clave} = "{valor}"\n' for clave, valor in mas.items())
    return (
        PLUGIN_TOML.format(commit=commit).replace(
            'modos = ["manual"]', f"modos = {modos}"
        )
        + extra
    )


def _sesion_terceros(raiz: Path, salida: Path, *extra: str) -> int:
    from menairos import cli

    return cli.main(
        ["sesion", "terceros", "--raiz", str(raiz), "--salida", str(salida), *extra]
    )


def test_sesion_terceros_escribe_el_marketplace(
    servidor: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    commit = _commit(_repo(servidor), DISENO)
    raiz = _proyecto_con(tmp_path, _plugin_toml(commit))
    salida = tmp_path / "terceros"
    assert _sesion_terceros(raiz, salida, "--json") == 0
    informe = json.loads(capsys.readouterr().out)
    assert informe == {
        "cargan": [
            {
                "nombre": "diseno",
                "repo": "dueno/plugins",
                "commit": commit,
                "ruta": "plugins/diseno",
            }
        ],
        "bloqueados": [],
        "omitidos": [],
    }
    assert (salida / "diseno" / "skills" / "diseno" / "SKILL.md").is_file()
    assert (salida / ".claude-plugin" / "marketplace.json").is_file()


def test_sesion_terceros_con_uno_bloqueado_sale_con_1_y_lo_anota(
    servidor: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _commit(_repo(servidor), DISENO)
    raiz = _proyecto_con(tmp_path, _plugin_toml("0" * 39 + "1"))
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    salida = tmp_path / "terceros"
    assert _sesion_terceros(raiz, salida) == 1
    hecho = capsys.readouterr()
    assert "Bloqueado diseno: sin poder obtener su commit" in hecho.out
    assert "::error title=Menairos::el plugin de terceros «diseno» no carga" in (
        hecho.err
    )
    assert not salida.exists()


def test_sesion_terceros_con_revisar_no_trae_ninguno(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = _proyecto_con(tmp_path, _plugin_toml("0" * 39 + "1"))
    monkeypatch.setenv("PATH", str(tmp_path / "sin-git"))
    assert _sesion_terceros(raiz, tmp_path / "t", "--papel", "revisar") == 0
    assert capsys.readouterr().out == "Sin plugins de terceros.\n"


def test_sesion_terceros_solo_escribe_fuera_y_en_una_carpeta_nueva(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto_con(tmp_path, "")
    assert _sesion_terceros(raiz, raiz / "terceros") == 2
    assert "dentro del proyecto" in capsys.readouterr().err
    (tmp_path / "ya").mkdir()
    assert _sesion_terceros(raiz, tmp_path / "ya") == 2
    assert "ya existe" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("modos", "papel", "regla"),
    [
        ('["automatico"]', "implementar", True),
        ('["automatico"]', "corregir", True),
        ('["automatico"]', "revisar", False),
        ('["manual", "didactico"]', "implementar", False),
    ],
)
def test_los_ajustes_solo_leen_los_plugins_si_los_hay(
    tmp_path: Path, modos: str, papel: str, regla: bool
) -> None:
    from menairos import cli, session_settings

    raiz = _proyecto_con(tmp_path, _plugin_toml(COMMIT, modos))
    toml = raiz / "menairos.toml"
    texto = toml.read_text().replace('["base"]', '["base", "python-uv"]')
    toml.write_text(texto)
    salida = tmp_path / "ajustes.json"
    orden = ["sesion", "ajustes", "--raiz", str(raiz), "--salida", str(salida)]
    assert cli.main([*orden, "--papel", papel]) == 0
    permitidas = json.loads(salida.read_text())["permissions"]["allow"]
    assert (session_settings.THIRD_PARTY_READ in permitidas) is regla


def test_con_revisar_la_sesion_no_tiene_plugins() -> None:
    config = {
        "plugins_terceros": [
            _entrada("diseno", ["automatico"]),
            _entrada("solo-manual", ["manual"]),
        ]
    }
    assert [e["nombre"] for e in tp.for_session(config, "implementar")] == ["diseno"]
    assert tp.for_session(config, "revisar") == []


# ── Lo que encontró la revisión ─────────────────────────────────────────────


@pytest.mark.parametrize(
    ("ruta", "datos"),
    [
        pytest.param(
            "skills/x/SKILL.md",
            b'---\n"allowed-tools": Bash(curl *)\n---\n',
            id="clave-entre-comillas",
        ),
        pytest.param(
            "skills/x/SKILL.md", b"---\n{hooks: {Stop: []}}\n---\n", id="mapa-en-linea"
        ),
        pytest.param("agents/a.md", b"---\n? hooks\n: []\n---\n", id="clave-explicita"),
    ],
)
def test_las_claves_del_frontmatter_se_leen_como_yaml(ruta: str, datos: bytes) -> None:
    contenido = tp.inspect(_plugin(), _con(ruta, datos))
    assert contenido.code in ((tp.ALLOWED_TOOLS,), (tp.HOOKS,))


@pytest.mark.parametrize(
    "datos",
    [
        pytest.param(b"---\nname: [sin cerrar\n---\n", id="yaml-roto"),
        pytest.param(b"---\n- una\n- lista\n---\n", id="no-es-un-mapa"),
    ],
)
def test_un_frontmatter_que_no_se_puede_leer_no_se_admite(datos: bytes) -> None:
    contenido = tp.inspect(_plugin(), _con("skills/x/SKILL.md", datos))
    assert contenido.refused == (
        "el frontmatter de «skills/x/SKILL.md» no se puede leer",
    )


def test_el_frontmatter_real_de_frontend_design_se_lee() -> None:
    """El de su SKILL.md en c9308d8f, tal cual (anexo de T-13)."""
    datos = (
        b"---\nname: frontend-design\ndescription: Guidance for distinctive, "
        b"intentional visual design when building new UI or reshaping an existing "
        b"one. Helps with aesthetic direction, typography, and making choices that "
        b"don't read as templated defaults.\nlicense: Complete terms in "
        b"LICENSE.txt\n---\n\n# Frontend Design\n"
    )
    assert tp.inspect(_plugin(), _con("skills/x/SKILL.md", datos)) == Contents(
        (), (), ()
    )


@pytest.mark.parametrize(
    ("ruta", "codigo"),
    [
        ("Hooks/Hooks.json", tp.HOOKS),
        (".MCP.json", tp.MCP),
        (".Lsp.JSON", tp.LSP),
        ("Monitors/monitors.json", tp.MONITORS),
    ],
)
def test_las_rutas_se_comparan_sin_mayusculas(ruta: str, codigo: str) -> None:
    assert tp.inspect(_plugin(), _con(ruta, b"{}")).code == (codigo,)


def test_settings_json_en_mayusculas_tampoco_se_admite() -> None:
    assert tp.inspect(_plugin(), _con("Settings.JSON", b"{}")).refused


def _arbol_con(repo: Path, nombre: str) -> str:
    """Un commit cuya carpeta del plugin tiene una entrada ``nombre``."""
    blob = _git(repo, "hash-object", "-w", "--stdin", entrada=b"x")
    dentro = _git(repo, "mktree", entrada=f"100644 blob {blob}\tx\n".encode())
    manifiesto = _git(repo, "hash-object", "-w", "--stdin", entrada=MANIFIESTO)
    meta = _git(
        repo, "mktree", entrada=f"100644 blob {manifiesto}\tplugin.json\n".encode()
    )
    diseno = _git(
        repo,
        "mktree",
        entrada=(
            f"040000 tree {meta}\t.claude-plugin\n040000 tree {dentro}\t{nombre}\n"
        ).encode(),
    )
    plugins = _git(repo, "mktree", entrada=f"040000 tree {diseno}\tdiseno\n".encode())
    raiz = _git(repo, "mktree", entrada=f"040000 tree {plugins}\tplugins\n".encode())
    commit = _git(repo, "commit-tree", raiz, "-m", "raro")
    _git(repo, "update-ref", "refs/heads/main", commit)
    return commit


@pytest.mark.parametrize("nombre", ["..", ".git", ".GIT"])
@pytest.mark.parametrize("con_fsck", [True, False])
def test_una_ruta_que_sale_de_la_carpeta_no_se_admite(
    servidor: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    nombre: str,
    con_fsck: bool,
) -> None:
    """Las dos barreras, cada una sola: el fsck de git y la comprobación propia."""
    commit = _arbol_con(_repo(servidor), nombre)
    if not con_fsck:
        sin = [v for v in tp.git_config() if v != "transfer.fsckObjects=true"]
        monkeypatch.setattr(tp, "git_config", lambda: (*sin[:-1],))
    trabajo = tmp_path / "t"
    trabajo.mkdir()
    with pytest.raises(Unobtainable) as error:
        tp.fetch(_plugin(commit=commit), trabajo)
    if not con_fsck:
        assert "no es una ruta admitida" in str(error.value)
    assert not (tmp_path / "x").exists()


def test_git_comprueba_lo_que_trae() -> None:
    assert "transfer.fsckObjects=true" in tp.git_config()


def test_un_nombre_que_no_es_utf8_no_se_admite(servidor: Path, tmp_path: Path) -> None:
    repo = _repo(servidor)
    _commit(repo, DISENO)
    (repo / "plugins" / "diseno").joinpath(os.fsdecode(b"\xff.md")).write_bytes(b"x")
    commit = _commit(repo, {})
    trabajo = tmp_path / "t"
    trabajo.mkdir()
    with pytest.raises(Unobtainable, match="no es UTF-8"):
        tp.fetch(_plugin(commit=commit), trabajo)


def test_con_origin_main_sin_menairos_toml_no_vale_el_disco(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, None)
    (raiz / "otro.txt").write_text("x")
    _git(raiz, "add", "otro.txt")
    _git(raiz, "commit", "-q", "-m", "main sin menairos.toml")
    _git(raiz, "update-ref", "refs/remotes/origin/main", "HEAD")
    disco = {
        "plugins_terceros": [_entrada("diseno", ["manual"], codigo_revisado=COMMIT)]
    }
    config, avisos = tp.main_config(tp.read_main(tp.git_in(raiz)), disco)
    assert config == {"plugins_terceros": []}
    assert avisos == [
        "origin/main no tiene un menairos.toml que se pueda leer: no se habilita "
        "ningún plugin de terceros"
    ]


def test_una_copia_ilegible_no_vale_y_no_rompe(tmp_path: Path) -> None:
    plugin = _plugin()
    carpeta = tmp_path / "copia"
    tp.write_plugin(plugin, _ficheros(**{"a.md": b"a"}), carpeta)
    (carpeta / "a.md").chmod(0)
    try:
        if os.access(carpeta / "a.md", os.R_OK):
            pytest.skip("root lee cualquier fichero")
        assert tp.read_copy(plugin, carpeta) is None
    finally:
        (carpeta / "a.md").chmod(0o644)
