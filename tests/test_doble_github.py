"""Tests del doble de GitHub (T-07): paginación, fidelidad, fallos programables y tope.

Se prueban a través del envoltorio real (menairos.github.GitHub), como lo usarán
T-08, T-12, T-19, T-23 y T-24. Los datos son sintéticos.
"""

import re
from typing import Any

import pytest
from doble_github import (
    APP_BOT,
    APP_ID,
    IMPOSTOR_APP_ID,
    IMPOSTOR_BOT,
    MAIN_SHA,
    NOW,
    OWNER_ID,
    Call,
    FakeGitHub,
    RunawayLoop,
    UnsupportedRoute,
    user,
)

from menairos.github import GitHub, GitHubError, RateLimited

REPO = "repos/ejemplo/ejemplo"


def _cliente(doble: FakeGitHub) -> GitHub:
    return GitHub(doble, sleep=doble.sleeps.append)


# ── Paginación ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("etiquetas", "llamadas"), [(0, 1), (100, 1), (101, 2), (250, 3)]
)
def test_get_all_pagina_de_100_en_100(etiquetas: int, llamadas: int) -> None:
    doble = FakeGitHub()
    nombres = [f"etiqueta-{i:03d}" for i in range(etiquetas)]
    for nombre in nombres:
        doble.add_label(nombre)
    assert [e["name"] for e in _cliente(doble).get_all(f"{REPO}/labels")] == nombres
    assert len(doble.calls) == llamadas
    assert doble.calls[0].query == {"per_page": "100"}


def test_el_link_tiene_la_forma_que_da_github() -> None:
    """Como en la comprobación real de T-07: repositories/{id}, prev/next/last/first."""
    doble = FakeGitHub(repo_id=1234)
    for i in range(5):
        doble.add_label(f"e{i}")
    cli = _cliente(doble)
    base = "https://api.github.com/repositories/1234/labels?per_page=2&page="
    primera = cli.request("GET", f"{REPO}/labels", params={"per_page": 2})
    assert primera.header("link") == f'<{base}2>; rel="next", <{base}3>; rel="last"'
    media = cli.request("GET", f"{REPO}/labels", params={"per_page": 2, "page": 2})
    assert media.header("link") == (
        f'<{base}1>; rel="prev", <{base}3>; rel="next", <{base}3>; rel="last", '
        f'<{base}1>; rel="first"'
    )
    ultima = cli.request("GET", f"{REPO}/labels", params={"per_page": 2, "page": 3})
    assert ultima.header("link") == f'<{base}2>; rel="prev", <{base}1>; rel="first"'
    assert [e["name"] for e in ultima.data] == ["e4"]


def test_get_all_sigue_las_urls_de_repositories_y_el_doble_las_normaliza() -> None:
    doble = FakeGitHub()
    for i in range(5):
        doble.add_label(f"e{i}")
    assert len(_cliente(doble).get_all(f"{REPO}/labels", {"per_page": 2})) == 5
    assert [c.describe() for c in doble.calls] == [
        f"GET {REPO}/labels?per_page=2",
        f"GET {REPO}/labels?per_page=2&page=2",
        f"GET {REPO}/labels?per_page=2&page=3",
    ]


def test_una_sola_pagina_no_lleva_link() -> None:
    doble = FakeGitHub()
    doble.add_label("a")
    assert _cliente(doble).request("GET", f"{REPO}/labels").header("link") is None


def test_per_page_por_defecto_30_y_como_maximo_100() -> None:
    doble = FakeGitHub()
    for i in range(150):
        doble.add_label(f"e{i}")
    cli = _cliente(doble)
    assert len(cli.get(f"{REPO}/labels")) == 30
    assert len(cli.get(f"{REPO}/labels", {"per_page": 500})) == 100


def test_get_all_con_mas_de_100_issues_y_los_filtros_en_cada_pagina() -> None:
    doble = FakeGitHub()
    doble.add_label("tipo:tarea")
    for i in range(1, 231):
        doble.add_issue(
            f"T-{i:02d}", labels=["tipo:tarea"], state="closed" if i % 2 else "open"
        )
    issues = _cliente(doble).get_all(f"{REPO}/issues", {"state": "all"})
    assert len(issues) == 230
    assert [i["number"] for i in issues] == list(range(230, 0, -1))
    assert len(doble.calls) == 3
    assert all(c.query["state"] == "all" for c in doble.calls)


# ── Fidelidad ──────────────────────────────────────────────────────────────


def test_el_id_nunca_es_el_numero() -> None:
    doble = FakeGitHub()
    doble.add_label("a")
    doble.add_milestone("Hito 0 — Núcleo")
    issues = [doble.add_issue(f"T-0{i}") for i in range(1, 4)]
    assert all(i["id"] != i["number"] for i in issues)
    ids = [doble.labels[0]["id"], doble.milestones[0]["id"], *[i["id"] for i in issues]]
    assert len(set(ids)) == len(ids)
    assert all(ident > 1000 for ident in ids)


def test_issues_y_milestones_solo_abiertos_si_no_se_pide_state() -> None:
    doble = FakeGitHub()
    doble.add_issue("abierto")
    doble.add_issue("cerrado", state="closed")
    doble.add_issue("un PR", pull_request=True)
    doble.add_milestone("Hito 0", state="closed")
    cli = _cliente(doble)
    assert [i["title"] for i in cli.get_all(f"{REPO}/issues")] == ["un PR", "abierto"]
    todos = cli.get_all(f"{REPO}/issues", {"state": "all"})
    assert [i["title"] for i in todos] == ["un PR", "cerrado", "abierto"]
    assert "pull_request" in todos[0] and "pull_request" not in todos[1]
    assert cli.get_all(f"{REPO}/milestones") == []
    assert [
        m["title"] for m in cli.get_all(f"{REPO}/milestones", {"state": "all"})
    ] == ["Hito 0"]


def test_filtro_de_issues_por_etiquetas() -> None:
    doble = FakeGitHub()
    for nombre in ("tipo:tarea", "critica"):
        doble.add_label(nombre)
    doble.add_issue("a", labels=["tipo:tarea"])
    doble.add_issue("b", labels=["tipo:tarea", "critica"])
    issues = _cliente(doble).get_all(f"{REPO}/issues", {"labels": "tipo:tarea,critica"})
    assert [i["title"] for i in issues] == ["b"]


