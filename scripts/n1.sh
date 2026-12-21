#!/usr/bin/env bash
# N1: comprobación rápida de cada plantilla de lenguaje del stack (formato, lint, tipos y tests
# no lentos), con su parte scripts/stack/<plantilla>/n1.sh.
# Uso: scripts/n1.sh [rutas de tests…]   (sin rutas: todos los tests rápidos)
# Cada ruta va a la plantilla que la tiene por suya, según scripts/stack/plantillas.txt: primero
# por su extensión y después por su carpeta. Una ruta de dos plantillas a la vez (en la lista, la
# misma extensión o carpetas que se solapan) o de ninguna es un error, no un reparto a ciegas.
# Una plantilla sin rutas suyas se comprueba sin tests (--sin-tests). Sale con 0 si todo pasa y
# con 1 si algo falla.
set -uo pipefail

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)" || exit 1
lista="scripts/stack/plantillas.txt"

# Las rutas, relativas a la raíz del repo; se calculan antes de cambiar de carpeta y con la
# ruta lógica ($PWD, como raiz), para que un enlace simbólico en el camino no las saque del repo.
relativas=()
for ruta in "$@"; do
    completa=$ruta
    if [[ $ruta != /* ]]; then
        completa="${PWD}/${ruta}"
    fi
    relativa="$(realpath -s -m --relative-to="$raiz" -- "$completa")" || exit 1
    if [[ $relativa == ".." || $relativa == ../* ]]; then
        echo "N1 · la ruta «${ruta}» está fuera del repo"
        exit 1
    fi
    relativas+=("$relativa")
done
cd "$raiz" || exit 1

# Las plantillas de lenguaje, en su orden, y lo que es de cada una.
plantillas=()
declare -A propias
if [ ! -r "$lista" ]; then
    echo "N1 · no se puede leer ${lista}: lo genera menairos con las plantillas de stack"
    exit 1
fi
while read -r plantilla resto || [ -n "${plantilla:-}" ]; do
    if [ -z "${plantilla:-}" ] || [[ $plantilla == \#* ]]; then
        continue
    fi
    if [ -n "${propias[$plantilla]+x}" ]; then
        echo "N1 · ${lista} repite la plantilla «${plantilla}»: cada una va en una sola línea"
        exit 1
    fi
    plantillas+=("$plantilla")
    propias[$plantilla]="${resto:-}"
done <"$lista"
if [ "${#plantillas[@]}" -eq 0 ]; then
    echo "N1 · ${lista} no tiene ninguna plantilla de lenguaje"
    exit 1
fi

# Las plantillas que reclaman una ruta en un nivel: por su extensión o por su carpeta.
reclaman() {
    local ruta=$1 extension=$2 plantilla patron
    local -a patrones
    for plantilla in "${plantillas[@]}"; do
        read -ra patrones <<<"${propias[$plantilla]}"
        for patron in "${patrones[@]}"; do
            if [ -n "$extension" ]; then
                if [[ $patron != */ && $patron == "$extension" ]]; then
                    echo "$plantilla"
                    break
                fi
            elif [[ $patron == */ && "${ruta}/" == "$patron"* ]]; then
                echo "$plantilla"
                break
            fi
        done
    done
}

# La plantilla dueña de una ruta: la de su extensión y, si ninguna, la de su carpeta. Sale con 1
# si no es de ninguna y con 2 si dos la reclaman en el mismo nivel (las escribe en una línea).
duena() {
    local ruta=$1 nombre sin extension
    local -a encontradas=()
    nombre=${ruta##*/}
    sin=${nombre#"${nombre%%[!.]*}"}
    extension=""
    if [[ $sin == *.* && $sin != *. ]]; then
        extension=".${sin##*.}"
    fi
    if [ -n "$extension" ]; then
        mapfile -t encontradas < <(reclaman "$ruta" "$extension")
    fi
    if [ "${#encontradas[@]}" -eq 0 ]; then
        mapfile -t encontradas < <(reclaman "$ruta" "")
    fi
    if [ "${#encontradas[@]}" -eq 0 ]; then
        return 1
    fi
    echo "${encontradas[*]}"
    if [ "${#encontradas[@]}" -gt 1 ]; then
        return 2
    fi
    return 0
}

duenas=()
for ruta in "${relativas[@]}"; do
    propietaria="$(duena "$ruta")"
    codigo=$?
    if [ "$codigo" -eq 1 ]; then
        echo "N1 · la ruta «${ruta}» no es de ninguna plantilla (ver ${lista})"
        exit 1
    fi
    if [ "$codigo" -ne 0 ] && [ "$codigo" -ne 2 ]; then
        echo "N1 · no se pudo saber de qué plantilla es la ruta «${ruta}» (código ${codigo})"
        exit 1
    fi
    if [ "$codigo" -eq 2 ]; then
        read -ra varias <<<"$propietaria"
        printf -v nombradas '«%s» y de ' "${varias[@]}"
        echo "N1 · la ruta «${ruta}» es de ${nombradas% y de } a la vez (ver ${lista}): cada fichero tiene una sola dueña"
        exit 1
    fi
    duenas+=("$propietaria")
done

resumen=()
fallo=0

# Ejecuta la parte de una plantilla: la anuncia, la corre y anota OK o FALLO.
paso() {
    local plantilla=$1
    shift
    echo "N1 · ${plantilla} · $*"
    if "$@"; then
        echo "OK"
        resumen+=("OK     ${plantilla}")
    else
        echo "FALLO"
        resumen+=("FALLO  ${plantilla}")
        fallo=1
    fi
    echo
}

for plantilla in "${plantillas[@]}"; do
    argumentos=()
    if [ "${#relativas[@]}" -gt 0 ]; then
        for i in "${!relativas[@]}"; do
            if [ "${duenas[$i]}" = "$plantilla" ]; then
                argumentos+=("${relativas[$i]}")
            fi
        done
        if [ "${#argumentos[@]}" -eq 0 ]; then
            argumentos=(--sin-tests)
        fi
    fi
    paso "$plantilla" "scripts/stack/${plantilla}/n1.sh" "${argumentos[@]}"
done

echo "Resumen N1:"
printf '  %s\n' "${resumen[@]}"

# Siempre 1 ante cualquier fallo, no el código de la parte.
if [ "$fallo" -ne 0 ]; then
    exit 1
fi
exit 0
