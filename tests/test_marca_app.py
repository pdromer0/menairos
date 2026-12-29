"""Tests de la marca y los comentarios de la App, y del cuerpo del PR (T-05).

Lo que escribe el modelo llega a GitHub con la App de autora: aquí se comprueba que
no puede pasar por otra cosa (una marca, una mención, un texto oculto, una palabra
de cierre) y que cada comentario cabe. Los datos son sintéticos.
"""

import re
from pathlib import Path

import pytest

from menairos import app_comments as ac
from menairos import markdown
from menairos.synchronization import closing_issue

PLANTILLA = Path(__file__).parents[1] / ".github" / "pull_request_template.md"
HUELLA = "0123456789abcdef"
MARCA = ac.Mark("sesion", 1, "T-05", "implementar", 2, 123456, HUELLA)
LINEA = (
    "<!-- menairos:comentario tipo=sesion hito=1 tarea=T-05 papel=implementar "
    "intento=2 ejecucion=123456 huella=0123456789abcdef -->"
)
AHORA = "2026-12-05T10:00:00Z"


# ── La marca ───────────────────────────────────────────────────────────────


def test_la_marca_tiene_la_forma_de_las_de_menairos_y_se_lee_igual() -> None:
    assert MARCA.text == LINEA
    assert ac.read_mark(LINEA) == MARCA
    assert ac.read_mark(LINEA + "\r\nresto\n") == MARCA


@pytest.mark.parametrize(
    "cuerpo",
    [
        None,
        "",
        "hola\n" + LINEA,
        " " + LINEA,
        LINEA.replace("tipo=sesion", "tipo=otro"),
        LINEA.replace("tarea=T-05 papel", "papel"),
        LINEA.replace("hito=1 tarea=T-05", "tarea=T-05 hito=1"),
        LINEA.replace("huella=0123456789abcdef", "huella=0123"),
        LINEA.replace("intento=2", "intento=02"),
        LINEA.replace(" -->", "-->"),
        LINEA + " ",
    ],
)
def test_solo_vale_una_marca_entera_en_la_primera_linea(cuerpo: str | None) -> None:
    assert ac.read_mark(cuerpo) is None


def test_la_marca_no_limita_las_cifras_de_la_ejecucion_ni_del_intento() -> None:
    marca = ac.Mark("fallo", 12, "T-104", "corregir", 1234, 9223372036854775807, HUELLA)
    assert ac.read_mark(marca.text) == marca


def test_la_huella_es_del_contenido_del_fichero() -> None:
    assert ac.output_digest(b"{}") == ac.output_digest(b"{}")
    assert ac.output_digest(b"{}") != ac.output_digest(b"{ }")
    assert re.fullmatch(r"[0-9a-f]{16}", ac.output_digest(b""))


# ── Los textos del modelo, en bloques de código ─────────────────────────────

PELIGROSO = "\n".join(
    [
        LINEA,
        "<!-- texto oculto para la sesión siguiente -->",
        "[//]: # (otro texto oculto)",
        "@pdromer0 y @alguien, mirad otro/repo#1 y #3; fixes #4",
        "```",
        "un bloque sin cerrar",
        "::error::una orden del runner",
    ]
)


def _sesion(**campos: object) -> dict[str, object]:
    return {"resultado": "fallo", "motivo": "se cortó", **campos}


