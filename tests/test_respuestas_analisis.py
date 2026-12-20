"""Tests de las respuestas de Pedro al informe (T-08): el mensaje y la tabla de estados.

«Informe y respuestas» (hito-2.md): admite `V4-R-13: b`, texto libre y
`revoco V4-R-12: …`, varias por mensaje; lo que no se entiende o cita un id que no
existe se dice y no cambia nada, y las demás se aplican. Revocar sigue la tabla de
`diseno.md`. Datos sintéticos.
"""

from ayuda_informe2 import hallazgo, informe2

from menairos import spec_answers, spec_report, spec_review

PERMITIDOS = (*spec_review.documents(1), spec_review.report_file(1))


def _informe(*hallazgos: str) -> spec_report.Report:
    leido, problemas = spec_report.parse(informe2(*hallazgos), PERMITIDOS)
    assert problemas == []
    return leido


def _aplicar(
    informe: spec_report.Report, mensaje: str
) -> tuple[spec_report.Report, spec_answers.Outcome]:
    respuestas, rechazadas = spec_answers.parse_message(mensaje)
    resultado = spec_answers.apply(informe, respuestas)
    # Lo que no se entiende no llega a `apply`: se suma, como hace la CLI.
    resultado = spec_answers.Outcome(
        resultado.report,
        resultado.applied,
        (*rechazadas, *resultado.refused),
        resultado.unparked,
        resultado.reopened,
        resultado.noticed,
        resultado.waiting,
    )
    # Lo que sale tiene que poder escribirse y volver a leerse sin problemas.
    escrito = spec_report.render(resultado.report)
    _, problemas = spec_report.parse(escrito, PERMITIDOS)
    assert problemas == []
    return resultado.report, resultado


def _estados(informe: spec_report.Report) -> dict[str, str]:
    return {f.id: f.state for f in informe.findings}


# ── Leer el mensaje ─────────────────────────────────────────────────────────


def test_las_tres_formas_y_varias_por_mensaje() -> None:
    respuestas, rechazadas = spec_answers.parse_message(
        "V4-R-13: b\nV4-R-14: otra cosa: dejarlo como está\nrevoco V4-R-12: mejor no\n"
    )
    assert rechazadas == ()
    assert [(r.id, r.kind, r.letter, r.text) for r in respuestas] == [
        ("V4-R-13", "opcion", "b", ""),
        ("V4-R-14", "texto", "", "dejarlo como está"),
        ("V4-R-12", "revoca", "", "mejor no"),
    ]


def test_se_admiten_viñetas_mayusculas_y_ids_sin_ceros() -> None:
    respuestas, rechazadas = spec_answers.parse_message(
        "- v4-r-3: B)\n* Revoco V4-R-4 : otra decisión\n  V4-R-5: OTRA COSA: sí"
    )
    assert rechazadas == ()
    assert [(r.id, r.kind, r.letter) for r in respuestas] == [
        ("V4-R-03", "opcion", "b"),
        ("V4-R-04", "revoca", ""),
        ("V4-R-05", "texto", ""),
    ]


def test_un_texto_libre_sigue_en_las_lineas_que_no_empiezan_otra_respuesta() -> None:
    respuestas, rechazadas = spec_answers.parse_message(
        "V1-R-01: otra cosa: primera línea\n"
        "\n"
        "   y la segunda\n"
        "revoco V1-R-02: una decisión\ncon su continuación\n"
        "V1-R-03: a"
    )
    assert rechazadas == ()
    assert [r.text for r in respuestas] == [
        "primera línea y la segunda",
        "una decisión con su continuación",
        "",
    ]


def test_lo_que_no_se_entiende_se_dice_con_su_linea_y_no_impide_las_demas() -> None:
    respuestas, rechazadas = spec_answers.parse_message(
        "Mis respuestas:\n"
        "V1-R-01: a\n"
        "V1-R-02: b porque me gusta\n"
        "V1-R-03: otra cosa:\n"
        "revoco V1-R-04:\n"
        "V1-R-05: b\n"
        "y una línea suelta tras una letra"
    )
    assert [(r.id, r.kind) for r in respuestas] == [
        ("V1-R-01", "opcion"),
        ("V1-R-05", "opcion"),
    ]
    assert [r.line for r in rechazadas] == [1, 3, 4, 5, 7]
    textos = [str(r) for r in rechazadas]
    assert "línea 3" in textos[1]
    assert "no se entiende" in textos[1]
    assert "«revoco» necesita lo que decide Pedro" in textos[3]


def test_un_id_repetido_no_se_aplica_ninguna_de_las_veces() -> None:
    respuestas, rechazadas = spec_answers.parse_message(
        "V1-R-01: a\nV1-R-01: b\nV1-R-02: a"
    )
    assert [r.id for r in respuestas] == ["V1-R-02"]
    assert [r.line for r in rechazadas] == [1, 2]
    assert all("aparece 2 veces" in str(r) for r in rechazadas)


def test_un_mensaje_vacio_no_trae_respuestas() -> None:
    assert spec_answers.parse_message("") == ((), ())
    assert spec_answers.parse_message("\n \n") == ((), ())


