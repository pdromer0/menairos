"""Tests de ``menairos cierre`` (T-25): los pasos en orden, repetir y ``--seco``.

git es de verdad y GitHub es el doble, que fusiona sin mirar los checks (como si
Pedro se saltara el ruleset): lo único que puede parar un ``ci`` en rojo es la orden.
"""

import json
import re
from pathlib import Path

import pytest
from ayuda_cierre import (
    BACKLOG,
    INFORME,
    LECCION,
    METODO,
    MINI,
    OJO,
    RAMA,
    REPO,
    SIN_LECCIONES,
    T01,
    T02,
    VEREDICTOS,
    Escenario,
    crear,
    tareas,
)
from ayuda_sincronizar import git

from menairos import cli
from menairos.github import GIT_CREDENTIAL
from menairos.milestone_closing import STEPS, Closing
from menairos.milestone_report import LESSONS_HELP

ADR = "docs/decisiones/0002-decision-t-01-d4.md"


def _pasos(cierre: Closing) -> dict[str, str]:
    return {paso["paso"]: paso["estado"] for paso in cierre.steps}


def _mensaje(cierre: Closing, paso: str) -> str:
    return next(p["mensaje"] for p in cierre.steps if p["paso"] == paso)


def _sin_nada(carpeta: Path) -> Escenario:
    """Todo aceptado, sin fallos ni lecciones."""
    aceptadas = dict.fromkeys(VEREDICTOS, "aceptada")
    return crear(
        carpeta,
        veredictos=aceptadas,
        marcas={
            f"- [!] {OJO}\n  fallo: no carga": f"- [x] {OJO}",
            f"{LESSONS_HELP}\n\n- {LECCION}\n": SIN_LECCIONES,
        },
    )


# ── Un cierre completo ──────────────────────────────────────────────────────


def test_el_cierre_completo_hace_los_pasos_en_orden(tmp_path: Path) -> None:
    """Las 9 escrituras calculadas a mano en el plan (4.5), una a una y en orden.

    Desde T-19 (P16) la fusión va antes que cualquier otra escritura en GitHub, y
    en el camino del H0 no hay marca de publicación ni orquestador.
    """
    e = crear(tmp_path)
    cierre = e.cierra()
    assert cierre.errors == [] and cierre.ok, cierre.steps
    assert list(_pasos(cierre)) == list(STEPS)
    assert cierre.path == "manual"
    sin_n1 = {"marca", "orquestador"}
    assert {p: s for p, s in _pasos(cierre).items() if p in sin_n1} == dict.fromkeys(
        sin_n1, "sin cambios"
    )
    assert {s for p, s in _pasos(cierre).items() if p not in sin_n1} == {"ok", "hecho"}
    assert e.escrituras() == [
        ("PUT", f"{REPO}/pulls/{e.pr}/merge"),
        ("POST", f"{REPO}/milestones"),
        ("POST", f"{REPO}/issues"),
        ("POST", f"{REPO}/issues"),
        ("POST", f"{REPO}/milestones"),
        ("POST", f"{REPO}/issues"),
        ("POST", f"{REPO}/git/refs"),
        ("POST", f"{REPO}/releases"),
        ("POST", f"{METODO}/issues"),
    ]
    estado = e.estado()
    assert estado["milestones"] == [BACKLOG, MINI]
    assert [(i[0], i[2], i[3]) for i in estado["issues"]] == [
        ("Corregir T-01-D3: Decisión T-01-D3", ["tipo:idea"], BACKLOG),
        ("Corregir T-02-D1: Decisión T-02-D1", ["tipo:idea"], BACKLOG),
        ("Fallo: La segunda se ve bien", ["tipo:bug"], MINI),
    ]
    assert [(i[0], i[2]) for i in estado["lecciones"]] == [
        ("Lección: Una lección de prueba", ["tipo:idea"])
    ]
    assert estado["tags"] == {"v0.1.0": True}
    assert cierre.next == f"el mini-hito de corrección: «{MINI}»"


def test_lo_que_queda_en_main_es_lo_calculado(tmp_path: Path) -> None:
    e = crear(tmp_path)
    antes = {f: e.en_main(f) for f in (T01, T02)}
    assert e.cierra().ok
    lineas = {f: len(re.findall(r"^ +revision: ", e.en_main(f), re.M)) for f in antes}
    assert lineas == {T01: 3, T02: 1}
    for fichero, texto in antes.items():
        sin = re.sub(r"\n +revision: \S+", "", e.en_main(fichero))
        assert sin == texto
    adr = e.en_main(ADR)
    assert "- **Origen:** T-01-D4, cierre del hito 1\n" in adr
    assert "- **Decidido por:** agente, validado por Pedro\n" in adr
    assert "[0002](0002-decision-t-01-d4.md)" in e.en_main("docs/decisiones/README.md")


