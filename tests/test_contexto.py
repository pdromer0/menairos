"""Tests de menairos contexto (T-19): filtro, paradas, modo, entorno y desfase.

El proyecto es el ejemplo congelado de tests/data/spec_publicar/ejemplo, y cada
issue lleva el cuerpo que le pondría spec publicar. GitHub es siempre el doble.
"""

import inspect
import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

import doble_github
import pytest
from doble_github import APP_BOT, IMPOSTOR_BOT, OWNER, FakeGitHub, user

from menairos import github, markdown, stacks, task_context
from menairos.cli import main
from menairos.environment.github_settings import APP_BOT_ID, APP_ID
from menairos.models import DEFAULT_EFFORT, launch_command, model_choice
from menairos.schemas import apply_defaults, load_document, load_schema
from menairos.spec_validation import UsageError
from menairos.task_context import (
    ACTIONS_VARIABLE,
    APP_LOGIN,
    CLOUD_VARIABLE,
    SPEC_MAX,
    Context,
    build_context,
    is_app,
    is_trusted,
    read_ranges,
)
from menairos.task_issues import RenderedIssue, render

EJEMPLO = Path(__file__).resolve().parent / "data" / "spec_publicar" / "ejemplo"
REPO = "pdromer0/menairos-prueba"
DUENO = "pdromer0"
TAREAS = "docs/specs/hito-0.tareas.yaml"
SPEC = "docs/specs/hito-0.md"
APP = APP_BOT
AJENO = user("otra-persona")
SECRETO = "TEXTO-AJENO-7391"
MARCA = (
    "<!-- menairos:comentario tipo=sesion hito=1 tarea=T-03 papel=implementar "
    "intento=1 ejecucion=123 huella=44136fa355b3678a -->"
)
"""La marca de un comentario de la App, literal (la de app_comments, T-05)."""
NUBE = {"CLAUDE_CODE_REMOTE": "true"}


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    destino = tmp_path / "proyecto"
    shutil.copytree(EJEMPLO, destino)
    return destino


@pytest.fixture
def doble(doble_github: FakeGitHub) -> FakeGitHub:
    doble_github.repo = REPO
    for nombre in (
        "modo:manual",
        "modo:didactico",
        "modo:automatico",
        "modo:didáctico",
        "tipo:tarea",
    ):
        doble_github.add_label(nombre)
    return doble_github


# ── Ayudas ──────────────────────────────────────────────────────────────────


def _issue(raiz: Path, tid: str) -> RenderedIssue:
    documento = apply_defaults("tareas", load_document(raiz / TAREAS))
    [tarea] = [t for t in documento["tareas"] if t["id"] == tid]
    return render(tarea, milestone=0, repo=REPO, tasks_file=TAREAS)


def _publica(doble: FakeGitHub, raiz: Path, tid: str = "T-01", **datos: Any) -> int:
    """Añade el issue de la tarea como lo dejaría spec publicar; da su número."""
    issue = _issue(raiz, tid)
    campos: dict[str, Any] = {"title": issue.title, "body": issue.body, **datos}
    return doble.add_issue(**campos)["number"]


def _cambia(raiz: Path, fichero: str, viejo: str, nuevo: str) -> None:
    ruta = raiz / fichero
    texto = ruta.read_text(encoding="utf-8")
    assert viejo in texto
    ruta.write_text(texto.replace(viejo, nuevo, 1), encoding="utf-8")


def _codigos(avisos: list[dict[str, Any]]) -> list[str]:
    return [aviso["codigo"] for aviso in avisos]


def _solo_lee(doble: FakeGitHub) -> None:
    assert doble.calls
    assert {llamada.method for llamada in doble.calls} == {"GET"}


def _para(contexto: Context, *codigos: str) -> None:
    """Para con esos motivos, y sin ningún texto largo."""
    assert not contexto.ok
    assert _codigos(contexto.errors) == list(codigos)
    assert contexto.comments is None
    assert contexto.specification is None
    if contexto.issue is not None:
        assert contexto.issue["cuerpo"] is None


# ── El filtro (punto 18) ────────────────────────────────────────────────────


def test_el_login_de_la_app() -> None:
    assert APP_LOGIN == "menairos-agente[bot]"


def test_los_ids_de_la_app_son_los_vistos_en_t26() -> None:
    """hito-0.md, anexo de T-26: la App 5980951 y su usuario 362780672."""
    assert (APP_ID, APP_BOT_ID) == (5980951, 362780672)
    assert doble_github.APP_ID == APP_ID
    assert doble_github.APP_BOT["id"] == APP_BOT_ID


def test_los_ids_de_la_app_no_se_pasan_por_parametro() -> None:
    assert list(inspect.signature(is_trusted).parameters) == ["item", "owner"]
    assert list(inspect.signature(is_app).parameters) == ["item"]


# Datos literales (no las constantes que se prueban): T-26 los vio así.
BOT = {"login": "menairos-agente[bot]", "type": "Bot", "id": 362780672}
VIA = {"id": 5980951, "slug": "menairos-agente"}
OTRA_VIA = {"id": 1234567, "slug": "otra-app"}
OTRO_BOT = {"login": "menairos-agente[bot]", "type": "Bot", "id": 987654321}


@pytest.mark.parametrize(
    ("objeto", "dueno"),
    [
        ({"user": user("pdromer0")}, "pdromer0"),
        ({"user": user("PDRomer0")}, "pdromer0"),
        ({"user": user("pdromer0")}, "PDROMER0"),
        ({"user": BOT}, "pdromer0"),  # un PR o una revisión: sin performed_via
        ({"user": BOT, "performed_via_github_app": None}, "pdromer0"),
        ({"user": BOT, "performed_via_github_app": VIA}, "pdromer0"),
        ({"user": BOT | {"login": "Menairos-Agente[bot]"}}, "pdromer0"),
        # Basta uno de los dos ids (hito-1.md 1.3).
        ({"user": OTRO_BOT, "performed_via_github_app": VIA}, "pdromer0"),
        ({"user": BOT, "performed_via_github_app": OTRA_VIA}, "pdromer0"),
    ],
)
def test_entran_el_dueno_y_la_app(objeto: dict[str, Any], dueno: str) -> None:
    assert is_trusted(objeto, dueno)


@pytest.mark.parametrize(
    "objeto",
    [
        # Otra App que tomó el nombre: el mismo login y otro id.
        {"user": OTRO_BOT},
        {"user": OTRO_BOT, "performed_via_github_app": None},
        {"user": OTRO_BOT, "performed_via_github_app": OTRA_VIA},
        # Los ids, solo como enteros.
        {"user": BOT | {"id": 362780672.0}},
        {"user": BOT | {"id": "362780672"}},
        {"user": BOT | {"id": True}},
        {"user": BOT | {"id": None}},
        {"user": OTRO_BOT, "performed_via_github_app": {"id": 5980951.0}},
        {"user": OTRO_BOT, "performed_via_github_app": {"id": "5980951"}},
        {"user": OTRO_BOT, "performed_via_github_app": 5980951},
        # performed_via_github_app es del objeto, no del usuario.
        {"user": OTRO_BOT | {"performed_via_github_app": VIA}},
        # Un usuario con el login de la App.
        {"user": BOT | {"type": "User"}},
        {"user": BOT | {"type": "User"}, "performed_via_github_app": VIA},
        # Otro login con los ids de la App.
        {"user": BOT | {"login": "otro[bot]"}},
        {"user": BOT | {"login": "otro[bot]"}, "performed_via_github_app": VIA},
        {"user": BOT | {"login": "menairos-agente"}},
        {"user": user("otra-persona"), "performed_via_github_app": VIA},
        {"user": None, "performed_via_github_app": VIA},
        # El usuario a secas no es un objeto escrito por nadie.
        BOT,
        None,
        "menairos-agente[bot]",
    ],
)
def test_la_app_necesita_login_tipo_y_uno_de_sus_ids(objeto: Any) -> None:
    assert not is_app(objeto)
    assert not is_trusted(objeto, "pdromer0")


@pytest.mark.parametrize(
    "objeto",
    [
        {"user": BOT},
        {"user": BOT, "performed_via_github_app": VIA},
        {"user": OTRO_BOT, "performed_via_github_app": VIA},
    ],
)
def test_es_de_la_app(objeto: dict[str, Any]) -> None:
    assert is_app(objeto)


def test_el_dueno_no_es_la_app() -> None:
    assert not is_app({"user": user("pdromer0")})


@pytest.mark.parametrize(
    "autor",
    [
        None,
        {},
        "kiko",
        {"login": "kiko"},
        {"type": "User"},
        {"login": None, "type": "User"},
        {"login": ["kiko"], "type": "User"},
        {"login": "kiko", "type": None},
        user(""),
        user("ghost"),
        user("kiko1"),
        user("xkiko"),
        user("kik"),
        user("ki-ko"),
        user("kiko-"),
        user(" kiko"),
        user("kiko\n"),
        user(f"{chr(0x212A)}iko"),  # el signo Kelvin: en minúsculas es «k»
        user(f"k{chr(0x456)}ko"),  # la i cirílica
        user("kiko", "Bot"),
        user("kiko", "Organization"),
        user("kiko", "user"),
        user("kiko[bot]", "Bot"),
        user("menairos-agente"),
        user("menairos-agente", "Bot"),
        user("menairos-agente[bot]"),
        user("menairos-agente2[bot]", "Bot"),
        user("xmenairos-agente[bot]", "Bot"),
        user("menairos-agente[bot]x", "Bot"),
        user("dependabot[bot]", "Bot"),
        user("github-actions[bot]", "Bot"),
    ],
)
def test_no_entra_nadie_mas(autor: Any) -> None:
    assert not is_trusted({"user": autor}, "kiko")
    assert not is_trusted(autor, "kiko")  # el usuario a secas tampoco


