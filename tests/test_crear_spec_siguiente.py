"""Tests del texto de `/crear-spec --siguiente` (T-17) y de su parte de /validar-spec.

Comprueban su contrato: el puntero de `SKILL.md` a `siguiente.md`, las órdenes y los
campos de la CLI que cita, lo que prohíbe y lo que deja decidir a Pedro. No comprueban
que el modelo lo siga: eso es la prueba real (anexo de T-17).
"""

import re
import shlex
from pathlib import Path

from menairos import spec_next, spec_state
from menairos.cli import _next_json, build_parser  # pyright: ignore[reportPrivateUsage]

RAIZ = Path(__file__).resolve().parents[1]
CARPETA = RAIZ / "plugin" / "skills" / "crear-spec"
SKILL = CARPETA / "SKILL.md"
SIGUIENTE = CARPETA / "siguiente.md"
VALIDAR = RAIZ / "plugin" / "skills" / "validar-spec" / "SKILL.md"


def _texto(ruta: Path) -> str:
    return re.sub(r"\s+", " ", ruta.read_text(encoding="utf-8"))


def _seccion(nombre: str) -> str:
    resto = SIGUIENTE.read_text(encoding="utf-8").split(f"## {nombre}", 1)[1]
    return re.sub(r"\s+", " ", re.split(r"^## ", resto, flags=re.MULTILINE)[0])


# ── Cómo se llega a siguiente.md ────────────────────────────────────────────


def test_la_skill_remite_a_siguiente_md_con_el_flag_o_con_hito_actual() -> None:
    texto = _texto(SKILL)
    assert "Con `--siguiente`, o si `hito_actual` del estado no es null" in texto
    assert "`${CLAUDE_PLUGIN_ROOT}/skills/crear-spec/siguiente.md`" in texto
    assert "en vez de los 1 a 4 de «Empezar o reanudar»" in texto
    assert SIGUIENTE.is_file()


def test_la_skill_deja_a_spec_siguiente_escribir_el_estado() -> None:
    assert "`spec siguiente`" in _texto(SKILL)
    permitidas = SKILL.read_text(encoding="utf-8").split("---")[1]
    assert "Bash(menairos spec siguiente)" in permitidas
    assert "Bash(menairos spec siguiente *)" in permitidas


def test_siguiente_md_se_lee_tambien_tras_un_clear() -> None:
    assert "siempre que `hito_actual`" in _texto(SIGUIENTE)
    assert "`menairos spec estado --json`" in _texto(SIGUIENTE)


def test_siguiente_md_lee_la_preparacion_del_hito_sin_que_pedro_lo_diga() -> None:
    texto = SIGUIENTE.read_text(encoding="utf-8")
    seccion = texto.split("## Qué lees", 1)[1].split("\n## ", 1)[0]
    assert "`preparacion`" in seccion and "docs/specs/hito-N+1-*.md" in seccion
    assert "sin que Pedro tenga que decirlo" in seccion


# ── Lo que cita de la CLI ───────────────────────────────────────────────────


def test_las_ordenes_que_cita_existen() -> None:
    ordenes = [
        c
        for c in re.findall(r"`([^`]+)`", SIGUIENTE.read_text(encoding="utf-8"))
        if re.match(r"menairos [a-z]", c)
    ]
    assert {
        "menairos spec siguiente --json",
        "menairos spec estado --json",
        'menairos spec fase reabrir N --motivo "…"',
        "menairos spec validar",
    } <= set(ordenes)
    for orden in ordenes:
        palabras = [p if p != "N" else "1" for p in shlex.split(orden)[1:]]
        build_parser().parse_args(palabras)


def test_los_campos_del_json_que_cita_existen() -> None:
    datos = _next_json(spec_next.Next(1, 2))
    citados = set(re.findall(r"`(\w+)`", SIGUIENTE.read_text(encoding="utf-8")))
    for campo in (
        "errores",
        "avisos",
        "fallos",
        "corregir",
        "estado_creado",
        "cambiado",
        "version",
        "siguiente",
        "fase_actual",
    ):
        assert campo in citados, campo
        assert campo in datos, campo


# ── Lo que hace con el cierre del hito ──────────────────────────────────────


def test_las_lecciones_del_metodo_no_entran() -> None:
    assert "**Las lecciones del método no entran en este hito**" in _seccion("Qué lees")


def test_con_fallos_funcionales_antes_va_el_mini_hito_y_decide_pedro() -> None:
    empezar = _seccion("Empezar")
    assert "el mini-hito de corrección" in empezar
    assert "Pedro decide si sigues" in empezar


ANTES = (
    "Antes de la fase 7: ¿cambia el producto, el stack, la arquitectura o los entornos?"
)


def test_reabre_una_fase_solo_si_pedro_lo_acepta() -> None:
    antes = _seccion(ANTES)
    for fase in ("**stack** (fase 4)", "(5)", "(6)"):
        assert fase in antes, fase
    assert "**Solo con su OK**" in antes and "No reabras nada por tu cuenta" in antes
    assert "docs: reabre la fase N" in antes


