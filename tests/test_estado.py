"""La tabla de estado de un hito y ``menairos estado`` (T-12).

El proyecto es una carpeta con su ``menairos.toml`` y sus tareas; los issues,
los PR, los checks y los comentarios de la App están en el doble de GitHub.
Datos sintéticos.
"""

from datetime import date
from pathlib import Path
from typing import Any

import pytest
from doble_github import APP_BOT, APP_ID, IMPOSTOR_BOT, FakeGitHub, user

from menairos import app_comments as ac
from menairos import cli, milestone_status, notices, pr_rounds
from menairos.github import GitHub
from menairos.tracking import tracking_mark

REPO = "ejemplo/ejemplo"
LA_APP = {"id": APP_ID, "slug": "menairos-agente"}
TOML = f"""[menairos]
version = "3.1.0-dev"

[proyecto]
nombre = "ejemplo"
repo = "{REPO}"

[stack]
plantillas = ["base"]
"""
SECRETO = "TEXTO LIBRE QUE NO PUEDE SALIR"


def tarea(numero: int, **extra: str) -> str:
    lineas = [
        f"  - id: T-0{numero}",
        f'    titulo: "{SECRETO}"',
        f"    rama: feat/h1-{numero}",
        "    area: general",
        '    especificacion: ["hito-1.md#algo"]',
        '    criterios_aceptacion: ["Algo"]',
    ]
    lineas += [f"    {clave}: {valor}" for clave, valor in extra.items()]
    return "\n".join(lineas) + "\n"


def tareas(hito: int, *cuerpos: str) -> str:
    return f'hito: {hito}\ntitulo: "Hito"\ntareas:\n' + "".join(cuerpos)


TAREAS = tareas(
    1,
    tarea(1),
    tarea(2, donde="local", depende_de="[T-01]"),
    tarea(3),
    tarea(4),
    tarea(5),
    tarea(6, depende_de="[T-01, T-05]"),
    tarea(7),
    tarea(8),
)


class Proyecto:
    def __init__(self, raiz: Path, doble: FakeGitHub, texto: str = TAREAS) -> None:
        self.raiz = raiz
        self.doble = doble
        (raiz / "docs" / "specs").mkdir(parents=True)
        (raiz / "menairos.toml").write_text(TOML, encoding="utf-8")
        self.tareas(1, texto)
        for nombre in ("en-curso", "necesita-pedro"):
            doble.add_label(nombre)

    def tareas(self, hito: int, texto: str) -> None:
        ruta = self.raiz / "docs" / "specs" / f"hito-{hito}.tareas.yaml"
        ruta.write_text(texto, encoding="utf-8")

    def issue(
        self,
        tarea: int,
        *etiquetas: str,
        estado: str = "open",
        autor: Any = None,
        hito: int = 1,
    ) -> int:
        cuerpo = f"Algo.\n\n<!-- menairos:tarea=T-0{tarea} hito={hito} -->\n"
        return self.doble.add_issue(
            SECRETO,
            cuerpo,
            etiquetas,
            state=estado,
            author=autor or user("ejemplo"),
        )["number"]

    def pr(self, tarea: int, **opciones: Any) -> dict[str, Any]:
        opciones.setdefault("author", APP_BOT)
        return self.doble.add_pull(f"feat/h1-{tarea}", SECRETO, **opciones)

    def metricas(
        self,
        issue: int,
        tarea: int,
        ejecucion: int,
        ms: int | None,
        autor: Any = APP_BOT,
        papel: str = "implementar",
        hito: int = 1,
    ) -> None:
        marca = ac.Mark("metricas", hito, f"T-0{tarea}", papel, 1, ejecucion, "a" * 16)
        datos = None
        if ms is not None:
            datos = {"duracion_ms": ms, "turnos": 3, "modelos": []}
        self.doble.add_comment(issue, ac.metrics_comment(marca, datos), autor)

    def fallo(self, issue: int, tarea: int, ejecucion: int, intento: int = 1) -> None:
        marca = ac.Mark(
            "fallo", 1, f"T-0{tarea}", "implementar", intento, ejecucion, "a" * 16
        )
        cuerpo = ac.failure_comment(marca, issue, "https://ejemplo", "sin-salida")
        self.doble.add_comment(issue, cuerpo, APP_BOT)

    def sesion(
        self, issue: int, tarea: int, resultado: str, intento: int, informe: str = "x"
    ) -> None:
        marca = ac.Mark(
            "sesion", 1, f"T-0{tarea}", "implementar", intento, intento, "a" * 16
        )
        cuerpo = ac.session_comment(marca, {"resultado": resultado, "motivo": informe})
        assert cuerpo is not None
        self.doble.add_comment(issue, cuerpo, APP_BOT)

    def estado(self, hito: int = 1) -> milestone_status.Status:
        cliente = GitHub(self.doble, read_only=True)
        visto = milestone_status.snapshot(cliente, REPO)
        return milestone_status.read_status(cliente, self.raiz, visto, hito)

    def fila(self, tarea: int) -> tuple[str, str]:
        [fila] = [f for f in self.estado().rows if f.task == f"T-0{tarea}"]
        return fila.state, fila.step


