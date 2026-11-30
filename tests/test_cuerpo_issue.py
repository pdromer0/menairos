"""Tests del issue de una tarea (T-08): título, cuerpo, etiquetas, huella y marca.

Los cuerpos esperados están escritos a mano a partir del formato de hito-0.md 2.4, y
la huella se recalcula aquí con hashlib, sin pasar por el módulo. Los datos son los
del ejemplo congelado de tests/data/spec_publicar/ejemplo.
"""

import copy
import hashlib
from pathlib import Path
from typing import Any

import pytest

from menairos.labels import MODES
from menairos.schemas import apply_defaults, load_document, load_schema
from menairos.task_issues import (
    Fingerprint,
    changed_parts,
    content_without,
    edited_by_hand,
    find_markers,
    issue_title,
    labels_digest,
    marker_text,
    normalize_body,
    one_line,
    render,
    with_marker,
)

EJEMPLO = Path(__file__).resolve().parent / "data" / "spec_publicar" / "ejemplo"
YAML = "docs/specs/hito-0.tareas.yaml"
REPO = "pdromer0/menairos-prueba"
URL = f"https://github.com/{REPO}/blob/main/docs/specs/hito-0.md"
HUELLA = "a26eef9c69ca6a2a.8322ddfaa2e11a4c.445cc2ee50b21811"
PIE = (
    "*Generado por `menairos spec publicar` desde `docs/specs/hito-0.tareas.yaml`: "
    "los cambios se hacen allí.*"
)

CUERPO_T02 = f"""\
Tarea **T-02** del hito 0, área `datos`.

**Crítica:** Fija el formato que leen las demás tareas

## Especificación

- [hito-0.md#12-lectura]({URL}#12-lectura)
- [hito-0.md]({URL})

## Criterios de aceptación

- [ ] Lee los datos de T-01

## Datos

- **Rama:** `feat/h0-lectura`
- **Depende de:** T-01
- **Necesita el portátil:** no
- **La hace:** Claude
- **Modo:** el del hito

{PIE}"""

CUERPO_T03 = f"""\
Tarea **T-03** del hito 0, área `entorno`.

## Especificación

- [hito-0.md#21-entorno]({URL}#21-entorno)

## Criterios de aceptación

- [ ] El entorno se prepara en local

## Datos

- **Rama:** `chore/h0-entorno`
- **Depende de:** T-01
- **Necesita el portátil:** sí (donde: local)
- **La hace:** Claude
- **Modo:** didáctico (etiqueta `modo:didactico`)

{PIE}"""


def _h(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]


def _tareas() -> dict[str, dict[str, Any]]:
    documento = apply_defaults("tareas", load_document(EJEMPLO / YAML))
    return {tarea["id"]: tarea for tarea in documento["tareas"]}


def _render(tid: str, tareas: dict[str, dict[str, Any]] | None = None) -> Any:
    tareas = tareas or _tareas()
    return render(tareas[tid], milestone=0, repo=REPO, tasks_file=YAML)


# ── Cuerpo, título y etiquetas ──────────────────────────────────────────────


def test_cuerpo_exacto_de_una_tarea_critica_con_un_enlace_sin_ancla() -> None:
    issue = _render("T-02")
    assert issue.title == "T-02 · Lectura de los datos"
    assert issue.content == CUERPO_T02
    assert issue.labels == ("area:datos", "critica", "tipo:tarea")


def test_cuerpo_exacto_de_una_tarea_local_con_modo() -> None:
    issue = _render("T-03")
    assert issue.content == CUERPO_T03
    assert issue.labels == ("area:entorno", "modo:didactico", "tipo:tarea")


def test_codex_y_varias_dependencias() -> None:
    contenido = _render("T-04").content
    assert "- **La hace:** Codex" in contenido
    assert "- **Depende de:** T-02, T-03" in contenido
    assert "- **Depende de:** ninguna" in _render("T-01").content


def test_renombrar_una_tarea_no_cambia_el_cuerpo_de_las_que_dependen_de_ella() -> None:
    """Auditoría de T-08: solo los ids, para no reescribir esos cuerpos."""
    tareas = _tareas()
    antes = {tid: _render(tid, tareas) for tid in ("T-02", "T-03", "T-04")}
    tareas["T-01"] = {**tareas["T-01"], "titulo": "Otro título"}
    tareas["T-02"] = {**tareas["T-02"], "titulo": "Lectura, renombrada"}
    assert _render("T-03", tareas) == antes["T-03"]
    assert _render("T-04", tareas) == antes["T-04"]
    assert _render("T-02", tareas).content == antes["T-02"].content


