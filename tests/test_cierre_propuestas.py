"""Tests del script sin modelo que propone ajustes de ``menairos.toml`` (T-19).

Las fórmulas de R-21 y R-35 (con P5 y P7, decisiones de Pedro): cada mínimo
justo por debajo y en el límite, el redondeo, las claves que nunca se proponen y
lo que no cabe en ``menairos.toml``. Los datos son sintéticos y literales.
"""

import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml
from doble_github import APP_BOT, IMPOSTOR_BOT, user

from menairos import closing_adjustments as ca
from menairos import closing_data, closing_proposals
from menairos.app_comments import SessionMetrics
from menairos.closing_data import Consumption, SessionRow
from menairos.inert_keys import inert_keys
from menairos.schemas import apply_defaults

TOML = """\
[menairos]
version = "3.1.0"

[proyecto]
nombre = "ejemplo"
repo = "ejemplo/ejemplo"

[stack]
plantillas = ["base"]
"""
SONNET = ("claude-sonnet-4-5", 10, 900, 0, 0)
OPUS = ("claude-opus-4-1", 10, 800, 0, 0)
HAIKU = ("claude-haiku-4-5", 10, 50, 0, 0)


def _config(texto: str = TOML) -> dict[str, Any]:
    return apply_defaults("menairos", tomllib.loads(texto))


def _fila(
    tarea: str,
    papel: str = "implementar",
    intento: int = 1,
    *,
    turnos: int | None = None,
    ms: int | None = None,
    modelos: tuple[tuple[str, int, int, int, int], ...] = (SONNET,),
) -> SessionRow:
    return SessionRow(
        tarea, papel, intento, 1, SessionMetrics(ms, turnos, modelos, None, None)
    )


def _uso(*filas: SessionRow, previo: bool = True) -> Consumption:
    return Consumption(len(filas), filas, (), previo)


def _tarea(ident: str, **extra: Any) -> dict[str, Any]:
    return {"id": ident, "critica": False, "complejidad": "normal", **extra}


def _propone(
    raiz: Path,
    *filas: SessionRow,
    texto: str = TOML,
    tareas: list[dict[str, Any]] | None = None,
    previo: bool = True,
    solo: str = "",
) -> list[tuple[str, Any, bool]]:
    """Las propuestas (clave, valor, piloto); con ``solo``, las de ese prefijo."""
    hecho = closing_proposals.propose(
        raiz, 1, _config(texto), texto, tareas or [], _uso(*filas, previo=previo)
    )
    assert [a.id for a in hecho] == [f"A{n}" for n in range(1, len(hecho) + 1)]
    return [(a.key, a.value, a.pilot) for a in hecho if a.key.startswith(solo)]


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    (tmp_path / "docs" / "specs" / "hito-1" / "decisiones").mkdir(parents=True)
    (tmp_path / "docs" / "specs" / "hito-1.tareas.yaml").write_text("x", "utf-8")
    return tmp_path


def _decisiones(raiz: Path, hito: int, *veredictos: str) -> None:
    carpeta = raiz / "docs" / "specs" / f"hito-{hito}" / "decisiones"
    carpeta.mkdir(parents=True, exist_ok=True)
    (raiz / "docs" / "specs" / f"hito-{hito}.tareas.yaml").write_text("x", "utf-8")
    lista = [
        {"id": f"T-01-D{n}", "revision": v} for n, v in enumerate(veredictos, start=1)
    ]
    (carpeta / "T-01.yaml").write_text(
        yaml.safe_dump({"tarea": "T-01", "decisiones": lista}), "utf-8"
    )


# ── up(o) ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("observado", "propuesto"),
    [(1, 2), (4, 5), (5, 6), (10, 12), (11, 14), (83, 100), (125, 150), (126, 152)],
)
def test_up_es_el_techo_del_20_por_ciento(observado: int, propuesto: int) -> None:
    assert closing_proposals.up(observado) == propuesto


# ── La política (R-21: 10 decisiones o más, 80 %) ───────────────────────────


@pytest.mark.parametrize(
    ("aceptadas", "corregir", "propone"),
    [(9, 0, False), (8, 2, True), (7, 3, False)],
    ids=["9-decisiones", "10-con-8", "10-con-7"],
)
def test_la_politica_con_sus_minimos(
    raiz: Path, aceptadas: int, corregir: int, propone: bool
) -> None:
    _decisiones(raiz, 1, *["aceptada"] * aceptadas, *["corregir"] * corregir)
    esperado = [("autonomia.criticas_pasan_por_pedro", False, False)]
    assert _propone(raiz) == (esperado if propone else [])