@pytest.fixture
def proyecto(tmp_path: Path, doble_github: FakeGitHub) -> Proyecto:
    return Proyecto(tmp_path / "proyecto", doble_github)


def completo(p: Proyecto) -> None:
    """Una tarea de cada estado: T-07 sin publicar y T-08 lista."""
    uno = p.issue(1, estado="closed")  # 1
    p.issue(2)  # 2
    p.issue(3, "en-curso")  # 3
    p.issue(4)  # 4
    p.issue(5, "necesita-pedro")  # 5
    p.issue(6)  # 6
    p.issue(8)  # 7
    p.pr(1, merged=True)  # 8
    p.pr(4)  # 9
    p.metricas(uno, 1, 10, 754_000)
    p.metricas(uno, 1, 10, 754_000)  # el mismo, repetido
    p.fallo(uno, 1, 11)
    p.metricas(uno, 1, 12, 125_500)
    p.fallo(uno, 1, 12)  # la misma sesión que sus métricas


TABLA = """### Seguimiento del hito 1

| Tarea | Estado | Paso | Sesiones | Tiempo |
| --- | --- | --- | ---: | ---: |
| T-01 · #1 | hecha | PR #8 fusionado | 3 | 0:14:39 (1 sin dato) |
| T-02 · #2 | local pendiente | lanzar /implementar 2 | 0 | — |
| T-03 · #3 | en curso | implementar | 0 | — |
| T-04 · #4 | en revisión | PR #9 abierto | 0 | — |
| T-05 · #5 | esperando a Pedro | escalado | 0 | — |
| T-06 · #6 | pendiente | espera a T-05 | 0 | — |
| T-07 | pendiente | sin publicar | 0 | — |
| T-08 · #7 | pendiente | lista | 0 | — |

### Avisos

- Tarea local pendiente: T-02 (#2). Lánzala con `/implementar 2`.
"""


def test_la_tabla_con_un_estado_de_cada_tipo(proyecto: Proyecto) -> None:
    completo(proyecto)
    estado = proyecto.estado()
    assert milestone_status.render(estado) == TABLA
    assert {f.state for f in estado.rows} == set(milestone_status.STATES)
    assert SECRETO not in milestone_status.render(estado)


def test_cada_sesion_una_vez_y_el_tiempo_sumado(proyecto: Proyecto) -> None:
    uno = proyecto.issue(1)
    proyecto.metricas(uno, 1, 10, 3_600_000)
    proyecto.metricas(uno, 1, 11, 61_000, papel="revisar")
    [fila, *_] = proyecto.estado().rows
    assert (fila.sessions, fila.unknown) == (2, 0)
    assert "| 2 | 1:01:01 |" in milestone_status.render(proyecto.estado())


def test_todas_sin_dato(proyecto: Proyecto) -> None:
    uno = proyecto.issue(1)
    proyecto.metricas(uno, 1, 10, None)
    assert "| 1 | sin dato |" in milestone_status.render(proyecto.estado())


def test_solo_cuentan_los_comentarios_de_la_app_de_esa_tarea(
    proyecto: Proyecto,
) -> None:
    uno = proyecto.issue(1)
    proyecto.metricas(uno, 1, 10, 1000, autor=user("ejemplo"))
    proyecto.metricas(uno, 1, 11, 1000, autor=IMPOSTOR_BOT)
    proyecto.metricas(uno, 3, 12, 1000)
    proyecto.metricas(uno, 1, 13, 1000, hito=2)
    proyecto.doble.add_comment(uno, "- Duración: 5000 ms", APP_BOT)
    [fila, *_] = proyecto.estado().rows
    assert (fila.sessions, fila.milliseconds) == (0, 0)


