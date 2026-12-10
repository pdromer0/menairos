"""Tests de `menairos hook anti-bucle` (T-20), con secuencias falsas de comandos.

Cada intento es un par de eventos como los de Claude Code: ``PreToolUse`` (el
hook decide) y, si se deja pasar, ``PostToolUse`` (éxito) o ``PostToolUseFailure``
(fallo, con ``error`` «Exit code N»). Los cambios del árbol son ficheros reales.
"""

import json
from pathlib import Path

import pytest
from ayuda_hooks import TOML, ejecutar, evento, proyecto
from ayuda_stacks import git

A = "uv run pytest tests/test_a.py"
B = "uv run ruff check ."


def _previo(raiz: Path, comando: str, sesion: str = "s1"):
    return ejecutar(
        "anti-bucle",
        evento(
            raiz,
            "PreToolUse",
            session_id=sesion,
            tool_name="Bash",
            tool_input={"command": comando},
        ),
    )


def _bloquea(raiz: Path, comando: str, sesion: str = "s1") -> bool:
    resultado = _previo(raiz, comando, sesion)
    assert resultado.code == 0
    if not resultado.out:
        return False
    decision = json.loads(resultado.out)["hookSpecificOutput"]
    assert decision["hookEventName"] == "PreToolUse"
    assert decision["permissionDecision"] == "deny"
    return True


def _fallo(raiz: Path, comando: str, codigo: int = 1, sesion: str = "s1") -> None:
    resultado = ejecutar(
        "anti-bucle",
        evento(
            raiz,
            "PostToolUseFailure",
            session_id=sesion,
            tool_name="Bash",
            tool_input={"command": comando},
            error=f"Exit code {codigo}\nsalida del fallo",
            is_interrupt=False,
        ),
    )
    assert (resultado.code, resultado.out) == (0, "")


def _exito(raiz: Path, comando: str, sesion: str = "s1") -> None:
    resultado = ejecutar(
        "anti-bucle",
        evento(
            raiz,
            "PostToolUse",
            session_id=sesion,
            tool_name="Bash",
            tool_input={"command": comando},
            tool_response={"stdout": "ok", "stderr": "", "interrupted": False},
        ),
    )
    assert (resultado.code, resultado.out) == (0, "")


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    return proyecto(tmp_path / "p")


def _editar(raiz: Path, texto: str, nombre: str = "src.py") -> None:
    (raiz / nombre).write_text(texto, encoding="utf-8")


# ── La tabla del plan (§4) ──────────────────────────────────────────────────


def test_dos_fallos_no_bloquean(raiz: Path) -> None:
    _fallo(raiz, A)
    _fallo(raiz, A)
    assert not _bloquea(raiz, A)


def test_tres_fallos_sin_cambios_bloquean(raiz: Path) -> None:
    for _ in range(3):
        _fallo(raiz, A)
    assert _bloquea(raiz, A)


def test_tres_fallos_y_el_arbol_cambia_no_bloquean(raiz: Path) -> None:
    for _ in range(3):
        _fallo(raiz, A)
    _editar(raiz, "x = 1\n")
    assert not _bloquea(raiz, A)


def test_con_cambios_entre_los_fallos_no_bloquean(raiz: Path) -> None:
    _fallo(raiz, A)
    _editar(raiz, "x = 1\n")
    _fallo(raiz, A)
    _fallo(raiz, A)
    assert not _bloquea(raiz, A)
    _fallo(raiz, A)  # ahora los tres últimos tienen la misma huella
    assert _bloquea(raiz, A)


def test_un_exito_rompe_la_racha(raiz: Path) -> None:
    _fallo(raiz, A)
    _fallo(raiz, A)
    _exito(raiz, A)
    _fallo(raiz, A)
    assert not _bloquea(raiz, A)


def test_otros_comandos_entre_medias_no_rompen_la_racha(raiz: Path) -> None:
    _fallo(raiz, A)
    _fallo(raiz, B)
    _fallo(raiz, A)
    _exito(raiz, B)
    assert not _bloquea(raiz, A)
    _fallo(raiz, A)
    assert _bloquea(raiz, A)
    assert not _bloquea(raiz, B)


