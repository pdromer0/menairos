"""La marca de lanzamiento: qué ejecución lanzó un intento y si sigue viva (T-13).

hito-1.md 3.3: el repaso mira que cada ``en-curso`` tenga una ejecución viva y
relanza la que murió. Los comentarios y las ejecuciones están en el doble de
GitHub. Datos sintéticos.
"""

from datetime import UTC, datetime
from typing import Any

import pytest
from doble_github import APP_BOT, IMPOSTOR_BOT, FakeGitHub

from menairos import app_comments as ac
from menairos import launches
from menairos.github import GitHub, GitHubError

REPO = "ejemplo/ejemplo"
CABEZA = "c" * 40
OTRA = "d" * 40


def marca(
    doble: FakeGitHub,
    numero: int,
    intento: int,
    ejecucion: int,
    *,
    papel: str = "implementar",
    cabeza: str | None = None,
    autor: dict[str, Any] = APP_BOT,
    creado: str = "2026-12-09T10:00:00Z",
    tarea: str = "T-01",
) -> dict[str, Any]:
    cuerpo = launches.launch_comment(
        1,
        tarea,
        papel,
        intento,
        ejecucion,
        launches.run_url(REPO, ejecucion),
        cabeza,
    )
    return doble.add_comment(numero, cuerpo, autor, created_at=creado)


def resultado(
    doble: FakeGitHub,
    numero: int,
    intento: int,
    ejecucion: int,
    tipo: str = "fallo",
    papel: str = "implementar",
) -> None:
    mark = ac.Mark(tipo, 1, "T-01", papel, intento, ejecucion, "0" * 16)
    doble.add_comment(
        numero,
        f"{mark.text}\n- Motivo: `sin-salida`\n",
        APP_BOT,
        created_at="2026-12-09T11:00:00Z",
    )


def sesion(
    doble: FakeGitHub,
    ejecucion: int,
    llamador: str = "sesion",
    *,
    pasos: bool = True,
    conclusion: str | None = "failure",
) -> None:
    doble.run_jobs.setdefault(ejecucion, []).append(
        {
            "id": ejecucion * 10 + len(doble.run_jobs.get(ejecucion, [])),
            "name": f"{llamador} / sesion",
            "status": "completed",
            "conclusion": conclusion,
            "started_at": "2026-12-09T10:01:00Z",
            "run_attempt": 1,
            "steps": [{"name": "Set up job", "status": "completed"}] if pasos else [],
        }
    )


@pytest.fixture
def issue(doble_github: FakeGitHub) -> int:
    return doble_github.add_issue("Una tarea", "x", ())["number"]


def lector(doble: FakeGitHub) -> GitHub:
    return GitHub(doble, read_only=True)


# --- La marca


def test_la_marca_se_lee_con_su_ejecucion_e_intento(
    doble_github: FakeGitHub, issue: int
) -> None:
    marca(doble_github, issue, 2, 501)
    marca(doble_github, issue, 1, 500, creado="2026-12-09T09:00:00Z")
    leidas = launches.launches(
        doble_github.comments[issue], milestone=1, task="T-01", role="implementar"
    )
    assert [(m.attempt, m.run) for m in leidas] == [(1, 500), (2, 501)]
    assert leidas[0].when == datetime(2026, 12, 9, 9, tzinfo=UTC)


def test_solo_cuenta_la_de_la_app_de_la_tarea_y_el_papel(
    doble_github: FakeGitHub, issue: int
) -> None:
    marca(doble_github, issue, 1, 500, autor=IMPOSTOR_BOT)
    marca(doble_github, issue, 1, 501, tarea="T-02")
    marca(doble_github, issue, 1, 502, papel="revisar", cabeza=CABEZA)
    assert (
        launches.launches(
            doble_github.comments[issue], milestone=1, task="T-01", role="implementar"
        )
        == []
    )


def test_una_marca_con_otra_huella_no_se_salta(
    doble_github: FakeGitHub, issue: int
) -> None:
    comentario = marca(doble_github, issue, 1, 500, papel="revisar", cabeza=CABEZA)
    comentario["body"] = comentario["body"].replace(CABEZA, OTRA)
    with pytest.raises(launches.LaunchError, match="huella"):
        launches.launches(
            doble_github.comments[issue], milestone=1, task="T-01", role="revisar"
        )


