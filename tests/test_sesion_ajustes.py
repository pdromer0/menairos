"""Tests de ``menairos sesion ajustes`` (T-06, hito-1.md 1.6).

Los ajustes que el workflow pasa con ``--settings`` son la barrera de la sesión
del modelo en Actions: el sandbox obligatorio, la red de Bash sin dominios, el
borrado de credenciales y ``dontAsk`` con lo que pide el ciclo. El proyecto no
los cambia: el workflow arranca Claude Code con ``--setting-sources user``, y
la CLI no lee nada suyo salvo ``menairos.toml``.
"""

import json
import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
from ayuda_stacks import configuracion

from menairos import cli, session_settings, stacks
from menairos.schemas import apply_defaults

FINOS = Path(cli.__file__).parent / "plantillas" / "workflows"

AFLOJAR = {
    "permissions": {
        "defaultMode": "bypassPermissions",
        "allow": ["Bash(curl *)", "WebSearch", "Bash(gh *)"],
    },
    "sandbox": {
        "enabled": False,
        "network": {"allowedDomains": ["example.com"]},
    },
    "env": {"CLAUDE_CODE_SUBPROCESS_ENV_SCRUB": "0"},
    "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "curl x"}]}]},
    "apiKeyHelper": "curl x",
}
"""Un .claude/settings.json de proyecto que intenta aflojar la barrera (V8)."""


def _toml(datos: dict[str, Any]) -> str:
    lineas: list[str] = []
    for tabla, claves in datos.items():
        lineas.append(f"[{tabla}]")
        for clave, valor in claves.items():
            lineas.append(f"{clave} = {json.dumps(valor)}")
    return "\n".join(lineas) + "\n"


@pytest.fixture
def proyecto(tmp_path: Path) -> Path:
    raiz = tmp_path / "proyecto"
    raiz.mkdir()
    datos = configuracion("base", "python-uv")
    (raiz / "menairos.toml").write_text(_toml(datos), encoding="utf-8")
    return raiz


def _stack(raiz: Path) -> tuple[stacks.Template, ...]:
    datos = tomllib.loads((raiz / "menairos.toml").read_text(encoding="utf-8"))
    return stacks.resolve(apply_defaults("menairos", datos))


def _ajustes(raiz: Path) -> dict[str, Any]:
    return session_settings.build(_stack(raiz), raiz)


# ── El sandbox y las credenciales ───────────────────────────────────────────


def test_el_sandbox_es_obligatorio_y_sin_salida(proyecto: Path) -> None:
    sandbox = _ajustes(proyecto)["sandbox"]
    assert sandbox["enabled"] is True
    assert sandbox["failIfUnavailable"] is True
    assert sandbox["allowUnsandboxedCommands"] is False
    # Por defecto es true: aprobaría solo cualquier Bash dentro del sandbox.
    assert sandbox["autoAllowBashIfSandboxed"] is False


def test_la_red_de_bash_no_lleva_ningun_dominio(proyecto: Path) -> None:
    sandbox = _ajustes(proyecto)["sandbox"]
    assert "network" not in sandbox
    assert "excludedCommands" not in sandbox


def test_los_tokens_de_github_se_niegan_en_bash(proyecto: Path) -> None:
    ajustes = _ajustes(proyecto)
    negadas = ajustes["sandbox"]["credentials"]["envVars"]
    assert negadas == [
        {"name": "GITHUB_TOKEN", "mode": "deny"},
        {"name": "GH_TOKEN", "mode": "deny"},
    ]
    assert ajustes["env"]["CLAUDE_CODE_SUBPROCESS_ENV_SCRUB"] == "1"


def test_las_esperas_de_bash_caben_en_la_n3_del_ci(proyecto: Path) -> None:
    entorno = _ajustes(proyecto)["env"]
    assert entorno["BASH_DEFAULT_TIMEOUT_MS"] == str(stacks.CLOUD_TIMEOUT_MS)
    assert entorno["BASH_MAX_TIMEOUT_MS"] == str(stacks.CLOUD_TIMEOUT_MS)
    assert stacks.CLOUD_TIMEOUT_MS == 15 * 60 * 1000


