"""``sesion cambios --revision``: el «Request changes» de Pedro en el PR de cierre.

El ``workflow_dispatch`` que lanza el ``corregir`` del cierre lo puede lanzar a
mano cualquiera con escritura (A2), así que todo se comprueba otra vez por la
API: el PR de cierre de la App, la cuenta del dueño, el estado y la cabeza.
Con cualquier otra cosa, nada (sale con 1). Los datos son sintéticos.
"""

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from doble_github import APP_BOT, OWNER_ID, FakeGitHub, user

from menairos import cli, session_correct
from menairos.github import GitHub
from menairos.task_issues import Fingerprint, marker_text
from menairos.tracking import tracking_mark

CABEZA = "c" * 40
OTRA = "d" * 40


class Cierre:
    """Un hito 1 con su seguimiento y el PR de cierre de la App."""

    def __init__(self) -> None:
        self.doble = FakeGitHub()
        self.repo = self.doble.repo
        self.seguimiento = self.doble.add_issue(
            "Seguimiento del hito 1",
            f"{tracking_mark(1, 5).text}\nLa tabla.\n",
            author=APP_BOT,
        )["number"]
        self.pull = self.doble.add_pull(
            "chore/h1-cierre",
            f"El informe.\n\n## Closes #{self.seguimiento}\n",
            author=APP_BOT,
            head_sha=CABEZA,
        )
        self.pr = self.pull["number"]

    def revision(
        self,
        estado: str = "CHANGES_REQUESTED",
        autor: dict[str, Any] | None = None,
        cabeza: str = CABEZA,
        cuerpo: str = "V2: al siguiente hito\r\nY cambia el título.",
    ) -> int:
        dueno = {**user(self.repo.split("/")[0]), "id": OWNER_ID}
        hecha = self.doble.add_review(
            self.pr, estado, cuerpo, author=autor if autor is not None else dueno
        )
        hecha["commit_id"] = cabeza
        return hecha["id"]

    def lee(self, revision: int, raiz: Path) -> dict[str, Any]:
        cliente = GitHub(self.doble, read_only=True)
        return session_correct.pedro_changes(
            cliente, self.repo, raiz, self.pr, revision
        )


TOML = """[menairos]
version = "3.1.0-dev"

[proyecto]
nombre = "ejemplo"
repo = "ejemplo/ejemplo"

[stack]
plantillas = ["base"]
"""


@pytest.fixture
def cierre(tmp_path: Path) -> Cierre:
    (tmp_path / "menairos.toml").write_text(TOML, encoding="utf-8")
    return Cierre()


def test_da_el_cuerpo_de_la_revision_y_la_identidad_de_cierre(
    cierre: Cierre, tmp_path: Path
) -> None:
    revision = cierre.revision()
    assert cierre.lee(revision, tmp_path) == {
        "pr": cierre.pr,
        "cabeza": CABEZA,
        "rama": "chore/h1-cierre",
        "issue": cierre.seguimiento,
        "tarea": "cierre",
        "hito": 1,
        "revision": revision,
        "cuerpo": "V2: al siguiente hito\nY cambia el título.",
        "modelo": "sonnet",
        "esfuerzo": "high",
    }


@pytest.mark.parametrize(
    ("cambio", "motivo"),
    [
        ({"autor": user("otro")}, "no es de la cuenta del dueño"),
        # Un Bot con el login del dueño no es el dueño.
        ({"autor": {"login": "", "type": "Bot", "id": OWNER_ID}}, "del dueño"),
        ({"estado": "APPROVED"}, "no pide cambios"),
        ({"estado": "COMMENTED"}, "no pide cambios"),
        ({"cabeza": OTRA}, "no es de la cabeza actual"),
    ],
)
def test_una_revision_que_no_vale_no_lanza_nada(
    cierre: Cierre, tmp_path: Path, cambio: dict[str, Any], motivo: str
) -> None:
    if cambio.get("autor", {}).get("login") == "":
        cambio["autor"]["login"] = cierre.repo.split("/")[0]
    revision = cierre.revision(**cambio)
    with pytest.raises(session_correct.NoReview, match=motivo):
        cierre.lee(revision, tmp_path)


def test_una_revision_que_no_existe_no_lanza_nada(
    cierre: Cierre, tmp_path: Path
) -> None:
    with pytest.raises(session_correct.NoReview, match="no tiene la revisión"):
        cierre.lee(999, tmp_path)


def test_un_pr_que_no_es_de_cierre_no_lanza_nada(
    cierre: Cierre, tmp_path: Path
) -> None:
    cierre.pull["head"]["ref"] = "feat/h1-tarea"
    with pytest.raises(session_correct.NoReview, match="no es el PR de cierre"):
        cierre.lee(cierre.revision(), tmp_path)


def test_el_pr_de_una_tarea_no_lanza_nada(cierre: Cierre, tmp_path: Path) -> None:
    """Un «Request changes» en el PR de una tarea: ese PR tiene sus rondas (T-10)."""
    specs = tmp_path / "docs" / "specs"
    specs.mkdir(parents=True)
    tareas = {
        "hito": 1,
        "titulo": "Ejemplo",
        "tareas": [
            {
                "id": "T-01",
                "titulo": "Tarea",
                "rama": "feat/h1-tarea",
                "especificacion": ["hito-1.md"],
                "criterios_aceptacion": ["Funciona"],
            }
        ],
    }
    (specs / "hito-1.tareas.yaml").write_text(yaml.safe_dump(tareas), "utf-8")
    huella = Fingerprint("a" * 16, "b" * 16, "c" * 16)
    tarea = cierre.doble.add_issue(
        "T-01 · Tarea", f"Tarea.\n\n{marker_text('T-01', 1, None, huella)}"
    )["number"]
    cierre.pull["head"]["ref"] = "feat/h1-tarea"
    cierre.pull["body"] = f"## Closes #{tarea}\n"
    with pytest.raises(session_correct.NoReview, match="no es el PR de cierre"):
        cierre.lee(cierre.revision(), tmp_path)


def test_un_pr_que_no_es_de_la_app_no_lanza_nada(
    cierre: Cierre, tmp_path: Path
) -> None:
    cierre.pull["user"] = {**user(cierre.repo.split("/")[0]), "id": OWNER_ID}
    cierre.pull["performed_via_github_app"] = None
    with pytest.raises(session_correct.NoReview, match="no es un PR de la App"):
        cierre.lee(cierre.revision(), tmp_path)


def test_un_pr_cerrado_no_lanza_nada(cierre: Cierre, tmp_path: Path) -> None:
    cierre.pull["state"] = "closed"
    with pytest.raises(session_correct.NoReview, match="no está abierto"):
        cierre.lee(cierre.revision(), tmp_path)


def test_la_cli_sale_con_1_y_el_motivo(
    cierre: Cierre,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        cli, "GitHub", lambda **opciones: GitHub(cierre.doble, **opciones)
    )
    base = ["sesion", "cambios", "--repo", cierre.repo, "--pr", str(cierre.pr)]
    buena = cierre.revision()
    assert cli.main([*base, "--revision", str(buena), "--raiz", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out)["revision"] == buena
    aprobada = cierre.revision("APPROVED")
    assert cli.main([*base, "--revision", str(aprobada), "--raiz", str(tmp_path)]) == 1
    assert "no pide cambios" in json.loads(capsys.readouterr().out)["motivo"]
    assert cli.main([*base, "--revision", str(buena), "--cabeza", CABEZA]) == 2
    assert "solo una de las dos" in capsys.readouterr().err
