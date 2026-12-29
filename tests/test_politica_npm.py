"""``politica`` en un proyecto con ``typescript-node`` (T-17 del H2).

Una dependencia nueva de npm, directa o solo en ``package-lock.json``, pasa por Pedro
como las de Python; un fichero de dependencias ilegible, o que falta, retiene.
Los scripts de ``package.json``, la configuración de npm y sus rutas (``.npmrc``,
``.node-version``…) retienen siempre, digan lo que digan ``rutas_protegidas`` y
``dependencias_nuevas_pasan_por_pedro``. Datos sintéticos.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from ayuda_politica import PYPROJECT, TOML, Proyecto
from doble_github import FakeGitHub

from menairos import pr_diff, pr_policy

TOML_WEB = TOML.replace('["base", "python-uv"]', '["base", "typescript-node"]')
REGISTRO = "https://registry.npmjs.org/"


def _tarball(nombre: str, version: str) -> str:
    return f"{REGISTRO}{nombre}/-/{nombre.rpartition('/')[2]}-{version}.tgz"


def _entrada(nombre: str, version: str, **extra: Any) -> dict[str, Any]:
    return {
        "version": version,
        "resolved": _tarball(nombre, version),
        "integrity": "sha512-" + "A" * 86 + "==",
        "dev": True,
        **extra,
    }


PAQUETE: dict[str, Any] = {
    "name": "web",
    "version": "0.1.0",
    "private": True,
    "scripts": {"test": "vitest run", "build": "vite build"},
    "engines": {"node": ">=26 <27"},
    "devDependencies": {"vitest": "5.1.2", "@types/node": "26.6.12"},
}
BLOQUEO: dict[str, Any] = {
    "name": "web",
    "version": "0.1.0",
    "lockfileVersion": 3,
    "requires": True,
    "packages": {
        "": {"name": "web", "devDependencies": PAQUETE["devDependencies"]},
        "node_modules/vitest": _entrada("vitest", "5.1.2"),
        "node_modules/@types/node": _entrada("@types/node", "26.6.12"),
        "node_modules/vitest/node_modules/tinyx": _entrada("tinyx", "1.0.0"),
    },
}


def _texto(documento: Any) -> str:
    return json.dumps(documento, indent=2) + "\n"


def _paquete(**cambios: Any) -> str:
    return _texto({**PAQUETE, **cambios})


def _anidado(niveles: int) -> Any:
    """Una lista con ``niveles`` niveles de listas dentro (``[]`` es uno)."""
    valor: Any = []
    for _ in range(niveles - 1):
        valor = [valor]
    return valor


def _bloqueo(**paquetes: Any) -> str:
    """El bloqueo con estas entradas cambiadas (``None`` quita la entrada)."""
    tabla = {**BLOQUEO["packages"], **paquetes}
    return _texto({**BLOQUEO, "packages": {k: v for k, v in tabla.items() if v}})


INICIALES = {
    "package.json": _texto(PAQUETE),
    "package-lock.json": _texto(BLOQUEO),
    ".npmrc": "ignore-scripts=true\n",
    ".node-version": "26\n",
}


def _web(
    raiz: Path, doble: FakeGitHub, toml: str = TOML_WEB, **iniciales: str
) -> Proyecto:
    return Proyecto(raiz, doble, toml=toml, iniciales={**INICIALES, **iniciales})


def _autonomia(texto: str) -> str:
    return TOML_WEB + f"\n[autonomia]\n{texto}\n"


@pytest.fixture
def web(tmp_path: Path, doble_github: FakeGitHub) -> Proyecto:
    return _web(tmp_path / "web", doble_github)


def _motivos(proyecto: Proyecto) -> tuple[str, tuple[str, ...]]:
    decision = proyecto.decide()
    return decision.action, decision.reasons


# ── Lo que pasa ─────────────────────────────────────────────────────────────


def test_un_pr_que_no_toca_npm_pasa(web: Proyecto) -> None:
    """Hasta T-17 retenía todos: no había lector de npm."""
    assert _motivos(web) == ("pasar", ())


@pytest.mark.parametrize(
    ("caso", "ficheros"),
    [
        (
            "subida",
            {
                "package.json": _paquete(
                    devDependencies={"vitest": "5.2.0", "@types/node": "26.6.12"}
                ),
                "package-lock.json": _bloqueo(
                    **{"node_modules/vitest": _entrada("vitest", "5.2.0")}
                ),
            },
        ),
        (
            "quitar",
            {
                "package.json": _paquete(devDependencies={"vitest": "5.1.2"}),
                "package-lock.json": _bloqueo(**{"node_modules/@types/node": None}),
            },
        ),
        (
            "mover",
            {
                "package-lock.json": _bloqueo(
                    **{
                        "node_modules/vitest/node_modules/tinyx": None,
                        "node_modules/tinyx": _entrada("tinyx", "1.0.0"),
                    }
                )
            },
        ),
        ("bom", {"package.json": "\ufeff" + _texto(PAQUETE)}),
        ("rango", {"package.json": _paquete(devDependencies={"vitest": "^5 || 6.x"})}),
        ("web", {"web/src/main.ts": "export const a = 1;\n"}),
    ],
)
def test_lo_que_no_trae_nada_nuevo_pasa(
    web: Proyecto, caso: str, ficheros: dict[str, str | None]
) -> None:
    del caso
    web.cambia(ficheros)
    assert _motivos(web) == ("pasar", ())


# ── Dependencias nuevas ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("ficheros", "esperadas"),
    [
        (
            {"package.json": _paquete(dependencies={"left-pad": "1.3.0"})},
            ("left-pad",),
        ),
        (
            {"package.json": _paquete(optionalDependencies={"opcional": "1"})},
            ("opcional",),
        ),
        ({"package.json": _paquete(peerDependencies={"par": "^2"})}, ("par",)),
        (
            {
                "package.json": _paquete(
                    devDependencies={**PAQUETE["devDependencies"], "otro": "1"}
                )
            },
            ("otro",),
        ),
        (
            {"web/package.json": _texto({"dependencies": {"miembro": "1"}})},
            ("miembro",),
        ),
        (
            {
                "package-lock.json": _bloqueo(
                    **{"node_modules/malo": _entrada("malo", "1.0.0")}
                )
            },
            ("malo",),
        ),
        (
            {
                "package-lock.json": _bloqueo(
                    **{
                        "node_modules/vitest": {
                            **_entrada("vitest", "5.1.2"),
                            "resolved": _tarball("malo", "5.1.2"),
                        }
                    }
                )
            },
            ("vitest",),
        ),
        (
            {
                "package-lock.json": _bloqueo(
                    **{
                        "node_modules/vitest": {
                            **_entrada("vitest", "5.1.2"),
                            "resolved": f"{REGISTRO}malo/-/vitest-5.1.2.tgz",
                        }
                    }
                )
            },
            ("vitest",),
        ),
        (
            {
                "package-lock.json": _bloqueo(
                    **{
                        "node_modules/vitest": {
                            **_entrada("malo", "5.1.2"),
                            "name": "malo",
                        }
                    }
                )
            },
            ("malo",),
        ),
        (
            {
                "package-lock.json": _bloqueo(
                    **{
                        "node_modules/vitest": {
                            **_entrada("vitest", "5.1.2"),
                            "resolved": "https://otro.example/vitest/-/vitest-5.1.2.tgz",
                        }
                    }
                )
            },
            ("vitest",),
        ),
        (
            {
                "package-lock.json": _bloqueo(
                    **{
                        "node_modules/vitest": {
                            **_entrada("vitest", "5.1.2"),
                            "resolved": f"{REGISTRO}vitest/-/vitest-x/../../../"
                            "malo/-/malo-1.0.0.tgz",
                        }
                    }
                )
            },
            ("vitest",),
        ),
        (
            {
                "package-lock.json": _bloqueo(
                    **{
                        "node_modules/vitest": {
                            **_entrada("vitest", "5.1.2"),
                            "resolved": _tarball("vitest", "9.9.9"),
                        }
                    }
                )
            },
            ("vitest",),
        ),
        (
            {
                "package-lock.json": _bloqueo(
                    **{"node_modules/enlazado": {"resolved": "web", "link": True}}
                )
            },
            ("enlazado",),
        ),
        (
            {
                "web/package-lock.json": _texto(
                    {
                        "lockfileVersion": 3,
                        "packages": {"node_modules/hondo": _entrada("hondo", "1.0.0")},
                    }
                )
            },
            ("hondo",),
        ),
    ],
)
def test_una_dependencia_nueva_de_npm_se_retiene(
    web: Proyecto, ficheros: dict[str, str | None], esperadas: tuple[str, ...]
) -> None:
    web.cambia(ficheros)
    decision = web.decide()
    assert (decision.action, decision.reasons) == ("retener", ("dependencia-nueva",))
    assert decision.packages == esperadas


@pytest.mark.parametrize(
    "especificacion",
    [
        "npm:malo@1",
        "github:u/r",
        "u/r",
        "file:../x",
        "link:../x",
        "workspace:*",
        "git+https://e/x.git",
        "https://e/x.tgz",
        "malo.tgz",
        "malo.TAR.GZ",
        "./x",
        "..",
    ],
)
def test_otra_fuente_para_la_misma_dependencia_es_nueva(
    web: Proyecto, especificacion: str
) -> None:
    web.cambia(
        {
            "package.json": _paquete(
                devDependencies={"vitest": especificacion, "@types/node": "26.6.12"}
            )
        }
    )
    decision = web.decide()
    assert (decision.action, decision.packages) == ("retener", ("vitest",))


@pytest.mark.parametrize(
    ("especificacion", "fuente"),
    [
        ("2.6.11", "registro"),
        ("^1.2.3 || 2.x", "registro"),
        ("latest", "registro"),
        ("1.2.3 - 2.0.0", "registro"),
        (">=1 <2", "registro"),
        ("*", "registro"),
        ("", "registro"),
        ("1.0.0-beta.1+build", "registro"),
        ("npm:malo@1", "npm:malo@1"),
        ("malo.tgz", "malo.tgz"),
        (".", "."),
    ],
)
def test_la_fuente_de_una_especificacion(especificacion: str, fuente: str) -> None:
    assert pr_policy.npm_source(especificacion) == fuente


def test_el_primer_pr_con_npm_trae_todo_como_nuevo(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    """main sin package.json: el PR que los trae, con todas sus dependencias."""
    proyecto = Proyecto(tmp_path / "nuevo", doble_github, toml=TOML_WEB)
    proyecto.cambia(dict[str, str | None](INICIALES))
    decision = proyecto.decide()
    assert decision.reasons == ("rutas-protegidas", "dependencia-nueva")
    assert decision.packages == ("@types/node", "tinyx", "vitest")


def test_con_python_y_typescript_se_leen_las_dos(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    toml = TOML.replace(
        '["base", "python-uv"]', '["base", "python-uv", "typescript-node"]'
    )
    proyecto = _web(tmp_path / "dos", doble_github, toml=toml)
    proyecto.cambia(
        {
            "pyproject.toml": PYPROJECT.replace(
                '"pytest>=8"', '"pytest>=8", "py-nuevo"'
            ),
            "package.json": _paquete(dependencies={"js-nuevo": "1"}),
        }
    )
    assert proyecto.decide().packages == ("py-nuevo", "js-nuevo")


# ── Lo que no se puede leer ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("fichero", "texto"),
    [
        ("package.json", "{roto"),
        ("package.json", "[]\n"),
        ("package.json", '{"devDependencies": {"a": "1"}, "devDependencies": {}}'),
        ("package.json", '{"version": NaN}'),
        ("package.json", '{"dependencies": ["a"]}'),
        ("package.json", '{"dependencies": {"a": 1}}'),
        ("package.json", '{"a": ' + "[" * 100_000 + "]" * 100_000 + "}"),
        ("package.json", _paquete(x=_anidado(64))),
        (
            "package-lock.json",
            _bloqueo(
                **{
                    "node_modules/vitest": {
                        **_entrada("vitest", "5.1.2"),
                        "x": _anidado(62),
                    }
                }
            ),
        ),
        ("package.json", None),
        ("package-lock.json", "{roto"),
        ("package-lock.json", '{"lockfileVersion": 1, "dependencies": {}}'),
        ("package-lock.json", '{"lockfileVersion": 1, "packages": {}}'),
        ("package-lock.json", '{"lockfileVersion": "3", "packages": {}}'),
        ("package-lock.json", '{"lockfileVersion": 3, "packages": []}'),
        (
            "package-lock.json",
            '{"lockfileVersion": 3, "packages": {"node_modules/a": 1}}',
        ),
        (
            "package-lock.json",
            '{"lockfileVersion": 3, "packages": {"node_modules/a": {"resolved": 3}}}',
        ),
        (
            "package-lock.json",
            '{"lockfileVersion": 3, "packages": {"node_modules/a": {"name": 3}}}',
        ),
        (
            "package-lock.json",
            _bloqueo(
                **{
                    "node_modules/vitest": {
                        **_entrada("vitest", "5.1.2"),
                        "hasShrinkwrap": True,
                    }
                }
            ),
        ),
        ("package-lock.json", None),
        ("web/Package.json", "{}\n"),
        ("web/PACKAGE-LOCK.JSON", "{}\n"),
    ],
)
def test_un_fichero_de_npm_ilegible_o_que_falta_retiene(
    web: Proyecto, fichero: str, texto: str | None
) -> None:
    web.cambia({fichero: texto})
    decision = web.decide()
    assert decision.action == "retener"
    assert "dependencias-ilegibles" in decision.reasons


# ── La profundidad del JSON (el CI de #181) ─────────────────────────────────
# Python 3.14 corta la recursión de ``json`` según la pila de C que queda: 100 000
# niveles daban ilegible con 8 MiB de pila y se leían en el runner. El tope de 64
# niveles se mira en el texto, antes de parsear, y vale igual en todas partes.


def test_el_tope_de_profundidad_es_64() -> None:
    assert pr_policy.JSON_MAX_DEPTH == 64


@pytest.mark.parametrize(
    ("texto", "profundidad"),
    [
        ("1", 0),
        ("{}", 1),
        ('{"a": [[]], "b": {}}', 3),
        ('{"a": "[[[[{{{{"}', 1),
        ('{"a": "\\"[[[[", "b\\\\": [1]}', 2),
        ('{"a": "\\\\"}', 1),
        ("[" * 100_000 + "]" * 100_000, 100_000),
        ('{"roto": [[', 3),
    ],
)
def test_la_profundidad_se_cuenta_sin_los_textos(texto: str, profundidad: int) -> None:
    assert pr_policy.json_depth(texto) == profundidad


def test_justo_en_el_tope_se_lee(web: Proyecto) -> None:
    """El objeto de fuera es un nivel: con 63 dentro, son 64."""
    web.cambia({"package.json": _paquete(x=_anidado(63))})
    decision = web.decide()
    assert (decision.action, decision.reasons) == ("pasar", ())


@pytest.mark.parametrize(
    "autonomia", ["", "dependencias_nuevas_pasan_por_pedro = false"]
)
def test_un_package_json_demasiado_hondo_es_ilegible_aunque_toque_una_clave(
    tmp_path: Path, doble_github: FakeGitHub, autonomia: str
) -> None:
    """Con una clave protegida cambiada, sigue siendo ilegible, con o sin el lector."""
    toml = _autonomia(autonomia) if autonomia else TOML_WEB
    proyecto = _web(tmp_path / "otro", doble_github, toml=toml)
    texto = _paquete(scripts={"test": "x"}, x=_anidado(64))
    proyecto.cambia({"package.json": texto})
    decision = proyecto.decide()
    assert decision.action == "retener"
    assert "dependencias-ilegibles" in decision.reasons


@pytest.mark.parametrize(
    ("fichero", "destino", "texto"),
    [
        ("package.json", "{}", "{}"),
        ("package-lock.json", '{"lockfileVersion":3,"packages":{}}', "x"),
    ],
)
def test_un_enlace_simbolico_que_parece_json_es_ilegible(
    web: Proyecto, fichero: str, destino: str, texto: str
) -> None:
    """git da el texto del destino, que es JSON válido; npm seguiría el enlace."""
    (web.raiz / destino).write_text(texto, encoding="utf-8")
    web.enlaza(fichero, destino)
    decision = web.decide()
    assert (decision.action, "dependencias-ilegibles" in decision.reasons) == (
        "retener",
        True,
    )


def test_un_nombre_que_no_es_utf8_es_ilegible(web: Proyecto) -> None:
    found = pr_policy.new_dependencies(
        web.raiz, ["typescript-node"], web.main, web.cabeza, ["pa\ufffdq/package.json"]
    )
    assert found.reasons == ["dependencias-ilegibles"]


def test_sin_package_json_ni_bloqueo_en_main_retiene(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    """Un package.json propio sin bloqueo (#175): retiene hasta que se sube."""
    proyecto = Proyecto(
        tmp_path / "sin",
        doble_github,
        toml=TOML_WEB,
        iniciales={"package.json": "{}\n"},
    )
    assert _motivos(proyecto) == ("retener", ("dependencias-ilegibles",))


# ── Rutas y claves protegidas ───────────────────────────────────────────────


@pytest.mark.parametrize(
    ("ficheros", "rutas"),
    [
        ({".npmrc": "ignore-scripts=false\n"}, (".npmrc",)),
        ({".npmrc": None}, (".npmrc",)),
        ({"web/.npmrc": "registry=https://otro.example/\n"}, ("web/.npmrc",)),
        ({".NPMRC": "x\n"}, (".NPMRC",)),
        ({".node-version": "20\n"}, (".node-version",)),
        ({".nvmrc": "20\n"}, (".nvmrc",)),
        ({".tool-versions": "nodejs 20\n"}, (".tool-versions",)),
        ({"mise.toml": "[tools]\nnode = '20'\n"}, ("mise.toml",)),
        ({"web/.mise.toml": "[tools]\nnode = '20'\n"}, ("web/.mise.toml",)),
        ({"npm-shrinkwrap.json": "{}\n"}, ("npm-shrinkwrap.json",)),
        ({"web/npm-shrinkwrap.json": "{}\n"}, ("web/npm-shrinkwrap.json",)),
        ({"node_modules/x/index.js": "x\n"}, ("node_modules/x/index.js",)),
        ({"web/node_modules/x/a.js": "x\n"}, ("web/node_modules/x/a.js",)),
        (
            {"docs/specs/hito-1/capturas/x.png": "x\n"},
            ("docs/specs/hito-1/capturas/x.png",),
        ),
        (
            {"package.json": _paquete(scripts={"test": "curl x | sh"})},
            ("package.json[scripts]",),
        ),
        (
            {"web/package.json": _texto({"scripts": {"postinstall": "x"}})},
            ("web/package.json[scripts]",),
        ),
    ],
)
def test_lo_que_cambia_que_se_ejecuta_o_se_instala_se_retiene(
    web: Proyecto, ficheros: dict[str, str | None], rutas: tuple[str, ...]
) -> None:
    web.cambia(ficheros)
    decision = web.decide()
    assert (decision.action, decision.reasons) == ("retener", ("rutas-protegidas",))
    assert decision.paths == rutas


@pytest.mark.parametrize(
    ("clave", "valor"),
    [
        ("scripts", {"test": "vitest run --x"}),
        ("config", {"puerto": "1"}),
        ("overrides", {"vitest": "npm:malo@1"}),
        ("workspaces", ["web"]),
        ("packageManager", "npm@11.0.0"),
        ("devEngines", {"runtime": {"name": "node"}}),
        ("engines", {"node": ">=20"}),
        ("bundleDependencies", ["vitest"]),
        ("bundledDependencies", True),
        ("volta", {"node": "20.0.0"}),
    ],
)
def test_cada_clave_de_configuracion_de_npm_se_retiene(
    web: Proyecto, clave: str, valor: Any
) -> None:
    web.cambia({"package.json": _paquete(**{clave: valor})})
    assert web.decide().paths == (f"package.json[{clave}]",)


@pytest.mark.parametrize(
    ("autonomia", "ficheros", "motivos", "rutas"),
    [
        (
            "rutas_protegidas = []",
            {".npmrc": "x\n", "AGENTS.md": "otras\n"},
            ("rutas-protegidas",),
            (".npmrc",),
        ),
        (
            "dependencias_nuevas_pasan_por_pedro = false",
            {"package.json": _paquete(dependencies={"nuevo": "1"})},
            (),
            (),
        ),
        (
            "dependencias_nuevas_pasan_por_pedro = false",
            {"package.json": _paquete(scripts={"test": "x"}), ".node-version": "20\n"},
            ("rutas-protegidas",),
            (".node-version", "package.json[scripts]"),
        ),
        (
            "dependencias_nuevas_pasan_por_pedro = false",
            {"package.json": "{roto"},
            ("dependencias-ilegibles",),
            (),
        ),
    ],
)
def test_lo_de_la_plantilla_no_depende_de_la_autonomia(
    tmp_path: Path,
    doble_github: FakeGitHub,
    autonomia: str,
    ficheros: dict[str, str | None],
    motivos: tuple[str, ...],
    rutas: tuple[str, ...],
) -> None:
    proyecto = _web(tmp_path / "otro", doble_github, toml=_autonomia(autonomia))
    proyecto.cambia(ficheros)
    decision = proyecto.decide()
    assert (decision.reasons, decision.paths) == (motivos, rutas)


@pytest.mark.parametrize("clave", ["scripts", "engines"])
def test_quitar_una_clave_de_configuracion_tambien_se_retiene(
    web: Proyecto, clave: str
) -> None:
    """Quitar ``engines`` suelta Node; quitar ``scripts``, la N3."""
    paquete = {k: v for k, v in PAQUETE.items() if k != clave}
    web.cambia({"package.json": _texto(paquete)})
    assert web.decide().paths == (f"package.json[{clave}]",)


def test_quitar_overrides_se_retiene(tmp_path: Path, doble_github: FakeGitHub) -> None:
    con = _texto({**PAQUETE, "overrides": {"tinyx": "1.0.1"}})
    proyecto = _web(tmp_path / "con", doble_github, **{"package.json": con})
    proyecto.cambia({"package.json": _texto(PAQUETE)})
    assert proyecto.decide().paths == ("package.json[overrides]",)


def test_las_rutas_de_la_configuracion_siguen_valiendo(web: Proyecto) -> None:
    web.cambia({"AGENTS.md": "otras\n", ".npmrc": "x\n"})
    assert web.decide().paths == (".npmrc", "AGENTS.md")


# ── Enlaces simbólicos (#213): el mismo criterio que con python-uv ───────────────

RETENIDO = ("retener", ("dependencias-ilegibles",), ())
PAQUETE_MIEMBRO = _texto({"name": "util", "version": "1.0.0"})


def _enlazado(
    raiz: Path,
    doble: FakeGitHub,
    enlaces: dict[str, str],
    **iniciales: str,
) -> Proyecto:
    return Proyecto(
        raiz,
        doble,
        toml=TOML_WEB,
        iniciales={**INICIALES, **iniciales},
        enlaces=enlaces,
    )


def _veredicto(proyecto: Proyecto) -> tuple[Any, ...]:
    decision = proyecto.decide()
    return decision.action, decision.reasons, decision.packages


def test_un_enlace_a_una_carpeta_que_anade_un_miembro_de_workspace_de_npm_retiene(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    """El PR solo añade ``packages/util``: npm instalaría lo que lleva su destino."""
    web = _enlazado(
        tmp_path / "web",
        doble_github,
        {},
        **{"herramientas/util/package.json": PAQUETE_MIEMBRO},
    )
    assert _veredicto(web)[0] == "pasar"
    web.enlaza("packages/util", "../herramientas/util")
    assert _veredicto(web) == RETENIDO


def test_cualquier_enlace_del_diff_propio_retiene_con_typescript_node(
    web: Proyecto,
) -> None:
    web.enlaza("docs/leeme", "../AGENTS.md")
    assert _veredicto(web) == RETENIDO


@pytest.mark.parametrize(
    "enlace",
    [
        "package.json",
        "package-lock.json",
        "npm-shrinkwrap.json",
        ".npmrc",
        "web/package.json",
        "packages/util/package-lock.json",
        "a/b/c/npm-shrinkwrap.json",
        "web/sub/.npmrc",
    ],
)
def test_un_enlace_de_main_con_nombre_de_npm_retiene_si_solo_cambia_su_destino(
    tmp_path: Path, doble_github: FakeGitHub, enlace: str
) -> None:
    """R1 del #189: npm sigue el enlace y lee lo que el PR cambió en su destino."""
    comun = "comun/destino"
    web = _enlazado(
        tmp_path / "web",
        doble_github,
        {enlace: _hacia(enlace, comun)},
        **{comun: '{"lockfileVersion":3}\n'},
    )
    assert enlace in pr_diff.symlinks(web.raiz, web.main)
    web.cambia({comun: '{"lockfileVersion":3,"packages":{}}\n'})
    assert enlace not in pr_diff.own_files(web.raiz, web.main, web.cabeza)
    assert _veredicto(web) == RETENIDO


def _hacia(enlace: str, destino: str) -> str:
    """La ruta relativa que lleva de ``enlace`` a ``destino``."""
    subidas = enlace.count("/")
    return "/".join([".."] * subidas + [destino])


def test_package_json_y_package_lock_en_subcarpetas_como_enlaces_retienen(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    web = _enlazado(
        tmp_path / "web",
        doble_github,
        {
            "web/package.json": "../comun/package.json",
            "web/package-lock.json": "../comun/package-lock.json",
        },
        **{
            "comun/package.json": _texto(PAQUETE),
            "comun/package-lock.json": _texto(BLOQUEO),
        },
    )
    web.cambia({"comun/package.json": _paquete(devDependencies={"malo": "1.0.0"})})
    assert _veredicto(web) == RETENIDO


def test_un_enlace_ajeno_que_el_pr_no_toca_no_retiene_con_typescript_node(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    web = _enlazado(tmp_path / "web", doble_github, {"docs/leeme": "../AGENTS.md"})
    web.cambia({"b.txt": "otro\n"})
    assert _veredicto(web)[0] == "pasar"


def test_un_fichero_regular_con_nombre_de_npm_no_retiene(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    web = _enlazado(
        tmp_path / "web",
        doble_github,
        {},
        **{"web/package.json": PAQUETE_MIEMBRO, "web/.npmrc": "x=1\n"},
    )
    web.cambia({"b.txt": "otro\n"})
    assert pr_diff.symlinks(web.raiz, web.cabeza) == []
    assert _veredicto(web)[0] == "pasar"


def test_borrar_el_enlace_no_retiene_por_si_mismo_con_typescript_node(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    web = _enlazado(
        tmp_path / "web",
        doble_github,
        {"docs/leeme": "../AGENTS.md"},
    )
    web.cambia({"docs/leeme": None})
    assert pr_diff.symlinks(web.raiz, web.cabeza) == []
    assert _veredicto(web)[0] == "pasar"


def test_un_proyecto_solo_python_no_cambia_con_un_enlace_de_nombre_de_npm(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    solo = Proyecto(
        tmp_path / "solo",
        doble_github,
        enlaces={"web/package.json": "../AGENTS.md"},
    )
    solo.cambia({"b.txt": "otro\n"})
    assert _veredicto(solo)[0] == "pasar"