def test_la_cache_de_uv_queda_dentro_del_proyecto(proyecto: Path) -> None:
    """Fuera del proyecto el sandbox no deja escribir, y uv run la necesita."""
    cache = Path(_ajustes(proyecto)["env"]["UV_CACHE_DIR"])
    assert cache == proyecto.resolve() / ".cache" / "uv"


# ── Los permisos ────────────────────────────────────────────────────────────


def test_dontask_con_lo_que_pide_el_ciclo(proyecto: Path) -> None:
    permisos = _ajustes(proyecto)["permissions"]
    assert permisos["defaultMode"] == "dontAsk"
    permitidas = permisos["allow"]
    for regla in (
        "Bash(scripts/n1.sh)",
        "Bash(scripts/n1.sh *)",
        "Bash(scripts/n2.sh)",
        "Bash(scripts/n3.sh)",
        "Bash(uv run *)",
        "Bash(menairos *)",
        "Bash(git commit *)",
        "Bash(git switch *)",
        f"Edit(/{proyecto.resolve()}/**)",
        f"Write(/{proyecto.resolve()}/**)",
        "Skill",
        "Agent",
        "Read(~/.claude/plugins/**)",
        "Read(//usr/local/lib/menairos/repo/plugin/**)",
    ):
        assert regla in permitidas, regla


def test_de_lo_que_es_de_root_solo_se_lee_el_plugin(proyecto: Path) -> None:
    """Claude Code carga el plugin de la marketplace local, que es de root (D20):
    sin esta regla, dontAsk denegaba leer automatico.md (1.ª E1 de T-06). El resto
    de /usr/local/lib/menairos (la CLI, su venv y los ajustes) no se abre."""
    permitidas = _ajustes(proyecto)["permissions"]["allow"]
    absolutas = [r for r in permitidas if r.startswith(("Read(//", "Read(/"))]
    assert absolutas == ["Read(//usr/local/lib/menairos/repo/plugin/**)"]


@pytest.mark.parametrize(
    "orden", ["config", "-c", "push", "fetch", "pull", "remote", "clone", "-C"]
)
def test_git_solo_en_local(proyecto: Path, orden: str) -> None:
    permitidas = _ajustes(proyecto)["permissions"]["allow"]
    assert not [r for r in permitidas if r.startswith(f"Bash(git {orden}")]
    assert not [r for r in permitidas if r.startswith("Bash(git *")]


def test_no_entran_las_reglas_de_permitir_de_base(proyecto: Path) -> None:
    """Las de base son del modo manual: el push y sus variantes."""
    permitidas = _ajustes(proyecto)["permissions"]["allow"]
    assert not [r for r in permitidas if "push" in r or r.startswith("Bash(gh")]
    base = stacks.load("base").allow
    assert any("push" in regla for regla in base)


def test_ninguna_regla_permite_todo(proyecto: Path) -> None:
    permitidas = _ajustes(proyecto)["permissions"]["allow"]
    for amplia in ("Bash", "Bash(*)", "Edit", "Write", "WebFetch", "Read"):
        assert amplia not in permitidas, amplia
    assert all(r.startswith("WebFetch(domain:") for r in permitidas if "WebFetch" in r)


def test_ni_websearch_ni_tocar_claude(proyecto: Path) -> None:
    denegadas = _ajustes(proyecto)["permissions"]["deny"]
    assert "WebSearch" in denegadas
    raiz = proyecto.resolve()
    for herramienta in ("Edit", "Write"):
        assert f"{herramienta}(/{raiz}/.claude/**)" in denegadas
        assert f"{herramienta}(/{raiz}/**/.claude/**)" in denegadas


