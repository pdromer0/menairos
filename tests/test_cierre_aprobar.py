"""Tests de ``menairos cierre N --aprobar`` en el camino automático (T-19).

El PR de cierre es de la App y el ruleset exige ``politica``: ``--aprobar``
comprueba él mismo los checks obligatorios y la aprobación vigente justo antes del
``PUT`` (la cuenta de Pedro es excepción del ruleset), fusiona con ``sha``,
publica el N.1, pone su marca y lanza el orquestador. git es de verdad y GitHub es
el doble, que fusiona sin mirar nada. Datos sintéticos.
"""

from pathlib import Path
from typing import Any

import pytest
from ayuda_cierre import MINI, N1, RAMA, REPO, Automatico, crear_automatico
from ayuda_sincronizar import git

from menairos import task_files
from menairos.milestone_closing import STEPS, Closing


def _pasos(cierre: Closing) -> dict[str, str]:
    return {paso["paso"]: paso["estado"] for paso in cierre.steps}


def _codigos(cierre: Closing) -> list[str]:
    return [error["codigo"] for error in cierre.errors]


def _issues_n1(e: Automatico) -> list[dict[str, Any]]:
    return [
        i
        for i in e.doble.issues.values()
        if "pull_request" not in i and "menairos:tarea=" in (i["body"] or "")
    ]


def test_el_cierre_automatico_completo(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path)
    cierre = e.cierra()
    assert cierre.errors == [] and cierre.ok, cierre.steps
    assert cierre.path == "automatico"
    assert list(_pasos(cierre)) == list(STEPS)
    assert _pasos(cierre)["aprobacion"] == "ok"
    assert _pasos(cierre)["fusion"] == "hecho"
    escrituras = e.escrituras()
    assert escrituras[0] == ("PUT", f"{REPO}/pulls/{e.pr}/merge")
    assert escrituras[-1] == (
        "POST",
        f"{REPO}/actions/workflows/orquestador.yml/dispatches",
    )
    [issue] = _issues_n1(e)
    assert issue["milestone"]["title"] == MINI
    assert "menairos:tarea=T-04 hito=1 " in issue["body"]
    [grupo] = [m for m in e.doble.milestones if m["title"] == MINI]
    tareas = [{"id": "T-04", "rama": "fix/h1.1-v2"}]
    assert task_files.publication_mark(1, tareas) in grupo["description"]
    assert e.doble.dispatches == [("orquestador.yml", {"ref": "main"})]
    assert cierre.next is not None and "el orquestador" in cierre.next
    # La salida lista todo lo que se escribió, también la publicación del N.1.
    listadas = [(w["metodo"], w["ruta"].removeprefix("repos/")) for w in cierre.writes]
    assert listadas == escrituras


def _para_sin_escribir(e: Automatico, codigo: str) -> str:
    """Para con ese código sin escribir nada en GitHub; da el mensaje."""
    cierre = e.cierra()
    assert codigo in _codigos(cierre), cierre.errors
    assert not cierre.ok
    assert e.escrituras() == []
    assert not e.doble.pulls[e.pr]["merged"]
    return cierre.errors[0]["mensaje"]


# ── Los checks obligatorios del ruleset (R-36) ──────────────────────────────


@pytest.mark.parametrize(
    "cambio",
    [{"ci": "failure"}, {"CodeQL": "cancelled"}, {"politica": "cancelled"}],
    ids=["ci", "codeql", "politica-cancelado"],
)
def test_un_check_obligatorio_en_rojo_para_sin_escribir(
    tmp_path: Path, cambio: dict[str, str]
) -> None:
    e = crear_automatico(tmp_path)
    e.checks(e.cabeza(RAMA) or "", **cambio)  # el más nuevo de cada nombre
    nombre = next(iter(cambio))
    assert f"«{nombre}»" in _para_sin_escribir(e, "ci-rojo")


@pytest.mark.parametrize("nombre", ["ci", "politica", "CodeQL"])
def test_neutral_solo_vale_para_revision(tmp_path: Path, nombre: str) -> None:
    e = crear_automatico(tmp_path)
    e.checks(e.cabeza(RAMA) or "", **{nombre: "neutral"})
    _para_sin_escribir(e, "ci-rojo")


