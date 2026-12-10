"""Tests de la marca «aprobada/publicada» y de la publicación sin repo (T-18, 4.3).

`menairos spec aprobar`, lo que anota `spec publicar`, lo que quita `spec fase
reabrir`, lo que enseña `spec estado` y los dos caminos de publicación: con el
repo y sin él (`sin-repo`, la publica /preparar-entorno). GitHub es el doble.
"""

import json
import tomllib
from datetime import date
from pathlib import Path

import pytest
from ayuda_revision import escribir, hallazgo, informe, secciones
from ayuda_spec import proyecto, rellenar
from doble_github import FakeGitHub

from menairos import spec_review_rounds, spec_state
from menairos.cli import main
from menairos.spec_publication import publish_spec
from menairos.spec_review_rounds import ReviewRefused

HOY = date(2026, 12, 1)
ESTADO = ".menairos/estado-spec.toml"
APROBABLE = informe([hallazgo(1, "resuelto")], [hallazgo(2)], ronda=2)


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    """Un proyecto con las ocho fases cerradas y su repo ya puesto."""
    raiz = proyecto(tmp_path / "ejemplo")
    estado = spec_state.new_state()
    for fase in range(1, 9):
        rellenar(raiz, fase)
        estado = spec_state.close(estado, fase, f"f{fase}")
    spec_state.write(raiz, estado)
    _repo(raiz, "ejemplo/ejemplo")
    return raiz


def _repo(raiz: Path, repo: str) -> None:
    ruta = raiz / "menairos.toml"
    texto = ruta.read_text(encoding="utf-8")
    anterior = tomllib.loads(texto)["proyecto"]["repo"]
    ruta.write_text(texto.replace(anterior, repo), encoding="utf-8")


def _bytes(raiz: Path) -> bytes:
    return (raiz / ESTADO).read_bytes()


def _marca(raiz: Path) -> spec_state.Mark:
    return spec_state.read(raiz).mark(1)


def _estado(raiz: Path, capsys: pytest.CaptureFixture[str]) -> dict[str, object]:
    capsys.readouterr()
    assert main(["spec", "estado", "--json", "--raiz", str(raiz)]) == 0
    return json.loads(capsys.readouterr().out)


# ── El fichero de estado ────────────────────────────────────────────────────


def test_la_marca_va_y_vuelve_del_fichero(raiz: Path) -> None:
    estado = spec_state.approve(spec_state.read(raiz), 1, HOY)
    estado = spec_state.publish(estado, 2, date(2027, 1, 2))
    spec_state.write(raiz, estado)
    texto = _bytes(raiz).decode()
    assert '[hito.1]\naprobado = "2026-12-01"\n' in texto
    assert '[hito.2]\npublicado = "2027-01-02"\n' in texto
    assert spec_state.read(raiz) == estado


def test_un_estado_sin_marcas_se_lee_y_se_escribe_igual(raiz: Path) -> None:
    antes = _bytes(raiz)
    estado = spec_state.read(raiz)
    assert estado.marks == {}
    spec_state.write(raiz, estado)
    assert _bytes(raiz) == antes and b"[hito." not in antes


@pytest.mark.parametrize(
    "tabla",
    [
        '[hito]\naprobado = "2026-12-01"\n',
        '[hito.01]\naprobado = "2026-12-01"\n',
        '[hito.uno]\naprobado = "2026-12-01"\n',
        "[hito.1]\n",
        '[hito.1]\nfecha = "2026-12-01"\n',
        "[hito.1]\naprobado = 2026-12-01\n",
        '[hito.1]\naprobado = "ayer"\n',
        '[hito.1]\naprobado = "2026-13-01"\n',
        '[hito.1]\naprobado = "20261201"\n',
    ],
)
def test_una_marca_mal_escrita_es_un_estado_ilegible(raiz: Path, tabla: str) -> None:
    ruta = raiz / ESTADO
    ruta.write_text(ruta.read_text() + "\n" + tabla, encoding="utf-8")
    with pytest.raises(spec_state.StateError):
        spec_state.read(raiz)


