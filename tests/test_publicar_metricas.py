"""Tests de las métricas y los guardarraíles que publica ``menairos publicar`` (T-15).

Con el escenario de ``ayuda_publicar``: el ``menairos.toml`` de ``main`` se lee por
la API del doble y ``metricas.json`` es el fichero que escribe el workflow.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from ayuda_publicar import (
    CUERPO_SEGUIMIENTO,
    EJECUCION,
    ISSUE,
    METRICAS,
    RAMA,
    REPO,
    Escenario,
    crea,
    salida,
)
from doble_github import APP_BOT, FakeGitHub

from menairos import app_comments as ac
from menairos.app_comments import Trip
from menairos.session_facts import FACTS_FILE, Facts, observe

SEGUIMIENTO = 2
TOML = f"""[menairos]
version = "3.0.1"

[proyecto]
nombre = "ejemplo"
repo = "{REPO}"

[stack]
plantillas = ["base"]
"""


@pytest.fixture
def esc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, doble_github: FakeGitHub
) -> Escenario:
    escenario = crea(tmp_path, monkeypatch, doble_github)
    _toml(escenario, TOML)
    return escenario


def _toml(esc: Escenario, texto: str) -> None:
    esc.doble.add_file(esc.main, "menairos.toml", texto.encode("utf-8"))


def _hechos(esc: Escenario, facts: Facts) -> None:
    (esc.artefacto / FACTS_FILE).write_text(
        json.dumps(facts.as_json()), encoding="utf-8"
    )


def _lista(esc: Escenario, documento: dict[str, Any] | None = None) -> None:
    punta = esc.commit(esc.main, "a.txt")
    esc.bundle(f"refs/heads/{RAMA}", excluye=esc.main)
    esc.escribe(documento or salida())
    assert punta


def _de_tipo(esc: Escenario, tipo: str, numero: int = ISSUE) -> list[str]:
    return [
        c["body"]
        for c in esc.doble.comments.get(numero, [])
        if (marca := ac.read_mark(c["body"])) is not None and marca.kind == tipo
    ]


def _leidas(esc: Escenario) -> ac.SessionMetrics:
    [cuerpo] = _de_tipo(esc, "metricas")
    return ac.read_metrics(cuerpo)


def _con_seguimiento(esc: Escenario) -> None:
    issue = esc.doble.add_issue(
        "Seguimiento del hito 1", CUERPO_SEGUIMIENTO, author=APP_BOT
    )
    assert issue["number"] == SEGUIMIENTO


def _sesion_previa(esc: Escenario, ejecucion: int, *tipos: str) -> None:
    for tipo in tipos:
        marca = ac.Mark(tipo, 1, "T-05", "implementar", 1, ejecucion, "0" * 16)
        esc.doble.add_comment(ISSUE, f"{marca.text}\n", author=APP_BOT)


MUERTA = Facts(None, {}, None, True)


# ── El comentario de métricas, en todos los caminos ─────────────────────────


def test_publica_las_metricas_y_denegaciones_de_metricas_json(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    propias = {**METRICAS, "turnos": 7}
    _lista(esc)
    _hechos(esc, Facts(propias, {"Bash": 3}))
    assert esc.publica(capsys)[0] == 0
    leidas = _leidas(esc)
    assert leidas.turns == 7
    assert leidas.denials == {"Bash": 3}
    assert leidas.trips == ()


def test_de_las_ordenes_denegadas_solo_sale_el_programa(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """La orden entera, aun filtrada, se queda en metricas.json (P2)."""
    _lista(esc)
    denegadas = [
        {"tool_name": "Bash", "tool_input": {"command": orden}}
        for orden in ("npm ci --argumento", "npm run x", "CLAVE=abc ./argumento")
    ]
    result = {"type": "result", "permission_denials": denegadas}
    facts = observe([result], METRICAS)
    assert [o.text for o in facts.orders][0] == "npm ci --argumento"
    _hechos(esc, facts)
    codigo, _, err = esc.publica(capsys)
    assert codigo == 0
    assert _leidas(esc).programs == {"npm": 2, "otro": 1}
    for texto in (*esc.comentarios(), *esc.salidas, err):
        assert "argumento" not in texto and "npm ci" not in texto


def test_con_un_metricas_json_de_la_v3_1_1_los_programas_son_sin_dato(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc)
    antiguo = {
        "metricas": {**METRICAS, "turnos": 7},
        "denegaciones": {"Bash": 3},
        "fin": None,
        "sin_arrancar": False,
    }
    (esc.artefacto / FACTS_FILE).write_text(json.dumps(antiguo), encoding="utf-8")
    assert esc.publica(capsys)[0] == 0
    leidas = _leidas(esc)
    assert (leidas.turns, leidas.denials, leidas.programs) == (7, {"Bash": 3}, None)


def test_sin_metricas_json_usa_las_de_salida_y_las_denegaciones_sin_dato(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc)
    assert esc.publica(capsys)[0] == 0
    leidas = _leidas(esc)
    assert (leidas.turns, leidas.denials) == (METRICAS["turnos"], None)


def test_una_sesion_sin_salida_publica_las_metricas(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _hechos(esc, Facts({**METRICAS, "turnos": 3}, {"Write": 1}))
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "sin-salida"
    assert _leidas(esc).turns == 3
    assert len(_de_tipo(esc, "fallo")) == 1


def test_sin_nada_las_metricas_son_sin_dato(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    assert esc.publica(capsys)[0] == 1
    [cuerpo] = _de_tipo(esc, "metricas")
    assert "Sin dato" in cuerpo


def test_repetir_no_repite_las_metricas(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.publica(capsys)
    esc.publica(capsys)
    assert len(_de_tipo(esc, "metricas")) == 1


# ── Los disparos ────────────────────────────────────────────────────────────


def test_un_disparo_se_registra_y_no_cambia_nada_mas(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc)
    _hechos(esc, Facts({**METRICAS, "turnos": 220, "duracion_ms": 5_000_000}))
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 0 and informe is not None and informe["ok"]
    assert [t.code for t in _leidas(esc).trips or ()] == [
        "sesion-turnos",
        "sesion-tiempo",
    ]
    assert len(esc.doble.pulls) == 1
    assert esc.etiquetas() == ["tipo:tarea"]


def test_el_tope_de_turnos_que_salta_se_registra(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _hechos(esc, Facts(None, {}, "max_turnos"))
    esc.publica(capsys)
    assert _leidas(esc).trips == (Trip("tope-turnos", 275, 275),)


def test_un_exito_por_encima_del_tope_tambien_es_el_tope(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """El corte que ve la acción y no Claude Code (T-01 del hito 2)."""
    _lista(esc)
    _hechos(esc, Facts({**METRICAS, "turnos": 276}, {}, cut="tope"))
    esc.publica(capsys)
    assert Trip("tope-turnos", 276, 275) in (_leidas(esc).trips or ())


def test_los_umbrales_son_los_del_menairos_toml_de_main(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _toml(esc, TOML + "\n[guardarrailes]\nsesiones_por_tarea = 1\n")
    _lista(esc)
    esc.publica(capsys)
    assert _leidas(esc).trips == (Trip("tarea-sesiones", 1, 1),)


def test_la_octava_sesion_de_la_tarea_dispara(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    for ejecucion in range(1, 8):  # siete sesiones, de dos comentarios cada una
        _sesion_previa(esc, ejecucion, "sesion", "metricas")
    _lista(esc)
    esc.publica(capsys)
    propio = _de_tipo(esc, "metricas")[-1]
    assert ac.read_metrics(propio).trips == (Trip("tarea-sesiones", 8, 8),)


def test_seis_sesiones_previas_no_disparan(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    for ejecucion in range(1, 7):
        _sesion_previa(esc, ejecucion, "sesion", "fallo", "metricas")
    _lista(esc)
    esc.publica(capsys)
    assert ac.read_metrics(_de_tipo(esc, "metricas")[-1]).trips == ()


@pytest.mark.parametrize("texto", ["esto no es toml [", "[proyecto]\n", "\ud800"])
def test_un_menairos_toml_que_no_se_lee_no_para_la_publicacion(
    esc: Escenario, capsys: pytest.CaptureFixture[str], texto: str
) -> None:
    esc.doble.add_file(
        esc.main, "menairos.toml", texto.encode("utf-8", "surrogatepass")
    )
    _lista(esc)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 0 and informe is not None and informe["ok"]
    assert _leidas(esc).trips is None
    assert len(esc.doble.pulls) == 1


def test_sin_menairos_toml_en_main_sigue(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.doble.repo_files.clear()
    _lista(esc)
    assert esc.publica(capsys)[0] == 0
    assert _leidas(esc).trips is None


# ── La sesión que muere al arrancar ─────────────────────────────────────────


def test_una_sesion_que_no_arranca_avisa_en_el_seguimiento(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _con_seguimiento(esc)
    _hechos(esc, MUERTA)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "sin-arrancar"
    [fallo] = _de_tipo(esc, "fallo")
    assert "CLAUDE_CODE_OAUTH_TOKEN" in fallo
    [aviso] = _de_tipo(esc, "aviso", SEGUIMIENTO)
    assert "T-05" in aviso and f"#{ISSUE}" in aviso and str(EJECUCION) in aviso
    assert "CLAUDE_CODE_OAUTH_TOKEN" in aviso
    esc.publica(capsys)
    assert len(_de_tipo(esc, "aviso", SEGUIMIENTO)) == 1


def test_sin_seguimiento_queda_el_fallo(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _hechos(esc, MUERTA)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "sin-arrancar"
    assert len(_de_tipo(esc, "fallo")) == 1


def test_la_cuota_gana_a_la_sesion_que_no_arranca(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _con_seguimiento(esc)
    _hechos(esc, MUERTA)
    (esc.artefacto / "cuota.json").write_text(
        '{"cuota_agotada": true, "ventana": "five_hour"}', encoding="utf-8"
    )
    _, informe, _ = esc.publica(capsys)
    assert informe is not None and informe["motivo"] == ac.QUOTA_REASON
    assert _de_tipo(esc, "aviso", SEGUIMIENTO) == []


def test_un_rechazo_que_no_es_de_sesion_cortada_conserva_su_motivo(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _con_seguimiento(esc)
    esc.escribe(salida(papel="implementar", issue=99))
    _hechos(esc, MUERTA)
    _, informe, _ = esc.publica(capsys)
    assert informe is not None and informe["motivo"] == "otra-ejecucion"
    assert _de_tipo(esc, "aviso", SEGUIMIENTO) == []


def test_los_escalados_del_repaso_y_de_la_fusion_no_son_sesiones(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    for ejecucion in range(1, 7):
        _sesion_previa(esc, ejecucion, "metricas")
    for ejecucion, papel in ((90, "repaso"), (91, "fusion")):
        for tipo in ("escalado", "fallo"):
            marca = ac.Mark(tipo, 1, "T-05", papel, 1, ejecucion, "0" * 16)
            esc.doble.add_comment(ISSUE, f"{marca.text}\n", author=APP_BOT)
    # Y un escalado de sesión sin su comentario de métricas no se cuenta aparte.
    marca = ac.Mark("escalado", 1, "T-05", "implementar", 1, 92, "0" * 16)
    esc.doble.add_comment(ISSUE, f"{marca.text}\n", author=APP_BOT)
    _lista(esc)
    esc.publica(capsys)
    assert ac.read_metrics(_de_tipo(esc, "metricas")[-1]).trips == ()


def test_un_rechazo_tras_leer_la_salida_conserva_sus_metricas(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.escribe(salida())  # sin bundle: sin-bundle
    _, informe, _ = esc.publica(capsys)
    assert informe is not None and informe["motivo"] == "sin-bundle"
    assert _leidas(esc).turns == METRICAS["turnos"]


def test_una_salida_de_otra_ejecucion_no_da_sus_metricas(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.escribe(salida(issue=99))
    esc.publica(capsys)
    assert _leidas(esc).turns is None


# ── Las escrituras denegadas de un intento fallido (#209) ───────────────────

ESCRITURAS = "- Escrituras denegadas:"


def _linea_de_escrituras(esc: Escenario) -> str | None:
    [cuerpo] = _de_tipo(esc, "metricas")
    return next((ln for ln in cuerpo.splitlines() if ln.startswith(ESCRITURAS)), None)


def test_un_fallo_de_la_sesion_dice_cuantas_escrituras_se_denegaron(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc, salida("fallo"))
    _hechos(esc, Facts(METRICAS, {"Edit": 2, "Write": 3, "Bash": 4}))
    assert esc.publica(capsys)[0] == 1
    assert _linea_de_escrituras(esc) == (
        "- Escrituras denegadas: 5 (`Edit` y `Write`): la sesión no pudo escribir, "
        "que puede ser la causa del fallo."
    )
    # La línea no cambia lo que se lee de vuelta.
    assert _leidas(esc).denials == {"Bash": 4, "Edit": 2, "Write": 3}


def test_un_fallo_del_publicador_tambien_lo_dice(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """La sesión no dejó salida.json: el «Intento fallido» es del publicador."""
    _hechos(esc, Facts(METRICAS, {"Write": 1}))
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1 and informe is not None and informe["motivo"] == "sin-salida"
    linea = _linea_de_escrituras(esc)
    assert linea is not None and linea.startswith(f"{ESCRITURAS} 1 ")


def test_un_fallo_sin_escrituras_denegadas_no_lleva_la_linea(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc, salida("fallo"))
    _hechos(esc, Facts(METRICAS, {"Bash": 4}))
    assert esc.publica(capsys)[0] == 1
    assert _linea_de_escrituras(esc) is None


def test_una_entrega_con_escrituras_denegadas_no_lleva_la_linea(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc)
    _hechos(esc, Facts(METRICAS, {"Edit": 2, "Write": 1}))
    assert esc.publica(capsys)[0] == 0
    assert _linea_de_escrituras(esc) is None


def test_un_escalado_con_escrituras_denegadas_no_lleva_la_linea(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.escribe(salida("escalado"))
    _hechos(esc, Facts(METRICAS, {"Edit": 2}))
    assert esc.publica(capsys)[0] == 0
    assert _linea_de_escrituras(esc) is None
