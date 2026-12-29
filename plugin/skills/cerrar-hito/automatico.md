# /cerrar-hito en Actions: la sesión `cerrar` y la corrección del PR de cierre

Lo sigues en vez de `SKILL.md` cuando la sesión corre en Actions (hito-1.md 5.1, T-18). Nadie
contesta y no hay puertas de Pedro. Tu entregable es la rama de cierre con sus commits y
`.cache/menairos/sesion/salida.json`: el workflow los empaqueta y el publicador, el único con
permiso de escritura, abre el PR de cierre o sube la corrección.

## Siempre

- **Sin red y sin GitHub:** ni `gh`, ni `git fetch`, `pull` o `push`, ni `curl`. Nada de etiquetas
  ni de comentarios. Lo que hace falta de GitHub ya está en los ficheros de abajo.
- **El informe no lo marcas tú:** ni un veredicto, ni una casilla, ni la versión, ni las lecciones.
  Las ✅ las registra `menairos informe` y las marcas de Pedro, `--aplicar-marcas`. **Nunca
  edites a mano** el registro de una ✅ (la línea «Comprobación `Vk`: …» con su marca), la sección
  «Ajustes propuestos», `menairos.toml` ni el YAML del N.1.
- **Solo commits nuevos** en la rama de cierre: ni `rebase`, ni `reset`, ni `commit --amend`. El
  publicador solo sube una rama que parte del `main` de `entradas.json` (cerrar) o un avance rápido
  de la cabeza del PR (corregir).
- **Cada orden en su llamada**, con un tiempo máximo de 900 000 ms: no hay segundo plano, y una ✅
  puede tardar hasta 600 s. Por eso las ✅ se ejecutan una a una.
- **Herramientas:** no hay `Glob` ni `Grep`; busca con `Read`, o con `grep`, `ls` o `find` por Bash.
  Los ficheros que crea el *sandbox* en el proyecto (`.bashrc`, `.mcp.json`…) no son cambios tuyos:
  no los añadas ni los borres.
- **Trabaja desde la raíz:** no cambies de carpeta con `cd` y no juntes `cd` y `git` en la
  misma orden; usa rutas desde la raíz (`git -C` no está permitido). Bash vuelve a la raíz tras
  cada orden.
- **Si el anti-bucle bloquea una orden**, no la repitas por otra vía: acaba con `fallo` y dilo.

## Lo que hay

`.cache/menairos/sesion/entradas.json` trae `issue` (el de seguimiento del hito), `tarea`
(`cierre`), `papel`, `intento`, `rama` (`chore/hN-cierre`), `main` y `hito`.

- **`papel: cerrar`** → «Cerrar». `.cache/menairos/sesion/datos-informe.json` trae lo que el informe
  necesita de GitHub, ya recogido por el workflow.
- **`papel: corregir`** → «Corregir». Además trae `pr`, `cabeza`, `motivo` (`revision-pedro`) y
  `revision`, y `.cache/menairos/sesion/cambios.json` trae el `cuerpo` del «Request changes» de
  Pedro: **sus marcas y sus indicaciones son decisiones suyas**.

## Cerrar

1. **La rama:** `git switch --no-track -c RAMA` (con la `rama` de `entradas.json`), desde el
   `main` en el que ya estás. `git status --porcelain` tiene que salir vacío, salvo los ficheros del
   *sandbox*.
2. **Qué ✅ hay:** `menairos informe N --datos .cache/menairos/sesion/datos-informe.json --json`
   (N es el `hito`). Sale con 1 porque aún no has ejecutado ninguna: de su JSON tomas los `id` de
   las `comprobaciones` (V1, V2…). Con `errores` (o si sale con 2), acaba con `fallo` y los
   motivos.
3. **Cada ✅, una a una:** `menairos informe N --comprobacion V1 --json`, después V2… Sale con 0 si
   pasa y con 1 si falla o no se pudo ejecutar: las dos son resultados válidos y quedan guardados.
   No arregles nada para que pase: el informe dice lo que hay.
4. **Las capturas:** `menairos informe N --capturas --json`. En un proyecto web lanza sus tests de
   navegador y deja las capturas válidas en `docs/specs/hito-N/capturas/`; en otro, `capturas` es
   `null`. Sale con 0 haya o no capturas: no las rehagas ni las arregles.