def test_huella_de_valor_fijo_y_recalculada_a_mano() -> None:
    issue = _render("T-02")
    a_mano = Fingerprint(
        _h("T-02 · Lectura de los datos"),
        _h(CUERPO_T02),
        _h("area:datos\ncritica\ntipo:tarea"),
    )
    assert issue.fingerprint == a_mano
    assert (
        str(issue.fingerprint) == "a26eef9c69ca6a2a.8322ddfaa2e11a4c.445cc2ee50b21811"
    )
    assert issue.marker == (
        "<!-- menairos:tarea=T-02 hito=0 "
        "huella=a26eef9c69ca6a2a.8322ddfaa2e11a4c.445cc2ee50b21811 -->"
    )
    assert issue.body == f"{CUERPO_T02}\n\n{issue.marker}"


def test_las_huellas_del_ejemplo_no_cambian_sin_querer() -> None:
    huellas = {tid: str(_render(tid).fingerprint) for tid in _tareas()}
    assert huellas == {
        "T-01": "0735601b7fc1792a.4abaaa0a736e2b35.108ff8eedf4a38e9",
        "T-02": "a26eef9c69ca6a2a.8322ddfaa2e11a4c.445cc2ee50b21811",
        "T-03": "89c4e21358f17749.c8747acd4eb1cfa4.1e5cc19043220ead",
        "T-04": "7cbb55ac53cd2ebf.690b9f7ba2acfcc0.9204a1791163504b",
    }


@pytest.mark.parametrize("tid", ["T-01", "T-02", "T-03", "T-04"])
@pytest.mark.parametrize("complejidad", ["normal", "delicada"])
def test_la_complejidad_no_cambia_nada_del_issue(tid: str, complejidad: str) -> None:
    """Ni el título, ni el cuerpo, ni las etiquetas, ni la huella (T-22)."""
    tareas = _tareas()
    sin_campo = copy.deepcopy(tareas)
    del sin_campo[tid]["complejidad"]
    tareas[tid]["complejidad"] = complejidad
    assert _render(tid, tareas) == _render(tid, sin_campo)


def test_rutas_normalizadas_y_codificadas() -> None:
    tareas = _tareas()
    tarea = copy.deepcopy(tareas["T-01"])
    tarea["especificacion"] = ["../specs/./hito-0.md#x", "sub/a b.md", "c[1].md"]
    contenido = render(tarea, milestone=0, repo=REPO, tasks_file=YAML).content
    assert f"- [../specs/./hito-0.md#x]({URL}#x)" in contenido
    base = f"https://github.com/{REPO}/blob/main/docs/specs"
    assert f"- [sub/a b.md]({base}/sub/a%20b.md)" in contenido
    assert f"- [c\\[1\\].md]({base}/c%5B1%5D.md)" in contenido


def test_textos_de_varias_lineas() -> None:
    tareas = _tareas()
    tarea = copy.deepcopy(tareas["T-02"])
    tarea["titulo"] = "Dos\nlíneas"
    tarea["motivo_critica"] = "Motivo\n<!-- menairos:tarea=T-09 hito=0 -->"
    tarea["criterios_aceptacion"] = ["Primera\nsegunda\n\n# no es un encabezado"]
    issue = render(tarea, milestone=0, repo=REPO, tasks_file=YAML)
    assert issue.title == "T-02 · Dos líneas"
    assert "**Crítica:** Motivo <!-- menairos:tarea=T-09 hito=0 -->" in issue.content
    assert "- [ ] Primera\n  segunda\n\n  # no es un encabezado" in issue.content
    assert [m.task for m in find_markers(issue.body)] == ["T-02"]


def test_one_line_y_titulo() -> None:
    assert one_line("  a \n  b\r\nc  ") == "a b c"
    assert issue_title({"id": "T-07", "titulo": "Uno\ndos"}) == "T-07 · Uno dos"


# ── Marca ───────────────────────────────────────────────────────────────────


def test_la_marca_de_un_cuerpo_generado() -> None:
    issue = _render("T-02")
    [marca] = find_markers(issue.body)
    assert (marca.task, marca.milestone, marca.fingerprint, marca.mode) == (
        "T-02",
        0,
        issue.fingerprint,
        None,
    )
    assert content_without(issue.body, marca) == issue.content


