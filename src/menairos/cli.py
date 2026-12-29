"""Command-line entry point for Menairos.

Every text the CLI shows is in Spanish, argparse's own included: the usage
prefix, the group titles, ``-h`` and the error messages the ``spec`` commands
can produce are translated with argparse's public API and a small table.
"""

import argparse
import json
import os
import re
import sys
from collections.abc import Iterable, Mapping
from datetime import date
from pathlib import Path
from typing import Any, NoReturn, TextIO

from menairos import (
    __version__,
    attempts,
    captures,
    closing_captures,
    closing_checks,
    closing_data,
    closing_launch,
    closing_marks,
    consumption,
    environment,
    hooks,
    launches,
    menairos_ref,
    milestone_status,
    orchestrator,
    pr_diff,
    pr_merge,
    pr_policy,
    pr_rounds,
    pr_wake,
    session_bundle,
    session_complete,
    session_correct,
    session_init,
    session_install,
    session_place,
    session_review,
    session_settings,
    session_version,
    spec_changes,
    spec_loop_run,
    spec_metrics,
    spec_new,
    spec_next,
    spec_phases,
    spec_review,
    spec_review_codex,
    spec_review_rounds,
    spec_secrets,
    spec_solver,
    spec_state,
    stacks,
    sweep,
    third_party,
    tracking_sync,
)
from menairos.app_comments import REASONS, WARNINGS
from menairos.decision_validation import (
    DecisionReport,
    FileSummary,
    is_task_id,
    validate_decisions,
)
from menairos.environment import core
from menairos.environment.core import automatic_in_actions
from menairos.escalation import EscalationError
from menairos.github import ForbiddenRequest, GitHub, GitHubError
from menairos.milestone_closing import Closing, close_milestone
from menairos.milestone_report import (
    MilestoneReport,
    build_report,
    run_check,
    write_correction,
    write_report,
)
from menairos.models import COMMAND_MODES
from menairos.notices import Notice
from menairos.publisher import REFUSED_FILE, GitFailure, Inputs, Stopped, publish
from menairos.safe_read import NotReadable
from menairos.schemas import Issue, apply_defaults
from menairos.session_output import (
    CLOSING_TASK,
    UnreadableOutput,
    check_output,
    read_output,
)
from menairos.spec_publication import Item, Publication, publish_spec
from menairos.spec_review_codex import CodexReportInvalid, CodexUnavailable
from menairos.spec_review_rounds import ReviewRefused, Saved
from menairos.spec_state import State, StateError
from menairos.spec_validation import (
    CONFIG_CHECKS,
    CONFIG_FILE,
    DATA_CHECKS,
    Finding,
    Report,
    UsageError,
    latest_milestone,
    load_required,
    validate_spec,
)
from menairos.synchronization import Synchronization, synchronize
from menairos.task_context import Context, build_context

_ARGPARSE_ERRORS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"unrecognized arguments: (.*)"), "argumentos no reconocidos: {0}"),
    (re.compile(r"argument (\S+): expected one argument"), "a {0} le falta su valor"),
    (
        re.compile(r"argument (\S+): invalid choice: (.*?) \(choose from (.*)\)"),
        "orden no válida: {1} (se admite: {2})",
    ),
    (
        re.compile(r"the following arguments are required: (.*)"),
        "falta un argumento obligatorio: {0}",
    ),
    (
        re.compile(r"argument (\S+): ignored explicit argument (.*)"),
        "{0} no admite un valor: {1}",
    ),
    (re.compile(r"argument (\S+): (.*)"), "{0}: {1}"),
)


def _translate(message: str) -> str:
    """Spanish version of an argparse error message (unchanged if unknown)."""
    for pattern, spanish in _ARGPARSE_ERRORS:
        match = pattern.fullmatch(message)
        if match:
            return spanish.format(*match.groups())
    return message


class _Formatter(argparse.HelpFormatter):
    """Help formatter with the Spanish usage prefix."""

    def add_usage(
        self,
        usage: str | None,
        actions: Iterable[argparse.Action],
        groups: Iterable[Any],
        prefix: str | None = None,
    ) -> None:
        super().add_usage(usage, actions, groups, "uso: " if prefix is None else prefix)


class _Parser(argparse.ArgumentParser):
    """ArgumentParser in Spanish: own ``-h``, «opciones» group and errors."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(
            formatter_class=_Formatter, add_help=False, allow_abbrev=False, **kwargs
        )
        self.options = self.add_argument_group("opciones")
        self.options.add_argument(
            "-h", "--help", action="help", help="muestra esta ayuda y termina"
        )

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {_translate(message)}\n")


def _check_id(text: str) -> str:
    """A ✅ id (``V1``, ``V2``…) for ``informe --comprobacion``."""
    if closing_checks.ID.fullmatch(text) is None:
        raise argparse.ArgumentTypeError(
            f"«{text}» no es el id de una comprobación ✅ (V1, V2…)"
        )
    return text


def _milestone(text: str) -> int:
    """``--hito``: a non-negative integer written without leading zeros."""
    if not re.fullmatch(r"0|[1-9][0-9]*", text):
        raise argparse.ArgumentTypeError(f"«{text}» no es un número de hito (0, 1, 2…)")
    try:
        return int(text)
    except ValueError:  # more digits than Python converts
        raise argparse.ArgumentTypeError(f"«{text[:20]}…» es demasiado largo") from None


def _task_id(text: str) -> str:
    """``T-xx``: an id as the schemas write it (``T-05``, ``T-104``)."""
    if not is_task_id(text):
        raise argparse.ArgumentTypeError(
            f"«{text}» no es el id de una tarea (T-05, T-104…)"
        )
    return text


def _task_or_closing(text: str) -> str:
    """``T-xx`` or ``cierre``, the fixed task of the milestone's closing."""
    return text if text == CLOSING_TASK else _task_id(text)


def _phase(text: str) -> int:
    """``N``: a phase of ``/crear-spec``, from 1 to 8."""
    if not re.fullmatch(r"[1-8]", text):
        raise argparse.ArgumentTypeError(
            f"«{text[:20]}» no es una fase de /crear-spec (1 a {spec_state.LAST})"
        )
    return int(text)


def _positive_number(text: str, noun: str) -> int:
    """A positive integer written without leading zeros; ``noun`` is for the error."""
    if not re.fullmatch(r"[1-9][0-9]{0,17}", text):
        raise argparse.ArgumentTypeError(
            f"«{text[:20]}» no es el número de {noun} (1, 2, 3…)"
        )
    return int(text)


def _utc_date(text: str) -> date:
    """``--dia``: a UTC day, ``AAAA-MM-DD``."""
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            raise ValueError(text)
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"«{text[:20]}» no es un día AAAA-MM-DD"
        ) from None


def _issue_number(text: str) -> int:
    """``N``: the number of an issue."""
    return _positive_number(text, "un issue")


def _run_id(text: str) -> int:
    """``--ejecucion``: the ``run_id`` of a workflow run."""
    if not re.fullmatch(r"[1-9][0-9]{0,18}", text):
        raise argparse.ArgumentTypeError(
            f"«{text[:20]}» no es el número de una ejecución"
        )
    return int(text)


def _pull_number(text: str) -> int:
    """``PR``: the number of a pull request."""
    return _positive_number(text, "un PR")


