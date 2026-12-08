"""``menairos seguimiento``: el issue de seguimiento, creado y regenerado (T-12).

Se decide con un token de lectura y se escribe con el de la App. El issue se
reconoce por su marca, nunca por el título. Datos sintéticos, con el proyecto y
el doble de ``test_estado``.
"""

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from doble_github import APP_BOT, IMPOSTOR_BOT, Call, FakeGitHub, user
from test_estado import REPO, TABLA, Proyecto, completo, tarea, tareas

from menairos import cli, notices, tracking, tracking_sync
from menairos.github import GitHub, GitHubError
from menairos.spec_validation import UsageError

EJECUCION = 4242


@pytest.fixture
def proyecto(tmp_path: Path, doble_github: FakeGitHub) -> Proyecto:
    p = Proyecto(tmp_path / "proyecto", doble_github)
    completo(p)
    return p


def decide(p: Proyecto, hito: int | None = None) -> list[tracking_sync.Plan]:
    cliente = GitHub(p.doble, read_only=True)
    return tracking_sync.decide(p.raiz, REPO, hito, client=cliente)


def escribe(p: Proyecto, planes: list[tracking_sync.Plan]) -> list[dict[str, Any]]:
    p.doble.writer = APP_BOT
    return tracking_sync.apply(planes, REPO, EJECUCION, client=GitHub(p.doble))


def regenera(p: Proyecto, hito: int | None = None) -> list[dict[str, Any]]:
    return escribe(p, decide(p, hito))


def escrituras(doble: FakeGitHub) -> list[Call]:
    return [c for c in doble.calls if c.method != "GET"]


def seguimientos(p: Proyecto, hito: int = 1) -> list[dict[str, Any]]:
    return [
        i for i in p.doble.issues.values() if tracking.is_tracking(i, "ejemplo", hito)
    ]


def cuerpo(hito: int = 1, tabla: str = TABLA) -> str:
    return f"{tracking.tracking_mark(hito, EJECUCION).text}\n{tabla}"


# ── Crear ───────────────────────────────────────────────────────────────────


def test_lo_crea_con_su_marca_y_asignado_al_dueno(proyecto: Proyecto) -> None:
    [plan] = decide(proyecto)
    assert (plan.action, plan.issue, plan.table) == ("crear", None, TABLA)
    [hecho] = escribe(proyecto, [plan])
    [issue] = seguimientos(proyecto)
    assert hecho == {
        "hito": 1,
        "hecho": "creado",
        "issue": issue["number"],
        "avisos": [],
        "avisos_escritos": [],
    }
    assert issue["title"] == "Seguimiento del hito 1"
    assert issue["body"] == cuerpo()
    assert [a["login"] for a in issue["assignees"]] == ["ejemplo"]
    assert issue["labels"] == [] and issue["milestone"] is None
    assert [c.method for c in escrituras(proyecto.doble)] == ["POST"]


def test_regenerarlo_no_duplica_ni_escribe_sin_cambios(proyecto: Proyecto) -> None:
    regenera(proyecto)
    antes = len(escrituras(proyecto.doble))
    [plan] = decide(proyecto)
    assert plan.action == "nada"
    assert escribe(proyecto, [plan])[0]["hecho"] == "sin-cambios"
    assert len(escrituras(proyecto.doble)) == antes
    assert len(seguimientos(proyecto)) == 1


def test_un_cambio_reescribe_el_cuerpo_con_la_misma_marca(
    proyecto: Proyecto,
) -> None:
    regenera(proyecto)
    [issue] = seguimientos(proyecto)
    proyecto.doble.issues[3]["labels"] = []  # T-03 deja de estar en curso
    [hecho] = tracking_sync.apply(
        decide(proyecto), REPO, EJECUCION + 1, client=GitHub(proyecto.doble)
    )
    assert (hecho["hecho"], hecho["issue"]) == ("actualizado", issue["number"])
    [issue] = seguimientos(proyecto)
    assert issue["body"].startswith(tracking.tracking_mark(1, EJECUCION).text + "\n")
    assert "| T-03 · #3 | pendiente | lista |" in issue["body"]
    assert [c.method for c in escrituras(proyecto.doble)] == ["POST", "PATCH"]


