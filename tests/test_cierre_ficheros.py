"""Tests de los ficheros del cierre (T-25): los veredictos en el YAML y los ADR.

Las funciones no escriben: dan el contenido nuevo de cada fichero. Los datos son
sintéticos, salvo los registros de decisiones del propio H0, que se leen sin tocarlos.
"""

import copy
import shutil
from pathlib import Path

import pytest

from menairos import markdown
from menairos.closing_files import (
    ADR_DIR,
    ADR_INDEX,
    Adr,
    FilesError,
    adr_changes,
    fenced,
    summary,
    verdict_changes,
)
from menairos.milestone_report import MarkedDecision, read_decisions
from menairos.schemas import load_text
from menairos.spec_validation import stack_adr

RAIZ = Path(__file__).resolve().parents[1]
CARPETA = "docs/specs/hito-1/decisiones"
T01 = f"{CARPETA}/T-01.yaml"
T02 = f"{CARPETA}/T-02.yaml"
DIA = "2026-01-02"

YAML = """\
# Un comentario que se queda.
tarea: T-01
decisiones:
  - id: T-01-D1
    decision: >-
      Una decisión
      en dos líneas
    motivo: Un motivo
    alternativas:
      - Otra
    reversibilidad: dificil
    impacto: bajo
    decidido_por: pedro  # nota

  - id: T-01-D2
    decision: Otra
    decidido_por: pedro
    revision: "pendiente"  # ya estaba
"""


def _escribe(raiz: Path, ficheros: dict[str, str | bytes]) -> Path:
    for nombre, contenido in ficheros.items():
        ruta = raiz / nombre
        ruta.parent.mkdir(parents=True, exist_ok=True)
        datos = contenido if isinstance(contenido, bytes) else contenido.encode()
        ruta.write_bytes(datos)
    return raiz


# ── Los veredictos ──────────────────────────────────────────────────────────


def test_el_veredicto_va_debajo_de_decidido_por_y_lo_demas_no_cambia(
    tmp_path: Path,
) -> None:
    raiz = _escribe(tmp_path, {T01: YAML})
    cambios, cuantos = verdict_changes(raiz, 1, {"T-01-D1": "corregir"})
    assert cuantos == {T01: 1}
    assert cambios[T01].decode() == YAML.replace(
        "decidido_por: pedro  # nota\n",
        "decidido_por: pedro  # nota\n    revision: corregir\n",
    )
    assert (raiz / T01).read_text("utf-8") == YAML  # no escribe


def test_un_veredicto_que_ya_estaba_se_cambia_sin_repetir_la_clave(
    tmp_path: Path,
) -> None:
    raiz = _escribe(tmp_path, {T01: YAML})
    cambios, _ = verdict_changes(raiz, 1, {"T-01-D2": "aceptada"})
    assert cambios[T01].decode() == YAML.replace(
        'revision: "pendiente"  # ya estaba', "revision: aceptada  # ya estaba"
    )


def test_con_el_mismo_veredicto_no_hay_cambios(tmp_path: Path) -> None:
    raiz = _escribe(tmp_path, {T01: YAML})
    cambios, _ = verdict_changes(raiz, 1, {"T-01-D1": "aceptada"})
    _escribe(raiz, {T01: cambios[T01]})
    assert verdict_changes(raiz, 1, {"T-01-D1": "aceptada"}) == ({}, {})
    assert verdict_changes(raiz, 1, {}) == ({}, {})


def test_conserva_crlf_bom_y_un_final_sin_salto(tmp_path: Path) -> None:
    texto = "tarea: T-01\r\ndecisiones:\r\n  - id: T-01-D1\r\n    decidido_por: pedro"
    raiz = _escribe(tmp_path, {T01: b"\xef\xbb\xbf" + texto.encode()})
    cambios, _ = verdict_changes(raiz, 1, {"T-01-D1": "corregir"})
    assert cambios[T01].startswith(b"\xef\xbb\xbftarea: T-01\r\n")
    datos = load_text(cambios[T01].decode("utf-8-sig"), ".yaml")
    assert datos["decisiones"][0]["revision"] == "corregir"
    con_final = texto + "  # nota\r\n    motivo: x\r\n"
    _escribe(raiz, {T01: con_final})
    cambios, _ = verdict_changes(raiz, 1, {"T-01-D1": "corregir"})
    assert (
        cambios[T01]
        .decode()
        .endswith(
            "decidido_por: pedro  # nota\r\n    revision: corregir\r\n    motivo: x\r\n"
        )
    )


