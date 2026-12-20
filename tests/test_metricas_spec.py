"""Tests de las métricas de la especificación (T-11): el tiempo de Pedro, el Resumen del
informe de revisión y `spec tiempo`.

El reloj es falso: cada hora se da a mano. Datos sintéticos.
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from ayuda_bucle import (
    INFORME,
    crear_raiz,
    de_pedro,
    en_informe,
    estados,
    informe,
    limpio,
    orden,
    pregunta,
    responder,
    revision,
    vuelta,
)
from ayuda_informe2 import DOCUMENTO, informe2
from ayuda_informe2 import hallazgo as hallazgo_informe
from ayuda_stacks import git

from menairos import spec_metrics, spec_report
from menairos.cli import main
from menairos.spec_metrics import Ledger

OBJETIVO = ".menairos/metricas-hito-1.json"


def hora(texto: str) -> datetime:
    """`10:07` o `10:07:30`, de un día fijo."""
    partes = [int(p) for p in texto.split(":")]
    return datetime(2026, 12, 19, *partes, tzinfo=UTC)


def leer(texto: str) -> spec_report.Report:
    informe_leido, problemas = spec_report.parse(texto, (DOCUMENTO,))
    assert problemas == []
    return informe_leido


def valores(report: spec_report.Report) -> dict[str, str]:
    return dict(spec_metrics.read_summary(report.summary))


def con_marcas(report: spec_report.Report, marcas: Ledger) -> dict[str, str]:
    return valores(spec_metrics.refresh(report, marcas))


# ── El tiempo de Pedro: marcas con un reloj falso ───────────────────────────


def test_un_tramo_suma_lo_que_tardo_pedro_en_responder() -> None:
    marcas = Ledger().present("crear-spec", "producto", hora("10:00"))
    marcas = marcas.answer("crear-spec", "producto", hora("10:07"))
    assert marcas.minutes == 7
    assert marcas.unanswered == 0


def test_los_tramos_se_suman_y_un_bloque_sin_respuesta_no_suma() -> None:
    marcas = Ledger()
    marcas = marcas.present("crear-spec", "producto", hora("10:00"))
    marcas = marcas.answer("crear-spec", "producto", hora("10:07"))
    marcas = marcas.present("crear-spec", "tecnico-a", hora("11:00"))
    marcas = marcas.answer("crear-spec", "tecnico-a", hora("11:20"))
    marcas = marcas.present("validar-spec", "informe-V1", hora("12:00"))
    assert marcas.minutes == 27
    assert marcas.unanswered == 1
    marcas = marcas.answer("validar-spec", None, hora("12:05"))
    assert marcas.minutes == 32
    assert marcas.unanswered == 0


def test_presentar_otra_vez_un_bloque_que_espera_conserva_el_primer_momento() -> None:
    marcas = Ledger().present("crear-spec", "producto", hora("10:00"))
    otra = marcas.present("crear-spec", "producto", hora("10:30"))
    assert otra == marcas
    cerrada = otra.answer("crear-spec", "producto", hora("10:40"))
    assert cerrada.minutes == 40
    # Ya respondido, presentarlo de nuevo abre un tramo nuevo.
    de_nuevo = cerrada.present("crear-spec", "producto", hora("11:00"))
    assert len(de_nuevo.spans) == 2
    assert de_nuevo.minutes == 40


def test_sin_marcas_no_hay_dato_y_con_marcas_sin_respuesta_son_cero_minutos() -> None:
    assert Ledger().minutes is None
    assert Ledger().present("crear-spec", "producto", hora("10:00")).minutes == 0


@pytest.mark.parametrize(
    ("segundos", "minutos"), [(29, 0), (30, 1), (89, 1), (90, 2), (3600, 60)]
)
def test_los_minutos_son_el_entero_mas_cercano(segundos: int, minutos: int) -> None:
    empieza = hora("10:00:00")
    marcas = Ledger().present("crear-spec", "producto", empieza)
    marcas = marcas.answer(
        "crear-spec", "producto", empieza + timedelta(seconds=segundos)
    )
    assert marcas.minutes == minutos


def test_una_respuesta_anterior_a_la_presentacion_cuenta_cero() -> None:
    marcas = Ledger().present("crear-spec", "producto", hora("10:30"))
    assert marcas.answer("crear-spec", "producto", hora("10:00")).minutes == 0


def test_responder_a_un_bloque_cierra_solo_el_suyo() -> None:
    marcas = Ledger().present("crear-spec", "producto", hora("10:00"))
    marcas = marcas.present("crear-spec", "tecnico-a", hora("10:00"))
    marcas = marcas.answer("crear-spec", "producto", hora("10:10"))
    assert marcas.is_open("crear-spec", "tecnico-a")
    assert not marcas.is_open("crear-spec", "producto")
    assert marcas.minutes == 10


def test_el_fichero_de_marcas_se_lee_como_se_escribio(tmp_path: Path) -> None:
    marcas = Ledger().present("crear-spec", "producto", hora("10:00"))
    marcas = marcas.answer("crear-spec", "producto", hora("10:07"))
    marcas = marcas.present("validar-spec", "informe-V1", hora("12:00"))
    marcas = marcas.revoke(["V1-R-04", "V1-R-02", "V1-R-04"])
    spec_metrics.write(tmp_path, 1, marcas)
    assert spec_metrics.read(tmp_path, 1) == marcas
    escrito = json.loads((tmp_path / OBJETIVO).read_text(encoding="utf-8"))
    assert escrito["revocados"] == ["V1-R-02", "V1-R-04"]
    assert escrito["tramos"][0]["presentado"] == "2026-12-19T10:00:00Z"
    assert escrito["tramos"][1]["respondido"] is None


@pytest.mark.parametrize(
    "contenido",
    [
        "no es json",
        "[]",
        '{"version": 2, "tramos": [], "revocados": []}',
        '{"version": 1, "tramos": [], "revocados": ["no"]}',
        '{"version": 1, "tramos": {}, "revocados": []}',
        '{"version": 1, "tramos": "x", "revocados": []}',
        '{"version": 1, "revocados": []}',
        '{"version": 1, "tramos": [{"origen": "otro", "bloque": "x", '
        '"presentado": "2026-12-19T10:00:00Z", "respondido": null}], "revocados": []}',
        '{"version": 1, "tramos": [{"origen": "crear-spec", "bloque": "x", '
        '"presentado": "ayer", "respondido": null}], "revocados": []}',
    ],
)
def test_un_fichero_de_marcas_que_no_vale_se_dice_y_no_se_ignora(
    tmp_path: Path, contenido: str
) -> None:
    (tmp_path / ".menairos").mkdir()
    (tmp_path / OBJETIVO).write_text(contenido, encoding="utf-8")
    with pytest.raises(spec_metrics.MetricsError, match="metricas-hito-1"):
        spec_metrics.read(tmp_path, 1)


def test_sin_fichero_las_marcas_estan_vacias(tmp_path: Path) -> None:
    assert spec_metrics.read(tmp_path, 1) == Ledger()


def test_responder_a_un_bloque_no_presentado_no_escribe_nada(tmp_path: Path) -> None:
    with pytest.raises(spec_metrics.MetricsRefused, match="no está presentado"):
        spec_metrics.answered(tmp_path, 1, "crear-spec", "producto", hora("10:00"))
    assert not (tmp_path / OBJETIVO).exists()


# ── El Resumen del informe ──────────────────────────────────────────────────


def test_el_resumen_trae_las_seis_lineas_al_final_y_conserva_las_del_bucle() -> None:
    informe_leido = leer(
        informe2(
            hallazgo_informe(1, 1, "resuelto", clase="detalle"),
            hallazgo_informe(1, 2, "de-pedro", clase="duda"),
            resumen="- V1: vuelta 1, vuelta 2; sin paradas.",
        )
    )
    marcas = Ledger().present("validar-spec", "informe-V1", hora("10:00"))
    marcas = marcas.answer("validar-spec", None, hora("10:12"))
    nuevo = spec_metrics.refresh(informe_leido, marcas)
    assert nuevo.summary[0] == "- V1: vuelta 1, vuelta 2; sin paradas."
    assert [spec_metrics._label(linea) for linea in nuevo.summary[1:]] == list(
        spec_metrics.LABELS
    )
    assert valores(nuevo) == {
        "Tiempo de Pedro": "12 min (medido: cota superior)",
        "Vueltas": "2",
        "Pasadas": "0",
        "Hallazgos": "2 (detalle 1, duda 1)",
        "Hallazgos que le llegaron a Pedro": "1",
        "Revocado por Pedro": "0 de 1 (0 %)",
    }
    # Escribirlo otra vez no lo duplica, y el informe resultante es válido.
    otra = spec_metrics.refresh(nuevo, marcas)
    assert otra.summary == nuevo.summary
    leer(spec_report.render(otra))


def test_las_pasadas_y_las_vueltas_se_cuentan_aparte() -> None:
    resumen = "\n".join(
        [
            "- V1: vuelta 1, vuelta 2, vuelta 3, vuelta final, revisión corta; "
            "sin paradas.",
            "- V1: pasada tras las respuestas de Pedro.",
            "- V2: vuelta 1; paró porque los bloqueantes que cuentan no bajaron.",
            "- V2: pasada tras las respuestas de Pedro.",
        ]
    )
    informe_leido = leer(informe2(hallazgo_informe(1, 1, "resuelto"), resumen=resumen))
    datos = con_marcas(informe_leido, Ledger())
    assert (datos["Vueltas"], datos["Pasadas"]) == ("6", "2")


def test_sin_marcas_el_tiempo_es_sin_dato_y_no_cero() -> None:
    informe_leido = leer(informe2(hallazgo_informe(1, 1, "resuelto")))
    assert con_marcas(informe_leido, Ledger())["Tiempo de Pedro"] == (
        "sin dato (sin marcas de hora)"
    )


def test_un_bloque_sin_respuesta_se_dice_y_no_suma() -> None:
    informe_leido = leer(informe2(hallazgo_informe(1, 1, "resuelto")))
    marcas = Ledger().present("crear-spec", "producto", hora("10:00"))
    marcas = marcas.answer("crear-spec", "producto", hora("10:05"))
    marcas = marcas.present("crear-spec", "tecnico-a", hora("11:00"))
    assert con_marcas(informe_leido, marcas)["Tiempo de Pedro"] == (
        "5 min (medido: cota superior; 1 bloque sin respuesta no suma)"
    )


@pytest.mark.parametrize(
    ("hallazgos", "revocados", "esperado"),
    [
        # El solucionador no decidió nada: sin dato, no 0 %.
        ([hallazgo_informe(1, 1, "de-pedro", clase="duda")], (), "sin dato"),
        # Pedro revocó su única decisión: 100 %.
        (
            [hallazgo_informe(1, 1, "resuelto", decidido="pedro")],
            ("V1-R-01",),
            "1 de 1 (100 %)",
        ),
        (
            [
                hallazgo_informe(1, 1, "resuelto", decidido="pedro"),
                hallazgo_informe(1, 2, "resuelto"),
                hallazgo_informe(1, 3, "resuelto"),
            ],
            ("V1-R-01",),
            "1 de 3 (33 %)",
        ),
        (
            [
                hallazgo_informe(1, 1, "resuelto", decidido="pedro"),
                hallazgo_informe(1, 2, "resuelto", decidido="pedro"),
                hallazgo_informe(1, 3, "resuelto"),
            ],
            ("V1-R-01", "V1-R-02"),
            "2 de 3 (67 %)",
        ),
        (
            [hallazgo_informe(1, 1, "resuelto"), hallazgo_informe(1, 2, "descartado")],
            (),
            "0 de 2 (0 %)",
        ),
        # Lo que Pedro decidió desde el principio no es una decisión del solucionador.
        (
            [
                hallazgo_informe(1, 1, "resuelto", decidido="pedro"),
                hallazgo_informe(1, 2, "resuelto"),
            ],
            (),
            "0 de 1 (0 %)",
        ),
    ],
)
def test_el_porcentaje_revocado(
    hallazgos: list[str], revocados: tuple[str, ...], esperado: str
) -> None:
    informe_leido = leer(informe2(*hallazgos))
    marcas = Ledger().revoke(revocados)
    assert con_marcas(informe_leido, marcas)["Revocado por Pedro"] == esperado


def test_lo_revocado_se_cuenta_una_vez_aunque_el_solucionador_lo_decida_otra_vez() -> (
    None
):
    informe_leido = leer(informe2(hallazgo_informe(1, 1, "resuelto")))
    marcas = Ledger().revoke(["V1-R-01"])
    assert con_marcas(informe_leido, marcas)["Revocado por Pedro"] == "1 de 1 (100 %)"


def test_un_id_revocado_que_el_informe_no_tiene_no_cuenta() -> None:
    informe_leido = leer(informe2(hallazgo_informe(1, 1, "resuelto")))
    marcas = Ledger().revoke(["V9-R-09"])
    assert con_marcas(informe_leido, marcas)["Revocado por Pedro"] == "0 de 1 (0 %)"
    sin_nada = leer(informe2(hallazgo_informe(1, 1, "de-pedro", clase="duda")))
    assert con_marcas(sin_nada, marcas)["Revocado por Pedro"] == "sin dato"


def test_le_llegaron_las_de_su_clase_las_de_de_pedro_y_lo_que_decidio_sin_revocar() -> (
    None
):
    informe_leido = leer(
        informe2(
            hallazgo_informe(1, 1, "de-pedro", clase="riesgo"),
            hallazgo_informe(1, 2, "de-pedro", clase="detalle"),
            hallazgo_informe(1, 3, "resuelto", clase="opciones", decidido="pedro"),
            hallazgo_informe(1, 4, "resuelto", clase="detalle", decidido="pedro"),
            hallazgo_informe(1, 5, "resuelto", clase="detalle", decidido="pedro"),
            hallazgo_informe(1, 6, "resuelto", clase="detalle"),
        )
    )
    # El 5 lo decidió Pedro porque revocó lo del solucionador: no le llegó.
    marcas = Ledger().revoke(["V1-R-05"])
    assert con_marcas(informe_leido, marcas)["Hallazgos que le llegaron a Pedro"] == "4"


# ── Pedro corrige su tiempo ─────────────────────────────────────────────────


def _con_tiempo(linea: str) -> spec_report.Report:
    return leer(
        informe2(
            hallazgo_informe(1, 1, "resuelto"),
            resumen=f"- V1: vuelta 1; sin paradas.\n- **Tiempo de Pedro:** {linea}",
        )
    )


def test_pedro_corrige_su_tiempo_y_queda_dicho_que_lo_corrigio() -> None:
    informe_leido = _con_tiempo("30 min (corregido por Pedro; medido: 45 min)")
    marcas = Ledger().present("crear-spec", "producto", hora("10:00"))
    marcas = marcas.answer("crear-spec", "producto", hora("10:50"))
    nuevo = spec_metrics.refresh(informe_leido, marcas)
    # Su valor se conserva, lo medido se pone al día y la línea sigue diciéndolo.
    assert valores(nuevo)["Tiempo de Pedro"] == (
        "30 min (corregido por Pedro; medido: 50 min)"
    )
    assert spec_metrics.refresh(nuevo, marcas).summary == nuevo.summary


def test_la_correccion_de_un_tiempo_que_no_se_midio_dice_sin_dato() -> None:
    informe_leido = _con_tiempo("20 min (corregido por Pedro; medido: sin dato)")
    assert con_marcas(informe_leido, Ledger())["Tiempo de Pedro"] == (
        "20 min (corregido por Pedro; medido: sin dato)"
    )


def test_una_linea_de_tiempo_que_no_se_entiende_se_deja_como_la_escribio_pedro() -> (
    None
):
    informe_leido = _con_tiempo("unos veinte minutos")
    marcas = Ledger().present("crear-spec", "producto", hora("10:00"))
    marcas = marcas.answer("crear-spec", "producto", hora("10:50"))
    assert con_marcas(informe_leido, marcas)["Tiempo de Pedro"] == "unos veinte minutos"


def test_la_linea_medida_se_regenera_y_no_se_toma_por_una_correccion() -> None:
    informe_leido = _con_tiempo("5 min (medido: cota superior)")
    marcas = Ledger().present("crear-spec", "producto", hora("10:00"))
    marcas = marcas.answer("crear-spec", "producto", hora("10:50"))
    assert con_marcas(informe_leido, marcas)["Tiempo de Pedro"] == (
        "50 min (medido: cota superior)"
    )


# ── Lo que copia el informe del hito ────────────────────────────────────────


def test_lo_que_se_lee_del_resumen_sin_las_lineas_es_sin_dato() -> None:
    informe_leido = leer(informe2(hallazgo_informe(1, 1, "resuelto")))
    assert set(valores(informe_leido).values()) == {"sin dato"}
    assert list(valores(informe_leido)) == list(spec_metrics.LABELS)


@pytest.mark.parametrize("valor", ["con `código`", "a | b", "x" * 201, "<b>"])
def test_un_valor_que_no_es_texto_llano_sale_ilegible(valor: str) -> None:
    resumen = f"- **Vueltas:** {valor}"
    assert valores(leer(informe2(hallazgo_informe(1, 1), resumen=resumen)))[
        "Vueltas"
    ] == ("ilegible")


# ── `spec tiempo` ───────────────────────────────────────────────────────────


@pytest.fixture
def raiz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return crear_raiz(tmp_path, monkeypatch)


@pytest.fixture
def reloj(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """El reloj de las marcas: devuelve, uno a uno, los momentos que da el test."""
    pendientes: list[str] = []

    def siguiente() -> datetime:
        return hora(pendientes.pop(0))

    monkeypatch.setattr(spec_metrics, "now", siguiente)
    return pendientes


def tiempo(
    raiz: Path, capsys: pytest.CaptureFixture[str], *argumentos: str
) -> tuple[int, dict[str, Any]]:
    codigo = main(["spec", "tiempo", *argumentos, "--raiz", str(raiz), "--json"])
    return codigo, json.loads(capsys.readouterr().out or "null")


def test_presentar_y_responder_un_bloque_suma_su_tramo(
    raiz: Path, capsys: pytest.CaptureFixture[str], reloj: list[str]
) -> None:
    reloj += ["10:00", "10:09"]
    codigo, datos = tiempo(raiz, capsys, "presentar", "producto")
    assert (codigo, datos["ok"], datos["nuevo"], datos["hito"]) == (0, True, True, 1)
    codigo, datos = tiempo(raiz, capsys, "responder", "producto")
    assert (codigo, datos["ok"], datos["minutos"]) == (0, True, 9)
    marcas = spec_metrics.read(raiz, 1)
    assert [(s.origin, s.block) for s in marcas.spans] == [("crear-spec", "producto")]
    assert marcas.minutes == 9


def test_presentar_de_nuevo_no_abre_otro_tramo(
    raiz: Path, capsys: pytest.CaptureFixture[str], reloj: list[str]
) -> None:
    reloj += ["10:00", "10:30"]
    tiempo(raiz, capsys, "presentar", "tecnico-a")
    codigo, datos = tiempo(raiz, capsys, "presentar", "tecnico-a")
    assert (codigo, datos["nuevo"]) == (0, False)
    assert len(spec_metrics.read(raiz, 1).spans) == 1


def test_responder_sin_presentar_sale_con_1_y_no_escribe(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo, datos = tiempo(raiz, capsys, "responder", "producto")
    assert (codigo, datos["ok"], datos["motivo"]) == (1, False, "sin-presentar")
    assert not (raiz / OBJETIVO).exists()


def test_un_fichero_de_marcas_roto_sale_con_2(
    raiz: Path, capsys: pytest.CaptureFixture[str], reloj: list[str]
) -> None:
    (raiz / ".menairos").mkdir(exist_ok=True)
    (raiz / OBJETIVO).write_text("{", encoding="utf-8")
    reloj.append("10:00")
    codigo = main(["spec", "tiempo", "presentar", "producto", "--raiz", str(raiz)])
    assert codigo == 2
    assert "metricas-hito-1" in capsys.readouterr().err


def test_el_bloque_tiene_que_ser_uno_de_crear_spec(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as salida:
        main(["spec", "tiempo", "presentar", "otro", "--raiz", str(raiz)])
    assert salida.value.code == 2
    assert "producto" in capsys.readouterr().err


def test_sin_estado_ni_hito_la_orden_dice_que_no_puede(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    vacia = tmp_path / "vacia"
    vacia.mkdir()
    codigo = main(["spec", "tiempo", "presentar", "producto", "--raiz", str(vacia)])
    assert codigo == 2
    assert "error" in capsys.readouterr().err


def test_en_texto_dice_lo_que_hizo(
    raiz: Path, capsys: pytest.CaptureFixture[str], reloj: list[str]
) -> None:
    reloj += ["10:00", "10:03"]
    main(["spec", "tiempo", "presentar", "producto", "--raiz", str(raiz)])
    assert "anotado" in capsys.readouterr().out
    main(["spec", "tiempo", "responder", "producto", "--raiz", str(raiz)])
    assert "Tiempo de Pedro hasta ahora: 3 min" in capsys.readouterr().out


# ── El bucle de /validar-spec lo anota solo ─────────────────────────────────


def _hasta_el_informe(raiz: Path, capsys: pytest.CaptureFixture[str]) -> None:
    orden(raiz, capsys, "empezar")
    vuelta(raiz, capsys, revision((), (), [pregunta(1)]), [de_pedro("V1-R-01")])
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["accion"]) == (0, "informe"), datos


def test_el_bucle_presenta_el_informe_y_responder_lo_cierra_y_lo_suma(
    raiz: Path, capsys: pytest.CaptureFixture[str], reloj: list[str]
) -> None:
    reloj += ["12:00", "12:25"]
    _hasta_el_informe(raiz, capsys)
    marcas = spec_metrics.read(raiz, 1)
    assert [(s.origin, s.block, s.answered) for s in marcas.spans] == [
        ("validar-spec", "informe-V1", None)
    ]
    assert limpio(raiz)  # las marcas van en el commit del bucle, no quedan sueltas
    resumen = valores(informe(raiz))
    assert resumen["Tiempo de Pedro"] == (
        "0 min (medido: cota superior; 1 bloque sin respuesta no suma)"
    )
    codigo, datos = responder(raiz, capsys, "V1-R-01: a")
    assert codigo == 0, datos
    assert spec_metrics.read(raiz, 1).minutes == 25
    assert valores(informe(raiz))["Tiempo de Pedro"] == "25 min (medido: cota superior)"
    assert limpio(raiz)


def test_siguiente_no_abre_otro_tramo_si_el_informe_ya_esta_presentado(
    raiz: Path, capsys: pytest.CaptureFixture[str], reloj: list[str]
) -> None:
    reloj += ["12:00", "12:30"]
    _hasta_el_informe(raiz, capsys)
    orden(raiz, capsys, "siguiente")
    assert len(spec_metrics.read(raiz, 1).spans) == 1
    assert reloj == ["12:30"]


def test_responder_cierra_el_tramo_de_su_validacion_y_no_los_de_otra(
    raiz: Path, capsys: pytest.CaptureFixture[str], reloj: list[str]
) -> None:
    reloj += ["12:30"]
    en_informe(raiz, [hallazgo_informe(1, 1, "de-pedro", clase="duda")])
    viejas = Ledger().present("validar-spec", "informe-V9", hora("08:00"))
    viejas = viejas.present("validar-spec", "informe-V1", hora("12:00"))
    spec_metrics.write(raiz, 1, viejas)
    git(raiz, "add", "--all")
    git(raiz, "commit", "--quiet", "--message", "marcas")
    codigo, datos = responder(raiz, capsys, "V1-R-01: a")
    assert codigo == 0, datos
    marcas = spec_metrics.read(raiz, 1)
    assert marcas.is_open("validar-spec", "informe-V9")
    assert not marcas.is_open("validar-spec", "informe-V1")
    assert marcas.minutes == 30  # solo el de la validación 1


def test_un_fichero_de_marcas_sin_commit_para_el_bucle_y_lo_dice(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [hallazgo_informe(1, 1, "de-pedro", clase="duda")])
    spec_metrics.write(
        raiz, 1, Ledger().present("crear-spec", "producto", hora("9:00"))
    )
    codigo, datos = responder(raiz, capsys, "V1-R-01: a")
    assert (codigo, datos["motivo"]) == (1, "ajenos")
    assert OBJETIVO in datos["errores"][0]
    assert "ficheros del propio bucle" in datos["errores"][1]
    assert estados(raiz) == {"V1-R-01": "de-pedro"}


def test_las_marcas_de_crear_spec_y_de_validar_spec_se_suman_en_el_informe(
    raiz: Path, capsys: pytest.CaptureFixture[str], reloj: list[str]
) -> None:
    # Lo de /crear-spec, con un bloque que Pedro nunca respondió, ya en un commit.
    reloj += ["09:00", "09:10", "09:20"]
    tiempo(raiz, capsys, "presentar", "producto")
    tiempo(raiz, capsys, "responder", "producto")
    tiempo(raiz, capsys, "presentar", "tecnico-b")
    git(raiz, "add", "--all")
    git(raiz, "commit", "--quiet", "--message", "marcas de crear-spec")
    reloj += ["12:00", "12:05"]
    _hasta_el_informe(raiz, capsys)
    responder(raiz, capsys, "V1-R-01: a")
    # 10 min del bloque de producto y 5 del informe; el técnico B no suma.
    assert valores(informe(raiz))["Tiempo de Pedro"] == (
        "15 min (medido: cota superior; 1 bloque sin respuesta no suma)"
    )


def test_revocar_lo_del_solucionador_lo_anota_y_lo_de_pedro_no(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(
        raiz,
        [
            hallazgo_informe(1, 1, "resuelto"),
            hallazgo_informe(1, 2, "resuelto", decidido="pedro"),
            hallazgo_informe(1, 3, "de-pedro", clase="duda"),
        ],
    )
    codigo, datos = responder(
        raiz, capsys, "revoco V1-R-01: otra\nrevoco V1-R-02: otra"
    )
    assert codigo == 0, datos
    # Solo lo primero era una decisión del solucionador.
    assert spec_metrics.read(raiz, 1).revoked == ("V1-R-01",)
    assert valores(informe(raiz))["Revocado por Pedro"] == "1 de 1 (100 %)"
    assert estados(raiz)["V1-R-01"] == "resuelto"
    assert limpio(raiz)


def test_un_fichero_de_marcas_roto_para_el_bucle_y_no_escribe(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [hallazgo_informe(1, 1, "de-pedro", clase="duda")])
    escrito = (raiz / INFORME).read_text(encoding="utf-8")
    (raiz / OBJETIVO).write_text("{", encoding="utf-8")
    git(raiz, "add", "--all")
    git(raiz, "commit", "--quiet", "--message", "marcas rotas")
    codigo, datos = responder(raiz, capsys, "V1-R-01: a")
    assert (codigo, datos["motivo"]) == (1, "formato")
    assert "metricas-hito-1" in datos["errores"][0]
    assert (raiz / INFORME).read_text(encoding="utf-8") == escrito


def test_el_resumen_escrito_por_el_bucle_cumple_el_formato(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_el_informe(raiz, capsys)
    texto = (raiz / INFORME).read_text(encoding="utf-8")
    _, problemas = spec_report.parse(texto, (DOCUMENTO,))
    assert problemas == []
    assert "- **Tiempo de Pedro:**" in texto
