"""Tests de ``menairos publicar`` (T-05, 1.ª parte: implementar y corregir).

Cada test pasa por la CLI, con el doble de GitHub y git de verdad contra un
``origin`` en una carpeta (``ayuda_publicar``). Los datos son sintéticos.
"""

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from ayuda_publicar import (
    EJECUCION,
    ISSUE,
    RAMA,
    REPO,
    URL,
    Escenario,
    crea,
    salida,
    sin_metricas,
)
from ayuda_sincronizar import git
from doble_github import APP_BOT, IMPOSTOR_BOT, FakeGitHub, user

from menairos import app_comments as ac
from menairos import cli, publisher
from menairos.publisher_git import ISOLATED, NO_HOOKS, Pushed, Workspace
from menairos.synchronization import closing_issue

AHORA = "2026-12-05T17:46:56Z"
RUN_URL = f"https://github.com/{REPO}/actions/runs/{EJECUCION}"
ISSUE_PATH = f"repos/{REPO}/issues/{ISSUE}"


@pytest.fixture
def esc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, doble_github: FakeGitHub
) -> Escenario:
    monkeypatch.setattr(
        publisher, "_utc_now", lambda: datetime(2026, 12, 5, 17, 46, 56, tzinfo=UTC)
    )
    return crea(tmp_path, monkeypatch, doble_github)


def _lista(esc: Escenario, documento: Any | None = None, *ficheros: str) -> str:
    """Una rama de T-05 con commits, su bundle y su salida; la punta."""
    punta = esc.commit(esc.main, *(ficheros or ("a.txt",)))
    esc.bundle()
    esc.escribe(documento if documento is not None else salida())
    return punta


def _escrituras(doble: FakeGitHub) -> list[str]:
    return [c.describe() for c in doble.calls if c.method != "GET"]


def _marcas(esc: Escenario) -> list[ac.Mark | None]:
    return [ac.read_mark(cuerpo) for cuerpo in esc.comentarios()]


def _fallo(esc: Escenario, motivo: str, papel: str = "implementar") -> str:
    ruta = esc.artefacto / "salida.json"
    datos = ruta.read_bytes() if ruta.is_file() else b""
    marca = ac.Mark("fallo", 1, "T-05", papel, 1, EJECUCION, ac.output_digest(datos))
    return ac.failure_comment(marca, ISSUE, RUN_URL, motivo)


def _estado(esc: Escenario) -> tuple[object, ...]:
    """Lo que hay en GitHub; sin los SHA, que cambian de un escenario a otro."""
    pulls = [(p["title"], p["body"]) for p in esc.doble.pulls.values()]
    return esc.punta() is not None, pulls, esc.comentarios(), esc.etiquetas()


# ── implementar con pr-listo ────────────────────────────────────────────────


def test_sube_la_rama_abre_el_pr_comenta_y_quita_en_curso(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    punta = _lista(esc)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 0
    assert informe is not None and informe["ok"] and informe["rama"] == RAMA
    assert esc.punta() == punta
    [pr] = esc.doble.pulls.values()
    assert pr["title"] == "feat: publicador (T-05)"
    assert pr["head"] == pr["head"] | {"ref": RAMA, "sha": punta}
    assert pr["user"]["login"] == "menairos-agente[bot]"
    assert closing_issue(pr["body"]) == (ISSUE, 1)
    assert f"- PR abierto: {AHORA}" in pr["body"].split("\n")
    assert ac.opened_value(pr["body"]) == AHORA
    assert [m.kind if m else None for m in _marcas(esc)] == ["sesion", "metricas"]
    assert ac.texts(esc.comentarios()[0]) == {
        "plan": "## 1. Contexto\n\nEl plan.",
        "revision_plan": "Plan aprobado sin hallazgos.",
    }
    assert esc.etiquetas() == ["tipo:tarea"]
    assert _escrituras(esc.doble) == [
        f"POST repos/{REPO}/pulls",
        f"POST {ISSUE_PATH}/comments",
        f"POST {ISSUE_PATH}/comments",
        f"DELETE {ISSUE_PATH}/labels/en-curso",
    ]
    [push] = esc.sistema.pushes()
    assert push[-1] == f"refs/publicador/rama:refs/heads/{RAMA}"
    assert "--force" not in push and "-f" not in push
    assert not any(w.startswith("+") for w in push)


def test_repetirlo_no_escribe_nada(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc)
    assert esc.publica(capsys)[0] == 0
    antes = _estado(esc)
    llamadas = len(esc.doble.calls)
    assert esc.publica(capsys)[0] == 0
    assert _estado(esc) == antes
    assert _escrituras(esc.doble)[4:] == []
    assert len(esc.sistema.pushes()) == 1
    assert len(esc.doble.calls) > llamadas


def _limpio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[tuple[object, ...], list[int]]:
    """El estado final de una ejecución sin cortes y el número de cada escritura."""
    monkeypatch.setattr("menairos.github.default_sleep", lambda segundos: None)
    otro = crea(tmp_path / "limpio", monkeypatch, FakeGitHub())
    monkeypatch.setattr("menairos.github.default_transport", lambda: otro.doble)
    _lista(otro)
    assert cli.main(otro.argv()) == 0
    numeros = [n for n, c in enumerate(otro.doble.calls, 1) if c.method != "GET"]
    return _estado(otro), numeros


@pytest.mark.parametrize("guardada", [False, True], ids=["rechazada", "guardada"])
@pytest.mark.parametrize("escritura", range(4))
def test_un_corte_en_cada_escritura_acaba_igual_al_repetir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    escritura: int,
    guardada: bool,
) -> None:
    monkeypatch.setattr(
        publisher, "_utc_now", lambda: datetime(2026, 12, 5, 17, 46, 56, tzinfo=UTC)
    )
    limpio, numeros = _limpio(tmp_path, monkeypatch)
    capsys.readouterr()
    assert len(numeros) == 4  # el PR, dos comentarios y la etiqueta
    doble = FakeGitHub()
    monkeypatch.setattr("menairos.github.default_transport", lambda: doble)
    esc = crea(tmp_path / "cortado", monkeypatch, doble)
    _lista(esc)
    doble.fail(502, call=numeros[escritura], apply=guardada)
    codigo, _, error = esc.publica(capsys)
    assert codigo == 2 and "menairos publicar: error:" in error
    assert esc.publica(capsys)[0] == 0
    assert _estado(esc) == limpio