def test_revision_en_success_tambien_vale(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path)
    e.checks(e.cabeza(RAMA) or "", revision="success")
    assert e.cierra().ok


def test_un_check_con_el_nombre_pero_de_otra_app_no_cuenta(tmp_path: Path) -> None:
    """El ``ci`` de otra App en verde no sustituye al de GitHub Actions en rojo."""
    e = crear_automatico(tmp_path)
    cabeza = e.cabeza(RAMA) or ""
    e.checks(cabeza, ci="failure")
    e.doble.add_check("ci", "success", sha=cabeza, app={"id": 1, "slug": "otra"})
    _para_sin_escribir(e, "ci-rojo")


def test_un_check_que_no_esta_se_espera_y_no_se_fusiona(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path)
    e.doble.check_runs = [c for c in e.doble.check_runs if c["name"] != "CodeQL"]
    mensaje = _para_sin_escribir(e, "ci-en-marcha")
    assert "«CodeQL»" in mensaje


def test_un_check_no_obligatorio_en_rojo_no_cuenta(tmp_path: Path) -> None:
    """P2: lo que deja un ``revisar`` cortado y recuperado, como en el #78."""
    e = crear_automatico(tmp_path)
    cabeza = e.cabeza(RAMA) or ""
    acciones = {"id": 15368, "slug": "github-actions"}
    e.doble.add_check("publicar / publicar", "failure", sha=cabeza, app=acciones)
    e.doble.add_check("sesion / sesion", "cancelled", sha=cabeza, app=acciones)
    assert e.cierra().ok


# ── La aprobación vigente justo antes del PUT (R-27) ────────────────────────


def test_sin_aprobado_pedro_no_se_fusiona(tmp_path: Path) -> None:
    """``politica`` retiene el PR (``failure``): lo que falta es la aprobación."""
    e = crear_automatico(tmp_path, aprobar=False)
    assert "aprobado-pedro" in _para_sin_escribir(e, "sin-aprobacion")


def test_sin_aprobacion_y_con_politica_aun_verde_tampoco(tmp_path: Path) -> None:
    """El recálculo de ``politica`` aún no ha llegado: lo ve ``decide``."""
    e = crear_automatico(tmp_path, aprobar=False)
    e.checks(e.cabeza(RAMA) or "")  # politica en success, sin el evento
    _para_sin_escribir(e, "sin-aprobacion")


def test_la_salida_tiene_un_solo_paso_de_cada(tmp_path: Path) -> None:
    cierre = crear_automatico(tmp_path).cierra()
    assert [p["paso"] for p in cierre.steps] == list(STEPS)


def test_una_rama_por_detras_con_otro_toml_en_main_dice_que_va_detras(
    tmp_path: Path,
) -> None:
    """Otro PR cambió menairos.toml en main: no es un ajuste de más."""
    e = crear_automatico(tmp_path)
    git(e.raiz, "switch", "-q", "main")
    ruta = e.raiz / "menairos.toml"
    ruta.write_text(ruta.read_text("utf-8") + "\n[autonomia]\nparalelismo = 2\n")
    e.sube("otro PR en main")
    git(e.raiz, "switch", "-q", RAMA)
    e.doble.behind_by = 1
    _para_sin_escribir(e, "rama-por-detras")


def test_un_obligatorio_sin_app_vale_como_commit_status(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path)
    e.doble.required_checks = [*e.doble.required_checks, "externo"]
    estado = {"sha": "*", "context": "externo", "state": "failure"}
    e.doble.statuses.append(estado)
    assert "«externo»" in _para_sin_escribir(e, "ci-rojo")
    estado["state"] = "success"
    assert e.cierra().ok


def test_repetir_un_cierre_hecho_no_dice_hecho_en_el_mini_hito(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path)
    assert e.cierra().ok
    git(e.raiz, "fetch", "-q", "origin", "main")
    otra = e.cierra()
    assert otra.ok, otra.errors
    assert _pasos(otra)["mini-hito"] == _pasos(otra)["marca"] == "sin cambios"


