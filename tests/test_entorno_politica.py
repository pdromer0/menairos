"""La política de Actions que deja lanzar revisar (T-08-D18 y D19).

Desde el 2026-12-02 GitHub bloquea pull_request_target en los repos públicos sin
una política de eventos que lo permita. La capa actions la comprueba, sin
crearla nunca: activa, solo .github/workflows/revisar.yml y solo ese evento.
Contra el doble de GitHub, con la forma de lo que dio la API real en
menairos-prueba (la lista sin condiciones ni reglas; el detalle con ellas).
"""

from pathlib import Path
from typing import Any

import pytest
from doble_github import FakeGitHub

from menairos.environment import actions_policy
from menairos.environment.core import Step
from menairos.github import GitHub

REPO = "ejemplo/ejemplo"
REVISAR = ".github/workflows/revisar.yml"


def _config(visibilidad: str = "publico") -> dict[str, Any]:
    return {
        "menairos": {"version": "3.1.0-dev"},
        "proyecto": {"nombre": "ejemplo", "repo": REPO, "visibilidad": visibilidad},
        "stack": {"plantillas": ["base", "python-uv"]},
        "modo": {"defecto": "automatico"},
    }


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    carpeta = tmp_path / ".github" / "workflows"
    carpeta.mkdir(parents=True)
    (carpeta / "revisar.yml").write_text(
        "on:\n  pull_request_target:\n", encoding="utf-8"
    )
    (carpeta / "ci.yml").write_text("on:\n  pull_request:\n", encoding="utf-8")
    return tmp_path


def _paso(raiz: Path, doble: FakeGitHub, visibilidad: str = "publico") -> Step:
    cliente = GitHub(doble, sleep=doble.sleeps.append, read_only=True)
    return actions_policy.policy_step(raiz, _config(visibilidad), cliente)


def test_la_politica_de_t08_d18_da_verde(raiz: Path) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy()
    paso = _paso(raiz, doble)
    assert (paso.name, paso.state) == ("politica-revisar", "ok")
    assert {c.method for c in doble.calls} == {"GET"}


def test_sin_politica_queda_en_manual_con_los_pasos_de_la_web(raiz: Path) -> None:
    doble = FakeGitHub(REPO)
    paso = _paso(raiz, doble)
    assert paso.state == "manual"
    assert "falta la política de Actions" in paso.detail
    pasos = paso.lists["pasos"]
    assert pasos[0].startswith(f"https://github.com/{REPO}/settings")
    assert any("Active" in p for p in pasos)
    assert any(REVISAR in p for p in pasos)
    assert any("pull_request_target" in p and "Restrict events" in p for p in pasos)
    assert [c.method for c in doble.calls] == ["GET"]  # nunca la crea


@pytest.mark.parametrize(
    "politica",
    [
        {"enforcement": "disabled"},
        {"enforcement": "evaluate"},
        {"rules": []},  # el primer intento en menairos-prueba: sin Restrict events
        {"events": ["pull_request"]},
        {"exclude": [REVISAR]},
        {"include": [".github/workflows/ci.yml"]},
    ],
    ids=[
        "desactivada",
        "evaluate",
        "sin-regla",
        "otro-evento",
        "excluido",
        "otro-fichero",
    ],
)
def test_lo_que_no_permite_el_evento_a_revisar_es_que_falta(
    raiz: Path, politica: dict[str, Any]
) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy(**politica)
    paso = _paso(raiz, doble)
    assert paso.state == "manual"
    assert "falta la política" in paso.detail or "más que" in paso.detail


@pytest.mark.parametrize(
    "incluye",
    [["~ALL"], [".github/workflows/*.yml"], [REVISAR, ".github/workflows/ci.yml"], []],
    ids=["todos", "glob", "otro-mas", "sin-destino"],
)
def test_una_politica_mas_ancha_que_revisar_queda_en_manual(
    raiz: Path, incluye: list[str]
) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy(include=incluye)
    paso = _paso(raiz, doble)
    assert paso.state == "manual"
    assert "a más que .github/workflows/revisar.yml" in paso.detail


def test_una_ancha_no_la_tapa_otra_buena(raiz: Path) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy()
    doble.add_policy("todo", include=["~ALL"])
    assert _paso(raiz, doble).state == "manual"


def test_una_ancha_que_no_permite_el_evento_no_cuenta(raiz: Path) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy()
    doble.add_policy("solo-push", include=["~ALL"], events=["push"])
    assert _paso(raiz, doble).state == "ok"


@pytest.mark.parametrize("fichero", ["otro.yml", "otro.yaml"])
def test_otro_workflow_con_el_evento_queda_en_manual_sin_leer_github(
    raiz: Path, fichero: str
) -> None:
    (raiz / ".github" / "workflows" / fichero).write_text(
        "on: pull_request_target\n", encoding="utf-8"
    )
    doble = FakeGitHub(REPO)
    doble.add_policy()
    paso = _paso(raiz, doble)
    assert paso.state == "manual"
    assert f".github/workflows/{fichero}" in paso.detail
    assert doble.calls == []


def test_un_repo_privado_no_aplica_y_no_lee_github(raiz: Path) -> None:
    doble = FakeGitHub(REPO)
    paso = _paso(raiz, doble, "privado")
    assert paso.state == "ok" and "no aplica" in paso.detail
    assert doble.calls == []


def test_las_politicas_se_leen_en_todas_las_paginas(raiz: Path) -> None:
    doble = FakeGitHub(REPO)
    for numero in range(100):
        doble.add_policy(
            f"otra-{numero}", include=[".github/workflows/ci.yml"], events=["push"]
        )
    doble.add_policy()
    assert _paso(raiz, doble).state == "ok"


def test_un_fallo_de_github_es_un_error(raiz: Path) -> None:
    doble = FakeGitHub(REPO)
    doble.fail(403, method="GET")
    paso = _paso(raiz, doble)
    assert paso.state == "error"
    assert "no se pudieron leer las políticas" in paso.detail


def test_preparar_entorno_nombra_el_paso_y_no_para_en_el() -> None:
    skill = (
        Path(__file__).resolve().parents[1]
        / "plugin"
        / "skills"
        / "preparar-entorno"
        / "SKILL.md"
    ).read_text(encoding="utf-8")
    assert f"`{actions_policy.NAME}`" in skill
    assert "la CLI nunca la crea" in skill


def test_solo_cuenta_la_regla_de_eventos(raiz: Path) -> None:
    """Una regla de actores con allowed_events no permite el evento."""
    doble = FakeGitHub(REPO)
    regla = {
        "type": "restrict_actions_actors",
        "parameters": {"allowed_events": ["pull_request_target"]},
    }
    doble.add_policy(rules=[regla])
    assert _paso(raiz, doble).state == "manual"
