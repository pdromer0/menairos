"""Tests del informe del hito (T-24): versión, secciones, ✅ y marcas de Pedro.

Cada test construye un proyecto mínimo en una carpeta temporal (hito 1, dos
tareas) y le cambia lo que prueba. GitHub es el doble y las órdenes de las ✅
las ejecuta una máquina falsa que anota qué se le pidió. Los datos son
sintéticos.
"""

import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from doble_github import FakeGitHub

from menairos.cli import main
from menairos.environment import core
from menairos.environment.core import Result
from menairos.github import ForbiddenRequest, GitHub
from menairos.milestone_report import (
    COMMAND_TIMEOUT,
    MilestoneReport,
    build_report,
    render_report,
    write_report,
)
from menairos.spec_validation import UsageError

REPO = "ejemplo/ejemplo"
INFORME = "docs/specs/hito-1/informe.md"

TOML = """\
[menairos]
version = "3.0.0"

[proyecto]
nombre = "ejemplo"
repo = "ejemplo/ejemplo"

[stack]
plantillas = ["base"]
"""

ANEXO = """\
## 7. Anexo

### T-01 — Primera

**Qué se hizo**

- Algo que no va al informe.

**Diferencias con la documentación**

- La API dio otra cosa.

**Pendiente**

- Una cosa pendiente de T-01.

### T-02 — `Segunda`

**Pendiente**

```
**Pendiente**
- esto es código
```

**Desviaciones** (que no estaban en el plan)

- Se cambió un orden.
"""

HITO_MD = f"""\
# Hito 1 — Ejemplo

## Validación funcional

- ✅ La primera funciona — `uv run pytest tests/uno.py`
- 👁 La segunda se ve bien.
- ✅ La tercera también — `menairos entorno --comprobar`

{ANEXO}"""


class _Maquina:
    """Una máquina que anota cada orden y da el código que se le programa.

    En ``sin_terminar``, las órdenes que no llegaron a terminar (el programa no
    está o saltó el tope): su ``Result`` lleva ``ran=False``, como el sistema real.
    """

    def __init__(
        self,
        codigos: Mapping[str, int] | None = None,
        sin_terminar: Sequence[str] = (),
    ) -> None:
        self.codigos = dict(codigos or {})
        self.sin_terminar = set(sin_terminar)
        self.llamadas: list[tuple[tuple[str, ...], Path | None, float]] = []
        self.error: OSError | None = None

    def run(
        self,
        argv: Sequence[str],
        cwd: Path | None = None,
        timeout: float = 120,
        env: Mapping[str, str] | None = None,
    ) -> Result:
        del env
        self.llamadas.append((tuple(argv), cwd, timeout))
        if self.error is not None:
            raise self.error
        orden = " ".join(argv)
        return Result(
            self.codigos.get(orden, 0),
            "SALIDA-DE-LA-ORDEN",
            "",
            ran=orden not in self.sin_terminar,
        )


def _decision(
    tarea: str,
    numero: int,
    *,
    reversibilidad: str = "reversible",
    impacto: str = "bajo",
    por: str = "pedro",
    **cambios: Any,
) -> dict[str, Any]:
    decision: dict[str, Any] = {
        "id": f"{tarea}-D{numero}",
        "decision": f"Decisión {numero}",
        "motivo": "Un motivo",
        "alternativas": ["Otra"],
        "reversibilidad": reversibilidad,
        "impacto": impacto,
        "decidido_por": por,
    }
    if por == "agente":
        decision["por_que_no_escalo"] = "Era reversible y de impacto bajo"
    return decision | cambios


def _t01() -> dict[str, Any]:
    """Cuatro decisiones (2 de Pedro, 2 del agente); marcadas, la 1, la 3 y la 4."""
    return {
        "tarea": "T-01",
        "decisiones": [
            _decision("T-01", 1, reversibilidad="dificil"),
            _decision("T-01", 2),
            _decision("T-01", 3, impacto="alto", por="agente"),
            _decision("T-01", 4, reversibilidad="dificil", por="agente"),
        ],
    }


def _t02() -> dict[str, Any]:
    return {
        "tarea": "T-02",
        "decisiones": [_decision("T-02", 1, impacto="alto")],
    }