def test_comandos_distintos_llevan_cuentas_distintas(raiz: Path) -> None:
    for comando in (A, B, A, B, A):
        _fallo(raiz, comando)
    assert not _bloquea(raiz, B)
    assert _bloquea(raiz, A)
    assert not _bloquea(raiz, "echo otro")


def test_otra_sesion_empieza_de_cero(raiz: Path) -> None:
    for _ in range(3):
        _fallo(raiz, A, sesion="s1")
    assert _bloquea(raiz, A, sesion="s1")
    assert not _bloquea(raiz, A, sesion="s2")


def test_el_umbral_sale_de_menairos_toml(tmp_path: Path) -> None:
    carpeta = proyecto(
        tmp_path / "p", TOML + "\n[guardarrailes]\nanti_bucle_repeticiones = 2\n"
    )
    _fallo(carpeta, A)
    assert not _bloquea(carpeta, A)
    _fallo(carpeta, A)
    assert _bloquea(carpeta, A)


# ── La huella del árbol ─────────────────────────────────────────────────────


def test_editar_un_fichero_nuevo_sin_seguimiento_cambia_la_huella(raiz: Path) -> None:
    _editar(raiz, "uno\n", "nuevo.py")
    for _ in range(3):
        _fallo(raiz, A)
    assert _bloquea(raiz, A)
    _editar(raiz, "dos\n", "nuevo.py")  # sigue «?? nuevo.py», cambia el contenido
    assert not _bloquea(raiz, A)


def test_editar_un_fichero_seguido_cambia_la_huella(raiz: Path) -> None:
    for _ in range(3):
        _fallo(raiz, A)
    assert _bloquea(raiz, A)
    (raiz / "menairos.toml").write_text(TOML + "# nota\n", encoding="utf-8")
    assert not _bloquea(raiz, A)


def test_preparar_o_confirmar_un_cambio_cuenta_como_cambio(raiz: Path) -> None:
    """Es el lado seguro: ante la duda, no se bloquea."""
    _editar(raiz, "x = 1\n")
    for _ in range(3):
        _fallo(raiz, A)
    assert _bloquea(raiz, A)
    git(raiz, "add", "src.py")
    assert not _bloquea(raiz, A)


def test_el_propio_registro_no_cambia_la_huella_aunque_no_este_ignorado(
    raiz: Path,
) -> None:
    assert not (raiz / ".gitignore").exists()  # el proyecto de prueba no ignora .cache
    for _ in range(3):
        _fallo(raiz, A)
    assert (raiz / ".cache" / "menairos" / "anti-bucle.jsonl").is_file()
    assert _bloquea(raiz, A)


def test_en_un_repo_sin_commits_funciona(tmp_path: Path) -> None:
    carpeta = tmp_path / "vacio"
    carpeta.mkdir()
    git(carpeta, "init", "-q", "-b", "main")
    (carpeta / "menairos.toml").write_text(TOML, encoding="utf-8")
    for _ in range(3):
        _fallo(carpeta, A)
    assert _bloquea(carpeta, A)
    (carpeta / "otro.txt").write_text("x\n", encoding="utf-8")
    assert not _bloquea(carpeta, A)


def test_sin_repo_git_no_anota_ni_bloquea(tmp_path: Path) -> None:
    carpeta = tmp_path / "sin-git"
    carpeta.mkdir()
    (carpeta / "menairos.toml").write_text(TOML, encoding="utf-8")
    for _ in range(4):
        _fallo(carpeta, A)
    assert not _bloquea(carpeta, A)
    assert not (carpeta / ".cache").exists()


# ── El mensaje y la entrada ─────────────────────────────────────────────────


def test_el_mensaje_manda_parar_y_preguntar_a_pedro(raiz: Path) -> None:
    for _ in range(3):
        _fallo(raiz, A)
    razon = json.loads(_previo(raiz, A).out)["hookSpecificOutput"][
        "permissionDecisionReason"
    ]
    assert A in razon
    assert "3 veces seguidas sin que cambie ningún fichero" in razon
    assert "pregúntale" in razon and "Pedro" in razon
    assert "escalado" not in razon  # fuera de Actions, Pedro está en la sesión


