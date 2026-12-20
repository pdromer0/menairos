"""Tests de `menairos spec bucle responder` (T-08): las respuestas de Pedro al informe.

«Informe y respuestas» y «El bucle» (hito-2.md). El bucle se deja en el informe con los
hallazgos que cada test necesita, sin recorrerlo antes; el revisor y el solucionador no
intervienen hasta la pasada. Datos sintéticos.
"""

import json
from datetime import date
from pathlib import Path

import pytest
from ayuda_bucle import (
    DOC,
    ESTADO,
    INFORME,
    TAREAS,
    crear_raiz,
    en,
    en_informe,
    estado_bucle,
    estados,
    informe,
    limpio,
    orden,
    responder,
    ultimo_mensaje,
)
from ayuda_informe2 import hallazgo as hallazgo_informe
from ayuda_stacks import git

from menairos import spec_report_files, spec_state
from menairos.cli import main
from menairos.spec_validation import validate_spec

PREGUNTA = hallazgo_informe(1, 1, "de-pedro", clase="duda")
OTRA = en(hallazgo_informe(1, 2, "de-pedro", clase="riesgo"), "Bloque de trabajo")


@pytest.fixture
def raiz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return crear_raiz(tmp_path, monkeypatch)


def _decisiones(raiz: Path) -> str:
    return (raiz / DOC).read_text(encoding="utf-8")


# ── Aplicar un mensaje con varias respuestas ────────────────────────────────


def test_un_mensaje_con_las_tres_formas_aplica_cada_una(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(
        raiz,
        [
            PREGUNTA,
            hallazgo_informe(1, 2, "sin-resolver", caso="B2"),
            hallazgo_informe(1, 3, "resuelto"),
        ],
    )
    codigo, datos = responder(
        raiz,
        capsys,
        "V1-R-01: b\nV1-R-02: otra cosa: lo dejamos para el hito 2\n"
        "revoco V1-R-03: mejor de otra forma\n",
    )
    assert codigo == 0, datos
    assert [(a["id"], a["tipo"], a["antes"]) for a in datos["aplicadas"]] == [
        ("V1-R-01", "opcion", "de-pedro"),
        ("V1-R-02", "texto", "sin-resolver"),
        ("V1-R-03", "revoca", "resuelto"),
    ]
    assert datos["rechazadas"] == []
    assert estados(raiz) == {
        "V1-R-01": "resuelto",
        "V1-R-02": "resuelto",
        "V1-R-03": "resuelto",
    }
    asunto = "docs: respuestas de Pedro a la validación V1 del hito 1"
    assert ultimo_mensaje(raiz) == asunto
    assert limpio(raiz)
    leido = informe(raiz)
    assert [f.decided_by for f in leido.findings] == ["pedro"] * 3
    assert leido.in_progress is True  # la validación sigue: ahora, la pasada


def test_lo_que_no_se_entiende_o_no_existe_se_dice_y_lo_demas_se_aplica(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA, OTRA])
    codigo, datos = responder(
        raiz,
        capsys,
        "V1-R-01: b\nV1-R-99: a\nV1-R-02: a porque sí\nvoy a pensarlo\n",
    )
    assert codigo == 0, datos
    assert [a["id"] for a in datos["aplicadas"]] == ["V1-R-01"]
    assert [(r["linea"], r["texto"]) for r in datos["rechazadas"]] == [
        (2, "V1-R-99"),
        (3, "V1-R-02: a porque sí"),
        (4, "voy a pensarlo"),
    ]
    assert datos["rechazadas"][0]["motivo"] == "no existe en el informe"
    assert estados(raiz) == {"V1-R-01": "resuelto", "V1-R-02": "de-pedro"}


def test_si_no_se_aplica_ninguna_no_cambia_nada(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA])
    cabeza = git(raiz, "rev-parse", "HEAD")
    codigo, datos = responder(raiz, capsys, "V1-R-99: a\nV1-R-01: c\nnada más\n")
    assert (codigo, datos["motivo"]) == (1, "respuestas")
    assert datos["errores"][0] == "no se aplicó nada:"
    assert any("«c» no es una de sus opciones (a, b)" in e for e in datos["errores"])
    assert any("V1-R-99" in e and "no existe" in e for e in datos["errores"])
    assert git(raiz, "rev-parse", "HEAD") == cabeza
    assert limpio(raiz)
    assert estados(raiz) == {"V1-R-01": "de-pedro"}


def test_un_mensaje_sin_respuestas_lo_dice(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA])
    codigo, datos = responder(raiz, capsys, "\n")
    assert (codigo, datos["motivo"]) == (1, "respuestas")
    assert "el mensaje no trae ninguna respuesta" in datos["errores"][1]


def test_lo_que_pedro_no_contesta_sigue_siendo_suyo_y_no_se_aprueba(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA, OTRA])
    codigo, _ = responder(raiz, capsys, "V1-R-01: a")
    assert codigo == 0
    assert estados(raiz) == {"V1-R-01": "resuelto", "V1-R-02": "de-pedro"}
    # Sigue pendiente para la capa 1: no se aprueba ni se publica con ello (E15).
    errores = [e for e in validate_spec(raiz, 1).errors if e.code == "E15"]
    assert [e.message for e in errores if "V1-R-02" in e.message]
    assert not [e for e in errores if "V1-R-01" in e.message]
    assert main_aprobar(raiz, capsys) == 1


