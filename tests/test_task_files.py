"""Tests de la función común de las tareas de un hito (T-19, 2.1 del plan).

Las tareas del hito y las del N.1 (``hito-N/correccion.tareas.yaml``) se leen
igual, del disco o de un commit; la marca de publicación completa lleva la huella
de los ids y las ramas. Los datos son sintéticos.
"""

from pathlib import Path
from typing import Any

import pytest
import yaml

from menairos import task_files
from menairos.spec_validation import UsageError, latest_milestone


def _tarea(ident: str, rama: str, **extra: Any) -> dict[str, Any]:
    return {
        "id": ident,
        "titulo": f"Tarea {ident}",
        "rama": rama,
        "especificacion": ["hito-2.md#algo"],
        "criterios_aceptacion": ["Funciona"],
        **extra,
    }


HITO = {
    "hito": 2,
    "titulo": "Hito 2 — Ejemplo",
    "tareas": [_tarea("T-01", "feat/h2-uno"), _tarea("T-02", "feat/h2-dos")],
}
N1 = {
    "hito": 2,
    "titulo": "Hito 2.1 — Corrección",
    "tareas": [
        _tarea(
            "T-03",
            "fix/h2.1-v1",
            especificacion=["../hito-2.md#validación-funcional"],
            modo="automatico",
            comprobacion="V1",
        )
    ],
}


def _escribe(raiz: Path, nombre: str, documento: Any) -> None:
    ruta = raiz / nombre
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(yaml.safe_dump(documento, allow_unicode=True), encoding="utf-8")


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    _escribe(tmp_path, "docs/specs/hito-2.tareas.yaml", HITO)
    return tmp_path


def test_las_rutas_de_los_dos_ficheros() -> None:
    assert task_files.main_path(2) == "docs/specs/hito-2.tareas.yaml"
    assert task_files.correction_path(2) == "docs/specs/hito-2/correccion.tareas.yaml"


def test_sin_n1_solo_el_fichero_del_hito(raiz: Path) -> None:
    ficheros = task_files.load(raiz, 2)
    assert [f.path for f in ficheros] == ["docs/specs/hito-2.tareas.yaml"]
    assert [t["id"] for t in task_files.all_tasks(raiz, 2)] == ["T-01", "T-02"]
    assert task_files.correction_tasks(raiz, 2) is None


def test_con_n1_las_dos_con_su_ruta_y_sus_valores_por_defecto(raiz: Path) -> None:
    _escribe(raiz, "docs/specs/hito-2/correccion.tareas.yaml", N1)
    ficheros = task_files.load(raiz, 2)
    assert [(f.path, f.correction) for f in ficheros] == [
        ("docs/specs/hito-2.tareas.yaml", False),
        ("docs/specs/hito-2/correccion.tareas.yaml", True),
    ]
    assert [t["id"] for t in task_files.all_tasks(raiz, 2)] == ["T-01", "T-02", "T-03"]
    assert [t["id"] for t in task_files.all_tasks(raiz, 2, correction=False)] == [
        "T-01",
        "T-02",
    ]
    # Valores por defecto aplicados, como en load_required + apply_defaults.
    assert ficheros[1].tasks[0]["depende_de"] == []
    assert ficheros[1].tasks[0]["critica"] is False


def test_find_da_el_fichero_de_cada_tarea(raiz: Path) -> None:
    _escribe(raiz, "docs/specs/hito-2/correccion.tareas.yaml", N1)
    encontrada = task_files.find(raiz, 2, "T-03")
    assert encontrada is not None
    assert encontrada[0] == "docs/specs/hito-2/correccion.tareas.yaml"
    assert encontrada[1]["rama"] == "fix/h2.1-v1"
    hito = task_files.find(raiz, 2, "T-01")
    assert hito is not None and hito[0] == "docs/specs/hito-2.tareas.yaml"
    assert task_files.find(raiz, 2, "T-09") is None


def test_el_n1_no_cambia_el_hito_mas_alto(raiz: Path) -> None:
    _escribe(raiz, "docs/specs/hito-2/correccion.tareas.yaml", N1)
    assert latest_milestone(raiz) == 2


def test_un_id_repetido_entre_los_dos_es_un_error(raiz: Path) -> None:
    repetido = {**N1, "tareas": [_tarea("T-02", "fix/h2.1-v1")]}
    _escribe(raiz, "docs/specs/hito-2/correccion.tareas.yaml", repetido)
    with pytest.raises(UsageError, match="repite tareas.*T-02"):
        task_files.load(raiz, 2)


def test_el_n1_de_otro_hito_es_un_error(raiz: Path) -> None:
    _escribe(raiz, "docs/specs/hito-2/correccion.tareas.yaml", {**N1, "hito": 3})
    with pytest.raises(UsageError, match="dice hito 3, no 2"):
        task_files.load(raiz, 2)


def test_un_n1_que_no_cumple_el_esquema_es_un_error(raiz: Path) -> None:
    _escribe(raiz, "docs/specs/hito-2/correccion.tareas.yaml", {"hito": 2})
    with pytest.raises(UsageError):
        task_files.load(raiz, 2)


def test_sin_el_fichero_del_hito_es_un_error(tmp_path: Path) -> None:
    with pytest.raises(UsageError, match="falta"):
        task_files.load(tmp_path, 2)


def test_lee_de_un_commit_con_read(tmp_path: Path) -> None:
    """El publicador lee de ``main`` con ``git show``: nada del disco."""
    textos = {
        "docs/specs/hito-2.tareas.yaml": yaml.safe_dump(HITO, allow_unicode=True),
        "docs/specs/hito-2/correccion.tareas.yaml": yaml.safe_dump(
            N1, allow_unicode=True
        ),
    }
    encontrada = task_files.find(tmp_path, 2, "T-03", read=textos.get)
    assert encontrada is not None
    assert encontrada[1]["rama"] == "fix/h2.1-v1"
    with pytest.raises(UsageError, match="falta"):
        task_files.load(tmp_path, 2, read={}.get)
    with pytest.raises(UsageError, match="no se puede leer"):
        task_files.load(
            tmp_path, 2, read={"docs/specs/hito-2.tareas.yaml": "a: [1"}.get
        )


def test_la_huella_es_de_ids_y_ramas_no_del_formato() -> None:
    tareas = [_tarea("T-03", "fix/h2.1-v1"), _tarea("T-04", "fix/h2.1-v2")]
    otra_forma = [
        {**tareas[1], "titulo": "Otro título"},
        {**tareas[0], "criterios_aceptacion": ["Otro"]},
    ]
    huella = task_files.publication_digest(tareas)
    assert huella == task_files.publication_digest(otra_forma)
    assert huella != task_files.publication_digest(tareas[:1])
    assert huella != task_files.publication_digest(
        [tareas[0], {**tareas[1], "rama": "fix/h2.1-v9"}]
    )


def test_la_marca_de_publicacion_se_lee() -> None:
    tareas = [_tarea("T-03", "fix/h2.1-v1")]
    marca = task_files.publication_mark(2, tareas)
    huella = task_files.publication_digest(tareas)
    assert marca == f"<!-- menairos:publicado hito=2 huella={huella} -->"
    assert task_files.read_publication_mark(f"Texto\r\n{marca}\r\n") == (2, huella)
    assert task_files.read_publication_mark(f"{marca}\n{marca}") is None
    assert task_files.read_publication_mark(None) is None
    assert task_files.read_publication_mark("sin marca") is None
