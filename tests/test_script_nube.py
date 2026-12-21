"""El script de la nube, scripts/entorno-nube.sh (T-12), ejecutado con bash.

El PATH es cerrado: programas falsos que anotan su argv y enlaces solo a las
utilidades que el script necesita. Así no puede encontrar el uv, el claude ni el
gh de la máquina. El HOME es temporal, y el entorno, el mínimo.
"""

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from ayuda_entorno import menairos_toml

from menairos import stacks
from menairos.schemas import load_text

UTILIDADES = ("bash", "env", "grep", "python3", "cat", "mkdir")
REPO = "ejemplo/demo-app"
AJUSTES = ".claude/settings.json"
TIEMPOS = {"BASH_DEFAULT_TIMEOUT_MS": "900000", "BASH_MAX_TIMEOUT_MS": "900000"}


def _script(version: str = "3.0.0", *, repo: str = REPO) -> str:
    texto = menairos_toml(nombre="demo-proyecto", version=version, repo=repo)
    return stacks.compose(load_text(texto, ".toml"))[stacks.CLOUD_FILE].text


@dataclass
class Nube:
    """Una máquina de la nube de mentira; ``fallan`` son los que salen con 1."""

    carpeta: Path
    falsos: set[str] = field(default_factory=lambda: {"uv", "menairos", "claude", "gh"})
    fallan: set[str] = field(default_factory=set[str])

    @property
    def home(self) -> Path:
        return self.carpeta / "home"

    @property
    def anotado(self) -> Path:
        return self.carpeta / "llamadas"

    def ejecutar(
        self,
        script: str,
        plataforma: str | None = "claude",
        *,
        cwd: Path | None = None,
        **entorno: str,
    ) -> subprocess.CompletedProcess[str]:
        programas = self.carpeta / "bin"
        shutil.rmtree(programas, ignore_errors=True)
        programas.mkdir(parents=True)
        self.home.mkdir(exist_ok=True)
        self.anotado.unlink(missing_ok=True)
        for nombre in UTILIDADES:
            real = shutil.which(nombre)
            assert real is not None, nombre
            (programas / nombre).symlink_to(os.path.realpath(real))
        for nombre in self.falsos:
            falso = programas / nombre
            fallan = f" {' '.join(self.fallan)} "
            falso.write_text(
                f"#!{programas / 'bash'}\n"
                f'echo "{nombre} $*|$PWD|${{CLAUDE_CODE_PLUGIN_PREFER_HTTPS:-}}" '
                f'>> "{self.anotado}"\n'
                f'case "{fallan}" in *" {nombre} "*) exit 1 ;; esac\n'
                f'case "{fallan}" in *" {nombre}:$1 "*) exit 1 ;; esac\n',
                encoding="utf-8",
            )
            falso.chmod(0o755)
        if plataforma is not None:
            cabecera, resto = script.split("\n", 1)
            script = f"{cabecera}\nexport MENAIROS_NUBE={plataforma}\n{resto}"
        fichero = self.carpeta / "pegado.sh"
        fichero.write_text(script, encoding="utf-8")
        donde = cwd or self.carpeta / "donde-sea"
        donde.mkdir(exist_ok=True)
        return subprocess.run(
            [str(programas / "bash"), str(fichero)],
            cwd=donde,
            env={"PATH": str(programas), "HOME": str(self.home), **entorno},
            capture_output=True,
            text=True,
            check=False,
        )

    def llamadas(self) -> list[str]:
        if not self.anotado.exists():
            return []
        texto = self.anotado.read_text(encoding="utf-8")
        return [linea.split("|")[0] for linea in texto.splitlines()]


@pytest.fixture
def nube(tmp_path: Path) -> Nube:
    return Nube(tmp_path)


def _clon(carpeta: Path, repo: str = REPO) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "menairos.toml").write_text(menairos_toml(repo=repo), encoding="utf-8")
    return carpeta