def test_crear_una_etiqueta_y_repetirla_en_otras_mayusculas_da_422() -> None:
    doble = FakeGitHub()
    cli = _cliente(doble)
    creada = cli.post(f"{REPO}/labels", {"name": "area:contratos", "color": "c5def5"})
    assert (creada["name"], creada["color"]) == ("area:contratos", "c5def5")
    with pytest.raises(GitHubError, match="Label.name: already_exists") as error:
        cli.post(f"{REPO}/labels", {"name": "AREA:Contratos"})
    assert error.value.status == 422
    assert error.value.detail["status"] == "422"
    assert len(doble.labels) == 1


def test_leer_una_etiqueta_por_su_nombre_codificado() -> None:
    doble = FakeGitHub()
    doble.add_label("modo:didáctico x")
    cli = _cliente(doble)
    assert (
        cli.get(f"{REPO}/labels/modo%3Adid%C3%A1ctico%20x")["name"]
        == "modo:didáctico x"
    )
    with pytest.raises(GitHubError) as error:
        cli.get(f"{REPO}/labels/no-existe")
    assert error.value.status == 404
    assert error.value.detail == {
        "message": "Not Found",
        "documentation_url": "https://docs.github.com/rest",
        "status": "404",
    }


def test_milestone_repetido_da_422() -> None:
    doble = FakeGitHub()
    cli = _cliente(doble)
    assert cli.post(f"{REPO}/milestones", {"title": "Hito 0 — Núcleo"})["number"] == 1
    with pytest.raises(GitHubError, match="Milestone.title: already_exists"):
        cli.post(f"{REPO}/milestones", {"title": "Hito 0 — Núcleo"})


def test_crear_y_actualizar_un_issue() -> None:
    doble = FakeGitHub()
    for nombre in ("tipo:tarea", "critica"):
        doble.add_label(nombre)
    doble.add_milestone("Hito 0")
    cli = _cliente(doble)
    issue = cli.post(
        f"{REPO}/issues",
        {"title": "T-01 · Algo", "body": "<!-- menairos:tarea=T-01 hito=0 -->",
         "labels": ["tipo:tarea"], "milestone": 1},
    )  # fmt: skip
    assert issue["number"] == 1
    assert issue["milestone"]["title"] == "Hito 0"
    assert [e["name"] for e in issue["labels"]] == ["tipo:tarea"]
    numero = issue["number"]
    cambiado = cli.patch(
        f"{REPO}/issues/{numero}", {"body": "nuevo", "labels": ["critica"]}
    )
    assert (cambiado["body"], cambiado["title"]) == ("nuevo", "T-01 · Algo")
    assert [e["name"] for e in cli.get(f"{REPO}/issues/1")["labels"]] == ["critica"]


@pytest.mark.parametrize(
    "cuerpo",
    [
        {"title": "x", "labels": ["no-existe"]},
        {"title": "x", "milestone": 7},
        {"title": "  "},
        {"body": "sin título"},
    ],
    ids=["etiqueta", "milestone", "titulo-vacio", "sin-titulo"],
)
def test_issue_invalido_da_422_y_no_se_crea(cuerpo: dict[str, object]) -> None:
    doble = FakeGitHub()
    with pytest.raises(GitHubError) as error:
        _cliente(doble).post(f"{REPO}/issues", cuerpo)
    assert error.value.status == 422
    assert doble.issues == {}


def test_un_issue_que_no_existe_da_404() -> None:
    cli = _cliente(FakeGitHub())
    with pytest.raises(GitHubError) as error:
        cli.patch(f"{REPO}/issues/9", {"body": "x"})
    assert error.value.status == 404


def test_blocked_by_se_crea_con_el_id_y_no_con_el_numero() -> None:
    doble = FakeGitHub()
    a, b = doble.add_issue("T-01"), doble.add_issue("T-02", state="closed")
    cli = _cliente(doble)
    ruta = f"{REPO}/issues/{a['number']}/dependencies/blocked_by"
    with pytest.raises(GitHubError) as error:
        cli.post(ruta, {"issue_id": b["number"]})
    assert error.value.status == 404
    # Como GitHub (verificado en T-08): 201 con el issue bloqueado, no el que bloquea.
    respuesta = cli.request("POST", ruta, body={"issue_id": b["id"]})
    assert (respuesta.status, respuesta.data["number"]) == (201, a["number"])
    assert [i["number"] for i in cli.get_all(ruta)] == [b["number"]]
    assert doble.blocked_by == {a["number"]: [b["number"]]}


@pytest.mark.parametrize("caso", ["repetida", "a-si-misma", "id-no-entero"])
def test_blocked_by_invalido_da_422(caso: str) -> None:
    doble = FakeGitHub()
    a, b = doble.add_issue("T-01"), doble.add_issue("T-02")
    doble.add_blocked_by(a["number"], b["number"])
    cuerpo = {
        "repetida": {"issue_id": b["id"]},
        "a-si-misma": {"issue_id": a["id"]},
        "id-no-entero": {"issue_id": str(b["id"])},
    }[caso]
    with pytest.raises(GitHubError) as error:
        _cliente(doble).post(f"{REPO}/issues/1/dependencies/blocked_by", cuerpo)
    assert error.value.status == 422
    assert doble.blocked_by == {1: [2]}


@pytest.mark.parametrize(
    ("caso", "texto"),
    [
        ("repetida", "Target issue has already been taken"),
        ("a-si-misma", "Target issue cannot be the same as the source issue"),
    ],
)
def test_el_422_de_una_dependencia_solo_trae_el_mensaje_de_github(
    caso: str, texto: str
) -> None:
    """La forma del 422 que dio GitHub en T-08: un message, sin errors."""
    doble = FakeGitHub()
    a, b = doble.add_issue("T-01"), doble.add_issue("T-02")
    doble.add_blocked_by(a["number"], b["number"])
    ident = b["id"] if caso == "repetida" else a["id"]
    with pytest.raises(GitHubError) as error:
        _cliente(doble).post(
            f"{REPO}/issues/1/dependencies/blocked_by", {"issue_id": ident}
        )
    assert "errors" not in error.value.detail
    assert error.value.detail["message"].endswith(f"Validation failed: {texto}")
    assert texto in error.value.message