def test_el_texto_del_modelo_no_cambia_el_intento(proyecto: Proyecto) -> None:
    uno = proyecto.issue(1, "en-curso")
    trampa = "### Sesión `implementar` · intento 9 · resultado `fallo`"
    proyecto.sesion(uno, 1, "pr-listo", 1, informe=trampa)
    assert proyecto.fila(1) == ("en curso", "implementar")


def test_los_lectores_de_la_marca_no_leen_dentro_del_codigo() -> None:
    sesion = "### Sesión `implementar` · intento 9 · resultado `fallo`"
    cuerpo = f"```text\n- Duración: 5 ms\n{sesion}\n```\n"
    assert ac.metrics_duration(cuerpo) is None
    assert ac.session_result(cuerpo) is None
    assert ac.metrics_duration("- Duración: 5 ms\n") == 5
    assert ac.session_result(f"{sesion}\n") == "fallo"


@pytest.mark.parametrize("resultado", ["fallo", "plan-rechazado"])
def test_un_intento_fallido_se_ve(proyecto: Proyecto, resultado: str) -> None:
    uno = proyecto.issue(1, "en-curso")
    proyecto.sesion(uno, 1, resultado, 2)
    assert proyecto.fila(1) == ("en curso", "intento 2 fallido")
    proyecto.sesion(uno, 1, "pr-listo", 3)
    assert proyecto.fila(1) == ("en curso", "implementar")


def test_un_intento_posterior_que_solo_deja_metricas_quita_el_fallo(
    proyecto: Proyecto,
) -> None:
    """Un ``pr-listo`` sin plan ni motivo no publica comentario de sesión."""
    uno = proyecto.issue(1, "en-curso")
    proyecto.sesion(uno, 1, "fallo", 1)
    proyecto.metricas(uno, 1, 1, 1000)  # las del mismo intento no lo quitan
    assert proyecto.fila(1) == ("en curso", "intento 1 fallido")
    proyecto.metricas(uno, 1, 2, 1000)
    assert proyecto.fila(1) == ("en curso", "implementar")


def test_un_fallo_del_publicador_se_ve(proyecto: Proyecto) -> None:
    uno = proyecto.issue(1, "en-curso")
    proyecto.fallo(uno, 1, 10, intento=2)
    assert proyecto.fila(1) == ("en curso", "intento 2 fallido")


@pytest.mark.parametrize(
    ("politica", "revision", "esperado"),
    [
        (None, None, ("en revisión", "PR #2 abierto")),
        (None, "failure", ("en revisión", "PR #2: cambios pedidos")),
        (None, "success", ("en revisión", "PR #2: revisado")),
        (None, "neutral", ("en revisión", "PR #2: revisado")),
        ("success", "success", ("en revisión", "PR #2: revisado")),
        ("failure", "success", ("esperando a Pedro", "PR #2 retenido por politica")),
    ],
)
def test_el_paso_de_un_pr_sale_de_los_checks_de_la_app(
    proyecto: Proyecto,
    politica: str | None,
    revision: str | None,
    esperado: tuple[str, str],
) -> None:
    proyecto.issue(1, "en-curso")
    sha = proyecto.pr(1)["head"]["sha"]
    for nombre, conclusion in (("politica", politica), ("revision", revision)):
        if conclusion:
            proyecto.doble.add_check(nombre, conclusion, sha=sha, app=LA_APP)
        # El de otra App con el mismo nombre no cuenta.
        proyecto.doble.add_check(nombre, "failure", sha=sha, app={"id": 15368})
    assert proyecto.fila(1) == esperado


def test_una_correccion_reservada_para_la_cabeza(proyecto: Proyecto) -> None:
    proyecto.issue(1)
    pr = proyecto.pr(1)
    sha = pr["head"]["sha"]
    proyecto.doble.add_check("revision", "failure", sha=sha, app=LA_APP)
    reserva = pr_rounds.Reservation(sha, 2, 0, "cambios", 1, 99)
    cuerpo = pr_rounds.reservation_comment(1, "T-01", reserva, "https://ejemplo")
    proyecto.doble.add_comment(pr["number"], cuerpo, APP_BOT)
    assert proyecto.fila(1) == ("en revisión", "PR #2: corrección, ronda 2")
    pr["head"]["sha"] = "f" * 40  # la corrección ya publicó
    assert proyecto.fila(1) == ("en revisión", "PR #2 abierto")


def test_una_tarea_cerrada_es_hecha_aunque_le_quede_algo(proyecto: Proyecto) -> None:
    proyecto.issue(1, "necesita-pedro", "en-curso", estado="closed")
    proyecto.pr(1)
    assert proyecto.fila(1) == ("hecha", "cerrado sin PR")


