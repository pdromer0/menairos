# `/crear-spec --siguiente`: especificar el hito N+1

Lo lees con `--siguiente` y, tras un `/clear` o en otra sesión, siempre que `hito_actual` de
`menairos spec estado --json` no sea null. Aquí cambia solo lo que dice este texto: las reglas de
«Siempre» (con `bloques.md`), el ciclo de «Cada fase» y «Volver atrás» de `SKILL.md` siguen valiendo, y los pasos 1 a 4
de «Empezar o reanudar» se sustituyen por los de abajo y por «Qué lees». `N` es el hito cerrado y `N+1` el que se
especifica (`siguiente` del JSON, o `hito_actual`). Solo se recorren las fases 7 y 8 y las que Pedro
reabra o queden «a revisar».

## Empezar

1. `--siguiente` no va con `--mvp`: si vienen los dos, dilo y para.
2. **Rama.** Si la primera línea de `git status -sb` dice que la rama es `main` y `git remote` lista
   `origin`, propón a Pedro crear la rama `docs/hito-N+1` antes del primer commit (`git switch -c`,
   que le pide permiso: ese es su OK), porque `main` suele estar protegida y la especificación no se
   puede subir a ella. Tú no subes nada: el push y el PR los decide Pedro. Sin su OK, sigue en la
   rama actual.
3. `menairos spec siguiente --json`.
   - Sale con 1 (`errores`: el hito no está cerrado, falta el informe…): dalos y para. Cerrar el hito
     es cosa de Pedro (`/cerrar-hito`), y si ya lo cerró, de actualizar la copia (`git pull`).
   - Sale con 2: da su error y para. Si dice dónde está el proyecto, pide a Pedro que abra Claude Code
     en esa carpeta y relance `/crear-spec --siguiente`.
   - Sale con 0: di qué hito se abre y la `version` que cerró el anterior. Con `estado_creado`, no
     había estado: las fases 1 a 6 quedan «anteriores al estado» y no se rehacen. Da los `avisos`;
     con fallos `[!]` (`fallos`), antes de este hito va el mini-hito de corrección, y Pedro decide si
     sigues.
   - Con `cambiado`, haz el commit `git add -A` y `git commit -m "docs: abre el hito N+1"`. Repetir la
     orden es seguro: sin `cambiado`, no hay nada que guardar.
   - Con `cambios` (no null), el hito escribe lo que cambia en `docs/producto.md` y `docs/diseno.md` como
     un diff, en ese fichero: lee «Cambios como diff».
4. `menairos spec estado --json` y sigue por `fase_actual`.

## Qué lees

`docs/hitos.md`, el informe `docs/specs/hito-N/informe.md` (decisiones, desviaciones y pendientes;
los `corregir` y los fallos ya vienen en el JSON) y `docs/abiertas.md`. También **los ficheros de
`preparacion` del JSON** (`docs/specs/hito-N+1-*.md`: lo que se escribió del hito antes de
especificarlo), sin que Pedro tenga que decirlo; si la lista está vacía, no hay ninguno. Para la
fase en curso, `docs/producto.md`, `docs/diseno.md` y `docs/specs/hito-N+1.md` (no el `hito-1.md`), con los `resumen`
de las fases cerradas. Si `git status` muestra cambios sin commit, son de una fase cortada: léelos y
pregunta si los da por buenos. Un documento largo se lo das a un subagente de solo lectura. **Las lecciones del método no entran en este hito**: van a Menairos.

## Cambios como diff

Si `cambios` de `spec siguiente --json` o de `spec estado --json` no es null, **no edites
`docs/producto.md` ni `docs/diseno.md`**: cada cambio a ellos va en ese fichero, con el formato que explica
su comentario (añadido, modificado o quitado, con la sección entera). `spec validar` lo comprueba (E18) y mira
los documentos como quedarían; `spec aprobar` lo fusiona todo o nada. Un cambio en conflicto (su sección
cambió) se arregla poniendo al día su «Antes». Lo `fusionado` no se edita: lo nuevo es otro cambio. Al reabrir
una fase, solo quedan «a revisar» las de la 1 a la 6 cuyas secciones toca el diff (también al cerrar la
reabierta), y la 7 y la 8 como siempre. Si `cambios` es null, el hito empezó sin diff: escribe en los
documentos, como antes.

