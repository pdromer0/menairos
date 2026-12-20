#!/usr/bin/env bash
# N1 de typescript-node: lint (con el formato), tipos y los tests sin navegador. La lanza
# scripts/n1.sh.
# Uso: scripts/stack/typescript-node/n1.sh [--sin-tests | rutas de tests…]   (por defecto: todos)
# Los tests de navegador (web/e2e/) son de la N3: una ruta suya se dice y no se ejecuta.
set -uo pipefail

# Raíz del repositorio, para que funcione desde cualquier directorio.
cd "$(dirname "${BASH_SOURCE[0]}")/../../.." || exit 1

# Rutas de tests: las dadas como argumentos, sin las de navegador; --sin-tests no ejecuta ninguno.
tests=1
motivo="ninguna ruta de typescript-node"
rutas=()
if [ "$#" -eq 1 ] && [ "$1" = "--sin-tests" ]; then
    tests=0
else
    for ruta in "$@"; do
        if [[ "${ruta}/" == web/e2e/* ]]; then
            echo "N1 · ${ruta} es un test de navegador: lo ejecuta la N3"
        else
            rutas+=("$ruta")
        fi
    done
    if [ "$#" -gt 0 ] && [ "${#rutas[@]}" -eq 0 ]; then
        tests=0
        motivo="solo rutas de navegador, que son de la N3"
    fi
fi

resumen=()
fallo=0

# Ejecuta un script de package.json: lo anuncia, lo corre y anota OK o FALLO. Antes mira que exista y
# tenga texto: npm da por bueno un script vacío.
paso() {
    local script=$1 orden="npm run $1" valor
    shift
    if [ "$#" -gt 0 ]; then
        orden+=" -- $*"
        set -- -- "$@"
    fi
    echo "N1 · ${orden}"
    if ! valor="$(npm pkg get "scripts.${script}")"; then
        echo "FALLO: npm no puede leer package.json"
        resumen+=("FALLO  ${orden} (npm no puede leer package.json)")
        fallo=1
    elif [[ ! ${valor//\\[nrt]/} =~ ^\".*[^[:space:]\"].*\"$ ]]; then
        echo "FALLO: package.json no tiene el script «${script}» o está vacío"
        resumen+=("FALLO  ${orden} (falta en package.json o está vacío)")
        fallo=1
    elif npm run "$script" "$@"; then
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
if [ "$tests" -eq 1 ]; then
    paso test "${rutas[@]}"
else
    echo "N1 · sin tests: ${motivo}"
    echo
    resumen+=("--     npm run test (${motivo})")
fi

echo "Resumen N1 (typescript-node):"
printf '  %s\n' "${resumen[@]}"

# Siempre 1 ante cualquier fallo, no el código de la herramienta.
if [ "$fallo" -ne 0 ]; then
    exit 1
fi
exit 0