def test_repetir_conserva_la_primera_fecha() -> None:
    estado = spec_state.approve(spec_state.new_state(), 1, HOY)
    assert spec_state.approve(estado, 1, date(2027, 1, 1)) == estado
    publicado = spec_state.publish(estado, 1, HOY)
    assert spec_state.publish(publicado, 1, date(2027, 1, 1)) == publicado


def test_reabrir_anula_la_aprobacion_de_lo_no_publicado(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    estado = spec_state.approve(spec_state.read(raiz), 1, HOY)
    estado = spec_state.publish(spec_state.approve(estado, 0, HOY), 0, HOY)
    spec_state.write(raiz, estado)
    assert main(["spec", "fase", "reabrir", "7", "--raiz", str(raiz)]) == 0
    assert "La aprobación del hito 1 queda anulada." in capsys.readouterr().out
    leido = spec_state.read(raiz)
    assert leido.mark(1) == spec_state.Mark()
    assert leido.mark(0) == spec_state.Mark("2026-12-01", "2026-12-01")
    assert 1 not in leido.marks


# ── spec aprobar ────────────────────────────────────────────────────────────


def _aprobar(raiz: Path, *extra: str) -> int:
    return main(["spec", "aprobar", "--raiz", str(raiz), *extra])


def test_aprobar_anota_la_fecha(raiz: Path) -> None:
    escribir(raiz, APROBABLE)
    aprobacion = spec_review_rounds.approve(raiz, today=HOY)
    assert (aprobacion.milestone, aprobacion.day, aprobacion.new) == (
        1,
        "2026-12-01",
        True,
    )
    assert _marca(raiz) == spec_state.Mark(approved="2026-12-01")


def test_aprobar_dos_veces_no_cambia_nada(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    escribir(raiz, APROBABLE)
    spec_review_rounds.approve(raiz, today=HOY)
    antes = _bytes(raiz)
    assert _aprobar(raiz) == 0
    assert "ya estaba aprobado (2026-12-01)" in capsys.readouterr().out
    assert _bytes(raiz) == antes


@pytest.mark.parametrize(
    "contenido",
    [informe(), informe([hallazgo(1, "descartado: no")]), informe([], [hallazgo(1)])],
    ids=["sin-hallazgos", "todo-descartado", "solo-mejoras"],
)
def test_una_ronda_basta_si_no_quedan_bloqueantes_que_repasar(
    raiz: Path, contenido: str
) -> None:
    escribir(raiz, contenido)
    assert _aprobar(raiz) == 0


@pytest.mark.parametrize(
    ("contenido", "motivo", "parte"),
    [
        (None, "ronda", "no se ha revisado"),
        (informe([hallazgo(1, "resuelto")]), "ronda", "falta la segunda ronda"),
        (informe([hallazgo(1)]), "capa-1", "E15"),
        (informe([], [], [], [hallazgo(1)]), "capa-1", "la parada R-01"),
        (informe([hallazgo(1)], ronda=2), "capa-1", "E15"),
        ("# Roto\n", "capa-1", "E15"),
    ],
)
def test_lo_que_no_se_puede_aprobar_no_escribe_nada(
    raiz: Path, contenido: str | None, motivo: str, parte: str
) -> None:
    if contenido is not None:
        escribir(raiz, contenido)
    antes = _bytes(raiz)
    with pytest.raises(ReviewRefused) as caso:
        spec_review_rounds.approve(raiz)
    assert caso.value.reason == motivo and parte in str(caso.value)
    assert _aprobar(raiz) == 1
    assert _bytes(raiz) == antes


def test_las_fases_a_revisar_avisan_pero_no_impiden_aprobar(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    escribir(raiz, APROBABLE)
    spec_state.write(raiz, spec_state.reopen(spec_state.read(raiz), 7))
    assert _aprobar(raiz, "--json") == 0
    salida = json.loads(capsys.readouterr().out)
    assert salida["ok"] and any("A05" in a for a in salida["avisos"])


def test_aprobar_sin_estado_sale_con_2(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    escribir(raiz, APROBABLE)
    (raiz / ESTADO).unlink()
    assert _aprobar(raiz) == 2
    assert "no existe" in capsys.readouterr().err
    assert not (raiz / ESTADO).exists()


def test_un_informe_nuevo_anula_la_aprobacion_anterior(
    raiz: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Otro ciclo de revisión: lo aprobado era lo del informe que se borró."""
    ruta = escribir(raiz, APROBABLE)
    estado = spec_state.approve(spec_state.read(raiz), 1, HOY)
    estado = spec_state.publish(spec_state.approve(estado, 0, HOY), 0, HOY)
    spec_state.write(raiz, estado)
    ruta.unlink()
    devuelto = tmp_path / "devuelto.md"
    devuelto.write_text(secciones([hallazgo(1)]), encoding="utf-8")
    argumentos = ["spec", "revision", "guardar", "--de", str(devuelto)]
    assert main([*argumentos, "--raiz", str(raiz)]) == 0
    assert "La aprobación anterior del hito 1 queda anulada." in capsys.readouterr().out
    leido = spec_state.read(raiz)
    assert leido.mark(1) == spec_state.Mark()
    assert leido.mark(0) == spec_state.Mark("2026-12-01", "2026-12-01")


def test_un_informe_nuevo_no_toca_lo_publicado(raiz: Path) -> None:
    estado = spec_state.approve(spec_state.read(raiz), 1, HOY)
    spec_state.write(raiz, spec_state.publish(estado, 1, HOY))
    antes = _bytes(raiz)
    assert not spec_review_rounds.save(raiz, 1, secciones()).withdrawn
    assert _bytes(raiz) == antes


def test_si_no_se_puede_anular_la_aprobacion_no_se_guarda_el_informe(
    raiz: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec_state.write(raiz, spec_state.approve(spec_state.read(raiz), 1, HOY))

    def falla(root: Path, state: spec_state.State) -> None:
        raise spec_state.StateError("sin espacio")

    monkeypatch.setattr(spec_state, "write", falla)
    devuelto = tmp_path / "devuelto.md"
    devuelto.write_text(secciones(), encoding="utf-8")
    argumentos = ["spec", "revision", "guardar", "--de", str(devuelto)]
    assert main([*argumentos, "--raiz", str(raiz)]) == 2
    assert not (raiz / "docs/specs/revision-hito-1.md").exists()


# ── spec estado ─────────────────────────────────────────────────────────────


def test_estado_ensena_las_dos_marcas(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    datos = _estado(raiz, capsys)
    assert (datos["hito"], datos["aprobada"], datos["publicada"]) == (1, None, None)
    estado = spec_state.approve(spec_state.read(raiz), 1, HOY)
    spec_state.write(raiz, spec_state.publish(estado, 1, date(2026, 12, 2)))
    datos = _estado(raiz, capsys)
    assert (datos["aprobada"], datos["publicada"]) == ("2026-12-01", "2026-12-02")
    assert main(["spec", "estado", "--raiz", str(raiz)]) == 0
    texto = "Hito 1 · Aprobada: sí (2026-12-01) · Publicada: sí (2026-12-02)."
    assert texto in capsys.readouterr().out


def test_estado_mira_el_ultimo_hito_especificado(
    raiz: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    spec_state.write(raiz, spec_state.approve(spec_state.read(raiz), 1, HOY))
    (raiz / "docs/specs/hito-2.tareas.yaml").write_text("hito: 2\n")
    datos = _estado(raiz, capsys)
    assert (datos["hito"], datos["aprobada"]) == (2, None)


# ── La publicación y la marca ───────────────────────────────────────────────


def test_publicar_con_el_repo_anota_la_marca_y_avisa(
    raiz: Path, doble_github: FakeGitHub
) -> None:
    resultado = publish_spec(raiz, 1)
    assert resultado.ok and resultado.created
    assert _marca(raiz).published == date.today().isoformat()
    assert [w["codigo"] for w in resultado.warnings] == ["publicada-sin-commit"]
    antes = _bytes(raiz)
    repetida = publish_spec(raiz, 1)
    assert repetida.ok and repetida.writes == 0 and repetida.warnings == []
    assert _bytes(raiz) == antes


def test_en_seco_no_anota_nada(raiz: Path, doble_github: FakeGitHub) -> None:
    antes = _bytes(raiz)
    resultado = publish_spec(raiz, 1, dry_run=True)
    assert resultado.ok and resultado.created and resultado.warnings == []
    assert _bytes(raiz) == antes
    assert {c.method for c in doble_github.calls} == {"GET"}


def test_una_publicacion_fallida_no_anota_nada(
    raiz: Path, doble_github: FakeGitHub
) -> None:
    antes = _bytes(raiz)
    doble_github.fail(422, call=3)
    assert not publish_spec(raiz, 1).ok
    assert _bytes(raiz) == antes


def test_sin_estado_publica_y_no_crea_ninguno(
    raiz: Path, doble_github: FakeGitHub
) -> None:
    (raiz / ESTADO).unlink()
    resultado = publish_spec(raiz, 1)
    assert resultado.ok and resultado.warnings == []
    assert not (raiz / ESTADO).exists()


def test_un_estado_ilegible_tras_publicar_es_un_aviso(
    raiz: Path, doble_github: FakeGitHub
) -> None:
    (raiz / ESTADO).write_text("roto", encoding="utf-8")
    resultado = publish_spec(raiz, 1)
    assert resultado.ok
    codigos = [w["codigo"] for w in resultado.warnings]
    assert codigos == ["A05", "estado-sin-anotar"]
    assert (raiz / ESTADO).read_text(encoding="utf-8") == "roto"


def test_si_no_se_puede_escribir_el_estado_es_un_aviso(
    raiz: Path, doble_github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    def falla(root: Path, state: spec_state.State) -> None:
        raise spec_state.StateError("sin espacio")

    monkeypatch.setattr(spec_state, "write", falla)
    resultado = publish_spec(raiz, 1)
    assert resultado.ok
    assert [w["codigo"] for w in resultado.warnings] == ["estado-sin-anotar"]


# ── Sin repo: queda aprobada para /preparar-entorno ─────────────────────────


@pytest.mark.parametrize("seco", [True, False])
def test_con_el_repo_pendiente_no_llama_a_github(
    raiz: Path, doble_github: FakeGitHub, seco: bool
) -> None:
    _repo(raiz, "pendiente/ejemplo")
    antes = _bytes(raiz)
    resultado = publish_spec(raiz, 1, dry_run=seco)
    assert [e["codigo"] for e in resultado.errors] == ["sin-repo"]
    assert "/preparar-entorno" in resultado.errors[0]["mensaje"]
    assert doble_github.calls == [] and _bytes(raiz) == antes


@pytest.mark.parametrize("seco", [True, False])
def test_con_un_404_para_tras_la_primera_lectura(
    raiz: Path, doble_github: FakeGitHub, seco: bool
) -> None:
    doble_github.fail(404, call=1)
    resultado = publish_spec(raiz, 1, dry_run=seco)
    assert [e["codigo"] for e in resultado.errors] == ["sin-repo"]
    assert len(doble_github.calls) == 1


def test_un_404_en_otra_lectura_no_es_sin_repo(
    raiz: Path, doble_github: FakeGitHub
) -> None:
    doble_github.fail(404, call=2)
    resultado = publish_spec(raiz, 1)
    assert [e["codigo"] for e in resultado.errors] == ["github"]


def test_otro_error_en_la_primera_lectura_no_es_sin_repo(
    raiz: Path, doble_github: FakeGitHub
) -> None:
    doble_github.fail(403, call=1)
    resultado = publish_spec(raiz, 1)
    assert [e["codigo"] for e in resultado.errors] == ["github"]


def test_sin_repo_queda_aprobada_y_se_publica_cuando_existe(
    raiz: Path, doble_github: FakeGitHub
) -> None:
    """El camino de un proyecto nuevo: aprobar, sin-repo y /preparar-entorno."""
    _repo(raiz, "pendiente/ejemplo")
    escribir(raiz, APROBABLE)
    spec_review_rounds.approve(raiz, today=HOY)
    assert not publish_spec(raiz, 1).ok
    assert _marca(raiz) == spec_state.Mark(approved="2026-12-01")
    _repo(raiz, "ejemplo/ejemplo")
    assert publish_spec(raiz, 1).ok
    assert _marca(raiz).published and _marca(raiz).approved == "2026-12-01"