def _command_mode(text: str) -> str:
    """``--modo``: a mode ``/implementar`` works in."""
    if text not in COMMAND_MODES:
        raise argparse.ArgumentTypeError(
            f"«{text[:20]}» no es un modo de /implementar "
            f"(se admite: {', '.join(COMMAND_MODES)})"
        )
    return text


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = _Parser(
        prog="menairos",
        description=(
            "Menairos: método de desarrollo con agentes de IA, "
            "distribuido como plugin de Claude Code."
        ),
    )
    parser.options.add_argument(
        "--version",
        action="store_true",
        help="muestra la versión y termina",
    )
    commands = parser.add_subparsers(
        title="órdenes", dest="orden", metavar="ORDEN", parser_class=_Parser
    )
    spec = commands.add_parser(
        "spec",
        help="la especificación de un hito",
        description="Órdenes sobre la especificación de un hito.",
    )
    spec_commands = spec.add_subparsers(
        title="órdenes", dest="suborden", metavar="ORDEN", required=True
    )
    validar: _Parser = spec_commands.add_parser(
        "validar",
        help="comprueba la especificación (errores E01–E18 y avisos A01–A07)",
        description=(
            "Comprueba menairos.toml, docs/specs/hito-N.md y hito-N.tareas.yaml, "
            "docs/abiertas.md y docs/decisiones/. Sale con 0 sin errores (aunque "
            "haya avisos), 1 con errores y 2 si no se puede ejecutar."
        ),
    )
    _spec_options(validar, "salida en JSON: ok, errores y avisos")
    validar.set_defaults(run=_spec_validar)
    publicar: _Parser = spec_commands.add_parser(
        "publicar",
        help="publica el hito en GitHub: etiquetas, milestone, issues y dependencias",
        description=(
            "Comprueba la especificación con spec validar y publica en el repo de "
            "proyecto.repo de menairos.toml las etiquetas, el milestone, un issue por "
            "tarea y sus dependencias «blocked by». Repetirla no duplica nada, y nunca "
            "cierra ni borra un issue. Sale con 0 si todo se publicó (aunque haya "
            "avisos), 1 con errores y 2 si no se puede ejecutar."
        ),
    )
    publicar.options.add_argument(
        "--seco",
        action="store_true",
        help="muestra lo que haría sin escribir nada en GitHub",
    )
    _spec_options(
        publicar,
        "salida en JSON: creados, actualizados, quitados, sin cambios, avisos y "
        "errores",
    )
    publicar.set_defaults(run=_spec_publicar)
    nuevo: _Parser = spec_commands.add_parser(
        "nuevo",
        help="crea la carpeta de una especificación nueva, con git y su esqueleto",
        description=(
            "Crea NOMBRE como carpeta de git (rama main) con el esqueleto de los "
            "documentos (producto, diseño, hitos, abiertas y el hito 1), un borrador "
            "de menairos.toml, .menairos/estado-spec.toml y el primer commit. No toca "
            "GitHub: el repo lo crea /preparar-entorno. Después, dentro de la carpeta, "
            "/crear-spec recorre las ocho fases. Con --mvp parte de un MVP (también "
            "deja el inventario por rellenar); con --mvp --evolucionar el esqueleto "
            "va dentro del repo del MVP. Sale con 0, con 1 si se escribieron los "
            "ficheros pero falló el commit y con 2 si no se puede ejecutar."
        ),
    )
    nuevo.add_argument_group("argumentos").add_argument(
        "nombre",
        nargs="?",
        metavar="NOMBRE",
        help=(
            "el nombre del proyecto y de su carpeta (con --evolucionar es opcional: "
            "por defecto, el de la carpeta del MVP)"
        ),
    )
    nuevo.options.add_argument(
        "--repo",
        metavar="DUENO/REPO",
        help="el repo de GitHub (por defecto, pendiente/NOMBRE: la fase 6 lo cambia)",
    )
    nuevo.options.add_argument(
        "--en",
        type=Path,
        default=None,
        metavar="CARPETA",
        help="la carpeta donde crear NOMBRE (por defecto, la actual)",
    )
    nuevo.options.add_argument(
        "--mvp",
        metavar="RUTA",
        help=(
            "modo MVP: parte del MVP que hay en RUTA (una carpeta de git). Pasa "
            "gitleaks por toda su historia antes de escribir nada, deja "
            "docs/inventario-mvp.md y anota en el estado lo que decidió la fase 0"
        ),
    )
    nuevo.options.add_argument(
        "--evolucionar",
        action="store_true",
        help=(
            "con --mvp: añade el esqueleto dentro del repo del MVP (con el árbol "
            "limpio y sin sobrescribir nada) en vez de crear una carpeta nueva"
        ),
    )
    nuevo.options.add_argument(
        "--sin-secretos",
        action="store_true",
        help=(
            "con --mvp: no pasa gitleaks (solo si el resultado va a ser privado); "
            "el estado lo anota como «sin comprobar»"
        ),
    )
    nuevo.set_defaults(run=_spec_nuevo)
    secretos: _Parser = spec_commands.add_parser(
        "secretos",
        help="pasa gitleaks por toda la historia de un MVP (fase 0 del modo MVP)",
        description=(
            "Escanea con gitleaks todos los commits de todas las ramas del repo RUTA "
            "(no solo su árbol actual): una clave borrada después sigue en la historia "
            "y se publica con ella. Busca gitleaks en el PATH y en la caché de "
            "pre-commit. Nunca muestra la clave: solo la regla, el fichero, la línea "
            "y el commit. El resultado es «limpio», «con_hallazgos» o «no_comprobado» "
            "(sin hallazgos, pero con un .gitleaksignore, un .gitleaks.toml o un clon "
            "superficial que pueden esconder claves). Con --anotar lo escribe en "
            "mvp.secretos de .menairos/estado-spec.toml, y para publicar en abierto "
            "hace falta «limpio». Sale con 0 si es limpio, 1 si hay hallazgos o no es "
            "fiable y 2 si no se puede ejecutar (sin git, sin gitleaks, sin [mvp])."
        ),
    )
    secretos.add_argument_group("argumentos").add_argument(
        "ruta",
        nargs="?",
        type=Path,
        default=None,
        metavar="RUTA",
        help=(
            "la raíz del repo del MVP (por defecto, la carpeta actual; con --anotar, "
            "la de mvp.origen del estado)"
        ),
    )
    secretos.options.add_argument(
        "--anotar",
        action="store_true",
        help=(
            "escribe el resultado en mvp.secretos del estado de /crear-spec (no hace "
            "commit: propone el que hay que hacer)"
        ),
    )
    secretos.options.add_argument(
        "--json",
        action="store_true",
        help="salida en JSON: ok, resultado, commits, hallazgos, avisos y anotado",
    )
    _root_option(secretos)
    secretos.set_defaults(run=_spec_secretos)
    estado: _Parser = spec_commands.add_parser(
        "estado",
        help="dónde se quedó /crear-spec: fase actual, cerradas y a revisar",
        description=(
            "Lee .menairos/estado-spec.toml y dice la fase actual, las fases cerradas "
            "con su resumen y las que están a revisar porque otra se reabrió. Tras un "
            "/clear, la conversación de /crear-spec sigue desde aquí y desde los "
            "documentos. Sale con 0 y con 2 si no se puede leer el estado."
        ),
    )
    estado.options.add_argument(
        "--json", action="store_true", help="salida en JSON: la fase actual y las fases"
    )
    _root_option(estado)
    estado.set_defaults(run=_spec_estado)
    fase: _Parser = spec_commands.add_parser(
        "fase",
        help="cierra o reabre una fase de /crear-spec",
        description="Cambia .menairos/estado-spec.toml; no hace commits.",
    )
    fase_commands = fase.add_subparsers(
        title="órdenes", dest="accion", metavar="ORDEN", required=True
    )
    cerrar: _Parser = fase_commands.add_parser(
        "cerrar",
        help="cierra la fase actual si lo que escribió cumple el formato",
        description=(
            "Comprueba que la fase escribió donde dice hito-0.md 4.2 (las secciones "
            "existen y dicen algo; la fase 4, además, un ADR de stack y las plantillas "
            "de menairos.toml; la 8, que spec validar no da errores) y la cierra con "
            "su resumen. Tiene que ser la fase actual. Sale con 0 si queda cerrada "
            "(o ya "
            "lo estaba), 1 si el formato falla (no cambia nada) y 2 si no se puede "
            "ejecutar."
        ),
    )
    cerrar.add_argument_group("argumentos").add_argument(
        "numero", type=_phase, metavar="N", help="la fase (1 a 8)"
    )
    cerrar.options.add_argument(
        "--resumen",
        required=True,
        metavar="TEXTO",
        help="lo decidido en la fase, en una línea",
    )
    _root_option(cerrar)
    cerrar.set_defaults(run=_fase_cerrar)
    reabrir: _Parser = fase_commands.add_parser(
        "reabrir",
        help="reabre una fase cerrada y marca a revisar las que dependen de ella",
        description=(
            "La fase pasa a pendiente y pasa a «a revisar» cada fase posterior ya "
            "cerrada que depende de ella (A05 lo avisa en spec validar). Solo se "
            "reabre la nombrada. En un hito que escribe sus cambios como diff "
            "(docs/specs/cambios-hito-N.md, que crea si falta), una fase de la 1 a "
            "la 6 solo pasa a «a revisar» si el diff toca sus secciones; al cerrar "
            "la reabierta se vuelve a mirar. Sale con 0 y con 2 si no se puede "
            "ejecutar."
        ),
    )
    reabrir.add_argument_group("argumentos").add_argument(
        "numero", type=_phase, metavar="N", help="la fase (1 a 8)"
    )
    reabrir.options.add_argument(
        "--motivo", metavar="TEXTO", default="", help="por qué se reabre, en una línea"
    )
    _root_option(reabrir)
    reabrir.set_defaults(run=_fase_reabrir)
    _time_parsers(spec_commands)
    _revision_parsers(spec_commands)
    _loop_parsers(spec_commands)
    aprobar: _Parser = spec_commands.add_parser(
        "aprobar",
        help="anota el OK de Pedro a la especificación revisada de un hito",
        description=(
            "Anota en .menairos/estado-spec.toml que el hito está aprobado. Exige spec "
            "validar sin errores, el informe de la revisión y, si la primera ronda "
            "dejó bloqueantes sin descartar, la segunda. En un hito con cambios como "
            "diff (docs/specs/cambios-hito-N.md), antes los fusiona en producto.md y "
            "diseno.md, todos o ninguno. No hace commits ni publica. "
            "Sale con 0 si queda aprobado (o ya lo estaba), 1 si todavía no se puede "
            "y 2 si no se puede ejecutar (sin estado de /crear-spec)."
        ),
    )
    _spec_options(
        aprobar, "salida en JSON: ok, hito, aprobada, fusionados, avisos y errores"
    )
    aprobar.set_defaults(run=_spec_aprobar)
    siguiente: _Parser = spec_commands.add_parser(
        "siguiente",
        help="abre la especificación del hito siguiente a uno cerrado",
        description=(
            "Prepara /crear-spec --siguiente: exige el hito N cerrado (su informe "
            "docs/specs/hito-N/informe.md con una «Versión:» X.Y.Z), reabre la fase 7 "
            "(la 8 queda a revisar), anota hito_actual = N+1 en "
            ".menairos/estado-spec.toml (lo crea, con las ocho fases «anteriores al "
            "estado», si no existe) y crea hito-N+1.md y su YAML si faltan, sin "
            "sobrescribir nada. Da las decisiones «corregir» y los fallos [!] del "
            "informe, y lista los docs/specs/hito-N+1-*.md que existan (la "
            "preparación del hito: /crear-spec --siguiente los lee). Repetirla no "
            "reabre nada: solo vuelve a crear los documentos que falten. No hace "
            "commits. Sale con 0, con 1 si todavía no se puede y con 2 si no se "
            "puede ejecutar."
        ),
    )
    _spec_options(
        siguiente,
        "salida en JSON: ok, hito, siguiente, version, estado_creado, cambiado, "
        "ficheros, preparacion, corregir, fallos, fase_actual, avisos y errores",
        "número del hito cerrado, no del que se abre (por defecto, el mayor con "
        "docs/specs/hito-N/informe.md)",
    )
    siguiente.set_defaults(run=_spec_siguiente)
    decisiones = commands.add_parser(
        "decisiones",
        help="los ficheros de decisiones de un hito",
        description="Órdenes sobre los ficheros de decisiones de un hito.",
    )
    decisiones_commands = decisiones.add_subparsers(
        title="órdenes", dest="suborden", metavar="ORDEN", required=True
    )
    validar_decisiones: _Parser = decisiones_commands.add_parser(
        "validar",
        help="comprueba los ficheros de decisiones (errores D01–D05) y los resume",
        description=(
            "Comprueba docs/specs/hito-N/decisiones/: el esquema, las coherencias de "
            "las decisiones, que el fichero se llame como su tarea, que esa tarea "
            "esté en hito-N.tareas.yaml y que ningún valor sin comillas lleve un "
            "« #» que YAML tome por comentario. Resume las decisiones de cada "
            "fichero y del total por quién las decidió (pedro o agente) y lista las "
            "marcadas (difíciles de revertir o de impacto alto). Sale con 0 sin "
            "errores, 1 con errores y 2 si no se puede ejecutar."
        ),
    )
    validar_decisiones.add_argument_group("argumentos").add_argument(
        "tareas",
        nargs="*",
        type=_task_id,
        metavar="T-xx",
        help="solo los ficheros de estas tareas (por defecto, todos los del hito)",
    )
    _spec_options(validar_decisiones, "salida en JSON: ok, ficheros, total y errores")
    validar_decisiones.set_defaults(run=_decisiones_validar)
    salida = commands.add_parser(
        "salida",
        help="el salida.json que una sesión entrega al publicador",
        description="Órdenes sobre el salida.json de una sesión (hito-1.md 1.4).",
    )
    salida_commands = salida.add_subparsers(
        title="órdenes", dest="suborden", metavar="ORDEN", required=True
    )
    validar_salida: _Parser = salida_commands.add_parser(
        "validar",
        help="comprueba un salida.json contra su esquema",
        description=(
            "Comprueba un salida.json: su esquema (con las variantes por papel y por "
            "resultado), las longitudes en caracteres y en bytes UTF-8 y que las "
            "decisiones marcadas sean de la tarea. Sin --sesion, el fichero final "
            "que recibe el publicador; con --sesion, el que deja el modelo, sin los "
            "campos que escribe el workflow (metricas y revision.sha). Sale con 0 si "
            "es válido, 1 con los motivos si no lo es y 2 si no se puede leer."
        ),
    )
    validar_salida.add_argument_group("argumentos").add_argument(
        "fichero", type=Path, metavar="FICHERO", help="el salida.json"
    )
    validar_salida.options.add_argument(
        "--sesion",
        action="store_true",
        help="el fichero del modelo: rechaza metricas y revision.sha",
    )
    validar_salida.options.add_argument(
        "--json",
        action="store_true",
        help="salida en JSON: ok, fichero, sesion y errores",
    )
    validar_salida.set_defaults(run=_salida_validar)
    completar: _Parser = salida_commands.add_parser(
        "completar",
        help="escribe el salida.json final de una sesión, con sus métricas",
        description=(
            "Lo lanza el workflow después de la sesión, fuera del sandbox. Comprueba "
            "el salida.json que dejó el modelo (como validar --sesion), le añade "
            "metricas, del mensaje result del execution_file, y escribe el fichero "
            "final en la carpeta del artefacto, fuera del proyecto. Abre el fichero "
            "del modelo sin seguir enlaces y no escribe nada de su contenido en la "
            "salida. Si el execution_file muestra la cuota de Max agotada (dos "
            "señales a la vez, menairos.quota), deja también cuota.json en esa "
            "carpeta, aunque la sesión no dejara salida.json: el publicador no "
            "gasta el intento. Deja siempre metricas.json (métricas, denegaciones de "
            "dontAsk con sus órdenes filtradas, qué cortó la sesión y si murió al "
            "arrancar), aunque no haya salida.json. "
            "Sale con 0 si lo escribe, 1 con los motivos si no es "
            "válido (y no escribe nada) y 2 si no se puede leer o escribir."
        ),
    )
    completar.add_argument_group("argumentos").add_argument(
        "fichero", type=Path, metavar="FICHERO", help="el salida.json del modelo"
    )
    completar.options.add_argument(
        "--ejecucion",
        type=Path,
        required=True,
        metavar="FICHERO",
        help="el execution_file de claude-code-action",
    )
    completar.options.add_argument(
        "--destino",
        type=Path,
        required=True,
        metavar="CARPETA",
        help="la carpeta del artefacto, fuera del proyecto",
    )
    completar.options.add_argument(
        "--sha",
        metavar="SHA",
        help=(
            "en una revisión, la cabeza que el workflow sacó para la sesión: va en "
            "revision.sha (nunca la escribe el modelo)"
        ),
    )
    completar.options.add_argument(
        "--fin-sesion",
        choices=("success", "failure", "cancelled", "skipped"),
        help=(
            "cómo acabó el paso de la sesión (steps.*.outcome): sin success, "
            "metricas.json dice si la cortó el tope de turnos u otro fallo"
        ),
    )
    completar.options.add_argument(
        "--max-turnos",
        type=int,
        metavar="N",
        help="el tope de turnos de la sesión, para saber si fue él quien la cortó",
    )
    _root_option(completar)
    completar.set_defaults(run=_salida_completar)
    sesion = commands.add_parser(
        "sesion",
        help="la sesión del modelo en GitHub Actions",
        description="Órdenes del workflow de la sesión en Actions (hito-1.md 1.6).",
    )
    sesion_commands = sesion.add_subparsers(
        title="órdenes", dest="suborden", metavar="ORDEN", required=True
    )
    ajustes: _Parser = sesion_commands.add_parser(
        "ajustes",
        help="escribe los ajustes de la sesión (--settings)",
        description=(
            "Escribe el JSON que el workflow pasa a Claude Code con --settings: el "
            "sandbox obligatorio, la red de Bash sin dominios, el borrado de "
            "credenciales, el modo dontAsk con las órdenes del contrato del stack, "
            "git local y menairos, y WebFetch a los dominios de documentación de las "
            "plantillas, los de sesion.dominios_documentacion y pypi.org. Solo lee "
            "menairos.toml y las plantillas de Menairos; el fichero tiene que ir "
            "fuera del proyecto. Sale con 0 si lo escribe y 2 si no puede."
        ),
    )
    ajustes.options.add_argument(
        "--salida",
        type=Path,
        required=True,
        metavar="FICHERO",
        help="dónde escribirlo, fuera del proyecto",
    )
    ajustes.options.add_argument(
        "--papel",
        choices=session_settings.ROLES,
        default="implementar",
        help=(
            "implementar (por defecto) o revisar, que es de solo lectura: git que "
            "solo lee, escribir salida.json y nada de red"
        ),
    )
    ajustes.options.add_argument(
        "--continua",
        action="store_true",
        help=(
            "con implementar, la sesión parte de la rama que guardó un escalado: "
            "añade git merge, para incorporar main"
        ),
    )
    _root_option(ajustes)
    ajustes.set_defaults(run=_sesion_ajustes)
    instalar: _Parser = sesion_commands.add_parser(
        "instalar",
        help="instala las dependencias del proyecto, antes de la sesión",
        description=(
            "Lo lanza el workflow antes de la sesión, que no tiene red, en un paso sin "
            "modelo ni secretos. Ejecuta lo que declara cada plantilla de lenguaje en "
            "[instalacion], en el orden de stack.plantillas: con uv, uv sync --frozen "
            "si hay uv.lock; con npm, npm ci sin los scripts de los paquetes, después "
            "de comprobar que todo lo de package-lock.json sale del registro o del "
            "propio repo, y los navegadores de Playwright, con su instalador encerrado "
            "en bubblewrap. Para en la primera plantilla que falle. Sale con 0 si todo "
            "se instala, 1 si una plantilla falla (dice cuál) y 2 si no puede leer "
            "menairos.toml o las plantillas."
        ),
    )
    _root_option(instalar)
    instalar.set_defaults(run=_sesion_instalar)
    terceros: _Parser = sesion_commands.add_parser(
        "terceros",
        help="trae los plugins de terceros de la sesión, antes de ella",
        description=(
            "Lo lanza el workflow antes de la sesión, en un paso sin modelo ni "
            "secretos. Trae de GitHub cada plugin de plugins_terceros con el modo "
            "automatico, en su commit, y aplica la tabla de admisión: si todos "
            "cargan, los escribe como un marketplace en la carpeta de --salida, que "
            "no debe existir. Con revisar no trae ninguno. Sale con 0 si ninguno "
            "está bloqueado (con o sin plugins), 1 si alguno lo está (dice cuál y "
            "por qué; la sesión no arranca) y 2 si no puede leer menairos.toml o "
            "escribir la carpeta."
        ),
    )
    terceros.options.add_argument(
        "--salida",
        type=Path,
        required=True,
        metavar="CARPETA",
        help="dónde escribir el marketplace, fuera del proyecto",
    )
    terceros.options.add_argument(
        "--papel",
        choices=session_settings.ROLES,
        default="implementar",
        help="el papel de la sesión: con revisar no carga ninguno",
    )
    terceros.options.add_argument(
        "--json",
        action="store_true",
        help="salida en JSON: cargan, bloqueados y omitidos",
    )
    _root_option(terceros)
    terceros.set_defaults(run=_sesion_terceros)
    topes: _Parser = sesion_commands.add_parser(
        "topes",
        help="los topes de la sesión, de menairos.toml",
        description=(
            "Da en JSON los topes de una sesión, de guardarrailes. Con implementar: "
            "timeout_min (plan + implementacion), timeout_sesion_min (15 minutos "
            "menos, como poco 1) y max_turnos (plan + implementacion). Con revisar: "
            "timeout_sesion_min (revision), timeout_min (15 minutos más) y "
            "max_turnos (revision). Solo lee menairos.toml. Sale con 0, o con 2 si "
            "no lo puede leer."
        ),
    )
    topes.options.add_argument(
        "--papel",
        choices=session_settings.ROLES,
        default="implementar",
        help="implementar (por defecto) o revisar",
    )
    _root_option(topes)
    topes.set_defaults(run=_sesion_topes)
    escalon: _Parser = sesion_commands.add_parser(
        "modelo",
        help="el modelo del siguiente intento de un papel (el escalón de T-16)",
        description=(
            "Da en JSON el modelo, el esfuerzo y si toca otro enfoque para el "
            "siguiente intento de --papel, con --fallos intentos fallidos sobre el "
            "modelo base --modelo y --esfuerzo (la política de intentos, T-16): sin "
            "fallos, el base; con uno, un escalón más (Sonnet pasa a Opus), o el "
            "mismo con otro enfoque si ya es el más alto. El esfuerzo no sube. No "
            "lee nada. Sale con 0, o con 2 si los fallos ya escalan."
        ),
    )
    escalon.options.add_argument(
        "--papel", required=True, choices=attempts.ROLES, help="el papel de la sesión"
    )
    escalon.options.add_argument(
        "--fallos",
        required=True,
        type=int,
        metavar="N",
        help="los intentos fallidos de su ventana o su ronda",
    )
    escalon.options.add_argument(
        "--modelo", required=True, metavar="MODELO", help="el modelo base del papel"
    )
    escalon.options.add_argument(
        "--esfuerzo",
        required=True,
        choices=("low", "medium", "high"),
        help="el esfuerzo base (como mucho high)",
    )
    escalon.set_defaults(run=_sesion_modelo)
    revisar: _Parser = sesion_commands.add_parser(
        "revisar",
        help="decide si un PR de la App tiene sesión de revisión (la puerta)",
        description=(
            "La puerta del workflow revisar, sin modelo y con un token de lectura. "
            "Se lanza en la rama por defecto del proyecto, con los commits del PR "
            "solo como objetos de git. Comprueba que el PR está abierto, es de la "
            "App, de este repositorio y contra la rama por defecto, y que su cabeza "
            "sigue siendo --sha; saca su issue de la línea «## Closes #N» y lo "
            "contrasta con la marca de la tarea y su rama (o con la rama de "
            "cierre). No lanza sesión si la cabeza ya tiene el check revision de la "
            "App o si solo trajo main sobre la última revisión, sin cambios propios. "
            "Da en JSON seguir, motivo y lo que necesita la sesión. Sale con 0 "
            "(siga o no), 1 si el PR no es uno que se revise y 2 si no puede "
            "decidirlo."
        ),
    )
    revisar.options.add_argument(
        "--repo", required=True, metavar="DUEÑO/REPO", help="el repositorio del PR"
    )
    revisar.options.add_argument(
        "--pr", required=True, type=int, metavar="N", help="el número del PR"
    )
    revisar.options.add_argument(
        "--sha",
        required=True,
        metavar="SHA",
        help="la cabeza del PR en su evento",
    )
    _root_option(revisar)
    revisar.set_defaults(run=_sesion_revisar)
    cambios: _Parser = sesion_commands.add_parser(
        "cambios",
        help="lo que pidió la revisión de la App para una corrección",
        description=(
            "Para una sesión corregir por cambios pedidos (T-10): da en JSON el "
            "veredicto, el informe y las decisiones marcadas de la revisión que la "
            "App publicó para --cabeza (o para la cabeza de la que conservó el "
            "veredicto), sacados de su comentario con marca en el PR. El informe es "
            "texto de un modelo: la sesión lo lee como datos. Sale con 0, con 1 si "
            "esa cabeza no tiene una revisión de la App que pida cambios y con 2 si "
            "no puede leerla."
        ),
    )
    cambios.options.add_argument(
        "--repo", required=True, metavar="DUEÑO/REPO", help="el repositorio del PR"
    )
    cambios.options.add_argument(
        "--pr", required=True, type=int, metavar="N", help="el número del PR"
    )
    cambios.options.add_argument(
        "--cabeza", metavar="SHA", help="la cabeza que se corrige (sin --revision)"
    )
    cambios.options.add_argument(
        "--revision",
        type=int,
        metavar="ID",
        help=(
            "en el PR de cierre (T-18): el «Request changes» de Pedro con ese id, "
            "en vez de la revisión de la App. Comprueba por la API que es el PR de "
            "cierre de la App, que la revisión es de la cuenta del dueño, que pide "
            "cambios y que es de la cabeza actual; da su cuerpo, la cabeza, el issue "
            "de seguimiento y el hito, o sale con 1 y el motivo"
        ),
    )
    _root_option(cambios)
    cambios.set_defaults(run=_sesion_cambios)
    cerrar: _Parser = sesion_commands.add_parser(
        "cerrar",
        help="si se lanza cerrar y, con --aplicar, su marca de lanzamiento",
        description=(
            "El primer job de preparar-cierre (T-18), en el grupo de concurrencia "
            "del hito: con --issue (el issue que se cerró, su evento) o --hito (lo "
            "relanza el repaso), decide como el repaso si se lanza cerrar y da en "
            "JSON lanzar, hito, seguimiento, intento, modelo, esfuerzo y el motivo. "
            "Un issue que no es una tarea publicada no lanza nada. Con --aplicar y "
            "la decisión escribe la marca de lanzamiento en el seguimiento, con el "
            "token de la App. Sale con 0 y con 2 si no puede decidir o escribir."
        ),
    )
    cerrar.options.add_argument(
        "--repo",
        metavar="DUEÑO/REPO",
        help="el repositorio (por defecto, el de --raiz)",
    )
    cerrar.options.add_argument(
        "--issue", type=int, metavar="N", help="el issue que se cerró (su evento)"
    )
    cerrar.options.add_argument(
        "--hito", type=_milestone, metavar="N", help="el hito (desde el repaso)"
    )
    cerrar.options.add_argument(
        "--aplicar",
        type=Path,
        metavar="FICHERO",
        help="escribe la marca de lanzamiento de la decisión de FICHERO",
    )
    cerrar.options.add_argument(
        "--ejecucion",
        type=int,
        metavar="ID",
        help="con --aplicar: la ejecución que lanza la sesión (GITHUB_RUN_ID)",
    )
    _root_option(cerrar)
    cerrar.set_defaults(run=_sesion_cerrar)
    version: _Parser = sesion_commands.add_parser(
        "version",
        help="comprueba que el workflow es el de la versión de menairos.toml",
        description=(
            "Lo lanzan los workflows reutilizables antes de nada del proyecto: su "
            "job.workflow_sha tiene que ser el commit de la etiqueta v<versión> del "
            "menairos.toml del proyecto, resuelta por la API en el repo del workflow. "
            "Con una versión sin etiqueta (3.1.0-dev) acepta cualquier commit y "
            "avisa. El menairos.toml se lee de --raiz o, con --repo y --commit, por "
            "la API. Da en JSON aceptada, version, etiqueta, sha, sha_etiqueta, aviso "
            "y mensaje. Sale con 0 si lo acepta, 1 si no y 2 si no puede comprobarlo."
        ),
    )
    version.options.add_argument(
        "--sha", required=True, metavar="SHA", help="el job.workflow_sha"
    )
    version.options.add_argument(
        "--menairos",
        required=True,
        metavar="DUEÑO/REPO",
        help="el job.workflow_repository, donde está la etiqueta",
    )
    version.options.add_argument(
        "--raiz",
        type=Path,
        default=None,
        metavar="RUTA",
        help="raíz del proyecto (por defecto, la carpeta actual)",
    )
    version.options.add_argument(
        "--repo",
        metavar="DUEÑO/REPO",
        help="con --commit, el proyecto cuyo menairos.toml se lee por la API",
    )
    version.options.add_argument(
        "--commit", metavar="SHA", help="con --repo, el commit del que se lee"
    )
    version.set_defaults(run=_sesion_version)
    init: _Parser = sesion_commands.add_parser(
        "init",
        help="comprueba con qué arrancó la sesión (su execution_file)",
        description=(
            "Lee el mensaje init del execution_file de claude-code-action y comprueba "
            "que la sesión arrancó con el plugin de Menairos, la skill pedida y el "
            "modo dontAsk o default (la acción informa default): sin el plugin, la "
            "sesión acaba en verde igual. Sale con 0 "
            "si todo está, 1 con los motivos si falta algo y 2 si no se puede leer."
        ),
    )
    init.add_argument_group("argumentos").add_argument(
        "fichero", type=Path, metavar="EXECUTION_FILE", help="el execution_file"
    )
    init.options.add_argument(
        "--skill",
        required=True,
        metavar="SKILL",
        help="la skill del plugin que pidió el workflow (implementar)",
    )
    init.options.add_argument(
        "--terceros",
        action="append",
        default=[],
        metavar="NOMBRE",
        help="un plugin de terceros que la sesión tiene que traer (repetible)",
    )
    init.options.add_argument(
        "--json",
        action="store_true",
        help="salida en JSON: ok, plugins, skills, modo y errores",
    )
    init.set_defaults(run=_sesion_init)
    paquete: _Parser = sesion_commands.add_parser(
        "bundle",
        help="empaqueta la rama de la sesión para el publicador",
        description=(
            "Lo lanza el workflow después de la sesión, fuera del sandbox. Trae la "
            "rama del proyecto a un repositorio vacío, con git aislado (sin "
            "configuración del sistema ni global, sin hooks ni fsmonitor, sin "
            "tokens), y escribe un git bundle con esa sola ref. Rechaza una rama "
            "que no parte de main o cuyos commits traen lo que Claude Code crea en "
            "el proyecto (los ficheros del sandbox, package.json, los .env…), salvo "
            "lo que ya está en main, y los ficheros que la acción copia en "
            ".claude-pr/. Con --cabeza (corregir, o implementar que continúa desde la "
            "rama que guardó un escalado), la rama tiene que avanzar desde esa "
            "cabeza, aunque vaya detrás de main. Sale con 0 si escribe el bundle o no "
            f"hay rama, 1 con los motivos si la rechaza (y deja {REFUSED_FILE} junto "
            "al bundle) y 2 si no puede hacerlo."
        ),
    )
    paquete.options.add_argument(
        "--proyecto", type=Path, required=True, metavar="RUTA", help="el checkout"
    )
    paquete.options.add_argument(
        "--rama", required=True, metavar="RAMA", help="la rama de la tarea"
    )
    paquete.options.add_argument(
        "--main",
        required=True,
        metavar="SHA",
        help="el commit de main del que partió la sesión",
    )
    paquete.options.add_argument(
        "--salida", type=Path, required=True, metavar="FICHERO", help="el bundle"
    )
    paquete.options.add_argument(
        "--cabeza",
        metavar="SHA",
        help=(
            "con corregir, la cabeza del PR de la que partió la sesión; con "
            "implementar, la de la rama guardada de la que continúa"
        ),
    )
    paquete.set_defaults(run=_sesion_bundle)
    copia: _Parser = sesion_commands.add_parser(
        "capturas",
        help="copia las capturas del cierre para el publicador",
        description=(
            "Lo lanza el workflow después de la sesión de cerrar, fuera del sandbox. "
            "Lee docs/specs/hito-N/capturas/ del proyecto sin seguir enlaces y copia "
            "a DESTINO solo las capturas que cumplen las reglas (PNG con IHDR, IDAT e "
            f"IEND, como mucho {captures.MAX_COUNT} de 1 MiB y "
            f"{captures.MAX_WIDTH}×{captures.MAX_HEIGHT} píxeles). No lee "
            "menairos.toml: sin esa carpeta, no copia nada. Sale con 0 aunque no haya "
            "ninguna y 2 si no puede hacerlo."
        ),
    )
    copia.options.add_argument(
        "--proyecto", type=Path, required=True, metavar="RUTA", help="el checkout"
    )
    copia.options.add_argument(
        "--hito", type=_milestone, required=True, metavar="N", help="el hito"
    )
    copia.options.add_argument(
        "--destino",
        type=Path,
        required=True,
        metavar="CARPETA",
        help="la carpeta capturas/ del artefacto",
    )
    copia.set_defaults(run=_sesion_capturas)
    publish_parser: _Parser = commands.add_parser(
        "publicar",
        help="publica en GitHub lo que dejó una sesión (rama y salida.json)",
        description=(
            "Publica el artefacto de una sesión del modelo (hito-1.md 1.5): lo valida "
            "contra las entradas del workflow y, según el papel y el resultado, sube "
            "la rama sin forzar, abre o actualiza el PR y publica los comentarios con "
            "su marca y las etiquetas. Nunca fusiona. Con una salida que falta, no es "
            "válida o no encaja, solo publica un comentario de fallo con texto fijo. "
            "Sale con 0 si ha publicado, 1 si el intento ha fallado o la tarea no se "
            "entregó (la sesión acabó en fallo, o la cortaron antes de dejar el PR) y "
            "2 si no ha podido (entradas, git o GitHub). Lo lanza el workflow, con el "
            "token de la App. Con revisar, comenta la revisión en el PR y crea el "
            "check revision en la cabeza revisada, si sigue siendo la del PR. Con "
            "--tarea cierre, el issue es el de seguimiento y la rama, la de cierre del "
            "hito."
        ),
    )
    inputs_group = publish_parser.add_argument_group("entradas del workflow")
    inputs_group.add_argument("--repo", required=True, metavar="DUEÑO/REPO")
    inputs_group.add_argument(
        "--issue", required=True, type=_issue_number, metavar="N", help="el issue"
    )
    inputs_group.add_argument(
        "--tarea",
        required=True,
        type=_task_or_closing,
        metavar="T-xx",
        help="la tarea, o «cierre» con el issue de seguimiento del hito",
    )
    inputs_group.add_argument(
        "--papel",
        required=True,
        choices=("implementar", "corregir", "revisar", "cerrar"),
        metavar="PAPEL",
    )
    inputs_group.add_argument(
        "--intento",
        required=True,
        type=lambda text: _positive_number(text, "un intento"),
        metavar="N",
    )
    inputs_group.add_argument("--hito", required=True, type=_milestone, metavar="N")
    inputs_group.add_argument(
        "--main", required=True, metavar="SHA", help="el commit de main esperado"
    )
    inputs_group.add_argument(
        "--cabeza",
        metavar="SHA",
        help="con corregir, la cabeza del PR de la que partió la sesión",
    )
    inputs_group.add_argument(
        "--revisada",
        metavar="SHA",
        help=(
            "con revisar, la cabeza que el workflow sacó para la sesión; "
            "revision.sha tiene que ser esa"
        ),
    )
    inputs_group.add_argument(
        "--ejecucion",
        required=True,
        type=_run_id,
        metavar="ID",
        help="el run_id de la ejecución",
    )
    inputs_group.add_argument(
        "--artefacto",
        required=True,
        type=Path,
        metavar="CARPETA",
        help="la carpeta del artefacto de la sesión, con salida.json y rama.bundle",
    )
    publish_parser.options.add_argument(
        "--json",
        action="store_true",
        help="salida en JSON: ok, codigo, motivo, rama y pasos",
    )
    publish_parser.set_defaults(run=_publish)
    policy: _Parser = commands.add_parser(
        "politica",
        help="el check politica de un PR de la App: lo calcula o lo escribe",
        description=(
            "El check politica (hito-1.md 2.2), en tres formas. Sin opciones, decide "
            "con un token de lectura: se lanza en la rama por defecto del proyecto, "
            "con los commits del PR solo como objetos de git, y da en JSON si lo "
            "retiene (tarea crítica, rutas protegidas, dependencia nueva, PR de "
            "cierre o tarea sin reconocer) o lo deja pasar (no necesita a Pedro, o "
            "tiene su aprobado-pedro vigente para la cabeza, según los eventos). "
            "Sale con 0, con 1 si el PR no es de la App, de este repositorio y "
            "contra la rama por defecto, y con 2 si no puede decidirlo. Con "
            "--aplicar, escribe con el token de la App lo que dice esa decisión: el "
            "check politica en su cabeza y, si lo retiene, la asignación del PR al "
            "dueño, que lee después. Con --fallo, deja politica en failure en --sha "
            "porque no se pudo decidir."
        ),
    )
    policy.add_argument_group("argumentos").add_argument(
        "pr", type=int, metavar="PR", help="el número del PR"
    )
    policy.options.add_argument(
        "--repo", required=True, metavar="DUEÑO/REPO", help="el repositorio del PR"
    )
    policy_how = policy.options.add_mutually_exclusive_group()
    policy_how.add_argument(
        "--aplicar",
        type=Path,
        metavar="FICHERO",
        help="la decisión (el JSON de la forma sin opciones) que se escribe",
    )
    policy_how.add_argument(
        "--fallo",
        action="store_true",
        help="no se pudo decidir: politica en failure en --sha",
    )
    policy.options.add_argument(
        "--sha", metavar="SHA", help="con --fallo, la cabeza del PR en su evento"
    )
    _root_option(policy)
    policy.set_defaults(run=_policy)
    merge: _Parser = commands.add_parser(
        "fusion",
        help="el job de fusión de un PR de la App: decide o escribe",
        description=(
            "El job de fusión (hito-1.md 2.3), en dos formas. Sin opciones, decide "
            "con un token de lectura: se lanza en la rama por defecto del proyecto, "
            "con los commits del PR solo como objetos de git, y da en JSON qué hacer "
            "con la cabeza del PR: fusionar (los cuatro checks obligatorios en verde,"
            " con su origen, y la rama al día), actualizar la rama (desfasada con "
            "main) o nada (con el motivo: esperando checks, PR de cierre, PR ajeno…),"
            " y si hay que volver a crear revision con el veredicto conservado. Con "
            "cambios pedidos, lanza una corrección (como mucho dos rondas, cada una "
            "reservada con la cabeza, la ronda y el escalado respondido) o, a la "
            "tercera, escala. Con --aplicar, hace con el token de la App lo que dice "
            "esa decisión, tras comprobar que la cabeza sigue siendo esa: justo antes"
            " de fusionar recalcula politica con los eventos del PR. Un 405 o un 409 "
            "al fusionar no son error. Sale con 0 o, si no puede decidir o escribir, "
            "con 2."
        ),
    )
    merge.add_argument_group("argumentos").add_argument(
        "pr", type=int, metavar="PR", help="el número del PR"
    )
    merge.options.add_argument(
        "--repo", required=True, metavar="DUEÑO/REPO", help="el repositorio del PR"
    )
    merge.options.add_argument(
        "--aplicar",
        type=Path,
        metavar="FICHERO",
        help="la decisión (el JSON de la forma sin opciones) que se hace",
    )
    merge.options.add_argument(
        "--ejecucion",
        type=int,
        metavar="N",
        help="con --aplicar, el run_id del job, que va en lo que escribe",
    )
    merge.options.add_argument(
        "--evento",
        metavar="EVENTO",
        help=(
            "el evento del workflow (github.event_name): solo workflow_run, "
            "workflow_dispatch, schedule o issues lanzan una corrección"
        ),
    )
    merge.options.add_argument(
        "--relanzar",
        action="store_true",
        help=(
            "una corrección reservada que murió sin publicar tiene otro intento de "
            "la misma ronda (el repaso)"
        ),
    )
    _root_option(merge)
    merge.set_defaults(run=_merge)
    wake: _Parser = commands.add_parser(
        "despertar",
        help="tras una fusión en main, los PR de la App cuyo job de fusión se lanza",
        description=(
            "Tras una fusión en main (#193), con un token de lectura: recorre los PR "
            "abiertos de la App, espera mientras GitHub no sabe si se pueden fusionar"
            " (como mucho 65 s por PR) y decide cada uno como menairos fusion con el "
            "evento workflow_run. Da en JSON los que tienen algo que hacer: en "
            "«fusiones», los de los jobs de fusión sin sesión; en «correccion», el "
            "primero que corrige, el único con sesión; los demás, en «espera». Sale "
            "con 0 o, si no puede leer los PR, con 2."
        ),
    )
    wake.options.add_argument(
        "--repo", required=True, metavar="DUEÑO/REPO", help="el repositorio"
    )
    _root_option(wake)
    wake.set_defaults(run=_wake)
    informe: _Parser = commands.add_parser(
        "informe",
        help="genera el informe del hito, que Pedro revisa y marca para cerrarlo",
        description=(
            "Genera docs/specs/hito-N/informe.md con una línea «Versión: pendiente» y "
            "seis secciones: las decisiones marcadas (cada una con su «Veredicto: "
            "pendiente»), la validación funcional (ejecuta la orden de cada ✅ y deja "
            "marcadas las que pasan), las métricas (por GET a GitHub: PR, tiempos, "
            "plan aprobado, N3 y rondas), las desviaciones y pendientes del anexo, "
            "los disparadores de los módulos y las lecciones del método, que escribe "
            "Pedro. No sobrescribe un informe con marcas de Pedro que se perderían. "
            "Sale con 0 si el informe se escribió y todas las ✅ pasan, 1 si no se "
            "pudo escribir o alguna ✅ falla (el informe se escribe igual) "
            "y 2 si no se puede ejecutar."
        ),
    )
    informe.add_argument_group("argumentos").add_argument(
        "numero", type=_milestone, metavar="N", help="número del hito (0, 1, 2…)"
    )
    informe.options.add_argument(
        "--json",
        action="store_true",
        help="salida en JSON: decisiones, comprobaciones, métricas y errores",
    )
    informe.options.add_argument(
        "--raiz",
        type=Path,
        default=Path("."),
        metavar="RUTA",
        help="raíz del proyecto (por defecto, la carpeta actual)",
    )
    informe.options.add_argument(
        "--comprobacion",
        type=_check_id,
        metavar="ID",
        help=(
            "solo ejecuta la ✅ con ese id (V1, V2…) y guarda su resultado en "
            f"{closing_checks.RESULTS_DIR}/, sin escribir el informe: sale con 0 si "
            "pasa, 1 si falla o no se pudo ejecutar y 2 si no existe"
        ),
    )
    informe.options.add_argument(
        "--recoger",
        type=Path,
        metavar="FICHERO",
        help=(
            "solo lee de GitHub lo que el informe necesita (métricas de los PR, "
            "decisiones marcadas por el revisor, métricas de las sesiones y avisos "
            "de presupuesto) y lo guarda en FICHERO, sin escribir el informe: es el "
            "paso del workflow antes de la sesión de cerrar"
        ),
    )
    informe.options.add_argument(
        "--datos",
        type=Path,
        metavar="FICHERO",
        help=(
            "escribe el informe con lo que guardó --recoger, sin red, y con el "
            "resultado que guardó --comprobacion para cada ✅ (sin él, no-ejecutada)"
        ),
    )
    informe.options.add_argument(
        "--aplicar-marcas",
        type=Path,
        metavar="FICHERO",
        help=(
            "aplica al informe, al YAML del N.1 y a menairos.toml las marcas del "
            "«Request changes» de Pedro (el JSON de «sesion cambios --revision»), "
            "sin red: todas o ninguna; sale con 0, 1 con los motivos si no se puede "
            "aplicar ninguna, o 2"
        ),
    )
    informe.options.add_argument(
        "--capturas",
        action="store_true",
        help=(
            "solo hace las capturas de un proyecto web: lanza sus tests de navegador "
            f"con {captures.VARIABLE}, deja las válidas en docs/specs/hito-N/capturas/ "
            f"y guarda el resultado en {closing_captures.RESULT_FILE}, sin escribir el "
            "informe; sale con 0 aunque no haya ninguna, y en un proyecto sin web no "
            "hace nada"
        ),
    )
    informe.set_defaults(run=_informe)
    cierre: _Parser = commands.add_parser(
        "cierre",
        help="cierra el hito con el informe que marcó Pedro: fusiona y publica",
        description=(
            "Lee el informe del hito que Pedro marcó en el PR de cierre (la rama "
            "chore/hN-cierre) y, si está completo, cierra el hito. Si el ruleset "
            "exige «politica» (camino automático, PR de la App), exige que el "
            "cambio de menairos.toml sea el de los ajustes que Pedro aceptó en sus "
            "revisiones y que el YAML del N.1 sea el de los registros del informe. "
            "Vuelca los veredictos y los ADR y los sube al PR; justo antes de "
            "fusionar comprueba otra vez los checks obligatorios y, en automático, "
            "la aprobación vigente de Pedro para la cabeza; fusiona por squash con "
            "ese sha; crea los issues de las correcciones y del mini-hito N.1 (en "
            "automático, publica sus tareas y pone al final la marca de publicación "
            "completa en su milestone), la etiqueta vX.Y.Z, la Release y los issues "
            "de las lecciones, y en automático lanza el orquestador. Nada se "
            "escribe en GitHub antes de la fusión, y repetirla completa lo que falte "
            "sin duplicar nada. Sale con 0 si el hito queda cerrado (o, con --seco, "
            "si nada lo impide), 1 si hay que parar o queda algo por hacer a mano y "
            "2 si no se puede ejecutar."
        ),
    )
    cierre.add_argument_group("argumentos").add_argument(
        "numero", type=_milestone, metavar="N", help="número del hito (0, 1, 2…)"
    )
    cierre.options.add_argument(
        "--aprobar",
        action="store_true",
        help="cierra el hito: fusiona el PR de cierre y publica la versión",
    )
    cierre.options.add_argument(
        "--seco",
        action="store_true",
        help=(
            "muestra lo que haría, con el cuerpo de cada escritura, sin escribir nada "
            "(gana a --aprobar)"
        ),
    )
    cierre.options.add_argument(
        "--json",
        action="store_true",
        help="salida en JSON: los pasos, las escrituras, los ficheros y los errores",
    )
    cierre.options.add_argument(
        "--raiz",
        type=Path,
        default=Path("."),
        metavar="RUTA",
        help="raíz del proyecto (por defecto, la carpeta actual)",
    )
    cierre.set_defaults(run=_cierre)
    entorno: _Parser = commands.add_parser(
        "entorno",
        help=(
            "prepara el entorno del proyecto: herramientas, repo, GitHub, nube y "
            "Actions"
        ),
        description=(
            "Comprueba la máquina (capa local), prepara el repo sin sobrescribir nunca "
            "un fichero (capa repo: plantillas, uv sync o, en web, npm ci sin los "
            "scripts de los paquetes y los navegadores, pre-commit y el primer commit "
            "si es nuevo; lo que pide sudo lo da como orden y no lo ejecuta), aplica "
            "los ajustes del repo de GitHub (capa github) y "
            "escribe el script de la nube (capa nube) y los workflows finos de "
            "Actions, "
            "fijados al commit de la etiqueta v<versión> de menairos.toml (capa "
            "actions; con una versión -dev, al de --ref o, sin ella, a la cabeza de "
            "main de Menairos, con un aviso). Sin capa, ejecuta las cinco, "
            "pero crear el repo de GitHub y subir main por primera vez solo lo hace "
            "«menairos entorno github». Cada paso acaba en ok, hecho, manual o error, "
            "y repetirla no cambia nada. Sale con 0 si todo queda en ok o hecho, 1 si "
            "hay algún manual o error, y 2 si no se puede ejecutar; lo que solo puedes "
            "comprobar tú sale como manual y no cuenta. «menairos entorno "
            "comprobaciones» no es una capa y las cinco no la ejecutan: provoca a "
            "propósito, en una copia temporal de HEAD, cada fallo que los manifiestos "
            "dicen que algo atrapa (formato, tipos, clave falsa, test que falla) y "
            "exige que salte con su mensaje; lo que atrapa GitHub lo lee por la API. "
            "Nunca escribe en el proyecto ni en GitHub."
        ),
    )
    entorno.add_argument_group("argumentos").add_argument(
        "capa",
        nargs="?",
        choices=(*environment.LAYERS, environment.CHECKS),
        metavar="CAPA",
        help=(
            f"la capa: {', '.join(environment.LAYERS)} (por defecto, las cinco), o "
            f"{environment.CHECKS} (las comprobaciones deliberadas, aparte)"
        ),
    )
    entorno.options.add_argument(
        "--comprobar",
        action="store_true",
        help=(
            "solo comprueba, sin escribir nada; lo que haría sale como manual "
            "(con «comprobaciones» no cambia nada: nunca escribe)"
        ),
    )
    entorno.options.add_argument(
        "--json", action="store_true", help="salida en JSON: las capas y sus pasos"
    )
    entorno.options.add_argument(
        "--ref",
        metavar="REF",
        help=(
            "con una versión -dev, la rama, etiqueta o SHA de Menairos al que se "
            "fijan los workflows finos (capa actions; sin ella, la cabeza de main)"
        ),
    )
    entorno.options.add_argument(
        "--raiz",
        type=Path,
        default=Path("."),
        metavar="RUTA",
        help="raíz del proyecto (por defecto, la carpeta actual)",
    )
    entorno.set_defaults(run=_entorno)
    contexto: _Parser = commands.add_parser(
        "contexto",
        help="reúne lo que necesita la sesión para hacer la tarea de un issue",
        description=(
            "Reúne el issue, su tarea del YAML, las dependencias, los comentarios "
            "(solo los del dueño del repo y los de la App con su marca; el resto se "
            "cuenta), la especificación enlazada, el modo, el modelo y el esfuerzo "
            "recomendados (con la orden para lanzar la sesión), el entorno y el "
            "desfase con el YAML. "
            "Solo lee de GitHub. Sale con 0 si la tarea se puede hacer (aunque haya "
            "avisos), 1 si hay que parar (el issue está cerrado, es un PR o de otra "
            "persona, tiene dependencias abiertas, es «donde: local» en la nube…) y 2 "
            "si no se puede ejecutar. Sin --json, da un resumen sin los textos."
        ),
    )
    contexto.add_argument_group("argumentos").add_argument(
        "numero", type=_issue_number, metavar="N", help="número del issue"
    )
    contexto.options.add_argument(
        "--json", action="store_true", help="salida en JSON, con todos los textos"
    )
    contexto.options.add_argument(
        "--modo",
        type=_command_mode,
        metavar="MODO",
        help=(
            "manual o didactico: gana a la etiqueta del issue, a la tarea y a "
            "menairos.toml"
        ),
    )
    contexto.options.add_argument(
        "--raiz",
        type=Path,
        default=Path("."),
        metavar="RUTA",
        help="raíz del proyecto (por defecto, la carpeta actual)",
    )
    contexto.set_defaults(run=_contexto)
    estado_hito: _Parser = commands.add_parser(
        "estado",
        help="la tabla de estado del hito, la misma del issue de seguimiento",
        description=(
            "La tabla de estado (hito-1.md 3.2), solo con lecturas: por cada tarea, "
            "su estado (pendiente, en curso, en revisión, esperando a Pedro, local "
            "pendiente o hecha), el paso, las sesiones y su tiempo, y debajo los "
            "avisos. Es el mismo texto que lleva el issue de seguimiento. Sin "
            "--hito, los hitos con alguna tarea publicada abierta o con su "
            "seguimiento abierto; con ninguno, el último. Lee las tareas de --raiz "
            "y lo demás de GitHub. Sale con 0 o, si no puede leerlo, con 2."
        ),
    )
    estado_hito.options.add_argument(
        "--hito",
        type=_milestone,
        metavar="N",
        help="número del hito (por defecto, los que están en curso)",
    )
    _root_option(estado_hito)
    estado_hito.set_defaults(run=_estado)
    tracking_parser: _Parser = commands.add_parser(
        "seguimiento",
        help="el issue de seguimiento de cada hito: decide o escribe",
        description=(
            "El issue de seguimiento (hito-1.md 3.2), en dos formas. Sin --aplicar, "
            "decide con un token de lectura qué necesita cada hito (el de --hito, o "
            "los que están en curso): crear, actualizar o nada, y lo da en JSON con "
            "su tabla, el número del issue y los repetidos. Con --aplicar, escribe "
            "con el token de la App lo que dice esa decisión: crea el issue (con su "
            "marca, asignado al dueño) o reescribe su cuerpo. El issue se reconoce "
            "por la marca, nunca por el título; antes de crearlo vuelve a listar, y "
            "no cierra ni borra nada. Sale con 0 o, si no puede, con 2."
        ),
    )
    tracking_parser.options.add_argument(
        "--repo", required=True, metavar="DUEÑO/REPO", help="el repositorio"
    )
    tracking_parser.options.add_argument(
        "--hito",
        type=_milestone,
        metavar="N",
        help="número del hito (por defecto, los que están en curso)",
    )
    tracking_parser.options.add_argument(
        "--avisos",
        type=Path,
        metavar="FICHERO",
        help=(
            "al decidir, un JSON con «avisos» del orquestador (la decisión de "
            "menairos siguiente): la decisión dice los que le faltan al issue"
        ),
    )
    tracking_parser.options.add_argument(
        "--aplicar",
        type=Path,
        metavar="FICHERO",
        help="la decisión (el JSON de la forma sin opciones) que se escribe",
    )
    tracking_parser.options.add_argument(
        "--ejecucion",
        type=int,
        metavar="N",
        help="con --aplicar, el run_id del job, que va en la marca del issue",
    )
    _root_option(tracking_parser)
    tracking_parser.set_defaults(run=_tracking)
    next_parser: _Parser = commands.add_parser(
        "siguiente",
        help="qué lanza el orquestador: decide o escribe",
        description=(
            "El orquestador (hito-1.md 3.1), sin modelo, en dos formas. Sin "
            "--aplicar, decide con un token de lectura qué lanzar ahora y lo da en "
            "JSON: corregir, si Pedro quitó necesita-pedro de una tarea con su PR "
            "abierto (--evento issues --accion unlabeled); si no, el implementar de "
            "la primera tarea lista (dependencias cerradas, sin en-curso, sin "
            "necesita-pedro, sin PR abierto, no local, no codex y en modo "
            "automático) del hito activo menor, en el orden de su YAML, si hay "
            "plaza de autonomia.paralelismo y no se llegó a "
            "guardarrailes.sesiones_dia; o nada, con su motivo y sus avisos para "
            "el issue de seguimiento. Falla cerrado: lo que no puede leer no lanza "
            "nada. Con --aplicar, escribe con el token de la App: asigna a Pedro "
            "las tareas locales y, tras releer que nada cambió, pone en-curso. "
            "Sale con 0 o, si no puede, con 2."
        ),
    )
    next_parser.options.add_argument(
        "--repo",
        metavar="DUEÑO/REPO",
        help="el repositorio (por defecto, proyecto.repo de menairos.toml)",
    )
    next_parser.options.add_argument(
        "--evento",
        choices=(orchestrator.DISPATCH, orchestrator.ISSUES),
        default=orchestrator.DISPATCH,
        help="el evento que lo despierta (por defecto, workflow_dispatch)",
    )
    next_parser.options.add_argument(
        "--accion",
        choices=(orchestrator.CLOSED, orchestrator.UNLABELED),
        help="con --evento issues, closed o unlabeled",
    )
    next_parser.options.add_argument(
        "--issue", type=_issue_number, metavar="N", help="con --evento issues"
    )
    next_parser.options.add_argument(
        "--etiqueta", metavar="NOMBRE", help="con --accion unlabeled, la que se quitó"
    )
    next_parser.options.add_argument(
        "--dia",
        type=_utc_date,
        metavar="AAAA-MM-DD",
        help="el día UTC de las sesiones (por defecto, hoy)",
    )
    next_parser.options.add_argument(
        "--aplicar",
        type=Path,
        metavar="FICHERO",
        help="la decisión (el JSON de la forma sin --aplicar) que se escribe",
    )
    next_parser.options.add_argument(
        "--ejecucion",
        type=_run_id,
        metavar="N",
        help="con --aplicar, el run_id del job",
    )
    _root_option(next_parser)
    next_parser.set_defaults(run=_siguiente)
    sweep_parser: _Parser = commands.add_parser(
        "repaso",
        help="lo que termina el repaso programado: decide o escribe",
        description=(
            "El repaso (hito-1.md 3.3), sin modelo, en dos formas. Sin --aplicar, "
            "decide con un token de lectura y lo da en JSON: los recordatorios de "
            "necesita-pedro sin respuesta (también con la pausa); los escalados "
            "que hay que escribir o completar; la sesión que relanza (revisar de "
            "un PR sin su revisión, o el implementar de un en-curso sin ejecución "
            "viva, con la política de intentos y su escalón de modelo) o la "
            "siguiente tarea, como el orquestador; el PR cuyo job de fusión lanza "
            "(la red de seguridad: el repaso no fusiona); y el cierre de cada hito. "
            "Como mucho una sesión y una fusión por repaso. Con --aplicar, escribe "
            "con el token de la App, en el --ambito tareas (issues de tarea) o "
            "seguimiento (issues de seguimiento), tras releer que nada cambió. Con "
            "--evento workflow_run y --terminada N (la ejecución que acabó en "
            "failure), solo relanza o escala la tarea que lanzó esa ejecución. Sale "
            "con 0 o, si no puede, con 2."
        ),
    )
    sweep_parser.options.add_argument(
        "--repo",
        metavar="DUEÑO/REPO",
        help="el repositorio (por defecto, proyecto.repo de menairos.toml)",
    )
    sweep_parser.options.add_argument(
        "--pausa",
        metavar="VALOR",
        help=(
            "obligatoria al decidir: MENAIROS_PAUSA tal cual (vacía, todo; 1, solo "
            "recordatorios; otra cosa, solo recordatorios y el aviso pausa-ilegible)"
        ),
    )
    sweep_parser.options.add_argument(
        "--evento",
        choices=sweep.EVENTS,
        default=sweep.SCHEDULE,
        help="el evento del repaso (por defecto, schedule)",
    )
    sweep_parser.options.add_argument(
        "--terminada",
        type=_run_id,
        metavar="N",
        help="con --evento workflow_run: el run_id de la ejecución que falló",
    )
    sweep_parser.options.add_argument(
        "--aplicar",
        type=Path,
        metavar="FICHERO",
        help="la decisión (el JSON de la forma sin --aplicar) que se escribe",
    )
    sweep_parser.options.add_argument(
        "--ambito",
        choices=sweep.SCOPES,
        default=sweep.TASKS,
        help="con --aplicar: tareas (por defecto) o seguimiento",
    )
    sweep_parser.options.add_argument(
        "--ejecucion",
        type=_run_id,
        metavar="N",
        help="obligatoria: el run_id del job (al decidir no cuenta como otra "
        "ejecución viva; al aplicar, va en las marcas)",
    )
    _root_option(sweep_parser)
    sweep_parser.set_defaults(run=_repaso)
    consumption_parser = commands.add_parser(
        "consumo",
        help="el consumo del modo automático: las sesiones del día",
        description="El consumo del modo automático (hito-1.md 3.1).",
    )
    consumption_commands = consumption_parser.add_subparsers(
        title="órdenes", dest="suborden", metavar="ORDEN", required=True
    )
    day_parser: _Parser = consumption_commands.add_parser(
        "dia",
        help="las sesiones del día UTC y si cabe otro implementar",
        description=(
            "Cuenta, con un token de lectura (actions: read), las sesiones del modelo "
            "que arrancaron un día UTC: los jobs «… / sesion» de los workflows finos "
            "que llaman a sesion.yml, con o sin result, una vez cada uno aunque se "
            "reejecute el publicador. Las compara con guardarrailes.sesiones_dia y da "
            "en JSON dia, sesiones, tope y lanzar (si cabe otro implementar). Solo "
            "cuentan las sesiones de Actions, no las locales. Sale con 0 o, si no "
            "puede contarlas (falla cerrado), con 2."
        ),
    )
    day_parser.options.add_argument(
        "--repo",
        metavar="DUEÑO/REPO",
        help="el repositorio (por defecto, proyecto.repo de menairos.toml)",
    )
    day_parser.options.add_argument(
        "--dia",
        type=_utc_date,
        metavar="AAAA-MM-DD",
        help="el día UTC (por defecto, hoy)",
    )
    _root_option(day_parser)
    day_parser.set_defaults(run=_consumo_dia)
    sincronizar: _Parser = commands.add_parser(
        "sincronizar",
        help="tras la fusión de un PR: main, rama local, «en-curso» y lo que sigue",
        description=(
            "Comprueba por REST que el PR está fusionado (GET pulls/N y merged es "
            "true; nunca lo da por fusionado sin eso) y solo entonces actualiza "
            "main con git pull --ff-only, borra la rama local si su último commit "
            "está en el PR (la fusión es un squash), ejecuta uv sync si cambiaron "
            "las dependencias, quita la etiqueta «en-curso» del issue que cierra el "
            "PR (Closes #N) y enseña las tareas que quedan desbloqueadas. Sin PR, "
            "usa el de la rama actual. Nunca hace push, merge, rebase ni reset. Si "
            "un paso falla, no hace los siguientes; repetirla es seguro. Sale con 0 "
            "si no falló ningún paso (una rama que se queda es un aviso), 1 si hay "
            "que parar (el PR no está fusionado, el árbol está sucio, main no "
            "avanza…) y 2 si no se puede ejecutar."
        ),
    )
    sincronizar.add_argument_group("argumentos").add_argument(
        "pr",
        nargs="?",
        type=_pull_number,
        metavar="PR",
        help="número del PR (por defecto, el de la rama actual)",
    )
    sincronizar.options.add_argument(
        "--seco",
        action="store_true",
        help="muestra lo que haría sin escribir nada en git ni en GitHub",
    )
    sincronizar.options.add_argument(
        "--json", action="store_true", help="salida en JSON: los pasos y lo que sigue"
    )
    sincronizar.options.add_argument(
        "--raiz",
        type=Path,
        default=Path("."),
        metavar="RUTA",
        help="raíz del proyecto (por defecto, la carpeta actual)",
    )
    sincronizar.set_defaults(run=_sincronizar)
    hook: _Parser = commands.add_parser(
        "hook",
        help="un hook de Claude Code (lo llama el plugin, no se usa a mano)",
        description=(
            "Ejecuta un hook de Claude Code: lee el evento en JSON por la entrada "
            "estándar y contesta con un código de salida y, si hace falta, un JSON. "
            "No hace nada fuera de un proyecto con menairos.toml, y un error interno "
            "sale con 1, que no bloquea nada."
        ),
    )
    hook.add_argument_group("argumentos").add_argument(
        "nombre",
        choices=hooks.NAMES,
        metavar="NOMBRE",
        help=f"el hook: {', '.join(hooks.NAMES)}",
    )
    hook.set_defaults(run=_hook)
    return parser