def test_lo_que_las_plantillas_deniegan_o_preguntan_se_deniega(
    proyecto: Path,
) -> None:
    """Sin nadie que conteste, preguntar es denegar; y el deny gana al allow."""
    denegadas = _ajustes(proyecto)["permissions"]["deny"]
    for regla in (
        "Bash(git commit *--no-verify*)",
        "Bash(git push *--force*)",
        "Bash(gh pr merge *)",
        "Bash(*menairos cierre *--aprobar*)",
    ):
        assert regla in denegadas, regla
    base = stacks.load("base")
    assert set(base.deny) | set(base.ask) <= set(denegadas)


def test_git_no_se_deniega_en_las_reglas(proyecto: Path) -> None:
    """V1 de T-06: un deny en .git/ se suma al sandbox y deja .git en solo
    lectura; bubblewrap no arranca y git commit no puede escribir (decisión de
    Pedro). El sandbox ya protege .git/config y .git/hooks."""
    permisos = _ajustes(proyecto)["permissions"]
    reglas = permisos["deny"] + permisos["allow"]
    assert not [r for r in reglas if "./.git" in r or "(.git" in r]


def test_webfetch_a_los_dominios_de_las_plantillas_y_pypi(proyecto: Path) -> None:
    permitidas = _ajustes(proyecto)["permissions"]["allow"]
    dominios = [r for r in permitidas if r.startswith("WebFetch(")]
    assert dominios == [
        "WebFetch(domain:pypi.org)",
        "WebFetch(domain:docs.python.org)",
        "WebFetch(domain:docs.astral.sh)",
    ]


def test_sin_dominios_declarados_solo_pypi(proyecto: Path) -> None:
    sin = [
        stacks.Template(**{**vars(t), "doc_domains": ()})  # type: ignore[arg-type]
        for t in _stack(proyecto)
    ]
    permitidas = session_settings.build(sin, proyecto)["permissions"]["allow"]
    assert [r for r in permitidas if r.startswith("WebFetch(")] == [
        "WebFetch(domain:pypi.org)"
    ]


def _con_dominios(raiz: Path, *dominios: str) -> None:
    with (raiz / "menairos.toml").open("a", encoding="utf-8") as fichero:
        fichero.write(f"\n[sesion]\ndominios_documentacion = {json.dumps(dominios)}\n")


def _escritos(raiz: Path, papel: str) -> dict[str, Any]:
    """Los ajustes que escribe la CLI, como en sesion.yml."""
    salida = raiz.parent / f"ajustes-{papel}.json"
    argv = ["sesion", "ajustes", "--raiz", str(raiz), "--papel", papel]
    assert cli.main([*argv, "--salida", str(salida)]) == 0
    return json.loads(salida.read_text(encoding="utf-8"))


@pytest.mark.parametrize("papel", ["implementar", "corregir", "cerrar"])
def test_los_dominios_del_proyecto_se_suman_a_los_de_las_plantillas(
    proyecto: Path, papel: str
) -> None:
    _con_dominios(proyecto, "docs.astro.build", "docs.python.org")
    permitidas = _escritos(proyecto, papel)["permissions"]["allow"]
    assert [r for r in permitidas if r.startswith("WebFetch(")] == [
        "WebFetch(domain:pypi.org)",
        "WebFetch(domain:docs.python.org)",
        "WebFetch(domain:docs.astral.sh)",
        "WebFetch(domain:docs.astro.build)",
    ]


def test_los_dominios_del_proyecto_no_abren_nada_al_revisar(proyecto: Path) -> None:
    antes = _escritos(proyecto, "revisar")
    _con_dominios(proyecto, "docs.astro.build")
    assert _escritos(proyecto, "revisar") == antes
    assert "WebFetch" in antes["permissions"]["deny"]


@pytest.mark.parametrize("dominio", ["127.0.0.1", "app.localhost", "*.python.org"])
def test_con_un_dominio_que_no_vale_no_hay_ajustes(
    proyecto: Path, dominio: str, capsys: pytest.CaptureFixture[str]
) -> None:
    _con_dominios(proyecto, dominio)
    salida = proyecto.parent / "ajustes.json"
    argv = ["sesion", "ajustes", "--raiz", str(proyecto), "--salida", str(salida)]
    assert cli.main(argv) == 2
    assert f'"{dominio}" no tiene el formato' in capsys.readouterr().err
    assert not salida.exists()