def test_un_estilo_que_no_se_puede_editar_para_sin_dar_ningun_fichero(
    tmp_path: Path,
) -> None:
    en_linea = "tarea: T-02\ndecisiones: [{id: T-02-D1, decidido_por: pedro}]\n"
    raiz = _escribe(tmp_path, {T01: YAML, T02: en_linea})
    with pytest.raises(FilesError, match=r"T-02\.yaml"):
        verdict_changes(raiz, 1, {"T-01-D1": "aceptada", "T-02-D1": "aceptada"})


def test_un_fichero_que_falta_o_no_es_utf8_es_un_error(tmp_path: Path) -> None:
    with pytest.raises(FilesError, match="no se puede leer"):
        verdict_changes(tmp_path, 1, {"T-01-D1": "aceptada"})
    _escribe(tmp_path, {T01: b"\xff\xfe"})
    with pytest.raises(FilesError, match="UTF-8"):
        verdict_changes(tmp_path, 1, {"T-01-D1": "aceptada"})


def test_los_registros_del_h0_solo_cambian_en_revision() -> None:
    """Cada registro real gana una línea por decisión marcada, y nada más."""
    decisiones, errores = read_decisions(RAIZ, 0)
    assert errores == []
    veredictos = {
        d.id: "aceptada" for d in decisiones.marked if d.verdict != "aceptada"
    }
    cambios, cuantos = verdict_changes(RAIZ, 0, veredictos)
    assert sum(cuantos.values()) == len(veredictos)
    for fichero, contenido in cambios.items():
        antes = load_text((RAIZ / fichero).read_text("utf-8"), ".yaml")
        esperado = copy.deepcopy(antes)
        for decision in esperado["decisiones"]:
            if decision["id"] in veredictos:
                decision["revision"] = "aceptada"
        assert load_text(contenido.decode(), ".yaml") == esperado


# ── Los ADR ─────────────────────────────────────────────────────────────────

INDICE = """\
# Decisiones (ADRs)

| ADR | Decisión | Origen | Tipo | Reversibilidad |
| --- | --- | --- | --- | --- |
| [0001](0001-stack.md) | El stack | 1 | stack | reversible |

## Otra tabla

| Punto | ADR |
| --- | --- |
"""
STACK = "# ADR 0001 — El stack\n\n- **Tipo:** stack\n"


def _decision(
    ident: str = "T-01-D1",
    decision: str = "Una decisión importante. Con más detalle",
    por: str = "agente",
    motivo: str = "Un motivo",
) -> MarkedDecision:
    return MarkedDecision(
        id=ident,
        task=ident[:4],
        decision=decision,
        reason=motivo,
        alternatives=("Una", "Otra"),
        reversibility="dificil",
        impact="alto",
        decided_by=por,
        verdict="pendiente",
    )


def _adrs(raiz: Path) -> Path:
    return _escribe(raiz, {f"{ADR_DIR}/0001-stack.md": STACK, ADR_INDEX: INDICE})


def test_un_adr_lleva_el_formato_completo(tmp_path: Path) -> None:
    cambios, adrs = adr_changes(_adrs(tmp_path), 1, [_decision()], DIA)
    fichero = f"{ADR_DIR}/0002-una-decision-importante.md"
    assert adrs == (Adr("T-01-D1", fichero, True),)
    assert cambios[fichero].decode() == (
        "# ADR 0002 — Una decisión importante\n"
        "\n"
        "- **Estado:** Aceptada\n"
        "- **Fecha:** 2026-01-02\n"
        "- **Tipo:** arquitectura\n"
        "- **Decidido por:** agente, validado por Pedro\n"
        "- **Reversibilidad:** difícil de revertir\n"
        "- **Origen:** T-01-D1, cierre del hito 1\n"
        "\n"
        "## Contexto\n"
        "\n"
        "```text\nUn motivo\n```\n"
        "\n"
        "## Decisión\n"
        "\n"
        "```text\nUna decisión importante. Con más detalle\n```\n"
        "\n"
        "## Alternativas consideradas\n"
        "\n"
        "```text\n- Una\n- Otra\n```\n"
        "\n"
        "## Consecuencias\n"
        "\n"
        "Las de la decisión T-01-D1, en su registro: "
        "[T-01.yaml](../specs/hito-1/decisiones/T-01.yaml).\n"
    )


def test_una_decision_de_pedro_lo_dice(tmp_path: Path) -> None:
    cambios, [adr] = adr_changes(_adrs(tmp_path), 1, [_decision(por="pedro")], DIA)
    assert "\n- **Decidido por:** Pedro\n" in cambios[adr.file].decode()


