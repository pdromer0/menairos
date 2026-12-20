"""Tests de los cambios como diff (T-10, hito-2.md «Cambios como diff»).

Un hito que abre `menairos spec siguiente` escribe lo que cambia en `producto.md` y
`diseno.md` en `docs/specs/cambios-hito-N.md`, y `spec aprobar` lo fusiona todo o
nada. La tabla de estados del cambio está en `diseno.md`: hay un test por celda.
Datos sintéticos.
"""

import json
import os
import tomllib
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from ayuda_bucle import crear_repo, empezar, hallazgo, orden, revision, suyo, vuelta
from ayuda_revision import escribir, informe
from ayuda_revision import hallazgo as hallazgo_revision
from ayuda_spec import TAREAS, proyecto, rellenar
from ayuda_stacks import git
from doble_github import FakeGitHub

from menairos import (
    spec_changes,
    spec_next,
    spec_phases,
    spec_review,
    spec_review_rounds,
    spec_state,
    templates,
)
from menairos.cli import main
from menairos.spec_publication import publish_spec
from menairos.spec_review_rounds import ReviewRefused
from menairos.spec_validation import validate_spec

HOY = date(2026, 12, 20)
CAMBIOS = "docs/specs/cambios-hito-2.md"
DISENO = "docs/diseno.md"
PRODUCTO = "docs/producto.md"
ESTADO = ".menairos/estado-spec.toml"
DATOS = "## Datos\n\nTexto de «Datos»."
ENTORNOS = "## Entornos\n\nTexto de «Entornos»."
ALCANCE = "## Alcance\n\nTexto de «Alcance»."
CABECERA = "# Cambios del hito 2\n\n> El diff del hito 2.\n\n"


def cambio(
    numero: int,
    tipo: str,
    seccion: str,
    *,
    estado: str = "propuesto",
    antes: str | None = None,
    despues: str | None = None,
    dentro: str | None = None,
) -> str:
    """Un cambio con la forma del formato."""
    lineas = [f"## C{numero} · {tipo}", "", f"- **Sección:** `{seccion}`"]
    if dentro is not None:
        lineas.append(f"- **Dentro de:** `{dentro}`")
    lineas.append(f"- **Estado:** {estado}")
    for etiqueta, texto in (("Antes", antes), ("Después", despues)):
        if texto is not None:
            lineas += ["", f"**{etiqueta}:**", "", "```markdown", texto, "```"]
    return "\n".join(lineas) + "\n"


def modificar_datos(numero: int = 1, *, antes: str = DATOS, **extra: Any) -> str:
    despues = extra.pop("despues", "## Datos\n\nLos datos nuevos.")
    return cambio(
        numero, "Modificado", f"{DISENO}#datos", antes=antes, despues=despues, **extra
    )


def escribir_cambios(raiz: Path, *cambios: str) -> None:
    (raiz / CAMBIOS).write_text(CABECERA + "\n".join(cambios), encoding="utf-8")


def leer(raiz: Path, nombre: str) -> str:
    return (raiz / nombre).read_text(encoding="utf-8")


def e18(raiz: Path, hito: int = 2) -> list[str]:
    return [e.message for e in validate_spec(raiz, hito).errors if e.code == "E18"]


def _hito2(raiz: Path) -> None:
    """Lo que escriben las fases 7 y 8 del hito 2."""
    hitos = raiz / "docs/hitos.md"
    hitos.write_text(
        leer(raiz, "docs/hitos.md") + "\n## Hito 2 — Otro\n\nEl siguiente.\n", "utf-8"
    )
    (raiz / "docs/specs/hito-2.md").write_text(
        "# Hito 2 — Otro\n\n## Objetivo\n\nAlgo más.\n\n"
        "## Validación funcional\n\n- ✅ Funciona — `uv run pytest`\n",
        encoding="utf-8",
    )
    tareas = TAREAS.replace("hito: 1", "hito: 2").replace("hito-1.md", "hito-2.md")
    (raiz / "docs/specs/hito-2.tareas.yaml").write_text(tareas, encoding="utf-8")


def _cerrado(raiz: Path) -> spec_state.State:
    """El hito 1, con sus ocho fases cerradas."""
    estado = spec_state.new_state()
    for fase in range(1, 9):
        rellenar(raiz, fase)
        estado = spec_state.close(estado, fase, f"f{fase}")
    return estado


def _config(raiz: Path) -> dict[str, Any]:
    return tomllib.loads(leer(raiz, "menairos.toml"))


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    """El hito 2 abierto con diff, como lo deja `spec siguiente`, y especificado."""
    raiz = proyecto(tmp_path / "ejemplo")
    estado = _cerrado(raiz)
    estado = spec_state.with_diff(spec_state.begin(estado, 2, "el hito 2"), 2)
    _hito2(raiz)
    estado = spec_state.close(spec_state.close(estado, 7, "f7"), 8, "f8")
    spec_state.write(raiz, estado)
    assert spec_changes.create(raiz, _config(raiz), 2, HOY) == CAMBIOS
    return raiz


@pytest.fixture
def sin_diff(tmp_path: Path) -> Path:
    """El hito 1, especificado sin diff, como en la v3.1.1."""
    raiz = proyecto(tmp_path / "sin-diff")
    spec_state.write(raiz, _cerrado(raiz))
    return raiz


def _arbol(raiz: Path) -> dict[str, bytes]:
    return {
        p.relative_to(raiz).as_posix(): p.read_bytes()
        for p in sorted(raiz.rglob("*"))
        if p.is_file()
    }


def _aprobable(raiz: Path, hito: int = 2) -> None:
    """Un informe de revisión que deja aprobar el hito."""
    documento = f"docs/specs/hito-{hito}.md"
    texto = informe(
        [hallazgo_revision(1, "resuelto", documento)],
        [hallazgo_revision(2, documento=documento)],
        ronda=2,
    ).replace("hito 1 — Primer hito", f"hito {hito} — Otro")
    (raiz / f"docs/specs/revision-hito-{hito}.md").write_text(texto, encoding="utf-8")


def _cli(
    capsys: pytest.CaptureFixture[str], raiz: Path, *argumentos: str
) -> tuple[int, str, str]:
    codigo = main([*argumentos, "--raiz", str(raiz)])
    fuera = capsys.readouterr()
    return codigo, fuera.out, fuera.err


