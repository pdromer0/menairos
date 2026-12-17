---
name: validar-spec
description: Valida la especificación de un hito con la capa 1 sin modelo, un revisor con contexto limpio (Claude o Codex) en dos rondas como mucho (con un cierre corto de la ronda 2 si caben sus bloqueantes), la aprobación de Pedro y la publicación.
disable-model-invocation: true
allowed-tools: Bash(menairos spec validar) Bash(menairos spec validar *) Bash(menairos spec estado) Bash(menairos spec estado *) Bash(menairos spec revision preparar *) Bash(menairos spec revision guardar *) Bash(menairos spec publicar --seco) Bash(menairos spec publicar --seco *) Bash(git status *) Bash(git diff *) Bash(git log *)
---

Argumentos: $ARGUMENTS

Es una capa fina sobre `menairos spec` (4.3 de la especificación del hito 0): la CLI comprueba y
guarda; tú llevas la conversación con Pedro y aplicas lo que decida. `--hito N` elige el hito; sin
él es el último con `hito-N.tareas.yaml`. Si viene en los argumentos, pásalo a todas las órdenes
`menairos spec` (menos a `spec estado`, que no lo admite).

## Siempre

- **Decide Pedro.** Cada hallazgo lo acepta o lo rechaza Pedro. Preguntas cerradas (2 a 4 opciones,
  la recomendada primero y una vía abierta), como mucho tres preguntas por turno.
- **El revisor tiene el contexto limpio.** Recibe solo el `encargo` que da la CLI, literal: ni la
  conversación, ni tu opinión, ni un resumen, ni indicaciones tuyas sobre qué mirar o callar. No
  revises tú en su lugar.
- **El informe lo escribe la CLI.** En `docs/specs/revision-hito-N.md` solo cambias lo que va tras
  `**Estado:**` (`resuelto` o `descartado: motivo`): nunca el texto de un hallazgo, su id ni la
  cabecera. No lo borres: eso lo hace Pedro. No edites `.menairos/estado-spec.toml`.
- **En GitHub, lo único que escribes es la publicación** (`menairos spec publicar`), con el OK de
  Pedro. Nunca `git push`, ni `gh`, ni leer issues o PR, ni `--no-verify`. No crees el repo.
- `menairos` es la CLI instalada. Cada orden da el motivo si falla: léelo antes de seguir. Si sale
  con 2, da su error y para (salvo lo que se dice de Codex y de `spec aprobar`).

## Empezar o reanudar

1. Si no existe `menairos.toml`, para: pide `/crear-spec`.
2. Si `git status` muestra cambios sin commit, léelos y pregunta a Pedro si valen antes de seguir.
3. Pasa la capa 1. Después, si ya existe el informe del hito, léelo y sigue donde quedó:

| El informe | Sigues en |
| --- | --- |
| No existe | Capa 2 |
| Ronda 1 con algún hallazgo `abierto` | Aplicar los hallazgos |
| Ronda 1 sin nada `abierto` y con algún bloqueante `resuelto` | Capa 2 (segunda ronda) |
| Ronda 2 con bloqueantes `abierto` y el último commit es «docs: arregla los bloqueantes de la ronda 2 del hito N» | `cierre.md`, paso 2 |
| Ronda 2 con algún hallazgo `abierto` | Segunda ronda, paso 2 |
| Cualquier otro caso | Aprobar y publicar |

## Capa 1

`menairos spec validar --json`. Con errores que no sean E15, enséñalos y para: corrígelos con Pedro
(solo lo que acepte) y repite; no pases a la capa 2 con errores. **E15 no para aquí:** son los
bloqueantes y las paradas abiertos del informe (o un informe roto, que se enseña a Pedro). Cuenta
los avisos en una línea cada uno; un A05 es una fase de `/crear-spec` a revisar.

## Capa 2

1. `menairos spec revision preparar --json`. Si `ok` es false, da sus `errores` y no sigas: con
   `motivo` `capa-1`, vuelve a la capa 1; con `ronda`, mira la tabla; con `formato`, el informe del
   disco está roto y lo mira Pedro.
2. Según `revisor`:
   - **`claude`:** lanza el subagente `menairos:revisor-spec` (Opus, solo lectura, contexto limpio)
     y pásale como encargo **el campo `encargo`, literal y nada más**. Espera su informe. Escríbelo
     tal cual, sin tocar nada, en un fichero fuera del repo (la carpeta temporal de la sesión o
     `/tmp`) y ejecuta `menairos spec revision guardar --de FICHERO`.
     Si sale con 1 porque **no cumple el formato**, pídeselo **una sola vez** más: otro
     `menairos:revisor-spec` con el mismo `encargo`, la lista de problemas y su informe anterior,
     y que lo devuelva entero. Si vuelve a fallar, di a Pedro los problemas y para; no lo arregles
     tú.
   - **`codex`:** dile a Pedro que se envían los documentos a OpenAI y ejecuta
     `menairos spec revision codex`, en segundo plano porque puede tardar. Guarda el informe solo y
     ya pide una vez que se rehaga. Si sale con 2 porque **Codex no está disponible** (no está, sin
     sesión, sin cuota), dilo y **ofrece usar Claude**; solo con su OK, haz lo de `claude` con el
     `encargo`. Si sale con 1, da los problemas y para.