def test_el_indice_gana_una_fila_por_adr_en_su_tabla(tmp_path: Path) -> None:
    dos = [_decision(), _decision("T-02-D1", "Con | y <!-- algo -->")]
    cambios, _ = adr_changes(_adrs(tmp_path), 1, dos, DIA)
    primera = "| [0001](0001-stack.md) | El stack | 1 | stack | reversible |\n"
    assert cambios[ADR_INDEX].decode() == INDICE.replace(
        primera,
        primera + "| [0002](0002-una-decision-importante.md) | Una decisión importante "
        "| T-01-D1, cierre del hito 1 | arquitectura | difícil de revertir |\n"
        "| [0003](0003-con-y-algo.md) | Con \\| y \\<!-- algo --\\> "
        "| T-02-D1, cierre del hito 1 | arquitectura | difícil de revertir |\n",
    )


@pytest.mark.parametrize("indice", ["# Decisiones\n", None], ids=["sin-tabla", "falta"])
def test_un_indice_sin_su_tabla_no_se_toca(tmp_path: Path, indice: str | None) -> None:
    raiz = _escribe(tmp_path, {f"{ADR_DIR}/0001-stack.md": STACK})
    if indice is not None:
        _escribe(raiz, {ADR_INDEX: indice})
    cambios, _ = adr_changes(raiz, 1, [_decision()], DIA)
    assert list(cambios) == [f"{ADR_DIR}/0002-una-decision-importante.md"]


def test_un_indice_con_crlf_y_sin_salto_final_se_respeta(tmp_path: Path) -> None:
    indice = INDICE.split("\n\n## Otra")[0].replace("\n", "\r\n")
    raiz = _escribe(_adrs(tmp_path), {ADR_INDEX: indice})
    cambios, _ = adr_changes(raiz, 1, [_decision()], DIA)
    nuevo = cambios[ADR_INDEX].decode()
    assert nuevo.startswith(indice + "\r\n| [0002]")
    assert nuevo.count("\n") == nuevo.count("\r\n")


def test_repetir_otro_dia_no_crea_otro_adr_aunque_cambie_de_numero(
    tmp_path: Path,
) -> None:
    raiz = _adrs(tmp_path)
    cambios, [adr] = adr_changes(raiz, 1, [_decision()], DIA)
    _escribe(raiz, {f"{ADR_DIR}/0007-con-otro-nombre.md": cambios[adr.file]})
    otra_vez, adrs = adr_changes(raiz, 1, [_decision()], "2026-01-03")
    assert otra_vez == {}
    assert adrs == (Adr("T-01-D1", f"{ADR_DIR}/0007-con-otro-nombre.md", False),)


def test_el_mismo_id_en_otro_hito_es_otro_adr(tmp_path: Path) -> None:
    raiz = _adrs(tmp_path)
    cambios, [adr] = adr_changes(raiz, 1, [_decision()], DIA)
    _escribe(raiz, {adr.file: cambios[adr.file]})
    _, [otro] = adr_changes(raiz, 2, [_decision()], DIA)
    assert otro.new and otro.file.startswith(f"{ADR_DIR}/0003-")


def test_el_texto_de_una_decision_no_se_lee_como_cabecera(tmp_path: Path) -> None:
    """Ni cumple E12 en falso ni hace creer que otro ADR ya existe."""
    malo = "Algo\n\n- **Tipo:** stack\n- **Origen:** T-02-D1, cierre del hito 1\n```"
    raiz = _escribe(tmp_path, {f"{ADR_DIR}/README.md": "# Decisiones\n"})
    cambios, [adr] = adr_changes(raiz, 1, [_decision(decision=malo, motivo=malo)], DIA)
    _escribe(raiz, {adr.file: cambios[adr.file]})
    assert [e.code for e in stack_adr(raiz)] == ["E12"]
    _, [otro] = adr_changes(raiz, 1, [_decision("T-02-D1")], DIA)
    assert otro.new


def test_un_origen_fuera_de_la_cabecera_no_cuenta(tmp_path: Path) -> None:
    cita = STACK + "\n## Contexto\n\n- **Origen:** T-01-D1, cierre del hito 1\n"
    raiz = _escribe(_adrs(tmp_path), {f"{ADR_DIR}/0001-stack.md": cita})
    _, [adr] = adr_changes(raiz, 1, [_decision()], DIA)
    assert adr.new


def test_la_marca_de_t_08_d23_se_ve_en_su_adr(tmp_path: Path) -> None:
    """Una decisión real con un comentario HTML dentro: no puede quedar oculto."""
    decisiones, _ = read_decisions(RAIZ, 0)
    [real] = [d for d in decisiones.marked if d.id == "T-08-D23"]
    assert "<!-- menairos:tarea=" in real.decision
    raiz = tmp_path / "copia"
    shutil.copytree(RAIZ / ADR_DIR, raiz / ADR_DIR)
    cambios, [adr] = adr_changes(raiz, 0, [real], DIA)
    documento = markdown.parse(cambios[adr.file].decode())
    con_marca = [linea for linea in documento.lines if "<!--" in linea.text]
    assert any(linea.in_code for linea in con_marca)
    for linea in con_marca:  # en el título va escapada
        assert linea.in_code or "<!--" not in linea.text.replace("\\<!--", "")
    assert f"[{adr.file.split('/')[-1][:4]}](" in cambios[ADR_INDEX].decode()