def test_un_bloqueante_de_otro_repo_se_lista_y_se_quita_por_su_id() -> None:
    doble = FakeGitHub()
    a, b = doble.add_issue("T-01"), doble.add_issue("T-02")
    doble.add_blocked_by(a["number"], b["number"])
    ajeno = doble.add_foreign_blocked_by(a["number"], foreign_number=b["number"])
    cli = _cliente(doble)
    ruta = f"{REPO}/issues/1/dependencies/blocked_by"
    lista = cli.get_all(ruta)
    assert [(i["number"], i["id"]) for i in lista] == [
        (b["number"], b["id"]),
        (b["number"], ajeno["id"]),
    ]
    assert ajeno["repository_url"].endswith("/repos/otro/repo")
    cli.delete(f"{ruta}/{ajeno['id']}")
    assert doble.foreign_blocked_by == {1: []}
    assert doble.blocked_by == {1: [2]}
    with pytest.raises(GitHubError) as error:
        cli.post(ruta, {"issue_id": ajeno["id"]})
    assert error.value.status == 404


@pytest.mark.parametrize(
    ("ruta", "cuerpo"),
    [
        ("labels", {"name": "a" * 51}),
        ("labels", {"name": "a", "description": "d" * 101}),
        ("issues", {"title": "t" * 257}),
        ("issues", {"title": "t", "body": "b" * 65537}),
        ("issues/1", {"title": "t" * 257}),
        ("issues/1", {"body": "b" * 65537}),
    ],
    ids=[
        "etiqueta-larga",
        "descripcion-larga",
        "titulo-largo",
        "cuerpo-largo",
        "patch-titulo",
        "patch-cuerpo",
    ],
)
def test_los_limites_de_longitud_de_github_dan_422(
    ruta: str, cuerpo: dict[str, object]
) -> None:
    doble = FakeGitHub()
    doble.add_issue("x")
    metodo = "PATCH" if ruta == "issues/1" else "POST"
    with pytest.raises(GitHubError) as error:
        _cliente(doble).request(metodo, f"{REPO}/{ruta}", body=cuerpo)
    assert error.value.status == 422
    assert [label["name"] for label in doble.labels] == []
    assert doble.issues[1]["title"] == "x"


def test_los_limites_exactos_se_aceptan() -> None:
    doble = FakeGitHub()
    cli = _cliente(doble)
    cli.post(f"{REPO}/labels", {"name": "a" * 50, "description": "d" * 100})
    cli.post(f"{REPO}/issues", {"title": "t" * 256, "body": "b" * 65536})
    assert len(doble.labels) == 1
    assert len(doble.issues) == 1


def test_quitar_un_blocked_by_con_el_unico_delete_permitido() -> None:
    doble = FakeGitHub()
    a, b = doble.add_issue("T-01"), doble.add_issue("T-02")
    doble.add_blocked_by(a["number"], b["number"])
    cli = _cliente(doble)
    ruta = f"{REPO}/issues/1/dependencies/blocked_by/{b['id']}"
    cli.delete(ruta)
    assert doble.blocked_by == {1: []}
    with pytest.raises(GitHubError) as error:
        cli.delete(ruta)
    assert error.value.status == 404
    assert [c.method for c in doble.calls] == ["DELETE", "DELETE"]


@pytest.mark.parametrize(
    ("metodo", "ruta", "params", "cuerpo"),
    [
        ("GET", "repos/otro/repo/labels", None, None),
        ("GET", f"{REPO}/branches", None, None),
        ("PATCH", f"{REPO}/labels/a", None, {"color": "000000"}),
        ("GET", f"{REPO}/issues", {"sort": "updated"}, None),
        ("POST", f"{REPO}/issues", None, {"title": "x", "type": "bug"}),
    ],
    ids=["otro-repo", "ruta", "metodo", "parametro", "campo"],
)
def test_lo_que_el_doble_no_modela_falla_a_la_vista(
    metodo: str,
    ruta: str,
    params: dict[str, str] | None,
    cuerpo: dict[str, object] | None,
) -> None:
    doble = FakeGitHub()
    doble.add_label("a")
    with pytest.raises(UnsupportedRoute):
        _cliente(doble).request(metodo, ruta, params=params, body=cuerpo)


def test_preparar_el_doble_con_datos_que_faltan_da_un_error_claro() -> None:
    doble = FakeGitHub()
    with pytest.raises(
        ValueError, match=r"no tiene las etiquetas \['falta'\]; créalas"
    ):
        doble.add_issue("x", labels=["falta"])
    with pytest.raises(ValueError, match="no tiene el milestone 3; créalo"):
        doble.add_issue("x", milestone=3)
    doble.add_issue("x")
    with pytest.raises(ValueError, match=r"no tiene los issues \[2\]"):
        doble.add_blocked_by(1, 2)
    assert list(doble.issues) == [1]


# ── Fallos programables ────────────────────────────────────────────────────


def test_502_en_la_llamada_n_y_el_get_se_reintenta() -> None:
    doble = FakeGitHub()
    for i in range(250):
        doble.add_label(f"e{i:03d}")
    doble.fail(502, call=2)
    assert len(_cliente(doble).get_all(f"{REPO}/labels")) == 250
    assert len(doble.calls) == 4
    assert doble.calls[1] == doble.calls[2]
    assert doble.sleeps == [1.0]


def test_la_llamada_n_se_cuenta_desde_1() -> None:
    doble = FakeGitHub()
    doble.fail(502, call=3)
    cli = _cliente(doble)
    for _ in range(2):
        cli.post(f"{REPO}/labels", {"name": f"e{len(doble.labels)}"})
    with pytest.raises(GitHubError) as error:
        cli.post(f"{REPO}/labels", {"name": "tercera"})
    assert error.value.status == 502
    assert [e["name"] for e in doble.labels] == ["e0", "e1"]


def test_404_y_422_programados_por_metodo_y_ruta() -> None:
    doble = FakeGitHub()
    doble.add_label("a")
    doble.fail(404, method="GET", path=f"{REPO}/labels")
    doble.fail(
        422,
        method="POST",
        path=re.compile(r"repos/[^/]+/[^/]+/milestones"),
        body={
            "message": "Validation Failed",
            "errors": [{"code": "custom", "message": "no"}],
        },
    )
    cli = _cliente(doble)
    with pytest.raises(GitHubError) as error:
        cli.get_all(f"{REPO}/labels")
    assert error.value.status == 404
    assert len(cli.get_all(f"{REPO}/labels")) == 1
    with pytest.raises(GitHubError, match="custom no"):
        cli.post(f"{REPO}/milestones", {"title": "Hito 0"})
    assert doble.milestones == []