def test_el_script_compuesto_es_bash_valido(tmp_path: Path) -> None:
    fichero = tmp_path / "script.sh"
    fichero.write_text(_script(), encoding="utf-8")
    hecho = subprocess.run(["bash", "-n", str(fichero)], capture_output=True, text=True)
    assert (hecho.returncode, hecho.stderr) == (0, "")
    assert _script().startswith("#!/usr/bin/env bash\n")
    assert _script().endswith("\n")


def test_el_script_en_dev_va_sin_ref(nube: Nube) -> None:
    hecho = nube.ejecutar(_script("3.0.0-dev"))
    assert hecho.returncode == 0, hecho.stderr
    assert nube.llamadas()[:4] == [
        "uv tool install --reinstall git+https://github.com/pdromer0/menairos",
        "menairos --version",
        "claude plugin marketplace add pdromer0/menairos",
        "claude plugin install menairos@menairos",
    ]


def test_el_script_publicado_fija_la_cli_y_el_plugin(nube: Nube) -> None:
    hecho = nube.ejecutar(_script("3.1.0"))
    assert hecho.returncode == 0, hecho.stderr
    llamadas = nube.llamadas()
    assert llamadas[0].endswith("git+https://github.com/pdromer0/menairos@v3.1.0")
    assert llamadas[2] == "claude plugin marketplace add pdromer0/menairos#v3.1.0"


def test_el_plugin_se_clona_por_https_y_se_comprueba_gh(nube: Nube) -> None:
    """CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1 es la forma comprobada en T-04."""
    nube.ejecutar(_script())
    lineas = nube.anotado.read_text(encoding="utf-8").splitlines()
    de_claude = [linea for linea in lineas if linea.startswith("claude ")]
    assert len(de_claude) == 2
    assert all(linea.endswith("|1") for linea in de_claude)
    assert nube.llamadas()[-1] == "gh --version"


@pytest.mark.parametrize("plataforma", [None, "", "otra", "CLAUDE"])
def test_sin_plataforma_el_script_no_hace_nada(
    nube: Nube, plataforma: str | None
) -> None:
    """Es lo que pasa si se ejecuta en el portátil."""
    hecho = nube.ejecutar(_script(), plataforma)
    assert hecho.returncode == 2
    assert "Solo para la nube" in hecho.stderr
    assert nube.llamadas() == []
    assert list(nube.home.iterdir()) == []


@pytest.mark.parametrize("remoto", [{}, {"CLAUDE_CODE_REMOTE": "true"}])
def test_en_claude_sin_plugin_sale_con_1(nube: Nube, remoto: dict[str, Any]) -> None:
    """Sin claude no se supone que sea Codex: la plataforma es explícita."""
    nube.falsos.discard("claude")
    hecho = nube.ejecutar(_script(), **remoto)
    assert hecho.returncode == 1
    assert "FALLO: el plugin de Menairos" in hecho.stderr


@pytest.mark.parametrize(
    ("programa", "fallo"),
    [
        ("uv", "FALLO: la CLI de Menairos"),
        ("menairos", "FALLO: la CLI de Menairos"),
        ("claude", "FALLO: el plugin de Menairos"),
    ],
)
def test_si_falla_la_cli_o_el_plugin_sale_con_1(
    nube: Nube, programa: str, fallo: str
) -> None:
    nube.fallan.add(programa)
    hecho = nube.ejecutar(_script())
    assert hecho.returncode == 1
    assert fallo in hecho.stderr
    assert "Entorno de Menairos preparado" not in hecho.stdout
    # Sigue con lo demás, para decir todo lo que falla de una vez.
    assert nube.llamadas()[-1] == "gh --version"


def test_en_codex_no_se_toca_claude(nube: Nube) -> None:
    nube.falsos.discard("claude")
    hecho = nube.ejecutar(_script(), "codex")
    assert hecho.returncode == 0, hecho.stderr
    assert "no se instala el plugin" in hecho.stdout
    assert not (nube.home / ".claude").exists()


def test_sin_gh_es_un_aviso(nube: Nube) -> None:
    nube.falsos.discard("gh")
    hecho = nube.ejecutar(_script())
    assert hecho.returncode == 0
    assert "aviso: falta gh" in hecho.stdout