# ── El estado: diff_desde ───────────────────────────────────────────────────


def test_diff_desde_va_y_vuelve_del_fichero(raiz: Path) -> None:
    texto = leer(raiz, ESTADO)
    assert "hito_actual = 2\ndiff_desde = 2\n" in texto
    estado = spec_state.read(raiz)
    assert estado.diff_from == 2
    spec_state.write(raiz, estado)
    assert leer(raiz, ESTADO) == texto


@pytest.mark.parametrize("valor", ["0", "-1", '"2"', "2.0", "true"])
def test_un_diff_desde_que_no_es_un_hito_es_un_estado_ilegible(
    raiz: Path, valor: str
) -> None:
    ruta = raiz / ESTADO
    ruta.write_text(
        leer(raiz, ESTADO).replace("diff_desde = 2", f"diff_desde = {valor}"), "utf-8"
    )
    with pytest.raises(spec_state.StateError, match="diff_desde"):
        spec_state.read(raiz)


def test_usan_el_diff_el_hito_de_diff_desde_y_los_siguientes() -> None:
    estado = spec_state.with_diff(spec_state.new_state(), 3)
    assert [estado.uses_diff(n) for n in (1, 2, 3, 4)] == [False, False, True, True]
    assert not spec_state.new_state().uses_diff(3)
    # Un hito posterior no lo mueve: el diff empezó en el 3.
    assert spec_state.with_diff(estado, 5).diff_from == 3


# ── spec siguiente y spec fase reabrir crean el fichero ─────────────────────


