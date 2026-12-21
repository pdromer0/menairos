"""Tests de las plantillas de stack y del contrato común (T-10, hito-0.md 3.3).

La composición se prueba en memoria; los scripts que compone, en
test_scripts_contrato.py, y un proyecto generado de verdad, en
test_stack_generado.py (slow).
"""

import difflib
import json
import re
import tomllib
from collections.abc import Iterable
from importlib.resources.abc import Traversable
from pathlib import Path

import pytest
import yaml
from ayuda_stacks import (
    INSTALACION_NPM,
    INSTALACION_UV,
    JUGUETES,
    RAICES,
    RAIZ,
    configuracion,
    manifiesto_lenguaje,
    partes,
    plantilla,
)

from menairos import stacks, templates
from menairos.schemas import load_document, load_text
from menairos.stacks import Contract, Owner, StackError

CARPETA = RAIZ / "src" / "menairos" / "plantillas" / "stacks"
LAS_QUE_HAY = "base, python-uv, typescript-node"


def _error(funcion, *argumentos, **opciones) -> str:  # type: ignore[no-untyped-def]
    with pytest.raises(StackError) as error:
        funcion(*argumentos, **opciones)
    return str(error.value)


def _base_y(tmp_path: Path) -> tuple[Traversable, ...]:
    """Las raíces con las plantillas del paquete y las creadas en ``tmp_path``."""
    return (stacks.PACKAGE_ROOT, tmp_path)


# ── Las plantillas del paquete ──────────────────────────────────────────────


def test_las_plantillas_del_paquete() -> None:
    assert stacks.available() == ("base", "python-uv", "typescript-node")


@pytest.mark.parametrize("nombre", stacks.available())
def test_cada_plantilla_del_paquete_se_carga(nombre: str) -> None:
    plantilla_cargada = stacks.load(nombre)
    assert plantilla_cargada.name == nombre
    assert plantilla_cargada.version == "1.0.0"


def test_todos_los_ficheros_de_las_plantillas_llevan_el_sufijo() -> None:
    ficheros = [p for p in CARPETA.rglob("*") if p.is_file()]
    assert ficheros
    for fichero in ficheros:
        assert fichero.name == stacks.MANIFEST or fichero.name.endswith(".plantilla"), (
            fichero
        )


def test_las_ordenes_de_python_uv_aparecen_tal_cual_en_sus_partes() -> None:
    """lint, tipos y tests_area son lo que ejecuta la parte N1; lint y tipos, la N3."""
    python = stacks.load("python-uv")
    n1 = python.files["scripts/stack/python-uv/n1.sh"]
    n3 = python.files["scripts/stack/python-uv/n3.sh"]
    tests_area = python.orders["tests_area"].replace("{rutas}", '"${rutas[@]}"')
    for orden in (python.orders["lint"], python.orders["tipos"], tests_area):
        assert f"paso {orden}\n" in n1, orden
    for orden in (python.orders["lint"], python.orders["tipos"]):
        assert f"paso {orden}\n" in n3, orden
    assert python.orders["formato"].replace(" .", " --check .") in n3


def test_denegar_de_base_es_el_deny_de_menairos() -> None:
    ajustes = json.loads((RAIZ / ".claude" / "settings.json").read_text("utf-8"))
    assert list(stacks.load("base").deny) == ajustes["permissions"]["deny"]


def test_preguntar_de_base_es_el_ask_de_menairos() -> None:
    ajustes = json.loads((RAIZ / ".claude" / "settings.json").read_text("utf-8"))
    assert list(stacks.load("base").ask) == ajustes["permissions"]["ask"]


def _casa(reglas: Iterable[str], orden: str) -> bool:
    """Si una regla ``Bash(…)`` casa con la orden, según la documentación.

    code.claude.com/docs/en/permissions, «Wildcard patterns» (2026-11-30): ``*`` es
    cualquier texto, también vacío, y un único ``*`` final tras un espacio casa además
    con la orden sola. Es una simulación: la de verdad se comprobó en la prueba real.
    """
    for regla in reglas:
        patron = regla.removeprefix("Bash(").removesuffix(")")
        assert not patron.endswith(":*"), (
            f"{regla}: ver test_ninguna_regla_acaba_en_dos_puntos"
        )
        if patron.count("*") == 1 and patron.endswith(" *") and orden == patron[:-2]:
            return True
        if re.fullmatch(".*".join(map(re.escape, patron.split("*"))), orden, re.S):
            return True
    return False


@pytest.mark.parametrize(
    ("orden", "permitida"),
    [
        ("menairos cierre 0 --aprobar", False),
        ("menairos cierre 0 --aprobar --json", False),
        ("menairos cierre --aprobar 0", False),
        ("menairos cierre 0 --raiz ../x --aprobar", False),
        ("uv run menairos cierre 0 --aprobar", True),
        ("uv run --project /r menairos cierre 1 --aprobar --json", True),
        ("/home/u/.local/bin/menairos cierre 0 --aprobar", False),
        ("bash -c 'menairos cierre 0 --aprobar'", False),
    ],
)
def test_toda_forma_de_aprobar_el_cierre_pregunta(orden: str, permitida: bool) -> None:
    """También las que otra regla permite: ``ask`` gana a ``allow``."""
    base, python = stacks.load("base"), stacks.load("python-uv")
    assert _casa(base.ask, orden)
    assert _casa((*base.allow, *python.allow), orden) is permitida


@pytest.mark.parametrize(
    "orden",
    ["menairos cierre 0 --seco --json", "menairos cierre 0", "menairos informe 0"],
)
def test_lo_que_no_aprueba_no_pregunta(orden: str) -> None:
    assert not _casa(stacks.load("base").ask, orden)


@pytest.mark.parametrize(
    "orden",
    [
        "gh api --method PUT repos/o/r/pulls/7/merge",
        'gh api -X PUT "repos/o/r/pulls/7/merge" -f merge_method=squash',
        "gh api --method PUT repos/o/r/pulls/7/merge-async",
        "gh api --method POST repos/o/r/merges -f base=main",
        "gh pr merge 7 --squash",
    ],
)
def test_las_demas_fusiones_estan_prohibidas(orden: str) -> None:
    assert _casa(stacks.load("base").deny, orden)


# ── Las etiquetas de la puerta humana (parche 3.1.1) ────────────────────────

ETIQUETAS = ("aprobado-pedro", "necesita-pedro")


@pytest.mark.parametrize("etiqueta", ETIQUETAS)
@pytest.mark.parametrize(
    "orden",
    [
        "gh pr edit 7 --add-label ETIQ",
        "gh pr edit 7 --add-label=ETIQ",
        'gh pr edit 7 --add-label "en-curso,ETIQ"',
        "gh pr edit --remove-label ETIQ",
        "gh pr edit 7 --remove-label ETIQ -R o/r",
        "gh issue edit 9 --add-label ETIQ",
        "gh issue edit 9 9 --remove-label ETIQ",
        'gh api --method POST repos/o/r/issues/7/labels -f "labels[]=ETIQ"',
        'gh api -f "labels[]=ETIQ" repos/o/r/issues/7/labels',
        "gh api -f labels[]=en-curso -f labels[]=ETIQ repos/o/r/issues/7/labels",
        "gh api --method PUT repos/o/r/issues/7/labels -f 'labels[]=ETIQ'",
        "gh api --method DELETE repos/o/r/issues/7/labels/ETIQ",
        "gh api -X delete repos/o/r/issues/7/labels/ETIQ",
        "gh api --method PATCH repos/o/r/issues/7 -f 'labels[]=ETIQ'",
    ],
)
def test_una_sesion_no_pone_ni_quita_las_etiquetas_de_la_puerta(
    orden: str, etiqueta: str
) -> None:
    assert _casa(stacks.load("base").deny, orden.replace("ETIQ", etiqueta))