def test_el_tiempo_maximo_se_escribe_si_no_hay_ajustes(nube: Nube) -> None:
    nube.ejecutar(_script())
    datos = json.loads((nube.home / AJUSTES).read_text(encoding="utf-8"))
    assert datos == {"env": TIEMPOS}


def test_el_tiempo_maximo_conserva_lo_demas(nube: Nube) -> None:
    """claude plugin install escribe ahí el plugin habilitado."""
    ajustes = nube.home / AJUSTES
    ajustes.parent.mkdir(parents=True)
    previos = {"enabledPlugins": {"menairos@menairos": True}, "env": {"OTRA": "ñ"}}
    ajustes.write_text(json.dumps(previos), encoding="utf-8")
    for _ in range(2):
        assert nube.ejecutar(_script()).returncode == 0
        assert json.loads(ajustes.read_text(encoding="utf-8")) == {
            "enabledPlugins": {"menairos@menairos": True},
            "env": {"OTRA": "ñ", **TIEMPOS},
        }


@pytest.mark.parametrize("previo", ["{roto", "[]", '{"env": 3}'])
def test_unos_ajustes_que_no_se_entienden_no_se_tocan(nube: Nube, previo: str) -> None:
    ajustes = nube.home / AJUSTES
    ajustes.parent.mkdir(parents=True)
    ajustes.write_text(previo, encoding="utf-8")
    hecho = nube.ejecutar(_script())
    assert hecho.returncode == 0
    assert "aviso: no se amplió el tiempo máximo" in hecho.stdout
    assert ajustes.read_text(encoding="utf-8") == previo


@pytest.mark.parametrize("donde", ["actual", "dentro", "home"])
def test_uv_sync_encuentra_el_clon(nube: Nube, donde: str) -> None:
    """La carpeta sale de proyecto.repo (demo-app), no de proyecto.nombre."""
    actual = nube.carpeta / "donde-sea"
    raiz = {
        "actual": actual,
        "dentro": actual / "demo-app",
        "home": nube.home / "demo-app",
    }[donde]
    _clon(raiz)
    assert nube.ejecutar(_script()).returncode == 0
    lineas = nube.anotado.read_text(encoding="utf-8").splitlines()
    assert f"uv sync --frozen|{raiz}|1" in lineas


def test_uv_sync_solo_en_el_clon_del_proyecto(nube: Nube) -> None:
    """Un entorno reutilizado puede tener otro proyecto en la carpeta actual."""
    otro = _clon(nube.carpeta / "donde-sea", "ejemplo/demo-app-2")
    hecho = nube.ejecutar(_script(), cwd=otro)
    assert hecho.returncode == 0
    assert "aviso: no se encontró el clon de ejemplo/demo-app" in hecho.stdout
    assert "uv sync --frozen" not in nube.llamadas()


def test_si_uv_sync_falla_es_un_aviso(nube: Nube) -> None:
    raiz = _clon(nube.carpeta / "donde-sea")
    nube.fallan.add("uv:sync")
    hecho = nube.ejecutar(_script())
    assert hecho.returncode == 0
    assert f"aviso: uv sync falló en {raiz}" in hecho.stdout


# ── Proyectos web (T-19) ────────────────────────────────────────────────────

NPM_CI = (
    "npm ci --ignore-scripts --script-shell=/usr/bin/false --git=/usr/bin/false "
    "--no-audit --no-fund --registry=https://registry.npmjs.org/"
)


def _script_web(plantillas: tuple[str, ...] = ("base", "typescript-node")) -> str:
    texto = menairos_toml(
        plantillas, nombre="demo-proyecto", version="3.1.0", repo=REPO
    )
    return stacks.compose(load_text(texto, ".toml"))[stacks.CLOUD_FILE].text


def _clon_web(nube: Nube) -> Path:
    raiz = _clon(nube.carpeta / "donde-sea")
    (raiz / "package-lock.json").write_text("{}", encoding="utf-8")
    nube.falsos.add("npm")
    return raiz