def test_solo_pasan_los_comentarios_validos_y_se_cuenta_el_resto(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    primero = doble.add_comment(n, "del dueño\r\ncon CRLF", user("PDRomer0"))
    ajenos = [
        AJENO,
        None,
        user("ghost"),
        user(f"{DUENO}-"),
        user("dependabot[bot]", "Bot"),
        user("menairos-agente"),
        IMPOSTOR_BOT,
    ]
    for autor in ajenos:
        doble.add_comment(n, SECRETO, autor)
    doble.add_comment(n, "de la App, sin marca", APP)
    doble.add_comment(n, f"{MARCA}\nde la App", APP)
    contexto = build_context(raiz, n)
    assert contexto.ok
    assert contexto.comments is not None
    assert contexto.comments["ignorados"] == len(ajenos) + 1
    assert contexto.comments["validos"][0] == {
        "autor": "PDRomer0",
        "fecha": "2026-01-02T03:04:05Z",
        "url": primero["html_url"],
        "texto": "del dueño\ncon CRLF",
    }
    assert [c["texto"] for c in contexto.comments["validos"][1:]] == [
        f"{MARCA}\nde la App"
    ]
    assert SECRETO not in str(contexto)
    _solo_lee(doble)


def test_comentarios_en_la_segunda_pagina(doble: FakeGitHub, raiz: Path) -> None:
    n = _publica(doble, raiz)
    for _ in range(100):
        doble.add_comment(n, SECRETO, AJENO)
    doble.add_comment(n, "en la segunda página")
    doble.add_comment(n, SECRETO, AJENO)
    contexto = build_context(raiz, n)
    assert contexto.comments is not None
    assert [c["texto"] for c in contexto.comments["validos"]] == [
        "en la segunda página"
    ]
    assert contexto.comments["ignorados"] == 101
    assert SECRETO not in str(contexto)


@pytest.mark.parametrize(
    "cuerpo",
    [
        f"{MARCA}\nresto",
        f"{MARCA}\r\nresto",
        MARCA,
        MARCA.replace("tipo=sesion", "tipo=fallo"),
        MARCA.replace("tipo=sesion", "tipo=revision"),
    ],
    ids=["lf", "crlf", "sola", "fallo", "revision"],
)
def test_un_comentario_de_la_app_con_su_marca_llega(
    doble: FakeGitHub, raiz: Path, cuerpo: str
) -> None:
    n = _publica(doble, raiz)
    doble.add_comment(n, cuerpo, APP)
    contexto = build_context(raiz, n)
    assert contexto.comments is not None
    assert contexto.comments["ignorados"] == 0
    assert [c["autor"] for c in contexto.comments["validos"]] == [APP_LOGIN]


@pytest.mark.parametrize(
    "cuerpo",
    [
        SECRETO,
        f"{SECRETO}\n{MARCA}",
        f" {MARCA}\n{SECRETO}",
        f"\ufeff{MARCA}\n{SECRETO}",
        f"{MARCA.replace('tipo=sesion', 'tipo=anuncio')}\n{SECRETO}",
        f"{MARCA.replace('huella=44136fa355b3678a', 'huella=xyz')}\n{SECRETO}",
        f"<!-- menairos:comentario {SECRETO} -->",
        "",
        None,
    ],
    ids=[
        "sin-marca",
        "en-la-2a-linea",
        "con-espacio",
        "con-bom",
        "tipo-invalido",
        "huella-invalida",
        "solo-el-prefijo",
        "vacio",
        "sin-cuerpo",
    ],
)
def test_un_comentario_de_la_app_sin_su_marca_se_ignora(
    doble: FakeGitHub, raiz: Path, cuerpo: str | None
) -> None:
    n = _publica(doble, raiz)
    doble.add_comment(n, cuerpo, APP)  # pyright: ignore[reportArgumentType]
    contexto = build_context(raiz, n)
    assert contexto.ok
    assert contexto.comments == {"validos": [], "ignorados": 1}
    assert SECRETO not in str(contexto)


def test_al_dueno_no_se_le_pide_marca(doble: FakeGitHub, raiz: Path) -> None:
    n = _publica(doble, raiz)
    doble.add_comment(n, "sin marca")
    doble.add_comment(n, f"cita:\n{MARCA}")
    contexto = build_context(raiz, n)
    assert contexto.comments is not None
    assert [c["texto"] for c in contexto.comments["validos"]] == [
        "sin marca",
        f"cita:\n{MARCA}",
    ]


def test_sin_comentarios(doble: FakeGitHub, raiz: Path) -> None:
    contexto = build_context(raiz, _publica(doble, raiz))
    assert contexto.comments == {"validos": [], "ignorados": 0}
    assert contexto.escalation is None


# ── El escalado y la respuesta de Pedro (T-14) ──────────────────────────────

ESCALADO = (
    "<!-- menairos:comentario tipo=escalado hito=0 tarea=T-01 papel=implementar "
    "intento=2 ejecucion=123 huella=44136fa355b3678a -->"
)
"""La marca de un escalado de la App, literal."""


def _escala(doble: FakeGitHub, n: int, cuando: str = "2026-12-09T10:00:00Z") -> Any:
    from menairos import app_comments as ac

    mark = ac.read_mark(ESCALADO)
    assert mark is not None
    cuerpo = ac.escalation_comment(
        mark,
        {
            "contexto": "Falta un dato.",
            "pregunta": "¿SALUDO o SALUDO_BASE?",
            "opciones": [
                {"texto": "SALUDO", "consecuencia": "Más corto."},
                {"texto": "SALUDO_BASE", "consecuencia": "Más claro."},
            ],
            "recomendacion": "A.",
            "bloquea": [],
        },
    )
    return doble.add_comment(n, cuerpo, APP, created_at=cuando)


def test_la_respuesta_de_pedro_va_aparte_y_marcada(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    escalado = _escala(doble, n)
    doble.add_comment(n, "A", created_at="2026-12-09T10:05:00Z")
    respuesta = doble.add_comment(
        n, "B,\r\nen mayúsculas", created_at="2026-12-09T10:06:00Z"
    )
    doble.add_comment(n, SECRETO, AJENO, created_at="2026-12-09T10:07:00Z")
    doble.add_event(n, "unlabeled", "necesita-pedro", created_at="2026-12-09T10:30:00Z")
    contexto = build_context(raiz, n)
    assert contexto.ok
    assert contexto.escalation == {
        "estado": "respondido",
        "comentario": {
            "id": escalado["id"],
            "url": escalado["html_url"],
            "fecha": "2026-12-09T10:00:00Z",
            "papel": "implementar",
            "intento": 2,
        },
        "textos": {
            "pregunta": "¿SALUDO o SALUDO_BASE?",
            "opciones": [
                {"letra": "A", "texto": "SALUDO", "consecuencia": "Más corto."},
                {"letra": "B", "texto": "SALUDO_BASE", "consecuencia": "Más claro."},
            ],
            "recomendacion": "A.",
            "contexto": "Falta un dato.",
        },
        "retirada": "2026-12-09T10:30:00Z",
        "respuesta": {
            "autor": DUENO,
            "id": respuesta["id"],
            "url": respuesta["html_url"],
            "fecha": "2026-12-09T10:06:00Z",
            "editado_en": "2026-12-09T10:06:00Z",
            "texto": "B,\nen mayúsculas",
        },
    }
    assert SECRETO not in str(contexto)
    _solo_lee(doble)


def test_una_respuesta_editada_despues_llega_sin_texto(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    _escala(doble, n)
    doble.add_comment(
        n,
        "A",
        created_at="2026-12-09T10:05:00Z",
        updated_at="2026-12-09T10:40:00Z",
    )
    doble.add_event(n, "unlabeled", "necesita-pedro", created_at="2026-12-09T10:30:00Z")
    escalado = build_context(raiz, n).escalation
    assert escalado is not None
    assert escalado["estado"] == "editada"
    assert escalado["respuesta"]["texto"] is None
    assert escalado["respuesta"]["editado_en"] == "2026-12-09T10:40:00Z"


@pytest.mark.parametrize(
    ("etiqueta", "actor", "estado"),
    [
        (True, None, "pendiente"),
        (False, OWNER, "sin-respuesta"),
        (False, AJENO, "retirada-ajena"),
        (False, None, "cortado"),
    ],
    ids=["pendiente", "sin-respuesta", "ajena", "cortado"],
)
def test_sin_respuesta_valida_no_hay_respuesta(
    doble: FakeGitHub, raiz: Path, etiqueta: bool, actor: Any, estado: str
) -> None:
    n = _publica(doble, raiz)
    _escala(doble, n)
    if actor is not None:
        doble.add_event(
            n,
            "unlabeled",
            "necesita-pedro",
            actor=actor,
            created_at="2026-12-09T10:30:00Z",
        )
    if etiqueta:
        doble.add_event(n, "labeled", "necesita-pedro", actor=APP)
    escalado = build_context(raiz, n).escalation
    assert escalado is not None
    assert escalado["estado"] == estado
    assert escalado["respuesta"] is None
    assert escalado["textos"]["pregunta"] == "¿SALUDO o SALUDO_BASE?"


def test_si_no_se_leen_los_eventos_el_escalado_es_ilegible(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    _escala(doble, n)
    doble.add_comment(n, "A", created_at="2026-12-09T10:05:00Z")
    doble.add_event(n, "unlabeled", "necesita-pedro", created_at="2026-12-09T10:30:00Z")
    doble.fail(403, path=f"repos/{REPO}/issues/{n}/events", times=None)
    contexto = build_context(raiz, n)
    assert contexto.ok
    assert contexto.escalation is not None
    assert contexto.escalation["estado"] == "ilegible"
    assert contexto.escalation["respuesta"] is None
    assert contexto.escalation["textos"]["pregunta"] == "¿SALUDO o SALUDO_BASE?"


def test_un_escalado_sin_fecha_es_ilegible_y_sin_textos(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    _escala(doble, n, cuando="ayer")
    escalado = build_context(raiz, n).escalation
    assert escalado is not None
    assert escalado["estado"] == "ilegible"
    assert escalado["respuesta"] is None and escalado["textos"] is None


def test_con_errores_el_escalado_no_sale(doble: FakeGitHub, raiz: Path) -> None:
    contexto = Context("a/b", escalation={"estado": "respondido"})
    contexto.withhold_texts()
    assert contexto.escalation is None


@pytest.mark.parametrize(
    "autor",
    [AJENO, None, user("ghost"), user("menairos-agente[bot]"), IMPOSTOR_BOT],
)
def test_un_issue_ajeno_para_sin_leer_nada_mas(
    doble: FakeGitHub, raiz: Path, autor: dict[str, Any] | None
) -> None:
    """También con la marca de una tarea copiada en su cuerpo (P1)."""
    cuerpo = f"{SECRETO}\n\n{_issue(raiz, 'T-01').marker}"
    n = _publica(doble, raiz, title=SECRETO, body=cuerpo, author=autor)
    doble.add_comment(n, "del dueño")
    contexto = build_context(raiz, n)
    _para(contexto, "issue-ajeno")
    assert contexto.issue is not None and contexto.issue["titulo"] is None
    assert contexto.task is None and contexto.dependencies is None
    assert SECRETO not in str(contexto)
    assert len(doble.calls) == 1
    _solo_lee(doble)


def test_un_issue_de_la_app_vale(doble: FakeGitHub, raiz: Path) -> None:
    assert build_context(raiz, _publica(doble, raiz, author=APP)).ok


def test_el_titulo_de_una_dependencia_no_sale(doble: FakeGitHub, raiz: Path) -> None:
    ajeno = doble.add_issue(SECRETO, SECRETO, state="closed", author=AJENO)
    n = _publica(doble, raiz)
    doble.add_blocked_by(n, ajeno["number"])
    otro = doble.add_foreign_blocked_by(n, foreign_number=5, state="closed")
    otro["title"] = SECRETO
    contexto = build_context(raiz, n)
    assert contexto.ok
    assert contexto.dependencies == [
        {
            "repo": REPO,
            "numero": ajeno["number"],
            "estado": "closed",
            "url": ajeno["html_url"],
        },
        {
            "repo": "otro/repo",
            "numero": 5,
            "estado": "closed",
            "url": otro["html_url"],
        },
    ]
    assert SECRETO not in str(contexto)


def test_el_cliente_por_defecto_es_de_solo_lectura(
    doble: FakeGitHub, raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    creados: list[dict[str, Any]] = []

    def cliente(**opciones: Any) -> github.GitHub:
        creados.append(opciones)
        return github.GitHub(**opciones)

    monkeypatch.setattr(task_context, "GitHub", cliente)
    assert build_context(raiz, _publica(doble, raiz)).ok
    assert creados == [{"read_only": True}]


# ── Un issue que sale bien ──────────────────────────────────────────────────


def test_todos_los_campos(doble: FakeGitHub, raiz: Path) -> None:
    previa = _publica(doble, raiz, "T-01", state="closed")
    n = _publica(doble, raiz, "T-02", labels=["tipo:tarea"])
    doble.add_blocked_by(n, previa)
    contexto = build_context(raiz, n)
    assert contexto.ok and contexto.warnings == []
    assert contexto.repo == REPO
    assert contexto.issue == {
        "numero": n,
        "url": f"https://github.com/{REPO}/issues/{n}",
        "titulo": "T-02 · Lectura de los datos",
        "estado": "open",
        "etiquetas": ["tipo:tarea"],
        "cuerpo": _issue(raiz, "T-02").body,
    }
    assert contexto.task == {
        "hito": 0,
        "id": "T-02",
        "titulo": "Lectura de los datos",
        "rama": "feat/h0-lectura",
        "depende_de": ["T-01"],
        "area": "datos",
        "critica": True,
        "motivo_critica": "Fija el formato que leen las demás tareas",
        "complejidad": "normal",
        "donde": "cualquiera",
        "quien": "claude",
        "modo": None,
        "especificacion": ["hito-0.md#12-lectura", "hito-0.md"],
        "criterios_aceptacion": ["Lee los datos de T-01"],
        "anexo": "docs/specs/hito-0/anexo/T-02.md",
    }
    assert contexto.dependencies is not None
    assert [d["numero"] for d in contexto.dependencies] == [previa]
    assert contexto.comments == {"validos": [], "ignorados": 0}
    assert contexto.mode == {"efectivo": "manual", "origen": "defecto"}
    assert contexto.environment == {
        "sesion": "local",
        "donde": "cualquiera",
        "choca": False,
    }
    assert contexto.drift == {"hay": False, "cambios": [], "editado": False}
    assert contexto.specification is not None
    assert [s["enlace"] for s in contexto.specification] == [
        "hito-0.md#12-lectura",
        "hito-0.md",
    ]
    _solo_lee(doble)


def test_la_tarea_se_encuentra_por_la_marca_y_no_por_el_titulo(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz, "T-01", title="T-02 · Lectura de los datos")
    contexto = build_context(raiz, n)
    assert contexto.task is not None and contexto.task["id"] == "T-01"
    assert contexto.warnings == []  # un título cambiado a mano no es desfase


# ── Paradas ─────────────────────────────────────────────────────────────────


def test_un_issue_cerrado_para(doble: FakeGitHub, raiz: Path) -> None:
    n = _publica(doble, raiz, state="closed")
    doble.add_comment(n, "del dueño")
    _para(build_context(raiz, n), "issue-cerrado")
    assert doble.calls_to("GET", r".*/comments") == []


@pytest.mark.parametrize("autor", [OWNER, APP])
def test_un_pr_para_sin_leer_nada_mas(
    doble: FakeGitHub, raiz: Path, autor: dict[str, Any]
) -> None:
    n = _publica(doble, raiz, pull_request=True, author=autor)
    _para(build_context(raiz, n), "pr")
    assert len(doble.calls) == 1


def test_un_pr_ajeno_para_sin_su_texto(doble: FakeGitHub, raiz: Path) -> None:
    n = doble.add_issue(SECRETO, SECRETO, pull_request=True, author=AJENO)["number"]
    contexto = build_context(raiz, n)
    _para(contexto, "pr", "issue-ajeno")
    assert SECRETO not in str(contexto)


def test_una_dependencia_abierta_para(doble: FakeGitHub, raiz: Path) -> None:
    cerrada = _publica(doble, raiz, "T-01", state="closed")
    abierta = _publica(doble, raiz, "T-03")
    n = _publica(doble, raiz, "T-04")
    doble.add_blocked_by(n, cerrada)
    doble.add_blocked_by(n, abierta)
    contexto = build_context(raiz, n)
    _para(contexto, "dependencias-abiertas")
    assert contexto.errors[0]["mensaje"].endswith(f": {REPO}#{abierta}")
    assert contexto.dependencies is not None
    assert [d["estado"] for d in contexto.dependencies] == ["closed", "open"]


def test_una_dependencia_abierta_de_otro_repo_para(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    doble.add_foreign_blocked_by(n, foreign_number=5)
    contexto = build_context(raiz, n)
    _para(contexto, "dependencias-abiertas")
    assert contexto.errors[0]["mensaje"].endswith(": otro/repo#5")


def test_una_dependencia_abierta_en_la_segunda_pagina_para(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    for i in range(100):
        doble.add_foreign_blocked_by(n, foreign_number=i + 1, state="closed")
    doble.add_foreign_blocked_by(n, foreign_number=101)
    _para(build_context(raiz, n), "dependencias-abiertas")


def test_los_motivos_salen_todos_juntos(doble: FakeGitHub, raiz: Path) -> None:
    n = _publica(
        doble,
        raiz,
        "T-03",
        state="closed",
        labels=["modo:manual", "modo:automatico"],
    )
    doble.add_foreign_blocked_by(n)
    _cambia(raiz, SPEC, "Entorno", "Otra cosa")
    contexto = build_context(raiz, n, environ=NUBE)
    _para(
        contexto,
        "issue-cerrado",
        "modo-ambiguo",
        "donde-local",
        "enlace-roto",
        "dependencias-abiertas",
    )


def test_un_fallo_al_leer_las_dependencias_no_oculta_lo_demas(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz, "T-03", labels=["modo:manual", "modo:automatico"])
    ruta = f"repos/{REPO}/issues/{n}/dependencies/blocked_by"
    doble.fail(502, path=ruta, times=None)
    contexto = build_context(raiz, n, environ=NUBE)
    _para(contexto, "modo-ambiguo", "donde-local", "github")


def test_una_dependencia_del_yaml_sin_publicar_avisa(
    doble: FakeGitHub, raiz: Path
) -> None:
    """spec publicar escribe las relaciones al final: pudo cortarse antes."""
    t02 = _publica(doble, raiz, "T-02", state="closed")
    _publica(doble, raiz, "T-03")  # abierta, sin relación
    n = _publica(doble, raiz, "T-04")
    doble.add_blocked_by(n, t02)
    contexto = build_context(raiz, n)
    assert contexto.ok
    assert _codigos(contexto.warnings) == ["dependencias-sin-publicar"]
    assert "depende de T-03, pero" in contexto.warnings[0]["mensaje"]


@pytest.mark.parametrize("caso", ["ajeno", "otro hito", "otro repo"])
def test_solo_cuenta_la_relacion_con_el_issue_de_la_tarea(
    doble: FakeGitHub, raiz: Path, caso: str
) -> None:
    cuerpo = _issue(raiz, "T-01").body
    n = _publica(doble, raiz, "T-02")
    if caso == "otro repo":
        otro = doble.add_foreign_blocked_by(n, state="closed")
        otro.update(body=cuerpo, user=user(DUENO))
    else:
        if caso == "otro hito":
            cuerpo = cuerpo.replace("hito=0", "hito=7")
        autor = AJENO if caso == "ajeno" else user(DUENO)
        previa = _publica(doble, raiz, body=cuerpo, author=autor, state="closed")
        doble.add_blocked_by(n, previa)
    contexto = build_context(raiz, n)
    assert _codigos(contexto.warnings) == ["dependencias-sin-publicar"]


def test_con_dos_marcas_para(doble: FakeGitHub, raiz: Path) -> None:
    """Aunque la otra sea de otro hito: no se sabe de qué tarea es."""
    marca = _issue(raiz, "T-01").marker
    cuerpo = f"{_issue(raiz, 'T-02').body}\n{marca.replace('hito=0', 'hito=7')}"
    contexto = build_context(raiz, _publica(doble, raiz, "T-02", body=cuerpo))
    _para(contexto, "marca-repetida")
    assert contexto.task is None


def test_una_tarea_borrada_del_yaml_para(doble: FakeGitHub, raiz: Path) -> None:
    n = _publica(doble, raiz, "T-04")
    _cambia(raiz, TAREAS, "id: T-04", "id: T-05")
    contexto = build_context(raiz, n)
    _para(contexto, "tarea-borrada")
    assert contexto.task is None and contexto.drift is None


@pytest.mark.parametrize("estado", [404, 410, 502])
def test_un_fallo_de_github_para(doble: FakeGitHub, raiz: Path, estado: int) -> None:
    n = _publica(doble, raiz)
    doble.fail(estado, times=None)
    contexto = build_context(raiz, n)
    _para(contexto, "github")
    assert contexto.issue is None
    assert str(estado) in contexto.errors[0]["mensaje"]


def test_un_fallo_al_leer_los_comentarios_tampoco_deja_textos(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    doble.fail(502, path=f"repos/{REPO}/issues/{n}/comments", times=None)
    _para(build_context(raiz, n), "github")


def test_un_issue_que_no_existe(doble: FakeGitHub, raiz: Path) -> None:
    _para(build_context(raiz, 99), "github")
    _solo_lee(doble)


# ── Local o nube ────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("entorno", "sesion"),
    [
        ({}, "local"),
        ({CLOUD_VARIABLE: ""}, "local"),
        ({CLOUD_VARIABLE: "false"}, "local"),
        ({CLOUD_VARIABLE: "1"}, "local"),
        ({"CLAUDE_CODE_BRIDGE_SESSION_ID": "session_1"}, "local"),  # Remote Control
        ({CLOUD_VARIABLE: "true"}, "nube"),
        ({ACTIONS_VARIABLE: "true"}, "actions"),
        ({ACTIONS_VARIABLE: "true", CLOUD_VARIABLE: "true"}, "actions"),
        ({ACTIONS_VARIABLE: "1"}, "local"),
        ({ACTIONS_VARIABLE: "false", CLOUD_VARIABLE: "true"}, "nube"),
    ],
)
@pytest.mark.parametrize(("tid", "donde"), [("T-01", "cualquiera"), ("T-03", "local")])
def test_local_o_nube(
    doble: FakeGitHub,
    raiz: Path,
    entorno: dict[str, str],
    sesion: str,
    tid: str,
    donde: str,
) -> None:
    contexto = build_context(raiz, _publica(doble, raiz, tid), environ=entorno)
    choca = sesion != "local" and donde == "local"
    assert contexto.environment == {"sesion": sesion, "donde": donde, "choca": choca}
    if choca:
        _para(contexto, "donde-local")
    else:
        assert contexto.ok


def test_por_defecto_se_mira_el_entorno_del_proceso(
    doble: FakeGitHub, raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert CLOUD_VARIABLE == "CLAUDE_CODE_REMOTE"
    n = _publica(doble, raiz, "T-03")
    assert build_context(raiz, n).ok
    monkeypatch.setenv("CLAUDE_CODE_REMOTE", "true")
    _para(build_context(raiz, n), "donde-local")


def test_en_actions_se_reconoce_por_github_actions(
    doble: FakeGitHub, raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert ACTIONS_VARIABLE == "GITHUB_ACTIONS"
    n = _publica(doble, raiz, "T-03")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    contexto = build_context(raiz, n)
    assert contexto.environment == {
        "sesion": "actions",
        "donde": "local",
        "choca": True,
    }
    _para(contexto, "donde-local")
    assert "GitHub Actions" in contexto.errors[0]["mensaje"]


# ── Modo efectivo ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("tid", "etiquetas", "modo", "origen"),
    [
        ("T-01", [], "manual", "defecto"),
        ("T-03", [], "didactico", "tarea"),
        ("T-03", ["tipo:tarea", "modo:automatico"], "automatico", "etiqueta"),
        ("T-01", ["modo:didactico"], "didactico", "etiqueta"),
    ],
)
def test_modo_efectivo(
    doble: FakeGitHub,
    raiz: Path,
    tid: str,
    etiquetas: list[str],
    modo: str,
    origen: str,
) -> None:
    contexto = build_context(raiz, _publica(doble, raiz, tid, labels=etiquetas))
    assert contexto.ok
    assert contexto.mode == {"efectivo": modo, "origen": origen}


def test_el_modo_por_defecto_es_el_de_menairos_toml(
    doble: FakeGitHub, raiz: Path
) -> None:
    _cambia(raiz, "menairos.toml", "[stack]", '[modo]\ndefecto = "didactico"\n[stack]')
    contexto = build_context(raiz, _publica(doble, raiz))
    assert contexto.mode == {"efectivo": "didactico", "origen": "defecto"}


def test_la_etiqueta_de_modo_vale_con_mayusculas(doble: FakeGitHub, raiz: Path) -> None:
    n = _publica(doble, raiz)
    doble.issues[n]["labels"] = [{"name": "Modo:Didactico"}, {"name": "modo:didactico"}]
    contexto = build_context(raiz, n)
    assert contexto.mode == {"efectivo": "didactico", "origen": "etiqueta"}


def test_dos_modos_distintos_paran(doble: FakeGitHub, raiz: Path) -> None:
    n = _publica(doble, raiz, labels=["modo:automatico", "modo:manual"])
    contexto = build_context(raiz, n)
    _para(contexto, "modo-ambiguo")
    assert contexto.mode is None


@pytest.mark.parametrize(
    ("comando", "etiqueta", "tarea", "defecto", "modo", "origen"),
    [
        ("didactico", "manual", "automatico", "manual", "didactico", "comando"),
        (None, "didactico", "automatico", "manual", "didactico", "etiqueta"),
        (None, None, "didactico", "manual", "didactico", "tarea"),
        (None, None, None, "didactico", "didactico", "defecto"),
        ("manual", None, None, "didactico", "manual", "comando"),
    ],
)
def test_prioridad_del_modo(
    doble: FakeGitHub,
    raiz: Path,
    comando: str | None,
    etiqueta: str | None,
    tarea: str | None,
    defecto: str,
    modo: str,
    origen: str,
) -> None:
    """Comando, etiqueta, tarea y defecto, en ese orden (5.2; valores a mano)."""
    _cambia(raiz, "menairos.toml", "[stack]", f'[modo]\ndefecto = "{defecto}"\n[stack]')
    if tarea:
        _cambia(
            raiz, TAREAS, "    area: datos\n", f"    area: datos\n    modo: {tarea}\n"
        )
    n = _publica(doble, raiz, labels=[f"modo:{etiqueta}"] if etiqueta else [])
    contexto = build_context(raiz, n, mode=comando)
    assert contexto.ok
    assert contexto.mode == {"efectivo": modo, "origen": origen}


def test_el_modo_del_comando_resuelve_dos_etiquetas(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(
        doble, raiz, labels=["modo:automatico", "modo:manual", "modo:didáctico"]
    )
    contexto = build_context(raiz, n, mode="didactico")
    assert contexto.ok
    assert contexto.mode == {"efectivo": "didactico", "origen": "comando"}
    assert _codigos(contexto.warnings) == ["modo-desconocido"]


def test_un_modo_desconocido_se_ignora_con_aviso(doble: FakeGitHub, raiz: Path) -> None:
    contexto = build_context(raiz, _publica(doble, raiz, labels=["modo:didáctico"]))
    assert contexto.ok
    assert _codigos(contexto.warnings) == ["modo-desconocido"]
    assert contexto.mode == {"efectivo": "manual", "origen": "defecto"}


# ── Modelo, esfuerzo y revisión ─────────────────────────────────────────────

SONNET = {"modelo": "sonnet", "esfuerzo": "high"}
OPUS = {"modelo": "opus", "esfuerzo": "high"}


def _con_complejidad(raiz: Path, tid: str, complejidad: str) -> None:
    _cambia(
        raiz,
        TAREAS,
        f"  - id: {tid}\n",
        f"  - id: {tid}\n    complejidad: {complejidad}\n",
    )


def _con_toml(raiz: Path, texto: str) -> None:
    _cambia(raiz, "menairos.toml", "[stack]", f"{texto}\n[stack]")


@pytest.mark.parametrize(
    ("tid", "complejidad", "clave", "motivo", "modelo", "code_review", "revisor"),
    [
        ("T-01", "normal", "normal", "normal", SONNET, "medium", False),
        ("T-01", "delicada", "critica", "delicada", OPUS, "medium", False),
        ("T-02", "normal", "critica", "critica", OPUS, "high", True),
        ("T-02", "delicada", "critica", "critica", OPUS, "high", True),
    ],
)
def test_modelo_y_revision_de_cada_tarea(
    doble: FakeGitHub,
    raiz: Path,
    tid: str,
    complejidad: str,
    clave: str,
    motivo: str,
    modelo: dict[str, str],
    code_review: str,
    revisor: bool,
) -> None:
    """La tabla del plan de T-22, calculada a mano. T-02 es crítica."""
    n = _publica(doble, raiz, tid)
    _con_complejidad(raiz, tid, complejidad)
    contexto = build_context(raiz, n)
    assert contexto.models is not None and contexto.drift is not None
    assert contexto.models["clave"] == clave
    assert contexto.models["motivo"] == motivo
    assert contexto.models["plan"] == modelo
    assert contexto.models["implementacion"] == modelo
    assert contexto.models["revisor_plan"] == OPUS
    assert contexto.review == {
        "critica": tid == "T-02",
        "revisor_plan": revisor,
        "code_review": code_review,
        "lista_web": [],
    }
    assert contexto.drift["hay"] is False


def test_la_orden_exacta(doble: FakeGitHub, raiz: Path) -> None:
    """Lanza con el modelo del plan, no con el de la implementación (P4); un
    esfuerzo `max` del plan se rebaja a `high` (T-16)."""
    _con_toml(
        raiz,
        '[modelos]\nplan = { critica = { modelo = "haiku", esfuerzo = "max" } }\n'
        'implementacion = { critica = "sonnet" }\nrevisor_plan = "haiku"',
    )
    n = _publica(doble, raiz, "T-02")
    sin_modo = build_context(raiz, n).models
    con_modo = build_context(raiz, n, mode="didactico").models
    assert sin_modo is not None and con_modo is not None
    inicio = (
        'claude --remote-control "menairos-prueba T-02" --model haiku --effort high '
        "--permission-mode plan"
    )
    assert sin_modo["orden"] == f'{inicio} "/menairos:implementar {n}"'
    assert con_modo["orden"] == (
        f'{inicio} "/menairos:implementar {n} --modo didactico"'
    )
    assert sin_modo["implementacion"] == SONNET
    assert sin_modo["revisor_plan"] == {"modelo": "haiku", "esfuerzo": "high"}


def test_en_modo_automatico_no_hay_orden(
    capsys: pytest.CaptureFixture[str], doble: FakeGitHub, raiz: Path
) -> None:
    """/implementar solo pararía; con --modo, sí la hay. El resto no cambia."""
    n = _publica(doble, raiz, labels=["modo:automatico"])
    sin_modo = build_context(raiz, n).models
    con_modo = build_context(raiz, n, mode="manual").models
    assert sin_modo is not None and con_modo is not None
    assert sin_modo["orden"] is None and sin_modo["plan"] == SONNET
    assert con_modo["orden"].endswith(f'implementar {n} --modo manual"')
    codigo, salida, _ = _cli(capsys, raiz, str(n))
    assert codigo == 0
    assert "Lanzar la sesión:\n  elige el modo con --modo:" in salida
    assert "claude --remote" not in salida


def test_la_orden_se_lee_bien_en_un_shell() -> None:
    orden = launch_command(
        OPUS, repo="pdromer0/menairos", number=21, task="T-13", mode="didactico"
    )
    assert shlex.split(orden) == [
        "claude",
        "--remote-control",
        "menairos T-13",
        "--model",
        "opus",
        "--effort",
        "high",
        "--permission-mode",
        "plan",
        "/menairos:implementar 21 --modo didactico",
    ]


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        ("opus", OPUS),
        ({"modelo": "opus"}, OPUS),
        (
            {"modelo": "haiku", "esfuerzo": "low"},
            {"modelo": "haiku", "esfuerzo": "low"},
        ),
    ],
)
def test_un_modelo_sin_esfuerzo_es_high(valor: Any, esperado: dict[str, str]) -> None:
    assert model_choice(valor) == esperado


def test_el_esfuerzo_por_defecto_es_el_del_esquema() -> None:
    modelo = load_schema("menairos")["$defs"]["modelo"]
    assert modelo["properties"]["esfuerzo"]["default"] == DEFAULT_EFFORT == "high"


@pytest.mark.parametrize(
    ("estado", "revisa"),
    [("activo", True), ("piloto", True), ("inactivo", False), ("retirado", False)],
)
def test_el_revisor_del_plan_depende_de_su_modulo(
    doble: FakeGitHub, raiz: Path, estado: str, revisa: bool
) -> None:
    _con_toml(raiz, f'[modulos]\nrevisor_plan = "{estado}"')
    contexto = build_context(raiz, _publica(doble, raiz, "T-02"))
    assert contexto.review == {
        "critica": True,
        "revisor_plan": revisa,
        "code_review": "high",
        "lista_web": [],
    }


LISTA_WEB = stacks.load("typescript-node").web_review


@pytest.mark.parametrize(
    ("plantillas", "web"),
    [
        ('["base", "python-uv"]', False),
        ('["base"]', False),
        ('["base", "typescript-node"]', True),
        ('["base", "python-uv", "typescript-node"]', True),
        ('["base", "typescript-node", "python-uv"]', True),
    ],
)
def test_revisor_pr_recibe_la_lista_para_web_solo_con_una_plantilla_web(
    doble: FakeGitHub, raiz: Path, plantillas: str, web: bool
) -> None:
    """T-17: sale del manifiesto de la plantilla web, en ``revision.lista_web``."""
    _cambia(raiz, "menairos.toml", '["base", "python-uv"]', plantillas)
    contexto = build_context(raiz, _publica(doble, raiz, "T-02"))
    assert contexto.review is not None
    assert contexto.review["lista_web"] == (list(LISTA_WEB) if web else [])


def test_la_lista_para_web_tiene_los_cuatro_puntos_de_la_especificacion() -> None:
    """Entradas sin validar, permisos, secretos en el front y contenido sin escapar."""
    assert [punto.split(":")[0] for punto in LISTA_WEB] == [
        "Entradas sin validar",
        "Permisos",
        "Secretos en el front",
        "Contenido ajeno sin escapar",
    ]


@pytest.mark.parametrize(
    ("etiquetas", "motivo", "modelo", "code_review"),
    [
        ([], "normal", SONNET, "medium"),
        (["Critica"], "critica", OPUS, "high"),
    ],
)
def test_sin_marca_decide_la_etiqueta(
    doble: FakeGitHub,
    raiz: Path,
    etiquetas: list[str],
    motivo: str,
    modelo: dict[str, str],
    code_review: str,
) -> None:
    n = doble.add_issue("A mano", "Sin marca")["number"]
    doble.issues[n]["labels"] = [{"name": nombre} for nombre in etiquetas]
    contexto = build_context(raiz, n)
    assert contexto.ok and contexto.models is not None and contexto.review is not None
    assert contexto.models["motivo"] == motivo
    assert contexto.models["plan"] == modelo
    assert f'"menairos-prueba #{n}"' in contexto.models["orden"]
    assert contexto.review["code_review"] == code_review
    assert contexto.review["revisor_plan"] is (motivo == "critica")


def test_con_marca_manda_el_yaml_y_no_la_etiqueta(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    doble.issues[n]["labels"] = [{"name": "critica"}]
    contexto = build_context(raiz, n)
    assert contexto.models is not None and contexto.review is not None
    assert contexto.models["motivo"] == "normal"
    assert contexto.review["critica"] is False


def test_al_parar_salen_el_modelo_y_la_orden(doble: FakeGitHub, raiz: Path) -> None:
    contexto = build_context(raiz, _publica(doble, raiz, "T-02", state="closed"))
    _para(contexto, "issue-cerrado")
    assert contexto.models is not None and contexto.models["plan"] == OPUS
    assert contexto.review is not None


@pytest.mark.parametrize("caso", ["pr", "ajeno", "marca-repetida", "tarea-borrada"])
def test_sin_saber_que_tarea_es_no_hay_modelo(
    doble: FakeGitHub, raiz: Path, caso: str
) -> None:
    """Tampoco con la etiqueta critica: solo decide si no hay marca."""
    if caso == "pr":
        n = _publica(doble, raiz, pull_request=True)
    elif caso == "ajeno":
        n = _publica(doble, raiz, author=AJENO)
    elif caso == "marca-repetida":
        cuerpo = f"{_issue(raiz, 'T-01').body}\n{_issue(raiz, 'T-02').marker}"
        n = _publica(doble, raiz, body=cuerpo)
    else:
        n = _publica(doble, raiz)
        _cambia(raiz, TAREAS, "id: T-01", "id: T-99")
    doble.issues[n]["labels"] = [{"name": "critica"}]
    contexto = build_context(raiz, n)
    assert not contexto.ok
    assert (contexto.models, contexto.review) == (None, None)


# ── Marca y desfase ─────────────────────────────────────────────────────────


@pytest.mark.parametrize("cerca", ["", "```"])
def test_sin_marca_solo_se_usa_el_issue(
    doble: FakeGitHub, raiz: Path, cerca: str
) -> None:
    """Una marca dentro de un bloque de código es una cita."""
    marca = f"{cerca}\n{_issue(raiz, 'T-03').marker}\n{cerca}" if cerca else ""
    n = doble.add_issue("Un bug", f"Falla\n{marca}", labels=["modo:didactico"])
    contexto = build_context(raiz, n["number"], environ=NUBE)
    assert contexto.ok
    assert _codigos(contexto.warnings) == ["sin-marca"]
    assert contexto.task is None and contexto.drift is None
    assert contexto.specification == []
    assert contexto.mode == {"efectivo": "didactico", "origen": "etiqueta"}
    assert contexto.environment == {"sesion": "nube", "donde": None, "choca": False}


def test_un_issue_sin_cuerpo(doble: FakeGitHub, raiz: Path) -> None:
    contexto = build_context(raiz, doble.add_issue("Vacío")["number"])
    assert contexto.ok
    assert contexto.issue is not None and contexto.issue["cuerpo"] == ""


def test_el_cuerpo_con_crlf_se_reconoce_igual(doble: FakeGitHub, raiz: Path) -> None:
    """Como lo deja la web: también detrás de la marca."""
    cuerpo = f"{_issue(raiz, 'T-01').body}\n".replace("\n", "\r\n")
    contexto = build_context(raiz, _publica(doble, raiz, body=cuerpo))
    assert contexto.warnings == []
    assert contexto.task is not None and contexto.task["id"] == "T-01"
    assert contexto.drift == {"hay": False, "cambios": [], "editado": False}
    assert contexto.issue is not None and "\r" not in contexto.issue["cuerpo"]


@pytest.mark.parametrize(
    ("viejo", "nuevo", "cambios"),
    [
        ("Datos de ejemplo", "Datos nuevos", ["titulo"]),
        ("Los datos de ejemplo existen", "Los datos están", ["cuerpo"]),
        (
            "rama: feat/h0-datos",
            "rama: feat/h0-datos\n    modo: manual",
            ["cuerpo", "etiquetas"],
        ),
    ],
)
def test_desfase_si_cambia_el_yaml(
    doble: FakeGitHub, raiz: Path, viejo: str, nuevo: str, cambios: list[str]
) -> None:
    n = _publica(doble, raiz)
    _cambia(raiz, TAREAS, viejo, nuevo)
    contexto = build_context(raiz, n)
    assert contexto.ok
    assert contexto.drift == {"hay": True, "cambios": cambios, "editado": False}
    assert _codigos(contexto.warnings) == ["desfase"]
    assert f"({', '.join(cambios)})" in contexto.warnings[0]["mensaje"]


def test_marcar_una_casilla_no_avisa(doble: FakeGitHub, raiz: Path) -> None:
    cuerpo = _issue(raiz, "T-01").body.replace("- [ ]", "- [x]", 1)
    contexto = build_context(raiz, _publica(doble, raiz, body=cuerpo))
    assert contexto.warnings == []


def test_un_cuerpo_editado_a_mano_avisa(doble: FakeGitHub, raiz: Path) -> None:
    cuerpo = f"Nota de Pedro\n\n{_issue(raiz, 'T-01').body}"
    contexto = build_context(raiz, _publica(doble, raiz, body=cuerpo))
    assert contexto.ok
    assert contexto.drift == {"hay": False, "cambios": [], "editado": True}
    assert _codigos(contexto.warnings) == ["cuerpo-editado"]


def test_una_marca_ilegible_cuenta_como_cambiada(doble: FakeGitHub, raiz: Path) -> None:
    cuerpo = _issue(raiz, "T-01").body.replace("huella=", "huella=rota")
    contexto = build_context(raiz, _publica(doble, raiz, body=cuerpo))
    assert contexto.ok
    assert contexto.task is not None and contexto.task["id"] == "T-01"
    assert contexto.drift == {
        "hay": True,
        "cambios": ["titulo", "cuerpo", "etiquetas"],
        "editado": None,
    }
    assert _codigos(contexto.warnings) == ["marca-ilegible"]


# ── Especificación ──────────────────────────────────────────────────────────


def _con_seccion(raiz: Path, *enlaces: str) -> None:
    _cambia(
        raiz,
        TAREAS,
        'especificacion: ["hito-0.md#11-datos-de-ejemplo"]',
        f"especificacion: {json.dumps(enlaces, ensure_ascii=False)}",
    )


def _secciones(contexto: Context) -> list[dict[str, Any]]:
    assert contexto.ok, contexto.errors
    assert contexto.specification is not None
    return contexto.specification


def test_la_seccion_va_de_su_encabezado_al_siguiente(
    doble: FakeGitHub, raiz: Path
) -> None:
    """Con una tilde en el ancla, un «#» en código y sin las líneas en blanco."""
    (raiz / "docs/specs/otra.md").write_text(
        "# Uno\n\n## Año\n\nhola\n```\n## No es un encabezado\n```\n\n\n## Dos\nfin\n",
        encoding="utf-8",
    )
    _con_seccion(raiz, "otra.md#año", "otra.md", "../specs/otra.md#dos")
    secciones = _secciones(build_context(raiz, _publica(doble, raiz)))
    ano = "## Año\n\nhola\n```\n## No es un encabezado\n```"
    assert secciones[0] == {
        "enlace": "otra.md#año",
        "fichero": "docs/specs/otra.md",
        "desde": 3,
        "hasta": 8,
        "caracteres": len(ano),
        "texto": ano,
        "rangos": [],
    }
    assert (secciones[1]["desde"], secciones[1]["hasta"]) == (1, 12)
    assert secciones[1]["texto"].startswith("# Uno\n\n## Año")
    assert secciones[2]["fichero"] == "docs/specs/otra.md"
    assert secciones[2]["texto"] == "## Dos\nfin"


@pytest.mark.parametrize(
    ("enlace", "motivo"),
    [
        ("hito-0.md#no-existe", "el ancla «#no-existe» no existe"),
        ("no-existe.md", "no existe"),
        ("../../../fuera.md", "apunta fuera del repo"),
        ("enlace.md", "apunta fuera del repo"),
        ("vacio.md", "está vacío"),
        ("latin1.md", "no está en UTF-8"),
    ],
)
def test_un_enlace_roto_para(
    doble: FakeGitHub, raiz: Path, enlace: str, motivo: str
) -> None:
    (raiz.parent / "fuera.md").write_text(SECRETO, encoding="utf-8")
    (raiz / "docs/specs/enlace.md").symlink_to(raiz.parent / "fuera.md")
    (raiz / "docs/specs/vacio.md").write_text("\n \n", encoding="utf-8")
    (raiz / "docs/specs/latin1.md").write_bytes("año".encode("latin-1"))
    _con_seccion(raiz, enlace)
    contexto = build_context(raiz, _publica(doble, raiz))
    _para(contexto, "enlace-roto")
    assert motivo in contexto.errors[0]["mensaje"]
    assert SECRETO not in str(contexto)
    assert doble.calls_to("GET", r".*/comments") == []


@pytest.mark.parametrize(
    ("tamanos", "caben"),
    [
        ((SPEC_MAX,), (True,)),
        ((SPEC_MAX + 1,), (False,)),
        ((12_000, 9_000, 8_000), (True, False, True)),
        ((12_000, 9_000, 8_001), (True, False, False)),
    ],
)
def test_el_umbral_es_para_todas_las_secciones(
    doble: FakeGitHub, raiz: Path, tamanos: tuple[int, ...], caben: tuple[bool, ...]
) -> None:
    """Los valores a mano del plan: entra, en orden, la que cabe en lo que queda."""
    assert SPEC_MAX == 20_000
    nombres = [f"s{i}.md" for i in range(len(tamanos))]
    for nombre, tamano in zip(nombres, tamanos, strict=True):
        texto = "x" * (tamano // 2) + "\n" + "y" * (tamano - tamano // 2 - 1) + "\n"
        (raiz / "docs/specs" / nombre).write_text(texto, encoding="utf-8")
    _con_seccion(raiz, *nombres)
    contexto = build_context(raiz, _publica(doble, raiz))
    secciones = _secciones(contexto)
    assert [s["caracteres"] for s in secciones] == list(tamanos)
    assert tuple(s["texto"] is not None for s in secciones) == caben
    for seccion, cabe in zip(secciones, caben, strict=True):
        assert bool(seccion["rangos"]) is not cabe
    if all(caben):
        assert contexto.warnings == []
    else:
        assert _codigos(contexto.warnings) == ["especificacion-grande"]
        fuera = [n for n, cabe in zip(nombres, caben, strict=True) if not cabe]
        assert contexto.warnings[0]["mensaje"].endswith(", ".join(fuera))


def test_los_rangos_de_una_seccion_grande(doble: FakeGitHub, raiz: Path) -> None:
    """Dos apartados de 15 000 caracteres: cada uno en su rango."""
    apartado = ("x" * 99 + "\n") * 149
    texto = f"# Todo\n\n## A\n{apartado}## B\n{apartado}"
    (raiz / "docs/specs/grande.md").write_text(texto, encoding="utf-8")
    _con_seccion(raiz, "grande.md#todo")
    [seccion] = _secciones(build_context(raiz, _publica(doble, raiz)))
    assert (seccion["desde"], seccion["hasta"]) == (1, 302)
    assert seccion["rangos"] == [
        {"desde": 1, "hasta": 152},
        {"desde": 153, "hasta": 302},
    ]


@pytest.mark.parametrize(
    ("largos", "encabezados", "tope", "rangos"),
    [
        ([9] * 10, {1, 4, 8}, 70, [(1, 7), (8, 10)]),
        ([9] * 10, {1, 4, 8}, 69, [(1, 3), (4, 7), (8, 10)]),
        ([9] * 10, {1}, 35, [(1, 3), (4, 6), (7, 9), (10, 10)]),
        ([9, 99, 9], {1}, 35, [(1, 1), (2, 2), (3, 3)]),
    ],
)
def test_rangos_de_valores_calculados_a_mano(
    largos: list[int],
    encabezados: set[int],
    tope: int,
    rangos: list[tuple[int, int]],
) -> None:
    lineas = [
        markdown.Line(i, "x" * largo, in_code=False)
        for i, largo in enumerate(largos, start=1)
    ]
    assert read_ranges(lineas, encabezados, tope) == rangos


# ── Errores de uso ──────────────────────────────────────────────────────────


@pytest.mark.parametrize("contenido", [None, "esto no es TOML", "[proyecto]\n"])
def test_una_configuracion_inservible_es_de_uso_y_no_llama_a_github(
    doble: FakeGitHub, raiz: Path, contenido: str | None
) -> None:
    n = _publica(doble, raiz)
    (raiz / "menairos.toml").unlink()
    if contenido is not None:
        (raiz / "menairos.toml").write_text(contenido, encoding="utf-8")
    with pytest.raises(UsageError, match=r"menairos\.toml"):
        build_context(raiz, n)
    assert doble.calls == []


def test_una_raiz_que_no_existe(doble: FakeGitHub, raiz: Path) -> None:
    with pytest.raises(UsageError, match="no existe o no es una carpeta"):
        build_context(raiz / "no", 1)
    assert doble.calls == []


@pytest.mark.parametrize("contenido", [None, "hito: [", "hito: 0\n"])
def test_un_yaml_inservible_es_de_uso(
    doble: FakeGitHub, raiz: Path, contenido: str | None
) -> None:
    """El hito sale de la marca: antes hay que leer el issue, y nada más."""
    n = _publica(doble, raiz)
    (raiz / TAREAS).unlink()
    if contenido is not None:
        (raiz / TAREAS).write_text(contenido, encoding="utf-8")
    with pytest.raises(UsageError, match=r"hito-0\.tareas\.yaml"):
        build_context(raiz, n)
    assert len(doble.calls) == 1


def test_el_hito_sale_de_la_marca(doble: FakeGitHub, raiz: Path) -> None:
    cuerpo = _issue(raiz, "T-01").body.replace("hito=0", "hito=7")
    n = _publica(doble, raiz, body=cuerpo)
    with pytest.raises(UsageError, match=r"hito-7\.tareas\.yaml"):
        build_context(raiz, n)


def test_un_yaml_que_dice_ser_de_otro_hito_es_de_uso(
    doble: FakeGitHub, raiz: Path
) -> None:
    cuerpo = _issue(raiz, "T-01").body.replace("hito=0", "hito=7")
    shutil.copy(raiz / TAREAS, raiz / "docs/specs/hito-7.tareas.yaml")
    with pytest.raises(UsageError, match=r"hito-7\.tareas\.yaml» dice .* hito 0"):
        build_context(raiz, _publica(doble, raiz, body=cuerpo))


def test_una_tarea_repetida_en_el_yaml_es_de_uso(doble: FakeGitHub, raiz: Path) -> None:
    n = _publica(doble, raiz)
    _cambia(raiz, TAREAS, "id: T-02", "id: T-01")
    with pytest.raises(UsageError, match="«T-01» está repetida"):
        build_context(raiz, n)


# ── CLI ─────────────────────────────────────────────────────────────────────

CLAVES = [
    "ok",
    "repo",
    "errores",
    "avisos",
    "issue",
    "tarea",
    "dependencias",
    "modo",
    "modelo",
    "revision",
    "entorno",
    "desfase",
    "comentarios",
    "escalado",
    "intentos",
    "continuacion",
    "especificacion",
]


def _cli(
    capsys: pytest.CaptureFixture[str], raiz: Path, *argumentos: str
) -> tuple[int, str, str]:
    codigo = main(["contexto", *argumentos, "--raiz", str(raiz)])
    salida = capsys.readouterr()
    return codigo, salida.out, salida.err


def test_cli_json_con_todos_los_campos(
    capsys: pytest.CaptureFixture[str], doble: FakeGitHub, raiz: Path
) -> None:
    previa = _publica(doble, raiz, state="closed")
    n = _publica(doble, raiz, "T-02")
    doble.add_blocked_by(n, previa)
    doble.add_comment(n, "del dueño")
    doble.add_comment(n, SECRETO, AJENO)
    doble.add_comment(n, SECRETO, APP)
    doble.add_comment(n, f"{MARCA}\nde la App", APP)
    codigo, salida, error = _cli(capsys, raiz, str(n), "--json")
    assert (codigo, error) == (0, "")
    datos = json.loads(salida)
    assert list(datos) == CLAVES
    assert datos["ok"] is True and datos["errores"] == [] and datos["avisos"] == []
    # Sin escalado ni rama en GitHub, no hay de dónde continuar (#212).
    nulos = ("escalado", "continuacion")
    assert all(datos[clave] is not None for clave in CLAVES if clave not in nulos)
    assert datos["continuacion"] is None
    assert datos["escalado"] is None  # sin escalado, null
    assert datos["intentos"]["accion"] == "lanzar" and datos["intentos"]["fallos"] == 0
    assert datos["tarea"]["id"] == "T-02"
    assert [c["texto"] for c in datos["comentarios"]["validos"]] == [
        "del dueño",
        f"{MARCA}\nde la App",
    ]
    assert datos["comentarios"]["ignorados"] == 2
    assert datos["especificacion"][0]["texto"] == "### 1.2 Lectura\n\nCómo se leen."
    assert SECRETO not in salida
    _solo_lee(doble)


@pytest.mark.parametrize("opciones", [[], ["--json"]])
def test_cli_lo_ajeno_no_sale_en_ninguna_salida(
    capsys: pytest.CaptureFixture[str],
    doble: FakeGitHub,
    raiz: Path,
    opciones: list[str],
) -> None:
    bloquea = doble.add_issue(SECRETO, SECRETO, author=user(SECRETO))["number"]
    pr = doble.add_issue(SECRETO, SECRETO, author=user(SECRETO), pull_request=True)[
        "number"
    ]
    bien = _publica(doble, raiz)
    bloqueado = _publica(doble, raiz, "T-02")
    doble.add_comment(bien, SECRETO, user(SECRETO))
    doble.add_comment(bloqueado, SECRETO, user(SECRETO))
    doble.add_blocked_by(bloqueado, bloquea)
    for numero, esperado in ((bloquea, 1), (pr, 1), (bien, 0), (bloqueado, 1)):
        codigo, salida, error = _cli(capsys, raiz, str(numero), *opciones)
        assert codigo == esperado
        assert SECRETO not in salida + error
    _solo_lee(doble)


def test_cli_al_parar_la_salida_es_corta_y_empieza_por_los_motivos(
    capsys: pytest.CaptureFixture[str], doble: FakeGitHub, raiz: Path
) -> None:
    """Claude Code recorta a unos 10 000 caracteres la salida de una orden que falla."""
    cuerpo = f"{'x' * 60_000}\n\n{_issue(raiz, 'T-02').marker}"
    n = _publica(doble, raiz, "T-02", body=cuerpo, state="closed")
    doble.add_comment(n, "y" * 60_000)
    codigo, salida, _ = _cli(capsys, raiz, str(n), "--json")
    assert codigo == 1
    assert len(salida) < 5_000
    datos = json.loads(salida)
    assert list(datos) == CLAVES
    assert list(datos).index("errores") < list(datos).index("issue")
    assert _codigos(datos["errores"]) == ["issue-cerrado"]
    assert datos["issue"]["cuerpo"] is None
    assert datos["comentarios"] is None and datos["especificacion"] is None


def test_cli_resumen_sin_textos(
    capsys: pytest.CaptureFixture[str], doble: FakeGitHub, raiz: Path
) -> None:
    previa = _publica(doble, raiz, state="closed")
    n = _publica(doble, raiz, "T-03")
    doble.add_blocked_by(n, previa)
    doble.add_comment(n, "texto del comentario")
    doble.add_comment(n, SECRETO, AJENO)
    codigo, salida, _ = _cli(capsys, raiz, str(n))
    assert codigo == 0
    assert salida == (
        f"""\
menairos contexto · {REPO}#{n}

  Issue        T-03 · Entorno local (open)
  Tarea        T-03 del hito 0
  Rama         chore/h0-entorno
  Depende de   {REPO}#{previa} (closed)
  Modo         didactico (de: tarea)
  Modelo       plan, sonnet high; implementación, sonnet high
  Revisión     /code-review medium; revisor-plan: no
  Sesión       local (donde: local)
  Desfase      no
  Comentarios  1 (ignorados: 1)
  Intentos     0 de 2 fallidos; lanzar: sonnet high, desde el plan
  Sección      docs/specs/hito-0.md, líneas 17–19 (34 caracteres)

Lanzar la sesión:
  claude --remote-control "menairos-prueba T-03" --model sonnet --effort high \
--permission-mode plan "/menairos:implementar {n}"

Resultado: la tarea se puede hacer.
"""
    )


def test_cli_resumen_de_una_parada_con_avisos(
    capsys: pytest.CaptureFixture[str],
    doble: FakeGitHub,
    raiz: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(CLOUD_VARIABLE, "true")
    previa = _publica(doble, raiz, state="closed")
    n = _publica(doble, raiz, "T-03")
    doble.add_blocked_by(n, previa)
    _cambia(raiz, TAREAS, "Entorno local", "Otro título")
    codigo, salida, _ = _cli(capsys, raiz, str(n))
    assert codigo == 1
    assert "  Desfase      titulo\n" in salida
    assert "\nAvisos (1):\n  desfase\n" in salida
    assert "\nErrores (1):\n  donde-local\n" in salida
    assert salida.endswith("\nResultado: hay que parar.\n")


def test_cli_resumen_con_rangos(
    capsys: pytest.CaptureFixture[str], doble: FakeGitHub, raiz: Path
) -> None:
    texto = ("x" * 9_999 + "\n") * 3
    (raiz / "docs/specs/grande.md").write_text(texto, encoding="utf-8")
    _con_seccion(raiz, "grande.md")
    codigo, salida, _ = _cli(capsys, raiz, str(_publica(doble, raiz)))
    assert codigo == 0
    assert "líneas 1–3 (29999 caracteres, por partes: 1–2, 3–3)" in salida


@pytest.mark.parametrize("numero", ["0", "-1", "022", "x", "#22", "1.0", "", "9" * 19])
def test_cli_un_numero_mal_escrito_es_de_uso(
    capsys: pytest.CaptureFixture[str], doble: FakeGitHub, raiz: Path, numero: str
) -> None:
    with pytest.raises(SystemExit) as salida:
        _cli(capsys, raiz, numero)
    assert salida.value.code == 2
    assert "menairos contexto: error:" in capsys.readouterr().err
    assert doble.calls == []


@pytest.mark.parametrize("modo", ["automatico", "", "didáctico", "Manual"])
def test_cli_un_modo_no_admitido_es_de_uso_con_su_mensaje(
    capsys: pytest.CaptureFixture[str], doble: FakeGitHub, raiz: Path, modo: str
) -> None:
    with pytest.raises(SystemExit) as salida:
        _cli(capsys, raiz, "1", "--modo", modo)
    assert salida.value.code == 2
    error = capsys.readouterr().err
    assert (
        f"«{modo}» no es un modo de /implementar (se admite: manual, didactico)"
        in error
    )
    assert "orden no válida" not in error
    assert doble.calls == []


def test_cli_modo_del_comando(
    capsys: pytest.CaptureFixture[str], doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz, labels=["modo:manual"])
    _, salida, _ = _cli(capsys, raiz, str(n), "--modo", "didactico", "--json")
    datos = json.loads(salida)
    assert datos["modo"] == {"efectivo": "didactico", "origen": "comando"}
    assert datos["modelo"]["orden"].endswith(f'implementar {n} --modo didactico"')


def test_cli_sin_numero(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as salida:
        main(["contexto"])
    assert salida.value.code == 2
    assert "falta un argumento obligatorio: N" in capsys.readouterr().err


def test_cli_un_error_de_uso_sale_con_2(
    capsys: pytest.CaptureFixture[str], doble: FakeGitHub, raiz: Path
) -> None:
    (raiz / "menairos.toml").unlink()
    codigo, salida, error = _cli(capsys, raiz, "1", "--json")
    assert (codigo, salida) == (2, "")
    assert error.startswith("menairos contexto: error: falta «menairos.toml»")
    assert doble.calls == []


# ── Intentos: el modelo del intento (T-16) ──────────────────────────────────


def _falla(
    doble: FakeGitHub, n: int, intento: int, tid: str = "T-01", hora: str = "09:00:00"
) -> None:
    from menairos import app_comments as ac

    marca = ac.Mark("sesion", 0, tid, "implementar", intento, 100 + intento, "0" * 16)
    cuerpo = ac.session_comment(marca, {"resultado": "fallo", "motivo": "x"})
    assert cuerpo is not None
    doble.add_comment(n, cuerpo, APP, created_at=f"2026-12-09T{hora}Z")


def _rama(raiz: Path, tid: str) -> str:
    documento = apply_defaults("tareas", load_document(raiz / TAREAS))
    [tarea] = [t for t in documento["tareas"] if t["id"] == tid]
    return str(tarea["rama"])


def test_sin_fallos_el_intento_lleva_el_modelo_de_siempre(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    doble.add_comment(n, "del dueño")
    contexto = build_context(raiz, n)
    assert contexto.attempts is not None
    assert contexto.attempts["accion"] == "lanzar" and contexto.attempts["fallos"] == 0
    assert contexto.models is not None
    assert contexto.models["implementacion"] == SONNET
    assert contexto.attempts["modelo"] == SONNET


def test_un_fallo_sube_la_implementacion_a_opus_y_no_el_plan(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    _falla(doble, n, 1)
    contexto = build_context(raiz, n)
    assert contexto.models is not None and contexto.attempts is not None
    assert contexto.models["implementacion"] == OPUS
    assert contexto.models["plan"] == SONNET
    assert f"--model {SONNET['modelo']}" in contexto.models["orden"]
    assert contexto.attempts["fallos"] == 1 and contexto.attempts["intento"] == 2
    assert contexto.attempts["otro_enfoque"] is False
    assert contexto.warnings == []


def test_con_opus_de_base_un_fallo_pide_otro_enfoque(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz, "T-02")
    _falla(doble, n, 1, "T-02")
    contexto = build_context(raiz, n)
    assert contexto.models is not None and contexto.attempts is not None
    assert contexto.models["implementacion"] == OPUS
    assert contexto.attempts["otro_enfoque"] is True


def test_con_dos_fallos_se_avisa_y_el_modelo_no_cambia(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    _falla(doble, n, 1)
    _falla(doble, n, 2, hora="10:00:00")
    contexto = build_context(raiz, n)
    assert contexto.ok and contexto.attempts is not None
    assert contexto.attempts["accion"] == "escalar" and contexto.attempts["fallos"] == 2
    assert contexto.models is not None and contexto.models["implementacion"] == SONNET
    assert _codigos(contexto.warnings) == ["intentos-agotados"]


def test_con_la_etiqueta_puesta_se_avisa_que_espera(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz, labels=["modo:manual"])
    _escala(doble, n)
    doble.add_label("necesita-pedro")
    doble.add_event(n, "labeled", "necesita-pedro", created_at="2026-12-09T10:00:05Z")
    contexto = build_context(raiz, n)
    assert contexto.attempts is not None
    assert contexto.attempts["motivo"] == "escalado-pendiente"
    assert _codigos(contexto.warnings) == ["intentos-en-espera"]


def test_un_fallo_anterior_a_la_respuesta_de_pedro_no_sube_el_modelo(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    _falla(doble, n, 1)
    _escala(doble, n, "2026-12-09T10:00:00Z")
    doble.add_comment(n, "A", created_at="2026-12-09T10:05:00Z")
    doble.add_event(n, "unlabeled", "necesita-pedro", created_at="2026-12-09T10:30:00Z")
    contexto = build_context(raiz, n)
    assert contexto.attempts is not None and contexto.models is not None
    assert contexto.attempts["fallos"] == 0
    assert contexto.models["implementacion"] == SONNET


def test_con_un_pr_abierto_de_su_rama_no_hay_politica_de_implementar(
    doble: FakeGitHub, raiz: Path
) -> None:
    """corregir y revisar conservan su modelo: sus intentos son los de las rondas."""
    n = _publica(doble, raiz)
    _falla(doble, n, 1)
    doble.add_pull(_rama(raiz, "T-01"), author=APP)
    contexto = build_context(raiz, n)
    assert contexto.attempts is None
    assert contexto.models is not None and contexto.models["implementacion"] == SONNET


def test_un_pr_de_otra_cuenta_no_quita_la_politica(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    _falla(doble, n, 1)
    doble.add_pull(_rama(raiz, "T-01"), author=user("colaboradora"))
    contexto = build_context(raiz, n)
    assert contexto.attempts is not None and contexto.attempts["fallos"] == 1


def test_sin_marca_de_tarea_no_hay_intentos(doble: FakeGitHub, raiz: Path) -> None:
    n = doble.add_issue("suelto", "sin marca")["number"]
    contexto = build_context(raiz, n)
    assert contexto.attempts is None


def test_el_resumen_de_intentos_no_lleva_texto_del_modelo(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    _falla(doble, n, 1)
    contexto = build_context(raiz, n)
    assert contexto.attempts is not None
    assert '"x"' not in json.dumps(contexto.attempts)
    assert set(contexto.attempts["intentos"][0]) == {
        "papel",
        "intento",
        "ejecucion",
        "resultado",
        "motivo",
        "fecha",
        "comentario",
        "duracion_ms",
        "plan_aprobado",
    }


# ── El esfuerzo máximo es high (T-16, hito-1.md 4.3) ────────────────────────


@pytest.mark.parametrize("esfuerzo", ["xhigh", "max"])
@pytest.mark.parametrize(
    ("entrada", "donde", "campo"),
    [
        (
            'plan = { critica = { modelo = "opus", esfuerzo = "{e}" } }',
            "plan.critica",
            "plan",
        ),
        (
            'implementacion = { critica = { modelo = "opus", esfuerzo = "{e}" } }',
            "implementacion.critica",
            "implementacion",
        ),
        (
            'revisor_plan = { modelo = "opus", esfuerzo = "{e}" }',
            "revisor_plan",
            "revisor_plan",
        ),
    ],
)
def test_un_esfuerzo_xhigh_o_max_se_rebaja_a_high_y_avisa(
    doble: FakeGitHub, raiz: Path, esfuerzo: str, entrada: str, donde: str, campo: str
) -> None:
    _con_toml(raiz, "[modelos]\n" + entrada.replace("{e}", esfuerzo))
    n = _publica(doble, raiz, "T-02")
    contexto = build_context(raiz, n)
    assert contexto.models is not None
    assert contexto.models[campo]["esfuerzo"] == "high"
    avisos = [a for a in contexto.warnings if a["codigo"] == "esfuerzo-rebajado"]
    assert [a["mensaje"] for a in avisos] == [
        f"el esfuerzo {esfuerzo} de modelos.{donde} se rebaja a high: "
        "ninguna sesión pasa de high"
    ]
    assert contexto.ok


def test_la_orden_de_lanzar_no_lleva_un_esfuerzo_mayor_que_high(
    doble: FakeGitHub, raiz: Path
) -> None:
    _con_toml(
        raiz, '[modelos]\nplan = { critica = { modelo = "opus", esfuerzo = "max" } }'
    )
    n = _publica(doble, raiz, "T-02")
    contexto = build_context(raiz, n)
    assert contexto.models is not None
    assert "--effort high" in contexto.models["orden"]
    assert "max" not in contexto.models["orden"]


@pytest.mark.parametrize("esfuerzo", ["low", "medium", "high"])
def test_un_esfuerzo_hasta_high_no_cambia_ni_avisa(
    doble: FakeGitHub, raiz: Path, esfuerzo: str
) -> None:
    _con_toml(
        raiz,
        "[modelos]\nimplementacion = "
        f'{{ critica = {{ modelo = "opus", esfuerzo = "{esfuerzo}" }} }}',
    )
    n = _publica(doble, raiz, "T-02")
    contexto = build_context(raiz, n)
    assert contexto.models is not None
    assert contexto.models["implementacion"]["esfuerzo"] == esfuerzo
    assert "esfuerzo-rebajado" not in _codigos(contexto.warnings)


def test_el_esquema_sigue_admitiendo_xhigh_y_max() -> None:
    """Se quitan del enum en la próxima mayor (abiertas.md): T-16 no lo cambia."""
    modelo = load_schema("menairos")["$defs"]["modelo"]
    assert modelo["properties"]["esfuerzo"]["enum"] == [
        "low",
        "medium",
        "high",
        "xhigh",
        "max",
    ]


def test_el_escalon_de_modelo_no_sube_un_esfuerzo_rebajado(
    doble: FakeGitHub, raiz: Path
) -> None:
    _con_toml(
        raiz,
        "[modelos]\nimplementacion = "
        '{ normal = { modelo = "sonnet", esfuerzo = "max" } }',
    )
    n = _publica(doble, raiz)
    _falla(doble, n, 1)
    contexto = build_context(raiz, n)
    assert contexto.models is not None
    assert contexto.models["implementacion"] == {"modelo": "opus", "esfuerzo": "high"}


# ── Claves de menairos.toml sin efecto (T-15) ───────────────────────────────


def test_contexto_avisa_de_una_clave_sin_efecto_y_sigue(
    doble: FakeGitHub, raiz: Path
) -> None:
    _con_toml(raiz, "[escalado]\nrondas_pr = 4")
    n = _publica(doble, raiz)
    contexto = build_context(raiz, n)
    assert contexto.ok
    avisos = [a for a in contexto.warnings if a["codigo"] == "clave-sin-efecto"]
    assert [a["mensaje"] for a in avisos] == [
        "escalado.rondas_pr = 4 no tiene efecto: se escala tras 2 rondas de corrección"
    ]


# ── Las tareas del N.1 (T-19) ───────────────────────────────────────────────

N1 = "docs/specs/hito-0/correccion.tareas.yaml"
V1 = (
    "✅ El ejemplo se publica y la segunda vez no escribe nada — "
    "`uv run pytest tests/test_spec_publicar.py`"
)


def _n1(raiz: Path) -> dict[str, Any]:
    """El YAML del N.1 del ejemplo, como lo escribe closing_n1, con V1 en falla."""
    from menairos import closing_checks, closing_n1

    tareas = load_document(raiz / TAREAS)["tareas"]
    fallo = closing_n1.Failed("V1", V1, closing_checks.Record("V1", "falla"))
    documento = closing_n1.correction(0, tareas, [fallo])
    assert documento is not None
    closing_n1.write(raiz, 0, documento)
    return documento


def test_una_tarea_del_n1_carga_la_seccion_de_su_comprobacion(
    doble: FakeGitHub, raiz: Path
) -> None:
    """Criterio de T-19: `contexto` de una tarea publicada por --aprobar carga
    `hito-N.md#validación-funcional`, con el enlace relativo a la carpeta del N.1."""
    documento = _n1(raiz)
    tarea = apply_defaults("tareas", documento)["tareas"][0]
    assert tarea["id"] == "T-05"
    publicado = render(tarea, milestone=0, repo=REPO, tasks_file=N1)
    n = doble.add_issue(title=publicado.title, body=publicado.body)["number"]
    contexto = build_context(raiz, n)
    assert contexto.ok, contexto.errors
    assert contexto.warnings == []
    assert contexto.task is not None
    assert (contexto.task["id"], contexto.task["rama"]) == ("T-05", "fix/h0.1-v1")
    assert contexto.drift == {"hay": False, "cambios": [], "editado": False}
    assert contexto.specification is not None
    [seccion] = contexto.specification
    assert seccion["enlace"] == "../hito-0.md#validación-funcional"
    assert seccion["fichero"] == "docs/specs/hito-0.md"
    assert seccion["texto"].startswith("## Validación funcional")
    assert V1 in seccion["texto"]
    _solo_lee(doble)


def test_una_tarea_que_no_esta_en_ninguno_de_los_dos_para(
    doble: FakeGitHub, raiz: Path
) -> None:
    documento = _n1(raiz)
    tarea = apply_defaults("tareas", documento)["tareas"][0]
    publicado = render(tarea, milestone=0, repo=REPO, tasks_file=N1)
    (raiz / N1).unlink()
    n = doble.add_issue(title=publicado.title, body=publicado.body)["number"]
    contexto = build_context(raiz, n)
    _para(contexto, "tarea-borrada")


@pytest.mark.parametrize("estado", ["activo", "inactivo", "retirado"])
def test_contexto_avisa_de_los_dos_modulos_sin_efecto(
    doble: FakeGitHub, raiz: Path, estado: str
) -> None:
    _con_toml(raiz, f'[modulos]\norquestador = "{estado}"\nauto_merge = "{estado}"')
    contexto = build_context(raiz, _publica(doble, raiz, "T-01"))
    avisos = [a for a in contexto.warnings if a["codigo"] == "clave-sin-efecto"]
    assert len(avisos) == 2
    for nombre in ("orquestador", "auto_merge"):
        assert any(nombre in aviso["mensaje"] for aviso in avisos)


# ── Plugins de terceros en manual y didáctico (T-13 del H2) ─────────────────

COMMIT_TERCEROS = "c9308d8f85c0dd11919e9c9620743e5246980241"


def _plugins_toml(*entradas: tuple[str, str, str]) -> str:
    """``(nombre, modos, extra)`` por plugin, al final de menairos.toml."""
    return "".join(
        f'\n[[plugins_terceros]]\nnombre = "{nombre}"\nrepo = "dueno/plugins"\n'
        f'commit = "{COMMIT_TERCEROS}"\nruta = "plugins/{nombre}"\nmodos = {modos}\n'
        + extra
        for nombre, modos, extra in entradas
    )


def _copia(casa: Path, nombre: str, modos: tuple[str, ...], mcp: bool = False) -> Path:
    from menairos import third_party

    plugin = third_party.Plugin(
        nombre, "dueno/plugins", COMMIT_TERCEROS, f"plugins/{nombre}", modos
    )
    ficheros = {
        third_party.PLUGIN_MANIFEST: third_party.File(
            json.dumps({"name": nombre}).encode()
        )
    }
    if mcp:
        ficheros[".mcp.json"] = third_party.File(b"{}")
    carpeta = third_party.cache_folder(plugin, third_party.cache_root(casa))
    third_party.write_plugin(plugin, ficheros, carpeta)
    return carpeta


def _con_plugins(raiz: Path) -> None:
    with (raiz / "menairos.toml").open("a", encoding="utf-8") as fichero:
        fichero.write(
            _plugins_toml(
                ("diseno", '["manual", "didactico"]', ""),
                ("solo-didactico", '["didactico"]', ""),
                ("con-mcp", '["manual"]', ""),
                ("sin-copia", '["manual"]', ""),
            )
        )


def _codigos_y_textos(contexto: Context, codigo: str) -> list[str]:
    return [a["mensaje"] for a in contexto.warnings if a["codigo"] == codigo]


def test_en_manual_la_orden_lleva_los_plugins_admitidos(
    doble: FakeGitHub, raiz: Path, tmp_path: Path
) -> None:
    casa = tmp_path / "casa con espacio"
    _con_plugins(raiz)
    diseno = _copia(casa, "diseno", ("manual", "didactico"))
    _copia(casa, "solo-didactico", ("didactico",))
    _copia(casa, "con-mcp", ("manual",), mcp=True)
    n = _publica(doble, raiz, "T-01")
    contexto = build_context(raiz, n, mode="manual", environ={"HOME": str(casa)})
    assert contexto.models is not None
    assert contexto.models["orden"] == (
        'claude --remote-control "menairos-prueba T-01" --model '
        f"{SONNET['modelo']} --effort {SONNET['esfuerzo']} "
        f"--plugin-dir '{diseno}' --permission-mode plan "
        f'"/menairos:implementar {n} --modo manual"'
    )
    avisos = _codigos_y_textos(contexto, "plugin-sin-habilitar")
    assert avisos[0] == (
        "con-mcp no se habilita: trae servidores MCP y no tiene codigo_revisado"
    )
    assert avisos[1].startswith("sin-copia (dueno/plugins@")
    assert len(avisos) == 2
    # Sin origin/main (este proyecto no es un repo), vale el disco, con aviso.
    [main] = _codigos_y_textos(contexto, "plugins-de-main")
    assert main.startswith("no hay origin/main")


def test_en_didactico_solo_los_de_didactico(
    doble: FakeGitHub, raiz: Path, tmp_path: Path
) -> None:
    casa = tmp_path / "casa"
    _con_plugins(raiz)
    diseno = _copia(casa, "diseno", ("manual", "didactico"))
    solo = _copia(casa, "solo-didactico", ("didactico",))
    n = _publica(doble, raiz, "T-01")
    contexto = build_context(raiz, n, mode="didactico", environ={"HOME": str(casa)})
    assert contexto.models is not None
    assert (
        f"--plugin-dir {diseno} --plugin-dir {solo} --permission-mode"
        in (contexto.models["orden"])
    )
    assert _codigos_y_textos(contexto, "plugin-sin-habilitar") == []


def test_una_copia_cambiada_no_se_habilita(
    doble: FakeGitHub, raiz: Path, tmp_path: Path
) -> None:
    casa = tmp_path / "casa"
    _con_plugins(raiz)
    diseno = _copia(casa, "diseno", ("manual", "didactico"))
    (diseno / "hooks").mkdir()
    (diseno / "hooks" / "hooks.json").write_text("{}")
    n = _publica(doble, raiz, "T-01")
    contexto = build_context(raiz, n, mode="didactico", environ={"HOME": str(casa)})
    assert contexto.models is not None
    assert "--plugin-dir" not in contexto.models["orden"]
    assert any(
        a.startswith("diseno (dueno/plugins@")
        for a in _codigos_y_textos(contexto, "plugin-sin-habilitar")
    )


def test_en_la_nube_no_se_cargan_y_se_avisa(
    doble: FakeGitHub, raiz: Path, tmp_path: Path
) -> None:
    casa = tmp_path / "casa"
    _con_plugins(raiz)
    _copia(casa, "diseno", ("manual", "didactico"))
    n = _publica(doble, raiz, "T-01")
    entorno = {"HOME": str(casa), "CLAUDE_CODE_REMOTE": "true"}
    contexto = build_context(raiz, n, mode="manual", environ=entorno)
    assert contexto.models is not None
    assert "--plugin-dir" not in contexto.models["orden"]
    assert _codigos_y_textos(contexto, "plugin-sin-habilitar") == [
        "en la nube no se cargan los plugins de terceros: diseno, con-mcp, sin-copia"
    ]


def test_en_automatico_no_se_mira_la_cache(
    doble: FakeGitHub, raiz: Path, tmp_path: Path
) -> None:
    _con_plugins(raiz)
    n = _publica(doble, raiz, labels=["modo:automatico"])
    contexto = build_context(raiz, n, environ={"HOME": str(tmp_path / "casa")})
    assert contexto.models is not None and contexto.models["orden"] is None
    codigos = _codigos(contexto.warnings)
    assert "plugin-sin-habilitar" not in codigos
    assert "plugins-de-main" not in codigos


def _git_contexto(raiz: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(raiz), *args],
        check=True,
        capture_output=True,
        env={
            "PATH": os.environ["PATH"],
            "HOME": "/nonexistent",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_AUTHOR_NAME": "Prueba",
            "GIT_AUTHOR_EMAIL": "prueba@example.com",
            "GIT_COMMITTER_NAME": "Prueba",
            "GIT_COMMITTER_EMAIL": "prueba@example.com",
        },
    )


def test_vale_la_lista_de_origin_main_no_la_de_la_rama(
    doble: FakeGitHub, raiz: Path, tmp_path: Path
) -> None:
    """Una rama que añade codigo_revisado no habilita el plugin con MCP (P9)."""
    casa = tmp_path / "casa"
    with (raiz / "menairos.toml").open("a", encoding="utf-8") as fichero:
        fichero.write(_plugins_toml(("con-mcp", '["manual"]', "")))
    _git_contexto(raiz, "init", "-q", "-b", "main")
    _git_contexto(raiz, "add", "-A")
    _git_contexto(raiz, "commit", "-q", "-m", "main")
    _git_contexto(raiz, "update-ref", "refs/remotes/origin/main", "HEAD")
    with (raiz / "menairos.toml").open("a", encoding="utf-8") as fichero:
        fichero.write(f'codigo_revisado = "{COMMIT_TERCEROS}"\n')
    _copia(casa, "con-mcp", ("manual",), mcp=True)
    n = _publica(doble, raiz, "T-01")
    contexto = build_context(raiz, n, mode="manual", environ={"HOME": str(casa)})
    assert contexto.models is not None
    assert "--plugin-dir" not in contexto.models["orden"]
    assert _codigos_y_textos(contexto, "plugins-de-main") == [
        "plugins_terceros del disco no es el de origin/main: vale el de main"
    ]
    assert _codigos_y_textos(contexto, "plugin-sin-habilitar") == [
        "con-mcp no se habilita: trae servidores MCP y no tiene codigo_revisado"
    ]


# ── Desde dónde continúa la tarea (#212) ───────────────────────────────────

RAMA_T01 = "feat/h0-datos"
S = "5" * 40
X = "6" * 40


def _guarda(
    doble: FakeGitHub,
    n: int,
    sha: str = S,
    papel: str = "implementar",
    cuando: str = "2026-12-09T10:00:00Z",
) -> Any:
    """Un escalado de la App de T-01 cuya cabecera guarda RAMA_T01 en ``sha``."""
    from menairos import app_comments as ac

    marca = ac.Mark("escalado", 0, "T-01", papel, 1, 7, "0" * 16)
    textos = {
        "contexto": "c",
        "pregunta": "¿A o B?",
        "opciones": [{"texto": "A", "consecuencia": "a"}] * 2,
        "recomendacion": "A",
        "bloquea": [],
    }
    linea = ac.saved_line(RAMA_T01, sha) if papel == "implementar" else None
    cuerpo = ac.escalation_comment(marca, textos, linea)
    return doble.add_comment(n, cuerpo, APP, created_at=cuando)


def _remota(doble: FakeGitHub, sha: str | None) -> None:
    doble.heads = lambda rama: sha if rama == RAMA_T01 else None


def test_sin_escalados_ni_rama_remota_no_hay_continuacion(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    contexto = build_context(raiz, n)
    assert contexto.ok and contexto.continuation is None
    _solo_lee(doble)


@pytest.mark.parametrize(
    ("remota", "comparacion", "estado", "cabeza"),
    [
        (S, None, "continua", S),
        (X, "ahead", "avanzada", X),
        (None, None, "borrada", None),
        (X, "diverged", "reescrita", None),
        (X, "behind", "reescrita", None),
        (X, None, "reescrita", None),  # 404: GitHub ya no tiene S
    ],
)
def test_la_rama_guardada_dice_desde_donde_se_parte(
    doble: FakeGitHub,
    raiz: Path,
    remota: str | None,
    comparacion: str | None,
    estado: str,
    cabeza: str | None,
) -> None:
    n = _publica(doble, raiz)
    _guarda(doble, n)
    _remota(doble, remota)
    if comparacion is not None:
        doble.compares[(S, X)] = comparacion
    contexto = build_context(raiz, n)
    assert contexto.ok
    assert contexto.continuation == {
        "estado": estado,
        "rama": RAMA_T01,
        "guardada": S,
        "punta": remota,
        "cabeza": cabeza,
    }
    _solo_lee(doble)


def test_una_rama_remota_que_ningun_escalado_guardo_no_tiene_registro(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    _remota(doble, X)
    contexto = build_context(raiz, n)
    assert contexto.continuation == {
        "estado": "sin-registro",
        "rama": RAMA_T01,
        "guardada": None,
        "punta": X,
        "cabeza": None,
    }


def test_el_escalado_del_repaso_no_oculta_la_rama_guardada(
    doble: FakeGitHub, raiz: Path
) -> None:
    n = _publica(doble, raiz)
    _guarda(doble, n)
    _guarda(doble, n, papel="repaso", cuando="2026-12-09T12:00:00Z")
    _remota(doble, S)
    contexto = build_context(raiz, n)
    assert contexto.continuation is not None
    assert contexto.continuation["estado"] == "continua"
    assert contexto.escalation is not None
    assert contexto.escalation["comentario"]["papel"] == "repaso"


def test_un_fallo_tras_la_respuesta_sigue_partiendo_de_la_rama_guardada(
    doble: FakeGitHub, raiz: Path
) -> None:
    from menairos import app_comments as ac

    n = _publica(doble, raiz)
    _guarda(doble, n)
    doble.add_comment(n, "A", created_at="2026-12-09T10:05:00Z")
    doble.add_event(n, "unlabeled", "necesita-pedro", created_at="2026-12-09T10:30:00Z")
    marca = ac.Mark("fallo", 0, "T-01", "implementar", 2, 8, "1" * 16)
    fallo = ac.failure_comment(marca, n, "https://ejemplo/8", "sin-salida")
    doble.add_comment(n, fallo, APP, created_at="2026-12-09T11:00:00Z")
    _remota(doble, S)
    contexto = build_context(raiz, n)
    assert contexto.attempts is not None and contexto.attempts["fallos"] == 1
    assert contexto.continuation is not None
    assert contexto.continuation["cabeza"] == S


def test_con_su_pr_abierto_no_hay_continuacion(doble: FakeGitHub, raiz: Path) -> None:
    n = _publica(doble, raiz)
    _guarda(doble, n)
    _remota(doble, S)
    doble.add_pull(RAMA_T01, "cuerpo", head_sha=S, author=APP)
    assert build_context(raiz, n).continuation is None


@pytest.mark.parametrize("donde", ["rama", "comparacion"])
def test_otro_error_de_github_sale_con_2_y_nunca_es_borrada(
    doble: FakeGitHub,
    raiz: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    donde: str,
) -> None:
    monkeypatch.setattr(github, "RETRY_WAITS", ())
    n = _publica(doble, raiz)
    _guarda(doble, n)
    _remota(doble, X)
    if donde == "rama":
        doble.head_ref_status = 500
    else:
        doble.compares[(S, X)] = 500
    with pytest.raises(task_context.ContinuationUnreadable):
        build_context(raiz, n)
    monkeypatch.chdir(raiz)
    assert main(["contexto", str(n), "--json"]) == 2
    salida = capsys.readouterr()
    assert salida.out == "" and "menairos contexto: error:" in salida.err
