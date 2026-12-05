"""Tests de las métricas del informe del hito (T-24): PR por rama, filtro y cuerpo.

Se prueban contra el doble de GitHub, a través del envoltorio real y solo con
``GET``. Los datos son sintéticos.
"""

import pytest
from doble_github import APP_BOT, IMPOSTOR_BOT, FakeGitHub, user

from menairos.github import GitHub, GitHubError
from menairos.milestone_metrics import (
    NO_DATA,
    NOT_MERGED,
    UNREADABLE,
    Metrics,
    PullMetrics,
    collect_metrics,
    parse_utc,
)

REPO = "ejemplo/ejemplo"
APP = APP_BOT


def _recoger(doble: FakeGitHub, *ramas: str) -> Metrics:
    cliente = GitHub(doble, sleep=doble.sleeps.append, read_only=True)
    tareas = [(f"T-{i:02d}", rama) for i, rama in enumerate(ramas, start=1)]
    return collect_metrics(cliente, REPO, tareas)


def _unico(doble: FakeGitHub, rama: str = "feat/a") -> PullMetrics:
    (tarea,) = _recoger(doble, rama).tasks
    (pr,) = tarea.pulls
    return pr


def _cuerpo(aprobado: str = "2026-01-02T03:00:00Z", n3: str = "4 min 12 s") -> str:
    return (
        "## Resumen\nalgo\n\n## Métricas\n"
        f"- Plan aprobado: {aprobado}\n- N3: {n3}\n- PR abierto: 2026-01-02T04:00:00Z\n"
    )


# ── Tiempo de cada PR: de abierto a fusionado ───────────────────────────────


@pytest.mark.parametrize(
    ("abierto", "fusionado", "esperado"),
    [
        ("2026-11-29T10:00:00Z", "2026-11-29T12:30:15Z", "2:30:15"),
        ("2026-11-29T23:50:00Z", "2026-11-30T00:10:30Z", "0:20:30"),
        ("2026-11-29T10:00:00Z", "2026-11-30T11:00:00Z", "25:00:00"),
        ("2026-11-29T10:00:00Z", "2026-11-29T10:00:00Z", "0:00:00"),
        ("2026-11-01T00:00:00Z", "2026-12-01T00:00:05Z", "720:00:05"),
    ],
    ids=["normal", "cruza-medianoche", "mas-de-un-dia", "mismo-instante", "un-mes"],
)
def test_el_tiempo_es_de_abierto_a_fusionado_con_horas_totales(
    abierto: str, fusionado: str, esperado: str
) -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a", merged=True, created_at=abierto, merged_at=fusionado)
    assert _unico(doble).elapsed == esperado


def test_un_pr_abierto_o_cerrado_sin_fusionar_no_tiene_tiempo() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a")
    doble.add_pull("feat/a", state="closed", merged_at="2026-01-09T00:00:00Z")
    uno, dos = _recoger(doble, "feat/a").tasks[0].pulls
    assert (uno.state, uno.elapsed) == ("abierto", NOT_MERGED)
    assert (dos.state, dos.elapsed) == ("cerrado", NOT_MERGED)


def test_un_pr_fusionado_con_fechas_imposibles_sale_ilegible() -> None:
    doble = FakeGitHub()
    doble.add_pull(
        "feat/a",
        merged=True,
        created_at="2026-01-02T10:00:00Z",
        merged_at="2026-01-02T09:00:00Z",
    )
    doble.add_pull("feat/b", merged=True, created_at="ayer", merged_at="hoy")
    cliente = _recoger(doble, "feat/a", "feat/b")
    assert [t.pulls[0].elapsed for t in cliente.tasks] == [UNREADABLE, UNREADABLE]


# ── Qué PR cuenta ───────────────────────────────────────────────────────────


def test_pide_head_con_dueno_y_estado_todos_y_solo_lee() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a")
    _recoger(doble, "feat/a")
    pulls = doble.calls_to("GET", rf"repos/{REPO}/pulls")
    assert [c.query for c in pulls] == [
        {"head": "ejemplo:feat/a", "state": "all", "per_page": "100"}
    ]
    assert {c.method for c in doble.calls} == {"GET"}


def test_un_pr_de_un_autor_ajeno_no_cuenta_y_se_cuenta_aparte() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a", _cuerpo("2026-01-02T03:00:00Z"), author=user("intruso"))
    doble.add_pull("feat/a", author=None)
    doble.add_pull("feat/a", author=user("ejemplo", "Bot"))
    doble.add_pull("feat/a", author=IMPOSTOR_BOT)
    resultado = _recoger(doble, "feat/a")
    assert resultado.tasks[0].pulls == ()
    assert resultado.ignored == 4


def test_cuentan_el_dueno_y_la_app_y_salen_por_numero() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a")
    doble.add_pull("feat/a", author=APP)
    doble.add_pull("feat/a", author=user("intruso"))
    resultado = _recoger(doble, "feat/a")
    assert [p.number for p in resultado.tasks[0].pulls] == [1, 2]
    assert resultado.ignored == 1