def test_con_web_instala_desde_el_bloqueo_sin_scripts(nube: Nube) -> None:
    raiz = _clon_web(nube)
    hecho = nube.ejecutar(_script_web())
    assert hecho.returncode == 0, hecho.stderr
    lineas = nube.anotado.read_text(encoding="utf-8").splitlines()
    assert f"{NPM_CI}|{raiz}|1" in lineas
    assert "uv sync --frozen" not in nube.llamadas()
    # Va antes de gh, como uv sync.
    assert nube.llamadas()[-2:] == [NPM_CI, "gh --version"]


def test_con_python_y_web_van_uv_sync_y_npm_ci(nube: Nube) -> None:
    _clon_web(nube)
    hecho = nube.ejecutar(_script_web(("base", "python-uv", "typescript-node")))
    assert hecho.returncode == 0, hecho.stderr
    assert nube.llamadas()[-3:] == ["uv sync --frozen", NPM_CI, "gh --version"]


@pytest.mark.parametrize(
    ("preparar", "aviso"),
    [
        ("sin-clon", "aviso: no se encontró el clon de ejemplo/demo-app: npm ci"),
        ("sin-bloqueo", "aviso: no hay package-lock.json en"),
        ("shrinkwrap", "aviso: hay un npm-shrinkwrap.json en"),
    ],
)
def test_sin_bloqueo_que_valga_no_se_lanza_npm(
    nube: Nube, preparar: str, aviso: str
) -> None:
    raiz = _clon_web(nube)
    if preparar == "sin-clon":
        (raiz / "menairos.toml").unlink()
    elif preparar == "sin-bloqueo":
        (raiz / "package-lock.json").unlink()
    else:
        (raiz / "npm-shrinkwrap.json").write_text("{}", encoding="utf-8")
    hecho = nube.ejecutar(_script_web())
    assert hecho.returncode == 0, hecho.stderr
    assert aviso in hecho.stdout
    assert not any(llamada.startswith("npm") for llamada in nube.llamadas())


def test_si_npm_ci_falla_es_un_aviso_que_nombra_node_version(nube: Nube) -> None:
    raiz = _clon_web(nube)
    nube.fallan.add("npm:ci")
    hecho = nube.ejecutar(_script_web())
    assert hecho.returncode == 0
    assert f"aviso: npm ci falló en {raiz} (¿el Node de .node-version" in hecho.stdout


def test_el_script_con_web_es_bash_valido(tmp_path: Path) -> None:
    fichero = tmp_path / "script.sh"
    fichero.write_text(_script_web(), encoding="utf-8")
    hecho = subprocess.run(["bash", "-n", str(fichero)], capture_output=True, text=True)
    assert (hecho.returncode, hecho.stderr) == (0, "")


def test_con_web_solo_cambia_el_bloque_de_npm() -> None:
    """La cabecera y el resto del cuerpo son los de un proyecto sin web."""
    sin_web = _script("3.1.0", repo=REPO)
    con_web = _script_web()
    bloque = stacks.CLOUD_NPM.read_text(encoding="utf-8").replace(
        "{{orden_npm}}", NPM_CI
    )
    assert con_web.replace("UV_SYNC=no", "UV_SYNC=si") == sin_web.replace(
        stacks.CLOUD_NPM_BEFORE, f"\n{bloque}{stacks.CLOUD_NPM_BEFORE}"
    )


def test_sin_web_el_script_es_el_de_antes() -> None:
    """T-19: la copia se hizo con el código de antes de la tarea, byte a byte."""
    congelado = Path(__file__).parent / "data" / "entorno_nube_sin_web.sh"
    assert _script("3.1.0", repo="ejemplo/demo-app") == congelado.read_text("utf-8")


def test_sin_plantillas_de_uv_no_hay_uv_sync() -> None:
    configuracion = load_text(menairos_toml(), ".toml")
    con_uv = stacks.resolve(configuracion)
    sin_uv = [plantilla for plantilla in con_uv if "uv" not in plantilla.tools]
    assert "\nUV_SYNC=si\n" in stacks.cloud_script(configuracion, con_uv)
    assert "\nUV_SYNC=no\n" in stacks.cloud_script(configuracion, sin_uv)