def test_cada_texto_del_modelo_va_entero_en_codigo_y_la_marca_es_la_primera() -> None:
    salida = _sesion(
        motivo=PELIGROSO,
        plan=PELIGROSO,
        revision_plan={"informe": PELIGROSO, "ronda": 1},
    )
    cuerpo = ac.session_comment(MARCA, salida)
    assert cuerpo is not None
    assert cuerpo.startswith(LINEA + "\n")
    assert ac.read_mark(cuerpo) == MARCA
    lineas = markdown.parse(cuerpo).lines
    fuera = [linea.text for linea in lineas if not linea.in_code]
    assert not any("oculto" in t or "@" in t or "fixes" in t for t in fuera)
    assert sum(LINEA in t for t in fuera) == 1  # solo la marca de verdad
    assert [h.text for h in markdown.parse(cuerpo).headings] == [
        "Sesión implementar · intento 2 · resultado fallo",
        "Motivo",
        "Plan",
        "Revisión del plan (ronda 1)",
    ]
    partido = ac.wrap(PELIGROSO)  # la marca copiada pasa de 100 columnas
    assert partido != PELIGROSO
    assert ac.texts(cuerpo) == {
        "motivo": partido,
        "plan": partido,
        "revision_plan": partido,
    }


def test_sin_motivo_ni_plan_no_hay_comentario_de_sesion() -> None:
    assert ac.session_comment(MARCA, {"resultado": "revisado"}) is None


def test_el_escalado_pone_letra_a_cada_opcion_y_todos_sus_textos_en_codigo() -> None:
    marca = ac.Mark("escalado", 1, "T-05", "implementar", 2, 123456, HUELLA)
    escalado = {
        "contexto": PELIGROSO,
        "pregunta": "¿A o B?",
        "opciones": [
            {"texto": "Una", "consecuencia": PELIGROSO},
            {"texto": PELIGROSO, "consecuencia": "otra"},
        ],
        "recomendacion": "La A",
        "bloquea": ["T-07", "T-08"],
    }
    cuerpo = ac.escalation_comment(marca, escalado)
    assert ac.read_mark(cuerpo) == marca
    fuera = [ln.text for ln in markdown.parse(cuerpo).lines if not ln.in_code]
    assert not any("oculto" in t or "@" in t for t in fuera)
    assert "Tareas que bloquea: `T-07`, `T-08`." in fuera
    assert ac.ANSWER_HOW in fuera
    partido = ac.wrap(PELIGROSO, ac.ESCALATION_WIDTH)
    assert ac.texts(cuerpo) == {
        "contexto": partido,
        "pregunta": "¿A o B?",
        "opcion_a": "Una",
        "consecuencia_a": partido,
        "opcion_b": partido,
        "consecuencia_b": "otra",
        "recomendacion": "La A",
    }


def test_el_escalado_va_a_30_columnas_con_la_pregunta_delante() -> None:
    marca = ac.Mark("escalado", 1, "T-05", "implementar", 1, 1, HUELLA)
    escalado = {
        "contexto": "contexto " * 40,
        "pregunta": "¿Se llama SALUDO o SALUDO_BASE la constante del saludo?",
        "opciones": [{"texto": "a", "consecuencia": "b"}] * 2,
        "recomendacion": "r",
        "bloquea": [],
    }
    cuerpo = ac.escalation_comment(marca, escalado)
    dentro = [ln.text for ln in markdown.parse(cuerpo).lines if ln.in_code]
    assert max(len(t) for t in dentro if not t.startswith("```")) <= 30
    encabezados = [ln for ln in cuerpo.split("\n") if ln.startswith("#### ")]
    assert encabezados == [
        "#### Pregunta",
        "#### Opción A",
        "#### Consecuencia de A",
        "#### Opción B",
        "#### Consecuencia de B",
        "#### Recomendación",
        "#### Contexto",
    ]


def test_un_escalado_que_no_bloquea_nada_lo_dice() -> None:
    marca = ac.Mark("escalado", 1, "T-05", "corregir", 1, 1, HUELLA)
    escalado = {
        "contexto": "c",
        "pregunta": "p",
        "opciones": [{"texto": "a", "consecuencia": "b"}] * 2,
        "recomendacion": "r",
        "bloquea": [],
    }
    assert "Tareas que bloquea: ninguna." in ac.escalation_comment(marca, escalado)


# ── Líneas de 100 columnas ─────────────────────────────────────────────────


def test_una_linea_de_10000_caracteres_sin_espacios_se_corta_a_100() -> None:
    partido = ac.wrap("x" * 10_000)
    assert partido.split("\n") == ["x" * 100] * 100