def test_la_de_revisar_lleva_la_cabeza_y_las_demas_no() -> None:
    with pytest.raises(ValueError, match="cabeza"):
        launches.launch_comment(1, "T-01", "revisar", 1, 5, "u")
    with pytest.raises(ValueError, match="cabeza"):
        launches.launch_comment(1, "T-01", "implementar", 1, 5, "u", CABEZA)
    with pytest.raises(ValueError, match="corregir"):
        launches.launch_comment(1, "T-01", "corregir", 1, 5, "u")
    texto = launches.launch_comment(1, "cierre", "cerrar", 3, 5, "u")
    assert ac.read_mark(texto) == ac.Mark(
        "lanzamiento",
        1,
        "cierre",
        "cerrar",
        3,
        5,
        launches.digest("cerrar", 3, 5, None),
    )


def test_el_siguiente_intento_mira_comentarios_y_marcas(
    doble_github: FakeGitHub, issue: int
) -> None:
    resultado(doble_github, issue, 1, 500)
    marca(doble_github, issue, 2, 501)
    marca(doble_github, issue, 9, 600, papel="revisar", cabeza=CABEZA)
    assert (
        launches.next_attempt(
            doble_github.comments[issue], milestone=1, task="T-01", role="implementar"
        )
        == 3
    )
    assert launches.next_attempt([], milestone=1, task="T-01", role="implementar") == 1


# --- Viva o muerta


def test_viva_mientras_su_ejecucion_no_acaba(doble_github: FakeGitHub) -> None:
    doble_github.runs[500] = "in_progress"
    doble_github.runs[501] = "queued"
    doble_github.runs[502] = "completed"
    cliente = lector(doble_github)
    assert launches.alive(cliente, REPO, 500)
    assert launches.alive(cliente, REPO, 501)
    assert not launches.alive(cliente, REPO, 502)
    assert not launches.alive(cliente, REPO, 503)  # 404: ya no está


@pytest.mark.parametrize(
    ("llamador", "pasos", "conclusion", "arranco"),
    [
        ("sesion", True, "failure", True),
        ("sesion", True, "cancelled", True),
        ("sesion", False, "cancelled", False),  # cancelada antes de un runner
        ("sesion", True, "skipped", False),
        ("revision", True, "failure", False),  # el job de otro papel
    ],
)
def test_una_sesion_arranco_si_su_job_tiene_pasos(
    doble_github: FakeGitHub, llamador: str, pasos: bool, conclusion: str, arranco: bool
) -> None:
    sesion(doble_github, 500, llamador, pasos=pasos, conclusion=conclusion)
    assert (
        launches.started_session(lector(doble_github), REPO, 500, "sesion") is arranco
    )


def test_sin_jobs_ni_ejecucion_no_arranco(doble_github: FakeGitHub) -> None:
    assert not launches.started_session(lector(doble_github), REPO, 999, "sesion")
    llamada = doble_github.calls[-1]
    assert llamada.query.get("filter") == "all"


# --- Lo que dicen los lanzamientos


def test_un_lanzamiento_muerto_con_sesion_y_sin_comentario_es_un_intento_perdido(
    doble_github: FakeGitHub, issue: int
) -> None:
    marca(doble_github, issue, 1, 500)
    doble_github.runs[500] = "completed"
    sesion(doble_github, 500)
    estado = launches.status(
        lector(doble_github),
        REPO,
        doble_github.comments[issue],
        milestone=1,
        task="T-01",
        role="implementar",
    )
    assert estado.alive is None
    assert [m.run for m in estado.lost] == [500]
    assert estado.launched


def test_sin_sesion_no_es_un_intento(doble_github: FakeGitHub, issue: int) -> None:
    """El tope diario o un preparar caído: la ejecución no arrancó la sesión."""
    marca(doble_github, issue, 1, 500)
    doble_github.runs[500] = "completed"
    sesion(doble_github, 500, pasos=False, conclusion="skipped")
    estado = launches.status(
        lector(doble_github),
        REPO,
        doble_github.comments[issue],
        milestone=1,
        task="T-01",
        role="implementar",
    )
    assert estado.lost == ()


