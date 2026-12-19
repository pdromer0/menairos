"""Las comprobaciones deliberadas con las herramientas de verdad (T-13, test lento).

Un proyecto generado con base + python-uv en una carpeta temporal, con su commit.
Se provocan las cuatro comprobaciones locales con git, uv, pre-commit, ruff,
pyright, gitleaks y pytest reales: es lo único que demuestra que de verdad saltan
con el mensaje del manifiesto. Las remotas se leen de GitHub y no entran aquí
(``gh`` está bloqueado en los tests). Sin red se salta, salvo en el CI.
"""

import subprocess
from pathlib import Path

import pytest
from ayuda_entorno import foto_git
from ayuda_stacks import configuracion, entorno_git, escribir, uv_sync

from menairos import stacks
from menairos.environment import core, deliberate
from menairos.schemas import apply_defaults


def _ejecutar(raiz: Path, *orden: str) -> None:
    subprocess.run(
        orden,
        cwd=raiz,
        env=entorno_git(),
        capture_output=True,
        text=True,
        check=True,
        timeout=1800,
    )


@pytest.mark.slow
@pytest.mark.timeout(2400)
def test_las_cuatro_locales_saltan_con_las_herramientas_de_verdad(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    config = configuracion("base", "python-uv")
    raiz = tmp_path / "demo-proyecto"
    raiz.mkdir()
    escribir(stacks.compose(config), raiz)
    _ejecutar(raiz, "git", "init", "-q", "-b", "main")
    uv_sync(raiz, timeout=1800)
    _ejecutar(raiz, "git", "add", "-A")
    _ejecutar(raiz, "git", "commit", "-q", "-m", "base")
    antes = foto_git(raiz)

    temporal = tmp_path / "temporal"
    temporal.mkdir()
    stack = stacks.resolve(apply_defaults("menairos", config))
    mensajes: list[str] = []
    pasos, sin_ejecutar = deliberate.local_steps(
        raiz, core.RealSystem(), stack, mensajes.append, temporal
    )

    hallado = {p.name: (p.state, p.detail) for p in pasos}
    assert {n: e for n, (e, _) in hallado.items()} == {
        "worktree": "ok",
        "clave-falsa": "ok",
        "formato": "ok",
        "tipos": "ok",
        "test-que-falla": "ok",
    }, hallado
    assert sin_ejecutar == []
    assert hallado["clave-falsa"][1] == "saltó en pre-commit con «leaks found»"
    assert hallado["test-que-falla"][1] == "saltó en n3 con « failed»"
    assert foto_git(raiz) == antes  # el .git real, ni un objeto más
    assert not any(temporal.iterdir())  # y la copia, borrada
    assert not (raiz / "src" / "comprobacion_tipos.py").exists()