def _time_parsers(spec_commands: argparse._SubParsersAction[_Parser]) -> None:
    """``spec tiempo``: the marks of Pedro's time in ``/crear-spec`` (H2, T-11)."""
    tiempo: _Parser = spec_commands.add_parser(
        "tiempo",
        help="anota cuándo se presenta un bloque a Pedro y cuándo responde",
        description=(
            "Escribe .menairos/metricas-hito-N.json, de donde sale el tiempo de Pedro "
            "del informe (cota superior: cuenta sus pausas). /validar-spec lo anota "
            "sola; esto es para los bloques de /crear-spec. No hace commits: el de la "
            "fase lo recoge."
        ),
    )
    actions = tiempo.add_subparsers(
        title="órdenes", dest="accion", metavar="ORDEN", required=True
    )
    fields = "ok, hito, bloque, nuevo, minutos, motivo y errores"
    for name, run, text in (
        (
            "presentar",
            _tiempo_presentar,
            "Anota que el bloque se presenta a Pedro ahora. Si ya estaba presentado "
            "y sin respuesta, no abre otro tramo.",
        ),
        (
            "responder",
            _tiempo_responder,
            "Anota que Pedro responde al bloque ahora y cierra su tramo. Un bloque "
            "sin respuesta no suma. Sale con 1 si el bloque no estaba presentado.",
        ),
    ):
        action: _Parser = actions.add_parser(
            name,
            help=f"{name} un bloque de /crear-spec",
            description=(
                f"{text} Sale con 0, 1 si no se anota y 2 si no se puede ejecutar."
            ),
        )
        action.add_argument_group("argumentos").add_argument(
            "bloque",
            choices=spec_metrics.BLOCKS,
            metavar="BLOQUE",
            help="el bloque: " + ", ".join(spec_metrics.BLOCKS),
        )
        _spec_options(
            action,
            f"salida en JSON: {fields}",
            "número del hito (por defecto, el que se especifica)",
        )
        action.set_defaults(run=run)