def test_una_linea_de_100_no_se_parte_y_los_saltos_que_hay_se_respetan() -> None:
    texto = "a" * 100 + "\r\n" + "b" * 99 + "\r" + "c\n\n"
    assert ac.wrap(texto) == texto


def test_se_corta_tras_el_ultimo_espacio_sin_quitar_nada() -> None:
    texto = "palabra " * 30
    partido = ac.wrap(texto)
    assert partido.replace("\n", "") == texto
    assert all(len(linea) <= 100 for linea in partido.split("\n"))
    assert all(linea.endswith(" ") for linea in partido.split("\n")[:-1])


def test_en_el_peor_caso_hay_dos_saltos_por_cada_101_caracteres() -> None:
    peor = ("a " + "b" * 99) * 600  # un espacio pronto y luego 99 sin espacios
    partido = ac.wrap(peor)
    saltos = partido.count("\n")
    assert saltos <= 2 * len(peor) // 101 + 1
    assert all(len(linea) <= 100 for linea in partido.split("\n"))


def test_el_comentario_lleva_el_texto_partido_y_texts_lo_da_partido() -> None:
    plan = "y" * 250
    cuerpo = ac.session_comment(MARCA, _sesion(plan=plan))
    assert cuerpo is not None
    assert ac.texts(cuerpo)["plan"] == "y" * 100 + "\n" + "y" * 100 + "\n" + "y" * 50
    assert max(len(linea) for linea in cuerpo.split("\n")[1:]) <= 100


# ── El tamaño ──────────────────────────────────────────────────────────────


def _bytes(texto: str) -> int:
    return len(texto.encode("utf-8"))


@pytest.mark.parametrize("relleno", ["x", "a " + "b" * 99, "a " + "b" * 28])
def test_los_textos_mas_largos_del_esquema_caben_sin_aviso(relleno: str) -> None:
    """El peor relleno a 100 columnas y el del escalado, a 30 (T-14)."""

    def largo(n: int) -> str:
        return (relleno * n)[:n]

    sesion = ac.session_comment(
        MARCA,
        _sesion(
            motivo=largo(2000),
            plan=largo(40_000),
            revision_plan={"informe": largo(20_000), "ronda": 2},
        ),
    )
    assert sesion is not None
    assert ac.NOTICE not in sesion
    assert _bytes(sesion) <= ac.COMMENT_MAX
    marca = ac.Mark("escalado", 999, "T-999", "implementar", 999, 10**18, HUELLA)
    escalado = ac.escalation_comment(
        marca,
        {
            "contexto": largo(16_000),
            "pregunta": largo(2000),
            "opciones": [{"texto": largo(1000), "consecuencia": largo(2000)}] * 6,
            "recomendacion": largo(4000),
            "bloquea": [f"T-{n}" for n in range(100, 200)],
        },
    )
    assert ac.NOTICE not in escalado
    assert _bytes(escalado) <= ac.COMMENT_MAX


def test_las_rachas_de_comillas_se_parten_y_la_valla_no_pasa_de_101() -> None:
    plan = "`" * 39_000
    cuerpo = ac.session_comment(MARCA, _sesion(plan=plan))
    assert cuerpo is not None
    assert "`" * 101 + "text" in cuerpo.split("\n")
    assert "`" * 102 not in cuerpo
    assert ac.texts(cuerpo)["plan"] == ac.wrap(plan)


def test_si_no_cabe_se_sustituye_solo_el_texto_mas_largo() -> None:
    # Más largo que lo que admite el esquema: solo así hace falta el aviso.
    cuerpo = ac.session_comment(
        MARCA,
        _sesion(plan="z" * 70_000, revision_plan={"informe": "corto", "ronda": 1}),
    )
    assert cuerpo is not None
    assert _bytes(cuerpo) <= ac.COMMENT_MAX
    assert ac.texts(cuerpo) == {
        "motivo": "se cortó",
        "plan": ac.NOTICE,
        "revision_plan": "corto",
    }