def test_la_salida_dice_que_el_pr_quedo_fusionado(tmp_path: Path) -> None:
    """En la prueba real decía ``false`` tras fusionarlo. En seco sigue abierto."""
    e = crear(tmp_path)
    seco = e.cierra(seco=True)
    assert seco.pull is not None and seco.pull["fusionado"] is False
    cierre = e.cierra()
    assert cierre.ok and _pasos(cierre)["fusion"] == "hecho"
    datos = cli._closing_json(cierre)  # pyright: ignore[reportPrivateUsage]
    assert datos["pr"] == {
        "numero": e.pr,
        "url": f"https://github.com/{REPO}/pull/{e.pr}",
        "fusionado": True,
    }


def test_la_fusion_es_un_squash_del_commit_subido(tmp_path: Path) -> None:
    e = crear(tmp_path)
    assert e.cierra().ok
    subido = git(e.raiz, "rev-parse", RAMA)
    [fusion] = e.doble.calls_to("PUT", ".*/merge")
    assert fusion.body == {
        "merge_method": "squash",
        "sha": subido,
        "commit_title": f"chore: cierre del hito 1 (#{e.pr})",
        "commit_message": "",
    }
    fusionado = git(e.origen, "rev-parse", "main")
    [ref] = e.doble.calls_to("POST", ".*/git/refs")
    assert ref.body == {"ref": "refs/tags/v0.1.0", "sha": fusionado}
    assert fusionado != subido
    [release] = e.doble.calls_to("POST", ".*/releases")
    assert release.body == {
        "tag_name": "v0.1.0",
        "target_commitish": fusionado,
        "name": "v0.1.0",
        "body": (
            "Cierre del hito 1: Hito 1 — Ejemplo\n\n[Informe del hito]"
            f"(https://github.com/{REPO}/blob/{fusionado}/{INFORME})"
        ),
    }


def test_el_commit_y_el_push_llevan_justo_lo_suyo(tmp_path: Path) -> None:
    e = crear(tmp_path)
    cierre = e.cierra()
    assert cierre.ok
    indice = "docs/decisiones/README.md"
    ficheros = [T01, T02, ADR, indice]
    traer = [*("git", *GIT_CREDENTIAL, "fetch", "--no-tags", "origin")]
    traer.append("refs/heads/main:refs/remotes/origin/main")
    assert e.sistema.escriben() == [
        traer,  # T-19: main al día, para comparar menairos.toml con él
        ["git", "add", "--", *ficheros],
        [
            *("git", "commit", "--quiet", "-m", "chore: cierre del hito 1"),
            *("--", *ficheros),
        ],
        [
            *("git", *GIT_CREDENTIAL, "push", "--no-follow-tags"),
            *("--recurse-submodules=no", "origin"),
            f"refs/heads/{RAMA}:refs/heads/{RAMA}",
        ],
    ]


def test_sin_marcadas_que_tocar_ni_fallos_el_cierre_sigue(tmp_path: Path) -> None:
    e = _sin_nada(tmp_path)
    cierre = e.cierra()
    assert cierre.ok, cierre.errors
    pasos = _pasos(cierre)
    for paso in ("correcciones", "mini-hito", "adrs", "lecciones"):
        assert pasos[paso] == "sin cambios"
    assert e.escrituras() == [
        ("PUT", f"{REPO}/pulls/{e.pr}/merge"),
        ("POST", f"{REPO}/git/refs"),
        ("POST", f"{REPO}/releases"),
    ]
    assert cierre.next == "/crear-spec --siguiente"


def test_un_hito_sin_decisiones_marcadas_no_hace_ningun_commit(tmp_path: Path) -> None:
    e = crear(tmp_path, veredictos={}, cambios={T01: None, T02: None})
    cierre = e.cierra()
    assert cierre.ok, cierre.errors
    assert _pasos(cierre)["veredictos"] == _pasos(cierre)["rama"] == "sin cambios"
    assert all("fetch" in orden for orden in e.sistema.escriben())  # solo traer main


