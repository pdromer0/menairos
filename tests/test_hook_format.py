"""Tests de `menairos hook format` (T-20): formatea el fichero recién editado."""

import json
import os
from pathlib import Path

import pytest
from ayuda_hooks import TOML, ejecutar, evento, proyecto
from ayuda_stacks import RAICES, configuracion, escribir, git

from menairos import stacks


@pytest.fixture
def raiz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Un proyecto base + python-uv, con un ``uv`` falso primero en el PATH."""
    carpeta = proyecto(tmp_path / "p")
    escribir(stacks.compose(configuracion("base", "python-uv"), RAICES), carpeta)
    falso = tmp_path / "bin"
    falso.mkdir()
    uv = falso / "uv"
    uv.write_text(
        '#!/bin/sh\necho "$@" >> "$(dirname "$0")/uv.args"\nexit "${UV_SALIDA:-0}"\n',
        encoding="utf-8",
    )
    uv.chmod(0o755)
    monkeypatch.setenv("PATH", f"{falso}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.delenv("UV_SALIDA", raising=False)
    return carpeta


def _llamadas(raiz: Path) -> list[str]:
    registro = raiz.parent / "bin" / "uv.args"
    return (
        registro.read_text(encoding="utf-8").splitlines() if registro.exists() else []
    )


def _editar(raiz: Path, ruta: str, herramienta: str = "Edit"):
    return ejecutar(
        "format",
        evento(
            raiz,
            "PostToolUse",
            tool_name=herramienta,
            tool_input={"file_path": ruta},
        ),
    )


@pytest.mark.parametrize("herramienta", ["Edit", "Write"])
def test_formatea_el_fichero_con_la_orden_de_su_plantilla(
    raiz: Path, herramienta: str
) -> None:
    (raiz / "src").mkdir(exist_ok=True)
    (raiz / "src" / "a.py").write_text("x=1\n", encoding="utf-8")
    resultado = _editar(raiz, str(raiz / "src" / "a.py"), herramienta)
    assert (resultado.code, resultado.out, resultado.err) == (0, "", "")
    assert _llamadas(raiz) == ["run --frozen ruff format src/a.py"]


def test_un_fichero_con_espacios_se_pasa_entero(raiz: Path) -> None:
    (raiz / "src").mkdir(exist_ok=True)
    (raiz / "src" / "un fichero.py").write_text("x=1\n", encoding="utf-8")
    _editar(raiz, "src/un fichero.py")
    assert _llamadas(raiz) == ["run --frozen ruff format src/un fichero.py"]


@pytest.mark.parametrize("ruta", ["docs/notas.md", "pyproject.toml"])
def test_sin_plantilla_duena_no_hace_nada(raiz: Path, ruta: str) -> None:
    (raiz / ruta).parent.mkdir(exist_ok=True)
    (raiz / ruta).write_text("texto\n", encoding="utf-8")
    resultado = _editar(raiz, ruta)
    assert (resultado.code, resultado.out) == (0, "")
    assert _llamadas(raiz) == []


def test_un_fichero_fuera_del_repo_o_borrado_no_hace_nada(
    raiz: Path, tmp_path: Path
) -> None:
    fuera = tmp_path / "fuera.py"
    fuera.write_text("x=1\n", encoding="utf-8")
    assert _editar(raiz, str(fuera)).out == ""
    assert _editar(raiz, "src/borrado.py").out == ""
    assert _llamadas(raiz) == []


def test_si_el_formateador_falla_lo_avisa_y_no_rompe(
    raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("UV_SALIDA", "3")
    (raiz / "src").mkdir(exist_ok=True)
    (raiz / "src" / "a.py").write_text("x=1\n", encoding="utf-8")
    resultado = _editar(raiz, "src/a.py")
    assert resultado.code == 0
    assert "no se pudo formatear src/a.py" in json.loads(resultado.out)["systemMessage"]


def test_si_el_formateador_se_cuelga_lo_avisa_y_no_rompe(
    raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from menairos.hooks import format as modulo

    (raiz / "src").mkdir(exist_ok=True)
    (raiz / "src" / "a.py").write_text("x=1\n", encoding="utf-8")
    (raiz.parent / "bin" / "uv").write_text("#!/bin/sh\nsleep 20\n", encoding="utf-8")
    monkeypatch.setattr(modulo, "FORMAT_TIMEOUT", 1)
    resultado = _editar(raiz, "src/a.py")
    assert resultado.code == 0
    assert "no acabó en 1 s" in json.loads(resultado.out)["systemMessage"]


@pytest.mark.parametrize(
    "entrada", [{}, {"file_path": ""}, {"file_path": 3}, {"otro": "x.py"}]
)
def test_sin_ruta_valida_no_hace_nada(raiz: Path, entrada: dict[str, object]) -> None:
    resultado = ejecutar(
        "format", evento(raiz, "PostToolUse", tool_name="Edit", tool_input=entrada)
    )
    assert (resultado.code, resultado.out) == (0, "")


def test_con_el_stack_roto_sale_con_1_y_no_bloquea(raiz: Path) -> None:
    (raiz / "scripts" / "stack" / "plantillas.txt").write_text(
        "otra .x\n", encoding="utf-8"
    )
    resultado = _editar(raiz, "src/a.py")
    assert resultado.code == 1
    assert "menairos hook format" in resultado.err


def _lista(raiz: Path, texto: str) -> None:
    (raiz / "scripts" / "stack" / "plantillas.txt").write_text(texto, encoding="utf-8")
    (raiz / "src").mkdir(exist_ok=True)
    (raiz / "src" / "a.py").write_text("x=1\n", encoding="utf-8")


def test_una_lista_con_la_plantilla_repetida_sale_con_1_y_no_formatea(
    raiz: Path,
) -> None:
    """La dueña tiene que ser una sola (T-15 del H2): no se elige la primera."""
    _lista(raiz, "python-uv .py .pyi src/ tests/\npython-uv .py\n")
    resultado = _editar(raiz, "src/a.py")
    assert resultado.code == 1
    assert "repite la plantilla «python-uv»" in resultado.err
    assert _llamadas(raiz) == []


def test_dos_carpetas_anidadas_de_la_misma_plantilla_no_son_dos_duenas(
    raiz: Path,
) -> None:
    _lista(raiz, "python-uv .py .pyi src/ tests/ src/sub/\n")
    resultado = _editar(raiz, "src/a.py")
    assert (resultado.code, resultado.err) == (0, "")
    assert _llamadas(raiz) == ["run --frozen ruff format src/a.py"]


def test_con_menairos_toml_invalido_sale_con_1(tmp_path: Path) -> None:
    carpeta = proyecto(tmp_path / "p", TOML + "\n[desconocida]\nx = 1\n")
    git(carpeta, "status")
    (carpeta / "scripts/stack").mkdir(parents=True, exist_ok=True)
    (carpeta / "scripts/stack/plantillas.txt").touch()
    assert _editar(carpeta, "src/a.py").code == 1


def test_sin_lista_de_plantillas_no_hace_nada(raiz: Path) -> None:
    (raiz / "scripts/stack/plantillas.txt").unlink()
    (raiz / "menairos.toml").write_text("no es TOML")
    resultado = _editar(raiz, "a.py")
    assert (resultado.code, resultado.out, resultado.err) == (0, "", "")
    assert _llamadas(raiz) == []


# ── Una plantilla declarada sin su línea en plantillas.txt (#213) ───────────────


@pytest.fixture
def raiz_con_web(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """python-uv y typescript-node declarados; a plantillas.txt le falta la línea de
    la segunda (el caso de un proyecto que añadió la web a mano)."""
    toml = TOML.replace(
        '["base", "python-uv"]', '["base", "python-uv", "typescript-node"]'
    )
    carpeta = proyecto(tmp_path / "p", toml)
    configuracion_web = configuracion("base", "python-uv", "typescript-node")
    escribir(stacks.compose(configuracion_web, RAICES), carpeta)
    falso = tmp_path / "bin"
    falso.mkdir()
    for nombre in ("uv", "npm"):
        orden = falso / nombre
        orden.write_text(
            '#!/bin/sh\necho "$(basename "$0") $@" >> "$(dirname "$0")/uv.args"\n',
            encoding="utf-8",
        )
        orden.chmod(0o755)
    monkeypatch.setenv("PATH", f"{falso}{os.pathsep}{os.environ['PATH']}")
    listado = carpeta / "scripts" / "stack" / "plantillas.txt"
    lineas = [
        linea
        for linea in listado.read_text(encoding="utf-8").splitlines()
        if not linea.startswith("typescript-node")
    ]
    listado.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    (carpeta / "src").mkdir(exist_ok=True)
    (carpeta / "src" / "a.py").write_text("x=1\n", encoding="utf-8")
    (carpeta / "web" / "src").mkdir(parents=True, exist_ok=True)
    (carpeta / "web" / "src" / "a.ts").write_text("let x=1\n", encoding="utf-8")
    return carpeta


def test_si_falta_la_linea_de_una_plantilla_sigue_con_las_que_estan(
    raiz_con_web: Path,
) -> None:
    resultado = _editar(raiz_con_web, "src/a.py")
    assert (resultado.code, resultado.out, resultado.err) == (0, "", "")
    assert _llamadas(raiz_con_web) == ["uv run --frozen ruff format src/a.py"]


def test_un_fichero_de_la_plantilla_sin_linea_no_se_formatea_y_se_avisa(
    raiz_con_web: Path,
) -> None:
    resultado = _editar(raiz_con_web, "web/src/a.ts")
    assert resultado.code == 0
    assert _llamadas(raiz_con_web) == []
    aviso = json.loads(resultado.out)["systemMessage"]
    assert "web/src/a.ts se queda sin formatear" in aviso
    assert "«typescript-node» está en stack.plantillas pero aún no está instalada" in (
        aviso
    )
    assert "Lo hace /preparar-entorno" in aviso
    assert "no edites scripts/stack/plantillas.txt a mano" in aviso
    assert "añádela" not in aviso


def test_un_fichero_que_no_es_de_ninguna_plantilla_no_avisa(
    raiz_con_web: Path,
) -> None:
    (raiz_con_web / "notas.md").write_text("x\n", encoding="utf-8")
    resultado = _editar(raiz_con_web, "notas.md")
    assert (resultado.code, resultado.out, resultado.err) == (0, "", "")


def test_cualquier_otro_error_del_contrato_sigue_saliendo_con_1(
    raiz_con_web: Path,
) -> None:
    listado = raiz_con_web / "scripts" / "stack" / "plantillas.txt"
    listado.write_text(
        listado.read_text(encoding="utf-8") + "python-uv .py\n", encoding="utf-8"
    )
    resultado = _editar(raiz_con_web, "src/a.py")
    assert resultado.code == 1
    assert "repite la plantilla «python-uv»" in resultado.err
    assert _llamadas(raiz_con_web) == []


def test_con_la_linea_de_todas_no_hay_aviso_y_la_orden_de_cada_una_corre(
    raiz_con_web: Path,
) -> None:
    listado = raiz_con_web / "scripts" / "stack" / "plantillas.txt"
    listado.write_text(
        listado.read_text(encoding="utf-8")
        + "typescript-node .ts .tsx .mts .cts .js .jsx .mjs .cjs web/\n",
        encoding="utf-8",
    )
    resultado = _editar(raiz_con_web, "web/src/a.ts")
    assert (resultado.code, resultado.out, resultado.err) == (0, "", "")
    assert _llamadas(raiz_con_web) == ["npm run format -- web/src/a.ts"]


def test_la_comprobacion_de_n1_n2_y_n3_sigue_exigiendo_todas_las_lineas(
    raiz_con_web: Path,
) -> None:
    """`stacks.contract` no se afloja: solo el hook usa `format_contract`."""
    from menairos.environment import read_config

    config = read_config(raiz_con_web)
    with pytest.raises(
        stacks.StackError, match="no tiene la línea de «typescript-node»"
    ):
        stacks.contract(config, raiz_con_web)
    contrato, faltan = stacks.format_contract(config, raiz_con_web)
    assert [t.name for t in faltan] == ["typescript-node"]
    assert contrato.format_command("web/src/a.ts") is None


def test_un_proyecto_solo_python_no_tiene_plantillas_que_falten(raiz: Path) -> None:
    from menairos.environment import read_config

    _, faltan = stacks.format_contract(read_config(raiz), raiz)
    assert faltan == ()
