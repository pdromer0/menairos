# `/crear-spec` en bloques

Lo lees antes de la primera pregunta de cada bloque, también con `--mvp` y con `--siguiente`. Cambia
cuándo se pregunta y cuándo se cierra una fase; el resto de `SKILL.md` («Siempre», dónde se escribe, el
comando de cierre y el commit de cada fase) sigue valiendo.

## Los bloques

| Bloque | Fases | Cómo se redacta | Lo de Pedro llega |
| --- | --- | --- | --- |
| Producto | 1 a 3 | Tú propones las respuestas de las tres juntas y Pedro corrige | En una sola lista, al final de la fase 3 y antes de la 4 |
| Técnico A | 4 a 6 | Lo redactas tú | En una sola lista |
| Técnico B | 7 y 8 | Lo redactas tú | En una sola lista |

Con `--siguiente` solo hay un bloque, el técnico B; una fase reabierta o «a revisar» va antes, como un
bloque suyo. Con `--mvp`, los mismos bloques (más abajo).

## Qué es de Pedro

- **Producto:** lo que solo él sabe o decide: para qué y para quién, qué entra y qué no, los límites, el
  éxito. No lo inventes: propón lo que se deduzca de lo que dijo y lo demás va a la lista.
- **Técnicas:** las cinco clases de Pedro de `diseno.md`: `contradice-pedro` (iría contra algo que ya
  decidió), `alcance-coste-autonomia`, `riesgo` (datos o seguridad), `opciones` (varias salidas válidas
  con consecuencias distintas, como el stack) y `duda` (no lo sabes). Lo demás lo decides tú y queda
  escrito: lo que ya está cubierto, el detalle, lo que refuerza una regla suya o se deduce de lo
  decidido. Ante la duda, es suyo.

## La lista

Una sola por bloque, numerada (`P1`, `P2`…), en un único mensaje. Cada pregunta dice su fase (y su
clase, en las técnicas), de 2 a 4 opciones con letra y **la consecuencia de cada una**, tu
**recomendación** primera y «otra». Pedro responde en texto, varias por mensaje: `P1: a`, `P2: otra: …`.
Una respuesta que no se entiende no se aplica: di cuál y aplica las demás. Lo que depende de una
respuesta (el stack elegido, con su ADR) se escribe como borrador con tu recomendación y se rehace con
la suya antes de cerrar.

**Nada que sea de Pedro se da por decidido porque no conteste.** Ni el silencio, ni un «sigue» sin más, ni
tu recomendación: sin respuesta, la pregunta sigue abierta. **Ninguna fase se cierra con algo suyo
pendiente**, ni de la propia fase ni de otra del bloque. Si no hay nada pendiente, no hay lista.

## El ciclo de un bloque

1. **Borrador.** Redacta todas las fases del bloque en sus documentos, sin cerrar ninguna ni hacer
   commit, y crea `.menairos/pendiente-bloque.md`: `Bloque:` (`producto`, `técnico A`, `técnico B` o
   `reabiertas`), `Estado:` (`borrador` o `lista`) y, por pregunta, su texto, sus opciones y
   `Respuesta:` (vacía hasta que conteste). Tú puedes escribir ese fichero; la CLI no lo lee. Si de lo
   que dijo Pedro no se deduce nada, el borrador es lo poco que sí y la lista, casi todo preguntas: nunca
   texto inventado.
2. **Presenta** los borradores en pocas líneas por fase, con su OK o sus cambios, y la lista. Con
   respuestas parciales, aplícalas, sigue en `borrador` y pregunta solo lo que falta. **Marca la hora**
   (tiempo de Pedro del informe del hito): justo antes de enseñárselo,
   `menairos spec tiempo presentar BLOQUE`, y en cuanto conteste, antes de aplicar nada,
   `menairos spec tiempo responder BLOQUE`. `BLOQUE` es `producto`, `tecnico-a`, `tecnico-b` o
   `reabiertas` (el `Bloque:` del fichero). Si le vuelves a preguntar lo que falta, otra vez
   `presentar`. Si una orden sale con 1, sigue: la hora no es lo que decide.
3. **Lista para cerrar** (`Estado: lista`): todo respondido y los borradores con su OK, o nada
   pendiente desde el principio (los borradores se le enseñan igual y se cierran con su OK).
4. **Cierra una a una, en orden,** como en «Cada fase»: `menairos spec fase cerrar N --resumen …` y su
   commit. Si sale con 1, corrígelo y repite; si el arreglo es decisión suya, vuelve a `borrador` con una
   pregunta nueva. `Estado:` sigue en `lista` mientras queden fases por cerrar. Al cerrar la última del
   bloque, borra el fichero antes de su commit.

| Estado de una fase del bloque | Pedro responde a una parte | Pedro responde a todo el bloque | Se cierra | Se reanuda la sesión |
| --- | --- | --- | --- | --- |
| Borrador, con algo del bloque pendiente de Pedro | Igual, con esas respuestas aplicadas | Lista para cerrar | No se puede: falta Pedro | Igual: se le pregunta solo lo que falta |
| Lista para cerrar | No ocurre | No ocurre | Cerrada, con su commit | Igual: se cierra en su orden |
| Cerrada | No ocurre | No ocurre | No ocurre | Igual: ni se pregunta ni se cierra otra vez |

**Reanudar a mitad de un bloque.** Una fase está «Cerrada» según `menairos spec estado --json`; las demás
están en `borrador` o `lista` según `Estado:` de `.menairos/pendiente-bloque.md`. Léelo y sigue por la
tabla: no repitas lo respondido ni preguntes por lo cerrado. Si faltara el fichero con fases del bloque sin
cerrar, trátalo como `borrador` con todo pendiente y dilo. Los cambios sin commit son borradores: el
commit de una fase lleva también los de las siguientes de su bloque.

## `--mvp` y `--siguiente`

- **`--mvp`:** la fase 0 y las preguntas sobre el repo, como siempre. Cada elemento del inventario es una
  pregunta de la lista, con `mantener`, `cambiar` y `descartar`; el hueco `pendiente` solo lo cambia su
  respuesta.
- **`--siguiente`:** cada decisión `corregir` es una pregunta de la lista del bloque técnico B; reabrir una
  fase sigue siendo suyo y se pregunta antes de empezar el bloque.