def main_aprobar(raiz: Path, capsys: pytest.CaptureFixture[str]) -> int:
    codigo = main(["spec", "aprobar", "--raiz", str(raiz), "--json"])
    capsys.readouterr()
    return codigo


# ── Cada respuesta, en «Decisiones de Pedro» y enlazada ─────────────────────


def test_cada_respuesta_queda_en_decisiones_de_pedro_y_enlazada_en_su_tarea(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA, OTRA])
    codigo, datos = responder(raiz, capsys, "V1-R-01: otra cosa: así\nV1-R-02: b")
    assert codigo == 0, datos
    texto = _decisiones(raiz)
    assert "\n## Decisiones de Pedro\n" in texto
    assert texto.index("## Decisiones de Pedro") < texto.index("## Anexo")
    assert "### V1-R-01, respuesta de Pedro" in texto
    assert "### V1-R-02, respuesta de Pedro" in texto
    assert "Su respuesta: así" in texto
    # T-01 enlaza «Objetivo»: lo de V1-R-01 le toca; V1-R-02, sobre otra sección, no.
    assert datos["registro"] == [
        {
            "id": "V1-R-01",
            "enlace": "hito-1.md#v1-r-01-respuesta-de-pedro",
            "tareas": ["T-01"],
        },
        {
            "id": "V1-R-02",
            "enlace": "hito-1.md#v1-r-02-respuesta-de-pedro",
            "tareas": [],
        },
    ]
    tareas = (raiz / TAREAS).read_text(encoding="utf-8")
    assert '"hito-1.md#v1-r-01-respuesta-de-pedro"]' in tareas
    assert "v1-r-02" not in tareas
    # Y la capa 1 ve que el enlace llega a un ancla que existe.
    assert [e for e in validate_spec(raiz, 1).errors if e.code != "E15"] == []
    assert limpio(raiz)


