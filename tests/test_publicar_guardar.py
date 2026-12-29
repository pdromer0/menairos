"""El publicador guarda la rama de un escalado de implementar (#212).

Con ``escalado``, el publicador sube la rama sin PR, con las comprobaciones de
``pr-listo``, y el comentario del escalado lo dice con una línea fija. Guardarla
nunca impide escalar ni cuenta como fallo. La sesión siguiente continúa desde
ella: el publicador acepta la rama guardada, o un avance de ella que la punta
contenga (P1 de Pedro), y nada más. Git de verdad y el doble de GitHub; datos
sintéticos.
"""

import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from ayuda_publicar import (
    EJECUCION,
    ISSUE,
    RAMA,
    Escenario,
    crea,
    salida,
)
from ayuda_sincronizar import git
from doble_github import APP_BOT, FakeGitHub

from menairos import app_comments as ac
from menairos import publisher

DECISIONES = "docs/specs/hito-1/decisiones/T-05.yaml"


@pytest.fixture
def esc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, doble_github: FakeGitHub
) -> Escenario:
    monkeypatch.setattr(
        publisher, "_utc_now", lambda: datetime(2026, 12, 5, 17, 46, 56, tzinfo=UTC)
    )
    return crea(tmp_path, monkeypatch, doble_github)


def _publica(
    esc: Escenario,
    capsys: pytest.CaptureFixture[str],
    resultado: str = "escalado",
    sesion: int = 1,
    **cambios: str,
) -> int:
    """Publica la salida de ``resultado`` de la sesión ``sesion`` (su ejecución)."""
    esc.escribe(salida(resultado))
    return esc.publica(capsys, ejecucion=str(EJECUCION + sesion - 1), **cambios)[0]


def _sesion(esc: Escenario, desde: str, *ficheros: str) -> str:
    """La rama de la sesión desde ``desde``, con un commit por fichero, en el bundle."""
    punta = esc.commit(desde, *ficheros)
    esc.bundle()
    return punta


def _linea(esc: Escenario, sesion: int = 1) -> str:
    """La línea de la rama del escalado de la sesión ``sesion``."""
    [cuerpo] = [
        c
        for c in esc.comentarios()
        if (m := ac.read_mark(c)) is not None
        and m.kind == "escalado"
        and m.run == EJECUCION + sesion - 1
    ]
    lineas = cuerpo.split("\n")
    return lineas[7]


def _tipos(esc: Escenario) -> list[str]:
    return [m.kind for c in esc.comentarios() if (m := ac.read_mark(c)) is not None]


def _contiene(esc: Escenario, punta: str, ancestro: str) -> bool:
    hecho = subprocess.run(
        [
            "git",
            f"--git-dir={esc.origen}",
            "merge-base",
            "--is-ancestor",
            ancestro,
            punta,
        ],
        check=False,
        capture_output=True,
    )
    return hecho.returncode == 0


def _escribe_main(esc: Escenario, nombre: str, texto: str) -> str:
    """Un commit en ``main`` del ``origin`` que escribe ``nombre``; su punta."""
    git(esc.trabajo, "switch", "-q", "-C", "main-local", esc.main)
    (esc.trabajo / nombre).write_text(texto, encoding="utf-8")
    git(esc.trabajo, "add", nombre)
    git(esc.trabajo, "commit", "-q", "-m", f"chore: {nombre} en main")
    sha = git(esc.trabajo, "rev-parse", "HEAD")
    esc.sube("main", sha)
    return sha


# ── Guardar ──────────────────────────────────────────────────────────────────