def test_si_tampoco_cabe_se_sustituyen_los_siguientes() -> None:
    cuerpo = ac.session_comment(
        MARCA,
        _sesion(
            motivo="m" * 40_000,
            plan="p" * 45_000,
            revision_plan={"informe": "r" * 30_000, "ronda": 1},
        ),
    )
    assert cuerpo is not None
    assert _bytes(cuerpo) <= ac.COMMENT_MAX
    assert ac.texts(cuerpo) == {
        "motivo": ac.NOTICE,
        "plan": ac.NOTICE,
        "revision_plan": ac.wrap("r" * 30_000),
    }


# ── Métricas y fallo ───────────────────────────────────────────────────────


def test_las_metricas_sin_dato_y_con_un_nombre_raro() -> None:
    marca = ac.Mark("metricas", 1, "T-05", "implementar", 1, 7, HUELLA)
    assert ac.metrics_comment(marca, None).endswith(
        "Sin dato: la sesión no dejó un `result` con sus métricas.\n"
    )
    metricas = {
        "duracion_ms": 723000,
        "turnos": 41,
        "modelos": [
            {
                "modelo": "claude|`raro`",
                "tokens_entrada": 1,
                "tokens_salida": 2,
                "tokens_cache_lectura": 3,
                "tokens_cache_creacion": 4,
            }
        ],
    }
    cuerpo = ac.metrics_comment(marca, metricas)
    assert ac.read_mark(cuerpo) == marca
    assert "- Duración: 723000 ms\n- Turnos: 41\n" in cuerpo
    assert "| `` claude\\|`raro` `` | 1 | 2 | 3 | 4 |" in cuerpo


def test_el_comentario_de_fallo_es_fijo_con_el_issue_y_la_ejecucion() -> None:
    marca = ac.Mark("fallo", 1, "T-05", "implementar", 2, 123456, HUELLA)
    url = "https://github.com/ejemplo/ejemplo/actions/runs/123456"
    assert ac.failure_comment(marca, 78, url, "rama-ajena") == (
        f"{marca.text}\n"
        "### Intento fallido · `implementar` · intento 2\n\n"
        "El publicador no ha subido código ni ha usado nada de lo que dejó la "
        "sesión de esta ejecución.\n\n"
        "- Issue: #78\n"
        "- Ejecución: [123456](https://github.com/ejemplo/ejemplo/actions/runs/123456)\n"
        "- Motivo: `rama-ajena` (la rama del bundle no es la de la tarea ni la de "
        "cierre)\n"
    )


# ── El cuerpo del PR ───────────────────────────────────────────────────────


def _sin_codigo(cuerpo: str) -> str:
    """El texto que GitHub no muestra como código: fuera de bloques y de spans."""
    fuera = "\n".join(ln.text for ln in markdown.parse(cuerpo).lines if not ln.in_code)
    fuera = re.sub(r"<code>.*?</code>", "", fuera, flags=re.DOTALL)
    partes: list[str] = []
    resto = fuera
    while resto:
        abre = re.search(r"`+", resto)
        if abre is None:
            partes.append(resto)
            break
        cierra = re.compile(rf"(?<!`){abre[0]}(?!`)").search(resto, abre.end())
        if cierra is None:
            partes.append(resto[: abre.end()])
            resto = resto[abre.end() :]
            continue
        partes.append(resto[: abre.start()])
        resto = resto[cierra.end() :]
    return "".join(partes)


def _vivas(cuerpo: str) -> list[str]:
    patron = re.compile(
        r"(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s*:?\s*"
        r"(?:#|GH-|[\w.-]+/[\w.-]+#|https?://github\.com/\S+/issues/)[0-9]+",
        re.IGNORECASE,
    )
    return [m[0] for m in patron.finditer(_sin_codigo(cuerpo))]