## Antes de la fase 7: ¿cambia el producto, el stack, la arquitectura o los entornos?

Con el informe y `abiertas.md` delante, mira si algo pide cambiar el **stack** (fase 4), la
**arquitectura y los datos** (5) o los **entornos y el modo** (6): una desviación que contradice
`diseno.md`, una decisión `corregir` que toca un componente, un pendiente de plataforma.

Compara también el hito nuevo (los ficheros de `preparacion`, `hitos.md` y lo que Pedro cuente) con
`docs/producto.md`. Si **contradice algo escrito** (por ejemplo, algo que el producto excluye) o **añade
usuarios o casos de uso**, propón reabrir la **visión** (fase 1), los **usuarios y casos de uso** (2) o el
**alcance** (3), la que toque.

**Una web nueva:** si el hito pide una web y `stack.plantillas` de `menairos.toml` no lleva `typescript-node`,
propón reabrir la fase 4 y la 5 a la vez, y lee `${CLAUDE_PLUGIN_ROOT}/skills/crear-spec/web.md`
(«Un hito que añade la web a un proyecto que ya existe»).

Si lo ves, enséñaselo a Pedro con lo que dice el informe o el documento y pregúntale si reabre esa fase.
**Solo con su OK**:
`menairos spec fase reabrir N --motivo "…"` y el commit `docs: reabre la fase N`. Después se sigue por
la fase actual: la reabierta, las que quedan «a revisar» (con Pedro; si siguen valiendo, se cierran
igual) y, por fin, la 7 y la 8. Reabrir la 1 marca de la 2 a la 8; la 2, de la 3 a la 8; la 3, de la 4 a la 8; la 4, de la 5
a la 8; la 5, de la 6 a la 8; la 6, la 8 (con diff, solo las que toca: «Cambios como diff»).
**Con diff, reabrir una fase no reabre las siguientes que el diff no toca.** Si hacen falta (un caso de
uso nuevo suele pedir también el alcance y el stack), propónselas todas a la vez, cada una con su motivo.
No reabras nada por tu cuenta.

## Fase 7

En `hitos.md`, añade `## Hito N+1 — Título` con sus cuatro `###` (Objetivo, Contenido, Criterios de
salida y Demo funcional) y su fila de «Vista general», sin tocar los hitos cerrados. Cambia
«Siguiente hito» por el título en `hitos.md`, en el encabezado de `hito-N+1.md` y en el `titulo` de
`hito-N+1.tareas.yaml`. Los dos ficheros ya existen, con la plantilla.

## Fase 8

Escribe `hito-N+1.md` y `hito-N+1.tareas.yaml` como en «Cada fase»: los ids empiezan en `T-01`, las
ramas son `feat/h{N+1}-…` y los enlaces van a `hito-N+1.md`. `spec fase cerrar 8` valida este hito.
Su commit nombra el hito: `docs: fase 8 · Hito N+1 y tareas` (el número, no «Primer hito»).

**Cada decisión `corregir`** (`corregir` del JSON; su texto está en el informe) va en la lista del
bloque (`bloques.md`), con su pregunta propia, y Pedro decide: **tarea de este hito** o **se queda en Backlog**.
- Si entra, pídele el número de su issue de Backlog (`#M`; tú no lees GitHub) y acaba el `titulo` de
  la tarea con ` (Corrige T-05-D1, #M)`, o con ` (Corrige T-05-D1)` si no hay número ni repo.
- Si no, se queda en Backlog: dilo y sigue.

No hay campo nuevo en el YAML. Al publicar, `/validar-spec` busca ese texto.

## Al terminar

`menairos spec validar` (el hito N+1) y cuenta el resultado. Sigue `/validar-spec`: el repo ya existe,
así que publica ella, y `/preparar-entorno` no hace falta. No hagas push ni pidas permiso para
hacerlo: lo decide Pedro.
