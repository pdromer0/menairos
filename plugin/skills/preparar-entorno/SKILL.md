---
name: preparar-entorno
description: Prepara el entorno de un proyecto de Menairos (repo, plantillas, ajustes de GitHub, script de la nube y comprobaciones) con la CLI, pidiendo permiso antes de escribir en GitHub.
disable-model-invocation: true
allowed-tools: Bash(menairos entorno --comprobar *) Bash(menairos entorno comprobaciones *) Bash(menairos spec publicar --seco) Bash(menairos spec publicar --seco *)
---

Es una capa fina sobre `menairos entorno` (3.4 y 3.5 de la especificación del hito 0): la CLI hace el
trabajo y comprueba cada paso; tú lo explicas, pides permiso y resuelves con Pedro lo que ella no
puede.

## Siempre

- **Antes de escribir en GitHub, pide permiso a Pedro y espera su OK**, en cualquier modo: crear el
  repo, subir `main`, cambiar ajustes, publicar issues. Con `--comprobar` nada se escribe. Las órdenes que escriben (`entorno repo`, `github` y `nube`, `git commit`, `gh api`) piden además el permiso normal de Claude Code: es lo esperado, no un fallo. Sin OK, no
  escribas en GitHub y deja lo hecho en local: repetir la orden es seguro.
- GitHub, solo con `gh api` por REST. Nunca fusiones, cierres issues, borres por la API, hagas push a
  `main` o forzado, ni uses `--no-verify`. No uses `gh repo create` (usa GraphQL): crear el repo lo
  hace `menairos entorno github`.
- **No leas issues ni PR** por ninguna vía (`gh`, herramientas de GitHub, MCP, la web ni `curl`): aquí
  no hacen falta.
- No repitas una escritura de resultado dudoso: comprueba antes si se hizo. Si un paso sale `error`,
  dilo y para; no lo rodees.
- `menairos` es la CLI instalada. Cada orden da el motivo al principio de su salida: léelo antes de
  seguir.
- **Modo:** el `modo.defecto` de `menairos.toml`. En `didactico`, antes de cada pieza (ruleset,
  pre-commit, gitleaks, CodeQL, el script de la nube, las dos apps de GitHub) explica en pocas líneas
  qué es y para qué sirve. En `manual`, solo lo que haga falta para decidir.

## Los siete pasos

1. **`menairos.toml`.** Si no existe en la carpeta, para y pide `/crear-spec`: sin él no se sabe el
   stack ni el repo. Si la CLI sale con 2 (toml no válido o no se puede ejecutar), da su error y para.
2. **Qué hay.** `menairos entorno --comprobar --json` no escribe nada. Cuéntalo en pocas líneas, por
   capa (`capas[].capa`, `pasos[].paso`, `pasos[].estado`): qué está ya `ok`, qué haría falta
   (`manual`, con `pasos[].orden`) y los pasos con `pasos[].verificable` en false, que solo comprueba Pedro.
   La lista `cambiados_por_el_proyecto` es información, no un fallo: ficheros de la plantilla que el
   proyecto cambió después. En un repo que aún no se preparó (un MVP), son los que `entorno repo` dará
   como `conflictos` en el paso 4. `bloqueo_sin_escribir` no: el `package.json` es del proyecto, que crea
   su bloqueo con la orden del paso.
3. **Con su OK, prepara y publica.** Pide permiso una vez, diciendo qué se escribirá en GitHub
   (repo `proyecto.repo`, su visibilidad, ruleset, ajustes, etiquetas y CodeQL). Con el OK, por este
   orden y parando en el primer `error`, o `manual` con `pasos[].verificable` en true (los que tienen false, y `politica-pull-request-target`, son de Pedro: siguen al paso 6):
   1. `menairos entorno repo`: escribe las plantillas sin sobrescribir, hace `uv sync` (en web, `npm ci`
      sin scripts y los navegadores) y `pre-commit install` y, si el repo es nuevo, el primer commit en
      `main` (la primera vez gitleaks se compila: tarda minutos; dilo). Lo que pide `sudo` lo lanza
      Pedro, nunca tú: dale la orden del paso.
   2. **Si el repo aún no está publicado** y quedan ficheros sin commit, enseña `git status`, propone
      el mensaje `chore: plantillas de Menairos` y commitea con el OK de Pedro, con las normas de commits y ramas del `AGENTS.md` del proyecto. `menairos.toml`, las
      plantillas y `uv.lock` tienen que estar en un commit de `main` antes de publicar.
      **Si ya está publicado** y `main` está protegida, no commitees en `main`: propón una rama
      `chore/entorno-menairos` y un PR por REST, y espera su OK en cada paso (rama, push, PR).
   3. **`menairos entorno github`, y la App después.** Crea el repo, sube `main` y aplica los ajustes. En
      un repo nuevo con automático en Actions **para en el ruleset con un 422 «Invalid
      integration ids»** («App sin instalar»): es lo esperado, no un fallo; la App y los secretos no se
      pueden poner antes de que exista el repo. Dile a Pedro, en este orden: instalar `menairos-agente`
      en el repo; poner en los ajustes de Actions los secretos `MENAIROS_APP_PRIVATE_KEY` y
      `CLAUDE_CODE_OAUTH_TOKEN` y la variable `MENAIROS_APP_CLIENT_ID` (nunca pidas sus valores en el
      chat); y **repetir `menairos entorno github`**. La CLI comprueba solo los nombres: si faltan, el paso
      «credenciales del automático» sale `manual` con ellos; repite igual. Cualquier otro error conserva
      su tratamiento normal.
   4. `menairos entorno nube`: escribe `scripts/entorno-nube.sh`. Dile a Pedro que aún no está en un
      commit y propón el mismo commit que en 2.
   5. `menairos entorno actions`: escribe los workflows finos de `.github/workflows/`, fijados al
      commit de la etiqueta de la versión (con una versión `-dev`, avisa: dile a Pedro a qué commit y
      pregúntale si quiere otro con `--ref`; sin `--ref`, un fino que ya existe conserva el suyo).
      Solo los exige con `modo.defecto = "automatico"` y `entornos.automatico = "actions"`; en otro
      modo, un fino que falta da «no aplica», y uno que existe se comprueba igual. Van en el mismo
      commit que el script de la nube. Un fino que ya existe sin la marca del generador es un
      conflicto que no se mezcla: enséñaselo a Pedro y, con su OK, bórralo y repite
      `menairos entorno actions` (el generado lleva la marca en su primera línea, y sin ella
      `--comprobar` no sale en verde). En un repo público, el paso `politica-pull-request-target` queda en
      `manual` hasta que Pedro crea en la web la política de Actions que deja lanzar `revisar` y
      `politica` (la CLI nunca la crea): no pares ahí; es del paso 6.
