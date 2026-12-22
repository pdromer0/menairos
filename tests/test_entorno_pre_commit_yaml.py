"""El paso ``pre-commit-yaml`` de la capa repo (#192).

``politica`` lee ``.pre-commit-config.yaml`` sin admitir alias de YAML y, si no puede,
retiene todos los PR del proyecto. ``menairos entorno`` lo dice antes, solo en el modo
automático en Actions, y sin escribir nunca. Un ancla sin alias se lee y no es un
hallazgo. Datos sintéticos.
"""

from pathlib import Path

import pytest
import yaml
from ayuda_entorno import estados, foto, paso, proyecto
from doble_sistema import FakeSystem, preparado

from menairos import pr_policy
from menairos.environment import Report, pre_commit_yaml, run_environment

PASO = pre_commit_yaml.NAME
FICHERO = pre_commit_yaml.FILE
WEB = ("base", "typescript-node")
# El alias está en la línea 7 (se cuenta a mano: «repos:» es la 1).
CON_ALIAS = """repos:
  - repo: local
    hooks:
      - id: a
        files: &w ^x/
      - id: b
        files: *w
"""
DOS_ALIAS = CON_ALIAS + "      - id: c\n        files: *w\n"


def _repo(sistema: FakeSystem, raiz: Path, *, check_only: bool = True) -> Report:
    return run_environment(raiz, "repo", check_only=check_only, system=sistema)


def _creado(
    sistema: FakeSystem,
    *,
    plantillas: tuple[str, ...] = ("base", "python-uv"),
    modo: str | None = "automatico",
) -> Path:
    """Un proyecto con la capa repo hecha."""
    raiz = proyecto(sistema, plantillas=plantillas, modo=modo)
    informe = _repo(sistema, raiz, check_only=False)
    assert informe.ok, estados(informe)
    return raiz


def _nombres(informe: Report) -> list[str]:
    return [p.name for p in informe.steps()]


# ── Qué es un alias ─────────────────────────────────────────────────────────


def test_el_alias_se_da_con_su_linea_y_su_nombre() -> None:
    assert pre_commit_yaml.alias_lines(CON_ALIAS) == [(7, "w")]


def test_cada_alias_sale_en_el_orden_de_sus_lineas() -> None:
    assert pre_commit_yaml.alias_lines(DOS_ALIAS) == [(7, "w"), (9, "w")]


@pytest.mark.parametrize(
    "texto",
    [
        "a: &x 1\nb: 2\n",
        "a: 1  # *x\n",
        'a: "*x"\n',
        "a: '*x'\n",
        "a: ^web/|*x\n",
        "# *x\na: 1\n",
        "",
    ],
    ids=[
        "ancla sola",
        "comentario",
        "doble comilla",
        "simple comilla",
        "texto",
        "linea",
        "vacio",
    ],
)
def test_lo_que_no_es_un_alias_no_se_da(texto: str) -> None:
    assert pre_commit_yaml.alias_lines(texto) == []


# ── El paso, sobre el fichero del disco ─────────────────────────────────────


def test_sin_fichero_no_hay_nada_que_leer(tmp_path: Path) -> None:
    assert pre_commit_yaml.pre_commit_yaml_step(tmp_path).state == "ok"


def test_un_fichero_sin_alias_es_ok(tmp_path: Path) -> None:
    (tmp_path / FICHERO).write_text("repos: []\n", encoding="utf-8")
    assert pre_commit_yaml.pre_commit_yaml_step(tmp_path).state == "ok"


def test_un_ancla_sin_alias_es_ok(tmp_path: Path) -> None:
    (tmp_path / FICHERO).write_text("a: &x 1\n", encoding="utf-8")
    assert pre_commit_yaml.pre_commit_yaml_step(tmp_path).state == "ok"


def test_un_alias_es_manual_con_su_linea_y_su_orden(tmp_path: Path) -> None:
    (tmp_path / FICHERO).write_text(DOS_ALIAS, encoding="utf-8")
    hecho = pre_commit_yaml.pre_commit_yaml_step(tmp_path)
    assert (hecho.layer, hecho.name, hecho.state) == ("repo", PASO, "manual")
    assert hecho.lists == {"alias_de_yaml": [f"{FICHERO}:7 «*w»", f"{FICHERO}:9 «*w»"]}
    assert "2 alias de YAML" in hecho.detail
    assert hecho.order == pre_commit_yaml.ORDER_ALIASES
    assert hecho.verifiable


@pytest.mark.parametrize(
    ("contenido", "dice"),
    [
        (b"a: [\n", "no es YAML válido"),
        (b"a: *.ts\n", "no es YAML válido"),
        (b"a: \xff\xfe\n", "no leerá"),
    ],
    ids=["sintaxis", "alias que no es un nombre", "no es utf-8"],
)
def test_un_yaml_que_no_se_lee_es_manual_tambien(
    tmp_path: Path, contenido: bytes, dice: str
) -> None:
    (tmp_path / FICHERO).write_bytes(contenido)
    hecho = pre_commit_yaml.pre_commit_yaml_step(tmp_path)
    assert hecho.state == "manual"
    assert dice in hecho.detail
    assert hecho.order == pre_commit_yaml.ORDER_UNREADABLE


def test_una_carpeta_donde_va_el_fichero_es_manual(tmp_path: Path) -> None:
    (tmp_path / FICHERO).mkdir()
    assert pre_commit_yaml.pre_commit_yaml_step(tmp_path).state == "manual"