@pytest.mark.parametrize("etiqueta", ETIQUETAS)
@pytest.mark.parametrize(
    "orden",
    [
        "gh api --method POST repos/o/r/issues/7/comments -f 'body=Pedro quita ETIQ'",
        "gh api --method POST repos/o/r/issues/7/comments -f 'body=labels: ETIQ'",
        'gh api --method POST repos/o/r/pulls -f title=x -f "body=Pone ETIQ con '
        'gh pr edit --add-label ETIQ"',
        "gh api --method POST repos/o/r/pulls -f title=x -F body=@cuerpo.md",
        'gh pr create --title t --body "la etiqueta ETIQ"',
        'gh pr comment 7 --body "falta ETIQ"',
        'gh issue comment 9 --body "quitada ETIQ"',
        'gh pr edit 7 --title "ETIQ" --add-label en-curso',
        "gh pr view 7 --json labels",
        "gh api repos/o/r/issues/7/labels",
    ],
)
def test_lo_que_solo_nombra_las_etiquetas_no_se_deniega(
    orden: str, etiqueta: str
) -> None:
    assert not _casa(stacks.load("base").deny, orden.replace("ETIQ", etiqueta))


@pytest.mark.parametrize(
    "orden",
    [
        "gh pr edit 7 --add-label en-curso",
        "gh pr edit 7 --remove-label en-curso",
        "gh issue edit 9 --add-label en-curso",
        "gh issue edit 9 --remove-label en-curso",
        'gh api --method POST "repos/o/r/issues/7/labels" -f "labels[]=en-curso"',
        "gh api --method PUT repos/o/r/issues/7/labels -f 'labels[]=en-curso'",
        "gh api --method PATCH repos/o/r/issues/7 -f 'labels[]=en-curso'",
    ],
)
def test_poner_o_quitar_en_curso_no_se_deniega(orden: str) -> None:
    assert not _casa(stacks.load("base").deny, orden)


@pytest.mark.parametrize(
    "orden",
    [
        'gh pr edit 7 --body "usa --add-label aprobado-pedro"',
        "gh api repos/o/r/issues/7/labels -q '.[] | select(.name==\"aprobado-pedro\")'",
    ],
)
def test_casos_en_que_la_denegacion_casa_de_mas_y_se_acepta(orden: str) -> None:
    """Pedro los acepta (parche 3.1.1): la regla mira el texto, no la intención."""
    assert _casa(stacks.load("base").deny, orden)


def test_las_reglas_de_las_etiquetas_son_doce_y_las_mismas_en_los_ajustes() -> None:
    reglas = [r for r in stacks.load("base").deny if "label" in r]
    assert len(reglas) == 12
    assert len(stacks.load("base").deny) == 36
    for etiqueta in ETIQUETAS:
        assert sum(etiqueta in r for r in reglas) == 6
    ajustes = json.loads((RAIZ / ".claude" / "settings.json").read_text("utf-8"))
    assert [r for r in ajustes["permissions"]["deny"] if "label" in r] == reglas


def test_las_ordenes_de_las_skills_no_estan_prohibidas() -> None:
    """Las órdenes de GitHub de las skills, tal como están escritas en ellas."""
    ordenes = [
        linea.strip().strip("`")
        for skill in sorted((RAIZ / "plugin" / "skills").glob("*/SKILL.md"))
        for linea in skill.read_text("utf-8").splitlines()
        if linea.strip().strip("`").startswith("gh api ")
    ]
    assert len(ordenes) >= 4
    for orden in ordenes:
        assert not _casa(stacks.load("base").deny, orden), orden


# ── El push (#60) ───────────────────────────────────────────────────────────

PUSH = "git push -u origin refs/heads/RAMA:refs/heads/RAMA"
"""La orden de push de /implementar y /cerrar-hito (un test de cada skill la fija)."""


def _prefijos() -> list[str]:
    """Los prefijos de rama del patrón ``rama`` del esquema de tareas."""
    esquema = json.loads(
        (RAIZ / "src/menairos/esquemas/tareas.schema.json").read_text("utf-8")
    )
    patron = esquema["$defs"]["tarea"]["properties"]["rama"]["pattern"]
    grupo = re.match(r"\^\(\?:([a-z|]+)\)/", patron)
    assert grupo is not None, patron
    return grupo[1].split("|")


def _reglas_de_push(reglas: Iterable[str]) -> list[str]:
    return [r for r in reglas if r.startswith("Bash(git push")]


def test_las_reglas_de_push_son_una_por_prefijo_de_rama() -> None:
    prefijos = _prefijos()
    assert prefijos == ["feat", "fix", "docs", "refactor", "test", "chore", "ci"]
    assert _reglas_de_push(stacks.load("base").allow) == [
        f"Bash(git push -u origin refs/heads/{p}/*:refs/heads/{p}/*)" for p in prefijos
    ]
    assert _reglas_de_push(stacks.load("python-uv").allow) == []


def test_las_reglas_de_push_de_base_son_las_de_menairos() -> None:
    ajustes = json.loads((RAIZ / ".claude" / "settings.json").read_text("utf-8"))
    assert _reglas_de_push(ajustes["permissions"]["allow"]) == _reglas_de_push(
        stacks.load("base").allow
    )


@pytest.mark.parametrize("skill", ["implementar", "cerrar-hito"])
def test_las_skills_usan_la_orden_de_push_que_se_permite(skill: str) -> None:
    texto = (RAIZ / "plugin" / "skills" / skill / "SKILL.md").read_text("utf-8")
    assert f"`{PUSH}`" in texto


def test_el_push_de_la_marca_de_publicada_se_permite() -> None:
    """La de /preparar-entorno (#59): su rama lleva un prefijo que permite una regla."""
    texto = (RAIZ / "plugin" / "skills" / "preparar-entorno" / "SKILL.md").read_text(
        "utf-8"
    )
    rama = "refs/heads/chore/hN-spec-publicada"
    orden = f"git push -u origin {rama}:{rama}"
    assert f"`{orden}`" in texto
    base = stacks.load("base")
    assert _casa(base.allow, orden.replace("hN", "h1"))
    assert not _casa(base.deny, orden.replace("hN", "h1"))


@pytest.mark.parametrize(
    "rama", ["feat/h1-almacen", "fix/parche-3.0.1-cli", "chore/h1-cierre", "ci/a_b"]
)
def test_el_push_de_una_rama_de_tarea_se_permite(rama: str) -> None:
    orden = PUSH.replace("RAMA", rama)
    base = stacks.load("base")
    assert _casa(base.allow, orden)
    assert not _casa(base.deny, orden)


@pytest.mark.parametrize(
    "orden",
    [
        "git push",
        "git push origin feat/x",
        "git push -u origin feat/x",
        "git push -u upstream refs/heads/feat/x:refs/heads/feat/x",
        "git push -u origin refs/heads/claude/x:refs/heads/claude/x",
        "git push -u origin refs/heads/feat/x:refs/heads/main",
        "git push --tags",
    ],
)
def test_otro_push_no_se_permite(orden: str) -> None:
    """Va al clasificador del modo auto, o pregunta: no lo permite ninguna regla."""
    base, python = stacks.load("base"), stacks.load("python-uv")
    assert not _casa((*base.allow, *python.allow), orden)


@pytest.mark.parametrize(
    "orden",
    [
        "git push -u origin refs/heads/feat/x:refs/heads/feat/x --force",
        "git push -u origin refs/heads/feat/x:refs/heads/feat/x main",
        "git push -u origin refs/heads/feat/x:refs/heads/feat/x --no-verify",
    ],
)
def test_un_push_permitido_con_algo_prohibido_sigue_prohibido(orden: str) -> None:
    base = stacks.load("base")
    assert _casa(base.allow, orden) and _casa(base.deny, orden)


