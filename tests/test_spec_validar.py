"""Tests de `menairos spec validar` (T-06 y T-10): E01–E13, A01–A04 y casos de 2.3.

Cada test construye un proyecto mínimo válido en una carpeta temporal y le cambia
lo que prueba. Los datos son sintéticos.
"""

import argparse
import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from ayuda_spec_repo import sin_primer_cierre

from menairos import attempts, pr_rounds, spec_validation, yaml_inline
from menairos.cli import (  # pyright: ignore[reportPrivateUsage]
    _translate,
    build_parser,
    main,
)
from menairos.inert_keys import ATTEMPTS, PLAN_ROUNDS, ROUNDS
from menairos.schemas import load_schema
from menairos.spec_validation import (
    CONFIG_CHECKS,
    DATA_CHECKS,
    Report,
    UsageError,
    validate_spec,
)

RAIZ = Path(__file__).resolve().parents[1]

TOML = """\
[menairos]
version = "3.0.0"

[proyecto]
nombre = "ejemplo"
repo = "ejemplo/ejemplo"

[stack]
plantillas = ["base"]
"""

HITO_MD = """\
# Hito 1 — Ejemplo

## 1.1 Primera

## 1.2 Segunda

## Validación funcional

- ✅ La primera funciona — `uv run pytest`
- 👁 La segunda se ve bien.
"""

ABIERTAS = """\
# Abiertas

## Producto

### ¿Algo pendiente?

**Justificación:** se decide más adelante.
"""

ADR = """\
# 0001. Stack

- **Tipo:** stack
- **Decidido por:** pedro
"""


def _tarea(numero: int, **cambios: Any) -> dict[str, Any]:
    tid = f"T-{numero:02d}"
    tarea: dict[str, Any] = {
        "id": tid,
        "titulo": f"Tarea {numero}",
        "rama": f"feat/h1-tarea-{numero}",
        "area": "nucleo",
        "especificacion": ["hito-1.md#11-primera"],
        "criterios_aceptacion": ["Funciona"],
    }
    tarea.update(cambios)
    return tarea


def _tareas_base() -> dict[str, Any]:
    return {
        "hito": 1,
        "titulo": "Hito 1 — Ejemplo",
        "tareas": [
            _tarea(1),
            _tarea(2, depende_de=["T-01"], especificacion=["hito-1.md#12-segunda"]),
            _tarea(3, depende_de=["T-01", "T-02"], especificacion=["hito-1.md"]),
        ],
    }


def _yaml(documento: Any) -> str:
    return yaml.safe_dump(documento, allow_unicode=True, sort_keys=False)


def _proyecto(
    raiz: Path,
    *,
    tareas: Any = None,
    tareas_texto: str | None = None,
    toml: str = TOML,
    hito_md: str = HITO_MD,
    abiertas: str = ABIERTAS,
    adrs: dict[str, str] | None = None,
    hito: int = 1,
) -> Path:
    """Escribe un proyecto mínimo (válido si no se cambia nada) y devuelve su raíz."""
    specs = raiz / "docs" / "specs"
    specs.mkdir(parents=True, exist_ok=True)
    (raiz / "docs" / "decisiones").mkdir(exist_ok=True)
    (raiz / "menairos.toml").write_text(toml, encoding="utf-8")
    texto = tareas_texto
    if texto is None:
        texto = _yaml(_tareas_base() if tareas is None else tareas)
    (specs / f"hito-{hito}.tareas.yaml").write_text(texto, encoding="utf-8")
    (specs / f"hito-{hito}.md").write_text(hito_md, encoding="utf-8")
    (raiz / "docs" / "abiertas.md").write_text(abiertas, encoding="utf-8")
    for nombre, contenido in ({"0001-stack.md": ADR} if adrs is None else adrs).items():
        (raiz / "docs" / "decisiones" / nombre).write_text(contenido, encoding="utf-8")
    return raiz


def _con(cambio: Callable[[dict[str, Any]], object]) -> dict[str, Any]:
    documento = copy.deepcopy(_tareas_base())
    cambio(documento)
    return documento


def _codigos(informe: Report) -> list[tuple[str, str, str]]:
    return [(f.code, f.file, f.path) for f in informe.errors + informe.warnings]


TAREAS = "docs/specs/hito-1.tareas.yaml"


# ── Proyecto válido y repo ──────────────────────────────────────────────────


def test_el_proyecto_minimo_es_valido(tmp_path: Path) -> None:
    informe = validate_spec(_proyecto(tmp_path))
    assert informe.ok
    assert _codigos(informe) == []
    assert informe.milestone == 1
    assert informe.tasks_file == TAREAS
    assert informe.skipped == ()


def test_el_propio_repo_valida() -> None:
    """La especificación de Menairos pasa sin errores ni avisos (decisión de Pedro)."""
    if sin_primer_cierre(RAIZ):
        return
    informe = validate_spec(RAIZ)
    assert informe.errors == ()
    assert {(f.code, f.path) for f in informe.warnings} == {
        ("A07", "modulos.orquestador"),
        ("A07", "modulos.auto_merge"),
    }