def test_fallo_siempre_y_fallo_n_veces() -> None:
    doble = FakeGitHub()
    doble.fail(503, path=f"{REPO}/labels", times=None)
    doble.fail(502, path=f"{REPO}/milestones", times=2)
    cli = _cliente(doble)
    with pytest.raises(GitHubError, match="tras 3 reintentos"):
        cli.get(f"{REPO}/labels")
    assert cli.get(f"{REPO}/milestones") == []
    assert len(doble.calls) == 4 + 3


def test_fallo_a_mitad_con_apply_la_escritura_queda_hecha() -> None:
    """Lo que §2.4 pide para T-08: GitHub guarda el issue pero responde 502."""
    doble = FakeGitHub()
    doble.fail(502, method="POST", path=f"{REPO}/issues", apply=True)
    cli = _cliente(doble)
    with pytest.raises(GitHubError):
        cli.post(f"{REPO}/issues", {"title": "T-01 · Algo"})
    assert [i["title"] for i in cli.get_all(f"{REPO}/issues")] == ["T-01 · Algo"]
    assert len(doble.calls_to("POST", r".*/issues")) == 1


def test_fallo_con_cabeceras_de_limite_de_uso() -> None:
    doble = FakeGitHub()
    doble.fail(
        403, headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1795780800"}
    )
    with pytest.raises(RateLimited, match="12:00:00 UTC"):
        _cliente(doble).get(f"{REPO}/labels")


def test_calls_to_filtra_por_metodo_y_ruta() -> None:
    doble = FakeGitHub()
    cli = _cliente(doble)
    cli.post(f"{REPO}/labels", {"name": "a"})
    cli.get(f"{REPO}/labels")
    assert doble.calls_to("post", r".*/labels") == [
        Call("POST", f"{REPO}/labels", {}, {"name": "a"})
    ]
    assert doble.calls_to("GET", r"repos/ejemplo/ejemplo/labels") == [
        Call("GET", f"{REPO}/labels", {})
    ]


# ── Tope ───────────────────────────────────────────────────────────────────


def test_el_tope_por_defecto_es_generoso() -> None:
    assert FakeGitHub().limit == 500


def test_el_tope_exacto_y_el_mensaje() -> None:
    doble = FakeGitHub(limit=3)
    cli = _cliente(doble)
    for i in range(3):
        cli.post(f"{REPO}/labels", {"name": f"e{i}"})
    with pytest.raises(RunawayLoop) as error:
        cli.get(f"{REPO}/labels", {"page": 9})
    assert (error.value.count, error.value.limit) == (4, 3)
    assert [c.describe() for c in error.value.last] == [
        f"POST {REPO}/labels",
        f"POST {REPO}/labels",
        f"POST {REPO}/labels",
        f"GET {REPO}/labels?page=9",
    ]
    assert str(error.value) == (
        "El doble de GitHub pasó su tope de 3 llamadas (van 4): ¿un bucle? Últimas: "
        f"POST {REPO}/labels; POST {REPO}/labels; POST {REPO}/labels; "
        f"GET {REPO}/labels?page=9"
    )


def test_el_mensaje_lleva_solo_las_5_ultimas() -> None:
    doble = FakeGitHub(limit=10)
    cli = _cliente(doble)
    with pytest.raises(RunawayLoop) as error:
        for page in range(1, 100):
            cli.get(f"{REPO}/labels", {"page": page})
    assert error.value.count == 11
    assert [c.query["page"] for c in error.value.last] == ["7", "8", "9", "10", "11"]


def test_except_exception_no_se_traga_el_tope_y_el_tope_se_repite() -> None:
    doble = FakeGitHub(limit=2)
    cli = _cliente(doble)
    vueltas = 0
    with pytest.raises(RunawayLoop):
        while True:  # un bucle que se traga los errores
            vueltas += 1
            try:
                cli.get(f"{REPO}/labels")
            except Exception:
                continue
    assert vueltas == 3
    with pytest.raises(RunawayLoop):
        cli.get(f"{REPO}/labels")


def test_el_tope_cuenta_tambien_las_respuestas_de_error() -> None:
    doble = FakeGitHub(limit=3)
    doble.fail(502, times=None)
    with pytest.raises(RunawayLoop):
        _cliente(doble).get(f"{REPO}/labels")
    assert len(doble.calls) == 4


# ── Autores y comentarios (T-19) ───────────────────────────────────────────


def test_el_autor_es_el_dueno_si_no_se_dice_otro() -> None:
    doble = FakeGitHub("Alguien/repo")
    doble.add_issue("suyo")
    doble.add_issue("ajeno", author=user("otra-persona"))
    doble.add_issue("sin usuario", author=None)
    cli = _cliente(doble)
    issues = [cli.get(f"repos/Alguien/repo/issues/{n}") for n in (1, 2, 3)]
    assert [i["user"] for i in issues] == [
        {"login": "Alguien", "type": "User", "id": OWNER_ID},
        {"login": "otra-persona", "type": "User"},
        None,
    ]
    assert {i["repository_url"] for i in issues} == {
        "https://api.github.com/repos/Alguien/repo"
    }


def test_los_comentarios_van_por_issue_por_id_y_paginados() -> None:
    doble = FakeGitHub()
    doble.add_issue("uno")
    doble.add_issue("otro")
    doble.add_comment(2, "de otro issue")
    for i in range(101):
        doble.add_comment(1, f"c{i}", user("app[bot]", "Bot") if i else None)
    comentarios = _cliente(doble).get_all(f"{REPO}/issues/1/comments")
    assert [c["body"] for c in comentarios] == [f"c{i}" for i in range(101)]
    assert [c["id"] for c in comentarios] == sorted(c["id"] for c in comentarios)
    assert comentarios[0]["user"] is None
    assert comentarios[100]["user"] == {"login": "app[bot]", "type": "Bot"}
    assert len(doble.calls) == 2


def test_comentarios_de_un_issue_que_no_existe() -> None:
    doble = FakeGitHub()
    with pytest.raises(GitHubError) as error:
        _cliente(doble).get_all(f"{REPO}/issues/7/comments")
    assert error.value.status == 404
    with pytest.raises(ValueError, match="no tiene el issue 7"):
        doble.add_comment(7, "x")


# ── Pull requests (T-24) ───────────────────────────────────────────────────


