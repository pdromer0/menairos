"""El despertar tras una fusión en main (#193): qué jobs de fusión lanza.

Con el proyecto de los tests de ``politica`` (``main`` sacado, la rama del PR
solo como commits y el PR #2 de la App) y la fusión de verdad: un PR que una
fusión en main deja atrasado o en conflicto se despierta sin esperar al repaso.
El reparto entre fusiones y la corrección, con un doble de la fusión.
"""

from pathlib import Path
from typing import Any

import pytest
from ayuda_politica import Proyecto
from ayuda_publicar import REPO
from doble_github import APP_BOT, FakeGitHub

from menairos import cli, pr_merge, pr_rounds, pr_wake
from menairos.environment.github_apps import (
    ACTIONS_APP_ID,
    APP_ID,
    CODE_SCANNING_APP_ID,
)
from menairos.github import GitHub

ORIGEN = {
    "ci": {"id": ACTIONS_APP_ID, "slug": "github-actions"},
    "revision": {"id": APP_ID, "slug": "menairos-agente"},
    "politica": {"id": APP_ID, "slug": "menairos-agente"},
    "CodeQL": {"id": CODE_SCANNING_APP_ID, "slug": "github-advanced-security"},
}


@pytest.fixture
def p(tmp_path: Path, doble_github: FakeGitHub) -> Proyecto:
    proyecto = Proyecto(tmp_path / "proyecto", doble_github)
    for nombre, app in ORIGEN.items():
        doble_github.add_check(nombre, "success", sha=proyecto.cabeza, app=app)
    return proyecto


def despierta(
    p: Proyecto, esperas: list[float] | None = None, **opciones: Any
) -> pr_wake.Wake:
    """``pr_wake.decide`` con un token de lectura; ``esperas`` apunta las pausas."""
    apuntadas = esperas if esperas is not None else []
    cliente = GitHub(p.doble, read_only=True, sleep=apuntadas.append)
    return pr_wake.decide(p.raiz, REPO, client=cliente, **opciones)


def test_el_pr_atrasado_por_una_fusion_se_actualiza(p: Proyecto) -> None:
    p.avanza_main()
    hecho = despierta(p)
    assert [(c.pr, c.head, c.action) for c in hecho.merges] == [
        (p.pr, p.cabeza, "actualizar")
    ]
    assert hecho.correction is None


def test_el_pr_en_conflicto_por_una_fusion_pasa_a_corregir(p: Proyecto) -> None:
    p.avanza_main("b.txt")  # main crea el mismo fichero que la rama: conflicto
    p.pull["mergeable"] = False
    hecho = despierta(p)
    assert hecho.correction == pr_wake.Candidate(
        p.pr, p.cabeza, "corregir", "en-conflicto"
    )
    assert hecho.merges == ()
    # Con el evento del fino: la corrección puede lanzar su sesión.
    assert pr_wake.EVENT in pr_rounds.SESSION_EVENTS
    assert pr_wake.NO_SESSION not in pr_rounds.SESSION_EVENTS


def test_al_dia_y_esperando_no_lanza_nada(p: Proyecto) -> None:
    p.doble.check_runs.clear()
    hecho = despierta(p)
    assert hecho == pr_wake.Wake()


def test_mientras_mergeable_es_desconocido_relee(p: Proyecto) -> None:
    p.avanza_main("b.txt")
    p.pull["mergeable"] = None
    esperas: list[float] = []

    def espera(segundos: float) -> None:
        esperas.append(segundos)
        if len(esperas) == 2:
            p.pull["mergeable"] = False  # GitHub acabó de calcularlo

    cliente = GitHub(p.doble, read_only=True, sleep=espera)
    hecho = pr_wake.decide(p.raiz, REPO, client=cliente)
    assert esperas == list(pr_wake.WAITS[:2])
    assert hecho.correction is not None and hecho.correction.reason == "en-conflicto"
    assert hecho.waiting == ()