def _plantilla(numero: str = "#78") -> str:
    texto = PLANTILLA.read_text(encoding="utf-8")
    return texto.replace("## Closes #N", f"## Closes {numero}")


def test_el_cuerpo_de_la_plantilla_cierra_solo_el_issue_de_las_entradas() -> None:
    cuerpo = ac.pull_body(_plantilla("#12"), 78, AHORA)
    assert "## Closes #78" in cuerpo.split("\n")
    assert "## Closes #12" not in cuerpo
    assert closing_issue(cuerpo) == (78, 1)
    assert _vivas(cuerpo) == ["Closes #78"]


@pytest.mark.parametrize(
    "frase",
    [
        "Fixes #12",
        "fixes: #12",
        "fixes:#12",
        "RESOLVED otro/repo#3",
        "closes GH-4",
        "Close https://github.com/o/r/issues/5",
        "resolves https://www.github.com/o/r/issues/5",
        "fixes #1, #2 and #3",
        "closed\n#9",
        "fix #7",
        "Resolve #8",
        "fixed #10",
        "hotfixes #11",
    ],
)
def test_ninguna_otra_palabra_de_cierre_queda_viva(frase: str) -> None:
    for contexto in (
        frase,
        f"texto {frase}.",
        f"`{frase}",
        f"- {frase}",
        f"`x` {frase} `y",
    ):
        cuerpo = ac.pull_body(_plantilla() + "\n" + contexto + "\n", 78, AHORA)
        assert _vivas(cuerpo) == ["Closes #78"], contexto
        assert closing_issue(cuerpo) == (78, 1)


def test_una_palabra_sin_referencia_o_ya_en_codigo_se_deja() -> None:
    cuerpo = ac.pull_body("Esto fixes el fallo.\n\n```\nfixes #3\n```\n", 78, AHORA)
    assert "Esto fixes el fallo." in cuerpo
    assert _vivas(cuerpo) == ["Closes #78"]


def test_sin_la_linea_de_la_plantilla_el_closes_va_al_principio() -> None:
    cuerpo = ac.pull_body("Un cuerpo libre.\n", 78, AHORA)
    assert cuerpo.startswith("## Closes #78\n\nUn cuerpo libre.\n")
    assert closing_issue(cuerpo) == (78, 1)


def test_un_closes_dentro_de_codigo_no_cuenta_como_la_linea_de_la_plantilla() -> None:
    cuerpo = ac.pull_body("```\n## Closes #12\n```\n", 78, AHORA)
    assert cuerpo.startswith("## Closes #78\n")
    assert closing_issue(cuerpo) == (78, 1)


def test_los_comentarios_html_del_cuerpo_se_ven() -> None:
    cuerpo = ac.pull_body("Hola <!-- oculto --> y <!--\notro -->\n", 78, AHORA)
    assert "<!--" not in cuerpo
    assert "Hola &lt;!-- oculto --> y &lt;!--\notro -->" in cuerpo


def test_la_linea_pr_abierto_va_en_metricas_y_sustituye_la_del_modelo() -> None:
    plantilla = _plantilla().replace("- PR abierto:", "- PR abierto: inventado")
    cuerpo = ac.pull_body(plantilla, 78, AHORA)
    assert f"- PR abierto: {AHORA}" in cuerpo.split("\n")
    assert "inventado" not in cuerpo
    assert ac.opened_value(cuerpo) == AHORA


def test_sin_metricas_se_anade_la_seccion_y_un_valor_en_codigo_no_cuenta() -> None:
    cuerpo = ac.pull_body(
        "Texto.\n\n```\n- PR abierto: 2020-01-01T00:00:00Z\n```\n", 78, AHORA
    )
    assert cuerpo.endswith(f"## Métricas\n\n- PR abierto: {AHORA}\n")
    assert ac.opened_value(cuerpo) == AHORA


def test_metricas_sin_la_linea_la_recibe_tras_la_ultima() -> None:
    cuerpo = ac.pull_body(
        "## Métricas\n\n- Plan aprobado: x\n- N3: 5 min\n\n## Otra\n", 78, AHORA
    )
    assert f"- N3: 5 min\n- PR abierto: {AHORA}\n\n## Otra" in cuerpo


