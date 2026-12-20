"""Tests del bucle de /validar-spec (T-07): `menairos spec bucle`, en un repo de prueba.

El revisor y el solucionador son textos escritos en el test, y lo que «arregla» el
solucionador lo escribe el test en los documentos: así se recorre el bucle entero sin
modelo. Datos sintéticos.
"""

import json
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from ayuda_revision import secciones
from ayuda_spec import proyecto, rellenar
from ayuda_stacks import git
from doble_codex import instalar

from menairos import spec_loop_run, spec_report_files, spec_review
from menairos.cli import main
from menairos.spec_validation import validate_spec

DOC = "docs/specs/hito-1.md"
TAREAS = "docs/specs/hito-1.tareas.yaml"
INFORME = "docs/specs/revision-hito-1.md"
ESTADO = ".menairos/bucle-hito-1.json"
OBJETIVO = "Texto de «Objetivo»."


@pytest.fixture
def raiz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Un proyecto con su especificación entera, en un repo con un commit."""
    casa = tmp_path / "casa"
    casa.mkdir()
    # La CLI quita las GIT_*: la configuración de git es la de este HOME y la del repo.
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(casa))
    raiz = proyecto(tmp_path / "mi ejemplo")
    for fase in range(1, 9):
        rellenar(raiz, fase)
    _repo(raiz)
    return raiz


def _repo(carpeta: Path) -> None:
    """``carpeta``, un repo de git con todo en un commit."""
    git(carpeta, "init", "--quiet", "--initial-branch=main")
    for clave, valor in (
        ("user.name", "Prueba"),
        ("user.email", "prueba@example.invalid"),
        ("commit.gpgsign", "false"),
    ):
        git(carpeta, "config", clave, valor)
    git(carpeta, "add", "--all")
    git(carpeta, "commit", "--quiet", "--message", "inicio")


# ── Ayudas ──────────────────────────────────────────────────────────────────


def orden(
    raiz: Path, capsys: pytest.CaptureFixture[str], *argumentos: str
) -> tuple[int, dict[str, Any]]:
    codigo = main(["spec", "bucle", *argumentos, "--raiz", str(raiz), "--json"])
    return codigo, json.loads(capsys.readouterr().out)


def hallazgo(
    numero: int,
    seccion: str = "Objetivo",
    problema: str = "(B1) Algo no cuadra.",
    documento: str = DOC,
    cambio: str = "Decirlo claro.",
) -> str:
    return (
        f"- **R-{numero:02d}** · `{documento}` § {seccion} — {problema}\n"
        f"  **Cambio:** {cambio} **Estado:** abierto"
    )


def pregunta(numero: int, seccion: str = "Objetivo") -> str:
    return hallazgo(
        numero, seccion, "No se sabe qué quiere Pedro.", cambio="Preguntar."
    )


def revision(
    bloqueantes: Sequence[str] = (),
    mejoras: Sequence[str] = (),
    preguntas: Sequence[str] = (),
) -> str:
    return secciones(bloqueantes, mejoras, preguntas)


def suyo(
    numero: str, estado: str = "resuelto", clase: str = "refuerza"
) -> dict[str, Any]:
    return {
        "id": numero,
        "clase": clase,
        "estado": estado,
        "decision": f"Lo que hace el solucionador con {numero}.",
        "apoyo": "La regla 4 de las reglas de contenido.",
    }


def de_pedro(numero: str, clase: str = "opciones") -> dict[str, Any]:
    return {
        "id": numero,
        "clase": clase,
        "estado": "de-pedro",
        "decision": "¿Qué prefiere Pedro?",
        "apoyo": "Dos opciones con efecto distinto.",
        "contexto": "La sección no lo dice.\nLas dos valen.",
        "opciones": [
            {"texto": "a) Una", "consecuencia": "pasa una cosa"},
            {"texto": "b) Otra", "consecuencia": "pasa otra"},
        ],
        "recomendacion": "a), porque es más simple.",
    }


def no_converge(numero: str, toca: Sequence[str] = ()) -> dict[str, Any]:
    datos = suyo(numero, clase="no-converge") | {"toca": list(toca)}
    if toca:
        datos = de_pedro(numero, "no-converge") | {"toca": list(toca)}
    return datos


def respuesta(*veredictos: dict[str, Any]) -> str:
    return json.dumps({"hallazgos": list(veredictos)}, ensure_ascii=False)


def guardar(
    raiz: Path, capsys: pytest.CaptureFixture[str], que: str, texto: str
) -> tuple[int, dict[str, Any]]:
    """`spec bucle revision` o `spec bucle solucion` con ``texto`` en un fichero
    fuera del repo."""
    fichero = raiz.parent / f"{que}.txt"
    fichero.write_text(texto, encoding="utf-8")
    return orden(raiz, capsys, que, "--de", str(fichero))


def arreglar(raiz: Path, texto: str, documento: str = DOC) -> None:
    """Lo que escribe el solucionador al aplicar."""
    ruta = raiz / documento
    contenido = ruta.read_text(encoding="utf-8")
    ruta.write_text(
        contenido.replace(OBJETIVO, f"{OBJETIVO} {texto}", 1), encoding="utf-8"
    )


def estado_bucle(raiz: Path) -> dict[str, Any]:
    return json.loads((raiz / ESTADO).read_text(encoding="utf-8"))


def informe(raiz: Path) -> spec_report_files.spec_report.Report:
    leido = spec_report_files.read_format2(raiz, 1)
    assert leido is not None
    report, problemas = leido
    assert problemas == []
    return report


def estados(raiz: Path) -> dict[str, str]:
    return {f.id: f.state for f in informe(raiz).findings}


def limpio(raiz: Path) -> bool:
    return git(raiz, "status", "--porcelain", "--untracked-files=all") == ""


def ultimo_mensaje(raiz: Path) -> str:
    return git(raiz, "log", "-1", "--format=%s").strip()


def encargo_solucionador(datos: dict[str, Any]) -> list[dict[str, Any]]:
    texto = datos["encargo"]
    return json.loads(texto[texto.index("{\n") :])["hallazgos"]


def vuelta(
    raiz: Path,
    capsys: pytest.CaptureFixture[str],
    texto_revision: str,
    clasificacion: Sequence[dict[str, Any]],
    arreglo: str | None = None,
    aplicacion: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Una vuelta entera: revisión, clasificación y, si toca, aplicación."""
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["accion"]) == (0, "revisar"), datos
    codigo, datos = guardar(raiz, capsys, "revision", texto_revision)
    assert codigo == 0, datos
    if datos["paso"] != "clasificar":
        return datos
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(*clasificacion))
    assert codigo == 0, datos
    if datos["paso"] != "aplicar":
        return datos
    if arreglo is not None:
        arreglar(raiz, arreglo)
    veredictos = aplicacion if aplicacion is not None else clasificacion
    aplicar = [v for v in veredictos if v["estado"] == "resuelto"] or list(veredictos)
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(*aplicar))
    assert codigo == 0, datos
    return datos