@pytest.mark.parametrize("donde", ["issue", "pr"])
def test_necesita_pedro_manda_sobre_el_pr(proyecto: Proyecto, donde: str) -> None:
    uno = proyecto.issue(1, "en-curso")
    pr = proyecto.pr(1)
    etiqueta = {"name": "necesita-pedro"}
    if donde == "pr":
        pr["labels"] = [etiqueta]
    else:
        proyecto.doble.issues[uno]["labels"].append(etiqueta)
    assert proyecto.fila(1) == ("esperando a Pedro", "escalado")


def test_un_pr_manda_sobre_en_curso(proyecto: Proyecto) -> None:
    proyecto.issue(1, "en-curso")
    proyecto.pr(1)
    assert proyecto.fila(1) == ("en revisión", "PR #2 abierto")


def test_en_curso_manda_sobre_local_pendiente(proyecto: Proyecto) -> None:
    proyecto.issue(1, estado="closed")
    proyecto.issue(2, "en-curso")
    assert proyecto.fila(2) == ("en curso", "implementar")


def test_una_local_con_dependencias_pendientes_es_pendiente(
    proyecto: Proyecto,
) -> None:
    proyecto.issue(2)
    assert proyecto.fila(2) == ("pendiente", "espera a T-01")


@pytest.mark.parametrize("autor", [user("otra-persona"), IMPOSTOR_BOT])
def test_ni_el_issue_ni_el_pr_de_otro_cuentan(
    proyecto: Proyecto, autor: dict[str, Any]
) -> None:
    proyecto.issue(1, autor=autor)
    assert proyecto.fila(1) == ("pendiente", "sin publicar")
    proyecto.issue(3)
    proyecto.pr(3, author=autor)
    assert proyecto.fila(3) == ("pendiente", "lista")


def test_el_pr_de_un_fork_no_cuenta(proyecto: Proyecto) -> None:
    proyecto.issue(1)
    proyecto.pr(1, head_repo="otra-persona/ejemplo")
    assert proyecto.fila(1) == ("pendiente", "lista")


PARADO = milestone_status.STOPPED


@pytest.mark.parametrize(
    ("etiquetas", "parado"),
    [(("necesita-pedro",), True), (("en-curso",), False), ((), False)],
    ids=["escalada", "en-curso", "lista"],
)
def test_el_aviso_de_hito_parado(
    tmp_path: Path,
    doble_github: FakeGitHub,
    etiquetas: tuple[str, ...],
    parado: bool,
) -> None:
    texto = tareas(1, tarea(1), tarea(2, depende_de="[T-01]"))
    p = Proyecto(tmp_path / "parado", doble_github, texto)
    p.issue(1, *etiquetas)
    p.issue(2)
    assert (PARADO in p.estado().notices) is parado