def test_compara_el_hito_con_producto_y_propone_reabrir_las_fases_1_a_3() -> None:
    antes = " ".join(_seccion(ANTES).split())
    assert "Compara también el hito nuevo" in antes and "`docs/producto.md`" in antes
    assert (
        "**contradice algo escrito** (por ejemplo, algo que el producto excluye)"
        in antes
    )
    assert "**añade usuarios o casos de uso**" in antes
    for fase in ("**visión** (fase 1)", "(2)", "(3)"):
        assert fase in antes, fase
    # Como las demás: solo con el OK de Pedro.
    assert "**Solo con su OK**" in antes and "No reabras nada por tu cuenta" in antes


def test_con_diff_las_fases_que_hacen_falta_se_proponen_todas_a_la_vez() -> None:
    antes = " ".join(_seccion(ANTES).split())
    assert (
        "Con diff, reabrir una fase no reabre las siguientes que el diff no toca"
        in antes
    )
    assert "propónselas todas a la vez" in antes


def test_reabrir_las_fases_1_a_3_marca_lo_que_dice_la_skill() -> None:
    """Lo que dice la skill de qué marca cada reapertura es lo que hace la CLI."""
    antes = " ".join(_seccion(ANTES).split())
    for fase in (1, 2, 3):
        siguientes = spec_state.dependents(fase)
        assert siguientes[0] == fase + 1
        assert siguientes[-1] == 8
    assert (
        "Reabrir la 1 marca de la 2 a la 8; la 2, de la 3 a la 8; la 3, de la 4 a la 8"
        in antes
    )


def test_una_web_nueva_propone_reabrir_la_4_y_la_5_y_manda_leer_web_md() -> None:
    antes = " ".join(_seccion(ANTES).split())
    assert "no lleva `typescript-node`" in antes
    assert "reabrir la fase 4 y la 5 a la vez" in antes
    assert "skills/crear-spec/web.md" in antes


def test_la_fase_8_ofrece_cada_corregir_a_pedro() -> None:
    fase = _seccion("Fase 8")
    assert "**Cada decisión `corregir`**" in fase
    assert "**tarea de este hito** o **se queda en Backlog**" in fase
    assert " (Corrige T-05-D1, #M)" in fase and " (Corrige T-05-D1)" in fase
    assert "tú no lees GitHub" in fase
    assert "No hay campo nuevo en el YAML" in fase


def test_el_commit_de_la_fase_8_nombra_el_hito_siguiente() -> None:
    """La prueba real dio «docs: fase 8 · Primer hito y tareas» con el hito 2."""
    assert "`docs: fase 8 · Hito N+1 y tareas`" in _seccion("Fase 8")


def test_la_rama_se_propone_si_main_tiene_origin_y_no_se_sube_nada() -> None:
    rama = _seccion("Empezar")
    assert "`docs/hito-N+1`" in rama and "`git remote`" in rama
    assert "Tú no subes nada" in rama


def test_lo_que_mira_antes_de_la_rama_no_pide_permiso() -> None:
    """Revisión de T-17: `git branch` no estaba en los permisos de la skill."""
    rama = _seccion("Empezar")
    permitidas = SKILL.read_text(encoding="utf-8").split("---")[1]
    assert "`git status -sb`" in rama and "Bash(git status *)" in permitidas
    assert "`git remote`" in rama and "Bash(git remote)" in permitidas
    assert "git branch" not in rama
    assert "que le pide permiso: ese es su OK" in rama  # git switch -c, a propósito


def test_lee_el_documento_del_hito_siguiente_y_no_el_del_1() -> None:
    """Revisión de T-17: el paso 4 de SKILL.md mandaba leer hito-1.md."""
    assert "los pasos 1 a 4 de «Empezar o reanudar» se sustituyen" in _texto(SIGUIENTE)
    lees = _seccion("Qué lees")
    assert "`docs/specs/hito-N+1.md` (no el `hito-1.md`)" in lees
    assert "Si `git status` muestra cambios sin commit" in lees


def test_el_final_manda_a_validar_spec_sin_preparar_entorno() -> None:
    final = _seccion("Al terminar")
    assert "`/validar-spec`" in final and "`/preparar-entorno` no hace falta" in final
    assert "No hagas push" in final


def test_no_usa_github_ni_push_ni_no_verify() -> None:
    texto = SIGUIENTE.read_text(encoding="utf-8")
    for codigo in re.findall(r"`([^`]+)`", texto):
        assert not codigo.startswith(("gh ", "git push")), codigo
        assert not re.search(r"--force|--no-verify|:main\b", codigo), codigo


def test_siguiente_md_no_se_cuenta_en_el_tope_de_la_skill() -> None:
    assert len(SKILL.read_text(encoding="utf-8")) <= 11_000


# ── /validar-spec: los issues de Backlog que cubre la publicación ───────────


def test_validar_spec_da_las_ordenes_para_cerrar_backlog_y_las_lanza_pedro() -> None:
    texto = _texto(VALIDAR)
    assert "Corrige T-05-D1, #M" in texto
    assert "`gh api --method POST" in texto and "issues/M/comments" in texto
    assert "`gh api --method PATCH" in texto and "state=closed" in texto
    assert "Esas órdenes no las ejecutas tú" in texto
