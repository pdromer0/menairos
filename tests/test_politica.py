"""Tests de la decisión de ``politica`` (``pr_policy.decide``, T-09).

Cuándo un PR de la App necesita a Pedro (un test por motivo) y cuándo vale su
``aprobado-pedro`` para la cabeza, según los eventos del PR y la actividad de
su rama. Datos sintéticos.
"""

from pathlib import Path
from typing import Any

import pytest
from ayuda_politica import (
    CREADA,
    LOCK,
    OTRA_CUENTA,
    PRE_COMMIT,
    PYPROJECT,
    TOML,
    Proyecto,
    hora,
)
from ayuda_publicar import CUERPO_SEGUIMIENTO, TAREAS
from doble_github import APP_BOT, OWNER_ID, FakeGitHub

from menairos import pr_diff, pr_policy
from menairos.pr_diff import DiffError
from menairos.session_review import Refused


@pytest.fixture
def proyecto(tmp_path: Path, doble_github: FakeGitHub) -> Proyecto:
    return Proyecto(tmp_path / "proyecto", doble_github)


CRITICA = 'titulo: "Publicador"\n    critica: true\n    motivo_critica: "Decide algo"'


def _con_autonomia(texto: str) -> str:
    return TOML + f"\n[autonomia]\n{texto}\n"


def _otro(
    tmp_path: Path, doble: FakeGitHub, **opciones: Any
) -> Proyecto:  # un proyecto con otras tareas, otra rama u otra configuración
    return Proyecto(tmp_path / "otro", doble, **opciones)


# ── Sin motivos ─────────────────────────────────────────────────────────────


def test_un_pr_sin_motivos_pasa_sin_aprobacion(proyecto: Proyecto) -> None:
    decision = proyecto.decide()
    assert decision.as_json() == {
        "accion": "pasar",
        "pr": proyecto.pr,
        "sha": proyecto.cabeza,
        "main": proyecto.main,
        "motivos": [],
        "rutas": [],
        "dependencias": [],
        "identidad": None,
        "aprobacion": None,
    }


def test_un_pr_cerrado_no_da_nada(proyecto: Proyecto) -> None:
    proyecto.pull["state"] = "closed"
    decision = proyecto.decide()
    assert (decision.action, decision.sha) == ("nada", None)


@pytest.mark.parametrize(
    ("campo", "valor", "motivo"),
    [
        ("user", {"login": "ejemplo", "type": "User"}, "autor"),
        ("head", None, "otro-repo"),
        ("base", None, "otra-base"),
    ],
)
def test_un_pr_que_no_es_de_la_app_del_repo_y_contra_main_se_rechaza(
    proyecto: Proyecto, campo: str, valor: Any, motivo: str
) -> None:
    if campo == "user":
        proyecto.pull["user"] = valor
    elif campo == "head":
        proyecto.pull["head"]["repo"]["full_name"] = "otra/ejemplo"
    else:
        proyecto.pull["base"]["ref"] = "desarrollo"
    with pytest.raises(Refused) as rechazo:
        proyecto.decide()
    assert rechazo.value.reason == motivo


def test_una_cabeza_que_no_esta_en_el_checkout_es_un_error(proyecto: Proyecto) -> None:
    proyecto.pull["head"]["sha"] = "f" * 40
    with pytest.raises(DiffError, match="no está en el repositorio"):
        proyecto.decide()


# ── Motivos ─────────────────────────────────────────────────────────────────


def test_una_tarea_critica_se_retiene(tmp_path: Path, doble_github: FakeGitHub) -> None:
    critica = TAREAS.replace('titulo: "Publicador"', CRITICA)
    decision = _otro(tmp_path, doble_github, tareas=critica).decide()
    assert (decision.action, decision.reasons) == ("retener", ("critica",))


def test_la_critica_sale_del_yaml_de_main_y_no_del_de_la_rama(
    proyecto: Proyecto,
) -> None:
    critica = TAREAS.replace('titulo: "Publicador"', CRITICA)
    proyecto.cambia({"docs/specs/hito-1.tareas.yaml": critica})
    assert "critica" not in proyecto.decide().reasons


