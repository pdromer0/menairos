"""Tests del texto de /validar-spec (T-18; el bucle, T-07).

Comprueban su contrato: los campos del formato de Claude Code, las órdenes y los
campos de la CLI que cita, el orden de 4.3 y del bucle y lo que prohíbe. No
comprueban que el modelo lo siga: eso es la prueba real (anexo de T-18).
"""

import json
import re
import shlex
from pathlib import Path
from typing import Any

import pytest
import yaml
from ayuda_spec import proyecto, rellenar
from ayuda_stacks import git

from menairos import spec_loop_run
from menairos.cli import _LOOP_REFUSALS, build_parser, main
from menairos.spec_loop import State

RAIZ = Path(__file__).resolve().parents[1]
SKILL = RAIZ / "plugin" / "skills" / "validar-spec" / "SKILL.md"
OTRAS = RAIZ / "plugin" / "skills"

# Al compactar, Claude Code conserva los primeros 5 000 tokens de una skill
# (code.claude.com/docs/en/skills). El tope en caracteres es un margen.
TOPE = 10_000

# Lo que la skill puede hacer sin pedir permiso: leer, el bucle (que hace sus
# propios commits) y publicar en seco. El bucle corre sin preguntar a Pedro hasta
# el informe (T-07), también con Codex si es el revisor de `menairos.toml`. Nunca
# aprobar, publicar ni commits a mano.
PERMITIDAS = {
    "Bash(menairos spec validar)",
    "Bash(menairos spec validar *)",
    "Bash(menairos spec estado)",
    "Bash(menairos spec estado *)",
    "Bash(menairos spec bucle siguiente *)",
    "Bash(menairos spec bucle empezar *)",
    "Bash(menairos spec bucle revision *)",
    "Bash(menairos spec bucle codex *)",
    "Bash(menairos spec bucle solucion *)",
    "Bash(menairos spec bucle responder *)",
    "Bash(menairos spec publicar --seco)",
    "Bash(menairos spec publicar --seco *)",
    "Bash(git status *)",
    "Bash(git diff *)",
    "Bash(git log *)",
}


def _partes() -> tuple[dict[str, Any], str]:
    """El frontmatter y el cuerpo; el primer --- tiene que ser la primera línea."""
    texto = SKILL.read_text(encoding="utf-8")
    assert texto.startswith("---\n")
    _, frontmatter, cuerpo = texto.split("---\n", 2)
    return yaml.safe_load(frontmatter), cuerpo


def _texto() -> str:
    """El cuerpo en una sola línea, para buscar frases aunque se partan."""
    return re.sub(r"\s+", " ", _partes()[1])


def _seccion(nombre: str) -> str:
    resto = _partes()[1].split(f"## {nombre}\n", 1)[1]
    return re.sub(r"\s+", " ", re.split(r"^## ", resto, flags=re.MULTILINE)[0])


def _ordenes() -> list[str]:
    """Las órdenes `menairos …` citadas entre acentos graves."""
    return [
        " ".join(c.split())
        for c in re.findall(r"`([^`]+)`", _partes()[1])
        if re.match(r"menairos\s+[a-z]", c)
    ]


# ── Formato ─────────────────────────────────────────────────────────────────


def test_campos_de_la_skill() -> None:
    campos, _ = _partes()
    assert campos["name"] == SKILL.parent.name == "validar-spec"
    assert campos["description"]
    assert campos["disable-model-invocation"] is True
    assert set(campos) == {
        "name",
        "description",
        "disable-model-invocation",
        "allowed-tools",
    }


def test_sin_permiso_no_van_aprobar_publicar_ni_commits() -> None:
    permitidas = set(re.findall(r"Bash\([^)]*\)", _partes()[0]["allowed-tools"]))
    assert permitidas == PERMITIDAS
    for orden in permitidas:
        assert "aprobar" not in orden and "commit" not in orden, orden
        assert not orden.startswith("Bash(menairos spec publicar)"), orden


def test_la_skill_cabe_tras_compactar_y_tiene_sus_secciones() -> None:
    texto = SKILL.read_text(encoding="utf-8")
    assert len(texto) <= TOPE
    assert re.findall(r"^## (.+)$", texto, re.MULTILINE) == [
        "Siempre",
        "Empezar o reanudar",
        "Capa 1",
        "El bucle",
        "El informe",
        "Aprobar y publicar",
    ]


def test_la_skill_no_ejecuta_ordenes_al_cargarse() -> None:
    """Con !`orden`, una salida con 1 impediría cargar la skill."""
    texto = SKILL.read_text(encoding="utf-8")
    assert not re.search(r"(^|\s)!`", texto) and "```!" not in texto


