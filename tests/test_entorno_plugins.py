"""El paso «plugins de terceros» de la capa repo (T-13 del H2).

Git va por un doble (solo responde a ``git show origin/main:menairos.toml``) y la
descarga, por una función inyectada: aquí se prueba qué dice el paso y qué
escribe, no git (eso está en test_terceros.py).
"""

import json
from dataclasses import dataclass
from pathlib import Path

import pytest

from menairos import stacks, third_party
from menairos.environment.plugins import plugins_step, toml_block, wanted
from menairos.third_party import Contents, File, Plugin, Unobtainable

COMMIT = "c9308d8f85c0dd11919e9c9620743e5246980241"
OTRO = "c82f95bc9d46711013adb11f692bcd915f559ce0"
CABECERA = """[menairos]
version = "3.2.0"

[proyecto]
nombre = "p"
repo = "dueno/p"

[stack]
plantillas = ["base"]
"""


def _entrada(nombre: str, modos: list[str], **mas: str) -> dict[str, object]:
    return {
        "nombre": nombre,
        "repo": "dueno/plugins",
        "commit": COMMIT,
        "ruta": f"plugins/{nombre}",
        "modos": modos,
        **mas,
    }


def _toml(*entradas: dict[str, object]) -> str:
    bloques = []
    for e in entradas:
        lineas = ["[[plugins_terceros]]"]
        for clave, valor in e.items():
            lineas.append(f"{clave} = {json.dumps(valor)}")
        bloques.append("\n".join(lineas))
    return CABECERA + "\n" + "\n\n".join(bloques) + "\n"


@dataclass
class _Hecho:
    code: int
    out: str = ""


def _git(main: str | None):
    llamadas: list[tuple[str, ...]] = []

    def git(*args: str) -> _Hecho:
        llamadas.append(args)
        if args[0] == "rev-parse":
            return _Hecho(1) if main is None else _Hecho(0, "abc\n")
        assert args == ("show", "origin/main:menairos.toml")
        return _Hecho(0, main or "")

    return git, llamadas


def _obtener(estados: dict[str, tuple[dict[str, File], Contents] | Unobtainable]):
    vistos: list[str] = []

    def obtener(plugin: Plugin) -> tuple[dict[str, File], Contents] | Unobtainable:
        vistos.append(plugin.name)
        return estados[plugin.name]

    return obtener, vistos


def _manif(nombre: str) -> dict[str, File]:
    return {third_party.PLUGIN_MANIFEST: File(json.dumps({"name": nombre}).encode())}


LIMPIO = Contents((), (), ())


def _config(*entradas: dict[str, object]) -> dict[str, object]:
    return {"plugins_terceros": list(entradas)}


def _cache(casa: Path) -> Path:
    return third_party.cache_root(casa)


def test_sin_plugins_ni_recomendaciones_no_hay_paso() -> None:
    assert not wanted({}, ())
    assert not wanted({"plugins_terceros": []}, ())
    assert wanted(_config(_entrada("x", ["manual"])), ())


def test_los_admitidos_de_local_se_copian_y_la_segunda_vez_no_se_bajan(
    tmp_path: Path,
) -> None:
    entradas = (_entrada("diseno", ["automatico", "manual"]),)
    git, _ = _git(_toml(*entradas))
    obtener, vistos = _obtener({"diseno": (_manif("diseno"), LIMPIO)})
    paso = plugins_step(git, tmp_path, False, _config(*entradas), (), obtener)
    assert (paso.state, paso.detail) == (
        "hecho",
        "1 plugins admitidos; copiados: diseno",
    )
    assert paso.lists == {
        "plugins_terceros": [
            f"diseno (dueno/plugins@{COMMIT} (plugins/diseno)): solo conocimiento; "
            "automatico: carga, manual: carga"
        ]
    }
    assert paso.warnings == []
    [copia] = _cache(tmp_path).iterdir()
    assert copia.name.startswith("diseno-")
    obtener, vistos = _obtener({})
    segundo = plugins_step(git, tmp_path, False, _config(*entradas), (), obtener)
    assert (segundo.state, vistos) == ("ok", [])


def test_con_comprobar_no_escribe_y_dice_lo_que_traen(tmp_path: Path) -> None:
    entradas = (
        _entrada("diseno", ["manual"]),
        _entrada("lsp", ["manual"], codigo_revisado=COMMIT),
        _entrada("sobra", ["didactico"], codigo_revisado=COMMIT),
    )
    git, _ = _git(_toml(*entradas))
    trae = Contents((third_party.LSP,), (), (third_party.INJECTED,))
    obtener, _ = _obtener(
        {
            "diseno": (_manif("diseno"), LIMPIO),
            "lsp": (_manif("lsp"), trae),
            "sobra": (_manif("sobra"), LIMPIO),
        }
    )
    paso = plugins_step(git, tmp_path, True, _config(*entradas), (), obtener)
    assert paso.state == "ok"
    assert not _cache(tmp_path).exists()
    lineas = paso.lists["plugins_terceros"]
    assert lineas[1].endswith(
        "trae servidores LSP; órdenes !`…` (corren por Bash, en el sandbox); "
        "con codigo_revisado de este commit; manual: carga"
    )
    assert "codigo_revisado sin código que autorizar" in lineas[2]