def test_ninguna_regla_acaba_en_dos_puntos_y_asterisco() -> None:
    """Un «:*» final no es un comodín como el resto (probado en vivo, 2026-12-03).

    La documentación (permissions, «Wildcard patterns») solo dice que «:*» al final es
    otra forma de escribir un comodín final. En vivo, ``Bash(git push * :*)`` NO denegó
    ``git push --dry-run … :refs/heads/x`` y ``Bash(git push * :**)`` sí. ``_casa`` no
    sabe modelar el «:*» final, y por eso se niega a evaluarlo.
    """
    ajustes = json.loads((RAIZ / ".claude" / "settings.json").read_text("utf-8"))
    reglas = [r for lista in ajustes["permissions"].values() for r in lista]
    for nombre in ("base", "python-uv"):
        plantilla = stacks.load(nombre)
        reglas += [*plantilla.allow, *plantilla.deny, *plantilla.ask]
    assert reglas
    assert [r for r in reglas if r.removesuffix(")").endswith(":*")] == []


RAMA_PERMITIDA = "git push -u origin refs/heads/feat/a:refs/heads/feat/a"


@pytest.mark.parametrize(
    "orden",
    [
        # Varias ramas: la regla permitida lleva «*» en medio y las casa a todas.
        f"{RAMA_PERMITIDA} refs/heads/feat/b:refs/heads/main",
        f"{RAMA_PERMITIDA} refs/heads/feat/b:refs/heads/main "
        "refs/heads/feat/c:refs/heads/feat/c",
        f"{RAMA_PERMITIDA} HEAD:refs/heads/main",
        f"{RAMA_PERMITIDA} :refs/heads/feat/old",
        f"{RAMA_PERMITIDA} --delete refs/heads/feat/old",
        f"{RAMA_PERMITIDA} -d refs/heads/feat/old",
    ],
)
def test_un_push_con_varias_ramas_a_main_o_que_borra_una_queda_denegado(
    orden: str,
) -> None:
    """Las reglas de permitir lo casan, así que solo lo salva una de denegar (#70)."""
    base = stacks.load("base")
    assert _casa(base.allow, orden)
    assert _casa(base.deny, orden)


@pytest.mark.parametrize(
    "orden",
    [
        "git push origin :feat/old",
        "git push origin :refs/heads/feat/old",
        "git push --delete origin feat/old",
        "git push origin feat/old --delete",
        "git push -d origin feat/old",
        "git push origin feat/old -d",
        "git push origin HEAD:refs/heads/main",
        "git push origin refs/heads/feat/a:refs/heads/main",
    ],
)
def test_borrar_una_rama_o_empujar_a_main_esta_denegado_sin_que_lo_permita_nada(
    orden: str,
) -> None:
    base = stacks.load("base")
    assert _casa(base.deny, orden)


@pytest.mark.parametrize(
    "rama",
    ["feat/main-x", "fix/main", "docs/parche-3.0.1", "chore/h1-cierre", "ci/a_d"],
)
def test_las_reglas_nuevas_no_deniegan_el_push_de_una_rama_de_tarea(rama: str) -> None:
    """Ni una rama con «main» o «-d» en su nombre."""
    assert not _casa(stacks.load("base").deny, PUSH.replace("RAMA", rama))


# ── --prune y --mirror (T-02 del H1) ────────────────────────────────────────


def _deny_del_repo() -> list[str]:
    ajustes = json.loads((RAIZ / ".claude" / "settings.json").read_text("utf-8"))
    return ajustes["permissions"]["deny"]


@pytest.mark.parametrize(
    "orden",
    [
        "git push --prune origin feat/a",
        "git push origin --prune",
        "git push origin feat/a --prune",
        "git push --mirror",
        "git push origin --mirror",
        "git push --mirror origin",
        f"{RAMA_PERMITIDA} --prune",
        f"{RAMA_PERMITIDA} --mirror",
        f"{RAMA_PERMITIDA} refs/heads/feat/b:refs/heads/feat/b --mirror",
    ],
)
@pytest.mark.parametrize("donde", ["repo", "plantilla"])
def test_prune_y_mirror_estan_denegados_en_el_repo_y_en_la_plantilla(
    donde: str, orden: str
) -> None:
    """Los dos borran en el remoto ramas que no se nombran (la regla del borrado
    solo ve ``--delete``, ``-d`` y ``:rama``); los permite una regla de permitir."""
    reglas = _deny_del_repo() if donde == "repo" else list(stacks.load("base").deny)
    assert _casa(reglas, orden)


@pytest.mark.parametrize("donde", ["repo", "plantilla"])
def test_prune_y_mirror_tienen_su_regla_y_el_push_de_las_skills_sigue_libre(
    donde: str,
) -> None:
    reglas = _deny_del_repo() if donde == "repo" else list(stacks.load("base").deny)
    assert "Bash(git push *--prune*)" in reglas
    assert "Bash(git push *--mirror*)" in reglas
    assert not _casa(reglas, RAMA_PERMITIDA)


def test_los_dominios_de_documentacion_de_cada_plantilla() -> None:
    """python-uv declara los suyos; base, ninguno (el valor por defecto, T-06)."""
    assert stacks.load("base").doc_domains == ()
    assert stacks.load("python-uv").doc_domains == ("docs.python.org", "docs.astral.sh")
    # Los seis que aprobó Pedro en T-14 (P7): cada uno abre la red de la sesión.
    assert stacks.load("typescript-node").doc_domains == (
        "www.typescriptlang.org",
        "vite.dev",
        "vitest.dev",
        "playwright.dev",
        "biomejs.dev",
        "developer.mozilla.org",
    )


def test_la_instalacion_de_cada_plantilla_del_paquete() -> None:
    """Las de lenguaje la declaran; base no instala nada (T-12 del H2)."""
    assert stacks.load("base").install is None
    assert stacks.load("python-uv").install == stacks.Install(
        "uv", ("pypi.org", "files.pythonhosted.org"), ()
    )
    assert stacks.load("typescript-node").install == stacks.Install(
        "npm", ("registry.npmjs.org",), ("chromium-headless-shell",)
    )


def test_una_plantilla_de_lenguaje_sin_instalacion_es_un_error(tmp_path: Path) -> None:
    plantilla(tmp_path, "x", manifiesto_lenguaje("x", instalacion=""), partes("x"))
    mensaje = _error(stacks.load, "x", (tmp_path,))
    assert mensaje == (
        "«x/plantilla.toml»: instalacion: falta la clave obligatoria «instalacion»"
    )


@pytest.mark.parametrize("clave", ["gestor", "registros", "navegadores"])
def test_la_instalacion_lleva_sus_tres_claves(tmp_path: Path, clave: str) -> None:
    """También la que va vacía: no declarar los navegadores no es decir que no hay."""
    lineas = INSTALACION_UV.splitlines(keepends=True)
    sin = "".join(linea for linea in lineas if not linea.startswith(clave))
    assert sin != INSTALACION_UV
    plantilla(tmp_path, "x", manifiesto_lenguaje("x", instalacion=sin), partes("x"))
    mensaje = _error(stacks.load, "x", (tmp_path,))
    assert f"instalacion.{clave}: falta la clave obligatoria" in mensaje


def test_la_instalacion_con_npm(tmp_path: Path) -> None:
    manifiesto = manifiesto_lenguaje("x", instalacion=INSTALACION_NPM)
    plantilla(tmp_path, "x", manifiesto, partes("x"))
    assert stacks.load("x", (tmp_path,)).install == stacks.Install(
        "npm", ("registry.npmjs.org",), ("chromium-headless-shell", "firefox")
    )