def test_el_cuerpo_guardado_en_la_web_con_crlf_no_es_un_cambio(
    proyecto: Proyecto,
) -> None:
    regenera(proyecto)
    [issue] = seguimientos(proyecto)
    issue["body"] = issue["body"].replace("\n", "\r\n").rstrip()
    assert decide(proyecto)[0].action == "nada"


# ── La identidad ────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("texto", "autor"),
    [
        ("sin marca", APP_BOT),
        (cuerpo(), user("otra-persona")),
        (cuerpo(), IMPOSTOR_BOT),
        (f"Antes.\n{cuerpo()}", APP_BOT),
        (cuerpo(2), APP_BOT),
    ],
    ids=["solo-titulo", "ajeno", "impostor", "segunda-linea", "otro-hito"],
)
def test_ni_el_titulo_ni_una_marca_que_no_vale(
    proyecto: Proyecto, texto: str, autor: dict[str, Any]
) -> None:
    proyecto.doble.add_issue("Seguimiento del hito 1", texto, author=autor)
    assert decide(proyecto)[0].action == "crear"


def test_lo_encuentra_aunque_tenga_otro_titulo(proyecto: Proyecto) -> None:
    numero = proyecto.doble.add_issue("Mi tablero", cuerpo(), author=APP_BOT)["number"]
    [plan] = decide(proyecto)
    assert (plan.action, plan.issue) == ("nada", numero)


def test_cerrado_y_con_tareas_se_actualiza_sin_reabrirlo_ni_crear_otro(
    proyecto: Proyecto,
) -> None:
    numero = proyecto.doble.add_issue(
        "x", cuerpo(tabla="vieja\n"), author=APP_BOT, state="closed"
    )["number"]
    [plan] = decide(proyecto)
    assert (plan.action, plan.issue) == ("actualizar", numero)
    assert "está cerrado y quedan tareas" in plan.warnings[0]
    escribe(proyecto, [plan])
    assert proyecto.doble.issues[numero]["state"] == "closed"
    assert len(seguimientos(proyecto)) == 1


def test_con_dos_vale_el_de_numero_menor_y_nombra_los_demas(
    proyecto: Proyecto,
) -> None:
    uno = proyecto.doble.add_issue("a", cuerpo(tabla="a\n"), author=APP_BOT)["number"]
    dos = proyecto.doble.add_issue("b", cuerpo(tabla="b\n"), author=APP_BOT)["number"]
    [plan] = decide(proyecto)
    assert (plan.issue, plan.repeated) == (uno, (dos,))
    assert f"vale #{uno} y sobran #{dos}" in plan.warnings[0]
    escribe(proyecto, [plan])
    assert proyecto.doble.issues[uno]["body"] == cuerpo(tabla=plan.table)
    assert proyecto.doble.issues[dos]["body"] == cuerpo(tabla="b\n")
    assert proyecto.doble.issues[dos]["state"] == "open"


# ── Dos a la vez y escrituras cortadas ──────────────────────────────────────


def test_dos_decisiones_de_crear_dan_un_solo_issue(proyecto: Proyecto) -> None:
    primera, segunda = decide(proyecto), decide(proyecto)
    assert escribe(proyecto, primera)[0]["hecho"] == "creado"
    assert escribe(proyecto, segunda)[0]["hecho"] == "sin-cambios"
    assert len(seguimientos(proyecto)) == 1


@pytest.mark.parametrize("guardada", [False, True], ids=["rechazada", "guardada"])
def test_un_post_cortado_no_se_repite(proyecto: Proyecto, guardada: bool) -> None:
    planes = decide(proyecto)
    proyecto.doble.fail(502, method="POST", apply=guardada)
    if guardada:
        assert escribe(proyecto, planes)[0]["hecho"] == "creado"
    else:
        with pytest.raises(GitHubError):
            escribe(proyecto, planes)
        assert seguimientos(proyecto) == []
    assert len(escrituras(proyecto.doble)) == 1
    regenera(proyecto)
    assert len(seguimientos(proyecto)) == 1