def test_un_valor_de_pr_abierto_que_no_es_una_hora_no_se_lee() -> None:
    assert ac.opened_value("## Métricas\n\n- PR abierto: ayer\n") is None
    assert ac.opened_value(None) is None


def test_un_cuerpo_que_no_cabe_se_sustituye_por_el_aviso() -> None:
    cuerpo = ac.pull_body("<!--" * 15_000, 78, AHORA)
    assert _bytes(cuerpo) <= ac.COMMENT_MAX
    assert cuerpo == (
        f"## Closes #78\n\n{ac.BODY_NOTICE}\n\n## Métricas\n\n- PR abierto: {AHORA}\n"
    )


def test_el_cuerpo_mas_largo_del_esquema_cabe() -> None:
    cuerpo = ac.pull_body(_plantilla() + "x" * (60_000 - len(_plantilla())), 78, AHORA)
    assert ac.BODY_NOTICE not in cuerpo
    assert _bytes(cuerpo) <= ac.COMMENT_MAX


def test_texts_de_un_cuerpo_cortado_da_lo_que_puede_leer() -> None:
    cuerpo = ac.session_comment(MARCA, _sesion(plan="uno"))
    assert cuerpo is not None
    cortado = cuerpo[: cuerpo.rindex("```")]
    assert ac.texts(cortado) == {"motivo": "se cortó"}
    assert ac.texts("") == {}


@pytest.mark.parametrize(
    "final",
    [
        "```\nabierto",
        "~~~~\n```\nabierto",
        "```\ncerrado\n```\n~~~\nabierto",
        "## Métricas\n\n- N3: 1 min\n\n````text\nabierto",
    ],
)
def test_un_bloque_sin_cerrar_al_final_se_cierra_antes_de_la_linea(final: str) -> None:
    cuerpo = ac.pull_body(_plantilla() + "\n" + final, 78, AHORA)
    assert not markdown.parse(cuerpo + "detrás\n").lines[-1].in_code
    assert ac.opened_value(cuerpo) == AHORA
    assert closing_issue(cuerpo) == (78, 1)


@pytest.mark.parametrize(
    "html",
    [
        "<div>Fixes #12</div>",
        "<details>\n<summary>x</summary>\nfixes otro/repo#3\n</details>",
        "<table><tr><td>resolves #4</td></tr></table>",
        "<p>\ncloses https://github.com/o/r/issues/5\n</p>",
    ],
)
def test_una_palabra_de_cierre_en_un_bloque_html_queda_en_code(html: str) -> None:
    cuerpo = ac.pull_body(_plantilla() + "\n" + html + "\n", 78, AHORA)
    sin_code = re.sub(r"<code>.*?</code>", "", cuerpo, flags=re.DOTALL)
    assert not re.search(
        r"(?i)(close|fix|resolve)[sd]?e?[sd]?\s*:?\s*\S*#?[0-9]",
        sin_code.replace("Closes #78", ""),
    )
    assert closing_issue(cuerpo) == (78, 1)


def test_sin_plantilla_y_con_un_bloque_abierto_la_linea_queda_fuera() -> None:
    cuerpo = ac.pull_body("Texto.\n\n```\nabierto", 78, AHORA)
    assert cuerpo.endswith(f"abierto\n```\n\n## Métricas\n\n- PR abierto: {AHORA}\n")
    assert ac.opened_value(cuerpo) == AHORA


# ── El comentario de revisión (2.ª parte) ──────────────────────────────────

SHA = "c" * 40
REVISION = {
    "veredicto": "cambios",
    "informe": "Falta un test.\n\n@alguien <!-- oculto --> Closes #9",
    "decisiones": ["T-05-D3", "T-05-D19"],
    "sha": SHA,
}
MARCA_REVISION = ac.Mark("revision", 1, "T-05", "revisar", 1, 123456, HUELLA)