@pytest.mark.parametrize(
    ("gestor", "registros", "navegadores", "error"),
    [
        ("npm", '["pypi.org"]', "[]", "tiene que ser registry.npmjs.org"),
        (
            "npm",
            '["registry.npmjs.org", "pypi.org"]',
            "[]",
            "tiene que ser registry.npmjs.org",
        ),
        ("npm", "[]", "[]", "tiene que ser registry.npmjs.org"),
        (
            "uv",
            '["registry.npmjs.org"]',
            "[]",
            "tiene que ser pypi.org, files.pythonhosted.org",
        ),
        (
            "uv",
            '["pypi.org", "files.pythonhosted.org"]',
            '["firefox"]',
            "instalacion.navegadores solo va con el gestor «npm»",
        ),
    ],
)
def test_los_registros_y_los_navegadores_son_los_del_gestor(
    tmp_path: Path, gestor: str, registros: str, navegadores: str, error: str
) -> None:
    instalacion = (
        f'[instalacion]\ngestor = "{gestor}"\nregistros = {registros}\n'
        f"navegadores = {navegadores}\n"
    )
    manifiesto = manifiesto_lenguaje("x", instalacion=instalacion)
    plantilla(tmp_path, "x", manifiesto, partes("x"))
    assert error in _error(stacks.load, "x", (tmp_path,))


def test_las_versiones_de_los_manifiestos_llevan_su_fecha() -> None:
    for nombre in stacks.available():
        texto = (CARPETA / nombre / stacks.MANIFEST).read_text("utf-8")
        cabecera = texto.split("[herramientas]")[0].rsplit("\n\n", 1)[-1]
        assert "comprobadas" in cabecera.lower() and "2026-" in cabecera, nombre


# ── Manifiestos que no valen ────────────────────────────────────────────────


def test_un_manifiesto_que_no_cumple_el_esquema_es_un_error(tmp_path: Path) -> None:
    plantilla(tmp_path, "mala", '[plantilla]\nnombre = "mala"\n', {})
    mensaje = _error(stacks.load, "mala", (tmp_path,))
    assert "«mala/plantilla.toml»" in mensaje
    assert "falta la clave obligatoria «version»" in mensaje


def test_un_manifiesto_que_no_es_toml_es_un_error(tmp_path: Path) -> None:
    plantilla(tmp_path, "rota", "[plantilla\n", {})
    assert "no se puede leer" in _error(stacks.load, "rota", (tmp_path,))


def test_un_fichero_sin_el_sufijo_es_un_error(tmp_path: Path) -> None:
    plantilla(
        tmp_path, "x", manifiesto_lenguaje("x"), partes("x") | {"README.md": "hola\n"}
    )
    mensaje = _error(stacks.load, "x", (tmp_path,))
    assert "«x/ficheros/README.md» no acaba en «.plantilla»" in mensaje


def test_el_nombre_tiene_que_ser_el_de_su_carpeta(tmp_path: Path) -> None:
    plantilla(tmp_path, "carpeta", manifiesto_lenguaje("otro"), partes("otro"))
    assert "no es el de su carpeta" in _error(stacks.load, "carpeta", (tmp_path,))


def test_una_plantilla_que_se_requiere_a_si_misma_es_un_error(tmp_path: Path) -> None:
    plantilla(tmp_path, "x", manifiesto_lenguaje("x", requiere='["x"]'), partes("x"))
    assert "se requiere a sí misma" in _error(stacks.load, "x", (tmp_path,))


def test_una_plantilla_de_lenguaje_requiere_base(tmp_path: Path) -> None:
    """Si no, podría ir antes que base, y las fusiones cuentan con base primero."""
    plantilla(tmp_path, "x", manifiesto_lenguaje("x", requiere="[]"), partes("x"))
    assert "una plantilla de lenguaje requiere «base»" in _error(
        stacks.load, "x", (tmp_path,)
    )


def test_le_falta_una_parte(tmp_path: Path) -> None:
    ficheros = {"scripts/stack/x/n1.sh.plantilla": "#!/usr/bin/env bash\n"}
    plantilla(tmp_path, "x", manifiesto_lenguaje("x"), ficheros)
    assert "falta el fichero «scripts/stack/x/n3.sh.plantilla»" in _error(
        stacks.load, "x", (tmp_path,)
    )


def test_una_orden_de_otro_tipo_y_un_hueco_que_falta(tmp_path: Path) -> None:
    manifiesto = manifiesto_lenguaje("x").replace(
        'tests_area = "p {rutas}"', 'tests_area = "p"\nn1 = "scripts/n1.sh"'
    )
    plantilla(tmp_path, "x", manifiesto, partes("x"))
    mensaje = _error(stacks.load, "x", (tmp_path,))
    assert "la orden «n1» no es de una plantilla de tipo lenguaje" in mensaje
    assert "la orden «tests_area» tiene que llevar el hueco {rutas}" in mensaje


def test_un_fusionable_sin_regla_o_que_no_esta(tmp_path: Path) -> None:
    manifiesto = manifiesto_lenguaje("x", fusionables='["README.md", "AGENTS.md"]')
    plantilla(tmp_path, "x", manifiesto, partes("x") | {"README.md.plantilla": "x\n"})
    mensaje = _error(stacks.load, "x", (tmp_path,))
    assert "«README.md» no se puede fusionar" in mensaje
    assert "el fusionable «AGENTS.md» no está en ficheros/" in mensaje


def _con_ficheros(tmp_path: Path, extra: str, ficheros: dict[str, str]) -> str:
    """El error de cargar «x» con más claves en [ficheros] y más ficheros."""
    manifiesto = manifiesto_lenguaje("x", fusionables='["AGENTS.md"]') + extra
    todos = partes("x") | {"AGENTS.md.plantilla": "## x\n"} | ficheros
    plantilla(tmp_path, "x", manifiesto, todos)
    return _error(stacks.load, "x", (tmp_path,))


@pytest.mark.parametrize(
    ("ejemplo", "mensaje"),
    [
        ("web/no-esta.ts", "el ejemplo «web/no-esta.ts» no está en ficheros/"),
        (
            "scripts/stack/x/n1.sh",
            "«scripts/stack/x/n1.sh» es del contrato y no puede ser un ejemplo",
        ),
        (
            "scripts/stack/x/n3.sh",
            "«scripts/stack/x/n3.sh» es del contrato y no puede ser un ejemplo",
        ),
        ("AGENTS.md", "«AGENTS.md» es fusionable y no puede ser un ejemplo"),
    ],
    ids=["no-esta", "n1", "n3", "fusionable"],
)
def test_un_ejemplo_que_no_puede_serlo(
    tmp_path: Path, ejemplo: str, mensaje: str
) -> None:
    extra = f'ejemplos = ["{ejemplo}"]\n'
    assert mensaje in _con_ficheros(tmp_path, extra, {})


def test_el_ci_no_puede_ser_un_ejemplo(tmp_path: Path) -> None:
    extra = f'ejemplos = ["{stacks.CI_FILE}"]\n'
    ficheros = {f"{stacks.CI_FILE}.plantilla": "      - name: x\n"}
    mensaje = _con_ficheros(tmp_path, extra, ficheros)
    assert f"«{stacks.CI_FILE}» es del contrato y no puede ser un ejemplo" in mensaje


def test_solo_una_plantilla_de_lenguaje_trae_ejemplos(tmp_path: Path) -> None:
    base = stacks.load("base")
    ficheros = {f"{ruta}.plantilla": texto for ruta, texto in base.files.items()}
    manifiesto = (CARPETA / "base" / stacks.MANIFEST).read_text("utf-8")
    manifiesto = manifiesto.replace(
        "[ficheros]\n", '[ficheros]\nejemplos = ["SECURITY.md"]\n', 1
    )
    plantilla(tmp_path, "base", manifiesto, ficheros)
    assert "solo una plantilla de lenguaje puede traer ejemplos" in _error(
        stacks.load, "base", (tmp_path,)
    )