def test_un_push_que_no_llega_sale_con_2_y_al_repetir_sube(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    punta = _lista(esc)
    esc.sistema.push = "falla"
    codigo, informe, error = esc.publica(capsys)
    assert (codigo, informe) == (2, None)
    assert "git push falló" in error
    assert _escrituras(esc.doble) == [] and esc.punta() is None
    esc.sistema.push = None
    assert esc.publica(capsys)[0] == 0
    assert esc.punta() == punta


def test_un_pr_que_ya_existe_al_crearlo_se_vuelve_a_leer(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc)
    esc.doble.fail(422, method="POST", path=f"repos/{REPO}/pulls", apply=True)
    assert esc.publica(capsys)[0] == 0
    assert len(esc.doble.pulls) == 1
    assert closing_issue(next(iter(esc.doble.pulls.values()))["body"]) == (ISSUE, 1)


def test_en_curso_quitada_entretanto_no_es_un_error(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc)
    esc.doble.fail(404, method="DELETE")
    assert esc.publica(capsys)[0] == 0


def test_el_titulo_va_tal_cual_y_el_cuerpo_sin_nada_oculto(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    titulo = "t" * 250 + "<!--x"
    cuerpo = "Fixes #9 <!-- oculto -->\n\n## Closes #9\n"
    _lista(esc, salida(pr={"titulo": titulo, "cuerpo": cuerpo}))
    assert esc.publica(capsys)[0] == 0
    [pr] = esc.doble.pulls.values()
    assert pr["title"] == titulo
    assert "<!--" not in pr["body"]
    assert closing_issue(pr["body"]) == (ISSUE, 1)
    assert "#9" not in re.sub(r"<code>[^<]*</code>", "", pr["body"])


# ── Lo que no encaja: solo el comentario de fallo ───────────────────────────


def _solo_el_fallo(esc: Escenario, motivo: str, informe: dict[str, Any] | None) -> None:
    assert informe is not None
    assert (informe["codigo"], informe["motivo"], informe["ok"]) == (1, motivo, False)
    assert sin_metricas(esc.comentarios()) == [_fallo(esc, motivo)]
    assert esc.doble.pulls == {}
    assert esc.punta() is None
    assert esc.etiquetas() == ["tipo:tarea", "en-curso"]
    # El fallo y las métricas.
    assert _escrituras(esc.doble) == [f"POST {ISSUE_PATH}/comments"] * 2


@pytest.mark.parametrize(
    ("contenido", "motivo"),
    [
        (None, "sin-salida"),
        ("{roto", "salida-ilegible"),
        ('{"a": 1, "a": 2}', "salida-ilegible"),
        (salida(pr=None), "salida-invalida"),
        ({**salida(), "rama": RAMA}, "salida-invalida"),
        (salida(issue=2), "otra-ejecucion"),
        (salida(tarea="T-04"), "otra-ejecucion"),
        (salida(papel="corregir"), "otra-ejecucion"),
        (salida(intento=2), "otra-ejecucion"),
    ],
    ids=[
        "falta",
        "json-roto",
        "clave-repetida",
        "esquema",
        "con-rama",
        "issue",
        "tarea",
        "papel",
        "intento",
    ],
)
def test_una_salida_que_no_vale_solo_deja_el_fallo(
    esc: Escenario, capsys: pytest.CaptureFixture[str], contenido: Any, motivo: str
) -> None:
    esc.commit(esc.main, "a.txt")
    esc.bundle()
    if contenido is not None:
        if isinstance(contenido, dict) and contenido.get("pr", 1) is None:
            del contenido["pr"]
        esc.escribe(contenido)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1
    _solo_el_fallo(esc, motivo, informe)
    assert esc.sistema.git == []  # ni siquiera mira el bundle


def test_sin_carpeta_de_artefacto_es_un_fallo_sin_salida(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.artefacto.rmdir()
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1
    _solo_el_fallo(esc, "sin-salida", informe)


def test_una_salida_mas_grande_de_1_mib_es_invalida(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.escribe(" " * (1024 * 1024 + 1))
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1
    _solo_el_fallo(esc, "salida-invalida", informe)


def test_sin_bundle_con_pr_listo(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.escribe(salida())
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1
    _solo_el_fallo(esc, "sin-bundle", informe)


def test_un_bundle_que_no_es_un_bundle(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.escribe(salida())
    (esc.artefacto / "rama.bundle").write_text("no soy un bundle\n", encoding="utf-8")
    _solo_el_fallo(esc, "bundle-invalido", esc.publica(capsys)[1])


def test_un_bundle_con_dos_ramas(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.commit(esc.main, "b.txt", rama="feat/h1-otra")
    _lista(esc)
    esc.bundle(f"refs/heads/{RAMA}", "refs/heads/feat/h1-otra")
    _solo_el_fallo(esc, "bundle-invalido", esc.publica(capsys)[1])


def test_un_bundle_al_que_le_faltan_commits(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    previo = esc.commit(esc.main, "previo.txt")
    esc.commit(previo, "a.txt")
    esc.bundle(f"refs/heads/{RAMA}", excluye=previo)  # previo no está en GitHub
    esc.escribe(salida())
    _solo_el_fallo(esc, "bundle-invalido", esc.publica(capsys)[1])


def test_un_bundle_incremental_desde_main_vale(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    punta = esc.commit(esc.main, "a.txt")
    esc.bundle(f"refs/heads/{RAMA}", excluye=esc.main)
    esc.escribe(salida())
    assert esc.publica(capsys)[0] == 0
    assert esc.punta() == punta


@pytest.mark.parametrize(
    "ref", ["refs/heads/feat/h1-otra", f"refs/tags/{RAMA}", f"refs/remotes/x/{RAMA}"]
)
def test_la_rama_del_bundle_no_es_la_del_issue(
    esc: Escenario, capsys: pytest.CaptureFixture[str], ref: str
) -> None:
    punta = esc.commit(esc.main, "a.txt", rama="feat/h1-otra")
    git(esc.trabajo, "update-ref", ref, punta)
    esc.bundle(ref)
    esc.escribe(salida())
    _solo_el_fallo(esc, "rama-ajena", esc.publica(capsys)[1])


def test_una_rama_que_no_parte_del_main_esperado(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    git(esc.trabajo, "switch", "-q", "--orphan", RAMA)
    (esc.trabajo / "suelto.txt").write_text("x\n", encoding="utf-8")
    git(esc.trabajo, "add", "suelto.txt")
    git(esc.trabajo, "commit", "-q", "-m", "feat: suelto")
    esc.bundle()
    esc.escribe(salida())
    _solo_el_fallo(esc, "base-ajena", esc.publica(capsys)[1])


def test_una_rama_desde_un_main_mas_viejo_que_el_esperado(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    viejo = esc.main
    esc.main = esc.avanza_main()
    esc.commit(viejo, "a.txt")
    esc.bundle()
    esc.escribe(salida())
    _solo_el_fallo(esc, "base-ajena", esc.publica(capsys)[1])


def test_un_main_esperado_que_no_esta_en_main(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    fuera = esc.commit(esc.main, "fuera.txt", rama="feat/h1-otra")
    esc.sube("feat/h1-otra", fuera)
    _lista(esc)
    codigo, informe, _ = esc.publica(capsys, main=fuera)
    assert codigo == 1
    _solo_el_fallo(esc, "base-ajena", informe)


def test_una_rama_sin_commits_propios(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    git(esc.trabajo, "branch", "-f", RAMA, esc.main)
    esc.bundle()
    esc.escribe(salida())
    _solo_el_fallo(esc, "sin-commits", esc.publica(capsys)[1])


def test_la_rama_ya_existe_en_github_con_otra_punta(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    otra = esc.commit(esc.main, "viejo.txt")
    esc.sube(RAMA, otra)
    _lista(esc)  # vuelve a crear la rama desde main
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "rama-existente"
    assert esc.punta() == otra
    assert sin_metricas(esc.comentarios()) == [_fallo(esc, "rama-existente")]


def test_github_rechaza_el_push(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc)
    esc.sistema.push = "rechaza"
    _solo_el_fallo(esc, "push-rechazado", esc.publica(capsys)[1])


def test_el_fallo_no_se_repite_al_repetir(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.escribe("{roto")
    assert esc.publica(capsys)[0] == 1
    assert esc.publica(capsys)[0] == 1
    assert len(sin_metricas(esc.comentarios())) == 1


# ── Los otros resultados: ningún código ─────────────────────────────────────


def test_escalado_comenta_pone_necesita_pedro_y_quita_en_curso_sin_pr(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """Desde #212 guarda la rama (tests/test_publicar_guardar.py), sin PR."""
    punta = _lista(esc, salida("escalado"))
    assert esc.publica(capsys)[0] == 0
    assert esc.punta() == punta and esc.doble.pulls == {}
    assert [m.kind if m else None for m in _marcas(esc)] == [
        "sesion",
        "escalado",
        "metricas",
    ]
    assert ac.texts(esc.comentarios()[1])["pregunta"] == "¿A o B?"
    assert esc.etiquetas() == ["tipo:tarea", "necesita-pedro"]


@pytest.mark.parametrize(("resultado", "sale"), [("fallo", 1), ("plan-rechazado", 0)])
def test_fallo_y_plan_rechazado_dejan_el_plan_y_en_curso_sin_subir(
    esc: Escenario, capsys: pytest.CaptureFixture[str], resultado: str, sale: int
) -> None:
    _lista(esc, salida(resultado))
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == sale and informe is not None and informe["motivo"] is None
    assert esc.punta() is None and esc.doble.pulls == {}
    assert esc.etiquetas() == ["tipo:tarea", "en-curso"]
    textos = ac.texts(esc.comentarios()[0])
    assert set(textos) == {"motivo", "plan", "revision_plan"}
    assert [m.kind if m else None for m in _marcas(esc)] == ["sesion", "metricas"]
    assert esc.sistema.git == []


def test_las_metricas_sin_dato(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc, salida("fallo", metricas=None))
    assert esc.publica(capsys)[0] == 1
    assert (
        "Sin dato: la sesión no dejó un `result` con sus métricas.\n"
        in esc.comentarios()[1]
    )


# ── corregir ────────────────────────────────────────────────────────────────


def _con_pr(esc: Escenario, cuerpo: str = "") -> str:
    """La rama de T-05 ya en GitHub con su PR abierto; su cabeza."""
    cabeza = esc.commit(esc.main, "a.txt")
    esc.sube(RAMA, cabeza)
    esc.doble.add_pull(
        RAMA,
        cuerpo or ac.pull_body(salida()["pr"]["cuerpo"], ISSUE, "2026-12-01T09:00:00Z"),
        title="feat: publicador (T-05)",
        created_at="2026-12-01T09:00:05Z",
        head_sha=cabeza,
    )
    return cabeza


def test_corregir_sube_un_avance_rapido_y_actualiza_el_pr(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza = _con_pr(esc)
    punta = esc.commit(cabeza, "b.txt")
    esc.bundle()
    nuevo = salida(papel="corregir", plan=None)
    del nuevo["plan"]
    nuevo["pr"]["cuerpo"] += "\n## Ajustes de la revisión\n\nCambios.\n"
    esc.escribe(nuevo)
    codigo, _, _ = esc.publica(capsys, papel="corregir", cabeza=cabeza)
    assert codigo == 0
    assert esc.punta() == punta
    [pr] = [p for p in esc.doble.pulls.values()]
    assert "## Ajustes de la revisión" in pr["body"]
    assert ac.opened_value(pr["body"]) == "2026-12-01T09:00:00Z"
    assert f"PATCH repos/{REPO}/pulls/{pr['number']}" in _escrituras(esc.doble)
    assert esc.etiquetas() == ["tipo:tarea"]
    assert esc.publica(capsys, papel="corregir", cabeza=cabeza)[0] == 0  # repetición
    assert len(esc.sistema.pushes()) == 1


def test_corregir_un_conflicto_sube_el_merge_de_main_como_avance_rapido(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """T-10: la corrección incorpora main en la rama; el merge avanza la cabeza."""
    cabeza = _con_pr(esc)
    nuevo_main = esc.avanza_main()
    git(esc.trabajo, "switch", "-q", "-C", RAMA, cabeza)
    git(esc.trabajo, "merge", "-q", "--no-edit", nuevo_main)
    punta = git(esc.trabajo, "rev-parse", "HEAD")
    esc.bundle()
    esc.escribe(salida(papel="corregir"))
    codigo, _, _ = esc.publica(capsys, papel="corregir", cabeza=cabeza, main=nuevo_main)
    assert codigo == 0
    assert esc.punta() == punta
    assert git(esc.trabajo, "rev-parse", f"{punta}^1") == cabeza


def test_corregir_toma_created_at_si_el_cuerpo_no_tiene_la_hora(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza = _con_pr(esc, cuerpo="sin métricas")
    esc.commit(cabeza, "b.txt")
    esc.bundle()
    esc.escribe(salida(papel="corregir"))
    assert esc.publica(capsys, papel="corregir", cabeza=cabeza)[0] == 0
    [pr] = esc.doble.pulls.values()
    assert ac.opened_value(pr["body"]) == "2026-12-01T09:00:05Z"


def test_corregir_que_no_es_avance_rapido(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza = _con_pr(esc)
    esc.commit(esc.main, "otra-cosa.txt")  # desde main, no desde la cabeza
    esc.bundle()
    esc.escribe(salida(papel="corregir"))
    codigo, informe, _ = esc.publica(capsys, papel="corregir", cabeza=cabeza)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "no-avance-rapido"
    assert esc.punta() == cabeza
    assert sin_metricas(esc.comentarios()) == [
        _fallo(esc, "no-avance-rapido", "corregir")
    ]


def test_corregir_cuando_la_rama_ya_se_movio(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza = _con_pr(esc)
    otra = esc.commit(cabeza, "de-otro.txt", rama="otra")
    esc.sube(RAMA, otra)
    esc.commit(cabeza, "b.txt")
    esc.bundle()
    esc.escribe(salida(papel="corregir"))
    codigo, informe, _ = esc.publica(capsys, papel="corregir", cabeza=cabeza)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "no-avance-rapido"
    assert esc.punta() == otra


def test_corregir_sin_commits_nuevos(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza = _con_pr(esc)
    esc.bundle()
    esc.escribe(salida(papel="corregir"))
    codigo, informe, _ = esc.publica(capsys, papel="corregir", cabeza=cabeza)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "sin-commits"


def test_corregir_sin_pr_abierto(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza = esc.commit(esc.main, "a.txt")
    esc.sube(RAMA, cabeza)
    esc.commit(cabeza, "b.txt")
    esc.bundle()
    esc.escribe(salida(papel="corregir"))
    codigo, informe, _ = esc.publica(capsys, papel="corregir", cabeza=cabeza)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "sin-pr"
    assert esc.punta() == cabeza


# ── Entradas que no valen: salida 2 sin escribir nada ───────────────────────


@pytest.mark.parametrize(
    ("cuerpo", "autor"),
    [
        ("Sin marca.", None),
        ("<!-- menairos:tarea=T-04 hito=1 -->", None),
        ("<!-- menairos:tarea=T-05 hito=2 -->", None),
        ("<!-- menairos:tarea=T-05 hito=1 -->", user("otra-persona")),
        ("```\n<!-- menairos:tarea=T-05 hito=1 -->\n```", None),
    ],
    ids=["sin-marca", "otra-tarea", "otro-hito", "autor-ajeno", "marca-en-codigo"],
)
def test_un_issue_que_no_es_el_de_la_tarea(
    esc: Escenario,
    capsys: pytest.CaptureFixture[str],
    cuerpo: str,
    autor: dict[str, str] | None,
) -> None:
    _lista(esc)
    esc.doble.issues[ISSUE]["body"] = cuerpo
    if autor is not None:
        esc.doble.issues[ISSUE]["user"] = autor
    codigo, informe, error = esc.publica(capsys)
    assert (codigo, informe) == (2, None)
    assert "no lleva la marca de T-05 del hito 1" in error
    assert _escrituras(esc.doble) == [] and esc.sistema.git == []


@pytest.mark.parametrize(
    ("cambios", "texto"),
    [
        ({"papel": "corregir"}, "--cabeza"),
        ({"cabeza": "c" * 40}, "--cabeza solo va con --papel corregir"),
        ({"main": "abc"}, "--main tiene que ser un commit"),
        ({"papel": "corregir", "cabeza": "abc"}, "--cabeza tiene que ser un commit"),
        ({"repo": "sin-barra"}, "--repo"),
    ],
)
def test_entradas_mal_formadas(
    esc: Escenario,
    capsys: pytest.CaptureFixture[str],
    cambios: dict[str, str],
    texto: str,
) -> None:
    _lista(esc)
    papel = cambios.pop("papel", "implementar")
    codigo, informe, error = esc.publica(capsys, papel, **cambios)
    assert (codigo, informe) == (2, None)
    assert texto in error
    assert esc.doble.calls == []


@pytest.mark.parametrize(
    ("papel", "tarea"),
    [("otro", "T-05"), ("implementar", "T-5"), ("revisar", "Cierre")],
)
def test_un_papel_o_una_tarea_que_la_cli_no_admite(
    esc: Escenario, papel: str, tarea: str
) -> None:
    with pytest.raises(SystemExit) as salida_cli:
        cli.main(esc.argv(papel, tarea=tarea))
    assert salida_cli.value.code == 2
    assert esc.doble.calls == []


def test_una_rama_sin_yaml_en_main_es_un_error_de_entradas(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc)
    codigo, _, error = esc.publica(capsys, hito="2")
    assert codigo == 2
    assert "no lleva la marca de T-05 del hito 2" in error


# ── No ejecuta nada del repo ────────────────────────────────────────────────


def test_ningun_hook_corre_y_git_no_lee_la_configuracion_de_la_maquina(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    hooks = esc.tmp / "hooks"
    hooks.mkdir()
    rastro = esc.tmp / "rastro"
    for nombre in ("pre-push", "reference-transaction", "post-checkout", "post-merge"):
        hook = hooks / nombre
        hook.write_text(f"#!/bin/sh\necho {nombre} >> {rastro}\n", encoding="utf-8")
        hook.chmod(0o755)
    esc.sistema.hooks = hooks
    _lista(esc)
    assert esc.publica(capsys)[0] == 0
    assert not rastro.exists()
    for orden, entorno in zip(esc.sistema.git, esc.sistema.envs, strict=True):
        assert " ".join(NO_HOOKS) in " ".join(orden)
        assert entorno == entorno | ISOLATED


def test_solo_las_ordenes_de_red_llevan_la_credencial_y_van_a_github(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc)
    assert esc.publica(capsys)[0] == 0
    red = {"fetch", "ls-remote", "push"}
    for orden, sub in zip(esc.sistema.git, esc.sistema.subcomandos(), strict=True):
        credencial = "credential.helper=!gh auth git-credential" in orden
        assert credencial == (sub in red and "origin" in orden), orden
    assert ["remote", "add", "origin", URL] == esc.sistema.git[1][-4:]


def test_no_fusiona(esc: Escenario, capsys: pytest.CaptureFixture[str]) -> None:
    _lista(esc)
    assert esc.publica(capsys)[0] == 0
    assert not [c for c in esc.doble.calls if "merge" in c.path]


# ── Lo que imprime ──────────────────────────────────────────────────────────

ORDEN = "\n::error::inyectada\n"
AVISOS_FIJOS = {f"::warning title=Menairos::{texto}" for texto in ac.WARNINGS.values()}
"""Las únicas órdenes al runner que escribe: las suyas, de una lista cerrada."""


@pytest.mark.parametrize("valida", [True, False])
def test_no_imprime_nada_del_modelo(
    esc: Escenario, capsys: pytest.CaptureFixture[str], valida: bool
) -> None:
    documento = salida(
        plan=f"plan{ORDEN}",
        pr={"titulo": f"t{ORDEN}"[:200], "cuerpo": f"c{ORDEN}"},
    )
    if not valida:
        documento["pr"]["titulo"] = "x" * 300 + ORDEN
    _lista(esc, documento)
    for json_ in (True, False):
        argv = esc.argv()
        if not json_:
            argv.remove("--json")
        cli.main(argv)
        salida_cli = capsys.readouterr()
        for texto in (salida_cli.out, salida_cli.err):
            assert "inyectada" not in texto
            ordenes = {x for x in texto.split("\n") if x.startswith("::")}
            assert ordenes <= AVISOS_FIJOS
        assert "\n::" not in f"\n{salida_cli.out}"


def test_la_salida_de_texto_dice_los_pasos_y_el_fallo(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.escribe("{roto")
    argv = esc.argv()
    argv.remove("--json")
    assert cli.main(argv) == 1
    texto = capsys.readouterr().out
    assert texto.startswith(f"menairos publicar · {REPO} · #{ISSUE}\n")
    assert "Intento fallido: salida-ilegible (`salida.json` no se puede leer)." in texto


# ── Las marcas: de la App y de esta salida ──────────────────────────────────


def test_un_comentario_de_otra_cuenta_con_la_misma_marca_no_cuenta(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc)
    huella = ac.output_digest((esc.artefacto / "salida.json").read_bytes())
    marca = ac.Mark("sesion", 1, "T-05", "implementar", 1, EJECUCION, huella)
    esc.doble.add_comment(ISSUE, marca.text + "\nfalso", author=None)
    esc.doble.add_comment(ISSUE, marca.text + "\nfalso", author=user("ejemplo"))
    assert esc.publica(capsys)[0] == 0
    assert [m.kind if m else None for m in _marcas(esc)][2:] == ["sesion", "metricas"]


@pytest.mark.parametrize("campo", ["intento", "ejecucion", "huella"])
def test_la_marca_de_otra_sesion_no_tapa_la_nueva(
    esc: Escenario, capsys: pytest.CaptureFixture[str], campo: str
) -> None:
    _lista(esc, salida("fallo"))
    huella = ac.output_digest((esc.artefacto / "salida.json").read_bytes())
    valores: dict[str, Any] = {"intento": 1, "ejecucion": EJECUCION, "huella": huella}
    valores[campo] = {"intento": 2, "ejecucion": 7, "huella": "f" * 16}[campo]
    marca = ac.Mark(
        "sesion",
        1,
        "T-05",
        "implementar",
        valores["intento"],
        valores["ejecucion"],
        valores["huella"],
    )
    esc.doble.add_comment(ISSUE, marca.text, author=APP_BOT)
    assert esc.publica(capsys)[0] == 1
    assert [m.kind if m else None for m in _marcas(esc)] == [
        "sesion",
        "sesion",
        "metricas",
    ]


@pytest.mark.parametrize(
    "autor",
    [IMPOSTOR_BOT, user("ejemplo"), user("menairos-agente[bot]")],
    ids=["bot-con-otro-id", "dueno", "usuario-con-el-login-de-la-app"],
)
def test_la_misma_marca_de_otro_autor_no_cuenta_como_publicada(
    esc: Escenario, capsys: pytest.CaptureFixture[str], autor: dict[str, Any]
) -> None:
    """Solo la App, con su id, escribe sus comentarios (T-03)."""
    _lista(esc, salida("fallo"))
    huella = ac.output_digest((esc.artefacto / "salida.json").read_bytes())
    for tipo in ("sesion", "metricas"):
        marca = ac.Mark(tipo, 1, "T-05", "implementar", 1, EJECUCION, huella)
        esc.doble.add_comment(ISSUE, marca.text, author=autor)
    assert esc.publica(capsys)[0] == 1
    de_la_app = [
        ac.read_mark(c["body"])
        for c in esc.doble.comments[ISSUE]
        if c["user"] == APP_BOT
    ]
    assert [m.kind if m else None for m in de_la_app] == ["sesion", "metricas"]


def test_repetir_el_workflow_entero_publica_la_sesion_nueva(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc, salida("fallo"))
    assert esc.publica(capsys)[0] == 1
    esc.escribe(salida("fallo", motivo="Otra vez."))
    assert esc.publica(capsys)[0] == 1
    assert [m.kind if m else None for m in _marcas(esc)] == ["sesion", "metricas"] * 2
    assert json.loads(esc.salidas[-1])["motivo"] is None


def test_corregir_no_abre_otro_pr_si_el_suyo_se_cierra_a_medias(
    esc: Escenario, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    cabeza = _con_pr(esc)
    punta = esc.commit(cabeza, "b.txt")
    esc.bundle()
    esc.escribe(salida(papel="corregir"))
    original = Workspace.push

    def y_lo_cierran(self: Workspace, branch: str) -> Pushed:
        for pull in esc.doble.pulls.values():
            pull["state"] = "closed"
        return original(self, branch)

    monkeypatch.setattr(Workspace, "push", y_lo_cierran)
    codigo, informe, error = esc.publica(capsys, papel="corregir", cabeza=cabeza)
    assert (codigo, informe) == (2, None)
    assert "se cerró mientras se publicaba" in error
    assert esc.punta() == punta
    assert len(esc.doble.pulls) == 1
    assert f"POST repos/{REPO}/pulls" not in _escrituras(esc.doble)


# ── Solo los PR de un autor de confianza son de la rama (T-03, P6) ──────────


def test_implementar_con_un_pr_ajeno_en_la_rama_no_sube(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc)
    esc.doble.add_pull(RAMA, "ajeno", author=user("otra-persona"))
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "pr-ajeno"
    assert esc.punta() is None
    assert sin_metricas(esc.comentarios()) == [_fallo(esc, "pr-ajeno")]
    assert _escrituras(esc.doble) == [f"POST {ISSUE_PATH}/comments"] * 2


def test_un_pr_ajeno_abierto_tras_el_push_es_un_fallo_y_no_un_bucle(
    esc: Escenario, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    punta = _lista(esc)
    original = Workspace.push

    def y_abren_otro(self: Workspace, branch: str) -> Pushed:
        hecho = original(self, branch)
        esc.doble.add_pull(RAMA, "ajeno", author=user("otra-persona"))
        return hecho

    monkeypatch.setattr(Workspace, "push", y_abren_otro)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "pr-ajeno"
    assert esc.punta() == punta
    [comentario] = sin_metricas(esc.comentarios())
    huella = ac.output_digest((esc.artefacto / "salida.json").read_bytes())
    marca = ac.Mark("fallo", 1, "T-05", "implementar", 1, EJECUCION, huella)
    assert comentario == ac.failure_comment(
        marca, ISSUE, RUN_URL, "pr-ajeno", pushed=True
    )
    assert "subió la rama de la sesión" in comentario
    assert len(esc.doble.pulls) == 1
    assert esc.publica(capsys)[0] == 1  # repetirlo no escribe otro fallo
    assert sin_metricas(esc.comentarios()) == [comentario]


@pytest.mark.parametrize(
    "autor",
    [user("otra-persona"), IMPOSTOR_BOT, None],
    ids=["otra-persona", "bot-con-otro-id", "sin-autor"],
)
def test_corregir_con_solo_un_pr_ajeno(
    esc: Escenario, capsys: pytest.CaptureFixture[str], autor: dict[str, Any] | None
) -> None:
    cabeza = esc.commit(esc.main, "a.txt")
    esc.sube(RAMA, cabeza)
    esc.doble.add_pull(RAMA, "ajeno", author=autor, head_sha=cabeza)
    esc.commit(cabeza, "b.txt")
    esc.bundle()
    esc.escribe(salida(papel="corregir"))
    codigo, informe, _ = esc.publica(capsys, papel="corregir", cabeza=cabeza)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "pr-ajeno"
    assert esc.punta() == cabeza
    assert [p["body"] for p in esc.doble.pulls.values()] == ["ajeno"]


def test_corregir_con_el_pr_de_la_app_actualiza_ese(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza = esc.commit(esc.main, "a.txt")
    esc.sube(RAMA, cabeza)
    esc.doble.add_pull(RAMA, "", author=APP_BOT, head_sha=cabeza)
    esc.commit(cabeza, "b.txt")
    esc.bundle()
    esc.escribe(salida(papel="corregir"))
    assert esc.publica(capsys, papel="corregir", cabeza=cabeza)[0] == 0
    [pr] = esc.doble.pulls.values()
    assert closing_issue(pr["body"]) == (ISSUE, 1)


# ── Las decisiones de Pedro citan su respuesta (T-14) ───────────────────────

DECISIONES = "docs/specs/hito-1/decisiones/T-05.yaml"


def _decision(ident: str, por: str = "pedro", respuesta: str | None = None) -> str:
    lineas = [
        f"  - id: {ident}",
        "    decision: La constante se llama SALUDO_BASE",
        "    motivo: Lo respondió Pedro",
        "    alternativas: [SALUDO]",
        "    reversibilidad: reversible",
        "    impacto: bajo",
        f"    decidido_por: {por}",
    ]
    if por == "agente":
        lineas.append("    por_que_no_escalo: Reversible y de impacto bajo")
    if respuesta is not None:
        lineas.append(f"    respuesta: {respuesta}")
    return "\n".join(lineas) + "\n"


def _fichero(tarea: str, *decisiones: str) -> str:
    return f"tarea: {tarea}\ndecisiones:\n" + "".join(decisiones)


def _con_ficheros(esc: Escenario, desde: str, ficheros: dict[str, str]) -> str:
    """Un commit en la rama de T-05 con esos ficheros; su punta."""
    git(esc.trabajo, "switch", "-q", "-C", RAMA, desde)
    for ruta, texto in ficheros.items():
        destino = esc.trabajo / ruta
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
        git(esc.trabajo, "add", ruta)
    git(esc.trabajo, "commit", "-q", "-m", "feat: decisiones")
    return git(esc.trabajo, "rev-parse", "HEAD")


def _responde(esc: Escenario, escalado: str = "10:00:00") -> str:
    """Un escalado de la App y la respuesta de Pedro; la URL de la respuesta."""
    marca = ac.Mark("escalado", 1, "T-05", "implementar", 1, 7, "0" * 16)
    esc.doble.add_comment(
        ISSUE,
        f"{marca.text}\n### Escalado\n",
        APP_BOT,
        created_at=f"2026-12-05T{escalado}Z",
    )
    hora = int(escalado[:2])
    respuesta = esc.doble.add_comment(
        ISSUE, "B, en mayúsculas", created_at=f"2026-12-05T{hora:02d}:05:00Z"
    )
    esc.doble.add_event(
        ISSUE, "unlabeled", "necesita-pedro", created_at=f"2026-12-05T{hora:02d}:06:00Z"
    )
    return respuesta["html_url"]


def test_una_decision_de_pedro_con_su_respuesta_se_sube(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    url = _responde(esc)
    punta = _con_ficheros(
        esc,
        esc.main,
        {DECISIONES: _fichero("T-05", _decision("T-05-D1", respuesta=url))},
    )
    esc.bundle()
    esc.escribe(salida())
    assert esc.publica(capsys)[0] == 0
    assert esc.punta() == punta


@pytest.mark.parametrize(
    "respuesta",
    [
        None,
        "https://github.com/ejemplo/ejemplo/issues/1#issuecomment-1",
        "https://github.com/ejemplo/ejemplo/issues/2#issuecomment-9001",
    ],
    ids=["sin-respuesta", "un-comentario-que-no-es-respuesta", "de-otro-issue"],
)
def test_una_decision_de_pedro_sin_su_respuesta_no_se_sube(
    esc: Escenario, capsys: pytest.CaptureFixture[str], respuesta: str | None
) -> None:
    _responde(esc)
    _con_ficheros(
        esc,
        esc.main,
        {DECISIONES: _fichero("T-05", _decision("T-05-D1", respuesta=respuesta))},
    )
    esc.bundle()
    esc.escribe(salida())
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "decision-sin-respuesta"
    assert esc.punta() is None and esc.doble.pulls == {}


def test_la_respuesta_editada_despues_no_respalda_la_decision(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    url = _responde(esc)
    [respuesta] = [c for c in esc.doble.comments[ISSUE] if c["html_url"] == url]
    respuesta["updated_at"] = "2026-12-05T11:00:00Z"
    _con_ficheros(
        esc,
        esc.main,
        {DECISIONES: _fichero("T-05", _decision("T-05-D1", respuesta=url))},
    )
    esc.bundle()
    esc.escribe(salida())
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "decision-sin-respuesta"
    assert esc.punta() is None and esc.doble.pulls == {}


def test_una_decision_de_pedro_inventada_en_otro_fichero_no_se_sube(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    otro = "docs/specs/hito-0/decisiones/T-04.yaml"
    _con_ficheros(esc, esc.main, {otro: _fichero("T-04", _decision("T-04-D1"))})
    esc.bundle()
    esc.escribe(salida())
    _solo_el_fallo(esc, "decision-sin-respuesta", esc.publica(capsys)[1])


def test_la_respuesta_a_un_escalado_anterior_tambien_vale(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    primera = _responde(esc, "10:00:00")
    segunda = _responde(esc, "12:00:00")
    punta = _con_ficheros(
        esc,
        esc.main,
        {
            DECISIONES: _fichero(
                "T-05",
                _decision("T-05-D1", respuesta=primera),
                _decision("T-05-D2", respuesta=segunda),
            )
        },
    )
    esc.bundle()
    esc.escribe(salida())
    assert esc.publica(capsys)[0] == 0
    assert esc.punta() == punta


def test_sin_decisiones_de_pedro_no_se_leen_las_respuestas(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _con_ficheros(
        esc, esc.main, {DECISIONES: _fichero("T-05", _decision("T-05-D1", "agente"))}
    )
    esc.bundle()
    esc.escribe(salida())
    assert esc.publica(capsys)[0] == 0
    assert not any(c.path.endswith("/events") for c in esc.doble.calls)


def test_un_fichero_de_decisiones_ilegible_no_se_sube(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _con_ficheros(esc, esc.main, {DECISIONES: "tarea: T-05\ndecisiones: [\n"})
    esc.bundle()
    esc.escribe(salida())
    _solo_el_fallo(esc, "decisiones-ilegibles", esc.publica(capsys)[1])


def test_corregir_no_vuelve_a_pedir_la_respuesta_de_una_decision_de_la_cabeza(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """La decisión ya estaba en la cabeza del PR: solo se miran las nuevas."""
    url = _responde(esc)
    viejo = _fichero("T-05", _decision("T-05-D1", respuesta=url))
    cabeza = _con_ficheros(esc, esc.main, {DECISIONES: viejo})
    esc.sube(RAMA, cabeza)
    esc.doble.add_pull(
        RAMA,
        ac.pull_body(salida()["pr"]["cuerpo"], ISSUE, "2026-12-01T09:00:00Z"),
        title="feat: publicador (T-05)",
        head_sha=cabeza,
    )
    esc.doble.comments[ISSUE] = []  # las respuestas ya no se ven: no hacen falta
    nuevo = viejo + _decision("T-05-D2", "agente")
    punta = _con_ficheros(esc, cabeza, {DECISIONES: nuevo})
    esc.bundle()
    corregida = salida(papel="corregir", plan=None)
    del corregida["plan"]
    esc.escribe(corregida)
    assert esc.publica(capsys, papel="corregir", cabeza=cabeza)[0] == 0
    assert esc.punta() == punta


def _paso(informe: dict[str, Any] | None, nombre: str) -> dict[str, str]:
    assert informe is not None
    [paso] = [p for p in informe["pasos"] if p["paso"] == nombre]
    return paso


def test_sin_decisiones_de_pedro_nuevas_el_paso_no_dice_que_se_comprobaran(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _lista(esc)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 0
    paso = _paso(informe, "decisiones")
    assert (paso["estado"], paso["mensaje"]) == (
        "sin cambios",
        "ninguna decisión de Pedro nueva",
    )


def test_corregir_que_trae_main_no_pide_respuesta_a_las_decisiones_de_main(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """Un conflicto: la sesión incorpora main, con decisiones de Pedro de otra tarea
    aprobadas en un plan (sin respuesta). No son de esta corrección."""
    cabeza = _con_pr(esc)
    otra = "docs/specs/hito-1/decisiones/T-04.yaml"
    en_main = _con_ficheros(
        esc, esc.main, {otra: _fichero("T-04", _decision("T-04-D1"))}
    )
    esc.sube("main", en_main)
    esc.main = en_main
    git(esc.trabajo, "switch", "-q", RAMA)
    git(esc.trabajo, "reset", "-q", "--hard", cabeza)
    git(esc.trabajo, "merge", "-q", "--no-edit", en_main)
    punta = git(esc.trabajo, "rev-parse", "HEAD")
    esc.bundle()
    corregida = salida(papel="corregir", plan=None)
    del corregida["plan"]
    esc.escribe(corregida)
    codigo, informe, _ = esc.publica(capsys, papel="corregir", cabeza=cabeza)
    assert codigo == 0, informe
    assert esc.punta() == punta


@pytest.mark.parametrize(
    ("cambio", "motivo"),
    [("    revision: aceptada\n", None), ("", "decision-sin-respuesta")],
    ids=["solo-el-veredicto", "otro-impacto"],
)
def test_el_veredicto_del_cierre_no_hace_nueva_una_decision_de_pedro(
    esc: Escenario, capsys: pytest.CaptureFixture[str], cambio: str, motivo: str | None
) -> None:
    """El cierre escribe revision en las decisiones; no cuenta como cambio. Otro
    cambio de una decisión de Pedro sí la hace nueva."""
    otra = "docs/specs/hito-1/decisiones/T-04.yaml"
    en_main = _con_ficheros(
        esc, esc.main, {otra: _fichero("T-04", _decision("T-04-D1"))}
    )
    esc.sube("main", en_main)
    esc.main = en_main
    decision = _decision("T-04-D1") + cambio
    if not cambio:
        decision = decision.replace("impacto: bajo", "impacto: alto")
    _con_ficheros(esc, en_main, {otra: _fichero("T-04", decision)})
    esc.bundle()
    esc.escribe(salida())
    codigo, informe, _ = esc.publica(capsys)
    assert informe is not None
    assert (codigo, informe["motivo"]) == ((0, None) if motivo is None else (1, motivo))


def test_la_rama_de_una_tarea_del_n1_sale_de_su_fichero_en_main(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """T-19: T-05 vive en ``hito-1/correccion.tareas.yaml`` del ``main`` esperado."""
    from ayuda_publicar import TAREAS

    hito, _, resto = TAREAS.partition("  - id: T-05\n")
    especificacion = esc.trabajo / "docs" / "specs"
    (especificacion / "hito-1.tareas.yaml").write_text(hito, encoding="utf-8")
    (especificacion / "hito-1").mkdir()
    (especificacion / "hito-1" / "correccion.tareas.yaml").write_text(
        'hito: 1\ntitulo: "Hito 1.1 — Corrección"\ntareas:\n  - id: T-05\n' + resto,
        encoding="utf-8",
    )
    git(esc.trabajo, "switch", "-q", "main")
    git(esc.trabajo, "add", ".")
    git(esc.trabajo, "commit", "-q", "-m", "chore: el N.1")
    git(esc.trabajo, "push", "-q", "origin", "main")
    esc.main = git(esc.trabajo, "rev-parse", "HEAD")
    punta = _lista(esc)
    codigo, informe, _ = esc.publica(capsys)
    assert codigo == 0
    assert informe is not None and informe["ok"] and informe["rama"] == RAMA
    assert esc.punta() == punta