def test_el_comando_del_mensaje_no_lleva_control_ni_es_enorme(raiz: Path) -> None:
    largo = "echo \x1b[31mrojo\x07\n" + "x" * 500
    for _ in range(3):
        _fallo(raiz, largo)
    razon = json.loads(_previo(raiz, largo).out)["hookSpecificOutput"][
        "permissionDecisionReason"
    ]
    assert "\x1b" not in razon and "\x07" not in razon and "\n" not in razon
    assert len(razon) < 600


def test_los_espacios_de_los_extremos_no_distinguen_comandos(raiz: Path) -> None:
    _fallo(raiz, A)
    _fallo(raiz, f"  {A}\n")
    _fallo(raiz, A)
    assert _bloquea(raiz, f"{A}  ")


def test_un_fallo_interrumpido_no_cuenta(raiz: Path) -> None:
    for _ in range(3):
        ejecutar(
            "anti-bucle",
            evento(
                raiz,
                "PostToolUseFailure",
                tool_name="Bash",
                tool_input={"command": A},
                error="Command was interrupted",
                is_interrupt=True,
            ),
        )
    assert not _bloquea(raiz, A)


def test_un_error_sin_codigo_cuenta_como_fallo(raiz: Path) -> None:
    for _ in range(3):
        ejecutar(
            "anti-bucle",
            evento(
                raiz,
                "PostToolUseFailure",
                tool_name="Bash",
                tool_input={"command": A},
                error="el tiempo se agotó",
            ),
        )
    assert _bloquea(raiz, A)


@pytest.mark.parametrize(
    "campos",
    [
        {"tool_name": "Edit", "tool_input": {"file_path": "a.py"}},
        {"tool_name": "Bash", "tool_input": {}},
        {"tool_name": "Bash", "tool_input": {"command": "   "}},
        {"tool_name": "Bash", "tool_input": {"command": 3}},
        {"tool_name": "Bash", "tool_input": "texto"},
        {},
    ],
)
def test_lo_que_no_es_un_comando_de_bash_se_ignora(
    raiz: Path, campos: dict[str, object]
) -> None:
    for nombre in ("PreToolUse", "PostToolUse", "PostToolUseFailure"):
        resultado = ejecutar("anti-bucle", evento(raiz, nombre, **campos))
        assert (resultado.code, resultado.out) == (0, "")
    assert not (raiz / ".cache").exists()


def test_un_registro_corrupto_o_con_lineas_ajenas_se_ignora(raiz: Path) -> None:
    registro = raiz / ".cache" / "menairos" / "anti-bucle.jsonl"
    registro.parent.mkdir(parents=True)
    registro.write_text(
        'no es json\n[1]\n{"session": 1}\n{"session": "s1", "command": "x"}\n\n',
        encoding="utf-8",
    )
    for _ in range(3):
        _fallo(raiz, A)
    assert _bloquea(raiz, A)


def test_el_registro_se_recorta(raiz: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from menairos.hooks import loop

    monkeypatch.setattr(loop, "KEEP", 5)
    for n in range(12):
        _fallo(raiz, f"echo {n}")
    lineas = (raiz / loop.LOG).read_text(encoding="utf-8").splitlines()
    assert 5 <= len(lineas) < 10
    assert json.loads(lineas[-1])["command"] == "echo 11"


def test_una_configuracion_rara_no_apaga_el_anti_bucle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from menairos.hooks import loop

    carpeta = proyecto(tmp_path / "p")
    monkeypatch.setattr(loop, "apply_defaults", lambda nombre, config: {"x": 1})
    for _ in range(3):
        _fallo(carpeta, A)
    assert _bloquea(carpeta, A)


def test_un_evento_desconocido_no_calcula_nada(raiz: Path) -> None:
    resultado = ejecutar(
        "anti-bucle",
        evento(raiz, "Otro", tool_name="Bash", tool_input={"command": A}),
    )
    assert (resultado.code, resultado.out) == (0, "")
    assert not (raiz / ".cache").exists()


@pytest.mark.parametrize("valor", ["true", "false"])
def test_el_anti_bucle_actua_con_modo_observacion_o_sin_el(
    tmp_path: Path, valor: str
) -> None:
    """Es un tope duro: `modo_observacion` no lo toca (T-15)."""
    carpeta = proyecto(
        tmp_path / "p", TOML + f"\n[guardarrailes]\nmodo_observacion = {valor}\n"
    )
    for _ in range(3):
        _fallo(carpeta, A)
    assert _bloquea(carpeta, A)
