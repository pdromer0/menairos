"""Tests de ``menairos publicar`` con ``revisar`` (T-05, 2.ª parte; criterios 2, 8 y 9).

El comentario de revisión va en el PR y el check ``revision`` en el ``sha``
revisado, solo si la cabeza del PR sigue siendo ese ``sha``. Datos sintéticos.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from ayuda_publicar import (
    EJECUCION,
    ISSUE,
    RAMA,
    REPO,
    Escenario,
    crea,
    salida,
    salida_revision,
)
from doble_github import APP_BOT, APP_ID, IMPOSTOR_APP_ID, FakeGitHub, user

from menairos import app_comments as ac
from menairos import cli, pr_diff
from menairos.github import GitHub

RUN_URL = f"https://github.com/{REPO}/actions/runs/{EJECUCION}"
ISSUE_PATH = f"repos/{REPO}/issues/{ISSUE}"


@pytest.fixture
def esc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, doble_github: FakeGitHub
) -> Escenario:
    return crea(tmp_path, monkeypatch, doble_github)


def _con_pr(esc: Escenario, autor: dict[str, Any] | None = None) -> tuple[str, int]:
    """La rama de T-05 en GitHub con su PR abierto; su cabeza y su número."""
    cabeza = esc.commit(esc.main, "a.txt")
    esc.sube(RAMA, cabeza)
    pr = esc.doble.add_pull(RAMA, "cuerpo", author=autor or APP_BOT, head_sha=cabeza)
    return cabeza, pr["number"]


def _huella(esc: Escenario) -> str:
    return ac.output_digest((esc.artefacto / "salida.json").read_bytes())


def _escrituras(doble: FakeGitHub) -> list[str]:
    return [c.describe() for c in doble.calls if c.method != "GET"]


def _checks(esc: Escenario) -> list[dict[str, Any]]:
    return [c for c in esc.doble.check_runs if c["name"] == "revision"]


def _del_pr(esc: Escenario, numero: int) -> list[str]:
    return [c["body"] for c in esc.doble.comments.get(numero, [])]


def _tipos(cuerpos: list[str]) -> list[str | None]:
    marcas = [ac.read_mark(cuerpo) for cuerpo in cuerpos]
    return [marca.kind if marca else None for marca in marcas]


def _estado(esc: Escenario, numero: int) -> tuple[object, ...]:
    """Lo que hay en GitHub; sin los SHA ni las huellas, que cambian de un escenario
    a otro."""
    cabeza = esc.doble.pulls[numero]["head"]["sha"]
    checks = [(c["head_sha"] == cabeza, c["conclusion"]) for c in _checks(esc)]
    return (
        checks,
        _tipos(_del_pr(esc, numero)),
        _tipos(esc.comentarios()),
        esc.etiquetas(),
    )


# ── La revisión en la cabeza del PR ─────────────────────────────────────────


@pytest.mark.parametrize(
    ("veredicto", "conclusion"), [("aprobado", "success"), ("cambios", "failure")]
)
def test_comenta_en_el_pr_y_crea_el_check_en_el_sha_revisado(
    esc: Escenario,
    capsys: pytest.CaptureFixture[str],
    veredicto: str,
    conclusion: str,
) -> None:
    cabeza, numero = _con_pr(esc)
    esc.escribe(salida_revision(cabeza, veredicto))
    codigo, informe, _ = esc.publica(capsys, papel="revisar")
    assert codigo == 0 and informe is not None and informe["ok"]
    huella = _huella(esc)
    marca = ac.Mark("revision", 1, "T-05", "revisar", 1, EJECUCION, huella)
    revision = salida_revision(cabeza, veredicto)["revision"]
    assert _del_pr(esc, numero) == [ac.review_comment(marca, revision, closing=False)]
    [check] = _checks(esc)
    assert check["head_sha"] == cabeza
    assert check["conclusion"] == conclusion and check["status"] == "completed"
    assert check["app"]["id"] == APP_ID
    assert check["external_id"] == f"{EJECUCION}.1.{huella}"
    assert check["details_url"] == RUN_URL
    assert check["output"]["title"] == f"Revisión: {veredicto}"
    assert _tipos(esc.comentarios()) == ["metricas"]
    assert esc.etiquetas() == ["tipo:tarea", "en-curso"]
    assert _escrituras(esc.doble) == [
        f"POST repos/{REPO}/issues/{numero}/comments",
        f"POST repos/{REPO}/check-runs",
        f"POST {ISSUE_PATH}/comments",
    ]
    assert esc.sistema.pushes() == []


def test_el_check_no_lleva_nada_del_modelo(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza, _ = _con_pr(esc)
    documento = salida_revision(cabeza)
    documento["revision"]["informe"] = "@alguien ::error::inyectada <!-- x -->"
    esc.escribe(documento)
    assert esc.publica(capsys, papel="revisar")[0] == 0
    [check] = _checks(esc)
    for texto in check["output"].values():
        assert "inyectada" not in texto and "@alguien" not in texto


def test_repetirlo_no_escribe_nada(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza, numero = _con_pr(esc)
    esc.escribe(salida_revision(cabeza, "cambios"))
    assert esc.publica(capsys, papel="revisar")[0] == 0
    antes = _estado(esc, numero)
    escritas = len(_escrituras(esc.doble))
    assert esc.publica(capsys, papel="revisar")[0] == 0
    assert _estado(esc, numero) == antes
    assert len(_escrituras(esc.doble)) == escritas


def _limpio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[tuple[object, ...], list[int]]:
    monkeypatch.setattr("menairos.github.default_sleep", lambda segundos: None)
    otro = crea(tmp_path / "limpio", monkeypatch, FakeGitHub())
    monkeypatch.setattr("menairos.github.default_transport", lambda: otro.doble)
    cabeza, numero = _con_pr(otro)
    otro.escribe(salida_revision(cabeza, "cambios"))
    assert cli.main(otro.argv("revisar")) == 0
    numeros = [n for n, c in enumerate(otro.doble.calls, 1) if c.method != "GET"]
    return _estado(otro, numero), numeros


@pytest.mark.parametrize("guardada", [False, True], ids=["rechazada", "guardada"])
@pytest.mark.parametrize("escritura", range(3))
def test_un_corte_en_cada_escritura_acaba_igual_al_repetir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    escritura: int,
    guardada: bool,
) -> None:
    limpio, numeros = _limpio(tmp_path, monkeypatch)
    capsys.readouterr()
    assert len(numeros) == 3  # el comentario del PR, el check y las métricas
    doble = FakeGitHub()
    monkeypatch.setattr("menairos.github.default_transport", lambda: doble)
    esc = crea(tmp_path / "cortado", monkeypatch, doble)
    cabeza, numero = _con_pr(esc)
    esc.escribe(salida_revision(cabeza, "cambios"))
    doble.fail(502, call=numeros[escritura], apply=guardada)
    assert esc.publica(capsys, papel="revisar")[0] == 2
    assert esc.publica(capsys, papel="revisar")[0] == 0
    assert _estado(esc, numero) == limpio


# ── Lo que no se revisa: solo las métricas ──────────────────────────────────


def test_si_la_cabeza_ya_cambio_solo_las_metricas(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza, numero = _con_pr(esc)
    nueva = esc.commit(cabeza, "b.txt")
    esc.sube(RAMA, nueva)
    esc.escribe(salida_revision(cabeza, "aprobado"))
    codigo, informe, _ = esc.publica(capsys, papel="revisar")
    assert codigo == 0 and informe is not None
    assert _checks(esc) == []
    assert _del_pr(esc, numero) == []
    assert _tipos(esc.comentarios()) == ["metricas"]
    [paso] = [p for p in informe["pasos"] if p["paso"] == "revision"]
    assert paso["estado"] == "sin cambios" and cabeza[:7] in paso["mensaje"]


@pytest.mark.parametrize("estado", ["sin-pr", "cerrado", "fusionado", "ajeno"])
def test_sin_pr_abierto_de_confianza_solo_las_metricas(
    esc: Escenario, capsys: pytest.CaptureFixture[str], estado: str
) -> None:
    cabeza = esc.commit(esc.main, "a.txt")
    esc.sube(RAMA, cabeza)
    if estado != "sin-pr":
        esc.doble.add_pull(
            RAMA,
            "cuerpo",
            head_sha=cabeza,
            state="closed" if estado == "cerrado" else "open",
            merged=estado == "fusionado",
            author=user("otra-persona") if estado == "ajeno" else APP_BOT,
        )
    esc.escribe(salida_revision(cabeza))
    codigo, informe, _ = esc.publica(capsys, papel="revisar")
    assert (codigo, informe is not None and informe["motivo"]) == (0, None)
    assert _checks(esc) == []
    assert _tipos(esc.comentarios()) == ["metricas"]
    assert _escrituras(esc.doble) == [f"POST {ISSUE_PATH}/comments"]


# ── Lo que no encaja ────────────────────────────────────────────────────────


def test_una_revision_con_bundle_no_sube_nada(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza, numero = _con_pr(esc)
    esc.commit(cabeza, "b.txt")
    esc.bundle()
    esc.escribe(salida_revision(cabeza))
    codigo, informe, _ = esc.publica(capsys, papel="revisar")
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "bundle-en-revision"
    assert esc.punta() == cabeza and esc.sistema.pushes() == []
    assert _checks(esc) == [] and _del_pr(esc, numero) == []
    assert _tipos(esc.comentarios()) == ["fallo", "metricas"]


def test_una_revision_fallida_con_bundle_lo_ignora(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza, _ = _con_pr(esc)
    esc.commit(cabeza, "b.txt")
    esc.bundle()
    fallida = salida_revision(cabeza, resultado="fallo", motivo="El diff no carga.")
    del fallida["revision"]
    esc.escribe(fallida)
    assert esc.publica(capsys, papel="revisar")[0] == 0
    assert esc.punta() == cabeza and _checks(esc) == []
    assert _tipos(esc.comentarios()) == ["sesion", "metricas"]
    assert ac.texts(esc.comentarios()[0]) == {"motivo": "El diff no carga."}


def test_un_main_esperado_que_no_esta_en_main(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza, _ = _con_pr(esc)
    esc.escribe(salida_revision(cabeza))
    otro = esc.commit(esc.main, "fuera.txt", rama="otra")
    codigo, informe, _ = esc.publica(capsys, papel="revisar", main=otro)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "base-ajena"
    assert _checks(esc) == []


def test_una_salida_de_implementar_con_papel_revisar_es_de_otra_ejecucion(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _con_pr(esc)
    esc.escribe(salida())
    codigo, informe, _ = esc.publica(capsys, papel="revisar")
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "otra-ejecucion"


# ── Idempotencia del check y de los comentarios ─────────────────────────────


def test_un_check_de_otra_app_o_de_otra_ejecucion_no_cuenta(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza, _ = _con_pr(esc)
    esc.escribe(salida_revision(cabeza))
    externo = f"{EJECUCION}.1.{_huella(esc)}"
    esc.doble.add_check(
        "revision",
        "success",
        sha=cabeza,
        app={"id": IMPOSTOR_APP_ID},
        external_id=externo,
    )
    esc.doble.add_check(
        "revision",
        "failure",
        sha=cabeza,
        app={"id": APP_ID},
        external_id=f"7.1.{'0' * 16}",
    )
    assert esc.publica(capsys, papel="revisar")[0] == 0
    assert [c["conclusion"] for c in _checks(esc)] == ["success", "failure", "success"]
    assert _checks(esc)[-1]["app"]["id"] == APP_ID


def test_un_check_propio_ya_creado_no_se_repite_aunque_haya_otro_despues(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza, _ = _con_pr(esc)
    esc.escribe(salida_revision(cabeza))
    externo = f"{EJECUCION}.1.{_huella(esc)}"
    esc.doble.add_check(
        "revision", "success", sha=cabeza, app={"id": APP_ID}, external_id=externo
    )
    esc.doble.add_check(
        "revision", "failure", sha=cabeza, app={"id": APP_ID}, external_id="9.1.otra"
    )
    assert esc.publica(capsys, papel="revisar")[0] == 0
    assert len(_checks(esc)) == 2


def test_los_checks_se_leen_en_todas_las_paginas(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza, _ = _con_pr(esc)
    esc.escribe(salida_revision(cabeza))
    externo = f"{EJECUCION}.1.{_huella(esc)}"
    esc.doble.add_check(
        "revision", "success", sha=cabeza, app={"id": APP_ID}, external_id=externo
    )
    for n in range(150):
        esc.doble.add_check(
            "revision",
            "failure",
            sha=cabeza,
            app={"id": APP_ID},
            external_id=f"{n}.1.x",
        )
    assert esc.publica(capsys, papel="revisar")[0] == 0
    assert len(_checks(esc)) == 151


def test_cada_hilo_tiene_sus_marcas(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    """La marca de la revisión en el issue no tapa la del PR, ni al revés."""
    cabeza, numero = _con_pr(esc)
    esc.escribe(salida_revision(cabeza))
    huella = _huella(esc)
    for tipo in ("revision", "metricas"):
        marca = ac.Mark(tipo, 1, "T-05", "revisar", 1, EJECUCION, huella)
        destino = ISSUE if tipo == "revision" else numero
        esc.doble.add_comment(destino, marca.text, author=APP_BOT)
    assert esc.publica(capsys, papel="revisar")[0] == 0
    assert _tipos(_del_pr(esc, numero)) == ["metricas", "revision"]
    assert _tipos(esc.comentarios()) == ["revision", "metricas"]


@pytest.mark.parametrize(
    ("externo", "crea_el_suyo"),
    [
        (f"{EJECUCION + 1}.1.{'0' * 16}", False),
        (f"{EJECUCION}.2.{'0' * 16}", False),
        (f"{EJECUCION - 1}.9.{'0' * 16}", True),
        (f"{EJECUCION}.1.{'0' * 16}", True),
        ("de-otra-forma", True),
    ],
    ids=["ejecucion-posterior", "intento-posterior", "anterior", "misma", "ilegible"],
)
def test_no_se_crea_el_check_sobre_un_veredicto_posterior(
    esc: Escenario,
    capsys: pytest.CaptureFixture[str],
    externo: str,
    crea_el_suyo: bool,
) -> None:
    """Repetir el publicador de una ejecución vieja no tapa una revisión nueva."""
    cabeza, numero = _con_pr(esc)
    esc.escribe(salida_revision(cabeza, "cambios"))
    esc.doble.add_check(
        "revision", "success", sha=cabeza, app={"id": APP_ID}, external_id=externo
    )
    assert esc.publica(capsys, papel="revisar")[0] == 0
    assert len(_checks(esc)) == (2 if crea_el_suyo else 1)
    assert _tipos(_del_pr(esc, numero)) == ["revision"]


def test_un_veredicto_posterior_de_otra_app_no_cuenta(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza, _ = _con_pr(esc)
    esc.escribe(salida_revision(cabeza))
    esc.doble.add_check(
        "revision",
        "failure",
        sha=cabeza,
        app={"id": IMPOSTOR_APP_ID},
        external_id=f"{EJECUCION + 1}.1.{'0' * 16}",
    )
    assert esc.publica(capsys, papel="revisar")[0] == 0
    assert len(_checks(esc)) == 2


# ── La cabeza revisada la pone el workflow (T-08, criterio 3) ───────────────


def test_un_sha_revisado_distinto_del_del_workflow_es_un_fallo(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza, numero = _con_pr(esc)
    otra = esc.commit(cabeza, "b.txt", rama="otra")
    esc.escribe(salida_revision(otra))
    codigo, informe, _ = esc.publica(capsys, papel="revisar", revisada=cabeza)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "otra-cabeza"
    assert _checks(esc) == []
    assert _del_pr(esc, numero) == []
    assert _tipos(esc.comentarios()) == ["fallo", "metricas"]


@pytest.mark.parametrize(
    ("papel", "revisada", "mensaje"),
    [
        ("revisar", None, "--revisada (la cabeza"),
        ("revisar", "a1" * 19, "--revisada tiene que ser un commit"),
        ("implementar", "a1" * 20, "--revisada solo va con --papel revisar"),
    ],
)
def test_revisada_obligatoria_solo_con_revisar(
    esc: Escenario,
    capsys: pytest.CaptureFixture[str],
    papel: str,
    revisada: str | None,
    mensaje: str,
) -> None:
    argv = esc.argv(papel, revisada=revisada)  # pyright: ignore[reportArgumentType]
    assert cli.main(argv) == 2
    assert mensaje in capsys.readouterr().err
    assert _escrituras(esc.doble) == []


def test_una_revision_tardia_no_habilita_la_cabeza_posterior(
    esc: Escenario, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """El workflow sacó ``cabeza``; durante la sesión llegó ``nueva``.

    ``completar`` pone en ``revision.sha`` la cabeza que sacó el workflow, el
    publicador no crea ni check ni comentario, y ``nueva`` sigue sin ``revision``
    de la App: su propia revisión es la única que puede habilitar su fusión.
    """
    cabeza, numero = _con_pr(esc)
    proyecto = tmp_path / "proyecto"
    sesion = proyecto / ".cache" / "menairos" / "sesion" / "salida.json"
    sesion.parent.mkdir(parents=True)
    documento = salida_revision(cabeza, "aprobado")
    del documento["revision"]["sha"], documento["metricas"]
    sesion.write_text(json.dumps(documento), encoding="utf-8")
    ejecucion = tmp_path / "ejecucion.json"
    ejecucion.write_text("[]", encoding="utf-8")
    argv = ["salida", "completar", str(sesion), "--ejecucion", str(ejecucion)]
    argv += ["--destino", str(esc.artefacto), "--raiz", str(proyecto)]
    assert cli.main([*argv, "--sha", cabeza]) == 0
    capsys.readouterr()
    nueva = esc.commit(cabeza, "b.txt")
    esc.sube(RAMA, nueva)
    esc.doble.pulls[numero]["head"]["sha"] = nueva
    codigo, informe, _ = esc.publica(capsys, papel="revisar", revisada=cabeza)
    assert codigo == 0 and informe is not None
    assert _checks(esc) == []
    assert _del_pr(esc, numero) == []
    assert _tipos(esc.comentarios()) == ["metricas"]
    cliente = GitHub(esc.doble, read_only=True)
    assert pr_diff.app_review_checks(cliente, REPO, nueva) == []