def test_la_marca_de_revision_se_lee() -> None:
    assert ac.read_mark(MARCA_REVISION.text) == MARCA_REVISION


def test_la_revision_lleva_veredicto_cabeza_decisiones_y_el_informe_en_codigo() -> None:
    cuerpo = ac.review_comment(MARCA_REVISION, REVISION, closing=False)
    lineas = cuerpo.split("\n")
    assert lineas[0] == MARCA_REVISION.text
    assert lineas[1] == "### Revisión · intento 1 · veredicto `cambios`"
    assert f"Cabeza revisada: `{SHA}`." in lineas
    assert "Decisiones marcadas: `T-05-D3`, `T-05-D19`." in lineas
    assert ac.CLOSING_REVIEW not in cuerpo
    assert ac.texts(cuerpo) == {"informe": REVISION["informe"]}
    fuera = markdown.parse(cuerpo)
    vivas = [linea.text for linea in fuera.lines if not linea.in_code]
    assert not any("oculto" in linea or "Closes" in linea for linea in vivas)


@pytest.mark.parametrize(
    ("veredicto", "cierre", "aviso"),
    [("cambios", True, True), ("aprobado", True, False), ("cambios", False, False)],
)
def test_la_linea_del_cierre_solo_con_cambios_en_el_pr_de_cierre(
    veredicto: str, cierre: bool, aviso: bool
) -> None:
    cuerpo = ac.review_comment(
        MARCA_REVISION, REVISION | {"veredicto": veredicto}, closing=cierre
    )
    assert (ac.CLOSING_REVIEW in cuerpo.split("\n")) == aviso


def test_sin_decisiones_marcadas_lo_dice() -> None:
    cuerpo = ac.review_comment(MARCA_REVISION, REVISION | {"decisiones": []}, False)
    assert "Decisiones marcadas: ninguna." in cuerpo.split("\n")


def test_la_revision_mas_larga_del_esquema_cabe_sin_aviso() -> None:
    """63 626 bytes en el plan: 100 ids de 16 y el peor patrón de partición."""
    patron = "a " + "x" * 98 + " "
    marca = ac.Mark("revision", 12, "cierre", "revisar", 99, 99999999999, HUELLA)
    revision = {
        "veredicto": "cambios",
        "informe": (patron * 700)[:60_000],
        "decisiones": [f"T-05-D{1_000_000_000 + n}" for n in range(100)],
        "sha": SHA,
    }
    cuerpo = ac.review_comment(marca, revision, closing=True)
    assert ac.wrap(revision["informe"]).count("\n") == 1188
    assert ac.NOTICE not in cuerpo
    assert 63_000 < _bytes(cuerpo) <= ac.COMMENT_MAX


def test_el_comentario_de_fallo_dice_si_la_rama_llego_a_subir() -> None:
    marca = ac.Mark("fallo", 1, "T-05", "implementar", 1, 123456, HUELLA)
    url = "https://github.com/ejemplo/ejemplo/actions/runs/123456"
    subida = ac.failure_comment(marca, 78, url, "pr-ajeno", pushed=True)
    sin_subir = ac.failure_comment(marca, 78, url, "pr-ajeno")
    assert "subió la rama de la sesión, pero no ha abierto" in subida
    assert "no ha subido código" not in subida
    assert "no ha subido código" in sin_subir


# ── La rama de un escalado (#212) ──────────────────────────────────────────