# ── Contestar ───────────────────────────────────────────────────────────────


def test_una_letra_cierra_la_pregunta_con_la_opcion_que_eligio_pedro() -> None:
    informe = _informe(hallazgo(1, 1, "de-pedro", clase="opciones"))
    despues, resultado = _aplicar(informe, "V1-R-01: b")
    cerrado = despues.findings[0]
    assert (cerrado.state, cerrado.decided_by, cerrado.seen) == (
        "resuelto",
        "pedro",
        None,
    )
    assert "opción b) Cambiarlo." in cerrado.change
    assert cerrado.options == informe.findings[0].options
    assert [(a.id, a.before) for a in resultado.applied] == [("V1-R-01", "de-pedro")]
    assert resultado.refused == ()


def test_un_texto_libre_cierra_un_b3_sin_resolver() -> None:
    informe = _informe(hallazgo(1, 1, "sin-resolver", caso="B3", clase="refuerza"))
    despues, _ = _aplicar(informe, "V1-R-01: otra cosa: se borra a los 30 días")
    cerrado = despues.findings[0]
    assert (cerrado.state, cerrado.decided_by) == ("resuelto", "pedro")
    assert "se borra a los 30 días" in cerrado.change


def test_una_letra_que_no_es_una_opcion_se_rechaza_y_no_cambia_nada() -> None:
    informe = _informe(hallazgo(1, 1, "de-pedro", clase="duda"))
    despues, resultado = _aplicar(informe, "V1-R-01: c")
    assert despues == informe
    assert resultado.applied == ()
    assert "«c» no es una de sus opciones (a, b)" in str(resultado.refused[0])


def test_una_letra_en_algo_sin_opciones_dice_que_use_texto_libre() -> None:
    informe = _informe(hallazgo(1, 1, "sin-resolver", caso="B2"))
    despues, resultado = _aplicar(informe, "V1-R-01: a")
    assert despues == informe
    assert "no tiene opciones: usa «otra cosa: …»" in str(resultado.refused[0])


def test_un_id_que_no_existe_se_dice_y_las_demas_se_aplican() -> None:
    informe = _informe(
        hallazgo(1, 1, "de-pedro", clase="duda"),
        hallazgo(1, 2, "de-pedro", clase="riesgo"),
    )
    despues, resultado = _aplicar(
        informe, "sin sentido\nV1-R-01: a\nV1-R-99: a\nV1-R-02: otra cosa: así"
    )
    assert _estados(despues) == {"V1-R-01": "resuelto", "V1-R-02": "resuelto"}
    assert [a.id for a in resultado.applied] == ["V1-R-01", "V1-R-02"]
    assert [str(r) for r in resultado.refused] == [
        "línea 1: «sin sentido»: no es una respuesta; las respuestas son "
        + spec_answers.FORMS,
        "línea 3: «V1-R-99»: no existe en el informe",
    ]


def test_lo_que_no_contesta_sigue_siendo_suyo() -> None:
    informe = _informe(
        hallazgo(1, 1, "de-pedro", clase="duda"),
        hallazgo(1, 2, "de-pedro", clase="riesgo"),
    )
    despues, _ = _aplicar(informe, "V1-R-01: a")
    assert _estados(despues) == {"V1-R-01": "resuelto", "V1-R-02": "de-pedro"}
    assert [f.id for f in spec_report.blocking(despues)] == ["V1-R-02"]


def test_lo_que_no_admite_respuesta_dice_por_que() -> None:
    informe = _informe(
        hallazgo(1, 1, "de-pedro", clase="duda"),
        hallazgo(1, 2, "aparcado", depende=("V1-R-01",)),
        hallazgo(1, 3, "abierto"),
        hallazgo(1, 4, "resuelto"),
        hallazgo(1, 5, "descartado"),
    )
    despues, resultado = _aplicar(
        informe, "V1-R-02: a\nV1-R-03: a\nV1-R-04: a\nV1-R-05: otra cosa: x"
    )
    assert despues == informe
    por_id = {r.shown: r.why for r in resultado.refused}
    assert (
        "no tiene respuesta propia, la da la pregunta de la que depende (V1-R-01)"
        in por_id["V1-R-02"]
    )
    assert "aún no hay nada que responder" in por_id["V1-R-03"]
    assert "«revoco V1-R-04: lo que decides»" in por_id["V1-R-04"]
    assert "«revoco V1-R-05: lo que decides»" in por_id["V1-R-05"]


def test_contestar_desbloquea_lo_aparcado_si_no_depende_de_otra_pregunta() -> None:
    informe = _informe(
        hallazgo(1, 1, "de-pedro", clase="duda"),
        hallazgo(1, 2, "de-pedro", clase="riesgo"),
        hallazgo(1, 3, "aparcado", depende=("V1-R-01",)),
        hallazgo(1, 4, "aparcado", depende=("V1-R-01", "V1-R-02")),
    )
    despues, resultado = _aplicar(informe, "V1-R-01: a")
    assert _estados(despues) == {
        "V1-R-01": "resuelto",
        "V1-R-02": "de-pedro",
        "V1-R-03": "abierto",
        "V1-R-04": "aparcado",
    }
    assert resultado.unparked == ("V1-R-03",)