3. Enseña el informe por secciones, en pocas líneas por hallazgo, y haz el commit solo de ese
   fichero: `git add docs/specs/revision-hito-N.md` y
   `git commit -m "docs: revisión del hito N, ronda R"`.

## Aplicar los hallazgos

Por este orden, y sin tocar un documento antes de que Pedro decida:

1. **Bloqueantes** y **Mejoras:** di qué pasa y qué se propone; Pedro elige aplicar (como se
   propone o a su manera) o rechazar. Aplica solo lo aceptado y márcalo `resuelto`; lo rechazado,
   `descartado: motivo`, con su motivo (una mejora para más adelante, también).
2. **Preguntas para Pedro:** pregúntaselas. Aplica lo que su respuesta cambie.
3. **Predicción de paradas:** son **preguntas adelantadas**, la que trae cada «Cambio».
   Pregúntalas todas. Una sin respuesta se queda `abierto`, y no se aprueba ni se publica (E15).
4. Cada respuesta a una pregunta o a una parada queda en `docs/specs/hito-N.md`, en una sección
   `## Decisiones de Pedro` (antes de «Validación funcional»; créala si no está), un punto por
   respuesta con el id del hallazgo. **Quien implementa solo lee las secciones que enlaza su tarea:**
   añade `hito-N.md#decisiones-de-pedro` a la `especificacion` de cada tarea a la que afecte una
   respuesta. Marca el hallazgo `resuelto`, o `descartado: motivo`.
5. `menairos spec validar` sin errores (solo vale el E15 de una parada que Pedro deje sin
   responder) y commit de lo que cambiaste: `docs: cambios de la revisión del hito N, ronda R`.
   Con alguna sin responder, para ahí.

## Segunda ronda

1. Hay segunda ronda si la primera dejó algún bloqueante que no se descartó: con todo tratado,
   vuelve a «Capa 2». Si no hubo ninguno, ve a «Aprobar y publicar».
2. En la ronda 2, enseña sus bloqueantes. Pedro puede rechazar uno (`descartado: motivo`). Si
   quedan 3 o menos, ninguno cambia el alcance ni contradice una decisión suya y él lo acepta,
   sigue `${CLAUDE_PLUGIN_ROOT}/skills/validar-spec/cierre.md`. **Si no, y si queda alguno
   `abierto`, para:** se vuelve a `/crear-spec` (que reabre la fase que toque). Cuando esté
   rehecho, Pedro borra `docs/specs/revision-hito-N.md` y lanza `/validar-spec` otra vez. No
   apliques tú esos cambios, ni apruebes, ni publiques.
3. Sin bloqueantes abiertos, trata el resto como en «Aplicar los hallazgos». No hay tercera ronda:
   la revisión corta de `cierre.md` no es una, y no se guarda en el informe.

## Aprobar y publicar

1. Resume qué cambió y pide el OK de Pedro a la especificación.
2. Con su OK: `menairos spec aprobar`. Si sale con 1, da sus motivos. Si sale con 2 porque no hay
   estado de `/crear-spec`, dilo y sigue sin la marca. Si la anotó, commit:
   `docs: aprueba la especificación del hito N`.
3. `menairos spec publicar --seco` y enséñaselo entero. Si el error es `sin-repo`, la
   especificación **queda aprobada y la publica `/preparar-entorno`** cuando cree el repo: dilo y
   acaba aquí.
4. Con otro OK de Pedro, `menairos spec publicar`. Si falla, da los errores: repetirla es seguro.
5. Si avisa de `publicada-sin-commit`, propón el commit `docs: hito N publicado`; si `main` está
   protegida, va en una rama y un PR, que decide Pedro: aquí no se sube nada.
6. **Backlog.** Si algún título de `hito-N.tareas.yaml` acaba en `Corrige T-05-D1, #M` (lo escribe
   `/crear-spec --siguiente`: la tarea corrige una decisión cuyo issue está en Backlog), di qué
   issues cubre la publicación y, por cada uno, da estas órdenes (`K` es el issue de la tarea, que
   da `spec publicar`; `REPO`, el de `menairos.toml`):
   `gh api --method POST "repos/REPO/issues/M/comments" -f "body=Cubierto por #K (T-xx del hito N)."`
   y, solo si esa sale bien, `gh api --method PATCH "repos/REPO/issues/M" -f state=closed`.
   **Esas órdenes no las ejecutas tú** ni lees esos issues: las lanza Pedro. Si el título no trae
   número (`Corrige T-05-D1`), dilo: el issue se cierra a mano. Sin publicación, no hay nada que cubrir.
