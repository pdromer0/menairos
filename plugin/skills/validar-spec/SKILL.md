---
name: validar-spec
description: Valida la especificación de un hito con la capa 1 sin modelo y el bucle de revisor (Claude o Codex) y solucionador con contexto limpio, que corre sin preguntar a Pedro hasta un único informe; después, la aprobación de Pedro y la publicación.
disable-model-invocation: true
allowed-tools: Bash(menairos spec validar) Bash(menairos spec validar *) Bash(menairos spec estado) Bash(menairos spec estado *) Bash(menairos spec bucle siguiente *) Bash(menairos spec bucle empezar *) Bash(menairos spec bucle revision *) Bash(menairos spec bucle codex *) Bash(menairos spec bucle solucion *) Bash(menairos spec bucle responder *) Edit(./.cache/menairos/bucle/**) Write(./.cache/menairos/bucle/**) Bash(menairos spec publicar --seco) Bash(menairos spec publicar --seco *) Bash(git status *) Bash(git diff *) Bash(git log *)
---

Argumentos: $ARGUMENTS

Es una capa fina sobre `menairos spec` (4.3 de la especificación del hito 0 y «El bucle» del hito 2):
la CLI decide la vuelta, comprueba, guarda y hace los commits; tú lanzas al revisor y al solucionador
y le llevas el informe a Pedro. `--hito N` elige el hito; sin él es el último con
`hito-N.tareas.yaml`. Si viene en los argumentos, pásalo a todas las órdenes `menairos spec` (menos a
`spec estado`, que no lo admite).

## Siempre

- **Hasta el informe no se pregunta a Pedro.** Solo en dos casos: Codex no está disponible, o hay
  cambios sin commit que no son del bucle (`ajenos`). Lo demás lo deciden el bucle y el solucionador;
  lo que es de Pedro llega en el informe.
- **El revisor y el solucionador tienen el contexto limpio.** Cada uno recibe solo el `encargo` que da
  la CLI, literal: ni la conversación, ni tu opinión, ni un resumen, ni indicaciones tuyas sobre qué
  mirar, decidir o callar. No revises ni arregles tú en su lugar.
- **El informe y el estado los escribe la CLI.** No edites `docs/specs/revision-hito-N.md`,
  `.menairos/bucle-hito-N.json` ni `.menairos/estado-spec.toml`, y no hagas commits del bucle: los hace
  `menairos spec bucle`. Un informe de antes del hito 2 lleva sus estados como `resuelto` o
  `descartado: motivo`; tampoco lo tocas.
- **En GitHub, lo único que escribes es la publicación** (`menairos spec publicar`), con el OK de
  Pedro. Nunca `git push`, ni `gh`, ni leer issues o PR, ni `--no-verify`. No crees el repo.
- `menairos` es la CLI instalada. Cada orden da el motivo si falla: léelo antes de seguir. Si sale
  con 2, da su error y para (salvo lo que se dice de Codex y de `spec aprobar`).

## Empezar o reanudar

1. Si no existe `menairos.toml`, para: pide `/crear-spec`.
2. `menairos spec bucle siguiente --json`, **antes de la capa 1**: si la sesión se cortó a mitad de
   un paso, lo que dejó sin commit puede tener la capa 1 en rojo, y es `siguiente` quien lo dice.
3. Con el árbol limpio, pasa la capa 1.
4. El `accion` de `siguiente` dice dónde sigues; si se cortó la sesión, la misma vuelta, sin repetir
   una revisión guardada:

| `accion` | Sigues en |
| --- | --- |
| `empezar` | `menairos spec bucle empezar --json` y otra vez `siguiente` |
| `revisar`, `clasificar` o `aplicar` | El bucle |
| `informe` | El informe |
| `cerrado` | Aprobar y publicar |

Si `ok` es false, da sus `errores` y para. Con `motivo` `ajenos`, enséñale a Pedro qué cambios son y
pregúntale qué hace con ellos (los guarda él en un commit o los aparta); tú no los tocas. Si pueden
ser lo que dejó un paso cortado (un arreglo a medias o los ficheros del bucle), la CLI lo dice y da
la orden para apartarlos: dásela tal cual. Cuando el árbol esté limpio, vuelve a `siguiente`.

## Capa 1

`menairos spec validar --json`. Con errores que no sean E15, enséñalos y para: el bucle no empieza
con la especificación en rojo. **E15 no para aquí:** son los bloqueantes y las paradas abiertos del
informe (o un informe roto, que se enseña a Pedro). Cuenta los avisos en una línea cada uno; un A05
es una fase de `/crear-spec` a revisar.

## El bucle

Repite hasta que `accion` sea `informe` o `cerrado`. Cada orden se pide con `--json`; si `ok` es
false, mira su `motivo`. Da a Pedro una línea por paso (vuelta, `evento`, `cuentan`) y sus `avisos`.
Si trae `escaladas`, dile que la CLI se las pasa sin aplicarlas: son suyas aunque las decidiera el
solucionador.
Antes de escribir en `.cache/menairos/bucle/` un fichero que ya existe y no has leído en esta
sesión, léelo con `Read`: `Write` no pisa lo que no ha leído.

1. **`revisar`**, según `revisor`:
   - **`claude`:** lanza el subagente `menairos:revisor-spec` (Opus, solo lectura) y pásale como
     encargo **el campo `encargo`, literal y nada más**. Escribe con `Write` lo que devuelva, tal
     cual, en `.cache/menairos/bucle/revision.md` (la carpeta de trabajo, que el bucle no cuenta
     como cambio) y ejecuta `menairos spec bucle revision --de FICHERO --json` con esa ruta. Con `motivo` `formato`, pídeselo **una sola
     vez** más: otro `menairos:revisor-spec` con el mismo `encargo`, los `errores` y su respuesta
     anterior, y que la devuelva entera. Si vuelve a fallar, di los problemas a Pedro y para.
   - **`codex`:** `menairos spec bucle codex --json`, en segundo plano porque puede tardar (se
     envían los documentos a OpenAI, como pide `menairos.toml`). Ya pide una vez que se rehaga. Si
     sale con 2 porque **Codex no está disponible** (no está, sin sesión, sin cuota), dilo y
     **ofrece usar Claude**; solo con su OK, haz lo de `claude` con el `encargo` de `siguiente`.
2. **`clasificar`** y **`aplicar`:** lanza el subagente `menairos:solucionador-spec` con el `modelo`
   que da la orden y pásale **el campo `encargo`, literal y nada más**. Escribe su respuesta en
   `.cache/menairos/bucle/solucion.md` y ejecuta `menairos spec bucle solucion --de FICHERO --json`. Con `motivo`
   `respuesta`, lanza otro con **el campo `reintento`, literal y nada más** (lleva los `errores` y su
   respuesta) y guarda lo que devuelva igual. **Dos reintentos como mucho:** si el segundo falla, o
   `reintento` es `null`, di los `errores` a Pedro y para.
3. Vuelve a `menairos spec bucle siguiente --json`.

**El bucle para con su motivo** cuando un arreglo deja la capa 1 en rojo (`capa-1`) o el
solucionador toca otra cosa (`cambios`): la CLI lo deshace con `git stash` y `guardado` dice dónde
quedó. Dile a Pedro el motivo y los `errores` y para; al reanudar, el paso se repite. No lo arregles
tú. Con `estado`, el bucle no está en ese paso: vuelve a `siguiente`.

## El informe

1. Enséñale a Pedro `docs/specs/revision-hito-N.md`, la validación en curso: el resumen, las
   preguntas de Pedro, cada una con su contexto, sus opciones con su consecuencia y la
   recomendación; lo resuelto por clase (con lo que `Mirar` marca), lo aparcado, con la pregunta de
   la que depende, y lo que quedó sin resolver. Las paradas son **preguntas adelantadas**:
   mientras una siga sin respuesta, no se aprueba ni se publica (E15). El resumen trae las
   métricas, con su tiempo medido por marcas de hora que anota la CLI (cota superior: cuenta sus
   pausas). Si no cuadra, puede cambiar esa línea por «N min (corregido por Pedro; medido: M min)»:
   la CLI la respeta y lo deja dicho.
2. Sus respuestas, todas en un mensaje, de tres formas: `V4-R-13: b`, `V4-R-13: otra cosa: …` y
   `revoco V4-R-12: …`. **Las aplica la CLI, no tú:** escribe su mensaje tal cual, sin
   interpretarlo, en `.cache/menairos/bucle/respuestas.md` y ejecuta
   `menairos spec bucle responder --de FICHERO --json`. No toques los documentos por él.
3. Enséñale lo que da: `rechazadas` (una mala o de un id desconocido no cambia nada y las demás sí
   se aplican; dile cuáles y por qué), `registro` (dónde queda cada una), `reabiertas`,
   `desbloqueadas`, `avisos` (lo que Pedro decidió y dependía de lo revocado, que sigue
   suyo) y `esperando`. Si `ok` es false, mira su `motivo` (`respuestas` o `registro`): no se
   cambió nada.
4. Vuelve a `menairos spec bucle siguiente --json`: sigue **la pasada**, con las mismas órdenes
   (`clasificar`, `aplicar`, `revisar`). Decide primero lo desbloqueado o reabierto y revisa solo lo
   que cambió. Si sale un bloqueante nuevo, vuelve al informe sin arreglarlo.
5. Lo que Pedro no responde sigue siendo suyo: no se aprueba ni se publica.
6. Si Pedro pide **otra validación**, `menairos spec bucle empezar --json` y vuelve al bucle. Con
   preguntas suyas sin responder no empieza: díselo.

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
