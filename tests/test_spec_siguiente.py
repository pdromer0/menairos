"""Tests de `menairos spec siguiente` (T-17, hito-0.md 4.2 `--siguiente`).

Cada test parte de un proyecto con el hito 1 especificado (`ayuda_spec`), le pone un
informe de cierre y llama a la CLI como la llamaría `/crear-spec --siguiente`. El
informe sale de `render_report` (lo que escribe `menairos informe`) y se marca como
lo haría Pedro, con sus espacios. Datos sintéticos.
"""

import json
from collections.abc import Mapping
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from ayuda_spec import TAREAS, proyecto, rellenar

from menairos import spec_next, spec_state, templates
from menairos.cli import main
from menairos.milestone_metrics import Metrics
from menairos.milestone_report import (
    Check,
    DecisionsSummary,
    MarkedDecision,
    MilestoneReport,
    render_report,
)

ESTADO = ".menairos/estado-spec.toml"
DIA = date(2026, 12, 1)
LECCION = "Una lección sobre el método que no debe llegar al hito siguiente."


def _decision(id_: str) -> MarkedDecision:
    return MarkedDecision(
        id=id_,
        task=id_[:4],
        decision=f"Decisión de {id_}",
        reason="Un motivo",
        alternatives=("Otra opción",),
        reversibility="costosa",
        impact="alto",
        decided_by="agente",
        verdict="pendiente",
    )


def _informe(hito: int = 1) -> str:
    """El informe tal como sale de `menairos informe`, sin marcar."""
    decisiones = DecisionsSummary(
        3, 1, 2, (_decision("T-01-D1"), _decision("T-02-D1"), _decision("T-03-D1"))
    )
    comprobaciones = (
        Check(10, "✅ La orden funciona — `uv run pytest`", "uv run pytest", True),
        Check(11, "👁 Se ve bien en el portátil", None, None),
    )
    informe = MilestoneReport(
        hito,
        f"docs/specs/hito-{hito}/informe.md",
        decisiones,
        comprobaciones,
        Metrics((), 0),
        (),
        (),
        (),
    )
    return render_report(informe)


def _marcar(
    texto: str,
    *,
    version: str = "0.1.0",
    veredictos: dict[str, str] | None = None,
    fallo: str | None = None,
    leccion: str | None = LECCION,
) -> str:
    """Lo que hace Pedro al marcar el informe."""
    texto = texto.replace("Versión: pendiente", f"Versión:  {version}")
    por_defecto = {"T-01-D1": "aceptada", "T-02-D1": "corregir", "T-03-D1": "aceptada"}
    for id_, veredicto in (veredictos or por_defecto).items():
        antes = f"### {id_}\n"
        cabeza, resto = texto.split(antes, 1)
        resto = resto.replace("Veredicto: pendiente", f"Veredicto: {veredicto}", 1)
        texto = cabeza + antes + resto
    if fallo is None:
        texto = texto.replace("- [ ] 👁", "- [x] 👁")
    else:
        texto = texto.replace(
            "- [ ] 👁 Se ve bien en el portátil",
            f"- [!] 👁 Se ve bien en el portátil — fallo: {fallo}",
        )
    if leccion is not None:
        texto = texto.replace("\nNinguna.\n", f"\n- {leccion}\n")
    return texto


def _escribir_informe(raiz: Path, texto: str, hito: int = 1) -> None:
    ruta = raiz / "docs/specs" / f"hito-{hito}" / "informe.md"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")


def _cli(
    capsys: pytest.CaptureFixture[str], raiz: Path, *argumentos: str
) -> tuple[int, str, str]:
    codigo = main([*argumentos, "--raiz", str(raiz)])
    fuera = capsys.readouterr()
    return codigo, fuera.out, fuera.err


def _siguiente(
    capsys: pytest.CaptureFixture[str], raiz: Path, *extra: str
) -> tuple[int, dict[str, Any], str]:
    codigo, fuera, error = _cli(capsys, raiz, "spec", "siguiente", "--json", *extra)
    return codigo, json.loads(fuera) if fuera else {}, error


def _cerrar(capsys: pytest.CaptureFixture[str], raiz: Path, fase: int) -> int:
    argumentos = ["spec", "fase", "cerrar", str(fase), "--resumen", f"f{fase}"]
    return _cli(capsys, raiz, *argumentos)[0]


def _arbol(raiz: Path) -> dict[str, bytes]:
    return {
        p.relative_to(raiz).as_posix(): p.read_bytes()
        for p in sorted(raiz.rglob("*"))
        if p.is_file()
    }