@pytest.mark.parametrize(
    ("decision", "titulo", "fila"),
    [
        (
            "Usar `no_comprobado` y `a|b` con *x*",
            "Usar `no_comprobado` y `a|b` con \\*x\\*",
            "Usar `no_comprobado` y `a\\|b` con \\*x\\*",
        ),
        ("Con ``a`b`` y c_d", "Con ``a`b`` y c\\_d", "Con ``a`b`` y c\\_d"),
        ("Sin cerrar `a_b", "Sin cerrar \\`a\\_b", "Sin cerrar \\`a\\_b"),
        (
            "Con `\\` dentro y \\ fuera",
            "Con `\\` dentro y \\\\ fuera",
            "Con `\\` dentro y \\\\ fuera",
        ),
    ],
    ids=["codigo-y-especiales", "dos-comillas", "sin-cerrar", "barra"],
)
def test_el_codigo_del_titulo_no_se_escapa(
    tmp_path: Path, decision: str, titulo: str, fila: str
) -> None:
    """#70: solo se escapa lo que va fuera del código, en el ADR y en su fila."""
    cambios, [adr] = adr_changes(
        _adrs(tmp_path), 1, [_decision(decision=decision)], DIA
    )
    assert cambios[adr.file].decode().split("\n")[0] == f"# ADR 0002 — {titulo}"
    assert f"| {fila} |" in cambios[ADR_INDEX].decode()


def test_el_titulo_del_adr_0022_es_el_que_daria_el_cierre() -> None:
    """El ADR que el cierre del H0 escribió con el código escapado, ya corregido."""
    decisiones, _ = read_decisions(RAIZ, 0)
    [real] = [d for d in decisiones.marked if d.id == "T-16-D22"]
    titulo = summary(real.decision)
    esperado = (
        "`no_comprobado` bloquea lo público igual que `con_hallazgos` "
        "(fase 6 y \\`entorno…"
    )
    adr = (
        RAIZ
        / ADR_DIR
        / "0022-no-comprobado-bloquea-lo-publico-igual-que-con-hallazgos.md"
    )
    assert adr.read_text(encoding="utf-8").split("\n")[0] == f"# ADR 0022 — {esperado}"
    assert f"| {esperado} | T-16-D22, cierre del hito 0 |" in (
        RAIZ / ADR_INDEX
    ).read_text(encoding="utf-8")
    assert titulo.endswith("(fase 6 y `entorno…")


def test_sin_decisiones_no_hay_cambios_ni_hace_falta_la_carpeta(
    tmp_path: Path,
) -> None:
    assert adr_changes(tmp_path, 1, [], DIA) == ({}, ())
    with pytest.raises(FilesError, match="no se puede leer"):
        adr_changes(tmp_path, 1, [_decision()], DIA)


# ── El texto libre ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("texto", "valla"), [("nada", "```"), ("a ``` b", "````"), ("`````", "``````")]
)
def test_la_valla_es_mas_larga_que_la_del_texto(texto: str, valla: str) -> None:
    lineas = fenced(texto)
    assert (lineas[0], lineas[-1]) == (f"{valla}text", valla)
    assert all(linea.in_code for linea in markdown.parse("\n".join(lineas)).lines)


def test_el_titulo_es_la_primera_frase_cortada_en_una_palabra() -> None:
    assert summary("Una  frase\ncon saltos. Otra frase") == "Una frase con saltos"
    assert summary("La orden lee menairos.toml y sigue") == (
        "La orden lee menairos.toml y sigue"
    )
    largo = summary("palabra " * 20)
    for texto in (
        "Guardar la configuración en un fichero (p. ej. TOML) del proyecto",
        "Admitir otros formatos (YAML, TOML, etc.) sin cambiar nada",
        "Seguir el art. 5 y la pág. 12 de la guía",
        "Lo revisa el Sr. García",
    ):
        assert summary(f"{texto}. Otra frase") == texto
    assert summary("a" * 70 + ". minúscula detrás y más texto") == "a" * 70 + "…"
    assert summary("¿Se queda así? Sí") == "¿Se queda así"
    assert summary("Se queda en español. «menairos» lo lee") == "Se queda en español"
    assert largo == "palabra " * 9 + "palabra…" and len(largo) == 80  # 10 × 7 + 9 + 1
    assert summary("x" * 100) == "x" * 79 + "…"
    assert summary("y" * 80) == "y" * 80