def test_si_sigue_desconocido_decide_igual_tras_las_esperas(p: Proyecto) -> None:
    p.avanza_main()
    p.pull["mergeable"] = None
    esperas: list[float] = []
    hecho = despierta(p, esperas)
    assert esperas == list(pr_wake.WAITS)
    assert sum(esperas) == 65
    # Puede dar con un conflicto: va al job que puede lanzar la sesión.
    assert hecho.correction == pr_wake.Candidate(
        p.pr, p.cabeza, "actualizar", "desfasada"
    )
    assert hecho.merges == ()
    assert any("aún no sabe" in linea for linea in hecho.waiting)


def test_solo_los_pr_abiertos_de_la_app(p: Proyecto) -> None:
    p.avanza_main()
    p.doble.add_pull("feat/ajena", "PR")  # del dueño, no de la App
    p.doble.add_pull("feat/cerrada", "PR", author=APP_BOT, state="closed")
    p.doble.add_pull("feat/fork", "PR", author=APP_BOT, head_repo="otro/otro")
    assert pr_wake.open_pulls(GitHub(p.doble, read_only=True), REPO) == [p.pr]
    assert [c.pr for c in despierta(p).merges] == [p.pr]


class Fusion:
    """El doble de ``pr_merge.decide``: lo que decide para cada PR."""

    def __init__(self) -> None:
        self.decisiones: dict[int, pr_merge.Decision] = {}
        self.eventos: list[str | None] = []

    def __call__(
        self, root: Path, repo: str, number: int, **opciones: Any
    ) -> pr_merge.Decision:
        self.eventos.append(opciones.get("event"))
        return self.decisiones[number]

    def pon(self, pr: int, accion: str, motivo: str, **extra: Any) -> None:
        sha = None if motivo == "pr-cerrado" else f"{pr:040x}"
        self.decisiones[pr] = pr_merge.Decision(
            accion, motivo, pr, sha, "f" * 40, **extra
        )


def test_una_correccion_por_despertar_y_las_demas_fusiones(
    p: Proyecto, doble_github: FakeGitHub
) -> None:
    otros = [
        doble_github.add_pull(f"feat/h1-{n}", "PR", author=APP_BOT)["number"]
        for n in range(4)
    ]
    fusion = Fusion()
    fusion.pon(p.pr, "corregir", "en-conflicto")
    fusion.pon(otros[0], "corregir", "cambios-pedidos")
    fusion.pon(otros[1], "relanzar", "check-ausente")
    fusion.pon(otros[2], "nada", "esperando")
    fusion.pon(otros[3], "nada", "esperando", kept=pr_merge.Kept("a" * 40, "success"))
    hecho = despierta(p, pull_decider=fusion)
    assert hecho.correction is not None and hecho.correction.pr == p.pr
    assert [(c.pr, c.action) for c in hecho.merges] == [
        (otros[1], "relanzar"),
        (otros[3], "nada"),
    ]
    assert any(f"#{otros[0]}: su corrección espera" in w for w in hecho.waiting)
    assert set(fusion.eventos) == {pr_wake.EVENT}


def test_una_actualizacion_a_ciegas_no_quita_el_sitio_a_una_correccion(
    p: Proyecto, doble_github: FakeGitHub
) -> None:
    otro = doble_github.add_pull("feat/h1-otro", "PR", author=APP_BOT)["number"]
    p.pull["mergeable"] = None  # el primero, sin saberse tras las esperas
    fusion = Fusion()
    fusion.pon(p.pr, "actualizar", "desfasada")
    fusion.pon(otro, "corregir", "en-conflicto")
    hecho = despierta(p, pull_decider=fusion)
    assert hecho.correction is not None and hecho.correction.pr == otro
    assert [(c.pr, c.action) for c in hecho.merges] == [(p.pr, "actualizar")]


def test_la_cli_solo_con_el_repo_del_proyecto(
    p: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo = cli.main(["despertar", "--repo", "otro/otro", "--raiz", str(p.raiz)])
    assert codigo == 2
    assert "no es el proyecto de menairos.toml" in capsys.readouterr().err


def test_el_json_de_lo_que_lanza(p: Proyecto) -> None:
    p.avanza_main()
    assert despierta(p).as_json() == {
        "fusiones": [
            {
                "pr": p.pr,
                "sha": p.cabeza,
                "accion": "actualizar",
                "motivo": "desfasada",
            }
        ],
        "correccion": None,
        "espera": [],
    }