GUARDADA = "0123456789abcdef0123456789abcdef01234567"
ESCALADO = {
    "contexto": "c",
    "pregunta": "p",
    "opciones": [{"texto": "a", "consecuencia": "b"}] * 2,
    "recomendacion": "r",
    "bloquea": [],
}
V320 = (
    "<!-- menairos:comentario tipo=escalado hito=1 tarea=T-07 papel=implementar "
    "intento=2 ejecucion=41 huella=0123456789abcdef -->\n### Escalado · `implementar` "
    "· intento 2\n\nResponde **en este issue** con un comentario (la letra de la "
    "opción o un matiz) y **después** quita `necesita-pedro`. Vale tu último "
    "comentario antes de quitarla; si lo editas después, o la quitas sin responder, "
    "vuelvo a preguntar.\n\nTareas que bloquea: `T-08`.\n\n#### Pregunta\n\n```text\n"
    "¿Uso la tabla nueva o la \nvieja?\n```\n\n#### Opción A\n\n```text\nLa nueva\n"
    "```\n\n#### Consecuencia de A\n\n```text\nMigración\n```\n\n#### Opción B\n\n"
    "```text\nLa vieja\n```\n\n#### Consecuencia de B\n\n```text\nNada\n```\n\n"
    "#### Recomendación\n\n```text\nA\n```\n\n#### Contexto\n\n```text\nRama guardada: "
    "`feat/t-07-x` \nen \n`aaaaaaaaaaaaaaaaaaaaaaaaaaaaa\naaaaaaaaaaa`.\n```\n"
)
"""Un escalado tal como lo escribía la v3.2.0, congelado: sin línea de rama."""


def _escalado(rama: str | None) -> str:
    marca = ac.Mark("escalado", 1, "T-05", "implementar", 1, 1, HUELLA)
    return ac.escalation_comment(marca, ESCALADO, rama)


def test_la_linea_de_la_rama_va_en_la_cabecera_antes_de_la_pregunta() -> None:
    linea = ac.saved_line("feat/t-05-publicador", GUARDADA)
    assert len(linea.encode()) == 84
    lineas = _escalado(linea).split("\n")
    assert lineas[5:10] == [
        "Tareas que bloquea: ninguna.",
        "",
        linea,
        "",
        "#### Pregunta",
    ]
    assert ac.read_saved(_escalado(linea)) == ac.Saved("feat/t-05-publicador", GUARDADA)


def test_sin_linea_el_escalado_es_el_de_antes() -> None:
    cuerpo = _escalado(None)
    assert cuerpo.split("\n").index("#### Pregunta") == 7
    assert ac.read_saved(cuerpo) is None


@pytest.mark.parametrize("linea", [ac.NOTHING_SAVED, ac.unsaved_line("push-rechazado")])
def test_las_lineas_de_lo_que_no_se_guardo_no_son_una_rama(linea: str) -> None:
    assert ac.read_saved(_escalado(linea)) is None


def test_la_rama_sin_guardar_dice_su_motivo_con_su_texto_fijo() -> None:
    assert ac.unsaved_line("git-fallido") == (
        "Rama sin guardar: git falló al leer o subir la rama (`git-fallido`)."
    )
    assert ac.NOTHING_SAVED == "No había commits que guardar."


def test_un_sha_corto_o_una_rama_rara_no_se_escriben() -> None:
    with pytest.raises(ValueError):
        ac.saved_line("feat/x", GUARDADA[:7])
    with pytest.raises(ValueError):
        ac.saved_line("feat/x`", GUARDADA)


def test_una_linea_igual_en_el_texto_del_modelo_no_se_lee() -> None:
    falsa = f"Rama guardada: `feat/x` en `{GUARDADA}`."
    cuerpo = _escalado(None).replace("```text\nc\n```", f"```text\n{falsa}\n```")
    assert falsa in cuerpo.split("\n")
    assert ac.read_saved(cuerpo) is None
    assert ac.read_saved(falsa) is None, "sin «#### Pregunta» no hay cabecera"


def test_un_escalado_de_la_v320_se_sigue_leyendo() -> None:
    marca = ac.read_mark(V320)
    assert marca is not None and marca.kind == "escalado"
    assert ac.read_saved(V320) is None
    textos = ac.texts(V320)
    assert textos["pregunta"] == "¿Uso la tabla nueva o la \nvieja?"
    assert textos["opcion_b"] == "La vieja"
    assert textos["recomendacion"] == "A"
