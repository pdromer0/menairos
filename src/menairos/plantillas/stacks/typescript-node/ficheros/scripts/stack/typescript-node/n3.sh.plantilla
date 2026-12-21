#!/usr/bin/env bash
# N3 de typescript-node: los cinco scripts del contrato (lint, tipos, tests, build y tests de
# navegador). La lanza scripts/n3.sh. test:e2e avisa si tarda más de un minuto y, si falta el
# navegador, dice cómo instalarlo.
# Uso: scripts/stack/typescript-node/n3.sh
set -uo pipefail

# Raíz del repositorio, para que funcione desde cualquier directorio.
cd "$(dirname "${BASH_SOURCE[0]}")/../../.." || exit 1

resumen=()
fallo=0
nota=""

# Los e2e son de humo, pocos flujos clave: por encima de estos segundos la N3 avisa, sin fallar.
umbral_e2e=60
# El navegador de los e2e, el de [instalacion] de la plantilla. Sin él, Playwright propone npx,
# que está denegado: la N3 da esta orden.
navegador="node_modules/.bin/playwright install chromium-headless-shell"
falta_navegador="Executable doesn't exist"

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
    elif ejecuta "$script"; then
        echo "OK"
        resumen+=("OK     ${orden}${nota}")
    else
        echo "FALLO"
        resumen+=("FALLO  ${orden}${nota}")
        fallo=1
    fi
    echo
}

# Ejecuta el script; con test:e2e, además, mide cuánto tarda y mira si falta el navegador. Deja en
# «nota» lo que se añade a su línea del resumen.
ejecuta() {
    nota=""
    if [ "$1" != test:e2e ]; then
        npm run "$1"
        return
    fi
    local inicio fin codigo milisegundos=-1 segundos linea falta=0
    # EPOCHREALTIME es de bash 5: con uno anterior no se mide ni se avisa.
    inicio=${EPOCHREALTIME:-}
    inicio=${inicio/[.,]/}
    shopt -s lastpipe
    npm run test:e2e 2>&1 | while IFS= read -r linea || [ -n "$linea" ]; do
        printf '%s\n' "$linea"
        if [[ $linea == *"$falta_navegador"* ]]; then
            falta=1
        fi
    done
    codigo=${PIPESTATUS[0]}
    fin=${EPOCHREALTIME:-}
    fin=${fin/[.,]/}
    if [ -n "$inicio" ] && [ -n "$fin" ]; then
        milisegundos=$(((10#$fin - 10#$inicio) / 1000))
        segundos="$((milisegundos / 1000)),$(((milisegundos % 1000) / 100))"
        echo "N3 · npm run test:e2e tardó ${segundos} s"
    fi
    if [ "$codigo" -ne 0 ] && [ "$falta" -eq 1 ]; then
        echo "Falta el navegador de Playwright. Instálalo con: ${navegador}"
        nota=" (falta el navegador: ${navegador})"
    elif [ "$codigo" -eq 0 ] && [ "$milisegundos" -gt $((umbral_e2e * 1000)) ]; then
        echo "AVISO: npm run test:e2e tardó ${segundos} s, más de ${umbral_e2e} s: los e2e son de humo, pocos flujos clave"
        nota=" (aviso: ${segundos} s, más de ${umbral_e2e} s)"
    fi
    return "$codigo"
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