def test_un_pr_comparte_numeracion_con_los_issues_y_sale_tambien_en_ellos() -> None:
    doble = FakeGitHub()
    doble.add_issue("un issue")
    pr = doble.add_pull("feat/uno")
    assert pr["number"] == 2
    assert pr["html_url"] == "https://github.com/ejemplo/ejemplo/pull/2"
    todos = _cliente(doble).get_all(f"{REPO}/issues", {"state": "all"})
    assert [("pull_request" in i) for i in todos] == [True, False]


def test_head_con_dueno_filtra_por_dueno_y_rama() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/uno")
    doble.add_pull("feat/otra")
    doble.add_pull("feat/uno", head_repo="intruso/ejemplo")
    pulls = _cliente(doble).get_all(
        f"{REPO}/pulls", {"head": "ejemplo:feat/uno", "state": "all"}
    )
    assert [p["number"] for p in pulls] == [1]
    assert pulls[0]["head"]["repo"]["full_name"] == "ejemplo/ejemplo"


def test_head_sin_dueno_no_filtra_nada_como_hace_github() -> None:
    """Lección de T-22: sin «dueño:» GitHub ignora el filtro y da los de cualquiera."""
    doble = FakeGitHub()
    doble.add_pull("feat/uno")
    doble.add_pull("feat/otra", head_repo="intruso/ejemplo")
    pulls = _cliente(doble).get_all(f"{REPO}/pulls", {"head": "feat/uno"})
    assert [p["number"] for p in pulls] == [2, 1]


def test_el_dueno_de_head_se_compara_sin_distinguir_mayusculas() -> None:
    doble = FakeGitHub()
    doble.add_pull("feat/uno")
    pulls = _cliente(doble).get_all(f"{REPO}/pulls", {"head": "EJEMPLO:feat/uno"})
    assert len(pulls) == 1


def test_estado_de_un_pr_abierto_cerrado_y_fusionado() -> None:
    doble = FakeGitHub()
    doble.add_pull("a")
    doble.add_pull("b", state="closed", merged_at="2026-01-02T05:00:00Z")
    doble.add_pull("c", merged=True, merged_at="2026-01-03T00:00:00Z")
    cli = _cliente(doble)
    assert [p["number"] for p in cli.get_all(f"{REPO}/pulls")] == [1]
    todos = {p["number"]: p for p in cli.get_all(f"{REPO}/pulls", {"state": "all"})}
    assert todos[1]["merged_at"] is None and todos[1]["closed_at"] is None
    assert todos[2]["state"] == "closed" and todos[2]["merged_at"] is None
    assert todos[2]["closed_at"] == "2026-01-02T05:00:00Z"
    assert todos[3]["state"] == "closed"
    assert todos[3]["merged_at"] == "2026-01-03T00:00:00Z"


def test_un_pr_trae_autor_cuerpo_y_puede_no_tener_ni_uno_ni_otro() -> None:
    doble = FakeGitHub()
    doble.add_pull("a", "- N3: 4 min", author=user("app[bot]", "Bot"))
    doble.add_pull("b", author=None)
    por_numero = {p["number"]: p for p in _cliente(doble).get_all(f"{REPO}/pulls")}
    assert por_numero[1]["user"] == {"login": "app[bot]", "type": "Bot"}
    assert por_numero[1]["body"] == "- N3: 4 min"
    assert por_numero[2]["user"] is None and por_numero[2]["body"] is None


def test_las_reviews_van_por_pr_en_orden_y_con_su_autor() -> None:
    doble = FakeGitHub()
    doble.add_pull("a")
    doble.add_pull("b")
    doble.add_review(1, "CHANGES_REQUESTED", "texto")
    doble.add_review(1, "APPROVED", author=user("otra", "User"))
    revisiones = _cliente(doble).get_all(f"{REPO}/pulls/1/reviews")
    assert [(r["state"], r["user"]["login"]) for r in revisiones] == [
        ("CHANGES_REQUESTED", "ejemplo"),
        ("APPROVED", "otra"),
    ]
    assert _cliente(doble).get_all(f"{REPO}/pulls/2/reviews") == []


def test_reviews_de_un_pr_que_no_existe_da_404() -> None:
    doble = FakeGitHub()
    with pytest.raises(GitHubError) as error:
        _cliente(doble).get_all(f"{REPO}/pulls/7/reviews")
    assert error.value.status == 404


def test_los_pr_se_paginan_y_el_doble_no_modela_mas_parametros() -> None:
    doble = FakeGitHub()
    for i in range(101):
        doble.add_pull(f"rama-{i}")
    assert len(_cliente(doble).get_all(f"{REPO}/pulls")) == 101
    with pytest.raises(UnsupportedRoute, match="sort"):
        _cliente(doble).get_all(f"{REPO}/pulls", {"sort": "created"})


def test_add_pull_y_add_review_rechazan_datos_imposibles() -> None:
    doble = FakeGitHub()
    with pytest.raises(ValueError, match="estado"):
        doble.add_pull("a", state="merged")
    with pytest.raises(ValueError, match="no tiene el PR 3"):
        doble.add_review(3)


# ── Fixture ────────────────────────────────────────────────────────────────


def test_la_fixture_conecta_el_doble_a_github(doble_github: FakeGitHub) -> None:
    doble_github.add_label("a")
    doble_github.fail(502, call=1)
    assert [e["name"] for e in GitHub().get_all(f"{REPO}/labels")] == ["a"]
    assert len(doble_github.calls) == 2
    assert doble_github.sleeps == [1.0]


def test_la_fixture_permite_cambiar_el_tope(doble_github: FakeGitHub) -> None:
    doble_github.limit = 1
    cli = GitHub()
    cli.get(f"{REPO}/labels")
    with pytest.raises(RunawayLoop):
        cli.get(f"{REPO}/labels")


def test_la_fixture_permite_cambiar_el_repo(doble_github: FakeGitHub) -> None:
    doble_github.repo = "otro/prueba"
    doble_github.add_label("a")
    assert len(GitHub().get_all("repos/otro/prueba/labels")) == 1


# ── Un PR suelto y quitar una etiqueta (T-23) ──────────────────────────────