def test_la_politica_cuenta_todos_los_hitos_y_elevar_a_adr(raiz: Path) -> None:
    _decisiones(raiz, 0, *["elevar-a-adr"] * 5, "pendiente", "pendiente")
    _decisiones(raiz, 1, *["aceptada"] * 3, "corregir", "corregir")
    _decisiones(raiz, 2, *["aceptada"] * 20)  # un hito posterior no cuenta
    assert closing_proposals.verdicts(raiz, 1) == (10, 8)
    assert _propone(raiz) == [("autonomia.criticas_pasan_por_pedro", False, False)]


def test_la_politica_vuelve_a_true_por_debajo_del_80(raiz: Path) -> None:
    _decisiones(raiz, 1, *["aceptada"] * 7, *["corregir"] * 3)
    texto = TOML + "\n[autonomia]\ncriticas_pasan_por_pedro = false\n"
    assert _propone(raiz, texto=texto) == [
        ("autonomia.criticas_pasan_por_pedro", True, False)
    ]


def test_la_politica_que_ya_esta_no_se_propone(raiz: Path) -> None:
    _decisiones(raiz, 1, *["aceptada"] * 7, *["corregir"] * 3)
    assert _propone(raiz) == []


def test_en_el_primer_hito_del_piloto_la_politica_va_marcada(raiz: Path) -> None:
    """P5: sin un PR de cierre de la App fusionado de un hito anterior."""
    _decisiones(raiz, 1, *["aceptada"] * 10)
    assert _propone(raiz, previo=False) == [
        ("autonomia.criticas_pasan_por_pedro", False, True)
    ]


# ── Los umbrales (20 %; subir siempre, bajar con 10 sesiones, P7) ────────────


def test_subir_basta_con_una_sesion(raiz: Path) -> None:
    filas = [_fila("T-01", "revisar", turnos=25)]  # 30 > 25
    assert _propone(raiz, *filas) == [("guardarrailes.max_turnos.revision", 30, False)]


@pytest.mark.parametrize(("sesiones", "baja"), [(9, False), (10, True)])
def test_bajar_necesita_10_sesiones_con_dato(
    raiz: Path, sesiones: int, baja: bool
) -> None:
    filas = [_fila("T-01", "revisar", turnos=10) for _ in range(sesiones)]
    filas.append(_fila("T-01", "revisar"))  # sin dato: no cuenta
    esperado = [("guardarrailes.max_turnos.revision", 75, False)]
    propuestas = _propone(
        raiz,
        *filas,
        texto=TOML + "\n[guardarrailes.max_turnos]\nrevision = 100\n",
        solo="guardarrailes.max_turnos",
    )
    assert propuestas == (esperado if baja else [])


@pytest.mark.parametrize(("tareas", "baja"), [(9, False), (10, True)])
def test_bajar_las_sesiones_por_tarea_necesita_10_tareas(
    raiz: Path, tareas: int, baja: bool
) -> None:
    filas = [_fila(f"T-0{n}", "revisar") for n in range(1, tareas + 1)]
    esperado = [("guardarrailes.sesiones_por_tarea", 9, False)]
    assert _propone(
        raiz, *filas, texto=TOML + "\n[guardarrailes]\nsesiones_por_tarea = 12\n"
    ) == (esperado if baja else [])


def test_los_turnos_de_implementar_descuentan_los_del_plan(raiz: Path) -> None:
    """La sesión de implementar tiene plan + implementación (25 + 250)."""
    filas = [
        _fila("T-01", turnos=275),  # up(275) − 25 = 305
        _fila("T-02", "corregir", turnos=250),  # 300
    ]
    assert _propone(raiz, *filas) == [
        ("guardarrailes.max_turnos.implementacion", 305, False)
    ]


def test_el_tiempo_de_implementar_suma_el_margen_y_descuenta_el_plan(
    raiz: Path,
) -> None:
    """Sesión = plan + implementación − 15 (20 + 90 − 15): D = 95 → 95·1,2 + 15 − 20."""
    filas = [_fila("T-01", ms=95 * 60_000 - 1)]  # ⌈ms/60 000⌉ = 95
    assert _propone(raiz, *filas) == [
        ("guardarrailes.timeout_min.implementacion", 109, False)
    ]


