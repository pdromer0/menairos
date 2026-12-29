"""Tests del texto de /cerrar-hito (T-25).

Comprueban su contrato: los campos, qué puede hacer sin permiso, las órdenes y los
códigos de la CLI que cita y lo que prohíbe. No comprueban que el modelo lo siga: eso
es la prueba real (anexo de T-25).
"""

import re
import shlex
from pathlib import Path
from typing import Any

import yaml
from ayuda_cierre import crear

from menairos import cli, closing_report, milestone_closing
from menairos.milestone_closing import closing_branch, closing_title

RAIZ = Path(__file__).resolve().parents[1]
SKILL = RAIZ / "plugin" / "skills" / "cerrar-hito" / "SKILL.md"
# Como en las demás skills: lo que se conserva al compactar, con margen.
TOPE = 10_000


def _partes() -> tuple[dict[str, Any], str]:
    texto = SKILL.read_text(encoding="utf-8")
    assert texto.startswith("---\n")
    _, frontmatter, cuerpo = texto.split("---\n", 2)
    return yaml.safe_load(frontmatter), cuerpo


def _texto() -> str:
    return re.sub(r"\s+", " ", _partes()[1])


def _seccion(titulo: str) -> str:
    resto = _partes()[1].split(f"## {titulo}\n", 1)[1]
    return re.sub(r"\s+", " ", resto.split("\n## ", 1)[0])


def test_campos_de_la_skill() -> None:
    campos, _ = _partes()
    assert campos["name"] == SKILL.parent.name == "cerrar-hito"
    assert campos["description"]
    assert campos["argument-hint"] == "N [--aprobar]"
    assert campos["disable-model-invocation"] is True


def test_sin_permiso_solo_va_el_cierre_en_seco() -> None:
    """Ni ``--aprobar`` ni ``informe``, que ejecuta las órdenes de las ✅."""
    assert _partes()[0]["allowed-tools"] == "Bash(menairos cierre * --seco --json)"


def test_la_skill_cabe_tras_compactar_y_empieza_por_las_reglas() -> None:
    texto = SKILL.read_text(encoding="utf-8")
    assert len(texto) <= TOPE
    assert re.findall(r"^## (.+)$", texto, re.MULTILINE) == [
        "Siempre",
        "Sin --aprobar: el informe y su PR",
        "Con --aprobar: el cierre",
    ]
    assert not re.search(r"(^|\s)!`", texto) and "```!" not in texto


def test_las_ordenes_de_menairos_que_cita_existen() -> None:
    ordenes = {
        orden
        for orden in re.findall(r"`(menairos [^`]+)`", _partes()[1])
        if "--" in orden
    }
    assert ordenes == {
        "menairos cierre N --aprobar",
        "menairos cierre N --aprobar --json",
        "menairos cierre N --seco --json",
        "menairos informe N --json",
        # T-19: los ajustes que acepta Pedro, en un repo en manual.
        "menairos informe N --aplicar-marcas FICHERO --json",
    }
    for orden in ordenes:
        argumentos = shlex.split(orden.replace(" N ", " 1 "))[1:]
        assert cli.build_parser().parse_args(argumentos).numero == 1


def test_el_informe_solo_lo_marca_pedro() -> None:
    assert "**El informe lo marca Pedro, nunca tú**" in _seccion("Siempre")


def test_si_pedro_niega_la_confirmacion_no_hay_otra_via() -> None:
    siempre = _seccion("Siempre")
    assert "Si lo niega o la CLI para, **para tú también**" in siempre
    assert "no busques otra forma de lanzarla" in siempre
    assert "**No leas issues ni PR por ninguna vía**" in siempre
    for prohibido in ("push a `main` o forzado", "borres por la API", "`--no-verify`"):
        assert prohibido in siempre


def test_una_check_que_falla_se_dice_antes_de_abrir_el_pr() -> None:
    """Caso límite de 6.7."""
    sin = _seccion("Sin --aprobar: el informe y su PR")
    assert "**alguna ✅ falla**" in sin and "**antes de abrir el PR**" in sin
    assert sin.index("**antes de abrir el PR**") < sin.index("repos/REPO/pulls")
    assert "Con el OK de Pedro en cada paso" in sin


def test_el_pr_de_cierre_va_sin_issue_salvo_que_una_tarea_sea_de_su_rama() -> None:
    """P15. En el H0, el PR de cierre es el de T-28, que sí tiene issue."""
    sin = _seccion("Sin --aprobar: el informe y su PR")
    assert "`Sin issue: cierre del hito N`, sin preguntar" in sin
    assert (
        "Solo si una tarea de `docs/specs/hito-N.tareas.yaml` tiene RAMA en su "
        "`rama`, pídele a Pedro el número de su issue y pon `Closes #M`"
    ) in sin
    tareas = yaml.safe_load((RAIZ / "docs/specs/hito-0.tareas.yaml").read_text("utf-8"))
    de_cierre = [t["id"] for t in tareas["tareas"] if t["rama"] == closing_branch(0)]
    assert de_cierre == ["T-28"]


def test_sin_plantilla_de_pr_lo_dice_y_enseña_el_cuerpo_antes_del_ok() -> None:
    """Un hallazgo de la prueba real: el repo no la tenía y la skill improvisó."""
    sin = _seccion("Sin --aprobar: el informe y su PR")
    assert (
        "Si el repo no la tiene, dilo y usa solo `## Resumen`, `## Issue`, "
        "`## Comprobaciones` y `## Pendiente`"
    ) in sin
    enseña = "**enséñaselo entero a Pedro antes de pedirle el OK**"
    assert sin.index(enseña) < sin.index("repos/REPO/pulls")