def test_un_pr_suelto_trae_merged_y_su_head_pero_el_listado_no_trae_merged() -> None:
    doble = FakeGitHub()
    doble.add_pull("a")
    doble.add_pull("b", merged=True)
    doble.add_pull("c", state="closed")
    cli = _cliente(doble)
    sueltos = {n: cli.get(f"{REPO}/pulls/{n}") for n in (1, 2, 3)}
    assert [sueltos[n]["merged"] for n in (1, 2, 3)] == [False, True, False]
    assert sueltos[3]["state"] == "closed" and sueltos[3]["merged_at"] is None
    assert sueltos[2]["base"]["ref"] == "main"
    assert re.fullmatch(r"[0-9a-f]{40}", sueltos[2]["head"]["sha"])
    listados = cli.get_all(f"{REPO}/pulls", {"state": "all"})
    assert all("merged" not in pull for pull in listados)


def test_el_head_sha_de_un_pr_se_puede_fijar() -> None:
    doble = FakeGitHub()
    doble.add_pull("a", head_sha="ab" * 20)
    assert _cliente(doble).get(f"{REPO}/pulls/1")["head"]["sha"] == "ab" * 20


def test_un_pr_que_no_existe_es_un_404() -> None:
    with pytest.raises(GitHubError) as error:
        _cliente(FakeGitHub()).get(f"{REPO}/pulls/7")
    assert error.value.status == 404


def test_quitar_la_etiqueta_en_curso_da_las_que_quedan_y_repetirlo_es_un_404() -> None:
    doble = FakeGitHub()
    for nombre in ("en-curso", "tipo:tarea"):
        doble.add_label(nombre)
    doble.add_issue("T-01", labels=["tipo:tarea", "en-curso"])
    cli = _cliente(doble)
    ruta = f"{REPO}/issues/1/labels/en-curso"
    respuesta = cli.request("DELETE", ruta)
    assert [e["name"] for e in respuesta.data] == ["tipo:tarea"]
    assert [e["name"] for e in doble.issues[1]["labels"]] == ["tipo:tarea"]
    with pytest.raises(GitHubError) as error:
        cli.delete(ruta)
    assert error.value.status == 404
    assert [c.method for c in doble.calls] == ["DELETE", "DELETE"]


def test_quitar_la_etiqueta_de_un_issue_que_no_existe_es_un_404() -> None:
    with pytest.raises(GitHubError) as error:
        _cliente(FakeGitHub()).delete(f"{REPO}/issues/9/labels/en-curso")
    assert error.value.status == 404


# ── El cierre (T-25) ────────────────────────────────────────────────────────

SHA = "b" * 40


def _fusiona(doble: FakeGitHub, numero: int, **cambios: object) -> object:
    cuerpo = {"merge_method": "squash", "sha": SHA, **cambios}
    cliente = GitHub(doble, sleep=doble.sleeps.append, allow_merge=True)
    return cliente.put(f"{REPO}/pulls/{numero}/merge", cuerpo)


def test_fusionar_no_mira_los_checks_y_deja_el_commit_de_la_fusion() -> None:
    doble = FakeGitHub()
    doble.add_check(conclusion="failure")
    numero = doble.add_pull("chore/h1-cierre", head_sha=SHA)["number"]
    prueba = doble.pulls[numero]["merge_commit_sha"]
    hecho = _fusiona(doble, numero)
    leido = _cliente(doble).get(f"{REPO}/pulls/{numero}")
    assert isinstance(hecho, dict) and hecho["merged"] is True
    assert leido["merged"] is True and leido["state"] == "closed"
    assert leido["merge_commit_sha"] == hecho["sha"] != prueba


def test_fusionar_da_405_y_409_como_github() -> None:
    doble = FakeGitHub()
    borrador = doble.add_pull("a", head_sha=SHA, draft=True)["number"]
    cerrado = doble.add_pull("b", head_sha=SHA, state="closed")["number"]
    otro = doble.add_pull("c", head_sha="c" * 40)["number"]
    for numero, codigo in ((borrador, 405), (cerrado, 405), (otro, 409)):
        with pytest.raises(GitHubError) as error:
            _fusiona(doble, numero)
        assert error.value.status == codigo
    assert not any(pr["merged"] for pr in doble.pulls.values())


def test_tras_fusionar_puede_dar_la_lectura_anterior() -> None:
    doble = FakeGitHub()
    numero = doble.add_pull("a", head_sha=SHA)["number"]
    doble.stale_reads = 1
    _fusiona(doble, numero)
    leidos = [_cliente(doble).get(f"{REPO}/pulls/{numero}") for _ in range(2)]
    assert [pr["merged"] for pr in leidos] == [False, True]


def test_la_cabeza_de_un_pr_abierto_sigue_a_su_rama() -> None:
    doble = FakeGitHub()
    numero = doble.add_pull("a", head_sha=SHA)["number"]
    doble.heads = {"a": "d" * 40}.get
    assert _cliente(doble).get(f"{REPO}/pulls/{numero}")["head"]["sha"] == "d" * 40


def test_una_release_sin_etiqueta_la_crea_en_main() -> None:
    """El peligro que evita el cierre: sin etiqueta no se intenta la Release."""
    doble = FakeGitHub()
    cliente = _cliente(doble)
    cliente.post(f"{REPO}/releases", {"tag_name": "v0.1.0"})
    ref = cliente.get(f"{REPO}/git/ref/tags/v0.1.0")
    assert ref["object"] == {"type": "commit", "sha": MAIN_SHA}
    with pytest.raises(GitHubError, match="already_exists"):
        cliente.post(f"{REPO}/releases", {"tag_name": "v0.1.0"})


def test_una_etiqueta_repetida_da_422_y_la_anotada_apunta_a_su_objeto() -> None:
    doble = FakeGitHub()
    cliente = _cliente(doble)
    cliente.post(f"{REPO}/git/refs", {"ref": "refs/tags/v1.0.0", "sha": SHA})
    with pytest.raises(GitHubError) as error:
        cliente.post(f"{REPO}/git/refs", {"ref": "refs/tags/v1.0.0", "sha": SHA})
    assert error.value.status == 422
    doble.add_tag("v2.0.0", SHA, annotated=True)
    objeto = cliente.get(f"{REPO}/git/ref/tags/v2.0.0")["object"]
    assert objeto["type"] == "tag" and objeto["sha"] != SHA
    assert cliente.get(f"{REPO}/git/tags/{objeto['sha']}")["object"]["sha"] == SHA
    nombres = {t["name"]: t["commit"]["sha"] for t in cliente.get_all(f"{REPO}/tags")}
    assert nombres == {"v1.0.0": SHA, "v2.0.0": SHA}