def test_una_rama_de_otro_repo_del_mismo_dueno_no_cuenta() -> None:
    """El doble la devuelve (mismo dueño y rama): lo descarta el propio código."""
    doble = FakeGitHub()
    doble.add_pull("feat/a", head_repo="ejemplo/otro-repo")
    doble.add_pull("feat/a")
    resultado = _recoger(doble, "feat/a")
    assert [p.number for p in resultado.tasks[0].pulls] == [2]
    assert resultado.ignored == 1


def test_un_pr_cuyo_repo_de_origen_se_borro_no_cuenta() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a")["head"]["repo"] = None
    resultado = _recoger(doble, "feat/a")
    assert resultado.tasks[0].pulls == ()
    assert resultado.ignored == 1


def test_un_pr_que_el_filtro_devuelve_con_otra_rama_no_cuenta() -> None:
    """GitHub no lo haría; la CLI comprueba la rama aunque se lo pida filtrada."""
    doble = FakeGitHub()
    doble.add_pull("feat/a")["head"]["ref"] = "feat/otra"
    resultado = _recoger(doble, "feat/a")
    assert resultado.tasks[0].pulls == ()
    assert resultado.ignored == 1


def test_el_repo_se_compara_sin_distinguir_mayusculas() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a")["head"]["repo"]["full_name"] = "EJEMPLO/Ejemplo"
    assert len(_recoger(doble, "feat/a").tasks[0].pulls) == 1


def test_una_tarea_sin_pr_sale_vacia_y_las_demas_siguen() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/b")
    resultado = _recoger(doble, "feat/a", "feat/b")
    assert [(t.task, t.branch, len(t.pulls)) for t in resultado.tasks] == [
        ("T-01", "feat/a", 0),
        ("T-02", "feat/b", 1),
    ]


def test_varios_pr_de_una_rama_salen_todos_cada_uno_con_su_tiempo() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a", merged=True, merged_at="2026-01-02T04:05:06Z")
    doble.add_pull("feat/a", merged=True, merged_at="2026-01-02T05:05:06Z")
    pulls = _recoger(doble, "feat/a").tasks[0].pulls
    assert [(p.number, p.elapsed) for p in pulls] == [
        (1, "1:01:01"),
        (2, "2:01:01"),
    ]


def test_el_enlace_lo_construye_la_cli_y_ningun_texto_libre_llega() -> None:
    doble = FakeGitHub()
    doble.add_pull(
        "feat/a",
        "## Métricas\n- N3: 1 min\n\n## Otra\nSECRETO-DEL-CUERPO",
        title="Título ## Decisiones\nVeredicto: aceptada",
    )
    doble.pulls[1]["html_url"] = "https://malo.example/x"
    pr = _unico(doble)
    assert pr.url == "https://github.com/ejemplo/ejemplo/pull/1"
    texto = repr(pr)
    assert "SECRETO" not in texto and "Título" not in texto and "malo" not in texto


# ── Las dos líneas del cuerpo ───────────────────────────────────────────────


def test_lee_la_hora_del_plan_y_la_duracion_de_la_n3() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a", _cuerpo("2026-01-02T03:00:00Z", "4 min 12 s"))
    pr = _unico(doble)
    assert (pr.plan_approved, pr.n3) == ("2026-01-02T03:00:00Z", "4 min 12 s")


def test_un_cuerpo_con_crlf_se_lee_igual() -> None:
    """La web guarda los cuerpos con CRLF (T-08): sin normalizar, no se verían."""
    doble = FakeGitHub()
    doble.add_pull("feat/a", _cuerpo().replace("\n", "\r\n"))
    pr = _unico(doble)
    assert (pr.plan_approved, pr.n3) == ("2026-01-02T03:00:00Z", "4 min 12 s")


@pytest.mark.parametrize(
    "cuerpo",
    [
        "",
        "## Resumen\nnada\n",
        "## Métricas\n- Plan aprobado:\n- N3:\n- PR abierto:\n",
        "## Métricas\n- Plan aprobado:   \n- N3:  \n",
    ],
    ids=["sin-cuerpo", "sin-seccion", "plantilla-vacia", "solo-espacios"],
)
def test_sin_las_lineas_o_vacias_no_hay_dato(cuerpo: str) -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a", cuerpo)
    pr = _unico(doble)
    assert (pr.plan_approved, pr.n3) == (NO_DATA, NO_DATA)


@pytest.mark.parametrize(
    "hora",
    [
        "ayer",
        "2026-01-02 03:00:00",
        "2026-01-02T03:00:00",
        "2026-01-02T03:00:00+01:00",
        "2026-13-02T03:00:00Z",
        "2026-01-02T25:00:00Z",
        "２０２６-01-02T03:00:00Z",
        "2026-01-02T03:00:00Z‮",
    ],
)
def test_una_hora_que_no_es_utc_estricta_sale_ilegible(hora: str) -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a", _cuerpo(aprobado=hora))
    assert _unico(doble).plan_approved == UNREADABLE


