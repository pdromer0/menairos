"""Congela lo que decide ``politica`` en la v3.1.1 para un proyecto solo Python (T-17).

Se ejecuta una vez, con el código y las ayudas de los tests de la etiqueta v3.1.1 y los
escenarios de hoy (``tests/ayuda_politica_v311.py``), así, desde la raíz del repo:

    v311=$(mktemp -d) && git archive v3.1.1 | tar -x -C "$v311"
    solo=$(mktemp -d) && cp tests/ayuda_politica_v311.py "$solo"
    GIT_CONFIG_GLOBAL=/dev/null PYTHONPATH="$solo:$v311/tests:$v311/src" \\
        python -I tests/data/politica_v311/congelar.py \\
        > tests/data/politica_v311/decisiones.json

Con ``-I`` Python no mira el directorio actual ni ``PYTHONPATH``, así que la ruta se
pone a mano: primero los escenarios, después las ayudas y el código de la v3.1.1.

Se volvió a ejecutar igual, con el código de la v3.1.1, al añadir los escenarios
``enlace:`` (#182): los de antes salieron idénticos y los nuevos registran lo que
decidía la v3.1.1, que ``test_politica_v311.py`` ya no espera.
"""

import json
import os
import sys

for carpeta in reversed(os.environ["PYTHONPATH"].split(os.pathsep)):
    sys.path.insert(0, carpeta)

from ayuda_politica_v311 import todas  # noqa: E402

import menairos  # noqa: E402

if __name__ == "__main__":
    print(f"menairos de {menairos.__file__}", file=sys.stderr)
    json.dump(todas(), sys.stdout, ensure_ascii=False, indent=1, sort_keys=True)
    sys.stdout.write("\n")