# ── Revocar ─────────────────────────────────────────────────────────────────


def test_revocar_cierra_con_la_decision_de_pedro_y_reabre_lo_que_dependia() -> None:
    informe = _informe(
        hallazgo(1, 1, "resuelto"),
        hallazgo(1, 2, "resuelto", depende=("V1-R-01",)),
        hallazgo(1, 3, "descartado", depende=("V1-R-01",)),
        hallazgo(1, 4, "sin-resolver", caso="B2", depende=("V1-R-01",)),
        hallazgo(1, 5, "de-pedro", clase="duda", depende=("V1-R-01",)),
        hallazgo(1, 6, "abierto", depende=("V1-R-01",)),
        hallazgo(1, 7, "resuelto"),
    )
    despues, resultado = _aplicar(informe, "revoco V1-R-01: mejor así")
    primero = despues.find("V1-R-01")
    assert primero is not None
    assert (primero.state, primero.decided_by, primero.seen) == (
        "resuelto",
        "pedro",
        None,
    )
    assert primero.change == "Decisión de Pedro (revoca): mejor así"
    assert _estados(despues) == {
        "V1-R-01": "resuelto",
        "V1-R-02": "abierto",
        "V1-R-03": "abierto",
        "V1-R-04": "abierto",
        "V1-R-05": "de-pedro",
        "V1-R-06": "abierto",
        "V1-R-07": "resuelto",
    }
    assert resultado.reopened == ("V1-R-02", "V1-R-03", "V1-R-04")
    reabierto = despues.find("V1-R-02")
    assert reabierto is not None
    assert (reabierto.decided_by, reabierto.seen, reabierto.reason) == (
        "sin-decidir",
        None,
        "",
    )
    assert resultado.revokes


def test_lo_que_ya_decidio_pedro_no_se_reabre_y_se_le_avisa() -> None:
    informe = _informe(
        hallazgo(1, 1, "resuelto"),
        hallazgo(1, 2, "resuelto", decidido="pedro", depende=("V1-R-01",)),
    )
    despues, resultado = _aplicar(informe, "revoco V1-R-01: otra decisión")
    assert _estados(despues) == {"V1-R-01": "resuelto", "V1-R-02": "resuelto"}
    assert despues.notices == ("V1-R-02 dependía de V1-R-01, revocado",)
    assert resultado.noticed == ("V1-R-02 dependía de V1-R-01, revocado",)
    assert resultado.reopened == ()
    # El aviso sale en De Pedro y el informe sigue siendo válido.
    assert "- V1-R-02 dependía de V1-R-01, revocado" in spec_report.render(despues)


def test_un_b3_sin_resolver_que_dependia_sigue_esperando_a_pedro() -> None:
    informe = _informe(
        hallazgo(1, 1, "resuelto"),
        hallazgo(1, 2, "sin-resolver", caso="B3", depende=("V1-R-01",)),
    )
    despues, resultado = _aplicar(informe, "revoco V1-R-01: otra decisión")
    segundo = despues.find("V1-R-02")
    assert segundo is not None
    assert segundo.state == "sin-resolver"
    assert resultado.waiting == ("V1-R-02",)
    assert resultado.reopened == ()
    assert [f.id for f in spec_report.blocking(despues)] == ["V1-R-02"]


def test_se_puede_revocar_lo_que_decidio_pedro() -> None:
    informe = _informe(hallazgo(1, 1, "resuelto", decidido="pedro"))
    despues, resultado = _aplicar(informe, "revoco V1-R-01: lo cambio")
    assert resultado.applied[0].before == "resuelto"
    assert despues.findings[0].decided_by == "pedro"


def test_no_se_revoca_lo_que_aun_espera_respuesta() -> None:
    informe = _informe(
        hallazgo(1, 1, "de-pedro", clase="duda"),
        hallazgo(1, 2, "sin-resolver", caso="B2"),
        hallazgo(1, 3, "abierto"),
    )
    despues, resultado = _aplicar(
        informe, "revoco V1-R-01: x\nrevoco V1-R-02: x\nrevoco V1-R-03: x"
    )
    assert despues == informe
    assert resultado.applied == ()
    assert all(
        "solo se revoca lo «resuelto» o «descartado»" in r.why
        for r in resultado.refused
    )
    assert "respóndela sin «revoco»" in resultado.refused[0].why


def test_un_aviso_ya_escrito_no_se_repite() -> None:
    informe = _informe(
        hallazgo(1, 1, "resuelto"),
        hallazgo(1, 2, "resuelto", decidido="pedro", depende=("V1-R-01",)),
    )
    primero, _ = _aplicar(informe, "revoco V1-R-01: una vez")
    segundo, _ = _aplicar(primero, "revoco V1-R-01: otra vez")
    assert segundo.notices == ("V1-R-02 dependía de V1-R-01, revocado",)
