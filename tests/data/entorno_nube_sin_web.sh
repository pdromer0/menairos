#!/usr/bin/env bash
# Lo genera «menairos entorno» y no se edita: se pega en el entorno de la
# nube, con la plataforma en la segunda línea (export MENAIROS_NUBE=claude,
# o codex). No se ejecuta en el portátil. Con REF vacío, la rama por defecto.
MENAIROS=pdromer0/menairos
REF=v3.1.0
REPO=ejemplo/demo-app
UV_SYNC=si
ESPERA_MS=900000

set -uo pipefail

case "${MENAIROS_NUBE:-}" in
  claude | codex) ;;
  *)
    echo "Solo para la nube: pon «export MENAIROS_NUBE=claude» (o codex) en la segunda línea." >&2
    exit 2
    ;;
esac

fallos=()
avisos=()
paso() { printf '\n== %s\n' "$*"; }

# /usr/local/bin está en el PATH de la sesión; ~/.local/bin puede no estarlo.
if [[ -w /usr/local/bin ]]; then
  export UV_TOOL_BIN_DIR=/usr/local/bin
else
  export PATH="$HOME/.local/bin:$PATH"
fi

paso "CLI de Menairos (${REF:-rama por defecto})"
if ! { uv tool install --reinstall "git+https://github.com/${MENAIROS}${REF:+@$REF}" &&
  menairos --version; }; then
  fallos+=("la CLI de Menairos (¿está releases.astral.sh entre los dominios permitidos?)")
fi

if [[ $MENAIROS_NUBE == claude ]]; then
  paso "Plugin de Menairos (${REF:-rama por defecto})"
  export CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1
  if ! { claude plugin marketplace add "${MENAIROS}${REF:+#$REF}" </dev/null &&
    claude plugin install menairos@menairos </dev/null; }; then
    fallos+=("el plugin de Menairos")
  fi

  paso "Tiempo máximo de los comandos: $((ESPERA_MS / 60000)) min"
  python3 - "$ESPERA_MS" <<'PY' || avisos+=("no se amplió el tiempo máximo de los comandos")
import json
import sys
from pathlib import Path

ruta = Path.home() / ".claude" / "settings.json"
datos = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
datos.setdefault("env", {}).update(
    {"BASH_DEFAULT_TIMEOUT_MS": sys.argv[1], "BASH_MAX_TIMEOUT_MS": sys.argv[1]}
)
ruta.parent.mkdir(parents=True, exist_ok=True)
ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(ruta)
PY
else
  paso "Codex: no se instala el plugin, y el tiempo máximo no se cambia"
fi

if [[ $UV_SYNC == si ]]; then
  paso "uv sync"
  clon=${REPO##*/}
  raiz=""
  for carpeta in "$PWD" "$PWD/$clon" "$HOME/$clon" "/home/user/$clon" "/workspace/$clon"; do
    if grep -Fqs "\"$REPO\"" "$carpeta/menairos.toml"; then
      raiz=$carpeta
      break
    fi
  done
  if [[ -z $raiz ]]; then
    avisos+=("no se encontró el clon de $REPO: uv sync queda para la sesión")
  elif ! (cd "$raiz" && uv sync --frozen); then
    avisos+=("uv sync falló en $raiz")
  fi
fi

paso "gh"
gh --version || avisos+=("falta gh: la sesión no podrá usar la API de GitHub")

paso "Resumen"
for aviso in "${avisos[@]}"; do echo "aviso: $aviso"; done
for fallo in "${fallos[@]}"; do echo "FALLO: $fallo" >&2; done
if ((${#fallos[@]})); then exit 1; fi
echo "Entorno de Menairos preparado."