@pytest.mark.parametrize(
    ("bloqueo", "manifiesto", "ejemplos", "mensaje"),
    [
        (
            "l.json",
            "falta.json",
            "[]",
            "el manifiesto «falta.json» no está en ficheros/",
        ),
        ("falta.json", "m.json", "[]", "el bloqueo «falta.json» no está en ficheros/"),
        (
            "m.json",
            "m.json",
            "[]",
            "el bloqueo «m.json» no puede ser su propio manifiesto",
        ),
        (
            "l.json",
            "m.json",
            '["m.json"]',
            "el manifiesto «m.json» no puede ser un ejemplo ni un fusionable",
        ),
        (
            "AGENTS.md",
            "m.json",
            "[]",
            "el bloqueo «AGENTS.md» no puede ser un ejemplo ni un fusionable",
        ),
    ],
    ids=[
        "sin-manifiesto",
        "sin-bloqueo",
        "el-mismo",
        "manifiesto-ejemplo",
        "fusionable",
    ],
)
def test_un_bloqueo_que_no_puede_serlo(
    tmp_path: Path, bloqueo: str, manifiesto: str, ejemplos: str, mensaje: str
) -> None:
    extra = (
        f"ejemplos = {ejemplos}\n"
        f'bloqueos = [{{ bloqueo = "{bloqueo}", manifiesto = "{manifiesto}" }}]\n'
    )
    ficheros = {"l.json.plantilla": "{}\n", "m.json.plantilla": "{}\n"}
    assert mensaje in _con_ficheros(tmp_path, extra, ficheros)


def test_los_ejemplos_y_el_bloqueo_se_marcan_por_su_ruta_sin_rellenar(
    tmp_path: Path,
) -> None:
    extra = (
        'ejemplos = ["x/{{paquete}}/uno.x"]\n'
        'bloqueos = [{ bloqueo = "x/{{paquete}}.lock", '
        'manifiesto = "x/{{paquete}}.toml" }]\n'
    )
    ficheros = partes("x") | {
        "x/{{paquete}}/uno.x.plantilla": "1\n",
        "x/{{paquete}}/dos.x.plantilla": "2\n",
        "x/{{paquete}}.lock.plantilla": "l\n",
        "x/{{paquete}}.toml.plantilla": "a = 1\n",
    }
    plantilla(tmp_path, "x", manifiesto_lenguaje("x") + extra, ficheros)
    compuestos = stacks.compose(configuracion("base", "x"), _base_y(tmp_path))
    marcados = {
        ruta: (f.example_of, f.lock_for)
        for ruta, f in compuestos.items()
        if f.example_of or f.lock_for
    }
    assert marcados == {
        "x/demo_proyecto/uno.x": ("x", None),
        "x/demo_proyecto.lock": (None, "x/demo_proyecto.toml"),
    }


@pytest.mark.parametrize(
    "generado",
    [
        ".claude/settings.json",
        "scripts/stack/plantillas.txt",
        "scripts/entorno-nube.sh",
        ".github/pull_request_template.md",
        ".github/ISSUE_TEMPLATE/tarea.md",
        ".github/ISSUE_TEMPLATE/bug.md",
        ".github/ISSUE_TEMPLATE/idea.md",
        ".github/ISSUE_TEMPLATE/config.yml",
    ],
)
def test_una_plantilla_no_puede_traer_lo_que_genera_menairos(
    tmp_path: Path, generado: str
) -> None:
    ficheros = partes("x") | {f"{generado}.plantilla": "{}\n"}
    plantilla(tmp_path, "x", manifiesto_lenguaje("x"), ficheros)
    assert f"trae «{generado}», que genera menairos" in _error(
        stacks.load, "x", (tmp_path,)
    )


def _base_propia(tmp_path: Path, ci: str) -> None:
    base = stacks.load("base")
    ficheros = {f"{ruta}.plantilla": texto for ruta, texto in base.files.items()}
    ficheros[f"{stacks.CI_FILE}.plantilla"] = ci
    manifiesto = (CARPETA / "base" / stacks.MANIFEST).read_text("utf-8")
    plantilla(tmp_path, "base", manifiesto, ficheros)


@pytest.mark.parametrize(
    "ci",
    [
        "jobs: {}\n",
        f"{stacks.CI_MARKER}\n\n{stacks.CI_MARKER}\n\n",
        f"{stacks.CI_MARKER}\n      - name: N3\n",
    ],
    ids=["sin-marcador", "dos-marcadores", "sin-linea-en-blanco"],
)
def test_el_marcador_del_ci_de_base(tmp_path: Path, ci: str) -> None:
    _base_propia(tmp_path, ci)
    assert "línea marcador" in _error(stacks.load, "base", (tmp_path,))


def test_una_plantilla_de_lenguaje_no_lleva_el_marcador(tmp_path: Path) -> None:
    ficheros = partes("x") | {
        f"{stacks.CI_FILE}.plantilla": f"{stacks.CI_MARKER}\n",
    }
    manifiesto = manifiesto_lenguaje("x", fusionables=f'["{stacks.CI_FILE}"]')
    plantilla(tmp_path, "x", manifiesto, ficheros)
    assert "lleva la línea marcador, que es de base" in _error(
        stacks.load, "x", (tmp_path,)
    )


def test_solo_base_puede_ser_de_tipo_base(tmp_path: Path) -> None:
    manifiesto = (CARPETA / "base" / stacks.MANIFEST).read_text("utf-8")
    base = stacks.load("base")
    ficheros = {f"{ruta}.plantilla": texto for ruta, texto in base.files.items()}
    plantilla(tmp_path, "otra", manifiesto.replace('"base"', '"otra"', 1), ficheros)
    assert "solo la plantilla «base» puede ser de tipo base" in _error(
        stacks.load, "otra", (tmp_path,)
    )


def test_el_mismo_nombre_en_dos_raices_es_un_error(tmp_path: Path) -> None:
    plantilla(tmp_path, "base", "", {})
    assert "«base» está repetida" in _error(stacks.available, _base_y(tmp_path))


def test_una_plantilla_que_no_existe() -> None:
    mensaje = _error(stacks.load, "rust")
    assert mensaje == f"la plantilla «rust» no existe; las que hay: {LAS_QUE_HAY}"


# ── Orden y stack ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("escritas", "aplicadas"),
    [
        (["python-uv", "base"], ["base", "python-uv"]),
        (["base", "python-uv"], ["base", "python-uv"]),
        (["juguete", "base", "python-uv"], ["base", "juguete", "python-uv"]),
        (["base", "python-uv", "juguete"], ["base", "python-uv", "juguete"]),
    ],
)
def test_el_orden_respeta_requiere(escritas: list[str], aplicadas: list[str]) -> None:
    orden = stacks.resolve({"stack": {"plantillas": escritas}}, RAICES)
    assert [t.name for t in orden] == aplicadas


def test_una_plantilla_del_stack_que_no_existe() -> None:
    mensaje = _error(stacks.resolve, {"stack": {"plantillas": ["base", "rust", "go"]}})
    assert mensaje.splitlines() == [
        f"la plantilla «rust» no existe; las que hay: {LAS_QUE_HAY}",
        f"la plantilla «go» no existe; las que hay: {LAS_QUE_HAY}",
    ]


def test_un_requiere_que_no_esta_en_el_stack(tmp_path: Path) -> None:
    plantilla(
        tmp_path, "x", manifiesto_lenguaje("x", requiere='["base", "y"]'), partes("x")
    )
    mensaje = _error(
        stacks.resolve, {"stack": {"plantillas": ["base", "x"]}}, _base_y(tmp_path)
    )
    assert mensaje == "«x» requiere «y», que no está en stack.plantillas"