def test_la_aprobacion_retirada_con_politica_aun_verde_no_fusiona(
    tmp_path: Path,
) -> None:
    e = crear_automatico(tmp_path)
    e.quita()
    _para_sin_escribir(e, "sin-aprobacion")


def test_una_aprobacion_de_otra_cuenta_no_vale(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path, aprobar=False)
    otra = {"login": "colaboradora", "type": "User", "id": 7}
    e.doble.add_event(e.pr, "labeled", actor=otra, created_at="2026-01-02T03:10:00Z")
    _para_sin_escribir(e, "sin-aprobacion")


def test_una_aprobacion_de_una_cabeza_anterior_con_otro_diff_no_vale(
    tmp_path: Path,
) -> None:
    """Pedro aprobó la cabeza de antes, y después cambió el diff propio del PR.

    Con ``main`` = la cabeza (``decide`` sin ``head_of``) los dos diffs propios
    saldrían vacíos y la aprobación parecería vigente.
    """
    e = crear_automatico(tmp_path)
    antes = e.cabeza(RAMA)
    e.marca({"\nVersión: 0.1.0\n": "\nVersión: 0.1.1\n"})
    nueva = e.sube("otra versión")
    e.doble.add_activity(
        RAMA, "push", nueva, "2026-01-02T03:30:00Z", before=antes or ""
    )
    e.checks(nueva)
    _para_sin_escribir(e, "sin-aprobacion")


def test_el_pr_de_cierre_que_no_es_de_la_app_para(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path)
    e.doble.pulls[e.pr]["user"] = {"login": "ejemplo", "type": "User", "id": 1}
    # Antes de leer nada más: el PR de cierre de un proyecto así lo abre «cerrar».
    assert "lo abre «cerrar»" in _para_sin_escribir(e, "pr-no-de-la-app")