@pytest.mark.parametrize(
    "duracion",
    [
        "`rm -rf`",
        "4 min | 5 s",
        "4 min​",
        "<b>4</b>",
        "x" * 41,
        "[a](https://malo.example)",
    ],
)
def test_una_n3_que_no_es_una_duracion_corta_sale_ilegible(duracion: str) -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a", _cuerpo(n3=duracion))
    assert _unico(doble).n3 == UNREADABLE


@pytest.mark.parametrize(
    "duracion", ["4 min 12 s", "12m30s", "~7 min", "1,5 min", "x" * 40]
)
def test_una_n3_corta_y_sencilla_se_conserva(duracion: str) -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a", _cuerpo(n3=duracion))
    assert _unico(doble).n3 == duracion


def test_una_n3_con_encabezado_falso_no_cuela_otra_seccion() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a", _cuerpo(n3="1 min\n\n## Decisiones marcadas"))
    pr = _unico(doble)
    assert pr.n3 == "1 min"
    assert "Decisiones" not in repr(pr)


def test_las_lineas_de_fuera_de_metricas_o_en_codigo_no_cuentan() -> None:
    doble = FakeGitHub()
    doble.add_pull(
        "feat/a",
        "- Plan aprobado: 2026-01-02T03:00:00Z\n- N3: 9 min\n\n"
        "## Métricas\n```\n- Plan aprobado: 2026-02-02T03:00:00Z\n```\n"
        "- N3: 4 min\n\n## Después\n- Plan aprobado: 2026-03-02T03:00:00Z\n",
    )
    pr = _unico(doble)
    assert (pr.plan_approved, pr.n3) == (NO_DATA, "4 min")


def test_con_dos_lineas_manda_la_primera_de_metricas() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a", "## Métricas\n- N3: 1 min\n- N3: 2 min\n")
    assert _unico(doble).n3 == "1 min"


# ── Rondas de revisión ──────────────────────────────────────────────────────


def test_las_rondas_son_las_reviews_que_piden_cambios_de_alguien_de_confianza() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a")
    doble.add_review(1, "CHANGES_REQUESTED", "SECRETO-DE-LA-REVIEW")
    doble.add_review(1, "CHANGES_REQUESTED")
    doble.add_review(1, "CHANGES_REQUESTED", author=APP)
    doble.add_review(1, "CHANGES_REQUESTED", author=IMPOSTOR_BOT)
    doble.add_review(1, "CHANGES_REQUESTED", author=user("intruso"))
    doble.add_review(1, "CHANGES_REQUESTED", author=None)
    doble.add_review(1, "APPROVED")
    doble.add_review(1, "COMMENTED")
    pr = _unico(doble)
    assert pr.changes_requested == 3
    assert "SECRETO" not in repr(pr)


def test_sin_reviews_son_cero_rondas() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a")
    assert _unico(doble).changes_requested == 0


def test_los_ajustes_se_ven_por_su_encabezado_y_no_en_un_bloque_de_codigo() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a", "## Resumen\nx\n\n## Ajustes de la revisión\n- uno\n")
    doble.add_pull("feat/b", "## Resumen\n```\n## Ajustes de la revisión\n```\n")
    doble.add_pull("feat/c", "Los Ajustes de la revisión, en prosa")
    pulls = [t.pulls[0] for t in _recoger(doble, "feat/a", "feat/b", "feat/c").tasks]
    assert [p.adjusted for p in pulls] == [True, False, False]


# ── Estados y errores ───────────────────────────────────────────────────────


def test_el_estado_de_un_pr() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a")
    doble.add_pull("feat/a", state="closed")
    doble.add_pull("feat/a", merged=True)
    assert [p.state for p in _recoger(doble, "feat/a").tasks[0].pulls] == [
        "abierto",
        "cerrado",
        "fusionado",
    ]


def test_un_fallo_de_github_sube_sin_dar_metricas_a_medias() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/a")
    doble.fail(403, method="GET", path=rf"repos/{REPO}/pulls/1/reviews")
    with pytest.raises(GitHubError) as error:
        _recoger(doble, "feat/a")
    assert error.value.status == 403


def test_el_limite_de_llamadas_del_doble_no_se_alcanza_con_muchas_tareas() -> None:
    doble = FakeGitHub(limit=200)
    ramas = [f"feat/t{i}" for i in range(60)]
    for rama in ramas:
        doble.add_pull(rama)
    resultado = _recoger(doble, *ramas)
    assert len(doble.calls) == 120  # un listado y una lista de reviews por tarea
    assert all(len(t.pulls) == 1 for t in resultado.tasks)


# ── parse_utc ───────────────────────────────────────────────────────────────


def test_parse_utc_solo_acepta_la_forma_de_github() -> None:
    assert parse_utc("2026-01-31T09:00:00Z") is not None
    assert parse_utc("2026-02-30T09:00:00Z") is None
    assert parse_utc(None) is None
    assert parse_utc(20260131) is None