def test_reabrir_en_un_hito_con_diff_crea_el_fichero_si_falta(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    (raiz / CAMBIOS).unlink()
    codigo, fuera, _ = _cli(capsys, raiz, "spec", "fase", "reabrir", "5")
    assert codigo == 0
    assert f"en {CAMBIOS}: creado." in fuera
    assert leer(raiz, CAMBIOS).startswith("# Cambios del hito 2\n")
    # Repetir no lo pisa.
    escribir_cambios(raiz, modificar_datos())
    antes = leer(raiz, CAMBIOS)
    assert _cli(capsys, raiz, "spec", "fase", "reabrir", "4")[0] == 0
    assert leer(raiz, CAMBIOS) == antes


def test_spec_estado_dice_donde_va_el_diff(
    capsys: pytest.CaptureFixture[str], raiz: Path, sin_diff: Path
) -> None:
    _, fuera, _ = _cli(capsys, raiz, "spec", "estado", "--json")
    assert json.loads(fuera)["cambios"] == CAMBIOS
    _, fuera, _ = _cli(capsys, sin_diff, "spec", "estado", "--json")
    assert json.loads(fuera)["cambios"] is None


def test_la_plantilla_vacia_es_un_diff_valido(raiz: Path) -> None:
    valores = templates.values(_config(raiz), {"hito.numero": 2})
    cambios, problemas = spec_changes.parse(
        templates.render("cambios-hito-N.md", valores)
    )
    assert (cambios, problemas) == ((), [])
    assert validate_spec(raiz, 2).ok


def test_ninguna_orden_lo_toma_por_la_preparacion(raiz: Path) -> None:
    (raiz / "docs/specs/hito-3-notas.md").write_text("# Notas\n", encoding="utf-8")
    (raiz / "docs/specs/cambios-hito-3.md").write_text("# Cambios\n", encoding="utf-8")
    assert spec_next.preparation_files(raiz, 2) == ()
    assert spec_next.preparation_files(raiz, 3) == ("docs/specs/hito-3-notas.md",)


# ── spec validar: el formato (E18) ──────────────────────────────────────────


def test_un_diff_bien_escrito_no_da_errores(raiz: Path) -> None:
    escribir_cambios(
        raiz,
        modificar_datos(1),
        cambio(
            2,
            "Añadido",
            f"{DISENO}#colas",
            dentro=f"{DISENO}#componentes",
            despues="### Colas\n\nUna cola.",
        ),
        cambio(3, "Quitado", f"{PRODUCTO}#alcance", antes=ALCANCE),
    )
    assert validate_spec(raiz, 2).ok


@pytest.mark.parametrize(
    ("texto", "dice"),
    [
        ("## Otra cosa\n", "no es un cambio"),
        ("## C1 · Cambiado\n", "no es un cambio"),
        (modificar_datos(1) + modificar_datos(1), "C1 está repetido"),
        (
            modificar_datos().replace("- **Sección:** `docs/diseno.md#datos`\n", ""),
            "falta «Sección»",
        ),
        (
            modificar_datos().replace("docs/diseno.md#datos", "docs/hitos.md#datos"),
            "«Sección» es «docs/hitos.md#datos»",
        ),
        (
            modificar_datos().replace("docs/diseno.md#datos", "docs/diseno.md"),
            "«Sección» es «docs/diseno.md»",
        ),
        (modificar_datos().replace("- **Estado:** propuesto\n", ""), "falta «Estado»"),
        (modificar_datos(estado="aprobado"), "«Estado» es «aprobado»"),
        (
            modificar_datos(dentro=f"{DISENO}#componentes"),
            "«Dentro de» solo va en un añadido",
        ),
        (cambio(1, "Modificado", f"{DISENO}#datos", antes=DATOS), "falta «Después:»"),
        (
            cambio(1, "Quitado", f"{DISENO}#datos", antes=DATOS, despues=DATOS),
            "un quitado no lleva «Después»",
        ),
        (
            cambio(1, "Añadido", f"{DISENO}#colas", antes=DATOS, despues="## Colas"),
            "un añadido no lleva «Antes»",
        ),
        (
            modificar_datos(despues="Sin encabezado."),
            "«Después» empieza por el encabezado",
        ),
        (
            cambio(1, "Añadido", f"{DISENO}#colas", despues="## Otra"),
            "el encabezado de «Después» tiene el ancla «otra»",
        ),
        (
            cambio(
                1,
                "Añadido",
                f"{DISENO}#colas",
                dentro=f"{PRODUCTO}#alcance",
                despues="### Colas",
            ),
            "«Dentro de» es",
        ),
        (modificar_datos() + "\n### Suelto\n", "está fuera de un bloque de código"),
        (
            modificar_datos().replace(
                "```markdown\n## Datos\n\nLos",
                "Texto suelto.\n```markdown\n## Datos\n\nLos",
            ),
            "«Después:» va seguido de su bloque de código",
        ),
        (
            modificar_datos().replace("Los datos nuevos.\n```", "Los datos nuevos."),
            "el bloque de «Después» no se cierra",
        ),
    ],
)
def test_un_diff_mal_escrito_da_e18(raiz: Path, texto: str, dice: str) -> None:
    escribir_cambios(raiz, texto)
    errores = e18(raiz)
    assert any(dice in e for e in errores), errores


def test_la_seccion_de_destino_tiene_que_existir(raiz: Path) -> None:
    escribir_cambios(
        raiz,
        cambio(
            1,
            "Modificado",
            f"{DISENO}#no-existe",
            antes="## No existe\n\nAlgo.",
            despues="## No existe\n\nOtra cosa.",
        ),
        cambio(2, "Quitado", f"{PRODUCTO}#tampoco", antes="## Tampoco"),
        cambio(
            3,
            "Añadido",
            f"{DISENO}#colas",
            dentro=f"{DISENO}#nada",
            despues="### Colas",
        ),
    )
    errores = e18(raiz)
    assert any(
        "C1: la sección de destino «docs/diseno.md#no-existe» no existe" in e
        for e in errores
    )
    assert any(
        "C2: la sección de destino «docs/producto.md#tampoco»" in e for e in errores
    )
    assert any(
        "C3: «Dentro de» es «docs/diseno.md#nada», que no existe" in e for e in errores
    )


def test_un_anadido_es_una_seccion_que_todavia_no_existe(raiz: Path) -> None:
    escribir_cambios(raiz, cambio(1, "Añadido", f"{DISENO}#datos", despues=DATOS))
    assert any("la sección «docs/diseno.md#datos» ya existe" in e for e in e18(raiz))


def test_un_anadido_va_mas_hondo_que_la_seccion_que_lo_contiene(raiz: Path) -> None:
    escribir_cambios(
        raiz,
        cambio(
            1,
            "Añadido",
            f"{DISENO}#colas",
            dentro=f"{DISENO}#componentes",
            despues="## Colas",
        ),
    )
    assert any("va uno de nivel 3" in e for e in e18(raiz))


@pytest.mark.parametrize(
    ("dentro", "despues", "dice"),
    [
        (None, "### Suelta\n\nAl final.", "sin «Dentro de» va al final del documento"),
        (f"{DISENO}#componentes", "#### Honda", "va uno de nivel 3"),
    ],
)
def test_un_anadido_va_justo_un_nivel_por_debajo(
    raiz: Path, dentro: str | None, despues: str, dice: str
) -> None:
    """Revisión de T-10: un añadido se colgaba de la última sección que encontrara."""
    ancla = "suelta" if dentro is None else "honda"
    escribir_cambios(
        raiz, cambio(1, "Añadido", f"{DISENO}#{ancla}", dentro=dentro, despues=despues)
    )
    assert any(dice in e for e in e18(raiz)), e18(raiz)


def test_un_modificado_no_cambia_el_nivel(raiz: Path) -> None:
    escribir_cambios(raiz, modificar_datos(despues="### Datos\n\nOtro nivel."))
    assert any("un modificado no cambia el nivel" in e for e in e18(raiz))


def test_e18_cita_el_cambio_por_su_ancla(raiz: Path) -> None:
    escribir_cambios(raiz, modificar_datos(estado="otro"))
    [error] = [e for e in validate_spec(raiz, 2).errors if e.code == "E18"]
    assert (error.file, error.path) == (CAMBIOS, "#c1--modificado")


def test_un_hito_con_diff_sin_el_fichero_da_e18(raiz: Path) -> None:
    (raiz / CAMBIOS).unlink()
    [error] = e18(raiz)
    assert "falta" in error and "spec siguiente" in error


def test_un_hito_sin_diff_con_el_fichero_da_e18(sin_diff: Path) -> None:
    escribir = sin_diff / "docs/specs/cambios-hito-1.md"
    escribir.write_text("# Cambios del hito 1\n", encoding="utf-8")
    [error] = e18(sin_diff, 1)
    assert "empezó sin diff" in error


def test_un_hito_sin_diff_y_sin_el_fichero_valida_como_antes(sin_diff: Path) -> None:
    assert validate_spec(sin_diff, 1).ok


def test_un_cambio_de_nivel_1_no_se_pierde(raiz: Path) -> None:
    """Revisión de T-10: un «# C2 · …» se saltaba sin aviso y nunca se fusionaba."""
    escribir_cambios(raiz, modificar_datos(1), "# C2 · Quitado\n")
    assert any("es de nivel 1" in e for e in e18(raiz))


def test_un_antes_de_otra_seccion_es_un_error_y_no_un_conflicto(raiz: Path) -> None:
    """Revisión de T-10: decía «está en conflicto» y pedía poner al día «Antes»."""
    escribir_cambios(raiz, modificar_datos(antes="## Riesgos\n\nTexto de «Riesgos»."))
    errores = e18(raiz)
    assert any(
        "el encabezado de «Antes» tiene el ancla «riesgos»" in e for e in errores
    )
    assert not any("conflicto" in e for e in errores)


def test_una_seccion_repetida_se_cita_con_el_ancla_que_le_da_github(raiz: Path) -> None:
    ruta = raiz / DISENO
    ruta.write_text(leer(raiz, DISENO) + "\n## Datos\n\nOtros datos.\n", "utf-8")
    escribir_cambios(
        raiz,
        cambio(
            1,
            "Modificado",
            f"{DISENO}#datos-1",
            antes="## Datos\n\nOtros datos.",
            despues="## Datos\n\nLos segundos.",
        ),
    )
    assert e18(raiz) == []
    _aprobar(raiz)
    assert leer(raiz, DISENO).endswith("## Datos\n\nLos segundos.\n")
    assert "## Datos\n\nTexto de «Datos»." in leer(raiz, DISENO)


# ── spec validar: los documentos como quedarían (E17) ───────────────────────

TABLA_VACIA = "### Pedido\n\n| Estado | Se envía |\n| --- | --- |\n| Borrador | |"
TABLA_LLENA = (
    "### Pedido\n\n| Estado | Se envía |\n| --- | --- |\n| Borrador | Enviado |"
)


def test_e17_mira_las_tablas_del_documento_fusionado(raiz: Path) -> None:
    escribir_cambios(
        raiz,
        cambio(
            1,
            "Añadido",
            f"{DISENO}#pedido",
            dentro=f"{DISENO}#componentes",
            despues=TABLA_VACIA,
        ),
    )
    errores = [e for e in validate_spec(raiz, 2).errors if e.code == "E17"]
    assert [e.file for e in errores] == [DISENO]
    assert "Pedido" not in leer(raiz, DISENO)  # el disco no cambia


def test_e17_no_se_queja_de_una_tabla_que_el_diff_arregla(raiz: Path) -> None:
    ruta = raiz / DISENO
    ruta.write_text(leer(raiz, DISENO) + "\n" + TABLA_VACIA + "\n", encoding="utf-8")
    assert [e.code for e in validate_spec(raiz, 2).errors] == ["E17"]
    escribir_cambios(
        raiz,
        cambio(
            1, "Modificado", f"{DISENO}#pedido", antes=TABLA_VACIA, despues=TABLA_LLENA
        ),
    )
    assert validate_spec(raiz, 2).ok


# ── spec validar: los enlaces de las tareas al documento fusionado (E09) ─────


def _citar(raiz: Path, enlace: str) -> None:
    """La tarea del hito 2 cita también ``enlace``."""
    ruta = raiz / "docs/specs/hito-2.tareas.yaml"
    texto = leer(raiz, "docs/specs/hito-2.tareas.yaml").replace(
        '["hito-2.md#objetivo"]', f'["hito-2.md#objetivo", "{enlace}"]'
    )
    ruta.write_text(texto, encoding="utf-8")


def _e09(raiz: Path) -> list[str]:
    return [e.message for e in validate_spec(raiz, 2).errors if e.code == "E09"]


def test_una_tarea_puede_citar_la_seccion_que_anade_el_diff(raiz: Path) -> None:
    """Revisión de T-10: E09 miraba el disco y el hito no se podía aprobar."""
    _citar(raiz, "../diseno.md#colas")
    [error] = _e09(raiz)
    assert error.startswith("el ancla «#colas» no existe en «../diseno.md»")
    escribir_cambios(
        raiz,
        cambio(
            1,
            "Añadido",
            f"{DISENO}#colas",
            dentro=f"{DISENO}#componentes",
            despues="### Colas\n\nUna cola.",
        ),
    )
    assert validate_spec(raiz, 2).ok
    assert "Colas" not in leer(raiz, DISENO)  # el disco no cambia


def test_una_tarea_no_puede_citar_la_seccion_que_quita_el_diff(raiz: Path) -> None:
    _citar(raiz, "../producto.md#alcance")
    assert validate_spec(raiz, 2).ok
    escribir_cambios(raiz, cambio(1, "Quitado", f"{PRODUCTO}#alcance", antes=ALCANCE))
    [error] = _e09(raiz)
    assert error.startswith("el ancla «#alcance» no existe en «../producto.md»")


def test_con_errores_en_el_diff_e09_mira_el_disco(raiz: Path) -> None:
    _citar(raiz, "../producto.md#alcance")
    escribir_cambios(
        raiz, cambio(1, "Quitado", f"{PRODUCTO}#alcance", antes="## Alcance\n\nOtro.")
    )
    assert e18(raiz) and not _e09(raiz)


# ── La tabla de estados del cambio (diseno.md), una celda por test ───────────


def _estados(raiz: Path) -> dict[str, str]:
    return spec_changes.states(
        {n: leer(raiz, n) for n in (DISENO, PRODUCTO)}, leer(raiz, CAMBIOS)
    )


def _cambiar_seccion(raiz: Path, texto: str = "Otro texto.") -> None:
    """Alguien cambia la sección de destino entretanto."""
    ruta = raiz / DISENO
    ruta.write_text(
        leer(raiz, DISENO).replace("Texto de «Datos».", texto), encoding="utf-8"
    )


def _aprobar(raiz: Path) -> spec_review_rounds.Approval:
    _aprobable(raiz)
    return spec_review_rounds.approve(raiz, 2, today=HOY)


def test_propuesto_se_edita_y_sigue_propuesto(raiz: Path) -> None:
    escribir_cambios(raiz, modificar_datos())
    escribir_cambios(raiz, modificar_datos(despues="## Datos\n\nOtra redacción."))
    assert _estados(raiz) == {"C1": spec_changes.PROPOSED}
    assert e18(raiz) == []


def test_propuesto_pedro_aprueba_y_se_fusiona_en_su_documento(raiz: Path) -> None:
    escribir_cambios(raiz, modificar_datos())
    aprobacion = _aprobar(raiz)
    assert aprobacion.merged == ("C1",)
    assert "## Datos\n\nLos datos nuevos.\n" in leer(raiz, DISENO)
    assert "Texto de «Datos»." not in leer(raiz, DISENO)
    assert "- **Estado:** fusionado\n" in leer(raiz, CAMBIOS)
    assert _estados(raiz) == {"C1": spec_changes.MERGED}
    assert spec_state.read(raiz).mark(2).approved == HOY.isoformat()


def test_propuesto_su_seccion_cambia_y_queda_en_conflicto(raiz: Path) -> None:
    escribir_cambios(raiz, modificar_datos())
    _cambiar_seccion(raiz)
    assert _estados(raiz) == {"C1": spec_changes.CONFLICT}
    assert any("C1: está en conflicto" in e for e in e18(raiz))


def test_conflicto_se_edita_y_vuelve_a_propuesto(raiz: Path) -> None:
    escribir_cambios(raiz, modificar_datos())
    _cambiar_seccion(raiz)
    escribir_cambios(raiz, modificar_datos(antes="## Datos\n\nOtro texto."))
    assert _estados(raiz) == {"C1": spec_changes.PROPOSED}
    assert e18(raiz) == []


def test_conflicto_no_se_aprueba_y_nada_cambia(raiz: Path) -> None:
    escribir_cambios(
        raiz,
        cambio(1, "Quitado", f"{PRODUCTO}#alcance", antes=ALCANCE),
        modificar_datos(2),
    )
    _cambiar_seccion(raiz)
    _aprobable(raiz)
    antes = _arbol(raiz)
    with pytest.raises(ReviewRefused) as rechazo:
        spec_review_rounds.approve(raiz, 2, today=HOY)
    assert any("C2: está en conflicto" in p for p in rechazo.value.problems)
    assert _arbol(raiz) == antes  # ni el C1, que no tenía conflicto


def test_conflicto_su_seccion_vuelve_a_cambiar_y_sigue_en_conflicto(
    raiz: Path,
) -> None:
    escribir_cambios(raiz, modificar_datos())
    _cambiar_seccion(raiz)
    _cambiar_seccion(raiz, "Otro texto más.")
    assert _estados(raiz) == {"C1": spec_changes.CONFLICT}


def test_fusionado_editado_no_se_vuelve_a_aplicar(raiz: Path) -> None:
    """Editar un fusionado no ocurre: lo que cambie después es otro cambio."""
    escribir_cambios(raiz, modificar_datos(estado="fusionado"))
    escribir_cambios(
        raiz, modificar_datos(estado="fusionado", despues="## Datos\n\nEditado.")
    )
    antes = leer(raiz, DISENO)
    assert _aprobar(raiz).merged == ()
    assert leer(raiz, DISENO) == antes
    assert _estados(raiz) == {"C1": spec_changes.MERGED}


def test_fusionado_pedro_aprueba_y_sigue_igual(raiz: Path) -> None:
    escribir_cambios(raiz, modificar_datos())
    _aprobar(raiz)
    despues = _arbol(raiz)
    spec_state.write(raiz, spec_state.withdraw(spec_state.read(raiz), 2))
    assert _aprobar(raiz).merged == ()
    assert {n: b for n, b in _arbol(raiz).items() if n != ESTADO} == {
        n: b for n, b in despues.items() if n != ESTADO
    }


def test_fusionado_su_seccion_cambia_y_sigue_igual(raiz: Path) -> None:
    escribir_cambios(raiz, modificar_datos())
    _aprobar(raiz)
    ruta = raiz / DISENO
    ruta.write_text(leer(raiz, DISENO).replace("Los datos nuevos.", "Otros."), "utf-8")
    assert _estados(raiz) == {"C1": spec_changes.MERGED}
    assert e18(raiz) == []


# ── spec aprobar: todo o nada ───────────────────────────────────────────────


def test_aprobar_fusiona_todos_los_cambios_en_los_dos_documentos(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    escribir_cambios(
        raiz,
        modificar_datos(1),
        cambio(2, "Quitado", f"{PRODUCTO}#alcance", antes=ALCANCE),
        cambio(
            3,
            "Añadido",
            f"{DISENO}#colas",
            dentro=f"{DISENO}#componentes",
            despues="### Colas\n\nUna cola.",
        ),
        cambio(4, "Añadido", f"{DISENO}#anexo", despues="## Anexo\n\nAl final."),
    )
    _aprobable(raiz)
    codigo, fuera, _ = _cli(capsys, raiz, "spec", "aprobar", "--json")
    assert codigo == 0
    assert json.loads(fuera)["fusionados"] == ["C1", "C2", "C3", "C4"]
    diseno = leer(raiz, DISENO)
    assert "## Alcance" not in leer(raiz, PRODUCTO)
    assert "## Restricciones" in leer(raiz, PRODUCTO)
    assert diseno.index("### Colas") < diseno.index("## Datos")
    assert diseno.index("## Componentes") < diseno.index("### Colas")
    assert diseno.endswith(
        "## Riesgos\n\nTexto de «Riesgos».\n\n## Anexo\n\nAl final.\n"
    )
    assert leer(raiz, CAMBIOS).count("- **Estado:** fusionado") == 4
    assert validate_spec(raiz, 2).ok


def test_aprobar_en_texto_dice_que_fusiono(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    escribir_cambios(raiz, modificar_datos())
    _aprobable(raiz)
    codigo, fuera, _ = _cli(capsys, raiz, "spec", "aprobar")
    assert codigo == 0
    assert f"Fusionados en producto.md y diseno.md (1): C1, desde {CAMBIOS}" in fuera


def test_un_cambio_encadenado_se_aplica_sobre_lo_que_dejo_el_anterior(
    raiz: Path,
) -> None:
    escribir_cambios(
        raiz,
        cambio(
            1,
            "Añadido",
            f"{DISENO}#colas",
            dentro=f"{DISENO}#componentes",
            despues="### Colas\n\nUna.",
        ),
        cambio(
            2,
            "Modificado",
            f"{DISENO}#colas",
            antes="### Colas\n\nUna.",
            despues="### Colas\n\nDos.",
        ),
    )
    assert _aprobar(raiz).merged == ("C1", "C2")
    assert "### Colas\n\nDos.\n" in leer(raiz, DISENO)


def test_si_falla_a_medias_los_documentos_quedan_como_estaban(
    raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    escribir_cambios(
        raiz,
        modificar_datos(1),
        cambio(2, "Quitado", f"{PRODUCTO}#alcance", antes=ALCANCE),
    )
    _aprobable(raiz)
    antes = _arbol(raiz)
    reemplazar = os.replace
    llamadas: list[str] = []

    def falla_el_segundo(origen: Path, destino: Path) -> None:
        llamadas.append(str(destino))
        if len(llamadas) == 2:
            raise OSError(28, "No space left on device")
        reemplazar(origen, destino)

    monkeypatch.setattr(spec_changes.os, "replace", falla_el_segundo)
    with pytest.raises(ReviewRefused) as rechazo:
        spec_review_rounds.approve(raiz, 2, today=HOY)
    assert len(llamadas) == 2  # el primero sí se había reemplazado
    assert "los documentos quedan como estaban" in rechazo.value.problems[0]
    assert _arbol(raiz) == antes  # sin temporales, sin marca y sin fusionar
    monkeypatch.setattr(spec_changes.os, "replace", reemplazar)
    assert spec_review_rounds.approve(raiz, 2, today=HOY).merged == ("C1", "C2")


@pytest.mark.parametrize("falla", [1, 3])
def test_la_aprobacion_y_la_fusion_van_juntas(
    raiz: Path, monkeypatch: pytest.MonkeyPatch, falla: int
) -> None:
    """Revisión de T-10: si el estado no se escribía, quedaba fusionado sin aprobar."""
    escribir_cambios(raiz, modificar_datos())
    _aprobable(raiz)
    antes = _arbol(raiz)
    reemplazar = os.replace
    llamadas: list[str] = []

    def falla_una(origen: Path, destino: Path) -> None:
        llamadas.append(Path(destino).name)
        if len(llamadas) == falla:
            raise OSError(13, "Permission denied")
        reemplazar(origen, destino)

    monkeypatch.setattr(spec_changes.os, "replace", falla_una)
    with pytest.raises(ReviewRefused):
        spec_review_rounds.approve(raiz, 2, today=HOY)
    # diseno.md, el fichero de cambios y el estado, en ese orden.
    assert (
        llamadas[-1]
        == ("diseno.md", "cambios-hito-2.md", "estado-spec.toml")[falla - 1]
    )
    assert _arbol(raiz) == antes


def test_un_documento_sin_cambios_no_se_reescribe(raiz: Path) -> None:
    """Revisión de T-10: la fusión normalizaba también los documentos sin cambios."""
    ruta = raiz / PRODUCTO
    ruta.write_bytes(leer(raiz, PRODUCTO).encode().rstrip(b"\n") + b"\n\n\n")
    producto = ruta.read_bytes()
    escribir_cambios(raiz, modificar_datos())
    assert _aprobar(raiz).merged == ("C1",)
    assert ruta.read_bytes() == producto


def test_un_hito_ya_aprobado_no_fusiona_cambios_nuevos(raiz: Path) -> None:
    """Revisión de T-10: lo propuesto después de aprobar entraba sin revisar."""
    escribir_cambios(raiz, modificar_datos(1))
    _aprobar(raiz)
    nuevo = cambio(2, "Quitado", f"{PRODUCTO}#alcance", antes=ALCANCE)
    (raiz / CAMBIOS).write_text(leer(raiz, CAMBIOS) + "\n" + nuevo, encoding="utf-8")
    antes = _arbol(raiz)
    with pytest.raises(ReviewRefused) as rechazo:
        spec_review_rounds.approve(raiz, 2, today=HOY)
    assert "ya está aprobado y C2 siguen propuestos" in rechazo.value.problems[0]
    assert _arbol(raiz) == antes


def _con_repo(raiz: Path) -> None:
    ruta = raiz / "menairos.toml"
    ruta.write_text(
        leer(raiz, "menairos.toml").replace("pendiente/ejemplo", "ejemplo/ejemplo"),
        encoding="utf-8",
    )


def test_no_se_publica_con_cambios_propuestos_despues_de_aprobar(
    raiz: Path, doble_github: FakeGitHub
) -> None:
    """Revisión de T-10: se publicaba un hito con propuestos que nunca entrarían."""
    _con_repo(raiz)
    escribir_cambios(raiz, modificar_datos(1))
    _aprobar(raiz)
    nuevo = cambio(2, "Quitado", f"{PRODUCTO}#alcance", antes=ALCANCE)
    (raiz / CAMBIOS).write_text(leer(raiz, CAMBIOS) + "\n" + nuevo, encoding="utf-8")
    assert validate_spec(raiz, 2).ok  # otra validación tiene que poder empezar
    antes = _arbol(raiz)
    resultado = publish_spec(raiz, 2)
    assert [(e["codigo"], e["fichero"]) for e in resultado.errors] == [("E18", CAMBIOS)]
    assert resultado.errors[0]["mensaje"].startswith("C2 siguen propuestos")
    assert not doble_github.calls and not resultado.created
    assert _arbol(raiz) == antes


def test_no_se_publica_un_hito_con_diff_sin_aprobar(
    raiz: Path, doble_github: FakeGitHub
) -> None:
    _con_repo(raiz)
    escribir_cambios(raiz, modificar_datos(1))
    resultado = publish_spec(raiz, 2)
    assert [e["codigo"] for e in resultado.errors] == ["E18"]
    assert not doble_github.calls


def test_un_hito_con_diff_fusionado_se_publica(
    raiz: Path, doble_github: FakeGitHub
) -> None:
    _con_repo(raiz)
    escribir_cambios(raiz, modificar_datos(1))
    _aprobar(raiz)
    resultado = publish_spec(raiz, 2)
    assert resultado.ok and resultado.created


def test_fusionar_conserva_crlf_y_bom(raiz: Path) -> None:
    ruta = raiz / DISENO
    ruta.write_bytes(
        b"\xef\xbb\xbf" + leer(raiz, DISENO).replace("\n", "\r\n").encode()
    )
    escribir_cambios(raiz, modificar_datos())
    _aprobar(raiz)
    datos = ruta.read_bytes()
    assert datos.startswith(b"\xef\xbb\xbf")
    assert b"## Datos\r\n\r\nLos datos nuevos.\r\n" in datos
    assert b"\n" not in datos.replace(b"\r\n", b"")


# ── Las fases que el diff toca ──────────────────────────────────────────────


def test_reabrir_no_marca_una_fase_que_el_diff_no_toca(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    escribir_cambios(raiz, modificar_datos())  # Datos: la fase 5
    codigo, fuera, _ = _cli(capsys, raiz, "spec", "fase", "reabrir", "5")
    assert codigo == 0 and "A revisar: 7, 8." in fuera
    estado = spec_state.read(raiz)
    assert estado.phases[6].state == spec_state.CLOSED
    assert estado.numbers(spec_state.TO_REVIEW) == (7, 8)


def test_reabrir_marca_la_fase_que_el_diff_toca(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    escribir_cambios(
        raiz,
        cambio(
            1,
            "Modificado",
            f"{DISENO}#entornos",
            antes=ENTORNOS,
            despues=ENTORNOS + " Más.",
        ),
    )
    codigo, fuera, _ = _cli(capsys, raiz, "spec", "fase", "reabrir", "4")
    assert codigo == 0 and "A revisar: 6, 7, 8." in fuera
    assert spec_state.read(raiz).phases[5].state == spec_state.CLOSED


def test_al_cerrar_la_reabierta_marca_lo_que_el_diff_toca_despues(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    assert _cli(capsys, raiz, "spec", "fase", "reabrir", "5")[0] == 0
    assert spec_state.read(raiz).phases[6].state == spec_state.CLOSED
    # El diff se escribe después de reabrir: un añadido dentro de Entornos (fase 6).
    escribir_cambios(
        raiz,
        cambio(
            1,
            "Añadido",
            f"{DISENO}#ci",
            dentro=f"{DISENO}#entornos",
            despues="### CI\n\nEl CI.",
        ),
    )
    codigo, fuera, _ = _cli(
        capsys, raiz, "spec", "fase", "cerrar", "5", "--resumen", "f5 bis"
    )
    assert codigo == 0
    assert "A revisar, porque el diff toca sus secciones: 6." in fuera
    estado = spec_state.read(raiz)
    assert (estado.phases[6].state, estado.phases[6].because) == (
        spec_state.TO_REVIEW,
        (5,),
    )
    assert estado.current == 6


def test_cerrar_sin_que_el_diff_toque_nada_no_marca_ninguna(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    assert _cli(capsys, raiz, "spec", "fase", "reabrir", "5")[0] == 0
    escribir_cambios(raiz, modificar_datos())
    codigo, fuera, _ = _cli(
        capsys, raiz, "spec", "fase", "cerrar", "5", "--resumen", "x"
    )
    assert codigo == 0 and "A revisar, porque" not in fuera
    assert spec_state.read(raiz).phases[6].state == spec_state.CLOSED


def test_las_fases_tocadas_salen_de_la_seccion_y_de_las_que_la_contienen(
    raiz: Path,
) -> None:
    escribir_cambios(
        raiz,
        cambio(
            1, "Añadido", f"{DISENO}#ci", dentro=f"{DISENO}#entornos", despues="### CI"
        ),
        cambio(2, "Quitado", f"{PRODUCTO}#alcance", antes=ALCANCE),
        modificar_datos(3, estado="fusionado"),
    )
    assert spec_phases.touched_phases(raiz, 2) == frozenset({3, 6})


def test_un_cambio_que_contiene_la_seccion_de_una_fase_la_toca(raiz: Path) -> None:
    """Revisión de T-10: solo se miraba hacia arriba, no lo que la sección contiene."""
    ruta = raiz / DISENO
    anexo = "## Anexo\n\n### Coste\n\nOtro coste."
    ruta.write_text(leer(raiz, DISENO) + "\n" + anexo + "\n", encoding="utf-8")
    escribir_cambios(raiz, cambio(1, "Quitado", f"{DISENO}#anexo", antes=anexo))
    assert spec_phases.touched_phases(raiz, 2) == frozenset({4})


def test_un_cambio_sobre_lo_que_anadio_otro_toca_su_fase(raiz: Path) -> None:
    """Revisión de T-10: se buscaba la sección en el disco, sin los cambios de antes."""
    escribir_cambios(
        raiz,
        cambio(
            1,
            "Añadido",
            f"{DISENO}#caché",
            dentro=f"{DISENO}#datos",
            despues="### Caché",
        ),
        cambio(
            2, "Añadido", f"{DISENO}#ttl", dentro=f"{DISENO}#caché", despues="#### TTL"
        ),
    )
    (_, primero), (_, segundo) = spec_changes.touched(raiz, 2)
    # Cada una, con las secciones que la contienen (hasta el título del documento).
    assert primero[:2] == ("Caché", "Datos")
    assert segundo[:3] == ("TTL", "Caché", "Datos")
    assert [t for _, t, _ in spec_changes.sections(raiz, 2)] == ["Datos", "Caché"]


def test_cerrar_una_fase_mira_sus_secciones_con_el_diff_fusionado(
    capsys: pytest.CaptureFixture[str], raiz: Path
) -> None:
    assert _cli(capsys, raiz, "spec", "fase", "reabrir", "5")[0] == 0
    riesgos = "## Riesgos\n\nTexto de «Riesgos»."
    escribir_cambios(raiz, cambio(1, "Quitado", f"{DISENO}#riesgos", antes=riesgos))
    codigo, _, error = _cli(
        capsys, raiz, "spec", "fase", "cerrar", "5", "--resumen", "x"
    )
    assert codigo == 1 and "docs/diseno.md: falta la sección «Riesgos»" in error


# ── El bucle revisa el diff y las secciones que toca ────────────────────────


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Un proyecto en git cuyo hito 1 usa el diff, con un cambio a Datos."""
    casa = tmp_path / "casa"
    casa.mkdir()
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(casa))
    raiz = proyecto(tmp_path / "ejemplo")
    for fase in range(1, 9):
        rellenar(raiz, fase)
    spec_state.write(raiz, spec_state.with_diff(spec_state.read(raiz), 1))
    (raiz / "docs/specs/cambios-hito-1.md").write_text(
        "# Cambios del hito 1\n\n" + modificar_datos(), encoding="utf-8"
    )
    crear_repo(raiz)
    return raiz


def test_el_encargo_completo_lleva_el_diff_y_las_secciones_que_toca(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(repo, capsys)
    codigo, datos = orden(repo, capsys, "siguiente")
    assert codigo == 0
    encargo = datos["encargo"]
    assert "- docs/specs/cambios-hito-1.md\n" in encargo
    assert "manda sobre esos documentos" in encargo
    assert "Secciones que toca el diff:\n- `docs/diseno.md` § Datos" in encargo
    assert spec_review.documents(1, repo)[-1] == "docs/specs/cambios-hito-1.md"
    assert "cambios-hito-1.md" not in "".join(spec_review.documents(1))


def test_la_vuelta_de_cambios_lleva_el_diff_y_el_texto_de_lo_que_toca(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(repo, capsys)
    vuelta(
        repo,
        capsys,
        revision([hallazgo(1)]),
        [suyo("V1-R-01")],
        "Arreglo de la vuelta 1.",
    )
    codigo, datos = orden(repo, capsys, "siguiente")
    assert (codigo, datos["vuelta"]) == (0, "vuelta 2")
    encargo = datos["encargo"]
    assert "## Secciones que toca el diff" in encargo
    assert (
        "### `docs/diseno.md` § Datos\n\n```\n## Datos\n\nTexto de «Datos».\n```"
        in encargo
    )


def test_el_solucionador_no_edita_los_documentos_del_diff(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from menairos import spec_solver

    assert spec_solver.editable(repo, 1) == (
        "docs/hitos.md",
        "docs/specs/hito-1.md",
        "docs/specs/hito-1.tareas.yaml",
        "docs/abiertas.md",
        "docs/specs/cambios-hito-1.md",
    )
    (repo / DISENO).write_text(leer(repo, DISENO) + "\nA mano.\n", encoding="utf-8")
    cambios = spec_solver.changes(repo, git(repo, "rev-parse", "HEAD").strip(), 1)
    assert any("no es un documento de la especificación" in p for p in cambios.problems)


def _encargo_solucionador(raiz: Path) -> str:
    from menairos import spec_solver

    hallazgo = {
        "id": "V1-R-01",
        "bloqueante": None,
        "documento": DISENO,
        "seccion": "Datos",
        "problema": "Falta algo.",
        "cambio": "Añádelo.",
        "estado": "abierto",
    }
    return spec_solver.prepare(raiz, json.dumps({"hallazgos": [hallazgo]}), 1).text


def test_el_encargo_del_solucionador_lista_los_documentos_del_diff(
    repo: Path,
) -> None:
    """Revisión de T-10: producto.md y diseno.md solo salían en la nota."""
    encargo = _encargo_solucionador(repo)
    assert (
        "Documentos que lees pero no cambias: este hito escribe sus cambios como un "
        "diff, en docs/specs/cambios-hito-1.md, con su formato (lo explica su "
        "comentario):\n- docs/producto.md\n- docs/diseno.md\n"
    ) in encargo


def test_sin_diff_el_encargo_del_solucionador_no_cambia(sin_diff: Path) -> None:
    encargo = _encargo_solucionador(sin_diff)
    assert "Documentos que lees pero no cambias" not in encargo
    assert "- docs/producto.md\n- docs/diseno.md\n" in encargo


# ── Un hito empezado sin diff, como en la v3.1.1 ────────────────────────────


def test_un_hito_sin_diff_se_aprueba_y_se_publica_como_antes(
    sin_diff: Path, doble_github: FakeGitHub
) -> None:
    ruta = sin_diff / "menairos.toml"
    ruta.write_text(
        leer(sin_diff, "menairos.toml").replace("pendiente/ejemplo", "ejemplo/ejemplo"),
        encoding="utf-8",
    )
    escribir(sin_diff, informe([hallazgo_revision(1, "resuelto")], [], ronda=2))
    antes = _arbol(sin_diff)
    aprobacion = spec_review_rounds.approve(sin_diff, 1, today=HOY)
    assert (aprobacion.new, aprobacion.merged) == (True, ())
    cambiados = {n for n, b in _arbol(sin_diff).items() if antes.get(n) != b}
    assert cambiados == {ESTADO}
    resultado = publish_spec(sin_diff, 1)
    assert resultado.ok and resultado.created
    assert not (sin_diff / "docs/specs/cambios-hito-1.md").exists()
    assert "diff_desde" not in leer(sin_diff, ESTADO)


def test_un_hito_sin_diff_al_reabrir_marca_como_antes_y_no_crea_el_fichero(
    capsys: pytest.CaptureFixture[str], sin_diff: Path
) -> None:
    codigo, fuera, _ = _cli(capsys, sin_diff, "spec", "fase", "reabrir", "5")
    assert codigo == 0 and "A revisar: 6, 7, 8." in fuera
    assert "cambios" not in fuera
    assert not list((sin_diff / "docs/specs").glob("cambios-*"))


def test_un_hito_sin_diff_reabierto_se_aprueba_y_se_publica_como_antes(
    capsys: pytest.CaptureFixture[str], sin_diff: Path, doble_github: FakeGitHub
) -> None:
    """Revisión de T-10: el camino entero tras reabrir, también con diff_desde."""
    _con_repo(sin_diff)
    estado = spec_state.read(sin_diff)
    spec_state.write(sin_diff, spec_state.with_diff(estado, 2))
    escribir(sin_diff, informe([hallazgo_revision(1, "resuelto")], [], ronda=2))
    assert spec_review_rounds.approve(sin_diff, 1, today=HOY).new
    codigo, fuera, _ = _cli(capsys, sin_diff, "spec", "fase", "reabrir", "5")
    assert codigo == 0 and "A revisar: 6, 7, 8." in fuera
    estado = spec_state.read(sin_diff)
    assert not estado.mark(1).approved
    for fase in range(5, 9):
        estado = spec_state.close(estado, fase, f"f{fase} de nuevo")
    spec_state.write(sin_diff, estado)
    antes = _arbol(sin_diff)
    aprobacion = spec_review_rounds.approve(sin_diff, 1, today=HOY)
    assert (aprobacion.new, aprobacion.merged) == (True, ())
    cambiados = {n for n, b in _arbol(sin_diff).items() if antes.get(n) != b}
    assert cambiados == {ESTADO}
    resultado = publish_spec(sin_diff, 1)
    assert resultado.ok and resultado.created
    assert not list((sin_diff / "docs/specs").glob("cambios-*"))


def test_un_hito_abierto_antes_de_diff_desde_sigue_sin_diff(
    capsys: pytest.CaptureFixture[str], sin_diff: Path
) -> None:
    """V2-R-21: el diff empieza en el siguiente hito nuevo, también al reabrir."""
    estado = spec_state.read(sin_diff)
    spec_state.write(sin_diff, spec_state.with_diff(estado, 2))
    codigo, fuera, _ = _cli(capsys, sin_diff, "spec", "fase", "reabrir", "5")
    assert codigo == 0 and "A revisar: 6, 7, 8." in fuera
    assert not list((sin_diff / "docs/specs").glob("cambios-*"))
    assert validate_spec(sin_diff, 1).ok