def test_las_etiquetas_que_faltan_se_crean_solo_en_el_proyecto(tmp_path: Path) -> None:
    """11 escrituras: las 9 y las dos etiquetas."""
    e = crear(tmp_path, etiquetas=())
    assert e.cierra().ok
    assert len(e.escrituras()) == 11
    assert e.estado()["etiquetas"] == ["tipo:bug", "tipo:idea"]
    assert e.metodo.labels == []
    assert e.estado()["lecciones"][0][2] == []


# ── El milestone de las correcciones ────────────────────────────────────────

SIGUIENTE = "Hito 2 — El siguiente"
CON_SIGUIENTE = {"docs/specs/hito-2.tareas.yaml": tareas(2, SIGUIENTE)}


def test_las_correcciones_van_al_hito_siguiente_si_ya_existe(tmp_path: Path) -> None:
    e = crear(tmp_path, cambios=CON_SIGUIENTE)
    e.doble.add_milestone(SIGUIENTE)
    assert e.cierra().ok
    assert e.estado()["milestones"] == [SIGUIENTE, MINI]
    assert [i[3] for i in e.estado()["issues"]] == [SIGUIENTE, SIGUIENTE, MINI]


def test_si_el_hito_siguiente_no_esta_publicado_van_a_backlog(tmp_path: Path) -> None:
    e = crear(tmp_path, cambios=CON_SIGUIENTE)
    assert e.cierra().ok
    assert e.estado()["milestones"] == [BACKLOG, MINI]


