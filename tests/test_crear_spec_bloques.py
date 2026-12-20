"""Tests del texto de /crear-spec en bloques (T-09).

Comprueban su contrato: que `SKILL.md` remita a `bloques.md` y lleve las dos
prohibiciones, quién redacta cada bloque, qué llega a Pedro y cómo, la tabla de
estados de una fase del bloque, el cierre una a una con su commit y cómo se
reanuda a mitad de un bloque. No comprueban que el modelo lo siga: eso es la
prueba real (anexo de T-09).
"""

import re
import shlex
from pathlib import Path

import pytest

from menairos.cli import build_parser
from menairos.spec_report import PEDRO_CLASSES, SOLVER_CLASSES

RAIZ = Path(__file__).resolve().parents[1]
CARPETA = RAIZ / "plugin" / "skills" / "crear-spec"
SKILL = CARPETA / "SKILL.md"
BLOQUES = CARPETA / "bloques.md"
SIGUIENTE = CARPETA / "siguiente.md"

PUNTERO = "`${CLAUDE_PLUGIN_ROOT}/skills/crear-spec/bloques.md`"


def _una_linea(texto: str) -> str:
    return re.sub(r"\s+", " ", texto)


def _skill() -> str:
    return _una_linea(SKILL.read_text(encoding="utf-8"))


def _bloques() -> str:
    return BLOQUES.read_text(encoding="utf-8")


def _cruda(nombre: str) -> str:
    resto = _bloques().split(f"## {nombre}\n", 1)[1]
    return re.split(r"^## ", resto, flags=re.MULTILINE)[0]


def _seccion(nombre: str) -> str:
    return _una_linea(_cruda(nombre))


def _bloques_por_nombre() -> dict[str, list[str]]:
    """La tabla de «Los bloques»: nombre del bloque → su fila."""
    return {f[0]: f for f in _tabla(_cruda("Los bloques"))[1:]}


def _tabla(seccion: str) -> list[list[str]]:
    """Las filas de la primera tabla de un texto, con sus celdas sin espacios."""
    filas = [
        [c.strip() for c in linea.strip().strip("|").split("|")]
        for linea in seccion.splitlines()
        if linea.strip().startswith("|")
    ]
    return [f for f in filas if not set("".join(f)) <= set("-: ")]


def _tabla_de_estados() -> list[list[str]]:
    resto = _bloques().split("| Estado de una fase del bloque", 1)[1]
    cuerpo = "| Estado de una fase del bloque" + resto.split("\n\n", 1)[0]
    return _tabla(cuerpo)


# ── Cómo se llega a bloques.md ──────────────────────────────────────────────


def test_la_skill_manda_leer_bloques_antes_de_preguntar() -> None:
    siempre = _skill().split("## Siempre", 1)[1].split("## Empezar o reanudar", 1)[0]
    assert "**En bloques.**" in siempre
    assert f"Antes de preguntar, lee {PUNTERO}" in siempre
    assert BLOQUES.is_file()


def test_siguiente_remite_a_bloques_y_pone_los_corregir_en_la_lista() -> None:
    texto = _una_linea(SIGUIENTE.read_text(encoding="utf-8"))
    assert "«Siempre» (con `bloques.md`)" in texto
    assert "va en la lista del bloque (`bloques.md`)" in texto
    assert "**tarea de este hito** o **se queda en Backlog**" in texto


def test_la_regla_de_tres_preguntas_deja_a_salvo_la_lista_del_bloque() -> None:
    siempre = _skill().split("## Siempre", 1)[1].split("## Empezar o reanudar", 1)[0]
    assert "como mucho tres preguntas por turno, salvo la lista de un bloque" in siempre


# ── Las fases 1 a 3: en bloque, y las preguntas al final de la 3 ────────────


def test_las_fases_1_a_3_se_proponen_en_bloque_y_pedro_corrige() -> None:
    filas = _bloques_por_nombre()
    assert filas["Producto"][1] == "1 a 3"
    assert "Tú propones las respuestas de las tres juntas" in filas["Producto"][2]
    assert "Pedro corrige" in filas["Producto"][2]