def test_con_comentario_de_su_ejecucion_no_es_perdido(
    doble_github: FakeGitHub, issue: int
) -> None:
    marca(doble_github, issue, 1, 500)
    resultado(doble_github, issue, 1, 500)
    doble_github.runs[500] = "completed"
    sesion(doble_github, 500)
    estado = launches.status(
        lector(doble_github),
        REPO,
        doble_github.comments[issue],
        milestone=1,
        task="T-01",
        role="implementar",
    )
    assert estado.lost == ()


def test_la_viva_es_la_mas_reciente_y_los_de_antes_de_la_ventana_no_cuentan(
    doble_github: FakeGitHub, issue: int
) -> None:
    marca(doble_github, issue, 1, 500, creado="2026-12-09T08:00:00Z")
    marca(doble_github, issue, 2, 501, creado="2026-12-09T09:00:00Z")
    marca(doble_github, issue, 3, 502, creado="2026-12-09T10:00:00Z")
    for ejecucion in (500, 501):
        doble_github.runs[ejecucion] = "completed"
        sesion(doble_github, ejecucion)
    doble_github.runs[502] = "in_progress"
    estado = launches.status(
        lector(doble_github),
        REPO,
        doble_github.comments[issue],
        milestone=1,
        task="T-01",
        role="implementar",
        since=datetime(2026, 12, 9, 8, 30, tzinfo=UTC),
    )
    assert estado.alive is not None and estado.alive.run == 502
    assert [m.run for m in estado.lost] == [501]


def test_con_cabeza_solo_cuentan_los_de_esa_cabeza(
    doble_github: FakeGitHub, issue: int
) -> None:
    marca(doble_github, issue, 1, 500, papel="revisar", cabeza=OTRA)
    marca(doble_github, issue, 1, 501, papel="revisar", cabeza=CABEZA)
    for ejecucion in (500, 501):
        doble_github.runs[ejecucion] = "completed"
        sesion(doble_github, ejecucion, "revision")
    estado = launches.status(
        lector(doble_github),
        REPO,
        doble_github.comments[issue],
        milestone=1,
        task="T-01",
        role="revisar",
        head=CABEZA,
    )
    assert [m.run for m in estado.lost] == [501]


# --- La escritura


def test_escribe_la_marca_y_la_relee(doble_github: FakeGitHub, issue: int) -> None:
    doble_github.writer = APP_BOT
    hecha = launches.write(
        GitHub(doble_github),
        REPO,
        issue,
        milestone=1,
        task="T-01",
        role="implementar",
        attempt=2,
        run=700,
    )
    assert (hecha.attempt, hecha.run) == (2, 700)
    metodos = [c.method for c in doble_github.calls]
    assert metodos[-1] == "GET" and "POST" in metodos


def test_no_la_repite_si_ya_esta(doble_github: FakeGitHub, issue: int) -> None:
    marca(doble_github, issue, 2, 700)
    doble_github.writer = APP_BOT
    launches.write(
        GitHub(doble_github),
        REPO,
        issue,
        milestone=1,
        task="T-01",
        role="implementar",
        attempt=2,
        run=700,
    )
    assert not doble_github.calls_to("POST", rf"repos/{REPO}/issues/{issue}/comments")


def test_si_no_se_ve_tras_escribirla_no_se_lanza(
    doble_github: FakeGitHub, issue: int
) -> None:
    """Sin la App como autor, la lista nunca la muestra: falla cerrado."""
    with pytest.raises(launches.LaunchError, match="no se ve"):
        launches.write(
            GitHub(doble_github),
            REPO,
            issue,
            milestone=1,
            task="T-01",
            role="implementar",
            attempt=1,
            run=700,
        )


def test_un_error_de_github_al_mirar_la_ejecucion_se_propaga(
    doble_github: FakeGitHub,
) -> None:
    doble_github.fail(
        403, method="GET", path=f"repos/{REPO}/actions/runs/500", times=None
    )
    with pytest.raises(GitHubError):
        launches.alive(lector(doble_github), REPO, 500)