def test_un_backlog_cerrado_se_usa_con_un_aviso(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.doble.add_milestone(BACKLOG, state="closed")
    cierre = e.cierra()
    assert cierre.ok
    assert [a["codigo"] for a in cierre.warnings] == ["milestone-cerrado"]
    assert e.estado()["milestones"] == [BACKLOG, MINI]


# ── Repetir ─────────────────────────────────────────────────────────────────


def test_repetir_un_cierre_hecho_no_escribe_nada(tmp_path: Path) -> None:
    e = crear(tmp_path)
    assert e.cierra().ok
    estado, escrituras = e.estado(), len(e.escrituras())
    e.sistema.git.clear()
    git(e.raiz, "fetch", "-q", "origin", "main")
    git(e.raiz, "switch", "-q", "main")
    git(e.raiz, "merge", "-q", "--ff-only", "origin/main")
    otra = e.cierra()
    assert otra.ok, otra.errors
    assert set(_pasos(otra).values()) == {"ok", "sin cambios"}
    assert "ya está fusionado" in _mensaje(otra, "pr")
    assert "ya existe" in _mensaje(otra, "etiqueta")
    assert len(e.escrituras()) == escrituras and e.estado() == estado
    [traer] = e.sistema.escriben()  # con la misma sesión que el push
    assert traer[1:] == [
        *GIT_CREDENTIAL,
        "fetch",
        "--no-tags",
        "origin",
        "refs/heads/main:refs/remotes/origin/main",
    ]


@pytest.fixture(scope="module")
def referencia(
    tmp_path_factory: pytest.TempPathFactory,
) -> tuple[dict[str, object], list[int]]:
    """El estado de un cierre sin fallos y qué llamadas de GitHub escriben."""
    e = crear(tmp_path_factory.mktemp("referencia"))
    assert e.cierra().ok
    escriben = [n for n, c in enumerate(e.doble.calls, start=1) if c.method != "GET"]
    return e.estado(), escriben


@pytest.mark.parametrize("guardada", [False, True], ids=["rechazada", "guardada-502"])
@pytest.mark.parametrize("escritura", range(9))
def test_repetir_tras_un_fallo_en_cada_escritura_acaba_igual(
    tmp_path: Path,
    referencia: tuple[dict[str, object], list[int]],
    escritura: int,
    guardada: bool,
) -> None:
    """Sin duplicar issues, ADR, etiquetas ni Releases (criterio de T-25)."""
    esperado, escriben = referencia
    assert len(escriben) == 9
    e = crear(tmp_path)
    e.doble.fail(502 if guardada else 422, call=escriben[escritura], apply=guardada)
    primera = e.cierra()
    fusion = escritura == 0  # desde T-19 (P16) la fusión es la primera escritura
    if guardada and fusion:
        assert primera.ok, primera.errors  # leyendo el PR se ve que se fusionó
    else:
        assert not primera.ok
        motivo = "resultado desconocido" if guardada else "No se guardó"
        assert motivo in primera.errors[0]["mensaje"]
    if escritura > 0 or guardada:  # el PR ya está fusionado: se repite desde main
        git(e.raiz, "fetch", "-q", "origin", "main")
    segunda = e.cierra()
    assert segunda.ok, segunda.errors
    assert e.estado() == esperado
    fusiones = 2 if fusion and not guardada else 1  # solo se repite la rechazada
    assert len(e.doble.calls_to("PUT", ".*/merge")) == fusiones


@pytest.mark.parametrize("modo", ["antes", "despues"])
@pytest.mark.parametrize("orden", ["commit", "push"])
def test_repetir_tras_cortar_el_commit_o_el_push_acaba_igual(
    tmp_path: Path,
    referencia: tuple[dict[str, object], list[int]],
    orden: str,
    modo: str,
) -> None:
    esperado, _ = referencia
    e = crear(tmp_path)
    e.sistema.corta = {orden: modo}
    primera = e.cierra()
    assert not primera.ok and _pasos(primera)["rama"] == "error"
    assert e.doble.calls_to("PUT", ".*/merge") == []
    segunda = e.cierra()
    assert segunda.ok, segunda.errors
    assert e.estado() == esperado
    commits = [o for o in e.sistema.git if "commit" in o[:3]]
    assert len(commits) == (2 if (orden, modo) == ("commit", "antes") else 1)


def test_un_adr_cortado_y_repetido_otro_dia_es_el_mismo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """La fecha es la del commit del PR, no la del día en que se lanza la orden."""
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2020-01-02T12:00:00Z")
    e = crear(tmp_path)
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2031-01-01T12:00:00Z")
    e.sistema.corta = {"push": "antes"}
    assert not e.cierra().ok
    segunda = e.cierra()
    assert segunda.ok, segunda.errors
    assert "- **Fecha:** 2020-01-02\n" in e.en_main(ADR)


# ── En seco ─────────────────────────────────────────────────────────────────


def _foto(e: Escenario) -> tuple[object, ...]:
    ficheros = {
        str(p.relative_to(e.raiz)): p.read_bytes()
        for p in sorted(e.raiz.rglob("*"))
        if p.is_file() and ".git" not in p.relative_to(e.raiz).parts
    }
    refs = git(e.raiz, "for-each-ref"), git(e.origen, "for-each-ref")
    return ficheros, refs, git(e.raiz, "status", "--porcelain")


def test_en_seco_no_cambia_nada_y_enseña_cada_escritura(tmp_path: Path) -> None:
    e = crear(tmp_path, etiquetas=())
    antes = _foto(e)
    cierre = e.cierra(seco=True)
    assert cierre.ok, cierre.errors
    assert _foto(e) == antes
    assert e.escrituras() == [] and e.sistema.escriben() == []
    assert e.doble.sleeps == []
    sin_n1 = {"marca", "orquestador"}  # camino del H0
    assert {s for p, s in _pasos(cierre).items() if p not in sin_n1} == {"ok", "haría"}
    planeadas = [(w["metodo"], w["ruta"], w["cuerpo"]) for w in cierre.writes]
    assert len(planeadas) == 11
    assert {f["fichero"] for f in cierre.files} == {
        *(T01, T02, ADR, "docs/decisiones/README.md")
    }
    diff = next(f["diff"] for f in cierre.files if f["fichero"] == T02)
    assert re.search(r"^\+ +revision: corregir$", diff, re.M)
    assert [orden.split()[1] for orden in cierre.git] == ["add", "commit", "push"]

    e.cierra()
    hechas = [(c.method, c.path, c.body) for c in e.doble.calls if c.method != "GET"]
    assert [p[:2] for p in planeadas] == [h[:2] for h in hechas]
    for (_, _, plan), (_, _, hecho) in zip(planeadas, hechas, strict=True):
        assert plan.keys() == hecho.keys()
        for clave, valor in plan.items():
            assert valor == hecho[clave] or "«" in str(valor), (clave, valor)


def test_en_seco_un_ci_en_marcha_no_impide_nada_ni_se_espera(tmp_path: Path) -> None:
    e = crear(tmp_path)
    e.doble.check_runs.clear()
    e.doble.add_check(conclusion=None)
    cierre = e.cierra(seco=True)
    assert cierre.ok and e.doble.sleeps == []
    assert "sin terminar: «ci»" in _mensaje(cierre, "pr")
    assert json.dumps(cierre.writes, ensure_ascii=False)