def test_bom_y_crlf_en_todos_los_ficheros(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    for ruta in raiz.rglob("*"):
        if ruta.is_file():
            texto = ruta.read_text(encoding="utf-8").replace("\n", "\r\n")
            ruta.write_bytes(("\ufeff" + texto).encode())
    assert _codigos(validate_spec(raiz)) == []


# ── E01: menairos.toml ──────────────────────────────────────────────────────


def test_e01_menairos_toml_no_cumple_el_esquema(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, toml=TOML + "\n[modo]\ndefeto = 'manual'\n")
    assert _codigos(validate_spec(raiz)) == [("E01", "menairos.toml", "modo.defeto")]


@pytest.mark.parametrize(
    ("toml", "mensaje"),
    [
        (TOML + "\n[proyecto\n", "no se puede leer el TOML: "),
        (TOML.replace('"ejemplo"\n', '"ejemplo"\nnombre = "otro"\n', 1), "TOML"),
    ],
    ids=["sintaxis", "clave-repetida"],
)
def test_e01_un_toml_ilegible_es_e01_y_no_un_error_de_uso(
    tmp_path: Path, toml: str, mensaje: str
) -> None:
    informe = validate_spec(_proyecto(tmp_path, toml=toml))
    assert _codigos(informe) == [("E01", "menairos.toml", "")]
    assert mensaje in informe.errors[0].message


def test_e01_no_utf8(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    (raiz / "menairos.toml").write_bytes(TOML.encode("utf-16"))
    informe = validate_spec(raiz)
    assert _codigos(informe) == [("E01", "menairos.toml", "")]
    assert informe.errors[0].message == "no se puede leer: no está en UTF-8"


def test_con_e01_no_se_comprueba_e03_a_e09_pero_si_e10_a_e12(tmp_path: Path) -> None:
    tareas = _con(lambda d: d["tareas"][1].update(depende_de=["T-99"]))
    raiz = _proyecto(
        tmp_path,
        toml="[menairos]\n",
        tareas=tareas,
        hito_md="# Hito 1\n",
        abiertas="### Punto\n",
        adrs={},
    )
    informe = validate_spec(raiz)
    assert [f.code for f in informe.errors] == [
        "E01",
        "E01",
        "E01",
        "E10",
        "E11",
        "E12",
    ]
    assert informe.skipped == DATA_CHECKS + CONFIG_CHECKS


# ── E02: hito-N.tareas.yaml ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("texto", "ruta"),
    [
        ("", ""),
        ("hito: 1\ntitulo: Hito\ntareas: []\n", "tareas"),
        ("hito: 1\ntitulo: null\ntareas: []\n", "titulo"),
    ],
    ids=["yaml-vacio", "tareas-vacia", "valor-null"],
)
def test_e02_casos_vacios(tmp_path: Path, texto: str, ruta: str) -> None:
    informe = validate_spec(_proyecto(tmp_path, tareas_texto=texto))
    assert ("E02", TAREAS, ruta) in _codigos(informe)
    assert {f.code for f in informe.errors} == {"E02"}
    assert informe.skipped == DATA_CHECKS


def test_e02_null_en_una_lista_de_una_tarea(tmp_path: Path) -> None:
    tareas = _con(lambda d: d["tareas"][0].update(depende_de=None))
    informe = validate_spec(_proyecto(tmp_path, tareas=tareas))
    assert _codigos(informe) == [("E02", TAREAS, "tareas[0].depende_de")]


def test_e02_id_sin_relleno(tmp_path: Path) -> None:
    tareas = _con(lambda d: d["tareas"][0].update(id="T-1"))
    informe = validate_spec(_proyecto(tmp_path, tareas=tareas))
    assert _codigos(informe) == [("E02", TAREAS, "tareas[0].id")]


def test_e02_id_de_tres_digitos_con_cero(tmp_path: Path) -> None:
    tareas = _con(lambda d: d["tareas"][1].update(depende_de=["T-001"]))
    informe = validate_spec(_proyecto(tmp_path, tareas=tareas))
    assert _codigos(informe) == [("E02", TAREAS, "tareas[1].depende_de[0]")]


def test_e02_anclas_y_alias_de_yaml_se_aceptan(tmp_path: Path) -> None:
    texto = _yaml(_tareas_base()).replace(
        "  criterios_aceptacion:\n  - Funciona\n",
        "  criterios_aceptacion: &criterios\n  - Funciona\n",
        1,
    )
    texto = texto.replace(
        "  criterios_aceptacion:\n  - Funciona\n",
        "  criterios_aceptacion: *criterios\n",
    )
    assert "*criterios" in texto
    assert _codigos(validate_spec(_proyecto(tmp_path, tareas_texto=texto))) == []


def test_e02_un_alias_en_bucle_es_error_de_esquema(tmp_path: Path) -> None:
    texto = _yaml(_tareas_base()).replace(
        "  criterios_aceptacion:\n  - Funciona\n",
        "  criterios_aceptacion: &bucle\n  - *bucle\n",
        1,
    )
    informe = validate_spec(_proyecto(tmp_path, tareas_texto=texto))
    assert {f.code for f in informe.errors} == {"E02"}


def test_e02_clave_repetida(tmp_path: Path) -> None:
    texto = _yaml(_tareas_base()).replace("hito: 1\n", "hito: 1\nhito: 1\n", 1)
    informe = validate_spec(_proyecto(tmp_path, tareas_texto=texto))
    assert _codigos(informe) == [("E02", TAREAS, "")]
    assert "clave repetida «hito» en la línea 2" in informe.errors[0].message


def test_e02_sintaxis_con_linea_y_columna(tmp_path: Path) -> None:
    informe = validate_spec(_proyecto(tmp_path, tareas_texto="hito: [1\ntitulo: x\n"))
    assert _codigos(informe) == [("E02", TAREAS, "")]
    assert informe.errors[0].message.startswith("no se puede leer el YAML (línea ")


def test_e02_un_entero_de_mas_de_4300_cifras_no_rompe(tmp_path: Path) -> None:
    texto = _yaml(_tareas_base()).replace("hito: 1\n", f"hito: {'9' * 5000}\n", 1)
    informe = validate_spec(_proyecto(tmp_path, tareas_texto=texto))
    assert _codigos(informe) == [("E02", TAREAS, "")]


def test_e02_un_anidamiento_muy_hondo_no_rompe(tmp_path: Path) -> None:
    texto = "hito: 1\ntitulo: x\ntareas: " + "[" * 5000 + "]" * 5000 + "\n"
    informe = validate_spec(_proyecto(tmp_path, tareas_texto=texto))
    assert {f.code for f in informe.errors} == {"E02"}


def test_e02_el_hito_no_coincide_con_el_nombre_y_no_corta_el_resto(
    tmp_path: Path,
) -> None:
    tareas = _con(
        lambda d: (d.update(hito=0), d["tareas"][1].update(depende_de=["T-99"]))
    )
    informe = validate_spec(_proyecto(tmp_path, tareas=tareas))
    assert _codigos(informe) == [
        ("E02", TAREAS, "hito"),
        ("E05", TAREAS, "tareas[1].depende_de[0]"),
    ]
    assert "del hito 1 y «hito» dice 0" in informe.errors[0].message


def test_con_e02_no_se_comprueba_e03_a_e09_pero_si_e10(tmp_path: Path) -> None:
    tareas = _con(lambda d: d["tareas"].append({"id": "T-01"}))
    raiz = _proyecto(tmp_path, tareas=tareas, hito_md="# Hito 1\n")
    informe = validate_spec(raiz)
    assert {f.code for f in informe.errors} == {"E02", "E10"}
    assert informe.skipped == DATA_CHECKS


# ── E03–E06 ─────────────────────────────────────────────────────────────────


def test_e03_id_repetido_en_el_ultimo_elemento(tmp_path: Path) -> None:
    tareas = _con(lambda d: d["tareas"].append(_tarea(1, rama="feat/h1-otra")))
    informe = validate_spec(_proyecto(tmp_path, tareas=tareas))
    assert _codigos(informe) == [("E03", TAREAS, "tareas[3].id")]
    assert (
        informe.errors[0].message
        == "el id «T-01» está repetido: ya se usó en tareas[0]"
    )


def test_e04_rama_repetida(tmp_path: Path) -> None:
    tareas = _con(lambda d: d["tareas"][2].update(rama="feat/h1-tarea-1"))
    informe = validate_spec(_proyecto(tmp_path, tareas=tareas))
    assert _codigos(informe) == [("E04", TAREAS, "tareas[2].rama")]
    assert "ya se usó en tareas[0]" in informe.errors[0].message


def test_e05_dependencia_que_no_existe_en_el_primero_y_el_ultimo(
    tmp_path: Path,
) -> None:
    tareas = _con(lambda d: d["tareas"][2].update(depende_de=["T-98", "T-01", "T-99"]))
    informe = validate_spec(_proyecto(tmp_path, tareas=tareas))
    assert _codigos(informe) == [
        ("E05", TAREAS, "tareas[2].depende_de[0]"),
        ("E05", TAREAS, "tareas[2].depende_de[2]"),
    ]


def test_e06_dependencia_de_si_misma_no_es_e07(tmp_path: Path) -> None:
    tareas = _con(lambda d: d["tareas"][0].update(depende_de=["T-01"]))
    informe = validate_spec(_proyecto(tmp_path, tareas=tareas))
    assert _codigos(informe) == [("E06", TAREAS, "tareas[0].depende_de[0]")]
    assert informe.errors[0].message == "«T-01» depende de sí misma"


# ── E07: ciclos ─────────────────────────────────────────────────────────────


def _cadena(n: int, desde: int = 1) -> list[dict[str, Any]]:
    """n tareas en ciclo: cada una depende de la siguiente y la última de la primera."""
    numeros = list(range(desde, desde + n))
    return [
        _tarea(k, rama=f"feat/h1-t{k}", depende_de=[f"T-{numeros[(i + 1) % n]:02d}"])
        for i, k in enumerate(numeros)
    ]


def _e07(informe: Report) -> list[tuple[str, str]]:
    return [(f.path, f.message) for f in informe.errors if f.code == "E07"]


def test_e07_un_ciclo_con_su_ejemplo(tmp_path: Path) -> None:
    tareas = _con(lambda d: d["tareas"][0].update(depende_de=["T-03"]))
    informe = validate_spec(_proyecto(tmp_path, tareas=tareas))
    assert [f.code for f in informe.errors] == ["E07"]
    assert _e07(informe) == [
        (
            "tareas[0].depende_de[0]",
            "ciclo de dependencias: T-01 → T-03 → T-01; "
            "dependen unas de otras T-01, T-02 y T-03",
        )
    ]


def test_e07_un_ciclo_de_60_tareas(tmp_path: Path) -> None:
    tareas = {"hito": 1, "titulo": "Hito 1", "tareas": _cadena(60)}
    informe = validate_spec(_proyecto(tmp_path, tareas=tareas))
    ((ruta, mensaje),) = _e07(informe)
    ids = [f"T-{k:02d}" for k in range(1, 61)]
    assert ruta == "tareas[0].depende_de[0]"
    assert mensaje == "ciclo de dependencias: " + " → ".join([*ids, "T-01"])


def test_e07_un_ciclo_de_1000_tareas_no_agota_la_recursion(tmp_path: Path) -> None:
    tareas = {"hito": 1, "titulo": "Hito 1", "tareas": _cadena(1000, desde=0)}
    tareas["tareas"][0]["id"] = "T-00"
    informe = validate_spec(_proyecto(tmp_path, tareas=tareas))
    assert [f.code for f in informe.errors] == ["E07"]
    assert informe.errors[0].message.count("→") == 1000


def test_e07_varios_ciclos_a_la_vez_en_orden_estable(tmp_path: Path) -> None:
    # Tres componentes, desordenadas en el YAML, y una cuarta con dos ciclos solapados.
    tareas = [
        _tarea(30, rama="feat/h1-t30", depende_de=["T-31"]),
        _tarea(10, rama="feat/h1-t10", depende_de=["T-11"]),
        _tarea(31, rama="feat/h1-t31", depende_de=["T-30"]),
        _tarea(20, rama="feat/h1-t20", depende_de=["T-21", "T-22"]),
        _tarea(11, rama="feat/h1-t11", depende_de=["T-10"]),
        _tarea(21, rama="feat/h1-t21", depende_de=["T-20"]),
        _tarea(22, rama="feat/h1-t22", depende_de=["T-20"]),
        _tarea(40, rama="feat/h1-t40", depende_de=["T-10"]),
    ]
    informe = validate_spec(
        _proyecto(tmp_path, tareas={"hito": 1, "titulo": "Hito 1", "tareas": tareas})
    )
    assert _e07(informe) == [
        ("tareas[0].depende_de[0]", "ciclo de dependencias: T-30 → T-31 → T-30"),
        ("tareas[1].depende_de[0]", "ciclo de dependencias: T-10 → T-11 → T-10"),
        (
            "tareas[3].depende_de[0]",
            "ciclo de dependencias: T-20 → T-21 → T-20; "
            "dependen unas de otras T-20, T-21 y T-22",
        ),
    ]


def test_e07_no_cuenta_dependencias_que_no_existen(tmp_path: Path) -> None:
    tareas = _con(lambda d: d["tareas"][0].update(depende_de=["T-99"]))
    informe = validate_spec(_proyecto(tmp_path, tareas=tareas))
    assert [f.code for f in informe.errors] == ["E05"]


def test_e07_con_ids_repetidos_junta_sus_dependencias(tmp_path: Path) -> None:
    tareas = _con(
        lambda d: d["tareas"].append(
            _tarea(1, rama="feat/h1-otra", depende_de=["T-02"])
        )
    )
    informe = validate_spec(_proyecto(tmp_path, tareas=tareas))
    assert [f.code for f in informe.errors] == ["E03", "E07"]
    assert _e07(informe) == [
        ("tareas[3].depende_de[0]", "ciclo de dependencias: T-01 → T-02 → T-01")
    ]


# ── E08–E09: enlaces ────────────────────────────────────────────────────────


def _enlaces(*enlaces: str) -> dict[str, Any]:
    return _con(lambda d: d["tareas"][2].update(especificacion=list(enlaces)))


def test_e08_fichero_que_no_existe_en_el_ultimo_enlace(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, tareas=_enlaces("hito-1.md", "otro.md"))
    informe = validate_spec(raiz)
    assert _codigos(informe) == [("E08", TAREAS, "tareas[2].especificacion[1]")]
    assert informe.errors[0].message == (
        "el fichero «otro.md» no existe (se busca en «docs/specs/otro.md»)"
    )


def test_e08_los_enlaces_se_resuelven_desde_la_carpeta_del_yaml(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, tareas=_enlaces("../abiertas.md#algo-pendiente"))
    (raiz / "hito-1.md").write_text("# Solo en la raíz\n", encoding="utf-8")
    assert _codigos(validate_spec(raiz)) == []
    raiz2 = _proyecto(tmp_path / "otro", tareas=_enlaces("docs/specs/hito-1.md"))
    assert [f.code for f in validate_spec(raiz2).errors] == ["E08"]


@pytest.mark.parametrize(
    "enlace", ["../../../fuera.md", "/etc/fuera.md"], ids=["relativo", "absoluto"]
)
def test_e08_enlace_fuera_del_repo(tmp_path: Path, enlace: str) -> None:
    raiz = _proyecto(tmp_path / "repo", tareas=_enlaces(enlace))
    (tmp_path / "fuera.md").write_text("# Fuera\n", encoding="utf-8")
    informe = validate_spec(raiz)
    assert _codigos(informe) == [("E08", TAREAS, "tareas[2].especificacion[0]")]
    assert informe.errors[0].message == f"«{enlace}» apunta fuera del repo"


def test_e08_symlink_que_sale_del_repo(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path / "repo", tareas=_enlaces("enlace.md"))
    (tmp_path / "fuera.md").write_text("# Fuera\n", encoding="utf-8")
    (raiz / "docs" / "specs" / "enlace.md").symlink_to(tmp_path / "fuera.md")
    assert [f.code for f in validate_spec(raiz).errors] == ["E08"]


def test_e08_una_carpeta_no_es_un_fichero(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, tareas=_enlaces("carpeta.md"))
    (raiz / "docs" / "specs" / "carpeta.md").mkdir()
    assert [f.code for f in validate_spec(raiz).errors] == ["E08"]


def test_e08_mayusculas_distintas_aunque_el_disco_no_las_distinga(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = _proyecto(tmp_path)
    original = spec_validation.os.listdir

    def listdir(carpeta: Path) -> list[str]:
        return [n.replace("hito-1.md", "Hito-1.md") for n in original(carpeta)]

    monkeypatch.setattr(spec_validation.os, "listdir", listdir)
    informe = validate_spec(raiz)
    assert {f.code for f in informe.errors} == {"E08"}
    assert "no coincide en mayúsculas" in informe.errors[0].message


ANCLAS_MD = (
    HITO_MD
    + """
## ¿Qué?

## `menairos.toml`

## Repetido

## Repetido

```
## Dentro de código
```
"""
)


@pytest.mark.parametrize(
    "ancla",
    ["11-primera", "validación-funcional", "qué", "menairostoml", "repetido-1"],
)
def test_e09_anclas_que_existen(tmp_path: Path, ancla: str) -> None:
    raiz = _proyecto(tmp_path, tareas=_enlaces(f"hito-1.md#{ancla}"), hito_md=ANCLAS_MD)
    assert _codigos(validate_spec(raiz)) == []


@pytest.mark.parametrize(
    ("ancla", "parecida"),
    [
        ("dentro-de-código", None),
        ("zzz", None),
        ("repetido-2", "repetido-1"),
        ("validacion-funcional", "validación-funcional"),
        ("validaci%C3%B3n-funcional", "validación-funcional"),
        ("Validación-funcional", "validación-funcional"),
    ],
)
def test_e09_anclas_que_no_existen(
    tmp_path: Path, ancla: str, parecida: str | None
) -> None:
    raiz = _proyecto(
        tmp_path, tareas=_enlaces("hito-1.md", f"hito-1.md#{ancla}"), hito_md=ANCLAS_MD
    )
    informe = validate_spec(raiz)
    assert _codigos(informe) == [("E09", TAREAS, "tareas[2].especificacion[1]")]
    mensaje = f"el ancla «#{ancla}» no existe en «hito-1.md»"
    if parecida:
        mensaje += f"; la más parecida es «#{parecida}»"
    assert informe.errors[0].message == mensaje


def test_e09_destino_que_no_es_utf8(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, tareas=_enlaces("otro.md#x"))
    (raiz / "docs" / "specs" / "otro.md").write_bytes(b"# \xff\n")
    informe = validate_spec(raiz)
    assert _codigos(informe) == [("E09", TAREAS, "tareas[2].especificacion[0]")]
    assert informe.errors[0].message == "«otro.md»: no se puede leer: no está en UTF-8"


# ── E10: validación funcional ───────────────────────────────────────────────

HITO = "docs/specs/hito-1.md"


def _e10(tmp_path: Path, seccion: str) -> list[tuple[str, str]]:
    hito_md = "# Hito 1\n\n## 1.1 Primera\n\n## 1.2 Segunda\n\n" + seccion
    informe = validate_spec(_proyecto(tmp_path, hito_md=hito_md))
    assert {f.code for f in informe.errors} <= {"E10"}
    return [(f.path, f.message) for f in informe.errors]


def test_e10_sin_seccion(tmp_path: Path) -> None:
    assert _e10(tmp_path, "## Otra cosa\n") == [
        ("", "falta la sección «Validación funcional» (un encabezado con ese texto)")
    ]


def test_e10_seccion_sin_comprobaciones(tmp_path: Path) -> None:
    errores = _e10(
        tmp_path,
        "## Validación funcional\n\n- Una lista normal\n\n"
        "```\n- ✅ en código — `x`\n```\n",
    )
    assert errores == [
        (
            "#validación-funcional",
            "la sección «Validación funcional» (línea 7) no tiene ninguna "
            "comprobación: "
            "un elemento de lista que empiece por ✅ o 👁",
        )
    ]


def test_e10_las_comprobaciones_de_otra_seccion_no_cuentan(tmp_path: Path) -> None:
    errores = _e10(tmp_path, "## Validación funcional\n\n## Después\n\n- 👁 Fuera\n")
    assert [m for _, m in errores][0].startswith("la sección «Validación funcional»")


@pytest.mark.parametrize(
    "linea",
    [
        "- ✅ Sin orden",
        "- ✅ Orden sin raya `uv run pytest`",
        "- ✅ Raya sin código — uv run pytest",
        "- ✅ Código vacío — ` `",
        "- ✅ Dos fragmentos — `a` y `b`",
        "- ✅ Orden en medio — `a` y más texto",
    ],
)
def test_e10_una_comprobacion_sin_su_orden(tmp_path: Path, linea: str) -> None:
    errores = _e10(tmp_path, f"## Validación funcional\n\n- 👁 Bien\n{linea}\n")
    assert errores == [
        (
            "#validación-funcional",
            "la comprobación ✅ de la línea 10 no termina con su orden: "
            "« — `orden`» (6.2)",
        )
    ]


@pytest.mark.parametrize(
    "lineas",
    [
        "- ✅ En una línea — `uv run pytest tests/x.py`",
        "- ✅ En varias líneas, con la orden\n  al final — `uv run pytest`",
        "* ✅ Con asterisco — ``orden con ` dentro``",
        "- 👁 Solo de Pedro, sin orden",
    ],
)
def test_e10_comprobaciones_validas(tmp_path: Path, lineas: str) -> None:
    assert _e10(tmp_path, f"## Validación funcional\n\n{lineas}\n") == []


@pytest.mark.parametrize(
    ("texto", "orden"),
    [
        ("✅ Algo — `uv run pytest tests/x.py`", "uv run pytest tests/x.py"),
        ("✅ Con espacios — `  orden  `  ", "orden"),
        ("✅ Con acento grave — ``orden con ` dentro``", "orden con ` dentro"),
        ("✅ Dos rayas — primero — `orden`", "orden"),
        ("✅ La primera no vale — `a` y `b` — `c`", "c"),
        ("✅ En varias líneas, ya unidas — `uv run pytest`", "uv run pytest"),
    ],
)
def test_check_command_devuelve_la_orden_exacta(texto: str, orden: str) -> None:
    assert spec_validation.check_command(texto) == orden


@pytest.mark.parametrize(
    "texto",
    [
        "✅ Sin orden",
        "✅ Sin raya `orden`",
        "✅ Raya sin código — orden",
        "✅ Código vacío — ` `",
        "✅ Dos fragmentos — `a` y `b`",
        "👁 Solo de Pedro",
    ],
)
def test_check_command_sin_orden_da_none(texto: str) -> None:
    assert spec_validation.check_command(texto) is None


def test_e10_seccion_repetida(tmp_path: Path) -> None:
    seccion = (
        "## Validación funcional\n\n- 👁 Uno\n\n## Validación funcional\n\n- 👁 Dos\n"
    )
    assert _e10(tmp_path, seccion) == [
        (
            "#validación-funcional-1",
            "la sección «Validación funcional» está repetida: líneas 7 y 11",
        )
    ]


def test_e10_hito_que_no_es_utf8(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    (raiz / HITO).write_bytes(b"\xff")
    assert _codigos(validate_spec(raiz)) == [
        ("E09", TAREAS, "tareas[0].especificacion[0]"),
        ("E09", TAREAS, "tareas[1].especificacion[0]"),
        ("E10", HITO, ""),
    ]


# ── E11: abiertas.md ────────────────────────────────────────────────────────

ABIERTAS_MD = "docs/abiertas.md"


def _e11(tmp_path: Path, abiertas: str) -> list[tuple[str, str]]:
    informe = validate_spec(_proyecto(tmp_path, abiertas=abiertas))
    assert {f.code for f in informe.errors} <= {"E11"}
    return [(f.path, f.message) for f in informe.errors]


def test_e11_sin_puntos_es_valido(tmp_path: Path) -> None:
    assert _e11(tmp_path, "# Abiertas\n\n## Supuestos\n\n- Uno.\n") == []


def test_e11_punto_sin_justificacion(tmp_path: Path) -> None:
    assert _e11(tmp_path, "## Grupo\n\n### ¿Uno?\n\nTexto.\n") == [
        (
            "#uno",
            "el punto «¿Uno?» (línea 3) no tiene una línea "
            "«**Justificación:**» con texto",
        )
    ]


@pytest.mark.parametrize(
    "cuerpo",
    ["**Justificación:**", "**Justificación:**   ", "```\n**Justificación:** x\n```"],
    ids=["vacia", "espacios", "en-codigo"],
)
def test_e11_justificacion_vacia_o_en_codigo(tmp_path: Path, cuerpo: str) -> None:
    assert [r for r, _ in _e11(tmp_path, f"### Uno\n\n{cuerpo}\n")] == ["#uno"]


def test_e11_la_justificacion_de_un_punto_no_vale_para_el_anterior(
    tmp_path: Path,
) -> None:
    abiertas = "### Uno\n\nTexto.\n\n### Dos\n\n**Justificación:** sí.\n"
    assert [r for r, _ in _e11(tmp_path, abiertas)] == ["#uno"]


def test_e11_un_subapartado_es_parte_del_punto(tmp_path: Path) -> None:
    abiertas = "### Uno\n\n#### Detalle\n\n**Justificación:** sí.\n\n## Otro\n"
    assert _e11(tmp_path, abiertas) == []


# ── E12: ADR de tipo stack ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    "adrs",
    [
        {},
        {"README.md": "Formato:\n\n- **Tipo:** stack\n"},
        {"0001-x.md": "- **Tipo:** proceso | arquitectura | seguridad | stack\n"},
        {"0001-x.md": "```\n- **Tipo:** stack\n```\n"},
        {"0001-x.md": "- **Tipo:** proceso\n", "x-0002.md": "- **Tipo:** stack\n"},
    ],
    ids=["sin-adrs", "solo-readme", "lista-de-tipos", "en-codigo", "nombre-sin-numero"],
)
def test_e12_sin_adr_de_tipo_stack(tmp_path: Path, adrs: dict[str, str]) -> None:
    informe = validate_spec(_proyecto(tmp_path, adrs=adrs))
    assert _codigos(informe) == [("E12", "docs/decisiones/", "")]


def test_e12_basta_con_uno(tmp_path: Path) -> None:
    adrs = {"0001-a.md": "- **Tipo:** proceso\n", "0002-b.md": ADR}
    assert _codigos(validate_spec(_proyecto(tmp_path, adrs=adrs))) == []


def test_e12_adr_que_no_es_utf8(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    (raiz / "docs" / "decisiones" / "0002-roto.md").write_bytes(b"\xff")
    assert _codigos(validate_spec(raiz)) == [
        ("E12", "docs/decisiones/0002-roto.md", "")
    ]


# ── Avisos ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("critica", [None, False])
def test_a01_motivo_critica_en_una_tarea_no_critica(
    tmp_path: Path, critica: bool | None
) -> None:
    def cambio(d: dict[str, Any]) -> None:
        d["tareas"][2]["motivo_critica"] = "Porque sí"
        if critica is not None:
            d["tareas"][2]["critica"] = critica

    informe = validate_spec(_proyecto(tmp_path, tareas=_con(cambio)))
    assert informe.ok
    assert _codigos(informe) == [("A01", TAREAS, "tareas[2].motivo_critica")]


def test_a01_no_salta_en_una_tarea_critica(tmp_path: Path) -> None:
    tareas = _con(lambda d: d["tareas"][0].update(critica=True, motivo_critica="Sí"))
    assert _codigos(validate_spec(_proyecto(tmp_path, tareas=tareas))) == []


PARALELO = TOML + "\n[autonomia]\nparalelismo = {}\n"


@pytest.mark.parametrize("paralelismo", [2, 10**30])
def test_a02_tarea_sin_area_con_paralelismo(tmp_path: Path, paralelismo: int) -> None:
    tareas = _con(lambda d: d["tareas"][0].pop("area"))
    raiz = _proyecto(tmp_path, tareas=tareas, toml=PARALELO.format(paralelismo))
    informe = validate_spec(raiz)
    assert _codigos(informe) == [("A02", TAREAS, "tareas[0]")]
    assert f"autonomia.paralelismo es {paralelismo}" in informe.warnings[0].message


def test_a02_no_salta_sin_paralelismo_ni_con_area_explicita(tmp_path: Path) -> None:
    sin_area = _con(lambda d: d["tareas"][0].pop("area"))
    assert _codigos(validate_spec(_proyecto(tmp_path / "a", tareas=sin_area))) == []
    con_general = _con(lambda d: d["tareas"][0].update(area="general"))
    raiz = _proyecto(tmp_path / "b", tareas=con_general, toml=PARALELO.format(3))
    assert _codigos(validate_spec(raiz)) == []


def test_a03_automatico_en_un_repo_privado(tmp_path: Path) -> None:
    toml = TOML.replace(
        'repo = "ejemplo/ejemplo"\n',
        'repo = "ejemplo/ejemplo"\nvisibilidad = "privado"\n',
    )
    raiz = _proyecto(tmp_path, toml=toml + '\n[modo]\ndefecto = "automatico"\n')
    assert _codigos(validate_spec(raiz)) == [("A03", "menairos.toml", "modo.defecto")]


def test_a03_codex_como_revisor_de_los_pr(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, toml=TOML + '\n[revisores]\npr = "codex"\n')
    informe = validate_spec(raiz)
    assert informe.ok
    assert _codigos(informe) == [("A03", "menairos.toml", "revisores.pr")]


@pytest.mark.parametrize(
    ("modo_tarea", "modo_proyecto", "salta"),
    [
        (None, "manual", False),
        (None, "didactico", True),
        (None, "automatico", True),
        ("didactico", "manual", True),
        ("automatico", "manual", True),
        ("manual", "didactico", False),
    ],
)
def test_a04_codex_fuera_del_modo_manual(
    tmp_path: Path, modo_tarea: str | None, modo_proyecto: str, salta: bool
) -> None:
    tareas = _con(lambda d: d["tareas"][1].update(quien="codex", modo=modo_tarea))
    toml = TOML + f'\n[modo]\ndefecto = "{modo_proyecto}"\n'
    informe = validate_spec(_proyecto(tmp_path, tareas=tareas, toml=toml))
    esperado = [("A04", TAREAS, "tareas[1].quien")] if salta else []
    assert _codigos(informe) == esperado


def test_los_avisos_de_tareas_no_se_dan_con_las_tareas_invalidas(
    tmp_path: Path,
) -> None:
    tareas = _con(
        lambda d: (
            d["tareas"][0].update(motivo_critica="x", titulo=""),
            d["tareas"][1].update(quien="codex", modo="didactico"),
        )
    )
    informe = validate_spec(_proyecto(tmp_path, tareas=tareas))
    assert [f.code for f in informe.errors] == ["E02"]
    assert informe.warnings == ()


def test_con_e01_sigue_a01_pero_no_a02_ni_a04(tmp_path: Path) -> None:
    tareas = _con(
        lambda d: (
            d["tareas"][0].update(motivo_critica="x"),
            d["tareas"][1].update(quien="codex", modo="didactico"),
            d["tareas"][2].pop("area"),
        )
    )
    raiz = _proyecto(tmp_path, tareas=tareas, toml=PARALELO.format(2) + "x = 1\n")
    informe = validate_spec(raiz)
    assert [f.code for f in informe.warnings] == ["A01"]


# ── Ficheros que faltan y elección del hito ─────────────────────────────────


@pytest.mark.parametrize(
    "falta",
    [
        "menairos.toml",
        "docs/specs/hito-1.md",
        "docs/abiertas.md",
        "docs/decisiones/",
    ],
)
def test_falta_un_fichero_es_un_error_de_uso(tmp_path: Path, falta: str) -> None:
    raiz = _proyecto(tmp_path)
    ruta = raiz / falta
    if ruta.is_dir():
        for hijo in ruta.iterdir():
            hijo.unlink()
        ruta.rmdir()
    else:
        ruta.unlink()
    with pytest.raises(UsageError, match=f"«{falta}»"):
        validate_spec(raiz)


def test_un_hito_que_no_existe_es_un_error_de_uso(tmp_path: Path) -> None:
    with pytest.raises(UsageError, match="«docs/specs/hito-7.tareas.yaml»"):
        validate_spec(_proyecto(tmp_path), milestone=7)


def test_sin_ningun_hito_es_un_error_de_uso(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    (raiz / "docs" / "specs" / "hito-1.tareas.yaml").unlink()
    with pytest.raises(UsageError, match="no hay ningún docs/specs/hito-N.tareas.yaml"):
        validate_spec(raiz)


def test_una_raiz_que_no_existe_es_un_error_de_uso(tmp_path: Path) -> None:
    with pytest.raises(UsageError, match="no existe o no es una carpeta"):
        validate_spec(tmp_path / "no-existe")


def _del_hito(n: int) -> dict[str, Any]:
    """Las tareas base, del hito n y con los enlaces a hito-n.md."""

    def cambio(d: dict[str, Any]) -> None:
        d["hito"] = n
        for tarea in d["tareas"]:
            tarea["especificacion"] = [
                e.replace("hito-1.md", f"hito-{n}.md") for e in tarea["especificacion"]
            ]

    return _con(cambio)


def test_sin_hito_se_elige_el_mayor_como_numero(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, hito=2, tareas=_del_hito(2))
    _proyecto(raiz, hito=10, tareas=_del_hito(10))
    (raiz / "docs" / "specs" / "hito-011.tareas.yaml").write_text("x", encoding="utf-8")
    informe = validate_spec(raiz)
    assert informe.milestone == 10
    assert informe.ok


def test_hito_enorme(tmp_path: Path) -> None:
    n = 10**30
    raiz = _proyecto(tmp_path, hito=n, tareas=_del_hito(n))
    informe = validate_spec(raiz)
    assert informe.milestone == n
    assert informe.ok
    assert validate_spec(raiz, milestone=n).ok


def test_los_errores_se_ordenan_por_codigo_y_fichero(tmp_path: Path) -> None:
    tareas = _con(
        lambda d: (
            d["tareas"][2].update(depende_de=["T-99"]),
            d["tareas"][1].update(especificacion=["no.md"]),
            d["tareas"][0].update(depende_de=["T-98"]),
        )
    )
    informe = validate_spec(_proyecto(tmp_path, tareas=tareas, adrs={}))
    assert _codigos(informe) == [
        ("E05", TAREAS, "tareas[0].depende_de[0]"),
        ("E05", TAREAS, "tareas[2].depende_de[0]"),
        ("E08", TAREAS, "tareas[1].especificacion[0]"),
        ("E12", "docs/decisiones/", ""),
    ]


# ── La orden en la CLI ──────────────────────────────────────────────────────


def _cli(capsys: pytest.CaptureFixture[str], *argumentos: str) -> tuple[int, str, str]:
    codigo = main(["spec", "validar", *argumentos])
    salida = capsys.readouterr()
    return codigo, salida.out, salida.err


def test_cli_sin_errores_sale_con_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo, out, err = _cli(capsys, "--raiz", str(_proyecto(tmp_path)))
    assert (codigo, err) == (0, "")
    assert out == (
        "Hito 1 · docs/specs/hito-1.tareas.yaml\n\n"
        "Resultado: ningún error y ningún aviso.\n"
    )


def test_cli_con_errores_sale_con_1_y_los_lista(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tareas = _con(lambda d: d["tareas"][1].update(depende_de=["T-99"]))
    raiz = _proyecto(
        tmp_path, tareas=tareas, toml=TOML + '\n[revisores]\npr = "codex"\n'
    )
    codigo, out, err = _cli(capsys, "--raiz", str(raiz))
    assert (codigo, err) == (1, "")
    assert out.splitlines() == [
        "Hito 1 · docs/specs/hito-1.tareas.yaml",
        "",
        "Errores (1):",
        "  E05  docs/specs/hito-1.tareas.yaml  tareas[1].depende_de[0]",
        "       la dependencia «T-99» no es ninguna tarea del hito",
        "",
        "Avisos (1):",
        "  A03  menairos.toml  revisores.pr",
        "       Codex como revisor bloqueante de los PR está sin verificar: hasta "
        "que el hito 0 confirme que puede ser un check bloqueante, el revisor es "
        "Claude",
        "",
        "Resultado: 1 error y 1 aviso.",
    ]


def test_cli_solo_con_avisos_sale_con_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path, toml=TOML + '\n[revisores]\npr = "codex"\n')
    codigo, out, _ = _cli(capsys, "--raiz", str(raiz))
    assert codigo == 0
    assert out.endswith("Resultado: ningún error y 1 aviso.\n")


def test_cli_dice_que_se_omitieron_e03_a_e09(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path, toml="[menairos]\n", adrs={})
    codigo, out, _ = _cli(capsys, "--raiz", str(raiz))
    assert codigo == 1
    assert (
        "No se comprobaron E03–E09: necesitan que menairos.toml y el YAML de "
        "tareas cumplan su esquema." in out
    )
    assert out.endswith("Resultado: 4 errores y ningún aviso.\n")
    assert "No se comprobó E13: necesita que menairos.toml cumpla su esquema." in out


def test_cli_dice_que_e13_si_se_comprobo_si_solo_falla_e02(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path, tareas={"hito": 1})
    codigo, out, _ = _cli(capsys, "--raiz", str(raiz))
    assert codigo == 1
    assert "No se comprobaron E03–E09" in out
    assert "E13" not in out


def test_cli_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tareas = _con(lambda d: d["tareas"][0].update(motivo_critica="Porque sí"))
    raiz = _proyecto(tmp_path, tareas=tareas, abiertas="### ¿Qué?\n")
    codigo, out, err = _cli(capsys, "--raiz", str(raiz), "--json")
    assert (codigo, err) == (1, "")
    assert json.loads(out) == {
        "ok": False,
        "errores": [
            {
                "codigo": "E11",
                "mensaje": "el punto «¿Qué?» (línea 1) no tiene una línea "
                "«**Justificación:**» con texto",
                "fichero": "docs/abiertas.md",
                "ruta": "#qué",
            }
        ],
        "avisos": [
            {
                "codigo": "A01",
                "mensaje": "«T-01» tiene motivo_critica pero no es crítica: "
                "falta «critica: true» o sobra el motivo",
                "fichero": "docs/specs/hito-1.tareas.yaml",
                "ruta": "tareas[0].motivo_critica",
            }
        ],
    }
    assert "«¿Qué?»" in out  # sin escapar los caracteres que no son ASCII


def test_cli_json_sin_errores(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo, out, _ = _cli(capsys, "--json", "--raiz", str(_proyecto(tmp_path)))
    assert codigo == 0
    assert json.loads(out) == {"ok": True, "errores": [], "avisos": []}


def test_cli_hito_explicito(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    raiz = _proyecto(tmp_path)
    _proyecto(raiz, hito=2, tareas=_del_hito(2))
    codigo, out, _ = _cli(capsys, "--raiz", str(raiz), "--hito", "1")
    assert codigo == 0
    assert out.startswith("Hito 1 · ")


@pytest.mark.parametrize("formato", [[], ["--json"]], ids=["legible", "json"])
@pytest.mark.parametrize(
    ("argumentos", "mensaje"),
    [
        (["--raiz", "no-existe"], "la raíz «no-existe» no existe o no es una carpeta"),
        (["--hito", "7"], "«docs/specs/hito-7.tareas.yaml», «docs/specs/hito-7.md»"),
    ],
    ids=["raiz", "hito"],
)
def test_cli_error_de_uso_sale_con_2_y_no_escribe_en_la_salida(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    argumentos: list[str],
    mensaje: str,
    formato: list[str],
) -> None:
    monkeypatch.chdir(_proyecto(tmp_path))
    codigo, out, err = _cli(capsys, *argumentos, *formato)
    assert (codigo, out) == (2, "")
    assert err.startswith("menairos spec validar: error: ")
    assert mensaje in err


def test_cli_falta_un_fichero_sale_con_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path)
    (raiz / "docs" / "abiertas.md").unlink()
    codigo, out, err = _cli(capsys, "--raiz", str(raiz))
    assert (codigo, out) == (2, "")
    assert "«docs/abiertas.md»" in err


def _ordenes_de_primer_nivel() -> list[str]:
    """Las órdenes que registra el parser, en su orden."""
    [ordenes] = [
        a for a in build_parser()._actions if isinstance(a, argparse._SubParsersAction)
    ]
    return list(ordenes.choices)


@pytest.mark.parametrize(
    ("argv", "mensaje"),
    [
        (["spec", "validar", "--hito", "x"], "--hito: «x» no es un número de hito"),
        (["spec", "validar", "--hito", "-1"], "--hito: «-1» no es un número de hito"),
        (["spec", "validar", "--hito", "01"], "--hito: «01» no es un número de hito"),
        (["spec", "validar", "--hito"], "a --hito le falta su valor"),
        (["spec", "validar", "--otra"], "argumentos no reconocidos: --otra"),
        (["spec", "validar", "--js"], "argumentos no reconocidos: --js"),
        (["spec"], "falta un argumento obligatorio: ORDEN"),
        (
            ["spec", "nada"],
            "orden no válida: 'nada' (se admite: 'validar', 'publicar', 'nuevo', "
            "'secretos', 'estado', 'fase', 'tiempo', 'revision', 'bucle', 'aprobar', "
            "'siguiente')",
        ),
        (
            ["nada"],
            # Otras tareas añaden órdenes (#193): la lista sale de argparse.
            "orden no válida: 'nada' (se admite: "
            + ", ".join(repr(o) for o in _ordenes_de_primer_nivel())
            + ")",
        ),
    ],
)
def test_cli_argumentos_mal_en_espanol(
    capsys: pytest.CaptureFixture[str], argv: list[str], mensaje: str
) -> None:
    with pytest.raises(SystemExit) as salida:
        main(argv)
    assert salida.value.code == 2
    err = capsys.readouterr().err
    assert err.startswith("uso: menairos")
    assert mensaje in err


def test_cli_ayuda_en_espanol(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as salida:
        main(["spec", "validar", "-h"])
    assert salida.value.code == 0
    out = capsys.readouterr().out
    assert out.startswith("uso: menairos spec validar [-h] [--hito N] [--json]")
    assert "\nopciones:\n" in out
    assert "muestra esta ayuda y termina" in out


def test_un_mensaje_de_argparse_desconocido_se_deja_igual() -> None:
    assert _translate("otro mensaje") == "otro mensaje"


# ── Hallazgos de la revisión propia ─────────────────────────────────────────


def test_una_raiz_con_puntos_dobles_valida_igual(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raiz = _proyecto(tmp_path)
    monkeypatch.chdir(raiz)
    assert _codigos(validate_spec(Path("docs/.."))) == []
    assert _codigos(validate_spec(raiz / "docs" / "..")) == []


@pytest.mark.parametrize(
    "lineas",
    [
        "- ✅ La orden — `a` falla — `uv run x`",
        "- ✅ Con raya en la orden — `echo a — b`",
        "1. ✅ Numerada — `uv run x`\n2. 👁 Otra",
        "- ✅ Con subelemento — `uv run x`\n    - un detalle\n- 👁 Otra",
    ],
    ids=["dos-rayas", "raya-en-el-codigo", "numerada", "subelemento"],
)
def test_e10_comprobaciones_validas_tras_la_revision(
    tmp_path: Path, lineas: str
) -> None:
    assert _e10(tmp_path, f"## Validación funcional\n\n{lineas}\n") == []


def test_e10_un_subelemento_sin_orden_cuenta_aparte(tmp_path: Path) -> None:
    seccion = "## Validación funcional\n\n- 👁 Uno\n    1. ✅ Sin orden\n"
    assert [m for _, m in _e10(tmp_path, seccion)] == [
        "la comprobación ✅ de la línea 10 no termina con su orden: « — `orden`» (6.2)"
    ]


@pytest.mark.skipif(
    hasattr(__import__("os"), "geteuid") and __import__("os").geteuid() == 0,
    reason="root puede leer una carpeta sin permisos",
)
def test_carpetas_que_no_se_pueden_leer_no_rompen(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, tareas=_enlaces("privada/x.md"))
    privada = raiz / "docs" / "specs" / "privada"
    privada.mkdir()
    (privada / "x.md").write_text("# X\n", encoding="utf-8")
    decisiones = raiz / "docs" / "decisiones"
    privada.chmod(0o300)  # se puede atravesar pero no listar
    decisiones.chmod(0o300)
    try:
        informe = validate_spec(raiz)
    finally:
        privada.chmod(0o700)
        decisiones.chmod(0o700)
    assert _codigos(informe) == [
        ("E08", TAREAS, "tareas[2].especificacion[0]"),
        ("E12", "docs/decisiones/", ""),
    ]
    assert "no se puede leer la carpeta" in informe.errors[0].message


def test_cli_un_valor_en_una_opcion_sin_valor(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        main(["spec", "validar", "--json=x"])
    assert "--json no admite un valor: 'x'" in capsys.readouterr().err


# ── E13: plantillas de stack ────────────────────────────────────────────────


def _con_plantillas(tmp_path: Path, *plantillas: str) -> Report:
    lista = ", ".join(json.dumps(p) for p in plantillas)
    toml = TOML.replace('plantillas = ["base"]', f"plantillas = [{lista}]")
    return validate_spec(_proyecto(tmp_path, toml=toml))


def test_e13_las_plantillas_que_existen_no_dan_error(tmp_path: Path) -> None:
    assert _con_plantillas(tmp_path, "base", "python-uv").errors == ()


def test_e13_plantilla_que_no_existe(tmp_path: Path) -> None:
    informe = _con_plantillas(tmp_path, "rust", "base", ".", "../docs", "Base")
    assert _codigos(informe) == [
        ("E13", "menairos.toml", "stack.plantillas[0]"),
        ("E13", "menairos.toml", "stack.plantillas[2]"),
        ("E13", "menairos.toml", "stack.plantillas[3]"),
        ("E13", "menairos.toml", "stack.plantillas[4]"),
    ]
    assert informe.errors[0].message == (
        "la plantilla «rust» no existe en esta versión de Menairos; las que hay: "
        "base, python-uv, typescript-node"
    )


def test_e13_la_ultima_de_la_lista(tmp_path: Path) -> None:
    informe = _con_plantillas(tmp_path, "base", "python-uv", "go")
    assert _codigos(informe) == [("E13", "menairos.toml", "stack.plantillas[2]")]


def test_e13_no_se_comprueba_si_e01_falla(tmp_path: Path) -> None:
    toml = TOML.replace('plantillas = ["base"]', 'plantillas = ["rust"]')
    informe = validate_spec(_proyecto(tmp_path, toml=toml))
    assert [f.code for f in informe.errors] == ["E01"]
    assert "E13" in informe.skipped


def test_e13_se_comprueba_si_solo_falla_e02(tmp_path: Path) -> None:
    toml = TOML.replace('plantillas = ["base"]', 'plantillas = ["base", "rust"]')
    informe = validate_spec(_proyecto(tmp_path, toml=toml, tareas={"hito": 1}))
    assert "E13" in [f.code for f in informe.errors]
    assert informe.skipped == DATA_CHECKS


# ── A06: el esfuerzo máximo es high (T-16) ──────────────────────────────────


@pytest.mark.parametrize("esfuerzo", ["xhigh", "max"])
def test_a06_un_esfuerzo_por_encima_de_high_avisa(
    tmp_path: Path, esfuerzo: str
) -> None:
    toml = TOML + (
        "\n[modelos]\n"
        f'crear_spec = {{ modelo = "opus", esfuerzo = "{esfuerzo}" }}\n'
        f'plan = {{ critica = {{ modelo = "opus", esfuerzo = "{esfuerzo}" }} }}\n'
        f'revisor_pr = {{ modelo = "opus", esfuerzo = "{esfuerzo}" }}\n'
    )
    informe = validate_spec(_proyecto(tmp_path, toml=toml))
    assert informe.ok
    assert _codigos(informe) == [
        ("A06", "menairos.toml", "modelos.crear_spec"),
        ("A06", "menairos.toml", "modelos.plan.critica"),
        ("A06", "menairos.toml", "modelos.revisor_pr"),
    ]
    assert informe.warnings[0].message == (
        f"el esfuerzo {esfuerzo} de modelos.crear_spec se rebaja a high: "
        "ninguna sesión pasa de high"
    )


@pytest.mark.parametrize("esfuerzo", ["low", "medium", "high"])
def test_a06_hasta_high_no_avisa(tmp_path: Path, esfuerzo: str) -> None:
    toml = TOML + (
        "\n[modelos]\nplan = "
        f'{{ normal = {{ modelo = "sonnet", esfuerzo = "{esfuerzo}" }} }}\n'
        'revisor_plan = "opus"\n'
    )
    assert _codigos(validate_spec(_proyecto(tmp_path, toml=toml))) == []


def test_a06_no_cambia_el_esquema_ni_el_valor_leido(tmp_path: Path) -> None:
    toml = TOML + '\n[modelos]\ncrear_spec = { modelo = "opus", esfuerzo = "max" }\n'
    informe = validate_spec(_proyecto(tmp_path, toml=toml))
    assert informe.errors == ()  # el esquema sigue admitiéndolo


def test_a06_con_un_menairos_toml_invalido_no_se_comprueba(tmp_path: Path) -> None:
    toml = TOML + '\n[modelos]\ncrear_spec = { modelo = "gpt", esfuerzo = "max" }\n'
    informe = validate_spec(_proyecto(tmp_path, toml=toml))
    assert [f.code for f in informe.errors] == ["E01"]
    assert all(f.code != "A06" for f in informe.warnings)


# ── A07: una clave de menairos.toml sin efecto (T-15) ───────────────────────

SIN_EFECTO = """
[guardarrailes]
modo_observacion = false
ventana_horaria = "22:00-07:00"

[escalado]
fallos_seguidos = 3
rondas_pr = 1
rondas_plan = 3
"""

COMO_EL_CODIGO = """
[guardarrailes]
modo_observacion = true
ventana_horaria = ""

[escalado]
fallos_seguidos = 2
rondas_pr = 2
rondas_plan = 2
"""


def test_a07_avisa_de_cada_clave_sin_efecto_y_no_bloquea(tmp_path: Path) -> None:
    informe = validate_spec(_proyecto(tmp_path, toml=TOML + SIN_EFECTO))
    assert informe.ok
    assert sorted(_codigos(informe)) == [
        ("A07", "menairos.toml", "escalado.fallos_seguidos"),
        ("A07", "menairos.toml", "escalado.rondas_plan"),
        ("A07", "menairos.toml", "escalado.rondas_pr"),
        ("A07", "menairos.toml", "guardarrailes.modo_observacion"),
        ("A07", "menairos.toml", "guardarrailes.ventana_horaria"),
    ]
    mensajes = {f.path: f.message for f in informe.warnings}
    assert mensajes["escalado.fallos_seguidos"] == (
        "escalado.fallos_seguidos = 3 no tiene efecto: se escala con 2 fallos seguidos"
    )


def test_a07_una_clave_escrita_con_el_valor_del_codigo_no_avisa(
    tmp_path: Path,
) -> None:
    informe = validate_spec(_proyecto(tmp_path, toml=TOML + COMO_EL_CODIGO))
    assert _codigos(informe) == []


def test_las_rondas_de_plan_son_las_que_admite_salida_json() -> None:
    plan = load_schema("salida")["properties"]["revision_plan"]
    assert plan["properties"]["ronda"]["maximum"] == PLAN_ROUNDS


def test_las_politicas_usan_las_constantes_que_nombra_el_aviso() -> None:
    assert (attempts.ATTEMPTS, pr_rounds.ROUNDS) == (ATTEMPTS, ROUNDS)


# ── E16: un «#» sin comillas que corta un texto de las tareas ───────────────

TAREAS_E16 = """\
hito: 1
titulo: "Hito 1 — Ejemplo"
tareas:
  - id: T-01
    titulo: {titulo}
    rama: feat/h1-tarea-1
    area: nucleo
    especificacion:
      - {especificacion}
    criterios_aceptacion:
      - {criterio}
"""


def _e16(
    raiz: Path,
    titulo: str = "Tarea 1",
    especificacion: str = "hito-1.md#11-primera",
    criterio: str = "Funciona",
) -> list[tuple[str, str, str]]:
    texto = TAREAS_E16.format(
        titulo=titulo, especificacion=especificacion, criterio=criterio
    )
    informe = validate_spec(_proyecto(raiz, tareas_texto=texto))
    return [c for c in _codigos(informe) if c[0] == "E16"]


@pytest.mark.parametrize(
    ("donde", "ruta"),
    [
        ("titulo", "tareas[0].titulo"),
        ("criterio", "tareas[0].criterios_aceptacion[0]"),
        ("especificacion", "tareas[0].especificacion[0]"),
    ],
)
@pytest.mark.parametrize("valor", ["Corrige #72", "Algo # nota", "Algo #"])
def test_e16_un_escalar_plano_con_espacio_y_almohadilla(
    tmp_path: Path, donde: str, ruta: str, valor: str
) -> None:
    assert _e16(tmp_path, **{donde: valor}) == [("E16", TAREAS, ruta)]


def test_e16_el_mensaje_da_la_linea_la_tarea_y_lo_que_se_pierde(tmp_path: Path) -> None:
    texto = TAREAS_E16.format(
        titulo="Corrige el #72", especificacion="hito-1.md", criterio="Funciona"
    )
    informe = validate_spec(_proyecto(tmp_path, tareas_texto=texto))
    (error,) = [e for e in informe.errors if e.code == "E16"]
    assert error.message == (
        "línea 5, tarea T-01: YAML toma «#72» por un comentario y lo quita del texto: "
        "pon el valor entre comillas"
    )
    assert (error.file, error.path) == (TAREAS, "tareas[0].titulo")


@pytest.mark.parametrize(
    "valor",
    ['"Corrige #72"', "'Corrige #72'", "Corrige#72", "a#b", "|\n        x #72"],
    ids=["comillas dobles", "comillas simples", "pegado", "dentro", "bloque"],
)
def test_e16_lo_que_yaml_lee_entero_no_es_error(tmp_path: Path, valor: str) -> None:
    assert _e16(tmp_path, titulo=valor) == []


def test_e16_un_comentario_de_linea_completa_o_tras_una_clave_no_es_error(
    tmp_path: Path,
) -> None:
    texto = "# Tareas del hito 1 #1\n" + TAREAS_E16.format(
        titulo="Tarea 1", especificacion="hito-1.md", criterio="Funciona"
    ).replace("tareas:\n", "tareas: # lista\n  # una #\n")
    informe = validate_spec(_proyecto(tmp_path, tareas_texto=texto))
    assert [e for e in informe.errors if e.code == "E16"] == []


def test_e16_sale_tambien_con_el_esquema_roto(tmp_path: Path) -> None:
    texto = TAREAS_E16.format(
        titulo="Corrige #72", especificacion="hito-1.md", criterio="Funciona"
    ).replace("rama: feat/h1-tarea-1", "rama: mala")
    informe = validate_spec(_proyecto(tmp_path, tareas_texto=texto))
    assert {e.code for e in informe.errors} == {"E02", "E16"}


def test_e16_con_el_yaml_ilegible_solo_da_e02(tmp_path: Path) -> None:
    informe = validate_spec(_proyecto(tmp_path, tareas_texto="tareas: [x #1\n"))
    assert {e.code for e in informe.errors} == {"E02"}


def test_e16_sin_id_el_mensaje_no_nombra_la_tarea(tmp_path: Path) -> None:
    texto = TAREAS_E16.format(
        titulo="Corrige #72", especificacion="hito-1.md", criterio="Funciona"
    ).replace("  - id: T-01\n    titulo", "  - titulo")
    informe = validate_spec(_proyecto(tmp_path, tareas_texto=texto))
    (error,) = [e for e in informe.errors if e.code == "E16"]
    assert error.message.startswith("línea 4: YAML toma")


def test_e16_con_bom_y_saltos_crlf_da_la_misma_linea(tmp_path: Path) -> None:
    texto = TAREAS_E16.format(
        titulo="Corrige #72", especificacion="hito-1.md", criterio="Funciona"
    ).replace("\n", "\r\n")
    raiz = _proyecto(tmp_path)
    (raiz / TAREAS).write_bytes(("﻿" + texto).encode())
    (error,) = [e for e in validate_spec(raiz).errors if e.code == "E16"]
    assert error.message.startswith("línea 5, tarea T-01: ")


def test_e16_un_alias_recursivo_no_cuelga(tmp_path: Path) -> None:
    informe = validate_spec(
        _proyecto(tmp_path, tareas_texto="tareas: &a [*a]\nhito: 1\ntitulo: x\n")
    )
    assert [e for e in informe.errors if e.code == "E16"] == []


def test_la_plantilla_de_tareas_no_da_e16() -> None:
    plantilla = RAIZ / "src/menairos/plantillas/docs/hito-N.tareas.yaml"
    assert yaml_inline.find(plantilla, "tareas") == []


def test_e16_y_d05_detectan_lo_mismo_con_la_misma_implementacion(
    tmp_path: Path,
) -> None:
    """Un texto con «#» da la misma línea y el mismo trozo perdido en ambos."""
    texto = "tareas:\n  - id: T-01\n    titulo: Corrige #72\n"
    decisiones = texto.replace("tareas:", "decisiones:")
    (tmp_path / "t.yaml").write_text(texto, encoding="utf-8")
    (tmp_path / "d.yaml").write_text(decisiones, encoding="utf-8")
    (tarea,) = yaml_inline.find(tmp_path / "t.yaml", "tareas")
    (decision,) = yaml_inline.find(tmp_path / "d.yaml", "decisiones")
    assert (tarea.line, tarea.tail, tarea.ident) == (3, "#72", "T-01")
    assert (decision.line, decision.tail, decision.ident) == (3, "#72", "T-01")
    # Con otra clave de lista el valor se encuentra igual, pero sin nombre de elemento.
    (sin_id,) = yaml_inline.find(tmp_path / "t.yaml", "decisiones")
    assert (sin_id.line, sin_id.ident) == (3, "")


@pytest.mark.parametrize("estado", ["inactivo", "piloto", "activo"])
def test_los_modulos_sin_efecto_avisan_sin_cambiar_el_esquema(
    tmp_path: Path, estado: str
) -> None:
    texto = TOML + f'\n[modulos]\norquestador = "{estado}"\nauto_merge = "{estado}"\n'
    informe = validate_spec(_proyecto(tmp_path, toml=texto))
    assert informe.ok
    assert {f.path for f in informe.warnings if f.code == "A07"} == {
        "modulos.orquestador",
        "modulos.auto_merge",
    }


@pytest.mark.parametrize("cerrada", [False, True])
def test_la_excepcion_del_repo_no_relaja_el_validador(
    tmp_path: Path, cerrada: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    from menairos import spec_state

    raiz = _proyecto(tmp_path)
    state = spec_state.before_state() if cerrada else spec_state.new_state()
    if cerrada:
        state = spec_state.reopen(state, 8, "corregir")
    spec_state.write(raiz, state)
    ruta = raiz / "docs/specs/hito-1.tareas.yaml"
    ruta.write_text("hito: 1\ntareas: roto\n", encoding="utf-8")
    errores = validate_spec(raiz).errors
    assert errores
    assert sin_primer_cierre(raiz, 1) == (not cerrada)
    assert validate_spec(raiz).errors == errores
    monkeypatch.setitem(globals(), "RAIZ", raiz)
    if cerrada:
        with pytest.raises(AssertionError):
            test_el_propio_repo_valida()
    else:
        test_el_propio_repo_valida()