def test_la_marca_lleva_el_modo_en_claro() -> None:
    """Auditoría de T-08: el modo:* de publicar es el de la marca."""
    issue = _render("T-03")
    assert issue.mode == "didactico"
    assert issue.marker == (
        "<!-- menairos:tarea=T-03 hito=0 modo=didactico "
        "huella=89c4e21358f17749.c8747acd4eb1cfa4.1e5cc19043220ead -->"
    )
    [marca] = find_markers(issue.body)
    assert (marca.fingerprint, marca.mode) == (issue.fingerprint, "didactico")


@pytest.mark.parametrize("modo", [None, *MODES])
def test_la_marca_de_cada_modo_se_lee_igual(modo: str | None) -> None:
    huella = _render("T-02").fingerprint
    [marca] = find_markers(f"Cuerpo\n\n{marker_text('T-02', 3, modo, huella)}")
    assert (marca.task, marca.milestone, marca.fingerprint, marca.mode) == (
        "T-02",
        3,
        huella,
        modo,
    )


def test_los_modos_de_la_marca_son_los_del_esquema() -> None:
    """Si se separaran, publicar escribiría marcas que luego no puede leer."""
    tarea = load_schema("tareas")["$defs"]["tarea"]["properties"]["modo"]
    assert [m for m in tarea["enum"] if m is not None] == list(MODES)


@pytest.mark.parametrize(
    "linea",
    [
        "<!-- menairos:tarea=T-02 hito=0 huella=roto -->",
        "<!-- menairos:tarea=T-02 hito=0 -->",
        "<!-- menairos:tarea=T-02 hito=0 huella=a26eef9c69ca6a2a.76d905ea2fab0109 -->",
        "<!-- menairos:tarea=T-02 hito=0 huella=A26EEF9C69CA6A2A."
        "76d905ea2fab0109.445cc2ee50b21811 -->",
        f"<!-- menairos:tarea=T-02 hito=0 modo=xyz huella={HUELLA} -->",
        f"<!-- menairos:tarea=T-02 hito=0 modo= huella={HUELLA} -->",
        f"<!-- menairos:tarea=T-02 hito=0 modo=Manual huella={HUELLA} -->",
        f"<!-- menairos:tarea=T-02 hito=0 modo=manual modo=manual huella={HUELLA} -->",
        f"<!-- menairos:tarea=T-02 hito=0 huella={HUELLA} modo=manual -->",
        "<!-- menairos:tarea=T-02 hito=0 modo=manual huella=rota -->",
        "<!-- menairos:tarea=T-02 hito=0 modo=manual -->",
    ],
    ids=[
        "texto",
        "sin-huella",
        "dos-partes",
        "mayusculas",
        "modo-desconocido",
        "modo-vacio",
        "modo-con-mayusculas",
        "modo-repetido",
        "modo-detras",
        "modo-con-la-huella-rota",
        "modo-sin-huella",
    ],
)
def test_una_marca_rota_se_reconoce_pero_es_ilegible(linea: str) -> None:
    """Ni la huella ni el modo se leen por separado."""
    [marca] = find_markers(f"Cuerpo\n\n{linea}")
    assert (marca.task, marca.milestone, marca.fingerprint, marca.mode) == (
        "T-02",
        0,
        None,
        None,
    )


@pytest.mark.parametrize(
    "texto",
    [
        "- [ ] <!-- menairos:tarea=T-02 hito=0 -->",
        "  <!-- menairos:tarea=T-02 hito=0 -->",
        "<!-- menairos:tarea=T-02 hito=01 -->",
        "<!-- menairos:tarea=T-02 hito=0 --> y más",
        "`<!-- menairos:tarea=T-02 hito=0 -->`",
        "<!-- menairos:tarea=T-02 hito=x -->",
    ],
    ids=[
        "en-un-criterio",
        "sangrada",
        "hito-con-cero",
        "texto-detras",
        "codigo",
        "hito",
    ],
)
def test_lo_que_no_es_una_marca(texto: str) -> None:
    assert find_markers(f"Cuerpo\n{texto}\nfin") == []


def test_la_marca_de_otro_hito_se_lee_con_su_hito() -> None:
    [marca] = find_markers("<!-- menairos:tarea=T-01 hito=12 -->")
    assert (marca.task, marca.milestone) == ("T-01", 12)


def test_cuerpo_con_crlf_y_cuerpo_vacio() -> None:
    issue = _render("T-02")
    cuerpo = normalize_body(issue.body.replace("\n", "\r\n") + "\r\n")
    [marca] = find_markers(cuerpo)
    assert marca.fingerprint == issue.fingerprint
    assert content_without(cuerpo, marca) == issue.content
    assert normalize_body(None) == ""
    assert find_markers(normalize_body(None)) == []


