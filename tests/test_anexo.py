"""Dónde va el anexo de cada tarea y en qué orden se leen sus ficheros (#185)."""

from pathlib import Path

import pytest

from menairos import annex

RAIZ = Path(__file__).resolve().parents[1]
SOLO = "docs/specs/hito-3.md"
PROPIO = "docs/specs/hito-3/anexo/T-05.md"

HITO = "# Hito 3\n\n## Objetivo\n\nAlgo.\n\n## Anexo\n\n<!-- Cada tarea, el suyo. -->\n"
ENTRADA = "\n### T-01 — Primera\n\n**Pendiente**\n\n- Algo.\n"


def _proyecto(raiz: Path, hito: str | None, *ficheros: str) -> Path:
    specs = raiz / "docs" / "specs"
    specs.mkdir(parents=True)
    if hito is not None:
        (specs / "hito-3.md").write_text(hito, encoding="utf-8")
    for nombre in ficheros:
        (specs / "hito-3" / "anexo").mkdir(parents=True, exist_ok=True)
        (specs / "hito-3" / "anexo" / nombre).write_text("x\n", encoding="utf-8")
    return raiz


@pytest.mark.parametrize(
    ("hito", "ficheros", "esperado"),
    [
        pytest.param(HITO, (), PROPIO, id="hito-nuevo"),
        pytest.param(HITO, ("T-01.md",), PROPIO, id="con-ficheros"),
        pytest.param(HITO + ENTRADA, (), SOLO, id="con-entradas"),
        pytest.param(HITO + ENTRADA, ("T-02.md",), PROPIO, id="las-dos-cosas"),
        pytest.param(HITO + ENTRADA, ("notas.md",), SOLO, id="otro-nombre"),
        pytest.param(HITO.replace("## Anexo", "## 7. Anexo") + ENTRADA, (), SOLO),
        pytest.param(HITO + "\n## Otra\n" + ENTRADA, (), PROPIO, id="tras-el-anexo"),
        pytest.param(
            HITO.replace("Algo.\n", f"Algo.\n{ENTRADA}"), (), PROPIO, id="fuera"
        ),
        pytest.param(HITO + f"\n```text{ENTRADA}```\n", (), PROPIO, id="en-codigo"),
        pytest.param(HITO + "\n### #65 — Un arreglo\n", (), PROPIO, id="sin-tarea"),
        pytest.param(None, (), PROPIO, id="sin-especificacion"),
    ],
)
def test_donde_va_la_entrada_de_una_tarea(
    tmp_path: Path, hito: str | None, ficheros: tuple[str, ...], esperado: str
) -> None:
    raiz = _proyecto(tmp_path, hito, *ficheros)
    assert annex.entry_file(raiz, 3, "T-05") == esperado


def test_una_especificacion_que_no_es_utf8_no_cuenta_como_anexo(
    tmp_path: Path,
) -> None:
    raiz = _proyecto(tmp_path, HITO)
    (raiz / SOLO).write_bytes((HITO + ENTRADA).encode("utf-16"))
    assert annex.entry_file(raiz, 3, "T-05") == PROPIO


def test_una_carpeta_sin_ficheros_es_como_si_no_estuviera(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, HITO + ENTRADA)
    (raiz / "docs" / "specs" / "hito-3" / "anexo").mkdir(parents=True)
    assert annex.entry_file(raiz, 3, "T-05") == SOLO


def test_los_ficheros_van_por_el_numero_de_su_tarea(tmp_path: Path) -> None:
    raiz = _proyecto(tmp_path, HITO, "T-100.md", "notas.md", "T-11.md", "T-02.md")
    assert [f.name for f in annex.task_files(raiz, 3)] == [
        "T-02.md",
        "T-11.md",
        "T-100.md",
        "notas.md",
    ]


@pytest.mark.parametrize("hito", [0, 1, 2])
def test_los_hitos_ya_hechos_siguen_en_su_fichero(hito: int) -> None:
    """El H2 entero: su informe lo prepara la v3.1.1, que solo lee hito-2.md."""
    assert annex.entry_file(RAIZ, hito, "T-21") == f"docs/specs/hito-{hito}.md"


@pytest.mark.parametrize("nombre", ["SKILL.md", "automatico.md"])
def test_la_skill_manda_el_anexo_al_fichero_que_da_contexto(nombre: str) -> None:
    ruta = RAIZ / "plugin" / "skills" / "implementar" / nombre
    texto = " ".join(ruta.read_text(encoding="utf-8").split())
    assert "La entrada del anexo, en `tarea.anexo`" in texto


@pytest.mark.parametrize(
    ("nombre", "orden"),
    [
        ("SKILL.md", "los «Para T-xx»"),
        ("automatico.md", "lo que los anexos del hito"),
    ],
)
def test_la_skill_manda_leer_lo_que_los_anexos_dicen_de_la_tarea(
    nombre: str, orden: str
) -> None:
    """Con un fichero por tarea, los «Para T-xx» ya no están en la especificación."""
    ruta = RAIZ / "plugin" / "skills" / "implementar" / nombre
    assert orden in " ".join(ruta.read_text(encoding="utf-8").split())
