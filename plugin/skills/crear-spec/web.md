# `/crear-spec` con web

Lo lees solo si el proyecto es web, antes de la primera pregunta del bloque, también con `--siguiente` (y,
con él, cuando el hito añade la web a un proyecto que no la tiene). Añade
preguntas y texto a «Cada fase» y a `bloques.md`; el resto (las reglas de `reglas.md`, un commit por fase,
nada de push) sigue valiendo. **Sin web no preguntas ni escribes nada de esto**, y este fichero no se lee.

## Cuándo hay web

- `stack.plantillas` de `menairos.toml` lleva `typescript-node`, la única plantilla web de esta versión.
  Con `--siguiente` es lo único que cuenta: el stack ya está decidido y no hay borrador de la fase 4.
  Si el hito añade la web a un proyecto que no la tiene, la fase 4 se reabre (mira «Un hito que añade la
  web a un proyecto que ya existe»).
- Antes de que esté en `menairos.toml` (el borrador de la fase 4), la opción de stack que recomiendas o la
  que Pedro elige lleva esa plantilla. Si su respuesta la quita, borra del borrador todo lo de aquí antes de
  cerrar ninguna fase.

## Qué se pide y dónde va

Cada punto va a la lista de su bloque (`bloques.md`), con su clase si es técnico, y su tiempo cuenta en ese
bloque con las mismas órdenes `menairos spec tiempo`: no hay un bloque web. **Nada de esto se da por decidido
porque Pedro no conteste.**

| Qué | Fase y bloque | Quién decide | Documento |
| --- | --- | --- | --- |
| El framework | 4, técnico A | Pedro (`opciones`) | `diseno.md` §Stack y su ADR de stack |
| El contrato de la API entre front y back | 5, técnico A | Lo redactas tú; es de Pedro lo que toque datos o seguridad (`riesgo`: quién puede llamar a qué) | `diseno.md` §Componentes, en un `###` propio |
| El aspecto: colores, tipografía, tono, claro u oscuro, accesibilidad mínima | 5, técnico A | Pedro (`opciones`) | `diseno.md` §Componentes, en un `###` propio |
| Las pantallas y los flujos | 8, técnico B | Los propones desde los casos de uso y Pedro corrige (`alcance-coste-autonomia`) | `hito-N.md`, en el bloque de trabajo al que pertenecen |
| La tabla de estados de cada página con formulario o carga de datos | 8, técnico B | La redactas tú; lo que no se deduce, a la lista (`duda`) | `hito-N.md`, junto a su pantalla |

Con `--siguiente` solo hay fase 8: pantallas, flujos y estados del hito, y lo que cambie del contrato o del
aspecto (como cambio a `diseno.md` si el hito usa diff: «Cambios como diff» de `siguiente.md`).

## Un hito que añade la web a un proyecto que ya existe

Si `stack.plantillas` no lleva `typescript-node` y el hito pide una web, `siguiente.md` propone reabrir la
fase 4 junto con la 5, a la vez: con diff, reabrir la 4 no reabre la 5. Solo con el OK de Pedro. Con la
fase 4 reabierta se pregunta todo lo de la tabla de arriba **como en un proyecto nuevo**, y no solo la fase 8:
el framework (fase 4, con su ADR), el contrato y el aspecto (fase 5), y después las pantallas y sus estados.
Al cerrar la 4, `typescript-node` entra en `stack.plantillas`.

## El framework (fase 4)

- **Parte del que recomienda la plantilla:** React 19 con React Router 8 en modo SPA (ADR 0036 de
  Menairos, «Framework recomendado»; sin servidor de Node, encaja con un back en Python). Va primero, con
  sus pros y contras, y las demás opciones se consultan en internet como manda la fase 4.
- **Apartarse de él pide un ADR con su motivo:** un ADR de tipo `stack` propio (`docs/decisiones/NNNN-…md`)
  con el framework elegido en Decisión, el recomendado en Alternativas (enlace, fecha de consulta y
  compatibilidad) y, en Contexto, por qué Pedro se aparta, con sus palabras. Sin motivo, no se escribe: se
  le pregunta.
- La plantilla arranca solo con Vite y TypeScript: el framework es una dependencia nueva de npm, que la
  sesión automática no instala. La tarea que lo añade lleva `modo: manual`, salvo que sus dependencias entren en el PR que prepara el
  entorno: entonces no hace falta.

## El contrato y el aspecto (fase 5)

- **El contrato**, una sola vez, por recurso: ruta y método, qué recibe, qué devuelve, qué errores da y quién
  puede llamarlo. Los criterios de las tareas del front y del back lo citan, no lo repiten con otras
  palabras: así los dos lados usan el mismo.
- **El aspecto** es lo que ve el usuario en todas las páginas. Lo que no pueda comprobar un agente va a la
  validación funcional con 👁.

## Las páginas (fase 8)

Cada página con formulario o con carga de datos lleva su tabla de estados (regla 4 de `reglas.md`), con al
menos **Vacía, Cargando, Con datos y Con error**; un formulario añade las suyas (Enviando, Enviado…) como
filas más. La primera cabecera es «Estado» y ninguna celda queda vacía: `menairos spec validar` (E17)
comprueba las celdas. Una página con formulario o carga de datos sin su tabla no está especificada. Ejemplo
(una lista que se carga):

| Estado | Se abre la página | Llegan los datos | Llega una lista sin elementos | Falla la carga | Se pulsa «Reintentar» |
| --- | --- | --- | --- | --- | --- |
| Vacía | Pide los datos; pasa a Cargando | Se ignora; sigue en Vacía | Se ignora; sigue en Vacía | Se ignora; sigue en Vacía | Se ignora; sigue en Vacía |
| Cargando | Se ignora; sigue en Cargando | Muestra la lista; pasa a Con datos | Muestra «Aún no hay elementos»; pasa a Vacía | Muestra el motivo y «Reintentar»; pasa a Con error | Se ignora; sigue en Cargando |
| Con datos | Pide los datos otra vez; pasa a Cargando | Se ignora; sigue en Con datos | Se ignora; sigue en Con datos | Se ignora; sigue en Con datos | Se ignora; sigue en Con datos |
| Con error | Pide los datos; pasa a Cargando | Se ignora; sigue en Con error | Se ignora; sigue en Con error | Se ignora; sigue en Con error | Pide los datos; pasa a Cargando |