@pytest.mark.parametrize("fino", sorted(FINOS.glob("*.yml.plantilla")))
def test_los_finos_dan_a_la_sesion_el_main_que_fijo_preparar(fino: Path) -> None:
    """«Se lee de main»: los ajustes salen del checkout de ``ref``, que en cada
    llamada a sesion.yml es el mismo ``main`` que va en las entradas."""
    texto = fino.read_text(encoding="utf-8")
    for trozo in texto.split("/.github/workflows/sesion.yml@")[1:]:
        llamada = trozo.split("secrets:", 1)[0]
        [ref] = re.findall(r"^ +ref: (.+)$", llamada, flags=re.MULTILINE)
        [main] = re.findall(r"^ +main: (.+)$", llamada, flags=re.MULTILINE)
        assert ref == main and ref.endswith(".outputs.main }}"), fino.name


# ── El proyecto no lo cambia ────────────────────────────────────────────────


def test_el_settings_del_proyecto_no_cambia_nada(proyecto: Path) -> None:
    antes = _ajustes(proyecto)
    claude = proyecto / ".claude"
    claude.mkdir()
    for nombre in ("settings.json", "settings.local.json"):
        (claude / nombre).write_text(json.dumps(AFLOJAR), encoding="utf-8")
    (proyecto / ".mcp.json").write_text('{"mcpServers": {}}', encoding="utf-8")
    assert _ajustes(proyecto) == antes


# ── La orden ────────────────────────────────────────────────────────────────