def test_revocar_lista_lo_que_decidio_pedro_y_reabre_lo_del_solucionador(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(
        raiz,
        [
            hallazgo_informe(1, 1, "resuelto"),
            hallazgo_informe(1, 2, "resuelto", depende=("V1-R-01",)),
            hallazgo_informe(1, 3, "resuelto", decidido="pedro", depende=("V1-R-01",)),
            hallazgo_informe(1, 4, "sin-resolver", caso="B3", depende=("V1-R-01",)),
        ],
    )
    codigo, datos = responder(raiz, capsys, "revoco V1-R-01: otra decisión\n")
    assert codigo == 0, datos
    assert datos["reabiertas"] == ["V1-R-02"]
    assert datos["avisos"] == ["V1-R-03 dependía de V1-R-01, revocado"]
    assert datos["esperando"] == ["V1-R-04"]
    assert estados(raiz) == {
        "V1-R-01": "resuelto",
        "V1-R-02": "abierto",
        "V1-R-03": "resuelto",
        "V1-R-04": "sin-resolver",
    }
    escrito = (raiz / INFORME).read_text(encoding="utf-8")
    de_pedro = escrito.split("## De Pedro\n", 1)[1].split("\n## Resuelto")[0]
    assert "- V1-R-03 dependía de V1-R-01, revocado" in de_pedro
    assert "### V1-R-01, revocación de Pedro" in _decisiones(raiz)


# ── Lo que el bucle admite ──────────────────────────────────────────────────


def test_sin_bucle_o_con_un_paso_en_curso_no_se_responde(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo, datos = responder(raiz, capsys, "V1-R-01: a")
    assert (codigo, datos["motivo"]) == (1, "estado")
    assert "no hay ningún bucle" in datos["errores"][0]
    orden(raiz, capsys, "empezar")
    codigo, datos = responder(raiz, capsys, "V1-R-01: a")
    assert (codigo, datos["motivo"]) == (1, "estado")
    assert "el bucle está en «revisar», no en el informe" in datos["errores"][0]


def test_con_cambios_ajenos_sin_commit_para_y_no_escribe(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA])
    (raiz / "notas.txt").write_text("mías\n", encoding="utf-8")
    codigo, datos = responder(raiz, capsys, "V1-R-01: a")
    assert (codigo, datos["motivo"]) == (1, "ajenos")
    assert estados(raiz) == {"V1-R-01": "de-pedro"}


def test_en_cerrado_solo_se_revoca_y_antes_de_publicar(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(
        raiz,
        [hallazgo_informe(1, 1, "resuelto"), hallazgo_informe(1, 2, "sin-resolver")],
        estado="cerrado",
    )
    # Responder a lo que no era bloqueante no cambia nada en «cerrado».
    codigo, datos = responder(raiz, capsys, "V1-R-02: otra cosa: sí")
    assert (codigo, datos["motivo"]) == (1, "estado")
    assert "ahí solo se revoca, antes de publicar" in datos["errores"][0]
    assert estados(raiz)["V1-R-02"] == "sin-resolver"
    # Revocar antes de publicar sí: empieza la pasada.
    codigo, datos = responder(raiz, capsys, "revoco V1-R-01: de otra manera")
    assert codigo == 0, datos
    assert (datos["estado"], datos["paso"]) == ("pasada", "aplicar")


def test_publicada_ya_no_se_revoca(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [hallazgo_informe(1, 1, "resuelto")], estado="cerrado")
    estado = spec_state.read(raiz)
    publicado = spec_state.publish(spec_state.approve(estado, 1, _hoy()), 1, _hoy())
    spec_state.write(raiz, publicado)
    git(raiz, "add", "--all")
    git(raiz, "commit", "--quiet", "--message", "publicada")
    codigo, datos = responder(raiz, capsys, "revoco V1-R-01: de otra manera")
    assert (codigo, datos["motivo"]) == (1, "estado")
    assert "ya está publicada" in datos["errores"][0]
    assert limpio(raiz)


def _hoy() -> date:
    return date(2026, 12, 20)


def test_si_el_commit_falla_los_documentos_vuelven_a_como_estaban(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA])
    antes = {
        nombre: (raiz / nombre).read_bytes()
        for nombre in (DOC, TAREAS, INFORME, ESTADO)
    }
    gancho = raiz / ".git" / "hooks" / "pre-commit"
    gancho.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    gancho.chmod(0o755)
    codigo, datos = responder(raiz, capsys, "V1-R-01: a")
    assert (codigo, datos["motivo"]) == (2, "git")
    assert {n: (raiz / n).read_bytes() for n in antes} == antes
    assert limpio(raiz)
    gancho.unlink()
    codigo, _ = responder(raiz, capsys, "V1-R-01: a")
    assert codigo == 0


def test_si_falla_una_escritura_los_documentos_vuelven_a_como_estaban(
    raiz: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    en_informe(raiz, [PREGUNTA])
    antes = {nombre: (raiz / nombre).read_bytes() for nombre in (DOC, TAREAS, INFORME)}

    def sin_disco(*_: object) -> bool:
        raise OSError(28, "sin espacio")

    # Tras escribir `hito-1.md` y las tareas, y antes del commit.
    monkeypatch.setattr(spec_report_files, "withdraw_approval", sin_disco)
    mensaje = raiz.parent / "respuestas.txt"
    mensaje.write_text("V1-R-01: a", encoding="utf-8")
    codigo = main(
        ["spec", "bucle", "responder", "--de", str(mensaje), "--raiz", str(raiz)]
    )
    assert codigo == 2
    assert "sin espacio" in capsys.readouterr().err
    assert {n: (raiz / n).read_bytes() for n in antes} == antes
    assert limpio(raiz)


def test_si_el_registro_deja_la_capa_1_en_rojo_no_se_escribe_nada(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA])
    # Un enlace de T-01 que ya está roto: la capa 1 sigue en rojo con lo nuevo.
    tareas = raiz / TAREAS
    tareas.write_text(
        tareas.read_text(encoding="utf-8").replace(
            "hito-1.md#objetivo", 'hito-1.md#objetivo", "hito-1.md#no-existe'
        ),
        encoding="utf-8",
    )
    git(raiz, "add", "--all")
    git(raiz, "commit", "--quiet", "--message", "enlace roto")
    codigo, datos = responder(raiz, capsys, "V1-R-01: a")
    assert (codigo, datos["motivo"]) == (1, "capa-1")
    assert "E09" in "\n".join(datos["errores"])
    assert limpio(raiz)
    assert estados(raiz) == {"V1-R-01": "de-pedro"}
    assert "respuesta de Pedro" not in _decisiones(raiz)


def test_se_quita_la_aprobacion_porque_la_especificacion_cambia(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA])
    spec_state.write(raiz, spec_state.approve(spec_state.read(raiz), 1, _hoy()))
    git(raiz, "add", "--all")
    git(raiz, "commit", "--quiet", "--message", "aprobada")
    codigo, datos = responder(raiz, capsys, "V1-R-01: a")
    assert codigo == 0, datos
    assert datos["aprobacion_anulada"] is True
    assert spec_state.read(raiz).mark(1).approved == ""
    assert limpio(raiz)


def test_el_estado_del_bucle_pasa_a_la_pasada_con_lo_que_hay_que_escribir(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    en_informe(raiz, [PREGUNTA, OTRA])
    codigo, datos = responder(raiz, capsys, "V1-R-01: b")
    assert codigo == 0, datos
    assert (datos["estado"], datos["paso"]) == ("pasada", "aplicar")
    estado = estado_bucle(raiz)
    assert (estado["estado"], estado["paso"]) == ("pasada", "aplicar")
    (ronda,) = estado["vueltas"]
    assert (ronda["parte"], ronda["pedro"]) == ("decidir", ["V1-R-01"])
    assert json.loads(json.dumps(estado)) == estado