def _revision_parsers(spec_commands: argparse._SubParsersAction[_Parser]) -> None:
    """``spec revision``: the layer 2 review of ``/validar-spec``."""
    revision: _Parser = spec_commands.add_parser(
        "revision",
        help="la revisión de la especificación (capa 2 de /validar-spec)",
        description=(
            "El revisor devuelve el informe y estas órdenes lo comprueban y lo "
            "guardan en docs/specs/revision-hito-N.md, en dos rondas como mucho."
        ),
    )
    actions = revision.add_subparsers(
        title="órdenes", dest="accion", metavar="ORDEN", required=True
    )
    preparar: _Parser = actions.add_parser(
        "preparar",
        help="comprueba que se puede revisar y escribe el encargo del revisor",
        description=(
            "Pasa la capa 1 (spec validar, sin contar E15), mira qué ronda toca y "
            "escribe el encargo, que es lo único que recibe el revisor además de sus "
            "instrucciones. No escribe nada. Sale con 0, con 1 si ahora no se puede "
            "revisar y 2 si no se puede ejecutar."
        ),
    )
    _spec_options(
        preparar, "salida en JSON: ok, ronda, revisor, encargo, motivo y errores"
    )
    preparar.set_defaults(run=_revision_preparar)
    guardar: _Parser = actions.add_parser(
        "guardar",
        help="comprueba lo que devolvió el revisor y lo guarda en el informe",
        description=(
            "Comprueba el formato de lo que devolvió el revisor y escribe "
            "docs/specs/revision-hito-N.md; en la segunda ronda añade los hallazgos "
            "sin tocar los anteriores. No hace commits. Sale con 0 si lo guardó, 1 "
            "si no cumple el formato o no toca otra ronda (no escribe nada) y 2 si "
            "no se puede ejecutar."
        ),
    )
    guardar.options.add_argument(
        "--de",
        type=Path,
        required=True,
        metavar="FICHERO",
        help="el fichero con lo que devolvió el revisor",
    )
    _spec_options(guardar, "salida en JSON: ok, ronda, informe, motivo y errores")
    guardar.set_defaults(run=_revision_guardar)
    codex: _Parser = actions.add_parser(
        "codex",
        help="hace la ronda que toca con Codex (codex exec, de solo lectura)",
        description=(
            "Prepara el encargo, lanza codex exec en solo lectura con el prompt del "
            "revisor y guarda lo que devuelve; si no cumple el formato, se lo pide "
            "una vez más. Envía los documentos a OpenAI. Sale con 0 si guardó el "
            "informe, 1 si ahora no se puede revisar o el informe sigue mal y 2 si "
            "Codex no está disponible (usa entonces el revisor de Claude) o no se "
            "puede ejecutar."
        ),
    )
    _spec_options(codex, "salida en JSON: ok, ronda, informe, motivo y errores")
    codex.set_defaults(run=_revision_codex)
    _solver_parsers(actions)


def _solver_parsers(actions: argparse._SubParsersAction[_Parser]) -> None:
    """``spec revision solucionador``, ``respuesta`` and ``cambios`` (H2, T-06)."""
    findings_help = 'el JSON de los hallazgos: {"hallazgos": [...]}'
    solver: _Parser = actions.add_parser(
        "solucionador",
        help="escribe el encargo del subagente solucionador-spec",
        description=(
            "Pasa la capa 1 (spec validar, sin contar E15) y escribe el encargo del "
            "solucionador: los hallazgos, los documentos de la especificación, las "
            "decisiones anteriores de Pedro y la preparación del hito, si la hay; y "
            "el modelo con el que se lanza (modelos.solucionador_spec). No escribe "
            "nada. Sale con 0, con 1 si la capa 1 tiene errores y 2 si no se puede "
            "ejecutar o los hallazgos no valen."
        ),
    )
    solver.options.add_argument(
        "--hallazgos", type=Path, required=True, metavar="FICHERO", help=findings_help
    )
    _spec_options(
        solver, "salida en JSON: ok, hito, modelo, avisos, encargo, motivo y errores"
    )
    solver.set_defaults(run=_revision_solucionador)
    answer: _Parser = actions.add_parser(
        "respuesta",
        help="comprueba lo que devolvió el solucionador",
        description=(
            "Comprueba la respuesta de solucionador-spec a sus hallazgos: un bloque "
            "por hallazgo, con su clase, su estado y en qué se apoya. La rechaza si "
            "decide un hallazgo de Pedro (por su clase, por la simplificación de un "
            "no-converge o porque está sin-resolver), si no dice en qué se apoya o si "
            "acepta más de cinco mejoras. No escribe nada. Sale con 0 si vale, 1 si "
            "no y 2 si no se puede ejecutar o los hallazgos no valen."
        ),
    )
    answer.options.add_argument(
        "--de",
        type=Path,
        required=True,
        metavar="FICHERO",
        help="el fichero con lo que devolvió el solucionador",
    )
    answer.options.add_argument(
        "--hallazgos", type=Path, required=True, metavar="FICHERO", help=findings_help
    )
    answer.options.add_argument(
        "--json",
        action="store_true",
        help="salida en JSON: ok, decididos, de_pedro, mejoras_aceptadas, motivo y "
        "errores",
    )
    answer.set_defaults(run=_revision_respuesta)
    changed: _Parser = actions.add_parser(
        "cambios",
        help="comprueba con git que solo cambiaron documentos de la especificación",
        description=(
            "Lista lo que cambió desde un commit (en commits, en el índice, en el "
            "árbol y los ficheros sin seguimiento que no se ignoran; un renombrado "
            "cuenta con sus dos nombres) y dice cuáles no son documentos de la "
            "especificación del hito, son uno que se ha borrado o creado, o cambian "
            "su sección «Decisiones de Pedro». No "
            "escribe nada. Sale con 0 si no hay ninguno, 1 si los hay y 2 si git "
            "falla o el commit no existe."
        ),
    )
    changed.options.add_argument(
        "--desde",
        required=True,
        metavar="COMMIT",
        help=(
            "el commit de antes del solucionador, con todo en commits entonces: lo "
            "que ya estaba cambiado contaría como suyo"
        ),
    )
    _spec_options(
        changed, "salida en JSON: ok, hito, desde, cambiados, fuera, motivo y errores"
    )
    changed.set_defaults(run=_revision_cambios)


def _loop_parsers(spec_commands: argparse._SubParsersAction[_Parser]) -> None:
    """``spec bucle``: the loop of ``/validar-spec`` (H2, T-07)."""
    loop: _Parser = spec_commands.add_parser(
        "bucle",
        help="el bucle de /validar-spec: revisor, solucionador e informe",
        description=(
            "Lleva el bucle de /validar-spec (hito-2.md, «El bucle»): dice qué toca, "
            "guarda la revisión y la respuesta del solucionador, decide la vuelta "
            "siguiente y hace un commit tras cada paso. Con cambios sin commit que no "
            "son del bucle, para."
        ),
    )
    actions = loop.add_subparsers(
        title="órdenes", dest="accion", metavar="ORDEN", required=True
    )
    fields = "ok, hito, validacion, estado, paso, commit, evento, motivo y errores"
    begin: _Parser = actions.add_parser(
        "empezar",
        help="empieza una validación: informe de formato 2 y vuelta 1",
        description=(
            "Empieza la validación siguiente en docs/specs/revision-hito-N.md (formato "
            "2, con el prefijo siguiente) y el bucle en la vuelta 1, y hace su commit. "
            "Sale con 0, 1 si ahora no se puede y 2 si no se puede ejecutar."
        ),
    )
    begin.options.add_argument(
        "--titulo", metavar="TEXTO", help="el título del informe, si aún no existe"
    )
    _spec_options(begin, f"salida en JSON: {fields}")
    begin.set_defaults(run=_loop_empezar)
    nxt: _Parser = actions.add_parser(
        "siguiente",
        help="dice qué toca ahora: revisar, clasificar, aplicar o el informe",
        description=(
            "Dice qué toca en el bucle y da el encargo del revisor o del "
            "solucionador (con su modelo), escrito en un fichero de "
            ".cache/menairos/bucle/ junto con la ruta donde va su respuesta: repetirla "
            "da las mismas rutas mientras esa respuesta no exista. No escribe nada "
            "más, salvo una vuelta de "
            "cambios sin cambios que revisar, que guarda sin revisor. Con cambios sin "
            "commit para y los lista, también si pueden ser lo que dejó un paso "
            "cortado: lo dice y da la orden para apartarlos, que decide Pedro. Sale "
            "con 0, 1 si el bucle para y 2 si no se puede ejecutar."
        ),
    )
    _spec_options(
        nxt,
        "salida en JSON: ok, hito, accion, validacion, estado, vuelta, revisor, "
        "encargo, encargo_fichero, respuesta, modelo, avisos, motivo y errores",
    )
    nxt.set_defaults(run=_loop_siguiente)
    review: _Parser = actions.add_parser(
        "revision",
        help="guarda lo que devolvió el revisor en la vuelta en curso",
        description=(
            "Comprueba lo que devolvió el revisor (el formato de revisor-spec, cada "
            "bloqueante con su caso B1 a B4) y lo guarda en el estado del bucle, con "
            "su commit. Solo vale el fichero que dio «siguiente» como «respuesta». "
            "Sale con 0, 1 si no cumple el formato o no viene de ese fichero (no "
            "guarda nada) y 2 si no se puede ejecutar."
        ),
    )
    review.options.add_argument(
        "--de",
        type=Path,
        required=True,
        metavar="FICHERO",
        help="el fichero con lo que devolvió el revisor (la «respuesta» de siguiente)",
    )
    _spec_options(review, f"salida en JSON: {fields}")
    review.set_defaults(run=_loop_revision)
    codex: _Parser = actions.add_parser(
        "codex",
        help="hace la revisión de la vuelta en curso con Codex (solo lectura)",
        description=(
            "Lanza codex exec en solo lectura con el encargo de la vuelta y guarda "
            "lo que devuelve; si no cumple el formato, se lo pide una vez más. Envía "
            "los documentos a OpenAI. Sale con 0, 1 si el informe sigue mal o el "
            "bucle no está en «revisar» y 2 si Codex no está disponible."
        ),
    )
    _spec_options(codex, f"salida en JSON: {fields}")
    codex.set_defaults(run=_loop_codex)
    answer: _Parser = actions.add_parser(
        "solucion",
        help="guarda lo que devolvió el solucionador y decide la vuelta siguiente",
        description=(
            "Comprueba la respuesta del solucionador en el paso en curso (clasificar "
            "o aplicar), lo que cambió y la capa 1 sin E15; si algo falla, guarda "
            "aparte lo cambiado (git stash) y el bucle para con el motivo. Si vale, "
            "escribe el informe y el estado y hace su commit. Solo vale el fichero que "
            "dio «siguiente» como «respuesta» (si no, motivo «ruta»). Sale con 0, 1 si "
            "el bucle para y 2 si no se puede ejecutar."
        ),
    )
    answer.options.add_argument(
        "--de",
        type=Path,
        required=True,
        metavar="FICHERO",
        help="el fichero con lo que devolvió el solucionador (la «respuesta» de "
        "siguiente)",
    )
    _spec_options(answer, f"salida en JSON: {fields}")
    answer.set_defaults(run=_loop_solucion)
    reply: _Parser = actions.add_parser(
        "responder",
        help="aplica las respuestas de Pedro al informe y empieza la pasada",
        description=(
            "Lee el mensaje de Pedro, con varias respuestas («V4-R-13: b», «V4-R-13: "
            "otra cosa: …» o «revoco V4-R-12: …»), y aplica las que valen con la "
            "tabla de estados del informe; lo que no se entiende o cita un id que "
            "no existe se dice y no cambia nada. Cada respuesta queda en «Decisiones "
            "de Pedro» de hito-N.md, enlazada en las tareas a las que afecta, y el "
            "bucle pasa a la pasada. Un solo commit. Sale con 0 si se aplicó "
            "alguna, 1 si no se aplicó ninguna y 2 si no se puede ejecutar."
        ),
    )
    reply.options.add_argument(
        "--de",
        type=Path,
        required=True,
        metavar="FICHERO",
        help="el fichero con el mensaje de Pedro",
    )
    _spec_options(
        reply,
        "salida en JSON: ok, hito, validacion, estado, paso, commit, aplicadas, "
        "rechazadas, desbloqueadas, reabiertas, avisos, esperando, registro, "
        "aprobacion_anulada, motivo y errores",
    )
    reply.set_defaults(run=_loop_responder)


def _root_option(parser: _Parser) -> None:
    """``--raiz``, the project root."""
    parser.options.add_argument(
        "--raiz",
        type=Path,
        default=Path("."),
        metavar="RUTA",
        help="raíz del proyecto (por defecto, la carpeta actual)",
    )


def _spec_options(
    parser: _Parser,
    json_help: str,
    milestone_help: str = (
        "número del hito (por defecto, el mayor con hito-N.tareas.yaml)"
    ),
) -> None:
    """``--hito``, ``--json`` and ``--raiz``, common to the ``spec`` commands."""
    options = parser.options
    options.add_argument(
        "--hito",
        type=_milestone,
        metavar="N",
        help=milestone_help,
    )
    options.add_argument("--json", action="store_true", help=json_help)
    options.add_argument(
        "--raiz",
        type=Path,
        default=Path("."),
        metavar="RUTA",
        help="raíz del proyecto (por defecto, la carpeta actual)",
    )


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.version:
        print(f"menairos {__version__}")
        return 0
    if hasattr(args, "run"):
        return args.run(args)
    parser.print_help()
    return 0


def _hook(args: argparse.Namespace) -> int:
    raw = (
        "" if sys.stdin.isatty() else sys.stdin.buffer.read().decode("utf-8", "replace")
    )
    result = hooks.run(args.nombre, raw, os.environ)
    sys.stdout.write(result.out)
    sys.stderr.write(result.err)
    return result.code