def test_las_preguntas_de_producto_van_al_final_de_la_fase_3_antes_de_la_4() -> None:
    filas = _bloques_por_nombre()
    llega = filas["Producto"][3]
    assert "una sola lista" in llega
    assert "al final de la fase 3 y antes de la 4" in llega


def test_producto_es_de_pedro_lo_que_solo_el_sabe_y_no_se_inventa() -> None:
    texto = _seccion("Qué es de Pedro")
    assert "para qué y para quién, qué entra y qué no, los límites, el éxito" in texto
    assert "No lo inventes" in texto


# ── Las fases 4 a 8: las redacta el agente y lo de Pedro es una lista ───────


def test_las_fases_4_a_8_las_redacta_el_agente_en_dos_tandas() -> None:
    filas = _bloques_por_nombre()
    assert (filas["Técnico A"][1], filas["Técnico B"][1]) == ("4 a 6", "7 y 8")
    for nombre in ("Técnico A", "Técnico B"):
        assert filas[nombre][2] == "Lo redactas tú"
        assert filas[nombre][3] == "En una sola lista"


def test_las_clases_de_pedro_son_las_de_la_cli_y_las_del_solucionador_no_van() -> None:
    texto = _seccion("Qué es de Pedro")
    for clase in PEDRO_CLASSES:
        assert f"`{clase}`" in texto, clase
    for clase in SOLVER_CLASSES:
        assert f"`{clase}`" not in texto, clase
    assert "Lo demás lo decides tú y queda escrito" in texto
    assert "Ante la duda, es suyo" in texto


def test_cada_pregunta_lleva_opciones_consecuencias_y_recomendacion() -> None:
    lista = _seccion("La lista")
    assert "Una sola por bloque" in lista and "en un único mensaje" in lista
    assert "de 2 a 4 opciones con letra y **la consecuencia de cada una**" in lista
    assert "tu **recomendación** primera y «otra»" in lista
    assert "`P1: a`" in lista and "`P2: otra: …`" in lista


def test_sin_nada_pendiente_no_hay_lista() -> None:
    assert "Si no hay nada pendiente, no hay lista" in _seccion("La lista")


# ── Lo que prohíbe ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "frase",
    [
        "**Lo que Pedro no contesta no se da por decidido",
        "ninguna fase se cierra con algo suyo pendiente",
    ],
)
def test_la_skill_prohibe_dar_por_decidido_y_cerrar_con_algo_pendiente(
    frase: str,
) -> None:
    """Van en `SKILL.md`, no solo en `bloques.md`: al compactar queda el inicio."""
    assert frase in _skill()


def test_bloques_prohibe_lo_mismo_con_sus_casos() -> None:
    lista = _seccion("La lista")
    assert "**Nada que sea de Pedro se da por decidido porque no conteste.**" in lista
    assert "Ni el silencio, ni un «sigue» sin más, ni tu recomendación" in lista
    assert "sin respuesta, la pregunta sigue abierta" in lista
    assert "**Ninguna fase se cierra con algo suyo pendiente**" in lista
    assert "ni de la propia fase ni de otra del bloque" in lista


def test_una_respuesta_que_no_se_entiende_no_se_aplica_a_medias() -> None:
    lista = _seccion("La lista")
    assert "no se aplica: di cuál y aplica las demás" in lista


# ── El ciclo: borrador, respuestas, cierre una a una con su commit ──────────


def test_el_ciclo_es_borrador_presentar_lista_y_cerrar_en_ese_orden() -> None:
    ciclo = _seccion("El ciclo de un bloque")
    posiciones = [
        ciclo.index(x)
        for x in ("1. **Borrador.**", "2. **Presenta**", "3. **Lista para cerrar**")
    ]
    posiciones.append(ciclo.index("4. **Cierra una a una, en orden,**"))
    assert posiciones == sorted(posiciones)
    assert "sin cerrar ninguna ni hacer commit" in ciclo
    assert "`menairos spec fase cerrar N --resumen …`" in ciclo
    assert "y su commit" in ciclo