def test_un_escalado_con_commits_guarda_la_rama_sin_pr_y_lo_dice(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    punta = _sesion(esc, esc.main, "a.txt")
    assert _publica(esc, capsys) == 0
    assert esc.punta() == punta and esc.doble.pulls == {}
    assert _linea(esc) == ac.saved_line(RAMA, punta)
    assert _tipos(esc) == ["sesion", "escalado", "metricas"]
    assert esc.etiquetas() == ["tipo:tarea", "necesita-pedro"]


@pytest.mark.parametrize("bundle", ["sin-commits", "sin-bundle"])
def test_sin_commits_no_hay_nada_que_guardar_y_no_parece_un_error(
    esc: Escenario, capsys: pytest.CaptureFixture[str], bundle: str
) -> None:
    if bundle == "sin-commits":
        _sesion(esc, esc.main)
    assert _publica(esc, capsys) == 0
    assert esc.punta() is None
    assert _linea(esc) == "No había commits que guardar."
    assert esc.sistema.pushes() == []


def test_un_bundle_que_rechazo_la_sesion_dice_que_no_se_guardo(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    (esc.artefacto / publisher.REFUSED_FILE).write_bytes(b"")
    assert _publica(esc, capsys) == 0
    assert _linea(esc) == ac.unsaved_line("bundle-rechazado")
    assert esc.etiquetas() == ["tipo:tarea", "necesita-pedro"]


def test_un_bundle_que_rechaza_el_publicador_no_impide_escalar(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    esc.commit(esc.main, "a.txt")
    esc.commit(esc.main, "b.txt", rama="feat/otra")
    esc.bundle(f"refs/heads/{RAMA}", "refs/heads/feat/otra")
    assert _publica(esc, capsys) == 0
    assert esc.punta() is None
    assert _linea(esc) == ac.unsaved_line("bundle-invalido")
    assert "fallo" not in _tipos(esc)
    assert esc.etiquetas() == ["tipo:tarea", "necesita-pedro"]


@pytest.mark.parametrize(
    ("modo", "motivo"), [("rechaza", "push-rechazado"), ("falla", "git-fallido")]
)
def test_si_el_push_no_sale_se_escala_igual_y_lo_dice(
    esc: Escenario, capsys: pytest.CaptureFixture[str], modo: str, motivo: str
) -> None:
    _sesion(esc, esc.main, "a.txt")
    esc.sistema.push = modo
    assert _publica(esc, capsys) == 0
    assert esc.punta() is None
    assert _linea(esc) == ac.unsaved_line(motivo)
    assert _tipos(esc) == ["sesion", "escalado", "metricas"]


@pytest.mark.parametrize("resultado", ["escalado", "pr-listo"])
def test_un_push_con_error_que_si_llego_cuenta_como_subido(
    esc: Escenario, capsys: pytest.CaptureFixture[str], resultado: str
) -> None:
    punta = _sesion(esc, esc.main, "a.txt")
    esc.sistema.push = "llega"
    assert _publica(esc, capsys, resultado) == 0
    assert esc.punta() == punta
    if resultado == "escalado":
        assert _linea(esc) == ac.saved_line(RAMA, punta)
    else:
        assert len(esc.doble.pulls) == 1 and "fallo" not in _tipos(esc)


def test_el_escalado_de_corregir_no_sube_nada(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza = _sesion(esc, esc.main, "a.txt")
    esc.sube(RAMA, cabeza)
    esc.doble.add_pull(RAMA, "cuerpo", head_sha=cabeza)
    _sesion(esc, cabeza, "b.txt")
    esc.escribe(salida("escalado", papel="corregir"))
    assert esc.publica(capsys, papel="corregir", cabeza=cabeza)[0] == 0
    assert esc.punta() == cabeza and esc.sistema.pushes() == []
    [cuerpo] = [c for c in esc.comentarios() if "### Escalado" in c]
    assert "Rama" not in cuerpo and "commits que guardar" not in cuerpo


# ── Repetir el publicador ────────────────────────────────────────────────────


def test_repetir_el_publicador_entero_no_cambia_nada(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _sesion(esc, esc.main, "a.txt")
    assert _publica(esc, capsys) == 0
    antes = (esc.punta(), esc.comentarios(), esc.etiquetas())
    escrituras = [c for c in esc.doble.calls if c.method != "GET"]
    assert _publica(esc, capsys) == 0
    assert (esc.punta(), esc.comentarios(), esc.etiquetas()) == antes
    assert [c for c in esc.doble.calls if c.method != "GET"] == escrituras
    assert len(esc.sistema.pushes()) == 1


def test_cortado_tras_el_push_y_repetido_dice_que_se_guardo(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    punta = _sesion(esc, esc.main, "a.txt")
    esc.sube(RAMA, punta)  # el push del primer publicador, que murió después
    assert _publica(esc, capsys) == 0
    assert _linea(esc) == ac.saved_line(RAMA, punta)
    assert esc.sistema.pushes() == []


def test_un_sin_guardar_publicado_no_se_sube_al_repetir(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    _sesion(esc, esc.main, "a.txt")
    esc.sistema.push = "rechaza"
    assert _publica(esc, capsys) == 0
    esc.sistema.push = None
    assert _publica(esc, capsys) == 0
    assert esc.punta() is None
    assert len(esc.sistema.pushes()) == 1
    assert _linea(esc) == ac.unsaved_line("push-rechazado")


# ── Continuar desde la rama guardada ────────────────────────────────────────


def test_escalado_respuesta_y_pr_listo_llevan_las_dos_sesiones(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    primera = _sesion(esc, esc.main, "a.txt")
    assert _publica(esc, capsys) == 0
    segunda = _sesion(esc, primera, "b.txt")
    assert _publica(esc, capsys, "pr-listo", sesion=2) == 0
    assert esc.punta() == segunda and _contiene(esc, segunda, primera)
    assert len(esc.doble.pulls) == 1 and "fallo" not in _tipos(esc)


def test_dos_escalados_el_segundo_sin_main_guarda_la_nueva_punta(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    primera = _sesion(esc, esc.main, "a.txt")
    assert _publica(esc, capsys) == 0
    nuevo_main = esc.avanza_main()
    segunda = _sesion(esc, primera, "b.txt")
    assert _publica(esc, capsys, sesion=2, main=nuevo_main) == 0
    assert esc.punta() == segunda
    assert _linea(esc, 2) == ac.saved_line(RAMA, segunda)


def test_sin_rama_guardada_un_escalado_sin_main_no_se_guarda(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    viejo = esc.main
    nuevo_main = esc.avanza_main()
    _sesion(esc, viejo, "a.txt")
    assert _publica(esc, capsys, main=nuevo_main) == 0
    assert esc.punta() is None
    assert _linea(esc) == ac.unsaved_line("base-ajena")


def test_pr_listo_con_la_rama_guardada_pero_sin_main_falla(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    primera = _sesion(esc, esc.main, "a.txt")
    assert _publica(esc, capsys) == 0
    nuevo_main = esc.avanza_main()
    _sesion(esc, primera, "b.txt")
    assert _publica(esc, capsys, "pr-listo", sesion=2, main=nuevo_main) == 1
    assert esc.punta() == primera and esc.doble.pulls == {}


@pytest.mark.parametrize("conflicto", [False, True])
def test_main_avanzo_y_la_sesion_lo_incorpora(
    esc: Escenario, capsys: pytest.CaptureFixture[str], conflicto: bool
) -> None:
    primera = _sesion(esc, esc.main, "a.txt")
    assert _publica(esc, capsys) == 0
    nuevo_main = _escribe_main(
        esc, "a.txt" if conflicto else "otro.txt", "lo de main\n"
    )
    git(esc.trabajo, "switch", "-q", RAMA)
    hecho = subprocess.run(
        ["git", "merge", "--no-edit", "-q", nuevo_main],
        cwd=esc.trabajo,
        check=False,
        capture_output=True,
    )
    assert (hecho.returncode != 0) == conflicto
    if conflicto:
        (esc.trabajo / "a.txt").write_text("a.txt\nlo de main\n", encoding="utf-8")
        git(esc.trabajo, "add", "a.txt")
        git(esc.trabajo, "commit", "-q", "--no-edit")
    punta = git(esc.trabajo, "rev-parse", "HEAD")
    esc.bundle()
    assert _publica(esc, capsys, "pr-listo", sesion=2, main=nuevo_main) == 0
    assert esc.punta() == punta and _contiene(esc, punta, primera)
    assert _contiene(esc, punta, nuevo_main) and len(esc.doble.pulls) == 1


def test_escalado_respuesta_fallo_y_reintento_parten_de_la_rama_guardada(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    primera = _sesion(esc, esc.main, "a.txt")
    assert _publica(esc, capsys) == 0
    _sesion(esc, primera, "b.txt")
    assert _publica(esc, capsys, "fallo", sesion=2) == 1
    assert esc.punta() == primera, "un fallo no guarda sus commits"
    reintento = _sesion(esc, primera, "c.txt")
    assert _publica(esc, capsys, "pr-listo", sesion=3) == 0
    assert esc.punta() == reintento


def test_el_escalado_del_repaso_no_oculta_la_rama_guardada(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    primera = _sesion(esc, esc.main, "a.txt")
    assert _publica(esc, capsys) == 0
    marca = ac.Mark("escalado", 1, "T-05", "repaso", 2, 9, "0" * 16)
    texto = {**salida("escalado")["escalado"], "pregunta": "¿Sigo?"}
    esc.doble.add_comment(ISSUE, ac.escalation_comment(marca, texto), author=APP_BOT)
    segunda = _sesion(esc, primera, "b.txt")
    assert _publica(esc, capsys, "pr-listo", sesion=2) == 0
    assert esc.punta() == segunda


def test_la_rama_guardada_borrada_se_vuelve_a_crear_desde_main(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    primera = _sesion(esc, esc.main, "a.txt")
    assert _publica(esc, capsys) == 0
    git(esc.trabajo, "push", "-q", "origin", f":refs/heads/{RAMA}")
    nueva = _sesion(esc, esc.main, "b.txt")
    assert _publica(esc, capsys, "pr-listo", sesion=2) == 0
    assert esc.punta() == nueva and not _contiene(esc, nueva, primera)


# ── La rama en otro SHA (P1) ────────────────────────────────────────────────


def test_un_commit_encima_de_la_guardada_se_acepta_si_la_punta_lo_lleva(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    primera = _sesion(esc, esc.main, "a.txt")
    assert _publica(esc, capsys) == 0
    x = esc.commit(primera, "de-pedro.txt")
    esc.sube(RAMA, x)
    punta = _sesion(esc, x, "b.txt")
    assert _publica(esc, capsys, "pr-listo", sesion=2) == 0
    assert esc.punta() == punta


def test_las_decisiones_de_pedro_que_trae_x_se_comprueban(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    primera = _sesion(esc, esc.main, "a.txt")
    assert _publica(esc, capsys) == 0
    git(esc.trabajo, "switch", "-q", RAMA)
    ruta = esc.trabajo / DECISIONES
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(
        "decisiones:\n  - id: T-05-D1\n    decidido_por: pedro\n"
        "    respuesta: https://github.com/ejemplo/ejemplo/issues/1#issuecomment-9\n",
        encoding="utf-8",
    )
    git(esc.trabajo, "add", DECISIONES)
    git(esc.trabajo, "commit", "-q", "-m", "docs: decisión")
    x = git(esc.trabajo, "rev-parse", "HEAD")
    esc.sube(RAMA, x)
    _sesion(esc, x, "b.txt")
    assert _publica(esc, capsys, "pr-listo", sesion=2) == 1
    assert esc.punta() == x and esc.doble.pulls == {}
    assert any("decision-sin-respuesta" in c for c in esc.comentarios())
    del primera


def test_una_rama_reescrita_no_se_acepta(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    primera = _sesion(esc, esc.main, "a.txt")
    assert _publica(esc, capsys) == 0
    reescrita = esc.commit(esc.main, "otra-cosa.txt")
    esc.sube(RAMA, reescrita)
    _sesion(esc, reescrita, "b.txt")
    assert _publica(esc, capsys, "pr-listo", sesion=2) == 1
    assert esc.punta() == reescrita
    assert any("rama-existente" in c for c in esc.comentarios())
    del primera


@pytest.mark.parametrize(("resultado", "sale"), [("pr-listo", 1), ("escalado", 0)])
def test_un_commit_anadido_mientras_corre_la_sesion(
    esc: Escenario, capsys: pytest.CaptureFixture[str], resultado: str, sale: int
) -> None:
    primera = _sesion(esc, esc.main, "a.txt")
    assert _publica(esc, capsys) == 0
    x = esc.commit(primera, "de-pedro.txt")
    esc.sube(RAMA, x)  # mientras la sesión trabajaba desde la guardada
    _sesion(esc, primera, "b.txt")
    assert _publica(esc, capsys, resultado, sesion=2) == sale
    assert esc.punta() == x
    if resultado == "escalado":
        assert _linea(esc, 2) == ac.unsaved_line("rama-existente")


def test_sin_rama_guardada_una_rama_remota_sigue_siendo_ajena(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    sin_registro = esc.commit(esc.main, "a.txt")
    esc.sube(RAMA, sin_registro)
    _sesion(esc, sin_registro, "b.txt")
    assert _publica(esc, capsys, "pr-listo") == 1
    assert esc.punta() == sin_registro
    assert any("rama-existente" in c for c in esc.comentarios())


def test_con_corregir_la_remota_que_avanza_desde_la_cabeza_no_se_acepta(
    esc: Escenario, capsys: pytest.CaptureFixture[str]
) -> None:
    cabeza = _sesion(esc, esc.main, "a.txt")
    assert _publica(esc, capsys) == 0  # guarda cabeza
    esc.doble.add_pull(RAMA, "cuerpo", head_sha=cabeza, author=APP_BOT)
    x = esc.commit(cabeza, "de-pedro.txt")
    esc.sube(RAMA, x)
    _sesion(esc, x, "b.txt")
    nuevo = salida(papel="corregir")
    esc.escribe(nuevo)
    codigo, informe, _ = esc.publica(capsys, papel="corregir", cabeza=cabeza)
    assert codigo == 1 and informe is not None
    assert informe["motivo"] == "no-avance-rapido"
    assert esc.punta() == x