def test_el_tiempo_de_revisar(raiz: Path) -> None:
    filas = [_fila("T-01", "revisar", ms=20 * 60_000)]  # 24 > 20
    assert _propone(raiz, *filas) == [("guardarrailes.timeout_min.revision", 24, False)]


def test_las_sesiones_por_tarea_sin_las_del_cierre(raiz: Path) -> None:
    filas = [_fila("T-01", "revisar") for _ in range(7)]  # up(7) = 9 > 8
    filas += [_fila("cierre", "cerrar") for _ in range(20)]
    assert _propone(raiz, *filas) == [("guardarrailes.sesiones_por_tarea", 9, False)]


def test_un_umbral_que_saldria_del_esquema_no_se_propone(raiz: Path) -> None:
    """Cinco implementar de 5 turnos: up(5) − 25 < 1, fuera del esquema."""
    filas = [_fila(f"T-0{n}", turnos=5) for n in range(1, 6)]
    claves = [clave for clave, _, _ in _propone(raiz, *filas)]
    assert "guardarrailes.max_turnos.implementacion" not in claves


# ── Los modelos (R-21: 5 tareas o más; P6: la mitad) ────────────────────────


def _modelos(*reintentadas: bool) -> tuple[list[SessionRow], list[dict[str, Any]]]:
    filas: list[SessionRow] = []
    tareas: list[dict[str, Any]] = []
    for n, reintentada in enumerate(reintentadas, start=1):
        tareas.append(_tarea(f"T-0{n}"))
        filas.append(_fila(f"T-0{n}", modelos=(SONNET, HAIKU)))
        if reintentada:
            filas.append(_fila(f"T-0{n}", intento=2, modelos=(OPUS, HAIKU)))
    return filas, tareas


@pytest.mark.parametrize(
    ("reintentadas", "propone"),
    [
        ((True, True, True, True), False),
        ((True, True, True, False, False), True),
        ((True, True, False, False, False), False),
        ((True, True, True, False, False, False), True),
    ],
    ids=["4-tareas", "5-con-3", "5-con-2", "6-con-3-en-el-limite"],
)
def test_los_modelos_con_sus_minimos(
    raiz: Path, reintentadas: tuple[bool, ...], propone: bool
) -> None:
    filas, tareas = _modelos(*reintentadas)
    esperado = [("modelos.implementacion.normal", "opus", False)]
    propuestas = _propone(raiz, *filas, tareas=tareas, solo="modelos")
    assert propuestas == (esperado if propone else [])


def test_las_criticas_y_delicadas_no_cuentan_para_los_modelos(raiz: Path) -> None:
    filas, tareas = _modelos(True, True, True, False, False)
    tareas[0]["critica"] = True
    assert _propone(raiz, *filas, tareas=tareas, solo="modelos") == []
    tareas[0]["critica"] = False
    tareas[1]["complejidad"] = "delicada"
    assert _propone(raiz, *filas, tareas=tareas, solo="modelos") == []


def test_con_normal_ya_en_opus_no_se_propone(raiz: Path) -> None:
    filas, tareas = _modelos(True, True, True, False, False)
    texto = TOML + '\n[modelos.implementacion]\nnormal = "opus"\n'
    assert _propone(raiz, *filas, tareas=tareas, texto=texto, solo="modelos") == []


def test_con_normal_en_una_tabla_se_cambia_su_modelo(raiz: Path) -> None:
    filas, tareas = _modelos(True, True, True, False, False)
    texto = (
        TOML
        + '\n[modelos.implementacion.normal]\nmodelo = "sonnet"\nesfuerzo = "medium"\n'
    )
    assert _propone(raiz, *filas, tareas=tareas, texto=texto, solo="modelos") == [
        ("modelos.implementacion.normal.modelo", "opus", False)
    ]


def test_con_normal_en_linea_no_se_propone(raiz: Path) -> None:
    filas, tareas = _modelos(True, True, True, False, False)
    texto = (
        TOML
        + "\n[modelos.implementacion]\n"
        + 'normal = { modelo = "sonnet", esfuerzo = "high" }\n'
    )
    assert _propone(raiz, *filas, tareas=tareas, texto=texto, solo="modelos") == []


def test_el_modelo_de_una_sesion_es_el_de_mas_salida() -> None:
    assert closing_proposals.family(_fila("T-01", modelos=(SONNET, OPUS))) == "sonnet"
    assert closing_proposals.family(_fila("T-01", modelos=(HAIKU, OPUS))) == "opus"
    assert closing_proposals.family(_fila("T-01", modelos=())) is None


