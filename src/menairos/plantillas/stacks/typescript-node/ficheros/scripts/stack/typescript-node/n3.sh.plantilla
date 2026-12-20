#!/usr/bin/env bash
# N3 de typescript-node: los cinco scripts del contrato (lint, tipos, tests, build y tests de
# navegador). La lanza scripts/n3.sh.
# Uso: scripts/stack/typescript-node/n3.sh
set -uo pipefail

# Raíz del repositorio, para que funcione desde cualquier directorio.
cd "$(dirname "${BASH_SOURCE[0]}")/../../.." || exit 1

resumen=()
fallo=0

# Ejecuta un script de package.json: lo anuncia, lo corre y anota OK o FALLO. Antes mira que exista y
# tenga texto: npm da por bueno un script vacío.
paso() {
    local script=$1 orden="npm run $1" valor
    echo "N3 · ${orden}"
    if ! valor="$(npm pkg get "scripts.${script}")"; then
        echo "FALLO: npm no puede leer package.json"
        resumen+=("FALLO  ${orden} (npm no puede leer package.json)")
        fallo=1
    elif [[ ! ${valor//\\[nrt]/} =~ ^\".*[^[:space:]\"].*\"$ ]]; then
        echo "FALLO: package.json no tiene el script «${script}» o está vacío"
        resumen+=("FALLO  ${orden} (falta en package.json o está vacío)")
        fallo=1
    elif npm run "$script"; then
        echo "OK"
        resumen+=("OK     ${orden}")
    else
        echo "FALLO"
        resumen+=("FALLO  ${orden}")
        fallo=1
    fi
    echo
}

paso lint
paso typecheck
paso test
paso build
paso test:e2e

echo "Resumen N3 (typescript-node):"
printf '  %s\n' "${resumen[@]}"

# Siempre 1 ante cualquier fallo, no el código de la herramienta.
if [ "$fallo" -ne 0 ]; then
    exit 1
fi
exit 0