def test_los_checks_son_los_ultimos_de_cada_nombre_en_su_commit() -> None:
    doble = FakeGitHub()
    doble.add_check(conclusion="failure", sha=SHA)
    doble.add_check(conclusion=None, sha=SHA)
    doble.add_check("otro")
    ruta = f"{REPO}/commits/{SHA}/check-runs"
    [ci] = _cliente(doble).get(ruta, {"check_name": "ci"})["check_runs"]
    assert (ci["status"], ci["conclusion"]) == ("in_progress", None)
    otro_commit = f"{REPO}/commits/{'c' * 40}/check-runs"
    assert _cliente(doble).get(otro_commit)["total_count"] == 1


CHECK = {
    "name": "revision",
    "head_sha": SHA,
    "conclusion": "success",
    "external_id": "1.1.abc",
    "output": {"title": "Revisión", "summary": "Bien."},
}


def test_la_app_crea_un_check_y_se_lista_con_su_app_y_su_external_id() -> None:
    doble = FakeGitHub()
    doble.writer = APP_BOT
    creado = _cliente(doble).post(f"{REPO}/check-runs", CHECK)
    assert creado["status"] == "completed" and creado["app"]["id"] == APP_ID
    ruta = f"{REPO}/commits/{SHA}/check-runs"
    [visto] = _cliente(doble).get(ruta, {"app_id": APP_ID})["check_runs"]
    assert (visto["external_id"], visto["conclusion"]) == ("1.1.abc", "success")
    assert _cliente(doble).get(ruta, {"app_id": IMPOSTOR_APP_ID})["total_count"] == 0


def test_otra_app_con_el_mismo_login_crea_el_check_con_su_id() -> None:
    doble = FakeGitHub()
    doble.writer = IMPOSTOR_BOT
    assert _cliente(doble).post(f"{REPO}/check-runs", CHECK)["app"]["id"] == (
        IMPOSTOR_APP_ID
    )


def test_un_usuario_no_crea_checks() -> None:
    with pytest.raises(GitHubError) as error:
        _cliente(FakeGitHub()).post(f"{REPO}/check-runs", CHECK)
    assert error.value.status == 403


@pytest.mark.parametrize(
    "cambio",
    [
        {"output": {"summary": "Sin título."}},
        {"output": {"title": "Sin resumen."}},
        {"output": {"title": "t", "summary": "x" * 65536}},
        {"name": ""},
        {"head_sha": "abc"},
        {"conclusion": "stale"},
    ],
    ids=["sin-title", "sin-summary", "summary-largo", "sin-nombre", "sha", "stale"],
)
def test_un_check_mal_formado_es_un_422(cambio: dict[str, Any]) -> None:
    doble = FakeGitHub()
    doble.writer = APP_BOT
    with pytest.raises(GitHubError) as error:
        _cliente(doble).post(f"{REPO}/check-runs", CHECK | cambio)
    assert error.value.status == 422


def test_filter_all_da_todos_y_latest_el_ultimo_por_nombre_y_app() -> None:
    doble = FakeGitHub()
    doble.add_check("revision", "failure", sha=SHA, app={"id": APP_ID})
    doble.add_check("revision", "success", sha=SHA, app={"id": APP_ID})
    doble.add_check("revision", "success", sha=SHA, app={"id": IMPOSTOR_APP_ID})
    ruta = f"{REPO}/commits/{SHA}/check-runs"
    todos = _cliente(doble).get(ruta, {"check_name": "revision", "filter": "all"})
    assert todos["total_count"] == 3
    ultimos = _cliente(doble).get(ruta, {"check_name": "revision"})["check_runs"]
    assert sorted(c["conclusion"] for c in ultimos) == ["success", "success"]
    with pytest.raises(GitHubError):
        _cliente(doble).get(ruta, {"filter": "otro"})


def test_los_checks_y_los_estados_van_por_paginas_con_el_total() -> None:
    """Como en GitHub: ``total_count`` es el total, no lo que trae la página."""
    doble = FakeGitHub()
    for n in range(3):
        doble.add_check(f"check {n}", sha=SHA)
        estado = {"sha": SHA, "context": f"estado {n}", "state": "success"}
        doble.statuses.append(estado)
    for ruta, clave in (("check-runs", "check_runs"), ("status", "statuses")):
        pagina = _cliente(doble).get(
            f"{REPO}/commits/{SHA}/{ruta}", {"per_page": 2, "page": 2}
        )
        assert (pagina["total_count"], len(pagina[clave])) == (3, 1)


def test_el_segundo_repo_contesta_y_sus_llamadas_se_anotan_en_el_primero() -> None:
    doble = FakeGitHub()
    otro = doble.add_repo("ejemplo/metodo")
    creado = _cliente(doble).post("repos/ejemplo/metodo/issues", {"title": "uno"})
    assert otro.issues[creado["number"]]["title"] == "uno"
    assert creado["user"]["login"] == "ejemplo"  # quien tiene la sesión
    assert doble.issues == {} and len(doble.calls) == 1


# ── Las escrituras del publicador (T-05) ────────────────────────────────────

CABEZA = "c" * 40


def _como_app() -> FakeGitHub:
    doble = FakeGitHub()
    doble.writer = APP_BOT
    doble.add_label("en-curso")
    doble.add_issue("T-05", labels=["en-curso"])
    doble.heads = lambda rama: CABEZA if rama == "feat/x" else None
    return doble


def test_un_comentario_de_la_app_lleva_su_bot_y_performed_via_github_app() -> None:
    doble = _como_app()
    creado = _cliente(doble).post(f"{REPO}/issues/1/comments", {"body": "hola"})
    assert creado["user"] == APP_BOT
    assert creado["performed_via_github_app"]["id"] == APP_ID
    assert creado["created_at"] == NOW
    listados = _cliente(doble).get_all(f"{REPO}/issues/1/comments")
    assert [c["body"] for c in listados] == ["hola"]


def test_el_bot_de_otra_app_con_el_login_de_la_app_lleva_su_propia_app() -> None:
    """Otra App que tomó el nombre: el mismo login, otro id y su App (T-03)."""
    doble = FakeGitHub()
    doble.add_issue("T-05")
    doble.writer = IMPOSTOR_BOT
    creado = _cliente(doble).post(f"{REPO}/issues/1/comments", {"body": "x"})
    assert creado["user"]["login"] == APP_BOT["login"]
    assert creado["user"]["id"] != APP_BOT["id"]
    assert creado["performed_via_github_app"]["id"] == IMPOSTOR_APP_ID != APP_ID