def test_un_ciclo_de_requiere_es_un_error(tmp_path: Path) -> None:
    plantilla(
        tmp_path, "a", manifiesto_lenguaje("a", requiere='["base", "b"]'), partes("a")
    )
    plantilla(
        tmp_path,
        "b",
        manifiesto_lenguaje(
            "b", requiere='["base", "a"]', extensiones='[".b"]', carpetas="[]"
        ),
        partes("b"),
    )
    mensaje = _error(
        stacks.resolve, {"stack": {"plantillas": ["base", "a", "b"]}}, _base_y(tmp_path)
    )
    assert mensaje == "las plantillas se requieren en ciclo: a → b"


def test_solo_base_es_un_error() -> None:
    mensaje = _error(stacks.resolve, {"stack": {"plantillas": ["base"]}})
    assert "no tiene ninguna plantilla de lenguaje" in mensaje


def test_dos_plantillas_no_comparten_extension_ni_carpeta(tmp_path: Path) -> None:
    plantilla(
        tmp_path,
        "x",
        manifiesto_lenguaje("x", extensiones='[".py"]', carpetas='["tests/unit/"]'),
        partes("x"),
    )
    mensaje = _error(
        stacks.resolve,
        {"stack": {"plantillas": ["base", "python-uv", "x"]}},
        _base_y(tmp_path),
    )
    assert mensaje.splitlines() == [
        "la extensión «.py» es de «python-uv» y de «x»",
        "las carpetas «tests/» de «python-uv» y «tests/unit/» de «x» se solapan",
    ]


# ── Composición ─────────────────────────────────────────────────────────────


def _compuesto(*nombres: str, **opciones: str) -> dict[str, stacks.StackFile]:
    return stacks.compose(configuracion(*nombres, **opciones), RAICES)


def test_la_composicion_de_base_y_python_uv() -> None:
    ficheros = _compuesto("base", "python-uv")
    assert sorted(ficheros) == [
        ".claude/settings.json",
        ".github/ISSUE_TEMPLATE/bug.md",
        ".github/ISSUE_TEMPLATE/config.yml",
        ".github/ISSUE_TEMPLATE/idea.md",
        ".github/ISSUE_TEMPLATE/tarea.md",
        ".github/pull_request_template.md",
        ".github/workflows/ci.yml",
        ".gitignore",
        ".pre-commit-config.yaml",
        ".python-version",
        "AGENTS.md",
        "CLAUDE.md",
        "SECURITY.md",
        "pyproject.toml",
        "scripts/entorno-nube.sh",
        "scripts/n1.sh",
        "scripts/n2.sh",
        "scripts/n3.sh",
        "scripts/stack/plantillas.txt",
        "scripts/stack/python-uv/n1.sh",
        "scripts/stack/python-uv/n3.sh",
        "src/demo_proyecto/__init__.py",
        "tests/test_humo.py",
    ]
    assert tomllib.loads(ficheros["pyproject.toml"].text)["project"]["name"] == (
        "demo-proyecto"
    )
    assert "import demo_proyecto\n" in ficheros["tests/test_humo.py"].text
    assert "ejemplo/proyecto/security" in ficheros["SECURITY.md"].text
    restos = [
        r for r, f in ficheros.items() if "{{" in f.text.replace("${{ github.", "")
    ]
    assert restos == []


def test_el_ci_generado_es_de_solo_lectura_y_sin_secretos() -> None:
    """T-08: ci corre en pull_request con el código de la rama del PR.

    Así que no puede tener token de escritura ni secretos. Una rama de la App
    tampoco puede cambiar este fichero: la App no tiene el permiso
    ``workflows`` (verificado por Pedro, anexo de T-08).
    """
    texto = _compuesto("base", "python-uv")[".github/workflows/ci.yml"].text
    flujo = yaml.safe_load(texto.replace("$\\{{", "${{"))
    assert flujo["permissions"] == {"contents": "read"}
    assert set(flujo[True]) == {"pull_request", "push"}  # «on:» es True en YAML 1.1
    for trabajo in flujo["jobs"].values():
        assert "permissions" not in trabajo
        assert "secrets" not in trabajo
    assert "secrets." not in texto
    assert "pull_request_target" not in texto
    assert "write" not in texto
    for parte in CARPETA.glob("*/ficheros/.github/workflows/*.plantilla"):
        crudo = parte.read_text(encoding="utf-8")
        assert "secrets." not in crudo, parte
        assert "write" not in crudo, parte


def test_las_plantillas_de_pr_e_issue_son_las_de_documentos() -> None:
    """#57: se copian tal cual de plantillas/docs/, la única copia del paquete."""
    ficheros = _compuesto("base", "python-uv")
    for ruta, nombre in stacks.GITHUB_TEMPLATES.items():
        assert ficheros[ruta].text == templates.read(nombre), ruta
        assert not ficheros[ruta].executable


def test_los_sh_salen_ejecutables() -> None:
    ficheros = _compuesto("base", "python-uv")
    ejecutables = sorted(r for r, f in ficheros.items() if f.executable)
    assert ejecutables == [
        "scripts/entorno-nube.sh",
        "scripts/n1.sh",
        "scripts/n2.sh",
        "scripts/n3.sh",
        "scripts/stack/python-uv/n1.sh",
        "scripts/stack/python-uv/n3.sh",
    ]


def test_github_ref_sale_intacto_en_el_ci() -> None:
    ci = _compuesto("base", "python-uv")[stacks.CI_FILE].text
    assert "group: ci-${{ github.ref }}\n" in ci


def test_la_composicion_con_dos_plantillas_de_lenguaje() -> None:
    """El ejemplo de dos plantillas del plan, texto a texto."""
    ficheros = _compuesto("base", "python-uv", "juguete")
    assert ficheros["scripts/stack/plantillas.txt"].text.splitlines()[-2:] == [
        "python-uv .py .pyi src/ tests/",
        "juguete .jug juguete/",
    ]
    assert ficheros[".gitignore"].text == (
        ".cache/\n.env\n\n"
        ".venv/\n__pycache__/\n*.pyc\n.pytest_cache/\n.ruff_cache/\ndist/\nbuild/\n"
        "*.egg-info/\n\n*.jug.tmp\n"
    )
    ci = ficheros[stacks.CI_FILE].text
    pasos = yaml.safe_load(ci)["jobs"]["ci"]["steps"]
    assert [p["name"] for p in pasos] == [
        "Checkout",
        "Setup uv",
        "Sync dependencies",
        "Juguete",
        "N3",
    ]
    assert "        run: uv sync --frozen\n\n      - name: Juguete\n" in ci
    agentes = ficheros["AGENTS.md"].text
    assert agentes.index("## Python (python-uv)") < agentes.index("## Juguete")
    assert "\n\n## Juguete\n\n- Los ficheros `.jug` de demo-proyecto" in agentes
    assert agentes.endswith("son del juguete.\n")
    assert "scripts/stack/juguete/n1.sh" in ficheros


def test_el_pre_commit_fusionado_tiene_los_hooks_de_todas() -> None:
    texto = _compuesto("base", "python-uv", "juguete")[".pre-commit-config.yaml"].text
    repos = load_text(texto, ".yaml")["repos"]
    ids = [hook["id"] for repo in repos for hook in repo["hooks"]]
    assert ids == [
        "end-of-file-fixer",
        "trailing-whitespace",
        "check-yaml",
        "check-toml",
        "gitleaks",
        "ruff-format",
        "ruff-check",
        "pyright",
        "juguete",
    ]
    assert texto.count("repos:") == 1
    assert "\n\n  - repo: local\n    hooks:\n      - id: juguete\n" in texto


def test_el_marcador_del_ci_nunca_queda() -> None:
    """Sin pasos de lenguaje (juguete2 no trae CI), el marcador desaparece entero."""
    ci = _compuesto("base", "juguete2")[stacks.CI_FILE].text
    assert stacks.CI_MARKER.strip() not in ci
    assert "persist-credentials: false\n\n      - name: N3\n" in ci