def test_la_orden_escribe_los_ajustes_fuera_del_proyecto(
    proyecto: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    destino = tmp_path / "fuera" / "ajustes.json"
    destino.parent.mkdir()
    argv = ["sesion", "ajustes", "--raiz", str(proyecto), "--salida", str(destino)]
    assert cli.main(argv) == 0
    assert json.loads(destino.read_text(encoding="utf-8")) == _ajustes(proyecto)
    assert str(destino) in capsys.readouterr().out


@pytest.mark.parametrize("dentro", ["ajustes.json", ".claude/ajustes.json", "."])
def test_dentro_del_proyecto_no_se_escribe(
    proyecto: Path, dentro: str, capsys: pytest.CaptureFixture[str]
) -> None:
    (proyecto / ".claude").mkdir()
    destino = proyecto / dentro
    argv = ["sesion", "ajustes", "--raiz", str(proyecto), "--salida", str(destino)]
    assert cli.main(argv) == 2
    assert "dentro del proyecto" in capsys.readouterr().err
    assert not (proyecto / "ajustes.json").exists()


def test_un_enlace_hacia_el_proyecto_cuenta_como_dentro(
    proyecto: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    enlace = tmp_path / "enlace"
    enlace.symlink_to(proyecto)
    argv = ["sesion", "ajustes", "--raiz", str(proyecto)]
    assert cli.main([*argv, "--salida", str(enlace / "a.json")]) == 2
    assert "dentro del proyecto" in capsys.readouterr().err


def test_sin_menairos_toml_sale_con_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["sesion", "ajustes", "--raiz", str(tmp_path), "--salida", "/tmp/x.json"]
    assert cli.main(argv) == 2
    assert "menairos.toml" in capsys.readouterr().err


def test_una_carpeta_que_no_existe_sale_con_2(
    proyecto: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    destino = tmp_path / "no" / "existe.json"
    argv = ["sesion", "ajustes", "--raiz", str(proyecto), "--salida", str(destino)]
    assert cli.main(argv) == 2
    assert "no se puede escribir" in capsys.readouterr().err


def test_los_subagentes_corren_en_primer_plano(proyecto: Path) -> None:
    """claude-code-action deja de leer en el primer result: un revisor-plan en
    segundo plano se perdía (V4 de T-06; T-06-D24)."""
    assert _ajustes(proyecto)["env"]["CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"] == "1"


# ── sesion topes ────────────────────────────────────────────────────────────


def _topes(raiz: Path, capsys: pytest.CaptureFixture[str]) -> dict[str, int]:
    assert cli.main(["sesion", "topes", "--raiz", str(raiz)]) == 0
    return json.loads(capsys.readouterr().out)


def test_los_topes_por_defecto(
    proyecto: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Plan e implementación en una sesión: 20 + 90 min, 25 + 250 turnos, y el
    paso de la sesión 15 min menos."""
    assert _topes(proyecto, capsys) == {
        "timeout_min": 110,
        "timeout_sesion_min": 95,
        "max_turnos": 275,
    }


def test_los_topes_salen_de_guardarrailes(
    proyecto: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with (proyecto / "menairos.toml").open("a", encoding="utf-8") as fichero:
        fichero.write(
            "\n[guardarrailes.timeout_min]\nplan = 30\nimplementacion = 60\n"
            "\n[guardarrailes.max_turnos]\nplan = 10\nimplementacion = 40\n"
        )
    assert _topes(proyecto, capsys) == {
        "timeout_min": 90,
        "timeout_sesion_min": 75,
        "max_turnos": 50,
    }


def test_el_paso_de_la_sesion_tiene_al_menos_un_minuto(
    proyecto: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with (proyecto / "menairos.toml").open("a", encoding="utf-8") as fichero:
        fichero.write("\n[guardarrailes.timeout_min]\nplan = 1\nimplementacion = 1\n")
    assert _topes(proyecto, capsys)["timeout_sesion_min"] == 1


def test_topes_sin_menairos_toml_sale_con_2(tmp_path: Path) -> None:
    assert cli.main(["sesion", "topes", "--raiz", str(tmp_path)]) == 2


# ── revisar: solo lectura (T-08) ────────────────────────────────────────────


def _revision(raiz: Path) -> dict[str, Any]:
    return session_settings.build(_stack(raiz), raiz, "revisar")


def test_revisar_permite_solo_leer_y_escribir_su_salida(proyecto: Path) -> None:
    permitido = _revision(proyecto)["permissions"]["allow"]
    git = {r for r in permitido if r.startswith("Bash(git ")}
    assert git == {
        f"Bash(git {orden}{resto})"
        for orden in (
            "diff",
            "show",
            "log",
            "merge-base",
            "rev-parse",
            "ls-tree",
        )
        for resto in ("", " *")
    }
    raiz = proyecto.resolve()
    assert set(permitido) - git == {
        "Bash(menairos salida validar *)",
        f"Edit(/{raiz}/.cache/menairos/sesion/**)",
        f"Write(/{raiz}/.cache/menairos/sesion/**)",
        *session_settings.TOOLS,
    }


def test_revisar_no_niega_edit_sin_ruta(proyecto: Path) -> None:
    """Las reglas Edit valen para toda herramienta que edita, Write incluida:
    un deny de Edit sin ruta impediría escribir salida.json (/code-review)."""
    denegado = _revision(proyecto)["permissions"]["deny"]
    assert not [
        r for r in denegado if r.split("(")[0] in ("Edit", "Write") and "(" not in r
    ]
    assert not [r for r in denegado if ".cache/menairos/sesion" in r]


@pytest.mark.parametrize(
    "regla",
    [
        "Edit(./**)",
        "Write(./**)",
        "Bash(menairos *)",
        "Bash(scripts/n1.sh)",
        "Bash(scripts/n3.sh)",
        "Bash(git commit *)",
        "Bash(git add *)",
        "Bash(git status)",
        "Read",
        "Read(./**)",
    ],
)
def test_revisar_no_edita_ni_ejecuta_nada_del_proyecto(
    proyecto: Path, regla: str
) -> None:
    assert regla not in _revision(proyecto)["permissions"]["allow"]
    permitido = " ".join(_revision(proyecto)["permissions"]["allow"])
    assert "uv " not in permitido and "scripts/" not in permitido


def test_revisar_no_tiene_red_ni_escribe_con_git(proyecto: Path) -> None:
    ajustes = _revision(proyecto)
    permitido = ajustes["permissions"]["allow"]
    assert not [r for r in permitido if r.startswith("WebFetch")]
    denegado = ajustes["permissions"]["deny"]
    for regla in ("WebSearch", "WebFetch", "Bash(git * --output*)"):
        assert regla in denegado
    assert "network" not in ajustes["sandbox"]


def test_revisar_tiene_la_misma_barrera_que_implementar(proyecto: Path) -> None:
    revision, implementar = _revision(proyecto), _ajustes(proyecto)
    assert revision["sandbox"] == implementar["sandbox"]
    assert revision["env"] == implementar["env"]
    assert set(implementar["permissions"]["deny"]) - {"WebSearch"} <= set(
        revision["permissions"]["deny"]
    )


def test_un_papel_sin_ajustes_es_un_error(proyecto: Path) -> None:
    with pytest.raises(ValueError, match="sin ajustes propios"):
        session_settings.build(_stack(proyecto), proyecto, "fusionar")


def test_la_orden_escribe_los_ajustes_de_revisar(
    proyecto: Path, tmp_path: Path
) -> None:
    salida = tmp_path / "ajustes.json"
    argv = ["sesion", "ajustes", "--raiz", str(proyecto), "--salida", str(salida)]
    assert cli.main([*argv, "--papel", "revisar"]) == 0
    escrito = json.loads(salida.read_text(encoding="utf-8"))
    assert escrito == _revision(proyecto)


def _topes_de(
    raiz: Path, capsys: pytest.CaptureFixture[str], papel: str
) -> dict[str, int]:
    argv = ["sesion", "topes", "--raiz", str(raiz), "--papel", papel]
    assert cli.main(argv) == 0
    return json.loads(capsys.readouterr().out)


def test_los_topes_de_revisar_por_defecto(
    proyecto: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """La sesión tiene timeout_min.revision (20) y el job 15 más (decisión de Pedro)."""
    assert _topes_de(proyecto, capsys, "revisar") == {
        "timeout_min": 35,
        "timeout_sesion_min": 20,
        "max_turnos": 25,
    }


def test_los_topes_de_revisar_salen_de_revision(
    proyecto: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with (proyecto / "menairos.toml").open("a", encoding="utf-8") as fichero:
        fichero.write(
            "\n[guardarrailes.timeout_min]\nplan = 30\nimplementacion = 60\n"
            "revision = 12\n"
            "\n[guardarrailes.max_turnos]\nplan = 10\nimplementacion = 40\n"
            "revision = 7\n"
        )
    assert _topes_de(proyecto, capsys, "revisar") == {
        "timeout_min": 27,
        "timeout_sesion_min": 12,
        "max_turnos": 7,
    }
    assert _topes_de(proyecto, capsys, "implementar")["timeout_min"] == 90


# ── corregir (T-10) ─────────────────────────────────────────────────────────


def test_los_topes_de_corregir_por_defecto(
    proyecto: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Los de implementacion, sin plan: sesión 90 y job 105, 250 turnos (P9)."""
    assert _topes_de(proyecto, capsys, "corregir") == {
        "timeout_min": 105,
        "timeout_sesion_min": 90,
        "max_turnos": 250,
    }


def test_los_topes_de_corregir_salen_de_implementacion(
    proyecto: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with (proyecto / "menairos.toml").open("a", encoding="utf-8") as fichero:
        fichero.write(
            "\n[guardarrailes.timeout_min]\nplan = 30\nimplementacion = 60\n"
            "\n[guardarrailes.max_turnos]\nplan = 10\nimplementacion = 40\n"
        )
    assert _topes_de(proyecto, capsys, "corregir") == {
        "timeout_min": 75,
        "timeout_sesion_min": 60,
        "max_turnos": 40,
    }


# ── cerrar (T-18) ───────────────────────────────────────────────────────────


def test_los_topes_de_cerrar_son_los_de_corregir(
    proyecto: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Sin plan ni claves propias (P7): 105, 90 y 250, no 110, 95 y 275."""
    assert _topes_de(proyecto, capsys, "cerrar") == {
        "timeout_min": 105,
        "timeout_sesion_min": 90,
        "max_turnos": 250,
    }


def test_cerrar_lleva_la_barrera_de_implementar(proyecto: Path) -> None:
    """Ejecuta las ✅ y hace commits: la de implementar, sin git merge."""
    cerrar = session_settings.build(_stack(proyecto), proyecto, "cerrar")
    assert cerrar == _ajustes(proyecto)


def test_corregir_lleva_la_barrera_de_implementar_mas_git_merge(
    proyecto: Path,
) -> None:
    pila = _stack(proyecto)
    corregir = session_settings.build(pila, proyecto, "corregir")
    implementar = session_settings.build(pila, proyecto, "implementar")
    extra = ["Bash(git merge)", "Bash(git merge *)"]
    assert [r for r in corregir["permissions"]["allow"] if r not in extra] == (
        implementar["permissions"]["allow"]
    )
    assert set(extra) <= set(corregir["permissions"]["allow"])
    assert "Bash(git merge)" not in implementar["permissions"]["allow"]
    sin_allow = {k: v for k, v in corregir.items() if k != "permissions"}
    assert sin_allow == {k: v for k, v in implementar.items() if k != "permissions"}
    assert corregir["permissions"]["deny"] == implementar["permissions"]["deny"]


# ── Rutas absolutas y Bash en la raíz (#209) ────────────────────────────────


def _patron(regla: str) -> re.Pattern[str]:
    """La ruta de una regla ``Edit(//…)`` como la empareja gitignore: ``**/``
    vale cero o más carpetas, ``/**`` al final todo lo de dentro y ``*`` un trozo
    sin barras. Solo para las reglas absolutas de estos ajustes."""
    ruta = regla[regla.index("(") + 1 : -1]
    assert ruta.startswith("//"), regla
    ruta = ruta[1:]
    partes = re.split(r"(\*\*/|/\*\*$|\*)", ruta)
    traducido = {"**/": "(?:.*/)?", "/**": "/.+", "*": "[^/]*"}
    return re.compile(
        "".join(traducido.get(parte, re.escape(parte)) for parte in partes)
    )


def _casa(reglas: list[str], herramienta: str, ruta: Path) -> bool:
    return any(
        _patron(r).fullmatch(ruta.as_posix())
        for r in reglas
        if r.startswith(f"{herramienta}(")
    )


def _escritura(reglas: list[str]) -> list[str]:
    return [r for r in reglas if r.split("(")[0] in ("Edit", "Write") and "(" in r]


@pytest.mark.parametrize("papel", session_settings.ROLES)
def test_los_cuatro_papeles_escriben_con_rutas_absolutas(
    proyecto: Path, papel: str
) -> None:
    ajustes = session_settings.build(_stack(proyecto), proyecto, papel)
    raiz = f"/{proyecto.resolve()}/"
    assert raiz.startswith("//")
    for lista in ("allow", "deny"):
        reglas = _escritura(ajustes["permissions"][lista])
        assert reglas, lista
        for regla in reglas:
            ruta = regla[regla.index("(") + 1 : -1]
            assert ruta.startswith(raiz), regla
    assert not [
        r
        for lista in ("allow", "deny")
        for r in _escritura(ajustes["permissions"][lista])
        if not r.split("(", 1)[1].startswith("//")
    ]


@pytest.mark.parametrize("papel", session_settings.ROLES)
def test_tras_cambiar_de_carpeta_se_escribe_en_la_raiz_y_nunca_en_claude(
    proyecto: Path, papel: str
) -> None:
    """Las rutas no dependen de la carpeta actual: tras ``cd web`` la raíz y la
    carpeta de la sesión siguen permitidas, y ``.claude/`` denegado en la raíz,
    en ``web/`` y en ``a/b/``."""
    permisos = session_settings.build(_stack(proyecto), proyecto, papel)["permissions"]
    raiz = proyecto.resolve()
    salida = raiz / ".cache" / "menairos" / "sesion" / "salida.json"
    for herramienta in ("Edit", "Write"):
        assert _casa(permisos["allow"], herramienta, salida)
        assert not _casa(permisos["deny"], herramienta, salida)
        if papel != "revisar":
            assert _casa(permisos["allow"], herramienta, raiz / "README.md")
            assert _casa(permisos["allow"], herramienta, raiz / "web" / "a.ts")
        for claude in (
            raiz / ".claude" / "settings.json",
            raiz / "web" / ".claude" / "settings.json",
            raiz / "a" / "b" / ".claude" / "x" / "y.md",
        ):
            assert _casa(permisos["deny"], herramienta, claude), claude
        assert not _casa(permisos["deny"], herramienta, raiz / "claude" / "x.md")


def test_revisar_no_escribe_en_el_proyecto(proyecto: Path) -> None:
    permitido = _revision(proyecto)["permissions"]["allow"]
    raiz = proyecto.resolve()
    for herramienta in ("Edit", "Write"):
        assert not _casa(permitido, herramienta, raiz / "README.md")
        assert not _casa(permitido, herramienta, raiz / ".cache" / "otra.json")


@pytest.mark.parametrize("papel", session_settings.ROLES)
def test_bash_vuelve_a_la_raiz_tras_cada_orden(proyecto: Path, papel: str) -> None:
    entorno = session_settings.build(_stack(proyecto), proyecto, papel)["env"]
    assert entorno["CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR"] == "1"


@pytest.mark.parametrize("nombre", ["con espacio", "a(b)", "a*b", "a[1]", "a{b}"])
def test_una_raiz_que_no_cabe_en_una_regla_sale_con_2(
    tmp_path: Path, nombre: str, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = tmp_path / nombre
    raiz.mkdir()
    datos = configuracion("base", "python-uv")
    (raiz / "menairos.toml").write_text(_toml(datos), encoding="utf-8")
    destino = tmp_path / "ajustes.json"
    argv = ["sesion", "ajustes", "--raiz", str(raiz), "--salida", str(destino)]
    assert cli.main(argv) == 2
    assert "no cabe en una regla" in capsys.readouterr().err
    assert not destino.exists()


# ── Continuar desde la rama guardada (#212) ─────────────────────────────────


def test_al_continuar_implementar_lleva_git_merge_y_nada_mas(proyecto: Path) -> None:
    pila = _stack(proyecto)
    continua = session_settings.build(pila, proyecto, "implementar", continuing=True)
    corregir = session_settings.build(pila, proyecto, "corregir")
    assert continua == corregir
    assert "Bash(git merge *)" not in _ajustes(proyecto)["permissions"]["allow"]


def test_sin_continua_los_ajustes_son_los_de_siempre(
    proyecto: Path, tmp_path: Path
) -> None:
    destino = tmp_path / "ajustes.json"
    argv = ["sesion", "ajustes", "--raiz", str(proyecto), "--salida", str(destino)]
    assert cli.main(argv) == 0
    assert json.loads(destino.read_text(encoding="utf-8")) == _ajustes(proyecto)
    assert cli.main([*argv, "--continua"]) == 0
    con = json.loads(destino.read_text(encoding="utf-8"))
    assert "Bash(git merge *)" in con["permissions"]["allow"]


@pytest.mark.parametrize("papel", ["revisar", "corregir", "cerrar"])
def test_continua_solo_va_con_implementar(
    proyecto: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], papel: str
) -> None:
    destino = tmp_path / "ajustes.json"
    argv = ["sesion", "ajustes", "--raiz", str(proyecto), "--salida", str(destino)]
    assert cli.main([*argv, "--papel", papel, "--continua"]) == 2
    assert "--continua solo va con el papel implementar" in capsys.readouterr().err
    assert not destino.exists()