def test_la_orden_de_cierre_y_el_commit_son_los_de_cada_fase_de_la_skill() -> None:
    skill = _skill()
    assert 'git commit -m "docs: fase N · NOMBRE"' in skill
    assert "`menairos spec fase cerrar N --resumen" in skill
    orden = "menairos spec fase cerrar 1 --resumen x"
    build_parser().parse_args(shlex.split(orden)[1:])  # una falsa sale con 2


def test_las_ordenes_de_menairos_que_cita_existen() -> None:
    ordenes = re.findall(r"`(menairos [^`]+)`", _bloques())
    assert {
        "menairos spec estado --json",
        "menairos spec fase cerrar N --resumen …",
        "menairos spec tiempo presentar BLOQUE",
        "menairos spec tiempo responder BLOQUE",
    } <= set(ordenes)
    for orden in ordenes:
        sustituidas = {"N": "1", "…": "x", "BLOQUE": "producto"}
        palabras = [sustituidas.get(p, p) for p in shlex.split(orden)[1:]]
        build_parser().parse_args(palabras)  # una falsa sale con 2


def test_si_el_cierre_sale_con_1_se_corrige_o_vuelve_a_borrador() -> None:
    ciclo = _seccion("El ciclo de un bloque")
    assert "Si sale con 1, corrígelo y repite" in ciclo
    assert "si el arreglo es decisión suya, vuelve a `borrador`" in ciclo
    assert "`Estado:` sigue en `lista` mientras queden fases por cerrar" in ciclo


def test_no_se_cierra_sin_el_ok_de_pedro_a_los_borradores() -> None:
    """Contestar la lista no es aprobar lo que redactó el agente."""
    ciclo = _seccion("El ciclo de un bloque")
    assert "los borradores en pocas líneas por fase, con su OK o sus cambios" in ciclo
    assert "todo respondido y los borradores con su OK" in ciclo
    assert "los borradores se le enseñan igual y se cierran con su OK" in ciclo


def test_el_fichero_del_bloque_tiene_valores_cerrados_y_no_inventa_texto() -> None:
    ciclo = _seccion("El ciclo de un bloque")
    assert "`Bloque:` (`producto`, `técnico A`, `técnico B` o `reabiertas`)" in ciclo
    assert "`Estado:` (`borrador` o `lista`)" in ciclo
    assert "nunca texto inventado" in ciclo
    nombres = {n.lower() for n in _bloques_por_nombre()}
    assert {"producto", "técnico a", "técnico b"} <= nombres


def test_el_fichero_del_bloque_se_borra_al_cerrar_la_ultima_fase() -> None:
    ciclo = _seccion("El ciclo de un bloque")
    assert (
        "Al cerrar la última del bloque, borra el fichero antes de su commit" in ciclo
    )


def test_el_fichero_del_bloque_no_lo_escribe_la_cli_y_lo_puede_escribir_la_skill() -> (
    None
):
    ciclo = _seccion("El ciclo de un bloque")
    assert "`.menairos/pendiente-bloque.md`" in ciclo
    assert "la CLI no lo lee" in ciclo
    assert "`.menairos/estado-spec.toml`" not in _bloques()


# ── La tabla de estados de «Propuestas en bloque» ───────────────────────────


def test_la_tabla_de_estados_es_la_de_propuestas_en_bloque() -> None:
    tabla = _tabla_de_estados()
    assert tabla[0] == [
        "Estado de una fase del bloque",
        "Pedro responde a una parte",
        "Pedro responde a todo el bloque",
        "Se cierra",
        "Se reanuda la sesión",
    ]
    assert [f[0] for f in tabla[1:]] == [
        "Borrador, con algo del bloque pendiente de Pedro",
        "Lista para cerrar",
        "Cerrada",
    ]


def test_la_tabla_no_tiene_celdas_vacias() -> None:
    for fila in _tabla_de_estados():
        assert len(fila) == 5
        assert all(c and c != "-" for c in fila), fila