def test_dos_plantillas_con_el_mismo_fichero_no_fusionable_es_un_error(
    tmp_path: Path,
) -> None:
    plantilla(
        tmp_path,
        "x",
        manifiesto_lenguaje("x"),
        partes("x") | {"SECURITY.md.plantilla": "otra\n"},
    )
    mensaje = _error(stacks.compose, configuracion("base", "x"), _base_y(tmp_path))
    assert mensaje == "«SECURITY.md» lo traen «base» y «x», y no es fusionable"


def test_un_fusionable_que_solo_declara_una_de_las_dos(tmp_path: Path) -> None:
    plantilla(
        tmp_path,
        "x",
        manifiesto_lenguaje("x"),
        partes("x") | {"AGENTS.md.plantilla": "## X\n"},
    )
    mensaje = _error(stacks.compose, configuracion("base", "x"), _base_y(tmp_path))
    assert mensaje == "«AGENTS.md» lo traen «base» y «x», y no es fusionable"


def test_dos_rutas_que_coinciden_despues_de_rellenar(tmp_path: Path) -> None:
    ficheros = partes("x") | {"src/demo_proyecto/__init__.py.plantilla": "x = 1\n"}
    plantilla(tmp_path, "x", manifiesto_lenguaje("x"), ficheros)
    mensaje = _error(
        stacks.compose,
        configuracion("base", "python-uv", "x"),
        _base_y(tmp_path),
    )
    assert (
        mensaje
        == "«src/demo_proyecto/__init__.py» lo traen «python-uv» y «x», y no es "
        "fusionable"
    )


def test_un_hueco_que_no_existe_sale_con_su_plantilla(tmp_path: Path) -> None:
    ficheros = partes("x") | {"x/a.txt.plantilla": "{{proyecto.nombr}}\n"}
    plantilla(tmp_path, "x", manifiesto_lenguaje("x"), ficheros)
    mensaje = _error(stacks.compose, configuracion("base", "x"), _base_y(tmp_path))
    assert mensaje.startswith("«x/x/a.txt», línea 1: la clave «proyecto.nombr»")


def test_un_menairos_toml_no_valido_es_un_error() -> None:
    configuracion_mala = configuracion("base", "python-uv")
    configuracion_mala["modo"] = {"defecto": "rapido"}
    assert "menairos.toml no es válido: modo.defecto" in _error(
        stacks.compose, configuracion_mala
    )


def test_un_yaml_compuesto_que_no_se_lee_es_un_error(tmp_path: Path) -> None:
    ficheros = partes("x") | {"x/a.yaml.plantilla": "a: 1\na: 2\n"}
    plantilla(tmp_path, "x", manifiesto_lenguaje("x"), ficheros)
    mensaje = _error(stacks.compose, configuracion("base", "x"), _base_y(tmp_path))
    assert mensaje.startswith("«x/a.yaml» compuesto no es válido: clave repetida")


# ── {{paquete}} ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("nombre", "paquete"),
    [("menairos", "menairos"), ("Mi-Proyecto", "mi_proyecto"), ("api-v2", "api_v2")],
)
def test_el_paquete_sale_del_nombre(nombre: str, paquete: str) -> None:
    assert stacks.package_name(nombre) == (paquete, None)


@pytest.mark.parametrize(
    ("nombre", "motivo"),
    [
        ("mi proyecto", "no sirve de nombre de paquete"),
        ("mi.proyecto", "no sirve de nombre de paquete"),
        ("2048", "no sirve de nombre de paquete"),
        ("año", "no sirve de nombre de paquete"),
        ("x-", "no sirve de nombre de paquete"),
        ("a--b", "no sirve de nombre de paquete"),
        ("_x", "no sirve de nombre de paquete"),
        ("K", "no sirve de nombre de paquete"),
        ("class", "palabra reservada"),
        ("json", "biblioteca estándar"),
        ("Os", "biblioteca estándar"),
    ],
)
def test_un_nombre_que_no_da_paquete_es_un_error(nombre: str, motivo: str) -> None:
    _, problema = stacks.package_name(nombre)
    assert problema is not None and motivo in problema
    assert motivo in _error(
        stacks.compose, configuracion("base", "python-uv", nombre=nombre)
    )


def test_un_nombre_sin_paquete_vale_si_ninguna_plantilla_usa_el_hueco() -> None:
    ficheros = _compuesto("base", "juguete", nombre="mi proyecto")
    assert "de mi proyecto son del juguete" in ficheros["AGENTS.md"].text


# ── .claude/settings.json ───────────────────────────────────────────────────


def _ajustes(**opciones: str) -> dict[str, object]:
    texto = _compuesto("base", "python-uv", "juguete", **opciones)[
        stacks.SETTINGS_FILE
    ].text
    assert texto.endswith("}\n")
    return json.loads(texto)


def test_los_ajustes_son_iguales_en_los_tres_modos() -> None:
    """En el H0 el modo no cambia el fichero (P2): es uno por repo."""
    manual = _ajustes(modo="manual")
    assert _ajustes(modo="didactico") == manual == _ajustes(modo="automatico")


def test_los_ajustes_unen_las_reglas_de_cada_plantilla_sin_repetir() -> None:
    permisos = _ajustes()["permissions"]
    assert isinstance(permisos, dict)
    assert permisos["ask"] == ["Bash(*menairos cierre *--aprobar*)"]
    assert permisos["allow"][-4:] == [
        "Bash(git push -u origin refs/heads/ci/*:refs/heads/ci/*)",
        "Bash(uv run *)",
        "Bash(uv sync *)",
        "Bash(juguete *)",
    ]
    assert permisos["allow"].count("Bash(git status *)") == 1
    assert "Bash(gh pr merge *)" in permisos["deny"]


def test_el_marketplace_se_fija_a_la_version() -> None:
    ajustes = _ajustes(version="3.1.0")
    assert ajustes["extraKnownMarketplaces"] == {
        "menairos": {
            "source": {"source": "github", "repo": "pdromer0/menairos", "ref": "v3.1.0"}
        }
    }
    assert ajustes["enabledPlugins"] == {"menairos@menairos": True}


def test_una_prerelease_va_sin_ref() -> None:
    """3.0.0-dev no tiene etiqueta todavía: sigue la rama por defecto (T-04)."""
    fuente = _ajustes(version="3.0.0-dev")["extraKnownMarketplaces"]
    assert fuente == {
        "menairos": {"source": {"source": "github", "repo": "pdromer0/menairos"}}
    }


# ── Equivalencia con los ficheros de Menairos (decisión 1 de Pedro) ─────────

COMPARADOS = (
    "scripts/n1.sh",
    "scripts/n2.sh",
    "scripts/n3.sh",
    "scripts/stack/plantillas.txt",
    "scripts/stack/python-uv/n1.sh",
    "scripts/stack/python-uv/n3.sh",
    ".github/workflows/ci.yml",
    ".pre-commit-config.yaml",
    ".github/pull_request_template.md",
    ".github/ISSUE_TEMPLATE/tarea.md",
    ".github/ISSUE_TEMPLATE/bug.md",
    ".github/ISSUE_TEMPLATE/idea.md",
    ".github/ISSUE_TEMPLATE/config.yml",
)

# Lo que el repo de Menairos tiene («+») y la composición no, o al revés («-»).
# Una diferencia que no esté aquí pone el CI en rojo, y una de aquí que ya no
# exista, también.
DIFERENCIAS = {
    (
        "scripts/n3.sh",
        "+",
        "# En Menairos, la N3 valida también la especificación del propio repo.",
    ),
    ("scripts/n3.sh", "+", "paso spec uv run --frozen menairos spec validar"),
    (
        ".pre-commit-config.yaml",
        "+",
        "        # Esta plantilla solo es YAML una vez rellena "
        "(hito: {{hito.numero}}): la comprueban los tests.",
    ),
    (
        ".pre-commit-config.yaml",
        "+",
        r"        exclude: ^src/menairos/plantillas/docs/hito-N\.tareas\.yaml$",
    ),
}


