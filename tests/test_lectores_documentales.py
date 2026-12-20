"""El catálogo de N2 no puede quedar con rutas o funciones de tests renombradas."""

import ast
import shlex
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _assert_readers_exist(root: Path, text: str) -> None:
    references: list[str] = []
    for line in text.splitlines():
        words = shlex.split(line, comments=True)
        if "pytest" not in words:
            continue
        references.extend(
            word
            for word in words[words.index("pytest") + 1 :]
            if not word.startswith("-")
        )
    assert references, "El catálogo no declara ningún test documental"
    for reference in references:
        filename, separator, function = reference.partition("::")
        assert separator, f"Falta la función del test: {reference}"
        path = root / filename
        assert path.is_file(), f"No existe el fichero del lector: {reference}"
        functions = {
            node.name
            for node in ast.parse(path.read_text(encoding="utf-8"), filename).body
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        }
        assert function.split("[", 1)[0] in functions, (
            f"No existe la función del lector: {reference}"
        )


def test_cada_lector_del_catalogo_existe() -> None:
    catalog = ROOT / "scripts/comprobaciones-documentos.txt"
    _assert_readers_exist(ROOT, catalog.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (None, "No existe el fichero"),
        ("def test_renombrado(): pass\n", "No existe la función"),
        (
            "def auxiliar():\n    def test_lector(): pass\n",
            "No existe la función",
        ),
    ],
    ids=["fichero-borrado-o-renombrado", "funcion-renombrada", "funcion-anidada"],
)
def test_un_lector_que_desaparece_se_detecta(
    tmp_path: Path, source: str | None, message: str
) -> None:
    if source is not None:
        (tmp_path / "test_ejemplo.py").write_text(source, encoding="utf-8")
    with pytest.raises(AssertionError, match=message):
        _assert_readers_exist(
            tmp_path, "uv run --frozen pytest -q test_ejemplo.py::test_lector\n"
        )


def test_verifica_sin_importar_y_admite_comentarios_comillas_y_parametrizados(
    tmp_path: Path,
) -> None:
    (tmp_path / "test con espacios.py").write_text(
        'raise RuntimeError("no se debe importar")\n'
        '@pytest.mark.parametrize("dato", [1])\n'
        "def test_lector(dato): pass\n",
        encoding="utf-8",
    )
    _assert_readers_exist(
        tmp_path,
        "# Catálogo\n\nuv run --frozen pytest -q "
        "'test con espacios.py::test_lector[1]' # comentario\n"
        "uv run --frozen menairos spec validar\n",
    )