# ── Lo que cita de la CLI y del plugin ──────────────────────────────────────


def test_las_ordenes_de_menairos_que_cita_existen() -> None:
    ordenes = _ordenes()
    assert {
        "menairos spec validar --json",
        "menairos spec bucle siguiente --json",
        "menairos spec bucle empezar --json",
        "menairos spec bucle revision --de RESPUESTA --json",
        "menairos spec bucle codex --json",
        "menairos spec bucle solucion --de RESPUESTA --json",
        "menairos spec bucle responder --de FICHERO --json",
        "menairos spec aprobar",
        "menairos spec publicar --seco",
        "menairos spec publicar",
    } <= set(ordenes)
    for orden in ordenes:
        # Solo se nombran.
        if orden in {"menairos spec", "menairos spec estado", "menairos spec bucle"}:
            continue
        build_parser().parse_args(shlex.split(orden)[1:])  # una falsa sale con 2


def _bucle(raiz: Path, capsys: pytest.CaptureFixture[str], *orden: str) -> Any:
    main(["spec", "bucle", *orden, "--json", "--raiz", str(raiz)])
    return json.loads(capsys.readouterr().out)


def test_los_campos_del_json_que_cita_existen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    casa = tmp_path / "casa"
    casa.mkdir()
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(casa))
    raiz = proyecto(tmp_path / "ejemplo")
    for fase in range(1, 9):
        rellenar(raiz, fase)
    git(raiz, "init", "--quiet", "--initial-branch=main")
    for clave, valor in (
        ("user.name", "Prueba"),
        ("user.email", "prueba@example.invalid"),
        ("commit.gpgsign", "false"),
    ):
        git(raiz, "config", clave, valor)
    git(raiz, "add", "--all")
    git(raiz, "commit", "--quiet", "--message", "inicio")
    empezar = _bucle(raiz, capsys, "siguiente")
    progreso = _bucle(raiz, capsys, "empezar")
    revisar = _bucle(raiz, capsys, "siguiente")
    respuesta = tmp_path / "respuesta.json"
    respuesta.write_text('{"hallazgos": []}', encoding="utf-8")
    # En «revisar», la respuesta del solucionador no toca: el bucle la rechaza.
    rechazo = _bucle(raiz, capsys, "solucion", "--de", str(respuesta))
    # Un informe que no vale, en la ruta de su respuesta, trae el reintento.
    mala = raiz / revisar["respuesta"]
    mala.write_text("esto no es un informe\n", encoding="utf-8")
    reintento = _bucle(raiz, capsys, "revision", "--de", str(mala))
    assert (empezar["accion"], revisar["accion"]) == ("empezar", "revisar")
    assert rechazo["ok"] is False
    texto = _texto()
    campos = {
        "accion": revisar,
        "ok": revisar,
        "errores": rechazo,
        "motivo": rechazo,
        "guardado": rechazo,
        "revisor": revisar,
        "encargo_fichero": revisar,
        "respuesta": revisar,
        "reintento_fichero": reintento,
        "modelo": revisar,
        "avisos": revisar,
        "evento": progreso,
        "cuentan": progreso,
    }
    for campo, datos in campos.items():
        assert f"`{campo}`" in texto, campo
        assert campo in datos, campo


def test_las_acciones_de_la_tabla_son_las_de_la_cli() -> None:
    reanudar = _seccion("Empezar o reanudar")
    tabla = reanudar.split("| --- | --- |", 1)[1]
    acciones = re.findall(r"\| (`[^|]+`) \|", tabla)
    citadas = {a for fila in acciones for a in re.findall(r"`([^`]+)`", fila)}
    assert citadas == {
        spec_loop_run.BEGIN,
        spec_loop_run.REVIEW,
        spec_loop_run.CLASSIFY,
        spec_loop_run.APPLY,
        State.REPORT.value,
        State.CLOSED.value,
    }
    assert "`menairos spec bucle siguiente --json`" in reanudar
    assert "sin repetir una revisión guardada" in reanudar


def test_cita_los_motivos_y_revisores_que_da_la_cli() -> None:
    motivos = {"ajenos", "formato", "respuesta", "capa-1", "cambios", "estado"}
    assert motivos <= set(_LOOP_REFUSALS)
    for motivo in motivos:
        assert f"`{motivo}`" in _texto(), motivo
    bucle = _seccion("El bucle")
    for revisor in ("claude", "codex"):
        assert f"**`{revisor}`:**" in bucle, revisor
    assert "`sin-repo`" in _seccion("Aprobar y publicar")
    assert "`publicada-sin-commit`" in _seccion("Aprobar y publicar")