def _diferencias(ruta: str, repo: str, compuesto: str) -> set[tuple[str, str, str]]:
    a, b = repo.splitlines(), compuesto.splitlines()
    encontradas: set[tuple[str, str, str]] = set()
    matcher = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    for etiqueta, i1, i2, j1, j2 in matcher.get_opcodes():
        if etiqueta != "equal":
            encontradas |= {(ruta, "+", linea) for linea in a[i1:i2]}
            encontradas |= {(ruta, "-", linea) for linea in b[j1:j2]}
    if repo.endswith("\n") != compuesto.endswith("\n"):
        encontradas.add((ruta, "+" if repo.endswith("\n") else "-", "(salto final)"))
    return encontradas


def test_la_composicion_de_menairos_es_la_del_repo() -> None:
    """base + python-uv con el menairos.toml del repo dan sus scripts, CI, hooks y
    plantillas de PR e issue (#57)."""
    configuracion_repo = load_document(RAIZ / "menairos.toml")
    ficheros = stacks.compose(configuracion_repo)
    encontradas: set[tuple[str, str, str]] = set()
    for ruta in COMPARADOS:
        repo = (RAIZ / ruta).read_text(encoding="utf-8")
        encontradas |= _diferencias(ruta, repo, ficheros[ruta].text)
    assert encontradas == DIFERENCIAS


@pytest.mark.parametrize("ruta", [r for r in COMPARADOS if r.endswith(".sh")])
def test_los_scripts_de_menairos_son_ejecutables(ruta: str) -> None:
    assert (RAIZ / ruta).stat().st_mode & 0o111


# ── El contrato ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("ruta", "extension"),
    [
        ("a.py", ".py"),
        ("a.b.py", ".py"),
        ("tests/x/a.py", ".py"),
        (".py", ""),
        ("..py", ""),
        (".bashrc.py", ".py"),
        ("x.", ""),
        ("tests", ""),
        ("dir.d/fichero", ""),
    ],
)
def test_la_extension_de_una_ruta(ruta: str, extension: str) -> None:
    assert stacks.extension(ruta) == extension


def _contrato(tmp_path: Path | None = None) -> Contract:
    return stacks.contract(
        configuracion("base", "python-uv", "juguete"), tmp_path, RAICES
    )


# (ruta, plantilla dueña): los mismos casos los reparte scripts/n1.sh en
# test_scripts_contrato.py (test diferencial).
DUENAS = [
    ("tests/test_a.py", "python-uv"),
    ("./tests/test_a.py", "python-uv"),
    ("tests", "python-uv"),
    ("tests/", "python-uv"),
    ("tests/data/x.json", "python-uv"),
    ("tests/c.jug", "juguete"),
    ("juguete/b.jug", "juguete"),
    ("juguete/x.py", "python-uv"),
    ("juguete", "juguete"),
    ("a.b.py", "python-uv"),
    ("tests/con espacio.py", "python-uv"),
    ("src/paquete/m.pyi", "python-uv"),
    ("x/.py", None),
    ("docs/x.md", None),
    ("testsx/a.txt", None),
    ("pyproject.toml", None),
]


@pytest.mark.parametrize(("ruta", "duena"), DUENAS)
def test_la_duena_de_una_ruta(ruta: str, duena: str | None) -> None:
    owner = _contrato().owner(ruta)
    assert (owner.name if owner else None) == duena


def test_la_extension_gana_a_la_carpeta() -> None:
    owner = _contrato().owner("tests/c.jug")
    assert owner is not None and owner.name == "juguete"


def test_owner_con_ruta_absoluta(tmp_path: Path) -> None:
    contrato = Contract([Owner("python-uv", (".py",), ("tests/",), {})], tmp_path)
    owner = contrato.owner(tmp_path / "tests" / "data" / "x.txt")
    assert owner is not None and owner.name == "python-uv"
    assert contrato.relative(tmp_path / "src" / ".." / "a.py") == "a.py"


@pytest.mark.parametrize("ruta", ["../fuera.py", "/etc/passwd", "tests/../../x.py"])
def test_una_ruta_fuera_del_repo_es_un_error(tmp_path: Path, ruta: str) -> None:
    contrato = Contract([], tmp_path)
    assert "está fuera del repo" in _error(contrato.owner, ruta)


def test_el_formato_se_elige_por_extension() -> None:
    contrato = _contrato()
    assert contrato.format_command("src/a b.py") == (
        "uv run --frozen ruff format 'src/a b.py'"
    )
    assert contrato.format_command("tests/c.jug") == "juguete-formato tests/c.jug"
    assert contrato.format_command("tests/data/x.json") is None
    assert contrato.format_command("docs/x.md") is None


def test_las_plantillas_de_los_ficheros_tocados() -> None:
    contrato = _contrato()
    tocados = ["docs/x.md", "juguete/b.jug", "pyproject.toml", "src/a.py"]
    assert contrato.templates_for(tocados) == ("python-uv", "juguete")
    assert contrato.templates_for(["docs/x.md"]) == ()


def test_las_ordenes_de_tests_de_unas_rutas() -> None:
    ordenes = _contrato().tests_commands(["tests/c.jug", "tests/a b.py", "tests"])
    assert ordenes == [
        ("python-uv", "uv run --frozen pytest -m \"not slow\" 'tests/a b.py' tests"),
        ("juguete", "scripts/stack/juguete/n1.sh tests/c.jug"),
    ]


def test_una_ruta_de_tests_sin_duena_es_un_error() -> None:
    mensaje = _error(_contrato().tests_commands, ["tests/a.py", "docs/x.md"])
    assert mensaje == "la ruta «docs/x.md» no es de ninguna plantilla"


def test_con_la_raiz_la_propiedad_sale_de_plantillas_txt(tmp_path: Path) -> None:
    lista = tmp_path / stacks.OWNERSHIP_FILE
    lista.parent.mkdir(parents=True)
    lista.write_text("# comentario\npython-uv .py\njuguete .jug tests/\n", "utf-8")
    contrato = _contrato(tmp_path)
    owner = contrato.owner("tests/data/x.json")
    assert owner is not None and owner.name == "juguete"
    assert contrato.owners[0].orders["lint"] == "uv run --frozen ruff check ."


def test_plantillas_txt_con_una_plantilla_que_no_es_del_stack(tmp_path: Path) -> None:
    lista = tmp_path / stacks.OWNERSHIP_FILE
    lista.parent.mkdir(parents=True)
    lista.write_text("rust .rs\n", "utf-8")
    assert "nombra «rust»" in _error(_contrato, tmp_path)


def test_plantillas_txt_sin_una_plantilla_del_stack(tmp_path: Path) -> None:
    lista = tmp_path / stacks.OWNERSHIP_FILE
    lista.parent.mkdir(parents=True)
    lista.write_text("python-uv .py\n", "utf-8")
    assert "no tiene la línea de «juguete»" in _error(_contrato, tmp_path)


def test_sin_plantillas_txt_es_un_error(tmp_path: Path) -> None:
    assert "no se puede leer" in _error(_contrato, tmp_path)


def test_el_contrato_de_menairos() -> None:
    contrato = stacks.contract(load_document(RAIZ / "menairos.toml"), RAIZ)
    assert [o.name for o in contrato.owners] == ["python-uv"]
    assert contrato.format_command(RAIZ / "src" / "menairos" / "stacks.py") == (
        "uv run --frozen ruff format src/menairos/stacks.py"
    )


def test_los_juguetes_solo_viven_en_los_tests() -> None:
    assert set(stacks.available((JUGUETES,))) == {"juguete", "juguete2"}
    assert not set(stacks.available()) & {"juguete", "juguete2"}