# ── Lo que nunca se propone ─────────────────────────────────────────────────


def test_nunca_propone_una_clave_sin_efecto(raiz: Path) -> None:
    """Las de inert_keys, con todos los datos que harían proponer de todo."""
    _decisiones(raiz, 1, *["aceptada"] * 10)
    filas, tareas = _modelos(True, True, True, False, False)
    filas += [_fila("T-01", "revisar", turnos=99, ms=99 * 60_000)]
    propuestas = _propone(raiz, *filas, tareas=tareas)
    assert propuestas
    sin_efecto = {
        "guardarrailes.modo_observacion",
        "guardarrailes.ventana_horaria",
        "escalado.fallos_seguidos",
        "escalado.rondas_pr",
        "escalado.rondas_plan",
    }
    assert {clave for clave, _, _ in propuestas}.isdisjoint(sin_efecto)
    aplicado = ca.apply(
        TOML,
        [ca.Adjustment(f"A{n}", k, v) for n, (k, v, _) in enumerate(propuestas, 1)],
    )
    assert inert_keys(_config(aplicado)) == []


# ── El dato del piloto: un PR de cierre de la App fusionado antes (P5) ───────


def _pr(
    rama: str, autor: Any = APP_BOT, fusionado: bool = True, repo: str = "e/e"
) -> dict[str, Any]:
    return {
        "user": autor,
        "performed_via_github_app": None,
        "merged_at": "2026-12-01T00:00:00Z" if fusionado else None,
        "head": {"ref": rama, "repo": {"full_name": repo}},
    }


@pytest.mark.parametrize(
    ("pr", "cuenta"),
    [
        (_pr("chore/h1-cierre"), True),
        (_pr("chore/h0-cierre"), True),
        (_pr("chore/h2-cierre"), False),  # el del propio hito
        (_pr("chore/h1-cierre", user("e")), False),  # de Pedro, como el #12
        (_pr("chore/h1-cierre", IMPOSTOR_BOT), False),
        (_pr("chore/h1-cierre", fusionado=False), False),
        (_pr("chore/h1-cierre", repo="otro/e"), False),
        (_pr("feat/h1-algo"), False),
    ],
    ids=[
        "h1",
        "h0",
        "mismo-hito",
        "de-pedro",
        "impostor",
        "sin-fusionar",
        "fork",
        "tarea",
    ],
)
def test_un_cierre_anterior_es_de_la_app_fusionado_y_de_antes(
    pr: dict[str, Any], cuenta: bool
) -> None:
    assert closing_data._earlier_closing(pr, "e/e", 2) is cuenta  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize(
    ("actual", "observado", "esperado"),
    [
        (100, 61, 75),
        (100, 62, 75),
        (100, 63, 76),
        (101, 61, 76),
        (30, 10, 25),
        (25, 10, None),
        (20, 10, None),
    ],
)
def test_la_bajada_respetara_el_cuarto_y_el_suelo(
    raiz: Path, actual: int, observado: int, esperado: int | None
) -> None:
    texto = TOML + f"\n[guardarrailes.max_turnos]\nrevision = {actual}\n"
    filas = [_fila("T-01", "revisar", turnos=observado) for _ in range(10)]
    propuestas = _propone(raiz, *filas, texto=texto, solo="guardarrailes.max_turnos")
    assert propuestas == (
        []
        if esperado is None
        else [("guardarrailes.max_turnos.revision", esperado, False)]
    )


def test_el_piloto_conserva_las_subidas_y_no_propone_a3_a5(raiz: Path) -> None:
    """Regresión del piloto aportada por Pedro, con ids sintéticos."""
    texto = TOML + "\n[guardarrailes.max_turnos]\nimplementacion = 125\nrevision = 20\n"
    filas = [_fila(f"T-{n:02}", turnos=229, ms=34 * 60_000) for n in range(1, 9)]
    filas += [
        _fila(f"T-{n:02}", "revisar", turnos=17, ms=6 * 60_000) for n in range(1, 9)
    ]
    filas += [
        _fila("T-04", "revisar", turnos=17, ms=6 * 60_000),
        _fila("T-04", "corregir", turnos=100, ms=30 * 60_000),
    ]
    assert _propone(raiz, *filas, texto=texto) == [
        ("guardarrailes.max_turnos.implementacion", 250, False),
        ("guardarrailes.max_turnos.revision", 21, False),
    ]
