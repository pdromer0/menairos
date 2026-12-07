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


def test_la_politica_de_t08_d18_da_verde_solo_con_revisar(raiz: Path) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy(include=[REVISAR])
    paso = _paso(raiz, doble)
    assert (paso.name, paso.state) == ("politica-pull-request-target", "ok")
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


FALTA = "falta la política"
RESTRINGE = "restringe los eventos"


@pytest.mark.parametrize(
    ("politica", "mensaje"),
    [
        ({"enforcement": "disabled"}, FALTA),
        ({"enforcement": "evaluate"}, FALTA),
        ({"rules": []}, FALTA),  # el primer intento en menairos-prueba
        ({"events": ["pull_request"]}, RESTRINGE),
        ({"exclude": [REVISAR]}, FALTA),
        ({"include": [".github/workflows/ci.yml"]}, "a más que"),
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
def test_lo_que_no_permite_el_evento_a_revisar_no_da_verde(
    raiz: Path, politica: dict[str, Any], mensaje: str
) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy(**politica)
    paso = _paso(raiz, doble)
    assert paso.state == "manual"
    assert mensaje in paso.detail
    assert bool(paso.lists.get("pasos")) == (mensaje == FALTA)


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


def test_otra_que_restringe_los_eventos_de_revisar_sin_el_queda_en_manual(
    raiz: Path,
) -> None:
    """Sin documentar cómo se combinan, gana la más estricta (/code-review)."""
    doble = FakeGitHub(REPO)
    doble.add_policy()
    doble.add_policy("solo-push", include=["~ALL"], events=["push"])
    paso = _paso(raiz, doble)
    assert paso.state == "manual"
    assert "«solo-push» restringe los eventos" in paso.detail


def test_una_desactivada_que_restringe_no_cuenta(raiz: Path) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy()
    doble.add_policy("vieja", include=["~ALL"], events=["push"], enforcement="disabled")
    assert _paso(raiz, doble).state == "ok"


def test_una_restriccion_de_actores_queda_en_manual(raiz: Path) -> None:
    """T-08-D18: sin Restrict actors."""
    doble = FakeGitHub(REPO)
    actores = {
        "type": "restrict_actions_actors",
        "parameters": {"allowed_actors": [{"id": 115772852, "type": "User"}]},
    }
    eventos = {
        "type": "restrict_action_events",
        "parameters": {"allowed_events": ["pull_request_target"]},
    }
    doble.add_policy(rules=[eventos, actores])
    paso = _paso(raiz, doble)
    assert paso.state == "manual"
    assert "restringe los actores" in paso.detail


def test_un_404_es_que_falta_no_un_error(raiz: Path) -> None:
    """El repo aún no existe, o el token no ve sus políticas."""
    doble = FakeGitHub(REPO)
    doble.fail(404, method="GET")
    paso = _paso(raiz, doble)
    assert paso.state == "manual"
    assert "falta la política" in paso.detail
    assert "GitHub da 404: el repo ejemplo/ejemplo no existe todavía" in paso.detail
    assert paso.lists["pasos"]


def _de_la_organizacion(
    doble: FakeGitHub, legible: bool, href: str | None = None
) -> None:
    politica = doble.add_policy("de-la-org", include=["~ALL"], events=["push"])
    politica["source_type"] = "Organization"
    politica["source"] = "ejemplo"
    if href is not None:
        politica["_links"]["self"]["href"] = href
    elif not legible:
        politica["_links"]["self"]["href"] = (
            "https://api.github.com/orgs/ejemplo/actions/policies/1"
        )
        doble.fail(403, method="GET", path="orgs/ejemplo/actions/policies/1")


def test_una_de_nivel_superior_ilegible_queda_en_manual(raiz: Path) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy()
    _de_la_organizacion(doble, legible=False)
    paso = _paso(raiz, doble)
    assert paso.state == "manual"
    assert "«de-la-org» (ejemplo)" in paso.detail


@pytest.mark.parametrize(
    "href",
    ["https://api.github.com/repos/x/y/actions/policies/5{?z}", "http://x/y", ""],
)
def test_un_enlace_raro_no_rompe_la_orden(raiz: Path, href: str) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy()
    _de_la_organizacion(doble, legible=False, href=href)
    assert _paso(raiz, doble).state == "manual"


def test_una_de_nivel_superior_legible_cuenta(raiz: Path) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy()
    _de_la_organizacion(doble, legible=True)
    paso = _paso(raiz, doble)
    assert paso.state == "manual"  # restringe a push: gana la más estricta
    assert "«de-la-org» (ejemplo) restringe los eventos" in paso.detail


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
    """Otra regla con allowed_events (aquí, la del lockfile) no permite el evento."""
    doble = FakeGitHub(REPO)
    regla = {
        "type": "require_lockfile",
        "parameters": {"allowed_events": ["pull_request_target"]},
    }
    doble.add_policy(rules=[regla])
    assert _paso(raiz, doble).state == "manual"


@pytest.mark.parametrize(
    ("texto", "cuenta"),
    [
        ("on: pull_request_target\n", True),
        ("on: [push, pull_request_target]\n", True),
        ("on:\n  pull_request_target:\n    types: [opened]\n", True),
        ("# no usamos pull_request_target\non: [push]\n", False),
        (
            "on: [pull_request]\njobs:\n  x:\n"
            "    if: github.event_name != 'pull_request_target'\n",
            False,
        ),
        ("on: [pull_request_target\n", True),  # no se lee: cuenta
    ],
    ids=["texto", "lista", "mapa", "comentario", "if", "roto"],
)
def test_solo_cuentan_los_disparadores_de_otro_workflow(
    raiz: Path, texto: str, cuenta: bool
) -> None:
    (raiz / ".github" / "workflows" / "otro.yml").write_text(texto, encoding="utf-8")
    doble = FakeGitHub(REPO)
    doble.add_policy()
    assert (_paso(raiz, doble).state == "manual") is cuenta


def test_una_sin_destino_que_restringe_cubre_revisar(raiz: Path) -> None:
    """Sin include es todos los workflows (/code-review)."""
    doble = FakeGitHub(REPO)
    doble.add_policy()
    sin_destino = doble.add_policy("sin-destino", events=["push"])
    sin_destino["conditions"] = {}
    paso = _paso(raiz, doble)
    assert (
        paso.state == "manual" and "«sin-destino» restringe los eventos" in paso.detail
    )


def test_una_de_nivel_superior_desactivada_no_se_lee(raiz: Path) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy()
    politica = doble.add_policy("vieja-org", include=["~ALL"], events=["push"])
    politica |= {
        "source_type": "Organization",
        "source": "ejemplo",
        "enforcement": "disabled",
    }
    politica["_links"]["self"]["href"] = (
        "https://api.github.com/orgs/ejemplo/actions/policies/9"
    )
    doble.fail(403, method="GET", path="orgs/ejemplo/actions/policies/9")
    assert _paso(raiz, doble).state == "ok"
    assert not any(c.path.startswith("orgs/") for c in doble.calls)


@pytest.mark.parametrize("estado", [500, 502])
def test_un_fallo_del_servidor_en_una_de_arriba_es_un_error(
    raiz: Path, estado: int
) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy()
    politica = doble.add_policy("de-la-org", include=["~ALL"], events=["push"])
    politica |= {"source_type": "Organization", "source": "ejemplo"}
    politica["_links"]["self"]["href"] = (
        "https://api.github.com/orgs/ejemplo/actions/policies/1"
    )
    doble.fail(estado, method="GET", path="orgs/ejemplo/actions/policies/1", times=None)
    assert _paso(raiz, doble).state == "error"


def test_un_404_en_el_detalle_de_una_del_repo_es_un_error(raiz: Path) -> None:
    doble = FakeGitHub(REPO)
    politica = doble.add_policy()
    doble.fail(
        404, method="GET", path=f"repos/{REPO}/actions/policies/{politica['id']}"
    )
    assert _paso(raiz, doble).state == "error"


def test_un_detalle_de_arriba_que_no_es_un_objeto_es_ilegible(raiz: Path) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy()
    politica = doble.add_policy("lista", include=["~ALL"], events=["push"])
    politica |= {"source_type": "Organization", "source": "ejemplo"}
    politica["_links"]["self"]["href"] = (
        "https://api.github.com/orgs/ejemplo/actions/policies/7"
    )
    doble.fail(
        200, method="GET", path="orgs/ejemplo/actions/policies/7", body=[{"id": 7}]
    )
    paso = _paso(raiz, doble)
    assert paso.state == "manual" and "«lista» (ejemplo)" in paso.detail


# ── Con politica.yml (T-09) ─────────────────────────────────────────────────

POLITICA = ".github/workflows/politica.yml"
LOS_DOS = [REVISAR, POLITICA]


def _paso_de(raiz: Path, doble: FakeGitHub, necesarios: list[str]) -> Step:
    cliente = GitHub(doble, sleep=doble.sleeps.append, read_only=True)
    return actions_policy.policy_step(raiz, _config(), cliente, necesarios)


@pytest.fixture
def con_politica(raiz: Path) -> Path:
    (raiz / POLITICA).write_text(
        "on:\n  pull_request_target:\n    types: [labeled]\n", encoding="utf-8"
    )
    return raiz


def test_una_politica_con_los_dos_ficheros_da_verde(con_politica: Path) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy(include=LOS_DOS)
    paso = _paso_de(con_politica, doble, LOS_DOS)
    assert paso.state == "ok"
    assert POLITICA in paso.detail


def test_una_politica_para_cada_fichero_tambien(con_politica: Path) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy("revisar", include=[REVISAR])
    doble.add_policy("politica", include=[POLITICA])
    assert _paso_de(con_politica, doble, LOS_DOS).state == "ok"


def test_la_de_t08_sola_no_cubre_politica(con_politica: Path) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy(include=[REVISAR])
    paso = _paso_de(con_politica, doble, LOS_DOS)
    assert paso.state == "manual"
    assert f"permite pull_request_target a {POLITICA}" in paso.detail
    assert any(REVISAR in p and POLITICA in p for p in paso.lists["pasos"])


@pytest.mark.parametrize(
    "incluye",
    [[*LOS_DOS, ".github/workflows/ci.yml"], [".github/workflows/*.yml"], ["~ALL"]],
    ids=["un-tercero", "glob", "todos"],
)
def test_mas_alla_de_los_dos_ficheros_queda_en_manual(
    con_politica: Path, incluye: list[str]
) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy(include=incluye)
    paso = _paso_de(con_politica, doble, LOS_DOS)
    assert paso.state == "manual"
    assert f"a más que {REVISAR} y {POLITICA}" in paso.detail


def test_politica_yml_no_cuenta_como_otro_workflow_con_el_evento(
    con_politica: Path,
) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy(include=LOS_DOS)
    assert _paso_de(con_politica, doble, [REVISAR]).state == "ok"


def test_una_que_restringe_los_eventos_de_politica_queda_en_manual(
    con_politica: Path,
) -> None:
    doble = FakeGitHub(REPO)
    doble.add_policy(include=LOS_DOS)
    doble.add_policy("solo-push", include=[POLITICA], events=["push"])
    paso = _paso_de(con_politica, doble, LOS_DOS)
    assert paso.state == "manual"
    assert f"restringe los eventos de {POLITICA}" in paso.detail
