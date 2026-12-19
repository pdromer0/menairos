"""Tests de ``menairos salida completar`` (T-06, hito-1.md 1.4 y 1.6; anexo de T-04).

Tras la sesión, fuera del sandbox, el workflow comprueba el ``salida.json`` que dejó
el modelo, le añade ``metricas`` del ``result`` del ``execution_file`` y escribe el
fichero final en la carpeta del artefacto, el único que se sube. Los ficheros son
sintéticos, con la forma de los mensajes que leyó T-26 (``modelUsage`` con
``inputTokens``…).
"""

import json
import os
from pathlib import Path
from typing import Any

import pytest

from menairos import cli, redaction

SESION: dict[str, Any] = {
    "version": 1,
    "tarea": "T-01",
    "issue": 3,
    "papel": "implementar",
    "intento": 1,
    "resultado": "pr-listo",
    "plan": "El plan.",
    "pr": {"titulo": "feat: saludo (T-01)", "cuerpo": "## Resumen\n\nAlgo.\n"},
}
SECRETO = "valor-del-modelo-que-no-sale-al-log"


def _uso(entrada: Any = 10, salida: Any = 20) -> dict[str, Any]:
    return {
        "inputTokens": entrada,
        "outputTokens": salida,
        "cacheReadInputTokens": 300,
        "cacheCreationInputTokens": 40,
        "costUSD": 0.5,
    }


def _result(**cambios: Any) -> dict[str, Any]:
    mensaje: dict[str, Any] = {
        "type": "result",
        "subtype": "success",
        "duration_ms": 120000,
        "num_turns": 12,
        "modelUsage": {"claude-opus-5-5": _uso(), "claude-haiku-5-5": _uso(1, 2)},
    }
    mensaje.update(cambios)
    return mensaje


class Caso:
    def __init__(self, tmp_path: Path) -> None:
        self.proyecto = tmp_path / "proyecto"
        self.sesion = self.proyecto / ".cache" / "menairos" / "sesion" / "salida.json"
        self.sesion.parent.mkdir(parents=True)
        self.ejecucion = tmp_path / "temp" / "claude-execution-output.json"
        self.ejecucion.parent.mkdir()
        self.destino = tmp_path / "temp" / "artefacto"
        self.escribe(SESION)
        self.mensajes([{"type": "system", "subtype": "init"}, _result()])

    def escribe(self, documento: Any) -> None:
        self.sesion.write_text(json.dumps(documento), encoding="utf-8")

    def mensajes(self, mensajes: Any) -> None:
        self.ejecucion.write_text(json.dumps(mensajes), encoding="utf-8")

    def lanza(self, *extra: str) -> int:
        return cli.main(
            [
                "salida",
                "completar",
                str(self.sesion),
                "--ejecucion",
                str(self.ejecucion),
                "--destino",
                str(self.destino),
                "--raiz",
                str(self.proyecto),
                *extra,
            ]
        )

    def final(self) -> dict[str, Any]:
        return json.loads((self.destino / "salida.json").read_text(encoding="utf-8"))


@pytest.fixture
def caso(tmp_path: Path) -> Caso:
    return Caso(tmp_path)


def test_escribe_el_final_con_las_metricas_del_result(
    caso: Caso, capsys: pytest.CaptureFixture[str]
) -> None:
    assert caso.lanza() == 0
    final = caso.final()
    assert {k: v for k, v in final.items() if k != "metricas"} == SESION
    assert final["metricas"] == {
        "duracion_ms": 120000,
        "turnos": 12,
        "modelos": [
            {
                "modelo": "claude-opus-5-5",
                "tokens_entrada": 10,
                "tokens_salida": 20,
                "tokens_cache_lectura": 300,
                "tokens_cache_creacion": 40,
            },
            {
                "modelo": "claude-haiku-5-5",
                "tokens_entrada": 1,
                "tokens_salida": 2,
                "tokens_cache_lectura": 300,
                "tokens_cache_creacion": 40,
            },
        ],
    }
    assert "con métricas" in capsys.readouterr().out
    assert cli.main(["salida", "validar", str(caso.destino / "salida.json")]) == 0