def _proyecto(
    raiz: Path,
    *,
    decisiones: Mapping[str, Any] | None = None,
    hito_md: str = HITO_MD,
    toml: str = TOML,
) -> Path:
    specs = raiz / "docs" / "specs"
    carpeta = specs / "hito-1" / "decisiones"
    carpeta.mkdir(parents=True, exist_ok=True)
    (raiz / "menairos.toml").write_text(toml, encoding="utf-8")
    tareas = {
        "hito": 1,
        "titulo": "Ejemplo",
        "tareas": [
            {
                "id": f"T-0{n}",
                "titulo": f"Tarea {n}",
                "rama": f"feat/h1-tarea-{n}",
                "especificacion": ["hito-1.md"],
                "criterios_aceptacion": ["Funciona"],
            }
            for n in (1, 2)
        ],
    }
    (specs / "hito-1.tareas.yaml").write_text(
        yaml.safe_dump(tareas, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    (specs / "hito-1.md").write_text(hito_md, encoding="utf-8")
    ficheros = {"T-01.yaml": _t01(), "T-02.yaml": _t02()}
    for nombre, contenido in (ficheros if decisiones is None else decisiones).items():
        texto = (
            contenido
            if isinstance(contenido, str)
            else yaml.safe_dump(contenido, allow_unicode=True, sort_keys=False)
        )
        (carpeta / nombre).write_text(texto, encoding="utf-8")
    return raiz


def _informe(
    raiz: Path,
    maquina: _Maquina | None = None,
    doble: FakeGitHub | None = None,
) -> MilestoneReport:
    doble = doble if doble is not None else FakeGitHub()
    cliente = GitHub(doble, sleep=doble.sleeps.append, read_only=True)
    return build_report(
        raiz, 1, client=cliente, runner=maquina if maquina is not None else _Maquina()
    )


def _texto(raiz: Path, maquina: _Maquina | None = None) -> str:
    informe = _informe(raiz, maquina)
    assert informe.ok, informe.errors
    return render_report(informe)


def _secciones(texto: str) -> list[str]:
    return [linea for linea in texto.splitlines() if linea.startswith("## ")]


# ── Las seis secciones y las decisiones ─────────────────────────────────────


def test_el_informe_tiene_sus_secciones_en_orden(tmp_path: Path) -> None:
    texto = _texto(_proyecto(tmp_path))
    assert texto.startswith("# Informe del hito 1\n")
    assert _secciones(texto) == [
        "## Decisiones marcadas",
        "## Validación funcional",
        "## Métricas",
        "## Métricas de la especificación",
        "## Consumo y guardarraíles",
        "## Desviaciones y pendientes",
        "## Disparadores del método",
        "## Ajustes propuestos",
        "## Lecciones del método",
    ]
    assert texto.endswith("\n") and not texto.endswith("\n\n")
    assert "\r" not in texto


def test_la_version_sale_pendiente_antes_de_la_primera_seccion(tmp_path: Path) -> None:
    texto = _texto(_proyecto(tmp_path))
    cabecera = texto.split("\n## ")[0]
    assert cabecera.count("\nVersión: pendiente") == 1
    assert texto.count("\nVersión:") == 1


def test_las_lecciones_salen_vacias_al_final(tmp_path: Path) -> None:
    texto = _texto(_proyecto(tmp_path))
    assert texto.split("## Lecciones del método\n")[1].endswith("\n\nNinguna.\n")


def test_solo_salen_las_decisiones_marcadas_con_veredicto_pendiente(
    tmp_path: Path,
) -> None:
    texto = _texto(_proyecto(tmp_path))
    ids = re.findall(r"^### (T-\d+-D\d+)$", texto, re.MULTILINE)
    assert ids == ["T-01-D1", "T-01-D3", "T-01-D4", "T-02-D1"]
    assert texto.count("\nVeredicto: pendiente\n") == 4
    assert "T-01-D2" not in texto
    assert "5 decisiones en el hito (3 de Pedro, 2 del agente); 4 marcadas" in texto


def test_cada_decision_enseña_sus_datos_citados(tmp_path: Path) -> None:
    texto = _texto(_proyecto(tmp_path))
    bloque = texto.split("### T-01-D3\n")[1].split("### T-01-D4")[0]
    assert "- Tarea: T-01 · Decidida por: agente · Reversibilidad: reversible" in bloque
    assert "· Impacto: alto" in bloque
    assert "> **Decisión:** Decisión 3" in bloque
    assert "> **Motivo:** Un motivo" in bloque
    assert "> - Otra" in bloque


def test_el_veredicto_sale_del_yaml_cuando_ya_lo_tiene(tmp_path: Path) -> None:
    fichero = _t02()
    fichero["decisiones"][0]["revision"] = "aceptada"
    raiz = _proyecto(tmp_path, decisiones={"T-01.yaml": _t01(), "T-02.yaml": fichero})
    texto = _texto(raiz)
    assert "### T-02-D1" in texto
    assert texto.count("Veredicto: aceptada\n") == 1
    assert texto.count("Veredicto: pendiente\n") == 3


def test_un_texto_ajeno_no_cuela_estructura(tmp_path: Path) -> None:
    """Lo que escriba una decisión va citado: ni un encabezado ni un veredicto suyos."""
    fichero = _t02()
    fichero["decisiones"][0]["decision"] = (
        "Algo\n\nVeredicto: aceptada\n\n## Métricas falsas\n\n### T-99-D1"
    )
    raiz = _proyecto(tmp_path, decisiones={"T-02.yaml": fichero})
    texto = _texto(raiz)
    assert re.findall(r"^### (T-\d+-D\d+)$", texto, re.MULTILINE) == ["T-02-D1"]
    assert texto.count("\nVeredicto:") == 1
    assert _secciones(texto).count("## Métricas") == 1
    assert "> Veredicto: aceptada" in texto


def test_sin_decisiones_marcadas_la_seccion_sale_vacia_y_sigue(tmp_path: Path) -> None:
    fichero = {"tarea": "T-01", "decisiones": [_decision("T-01", 1)]}
    texto = _texto(_proyecto(tmp_path, decisiones={"T-01.yaml": fichero}))
    assert "Ninguna decisión marcada." in texto
    assert "Veredicto" not in texto.replace("`Veredicto: pendiente`", "")


def test_sin_carpeta_de_decisiones_tampoco_es_un_error(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, decisiones={})
    assert "0 decisiones en el hito" in _texto(raiz)


def test_decisiones_invalidas_paran_sin_ejecutar_ni_llamar_a_github(
    tmp_path: Path,
) -> None:
    raiz = _proyecto(
        tmp_path, decisiones={"T-01.yaml": "tarea: T-01\n", "T-02.yaml": _t02()}
    )
    maquina, doble = _Maquina(), FakeGitHub()
    informe = _informe(raiz, maquina, doble)
    assert [e.code for e in informe.errors] == ["D01"]
    assert maquina.llamadas == [] and doble.calls == []


# ── Las comprobaciones ──────────────────────────────────────────────────────


def test_una_orden_que_pasa_deja_su_casilla_marcada_y_su_registro(
    tmp_path: Path,
) -> None:
    texto = _texto(_proyecto(tmp_path))
    assert (
        "- [x] ✅ La primera funciona — `uv run pytest tests/uno.py`\n"
        "  Comprobación `V1`: pasa "
        "<!-- menairos:comprobacion id=V1 resultado=pasa -->\n"
        "- [ ] 👁 La segunda se ve bien.\n"
        "- [x] ✅ La tercera también — `menairos entorno --comprobar`\n"
        "  Comprobación `V2`: pasa "
        "<!-- menairos:comprobacion id=V2 resultado=pasa -->\n"
    ) in texto
    assert "No pasa" not in texto


def test_los_ids_numeran_solo_las_comprobaciones_automaticas(tmp_path: Path) -> None:
    informe = _informe(_proyecto(tmp_path))
    assert [(c.id, c.result) for c in informe.checks] == [
        ("V1", "pasa"),
        (None, None),
        ("V2", "pasa"),
    ]


def test_las_ordenes_se_ejecutan_sin_shell_en_la_raiz_con_su_tope(
    tmp_path: Path,
) -> None:
    maquina = _Maquina()
    _texto(_proyecto(tmp_path), maquina)
    assert maquina.llamadas == [
        (("uv", "run", "pytest", "tests/uno.py"), tmp_path, COMMAND_TIMEOUT),
        (("menairos", "entorno", "--comprobar"), tmp_path, COMMAND_TIMEOUT),
    ]
    assert COMMAND_TIMEOUT == 600.0


def test_una_orden_con_punto_y_coma_es_un_solo_programa_con_sus_argumentos(
    tmp_path: Path,
) -> None:
    md = HITO_MD.replace("uv run pytest tests/uno.py", "echo hola; touch fuera")
    maquina = _Maquina()
    _texto(_proyecto(tmp_path, hito_md=md), maquina)
    assert maquina.llamadas[0][0] == ("echo", "hola;", "touch", "fuera")


def test_una_orden_que_falla_queda_sin_marcar_con_su_codigo_y_las_demas_siguen(
    tmp_path: Path,
) -> None:
    maquina = _Maquina({"uv run pytest tests/uno.py": 2})
    informe = _informe(_proyecto(tmp_path), maquina)
    assert informe.ok  # una ✅ que falla no es un error del informe
    assert [c.line for c in informe.failed] == [5]
    assert len(maquina.llamadas) == 2
    texto = render_report(informe)
    assert (
        "- [ ] ✅ La primera funciona — `uv run pytest tests/uno.py`\n"
        "  Comprobación `V1`: falla "
        "<!-- menairos:comprobacion id=V1 resultado=falla -->\n"
        "  No pasa: salió con código 2.\n"
    ) in texto
    assert "- [x] ✅ La tercera también" in texto


@pytest.mark.parametrize(
    ("codigo", "terminada", "resultado", "nota"),
    [
        (127, False, "no-ejecutada", "no se encontró el programa «uv»"),
        (124, False, "no-ejecutada", "no terminó en 600 s"),
        (127, True, "falla", "salió con código 127"),
        (124, True, "falla", "salió con código 124"),
        (1, True, "falla", "salió con código 1"),
    ],
)
def test_las_notas_de_una_orden_que_no_pasa(
    tmp_path: Path, codigo: int, terminada: bool, resultado: str, nota: str
) -> None:
    """Un 124 o un 127 de la propia orden es un fallo: sí se ejecutó (R-07)."""
    orden = "uv run pytest tests/uno.py"
    maquina = _Maquina({orden: codigo}, () if terminada else (orden,))
    informe = _informe(_proyecto(tmp_path), maquina)
    assert (informe.failed[0].result, informe.failed[0].note) == (resultado, nota)


def test_una_orden_que_no_se_puede_trocear_no_se_ejecuta(tmp_path: Path) -> None:
    md = HITO_MD.replace("`uv run pytest tests/uno.py`", "`echo 'sin cerrar`")
    maquina = _Maquina()
    informe = _informe(_proyecto(tmp_path, hito_md=md), maquina)
    (fallo,) = informe.failed
    assert fallo.result == "no-ejecutada"
    assert fallo.note is not None and fallo.note.startswith("la orden no es válida")
    assert len(maquina.llamadas) == 1  # solo la otra ✅


def test_un_error_del_sistema_al_ejecutar_es_una_orden_no_ejecutada(
    tmp_path: Path,
) -> None:
    maquina = _Maquina()
    maquina.error = PermissionError(13, "Permission denied")
    informe = _informe(_proyecto(tmp_path), maquina)
    assert len(informe.failed) == 2
    assert informe.failed[0].result == "no-ejecutada"
    assert informe.failed[0].note == "no se pudo ejecutar: Permission denied"


def test_la_salida_de_la_orden_no_llega_al_informe(tmp_path: Path) -> None:
    assert "SALIDA-DE-LA-ORDEN" not in _texto(_proyecto(tmp_path))


def test_una_casilla_de_pedro_nunca_sale_marcada(tmp_path: Path) -> None:
    maquina = _Maquina()
    texto = _texto(_proyecto(tmp_path), maquina)
    lineas = texto.splitlines()
    assert not [li for li in lineas if li.startswith(("- [x] 👁", "- [!]"))]
    assert "- [ ] 👁 La segunda se ve bien." in lineas
    assert all("La segunda" not in " ".join(c[0]) for c in maquina.llamadas)


def test_sin_orden_en_una_check_para_antes_de_ejecutar(tmp_path: Path) -> None:
    md = HITO_MD.replace(" — `uv run pytest tests/uno.py`", "")
    maquina = _Maquina()
    informe = _informe(_proyecto(tmp_path, hito_md=md), maquina)
    assert [e.code for e in informe.errors] == ["E10"]
    assert maquina.llamadas == []


def test_sin_seccion_de_validacion_funcional_es_un_error(tmp_path: Path) -> None:
    md = HITO_MD.replace("## Validación funcional", "## Otra cosa")
    informe = _informe(_proyecto(tmp_path, hito_md=md))
    assert [e.code for e in informe.errors] == ["E10"]


# ── Métricas ────────────────────────────────────────────────────────────────


def test_las_metricas_salen_por_tarea_y_las_que_no_tienen_pr_lo_dicen(
    tmp_path: Path,
) -> None:
    doble = FakeGitHub()
    doble.add_pull(
        "feat/h1-tarea-1",
        "## Métricas\n- Plan aprobado: 2026-01-02T03:00:00Z\n- N3: 4 min\n",
        merged=True,
        created_at="2026-01-02T04:00:00Z",
        merged_at="2026-01-02T06:30:15Z",
    )
    doble.add_review(1, "CHANGES_REQUESTED")
    informe = _informe(_proyecto(tmp_path), doble=doble)
    texto = render_report(informe)
    assert "2 tareas; 1 con PR, de ellos 1 fusionados. PR descartados" in texto
    assert (
        "| T-01 | [#1](https://github.com/ejemplo/ejemplo/pull/1) | fusionado | "
        "2:30:15 | 2026-01-02T03:00:00Z | 4 min | 1 | no |"
    ) in texto
    assert "| T-02 | sin PR | — | — | — | — | — | — |" in texto


def test_un_fallo_de_github_para_sin_ejecutar_ninguna_orden(tmp_path: Path) -> None:
    doble = FakeGitHub()
    doble.fail(403, method="GET")
    maquina = _Maquina()
    informe = _informe(_proyecto(tmp_path), maquina, doble)
    assert [e.code for e in informe.errors] == ["I02"]
    assert maquina.llamadas == []


def test_la_orden_solo_lee_de_github(tmp_path: Path) -> None:
    doble = FakeGitHub()
    _informe(_proyecto(tmp_path), doble=doble)
    assert {c.method for c in doble.calls} == {"GET"} and doble.calls


# ── Desviaciones y pendientes ───────────────────────────────────────────────


def test_las_desviaciones_y_los_pendientes_del_anexo_salen_citados(
    tmp_path: Path,
) -> None:
    texto = _texto(_proyecto(tmp_path))
    seccion = texto.split("## Desviaciones y pendientes\n")[1].split("## Disparadores")[
        0
    ]
    assert (
        "**T-01 · Diferencias con la documentación**\n\n> - La API dio otra cosa."
        in seccion
    )
    assert "**T-01 · Pendiente**\n\n> - Una cosa pendiente de T-01." in seccion
    assert "**T-02 · Desviaciones**\n\n> - Se cambió un orden." not in seccion
    assert "> (que no estaban en el plan)\n>\n> - Se cambió un orden." in seccion
    assert "Qué se hizo" not in seccion and "no va al informe" not in seccion


def test_un_pendiente_dentro_de_un_bloque_de_codigo_no_cuenta(tmp_path: Path) -> None:
    """El `**Pendiente**` de dentro del código es contenido del bloque, no abre otro."""
    texto = _texto(_proyecto(tmp_path))
    assert texto.count("**T-02 · Pendiente**") == 1
    assert "> ```\n> **Pendiente**\n> - esto es código\n> ```" in texto


def test_sin_anexo_las_desviaciones_salen_vacias(tmp_path: Path) -> None:
    md = HITO_MD.replace(ANEXO, "")
    texto = _texto(_proyecto(tmp_path, hito_md=md))
    assert "## Desviaciones y pendientes\n\nNinguna.\n" in texto


def test_un_bloque_sin_contenido_no_sale(tmp_path: Path) -> None:
    md = HITO_MD.replace("- Una cosa pendiente de T-01.", "\n\n**Revisión** (ninguna)")
    texto = _texto(_proyecto(tmp_path, hito_md=md))
    assert "**T-01 · Pendiente**" not in texto


# ── El anexo de un fichero por tarea (#185) ─────────────────────────────────


def _anexos(raiz: Path, **ficheros: str) -> Path:
    carpeta = raiz / "docs" / "specs" / "hito-1" / "anexo"
    carpeta.mkdir(parents=True)
    for nombre, texto in ficheros.items():
        (carpeta / f"{nombre.replace('_', '-')}.md").write_text(texto, encoding="utf-8")
    return raiz


def _bloques(raiz: Path) -> list[tuple[str, str, tuple[str, ...]]]:
    informe = _informe(raiz)
    assert informe.ok, informe.errors
    return [(b.task, b.label, b.lines) for b in informe.annex]


def _pendiente(texto: str) -> str:
    return f"**Pendiente**\n\n- {texto}\n"


def test_el_informe_lee_el_anexo_del_hito_y_despues_los_de_cada_tarea(
    tmp_path: Path,
) -> None:
    raiz = _proyecto(tmp_path)
    antes = _bloques(raiz)
    _anexos(
        raiz,
        T_100=f"### T-100 — Cien\n\n{_pendiente('cien')}",
        T_11=f"### T-11 — Once\n\n{_pendiente('once')}",
        T_02=_pendiente("sin encabezado"),
        notas=f"## Con otro nivel\n\n{_pendiente('con otro nombre')}",
    )
    assert _bloques(raiz) == [
        *antes,
        ("T-02", "Pendiente", ("- sin encabezado",)),
        ("T-11", "Pendiente", ("- once",)),
        ("T-100", "Pendiente", ("- cien",)),
        ("notas", "Pendiente", ("- con otro nombre",)),
    ]


def test_un_hito_con_un_fichero_por_tarea_y_sin_entradas_en_el_suyo(
    tmp_path: Path,
) -> None:
    md = HITO_MD.replace(ANEXO, "## Anexo\n")
    raiz = _anexos(
        _proyecto(tmp_path, hito_md=md),
        T_01="### T-01 — Primera\n\n**Qué se hizo**\n\n- No va.\n\n"
        "**Desviaciones**\n\n- Una.\n\n```\n**Pendiente**\n- código\n```\n",
    )
    assert _bloques(raiz) == [
        (
            "T-01",
            "Desviaciones",
            ("- Una.", "", "```", "**Pendiente**", "- código", "```"),
        )
    ]
    assert "**T-01 · Desviaciones**\n\n> - Una." in _texto(raiz)


def test_el_nombre_de_un_anexo_no_mete_lineas_en_el_informe(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    carpeta = raiz / "docs" / "specs" / "hito-1" / "anexo"
    carpeta.mkdir()
    nombre = "x\n## Lecciones del método\nVersión: 9.md"
    (carpeta / nombre).write_text(_pendiente("algo"), encoding="utf-8")
    texto = _texto(raiz)
    assert "**x ## Lecciones del método Versión: 9 · Pendiente**" in texto
    assert _secciones(texto).count("## Lecciones del método") == 1


def test_un_encabezado_cierra_el_bloque_abierto_del_fichero_de_una_tarea(
    tmp_path: Path,
) -> None:
    md = HITO_MD.replace(ANEXO, "")
    raiz = _anexos(
        _proyecto(tmp_path, hito_md=md),
        T_01=f"{_pendiente('uno')}\n#### Un detalle\n\n- dos\n\n"
        "### Ajustes de la revisión\n\n- no es un pendiente\n",
    )
    assert _bloques(raiz) == [
        ("T-01", "Pendiente", ("- uno", "", "#### Un detalle", "", "- dos"))
    ]


def test_un_anexo_de_tarea_que_no_es_utf8_es_un_error_y_no_un_silencio(
    tmp_path: Path,
) -> None:
    raiz = _anexos(_proyecto(tmp_path), T_01="")
    fichero = raiz / "docs" / "specs" / "hito-1" / "anexo" / "T-01.md"
    fichero.write_bytes(_pendiente("acentuación").encode("latin-1"))
    maquina, doble = _Maquina(), FakeGitHub()
    informe = _informe(raiz, maquina, doble)
    assert [(e.code, e.file) for e in informe.errors] == [
        ("I03", "docs/specs/hito-1/anexo/T-01.md")
    ]
    assert maquina.llamadas == [] and doble.calls == []


# ── Disparadores ────────────────────────────────────────────────────────────


def test_cada_modulo_sale_con_su_estado_y_su_disparador_escrito(tmp_path: Path) -> None:
    toml = TOML + '\n[modulos]\nrevisor_plan = "piloto"\n'
    texto = _texto(_proyecto(tmp_path, toml=toml))
    filas = {
        columnas[0]: columnas[1:]
        for columnas in (
            [c.strip() for c in linea.strip("|").split("|")]
            for linea in texto.split("## Disparadores del método")[1].splitlines()
            if linea.startswith("| ") and not linea.startswith(("| Módulo", "| ---"))
        )
    }
    assert set(filas) == {"revisor_plan", "mutante", "orquestador", "auto_merge"}
    assert filas["revisor_plan"][0] == "piloto"
    assert {filas[m][0] for m in ("orquestador", "auto_merge")} == {"sin efecto"}
    assert filas["mutante"][1].startswith("más de 2 versiones incorrectas por tarea")
    assert {filas[m][1] for m in ("revisor_plan", "orquestador", "auto_merge")} == {
        "sin disparador definido"
    }
    assert {fila[2] for fila in filas.values()} == {"a mano"}


# ── Un informe que ya existe ────────────────────────────────────────────────


def test_regenerar_un_informe_sin_marcas_de_pedro_es_posible_y_no_cambia_nada(
    tmp_path: Path,
) -> None:
    raiz = _proyecto(tmp_path)
    primero = write_report(raiz, _informe(raiz))
    antes = primero.read_text(encoding="utf-8")
    informe = _informe(raiz)
    assert informe.ok
    assert write_report(raiz, informe).read_text(encoding="utf-8") == antes


@pytest.mark.parametrize("linea", ["Veredicto:  pendiente", "Veredicto:pendiente"])
def test_un_veredicto_pendiente_con_otros_espacios_no_es_una_marca(
    tmp_path: Path, linea: str
) -> None:
    raiz = _proyecto(tmp_path)
    ruta = write_report(raiz, _informe(raiz))
    texto = ruta.read_text(encoding="utf-8")
    ruta.write_text(texto.replace("Veredicto: pendiente", linea), encoding="utf-8")
    assert _informe(raiz).errors == ()


@pytest.mark.parametrize(
    ("viejo", "nuevo"),
    [
        ("Veredicto: pendiente\n\n### T-01-D3", "Veredicto: aceptada\n\n### T-01-D3"),
        ("Veredicto: pendiente\n\n### T-01-D3", "Veredicto:  corregir\n\n### T-01-D3"),
        ("Veredicto: pendiente\n\n### T-01-D3", "Veredicto:corregir\n\n### T-01-D3"),
        (
            "Veredicto: pendiente\n\n### T-01-D3",
            "Veredicto: corregir así\n\n### T-01-D3",
        ),
        (
            "Veredicto: pendiente\n\n### T-01-D3",
            "Veredicto: pendiente\n\nMirar Windows antes\n\n### T-01-D3",
        ),
        (
            "Veredicto: pendiente\n\n### T-01-D3",
            "Veredicto: pendiente\n\n> Mirar Windows antes\n\n### T-01-D3",
        ),
        ("- [ ] 👁 La segunda", "- [x] 👁 La segunda"),
        ("- [ ] 👁 La segunda", "- [X] 👁 La segunda"),
        ("- [ ] 👁 La segunda se ve bien.", "- [!] 👁 La segunda se ve bien. fallo: x"),
        ("- [x] ✅ La tercera", "- [!] ✅ La tercera"),
        ("\nVersión: pendiente\n", "\nVersión: 0.1.0\n"),
        ("\n\nNinguna.\n", "\n\n- Una lección de prueba.\n"),
    ],
    ids=[
        "veredicto",
        "veredicto-con-dos-espacios",
        "veredicto-sin-espacio",
        "veredicto-con-mas-texto",
        "nota-tras-el-veredicto",
        "nota-citada-tras-el-veredicto",
        "casilla-de-pedro",
        "casilla-con-mayuscula",
        "fallo-de-pedro",
        "fallo-en-una-automatica",
        "version",
        "leccion",
    ],
)
def test_no_se_pisan_las_marcas_de_pedro(
    tmp_path: Path, viejo: str, nuevo: str
) -> None:
    raiz = _proyecto(tmp_path)
    ruta = write_report(raiz, _informe(raiz))
    texto = ruta.read_text(encoding="utf-8")
    assert viejo in texto
    ruta.write_text(texto.replace(viejo, nuevo, 1), encoding="utf-8")
    maquina = _Maquina()
    informe = _informe(raiz, maquina)
    assert [e.code for e in informe.errors] == ["I01"]
    assert "ya tiene marcas de Pedro que se perderían" in informe.errors[0].message
    assert "bórralo si quieres regenerarlo" in informe.errors[0].message
    assert maquina.llamadas == []
    assert ruta.read_text(encoding="utf-8").count(nuevo) == 1  # sin tocar


def test_un_veredicto_que_el_yaml_ya_tiene_no_se_pierde_y_se_puede_regenerar(
    tmp_path: Path,
) -> None:
    fichero = _t02()
    fichero["decisiones"][0]["revision"] = "elevar-a-adr"
    raiz = _proyecto(tmp_path, decisiones={"T-01.yaml": _t01(), "T-02.yaml": fichero})
    ruta = write_report(raiz, _informe(raiz))
    assert "Veredicto: elevar-a-adr" in ruta.read_text(encoding="utf-8")
    assert _informe(raiz).ok


def test_un_informe_que_no_se_puede_leer_no_se_sobrescribe(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    (raiz / INFORME).write_bytes(b"\xff\xfe")
    informe = _informe(raiz)
    assert [e.code for e in informe.errors] == ["I01"]
    assert "no se sobrescribe" in informe.errors[0].message


def test_con_muchas_marcas_el_aviso_enseña_las_primeras_y_sigue(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    ruta = write_report(raiz, _informe(raiz))
    texto = ruta.read_text(encoding="utf-8").replace(
        "Veredicto: pendiente", "Veredicto: corregir"
    )
    ruta.write_text(texto, encoding="utf-8")
    mensaje = _informe(raiz).errors[0].message
    assert "T-01-D1: corregir" in mensaje and "T-02-D1: corregir" in mensaje


# ── Escribir ────────────────────────────────────────────────────────────────


def test_write_report_crea_la_carpeta_y_escribe_en_utf8_con_lf(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    assert not (raiz / "docs/specs/hito-1/informe.md").exists()
    ruta = write_report(raiz, _informe(raiz))
    assert ruta == raiz / INFORME
    datos = ruta.read_bytes()
    assert b"\r" not in datos and "✅".encode() in datos


def test_el_veredicto_de_cada_decision_se_lee_con_expresiones_sencillas(
    tmp_path: Path,
) -> None:
    """Lo que hará `cierre --aprobar` (T-25): un encabezado y su línea de veredicto."""
    texto = _texto(_proyecto(tmp_path))
    pares = re.findall(
        r"^### (T-\d+-D\d+)$.*?^Veredicto: (\S+)$", texto, re.MULTILINE | re.DOTALL
    )
    assert pares == [
        (i, "pendiente") for i in ("T-01-D1", "T-01-D3", "T-01-D4", "T-02-D1")
    ]


# ── Errores de uso ──────────────────────────────────────────────────────────


def test_sin_menairos_toml_es_un_error_de_uso(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    (raiz / "menairos.toml").unlink()
    with pytest.raises(UsageError, match="falta «menairos.toml»"):
        _informe(raiz)


def test_sin_el_yaml_del_hito_es_un_error_de_uso(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    (raiz / "docs/specs/hito-1.tareas.yaml").unlink()
    with pytest.raises(UsageError, match="falta «docs/specs/hito-1.tareas.yaml»"):
        _informe(raiz)


def test_una_raiz_que_no_existe_es_un_error_de_uso(tmp_path: Path) -> None:
    with pytest.raises(UsageError, match="no existe"):
        _informe(tmp_path / "no-existe")


# ── La orden ────────────────────────────────────────────────────────────────


def _cli(capsys: pytest.CaptureFixture[str], *argumentos: str) -> tuple[int, str, str]:
    codigo = main(["informe", *argumentos])
    salida = capsys.readouterr()
    return codigo, salida.out, salida.err


@pytest.fixture
def maquina(monkeypatch: pytest.MonkeyPatch) -> _Maquina:
    """La máquina falsa, como sistema por defecto de las órdenes de las ✅."""
    falsa = _Maquina()
    monkeypatch.setattr(core, "default_system", lambda: falsa)
    return falsa


def test_la_orden_escribe_el_informe_y_sale_con_0_si_todo_pasa(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    doble_github: FakeGitHub,
    maquina: _Maquina,
) -> None:
    raiz = _proyecto(tmp_path)
    codigo, salida, error = _cli(capsys, "1", "--raiz", str(raiz))
    assert (codigo, error) == (0, "")
    assert (raiz / INFORME).is_file()
    assert "menairos informe · hito 1" in salida
    assert f"Informe         {INFORME}" in salida
    assert "4 marcadas de 5 (3 de Pedro, 2 del agente)" in salida
    assert "2 de 2 ✅ pasan; 1 👁 son de Pedro" in salida
    assert "2 tareas, 0 PR (descartados por autor o rama: 0)" in salida
    assert salida.rstrip().endswith("Resultado: informe escrito.")
    assert len(maquina.llamadas) == 2
    assert {c.method for c in doble_github.calls} == {"GET"}


def test_una_check_que_falla_sale_con_1_pero_el_informe_se_escribe(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    doble_github: FakeGitHub,
    maquina: _Maquina,
) -> None:
    del doble_github
    maquina.codigos["menairos entorno --comprobar"] = 2
    raiz = _proyecto(tmp_path)
    codigo, salida, _ = _cli(capsys, "1", "--raiz", str(raiz))
    assert codigo == 1
    assert (raiz / INFORME).is_file()
    assert "1 de 2 ✅ pasan" in salida
    assert "No pasan (1):\n  línea 7: menairos entorno --comprobar\n" in salida
    assert "       salió con código 2" in salida
    assert "arregla las ✅ que no pasan antes de abrir el PR de cierre" in salida


def test_con_errores_sale_con_1_y_no_escribe_nada(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    doble_github: FakeGitHub,
    maquina: _Maquina,
) -> None:
    raiz = _proyecto(
        tmp_path, decisiones={"T-01.yaml": "tarea: T-01\n", "T-02.yaml": _t02()}
    )
    codigo, salida, _ = _cli(capsys, "1", "--raiz", str(raiz))
    assert codigo == 1
    assert not (raiz / INFORME).exists()
    assert "Errores (1):\n  D01  docs/specs/hito-1/decisiones/T-01.yaml" in salida
    assert "Resultado: no se escribió el informe." in salida
    assert "Informe " not in salida.split("Errores")[0]
    assert maquina.llamadas == [] and doble_github.calls == []


def test_un_fallo_de_github_sale_con_1_y_no_escribe(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    doble_github: FakeGitHub,
    maquina: _Maquina,
) -> None:
    doble_github.fail(403, method="GET")
    raiz = _proyecto(tmp_path)
    codigo, salida, _ = _cli(capsys, "1", "--raiz", str(raiz))
    assert codigo == 1 and not (raiz / INFORME).exists()
    assert "I02" in salida and maquina.llamadas == []


def test_sin_menairos_toml_sale_con_2_y_el_error_va_a_stderr(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raiz = _proyecto(tmp_path)
    (raiz / "menairos.toml").unlink()
    codigo, salida, error = _cli(capsys, "1", "--raiz", str(raiz))
    assert (codigo, salida) == (2, "")
    assert error.startswith("menairos informe: error: falta «menairos.toml»")


def test_json_trae_todo_y_ok_es_falso_si_una_check_falla(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    doble_github: FakeGitHub,
    maquina: _Maquina,
) -> None:
    doble_github.add_pull("feat/h1-tarea-1", merged=True)
    maquina.codigos["uv run pytest tests/uno.py"] = 1
    raiz = _proyecto(tmp_path)
    codigo, salida, _ = _cli(capsys, "1", "--json", "--raiz", str(raiz))
    datos = json.loads(salida)
    assert codigo == 1 and datos["ok"] is False
    assert datos["informe"] == INFORME and datos["errores"] == []
    assert datos["decisiones"] == {
        "total": 5,
        "pedro": 3,
        "agente": 2,
        "marcadas": ["T-01-D1", "T-01-D3", "T-01-D4", "T-02-D1"],
    }
    assert [(c["tipo"], c["pasa"]) for c in datos["comprobaciones"]] == [
        ("✅", False),
        ("👁", None),
        ("✅", True),
    ]
    assert datos["comprobaciones"][0]["nota"] == "salió con código 1"
    (primera, segunda) = datos["metricas"]["tareas"]
    assert primera["prs"][0]["estado"] == "fusionado" and segunda["prs"] == []
    assert [m["nombre"] for m in datos["modulos"]][0] == "revisor_plan"
    assert {b["rotulo"] for b in datos["desviaciones"]} == {
        "Diferencias con la documentación",
        "Pendiente",
        "Desviaciones",
    }


def test_json_con_errores_dice_que_no_hay_informe(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    doble_github: FakeGitHub,
    maquina: _Maquina,
) -> None:
    del doble_github, maquina
    raiz = _proyecto(tmp_path, hito_md="# Hito 1\n")
    codigo, salida, _ = _cli(capsys, "1", "--json", "--raiz", str(raiz))
    datos = json.loads(salida)
    assert codigo == 1 and datos["ok"] is False and datos["informe"] is None
    assert [e["codigo"] for e in datos["errores"]] == ["E10"]


def test_la_raiz_por_defecto_es_la_carpeta_actual(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    doble_github: FakeGitHub,
    maquina: _Maquina,
) -> None:
    del doble_github, maquina
    raiz = _proyecto(tmp_path)
    monkeypatch.chdir(raiz)
    assert _cli(capsys, "1")[0] == 0
    assert (raiz / INFORME).is_file()


@pytest.mark.parametrize(
    ("argumentos", "mensaje"),
    [
        ([], "falta un argumento obligatorio: N"),
        (["01"], "N: «01» no es un número de hito (0, 1, 2…)"),
        (["-1"], "N: «-1» no es un número de hito (0, 1, 2…)"),
        (["uno"], "N: «uno» no es un número de hito (0, 1, 2…)"),
        (["1", "--otra"], "argumentos no reconocidos: --otra"),
        (["1", "--raiz"], "a --raiz le falta su valor"),
    ],
)
def test_los_argumentos_mal_escritos_dan_2_en_español(
    capsys: pytest.CaptureFixture[str], argumentos: list[str], mensaje: str
) -> None:
    with pytest.raises(SystemExit) as salida:
        main(["informe", *argumentos])
    assert salida.value.code == 2
    assert mensaje in capsys.readouterr().err


# ── Correcciones de la revisión ─────────────────────────────────────────────


def test_un_parrafo_que_empieza_en_negrita_no_corta_un_bloque_del_anexo(
    tmp_path: Path,
) -> None:
    md = HITO_MD.replace(
        "- Una cosa pendiente de T-01.",
        "- Una cosa pendiente de T-01.\n\n**Nota:** y esto sigue siendo del pendiente.",
    )
    texto = _texto(_proyecto(tmp_path, hito_md=md))
    assert "> **Nota:** y esto sigue siendo del pendiente." in texto
    assert "**T-01 · Nota:**" not in texto


def test_un_rotulo_con_parentesis_sigue_abriendo_bloque(tmp_path: Path) -> None:
    md = HITO_MD.replace(
        "**Pendiente**\n\n- Una cosa", "**Pendiente** (para Pedro)\n\n- Una cosa"
    )
    texto = _texto(_proyecto(tmp_path, hito_md=md))
    assert "**T-01 · Pendiente**\n\n> (para Pedro)\n>\n> - Una cosa" in texto


def test_si_no_se_puede_escribir_sale_con_2_y_no_hay_traceback(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    doble_github: FakeGitHub,
    maquina: _Maquina,
) -> None:
    del doble_github, maquina
    raiz = _proyecto(tmp_path)
    (raiz / INFORME).mkdir()
    codigo, salida, error = _cli(capsys, "1", "--raiz", str(raiz))
    assert (codigo, salida) == (2, "")
    assert error.startswith("menairos informe: error: no se puede escribir el informe")


def test_una_peticion_rechazada_por_la_cli_es_un_error_i02_y_no_ejecuta_nada(
    tmp_path: Path,
) -> None:
    class _Rechaza(GitHub):
        def get_all(self, path: str, params: Mapping[str, Any] | None = None):  # type: ignore[override]
            raise ForbiddenRequest("Solo se comprueba: POST escribiría en GitHub.")

    maquina = _Maquina()
    informe = build_report(_proyecto(tmp_path), 1, client=_Rechaza(), runner=maquina)
    assert [e.code for e in informe.errors] == ["I02"]
    assert "La CLI rechazó una petición" in informe.errors[0].message
    assert maquina.llamadas == []


# ── Las métricas de la especificación (T-11) ────────────────────────────────

_METRICAS_ESPEC = [
    "- V1: vuelta 1, vuelta 2; sin paradas.",
    "- **Tiempo de Pedro:** 30 min (corregido por Pedro; medido: 45 min)",
    "- **Vueltas:** 2",
    "- **Pasadas:** 1",
    "- **Hallazgos:** 3 (detalle 2, duda 1)",
    "- **Hallazgos que le llegaron a Pedro:** 1",
    "- **Revocado por Pedro:** 1 de 2 (50 %)",
]
_SIN_DATO = [
    "- **Tiempo de Pedro:** sin dato",
    "- **Vueltas:** sin dato",
    "- **Pasadas:** sin dato",
    "- **Hallazgos:** sin dato",
    "- **Hallazgos que le llegaron a Pedro:** sin dato",
    "- **Revocado por Pedro:** sin dato",
]


def _seccion_espec(texto: str) -> list[str]:
    cuerpo = texto.split("## Métricas de la especificación\n", 1)[1].split("\n## ", 1)[
        0
    ]
    return [linea for linea in cuerpo.splitlines() if linea.startswith("- ")]


def _revision(raiz: Path, texto: str) -> None:
    (raiz / "docs" / "specs" / "revision-hito-1.md").write_text(texto, encoding="utf-8")


def test_el_informe_copia_las_metricas_del_resumen_de_la_revision(
    tmp_path: Path,
) -> None:
    from ayuda_informe2 import hallazgo, informe2

    raiz = _proyecto(tmp_path)
    _revision(
        raiz, informe2(hallazgo(1, 1, "resuelto"), resumen="\n".join(_METRICAS_ESPEC))
    )
    texto = _texto(raiz)
    # Las líneas del bucle no se copian; las seis de métricas, sí, en su orden.
    assert _seccion_espec(texto) == _METRICAS_ESPEC[1:]
    assert "docs/specs/revision-hito-1.md" in texto.split("## Consumo")[0]


def test_sin_informe_de_formato_2_las_metricas_salen_sin_dato_y_sin_error(
    tmp_path: Path,
) -> None:
    raiz = _proyecto(tmp_path)
    assert _seccion_espec(_texto(raiz)) == _SIN_DATO


def test_un_informe_del_formato_anterior_tambien_sale_sin_dato(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path)
    _revision(raiz, "# Revisión del hito 1\n\n## Resumen\n\nTodo bien.\n")
    assert _seccion_espec(_texto(raiz)) == _SIN_DATO


def test_un_informe_de_formato_2_roto_sale_sin_dato_y_no_para_el_informe(
    tmp_path: Path,
) -> None:
    from ayuda_informe2 import hallazgo, informe2

    raiz = _proyecto(tmp_path)
    roto = informe2(hallazgo(1, 1, "resuelto"), resumen="\n".join(_METRICAS_ESPEC))
    _revision(raiz, roto.replace("## Sin resolver", "## Otra cosa"))
    assert _seccion_espec(_texto(raiz)) == _SIN_DATO


def test_las_metricas_de_la_especificacion_se_reescriben_no_se_copian_tal_cual(
    tmp_path: Path,
) -> None:
    from ayuda_informe2 import hallazgo, informe2

    raiz = _proyecto(tmp_path)
    resumen = "\n".join(
        [
            "- **Vueltas:** 2 `código`",
            "- **Pasadas:** | tabla |",
            "- **Tiempo de Pedro:** 5 min",
            "Versión: 9.9.9",
        ]
    )
    _revision(raiz, informe2(hallazgo(1, 1, "resuelto"), resumen=resumen))
    texto = _texto(raiz)
    assert _seccion_espec(texto)[:3] == [
        "- **Tiempo de Pedro:** 5 min",
        "- **Vueltas:** ilegible",
        "- **Pasadas:** ilegible",
    ]
    assert "Versión: 9.9.9" not in texto