@pytest.mark.parametrize(
    ("fila", "columna", "texto"),
    [
        (1, 1, "Igual, con esas respuestas aplicadas"),
        (1, 2, "Lista para cerrar"),
        (1, 3, "No se puede: falta Pedro"),
        (1, 4, "Igual: se le pregunta solo lo que falta"),
        (2, 1, "No ocurre"),
        (2, 2, "No ocurre"),
        (2, 3, "Cerrada, con su commit"),
        (2, 4, "Igual: se cierra en su orden"),
        (3, 1, "No ocurre"),
        (3, 2, "No ocurre"),
        (3, 3, "No ocurre"),
        (3, 4, "Igual: ni se pregunta ni se cierra otra vez"),
    ],
)
def test_cada_celda_de_la_tabla_de_estados(fila: int, columna: int, texto: str) -> None:
    assert _tabla_de_estados()[fila][columna] == texto


def test_un_bloque_sin_nada_pendiente_pasa_directo_a_lista_para_cerrar() -> None:
    ciclo = _seccion("El ciclo de un bloque")
    assert "o nada pendiente desde el principio" in ciclo
    assert "`Estado:` (`borrador` o `lista`)" in ciclo


# ── Reanudar a mitad de un bloque ───────────────────────────────────────────


def test_se_reanuda_con_el_estado_de_la_cli_y_el_fichero_del_bloque() -> None:
    ciclo = _seccion("El ciclo de un bloque")
    assert "«Cerrada» según `menairos spec estado --json`" in ciclo
    assert "`borrador` o `lista` según `Estado:`" in ciclo
    assert "no repitas lo respondido ni preguntes por lo cerrado" in ciclo


def test_sin_fichero_y_con_fases_sin_cerrar_se_trata_como_todo_pendiente() -> None:
    ciclo = _seccion("El ciclo de un bloque")
    assert "Si faltara el fichero con fases del bloque sin cerrar" in ciclo
    assert "`borrador` con todo pendiente y dilo" in ciclo


def test_los_cambios_sin_commit_son_borradores_y_el_commit_los_arrastra() -> None:
    ciclo = _seccion("El ciclo de un bloque")
    assert "Los cambios sin commit son borradores" in ciclo
    assert "el commit de una fase lleva también los de las siguientes" in ciclo


def test_lo_que_depende_de_una_respuesta_se_rehace_con_ella_antes_de_cerrar() -> None:
    lista = _seccion("La lista")
    assert "el stack elegido, con su ADR" in lista
    assert "se rehace con la suya antes de cerrar" in lista


# ── El modo MVP y --siguiente siguen la misma forma ─────────────────────────


def test_con_mvp_cada_elemento_del_inventario_es_una_pregunta_de_la_lista() -> None:
    mvp = _seccion("`--mvp` y `--siguiente`")
    assert "**`--mvp`:**" in mvp
    assert "Cada elemento del inventario es una pregunta de la lista" in mvp
    for valor in ("mantener", "cambiar", "descartar"):
        assert f"`{valor}`" in mvp
    assert "el hueco `pendiente` solo lo cambia su respuesta" in mvp
    assert "en la lista del bloque" in _skill().split("### Modo MVP", 1)[1]


def test_con_siguiente_solo_hay_el_bloque_tecnico_b() -> None:
    assert "Con `--siguiente` solo hay un bloque, el técnico B" in _seccion(
        "Los bloques"
    )
    assert "cada decisión `corregir` es una pregunta de la lista" in _seccion(
        "`--mvp` y `--siguiente`"
    )


# ── Seguridad: como el resto de la skill ────────────────────────────────────


def test_bloques_no_usa_github_ni_push_ni_no_verify() -> None:
    for codigo in re.findall(r"`([^`]+)`", _bloques()):
        assert not codigo.startswith(("gh ", "git push")), codigo
        assert not re.search(r"--force|--no-verify|:main\b", codigo), codigo
