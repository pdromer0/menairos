"""``menairos sesion cambios`` (T-10): lo que pidió la revisión, para corregir.

Con el proyecto de ``test_fusion``: la revisión es el comentario de la App con
su marca en el PR, como lo publica T-05.
"""

import json
from pathlib import Path

import pytest
from ayuda_politica import Proyecto
from ayuda_publicar import REPO
from doble_github import APP_BOT, IMPOSTOR_BOT, FakeGitHub
from test_fusion import LA_APP, revisa

from menairos import app_comments as ac
from menairos import cli, session_correct
from menairos.github import GitHub


@pytest.fixture
def proyecto(tmp_path: Path, doble_github: FakeGitHub) -> Proyecto:
    return Proyecto(tmp_path / "proyecto", doble_github)


def cambios(p: Proyecto, cabeza: str | None = None) -> dict[str, object]:
    cliente = GitHub(p.doble, read_only=True)
    return session_correct.requested_changes(cliente, REPO, p.pr, cabeza or p.cabeza)


def test_da_el_informe_y_el_veredicto_de_la_cabeza(proyecto: Proyecto) -> None:
    revisa(proyecto, proyecto.cabeza, "cambios")
    assert cambios(proyecto) == {
        "pr": proyecto.pr,
        "cabeza": proyecto.cabeza,
        "revisada": proyecto.cabeza,
        "veredicto": "cambios",
        "informe": "Bien.",
        "decisiones": [],
    }


def test_con_el_veredicto_conservado_da_la_revision_de_la_cabeza_anterior(
    proyecto: Proyecto,
) -> None:
    anterior = proyecto.cabeza
    revisa(proyecto, anterior, "cambios")
    proyecto.avanza_main()
    proyecto.actualiza()
    proyecto.doble.add_check(
        "revision",
        "failure",
        sha=proyecto.cabeza,
        app=LA_APP,
        external_id=f"conservado-{anterior}",
    )
    resultado = cambios(proyecto)
    assert (resultado["cabeza"], resultado["revisada"]) == (proyecto.cabeza, anterior)


def test_vale_la_revision_mas_nueva_de_esa_cabeza(proyecto: Proyecto) -> None:
    revisa(proyecto, proyecto.cabeza, "aprobado", ejecucion=500)
    revisa(proyecto, proyecto.cabeza, "cambios", ejecucion=600)
    assert cambios(proyecto)["veredicto"] == "cambios"


def test_una_revision_aprobada_no_es_algo_que_corregir(proyecto: Proyecto) -> None:
    revisa(proyecto, proyecto.cabeza, "aprobado")
    with pytest.raises(session_correct.NoReview, match="no pide cambios"):
        cambios(proyecto)


@pytest.mark.parametrize("autor", ["dueno", "impostor", "sin-marca"])
def test_solo_cuenta_la_revision_de_la_app_con_su_marca(
    proyecto: Proyecto, autor: str
) -> None:
    marca = ac.Mark("revision", 1, "T-05", "revisar", 1, 9, "0123456789abcdef")
    revision = {
        "veredicto": "cambios",
        "informe": "Haz otra cosa.",
        "decisiones": [],
        "sha": proyecto.cabeza,
    }
    cuerpo = ac.review_comment(marca, revision, False)
    if autor == "sin-marca":
        proyecto.doble.add_comment(proyecto.pr, cuerpo.split("\n", 1)[1], APP_BOT)
    elif autor == "impostor":
        proyecto.doble.add_comment(proyecto.pr, cuerpo, IMPOSTOR_BOT)
    else:
        proyecto.doble.add_comment(proyecto.pr, cuerpo)
    with pytest.raises(session_correct.NoReview, match="no hay una revisión"):
        cambios(proyecto)


def test_otra_cabeza_no_tiene_revision(proyecto: Proyecto) -> None:
    revisa(proyecto, proyecto.cabeza, "cambios")
    with pytest.raises(session_correct.NoReview):
        cambios(proyecto, "e" * 40)


def test_la_orden_da_el_json_o_sale_con_1(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["sesion", "cambios", "--repo", REPO, "--pr", str(proyecto.pr)]
    assert cli.main([*argv, "--cabeza", proyecto.cabeza]) == 1
    assert json.loads(capsys.readouterr().out)["cambios"] is None
    revisa(proyecto, proyecto.cabeza, "cambios")
    assert cli.main([*argv, "--cabeza", proyecto.cabeza]) == 0
    assert json.loads(capsys.readouterr().out)["informe"] == "Bien."
    assert cli.main([*argv, "--cabeza", "abc"]) == 2


# ── Hallazgos de /code-review de la parte 2 ─────────────────────────────────


def test_una_revision_nueva_de_la_cabeza_gana_al_veredicto_conservado(
    proyecto: Proyecto,
) -> None:
    anterior = proyecto.cabeza
    revisa(proyecto, anterior, "aprobado")
    proyecto.avanza_main()
    proyecto.actualiza()
    proyecto.doble.add_check(
        "revision",
        "success",
        sha=proyecto.cabeza,
        app=LA_APP,
        external_id=f"conservado-{anterior}",
    )
    revisa(proyecto, proyecto.cabeza, "cambios", ejecucion=700)  # más nueva
    resultado = cambios(proyecto)
    assert resultado["revisada"] == proyecto.cabeza
    assert resultado["veredicto"] == "cambios"


def test_un_comentario_con_crlf_se_lee(proyecto: Proyecto) -> None:
    revisa(proyecto, proyecto.cabeza, "cambios")
    (comentario,) = proyecto.doble.comments[proyecto.pr]
    comentario["body"] = comentario["body"].replace("\n", "\r\n")
    assert cambios(proyecto)["veredicto"] == "cambios"


def test_un_conservado_sin_sha_sale_con_2(
    proyecto: Proyecto, capsys: pytest.CaptureFixture[str]
) -> None:
    proyecto.doble.add_check(
        "revision",
        "failure",
        sha=proyecto.cabeza,
        app=LA_APP,
        external_id="conservado-roto",
    )
    argv = ["sesion", "cambios", "--repo", REPO, "--pr", str(proyecto.pr)]
    assert cli.main([*argv, "--cabeza", proyecto.cabeza]) == 2
    assert "no dice de qué cabeza" in capsys.readouterr().err


def test_un_revision_en_marcha_no_tapa_el_veredicto_conservado(
    proyecto: Proyecto,
) -> None:
    """revisar se repite en la cabeza mientras la corrección arranca."""
    anterior = proyecto.cabeza
    revisa(proyecto, anterior, "cambios")
    proyecto.avanza_main()
    proyecto.actualiza()
    proyecto.doble.add_check(
        "revision",
        "failure",
        sha=proyecto.cabeza,
        app=LA_APP,
        external_id=f"conservado-{anterior}",
    )
    proyecto.doble.add_check("revision", None, sha=proyecto.cabeza, app=LA_APP)
    resultado = cambios(proyecto)
    assert resultado["revisada"] == anterior