def test_lanza_los_agentes_del_plugin() -> None:
    bucle = _seccion("El bucle")
    for agente in ("revisor-spec", "solucionador-spec"):
        assert (RAIZ / "plugin" / "agents" / f"{agente}.md").is_file()
        assert f"`menairos:{agente}`" in bucle, agente
    assert "con el `modelo` que da la orden" in bucle


# ── El orden y las reglas del bucle ─────────────────────────────────────────


def test_la_capa_1_para_con_errores_pero_no_con_e15() -> None:
    capa = _seccion("Capa 1")
    assert "Con errores que no sean E15, enséñalos y para" in capa
    assert "**E15 no para aquí:** son los bloqueantes y las paradas abiertos" in capa


def test_siguiente_va_antes_de_la_capa_1() -> None:
    """Un arreglo cortado puede dejar la capa 1 en rojo: lo dice `siguiente`."""
    reanudar = _seccion("Empezar o reanudar")
    siguiente = reanudar.index("`menairos spec bucle siguiente --json`")
    assert siguiente < reanudar.index("pasa la capa 1")
    assert "**antes de la capa 1**" in reanudar
    assert "la CLI lo dice y da la orden para apartarlos" in reanudar


def test_las_respuestas_van_a_la_carpeta_de_trabajo_con_permiso() -> None:
    """Escribirlas no pide permiso, y el bucle no las cuenta como cambio."""
    carpeta = spec_loop_run.SCRATCH
    permitidas = _partes()[0]["allowed-tools"].split()
    # Como los de la sesión de revisión (session_settings.review_allow), pero
    # relativos: es una skill local, sin cambio de carpeta.
    for herramienta in ("Edit", "Write"):
        assert f"{herramienta}(./{carpeta}**)" in permitidas, herramienta
    bucle = _seccion("El bucle")
    # Cada respuesta va a la ruta `respuesta` que da la CLI, distinta por paso e
    # intento: no a un nombre fijo, que una respuesta vieja podría ocupar.
    assert "en la ruta `respuesta` que da la CLI, y solo en ella" in bucle
    for fichero in ("revision.md", "solucion.md"):
        assert fichero not in _texto(), fichero
    assert "fuera del repo" not in bucle


def test_hasta_el_informe_solo_se_pregunta_por_codex_o_cambios_ajenos() -> None:
    siempre = _seccion("Siempre")
    assert "**Hasta el informe no se pregunta a Pedro.** Solo en dos casos" in siempre
    assert "Codex no está disponible" in siempre
    assert "cambios sin commit que no son del bucle (`ajenos`)" in siempre
    bucle = _seccion("El bucle")
    assert "Repite hasta que `accion` sea `informe` o `cerrado`" in bucle


def test_el_revisor_y_el_solucionador_reciben_solo_la_ruta_del_encargo() -> None:
    bucle = _seccion("El bucle")
    assert bucle.count("solo la ruta `encargo_fichero`") == 2
    assert bucle.count("solo con `reintento_fichero`") == 2
    # Ni el texto de `encargo` ni el de `reintento`, que la skill copiaría a mano.
    assert "el campo `encargo`" not in _texto()
    assert "el campo `reintento`" not in _texto()
    siempre = _seccion("Siempre")
    assert "recibe solo la **ruta** del fichero que escribe la CLI" in siempre
    assert "ni el texto del encargo, ni la conversación, ni tu opinión" in siempre


def test_un_informe_mal_formado_se_pide_una_sola_vez_mas() -> None:
    bucle = _seccion("El bucle")
    assert "**una sola vez** más" in bucle
    assert "Si vuelve a fallar, di los problemas a Pedro y para" in bucle


def test_sin_codex_se_ofrece_claude_y_solo_con_ok() -> None:
    bucle = _seccion("El bucle")
    assert "**ofrece usar Claude**; solo con su OK" in bucle
    assert "se envían los documentos a OpenAI" in bucle


def test_lo_que_deshace_el_bucle_no_lo_arregla_la_skill() -> None:
    bucle = _seccion("El bucle")
    assert "**El bucle para con su motivo**" in bucle
    assert "la CLI lo deshace con `git stash`" in bucle
    assert "al reanudar, el paso se repite. No lo arregles tú" in bucle


def test_los_commits_y_el_informe_son_de_la_cli() -> None:
    siempre = _seccion("Siempre")
    assert "No edites `docs/specs/revision-hito-N.md`" in siempre
    assert "`.menairos/bucle-hito-N.json`" in siempre
    assert "no hagas commits del bucle" in siempre