def test_cambiar_solo_la_marca_conserva_el_resto_del_cuerpo() -> None:
    cuerpo = "Editado a mano\n\n<!-- menairos:tarea=T-02 hito=0 huella=x -->\nnota"
    [marca] = find_markers(cuerpo)
    nuevo = with_marker(cuerpo, marca, "<!-- nueva -->")
    assert nuevo == "Editado a mano\n\n<!-- nueva -->\nnota"
    assert content_without(cuerpo, marca) == "Editado a mano\n\n\nnota"


# ── Etiquetas ───────────────────────────────────────────────────────────────


def test_la_parte_de_etiquetas_lleva_el_modo_de_la_tarea() -> None:
    """Aunque el modo vaya en claro: es lo que hace converger un choque de modo."""
    assert _render("T-03").fingerprint.labels == _h(
        "area:entorno\nmodo:didactico\ntipo:tarea"
    )


def test_labels_digest_sin_mayusculas_ni_orden_ni_repetidas() -> None:
    assert labels_digest(["B", "a", "b"]) == _h("a\nb")


@pytest.mark.parametrize("cerca", ["```", "~~~~", "```markdown"])
def test_una_marca_dentro_de_un_bloque_de_codigo_no_cuenta(cerca: str) -> None:
    """Un bug que cita el cuerpo de un issue no se lleva su marca (revisión de T-08)."""
    citado = _render("T-02").body
    fin = cerca[:3] if cerca[0] == "`" else cerca
    cuerpo = f"Se rompe al leer:\n\n{cerca}\n{citado}\n{fin}\n\nFin."
    assert find_markers(cuerpo) == []
    con_crlf = normalize_body(f"{cuerpo}\n{citado}".replace("\n", "\r\n"))
    assert [m.task for m in find_markers(con_crlf)] == ["T-02"]


# ── Desfase (T-19) ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("nueva", "partes"),
    [
        (Fingerprint("a", "b", "c"), ()),
        (Fingerprint("x", "b", "c"), ("titulo",)),
        (Fingerprint("a", "x", "c"), ("cuerpo",)),
        (Fingerprint("a", "b", "x"), ("etiquetas",)),
        (Fingerprint("x", "x", "x"), ("titulo", "cuerpo", "etiquetas")),
    ],
)
def test_las_partes_que_cambian(nueva: Fingerprint, partes: tuple[str, ...]) -> None:
    assert changed_parts(Fingerprint("a", "b", "c"), nueva) == partes


def test_sin_huella_anterior_cambia_todo() -> None:
    nueva = _render("T-02").fingerprint
    assert changed_parts(None, nueva) == ("titulo", "cuerpo", "etiquetas")


def _editado(cuerpo: str) -> bool | None:
    cuerpo = normalize_body(cuerpo)
    [marca] = find_markers(cuerpo)
    return edited_by_hand(cuerpo, marca)


@pytest.mark.parametrize(
    ("viejo", "nuevo", "editado"),
    [
        ("", "", False),
        ("- [ ] Lee", "- [x] Lee", False),
        ("- [ ] Lee", "- [X] Lee", False),
        ("- [ ] Lee", "- [x] No lee", True),
        ("área `datos`", "área `otra`", True),
    ],
)
def test_marcar_una_casilla_no_es_editar(viejo: str, nuevo: str, editado: bool) -> None:
    cuerpo = _render("T-02").body
    assert viejo in cuerpo
    cambiado = cuerpo.replace(viejo, nuevo) if viejo else cuerpo
    assert _editado(cambiado) is editado
    # Como lo guarda la web: CRLF, también detrás de la marca.
    assert _editado(f"{cambiado}\n".replace("\n", "\r\n")) is editado


def test_una_casilla_marcada_en_el_yaml_no_es_una_edicion() -> None:
    tarea = {**_tareas()["T-02"], "criterios_aceptacion": ["Uno\n- [x] hecho ya"]}
    issue = render(tarea, milestone=0, repo=REPO, tasks_file=YAML)
    assert "  - [x] hecho ya" in issue.body
    assert _editado(issue.body) is False


def test_con_la_marca_ilegible_no_se_sabe_si_se_edito() -> None:
    cuerpo = _render("T-02").body.replace("huella=", "huella=rota")
    assert _editado(cuerpo) is None