def test_la_cabeza_cambia_entre_la_comprobacion_y_la_fusion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un push mientras se esperan los checks: la relectura lo ve y no fusiona."""
    from menairos import milestone_closing

    e = crear_automatico(tmp_path)
    original = milestone_closing._Runner._wait_checks  # pyright: ignore[reportPrivateUsage]

    def con_push(runner: Any) -> None:
        original(runner)
        e.doble.pulls[e.pr]["head"]["sha"] = "f" * 40
        e.doble.heads = lambda rama: "f" * 40

    monkeypatch.setattr(milestone_closing._Runner, "_wait_checks", con_push)  # pyright: ignore[reportPrivateUsage]
    # La relectura del PR, antes de los eventos: también en el camino del H0.
    assert "desde la comprobación" in _para_sin_escribir(e, "cabeza-cambiada")


def test_un_check_que_pasa_a_rojo_antes_del_put_para(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from menairos import milestone_closing

    e = crear_automatico(tmp_path)
    original = milestone_closing._Runner._wait_checks  # pyright: ignore[reportPrivateUsage]

    def con_rojo(runner: Any) -> None:
        original(runner)
        e.checks(e.cabeza(RAMA) or "", ci="failure")

    monkeypatch.setattr(milestone_closing._Runner, "_wait_checks", con_rojo)  # pyright: ignore[reportPrivateUsage]
    _para_sin_escribir(e, "ci-rojo")


def test_un_409_al_fusionar_para_sin_escribir_nada_mas(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path)
    ruta = f"repos/{REPO}/pulls/{e.pr}/merge"
    e.doble.fail(409, path=ruta)
    cierre = e.cierra()
    assert _codigos(cierre) == ["cabeza-cambiada"]
    assert e.escrituras() == [("PUT", f"{REPO}/pulls/{e.pr}/merge")]
    assert cierre.writes == []  # rechazada: no se hizo
    assert "No se guardó" not in cierre.errors[0]["mensaje"]


def test_un_405_al_fusionar_para(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path)
    e.doble.fail(405, path=f"repos/{REPO}/pulls/{e.pr}/merge")
    cierre = e.cierra()
    assert _codigos(cierre) == ["no-fusionable"]
    assert e.escrituras() == [("PUT", f"{REPO}/pulls/{e.pr}/merge")]


def test_la_fusion_lleva_el_sha_de_la_cabeza_comprobada(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path)
    cabeza = e.cabeza(RAMA)
    assert e.cierra().ok
    [fusion] = e.doble.calls_to("PUT", ".*/merge")
    assert fusion.body["sha"] == cabeza
    assert fusion.body["merge_method"] == "squash"


# ── Las comprobaciones del informe (R-05) y el N.1 ──────────────────────────


def test_una_no_ejecutada_para_sin_escribir(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path, resultado_v2="no-ejecutada")
    assert "V2" in _para_sin_escribir(e, "no-ejecutada")


@pytest.mark.parametrize(("orden", "n1"), [("falla", True), ("pasa", False)])
def test_una_no_ejecutada_juzgada_por_pedro_sigue(
    tmp_path: Path, orden: str, n1: bool
) -> None:
    e = crear_automatico(tmp_path, resultado_v2="no-ejecutada", corregir=f"V2: {orden}")
    cierre = e.cierra()
    assert cierre.ok, cierre.errors
    assert bool(_issues_n1(e)) is n1
    assert bool(e.doble.dispatches) is n1


def test_sin_fallos_no_hay_n1_ni_marca_ni_orquestador(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path, roja=False)
    cierre = e.cierra()
    assert cierre.ok, cierre.errors
    assert _issues_n1(e) == []
    assert _pasos(cierre)["marca"] == _pasos(cierre)["orquestador"] == "sin cambios"
    assert e.doble.dispatches == []
    assert [m["title"] for m in e.doble.milestones] == []
    assert cierre.next == "/crear-spec --siguiente"


def test_al_siguiente_hito_no_entra_en_el_n1(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path, corregir="V2: al siguiente hito")
    cierre = e.cierra()
    assert cierre.ok, cierre.errors
    assert _issues_n1(e) == [] and e.doble.dispatches == []


def test_al_siguiente_hito_sin_revision_de_pedro_para(tmp_path: Path) -> None:
    """P10: la marca del registro tiene que salir de un «Request changes» suyo."""
    e = crear_automatico(tmp_path, corregir="V2: al siguiente hito")
    e.doble.reviews[e.pr] = []
    assert "V2" in _para_sin_escribir(e, "marca-sin-revision")


def test_una_revision_de_otra_cuenta_no_cuenta(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path, corregir="V2: al siguiente hito")
    e.doble.reviews[e.pr] = []
    otra = {"login": "colaboradora", "type": "User", "id": 7}
    e.revision("V2: al siguiente hito", autor=otra)
    _para_sin_escribir(e, "marca-sin-revision")


def test_un_n1_distinto_del_de_los_registros_para(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path)
    ruta = e.raiz / N1
    ruta.write_text(ruta.read_text("utf-8").replace("fix/h1.1-v2", "fix/h1.1-x"))
    e.sube("N.1 a mano")
    e.checks(e.cabeza(RAMA) or "")
    _para_sin_escribir(e, "n1-distinto")


def test_un_n1_sin_fallos_que_cuenten_para(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path, roja=False)
    (e.raiz / N1).write_text("hito: 1\n", "utf-8")
    e.sube("N.1 sobrante")
    e.checks(e.cabeza(RAMA) or "")
    _para_sin_escribir(e, "n1-distinto")


def test_el_milestone_del_n1_de_otra_cuenta_para_antes_de_escribir(
    tmp_path: Path,
) -> None:
    e = crear_automatico(tmp_path)
    otra = {"login": "colaboradora", "type": "User", "id": 7}
    e.doble.add_milestone(MINI, creator=otra)
    _para_sin_escribir(e, "milestone-ajeno")


def test_el_orquestador_sin_permiso_queda_para_pedro(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path)
    e.doble.dispatch_status = 404
    cierre = e.cierra()
    assert _pasos(cierre)["orquestador"] == "manual"
    assert not cierre.ok
    assert any("orquestador.yml/dispatches" in orden for orden in cierre.commands)
    assert not any(w["ruta"].endswith("/dispatches") for w in cierre.writes)
    assert _pasos(cierre)["marca"] == "hecho"


def test_el_dispatch_con_la_respuesta_de_2026_03_10_tambien_vale(
    tmp_path: Path,
) -> None:
    e = crear_automatico(tmp_path)
    e.doble.dispatch_status = 200
    assert e.cierra().ok


def test_en_seco_no_escribe_y_ensena_la_publicacion_y_el_dispatch(
    tmp_path: Path,
) -> None:
    e = crear_automatico(tmp_path)
    cierre = e.cierra(seco=True)
    assert cierre.ok, cierre.errors
    assert e.escrituras() == []
    pasos = _pasos(cierre)
    assert pasos["aprobacion"] == "ok"
    assert (pasos["fusion"], pasos["marca"], pasos["orquestador"]) == (
        "haría",
        "haría",
        "haría",
    )
    rutas = [(w["metodo"], w["ruta"]) for w in cierre.writes]
    assert rutas == [
        ("PUT", f"repos/{REPO}/pulls/{e.pr}/merge"),
        *[("POST", f"repos/{REPO}/labels")] * 10,  # 9 base y area:correccion
        ("POST", f"repos/{REPO}/milestones"),
        ("POST", f"repos/{REPO}/issues"),
        ("PATCH", f"repos/{REPO}/milestones/«el número del milestone nuevo»"),
        ("POST", f"repos/{REPO}/git/refs"),
        ("POST", f"repos/{REPO}/releases"),
        ("POST", f"repos/{REPO}/actions/workflows/orquestador.yml/dispatches"),
    ]
    [marca] = [w for w in cierre.writes if w["metodo"] == "PATCH"]
    tareas = [{"id": "T-04", "rama": "fix/h1.1-v2"}]
    assert marca["cuerpo"] == {"description": task_files.publication_mark(1, tareas)}


# ── El cambio de menairos.toml: exactamente los ajustes aceptados (R-04) ────


def _ajustes() -> list[Any]:
    from menairos import closing_adjustments as ca

    return [
        ca.Adjustment("A1", "guardarrailes.sesiones_por_tarea", 10),
        ca.Adjustment("A2", "guardarrailes.max_turnos.revision", 30),
    ]


def test_los_ajustes_aceptados_entran_con_la_fusion(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path, ajustes=_ajustes(), corregir="A1: acepto")
    cierre = e.cierra()
    assert cierre.ok, cierre.errors
    assert "sesiones_por_tarea = 10" in e.en_main("menairos.toml")
    assert "max_turnos" not in e.en_main("menairos.toml")


def _cambia_toml(e: Automatico, texto: str) -> None:
    ruta = e.raiz / "menairos.toml"
    ruta.write_text(ruta.read_text("utf-8") + texto, encoding="utf-8")
    e.sube("toml a mano")
    e.checks(e.cabeza(RAMA) or "")


def test_un_ajuste_de_mas_para(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path, ajustes=_ajustes(), corregir="A1: acepto")
    _cambia_toml(e, "\n[autonomia]\nparalelismo = 3\n")
    e.aprueba("2026-01-02T03:40:00Z")  # Pedro aprueba también esta cabeza
    _para_sin_escribir(e, "ajustes-distintos")


def test_un_ajuste_de_menos_para(tmp_path: Path) -> None:
    """Pedro aceptó A2 en una segunda revisión, pero su corregir no llegó."""
    e = crear_automatico(tmp_path, ajustes=_ajustes(), corregir="A1: acepto")
    e.revision("A2: acepto")
    assert "A1, A2" in _para_sin_escribir(e, "ajustes-distintos")


def test_un_aceptado_que_no_pidio_pedro_para(tmp_path: Path) -> None:
    e = crear_automatico(tmp_path, ajustes=_ajustes(), corregir="A1: acepto")
    e.doble.reviews[e.pr] = []
    _para_sin_escribir(e, "ajustes-distintos")


def test_las_revisiones_se_leen_por_su_gramatica_en_orden(tmp_path: Path) -> None:
    """Un «relanzar» o un «rechazo» de una revisión anterior no paran (I3)."""
    e = crear_automatico(
        tmp_path,
        ajustes=_ajustes(),
        revisiones=("A1: rechazo\nV9: relanzar\n",),
        corregir="A1: acepto",
    )
    assert e.cierra().ok


def test_en_el_camino_del_h0_los_aceptados_salen_del_informe(tmp_path: Path) -> None:
    """Menairos en manual (R-01): sin «politica», los escribe la sesión local."""
    from ayuda_cierre import crear

    from menairos import closing_adjustments as ca
    from menairos import closing_marks

    e = crear(tmp_path)
    ajuste = ca.Adjustment("A1", "guardarrailes.sesiones_por_tarea", 10)
    e.marca({f"\n{ca.NONE}\n\n## Lecciones": f"\n{ajuste.line()}\n\n## Lecciones"})
    closing_marks.apply_marks(e.raiz, 1, "A1: acepto", correction=False)
    e.sube("ajustes")
    assert e.cierra().ok
    assert "sesiones_por_tarea = 10" in e.en_main("menairos.toml")


def test_en_el_camino_del_h0_un_ajuste_no_aceptado_en_el_toml_para(
    tmp_path: Path,
) -> None:
    from ayuda_cierre import crear

    e = crear(tmp_path)
    (e.raiz / "menairos.toml").write_text(
        (e.raiz / "menairos.toml").read_text("utf-8")
        + "\n[autonomia]\nparalelismo = 3\n",
        "utf-8",
    )
    e.sube("toml a mano")
    cierre = e.cierra()
    assert "ajustes-distintos" in _codigos(cierre)
    assert e.escrituras() == []


def test_en_el_camino_del_h0_un_n1_en_el_pr_para(tmp_path: Path) -> None:
    from ayuda_cierre import crear

    e = crear(tmp_path)
    (e.raiz / N1).write_text("hito: 1\n", "utf-8")
    e.sube("N.1")
    cierre = e.cierra()
    assert _codigos(cierre) == ["n1-en-manual"]
    assert e.escrituras() == []


def test_el_cierre_manual_sin_aprobado_pedro_fusiona(tmp_path: Path) -> None:
    """R-27: sin «politica» en el ruleset no se exige la aprobación."""
    from ayuda_cierre import crear

    e = crear(tmp_path)
    cierre = e.cierra()
    assert cierre.ok and e.doble.pulls[e.pr]["merged"]
    assert _pasos(cierre)["aprobacion"] == "ok"
    assert not any(c.path.endswith("/events") for c in e.doble.calls)


# ── Repetir tras un corte: no duplica nada ni vuelve a fusionar ─────────────


@pytest.fixture(scope="module")
def referencia(
    tmp_path_factory: pytest.TempPathFactory,
) -> tuple[dict[str, object], list[int]]:
    e = crear_automatico(tmp_path_factory.mktemp("referencia-auto"))
    assert e.cierra().ok
    escriben = [n for n, c in enumerate(e.doble.calls, start=1) if c.method != "GET"]
    return _estado(e), escriben


def _estado(e: Automatico) -> dict[str, object]:
    estado = e.estado()
    estado["descripciones"] = [m["description"] for m in e.doble.milestones]
    return estado


def test_la_referencia_escribe_lo_calculado(
    referencia: tuple[dict[str, object], list[int]],
) -> None:
    """17: la fusión, las 9 etiquetas base y ``area:correccion``, el milestone y el
    issue del N.1, la marca, la etiqueta de versión, la Release y el dispatch."""
    _, escriben = referencia
    assert len(escriben) == 17


@pytest.mark.parametrize("guardada", [False, True], ids=["rechazada", "guardada-502"])
@pytest.mark.parametrize("escritura", range(1, 17))
def test_repetir_tras_un_corte_despues_de_la_fusion_acaba_igual(
    tmp_path: Path,
    referencia: tuple[dict[str, object], list[int]],
    escritura: int,
    guardada: bool,
) -> None:
    esperado, escriben = referencia
    e = crear_automatico(tmp_path)
    e.doble.fail(502 if guardada else 422, call=escriben[escritura], apply=guardada)
    primera = e.cierra()
    assert not primera.ok
    git(e.raiz, "fetch", "-q", "origin", "main")
    segunda = e.cierra()
    assert segunda.ok, segunda.errors
    assert _estado(e) == esperado
    assert len(e.doble.calls_to("PUT", ".*/merge")) == 1
    assert e.doble.dispatches  # el orquestador acaba lanzado
