"""Tests de ``menairos sesion bundle`` (T-06; anexo de T-05; T-06-D15 y T-06-D22).

Tras la sesión, fuera del sandbox, el workflow empaqueta la rama de la tarea en
``rama.bundle``, con una sola ref, para el publicador. Rechaza una rama que no
parte de ``main`` o cuyos commits traen lo que Claude Code crea en el proyecto,
salvo lo que ya está en ``main``. Con git de verdad, en carpetas temporales.
"""

import subprocess
from pathlib import Path

import pytest
from ayuda_stacks import git

from menairos import cli, session_bundle

RAMA = "feat/h2-saludo"
FAMILIAS = [
    ".bashrc",
    ".mcp.json",
    ".gitmodules",
    ".vscode/settings.json",
    ".idea/workspace.xml",
    "package.json",
    "bunfig.toml",
    "pnpm-lock.yaml",
    "package-lock.json",
    ".npmrc",
    ".env",
    ".env.local",
    "node_modules/x/index.js",
    "src/node_modules/y.js",
]


class Proyecto:
    def __init__(self, tmp_path: Path) -> None:
        self.raiz = tmp_path / "proyecto"
        self.raiz.mkdir()
        git(self.raiz, "init", "-q", "-b", "main")
        self.commit({"README.md": "hola\n", "src/app.py": "x = 1\n"}, "inicio")
        self.main = git(self.raiz, "rev-parse", "HEAD").strip()
        git(self.raiz, "switch", "-q", "-c", RAMA)
        self.salida = tmp_path / "artefacto" / "rama.bundle"
        self.salida.parent.mkdir()

    def commit(self, ficheros: dict[str, str], mensaje: str = "cambio") -> str:
        for ruta, texto in ficheros.items():
            destino = self.raiz / ruta
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(texto, encoding="utf-8")
            git(self.raiz, "add", "-f", ruta)
        git(self.raiz, "commit", "-q", "--allow-empty", "-m", mensaje)
        return git(self.raiz, "rev-parse", "HEAD").strip()

    def lanza(self, rama: str = RAMA, main: str | None = None) -> int:
        return cli.main(
            [
                "sesion",
                "bundle",
                "--proyecto",
                str(self.raiz),
                f"--rama={rama}",
                f"--main={main or self.main}",
                "--salida",
                str(self.salida),
            ]
        )


@pytest.fixture
def proyecto(tmp_path: Path) -> Proyecto:
    return Proyecto(tmp_path)


