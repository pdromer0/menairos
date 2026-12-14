"""Los lectores de tareas con las del N.1 (T-19, 2.1 del plan).

Cada lector que buscaba la tarea solo en ``hito-N.tareas.yaml`` la busca también
en ``hito-N/correccion.tareas.yaml``: la identidad de un PR (``politica``, la
fusión, ``revisar``), lo crítico, las tareas que dependen de otra, el título del
squash, el hook de inicio de sesión y la validación de decisiones. Datos
sintéticos.
"""

from pathlib import Path

import pytest
import yaml
from doble_github import FakeGitHub

from menairos import pr_merge, pr_policy, session_review
from menairos.decision_validation import validate_decisions
from menairos.github import GitHub
from menairos.hooks.session_start import _task_of  # pyright: ignore[reportPrivateUsage]

REPO = "ejemplo/ejemplo"


def _tarea(ident: str, rama: str, **extra: object) -> dict[str, object]:
    return {
        "id": ident,
        "titulo": f"Tarea {ident}",
        "rama": rama,
        "especificacion": ["hito-1.md#algo"],
        "criterios_aceptacion": ["Algo"],
        **extra,
    }


def _escribe(raiz: Path, nombre: str, documento: object) -> None:
    ruta = raiz / nombre
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(yaml.safe_dump(documento, allow_unicode=True), encoding="utf-8")


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    _escribe(
        tmp_path,
        "docs/specs/hito-1.tareas.yaml",
        {
            "hito": 1,
            "titulo": "Hito 1",
            "tareas": [_tarea("T-01", "feat/h1-uno"), _tarea("T-02", "feat/h1-dos")],
        },
    )
    _escribe(
        tmp_path,
        "docs/specs/hito-1/correccion.tareas.yaml",
        {
            "hito": 1,
            "titulo": "Hito 1.1 — Corrección",
            "tareas": [
                _tarea("T-03", "fix/h1.1-v1", critica=True, motivo_critica="Toca X"),
                _tarea("T-04", "fix/h1.1-v2", depende_de=["T-03"]),
            ],
        },
    )
    return tmp_path


def _pr(doble: FakeGitHub, tarea: str) -> dict[str, object]:
    cuerpo = f"Algo.\n\n<!-- menairos:tarea={tarea} hito=1 -->\n"
    numero = doble.add_issue("Una tarea", cuerpo)["number"]
    return {"body": f"## Resumen\n\nAlgo.\n\n## Closes #{numero}\n", "number": 9}


def test_la_identidad_de_un_pr_de_una_tarea_del_n1(
    raiz: Path, doble_github: FakeGitHub
) -> None:
    doble_github.repo = REPO
    pull = _pr(doble_github, "T-03")
    cliente = GitHub(doble_github, read_only=True)
    issue, tarea, hito = session_review.identity(
        cliente, REPO, raiz, pull, "fix/h1.1-v1"
    )
    assert (tarea, hito) == ("T-03", 1)
    assert issue == 1
    with pytest.raises(session_review.Refused) as rechazo:
        session_review.identity(cliente, REPO, raiz, pull, "fix/h1.1-v9")
    assert rechazo.value.reason == "rama-ajena"


def test_lo_critico_de_una_tarea_del_n1(raiz: Path) -> None:
    assert pr_policy._is_critical(raiz, 1, "T-03")  # pyright: ignore[reportPrivateUsage]
    assert not pr_policy._is_critical(raiz, 1, "T-04")  # pyright: ignore[reportPrivateUsage]


def test_las_que_dependen_de_una_tarea_del_n1(raiz: Path) -> None:
    assert pr_merge.dependents(raiz, 1, "T-03") == ["T-04"]


def test_el_titulo_del_squash_de_una_tarea_del_n1(raiz: Path) -> None:
    decision = pr_merge.Decision(
        "fusionar", "lista", 9, "c" * 40, "a" * 40, 1, "T-03", 1, "fix/h1.1-v1"
    )
    assert pr_merge.squash_title(raiz, decision) == "fix: Tarea T-03 (T-03) (#9)"


def test_el_hook_reconoce_la_rama_del_n1_aunque_haya_otro_hito(raiz: Path) -> None:
    _escribe(
        raiz,
        "docs/specs/hito-2.tareas.yaml",
        {"hito": 2, "titulo": "Hito 2", "tareas": [_tarea("T-01", "feat/h2-a")]},
    )
    assert _task_of(raiz, "fix/h1.1-v2") == "T-04 · Tarea T-04"
    assert _task_of(raiz, "feat/h2-a") == "T-01 · Tarea T-01"
    assert _task_of(raiz, "otra") is None


def test_las_decisiones_de_una_tarea_del_n1_validan(raiz: Path) -> None:
    _escribe(
        raiz,
        "docs/specs/hito-1/decisiones/T-03.yaml",
        {
            "tarea": "T-03",
            "decisiones": [
                {
                    "id": "T-03-D1",
                    "decision": "Algo",
                    "motivo": "Porque sí",
                    "alternativas": ["Otra"],
                    "reversibilidad": "reversible",
                    "impacto": "bajo",
                    "decidido_por": "pedro",
                }
            ],
        },
    )
    informe = validate_decisions(raiz, 1, ["T-03"])
    assert informe.ok, informe.errors