@pytest.mark.parametrize("modos", [["automatico"], ["manual"], ["didactico"]])
@pytest.mark.parametrize("comprobar", [True, False])
def test_un_bloqueado_en_cualquier_modo_es_manual(
    tmp_path: Path, modos: list[str], comprobar: bool
) -> None:
    entradas = (_entrada("guardia", modos),)
    git, _ = _git(_toml(*entradas))
    obtener, _ = _obtener(
        {"guardia": (_manif("guardia"), Contents((third_party.HOOKS,), (), ()))}
    )
    paso = plugins_step(git, tmp_path, comprobar, _config(*entradas), (), obtener)
    assert paso.state == "manual"
    assert paso.detail == (
        "bloqueados: guardia (trae hooks y no tiene codigo_revisado)"
    )
    assert not _cache(tmp_path).exists()


def test_sin_poder_obtener_el_commit_es_manual(tmp_path: Path) -> None:
    entradas = (_entrada("diseno", ["manual"]),)
    git, _ = _git(_toml(*entradas))
    obtener, _ = _obtener({"diseno": Unobtainable("no hay red")})
    paso = plugins_step(git, tmp_path, False, _config(*entradas), (), obtener)
    assert paso.state == "manual"
    assert (
        "sin poder obtener su commit: no hay red" in paso.lists["plugins_terceros"][0]
    )


def test_vale_la_lista_de_main_y_no_la_del_disco(tmp_path: Path) -> None:
    """Una rama no puede autorizar código: su codigo_revisado no cuenta (P9)."""
    en_main = _entrada("guardia", ["manual"])
    en_rama = _entrada("guardia", ["manual"], codigo_revisado=COMMIT)
    git, _ = _git(_toml(en_main))
    obtener, _ = _obtener(
        {"guardia": (_manif("guardia"), Contents((third_party.HOOKS,), (), ()))}
    )
    paso = plugins_step(git, tmp_path, False, _config(en_rama), (), obtener)
    assert paso.state == "manual"
    assert paso.warnings == [
        "plugins_terceros del disco no es el de origin/main: vale el de main"
    ]


def test_sin_origin_main_vale_el_disco_con_aviso(tmp_path: Path) -> None:
    entradas = (_entrada("diseno", ["manual"]),)
    git, _ = _git(None)
    obtener, _ = _obtener({"diseno": (_manif("diseno"), LIMPIO)})
    paso = plugins_step(git, tmp_path, False, _config(*entradas), (), obtener)
    assert paso.state == "hecho"
    assert paso.warnings[0].startswith("no hay origin/main")


def _plantilla() -> stacks.Template:
    [ts] = [
        t
        for t in stacks.resolve(
            {
                "menairos": {"version": "3.2.0"},
                "proyecto": {"nombre": "p", "repo": "a/b"},
                "stack": {"plantillas": ["base", "typescript-node"]},
            }
        )
        if t.name == "typescript-node"
    ]
    assert [r["nombre"] for r in ts.recommended] == [
        "frontend-design",
        "webapp-testing",
    ]
    return ts


def test_las_recomendaciones_son_avisos_con_su_bloque(tmp_path: Path) -> None:
    ts = _plantilla()
    usado = dict(ts.recommended[0])
    git, _ = _git(_toml(usado))
    obtener, _ = _obtener({"frontend-design": (_manif("frontend-design"), LIMPIO)})
    paso = plugins_step(git, tmp_path, True, _config(usado), (ts,), obtener)
    assert paso.state == "ok"
    [aviso] = paso.warnings
    assert aviso == (
        "la plantilla typescript-node recomienda el plugin webapp-testing; para "
        "usarlo, añade a menairos.toml:\n"
        "[[plugins_terceros]]\n"
        'nombre = "webapp-testing"\n'
        'repo = "anthropics/skills"\n'
        f'commit = "{OTRO}"\n'
        'ruta = "skills/webapp-testing"\n'
        'modos = ["manual", "didactico"]'
    )


def test_el_bloque_recomendado_es_valido() -> None:
    import tomllib

    from menairos.schemas import validate

    for entrada in _plantilla().recommended:
        documento = tomllib.loads(CABECERA + "\n" + toml_block(entrada) + "\n")
        assert validate("menairos", documento) == []


def test_si_la_cache_no_se_puede_usar_el_paso_es_un_error(tmp_path: Path) -> None:
    entradas = (_entrada("diseno", ["manual"]),)
    git, _ = _git(_toml(*entradas))
    (tmp_path / ".cache").write_text("no es una carpeta")
    obtener, _ = _obtener({"diseno": (_manif("diseno"), LIMPIO)})
    paso = plugins_step(git, tmp_path, False, _config(*entradas), (), obtener)
    assert paso.state == "error"
    assert paso.detail.startswith("no se pudo usar «")


def test_con_origin_main_sin_el_fichero_no_hay_plugins(tmp_path: Path) -> None:
    """Un main que existe sin menairos.toml no deja decidir a la rama (P9)."""
    entradas = (_entrada("guardia", ["manual"], codigo_revisado=COMMIT),)

    def git(*args: str) -> _Hecho:
        return _Hecho(0, "abc\n") if args[0] == "rev-parse" else _Hecho(128)

    obtener, vistos = _obtener({})
    paso = plugins_step(git, tmp_path, False, _config(*entradas), (), obtener)
    assert (paso.state, paso.detail, vistos) == ("ok", "sin plugins de terceros", [])
    assert paso.warnings[0].startswith("origin/main no tiene un menairos.toml")