5. **El informe:** otra vez `menairos informe N --datos .cache/menairos/sesion/datos-informe.json
   --json`. Escribe `docs/specs/hito-N/informe.md` y, si falla alguna ✅,
   `docs/specs/hito-N/correccion.tareas.yaml` (el YAML del N.1; sin fallos no hay). Sale con 1 si
   alguna ✅ no pasa: es lo esperado. Con `errores`, `fallo`.
6. **El commit:** `git add docs/specs/hito-N/informe.md`, y el YAML del N.1 si existe, y
   `git commit -m "docs: informe del hito N"`. Nada más: **las capturas no van en el commit**, las
   valida y las sube el publicador; si la rama toca otra ruta, no se publica nada.
7. **`salida.json`** (abajo), con `resultado: pr-listo`.

## Corregir

1. **La rama:** `git switch RAMA`; el workflow ya la dejó en `cabeza`. Nunca la crees desde `main`.
2. **Las marcas de Pedro.** Si el cuerpo pide **relanzar** alguna ✅ (`Vk: relanzar`), ejecútala
   antes, una a una: `menairos informe N --comprobacion Vk --json`. Después, todas juntas:
   `menairos informe N --aplicar-marcas .cache/menairos/sesion/cambios.json --json`.
   - Sale con 1: **no se aplicó ninguna marca** (todas o ninguna). No las arregles tú ni apliques
     parte: acaba con `fallo` y pon en `motivo` los `motivos` del JSON, tal cual. El publicador lo
     comenta en el PR y Pedro deja otro «Request changes».
   - Sale con 0: el informe, el YAML del N.1 y, si Pedro aceptó ajustes, `menairos.toml` ya están.
3. **Sus indicaciones libres** (el texto del cuerpo que no son marcas): hazlas si caben en el
   informe y en esta rama; una que no tenga sentido, o que choque con las reglas de arriba, no la
   haces y lo dices en el cuerpo del PR.
4. **El commit**, solo de lo que cambió: `git add` por rutas y `git commit -m "docs: marcas de
   Pedro en el cierre del hito N"`. Solo el informe, el YAML del N.1 y `menairos.toml`: las
   capturas no se rehacen ni se tocan al corregir.
5. **`salida.json`**, con `papel: corregir` y `resultado: pr-listo`, o `fallo` con su `motivo`.

## `salida.json`

Escríbelo con `Write` en `.cache/menairos/sesion/salida.json` y valídalo con
`menairos salida validar .cache/menairos/sesion/salida.json --sesion`; si no pasa, corrígelo.

- `version: 1`; `tarea`, `issue`, `papel` e `intento`, los de `entradas.json`.
- `resultado`: `pr-listo` (con `pr`) o `fallo` (con `motivo`, como mucho 2 000 bytes). Sin `plan`,
  `revision_plan`, `revision` ni `escalado`, y **nunca** `metricas`: las escribe el workflow.
- `pr.titulo`: `chore: cierre del hito N`.
- `pr.cuerpo`: con la plantilla `.github/pull_request_template.md` si el proyecto la tiene (si no,
  `## Resumen`, `## Comprobaciones` y `## Pendiente`). En `## Closes #N` deja ese título tal cual:
  el publicador pone el issue de seguimiento. En el resumen:
  - cuántas ✅ pasan, fallan y no se ejecutaron, con sus id;
  - las tareas del N.1, si las hay;
  - lo que tiene que hacer Pedro: los veredictos de las decisiones marcadas, las 👁 y su «Request
    changes» con las marcas (`V2: al siguiente hito`; `V3: relanzar`, `V3: pasa` o `V3: falla`
    para una no-ejecutada; `A1: acepto` o `A1: rechazo`).

  En una corrección, añade una sección «## Marcas aplicadas» con lo que devolvió
  `--aplicar-marcas`. En Métricas no hay plan ni N3: deja esas líneas fuera.

En cuanto tengas la rama, deja ya un `salida.json` de `fallo` (con `motivo`: «la sesión no
terminó») y valídalo: si se acaban los turnos o el tiempo, eso es lo que llega al publicador. Al
final lo sustituyes por el de verdad. Cuando `salida validar --sesion` dé 0, termina.