def empezar(raiz: Path, capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    codigo, datos = orden(raiz, capsys, "empezar")
    assert codigo == 0, datos
    return datos


# ── Empezar ─────────────────────────────────────────────────────────────────


def test_sin_bucle_toca_empezar(raiz: Path, capsys: pytest.CaptureFixture[str]) -> None:
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["accion"]) == (0, "empezar")


def test_empezar_deja_el_informe_de_formato_2_y_la_vuelta_1_en_un_commit(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    datos = empezar(raiz, capsys)
    assert (datos["validacion"], datos["estado"], datos["paso"]) == (
        1,
        "vuelta-1",
        "revisar",
    )
    assert limpio(raiz)
    assert ultimo_mensaje(raiz) == "docs: empieza la validación V1 del hito 1"
    report = informe(raiz)
    assert (report.validations, report.in_progress) == (1, True)
    assert report.title == "Revisión del hito 1 — Primer hito"
    assert estado_bucle(raiz)["vueltas"] == [
        {
            "estado": "vuelta-1",
            "inicio": None,
            "revision": None,
            "cuentan": None,
            "evento": None,
            "aplicar": [],
            "paro": False,
        }
    ]


def test_no_se_empieza_otra_con_un_bucle_en_curso(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    codigo, datos = orden(raiz, capsys, "empezar")
    assert (codigo, datos["motivo"]) == (1, "estado")
    assert "sigue en la vuelta 1" in datos["errores"][0]


def test_empezar_con_un_arreglo_cortado_dice_que_se_sigue_con_siguiente(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_aplicar(raiz, capsys)
    arreglar(raiz, "A medias")
    codigo, datos = orden(raiz, capsys, "empezar")
    assert (codigo, datos["motivo"]) == (1, "estado")
    assert "sigue con «menairos spec bucle siguiente»" in datos["errores"][0]


# ── Los encargos ────────────────────────────────────────────────────────────


def test_la_vuelta_1_y_la_final_reciben_toda_la_especificacion(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert codigo == 0
    assert datos["revisor"] == "codex"  # revisores.spec, por defecto
    encargo = datos["encargo"]
    assert encargo.splitlines()[:3] == [
        "Revisa la especificación del hito 1, validación V1, vuelta 1.",
        f"Raíz del proyecto: {raiz.resolve()}",
        "Revisión completa. Documentos (lee solo estos):",
    ]
    for documento in spec_review.documents(1):
        assert f"- {documento}\n" in encargo
    assert "Empieza los ids en R-01." in encargo
    assert "```diff" not in encargo
    # Vuelta 1 sin bloqueantes y con una mejora aplicada: va a la final.
    vuelta(
        raiz,
        capsys,
        revision((), [hallazgo(1, problema="Una mejora.")]),
        [suyo("V1-R-01", clase="mejora")],
        "Mejora 1.",
    )
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert datos["vuelta"] == "vuelta final"
    assert "Revisión completa." in datos["encargo"]
    assert "Empieza los ids en R-02." in datos["encargo"]
    assert "```diff" not in datos["encargo"]


def test_una_vuelta_de_cambios_recibe_solo_el_diff_y_las_secciones_que_toca(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    vuelta(
        raiz,
        capsys,
        revision([hallazgo(1)]),
        [suyo("V1-R-01")],
        "Arreglo de la vuelta 1.",
    )
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["vuelta"]) == (0, "vuelta 2")
    encargo = datos["encargo"]
    assert "Revisión de cambios: no leas los documentos enteros." in encargo
    assert "+Texto de «Objetivo». Arreglo de la vuelta 1." in encargo
    assert f"### `{DOC}` § Objetivo" in encargo
    # Ni la lista de documentos ni lo que no toca el diff.
    assert "- docs/producto.md" not in encargo
    assert "La primera funciona" not in encargo
    assert "Validación funcional" not in encargo
    assert "Empieza los ids en R-02." in encargo


def test_un_diff_con_acentos_graves_no_cierra_su_bloque(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    vuelta(raiz, capsys, revision([hallazgo(1)]), [suyo("V1-R-01")], "Con ```` dentro.")
    encargo = orden(raiz, capsys, "siguiente")[1]["encargo"]
    assert "`````diff" in encargo


def test_una_vuelta_de_cambios_sin_cambios_no_llama_al_revisor(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """La vuelta 1 solo descarta: la 2 no tiene diff, y va a la final sin revisor."""
    empezar(raiz, capsys)
    datos = vuelta(
        raiz,
        capsys,
        revision([hallazgo(1)]),
        [suyo("V1-R-01", "descartado", "ya-cubierto")],
    )
    assert (datos["estado"], datos["paso"]) == ("vuelta-2", "revisar")
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["accion"], datos["vuelta"]) == (0, "revisar", "vuelta final")
    assert "la vuelta 2 no tenía cambios que revisar" in datos["avisos"][0]
    assert estado_bucle(raiz)["vueltas"][1]["revision"] == []
    assert ultimo_mensaje(raiz).endswith("sin hallazgos")


# ── El caso peor ────────────────────────────────────────────────────────────


def test_el_caso_peor_llega_al_informe_tras_cuatro_vueltas_y_una_revision_corta(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    piezas = ["Objetivo", "Bloque de trabajo"]
    cuentan = [3, 2, 1, 1]
    datos: dict[str, Any] = {}
    for numero, total in enumerate(cuentan):
        seccion = piezas[numero % 2]
        primero = 1 + sum(cuentan[:numero])
        ids = [f"V1-R-{primero + i:02d}" for i in range(total)]
        texto = revision([hallazgo(primero + i, seccion) for i in range(total)])
        datos = vuelta(
            raiz, capsys, texto, [suyo(n) for n in ids], f"Arreglo {numero}."
        )
        assert datos["cuentan"] == total
    assert (datos["estado"], datos["paso"]) == ("corta", "revisar")
    # La revisión corta encuentra otro bloqueante: va al informe sin resolver.
    datos = vuelta(raiz, capsys, revision([hallazgo(8, "Objetivo")]), [suyo("V1-R-08")])
    assert (datos["estado"], datos["paso"]) == ("informe", None)
    bucle = estado_bucle(raiz)
    assert [v["estado"] for v in bucle["vueltas"]] == [
        "vuelta-1",
        "vuelta-2",
        "vuelta-3",
        "final",
        "corta",
    ]
    assert estados(raiz)["V1-R-08"] == "sin-resolver"
    report = informe(raiz)
    assert not report.in_progress
    assert report.summary[-1] == (
        "- V1: vuelta 1, vuelta 2, vuelta 3, vuelta final, revisión corta; sin paradas."
    )
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["accion"]) == (0, "informe")
    assert limpio(raiz)


def test_sin_bloqueantes_y_sin_cambios_la_vuelta_1_va_directa_al_informe(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    datos = vuelta(raiz, capsys, revision(), [])
    assert (datos["estado"], datos["paso"]) == ("cerrado", None)
    report = informe(raiz)
    assert (report.in_progress, report.findings) == (False, ())


def test_un_bloqueante_descartado_tambien_cuenta(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    datos = vuelta(
        raiz,
        capsys,
        revision([hallazgo(1)]),
        [suyo("V1-R-01", "descartado", "ya-cubierto")],
    )
    assert (datos["cuentan"], datos["estado"]) == (1, "vuelta-2")
    assert estados(raiz) == {"V1-R-01": "descartado"}


# ── Las paradas ─────────────────────────────────────────────────────────────


def test_si_los_bloqueantes_no_bajan_para_y_no_aplica_nada(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    vuelta(raiz, capsys, revision([hallazgo(1)]), [suyo("V1-R-01")], "Arreglo.")
    antes = (raiz / DOC).read_text(encoding="utf-8")
    datos = vuelta(
        raiz,
        capsys,
        revision([hallazgo(2, "Bloque de trabajo")]),
        [suyo("V1-R-02")],
    )
    assert (datos["estado"], datos["evento"], datos["cuentan"]) == (
        "informe",
        "esos bloqueantes no bajan respecto a la vuelta anterior",
        1,
    )
    assert (raiz / DOC).read_text(encoding="utf-8") == antes
    assert estados(raiz) == {"V1-R-01": "resuelto", "V1-R-02": "sin-resolver"}
    assert (
        informe(raiz)
        .summary[-1]
        .endswith("paró porque los bloqueantes que cuentan no bajaron.")
    )
    assert estado_bucle(raiz)["vueltas"][1]["paro"] is True


def test_si_los_bloqueantes_bajan_sigue(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    vuelta(
        raiz,
        capsys,
        revision([hallazgo(1), hallazgo(2)]),
        [suyo("V1-R-01"), suyo("V1-R-02")],
        "A.",
    )
    datos = vuelta(
        raiz, capsys, revision([hallazgo(3, "Anexo")]), [suyo("V1-R-03")], "B."
    )
    assert (datos["estado"], datos["cuentan"]) == ("vuelta-3", 1)


# ── Aparcados ───────────────────────────────────────────────────────────────


def test_lo_delegable_de_la_pieza_de_una_pregunta_de_pedro_queda_aparcado(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Con dos preguntas sobre la misma pieza: ninguna se aparca, y el bloqueante
    delegable de esa pieza depende de las dos, no cuenta y no se arregla."""
    empezar(raiz, capsys)
    texto = revision(
        [hallazgo(1), hallazgo(2, "Bloque de trabajo")],
        (),
        [pregunta(3), pregunta(4)],
    )
    clasificacion = [
        suyo("V1-R-01"),
        suyo("V1-R-02"),
        de_pedro("V1-R-03"),
        de_pedro("V1-R-04", "duda"),
    ]
    codigo, datos = orden(raiz, capsys, "siguiente")
    guardar(raiz, capsys, "revision", texto)
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(*clasificacion))
    assert codigo == 0, datos
    assert (datos["paso"], datos["cuentan"]) == ("aplicar", 1)
    assert estados(raiz) == {
        "V1-R-01": "aparcado",
        "V1-R-02": "abierto",
        "V1-R-03": "de-pedro",
        "V1-R-04": "de-pedro",
    }
    report = informe(raiz)
    assert report.find("V1-R-01").depends_on == ("V1-R-03", "V1-R-04")  # type: ignore[union-attr]
    # Al aplicar, solo le llega lo que no está aparcado.
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert [h["id"] for h in encargo_solucionador(datos)] == ["V1-R-02"]
    # Lo pendiente del informe en curso (E15) no es un rojo de la capa 1.
    arreglar(raiz, "Arreglo del bloque.")
    assert any(e.code == "E15" for e in validate_spec(raiz, 1).errors)
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(suyo("V1-R-02")))
    assert (codigo, datos["estado"]) == (0, "vuelta-2"), datos
    assert estados(raiz)["V1-R-01"] == "aparcado"


def test_con_solo_aparcados_no_hay_bloqueantes_que_cuenten(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    datos = vuelta(
        raiz,
        capsys,
        revision([hallazgo(1)], (), [pregunta(2)]),
        [suyo("V1-R-01"), de_pedro("V1-R-02")],
    )
    assert (datos["cuentan"], datos["evento"]) == (
        0,
        "revisión sin bloqueantes que cuenten",
    )
    # Sin cambios, de la vuelta 1 al informe; queda lo de Pedro: no se cierra.
    assert (datos["estado"], datos["paso"]) == ("informe", None)
    assert estados(raiz) == {"V1-R-01": "aparcado", "V1-R-02": "de-pedro"}


def test_una_pregunta_de_pedro_de_otra_vuelta_tambien_aparca(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    vuelta(
        raiz,
        capsys,
        revision([hallazgo(1, "Anexo")], (), [pregunta(2)]),
        [suyo("V1-R-01"), de_pedro("V1-R-02")],
        "Arreglo.",
    )
    # Su pieza tuvo la pregunta en la vuelta 1: es no-converge, y queda aparcado.
    datos = vuelta(
        raiz, capsys, revision([hallazgo(3, "Objetivo")]), [no_converge("V1-R-03")]
    )
    assert estados(raiz)["V1-R-03"] == "aparcado"
    assert informe(raiz).find("V1-R-03").depends_on == ("V1-R-02",)  # type: ignore[union-attr]
    assert datos["cuentan"] == 0


# ── no-converge y tareas grandes ────────────────────────────────────────────


def test_una_pieza_con_hallazgos_en_dos_vueltas_seguidas_es_no_converge(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    vuelta(
        raiz,
        capsys,
        revision([hallazgo(1), hallazgo(2)]),
        [suyo("V1-R-01"), suyo("V1-R-02")],
        "Arreglo.",
    )
    orden(raiz, capsys, "siguiente")
    guardar(raiz, capsys, "revision", revision([hallazgo(3)]))
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert encargo_solucionador(datos)[0]["no_converge"] is True
    # Parchearla otra vez no vale: se propone simplificarla.
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(suyo("V1-R-03")))
    assert (codigo, datos["motivo"]) == (1, "respuesta")
    assert "es «no-converge»" in datos["errores"][0]
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(no_converge("V1-R-03")))
    assert (codigo, datos["paso"]) == (0, "aplicar")
    arreglar(raiz, "Simplificada.")
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(no_converge("V1-R-03")))
    assert (codigo, datos["estado"]) == (0, "vuelta-3")
    assert estados(raiz)["V1-R-03"] == "resuelto"


def test_no_converge_sin_bajar_los_bloqueantes_va_al_informe_sin_aplicarse(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    vuelta(raiz, capsys, revision([hallazgo(1)]), [suyo("V1-R-01")], "Arreglo.")
    antes = (raiz / DOC).read_text(encoding="utf-8")
    datos = vuelta(raiz, capsys, revision([hallazgo(2)]), [no_converge("V1-R-02")])
    assert (datos["estado"], datos["paso"]) == ("informe", None)
    assert (raiz / DOC).read_text(encoding="utf-8") == antes
    propuesta = informe(raiz).find("V1-R-02")
    assert propuesta is not None
    assert (propuesta.kind, propuesta.state, propuesta.decided_by) == (
        "no-converge",
        "sin-resolver",
        "sin-decidir",
    )
    assert propuesta.change == "Lo que hace el solucionador con V1-R-02."


def test_no_converge_que_toca_a_pedro_le_llega(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    vuelta(
        raiz,
        capsys,
        revision([hallazgo(1), hallazgo(2)]),
        [suyo("V1-R-01"), suyo("V1-R-02")],
        "Arreglo.",
    )
    vuelta(
        raiz, capsys, revision([hallazgo(3)]), [no_converge("V1-R-03", ["opciones"])]
    )
    assert estados(raiz)["V1-R-03"] == "de-pedro"


def test_no_converge_solo_lo_marca_el_bucle(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    orden(raiz, capsys, "siguiente")
    guardar(raiz, capsys, "revision", revision([hallazgo(1)]))
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(no_converge("V1-R-01")))
    assert (codigo, datos["motivo"]) == (1, "respuesta")
    assert "solo vale para lo que el bucle marca así" in datos["errores"][0]


def grande(numero: int, problema: str = "(grande) Tiene muchos criterios.") -> str:
    return hallazgo(numero, "T-01", problema, documento=TAREAS)


def test_una_tarea_grande_se_parte_la_segunda_vuelta_seguida(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    orden(raiz, capsys, "siguiente")
    guardar(raiz, capsys, "revision", revision([hallazgo(1)], [grande(2)]))
    codigo, datos = orden(raiz, capsys, "siguiente")
    marcados = {h["id"]: h for h in encargo_solucionador(datos)}
    assert marcados["V1-R-02"]["tarea_grande"] == "marcada"
    assert "tarea_grande" not in marcados["V1-R-01"]
    # La primera vez no se parte.
    codigo, datos = guardar(
        raiz, capsys, "solucion", respuesta(suyo("V1-R-01"), suyo("V1-R-02"))
    )
    assert (codigo, datos["motivo"]) == (1, "respuesta")
    assert "no se parte hasta que vuelva a salir" in " ".join(datos["errores"])
    clasificacion = [suyo("V1-R-01"), suyo("V1-R-02", "descartado", "detalle")]
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(*clasificacion))
    assert codigo == 0, datos
    arreglar(raiz, "Arreglo.")
    guardar(raiz, capsys, "solucion", respuesta(suyo("V1-R-01")))
    # La segunda vuelta seguida, se parte (y no es no-converge).
    orden(raiz, capsys, "siguiente")
    guardar(raiz, capsys, "revision", revision([], [grande(3)]))
    codigo, datos = orden(raiz, capsys, "siguiente")
    marcado = encargo_solucionador(datos)[0]
    assert (marcado["tarea_grande"], "no_converge" in marcado) == ("partir", False)
    codigo, datos = guardar(
        raiz, capsys, "solucion", respuesta(suyo("V1-R-03", "descartado", "detalle"))
    )
    assert (codigo, datos["motivo"]) == (1, "respuesta")
    assert "se parte" in datos["errores"][0]
    # Si partirla cambia qué tareas son críticas, es de Pedro.
    codigo, datos = guardar(
        raiz,
        capsys,
        "solucion",
        respuesta(de_pedro("V1-R-03", "alcance-coste-autonomia")),
    )
    assert codigo == 0, datos
    assert estados(raiz)["V1-R-03"] == "de-pedro"


# ── Deshacer un arreglo ─────────────────────────────────────────────────────


def _hasta_aplicar(raiz: Path, capsys: pytest.CaptureFixture[str]) -> None:
    empezar(raiz, capsys)
    orden(raiz, capsys, "siguiente")
    guardar(raiz, capsys, "revision", revision([hallazgo(1)]))
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(suyo("V1-R-01")))
    assert (codigo, datos["paso"]) == (0, "aplicar")


def _stash(raiz: Path) -> list[str]:
    return git(raiz, "stash", "list", "--format=%s").splitlines()


def test_un_arreglo_que_deja_la_capa_1_en_rojo_se_deshace_y_para(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_aplicar(raiz, capsys)
    tareas = raiz / TAREAS
    tareas.write_text(
        tareas.read_text(encoding="utf-8").replace('titulo: "Primer hito"\n', ""),
        encoding="utf-8",
    )
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(suyo("V1-R-01")))
    assert (codigo, datos["motivo"]) == (1, "capa-1")
    assert datos["guardado"]
    assert limpio(raiz)
    assert "titulo" in tareas.read_text(encoding="utf-8")
    assert _stash(raiz)[0].endswith(
        "arreglo de la vuelta 1 (V1), deshecho por el bucle"
    )
    # Al reanudar se repite el paso.
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["accion"]) == (0, "aplicar")


def test_un_arreglo_que_toca_otro_fichero_se_deshace_sin_perder_nada(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_aplicar(raiz, capsys)
    arreglar(raiz, "Arreglo.")
    (raiz / "notas.txt").write_text("no es de la especificación\n", encoding="utf-8")
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(suyo("V1-R-01")))
    assert (codigo, datos["motivo"]) == (1, "cambios")
    assert "notas.txt" in datos["errores"][0]
    assert limpio(raiz)
    guardados = git(
        raiz, "stash", "show", "--include-untracked", "--name-only", "stash@{0}"
    )
    assert set(guardados.split()) == {DOC, "notas.txt"}


def test_con_la_capa_1_en_rojo_sin_cambios_no_se_nombra_un_stash_ajeno(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_aplicar(raiz, capsys)
    # Un stash de antes, que no es del bucle, y la capa 1 rota en un commit.
    (raiz / "notas.txt").write_text("mío\n", encoding="utf-8")
    git(raiz, "stash", "push", "--include-untracked", "--message", "de Pedro")
    tareas = raiz / TAREAS
    tareas.write_text(
        tareas.read_text(encoding="utf-8").replace('titulo: "Primer hito"\n', ""),
        encoding="utf-8",
    )
    git(raiz, "commit", "--quiet", "--all", "--message", "rompe la capa 1")
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(suyo("V1-R-01")))
    assert (codigo, datos["motivo"], datos["guardado"]) == (1, "capa-1", None)
    assert _stash(raiz) == ["On main: de Pedro"]


def test_si_el_commit_falla_no_deja_el_estado_a_medias(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    orden(raiz, capsys, "siguiente")
    antes = (raiz / ESTADO).read_bytes()
    gancho = raiz / ".git" / "hooks" / "pre-commit"
    gancho.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    gancho.chmod(0o755)
    codigo, datos = guardar(raiz, capsys, "revision", revision([hallazgo(1)]))
    assert (codigo, datos["motivo"]) == (2, "git")
    assert (raiz / ESTADO).read_bytes() == antes
    assert limpio(raiz)
    gancho.unlink()
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["accion"]) == (0, "revisar")


def test_una_opcion_con_un_parentesis_no_pierde_letras(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    orden(raiz, capsys, "siguiente")
    guardar(raiz, capsys, "revision", revision([], [], [pregunta(1)]))
    texto = "Mantener la API (como dice la sección) y avisar"
    veredicto = de_pedro("V1-R-01")
    veredicto["opciones"] = [
        {"texto": texto, "consecuencia": "pasa una cosa"},
        {"texto": "b) Otra", "consecuencia": "pasa otra"},
    ]
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(veredicto))
    assert codigo == 0, datos
    (encontrado,) = informe(raiz).findings
    assert [o.text for o in encontrado.options] == [texto, "Otra"]


def test_clasificar_no_puede_cambiar_nada(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    orden(raiz, capsys, "siguiente")
    guardar(raiz, capsys, "revision", revision([hallazgo(1)]))
    arreglar(raiz, "Antes de tiempo.")
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(suyo("V1-R-01")))
    assert (codigo, datos["motivo"]) == (1, "cambios")
    assert limpio(raiz)
    assert estado_bucle(raiz)["paso"] == "clasificar"


def test_una_respuesta_que_no_vale_no_guarda_nada(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    orden(raiz, capsys, "siguiente")
    guardar(raiz, capsys, "revision", revision([hallazgo(1)]))
    antes = git(raiz, "rev-parse", "HEAD")
    codigo, datos = guardar(
        raiz, capsys, "solucion", respuesta(de_pedro("V1-R-01", "detalle"))
    )
    assert (codigo, datos["motivo"]) == (1, "respuesta")
    assert git(raiz, "rev-parse", "HEAD") == antes
    assert limpio(raiz)


def test_la_recomendacion_nombra_una_opcion(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    orden(raiz, capsys, "siguiente")
    guardar(raiz, capsys, "revision", revision([], [], [pregunta(1)]))
    mala = de_pedro("V1-R-01") | {"recomendacion": "La primera."}
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(mala))
    assert (codigo, datos["motivo"]) == (1, "respuesta")
    assert "empieza por la letra de una opción" in datos["errores"][0]


# ── Reanudar ────────────────────────────────────────────────────────────────


def test_tras_guardar_la_revision_no_se_vuelve_a_pedir(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    orden(raiz, capsys, "siguiente")
    codigo, datos = guardar(raiz, capsys, "revision", revision([hallazgo(1)]))
    assert (codigo, datos["paso"]) == (0, "clasificar")
    assert ultimo_mensaje(raiz) == "docs: revisión de la vuelta 1 (V1) del hito 1"
    for _ in range(2):  # un corte, y otro
        codigo, datos = orden(raiz, capsys, "siguiente")
        assert (codigo, datos["accion"]) == (0, "clasificar")
        assert datos["modelo"] == {"modelo": "opus", "esfuerzo": "high"}
        assert "Modo: clasificar." in datos["encargo"]
    codigo, datos = guardar(raiz, capsys, "revision", revision([hallazgo(1)]))
    assert (codigo, datos["motivo"]) == (1, "estado")


def test_tras_clasificar_se_retoma_en_aplicar(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _hasta_aplicar(raiz, capsys)
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["accion"]) == (0, "aplicar")
    assert "Modo: aplicar." in datos["encargo"]
    assert encargo_solucionador(datos)[0]["cambio"] == (
        "Lo que hace el solucionador con V1-R-01."
    )


def test_un_arreglo_cortado_a_medias_para_y_pregunta_sin_apartarlo(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Puede ser un cambio de Pedro en el documento: solo él lo sabe (T-07-D4)."""
    _hasta_aplicar(raiz, capsys)
    arreglar(raiz, "A medias")
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["motivo"]) == (1, "ajenos")
    assert DOC in datos["errores"][0]
    assert "se cortó al aplicar los arreglos de la vuelta 1" in datos["errores"][1]
    assert f"«git stash push --include-untracked -- {DOC}»" in datos["errores"][1]
    assert "A medias" in (raiz / DOC).read_text(encoding="utf-8")
    assert _stash(raiz) == []
    # Pedro dice que es del solucionador y lo aparta: el paso se repite.
    git(raiz, "stash", "push", "--include-untracked", "--", DOC)
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["accion"]) == (0, "aplicar")


def test_los_ficheros_del_bucle_sin_su_commit_paran_y_dicen_como_retomar(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Un corte entre escribir el estado y su commit: al apartarlos, se repite el
    paso desde el último commit."""
    empezar(raiz, capsys)
    orden(raiz, capsys, "siguiente")
    guardado = estado_bucle(raiz)
    (raiz / ESTADO).write_text(
        json.dumps(guardado | {"paso": "clasificar"}), encoding="utf-8"
    )
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["motivo"]) == (1, "ajenos")
    assert "los ficheros del propio bucle" in datos["errores"][1]
    assert f"-- {ESTADO}»" in datos["errores"][1]
    assert _stash(raiz) == []
    git(raiz, "stash", "push", "--include-untracked", "--", ESTADO)
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["accion"]) == (0, "revisar")


@pytest.mark.parametrize("que", ["ilegible", "temporal"])
def test_un_estado_cortado_a_medias_tambien_dice_como_retomar(
    raiz: Path, capsys: pytest.CaptureFixture[str], que: str
) -> None:
    """Un corte que deja el estado a medio escribir, o su `.tmp` antes de
    `os.replace`, es del propio bucle."""
    empezar(raiz, capsys)
    if que == "ilegible":
        (raiz / ESTADO).write_text('{"version": 1, "hit', encoding="utf-8")
        apartar = ESTADO
    else:
        apartar = f"{ESTADO}.tmp"
        (raiz / apartar).write_text("{}", encoding="utf-8")
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["motivo"]) == (1, "ajenos")
    assert f"«git stash push --include-untracked -- {apartar}»" in datos["errores"][1]
    git(raiz, "stash", "push", "--include-untracked", "--", apartar)
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["accion"]) == (0, "revisar")


def test_con_la_raiz_en_una_subcarpeta_la_orden_de_apartar_vale_desde_la_raiz(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    casa = tmp_path / "casa"
    casa.mkdir()
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(casa))
    repo = tmp_path / "repo"
    raiz = proyecto(repo / "mi proyecto")
    for fase in range(1, 9):
        rellenar(raiz, fase)
    # `guardar` deja las respuestas junto a la raíz, que aquí está dentro del repo.
    (repo / ".gitignore").write_text("/*.txt\n", encoding="utf-8")
    _repo(repo)
    _hasta_aplicar(raiz, capsys)
    arreglar(raiz, "A medias")
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["motivo"]) == (1, "ajenos")
    assert "mi proyecto/docs/specs/hito-1.md" in datos["errores"][0]
    assert f"«git stash push --include-untracked -- {DOC}»" in datos["errores"][1]
    git(raiz, "stash", "push", "--include-untracked", "--", DOC)
    codigo, datos = orden(raiz, capsys, "siguiente")
    assert (codigo, datos["accion"]) == (0, "aplicar")


def test_la_carpeta_de_trabajo_no_es_un_cambio_ajeno_ni_del_solucionador(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """La skill escribe ahí las respuestas, aunque el proyecto no la ignore."""
    trabajo = raiz / spec_loop_run.SCRATCH
    trabajo.mkdir(parents=True)
    (trabajo / "respuesta.md").write_text("lo que devolvió\n", encoding="utf-8")
    assert not limpio(raiz)
    _hasta_aplicar(raiz, capsys)
    arreglar(raiz, "Arreglado.")
    codigo, datos = guardar(raiz, capsys, "solucion", respuesta(suyo("V1-R-01")))
    assert codigo == 0, datos
    assert (trabajo / "respuesta.md").is_file()
    assert git(raiz, "ls-files", spec_loop_run.SCRATCH) == ""


@pytest.mark.parametrize("paso", ["empezar", "revisar", "clasificar", "aplicar"])
def test_con_cambios_ajenos_sin_commit_para_y_no_los_toca(
    raiz: Path, capsys: pytest.CaptureFixture[str], paso: str
) -> None:
    if paso != "empezar":
        empezar(raiz, capsys)
    if paso in ("clasificar", "aplicar"):
        orden(raiz, capsys, "siguiente")
        guardar(raiz, capsys, "revision", revision([hallazgo(1)]))
    if paso == "aplicar":
        guardar(raiz, capsys, "solucion", respuesta(suyo("V1-R-01")))
        arreglar(raiz, "Del solucionador.")
    ajeno = raiz / "notas.txt"
    ajeno.write_text("de Pedro\n", encoding="utf-8")
    codigo, datos = orden(raiz, capsys, "empezar" if paso == "empezar" else "siguiente")
    assert (codigo, datos["motivo"]) == (1, "ajenos")
    assert "notas.txt" in datos["errores"][0]
    assert ajeno.read_text(encoding="utf-8") == "de Pedro\n"
    assert _stash(raiz) == []


def test_la_revision_que_no_cumple_el_formato_no_se_guarda(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    orden(raiz, capsys, "siguiente")
    antes = git(raiz, "rev-parse", "HEAD")
    codigo, datos = guardar(
        raiz, capsys, "revision", revision([hallazgo(1, problema="Sin su caso.")])
    )
    assert (codigo, datos["motivo"]) == (1, "formato")
    assert "un bloqueante empieza por su caso" in datos["errores"][0]
    assert git(raiz, "rev-parse", "HEAD") == antes
    assert estado_bucle(raiz)["paso"] == "revisar"


# ── Codex ───────────────────────────────────────────────────────────────────


def test_codex_revisa_la_vuelta_y_la_guarda(
    raiz: Path,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = shutil.which("git")
    assert real is not None
    empezar(raiz, capsys)
    doble = instalar(tmp_path / "bin", monkeypatch)
    (doble.carpeta / "git").symlink_to(real)
    doble.guion({"informe": "mal"}, {"informe": revision([hallazgo(1)])})
    codigo, datos = orden(raiz, capsys, "codex")
    assert (codigo, datos["paso"]) == (0, "clasificar"), datos
    assert len(doble.revisiones()) == 2
    assert "validación V1, vuelta 1." in doble.revisiones()[0]["entrada"]


def test_sin_codex_para_y_ofrece_claude(
    raiz: Path,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = shutil.which("git")
    assert real is not None
    empezar(raiz, capsys)
    doble = instalar(tmp_path / "bin", monkeypatch)
    (doble.carpeta / "git").symlink_to(real)
    doble.guion(sesion=1, sesion_texto="Not logged in")
    codigo, datos = orden(raiz, capsys, "codex")
    assert (codigo, datos["motivo"]) == (2, "codex")
    assert "revisor-spec" in datos["errores"][0]
    assert estado_bucle(raiz)["paso"] == "revisar"


# ── Otra validación ─────────────────────────────────────────────────────────


def test_otra_validacion_sigue_en_el_mismo_informe_con_el_prefijo_siguiente(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    vuelta(
        raiz,
        capsys,
        revision([], [hallazgo(1, problema="Una mejora.")]),
        [suyo("V1-R-01", "descartado", "mejora")],
    )
    assert estado_bucle(raiz)["estado"] == "cerrado"
    datos = empezar(raiz, capsys)
    assert (datos["validacion"], datos["estado"]) == (2, "vuelta-1")
    assert estados(raiz) == {"V1-R-01": "descartado"}


def test_otra_validacion_espera_a_las_preguntas_de_pedro(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    vuelta(raiz, capsys, revision([], [], [pregunta(1)]), [de_pedro("V1-R-01")])
    codigo, datos = orden(raiz, capsys, "empezar")
    assert (codigo, datos["motivo"]) == (1, "estado")
    assert "V1-R-01" in datos["errores"][0]


def test_una_revision_completa_marca_vistas_las_decisiones_anteriores(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    vuelta(raiz, capsys, revision([hallazgo(1)]), [suyo("V1-R-01")], "Arreglo.")
    assert informe(raiz).find("V1-R-01").seen is False  # type: ignore[union-attr]
    # La vuelta 2 (de cambios) no lo ve; la final sí.
    vuelta(raiz, capsys, revision(), [])
    assert informe(raiz).find("V1-R-01").seen is False  # type: ignore[union-attr]
    orden(raiz, capsys, "siguiente")
    guardar(raiz, capsys, "revision", revision())
    assert informe(raiz).find("V1-R-01").seen is True  # type: ignore[union-attr]


def test_la_orden_de_texto_dice_que_toca(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empezar(raiz, capsys)
    assert main(["spec", "bucle", "siguiente", "--raiz", str(raiz)]) == 0
    salida = capsys.readouterr().out
    assert "Hito 1: toca «revisar»." in salida
    assert "Revisor: codex" in salida


def test_el_modulo_no_lanza_git_fuera_de_la_raiz(
    raiz: Path,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Las órdenes de git del bucle quitan las GIT_*: con un GIT_DIR de otro repo,
    el commit va igual a la raíz y el otro repo no se toca."""
    otro = tmp_path / "otro"
    otro.mkdir()
    git(otro, "init", "--quiet", "--initial-branch=main")
    antes = git(raiz, "rev-parse", "HEAD")
    monkeypatch.setenv("GIT_DIR", str(otro / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(otro))
    empezar(raiz, capsys)
    monkeypatch.delenv("GIT_DIR")
    monkeypatch.delenv("GIT_WORK_TREE")
    assert git(raiz, "rev-parse", "HEAD^") == antes
    assert ultimo_mensaje(raiz).startswith("docs: ")
    assert git(otro, "rev-list", "--all") == ""
    assert git(otro, "status", "--porcelain", "--untracked-files=all") == ""