def test_un_201_ilegible_se_busca_en_la_lista(proyecto: Proyecto) -> None:
    planes = decide(proyecto)
    proyecto.doble.fail(201, method="POST", apply=True, text="<html>")
    [hecho] = escribe(proyecto, planes)
    [issue] = seguimientos(proyecto)
    assert (hecho["hecho"], hecho["issue"]) == ("creado", issue["number"])


def test_un_post_dudoso_que_la_lista_aun_no_ensena_se_espera(
    proyecto: Proyecto,
) -> None:
    planes = decide(proyecto)
    doble = proyecto.doble
    doble.fail(502, method="POST", apply=True)
    listar = f"repos/{REPO}/issues"
    ocultos: dict[int, Any] = {}

    def retrasa(call: Call) -> None:
        """Las dos primeras listas tras el POST no traen el issue."""
        if call.method != "GET" or call.path.split("?")[0] != listar:
            return
        tras = [c for c in doble.calls if c.method == "POST"]
        if not tras:
            return
        listas = doble.calls[doble.calls.index(tras[0]) :]
        vistas = [c for c in listas if c.path.split("?")[0] == listar]
        nuevo = max(doble.issues)
        if len(vistas) <= 3 and nuevo not in ocultos:
            ocultos[nuevo] = doble.issues.pop(nuevo)
        elif len(vistas) > 3 and ocultos:
            doble.issues.update(ocultos)
            ocultos.clear()

    doble.before = retrasa
    [hecho] = escribe(proyecto, planes)
    assert hecho["hecho"] == "creado"
    assert len(seguimientos(proyecto)) == 1
    assert len([c for c in doble.calls if c.method == "POST"]) == 1


def test_un_duplicado_que_aparece_antes_de_escribir_se_nombra(
    proyecto: Proyecto,
) -> None:
    planes = decide(proyecto)
    uno = proyecto.doble.add_issue("a", cuerpo(tabla="a\n"), author=APP_BOT)["number"]
    dos = proyecto.doble.add_issue("b", cuerpo(tabla="b\n"), author=APP_BOT)["number"]
    [hecho] = escribe(proyecto, planes)
    assert (hecho["hecho"], hecho["issue"]) == ("actualizado", uno)
    assert hecho["avisos"] == [
        f"hay más de un seguimiento del hito 1: vale #{uno} y sobran #{dos}"
    ]


@pytest.mark.parametrize("guardada", [False, True], ids=["rechazada", "guardada"])
def test_un_patch_cortado_acaba_igual_al_repetir(
    proyecto: Proyecto, guardada: bool
) -> None:
    numero = proyecto.doble.add_issue("x", cuerpo(tabla="v\n"), author=APP_BOT)[
        "number"
    ]
    planes = decide(proyecto)
    proyecto.doble.fail(502, method="PATCH", apply=guardada)
    with pytest.raises(GitHubError):
        escribe(proyecto, planes)
    regenera(proyecto)
    assert proyecto.doble.issues[numero]["body"] == cuerpo()


def test_un_dueno_que_no_se_puede_asignar_es_un_aviso(proyecto: Proyecto) -> None:
    proyecto.doble.ignore_assignees = True
    [hecho] = regenera(proyecto)
    assert "no quedó asignado a ejemplo" in hecho["avisos"][0]


# ── Qué hitos ───────────────────────────────────────────────────────────────


