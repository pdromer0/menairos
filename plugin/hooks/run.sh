#!/usr/bin/env bash
# Puente entre los hooks de Claude Code y la CLI: `bash run.sh <nombre>` ejecuta
# `menairos hook <nombre>` y le pasa el evento por la entrada estándar.
# Si la CLI no está instalada, no hace nada y sale con 0, para no bloquear nunca; solo
# `session-start` avisa, una vez por proyecto, con la orden de instalación.
# Nunca sale con 2 (el código que bloquea). Sin jq: lo único que escribe es un JSON fijo.
#
# En GitHub Actions (T-06-D20) los hooks corren fuera del sandbox, y la sesión puede escribir
# en $HOME y en $RUNNER_TEMP: no se busca nada en el PATH. La CLI es la que instala de root el
# workflow sesion.yml, por su ruta; el PATH, solo carpetas de root, y sin el site-packages del
# usuario. Sin esa CLI, no hace nada.
nombre="${1:-}"

cli=""
if [ "${GITHUB_ACTIONS:-}" = "true" ]; then
    export PATH=/usr/bin:/bin
    export PYTHONNOUSERSITE=1
    if [ -x /usr/local/lib/menairos/repo/.venv/bin/menairos ]; then
        cli=/usr/local/lib/menairos/repo/.venv/bin/menairos
    else
        cat >/dev/null 2>&1 || true
        exit 0
    fi
elif command -v menairos >/dev/null 2>&1; then
    cli=menairos
fi

if [ -n "$cli" ]; then
    "$cli" hook "$nombre"
    codigo=$?
    # Una CLI antigua sin `hook` sale con 2 (argparse), que en Stop y PreToolUse bloquearía:
    # los hooks de Menairos bloquean con su JSON y salen con 0, nunca con 2.
    [ "$codigo" -eq 2 ] && codigo=1
    exit "$codigo"
fi

cat >/dev/null 2>&1 || true
if [ "$nombre" = "session-start" ]; then
    proyecto="${CLAUDE_PROJECT_DIR:-$PWD}"
    marca="${proyecto}/.cache/menairos/aviso-sin-cli"
    if [ -f "${proyecto}/menairos.toml" ] && [ ! -e "$marca" ]; then
        mkdir -p "${proyecto}/.cache/menairos" 2>/dev/null && : >"$marca" 2>/dev/null
        printf '%s\n' '{"systemMessage": "Menairos: la CLI no está instalada, así que los hooks del plugin (formato, N2 y anti-bucle) no hacen nada. Instálala con: uv tool install git+https://github.com/pdromer0/menairos"}'
    fi
fi
exit 0
