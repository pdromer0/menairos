"""`docs/hitos.md` (#213): recoge el piloto web hecho, la v3.2.1, el ensayo, la prueba
de la nube, los hitos 3 y 4 y, al final, producción y despliegue; y «Más adelante» ya
no lleva lo que tiene hito."""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
HITOS = RAIZ / "docs" / "hitos.md"


def _texto() -> str:
    return HITOS.read_text(encoding="utf-8")


def _seccion(titulo: str) -> str:
    resto = _texto().split(f"\n## {titulo}\n", 1)[1]
    return " ".join(re.split(r"^## ", resto, flags=re.MULTILINE)[0].split())


def test_las_secciones_nuevas_van_en_el_orden_de_la_hoja_de_ruta() -> None:
    titulos = re.findall(r"^## (.+)$", _texto(), re.M)
    orden = [
        "Después: el piloto web",
        "Después: la v3.2.1",
        "Después: un ensayo con un agente director",
        "Después: una prueba corta de la nube de Claude Code",
        "Hito 3 — v3.3.0",
        "Hito 4 — Adoptar proyectos que ya existen",
        "Después: producción y despliegue",
    ]
    assert [titulos.index(t) for t in orden] == sorted(titulos.index(t) for t in orden)
    assert titulos[-1] == orden[-1]


def test_el_piloto_web_esta_hecho_y_el_ensayo_no_toca_menairos() -> None:
    assert _seccion("Después: el piloto web").startswith("**Hecho**")
    ensayo = _seccion("Después: un ensayo con un agente director")
    assert "desde el PC de Pedro" in ensayo and "**sin tocar Menairos**" in ensayo
    assert "con las aprobaciones en manos de Pedro" in ensayo
    assert "saber si decide como él y le quita trabajo" in ensayo
    assert "antes de construir el director en el H3" in ensayo


def test_el_h3_es_la_v3_3_0_con_sus_cuatro_cosas() -> None:
    h3 = _seccion("Hito 3 — v3.3.0")
    for parte in (
        "El director",
        "los niveles de autonomía",
        "las funcionalidades y arreglos sueltos",
        "actualizar las plantillas de un proyecto que ya existe",
    ):
        assert parte in h3, parte
    assert "sin abrir un hito, con una especificación más ligera" in h3
    assert "que salgan del ensayo" not in h3
    fila = next(x for x in _texto().splitlines() if x.startswith("| **H3**"))
    assert "sin abrir un hito, con una especificación más ligera" in fila


def test_el_h4_adopta_proyectos_tambien_ajenos_con_un_fork() -> None:
    assert "también los ajenos con un fork" in _seccion(
        "Hito 4 — Adoptar proyectos que ya existen"
    )


def test_mas_adelante_ya_no_lleva_lo_que_tiene_hito() -> None:
    mas = _seccion("Más adelante (sin fecha)")
    assert "Puesta en producción" not in mas
    assert "Adoptar proyectos que ya existen" not in mas


def test_la_vista_general_y_su_diagrama_nombran_cada_paso() -> None:
    vista = _seccion("Vista general")
    for paso in (
        "Piloto web (hecho)",
        "v3.2.1",
        "Ensayo con un agente director",
        "Prueba corta de la",
        "Hito 3 (v3.3.0)",
        "Hito 4",
        "Producción y despliegue",
    ):
        assert paso in vista, paso
    for fila in ("| **v3.2.1** |", "| **H3** (v3.3.0) |", "| **H4** |"):
        assert fila in vista, fila