def test_el_informe_enseña_lo_de_pedro_y_deja_que_la_cli_aplique_sus_respuestas() -> (
    None
):
    informe = _seccion("El informe")
    assert "**preguntas adelantadas**" in informe
    assert "no se aprueba ni se publica (E15)" in informe
    assert "**Las aplica la CLI, no tú:**" in informe
    assert "`menairos spec bucle responder --de FICHERO --json`" in informe
    assert "`.cache/menairos/bucle/respuestas.md`" in informe
    for forma in ("`V4-R-13: b`", "`V4-R-14: otra cosa: …`", "`revoco V4-R-12: …`"):
        assert forma in informe, forma
    assert "**otra validación**, `menairos spec bucle empezar --json`" in informe


def test_tras_las_respuestas_se_enseña_lo_que_da_la_cli_y_sigue_la_pasada() -> None:
    informe = _seccion("El informe")
    for campo in (
        "rechazadas",
        "registro",
        "reabiertas",
        "desbloqueadas",
        "avisos",
        "esperando",
    ):
        assert f"`{campo}`" in informe, campo
    assert "sigue **la pasada**" in informe
    assert "vuelve al informe sin arreglarlo" in informe
    assert "Lo que Pedro no responde sigue siendo suyo" in informe


def test_las_dos_rondas_y_el_cierre_ya_no_estan() -> None:
    texto = SKILL.read_text(encoding="utf-8")
    assert not (SKILL.parent / "cierre.md").exists()
    for viejo in ("cierre.md", "Segunda ronda", "ronda 2", "spec revision"):
        assert viejo not in texto, viejo


def test_publica_en_seco_antes_y_con_otro_ok() -> None:
    final = _seccion("Aprobar y publicar")
    posiciones = [
        final.index(x)
        for x in (
            "pide el OK de Pedro",
            "`menairos spec aprobar`",
            "`menairos spec publicar --seco`",
            "Con otro OK de Pedro, `menairos spec publicar`",
        )
    ]
    assert posiciones == sorted(posiciones)
    assert "queda aprobada y la publica `/preparar-entorno`" in final


# ── Lo que prohíbe ──────────────────────────────────────────────────────────


def test_no_hace_push_ni_usa_gh() -> None:
    texto = _texto()
    assert "Nunca `git push`, ni `gh`, ni leer issues o PR, ni `--no-verify`" in texto
    assert "No crees el repo" in texto
    assert "`.menairos/estado-spec.toml`" in _seccion("Siempre")
    cuerpo = _partes()[1].split("6. **Backlog.**")[0]
    for codigo in re.findall(r"`([^`]+)`", cuerpo):
        if codigo in {"git push", "gh"}:  # la prohibición misma
            continue
        assert not codigo.startswith(("gh ", "git push")), codigo


def test_las_unicas_ordenes_de_gh_son_las_del_cierre_de_backlog_y_las_lanza_pedro() -> (
    None
):
    """T-17: tras publicar, la skill da dos órdenes de `gh api` y no las ejecuta."""
    paso = _partes()[1].split("6. **Backlog.**")[1]
    ordenes = [c for c in re.findall(r"`([^`]+)`", paso) if c.startswith("gh ")]
    assert [o.split('"')[0] for o in ordenes] == [
        "gh api --method POST ",
        "gh api --method PATCH ",
    ]
    resto = [c for c in re.findall(r"`([^`]+)`", paso) if c not in ordenes]
    assert not any(c.startswith(("gh ", "git push")) or c == "gh" for c in resto)
    assert "**Esas órdenes no las ejecutas tú**" in re.sub(r"\s+", " ", paso)
    permitidas = _partes()[0]["allowed-tools"]
    assert "gh" not in permitidas.split()
    assert "Bash(gh" not in permitidas


# ── Las otras dos skills ────────────────────────────────────────────────────


def _otra(nombre: str) -> str:
    texto = (OTRAS / nombre / "SKILL.md").read_text(encoding="utf-8")
    return re.sub(r"\s+", " ", texto)


def test_preparar_entorno_publica_segun_la_marca() -> None:
    paso = _otra("preparar-entorno").split("7. **Especificación sin publicar.**")[1]
    assert "`menairos spec estado --json`" in paso
    assert "dile que falta `/validar-spec` y no la publiques" in paso
    assert "solo con su OK, `menairos spec publicar`" in paso


def test_crear_spec_ya_no_dice_que_validar_spec_falta() -> None:
    texto = _otra("crear-spec")
    assert "de otra tarea" not in texto
    assert "`/validar-spec`" in texto and "un E15" in texto
