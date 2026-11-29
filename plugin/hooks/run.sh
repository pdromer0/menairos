#!/usr/bin/env bash
# Puente entre los hooks de Claude Code y la CLI: `bash run.sh <nombre>` ejecuta
# `menairos hook <nombre>` y le pasa el evento por la entrada estándar.
# Si la CLI no está instalada, no hace nada y sale con 0, para no bloquear nunca; solo
# `session-start` avisa, una vez por proyecto, con la orden de instalación.
# Nunca sale con 2 (el código que bloquea). Sin jq: lo único que escribe es un JSON fijo.
nombre="${1:-}"

if command -v menairos >/dev/null 2>&1; then
    menairos hook "$nombre"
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