def test_el_paso_no_escribe(tmp_path: Path) -> None:
    (tmp_path / FICHERO).write_text(DOS_ALIAS, encoding="utf-8")
    antes = foto(tmp_path)
    pre_commit_yaml.pre_commit_yaml_step(tmp_path)
    assert foto(tmp_path) == antes


# ── Dentro de la capa repo ──────────────────────────────────────────────────


def test_un_proyecto_sin_alias_pasa_el_paso_antes_del_primer_commit(
    tmp_path: Path,
) -> None:
    sistema = preparado(tmp_path)
    raiz = _creado(sistema)
    informe = _repo(sistema, raiz)
    nombres = _nombres(informe)
    assert paso(informe, "repo", PASO).state == "ok"
    assert nombres.index("pre-commit") < nombres.index(PASO)
    assert nombres.index(PASO) < nombres.index("primer commit")


def test_un_alias_del_proyecto_se_avisa_con_comprobar_y_sin_escribir(
    tmp_path: Path,
) -> None:
    sistema = preparado(tmp_path)
    raiz = _creado(sistema)
    (raiz / FICHERO).write_text(CON_ALIAS, encoding="utf-8")
    antes = foto(raiz)
    sistema.calls.clear()
    informe = _repo(sistema, raiz)
    hecho = paso(informe, "repo", PASO)
    assert hecho.state == "manual"
    assert hecho.lists == {"alias_de_yaml": [f"{FICHERO}:7 «*w»"]}
    assert not informe.ok
    assert foto(raiz) == antes
    assert sistema.acting_calls() == []


def test_sin_comprobar_un_fichero_distinto_para_antes_en_plantillas_y_no_se_toca(
    tmp_path: Path,
) -> None:
    sistema = preparado(tmp_path)
    raiz = _creado(sistema)
    (raiz / FICHERO).write_text(CON_ALIAS, encoding="utf-8")
    informe = _repo(sistema, raiz, check_only=False)
    assert paso(informe, "repo", "plantillas").state == "manual"
    assert PASO in informe.layers[0].not_run
    assert (raiz / FICHERO).read_text(encoding="utf-8") == CON_ALIAS


def test_el_alias_viejo_de_la_plantilla_web_se_avisa_y_no_para_npm_ci(
    tmp_path: Path,
) -> None:
    sistema = preparado(tmp_path)
    raiz = _creado(sistema, plantillas=WEB)
    viejo = (raiz / FICHERO).read_text(encoding="utf-8")
    lista = r"^web/|\.(ts|tsx|mts|cts|js|jsx|mjs|cjs)$"
    assert viejo.count(f"files: {lista}") == 2
    viejo = viejo.replace(f"files: {lista}", f"files: &web {lista}", 1)
    viejo = viejo.replace(f"files: {lista}", "files: *web", 1)
    (raiz / FICHERO).write_text(viejo, encoding="utf-8")
    informe = _repo(sistema, raiz)
    nombres = _nombres(informe)
    assert paso(informe, "repo", "npm ci").state == "ok"
    assert nombres[-1] == PASO  # los pasos de antes corrieron; la capa para en este
    linea = viejo.splitlines().index("        files: *web") + 1
    assert paso(informe, "repo", PASO).lists == {
        "alias_de_yaml": [f"{FICHERO}:{linea} «*web»"]
    }


@pytest.mark.parametrize("modo", [None, "manual", "didactico"])
def test_sin_modo_automatico_no_hay_paso(tmp_path: Path, modo: str | None) -> None:
    sistema = preparado(tmp_path)
    raiz = _creado(sistema, modo=modo)
    (raiz / FICHERO).write_text(CON_ALIAS, encoding="utf-8")
    informe = _repo(sistema, raiz)
    assert PASO not in _nombres(informe)
    assert informe.ok


def test_el_automatico_fuera_de_actions_no_tiene_politica(tmp_path: Path) -> None:
    sistema = preparado(tmp_path)
    raiz = _creado(sistema, modo="automatico")
    toml = raiz / "menairos.toml"
    toml.write_text(
        toml.read_text(encoding="utf-8")
        + '\n[entornos]\nautomatico = "tareas-programadas"\n',
        encoding="utf-8",
    )
    (raiz / FICHERO).write_text(CON_ALIAS, encoding="utf-8")
    assert PASO not in _nombres(_repo(sistema, raiz))


@pytest.mark.parametrize(
    "texto",
    [
        CON_ALIAS,
        DOS_ALIAS,
        "a: &x 1\n",
        "a: 1  # *x\n",
        'a: "*x"\n',
        "a: ^web/|*x\n",
        "a: *.ts\n",
        "a: [\n",
        "repos: []\n",
        "",
    ],
)
def test_el_paso_dice_manual_justo_cuando_el_lector_de_politica_no_lee(
    tmp_path: Path, texto: str
) -> None:
    """Paridad con ``_NoAliases`` en lo que el paso comprueba: alias y sintaxis."""
    try:
        yaml.load(texto, Loader=pr_policy._NoAliases)  # pyright: ignore[reportPrivateUsage]
        lee = True
    except yaml.YAMLError:
        lee = False
    (tmp_path / FICHERO).write_text(texto, encoding="utf-8")
    estado = pre_commit_yaml.pre_commit_yaml_step(tmp_path).state
    assert estado == ("ok" if lee else "manual")