def test_antes_de_cada_commit_y_push_van_las_comprobaciones_del_repo() -> None:
    """P16: también con solo el informe. Vale para las dos partes de la skill."""
    assert (
        "Antes de esos commits y push, pasa las comprobaciones que pida `AGENTS.md` "
        "(N1 y N3), **aunque solo cambie el informe**. Si una falla, dilo y para."
    ) in _seccion("Siempre")


def test_primero_se_enseña_todo_y_despues_se_lanza_sola_y_en_segundo_plano() -> None:
    con = _seccion("Con --aprobar: el cierre")
    seco = con.index("menairos cierre N --seco --json")
    lanza = con.index("menairos cierre N --aprobar --json")
    assert seco < con.index("con su método, su ruta y su cuerpo") < lanza
    assert "**sola en su orden**" in con and "**en segundo plano**" in con
    assert "2 700 000 ms" in con
    espera = milestone_closing.CHECK_INTERVAL * milestone_closing.CHECK_TRIES
    assert espera == 20 * 60 < 45 * 60
    assert "Espera su código de salida sin lanzar otra" in con


def test_la_rama_el_titulo_y_los_veredictos_son_los_de_la_cli() -> None:
    texto = _texto()
    assert closing_branch(1) == "chore/h1-cierre" and "`chore/hN-cierre`" in texto
    assert closing_title(1) == "chore: cierre del hito 1"
    assert "title=chore: cierre del hito N" in texto
    for veredicto in closing_report.VERDICTS:
        assert f"`{veredicto}`" in texto


def test_los_codigos_que_cita_existen() -> None:
    fuente = Path(milestone_closing.__file__).read_text("utf-8")
    for codigo in ("ci-en-marcha", "fusion-dudosa"):
        assert f"`{codigo}`" in _texto() and f'"{codigo}"' in fuente


def test_los_campos_del_json_que_cita_existen(tmp_path: Path) -> None:
    cierre = crear(tmp_path).cierra(seco=True)
    campos = cli._closing_json(cierre)  # pyright: ignore[reportPrivateUsage]
    for campo in (
        "errores",
        "ficheros",
        "git",
        "escrituras",
        "ordenes",
        "siguiente",
    ):
        assert f"`{campo}`" in _texto() and campo in campos


# ── En Actions (T-18) ───────────────────────────────────────────────────────

AUTOMATICO = SKILL.parent / "automatico.md"


def _automatico() -> str:
    return AUTOMATICO.read_text(encoding="utf-8")


def test_en_actions_la_skill_manda_a_automatico() -> None:
    texto = _texto()
    assert "`${CLAUDE_PLUGIN_ROOT}/skills/cerrar-hito/automatico.md`" in texto
    assert "`.cache/menairos/sesion/entradas.json`" in texto
    assert texto.index("automatico.md") < texto.index("## Siempre")


def test_las_ordenes_de_menairos_de_automatico_existen() -> None:
    ordenes = {
        re.sub(r"\s+", " ", orden)
        for orden in re.findall(r"`(menairos [^`]+)`", _automatico())
        if "--" in orden
    }
    assert "menairos salida validar .cache/menairos/sesion/salida.json --sesion" in (
        ordenes
    )
    for orden in ordenes:
        palabras = [{"N": "1", "Vk": "V3"}.get(p, p) for p in shlex.split(orden)[1:]]
        cli.build_parser().parse_args(palabras)
    usadas = " ".join(ordenes)
    for opcion in ("--comprobacion", "--datos", "--aplicar-marcas"):
        assert opcion in usadas, opcion


def test_automatico_no_publica_ni_lee_github_ni_marca_a_mano() -> None:
    texto = re.sub(r"\s+", " ", _automatico())
    for codigo in re.findall(r"`([^`]+)`", _automatico()):
        # Los nombres sueltos (`gh`, `git fetch`) solo salen en la prohibición.
        assert not codigo.startswith(("gh ", "git push ", "git fetch ", "curl ")), (
            codigo
        )
    assert "ni `gh`, ni `git fetch`, `pull` o `push`, ni `curl`" in texto
    assert "**Nunca edites a mano**" in texto
    assert "**no se aplicó ninguna marca** (todas o ninguna)" in texto


def test_automatico_cita_la_gramatica_de_las_marcas() -> None:
    """La misma que lee closing_marks: un ejemplo de cada orden."""
    texto = _automatico()
    for marca in ("V2: al siguiente hito", "V3: relanzar", "V3: pasa", "V3: falla"):
        assert f"`{marca}`" in texto, marca
    for marca in ("A1: acepto", "A1: rechazo"):
        assert f"`{marca}`" in texto, marca


def test_cerrar_hace_las_capturas_antes_del_informe_y_no_las_commitea() -> None:
    """T-16: el informe lee lo que dejó ``--capturas``; las sube el publicador."""
    cerrar = _automatico().split("## Cerrar", 1)[1].split("## Corregir", 1)[0]
    capturas = cerrar.index("`menairos informe N --capturas --json`")
    informe = cerrar.index("**El informe:**")
    commit = cerrar.index("**El commit:**")
    assert cerrar.index("**Cada ✅, una a una:**") < capturas < informe < commit
    assert "las capturas no van en el commit" in cerrar[commit:]
    texto = _texto()
    assert "`docs/specs/hito-N/capturas/`" in texto
    assert "que las mire **antes del commit**" in texto


def test_automatico_trabaja_desde_la_raiz() -> None:
    """Tras un ``cd``, una sesión de la v3.2.0 se quedó sin poder escribir (#209)."""
    texto = re.sub(r"\s+", " ", _automatico())
    siempre = texto[texto.index("## Siempre") : texto.index("## Lo que hay")]
    assert "**Trabaja desde la raíz:**" in siempre
    assert "no juntes `cd` y `git` en la misma orden" in siempre