def test_una_critica_pasa_sin_pedro_si_autonomia_lo_dice(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    critica = TAREAS.replace('titulo: "Publicador"', CRITICA)
    toml = _con_autonomia("criticas_pasan_por_pedro = false")
    decision = _otro(tmp_path, doble_github, tareas=critica, toml=toml).decide()
    assert (decision.action, decision.reasons) == ("pasar", ())


@pytest.mark.parametrize(
    "fichero",
    [
        ".github/workflows/ci.yml",
        ".claude/settings.json",
        "AGENTS.md",
        "menairos.toml",
        ".Claude/settings.json",
        "agents.md",
    ],
)
def test_una_ruta_protegida_se_retiene(proyecto: Proyecto, fichero: str) -> None:
    proyecto.cambia({fichero: "cambiado\n"})
    decision = proyecto.decide()
    assert (decision.action, decision.reasons) == ("retener", ("rutas-protegidas",))
    assert decision.paths == (fichero,)


@pytest.mark.parametrize(
    "fichero",
    ["x/.github/workflows/a.yml", ".claudex/a.json", "docs/AGENTS.md", "AGENTS.mdx"],
)
def test_lo_que_solo_se_parece_a_una_ruta_protegida_pasa(
    proyecto: Proyecto, fichero: str
) -> None:
    proyecto.cambia({fichero: "algo\n"})
    assert proyecto.decide().action == "pasar"


@pytest.mark.parametrize(
    ("regla", "fichero", "retiene"),
    [
        ("./.claude/", ".claude/a.json", True),
        (".github/workflows/*.yml", ".github/workflows/x.yml", True),
        (".github/workflows/*.yml", ".github/workflows/x.yaml", False),
        ("/", "b.txt", False),
    ],
)
def test_las_reglas_con_punto_o_glob(
    tmp_path: Path, doble_github: FakeGitHub, regla: str, fichero: str, retiene: bool
) -> None:
    toml = _con_autonomia(f'rutas_protegidas = ["{regla}"]')
    otro = _otro(tmp_path, doble_github, toml=toml)
    otro.cambia({fichero: "x\n"})
    assert (otro.decide().action == "retener") is retiene


@pytest.mark.parametrize(
    ("regla", "fichero"),
    [
        ("paquetes/*/secretos", "paquetes/a/secretos/k.txt"),
        ("**/pyproject.toml", "pyproject.toml"),
        ("**/pyproject.toml", "paquetes/a/pyproject.toml"),
    ],
)
def test_un_glob_protege_tambien_lo_que_cuelga_de_el(
    tmp_path: Path, doble_github: FakeGitHub, regla: str, fichero: str
) -> None:
    toml = _con_autonomia(
        f'rutas_protegidas = ["{regla}"]\ndependencias_nuevas_pasan_por_pedro = false'
    )
    otro = _otro(tmp_path, doble_github, toml=toml)
    otro.cambia({fichero: "[project]\nname = 'x'\n"})
    assert otro.decide().paths == (fichero,)


def test_una_ruta_de_dependencias_que_no_es_utf8_es_ilegible(
    proyecto: Proyecto,
) -> None:
    found = pr_policy.new_dependencies(
        proyecto.raiz,
        ["python-uv"],
        proyecto.main,
        proyecto.cabeza,
        ["pa\ufffdq/pyproject.toml"],
    )
    assert found.reasons == ["dependencias-ilegibles"]


def test_un_renombrado_cuenta_por_sus_dos_lados(proyecto: Proyecto) -> None:
    proyecto.renombra("AGENTS.md", "docs/reglas.md")
    decision = proyecto.decide()
    assert decision.paths == ("AGENTS.md",)


def test_las_rutas_protegidas_salen_de_main_y_no_de_la_rama(
    proyecto: Proyecto,
) -> None:
    sin_rutas = _con_autonomia("rutas_protegidas = []")
    proyecto.cambia({"menairos.toml": sin_rutas, ".claude/a.json": "{}\n"})
    assert proyecto.decide().paths == (".claude/a.json", "menairos.toml")


def test_sin_rutas_protegidas_no_se_retiene_por_rutas(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    otro = _otro(tmp_path, doble_github, toml=_con_autonomia("rutas_protegidas = []"))
    otro.cambia({".github/workflows/ci.yml": "x\n"})
    assert otro.decide().action == "pasar"


NUEVO_PAQUETE = LOCK + (
    '\n[[package]]\nname = "Requests_Extra"\nversion = "1.0.0"\n'
    'source = { registry = "https://pypi.org/simple" }\n'
)


@pytest.mark.parametrize(
    ("ficheros", "esperadas"),
    [
        ({"uv.lock": NUEVO_PAQUETE}, ("requests-extra",)),
        (
            {
                "uv.lock": LOCK.replace(
                    "https://pypi.org/simple", "https://otro.example"
                )
            },
            ("jsonschema", "pytest"),
        ),
        (
            {
                "pyproject.toml": PYPROJECT.replace(
                    '"jsonschema>=4"', '"jsonschema>=4", "Nuevo.Paquete"'
                )
            },
            ("nuevo-paquete",),
        ),
        (
            {"pyproject.toml": PYPROJECT.replace('"pytest>=8"', '"pytest>=8", "otro"')},
            ("otro",),
        ),
        (
            {
                "pyproject.toml": PYPROJECT.replace(
                    '"jsonschema>=4"', '"jsonschema @ git+https://example.org/js"'
                )
            },
            ("jsonschema",),
        ),
        (
            {"pyproject.toml": PYPROJECT.replace('"uv_build>=0.9"', '"trampa"')},
            ("[build-system]",),
        ),
        (
            {
                "pyproject.toml": PYPROJECT
                + '\n[tool.uv.sources]\njsonschema = { git = "https://x" }\n'
            },
            ("[tool.uv]",),
        ),
        (
            {
                ".pre-commit-config.yaml": (
                    "repos:\n  - repo: https://github.com/pre-commit/pre-commit-hooks\n"
                    "    rev: v6.0.0\n    hooks: []\n  - repo: https://example.org/hooks\n"
                    "    rev: v1\n    hooks: []\n"
                )
            },
            ("https://example.org/hooks",),
        ),
        (
            {
                "pyproject.toml": PYPROJECT
                + '\n[tool.uv]\noverride-dependencies = ["x @ https://e/x.whl"]\n'
            },
            ("[tool.uv]",),
        ),
        ({"uv.toml": 'index-url = "https://otro.example/simple"\n'}, ("[uv.toml]",)),
        (
            {
                "paquetes/sub/pyproject.toml": (
                    '[project]\nname = "sub"\ndependencies = ["malo"]\n'
                )
            },
            ("malo",),
        ),
        (
            {
                ".pre-commit-config.yaml": PRE_COMMIT.replace(
                    "      - id: trailing-whitespace\n",
                    "      - id: trailing-whitespace\n"
                    "        additional_dependencies: [Paquete-Malo==1]\n",
                )
            },
            ("paquete-malo",),
        ),
        (
            {
                ".pre-commit-config.yaml": PRE_COMMIT
                + "  - repo: local\n    hooks:\n      - id: x\n"
                "        language: python\n        entry: x\n"
            },
            ("local", "local/x"),
        ),
        (
            {
                "pyproject.toml": PYPROJECT.replace(
                    '"jsonschema>=4"', '"jsonschema[format]>=4"'
                )
            },
            ("jsonschema",),
        ),
        (
            {
                ".pre-commit-config.yaml": PRE_COMMIT.replace(
                    '"foo==1"', '"foo[malo]==1"'
                )
            },
            ("foo",),
        ),
        (
            {
                ".pre-commit-config.yaml": PRE_COMMIT.replace(
                    '"foo==1"', '"foo @ git+https://e/foo"'
                )
            },
            ("foo",),
        ),
        (
            {
                ".pre-commit-config.yaml": PRE_COMMIT.replace(
                    "      - id: trailing-whitespace\n",
                    "      - id: trailing-whitespace\n        language: node\n"
                    '        additional_dependencies: ["foo==1"]\n',
                )
            },
            ("foo",),
        ),
    ],
)
def test_una_dependencia_nueva_se_retiene(
    proyecto: Proyecto, ficheros: dict[str, str | None], esperadas: tuple[str, ...]
) -> None:
    proyecto.cambia(ficheros)
    decision = proyecto.decide()
    assert (decision.action, decision.reasons) == ("retener", ("dependencia-nueva",))
    assert decision.packages == esperadas


@pytest.mark.parametrize(
    "ficheros",
    [
        {"uv.lock": LOCK.replace("4.20.0", "4.26.0")},
        {"pyproject.toml": PYPROJECT.replace('"jsonschema>=4"', '"jsonschema>=4.26"')},
        {".pre-commit-config.yaml": PRE_COMMIT.replace("v6.0.0", "v6.1.0")},
        {"uv.lock": None},
        {".pre-commit-config.yaml": PRE_COMMIT.replace('"foo==1"', '"foo==2"')},
        {"pyproject.toml": PYPROJECT.split("[build-system]")[0]},
        {"pyproject.toml": None},
    ],
)
def test_una_subida_de_version_o_quitar_no_es_dependencia_nueva(
    proyecto: Proyecto, ficheros: dict[str, str | None]
) -> None:
    proyecto.cambia(ficheros)
    assert proyecto.decide().action == "pasar"


@pytest.mark.parametrize(
    ("fichero", "texto"),
    [
        ("uv.lock", "esto = no es [toml"),
        ("pyproject.toml", "[project\n"),
        (".pre-commit-config.yaml", "repos: [\n"),
        (".pre-commit-config.yaml", "repos: 3\n"),
        ("pyproject.toml", "a = " + "[" * 5000 + "]" * 5000 + "\n"),
        (".pre-commit-config.yaml", "repos: " + "[" * 5000 + "]" * 5000 + "\n"),
        (".pre-commit-config.yaml", "a: &a [x, x]\nb: &b [*a, *a]\nrepos: []\n"),
        (
            ".pre-commit-config.yaml",
            "repos:\n  - repo: local\n    hooks:\n      - id: x\n"
            "        additional_dependencies: [3]\n",
        ),
    ],
)
def test_un_fichero_de_dependencias_ilegible_retiene(
    proyecto: Proyecto, fichero: str, texto: str
) -> None:
    proyecto.cambia({fichero: texto})
    decision = proyecto.decide()
    assert decision.action == "retener"
    assert "dependencias-ilegibles" in decision.reasons


_MIEMBRO = '[project]\nname = "sub"\ndependencies = ["malo"]\n'
_NUEVO_LOCK = LOCK + (
    '\n[[package]]\nname = "Requests_Extra"\nversion = "1.0.0"\n'
    'source = { registry = "https://pypi.org/simple" }\n'
)


@pytest.mark.parametrize(
    ("fichero", "destino", "texto"),
    [
        ("uv.lock", "version=1", _NUEVO_LOCK),
        ("uv.lock", LOCK, None),  # el mismo texto: solo cambia el modo
        (
            "pyproject.toml",
            "version=1",
            PYPROJECT.replace('"jsonschema>=4"', '"jsonschema>=4", "malo"'),
        ),
        ("uv.toml", "version=1", 'index-url = "https://otro.example/simple"\n'),
        (".pre-commit-config.yaml", "repos: []", PRE_COMMIT),
        ("paquetes/sub/pyproject.toml", "version=1", _MIEMBRO),
        ("paquetes/sub/uv.lock", "version=1", _NUEVO_LOCK),
        ("paquetes/sub/uv.toml", "version=1", 'index-url = "https://o.example/"\n'),
    ],
)
def test_un_enlace_simbolico_que_parece_toml_o_yaml_es_ilegible(
    proyecto: Proyecto, fichero: str, destino: str, texto: str | None
) -> None:
    """git da el texto del destino; ``uv`` y ``pre-commit`` siguen el enlace (#182)."""
    if texto is not None:
        carpeta = fichero.rpartition("/")[0]
        proyecto.cambia({f"{carpeta}/{destino}" if carpeta else destino: texto})
    proyecto.enlaza(fichero, destino)
    decision = proyecto.decide()
    assert (decision.action, decision.reasons, decision.packages) == (
        "retener",
        ("dependencias-ilegibles",),
        (),
    )


def test_un_pre_commit_enlazado_es_ilegible_solo_con_base(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    toml = TOML.replace('["base", "python-uv"]', '["base"]')
    otro = _otro(tmp_path, doble_github, toml=toml)
    otro.enlaza(".pre-commit-config.yaml", "repos: []")
    assert otro.decide().reasons == ("dependencias-ilegibles",)


def test_un_enlace_en_la_base_es_ilegible(proyecto: Proyecto) -> None:
    """Leído como su destino, el bloqueo de antes quedaría vacío y todo sería nuevo."""
    enlace = proyecto.enlaza("uv.lock", "version=1")
    proyecto.cambia({"uv.lock": None})  # escribir en el enlace escribiría en su destino
    regular = proyecto.cambia({"uv.lock": LOCK})
    assert pr_diff.file_mode(proyecto.raiz, regular, "uv.lock") == "100644"
    found = pr_policy.new_dependencies(
        proyecto.raiz, ["python-uv"], enlace, regular, ["uv.lock"]
    )
    assert (found.reasons, found.packages) == (["dependencias-ilegibles"], [])


def test_un_fichero_de_dependencias_ejecutable_se_lee(proyecto: Proyecto) -> None:
    proyecto.cambia({"uv.lock": _NUEVO_LOCK}, ejecutables=("uv.lock",))
    decision = proyecto.decide()
    assert (decision.reasons, decision.packages) == (
        ("dependencia-nueva",),
        ("requests-extra",),
    )


def test_una_plantilla_sin_lector_retiene_siempre(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    toml = TOML.replace('["base", "python-uv"]', '["base", "rust-cargo"]')
    decision = _otro(tmp_path, doble_github, toml=toml).decide()
    assert (decision.action, decision.reasons) == (
        "retener",
        ("dependencias-sin-lector",),
    )


def test_sin_pasar_por_pedro_las_dependencias_no_retienen(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    toml = _con_autonomia("dependencias_nuevas_pasan_por_pedro = false")
    otro = _otro(tmp_path, doble_github, toml=toml)
    otro.cambia({"uv.lock": NUEVO_PAQUETE})
    assert otro.decide().action == "pasar"


SEGUIMIENTO = CUERPO_SEGUIMIENTO


def _cierre(tmp_path: Path, doble: FakeGitHub, toml: str = TOML) -> Proyecto:
    otro = _otro(tmp_path, doble, rama="chore/h1-cierre", toml=toml)
    doble.issues[1]["body"] = SEGUIMIENTO
    return otro


def test_el_pr_de_cierre_se_retiene_sea_cual_sea_la_autonomia(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    toml = _con_autonomia(
        "criticas_pasan_por_pedro = false\n"
        "dependencias_nuevas_pasan_por_pedro = false\nrutas_protegidas = []"
    )
    decision = _cierre(tmp_path, doble_github, toml).decide()
    assert (decision.action, decision.reasons) == ("retener", ("cierre",))


def test_el_pr_de_cierre_pasa_con_la_aprobacion_de_pedro(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    cierre = _cierre(tmp_path, doble_github)
    cierre.aprueba()
    assert cierre.decide().action == "pasar"


def test_una_rama_casi_de_cierre_no_es_la_de_cierre(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    otro = _otro(tmp_path, doble_github, rama="chore/h01-cierre")
    doble_github.issues[1]["body"] = SEGUIMIENTO
    decision = otro.decide()
    assert decision.reasons == ("sin-identidad",)


@pytest.mark.parametrize(
    ("cuerpo", "motivo"),
    [
        ("Sin la línea.\n", "sin-closes"),
        ("## Closes #1\n\n## Closes #1\n", "sin-closes"),
    ],
)
def test_un_pr_sin_identidad_se_retiene(
    proyecto: Proyecto, cuerpo: str, motivo: str
) -> None:
    proyecto.pull["body"] = cuerpo
    decision = proyecto.decide()
    assert (decision.action, decision.reasons) == ("retener", ("sin-identidad",))
    assert decision.identity == motivo


def test_un_pr_sin_identidad_pasa_con_la_aprobacion(proyecto: Proyecto) -> None:
    proyecto.pull["body"] = "Sin la línea.\n"
    proyecto.aprueba()
    assert proyecto.decide().action == "pasar"


def test_varios_motivos_salen_todos_en_orden(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    critica = TAREAS.replace('titulo: "Publicador"', CRITICA)
    otro = _otro(tmp_path, doble_github, tareas=critica)
    otro.cambia({"uv.lock": NUEVO_PAQUETE, "AGENTS.md": "otras\n"})
    assert otro.decide().reasons == ("critica", "rutas-protegidas", "dependencia-nueva")


# ── La aprobación ───────────────────────────────────────────────────────────


@pytest.fixture
def retenido(proyecto: Proyecto) -> Proyecto:
    """Un PR que necesita a Pedro: toca AGENTS.md (push a las 10:05)."""
    proyecto.cambia({"AGENTS.md": "otras\n"}, hora(5))
    return proyecto


def test_la_aprobacion_de_pedro_posterior_a_la_cabeza_lo_deja_pasar(
    retenido: Proyecto,
) -> None:
    retenido.aprueba(hora(10))
    decision = retenido.decide()
    assert decision.action == "pasar"
    assert decision.approval is not None
    assert (decision.approval.head, decision.approval.kept) == (retenido.cabeza, False)
    assert decision.approval.at == hora(10)


def test_sin_eventos_la_etiqueta_puesta_no_basta(retenido: Proyecto) -> None:
    etiqueta = {"name": "aprobado-pedro", "color": "0e8a16"}
    retenido.doble.add_label("aprobado-pedro")
    retenido.doble.issues[retenido.pr]["labels"].append(etiqueta)
    assert retenido.decide().action == "retener"


def test_con_el_evento_pero_sin_la_etiqueta_se_retiene(retenido: Proyecto) -> None:
    retenido.aprueba(hora(10))
    retenido.doble.issues[retenido.pr]["labels"] = []
    assert retenido.decide().action == "retener"


@pytest.mark.parametrize(
    "actor",
    [
        APP_BOT,
        OTRA_CUENTA,
        {"login": "ejemplo", "type": "User", "id": OWNER_ID + 1},
        {"login": "ejemplo", "type": "Bot", "id": OWNER_ID},
        {"login": "EJEMPLO", "type": "User", "id": str(OWNER_ID)},
        {"login": "ejemplo", "type": "User"},
        None,
    ],
)
def test_puesta_por_otra_cuenta_sigue_retenido(retenido: Proyecto, actor: Any) -> None:
    retenido.doble.add_event(retenido.pr, "labeled", actor=actor, created_at=hora(10))
    assert retenido.decide().action == "retener"


def test_el_login_de_pedro_en_otras_mayusculas_vale(retenido: Proyecto) -> None:
    actor = {"login": "Ejemplo", "type": "User", "id": OWNER_ID}
    retenido.aprueba(hora(10), actor=actor)
    assert retenido.decide().action == "pasar"


def test_un_login_con_el_signo_kelvin_no_es_el_de_pedro() -> None:
    """En Python, el signo Kelvin (U+212A) en minúsculas es «k» (lección de T-19)."""
    actor = {"login": "\u212alo", "type": "User"}
    assert pr_policy._login(actor) is None  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize("quien", [None, OTRA_CUENTA, APP_BOT])
def test_quitarla_despues_lo_vuelve_a_retener(retenido: Proyecto, quien: Any) -> None:
    retenido.aprueba(hora(10))
    retenido.quita(hora(20), actor=quien)
    assert retenido.decide().action == "retener"


def test_reaplicada_por_otra_cuenta_sigue_retenido(retenido: Proyecto) -> None:
    retenido.aprueba(hora(10))
    retenido.quita(hora(20))
    retenido.aprueba(hora(25), actor=APP_BOT)
    assert retenido.decide().action == "retener"


def test_un_labeled_de_otra_cuenta_tras_el_de_pedro_lo_retiene(
    retenido: Proyecto,
) -> None:
    retenido.aprueba(hora(10))
    retenido.doble.add_event(
        retenido.pr, "labeled", actor=OTRA_CUENTA, created_at=hora(15)
    )
    assert retenido.decide().action == "retener"


def test_quitarla_y_volver_a_ponerla_pedro_vale(retenido: Proyecto) -> None:
    retenido.aprueba(hora(10))
    retenido.quita(hora(20))
    retenido.aprueba(hora(25))
    assert retenido.decide().action == "pasar"


def test_cuenta_el_ultimo_labeled_de_pedro_y_no_el_primero(proyecto: Proyecto) -> None:
    proyecto.aprueba(hora(1))
    proyecto.quita(hora(2))
    proyecto.cambia({"AGENTS.md": "otras\n"}, hora(5))
    proyecto.aprueba(hora(10))
    decision = proyecto.decide()
    assert decision.action == "pasar"
    assert decision.approval is not None and decision.approval.at == hora(10)


def test_los_eventos_se_ordenan_por_su_fecha(retenido: Proyecto) -> None:
    """La API no promete el orden: un unlabeled listado antes pero posterior."""
    retenido.aprueba(hora(10))
    retenido.quita(hora(20))
    eventos = retenido.doble.events[retenido.pr]
    eventos.reverse()
    retenido.doble.issues[retenido.pr]["labels"].append(
        {"name": "aprobado-pedro", "color": "0e8a16"}
    )
    assert retenido.decide().action == "retener"


def test_un_push_posterior_a_la_aprobacion_lo_vuelve_a_retener(
    retenido: Proyecto,
) -> None:
    retenido.aprueba(hora(10))
    retenido.cambia({"d.txt": "más\n"}, hora(15))
    assert retenido.decide().action == "retener"


def test_un_push_en_el_mismo_segundo_cuenta_como_posterior(retenido: Proyecto) -> None:
    retenido.cambia({"d.txt": "más\n"}, hora(10))
    retenido.aprueba(hora(10))
    assert retenido.decide().action == "retener"
    retenido.quita(hora(11))
    retenido.aprueba(hora(11))
    assert retenido.decide().action == "pasar"


def test_la_actualizacion_sin_cambio_propio_conserva_la_aprobacion(
    retenido: Proyecto,
) -> None:
    aprobada = retenido.cabeza
    retenido.aprueba(hora(10))
    retenido.avanza_main()
    retenido.actualiza(hora(15))
    decision = retenido.decide()
    assert decision.action == "pasar"
    assert decision.approval is not None
    assert (decision.approval.head, decision.approval.kept) == (aprobada, True)


def test_una_actualizacion_con_un_cambio_propio_no_la_conserva(
    retenido: Proyecto,
) -> None:
    retenido.aprueba(hora(10))
    retenido.avanza_main()
    retenido.actualiza(hora(15))
    retenido.cambia({"e.txt": "propio\n"}, hora(16))
    assert retenido.decide().action == "retener"


def test_un_push_forzado_con_el_mismo_parche_no_la_conserva(
    retenido: Proyecto,
) -> None:
    from ayuda_stacks import git

    aprobada = retenido.cabeza
    retenido.aprueba(hora(10))
    git(retenido.raiz, "switch", "-q", "--detach", retenido.main)
    git(retenido.raiz, "cherry-pick", "-x", f"{retenido.main}..{aprobada}")
    git(retenido.raiz, "commit", "-q", "--allow-empty", "-m", "vacío")
    otra = git(retenido.raiz, "rev-parse", "HEAD").strip()
    git(retenido.raiz, "switch", "-q", "main")
    retenido.fuerza(otra, hora(15))
    assert retenido.decide().action == "retener"


def test_volver_a_la_cabeza_aprobada_con_un_push_forzado_la_conserva(
    retenido: Proyecto,
) -> None:
    """P6: lo que cuenta es el contenido aprobado."""
    aprobada = retenido.cabeza
    retenido.aprueba(hora(10))
    retenido.cambia({"d.txt": "más\n"}, hora(15))
    retenido.fuerza(aprobada, hora(20))
    assert retenido.decide().action == "pasar"


def test_sin_actividad_anterior_al_evento_no_hay_aprobacion(
    retenido: Proyecto,
) -> None:
    retenido.aprueba(CREADA)
    assert retenido.decide().action == "retener"


def test_una_rama_borrada_antes_del_evento_no_tiene_cabeza(
    retenido: Proyecto,
) -> None:
    retenido.doble.add_activity(retenido.rama, "branch_deletion", "0" * 40, hora(8))
    retenido.aprueba(hora(10))
    assert retenido.decide().action == "retener"


def test_una_cabeza_aprobada_que_no_esta_en_el_repo_retiene_sin_error(
    retenido: Proyecto,
) -> None:
    retenido.doble.add_activity(retenido.rama, "push", "e" * 40, hora(8))
    retenido.aprueba(hora(10))
    assert retenido.decide().action == "retener"


def test_la_actividad_es_de_la_rama_del_pr(retenido: Proyecto) -> None:
    retenido.doble.add_activity("otra-rama", "push", "e" * 40, hora(9))
    retenido.aprueba(hora(10))
    assert retenido.decide().action == "pasar"


def test_se_leen_todas_las_paginas_de_eventos(retenido: Proyecto) -> None:
    """Los de otras etiquetas llenan las primeras páginas; el de Pedro va el último."""
    for segundo in range(110):
        retenido.doble.add_event(
            retenido.pr, "labeled", "otra", created_at=hora(9, segundo % 60)
        )
    retenido.aprueba(hora(10))
    assert retenido.decide().action == "pasar"


def test_se_lee_toda_la_actividad(retenido: Proyecto) -> None:
    """31 actualizaciones tras la aprobación: su cabeza sale en la 2.ª página."""
    retenido.aprueba(hora(10))
    for numero in range(31):
        retenido.avanza_main(f"c{numero}.txt")
        retenido.actualiza(hora(11, numero))
    decision = retenido.decide()
    assert decision.action == "pasar"
    assert decision.approval is not None and decision.approval.kept


def test_en_un_repo_de_organizacion_siempre_retiene(retenido: Proyecto) -> None:
    retenido.pull["base"]["repo"]["owner"]["type"] = "Organization"
    retenido.aprueba(hora(10))
    assert retenido.decide().action == "retener"


def test_una_fecha_ilegible_retiene(retenido: Proyecto) -> None:
    retenido.aprueba("ayer")
    assert retenido.decide().action == "retener"


# ── Enlaces que uv sigue (R1 y R2 del #188) ─────────────────────────────────

_INDICE = 'index-url = "https://o.example/simple"\n'
_PROYECTO_COMUN = '[project]\nname = "sub"\ndependencies = []\n'
RETENIDO = ("retener", ("dependencias-ilegibles",), ())


def _veredicto(decision: Any) -> tuple[Any, ...]:
    return (decision.action, decision.reasons, decision.packages)


@pytest.mark.parametrize(
    ("enlace", "destino", "iniciales", "cambio"),
    [
        (
            "uv.toml",
            "config/indice",
            {"config/indice": 'index-url = "https://a.example/simple"\n'},
            {"config/indice": _INDICE},
        ),
        (
            "paquetes/sub/pyproject.toml",
            "../../comun/proyecto.toml",
            {"comun/proyecto.toml": _PROYECTO_COMUN},
            {"comun/proyecto.toml": _MIEMBRO},
        ),
        (
            "paquetes/sub/uv.lock",
            "../../comun/uv.lock",
            {"comun/uv.lock": LOCK},
            {"comun/uv.lock": _NUEVO_LOCK},
        ),
        (
            "paquetes/sub/uv.toml",
            "../../comun/uv.toml",
            {"comun/uv.toml": "version=1"},
            {"comun/uv.toml": _INDICE},
        ),
        (
            "pyproject.toml",
            "comun/proyecto.toml",
            {"comun/proyecto.toml": PYPROJECT},
            {
                "comun/proyecto.toml": PYPROJECT.replace(
                    '"jsonschema>=4"', '"jsonschema>=4", "malo"'
                )
            },
        ),
        (
            ".pre-commit-config.yaml",
            "comun/pre-commit.yaml",
            {"comun/pre-commit.yaml": PRE_COMMIT},
            {
                "comun/pre-commit.yaml": PRE_COMMIT
                + "  - repo: https://e/h\n    rev: v1\n    hooks: []\n"
            },
        ),
    ],
    ids=[
        "uv.toml-raiz",
        "pyproject-de-miembro",
        "uv.lock-de-miembro",
        "uv.toml-de-miembro",
        "pyproject-raiz",
        "pre-commit-raiz",
    ],
)
def test_un_enlace_de_main_que_el_pr_no_toca_retiene_si_cambia_su_destino(
    tmp_path: Path,
    doble_github: FakeGitHub,
    enlace: str,
    destino: str,
    iniciales: dict[str, str],
    cambio: dict[str, str | None],
) -> None:
    """R1: ``uv`` sigue el enlace y lee lo que el PR cambió en su destino."""
    enlazado = Proyecto(
        tmp_path / "enlazado",
        doble_github,
        iniciales=iniciales,
        enlaces={enlace: destino},
    )
    assert enlace in pr_diff.symlinks(enlazado.raiz, enlazado.main)
    enlazado.cambia(cambio)
    assert enlace not in pr_diff.own_files(
        enlazado.raiz, enlazado.main, enlazado.cabeza
    )
    assert _veredicto(enlazado.decide()) == RETENIDO


def test_un_enlace_a_una_carpeta_que_añade_un_miembro_de_workspace_retiene(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    """R2: el PR solo añade ``paquetes/nuevo``; ``uv sync`` instalaría ``malo``."""
    enlazado = Proyecto(
        tmp_path / "enlazado",
        doble_github,
        iniciales={"herramientas/x/pyproject.toml": _MIEMBRO},
    )
    assert _veredicto(enlazado.decide())[0] == "pasar"
    enlazado.enlaza("paquetes/nuevo", "../herramientas/x")
    assert _veredicto(enlazado.decide()) == RETENIDO


def test_cualquier_enlace_del_diff_propio_retiene_con_python_uv(
    proyecto: Proyecto,
) -> None:
    proyecto.enlaza("docs/leeme", "../AGENTS.md")
    assert _veredicto(proyecto.decide()) == RETENIDO


def test_un_enlace_ajeno_que_el_pr_no_toca_no_retiene(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    enlazado = Proyecto(
        tmp_path / "enlazado", doble_github, enlaces={"docs/leeme": "../AGENTS.md"}
    )
    enlazado.cambia({"b.txt": "otro\n"})
    assert _veredicto(enlazado.decide())[0] == "pasar"


def test_un_fichero_regular_con_nombre_de_dependencias_no_retiene(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    regular = Proyecto(
        tmp_path / "regular",
        doble_github,
        iniciales={"paquetes/sub/pyproject.toml": _PROYECTO_COMUN},
    )
    regular.cambia({"b.txt": "otro\n"})
    assert _veredicto(regular.decide())[0] == "pasar"
    assert pr_diff.symlinks(regular.raiz, regular.cabeza) == []


def test_borrar_el_enlace_no_retiene_por_si_mismo(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    enlazado = Proyecto(
        tmp_path / "enlazado",
        doble_github,
        iniciales={"config/indice": _INDICE},
        enlaces={"uv.toml": "config/indice"},
    )
    enlazado.cambia({"uv.toml": None})
    assert pr_diff.symlinks(enlazado.raiz, enlazado.cabeza) == []
    assert _veredicto(enlazado.decide())[0] == "pasar"


def test_sin_python_uv_los_enlaces_no_cambian_nada(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    solo_base = TOML.replace('["base", "python-uv"]', '["base"]')
    otro = Proyecto(
        tmp_path / "otro",
        doble_github,
        toml=solo_base,
        enlaces={"uv.toml": "AGENTS.md"},
    )
    otro.enlaza("docs/leeme", "../AGENTS.md")
    assert _veredicto(otro.decide())[0] == "pasar"


def test_symlinks_lista_solo_enlaces_de_todo_el_arbol(
    tmp_path: Path, doble_github: FakeGitHub
) -> None:
    enlazado = Proyecto(
        tmp_path / "enlazado",
        doble_github,
        iniciales={"a/b/real.txt": "x\n"},
        enlaces={"z.link": "a", "a/b/otro.link": "real.txt"},
    )
    assert pr_diff.symlinks(enlazado.raiz, enlazado.main) == ["a/b/otro.link", "z.link"]
    with pytest.raises(DiffError):
        pr_diff.symlinks(enlazado.raiz, "main")