@pytest.fixture
def hito1(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """Un proyecto con el hito 1 especificado, con sus ocho fases cerradas."""
    raiz = proyecto(tmp_path / "ejemplo")
    for fase in range(1, 9):
        rellenar(raiz, fase)
        assert _cerrar(capsys, raiz, fase) == 0
    capsys.readouterr()
    return raiz


@pytest.fixture
def cerrado(hito1: Path) -> Path:
    """El mismo, con el informe del hito 1 marcado por Pedro."""
    _escribir_informe(hito1, _marcar(_informe()))
    return hito1


def _hito2_en_hitos(raiz: Path) -> None:
    """La fase 7 del hito 2: su sección en hitos.md."""
    hitos = raiz / "docs/hitos.md"
    texto = hitos.read_text(encoding="utf-8")
    if "## Hito 2 " not in texto:
        hitos.write_text(texto + "\n## Hito 2 — Otro\n\nEl siguiente.\n", "utf-8")


def _hito2_escrito(raiz: Path) -> None:
    _hito2_en_hitos(raiz)
    (raiz / "docs/specs/hito-2.md").write_text(
        "# Hito 2 — Otro\n\n## Objetivo\n\nAlgo más.\n\n"
        "## Validación funcional\n\n- ✅ Funciona — `uv run pytest`\n",
        encoding="utf-8",
    )
    tareas = TAREAS.replace("hito: 1", "hito: 2").replace("hito-1.md", "hito-2.md")
    (raiz / "docs/specs/hito-2.tareas.yaml").write_text(tareas, encoding="utf-8")


# ── Lo que hace ─────────────────────────────────────────────────────────────


def test_abre_el_hito_2_reabriendo_la_7_y_dejando_la_8_a_revisar(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    codigo, datos, error = _siguiente(capsys, cerrado)
    assert (codigo, error) == (0, "")
    assert datos["ok"] is True
    assert (datos["hito"], datos["siguiente"], datos["version"]) == (1, 2, "0.1.0")
    assert (datos["cambiado"], datos["estado_creado"]) == (True, False)
    assert datos["fase_actual"] == 7
    estado = spec_state.read(cerrado)
    assert estado.milestone == 2
    assert estado.numbers(spec_state.CLOSED) == (1, 2, 3, 4, 5, 6)
    assert estado.numbers(spec_state.PENDING) == (7,)
    assert estado.phases[8].state == spec_state.TO_REVIEW
    assert estado.phases[8].because == (7,)
    assert estado.phases[7].previous_summary == "f7"


def test_crea_el_documento_y_las_tareas_del_hito_2_desde_las_plantillas(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    _, datos, _ = _siguiente(capsys, cerrado)
    assert datos["ficheros"] == [
        "docs/specs/hito-2.md",
        "docs/specs/hito-2.tareas.yaml",
        "docs/specs/cambios-hito-2.md",
    ]
    assert datos["cambios"] == "docs/specs/cambios-hito-2.md"
    cambios = (cerrado / "docs/specs/cambios-hito-2.md").read_text(encoding="utf-8")
    assert cambios.startswith("# Cambios del hito 2\n")
    documento = (cerrado / "docs/specs/hito-2.md").read_text(encoding="utf-8")
    assert documento.startswith(f"# Hito 2 — {spec_next.MILESTONE_TITLE}\n")
    tareas = (cerrado / "docs/specs/hito-2.tareas.yaml").read_text(encoding="utf-8")
    assert "hito: 2\n" in tareas
    assert f'titulo: "{spec_next.MILESTONE_TITLE}"' in tareas


def test_no_toca_lo_del_hito_1_ni_hace_commits(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    antes = _arbol(cerrado)
    _siguiente(capsys, cerrado)
    despues = _arbol(cerrado)
    cambiados = {n for n in antes if antes[n] != despues[n]}
    assert cambiados == {ESTADO}
    assert set(despues) - set(antes) == {
        "docs/specs/hito-2.md",
        "docs/specs/hito-2.tareas.yaml",
        "docs/specs/cambios-hito-2.md",
    }
    assert not (cerrado / ".git").exists()  # el proyecto de prueba no usa git


def test_da_las_decisiones_a_corregir_y_los_fallos(
    capsys: pytest.CaptureFixture[str], hito1: Path
) -> None:
    _escribir_informe(hito1, _marcar(_informe(), fallo="no abre el fichero"))
    codigo, datos, _ = _siguiente(capsys, hito1)
    assert codigo == 0
    assert datos["corregir"] == ["T-02-D1"]
    assert len(datos["fallos"]) == 1 and "no abre el fichero" in datos["fallos"][0]
    [aviso] = datos["avisos"]
    assert "1 fallo funcional" in aviso and "mini-hito de corrección 1.1" in aviso


def test_sin_fallos_no_avisa(capsys: pytest.CaptureFixture[str], cerrado: Path) -> None:
    _, datos, _ = _siguiente(capsys, cerrado)
    assert (datos["avisos"], datos["fallos"]) == ([], [])


def test_los_fallos_avisan_pero_no_impiden_abrir_el_hito(
    capsys: pytest.CaptureFixture[str], hito1: Path
) -> None:
    _escribir_informe(hito1, _marcar(_informe(), fallo="mal"))
    codigo, datos, _ = _siguiente(capsys, hito1)
    assert (codigo, datos["cambiado"]) == (0, True)
    assert spec_state.read(hito1).milestone == 2


def test_las_lecciones_del_metodo_no_salen(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    codigo, fuera, error = _cli(capsys, cerrado, "spec", "siguiente", "--json")
    assert codigo == 0 and LECCION not in fuera + error
    assert "lecci" not in json.dumps(json.loads(fuera), ensure_ascii=False).lower()
    _, texto, _ = _cli(capsys, cerrado, "spec", "siguiente")
    assert LECCION not in texto


def test_la_salida_en_texto_dice_que_hizo_y_que_sigue(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    codigo, fuera, error = _cli(capsys, cerrado, "spec", "siguiente")
    assert (codigo, error) == (0, "")
    assert "spec siguiente · hito 2, tras el cierre del hito 1 (versión 0.1.0)" in fuera
    assert "Fase 7 · Hitos reabierta; la 8 queda a revisar." in fuera
    assert "Creado docs/specs/hito-2.md." in fuera
    assert "«corregir» del informe (1): T-02-D1" in fuera
    assert "Sigue la fase 7 · Hitos." in fuera
    assert "No hace commits" in fuera


# ── La preparación del hito siguiente (T-02 del H1) ─────────────────────────


def _preparacion(raiz: Path, *nombres: str) -> None:
    for nombre in nombres:
        (raiz / "docs/specs" / nombre).write_text(f"# {nombre}\n", encoding="utf-8")


def test_sin_ficheros_de_preparacion_la_lista_sale_vacia(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    _, datos, _ = _siguiente(capsys, cerrado)
    assert datos["preparacion"] == []


def test_lista_los_hito_n_mas_1_con_su_nombre_y_en_orden(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    _preparacion(cerrado, "hito-2-preparacion.md", "hito-2-notas.md", "hito-2-a.md")
    codigo, datos, _ = _siguiente(capsys, cerrado)
    assert codigo == 0
    assert datos["preparacion"] == [
        "docs/specs/hito-2-a.md",
        "docs/specs/hito-2-notas.md",
        "docs/specs/hito-2-preparacion.md",
    ]


def test_no_lista_lo_que_no_es_la_preparacion_del_hito_siguiente(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    """Ni el documento ni las tareas, ni otro hito (`hito-20-…` no es del 2), ni
    otra extensión, ni un nombre vacío, ni una carpeta, ni un enlace."""
    _preparacion(
        cerrado,
        "hito-1-notas.md",
        "hito-3-notas.md",
        "hito-20-notas.md",
        "hito-2-notas.txt",
        "hito-2-.md",
        "hito-2.notas.md",
        "revision-hito-2.md",
        "hito-2-buena.md",
    )
    (cerrado / "docs/specs/hito-2-carpeta.md").mkdir()
    (cerrado / "docs/specs/hito-2-enlace.md").symlink_to("hito-2-buena.md")
    _, datos, _ = _siguiente(capsys, cerrado)
    assert datos["preparacion"] == ["docs/specs/hito-2-buena.md"]


def test_repetirla_con_el_hito_abierto_sigue_listando_la_preparacion(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    _siguiente(capsys, cerrado)
    _preparacion(cerrado, "hito-2-notas.md")
    antes = _arbol(cerrado)
    codigo, datos, _ = _siguiente(capsys, cerrado)
    assert (codigo, datos["cambiado"]) == (0, False)
    assert datos["preparacion"] == ["docs/specs/hito-2-notas.md"]
    assert _arbol(cerrado) == antes


def test_leer_la_preparacion_no_escribe_nada_mas(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    _preparacion(cerrado, "hito-2-notas.md")
    antes = _arbol(cerrado)
    _siguiente(capsys, cerrado)
    despues = _arbol(cerrado)
    assert despues["docs/specs/hito-2-notas.md"] == antes["docs/specs/hito-2-notas.md"]
    assert set(despues) - set(antes) == {
        "docs/specs/hito-2.md",
        "docs/specs/hito-2.tareas.yaml",
        "docs/specs/cambios-hito-2.md",
    }


def test_la_salida_en_texto_enseña_la_preparacion(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    _preparacion(cerrado, "hito-2-notas.md")
    _, fuera, _ = _cli(capsys, cerrado, "spec", "siguiente")
    assert "Preparación del hito 2 (1): docs/specs/hito-2-notas.md." in fuera


def test_sin_preparacion_la_salida_en_texto_no_la_menciona(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    _, fuera, _ = _cli(capsys, cerrado, "spec", "siguiente")
    assert "Preparación" not in fuera


def test_con_errores_no_hay_nada_que_leer_y_no_se_escribe(
    capsys: pytest.CaptureFixture[str], hito1: Path
) -> None:
    _preparacion(hito1, "hito-2-notas.md")
    antes = _arbol(hito1)
    codigo, datos, _ = _siguiente(capsys, hito1)
    assert codigo == 1 and datos["ok"] is False
    assert _arbol(hito1) == antes


# ── Repetirla ───────────────────────────────────────────────────────────────


def test_repetirla_no_cambia_nada_y_repite_lo_que_hay_que_decidir(
    capsys: pytest.CaptureFixture[str], hito1: Path
) -> None:
    _escribir_informe(hito1, _marcar(_informe(), fallo="mal"))
    _siguiente(capsys, hito1)
    antes = _arbol(hito1)
    codigo, datos, _ = _siguiente(capsys, hito1)
    assert (codigo, datos["cambiado"], datos["ficheros"]) == (0, False, [])
    assert datos["corregir"] == ["T-02-D1"] and len(datos["avisos"]) == 1
    assert _arbol(hito1) == antes


def test_repetirla_con_las_fases_ya_cerradas_no_las_reabre(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    _siguiente(capsys, cerrado)
    _hito2_escrito(cerrado)
    assert _cerrar(capsys, cerrado, 7) == 0 and _cerrar(capsys, cerrado, 8) == 0
    antes = _arbol(cerrado)
    codigo, datos, _ = _siguiente(capsys, cerrado)
    assert (codigo, datos["cambiado"], datos["fase_actual"]) == (0, False, 9)
    assert _arbol(cerrado) == antes


def test_repetirla_vuelve_a_crear_un_documento_que_falta_sin_tocar_el_estado(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    """Revisión de T-17: con el hito ya abierto, repetir no recreaba lo borrado."""
    _siguiente(capsys, cerrado)
    (cerrado / "docs/specs/hito-2.tareas.yaml").unlink()
    estado = (cerrado / ESTADO).read_bytes()
    codigo, datos, _ = _siguiente(capsys, cerrado)
    assert (codigo, datos["cambiado"]) == (0, True)
    assert datos["ficheros"] == ["docs/specs/hito-2.tareas.yaml"]
    assert (cerrado / "docs/specs/hito-2.tareas.yaml").is_file()
    assert (cerrado / ESTADO).read_bytes() == estado
    (cerrado / "docs/specs/hito-2.md").unlink()
    codigo, fuera, _ = _cli(capsys, cerrado, "spec", "siguiente")
    assert codigo == 0 and "sin reabrir ninguna fase" in fuera
    assert "Creado docs/specs/hito-2.md." in fuera and "reabierta" not in fuera


def test_repetirla_en_un_hito_abierto_sin_diff_no_lo_empieza(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    """T-10 (V2-R-21): un hito que se abrió sin diff (con la v3.1.1) sigue sin él."""
    _siguiente(capsys, cerrado)
    estado = spec_state.read(cerrado)
    spec_state.write(cerrado, replace(estado, diff_from=None))
    (cerrado / "docs/specs/cambios-hito-2.md").unlink()
    codigo, datos, _ = _siguiente(capsys, cerrado)
    assert (codigo, datos["cambiado"], datos["cambios"]) == (0, False, None)
    assert spec_state.read(cerrado).diff_from is None
    assert not (cerrado / "docs/specs/cambios-hito-2.md").exists()


def test_repetir_en_texto_dice_que_ya_estaba_abierto(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    _siguiente(capsys, cerrado)
    codigo, fuera, _ = _cli(capsys, cerrado, "spec", "siguiente")
    assert codigo == 0 and "El hito 2 ya estaba abierto: no cambia nada." in fuera


def test_un_corte_tras_los_ficheros_se_completa_al_repetir(
    capsys: pytest.CaptureFixture[str],
    cerrado: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    escribir = spec_state.write

    def falla(*_: object) -> None:
        raise spec_state.StateError("no se puede escribir el estado")

    monkeypatch.setattr(spec_state, "write", falla)
    codigo, _, error = _cli(capsys, cerrado, "spec", "siguiente")
    assert codigo == 2 and "no se puede escribir el estado" in error
    assert spec_state.read(cerrado).milestone is None  # el estado va al final
    monkeypatch.setattr(spec_state, "write", escribir)
    codigo, datos, _ = _siguiente(capsys, cerrado)
    assert codigo == 0 and datos["cambiado"] is True
    assert spec_state.read(cerrado).milestone == 2


def test_si_fallan_los_ficheros_el_estado_no_se_escribe_y_repetir_lo_completa(
    capsys: pytest.CaptureFixture[str],
    cerrado: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """El estado va al final: con él escrito, repetir daría «ya abierto» y los
    ficheros que faltan no se crearían nunca."""
    renderizar = templates.render

    def falla_el_segundo(nombre: str, valores: Mapping[str, object]) -> str:
        if nombre == "hito-N.tareas.yaml":
            raise OSError(5, "Input/output error")
        return renderizar(nombre, valores)

    monkeypatch.setattr(templates, "render", falla_el_segundo)
    codigo, _, error = _cli(capsys, cerrado, "spec", "siguiente")
    assert codigo == 2 and "Input/output error" in error
    assert spec_state.read(cerrado).milestone is None
    assert (cerrado / "docs/specs/hito-2.md").is_file()
    monkeypatch.setattr(templates, "render", renderizar)
    codigo, datos, _ = _siguiente(capsys, cerrado)
    assert (codigo, datos["cambiado"]) == (0, True)
    assert datos["ficheros"] == [
        "docs/specs/hito-2.tareas.yaml",
        "docs/specs/cambios-hito-2.md",
    ]
    assert spec_state.read(cerrado).milestone == 2


# ── Sin estado de /crear-spec ───────────────────────────────────────────────


def test_sin_estado_lo_crea_con_las_fases_1_a_6_cerradas_y_lo_dice(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    (cerrado / ESTADO).unlink()
    codigo, fuera, _ = _cli(capsys, cerrado, "spec", "siguiente")
    assert codigo == 0
    assert "No había .menairos/estado-spec.toml: creado" in fuera
    assert "«anteriores al estado»" in fuera
    estado = spec_state.read(cerrado)
    assert estado.numbers(spec_state.CLOSED) == (1, 2, 3, 4, 5, 6)
    assert all(estado.phases[n].summary == "anteriores al estado" for n in range(1, 7))
    assert estado.phases[7].previous_summary == "anteriores al estado"
    assert (estado.current, estado.milestone) == (7, 2)
    assert estado.phases[8].state == spec_state.TO_REVIEW


def test_sin_estado_el_json_dice_que_lo_creo(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    (cerrado / ESTADO).unlink()
    _, datos, _ = _siguiente(capsys, cerrado)
    assert datos["estado_creado"] is True
    _, datos, _ = _siguiente(capsys, cerrado)
    assert (datos["estado_creado"], datos["cambiado"]) == (False, False)


# ── El hito siguiente se especifica de verdad ───────────────────────────────


def test_recorre_solo_las_fases_7_y_8_y_deja_el_hito_2_validable(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    _siguiente(capsys, cerrado)
    _hito2_en_hitos(cerrado)
    assert _cerrar(capsys, cerrado, 7) == 0
    codigo, _, error = _cli(
        capsys, cerrado, "spec", "fase", "cerrar", "8", "--resumen", "x"
    )
    assert codigo == 1  # el hito 2 sigue siendo el esqueleto
    assert "hito-2.tareas.yaml" in error and "hito-1" not in error
    assert "hito-2.md: la sección «Objetivo»" in error
    _hito2_escrito(cerrado)
    assert _cerrar(capsys, cerrado, 8) == 0
    _, fuera, _ = _cli(capsys, cerrado, "spec", "estado", "--json")
    estado = json.loads(fuera)
    assert (estado["completa"], estado["hito_actual"]) == (True, 2)
    codigo, fuera, _ = _cli(capsys, cerrado, "spec", "validar")
    assert codigo == 0 and "hito 2" in fuera.lower()


def test_la_fase_7_del_hito_2_no_se_cierra_sin_su_seccion_en_hitos(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    """Revisión de T-17: la sección del hito 1 bastaba para cerrar la 7 del 2."""
    _siguiente(capsys, cerrado)
    codigo, _, error = _cli(
        capsys, cerrado, "spec", "fase", "cerrar", "7", "--resumen", "x"
    )
    assert codigo == 1
    assert "docs/hitos.md: falta la sección «## Hito 2 — …»" in error
    _hito2_en_hitos(cerrado)
    assert _cerrar(capsys, cerrado, 7) == 0


def test_la_fase_8_del_hito_2_no_se_cierra_con_lo_del_hito_1(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    _siguiente(capsys, cerrado)
    _hito2_en_hitos(cerrado)
    assert _cerrar(capsys, cerrado, 7) == 0
    (cerrado / "docs/specs/hito-2.md").write_text(
        (cerrado / "docs/specs/hito-1.md").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    assert _cerrar(capsys, cerrado, 8) == 1  # su YAML sigue sin tareas (E02)


def test_reabrir_la_5_en_el_hito_2_no_pierde_la_aprobacion_del_hito_1(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    ruta = cerrado / ESTADO
    estado = spec_state.approve(spec_state.read(cerrado), 1, DIA)
    spec_state.write(cerrado, estado)
    _siguiente(capsys, cerrado)
    codigo, fuera, _ = _cli(
        capsys, cerrado, "spec", "fase", "reabrir", "5", "--motivo", "otra arquitectura"
    )
    # El hito 2 usa el diff (T-10) y el diff, vacío, no toca la 6.
    assert codigo == 0 and "A revisar: 8." in fuera
    assert "anulada" not in fuera
    estado = spec_state.read(cerrado)
    assert (estado.current, estado.milestone) == (5, 2)
    assert estado.phases[6].state == spec_state.CLOSED
    assert estado.numbers(spec_state.PENDING) == (5, 7)
    assert estado.phases[8].because == (5, 7)
    assert estado.mark(1).approved == "2026-12-01"
    assert 'aprobado = "2026-12-01"' in ruta.read_text(encoding="utf-8")


@pytest.mark.parametrize("fase", [4, 5, 6])
def test_se_pueden_reabrir_la_4_la_5_y_la_6(
    capsys: pytest.CaptureFixture[str], cerrado: Path, fase: int
) -> None:
    _siguiente(capsys, cerrado)
    assert _cli(capsys, cerrado, "spec", "fase", "reabrir", str(fase))[0] == 0
    assert spec_state.read(cerrado).current == fase


def test_spec_estado_dice_que_hito_se_especifica(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    _, fuera, _ = _cli(capsys, cerrado, "spec", "estado", "--json")
    assert json.loads(fuera)["hito_actual"] is None
    _siguiente(capsys, cerrado)
    _, fuera, _ = _cli(capsys, cerrado, "spec", "estado", "--json")
    assert json.loads(fuera)["hito_actual"] == 2
    _, texto, _ = _cli(capsys, cerrado, "spec", "estado")
    assert "Especificando el hito 2." in texto


# ── Qué informe cuenta como cerrado ─────────────────────────────────────────


@pytest.mark.parametrize(
    "version", ["0.1.0", "v0.1.0", "1.2.3", "10.20.30", "v0.0.1", "3.0.0"]
)
def test_una_version_x_y_z_cierra_el_hito(
    capsys: pytest.CaptureFixture[str], hito1: Path, version: str
) -> None:
    _escribir_informe(hito1, _marcar(_informe(), version=version))
    codigo, datos, _ = _siguiente(capsys, hito1)
    assert codigo == 0 and datos["version"] == version.removeprefix("v")


@pytest.mark.parametrize(
    "version",
    ["pendiente", "", "pronto", "1.0", "1.0.0-rc1", "01.0.0", "1.0.0.0", "v v1.0.0"],
)
def test_sin_una_version_valida_el_hito_no_esta_cerrado(
    capsys: pytest.CaptureFixture[str], hito1: Path, version: str
) -> None:
    _escribir_informe(hito1, _marcar(_informe(), version=version))
    antes = _arbol(hito1)
    codigo, datos, _ = _siguiente(capsys, hito1)
    assert codigo == 1 and datos["ok"] is False
    assert "el hito 1 no está cerrado" in datos["errores"][0]
    assert _arbol(hito1) == antes


def test_el_informe_sin_marcar_no_cierra_el_hito(
    capsys: pytest.CaptureFixture[str], hito1: Path
) -> None:
    _escribir_informe(hito1, _informe())
    codigo, fuera, error = _cli(capsys, hito1, "spec", "siguiente")
    assert (codigo, fuera) == (1, "")
    assert "todavía no se puede" in error and "la versión sigue pendiente" in error
    assert "git pull" in error


def test_una_version_repetida_o_en_un_bloque_de_codigo_no_vale(
    capsys: pytest.CaptureFixture[str], hito1: Path
) -> None:
    repetida = _marcar(_informe(), version="1.0.0").replace(
        "\n## ", "\nVersión: 2.0.0\n\n## ", 1
    )
    _escribir_informe(hito1, repetida)
    assert _siguiente(capsys, hito1)[0] == 1
    en_codigo = _informe().replace(
        "Versión: pendiente", "```\nVersión: 1.0.0\n```\n\nVersión: pendiente"
    )
    _escribir_informe(hito1, en_codigo)
    assert _siguiente(capsys, hito1)[0] == 1


def test_sin_ningun_informe_no_se_puede(
    capsys: pytest.CaptureFixture[str], hito1: Path
) -> None:
    codigo, datos, _ = _siguiente(capsys, hito1)
    assert codigo == 1
    assert "no hay ningún informe de cierre" in datos["errores"][0]
    assert spec_state.read(hito1).milestone is None


def test_con_hito_pide_el_informe_de_ese_hito(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    codigo, datos, _ = _siguiente(capsys, cerrado, "--hito", "3")
    assert codigo == 1
    assert "el hito 3 no tiene informe de cierre" in datos["errores"][0]
    assert spec_state.read(cerrado).milestone is None


def test_por_defecto_sigue_al_mayor_hito_con_informe(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    _siguiente(capsys, cerrado)
    _escribir_informe(cerrado, _marcar(_informe(2), version="0.2.0"), hito=2)
    _, datos, _ = _siguiente(capsys, cerrado)
    assert (datos["hito"], datos["siguiente"], datos["cambiado"]) == (2, 3, True)
    assert spec_state.read(cerrado).milestone == 3


def test_con_el_informe_del_hito_2_sin_marcar_no_abre_el_3(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    _siguiente(capsys, cerrado)
    _escribir_informe(cerrado, _informe(2), hito=2)
    codigo, datos, _ = _siguiente(capsys, cerrado)
    assert codigo == 1 and "el hito 2 no está cerrado" in datos["errores"][0]
    assert spec_state.read(cerrado).milestone == 2


def test_el_hito_0_cerrado_abre_el_1(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    raiz = proyecto(tmp_path / "ejemplo")
    _escribir_informe(raiz, _marcar(_informe(0), version="0.1.0"), hito=0)
    codigo, datos, _ = _siguiente(capsys, raiz)
    assert (codigo, datos["siguiente"], datos["ficheros"]) == (0, 1, [])
    assert spec_state.read(raiz).milestone == 1


def test_el_hito_1_a_medias_sin_hito_actual_no_se_reabre_al_cerrar_el_0(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Revisión de T-17: sin hito_actual, las fases ya hablan del hito 1."""
    raiz = proyecto(tmp_path / "ejemplo")
    for fase in range(1, 8):
        rellenar(raiz, fase)
        assert _cerrar(capsys, raiz, fase) == 0
    _escribir_informe(raiz, _marcar(_informe(0), version="0.1.0"), hito=0)
    codigo, datos, _ = _siguiente(capsys, raiz)
    assert (codigo, datos["siguiente"], datos["fase_actual"]) == (0, 1, 8)
    estado = spec_state.read(raiz)
    assert estado.milestone == 1
    assert estado.numbers(spec_state.CLOSED) == (1, 2, 3, 4, 5, 6, 7)
    assert estado.phases[7].summary == "f7"


def test_el_hito_1_aprobado_sin_hito_actual_no_se_reabre(
    capsys: pytest.CaptureFixture[str], hito1: Path
) -> None:
    spec_state.write(hito1, spec_state.approve(spec_state.read(hito1), 1, DIA))
    _escribir_informe(hito1, _marcar(_informe(0), version="0.1.0"), hito=0)
    antes = _arbol(hito1)
    codigo, datos, _ = _siguiente(capsys, hito1, "--hito", "0")
    assert codigo == 1 and "el hito 1 ya está aprobado" in datos["errores"][0]
    assert _arbol(hito1) == antes


# ── Lo que lee del informe ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("veredictos", "esperadas"),
    [
        (
            {"T-01-D1": "corregir", "T-02-D1": "corregir", "T-03-D1": "corregir"},
            ["T-01-D1", "T-02-D1", "T-03-D1"],
        ),
        ({"T-01-D1": "aceptada", "T-02-D1": "elevar-a-adr", "T-03-D1": "aceptada"}, []),
        (
            {"T-01-D1": "aceptada", "T-02-D1": "aceptada", "T-03-D1": "corregir"},
            ["T-03-D1"],
        ),
    ],
)
def test_corregir_son_las_decisiones_con_ese_veredicto_en_orden(
    capsys: pytest.CaptureFixture[str],
    hito1: Path,
    veredictos: dict[str, str],
    esperadas: list[str],
) -> None:
    _escribir_informe(hito1, _marcar(_informe(), veredictos=veredictos))
    _, datos, _ = _siguiente(capsys, hito1)
    assert datos["corregir"] == esperadas


def test_un_veredicto_citado_o_en_codigo_no_cuenta(
    capsys: pytest.CaptureFixture[str], hito1: Path
) -> None:
    texto = _marcar(
        _informe(),
        veredictos={
            "T-01-D1": "aceptada",
            "T-02-D1": "aceptada",
            "T-03-D1": "aceptada",
        },
    )
    texto = texto.replace(
        "### T-01-D1\n",
        "### T-01-D1\n\n> Veredicto: corregir\n\n```\nVeredicto: corregir\n```\n",
        1,
    )
    _escribir_informe(hito1, texto)
    _, datos, _ = _siguiente(capsys, hito1)
    assert datos["corregir"] == []


def test_un_fallo_dentro_de_codigo_o_citado_no_cuenta(
    capsys: pytest.CaptureFixture[str], hito1: Path
) -> None:
    texto = _marcar(_informe()).replace(
        "- [x] 👁 Se ve bien en el portátil",
        "- [x] 👁 Se ve bien en el portátil\n\n```\n- [!] 👁 falso\n```",
        1,
    )
    _escribir_informe(hito1, texto)
    _, datos, _ = _siguiente(capsys, hito1)
    assert datos["fallos"] == []


def test_un_informe_sin_decisiones_ni_fallos_sale_vacio(
    capsys: pytest.CaptureFixture[str], hito1: Path
) -> None:
    texto = (
        "# Informe del hito 1\n\nVersión: 1.0.0\n\n## Decisiones marcadas\n\n"
        "Ninguna decisión marcada.\n\n## Validación funcional\n\n- [x] 👁 Va\n\n"
        "## Lecciones del método\n\nNinguna.\n"
    )
    _escribir_informe(hito1, texto)
    codigo, datos, _ = _siguiente(capsys, hito1)
    assert (codigo, datos["corregir"], datos["fallos"]) == (0, [], [])


# ── Lo que no hace ──────────────────────────────────────────────────────────


def test_no_sobrescribe_un_documento_que_ya_existe(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    (cerrado / "docs/specs/hito-2.md").write_text(
        "# Hito 2 — Escrito a mano\n", encoding="utf-8"
    )
    _, datos, _ = _siguiente(capsys, cerrado)
    assert datos["ficheros"] == [
        "docs/specs/hito-2.tareas.yaml",
        "docs/specs/cambios-hito-2.md",
    ]
    assert (cerrado / "docs/specs/hito-2.md").read_text(encoding="utf-8") == (
        "# Hito 2 — Escrito a mano\n"
    )


def test_no_baja_de_hito(capsys: pytest.CaptureFixture[str], cerrado: Path) -> None:
    _siguiente(capsys, cerrado)
    _escribir_informe(cerrado, _marcar(_informe(2), version="0.2.0"), hito=2)
    _siguiente(capsys, cerrado)  # abre el 3
    antes = _arbol(cerrado)
    codigo, datos, _ = _siguiente(capsys, cerrado, "--hito", "1")
    assert codigo == 1
    assert "el estado ya especifica el hito 3, posterior al 2" in datos["errores"][0]
    assert _arbol(cerrado) == antes


@pytest.mark.parametrize("marca", ["aprobado", "publicado"])
def test_no_reabre_un_hito_ya_aprobado_o_publicado(
    capsys: pytest.CaptureFixture[str], cerrado: Path, marca: str
) -> None:
    estado = spec_state.read(cerrado)
    estado = (
        spec_state.approve(estado, 2, DIA)
        if marca == "aprobado"
        else spec_state.publish(estado, 2, DIA)
    )
    spec_state.write(cerrado, estado)
    antes = _arbol(cerrado)
    codigo, datos, _ = _siguiente(capsys, cerrado)
    assert codigo == 1 and f"el hito 2 ya está {marca}" in datos["errores"][0]
    assert _arbol(cerrado) == antes


# ── Lo que no se puede ejecutar ─────────────────────────────────────────────


def test_sin_menairos_toml_sale_con_2(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    (cerrado / "menairos.toml").unlink()
    codigo, fuera, error = _cli(capsys, cerrado, "spec", "siguiente", "--json")
    assert (codigo, fuera) == (2, "") and "falta «menairos.toml»" in error


def test_una_raiz_que_no_existe_sale_con_2(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    codigo, _, error = _cli(capsys, tmp_path / "no-existe", "spec", "siguiente")
    assert codigo == 2 and "no existe o no es una carpeta" in error


def test_un_estado_ilegible_sale_con_2(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    (cerrado / ESTADO).write_text("version = [", encoding="utf-8")
    codigo, _, error = _cli(capsys, cerrado, "spec", "siguiente")
    assert codigo == 2 and "no es un TOML válido" in error


def test_un_informe_que_no_es_utf8_sale_con_2(
    capsys: pytest.CaptureFixture[str], hito1: Path
) -> None:
    ruta = hito1 / "docs/specs/hito-1/informe.md"
    ruta.parent.mkdir(parents=True)
    ruta.write_bytes(b"Versi\xf3n: 1.0.0\n")
    codigo, _, error = _cli(capsys, hito1, "spec", "siguiente")
    assert codigo == 2 and "no está en UTF-8" in error


def test_un_hito_actual_roto_sale_con_2(
    capsys: pytest.CaptureFixture[str], cerrado: Path
) -> None:
    ruta = cerrado / ESTADO
    ruta.write_text(
        ruta.read_text(encoding="utf-8").replace(
            "fase_actual = 9\n", "fase_actual = 9\nhito_actual = true\n"
        ),
        encoding="utf-8",
    )
    codigo, _, error = _cli(capsys, cerrado, "spec", "siguiente")
    assert codigo == 2 and "«hito_actual»" in error


def test_la_ayuda_de_la_orden_existe(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as salida:
        main(["spec", "siguiente", "--help"])
    assert salida.value.code == 0
    fuera = capsys.readouterr().out
    assert "--hito N" in fuera and "hito_actual" in fuera and "Sale con 0" in fuera
    ayuda = " ".join(fuera.split())
    assert "número del hito cerrado, no del que se abre" in ayuda
    assert "hito-N.tareas.yaml" not in ayuda