def test_lee_el_ultimo_result(caso: Caso) -> None:
    caso.mensajes([_result(num_turns=1), _result(num_turns=99)])
    assert caso.lanza() == 0
    assert caso.final()["metricas"]["turnos"] == 99


@pytest.mark.parametrize(
    "mensajes",
    [
        [{"type": "system", "subtype": "init"}],
        [_result(duration_ms=None)],
        [_result(num_turns=-1)],
        [_result(num_turns=True)],
        [_result(duration_ms=1.5)],
        [_result(modelUsage={"m": _uso(entrada=False)})],
        [_result(modelUsage={"m": _uso(salida=2.0)})],
        [_result(modelUsage={"m": _uso(entrada="10")})],
        [_result(modelUsage={"m": "sin tokens"})],
        [_result(modelUsage=None)],
    ],
    ids=[
        "sin-result",
        "sin-duracion",
        "negativo",
        "booleano",
        "decimal",
        "tokens-booleano",
        "tokens-decimal",
        "tokens-texto",
        "modelo-sin-objeto",
        "sin-modelos",
    ],
)
def test_sin_dato_valido_las_metricas_son_null(
    caso: Caso, mensajes: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    caso.mensajes(mensajes)
    assert caso.lanza() == 0
    assert caso.final()["metricas"] is None
    # Lo descarta la lectura, no la segunda validación del fichero final.
    assert "sin métricas" in capsys.readouterr().out


@pytest.mark.parametrize("contenido", ["no es json", '{"una": "lista"}'])
def test_un_execution_file_ilegible_deja_las_metricas_en_null(
    caso: Caso, contenido: str
) -> None:
    caso.ejecucion.write_text(contenido, encoding="utf-8")
    assert caso.lanza() == 0
    assert caso.final()["metricas"] is None


def test_sin_execution_file_las_metricas_son_null(caso: Caso) -> None:
    caso.ejecucion.unlink()
    assert caso.lanza() == 0
    assert caso.final()["metricas"] is None


def test_con_once_modelos_se_queda_con_los_diez_primeros(caso: Caso) -> None:
    usos = {f"modelo-{n:02}": _uso() for n in range(11)}
    caso.mensajes([_result(modelUsage=usos)])
    assert caso.lanza() == 0
    nombres = [m["modelo"] for m in caso.final()["metricas"]["modelos"]]
    assert nombres == [f"modelo-{n:02}" for n in range(10)]


@pytest.mark.parametrize(
    ("nombre", "esperado"),
    [
        ("é" * 60, "é" * 50),  # 120 bytes → 100 bytes, 50 caracteres
        ("a" * 99 + "é", "a" * 99),  # 101 bytes: la é no se parte
        ("a" * 98 + "😀", "a" * 98),  # 102 bytes: el emoji de 4 bytes tampoco
        ("a" * 100, "a" * 100),  # justo en el límite
    ],
    ids=["e-con-tilde", "tilde-al-final", "emoji", "limite"],
)
def test_recorta_el_nombre_a_100_bytes_sin_partir_caracteres(
    caso: Caso, nombre: str, esperado: str
) -> None:
    caso.mensajes([_result(modelUsage={nombre: _uso()})])
    assert caso.lanza() == 0
    [modelo] = caso.final()["metricas"]["modelos"]
    assert modelo["modelo"] == esperado
    assert len(modelo["modelo"].encode("utf-8")) <= 100


def test_si_con_metricas_no_valida_las_pone_a_null(caso: Caso) -> None:
    """Un nombre que, recortado, queda en blanco no cumple el esquema."""
    caso.mensajes([_result(modelUsage={" " * 3: _uso()})])
    assert caso.lanza() == 0
    assert caso.final()["metricas"] is None


@pytest.mark.parametrize(
    "cambio",
    [
        {"metricas": None},
        {"metricas": {"duracion_ms": 1, "turnos": 1, "modelos": []}},
        {"papel": "otro"},
        {"resultado": "pr-listo", "pr": None},
    ],
    ids=["metricas-null-del-modelo", "metricas-del-modelo", "papel", "pr"],
)
def test_un_fichero_del_modelo_no_valido_no_escribe_nada(
    caso: Caso, cambio: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    caso.escribe(SESION | cambio)
    assert caso.lanza() == 1
    assert not (caso.destino / "salida.json").exists()
    assert "No se escribe nada" in capsys.readouterr().out


def test_no_pone_valores_del_fichero_en_la_salida(
    caso: Caso, capsys: pytest.CaptureFixture[str]
) -> None:
    caso.escribe(SESION | {"papel": SECRETO, "metricas": SECRETO})
    assert caso.lanza() == 1
    capturado = capsys.readouterr()
    assert SECRETO not in capturado.out + capturado.err


def test_sin_fichero_del_modelo_sale_con_2(caso: Caso) -> None:
    caso.sesion.unlink()
    assert caso.lanza() == 2
    assert not (caso.destino / "salida.json").exists()


def test_un_json_roto_sale_con_2(caso: Caso) -> None:
    caso.sesion.write_text("{", encoding="utf-8")
    assert caso.lanza() == 2


def test_no_sigue_un_enlace_en_el_fichero(caso: Caso, tmp_path: Path) -> None:
    fuera = tmp_path / "fuera.json"
    fuera.write_text(json.dumps(SESION), encoding="utf-8")
    caso.sesion.unlink()
    caso.sesion.symlink_to(fuera)
    assert caso.lanza() == 2
    assert not (caso.destino / "salida.json").exists()


def test_no_sigue_un_enlace_en_una_carpeta_de_la_ruta(
    caso: Caso, tmp_path: Path
) -> None:
    otra = tmp_path / "otra"
    (otra / "sesion").mkdir(parents=True)
    (otra / "sesion" / "salida.json").write_text(json.dumps(SESION), encoding="utf-8")
    carpeta = caso.sesion.parent
    for hijo in carpeta.iterdir():
        hijo.unlink()
    carpeta.rmdir()
    carpeta.symlink_to(otra / "sesion")
    assert caso.lanza() == 2
    assert not (caso.destino / "salida.json").exists()


def test_una_fifo_no_se_lee(caso: Caso) -> None:
    caso.sesion.unlink()
    os.mkfifo(caso.sesion)
    assert caso.lanza() == 2


def test_el_destino_dentro_del_proyecto_es_un_error(caso: Caso) -> None:
    caso.destino = caso.proyecto / "artefacto"
    assert caso.lanza() == 2
    assert not caso.destino.exists()


def test_no_pisa_un_salida_json_que_ya_este_en_el_destino(caso: Caso) -> None:
    caso.destino.mkdir()
    (caso.destino / "salida.json").write_text("plantado", encoding="utf-8")
    assert caso.lanza() == 2
    assert (caso.destino / "salida.json").read_text(encoding="utf-8") == "plantado"


def test_no_escribe_por_un_enlace_plantado_en_el_destino(
    caso: Caso, tmp_path: Path
) -> None:
    caso.destino.mkdir()
    blanco = tmp_path / "blanco"
    (caso.destino / "salida.json").symlink_to(blanco)
    assert caso.lanza() == 2
    assert not blanco.exists()


def test_una_carpeta_no_se_lee(caso: Caso) -> None:
    caso.sesion.unlink()
    caso.sesion.mkdir()
    assert caso.lanza() == 2


def test_una_clave_del_modelo_no_rompe_el_log(
    caso: Caso, capsys: pytest.CaptureFixture[str]
) -> None:
    """La ruta de una clave desconocida es texto del modelo: sale escapada, sin
    saltos de línea (un ``::warning::`` al principio sería un comando del runner)
    y recortada."""
    clave = "x\n::warning::" + "y" * 500
    caso.escribe(SESION | {clave: 1})
    assert caso.lanza() == 1
    salida = capsys.readouterr().out
    assert not any(linea.startswith("::") for linea in salida.splitlines())
    assert "\\n::warning::" in salida
    assert "y" * 200 not in salida


@pytest.mark.parametrize("forma", ["enlace", "fifo"])
def test_un_execution_file_plantado_no_se_sigue_ni_bloquea(
    caso: Caso, tmp_path: Path, forma: str
) -> None:
    """$RUNNER_TEMP se puede escribir desde la sesión: sin enlaces ni FIFO."""
    caso.ejecucion.unlink()
    if forma == "enlace":
        otro = tmp_path / "otro.json"
        otro.write_text(json.dumps([_result()]), encoding="utf-8")
        caso.ejecucion.symlink_to(otro)
    else:
        os.mkfifo(caso.ejecucion)
    assert caso.lanza() == 0
    assert caso.final()["metricas"] is None


# ── revision.sha (T-08) ─────────────────────────────────────────────────────

REVISADA = "a1" * 20
REVISION: dict[str, Any] = {
    "version": 1,
    "tarea": "T-01",
    "issue": 3,
    "papel": "revisar",
    "intento": 1,
    "resultado": "revisado",
    "revision": {
        "veredicto": "aprobado",
        "informe": "Cumple los criterios.",
        "decisiones": ["T-01-D2"],
    },
}


def test_una_revision_lleva_el_sha_que_saco_el_workflow(caso: Caso) -> None:
    caso.escribe(REVISION)
    assert caso.lanza("--sha", REVISADA) == 0
    final = caso.final()
    assert final["revision"] == {**REVISION["revision"], "sha": REVISADA}
    assert cli.main(["salida", "validar", str(caso.destino / "salida.json")]) == 0


def test_el_sha_del_modelo_se_rechaza_aunque_coincida(caso: Caso) -> None:
    """``--sesion`` no deja que el modelo escriba ``revision.sha``."""
    revision = {**REVISION["revision"], "sha": REVISADA}
    caso.escribe({**REVISION, "revision": revision})
    assert caso.lanza("--sha", REVISADA) == 1
    assert not (caso.destino / "salida.json").exists()


def test_una_revision_sin_sha_del_workflow_no_valida(
    caso: Caso, capsys: pytest.CaptureFixture[str]
) -> None:
    caso.escribe(REVISION)
    assert caso.lanza() == 1
    assert not (caso.destino / "salida.json").exists()
    assert "revision/sha" in capsys.readouterr().out.replace(".", "/")


@pytest.mark.parametrize("sha", ["a1" * 19, "A1" * 20, "rama", ""])
def test_un_sha_mal_formado_sale_con_2(caso: Caso, sha: str) -> None:
    caso.escribe(REVISION)
    assert caso.lanza("--sha", sha) == 2
    assert not (caso.destino / "salida.json").exists()


def test_sin_revision_el_sha_no_se_anade(caso: Caso) -> None:
    """Un ``fallo`` de ``revisar`` no lleva ``revision``: el ``--sha`` no la crea."""
    fallo = {
        k: v for k, v in REVISION.items() if k not in ("revision", "resultado")
    } | {"resultado": "fallo", "motivo": "La revisión no terminó."}
    caso.escribe(fallo)
    assert caso.lanza("--sha", REVISADA) == 0
    assert "revision" not in caso.final()


# ── metricas.json: lo que se ve de la sesión (T-15) ─────────────────────────


def _hechos(caso: Caso) -> dict[str, Any]:
    return json.loads((caso.destino / "metricas.json").read_text(encoding="utf-8"))


def test_deja_metricas_json_junto_al_final(caso: Caso) -> None:
    assert caso.lanza() == 0
    hechos = _hechos(caso)
    assert hechos["metricas"] == caso.final()["metricas"]
    assert hechos["denegaciones"] == {}
    assert hechos["sin_arrancar"] is False


def test_sin_salida_del_modelo_deja_metricas_json(
    caso: Caso, capsys: pytest.CaptureFixture[str]
) -> None:
    caso.sesion.unlink()
    caso.mensajes(
        [
            _result(
                is_error=True,
                total_cost_usd=0,
                duration_ms=2000,
                permission_denials=[{"tool_name": "Bash", "tool_input": {}}],
            )
        ]
    )
    assert caso.lanza() == 2
    assert not (caso.destino / "salida.json").exists()
    assert _hechos(caso)["denegaciones"] == {"Bash": 1}
    assert _hechos(caso)["sin_arrancar"] is True
    assert "CLAUDE_CODE_OAUTH_TOKEN" in capsys.readouterr().out


def test_con_un_fichero_no_valido_tambien_deja_metricas_json(caso: Caso) -> None:
    caso.escribe({**SESION, "otra": 1})
    assert caso.lanza() == 1
    assert _hechos(caso)["metricas"] is not None


@pytest.mark.parametrize("contenido", [None, "no es json"])
def test_sin_execution_file_metricas_json_no_tiene_dato(
    caso: Caso, contenido: str | None
) -> None:
    caso.ejecucion.unlink()
    if contenido is not None:
        caso.ejecucion.write_text(contenido, encoding="utf-8")
    assert caso.lanza() == 0
    assert _hechos(caso) == {
        "metricas": None,
        "denegaciones": {},
        "fin": None,
        "sin_arrancar": False,
        "corte": None,
        "ordenes": [],
        "ordenes_omitidas": 0,
        "programas": {},
    }


# ── Cómo acabó el paso de la sesión (T-01 del hito 2) ───────────────────────


def test_un_exito_por_encima_del_tope_es_un_corte_por_el_tope(caso: Caso) -> None:
    """Los 229 turnos del piloto: hay salida.json y la acción falla igual."""
    caso.mensajes([_result(num_turns=229)])
    assert caso.lanza("--fin-sesion", "failure", "--max-turnos", "125") == 0
    assert (_hechos(caso)["corte"], _hechos(caso)["fin"]) == ("tope", None)
    assert caso.final()["metricas"]["turnos"] == 229


def test_sin_execution_file_un_paso_que_falla_es_otro_fallo(caso: Caso) -> None:
    caso.ejecucion.unlink()
    assert caso.lanza("--fin-sesion", "failure", "--max-turnos", "275") == 0
    assert _hechos(caso)["corte"] == "fallo"


def test_un_paso_que_acaba_bien_no_es_un_corte(caso: Caso) -> None:
    assert caso.lanza("--fin-sesion", "success", "--max-turnos", "275") == 0
    assert _hechos(caso)["corte"] is None


@pytest.mark.parametrize(
    "mala",
    [
        {"tool_name": "Bash", "tool_input": {"command": "ls \ud83d"}},
        {"tool_name": "\ud83d", "tool_input": {"command": "\ud83d"}},
        {"tool_name": "Bash", "tool_input": ["ls"]},
        {"tool_name": "Bash"},
        "Bash",
    ],
)
def test_ninguna_denegacion_rara_cuesta_la_entrega(caso: Caso, mala: Any) -> None:
    caso.mensajes([_result(permission_denials=[mala])])
    assert caso.lanza() == 0
    assert caso.final()["resultado"] == "pr-listo"
    assert len(_hechos(caso)["ordenes"]) == (0 if mala == "Bash" else 1)


def test_un_fallo_al_filtrar_no_cuesta_la_entrega(
    caso: Caso, monkeypatch: pytest.MonkeyPatch
) -> None:
    def falla(_texto: str) -> str:
        raise RuntimeError("el filtro falla")

    monkeypatch.setattr(redaction, "clean", falla)
    caso.mensajes([_result(permission_denials=[{"tool_name": "Bash"}])])
    assert caso.lanza() == 0
    assert caso.final()["resultado"] == "pr-listo"
    assert _hechos(caso)["denegaciones"] == {"Bash": 1}
