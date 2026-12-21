paso "npm ci, sin los scripts de los paquetes"
clon=${REPO##*/}
raiz=""
for carpeta in "$PWD" "$PWD/$clon" "$HOME/$clon" "/home/user/$clon" "/workspace/$clon"; do
  if grep -Fqs "\"$REPO\"" "$carpeta/menairos.toml"; then
    raiz=$carpeta
    break
  fi
done
if [[ -z $raiz ]]; then
  avisos+=("no se encontró el clon de $REPO: npm ci queda para la sesión")
elif [[ -e $raiz/npm-shrinkwrap.json || -L $raiz/npm-shrinkwrap.json ]]; then
  avisos+=("hay un npm-shrinkwrap.json en $raiz, que npm usaría en lugar de package-lock.json: no se instala")
elif [[ ! -f $raiz/package-lock.json ]]; then
  avisos+=("no hay package-lock.json en $raiz: npm ci queda para la sesión")
elif ! (cd "$raiz" && {{orden_npm}}); then
  avisos+=("npm ci falló en $raiz (¿el Node de .node-version, y el registro de npm entre los dominios permitidos?)")
fi
