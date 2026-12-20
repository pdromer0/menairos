#!/usr/bin/env bash
# N2: comprobaciones con sello. Solo ejecuta si el árbol cambió desde el último
# verde. La huella cuenta lo confirmado, lo modificado y lo nuevo, y no lo que ignora git.
# Uso: scripts/n2.sh   (al final de cada turno, desde el hook Stop)
# Sale con 0 si no hay cambios o la N1 pasa, y con 1 si la N1 falla o no hay un repo git.
set -uo pipefail

# Raíz del repositorio, para que funcione desde cualquier directorio.
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
sello=".cache/menairos/n2.sello"

# Huella del árbol: el árbol de git de un índice temporal con todo lo que no está ignorado.
# El índice temporal solo existe dentro de la subshell: la N1 no lo hereda. Cada fallo se
# comprueba a mano: la función se llama desde la condición de un if, y ahí bash ignora set -e
# (sin eso, un git add que falla daba una huella falsa y la N2 sellaba un verde).
huella() {
    (
        set -e
        temporal="$(mktemp -d)"
        trap 'rm -rf "$temporal"' EXIT
        indice="$(git rev-parse --git-path index)"
        if [ -f "$indice" ]; then
            cp "$indice" "${temporal}/index"
        fi
        export GIT_INDEX_FILE="${temporal}/index"
        git add -A || exit 1
        git write-tree
    )
}

if ! actual="$(huella)"; then
    echo "N2 · no se puede calcular la huella del árbol: hace falta un repo git y que git add -A pueda leer todos los ficheros"
    exit 1
fi
if [ -f "$sello" ] && [ "$(cat "$sello")" = "$actual" ]; then
    echo "N2 · sin cambios desde el último verde (huella ${actual}): no se ejecuta nada"
    exit 0
fi

# La lista es opcional: un proyecto sin lectores declarados conserva la N1.
ordenes="scripts/comprobaciones-documentos.txt"
solo_documentos=0
if [ -f "$sello" ] && [ -f "$ordenes" ]; then
    anterior="$(cat "$sello")"
    if git cat-file -e "${anterior}^{tree}" 2>/dev/null; then
        cambios="$(mktemp)" || exit 1
        if git diff --no-ext-diff --no-renames --name-only -z "$anterior" "$actual" >"$cambios"; then
            solo_documentos=1
            while IFS= read -r -d '' ruta; do
                case "$ruta" in
                    docs/*) ;;
                    *.md) [[ "$ruta" != */* ]] || solo_documentos=0 ;;
                    *) solo_documentos=0 ;;
                esac
            done <"$cambios"
        fi
        rm -f "$cambios"
    fi
fi

comprobar() {
    if [ "$solo_documentos" -eq 0 ]; then
        echo "N2 · hay cambios desde el último verde: se ejecuta scripts/n1.sh"
        scripts/n1.sh
        return $?
    fi
    echo "N2 · hay cambios solo en documentos: lectores declarados"
    local orden ejecutadas=0
    while IFS= read -r orden || [ -n "$orden" ]; do
        [[ "$orden" =~ ^[[:space:]]*$ || "$orden" =~ ^[[:space:]]*# ]] && continue
        ejecutadas=$((ejecutadas + 1))
        echo "N2 · $orden"
        bash -c "$orden" || return 1
    done <"$ordenes"
    # Una lista vacía o con solo comentarios no concede un verde.
    [ "$ejecutadas" -gt 0 ] || scripts/n1.sh
}

if comprobar; then
    mkdir -p "$(dirname "$sello")" || exit 1
    printf '%s\n' "$actual" >"$sello" || exit 1
    echo "N2 · verde: sello guardado (huella ${actual})"
    exit 0
fi
echo "N2 · rojo: no se guarda el sello"
exit 1