def _spec_validar(args: argparse.Namespace) -> int:
    try:
        report = validate_spec(args.raiz, args.hito)
    except UsageError as error:
        print(f"menairos spec validar: error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(_as_json(report), ensure_ascii=False, indent=2))
    else:
        _print_report(report, sys.stdout)
    return 0 if report.ok else 1


def _as_json(report: Report) -> dict[str, object]:
    def item(finding: Finding) -> dict[str, str]:
        return {
            "codigo": finding.code,
            "mensaje": finding.message,
            "fichero": finding.file,
            "ruta": finding.path,
        }

    return {
        "ok": report.ok,
        "errores": [item(f) for f in report.errors],
        "avisos": [item(f) for f in report.warnings],
    }


def _print_report(report: Report, out: TextIO) -> None:
    print(f"Hito {report.milestone} · {report.tasks_file}", file=out)
    for title, findings in (("Errores", report.errors), ("Avisos", report.warnings)):
        if not findings:
            continue
        print(f"\n{title} ({len(findings)}):", file=out)
        for finding in findings:
            print(
                f"  {finding.code}  {finding.file}  {finding.path}".rstrip(), file=out
            )
            print(f"       {finding.message}", file=out)
    if set(DATA_CHECKS) <= set(report.skipped):
        print(
            f"\nNo se comprobaron {DATA_CHECKS[0]}–{DATA_CHECKS[-1]}: necesitan "
            "que menairos.toml y el YAML de tareas cumplan su esquema.",
            file=out,
        )
    if set(CONFIG_CHECKS) <= set(report.skipped):
        print(
            f"\nNo se comprobó {', '.join(CONFIG_CHECKS)}: necesita que menairos.toml "
            "cumpla su esquema.",
            file=out,
        )
    errors = _count(len(report.errors), "error", "errores", "ningún error")
    warnings = _count(len(report.warnings), "aviso", "avisos", "ningún aviso")
    print(f"\nResultado: {errors} y {warnings}.", file=out)


def _count(n: int, one: str, many: str, none: str) -> str:
    if n == 0:
        return none
    return f"1 {one}" if n == 1 else f"{n} {many}"


# ── decisiones validar ──────────────────────────────────────────────────────


def _decisiones_validar(args: argparse.Namespace) -> int:
    try:
        report = validate_decisions(args.raiz, args.hito, args.tareas)
    except UsageError as error:
        print(f"menairos decisiones validar: error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(_decisions_json(report), ensure_ascii=False, indent=2))
    else:
        _print_decisions(report, sys.stdout)
    return 0 if report.ok else 1


def _decisions_json(report: DecisionReport) -> dict[str, object]:
    def summary(item: FileSummary) -> dict[str, object]:
        return {
            "fichero": item.file,
            "tarea": item.task,
            "decisiones": item.total,
            "pedro": item.by_pedro,
            "agente": item.by_agent,
            "marcadas": list(item.marked),
        }

    return {
        "ok": report.ok,
        "hito": report.milestone,
        "comprobados": report.checked,
        "ficheros": [summary(f) for f in report.files],
        "total": {
            "decisiones": report.total,
            "pedro": report.by_pedro,
            "agente": report.by_agent,
            "marcadas": list(report.marked),
        },
        "errores": [
            {
                "codigo": f.code,
                "mensaje": f.message,
                "fichero": f.file,
                "ruta": f.path,
            }
            for f in report.errors
        ],
    }


def _decision_counts(total: int, pedro: int, agent: int, marked: Iterable[str]) -> str:
    listed = list(marked)
    text = (
        f"{_count(total, 'decisión', 'decisiones', 'ninguna decisión')}"
        f" · pedro {pedro} · agente {agent}"
    )
    if listed:
        text += f" · marcadas ({len(listed)}): {', '.join(listed)}"
    return text


def _print_decisions(report: DecisionReport, out: TextIO) -> None:
    print(f"Decisiones · hito {report.milestone}", file=out)
    if report.files:
        print("", file=out)
    for item in report.files:
        counts = _decision_counts(item.total, item.by_pedro, item.by_agent, item.marked)
        print(f"  {item.task}  {counts}", file=out)
    if report.files:
        counts = _decision_counts(
            report.total, report.by_pedro, report.by_agent, report.marked
        )
        print(f"\nTotal: {counts}", file=out)
    if report.errors:
        print(f"\nErrores ({len(report.errors)}):", file=out)
        for finding in report.errors:
            print(
                f"  {finding.code}  {finding.file}  {finding.path}".rstrip(), file=out
            )
            print(f"       {finding.message}", file=out)
    files = _count(report.checked, "fichero", "ficheros", "ningún fichero")
    errors = _count(len(report.errors), "error", "errores", "ningún error")
    print(f"\nResultado: {files} y {errors}.", file=out)


# ── salida validar ──────────────────────────────────────────────────────────


def _salida_validar(args: argparse.Namespace) -> int:
    path: Path = args.fichero
    try:
        document, issues = read_output(path)
        if not issues:
            issues = check_output(document, session=args.sesion)
    except UnreadableOutput as error:
        print(f"menairos salida validar: error: {error}", file=sys.stderr)
        return 2
    if args.json:
        report = {
            "ok": not issues,
            "fichero": str(path),
            "sesion": args.sesion,
            "errores": [_output_issue(i) for i in issues],
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_output(path, args.sesion, issues, sys.stdout)
    return 1 if issues else 0


SHOWN_PATH = 120
"""Characters of a path of salida.json shown by ``salida completar``."""


def _salida_completar(args: argparse.Namespace) -> int:
    destination: Path = args.destino
    if session_settings.inside(destination, args.raiz):
        print(
            f"menairos salida completar: error: «{destination}» está dentro del "
            "proyecto: el fichero final va fuera, donde la sesión no llega",
            file=sys.stderr,
        )
        return 2
    try:
        window = session_complete.record_quota(args.ejecucion, destination)
    except session_complete.CompletionError as error:
        window = None
        print(f"menairos salida completar: aviso: {error}", file=sys.stderr)
    if window is not None:
        print(f"  cuota de Max agotada (ventana {window}): no gasta intento")
    try:
        facts = session_complete.record_facts(
            args.ejecucion, destination, args.fin_sesion, args.max_turnos
        )
    except session_complete.CompletionError as error:
        print(f"menairos salida completar: aviso: {error}", file=sys.stderr)
    else:
        if facts.never_started:
            print(
                "  la sesión murió al arrancar sin coste: mira CLAUDE_CODE_OAUTH_TOKEN"
            )
    try:
        done = session_complete.complete(
            args.fichero, args.ejecucion, destination, args.sha
        )
    except session_complete.CompletionError as error:
        print(f"menairos salida completar: error: {error}", file=sys.stderr)
        return 2
    for note in done.notes:
        print(f"  {note}")
    if done.written is None:
        # Only the schema's paths and codes: the values are the model's, and
        # this output is a public log. A path can carry a key the model chose
        # (an unknown one), so it goes escaped (no line breaks, so no workflow
        # command) and cut.
        print(f"salida.json de la sesión no válido ({len(done.issues)} errores):")
        for issue in done.issues:
            path = session_bundle.shown(issue.path or "(raíz)")[:SHOWN_PATH]
            print(f"  {path}  {issue.keyword}")
        print("No se escribe nada: el publicador dejará el comentario de fallo.")
        return 1
    metrics = "con métricas" if done.metrics else "metricas: null"
    print(f"salida.json final en {done.written} ({metrics})")
    return 0


def _output_issue(issue: Issue) -> dict[str, str]:
    return {"codigo": issue.keyword, "ruta": issue.path, "mensaje": issue.message}


def _print_output(path: Path, session: bool, issues: list[Issue], out: TextIO) -> None:
    moment = "de la sesión" if session else "final"
    print(f"salida.json {moment} · {path}", file=out)
    if issues:
        print(f"\nErrores ({len(issues)}):", file=out)
        for issue in issues:
            print(f"  {issue.path or '(raíz)'}  {issue.keyword}", file=out)
            print(f"       {issue.message}", file=out)
    errors = _count(len(issues), "error", "errores", "ningún error")
    print(f"\nResultado: {errors}.", file=out)


# ── sesion ──────────────────────────────────────────────────────────────────


def _sesion_ajustes(args: argparse.Namespace) -> int:
    root: Path = args.raiz
    target: Path = args.salida
    try:
        config = apply_defaults(
            "menairos", load_required(root, CONFIG_FILE, "menairos")
        )
        stack = stacks.resolve(config)
        if session_settings.inside(target, root):
            raise UsageError(
                f"«{target}» está dentro del proyecto: los ajustes van fuera, donde "
                "la sesión no los puede cambiar"
            )
        settings = session_settings.build(
            stack,
            root,
            args.papel,
            config["sesion"]["dominios_documentacion"],
            third_party=bool(third_party.for_session(config, args.papel)),
            continuing=args.continua,
        )
        text = json.dumps(settings, ensure_ascii=False, indent=2) + "\n"
        target.write_text(text, encoding="utf-8")
    except (UsageError, stacks.StackError, OSError, ValueError) as error:
        detail = (
            "; ".join(error.problems)
            if isinstance(error, stacks.StackError)
            else f"no se puede escribir «{target}»: {error.strerror}"
            if isinstance(error, OSError)
            else str(error)
        )
        print(f"menairos sesion ajustes: error: {detail}", file=sys.stderr)
        return 2
    print(f"Ajustes de la sesión en {target}")
    return 0


def _sesion_instalar(args: argparse.Namespace) -> int:
    root: Path = args.raiz
    try:
        config = apply_defaults(
            "menairos", load_required(root, CONFIG_FILE, "menairos")
        )
        stack = stacks.resolve(config)
    except (UsageError, stacks.StackError) as error:
        detail = (
            "; ".join(error.problems)
            if isinstance(error, stacks.StackError)
            else str(error)
        )
        print(f"menairos sesion instalar: error: {detail}", file=sys.stderr)
        return 2
    try:
        session_install.install(
            stack, root, Path.home(), lambda text: print(text, flush=True)
        )
    except session_install.InstallError as error:
        print(f"menairos sesion instalar: {error}", file=sys.stderr)
        if os.environ.get(session_place.ACTIONS_VARIABLE) == "true":
            # An annotation of the run: the session does not start, and this is why.
            print(f"::error title=Menairos::{error}", file=sys.stderr)
        return 1
    return 0


def _sesion_terceros(args: argparse.Namespace) -> int:
    root: Path = args.raiz
    target: Path = args.salida
    try:
        config = apply_defaults(
            "menairos", load_required(root, CONFIG_FILE, "menairos")
        )
        if session_settings.inside(target, root):
            raise UsageError(
                f"«{target}» está dentro del proyecto: los plugins van fuera"
            )
        if target.exists() or target.is_symlink():
            raise UsageError(f"«{target}» ya existe")
        # Those without the automatico mode are only said; revisar loads none.
        listed = {} if args.papel == "revisar" else config
        done = third_party.prepare_session(listed, target)
    except (UsageError, OSError) as error:
        detail = (
            f"no se puede escribir «{target}»: {error.strerror}"
            if isinstance(error, OSError)
            else str(error)
        )
        print(f"menairos sesion terceros: error: {detail}", file=sys.stderr)
        return 2
    report = {
        "cargan": [
            {"nombre": p.name, "repo": p.repo, "commit": p.commit, "ruta": p.path}
            for p in done.loaded
        ],
        "bloqueados": [{"nombre": p.name, "motivo": r} for p, r in done.blocked],
        "omitidos": [p.name for p in done.skipped],
    }
    lines = [
        *(f"Carga {p.name}: {p.where}" for p in done.loaded),
        *(f"Bloqueado {p.name}: {r}" for p, r in done.blocked),
        *(f"Omitido {p.name}: no tiene el modo automatico" for p in done.skipped),
    ]
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("\n".join(lines) or "Sin plugins de terceros.")
    for plugin, reason in done.blocked:
        message = f"el plugin de terceros «{plugin.name}» no carga: {reason}"
        print(f"menairos sesion terceros: {message}", file=sys.stderr)
        if os.environ.get(session_place.ACTIONS_VARIABLE) == "true":
            # An annotation of the run: the session does not start, and this is why.
            print(f"::error title=Menairos::{message}", file=sys.stderr)
    return 1 if done.blocked else 0


def _sesion_bundle(args: argparse.Namespace) -> int:
    try:
        done = session_bundle.bundle(
            args.proyecto, args.rama, args.main, args.salida, args.cabeza
        )
    except session_bundle.BundleError as error:
        print(f"menairos sesion bundle: error: {error}", file=sys.stderr)
        return 2
    if not done.branch_found:
        print(f"Sin la rama «{args.rama}» en el proyecto: no hay bundle.")
        return 0
    if done.written is None:
        # For the escalation's line (#212): it had commits that cannot go up.
        try:
            (args.salida.parent / REFUSED_FILE).touch()
        except OSError:
            pass
        print(f"Rama «{args.rama}» rechazada: no se sube.")
        for path in done.refused[: session_bundle.SHOWN]:
            print(f"  {session_bundle.shown(path)}")
        if len(done.refused) > session_bundle.SHOWN:
            print(f"  … y {len(done.refused) - session_bundle.SHOWN} más")
        return 1
    print(f"Bundle de «{args.rama}» en {done.written}")
    return 0


def _sesion_capturas(args: argparse.Namespace) -> int:
    try:
        found = closing_captures.copy(args.proyecto, args.hito, args.destino)
    except NotReadable:
        print(
            "La carpeta de las capturas pasa por un enlace o por algo que no es una "
            "carpeta: no se copia ninguna."
        )
        return 0
    except OSError as error:
        reason = error.strerror or str(error)
        print(f"menairos sesion capturas: error: {reason}", file=sys.stderr)
        return 2
    print(f"{len(found.accepted)} capturas copiadas para el publicador.")
    for rejected in found.rejected:
        print(f"Rechazada {rejected.text()}.")
    return 0


def _sesion_topes(args: argparse.Namespace) -> int:
    try:
        config = apply_defaults(
            "menairos", load_required(args.raiz, CONFIG_FILE, "menairos")
        )
    except UsageError as error:
        print(f"menairos sesion topes: error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(session_settings.limits(config, args.papel)))
    return 0


def _sesion_modelo(args: argparse.Namespace) -> int:
    if not re.fullmatch(r"[a-z][a-z0-9.-]*", args.modelo):
        print("menairos sesion modelo: error: modelo no válido", file=sys.stderr)
        return 2
    try:
        step = attempts.retry_step(
            args.papel, args.fallos, {"modelo": args.modelo, "esfuerzo": args.esfuerzo}
        )
    except ValueError as error:
        print(f"menairos sesion modelo: error: {error}", file=sys.stderr)
        return 2
    answer = {
        "modelo": step.model,
        "esfuerzo": step.effort,
        "otro_enfoque": step.other_approach,
    }
    print(json.dumps(answer, ensure_ascii=False))
    return 0


def _sesion_revisar(args: argparse.Namespace) -> int:
    try:
        gate = session_review.prepare(args.raiz, args.repo, args.pr, args.sha)
    except session_review.Refused as refused:
        answer = {"seguir": False, "motivo": refused.reason, "mensaje": str(refused)}
        print(json.dumps(answer, ensure_ascii=False))
        return 1
    except (UsageError, pr_diff.DiffError, ForbiddenRequest) as error:
        print(f"menairos sesion revisar: error: {error}", file=sys.stderr)
        return 2
    except GitHubError as error:
        print(f"menairos sesion revisar: error: {error.message}", file=sys.stderr)
        return 2
    print(json.dumps(gate.as_json(), ensure_ascii=False))
    return 0


def _sesion_cambios(args: argparse.Namespace) -> int:
    def fail(message: str) -> int:
        print(f"menairos sesion cambios: error: {message}", file=sys.stderr)
        return 2

    if args.pr < 1:
        return fail("el PR tiene que ser 1 o más")
    if not _REPO.fullmatch(args.repo):
        return fail(f"--repo «{args.repo}» no es DUEÑO/REPO")
    if (args.cabeza is None) == (args.revision is None):
        return fail("hace falta --cabeza o --revision, y solo una de las dos")
    if args.revision is not None and args.revision < 1:
        return fail("la revisión tiene que ser 1 o más")
    try:
        if args.revision is not None:
            answer = session_correct.pedro_changes(
                GitHub(read_only=True), args.repo, args.raiz, args.pr, args.revision
            )
        else:
            answer = session_correct.requested_changes(
                GitHub(read_only=True), args.repo, args.pr, args.cabeza
            )
    except session_correct.NoReview as error:
        print(json.dumps({"cambios": None, "motivo": str(error)}, ensure_ascii=False))
        return 1
    except (UsageError, ForbiddenRequest) as error:
        return fail(str(error))
    except GitHubError as error:
        return fail(error.message)
    print(json.dumps(answer, ensure_ascii=False))
    return 0


def _sesion_cerrar(args: argparse.Namespace) -> int:
    def fail(message: str) -> int:
        print(f"menairos sesion cerrar: error: {message}", file=sys.stderr)
        return 2

    try:
        repo: str = args.repo or milestone_status.project_repo(args.raiz)
        if not _REPO.fullmatch(repo):
            return fail(f"el repositorio «{repo}» no es DUEÑO/REPO")
        if args.aplicar is not None:
            if args.issue is not None or args.hito is not None:
                return fail("--aplicar va sin --issue ni --hito: los da la decisión")
            if args.ejecucion is None or args.ejecucion < 1:
                return fail("con --aplicar falta --ejecucion")
            try:
                data = json.loads(args.aplicar.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
                return fail(f"no se pudo leer la decisión {args.aplicar}: {error}")
            if not isinstance(data, dict):
                return fail("la decisión no es un objeto JSON")
            answer = closing_launch.apply(GitHub(), repo, data, args.ejecucion)
        else:
            if args.issue is not None and args.issue < 1:
                return fail("el issue tiene que ser 1 o más")
            answer = closing_launch.decide(
                GitHub(read_only=True),
                args.raiz,
                repo,
                issue=args.issue,
                milestone=args.hito,
            )
    except (
        UsageError,
        GitHubError,
        ForbiddenRequest,
        launches.LaunchError,
        attempts.AttemptsError,
        EscalationError,
    ) as error:
        return fail(str(error))
    print(json.dumps(answer, ensure_ascii=False))
    return 0


def _policy(args: argparse.Namespace) -> int:
    def fail(message: str) -> int:
        print(f"menairos politica: error: {message}", file=sys.stderr)
        return 2

    if args.pr < 1:
        return fail("el PR tiene que ser 1 o más")
    if not _REPO.fullmatch(args.repo):
        return fail(f"--repo «{args.repo}» no es DUEÑO/REPO")
    if args.sha is not None and not args.fallo:
        return fail("--sha solo va con --fallo")
    try:
        if args.fallo:
            if args.sha is None or not menairos_ref.SHA.fullmatch(args.sha):
                return fail("--fallo necesita --sha con el SHA completo de la cabeza")
            done = pr_policy.write_check(
                GitHub(), args.repo, args.sha, *pr_policy.UNKNOWN
            )
            answer = {"check": done, "conclusion": "failure"}
        elif args.aplicar is not None:
            try:
                data = json.loads(args.aplicar.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
                return fail(f"no se pudo leer la decisión {args.aplicar}: {error}")
            if isinstance(data, dict) and data.get("pr") != args.pr:  # pyright: ignore[reportUnknownMemberType]
                return fail(f"la decisión es de otro PR, no del #{args.pr}")
            answer = pr_policy.apply(GitHub(), args.repo, data)
        else:
            try:
                decision = pr_policy.decide(args.raiz, args.repo, args.pr)
            except session_review.Refused as refused:
                answer = {
                    "accion": None,
                    "motivo": refused.reason,
                    "mensaje": str(refused),
                }
                print(json.dumps(answer, ensure_ascii=False))
                return 1
            answer = decision.as_json()
    except (
        UsageError,
        pr_diff.DiffError,
        ForbiddenRequest,
        pr_policy.PolicyError,
    ) as error:
        return fail(str(error))
    except GitHubError as error:
        return fail(error.message)
    except Exception as error:  # exit 1 means «not an App PR»: never by accident
        return fail(f"error inesperado: {type(error).__name__}: {error}")
    print(json.dumps(answer, ensure_ascii=False))
    return 0


def _merge(args: argparse.Namespace) -> int:
    def fail(message: str) -> int:
        print(f"menairos fusion: error: {message}", file=sys.stderr)
        return 2

    if args.pr < 1:
        return fail("el PR tiene que ser 1 o más")
    if not _REPO.fullmatch(args.repo):
        return fail(f"--repo «{args.repo}» no es DUEÑO/REPO")
    run: int | None = args.ejecucion
    if (args.aplicar is None) != (run is None):
        return fail("--aplicar y --ejecucion van juntas")
    if args.aplicar is not None and (args.evento is not None or args.relanzar):
        return fail("--evento y --relanzar van al decidir, no con --aplicar")
    if args.evento is not None and not re.fullmatch(r"[a-z_]{1,40}", args.evento):
        return fail(f"--evento «{args.evento}» no es un evento de GitHub")
    if run is not None and run < 1:
        return fail("--ejecucion tiene que ser 1 o más")
    try:
        if args.aplicar is not None and run is not None:
            try:
                data = json.loads(args.aplicar.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
                return fail(f"no se pudo leer la decisión {args.aplicar}: {error}")
            decision = pr_merge.checked(data)
            if decision.pull != args.pr:
                return fail(f"la decisión es de otro PR, no del #{args.pr}")
            answer = pr_merge.apply(
                decision,
                args.raiz,
                args.repo,
                client=pr_merge.writer(),
                run=run,
            ).as_json()
        else:
            answer = pr_merge.decide(
                args.raiz,
                args.repo,
                args.pr,
                event=args.evento,
                relaunch=args.relanzar,
            ).as_json()
    except (
        UsageError,
        pr_diff.DiffError,
        ForbiddenRequest,
        pr_merge.MergeError,
        pr_rounds.RoundsError,
        pr_policy.PolicyError,
    ) as error:
        return fail(str(error))
    except GitHubError as error:
        return fail(error.message)
    except Exception as error:  # an unexpected error never looks like a decision
        return fail(f"error inesperado: {type(error).__name__}: {error}")
    print(json.dumps(answer, ensure_ascii=False))
    return 0


_REPO = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*/(?!\.\.?$)[A-Za-z0-9._-]+")


def _wake(args: argparse.Namespace) -> int:
    def fail(message: str) -> int:
        print(f"menairos despertar: error: {message}", file=sys.stderr)
        return 2

    if not _REPO.fullmatch(args.repo):
        return fail(f"--repo «{args.repo}» no es DUEÑO/REPO")
    try:
        answer = pr_wake.decide(args.raiz, args.repo).as_json()
    except (UsageError, ForbiddenRequest) as error:
        return fail(str(error))
    except GitHubError as error:
        return fail(error.message)
    except Exception as error:  # an unexpected error never looks like a decision
        return fail(f"error inesperado: {type(error).__name__}: {error}")
    print(json.dumps(answer, ensure_ascii=False))
    return 0


def _sesion_version(args: argparse.Namespace) -> int:
    def fail(message: str) -> int:
        print(f"menairos sesion version: error: {message}", file=sys.stderr)
        return 2

    sha: str = args.sha
    menairos: str = args.menairos
    if not menairos_ref.SHA.fullmatch(sha):
        return fail(f"--sha «{sha}» no es un SHA de commit (40 cifras hex)")
    if not _REPO.fullmatch(menairos):
        return fail(f"--menairos «{menairos}» no es DUEÑO/REPO")
    repo: str | None = args.repo
    commit: str | None = args.commit
    if (repo is None) != (commit is None):
        return fail("--repo y --commit van juntas")
    if repo is not None and args.raiz is not None:
        return fail("--raiz no va con --repo y --commit")
    if repo is not None and not _REPO.fullmatch(repo):
        return fail(f"--repo «{repo}» no es DUEÑO/REPO")
    if commit is not None and not menairos_ref.SHA.fullmatch(commit):
        return fail(f"--commit «{commit}» no es un SHA de commit (40 cifras hex)")
    client = GitHub(read_only=True)
    try:
        if repo is not None and commit is not None:
            found = session_version.version_at_commit(client, repo, commit)
        else:
            found = session_version.version_at_root(args.raiz or Path("."))
        verdict = session_version.verify(client, menairos, found, sha)
    except session_version.VersionUnreadable as error:
        return fail(str(error))
    except (GitHubError, menairos_ref.RefError) as error:
        return fail(f"no se pudo leer de GitHub: {error}")
    print(json.dumps(verdict.as_json(), ensure_ascii=False))
    return 0 if verdict.accepted else 1


def _sesion_init(args: argparse.Namespace) -> int:
    skill: str = args.skill
    if not session_init.SKILL_NAME.fullmatch(skill):
        print(
            f"menairos sesion init: error: «{skill}» no es el nombre de una skill",
            file=sys.stderr,
        )
        return 2
    for name in args.terceros:
        if not session_init.SKILL_NAME.fullmatch(name):
            print(
                f"menairos sesion init: error: «{name}» no es el nombre de un plugin",
                file=sys.stderr,
            )
            return 2
    try:
        found = session_init.read_init(args.fichero)
    except session_init.UnreadableExecution as error:
        print(f"menairos sesion init: error: {error}", file=sys.stderr)
        return 2
    problems = session_init.problems(found, skill, args.terceros)
    if args.json:
        report = {
            "ok": not problems,
            "plugins": list(found.plugins) if found else None,
            "skills": list(found.skills) if found else None,
            "modo": found.permission_mode if found else None,
            "modelo": found.model if found else None,
            "version": found.version if found else None,
            "errores": problems,
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if found is not None:
            print(f"Plugins: {', '.join(found.plugins) or 'ninguno'}")
            print(f"Modo: {found.permission_mode}; modelo: {found.model}")
            print(f"Claude Code: {found.version}")
        for problem in problems:
            print(f"ERROR · {problem}")
        print(
            "Resultado: " + ("falta algo." if problems else "la sesión arrancó bien.")
        )
    return 1 if problems else 0


# ── publicar ────────────────────────────────────────────────────────────────


def _publish(args: argparse.Namespace) -> int:
    inputs = Inputs(
        repo=args.repo,
        issue=args.issue,
        task=args.tarea,
        role=args.papel,
        attempt=args.intento,
        milestone=args.hito,
        main=args.main,
        run=args.ejecucion,
        artifact=args.artefacto,
        head=args.cabeza,
        reviewed=args.revisada,
    )
    try:
        result = publish(inputs)
    except UsageError as error:
        print(f"menairos publicar: error: {error}", file=sys.stderr)
        return 2
    except (GitHubError, ForbiddenRequest, GitFailure, Stopped) as error:
        print(f"menairos publicar: error: {error}", file=sys.stderr)
        return 2
    for code in result.warnings:
        # An annotation of the run. On stderr, so that --json stays JSON.
        print(f"::warning title=Menairos::{WARNINGS[code]}", file=sys.stderr)
    if args.json:
        report = {
            "ok": result.code == 0,
            "codigo": result.code,
            "motivo": result.reason,
            "entregada": result.delivered,
            "avisos": result.warnings,
            "rama": result.branch,
            "pasos": result.steps,
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"menairos publicar · {args.repo} · #{args.issue}")
        print()
        for step in result.steps:
            print(f"  {step['paso']:<22}{step['estado']:<12}{step['mensaje']}")
        if result.reason is not None:
            print(f"\nIntento fallido: {result.reason} ({REASONS[result.reason]}).")
        elif result.code == 1:
            print("\nTarea sin entregar: la sesión acabó en fallo o la cortaron.")
    return result.code


# ── spec publicar ───────────────────────────────────────────────────────────


def _spec_publicar(args: argparse.Namespace) -> int:
    try:
        publication = publish_spec(args.raiz, args.hito, dry_run=args.seco)
    except UsageError as error:
        print(f"menairos spec publicar: error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(_publication_json(publication), ensure_ascii=False, indent=2))
    else:
        _print_publication(publication, sys.stdout)
    return 0 if publication.ok else 1


def _publication_json(publication: Publication) -> dict[str, object]:
    return {
        "ok": publication.ok,
        "seco": publication.dry_run,
        "repo": publication.repo,
        "hito": publication.milestone,
        "creados": publication.created,
        "actualizados": publication.updated,
        "quitados": publication.removed,
        "sin_cambios": publication.unchanged,
        "avisos": publication.warnings,
        "errores": publication.errors,
    }


_SECTIONS = (
    ("created", "Creados", "Se crearían"),
    ("updated", "Actualizados", "Se actualizarían"),
    ("removed", "Quitados", "Se quitarían"),
)
_KINDS = (
    ("etiqueta", "etiqueta", "etiquetas"),
    ("milestone", "milestone", "milestones"),
    ("issue", "issue", "issues"),
    ("dependencia", "dependencia", "dependencias"),
)


def _print_publication(publication: Publication, out: TextIO) -> None:
    repo = publication.repo or "?"
    print(f"spec publicar · hito {publication.milestone} · {repo}", file=out)
    if publication.dry_run:
        print("En seco: no se escribe nada en GitHub; esto es lo que haría.", file=out)
    for name, title, dry_title in _SECTIONS:
        items: list[Item] = getattr(publication, name)
        if not items:
            continue
        shown = dry_title if publication.dry_run else title
        print(f"\n{shown} ({len(items)}):", file=out)
        for item in items:
            print(f"  {_describe(item, removed=name == 'removed')}", file=out)
    counts = [
        _count(
            sum(1 for i in publication.unchanged if i["tipo"] == kind), one, many, ""
        )
        for kind, one, many in _KINDS
    ]
    counts = [c for c in counts if c]
    if counts:
        listed = (
            counts[0]
            if len(counts) == 1
            else f"{', '.join(counts[:-1])} y {counts[-1]}"
        )
        print(f"\nSin cambios: {listed}.", file=out)
    for title, notices in (
        ("Avisos", publication.warnings),
        ("Errores", publication.errors),
    ):
        if not notices:
            continue
        print(f"\n{title} ({len(notices)}):", file=out)
        for item in notices:
            where = "  ".join(
                str(part)
                for part in (
                    item.get("tarea"),
                    f"#{item['numero']}" if item.get("numero") else None,
                    item.get("fichero"),
                    item.get("ruta"),
                )
                if part
            )
            print(f"  {item['codigo']}  {where}".rstrip(), file=out)
            print(f"       {item['mensaje']}", file=out)
    writes = _count(publication.writes, "escritura", "escrituras", "ninguna escritura")
    if not publication.ok:
        result = f"con errores, tras {writes}"
    elif publication.dry_run:
        result = f"haría {writes}"
    else:
        result = writes
    print(f"\nResultado: {result}.", file=out)


def _number(value: object) -> str:
    return f"#{value}" if value else "(nuevo)"


def _describe(item: Item, *, removed: bool = False) -> str:
    kind = item["tipo"]
    if kind == "etiqueta":
        return f"etiqueta     {item['nombre']}"
    if kind == "milestone":
        return f"milestone    {_number(item['numero'])} {item['titulo']}"
    if kind == "variable":
        return f"variable     {item['nombre']}"
    if kind == "issue":
        line = f"issue        {_number(item['numero'])} {item['titulo']}"
        if item.get("cambios"):
            line += f"  ({', '.join(item['cambios'])})"
        return line
    verb = "ya no depende de" if removed else "depende de"
    return (
        f"dependencia  {_number(item['numero'])} {item['tarea']} {verb} "
        f"{_number(item['bloqueado_por'])} {item['depende_de']}"
    )


# ── spec revision ───────────────────────────────────────────────────────────

_REFUSALS = {
    "capa-1": "La capa 1 tiene errores: se corrigen antes de revisar.",
    "ronda": "Ahora no toca una ronda de revisión.",
    "formato": "El informe no cumple el formato.",
    "respuesta": "La respuesta del solucionador no vale.",
    "cambios": (
        "Han cambiado ficheros que no son documentos de la especificación, o las "
        "«Decisiones de Pedro»."
    ),
}


def _refused(
    order: str,
    refusal: ReviewRefused,
    as_json: bool,
    extra: Mapping[str, object] | None = None,
) -> int:
    if as_json:
        data: dict[str, object] = {
            "ok": False,
            "motivo": refusal.reason,
            "errores": refusal.problems,
            **(extra or {}),
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(f"menairos {order}: {_REFUSALS[refusal.reason]}", file=sys.stderr)
        for problem in refusal.problems:
            print(f"  {problem}", file=sys.stderr)
    return 1


def _revision_preparar(args: argparse.Namespace) -> int:
    order = "spec revision preparar"
    try:
        assignment = spec_review_rounds.prepare(args.raiz, args.hito)
    except UsageError as error:
        print(f"menairos {order}: error: {error}", file=sys.stderr)
        return 2
    except ReviewRefused as refusal:
        return _refused(order, refusal, args.json)
    file = spec_review.report_file(assignment.milestone)
    if args.json:
        data = {
            "ok": True,
            "hito": assignment.milestone,
            "ronda": assignment.round,
            "revisor": assignment.reviewer,
            "informe": file,
            "encargo": assignment.text,
            "motivo": None,
            "errores": [],
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(f"Revisor: {assignment.reviewer} · informe: {file}\n")
        print(assignment.text, end="")
    return 0


def _revision_guardar(args: argparse.Namespace) -> int:
    order = "spec revision guardar"
    try:
        text = args.de.read_text(encoding="utf-8-sig")
        milestone = args.hito
        if milestone is None:
            milestone = latest_milestone(args.raiz)
        saved = spec_review_rounds.save(args.raiz, milestone, text)
    except (UsageError, StateError) as error:
        print(f"menairos {order}: error: {error}", file=sys.stderr)
        return 2
    except UnicodeDecodeError:
        print(f"menairos {order}: error: «{args.de}» no está en UTF-8", file=sys.stderr)
        return 2
    except OSError as error:
        name = error.filename or args.de
        print(f"menairos {order}: error: «{name}»: {error.strerror}", file=sys.stderr)
        return 2
    except ReviewRefused as refusal:
        return _refused(order, refusal, args.json)
    _print_saved(saved, args.json)
    return 0


def _revision_codex(args: argparse.Namespace) -> int:
    order = "spec revision codex"
    try:
        saved = spec_review_codex.review(args.raiz, args.hito)
    except (UsageError, StateError) as error:
        print(f"menairos {order}: error: {error}", file=sys.stderr)
        return 2
    except CodexUnavailable as error:
        message = f"Codex no está disponible: {error}"
        if args.json:
            data = {"ok": False, "motivo": "codex", "errores": [message]}
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(f"menairos {order}: {message}", file=sys.stderr)
            print(
                "No se ha guardado ningún informe. Puedes revisar con Claude (el "
                "subagente revisor-spec).",
                file=sys.stderr,
            )
        return 2
    except CodexReportInvalid as error:
        refusal = ReviewRefused("formato", error.problems)
        extra = {"informe_devuelto": error.report}
        code = _refused(order, refusal, args.json, extra)
        if not args.json:
            print(
                f"\nCodex falló dos veces. Su segundo informe:\n\n{error.report}",
                file=sys.stderr,
            )
        return code
    except ReviewRefused as refusal:
        return _refused(order, refusal, args.json)
    except OSError as error:
        name = error.filename or "el informe"
        print(f"menairos {order}: error: «{name}»: {error.strerror}", file=sys.stderr)
        return 2
    _print_saved(saved, args.json)
    return 0


def _read_input(order: str, path: Path) -> str | None:
    """The text of an input file, or ``None`` after saying why it cannot be read."""
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        print(f"menairos {order}: error: «{path}» no está en UTF-8", file=sys.stderr)
    except OSError as error:
        print(f"menairos {order}: error: «{path}»: {error.strerror}", file=sys.stderr)
    return None


def _invalid_findings(order: str, error: spec_solver.FindingsInvalid) -> int:
    print(f"menairos {order}: error: los hallazgos no valen:", file=sys.stderr)
    for problem in error.problems:
        print(f"  {problem}", file=sys.stderr)
    return 2


def _revision_solucionador(args: argparse.Namespace) -> int:
    order = "spec revision solucionador"
    findings = _read_input(order, args.hallazgos)
    if findings is None:
        return 2
    try:
        brief = spec_solver.prepare(args.raiz, findings, args.hito)
    except UsageError as error:
        print(f"menairos {order}: error: {error}", file=sys.stderr)
        return 2
    except spec_solver.FindingsInvalid as error:
        return _invalid_findings(order, error)
    except ReviewRefused as refusal:
        return _refused(order, refusal, args.json)
    if args.json:
        data = {
            "ok": True,
            "hito": brief.milestone,
            "modelo": brief.model,
            "avisos": list(brief.warnings),
            "encargo": brief.text,
            "motivo": None,
            "errores": [],
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    for warning in brief.warnings:
        print(f"Aviso: {warning}")
    model = brief.model
    print(f"Modelo: {model['modelo']} · esfuerzo: {model['esfuerzo']}\n")
    print(brief.text, end="")
    return 0


def _revision_respuesta(args: argparse.Namespace) -> int:
    order = "spec revision respuesta"
    findings_text = _read_input(order, args.hallazgos)
    answer_text = _read_input(order, args.de)
    if findings_text is None or answer_text is None:
        return 2
    try:
        findings = spec_solver.read_findings(findings_text)
    except spec_solver.FindingsInvalid as error:
        return _invalid_findings(order, error)
    try:
        answer = spec_solver.check_answer(answer_text, findings)
    except ReviewRefused as refusal:
        return _refused(order, refusal, args.json)
    decided = [{"id": v.id, "clase": v.cls, "estado": v.state} for v in answer.decided]
    for_pedro = [v.id for v in answer.for_pedro]
    if args.json:
        data = {
            "ok": True,
            "decididos": decided,
            "de_pedro": for_pedro,
            "mejoras_aceptadas": answer.accepted_improvements,
            "motivo": None,
            "errores": [],
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    print(f"La respuesta vale: {len(answer.verdicts)} hallazgos.")
    for item in decided:
        print(f"  {item['id']}  {item['clase']}  {item['estado']}")
    print(f"De Pedro: {', '.join(for_pedro) if for_pedro else 'ninguno'}.")
    print(
        f"Mejoras aceptadas: {answer.accepted_improvements} de "
        f"{spec_solver.MAX_IMPROVEMENTS}."
    )
    return 0


def _revision_cambios(args: argparse.Namespace) -> int:
    order = "spec revision cambios"
    try:
        found = spec_solver.changes(args.raiz, args.desde, args.hito)
    except (UsageError, spec_solver.ChangesError) as error:
        print(f"menairos {order}: error: {error}", file=sys.stderr)
        return 2
    extra = {
        "hito": found.milestone,
        "desde": found.since,
        "cambiados": list(found.changed),
        "fuera": list(found.outside),
    }
    if found.outside:
        refusal = ReviewRefused("cambios", found.problems)
        return _refused(order, refusal, args.json, extra)
    if args.json:
        data = {"ok": True, **extra, "motivo": None, "errores": []}
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    listed = ", ".join(found.changed) if found.changed else "ninguno"
    print(f"Solo cambiaron documentos de la especificación: {listed}.")
    return 0


# ── spec bucle ──────────────────────────────────────────────────────────────

_LOOP_REFUSALS = {
    "ajenos": "Hay cambios sin commit que no son del bucle: pregunta a Pedro.",
    "estado": "El bucle no está en ese paso.",
    "formato": "La revisión no cumple el formato: no se ha guardado nada.",
    "respuesta": "La respuesta del solucionador no vale.",
    "capa-1": "El arreglo deja la capa 1 en rojo: se ha deshecho y el bucle para.",
    "cambios": "El solucionador cambió lo que no podía: se ha deshecho y para.",
    "git": "git falló.",
    "codex": "Codex no está disponible.",
    "ruta": "La respuesta no viene del fichero que dio «siguiente» para este paso.",
    "respuestas": "Ninguna respuesta se pudo aplicar: no se ha cambiado nada.",
    "registro": "No se pueden registrar las respuestas: no se ha cambiado nada.",
}


def _loop_refused(
    order: str, reason: str, problems: Iterable[str], as_json: bool, stash: str | None
) -> int:
    listed = list(problems)
    if as_json:
        data = {"ok": False, "motivo": reason, "errores": listed, "guardado": stash}
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(f"menairos {order}: {_LOOP_REFUSALS[reason]}", file=sys.stderr)
        for problem in listed:
            print(f"  {problem}", file=sys.stderr)
        if stash:
            print(f"  Lo deshecho queda en git stash ({stash}).", file=sys.stderr)
    return 2 if reason in ("git", "codex") else 1


def _loop_retry(refusal: spec_loop_run.LoopRefused) -> int:
    """A refused answer of the solver, in JSON, with the encargo to try again (#191)."""
    data = {
        "ok": False,
        "motivo": refusal.reason,
        "errores": list(refusal.problems),
        "guardado": refusal.set_aside,
        "reintento": refusal.retry,
        "reintento_fichero": refusal.retry_file,
        "respuesta": refusal.answer_file,
    }
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 1


def _loop_run(order: str, args: argparse.Namespace, run: Any) -> int:
    """Run one order of the loop and say what it left, or why it stopped."""
    try:
        done = run()
    except (UsageError, StateError) as error:
        print(f"menairos {order}: error: {error}", file=sys.stderr)
        return 2
    except spec_loop_run.LoopRefused as refusal:
        if refusal.retry is not None and args.json:
            return _loop_retry(refusal)
        return _loop_refused(
            order, refusal.reason, refusal.problems, args.json, refusal.set_aside
        )
    except CodexUnavailable as error:
        problems = [f"{error}. Puedes revisar con Claude (el subagente revisor-spec)"]
        return _loop_refused(order, "codex", problems, args.json, None)
    except CodexReportInvalid as error:
        return _loop_refused(order, "formato", error.problems, args.json, None)
    except UnicodeDecodeError:
        print(f"menairos {order}: error: el fichero no está en UTF-8", file=sys.stderr)
        return 2
    except OSError as error:
        name = error.filename or "el fichero"
        print(f"menairos {order}: error: «{name}»: {error.strerror}", file=sys.stderr)
        return 2
    if isinstance(done, spec_loop_run.Action):
        return _print_action(done, args.json)
    if isinstance(done, spec_loop_run.Answered):
        return _print_answered(done, args.json)
    data = {
        "ok": True,
        "hito": done.milestone,
        "validacion": done.validation,
        "estado": done.state,
        "paso": done.step,
        "commit": done.commit,
        "evento": done.event,
        "cuentan": done.counting,
        "escaladas": list(done.escalated),
        "avisos": list(done.warnings),
        "motivo": None,
        "errores": [],
    }
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    following = done.step or done.state
    for warning in done.warnings:
        print(f"Aviso: {warning}")
    print(f"Validación V{done.validation}: {done.state}; ahora, {following}.")
    if done.event:
        print(f"Última revisión: {done.event} ({done.counting} que cuentan).")
    print(f"Commit: {done.commit}")
    return 0


def _print_answered(done: spec_loop_run.Answered, as_json: bool) -> int:
    if as_json:
        data = {
            "ok": True,
            "hito": done.milestone,
            "validacion": done.validation,
            "estado": done.state,
            "paso": done.step,
            "commit": done.commit,
            "aplicadas": [
                {"id": a.id, "tipo": a.kind, "antes": a.before, "decision": a.decision}
                for a in done.applied
            ],
            "rechazadas": [
                {"linea": r.line, "texto": r.shown, "motivo": r.why}
                for r in done.refused
            ],
            "desbloqueadas": list(done.unparked),
            "reabiertas": list(done.reopened),
            "avisos": list(done.noticed),
            "esperando": list(done.waiting),
            "registro": [
                {"id": e.id, "enlace": e.link, "tareas": list(e.tasks)}
                for e in done.recorded
            ],
            "aprobacion_anulada": done.withdrawn,
            "motivo": None,
            "errores": [],
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    print(
        f"Validación V{done.validation}: {len(done.applied)} respuesta(s) aplicada(s); "
        f"ahora, {done.step or done.state}."
    )
    for applied in done.applied:
        print(f"  {applied.id}: {applied.kind} (estaba «{applied.before}»)")
    for refused in done.refused:
        print(f"  No se aplicó · {refused}")
    for label, ids in (
        ("Desbloqueadas", done.unparked),
        ("Reabiertas", done.reopened),
        ("Avisos de lo que dependía de lo revocado", done.noticed),
        ("Siguen esperando a Pedro (B3 sin resolver)", done.waiting),
    ):
        if ids:
            print(f"{label}: {', '.join(ids)}.")
    for entry in done.recorded:
        tasks = ", ".join(entry.tasks) or "ninguna tarea"
        print(f"  {entry.id} → {entry.link} ({tasks})")
    if done.withdrawn:
        print("Se ha quitado la aprobación del hito: hay que aprobarlo otra vez.")
    print(f"Commit: {done.commit}")
    return 0


def _print_action(action: spec_loop_run.Action, as_json: bool) -> int:
    if as_json:
        data = {
            "ok": True,
            "hito": action.milestone,
            "accion": action.action,
            "validacion": action.validation,
            "estado": action.state,
            "vuelta": action.round,
            "revisor": action.reviewer,
            "encargo": action.brief,
            "encargo_fichero": action.brief_file,
            "respuesta": action.answer_file,
            "modelo": action.model,
            "avisos": list(action.warnings),
            "motivo": None,
            "errores": [],
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    for warning in action.warnings:
        print(f"Aviso: {warning}")
    print(f"Hito {action.milestone}: toca «{action.action}».")
    if action.round:
        print(f"Validación V{action.validation}, {action.round}.")
    if action.reviewer:
        print(f"Revisor: {action.reviewer}")
    if action.model:
        print(
            f"Modelo: {action.model['modelo']} · esfuerzo: {action.model['esfuerzo']}"
        )
    if action.brief_file:
        print(f"Encargo: {action.brief_file}")
        print(f"Respuesta: {action.answer_file}")
    if action.brief:
        print(f"\n{action.brief}", end="")
    return 0


def _loop_input(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def _loop_empezar(args: argparse.Namespace) -> int:
    return _loop_run(
        "spec bucle empezar",
        args,
        lambda: spec_loop_run.begin(args.raiz, args.hito, title=args.titulo),
    )


def _loop_siguiente(args: argparse.Namespace) -> int:
    return _loop_run(
        "spec bucle siguiente",
        args,
        lambda: spec_loop_run.deliver(
            args.raiz, spec_loop_run.next_action(args.raiz, args.hito)
        ),
    )


def _loop_revision(args: argparse.Namespace) -> int:
    return _loop_run(
        "spec bucle revision",
        args,
        lambda: spec_loop_run.save_review(
            args.raiz, args.hito, _loop_input(args.de), source=args.de
        ),
    )


def _loop_codex(args: argparse.Namespace) -> int:
    return _loop_run(
        "spec bucle codex",
        args,
        lambda: spec_loop_run.review_with_codex(args.raiz, args.hito),
    )


def _loop_solucion(args: argparse.Namespace) -> int:
    return _loop_run(
        "spec bucle solucion",
        args,
        lambda: spec_loop_run.record_answer(
            args.raiz, args.hito, _loop_input(args.de), source=args.de
        ),
    )


def _loop_responder(args: argparse.Namespace) -> int:
    return _loop_run(
        "spec bucle responder",
        args,
        lambda: spec_loop_run.respond(args.raiz, args.hito, _loop_input(args.de)),
    )


def _print_saved(saved: Saved, as_json: bool) -> None:
    if as_json:
        data = {
            "ok": True,
            "ronda": saved.round,
            "informe": saved.file,
            "nuevos": saved.added,
            "bloqueantes_abiertos": list(saved.open_blockers),
            "paradas_abiertas": list(saved.open_stops),
            "aprobacion_anulada": saved.withdrawn,
            "motivo": None,
            "errores": [],
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    print(f"Informe guardado en {saved.file} (ronda {saved.round}).")
    counts = " · ".join(f"{name} {count}" for name, count in saved.added.items())
    print(f"Hallazgos nuevos: {counts}.")
    if saved.open_blockers:
        print(f"Bloqueantes abiertos: {', '.join(saved.open_blockers)}.")
    else:
        print("Sin bloqueantes abiertos en esta ronda.")
    if saved.open_stops:
        print(f"Paradas sin responder: {', '.join(saved.open_stops)}.")
    if saved.withdrawn:
        print(
            f"La aprobación anterior del hito {saved.milestone} queda anulada. "
            f"Anotado en {spec_state.STATE_FILE}: falta su commit."
        )


def _spec_aprobar(args: argparse.Namespace) -> int:
    order = "spec aprobar"
    try:
        approval = spec_review_rounds.approve(args.raiz, args.hito)
    except (UsageError, StateError) as error:
        print(f"menairos {order}: error: {error}", file=sys.stderr)
        return 2
    except ReviewRefused as refusal:
        if args.json:
            data = {"ok": False, "motivo": refusal.reason, "errores": refusal.problems}
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print(f"menairos {order}: todavía no se puede aprobar.", file=sys.stderr)
            for problem in refusal.problems:
                print(f"  {problem}", file=sys.stderr)
        return 1
    if args.json:
        data = {
            "ok": True,
            "hito": approval.milestone,
            "aprobada": approval.day,
            "nueva": approval.new,
            "fusionados": list(approval.merged),
            "avisos": approval.warnings,
            "errores": [],
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    if approval.new:
        print(
            f"Hito {approval.milestone} aprobado ({approval.day}). Anotado en "
            f"{spec_state.STATE_FILE}: falta su commit."
        )
    else:
        print(
            f"El hito {approval.milestone} ya estaba aprobado ({approval.day}): "
            "no cambia nada."
        )
    if approval.merged:
        file = spec_changes.changes_file(approval.milestone)
        print(
            f"Fusionados en producto.md y diseno.md ({len(approval.merged)}): "
            f"{', '.join(approval.merged)}, desde {file}: faltan sus commits."
        )
    for warning in approval.warnings:
        print(f"  Aviso {warning}")
    return 0


# ── spec siguiente ──────────────────────────────────────────────────────────


def _spec_siguiente(args: argparse.Namespace) -> int:
    order = "spec siguiente"
    try:
        found = spec_next.open_next(args.raiz, args.hito)
    except UsageError as error:
        print(f"menairos {order}: error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(_next_json(found), ensure_ascii=False, indent=2))
        return 0 if found.ok else 1
    if not found.ok:
        print(f"menairos {order}: todavía no se puede.", file=sys.stderr)
        for message in found.errors:
            print(f"  {message}", file=sys.stderr)
        return 1
    assert found.state is not None
    _print_next(found, found.state)
    return 0


def _next_json(found: spec_next.Next) -> dict[str, object]:
    return {
        "ok": found.ok,
        "hito": found.milestone,
        "siguiente": found.following,
        "version": found.version or None,
        "estado_creado": found.state_created,
        "cambiado": found.changed,
        "ficheros": list(found.files),
        "preparacion": list(found.preparation),
        "cambios": None
        if found.state is None
        or found.following is None
        or not found.state.uses_diff(found.following)
        else spec_changes.changes_file(found.following),
        "corregir": list(found.to_fix),
        "fallos": list(found.failures),
        "fase_actual": None if found.state is None else found.state.current,
        "avisos": list(found.warnings),
        "errores": list(found.errors),
    }


def _print_next(found: spec_next.Next, state: State) -> None:
    print(
        f"spec siguiente · hito {found.following}, tras el cierre del hito "
        f"{found.milestone} (versión {found.version})"
    )
    if found.state_created:
        print(
            f"\nNo había {spec_state.STATE_FILE}: creado, con las ocho fases "
            f"«{spec_state.BEFORE_STATE}»."
        )
    if found.opened:
        print(f"Fase 7 · {_phase_name(7)} reabierta; la 8 queda a revisar.")
    elif found.changed:
        print(
            f"\nEl hito {found.following} ya se estaba especificando: se completa lo "
            "que faltaba, sin reabrir ninguna fase."
        )
    else:
        print(f"\nEl hito {found.following} ya estaba abierto: no cambia nada.")
    for name in found.files:
        print(f"Creado {name}.")
    if found.preparation:
        print(
            f"\nPreparación del hito {found.following} ({len(found.preparation)}): "
            f"{', '.join(found.preparation)}. /crear-spec --siguiente los lee."
        )
    if found.to_fix:
        print(
            f"\nDecisiones «corregir» del informe ({len(found.to_fix)}): "
            f"{', '.join(found.to_fix)}. La fase 8 las enseña a Pedro."
        )
    for warning in found.warnings:
        print(f"\nAviso: {warning}.")
    print(f"\n{_next_phase(state)}")
    print("No hace commits: los hace /crear-spec.")


# ── spec secretos ───────────────────────────────────────────────────────────


def _spec_secretos(args: argparse.Namespace) -> int:
    state: State | None = None
    target = args.ruta
    try:
        if args.anotar:
            state = spec_state.read(args.raiz)
            if state.mvp is None:
                raise StateError(
                    "el proyecto no está en modo MVP: no hay «mvp» que anotar"
                )
            target = _anotar_target(state.mvp, target, args.raiz)
        result = spec_secrets.scan(target if target is not None else Path("."))
        before = None if state is None or state.mvp is None else state.mvp.scan
        if state is not None and before != result.state:
            spec_state.write(args.raiz, spec_state.with_scan(state, result.state))
    except (spec_secrets.UsageError, StateError) as error:
        print(f"menairos spec secretos: error: {error}", file=sys.stderr)
        return 2
    noted = (before, result.state) if args.anotar else None
    if args.json:
        print(json.dumps(_scan_json(result, noted), ensure_ascii=False, indent=2))
    else:
        _print_scan_result(result, sys.stdout, noted)
    return 0 if result.state == spec_state.CLEAN else 1


def _anotar_target(mvp: spec_state.Mvp, given: Path | None, root: Path) -> Path:
    """The repo that ``--anotar`` scans: the MVP of the state, never another one.

    A result written for any other repo could unlock a public publication that the
    MVP does not deserve. If the origin cannot be rebuilt (another user's folder)
    the path has to be given; if it can and exists, ``given`` has to be it.
    """
    try:
        known: Path | None = spec_state.mvp_path(
            mvp, root, core.default_system().home()
        )
    except StateError:
        if given is None:
            raise
        known = None
    if given is None:
        assert known is not None
        return known
    if known is not None and known.is_dir() and known.resolve() != given.resolve():
        raise StateError(
            f"«{given}» no es el MVP del estado ({mvp.origin}): --anotar solo anota el "
            "resultado del MVP de su proyecto"
        )
    return given


def _scan_json(
    result: spec_secrets.Scan, noted: tuple[str | None, str] | None = None
) -> dict[str, object]:
    return {
        "ok": result.state == spec_state.CLEAN,
        "resultado": result.state,
        "ruta": str(result.root),
        "gitleaks": result.program,
        "commits": result.commits,
        "hallazgos": [
            {
                "regla": leak.rule,
                "fichero": leak.file,
                "linea": leak.line,
                "commit": leak.commit,
            }
            for leak in result.leaks
        ],
        "avisos": list(result.warnings),
        "anotado": None
        if noted is None
        else {"antes": noted[0], "despues": noted[1], "cambia": noted[0] != noted[1]},
    }


def _print_scan_result(
    result: spec_secrets.Scan,
    out: TextIO,
    noted: tuple[str | None, str] | None = None,
) -> None:
    print(
        f"spec secretos · {result.root} · {result.commits} commits, todas las ramas",
        file=out,
    )
    for warning in result.warnings:
        print(f"Aviso: {warning}", file=out)
    if result.clean:
        if result.program is None:
            print("\nSin commits: no hay historia que escanear.", file=out)
        elif result.unreliable:
            print(
                f"\nSin hallazgos (gitleaks: {result.program}), pero el resultado no "
                "es fiable: queda «no_comprobado», y para publicar en abierto hace "
                "falta «limpio».",
                file=out,
            )
        else:
            print(f"\nSin hallazgos (gitleaks: {result.program}).", file=out)
    else:
        print(f"\nHallazgos ({len(result.leaks)}):", file=out)
        for leak in result.leaks:
            line = f"  {leak.rule}  {leak.file}:{leak.line}  commit {leak.commit}"
            print(line, file=out)
        print(
            "\nBorrar el fichero no quita la clave de la historia: si el resultado va "
            "a ser público, hay que reescribir la historia o empezar un repo nuevo, y "
            "revocar la clave.",
            file=out,
        )
    if noted is not None:
        _print_noted(*noted, out)


def _print_noted(before: str | None, after: str, out: TextIO) -> None:
    if before == after:
        print(f"\nmvp.secretos ya decía «{after}»: el estado no cambia.", file=out)
        return
    print(
        f"\nAnotado en {spec_state.STATE_FILE}: mvp.secretos = «{after}» "
        f"(antes: «{before}»).",
        file=out,
    )
    print(
        "Propón a Pedro este commit (no lo hago yo):\n"
        f"  git add -- {spec_state.STATE_FILE} && "
        f'git commit -m "docs: gitleaks del MVP, secretos = {after}"',
        file=out,
    )


# ── spec estado y spec fase ─────────────────────────────────────────────────


def _spec_nuevo(args: argparse.Namespace) -> int:
    problem = _nuevo_usage(args)
    if problem:
        print(f"menairos spec nuevo: error: {problem}", file=sys.stderr)
        return 2
    parent = args.en if args.en is not None else Path(".")
    try:
        if args.mvp is None:
            created = spec_new.create(args.nombre, parent, repo=args.repo)
        else:
            created = spec_new.from_mvp(
                args.mvp,
                args.nombre,
                parent,
                evolve=args.evolucionar,
                check_history=not args.sin_secretos,
                repo=args.repo,
            )
    except spec_new.UsageError as error:
        print(f"menairos spec nuevo: error: {error}", file=sys.stderr)
        return 2
    except spec_new.IncompleteError as error:
        print(f"menairos spec nuevo: error: {error}", file=sys.stderr)
        return 1
    folder = created.folder.resolve()
    if args.mvp is None:
        print(f"Creada la especificación «{args.nombre}» en {folder}")
        print(f"  git init (main), {len(created.files)} ficheros y el primer commit.")
    elif args.evolucionar:
        print(f"Añadido el esqueleto de la especificación al repo del MVP, {folder}")
        print(f"  {len(created.files)} ficheros y un commit en su rama actual.")
    else:
        print(f"Creada la especificación desde el MVP {args.mvp} en {folder}")
        print(f"  git init (main), {len(created.files)} ficheros y el primer commit.")
    if created.scan is not None:
        _print_scan_line(created.scan)
    elif args.mvp is not None:
        print("  gitleaks: sin comprobar (--sin-secretos).")
    if args.mvp is not None:
        print(
            "  docs/inventario-mvp.md está por rellenar: lo hace el subagente "
            "inventario-mvp, desde /crear-spec."
        )
    print(f"\nSigue: entra en la carpeta (cd {folder}) y lanza /crear-spec.")
    return 0


def _nuevo_usage(args: argparse.Namespace) -> str | None:
    """What is wrong with the arguments of ``spec nuevo``, if anything."""
    if args.mvp is None:
        for flag, used in (
            ("--evolucionar", args.evolucionar),
            ("--sin-secretos", args.sin_secretos),
        ):
            if used:
                return f"{flag} solo va con --mvp"
        if args.nombre is None:
            return "falta NOMBRE: el nombre del proyecto y de su carpeta"
        return None
    if args.evolucionar and args.en is not None:
        return "--en no va con --evolucionar: el esqueleto va dentro del repo del MVP"
    if args.nombre is None and not args.evolucionar:
        return "falta NOMBRE: la carpeta nueva de la especificación"
    return None


def _print_scan_line(scan: spec_secrets.Scan) -> None:
    if scan.commits == 0:
        print("  gitleaks: el MVP no tiene commits, no hay historia que escanear.")
    elif scan.clean and scan.unreliable:
        print(
            f"  gitleaks: sin hallazgos en {scan.commits} commits, pero el resultado "
            "no es fiable: queda «no_comprobado» (y para publicar en abierto hace "
            "falta «limpio»; spec secretos --anotar lo vuelve a comprobar)."
        )
    elif scan.clean:
        print(
            f"  gitleaks: sin hallazgos en toda la historia ({scan.commits} commits)."
        )
    else:
        print(
            f"  gitleaks: {len(scan.leaks)} hallazgo(s) en la historia (spec secretos "
            "los lista): hay que limpiarla antes de hacerlo público."
        )
    for warning in scan.warnings:
        print(f"  Aviso: {warning}")


def _phase_name(number: int) -> str:
    return spec_state.NAMES[number]


def _spec_estado(args: argparse.Namespace) -> int:
    try:
        state = spec_state.read(args.raiz)
    except StateError as error:
        print(f"menairos spec estado: error: {error}", file=sys.stderr)
        return 2
    milestone = _marked_milestone(args.raiz, state)
    if args.json:
        data = _state_json(state, milestone)
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        _print_state(state, sys.stdout, milestone)
    return 0


def _tiempo_presentar(args: argparse.Namespace) -> int:
    return _tiempo(args, "presentar")


def _tiempo_responder(args: argparse.Namespace) -> int:
    return _tiempo(args, "responder")


def _tiempo(args: argparse.Namespace, action: str) -> int:
    """``spec tiempo presentar`` and ``responder``: note one mark, and say it."""
    name = f"spec tiempo {action}"
    try:
        milestone = _time_milestone(args)
    except UsageError as error:
        print(f"menairos {name}: error: {error}", file=sys.stderr)
        return 2
    try:
        if action == "presentar":
            ledger, new = spec_metrics.present(
                args.raiz, milestone, spec_metrics.CREATE, args.bloque
            )
        else:
            ledger = spec_metrics.answered(
                args.raiz, milestone, spec_metrics.CREATE, args.bloque
            )
            new = True
    except (UsageError, StateError, spec_metrics.MetricsError) as error:
        print(f"menairos {name}: error: {error}", file=sys.stderr)
        return 2
    except spec_metrics.MetricsRefused as refusal:
        _print_time(args, name, milestone, None, False, str(refusal))
        return 1
    _print_time(args, name, milestone, ledger, new, None)
    return 0


def _time_milestone(args: argparse.Namespace) -> int:
    """The milestone being specified, unless ``--hito`` says another."""
    if args.hito is not None:
        return args.hito
    try:
        return spec_state.read(args.raiz).specifying
    except StateError:
        return latest_milestone(args.raiz)


def _print_time(
    args: argparse.Namespace,
    name: str,
    milestone: int,
    ledger: spec_metrics.Ledger | None,
    new: bool,
    problem: str | None,
) -> None:
    minutes = None if ledger is None else ledger.minutes
    if args.json:
        data = {
            "ok": problem is None,
            "hito": milestone,
            "bloque": args.bloque,
            "nuevo": new,
            "minutos": minutes,
            "motivo": None if problem is None else "sin-presentar",
            "errores": [] if problem is None else [problem],
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif problem is not None:
        print(f"menairos {name}: {problem}", file=sys.stderr)
    elif args.accion == "presentar":
        done = "anotado" if new else "ya estaba presentado: no se abre otro tramo"
        print(f"Bloque «{args.bloque}» del hito {milestone}: {done}.")
    else:
        total = "sin dato" if minutes is None else f"{minutes} min"
        print(
            f"Bloque «{args.bloque}» del hito {milestone}: respuesta anotada. "
            f"Tiempo de Pedro hasta ahora: {total}."
        )


def _marked_milestone(root: Path, state: State) -> int | None:
    """The milestone whose marks ``spec estado`` shows: the last one specified."""
    try:
        return latest_milestone(root)
    except UsageError:
        return max(state.marks, default=None)


def _state_json(state: State, milestone: int | None = None) -> dict[str, object]:
    def phase(number: int) -> dict[str, object]:
        item = state.phases[number]
        return {
            "fase": number,
            "nombre": _phase_name(number),
            "estado": item.state,
            "resumen": item.summary,
            "por": list(item.because),
            "resumen_previo": item.previous_summary,
            "motivo": item.reason,
        }

    current = state.current
    return {
        "fase_actual": current,
        "nombre": None if current == spec_state.DONE else _phase_name(current),
        "completa": current == spec_state.DONE
        and not state.numbers(spec_state.TO_REVIEW),
        "cerradas": list(state.numbers(spec_state.CLOSED)),
        "a_revisar": list(state.numbers(spec_state.TO_REVIEW)),
        "fases": [phase(n) for n in sorted(state.phases)],
        "mvp": None
        if state.mvp is None
        else {
            "origen": state.mvp.origin,
            "destino": state.mvp.target,
            "secretos": state.mvp.scan,
        },
        "hito_actual": state.milestone,
        "cambios": spec_changes.changes_file(state.specifying)
        if state.uses_diff(state.specifying)
        else None,
        "hito": milestone,
        "aprobada": _mark(state, milestone).approved or None,
        "publicada": _mark(state, milestone).published or None,
    }


def _mark(state: State, milestone: int | None) -> spec_state.Mark:
    return spec_state.Mark() if milestone is None else state.mark(milestone)


_TARGETS = {
    spec_state.EVOLVE: "evoluciona ese repo",
    spec_state.NEW: "empieza un repo nuevo",
}
_SCAN_STATES = {
    spec_state.CLEAN: "sin hallazgos en la historia",
    spec_state.WITH_FINDINGS: "hay claves en la historia",
    spec_state.NOT_CHECKED: "sin comprobar",
}


def _print_state(state: State, out: TextIO, milestone: int | None) -> None:
    current = state.current
    print("spec estado · /crear-spec", file=out)
    if state.milestone is not None:
        print(f"\nEspecificando el hito {state.milestone}.", file=out)
    if state.mvp is not None:
        print(
            f"\nModo MVP: {state.mvp.origin} · se {_TARGETS[state.mvp.target]} · "
            f"gitleaks: {_SCAN_STATES[state.mvp.scan]}",
            file=out,
        )
    if current == spec_state.DONE:
        print("\nFase actual: ninguna, las ocho están cerradas.", file=out)
    else:
        print(f"\nFase actual: {current} · {_phase_name(current)}", file=out)
        previous = state.phases[current].previous_summary
        if state.phases[current].state == spec_state.PENDING and previous:
            note = state.phases[current].reason
            print(f"  reabierta ({note or 'sin motivo'}); antes: {previous}", file=out)
    for title, kind in (
        ("Cerradas", spec_state.CLOSED),
        ("A revisar", spec_state.TO_REVIEW),
    ):
        numbers = state.numbers(kind)
        if not numbers:
            continue
        print(f"\n{title} ({len(numbers)}):", file=out)
        for number in numbers:
            item = state.phases[number]
            because = ""
            if item.because:
                because = f"  [por la fase {', '.join(str(n) for n in item.because)}]"
            print(
                f"  {number} · {_phase_name(number)}: {item.summary}{because}", file=out
            )
    pending = [n for n in state.numbers(spec_state.PENDING) if n != current]
    if pending:
        print(f"\nPendientes: {', '.join(str(n) for n in pending)}.", file=out)
    mark = _mark(state, milestone)
    approved = f"sí ({mark.approved})" if mark.approved else "no"
    published = f"sí ({mark.published})" if mark.published else "no"
    which = "" if milestone is None else f"Hito {milestone} · "
    print(f"\n{which}Aprobada: {approved} · Publicada: {published}.", file=out)


def _fase_cerrar(args: argparse.Namespace) -> int:
    try:
        state = spec_state.read(args.raiz)
        number = args.numero
        if state.phases[number].state == spec_state.CLOSED:
            print(f"La fase {number} ya está cerrada: no cambia nada.")
            return 0
        closed = spec_state.close(
            state, number, args.resumen, _touched(args.raiz, state)
        )
        problems = spec_phases.check_phase(args.raiz, number, state.specifying)
        if problems:
            print(
                f"La fase {number} · {_phase_name(number)} no se puede cerrar todavía "
                f"({len(problems)}):",
                file=sys.stderr,
            )
            for problem in problems:
                print(f"  {problem}", file=sys.stderr)
            return 1
        spec_state.write(args.raiz, closed)
    except StateError as error:
        print(f"menairos spec fase cerrar: error: {error}", file=sys.stderr)
        return 2
    print(f"Fase {number} · {_phase_name(number)} cerrada.")
    marked = [
        n
        for n in spec_state.dependents(number)
        if closed.phases[n].state == spec_state.TO_REVIEW
        and state.phases[n].state == spec_state.CLOSED
    ]
    if marked:
        print(
            "A revisar, porque el diff toca sus secciones: "
            f"{', '.join(str(n) for n in marked)}."
        )
    print(_next_phase(closed))
    return 0


def _touched(root: Path, state: State) -> frozenset[int] | None:
    """The phases the diff of the milestone being specified touches, or ``None`` if
    it has no diff (every dependent goes to review, as before the H2)."""
    if not state.uses_diff(state.specifying):
        return None
    return spec_phases.touched_phases(root, state.specifying)


def _next_phase(state: State) -> str:
    current = state.current
    if current == spec_state.DONE:
        return "Las ocho fases están cerradas."
    verb = (
        "A revisar" if state.phases[current].state == spec_state.TO_REVIEW else "Sigue"
    )
    return f"{verb} la fase {current} · {_phase_name(current)}."


def _create_changes(root: Path, state: State) -> str | None:
    """The diff of the milestone being specified, written if it uses one and it is
    missing; ``None`` if nothing was written."""
    if not state.uses_diff(state.specifying):
        return None
    config = load_required(root, CONFIG_FILE, "menairos")
    return spec_changes.create(root, config, state.specifying, date.today())


def _fase_reabrir(args: argparse.Namespace) -> int:
    try:
        state = spec_state.read(args.raiz)
        reopened = spec_state.reopen(
            state, args.numero, args.motivo, _touched(args.raiz, state)
        )
        created = _create_changes(args.raiz, state)
        spec_state.write(args.raiz, reopened)
    except (StateError, UsageError, spec_changes.ChangesError) as error:
        print(f"menairos spec fase reabrir: error: {error}", file=sys.stderr)
        return 2
    number = args.numero
    print(f"Fase {number} · {_phase_name(number)} reabierta.")
    if state.uses_diff(state.specifying):
        file = spec_changes.changes_file(state.specifying)
        print(
            f"El hito {state.specifying} escribe sus cambios a producto.md y "
            f"diseno.md en {file}" + (": creado." if created else ".")
        )
    for milestone, mark in sorted(state.marks.items()):
        if mark.approved and not reopened.mark(milestone).approved:
            print(f"La aprobación del hito {milestone} queda anulada.")
    marked = [
        n
        for n in spec_state.dependents(number)
        if reopened.phases[n].state == spec_state.TO_REVIEW
    ]
    if marked:
        print(f"A revisar: {', '.join(str(n) for n in marked)}.")
    return 0


# ── entorno ─────────────────────────────────────────────────────────────────


def _entorno(args: argparse.Namespace) -> int:
    def notify(message: str) -> None:
        print(message, file=sys.stderr, flush=True)

    try:
        if args.capa == environment.CHECKS:
            if args.ref is not None:
                raise environment.UsageError(
                    "--ref solo la usa la capa actions, no las comprobaciones"
                )
            report = environment.run_checks(args.raiz, notify=notify)
        else:
            report = environment.run_environment(
                args.raiz,
                args.capa,
                check_only=args.comprobar,
                notify=notify,
                ref=args.ref,
            )
    except environment.UsageError as error:
        print(f"menairos entorno: error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(_environment_json(report), ensure_ascii=False, indent=2))
    else:
        _print_environment(report, sys.stdout)
    return 0 if report.ok else 1


def _environment_json(report: environment.Report) -> dict[str, object]:
    def step(item: environment.Step) -> dict[str, object]:
        return {
            "paso": item.name,
            "estado": item.state,
            "detalle": item.detail,
            "orden": item.order,
            "verificable": item.verifiable,
            "avisos": item.warnings,
            **item.lists,
        }

    return {
        "ok": report.ok,
        "comprobar": report.check_only,
        "raiz": str(report.root),
        "capas": [
            {
                "capa": layer.name,
                "pasos": [step(s) for s in layer.steps],
                "sin_ejecutar": layer.not_run,
            }
            for layer in report.layers
        ],
    }


def _print_environment(report: environment.Report, out: TextIO) -> None:
    print(f"menairos entorno · {report.root}", file=out)
    if report.check_only:
        print("Solo se comprueba: no se escribe nada.", file=out)
    for layer in report.layers:
        print(f"\nCapa {layer.name}", file=out)
        for item in layer.steps:
            print(
                f"  {item.state:<7}{item.name + ' ':<18}{item.detail}".rstrip(),
                file=out,
            )
            for name, values in item.lists.items():
                print(f"{'':9}{name.replace('_', ' ')}:", file=out)
                for value in values:
                    print(f"{'':11}{value}", file=out)
            if item.order:
                print(f"{'':9}orden: {item.order}", file=out)
            for warning in item.warnings:
                print(f"{'':9}aviso: {warning}", file=out)
        if layer.not_run:
            print(f"  Sin ejecutar: {', '.join(layer.not_run)}.", file=out)
    steps = [step for step in report.steps() if step.verifiable]
    yours = sum(1 for step in report.steps() if not step.verifiable)
    counts = [
        _count(sum(1 for s in steps if s.state == state), state, plural, "")
        for state, plural in (("manual", "manuales"), ("error", "errores"))
    ]
    counts = [c for c in counts if c]
    result = " y ".join(counts) if counts else "todo en verde"
    if yours:
        only = _count(yours, "paso", "pasos", "")
        result += f"; {only} que solo puedes comprobar tú"
    print(f"\nResultado: {result}.", file=out)


# ── informe ─────────────────────────────────────────────────────────────────


def _informe(args: argparse.Namespace) -> int:
    chosen = [
        name
        for name in ("comprobacion", "recoger", "datos", "aplicar_marcas")
        if getattr(args, name) is not None
    ] + (["capturas"] if args.capturas else [])
    if len(chosen) > 1:
        shown = " y ".join(f"--{name.replace('_', '-')}" for name in chosen)
        print(f"menairos informe: error: {shown} no van juntas", file=sys.stderr)
        return 2
    if args.comprobacion is not None:
        return _informe_check(args)
    if args.capturas:
        return _informe_captures(args)
    if args.recoger is not None:
        return _informe_collect(args)
    if args.aplicar_marcas is not None:
        return _informe_marks(args)
    try:
        data = None
        if args.datos is not None:
            data = closing_data.read(
                args.datos, milestone_status.project_repo(args.raiz), args.numero
            )
        report = build_report(args.raiz, args.numero, data=data)
    except closing_data.BadData as error:
        print(f"menairos informe: error: {error}", file=sys.stderr)
        return 2
    except UsageError as error:
        print(f"menairos informe: error: {error}", file=sys.stderr)
        return 2
    written = None
    correction = None
    if report.ok:
        try:
            written = write_report(args.raiz, report)
            if args.datos is not None:
                correction = write_correction(args.raiz, report)
        except (UsageError, ValueError) as error:
            print(
                f"menairos informe: error: no se puede escribir el N.1: {error}",
                file=sys.stderr,
            )
            return 2
        except OSError as error:
            reason = error.strerror or str(error)
            print(
                f"menairos informe: error: no se puede escribir el informe: {reason}",
                file=sys.stderr,
            )
            return 2
    if args.json:
        print(
            json.dumps(
                _milestone_report_json(report, written)
                | ({} if args.datos is None else {"n1": _n1_json(correction)}),
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        _print_milestone_report(report, written, sys.stdout)
    return 0 if report.ok and not report.failed else 1


def _informe_marks(args: argparse.Namespace) -> int:
    try:
        raw = json.loads(args.aplicar_marcas.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as error:
        print(
            f"menairos informe: error: no se puede leer «{args.aplicar_marcas}»: "
            f"{error}",
            file=sys.stderr,
        )
        return 2
    body = raw.get("cuerpo") if isinstance(raw, dict) else None
    if not isinstance(body, str):
        print(
            f"menairos informe: error: «{args.aplicar_marcas}» no tiene «cuerpo»",
            file=sys.stderr,
        )
        return 2
    try:
        # A project in manual mode closes by the path of the H0: no N.1 YAML (T-19).
        config = apply_defaults(
            "menairos", load_required(args.raiz, CONFIG_FILE, "menairos")
        )
        applied = closing_marks.apply_marks(
            args.raiz,
            args.numero,
            body,
            correction=automatic_in_actions(config),
        )
    except closing_marks.MarksError as error:
        data = {"ok": False, "motivos": list(error.problems)}
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            print("No se aplica ninguna marca:", file=sys.stderr)
            for problem in error.problems:
                print(f"- {problem}", file=sys.stderr)
        return 1
    except (UsageError, ValueError) as error:
        print(f"menairos informe: error: {error}", file=sys.stderr)
        return 2
    except OSError as error:
        reason = error.strerror or str(error)
        print(
            f"menairos informe: error: no se puede escribir: {reason}", file=sys.stderr
        )
        return 2
    data = {
        "ok": True,
        "comprobaciones": {
            ident: {
                "resultado": r.result,
                "siguiente": r.next_milestone,
                "pedro": r.by_pedro,
            }
            for ident, r in applied.checks.items()
        },
        "aceptados": list(applied.accepted),
        "rechazados": list(applied.rejected),
        "informe": str(applied.report),
        "menairos_toml": None if applied.config is None else str(applied.config),
        "n1": _n1_json(applied.correction),
    }
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        marks = ", ".join(applied.checks) or "ninguna comprobación"
        accepted = ", ".join(applied.accepted) or "ninguno"
        print(f"Marcas aplicadas: {marks}; ajustes aceptados: {accepted}.")
    return 0


def _n1_json(path: Path | None) -> str | None:
    """The YAML of the N.1 if it was written (it is deleted with no failure)."""
    return str(path) if path is not None and path.is_file() else None


def _informe_collect(args: argparse.Namespace) -> int:
    root = args.raiz
    try:
        config = apply_defaults(
            "menairos", load_required(root, CONFIG_FILE, "menairos")
        )
        tasks = load_required(
            root, f"docs/specs/hito-{args.numero}.tareas.yaml", "tareas"
        )["tareas"]
        pairs = [(task["id"], task["rama"]) for task in tasks]
        data = closing_data.collect(
            GitHub(read_only=True), config["proyecto"]["repo"], args.numero, pairs
        )
        path = closing_data.write(args.recoger, data)
    except UsageError as error:
        print(f"menairos informe: error: {error}", file=sys.stderr)
        return 2
    except GitHubError as error:
        print(f"menairos informe: error: GitHub: {error.message}", file=sys.stderr)
        return 2
    except ForbiddenRequest as error:
        message = f"la CLI rechazó una petición antes de enviarla: {error}"
        print(f"menairos informe: error: {message}", file=sys.stderr)
        return 2
    except OSError as error:
        reason = error.strerror or str(error)
        print(
            f"menairos informe: error: no se pueden guardar los datos: {reason}",
            file=sys.stderr,
        )
        return 2
    sessions = len(data.consumption.sessions)
    print(f"Datos del hito {args.numero} guardados en {path}: {sessions} sesiones.")
    return 0


def _informe_captures(args: argparse.Namespace) -> int:
    """``informe N --capturas``: 0 with or without captures, 2 if it cannot run."""
    root = Path(os.path.normpath(args.raiz))
    try:
        config = apply_defaults(
            "menairos", load_required(root, CONFIG_FILE, "menairos")
        )
    except UsageError as error:
        print(f"menairos informe: error: {error}", file=sys.stderr)
        return 2
    shots = closing_captures.take(root, args.numero, config)
    if args.json:
        print(
            json.dumps(
                {"capturas": _captures_json(shots, args.numero)},
                ensure_ascii=False,
                indent=2,
            )
        )
    elif shots is None:
        print("No es un proyecto web: no hay capturas.")
    elif shots.accepted:
        where = closing_captures.folder(args.numero)
        print(
            f"{len(shots.accepted)} capturas en {where}/: {', '.join(shots.accepted)}"
        )
    else:
        print(f"Sin capturas: {shots.why()}.")
    if shots is not None and not args.json:
        for rejected in shots.rejected:
            print(f"Rechazada {rejected.text()}.")
    return 0


def _captures_json(
    shots: closing_captures.Outcome | None, milestone: int
) -> dict[str, object] | None:
    if shots is None:
        return None
    return {
        "estado": shots.state,
        "orden": shots.command,
        "nota": shots.note,
        "carpeta": closing_captures.folder(milestone),
        "aceptadas": list(shots.accepted),
        "rechazadas": [
            {"nombre": r.name, "motivo": r.reason, "texto": r.text()}
            for r in shots.rejected
        ],
    }


def _informe_check(args: argparse.Namespace) -> int:
    try:
        check, path = run_check(args.raiz, args.numero, args.comprobacion)
    except UsageError as error:
        print(f"menairos informe: error: {error}", file=sys.stderr)
        return 2
    except OSError as error:
        reason = error.strerror or str(error)
        print(
            f"menairos informe: error: no se puede guardar el resultado: {reason}",
            file=sys.stderr,
        )
        return 2
    data = {
        "id": check.id,
        "resultado": check.result,
        "nota": check.note,
        "orden": check.command,
        "fichero": str(path),
    }
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        note = f": {check.note}" if check.note else ""
        print(f"{check.id}: {check.result}{note} (guardado en {path})")
    return 0 if check.passed else 1


def _milestone_report_json(
    report: MilestoneReport, written: Path | None
) -> dict[str, object]:
    return {
        "ok": report.ok and not report.failed,
        "informe": report.file if written else None,
        "errores": [
            {
                "codigo": f.code,
                "mensaje": f.message,
                "fichero": f.file,
                "ruta": f.path,
            }
            for f in report.errors
        ],
        "decisiones": {
            "total": report.decisions.total,
            "pedro": report.decisions.by_pedro,
            "agente": report.decisions.by_agent,
            "marcadas": [d.id for d in report.decisions.marked],
        },
        "comprobaciones": [
            {
                "linea": c.line,
                "tipo": "✅" if c.automatic else "👁",
                "texto": c.text,
                "orden": c.command,
                "pasa": c.passed,
                "nota": c.note,
                "id": c.id,
                "resultado": c.result,
            }
            for c in report.checks
        ],
        "metricas": {
            "tareas": [
                {
                    "tarea": t.task,
                    "rama": t.branch,
                    "prs": [
                        {
                            "numero": p.number,
                            "url": p.url,
                            "estado": p.state,
                            "tiempo": p.elapsed,
                            "plan_aprobado": p.plan_approved,
                            "n3": p.n3,
                            "rondas": p.changes_requested,
                            "ajustes": p.adjusted,
                        }
                        for p in t.pulls
                    ],
                }
                for t in report.metrics.tasks
            ],
            "descartados": report.metrics.ignored,
        },
        "desviaciones": [
            {"tarea": b.task, "rotulo": b.label, "lineas": list(b.lines)}
            for b in report.annex
        ],
        "modulos": [
            {"nombre": m.name, "estado": m.state, "disparador": m.trigger}
            for m in report.modules
        ],
        "capturas": _captures_json(report.captures, report.milestone),
    }


def _print_milestone_report(
    report: MilestoneReport, written: Path | None, out: TextIO
) -> None:
    """A summary without the texts of the report (they are in its file)."""
    print(f"menairos informe · hito {report.milestone}\n", file=out)
    if report.ok:
        automatic = [c for c in report.checks if c.automatic]
        pulls = [p for t in report.metrics.tasks for p in t.pulls]
        rows = (
            ("Informe", report.file if written else "no se escribió"),
            (
                "Decisiones",
                f"{len(report.decisions.marked)} marcadas de {report.decisions.total} "
                f"({report.decisions.by_pedro} de Pedro, "
                f"{report.decisions.by_agent} del agente)",
            ),
            (
                "Comprobaciones",
                f"{len(automatic) - len(report.failed)} de {len(automatic)} ✅ pasan; "
                f"{len(report.checks) - len(automatic)} 👁 son de Pedro",
            ),
            (
                "Métricas",
                f"{len(report.metrics.tasks)} tareas, {len(pulls)} PR "
                f"(descartados por autor o rama: {report.metrics.ignored})",
            ),
            ("Desviaciones", f"{len(report.annex)} bloques del anexo"),
        )
        for name, value in rows:
            print(f"  {name:<16}{value}", file=out)
    if report.failed:
        print(f"\nNo pasan ({len(report.failed)}):", file=out)
        for check in report.failed:
            print(f"  línea {check.line}: {check.command}", file=out)
            print(f"       {check.note}", file=out)
    if report.errors:
        print(f"\nErrores ({len(report.errors)}):", file=out)
        for finding in report.errors:
            print(
                f"  {finding.code}  {finding.file}  {finding.path}".rstrip(), file=out
            )
            print(f"       {finding.message}", file=out)
    if not report.ok:
        result = "no se escribió el informe"
    elif report.failed:
        result = (
            "informe escrito; arregla las ✅ que no pasan "
            "antes de abrir el PR de cierre"
        )
    else:
        result = "informe escrito"
    print(f"\nResultado: {result}.", file=out)


# ── contexto ────────────────────────────────────────────────────────────────


def _contexto(args: argparse.Namespace) -> int:
    try:
        context = build_context(args.raiz, args.numero, mode=args.modo)
    except UsageError as error:
        print(f"menairos contexto: error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(_context_json(context), ensure_ascii=False, indent=2))
    else:
        _print_context(context, args.numero, sys.stdout)
    return 0 if context.ok else 1


def _estado(args: argparse.Namespace) -> int:
    try:
        text = milestone_status.status_text(args.raiz, args.hito)
    except (UsageError, GitHubError, ForbiddenRequest) as error:
        print(f"menairos estado: error: {error}", file=sys.stderr)
        return 2
    print(text, end="")
    return 0


def _tracking(args: argparse.Namespace) -> int:
    def fail(message: str) -> int:
        print(f"menairos seguimiento: error: {message}", file=sys.stderr)
        return 2

    if not _REPO.fullmatch(args.repo):
        return fail(f"--repo «{args.repo}» no es DUEÑO/REPO")
    run: int | None = args.ejecucion
    if (args.aplicar is None) != (run is None):
        return fail("--aplicar y --ejecucion van juntas")
    if run is not None and run < 1:
        return fail("--ejecucion tiene que ser 1 o más")
    if args.aplicar is not None and (args.hito is not None or args.avisos is not None):
        return fail("--hito y --avisos van al decidir, no con --aplicar")
    try:
        if args.aplicar is not None and run is not None:
            try:
                data = json.loads(args.aplicar.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
                return fail(f"no se pudo leer la decisión {args.aplicar}: {error}")
            plans = tracking_sync.checked(data)
            answer = {"hitos": tracking_sync.apply(plans, args.repo, run)}
        else:
            wanted: list[Notice] = []
            if args.avisos is not None:
                try:
                    data = json.loads(args.avisos.read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
                    return fail(
                        f"no se pudieron leer los avisos {args.avisos}: {error}"
                    )
                wanted = tracking_sync.notices_of(data)
            plans = tracking_sync.decide(
                args.raiz, args.repo, args.hito, notices=wanted
            )
            answer = {
                "escribir": any(p.writes for p in plans),
                "hitos": [p.as_json() for p in plans],
            }
    except (UsageError, GitHubError, ForbiddenRequest) as error:
        return fail(str(error))
    print(json.dumps(answer, ensure_ascii=False))
    return 0


def _siguiente(args: argparse.Namespace) -> int:
    def fail(message: str) -> int:
        print(f"menairos siguiente: error: {message}", file=sys.stderr)
        return 2

    applying = args.aplicar is not None
    if applying != (args.ejecucion is not None):
        return fail("--aplicar y --ejecucion van juntas")
    event_options = (args.accion, args.issue, args.etiqueta, args.dia)
    if applying and (args.evento != orchestrator.DISPATCH or any(event_options)):
        return fail("el evento y --dia van al decidir, no con --aplicar")
    if args.evento == orchestrator.ISSUES:
        if args.accion is None or args.issue is None:
            return fail("con --evento issues van --accion y --issue")
        if (args.accion == orchestrator.UNLABELED) != (args.etiqueta is not None):
            return fail("--etiqueta va con --accion unlabeled, y solo con ella")
    elif args.accion is not None or args.issue is not None or args.etiqueta:
        return fail("--accion, --issue y --etiqueta solo van con --evento issues")
    try:
        repo: str = args.repo or milestone_status.project_repo(args.raiz)
        if not _REPO.fullmatch(repo):
            return fail(f"el repositorio «{repo}» no es DUEÑO/REPO")
        if applying:
            try:
                data = json.loads(args.aplicar.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
                return fail(f"no se pudo leer la decisión {args.aplicar}: {error}")
            answer = orchestrator.apply(
                orchestrator.checked(data), repo, args.ejecucion
            )
        else:
            event = orchestrator.Event(
                args.evento, args.accion, args.issue, args.etiqueta
            )
            answer = orchestrator.decide(
                args.raiz, repo, event, today=args.dia
            ).as_json()
    except (UsageError, GitHubError, ForbiddenRequest, launches.LaunchError) as error:
        return fail(str(error))
    print(json.dumps(answer, ensure_ascii=False))
    return 0


def _repaso(args: argparse.Namespace) -> int:
    def fail(message: str) -> int:
        print(f"menairos repaso: error: {message}", file=sys.stderr)
        return 2

    applying = args.aplicar is not None
    if args.ejecucion is None:
        return fail(
            "falta --ejecucion: al decidir, la propia ejecución no cuenta como viva; "
            "al aplicar, va en las marcas"
        )
    if not applying and args.pausa is None:
        return fail("al decidir falta --pausa (vacía si no hay pausa)")
    if applying and args.pausa is not None:
        return fail("--pausa va al decidir, no con --aplicar")
    if not applying and args.ambito != sweep.TASKS:
        return fail("--ambito va con --aplicar")
    if applying and args.terminada is not None:
        return fail("--terminada va al decidir, no con --aplicar")
    try:
        repo: str = args.repo or milestone_status.project_repo(args.raiz)
        if not _REPO.fullmatch(repo):
            return fail(f"el repositorio «{repo}» no es DUEÑO/REPO")
        if applying:
            try:
                data = json.loads(args.aplicar.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
                return fail(f"no se pudo leer la decisión {args.aplicar}: {error}")
            if not isinstance(data, dict):
                return fail("la decisión no es un objeto JSON")
            answer = sweep.apply(
                data, args.raiz, repo, args.ejecucion, scope=args.ambito
            )
        else:
            answer = sweep.decide(
                args.raiz,
                repo,
                pause=str(args.pausa),
                event=args.evento,
                run=args.ejecucion,
                ended=args.terminada,
            ).as_json()
    except (
        UsageError,
        GitHubError,
        ForbiddenRequest,
        launches.LaunchError,
        attempts.AttemptsError,
        pr_rounds.RoundsError,
    ) as error:
        return fail(str(error))
    print(json.dumps(answer, ensure_ascii=False))
    return 0


def _consumo_dia(args: argparse.Namespace) -> int:
    def fail(message: str) -> int:
        print(f"menairos consumo dia: error: {message}", file=sys.stderr)
        return 2

    try:
        repo: str = args.repo or milestone_status.project_repo(args.raiz)
        if not _REPO.fullmatch(repo):
            return fail(f"el repositorio «{repo}» no es DUEÑO/REPO")
        cap = consumption.daily_cap(args.raiz)
        day = args.dia or consumption.utc_day(consumption.now())
        found = consumption.count(GitHub(read_only=True), repo, day, cap)
    except consumption.Unreadable as error:
        return fail(f"no se pueden contar las sesiones del día: {error}")
    except (UsageError, GitHubError, ForbiddenRequest) as error:
        return fail(str(error))
    print(json.dumps(found.as_json(), ensure_ascii=False))
    return 0


def _context_json(context: Context) -> dict[str, object]:
    return {
        "ok": context.ok,
        "repo": context.repo,
        "errores": context.errors,
        "avisos": context.warnings,
        "issue": context.issue,
        "tarea": context.task,
        "dependencias": context.dependencies,
        "modo": context.mode,
        "modelo": context.models,
        "revision": context.review,
        "entorno": context.environment,
        "desfase": context.drift,
        "comentarios": context.comments,
        "escalado": context.escalation,
        "intentos": context.attempts,
        "continuacion": context.continuation,
        "especificacion": context.specification,
    }


def _context_lines(context: Context) -> Iterable[tuple[str, str]]:
    """The fields of the summary, without any long text."""
    if context.issue is not None:
        yield "Issue", f"{context.issue['titulo'] or '—'} ({context.issue['estado']})"
    if (task := context.task) is not None:
        critical = ", crítica" if task["critica"] else ""
        yield "Tarea", f"{task['id']} del hito {task['hito']}{critical}"
        yield "Rama", task["rama"]
    if context.dependencies is not None:
        states = [
            f"{item['repo']}#{item['numero']} ({item['estado']})"
            for item in context.dependencies
        ]
        yield "Depende de", ", ".join(states) or "nada"
    if context.mode is not None:
        yield "Modo", f"{context.mode['efectivo']} (de: {context.mode['origen']})"
    if (models := context.models) is not None:
        roles = {"plan": models["plan"], "implementación": models["implementacion"]}
        shown = {
            role: f"{choice['modelo']} {choice['esfuerzo']}"
            for role, choice in roles.items()
        }
        yield "Modelo", "; ".join(f"{role}, {text}" for role, text in shown.items())
    if (review := context.review) is not None:
        reviewer = "sí" if review["revisor_plan"] else "no"
        yield (
            "Revisión",
            (f"/code-review {review['code_review']}; revisor-plan: {reviewer}"),
        )
    if (place := context.environment) is not None:
        where = f" (donde: {place['donde']})" if place["donde"] else ""
        yield "Sesión", f"{place['sesion']}{where}"
    if context.drift is not None:
        yield "Desfase", ", ".join(context.drift["cambios"]) or "no"
    if context.comments is not None:
        valid = len(context.comments["validos"])
        yield "Comentarios", f"{valid} (ignorados: {context.comments['ignorados']})"
    if context.escalation is not None:
        yield "Escalado", context.escalation["estado"]
    if (tries := context.attempts) is not None:
        step = tries["modelo"]
        then = f"{step['modelo']} {step['esfuerzo']}" if step else "no se lanza"
        again = ", otro enfoque" if tries["otro_enfoque"] else ""
        yield (
            "Intentos",
            f"{tries['fallos']} de {tries['maximo']} fallidos; {tries['accion']}: "
            f"{then}{again}, desde el {tries['desde']}",
        )
    if (start := context.continuation) is not None:
        head = start["cabeza"]
        yield (
            "Continuación",
            f"{start['estado']}: desde {head[:7] if head else 'main'}"
            if start["estado"] in ("continua", "avanzada", "borrada")
            else f"{start['estado']}: se escala",
        )
    for section in context.specification or ():
        size = f"{section['caracteres']} caracteres"
        if section["texto"] is None:
            parts = [f"{r['desde']}–{r['hasta']}" for r in section["rangos"]]
            size += f", por partes: {', '.join(parts)}"
        lines = f"{section['desde']}–{section['hasta']}"
        yield "Sección", f"{section['fichero']}, líneas {lines} ({size})"


def _print_context(context: Context, number: int, out: TextIO) -> None:
    print(f"menairos contexto · {context.repo}#{number}\n", file=out)
    for name, value in _context_lines(context):
        print(f"  {name:<13}{value}", file=out)
    for title, notices in (("Avisos", context.warnings), ("Errores", context.errors)):
        if not notices:
            continue
        print(f"\n{title} ({len(notices)}):", file=out)
        for item in notices:
            print(f"  {item['codigo']}", file=out)
            print(f"       {item['mensaje']}", file=out)
    if context.models is not None:
        command = context.models["orden"] or (
            "elige el modo con --modo: /implementar no hace el automático"
        )
        print(f"\nLanzar la sesión:\n  {command}", file=out)
    result = "la tarea se puede hacer" if context.ok else "hay que parar"
    print(f"\nResultado: {result}.", file=out)


# ── sincronizar ─────────────────────────────────────────────────────────────


def _sincronizar(args: argparse.Namespace) -> int:
    try:
        result = synchronize(args.raiz, args.pr, dry_run=args.seco)
    except UsageError as error:
        print(f"menairos sincronizar: error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(_synchronization_json(result), ensure_ascii=False, indent=2))
    else:
        _print_synchronization(result, sys.stdout)
    return 0 if result.ok else 1


def _synchronization_json(result: Synchronization) -> dict[str, object]:
    return {
        "ok": result.ok,
        "seco": result.dry_run,
        "repo": result.repo,
        "pr": result.pull,
        "pasos": result.steps,
        "siguientes": result.next_tasks,
        "avisos": result.warnings,
        "errores": result.errors,
    }


def _print_synchronization(result: Synchronization, out: TextIO) -> None:
    number = f" · PR #{result.pull['numero']}" if result.pull else ""
    print(f"menairos sincronizar · {result.repo}{number}", file=out)
    if result.dry_run:
        print("En seco: no se escribe nada; esto es lo que haría.", file=out)
    print(file=out)
    for step in result.steps:
        print(f"  {step['paso']:<13}{step['estado']:<12}{step['mensaje']}", file=out)
    for title, notices in (("Avisos", result.warnings), ("Errores", result.errors)):
        if not notices:
            continue
        print(f"\n{title} ({len(notices)}):", file=out)
        for item in notices:
            print(f"  {item['codigo']}", file=out)
            print(f"       {item['mensaje']}", file=out)
    if result.next_tasks is not None:
        print("\nTareas desbloqueadas del hito:", file=out)
        for index, task in enumerate(result.next_tasks):
            lead = "siguiente" if index == 0 else "también"
            busy = " (ya en curso)" if task["en_curso"] else ""
            print(
                f"  {lead:<10}{task['tarea']}  #{task['issue']}  {task['titulo']} "
                f"({task['rama']}){busy}",
                file=out,
            )
        if not result.next_tasks:
            print("  ninguna: no queda una tarea abierta sin dependencias.", file=out)
    if not result.ok:
        outcome = "hay que parar"
    elif result.dry_run:
        outcome = "esto es lo que haría"
    else:
        outcome = "sincronizado"
    print(f"\nResultado: {outcome}.", file=out)


def _cierre(args: argparse.Namespace) -> int:
    name = "menairos cierre"
    if not (args.aprobar or args.seco):
        print(f"{name}: error: falta --aprobar o --seco", file=sys.stderr)
        return 2
    try:
        result = close_milestone(args.raiz, args.numero, dry_run=args.seco)
    except UsageError as error:
        print(f"{name}: error: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(_closing_json(result), ensure_ascii=False, indent=2))
    else:
        _print_closing(result, sys.stdout)
    return 0 if result.ok else 1


def _closing_json(result: Closing) -> dict[str, object]:
    return {
        "ok": result.ok,
        "seco": result.dry_run,
        "repo": result.repo,
        "hito": result.milestone,
        "camino": result.path,
        "errores": result.errors,
        "version": result.version,
        "pr": result.pull,
        "pasos": result.steps,
        "ordenes": result.commands,
        "siguiente": result.next,
        "avisos": result.warnings,
        "escrituras": result.writes,
        "git": result.git,
        "ficheros": result.files,
    }


def _print_closing(result: Closing, out: TextIO) -> None:
    version = f" · v{result.version}" if result.version else ""
    print(
        f"menairos cierre · {result.repo} · hito {result.milestone}{version}", file=out
    )
    if result.dry_run:
        print("En seco: no se escribe nada; esto es lo que haría.", file=out)
    print(file=out)
    for step in result.steps:
        print(f"  {step['paso']:<14}{step['estado']:<13}{step['mensaje']}", file=out)
    for title, notices in (("Avisos", result.warnings), ("Errores", result.errors)):
        if not notices:
            continue
        print(f"\n{title} ({len(notices)}):", file=out)
        for item in notices:
            print(f"  {item['codigo']:<6} {item.get('fichero', '')}".rstrip(), file=out)
            print(f"       {item['mensaje']}", file=out)
    if result.commands:
        print("\nPara lanzar a mano, en este orden:", file=out)
        for command in result.commands:
            print(f"  {command}", file=out)
    if result.dry_run:
        _print_closing_plan(result, out)
    if result.next is not None:
        print(f"\nLo siguiente: {result.next}", file=out)
    if result.errors:
        outcome = "hay que parar"
    elif not result.ok:
        outcome = "queda algo por hacer a mano"
    elif result.dry_run:
        outcome = "nada impide el cierre"
    else:
        outcome = "hito cerrado"
    print(f"\nResultado: {outcome}.", file=out)


def _print_closing_plan(result: Closing, out: TextIO) -> None:
    """What a dry run would write: files, git orders and calls, one by one."""
    for file in result.files:
        print(f"\n{file['diff']}", file=out)
    if result.git:
        print("\nÓrdenes de git:", file=out)
        for order in result.git:
            print(f"  {order}", file=out)
    if result.writes:
        print(f"\nEscrituras en GitHub ({len(result.writes)}):", file=out)
        for write in result.writes:
            print(f"  {write['metodo']} {write['ruta']}", file=out)
            body = json.dumps(write["cuerpo"], ensure_ascii=False, indent=2)
            print("\n".join(f"    {line}" for line in body.splitlines()), file=out)