def test_ni_un_hito_acabado_ni_uno_sin_publicar_estan_parados(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    p = Proyecto(tmp_path / "p", doble_github, tareas(1, tarea(1), tarea(2)))
    assert p.estado().notices == ()
    p.issue(1, estado="closed")
    p.issue(2, estado="closed")
    assert p.estado().notices == ()
    assert "- Ninguno.\n" in milestone_status.render(p.estado())


# ── La orden ────────────────────────────────────────────────────────────────


def orden(
    p: Proyecto, capsys: pytest.CaptureFixture[str], *extra: str
) -> tuple[int, str, str]:
    codigo = cli.main(["estado", "--raiz", str(p.raiz), *extra])
    salida = capsys.readouterr()
    return codigo, salida.out, salida.err


def test_estado_da_la_tabla_sin_escribir(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    completo(proyecto)
    assert orden(proyecto, capsys, "--hito", "1") == (0, TABLA, "")
    assert orden(proyecto, capsys) == (0, TABLA, "")
    assert [c for c in proyecto.doble.calls if c.method != "GET"] == []


def test_sin_hito_da_los_que_estan_en_curso_y_si_no_el_ultimo(
    tmp_path: Path, doble_github: FakeGitHub, capsys: pytest.CaptureFixture[str]
) -> None:
    p = Proyecto(tmp_path / "p", doble_github, tareas(1, tarea(1)))
    p.tareas(2, tareas(2, tarea(2)))
    p.tareas(3, tareas(3, tarea(3)))
    _, salida, _ = orden(p, capsys)
    assert salida.startswith("### Seguimiento del hito 3\n")
    assert salida.count("### Seguimiento") == 1
    p.issue(1, hito=1)
    p.issue(2, hito=2)
    _, salida, _ = orden(p, capsys)
    assert [x for x in salida.split("\n") if x.startswith("### Seguimiento")] == [
        "### Seguimiento del hito 1",
        "### Seguimiento del hito 2",
    ]


@pytest.mark.parametrize("extra", [["--hito", "9"], ["--raiz", "/no/existe"]])
def test_estado_sale_con_2_si_no_puede(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str], extra: list[str]
) -> None:
    codigo, salida, error = orden(proyecto, capsys, *extra)
    assert (codigo, salida) == (2, "")
    assert error.startswith("menairos estado: error:")


# --- T-11: lo que el orquestador no lanza y el presupuesto del día

AUTOMATICO = '\n[modo]\ndefecto = "automatico"\n'


def automatico(p: Proyecto) -> Proyecto:
    (p.raiz / "menairos.toml").write_text(TOML + AUTOMATICO, encoding="utf-8")
    for nombre in ("modo:manual", "modo:automatico", "modo:didactico"):
        p.doble.add_label(nombre)
    return p


def test_en_automatico_codex_y_un_modo_no_automatico_esperan_a_pedro(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    texto = tareas(
        1,
        tarea(1, quien="codex"),
        tarea(2, modo="manual"),
        tarea(3),
        tarea(4, modo="manual"),
        tarea(5),
        tarea(6),
    )
    p = automatico(Proyecto(tmp_path / "p", doble_github, texto))
    p.issue(1)
    p.issue(2)
    p.issue(3, "modo:manual")
    p.issue(4, "modo:automatico")
    p.issue(5, "modo:manual", "modo:automatico")
    p.issue(6)
    assert [(f.state, f.step) for f in p.estado().rows] == [
        ("esperando a Pedro", "la hace Codex"),
        ("esperando a Pedro", "modo manual: /implementar 2"),
        ("esperando a Pedro", "modo manual: /implementar 3"),
        ("pendiente", "lista"),
        ("esperando a Pedro", "dos etiquetas de modo"),
        ("pendiente", "lista"),
    ]


def test_en_automatico_solo_codex_y_manuales_dan_hito_parado(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    texto = tareas(1, tarea(1, quien="codex"), tarea(2, modo="didactico"))
    p = automatico(Proyecto(tmp_path / "p", doble_github, texto))
    p.issue(1)
    p.issue(2)
    assert milestone_status.STOPPED in p.estado().notices


def test_en_manual_codex_y_las_manuales_siguen_listas(proyecto: Proyecto) -> None:
    proyecto.tareas(1, tareas(1, tarea(1, quien="codex"), tarea(2, modo="manual")))
    proyecto.doble.add_label("modo:manual")
    proyecto.issue(1)
    proyecto.issue(2, "modo:manual")
    estado = proyecto.estado()
    assert [(f.state, f.step) for f in estado.rows] == [
        ("pendiente", "lista"),
        ("pendiente", "lista"),
    ]
    assert milestone_status.STOPPED not in estado.notices


def seguimiento(p: Proyecto, hito: int = 1) -> int:
    cuerpo = f"{tracking_mark(hito, 9).text}\n### Seguimiento del hito {hito}\n"
    return p.doble.add_issue("Seguimiento", cuerpo, (), author=APP_BOT)["number"]


def test_el_presupuesto_agotado_de_hoy_sale_en_los_avisos(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    p = Proyecto(tmp_path / "p", doble_github, tareas(1, tarea(1)))
    p.issue(1)
    numero = seguimiento(p)
    aviso = notices.budget(1, date(2026, 12, 8), 15, 15)
    doble_github.add_comment(numero, aviso.body(1, 77), APP_BOT)
    # Uno igual de otra cuenta no cuenta.
    doble_github.add_comment(
        numero, notices.budget(1, date(2026, 12, 9), 1, 1).body(1, 78)
    )
    cliente = GitHub(doble_github, read_only=True)
    visto = milestone_status.snapshot(cliente, REPO)

    def avisos(dia: date) -> tuple[str, ...]:
        return milestone_status.read_status(
            cliente, p.raiz, visto, 1, today=dia
        ).notices

    linea = milestone_status.budget_notice(date(2026, 12, 8))
    assert linea in avisos(date(2026, 12, 8))
    assert "2026-12-08" in linea
    assert not any("Presupuesto" in a for a in avisos(date(2026, 12, 9)))
    pendiente = milestone_status.read_status(
        cliente, p.raiz, visto, 1, budget_pending=True
    ).notices
    assert any("Presupuesto" in a for a in pendiente)