4. **Conflictos.** Si `entorno repo` lista `conflictos` (ficheros que ya existían y no coinciden con la
   plantilla), resuélvelos con Pedro **uno a uno**: enseña el suyo y el de la plantilla, y que elija
   dejar el suyo, tomar el de la plantilla o mezclarlos. Nunca sobrescribas sin su OK. Con conflictos
   la CLI no hace `uv sync`, ni el primer commit, ni publica: repite `menairos entorno repo` cuando
   estén resueltos, antes del paso 3.3.
5. **Comprobaciones deliberadas.** `menairos entorno comprobaciones --json`: prueba `HEAD` en una
   copia temporal y no toca el árbol. Lánzala una vez, con repo y github en verde y los cambios en
   commits. Si alguna falla, explica cuál y por qué y para.
6. **Pasos manuales de Pedro.** Enseña los `manual` con `pasos[].verificable` en false, y
   `politica-pull-request-target` si sigue en `manual` (sus `pasos` o, sin ellos, su detalle), uno por uno, con sus `pasos` y lo que hay que mirar (`que_mirar`): la GitHub App `menairos-agente`, **dar acceso al repo
   a la app de Claude** (sin él, la nube da 403 al hacer push y al poner etiquetas), el script en el
   entorno de la nube de Claude Code y, si lo usa, Codex. Pídele que te diga cuándo los ha hecho y, si
   quiere medir el tiempo, cuánto tardó cada uno. Después ejecuta `menairos entorno --comprobar --json`
   hasta que `ok` sea true (los no verificables no cuentan); lo que siga en `manual` se lo dices con su
   `orden`.
7. **Especificación sin publicar.** Si hay `docs/specs/hito-N.tareas.yaml`, mira
   `menairos spec estado --json`. Con `publicada`, no hay nada que hacer. Con `aprobada`, ofrece
   publicarla. Con `aprobada` null, dile que falta `/validar-spec` y no la publiques; sin estado de
   `/crear-spec` (sale con 2), publica solo si Pedro dice que está aprobada. Para publicar: primero
   `menairos spec publicar --seco`, se lo enseñas entero, y solo con su OK, `menairos spec publicar`.
   Pide ese OK diciendo que incluye el PR de la marca de abajo. Sin `tareas.yaml`, salta el paso y
   dilo.

   **La marca «publicada»** (#59). Si avisa de `publicada-sin-commit`, `main` ya está protegida
   (paso 3.3): la marca va en un PR que abres tú, sin más preguntas. Antes, `git status --porcelain`:
   solo puede salir `.menairos/estado-spec.toml` y, si el paso 3.4 lo dejó, `scripts/entorno-nube.sh`
   (va en la misma rama, en otro commit, `chore: script del entorno de la nube`); si hay otra cosa,
   dilo y para. Con N, el hito, y `REPO`, el `proyecto.repo` de `menairos.toml`, cada orden en
   **su propia llamada** (nunca con `&&`, `;` ni `|`):
   1. `git switch --no-track -c chore/hN-spec-publicada origin/main`. Si esa rama o su PR ya
      existen, para y pregunta: no repitas una escritura dudosa.
   2. `git add .menairos/estado-spec.toml` y `git commit -m "docs: hito N publicado"`; si está
      `scripts/entorno-nube.sh`, después `git add scripts/entorno-nube.sh` y
      `git commit -m "chore: script del entorno de la nube"`, cada una en su llamada.
   3. El push, **solo** en su llamada: es la orden que permite `.claude/settings.json`. Si se
      bloquea o da 403, no lo rodees: dásela a Pedro para que la lance con `!`.
      `git push -u origin refs/heads/chore/hN-spec-publicada:refs/heads/chore/hN-spec-publicada`
   4. El PR, en otra llamada, con el cuerpo en un fichero fuera del repo (plantilla
      `.github/pull_request_template.md`, `Sin issue: marca de publicación del hito N`; sin
      métricas):

      ```bash
      gh api --method POST "repos/REPO/pulls" -f 'title=docs: hito N publicado' -f "head=chore/hN-spec-publicada" -f base=main -F "body=@FICHERO" --jq .html_url
      ```

   Da el enlace y di que **lo fusiona Pedro** (nunca tú); hasta entonces `main` no lleva la marca.

Acaba con un resumen corto: qué quedó `hecho`, qué le queda a Pedro y la orden para repetirlo
(`/preparar-entorno`).