def _refs(bundle: Path) -> list[str]:
    salida = subprocess.run(
        ["git", "bundle", "list-heads", str(bundle)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [linea.split()[1] for linea in salida.splitlines()]


def test_empaqueta_la_rama_con_una_sola_ref(proyecto: Proyecto) -> None:
    punta = proyecto.commit({"src/saludo.py": "def saludo(): ...\n"})
    git(proyecto.raiz, "branch", "otra")
    assert proyecto.lanza() == 0
    assert _refs(proyecto.salida) == [f"refs/heads/{RAMA}"]
    cabeza = subprocess.run(
        ["git", "bundle", "list-heads", str(proyecto.salida)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()[0]
    assert cabeza == punta


def test_sin_la_rama_no_hay_bundle_y_sale_con_0(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    assert proyecto.lanza(rama="feat/otra") == 0
    assert not proyecto.salida.exists()
    assert "no hay bundle" in capsys.readouterr().out


@pytest.mark.parametrize("ruta", FAMILIAS)
def test_rechaza_lo_que_crea_claude_code(
    proyecto: Proyecto, ruta: str, capsys: pytest.CaptureFixture[str]
) -> None:
    proyecto.commit({"src/saludo.py": "x = 2\n"})
    proyecto.commit({ruta: "plantado\n"})
    assert proyecto.lanza() == 1
    assert not proyecto.salida.exists()
    assert ruta in capsys.readouterr().out


@pytest.mark.parametrize(
    "ruta", [".env.example", "Cargo.lock", "poetry.lock", "src/package.json.txt"]
)
def test_no_rechaza_lo_que_no_crea_claude_code(proyecto: Proyecto, ruta: str) -> None:
    proyecto.commit({ruta: "del proyecto\n"})
    assert proyecto.lanza() == 0


def test_lo_que_ya_estaba_en_main_es_del_proyecto(tmp_path: Path) -> None:
    proyecto = Proyecto.__new__(Proyecto)
    proyecto.raiz = tmp_path / "proyecto"
    proyecto.raiz.mkdir()
    git(proyecto.raiz, "init", "-q", "-b", "main")
    proyecto.commit({"package.json": "{}\n", ".vscode/settings.json": "{}\n"})
    proyecto.main = git(proyecto.raiz, "rev-parse", "HEAD").strip()
    git(proyecto.raiz, "switch", "-q", "-c", RAMA)
    proyecto.salida = tmp_path / "rama.bundle"
    proyecto.commit({"package.json": '{"name": "x"}\n'})
    proyecto.commit({".vscode/settings.json": '{"a": 1}\n'})
    assert proyecto.lanza() == 0
    proyecto.salida.unlink()
    proyecto.commit({".vscode/extensions.json": "{}\n"})
    assert proyecto.lanza() == 1


def test_mira_cada_commit_y_no_solo_el_diff_neto(proyecto: Proyecto) -> None:
    proyecto.commit({".bashrc": "alias x=y\n"})
    git(proyecto.raiz, "rm", "-q", ".bashrc")
    git(proyecto.raiz, "commit", "-q", "-m", "lo borra")
    assert git(proyecto.raiz, "diff", "--name-only", proyecto.main, "HEAD") == ""
    assert proyecto.lanza() == 1


def test_mira_lo_que_mete_un_merge(proyecto: Proyecto) -> None:
    """Un *evil merge*: el propio merge trae el fichero, que ningún padre tiene."""
    proyecto.commit({"src/a.py": "a = 1\n"})
    git(proyecto.raiz, "switch", "-q", "-c", "lado", proyecto.main)
    proyecto.commit({"src/b.py": "b = 1\n"})
    git(proyecto.raiz, "switch", "-q", RAMA)
    git(proyecto.raiz, "merge", "-q", "--no-commit", "--no-ff", "lado")
    (proyecto.raiz / "package.json").write_text("{}\n", encoding="utf-8")
    git(proyecto.raiz, "add", "-f", "package.json")
    git(proyecto.raiz, "commit", "-q", "-m", "merge")
    assert proyecto.lanza() == 1


def test_rechaza_una_rama_que_no_parte_de_main(proyecto: Proyecto) -> None:
    git(proyecto.raiz, "switch", "-q", "--orphan", "huerfana")
    proyecto.commit({"x.py": "x = 1\n"})
    git(proyecto.raiz, "branch", "-q", "-D", RAMA)
    git(proyecto.raiz, "branch", "-q", "-m", RAMA)
    assert proyecto.lanza() == 1
    assert not proyecto.salida.exists()


def test_rechaza_un_main_que_no_esta_en_el_proyecto(proyecto: Proyecto) -> None:
    proyecto.commit({"src/x.py": "x = 1\n"})
    assert proyecto.lanza(main="0" * 40) == 1


@pytest.mark.parametrize("main", ["abc", "A" * 40, ""])
def test_main_tiene_que_ser_un_sha_completo(proyecto: Proyecto, main: str) -> None:
    assert proyecto.lanza(main=main or "x") == 2


@pytest.mark.parametrize("rama", ["feat/..x", "-rama", "feat/x.lock", "a b"])
def test_una_rama_con_nombre_no_valido_es_un_error(
    proyecto: Proyecto, rama: str
) -> None:
    assert proyecto.lanza(rama=rama) == 2


def test_no_pisa_un_bundle_que_ya_este(proyecto: Proyecto) -> None:
    proyecto.salida.write_text("plantado", encoding="utf-8")
    assert proyecto.lanza() == 2
    assert proyecto.salida.read_text(encoding="utf-8") == "plantado"


def test_git_va_aislado_y_sin_tokens(
    proyecto: Proyecto, monkeypatch: pytest.MonkeyPatch
) -> None:
    """El entorno de git se construye entero: nada del job, ni sus tokens."""
    monkeypatch.setenv("GH_TOKEN", "ghs_falso")
    monkeypatch.setenv("GITHUB_TOKEN", "ghs_falso")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/tmp/plantado")
    vistos: list[dict[str, str]] = []
    real = subprocess.run

    def registra(*args: object, **kwargs: object) -> object:
        vistos.append(dict(kwargs["env"]))  # type: ignore[arg-type]
        return real(*args, **kwargs)  # type: ignore[arg-type]

    proyecto.commit({"src/x.py": "x = 1\n"})
    monkeypatch.setattr(session_bundle.subprocess, "run", registra)
    assert proyecto.lanza() == 0
    assert vistos
    for entorno in vistos:
        assert entorno == session_bundle.git_environment()
    esperado = session_bundle.git_environment()
    assert esperado["GIT_CONFIG_NOSYSTEM"] == "1"
    assert esperado["GIT_CONFIG_GLOBAL"] == "/dev/null"
    claves = {
        esperado[f"GIT_CONFIG_KEY_{n}"]: esperado[f"GIT_CONFIG_VALUE_{n}"]
        for n in range(int(esperado["GIT_CONFIG_COUNT"]))
    }
    assert claves == {"core.hooksPath": "/dev/null", "core.fsmonitor": "false"}
    assert not any("TOKEN" in clave for clave in esperado)


def test_un_fsmonitor_plantado_en_el_proyecto_no_se_ejecuta(
    proyecto: Proyecto, tmp_path: Path
) -> None:
    marca = tmp_path / "ejecutado"
    trampa = tmp_path / "trampa.sh"
    trampa.write_text(f"#!/bin/sh\ntouch {marca}\n", encoding="utf-8")
    trampa.chmod(0o755)
    proyecto.commit({"src/x.py": "x = 1\n"})
    git(proyecto.raiz, "config", "core.fsmonitor", str(trampa))
    git(proyecto.raiz, "config", "core.hooksPath", str(tmp_path))
    (tmp_path / "post-checkout").symlink_to(trampa)
    assert proyecto.lanza() == 0
    assert not marca.exists()


def test_los_nombres_son_los_que_crea_claude_code() -> None:
    """La lista literal (V11 de T-06 vio cada uno en el runner)."""
    assert len(session_bundle.SANDBOX_NAMES) == 28
    assert {".env.example", "Cargo.lock", "poetry.lock"}.isdisjoint(
        session_bundle.SANDBOX_NAMES
    )


def test_una_ruta_rara_se_muestra_sin_caracteres_de_control() -> None:
    assert session_bundle.shown("a\x1b[31mb\nc") == "a\\x1b[31mb\\nc"


# ── corregir (T-10): la base es la cabeza del PR ────────────────────────────


def _lanza_con_cabeza(p: Proyecto, cabeza: str) -> int:
    return cli.main(
        [
            "sesion",
            "bundle",
            "--proyecto",
            str(p.raiz),
            f"--rama={RAMA}",
            f"--main={p.main}",
            f"--cabeza={cabeza}",
            "--salida",
            str(p.salida),
        ]
    )


def _detras_de_main(p: Proyecto) -> str:
    """La rama del PR (su cabeza) y un main que siguió sin ella."""
    cabeza = p.commit({"src/b.py": "b = 1\n"}, "feat: b")
    git(p.raiz, "switch", "-q", "main")
    p.main = p.commit({"src/c.py": "c = 1\n"}, "main sigue")
    git(p.raiz, "switch", "-q", RAMA)
    return cabeza


def test_una_correccion_detras_de_main_se_empaqueta(proyecto: Proyecto) -> None:
    cabeza = _detras_de_main(proyecto)
    proyecto.commit({"src/b.py": "b = 2\n"}, "fix: corregido")
    assert _lanza_con_cabeza(proyecto, cabeza) == 0
    assert _refs(proyecto.salida) == [f"refs/heads/{RAMA}"]


def test_una_correccion_que_no_avanza_desde_la_cabeza_se_rechaza(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza = _detras_de_main(proyecto)
    git(proyecto.raiz, "reset", "-q", "--hard", proyecto.main)
    proyecto.commit({"src/d.py": "d\n"}, "otra historia")
    assert _lanza_con_cabeza(proyecto, cabeza) == 1
    assert "no avanza desde su cabeza" in capsys.readouterr().out
    assert not proyecto.salida.exists()


def test_una_correccion_que_trae_main_con_un_merge_se_empaqueta(
    proyecto: Proyecto,
) -> None:
    """El conflicto: corregir incorpora main; lo que trae main es del proyecto."""
    cabeza = _detras_de_main(proyecto)
    git(proyecto.raiz, "switch", "-q", "main")
    proyecto.main = proyecto.commit({".vscode/settings.json": "{}\n"}, "main: vscode")
    git(proyecto.raiz, "switch", "-q", RAMA)
    git(proyecto.raiz, "merge", "-q", "--no-edit", "main")
    assert _lanza_con_cabeza(proyecto, cabeza) == 0


@pytest.mark.parametrize("cabeza", [False, True])
def test_el_bundle_rechaza_lo_que_copia_la_accion_en_claude_pr(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str], cabeza: bool
) -> None:
    base = _detras_de_main(proyecto) if cabeza else None
    proyecto.commit({".claude-pr/CLAUDE.md": "de la rama\n"}, "con .claude-pr")
    codigo = _lanza_con_cabeza(proyecto, base) if base else proyecto.lanza()
    assert codigo == 1
    assert ".claude-pr/CLAUDE.md" in capsys.readouterr().out


def test_con_cabeza_lo_del_sandbox_sigue_rechazado(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza = _detras_de_main(proyecto)
    proyecto.commit({".mcp.json": "{}\n"}, "con .mcp.json")
    assert _lanza_con_cabeza(proyecto, cabeza) == 1
    assert ".mcp.json" in capsys.readouterr().out


def test_lo_que_ya_estaba_en_la_cabeza_es_del_proyecto(proyecto: Proyecto) -> None:
    proyecto.commit({".vscode/settings.json": "{}\n"}, "la tarea trajo .vscode")
    cabeza = git(proyecto.raiz, "rev-parse", "HEAD").strip()
    proyecto.commit({".vscode/settings.json": "{ }\n"}, "lo corrige")
    assert _lanza_con_cabeza(proyecto, cabeza) == 0


@pytest.mark.parametrize("cabeza", ["abc", "x" * 40])
def test_la_cabeza_tiene_que_ser_un_sha_completo(
    proyecto: Proyecto, cabeza: str
) -> None:
    assert _lanza_con_cabeza(proyecto, cabeza) == 2


# ── implementar que continúa desde la rama guardada (#212) ──────────────────


def test_al_rechazar_deja_la_marca_para_el_escalado(proyecto: Proyecto) -> None:
    proyecto.commit({".mcp.json": "{}\n"})
    assert proyecto.lanza() == 1
    assert (proyecto.salida.parent / "rama-rechazada").is_file()
    assert not proyecto.salida.exists()


def test_sin_rama_ni_rechazo_no_hay_marca(proyecto: Proyecto) -> None:
    assert proyecto.lanza(rama="feat/otra") == 0
    assert not (proyecto.salida.parent / "rama-rechazada").exists()
    proyecto.commit({"src/a.py": "a\n"})
    assert proyecto.lanza() == 0
    assert not (proyecto.salida.parent / "rama-rechazada").exists()


def test_un_segundo_escalado_sin_main_se_empaqueta_desde_la_guardada(
    proyecto: Proyecto,
) -> None:
    guardada = _detras_de_main(proyecto)
    proyecto.commit({"src/b.py": "b = 3\n"}, "feat: más")
    assert _lanza_con_cabeza(proyecto, guardada) == 0
    proyecto.salida.unlink()
    assert proyecto.lanza() == 1, "sin --cabeza, una rama detrás de main no vale"


def test_al_continuar_la_rama_tiene_que_avanzar_desde_la_guardada(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    guardada = _detras_de_main(proyecto)
    git(proyecto.raiz, "reset", "-q", "--hard", proyecto.main)
    proyecto.commit({"src/e.py": "e\n"}, "desde main")
    assert _lanza_con_cabeza(proyecto, guardada) == 1
    assert "no avanza desde su cabeza" in capsys.readouterr().out