def test_un_hito_acabado_no_estrena_seguimiento_salvo_que_se_pida(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    p = Proyecto(tmp_path / "p", doble_github, tareas(1, tarea(1)))
    p.issue(1, estado="closed")
    assert decide(p) == []
    [plan] = decide(p, 1)
    assert plan.action == "crear"


def test_un_hito_acabado_con_seguimiento_abierto_se_deja_al_dia(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    p = Proyecto(tmp_path / "p", doble_github, tareas(1, tarea(1)))
    p.issue(1, estado="closed")
    abierto = doble_github.add_issue("x", cuerpo(tabla="v\n"), author=APP_BOT)
    [plan] = decide(p)
    assert (plan.action, plan.issue, plan.warnings) == (
        "actualizar",
        abierto["number"],
        (),
    )
    abierto["state"] = "closed"
    assert decide(p) == []


def test_un_seguimiento_cerrado_con_la_tabla_atrasada_se_pone_al_dia(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    """Se cerró a mano con una tarea abierta y luego se cerró la tarea."""
    p = Proyecto(tmp_path / "p", doble_github, tareas(1, tarea(1)))
    uno = p.issue(1)
    regenera(p)
    [issue] = seguimientos(p)
    issue["state"] = "closed"
    doble_github.issues[uno]["state"] = "closed"
    [plan] = decide(p)
    assert (plan.action, plan.issue, plan.warnings) == (
        "actualizar",
        issue["number"],
        (),
    )
    escribe(p, [plan])
    assert "| hecha |" in doble_github.issues[issue["number"]]["body"]
    assert decide(p) == []  # al día y cerrado: ya no se toca


def test_cada_hito_tiene_el_suyo(tmp_path: Path, doble_github: FakeGitHub) -> None:
    p = Proyecto(tmp_path / "p", doble_github, tareas(1, tarea(1)))
    p.tareas(2, tareas(2, tarea(2)))
    p.issue(1)
    p.issue(2, hito=2)
    assert [h["hecho"] for h in regenera(p)] == ["creado", "creado"]
    assert len(seguimientos(p, 1)) == len(seguimientos(p, 2)) == 1
    assert [x.action for x in decide(p)] == ["nada", "nada"]


# ── La orden ────────────────────────────────────────────────────────────────


def orden(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, Any, str]:
    codigo = cli.main(["seguimiento", "--repo", REPO, *argv])
    salida = capsys.readouterr()
    return codigo, json.loads(salida.out) if salida.out else None, salida.err


def test_la_orden_decide_escribe_y_el_cuerpo_es_lo_que_da_estado(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    codigo, decision, _ = orden(capsys, "--raiz", str(proyecto.raiz))
    assert codigo == 0 and decision["escribir"] is True
    assert escrituras(proyecto.doble) == []
    fichero = tmp_path / "decision.json"
    fichero.write_text(json.dumps(decision), encoding="utf-8")
    proyecto.doble.writer = APP_BOT
    codigo, hecho, _ = orden(capsys, "--aplicar", str(fichero), "--ejecucion", "7")
    assert codigo == 0 and hecho["hitos"][0]["hecho"] == "creado"
    [issue] = seguimientos(proyecto)
    assert cli.main(["estado", "--raiz", str(proyecto.raiz), "--hito", "1"]) == 0
    assert issue["body"].partition("\n")[2] == capsys.readouterr().out
    _, decision, _ = orden(capsys, "--raiz", str(proyecto.raiz))
    assert decision["escribir"] is False
    [hito] = decision["hitos"]
    assert (hito["accion"], hito["issue"], hito["repetidos"]) == (
        "nada",
        issue["number"],
        [],
    )


@pytest.mark.parametrize(
    "argv",
    [
        ["--ejecucion", "7"],
        ["--aplicar", "x.json"],
        ["--aplicar", "x.json", "--ejecucion", "0"],
        ["--aplicar", "x.json", "--ejecucion", "7", "--hito", "1"],
        ["--aplicar", "no-existe.json", "--ejecucion", "7"],
        ["--hito", "9"],
    ],
)
def test_la_orden_sale_con_2_sin_escribir(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str], argv: list[str]
) -> None:
    codigo, salida, error = orden(capsys, "--raiz", str(proyecto.raiz), *argv)
    assert (codigo, salida) == (2, None)
    assert error.startswith("menairos seguimiento: error:")
    assert escrituras(proyecto.doble) == []


def test_la_orden_exige_el_repo_del_proyecto(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo = cli.main(
        ["seguimiento", "--repo", "otro/repo", "--raiz", str(proyecto.raiz)]
    )
    assert codigo == 2
    assert "no es el proyecto" in capsys.readouterr().err


@pytest.mark.parametrize(
    "cambio",
    [
        {"accion": "borrar"},
        {"hito": "1"},
        {"hito": True},
        {"issue": "3"},
        {"tabla": "cualquier cosa\n"},
        {"tabla": None},
    ],
)
def test_una_decision_rara_no_escribe(
    proyecto: Proyecto,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    cambio: dict[str, Any],
) -> None:
    [plan] = decide(proyecto)
    fichero = tmp_path / "decision.json"
    fichero.write_text(
        json.dumps({"hitos": [plan.as_json() | cambio]}), encoding="utf-8"
    )
    codigo, _, _ = orden(capsys, "--aplicar", str(fichero), "--ejecucion", "7")
    assert codigo == 2
    assert escrituras(proyecto.doble) == []


# ── Los avisos del orquestador (T-11) ───────────────────────────────────────

DIA_AVISO = date(2026, 12, 8)


def decide_con(p: Proyecto, avisos: list[notices.Notice]) -> list[tracking_sync.Plan]:
    cliente = GitHub(p.doble, read_only=True)
    return tracking_sync.decide(
        p.raiz, REPO, client=cliente, notices=avisos, today=DIA_AVISO
    )


def avisos_en(p: Proyecto, numero: int) -> list[str]:
    return [
        c["body"].split("\n", 1)[1]
        for c in p.doble.comments.get(numero, [])
        if c["body"].startswith("<!-- menairos:comentario tipo=aviso ")
    ]


def test_el_primer_aviso_crea_antes_el_seguimiento(proyecto: Proyecto) -> None:
    presupuesto = notices.budget(1, DIA_AVISO, 15, 15)
    [plan] = decide_con(proyecto, [presupuesto])
    assert (plan.action, plan.notices) == ("crear", (presupuesto,))
    assert "Presupuesto del día agotado (2026-12-08)" in plan.table
    [hecho] = escribe(proyecto, [plan])
    assert (hecho["hecho"], hecho["avisos_escritos"]) == ("creado", ["presupuesto"])
    [issue] = seguimientos(proyecto)
    escritas = escrituras(proyecto.doble)
    assert [c.path for c in escritas] == [
        f"repos/{REPO}/issues",
        f"repos/{REPO}/issues/{issue['number']}/comments",
    ]
    [texto] = avisos_en(proyecto, issue["number"])
    assert texto.startswith("**Presupuesto del día agotado** (2026-12-08): 15 de 15")


def test_un_aviso_ya_escrito_no_se_repite(proyecto: Proyecto) -> None:
    local = notices.local(1, "T-02", 2)
    escribe(proyecto, decide_con(proyecto, [local]))
    [issue] = seguimientos(proyecto)
    [plan] = decide_con(proyecto, [local])
    assert plan.notices == ()
    assert not plan.writes
    antes = len(escrituras(proyecto.doble))
    escribe(proyecto, [plan])
    assert len(escrituras(proyecto.doble)) == antes
    assert len(avisos_en(proyecto, issue["number"])) == 1


def test_aplicar_mira_otra_vez_antes_de_escribir_un_aviso(proyecto: Proyecto) -> None:
    local = notices.local(1, "T-02", 2)
    regenera(proyecto)
    [plan] = decide_con(proyecto, [local])
    [issue] = seguimientos(proyecto)
    proyecto.doble.add_comment(issue["number"], local.body(1, 1), APP_BOT)
    [hecho] = escribe(proyecto, [plan])
    assert hecho["avisos_escritos"] == []
    assert len(avisos_en(proyecto, issue["number"])) == 1


def test_un_aviso_igual_de_otra_cuenta_no_cuenta(proyecto: Proyecto) -> None:
    local = notices.local(1, "T-02", 2)
    regenera(proyecto)
    [issue] = seguimientos(proyecto)
    proyecto.doble.add_comment(issue["number"], local.body(1, 1), IMPOSTOR_BOT)
    [plan] = decide_con(proyecto, [local])
    assert plan.notices == (local,)


def test_un_aviso_sin_hito_va_a_cada_hito_activo(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    p = Proyecto(tmp_path / "p", doble_github, tareas(1, tarea(1)))
    p.tareas(2, tareas(2, tarea(5)))
    p.issue(1)
    p.issue(5, hito=2)
    cerrado = notices.closed(notices.UNREADABLE_PAUSE, DIA_AVISO)
    planes = decide_con(p, [cerrado])
    assert [(pl.milestone, pl.notices) for pl in planes] == [
        (1, (cerrado,)),
        (2, (cerrado,)),
    ]


def test_un_post_dudoso_de_un_aviso_no_se_repite(proyecto: Proyecto) -> None:
    regenera(proyecto)
    [issue] = seguimientos(proyecto)
    ruta = f"repos/{REPO}/issues/{issue['number']}/comments"
    proyecto.doble.fail(502, method="POST", path=ruta, apply=True)
    escribe(proyecto, decide_con(proyecto, [notices.local(1, "T-02", 2)]))
    assert len(avisos_en(proyecto, issue["number"])) == 1
    assert len(proyecto.doble.calls_to("POST", ruta)) == 1


def test_seguimiento_con_avisos_lee_la_decision_de_siguiente(
    proyecto: Proyecto, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fichero = tmp_path / "avisos.json"
    datos = {"accion": "nada", "avisos": [notices.local(1, "T-02", 2).as_json()]}
    fichero.write_text(json.dumps(datos), encoding="utf-8")
    codigo = cli.main(
        [
            "seguimiento",
            "--repo",
            REPO,
            "--raiz",
            str(proyecto.raiz),
            "--avisos",
            str(fichero),
        ]
    )
    assert codigo == 0
    salida = json.loads(capsys.readouterr().out)
    assert salida["escribir"] is True
    assert salida["hitos"][0]["avisos_orquestador"] == [
        notices.local(1, "T-02", 2).as_json()
    ]
    planes = tracking_sync.checked(salida)
    assert planes[0].notices == (notices.local(1, "T-02", 2),)


@pytest.mark.parametrize(
    "datos", [{"accion": "nada"}, {"avisos": [{"codigo": "otro"}]}, "nada"]
)
def test_seguimiento_rechaza_un_fichero_de_avisos_sin_su_forma(
    proyecto: Proyecto, tmp_path: Path, datos: Any
) -> None:
    fichero = tmp_path / "avisos.json"
    fichero.write_text(json.dumps(datos), encoding="utf-8")
    codigo = cli.main(
        [
            "seguimiento",
            "--repo",
            REPO,
            "--raiz",
            str(proyecto.raiz),
            "--avisos",
            str(fichero),
        ]
    )
    assert codigo == 2


def test_un_aviso_de_otro_hito_en_la_decision_se_rechaza() -> None:
    datos = {
        "hitos": [
            {
                "hito": 1,
                "accion": "nada",
                "issue": 3,
                "tabla": "### Seguimiento del hito 1\n",
                "avisos_orquestador": [notices.local(2, "T-02", 2).as_json()],
            }
        ]
    }
    with pytest.raises(UsageError):
        tracking_sync.checked(datos)


def test_un_aviso_de_presupuesto_de_otro_dia_no_pone_la_linea(
    proyecto: Proyecto,
) -> None:
    ayer = notices.budget(1, date(2026, 12, 7), 15, 15)
    [plan] = decide_con(proyecto, [ayer])
    assert plan.notices == (ayer,)
    assert "Presupuesto del día agotado" not in plan.table