@pytest.mark.parametrize(
    ("autor", "via"),
    [
        (APP_BOT, 5980951),
        (IMPOSTOR_BOT, 1234567),
        (user("ejemplo"), None),
        (user("dependabot[bot]", "Bot"), None),
        (None, None),
    ],
)
def test_un_issue_lleva_performed_via_github_app_como_un_comentario(
    autor: dict[str, object] | None, via: int | None
) -> None:
    doble = FakeGitHub()
    issue = doble.add_issue("x", author=autor)
    comentario = doble.add_comment(issue["number"], "y", author=autor)
    for creado in (issue, comentario):
        app = creado["performed_via_github_app"]
        assert (app and app["id"]) == via


def test_un_issue_del_dueno_no_lleva_app() -> None:
    assert FakeGitHub().add_issue("x")["performed_via_github_app"] is None


def test_un_comentario_sin_writer_es_del_dueno_y_sin_app() -> None:
    doble = FakeGitHub()
    doble.add_issue("T-05")
    creado = _cliente(doble).post(f"{REPO}/issues/1/comments", {"body": "x"})
    assert creado["user"] == user("ejemplo")
    assert creado["performed_via_github_app"] is None


def test_un_comentario_de_mas_de_65536_da_422_y_el_limite_exacto_vale() -> None:
    doble = _como_app()
    cli = _cliente(doble)
    cli.post(f"{REPO}/issues/1/comments", {"body": "a" * 65536})
    with pytest.raises(GitHubError) as error:
        cli.post(f"{REPO}/issues/1/comments", {"body": "a" * 65537})
    assert error.value.status == 422
    assert len(doble.comments[1]) == 1


def test_poner_etiquetas_crea_la_que_falta_y_no_repite() -> None:
    doble = _como_app()
    cli = _cliente(doble)
    puestas = cli.post(f"{REPO}/issues/1/labels", {"labels": ["necesita-pedro"]})
    assert [e["name"] for e in puestas] == ["en-curso", "necesita-pedro"]
    cli.post(f"{REPO}/issues/1/labels", {"labels": ["necesita-pedro"]})
    assert [e["name"] for e in doble.issues[1]["labels"]] == [
        "en-curso",
        "necesita-pedro",
    ]
    assert [e["name"] for e in doble.labels] == ["en-curso", "necesita-pedro"]


def test_crear_un_pr_toma_la_cabeza_de_su_rama_y_lo_escribe_la_app() -> None:
    doble = _como_app()
    cuerpo = {"title": "feat: x", "head": "feat/x", "base": "main", "body": "b"}
    pr = _cliente(doble).post(f"{REPO}/pulls", cuerpo)
    assert pr["number"] == 2
    assert pr["head"]["sha"] == CABEZA
    assert pr["user"] == APP_BOT
    assert pr["created_at"] == NOW
    assert doble.issues[2]["pull_request"]


def test_un_segundo_pr_abierto_de_la_misma_rama_da_el_422_de_github() -> None:
    doble = _como_app()
    cli = _cliente(doble)
    cuerpo = {"title": "feat: x", "head": "feat/x", "base": "main", "body": "b"}
    cli.post(f"{REPO}/pulls", cuerpo)
    with pytest.raises(GitHubError) as error:
        cli.post(f"{REPO}/pulls", cuerpo)
    assert error.value.status == 422
    assert "A pull request already exists for ejemplo:feat/x." in str(
        error.value.detail
    )
    assert len(doble.pulls) == 1


@pytest.mark.parametrize(
    "cambio",
    [
        {"head": "feat/otra"},
        {"base": "develop"},
        {"title": " "},
        {"title": "t" * 257},
        {"body": "b" * 65537},
        {"head": "otro:feat/x"},
    ],
)
def test_un_pr_imposible_da_422(cambio: dict[str, str]) -> None:
    doble = _como_app()
    cuerpo = {"title": "feat: x", "head": "feat/x", "base": "main", "body": "b"}
    with pytest.raises(GitHubError) as error:
        _cliente(doble).post(f"{REPO}/pulls", cuerpo | cambio)
    assert error.value.status == 422
    assert not doble.pulls


def test_actualizar_un_pr_cambia_titulo_y_cuerpo_tambien_en_su_issue() -> None:
    doble = _como_app()
    doble.add_pull("feat/x", "viejo", title="viejo")
    cli = _cliente(doble)
    cli.patch(f"{REPO}/pulls/2", {"title": "nuevo", "body": "nuevo cuerpo"})
    assert cli.get(f"{REPO}/pulls/2")["body"] == "nuevo cuerpo"
    assert doble.issues[2]["title"] == "nuevo"
    with pytest.raises(GitHubError) as error:
        cli.patch(f"{REPO}/pulls/9", {"title": "x"})
    assert error.value.status == 404


# ── update-branch (T-10) ────────────────────────────────────────────────────


def test_update_branch_da_202_y_una_cabeza_nueva(doble_github: FakeGitHub) -> None:
    pull = doble_github.add_pull("feat/x", head_sha="a" * 40)
    cliente = GitHub(doble_github, allow_update_branch=True)
    ruta = f"repos/{doble_github.repo}/pulls/{pull['number']}/update-branch"
    respuesta = cliente.request("PUT", ruta, body={"expected_head_sha": "a" * 40})
    assert respuesta.status == 202
    assert pull["head"]["sha"] != "a" * 40


def test_update_branch_con_otra_cabeza_da_422(doble_github: FakeGitHub) -> None:
    pull = doble_github.add_pull("feat/x", head_sha="a" * 40)
    cliente = GitHub(doble_github, allow_update_branch=True)
    ruta = f"repos/{doble_github.repo}/pulls/{pull['number']}/update-branch"
    with pytest.raises(GitHubError) as error:
        cliente.put(ruta, {"expected_head_sha": "b" * 40})
    assert error.value.status == 422
    assert pull["head"]["sha"] == "a" * 40


def test_update_branch_con_conflicto_apaga_mergeable(doble_github: FakeGitHub) -> None:
    pull = doble_github.add_pull("feat/x", head_sha="a" * 40)
    doble_github.update_refusal = "conflicto"
    cliente = GitHub(doble_github, allow_update_branch=True)
    ruta = f"repos/{doble_github.repo}/pulls/{pull['number']}/update-branch"
    with pytest.raises(GitHubError) as error:
        cliente.put(ruta, {"expected_head_sha": "a" * 40})
    assert error.value.status == 422
    assert pull["mergeable"] is False
