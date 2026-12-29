# Hito 2 — Especificación dinámica y web

> **Estado:** borrador (2026-12-19). Tareas: `hito-2.tareas.yaml`. Objetivo,
> criterios de salida y demo funcional: `../hitos.md`.

## Objetivo

Que especificar un hito le cueste a Pedro menos de una hora, porque los agentes revisan y arreglan la
especificación en un bucle y a él le llega un único informe; que Menairos construya aplicaciones web con
front y back como hoy construye proyectos Python; y que los fallos que dejó el piloto en los
guardarraíles, las métricas y el arranque queden arreglados. Sale como v3.2.0.

Los contratos entre piezas están en `../diseno.md` (lo que lleva «(H2)»); lo de aquí es lo que comparten
las tareas. Lo que no dice ninguno de los dos lo decide quien implementa. La preparación, con el porqué
de cada pieza, en `hito-2-preparacion.md`.

## Cómo se trabaja en este hito

- **Construcción mixta.** Las tareas automáticas las lanza el orquestador. Las de a mano llevan
  `modo: manual` (T-03, `didactico`), y el orquestador no las lanza. Van en local, salvo T-02, que hace
  Codex en la nube, y T-17, en la nube de Claude Code (P6).
- **La sesión automática usa la v3.1.1**, no el código que cambia. Por eso `menairos.toml` de este repo no
  lleva ninguna clave nueva hasta publicar la v3.2.0: la v3.1.1 rechaza las que no conoce y fallarían
  todas las sesiones.
- **La App no puede tocar `.github/workflows/`.** Una tarea automática que lo necesite para y escala.
- **Los tests ordinarios (N1 a N3) no usan red, Node ni Docker.** Lo que los necesite es una prueba aparte,
  con su orden. Las sesiones automáticas y Codex pasan la misma N3.
- **T-04 es la prueba de que la N3 de este repo pasa en una sesión automática.** Si no pasa, no se
  lanza ninguna otra automática hasta que Pedro decida: todas dependen de ella, directa o
  indirectamente, y Pedro pone la pausa. Si él decide pasar el resto a mano, T-04 se da por terminada con la
  evidencia del fallo y la N3 en verde en local.
- **Las pruebas reales de GitHub** de las tareas a mano se hacen en `menairos-prueba`.

### Antes de la primera tarea automática

Lo hace Pedro, por este orden. Las órdenes exactas se las da la sesión que publique el hito:

1. Poner la pausa, antes de publicar las tareas: la v3.1.1 todavía no la pone sola.
2. Instalar la App `menairos-agente` en el repo, y poner los secretos `MENAIROS_APP_PRIVATE_KEY` y
   `CLAUDE_CODE_OAUTH_TOKEN` y la variable `MENAIROS_APP_CLIENT_ID`.
3. Fusionar el PR con los workflows finos, fijados a la v3.1.1.
4. Crear la política de Actions que deja lanzar `revisar` y `politica`.
5. Pasar el ruleset de `main` a exigir también `revision` y `politica`.
6. Con `menairos entorno --comprobar` en verde, quitar la pausa y lanzar el orquestador.

## Base

### Sesión y publicador

T-01. Arreglos que tocan los workflows de la sesión. Cierra #131 y #133.

**Turnos.** En el piloto, una sesión con `--max-turns 125` acabó con 229 turnos en sus métricas. Antes de
cambiar nada se averigua qué cuenta cada uno de los dos: la documentación de Claude Code no lo dice
(`cli-reference` y `agent-sdk/agent-loop`, consultadas el 2026-12-19). El tope de implementar sigue siendo
la suma de `max_turnos.implementacion` (250) y `max_turnos.plan` (25). Si el 229 del piloto no se puede
reconstruir, basta con reproducir la diferencia en una sesión real que explique los dos contadores, y decir qué
queda sin confirmar.

**El resultado del run.** «Entregada» es que el publicador validó `salida.json` y abrió el PR de la tarea; en
una corrección, que lo actualizó. La tabla es de las sesiones que tenían que entregar un PR: un escalado, un
plan rechazado o una revisión acaban como hoy.

| Estado de la tarea al acabar la sesión | Acaba sola | La corta el tope de turnos | La corta otro fallo |
| --- | --- | --- | --- |
| Entregada | Run en verde | Run en verde, con un aviso del tope | Run en verde, con un aviso del fallo |
| Sin entregar | Run en rojo, como hoy | Run en rojo, como hoy | Run en rojo, como hoy |

Cada aviso cuenta en las métricas del informe del hito.

**Denegaciones.** Además del recuento por herramienta, se guarda la orden de cada una, recortada y sin
secretos. Es texto que escribe la sesión: se trata como dato y nunca llega sin filtrar a un comentario
ni al informe.

**Métricas del PR.** Las tres líneas las escribe el publicador. Si un dato no está, escribe `sin dato` y
deja un aviso.

**Dominios de documentación.** `sesion.dominios_documentacion` se suma a los de las plantillas, se lee de
`main` y solo admite nombres de dominio: ni direcciones IP, ni `localhost`, ni comodines.

**La variable de pausa.** T-01 comprueba en `menairos-prueba` qué responde GitHub al leer una variable que no
existe. No cambia nada con ello: es un dato para T-02, que no tiene acceso a ese repo.

### CLI y entorno

T-02. Arreglos que solo tocan la CLI, las skills y la N2. Cierra #132. La hace Codex en la nube, y con ella se
cierra la pregunta de `abiertas.md` sobre si la N3 cabe en su tiempo máximo. Lo de esa pregunta que no se
compruebe (`proyecto.repo` entre comillas simples, la nube de Codex vista como local) sigue en `abiertas.md`.

- **Ajustes del cierre:** la regla de `diseno.md` («`menairos.toml` en el H2»).
- **La pausa al publicar:** la tabla de `diseno.md` («Workflows reutilizables»). La variable se lee con
  `GET /repos/{owner}/{repo}/actions/variables/{name}`, se crea con `POST …/variables` (201) y se cambia con
  `PATCH …/variables/{name}` (204) (documentación de la API REST de GitHub, 2026-12-19). No documenta qué
  responde si no existe: lo comprueba T-01, y aquí se prueba con dobles que imitan esa respuesta.
- **La App antes del ruleset:** lo que hace `menairos entorno github`, la primera vez o repetida:

  | Estado de la App | No hay ruleset | El ruleset ya existe |
  | --- | --- | --- |
  | Sin instalar | Para antes de crearlo y dice qué le toca a Pedro | No lo toca y dice qué le toca a Pedro |
  | Instalada | Lo crea | Como hoy |

- **Secretos y variable del automático:** `/preparar-entorno` los pide y `--comprobar` mira que existan por
  su nombre (`GET /repos/{owner}/{repo}/actions/secrets`, que no da los valores). Nunca se leen ni se
  muestran.
- **Módulos sin efecto y hook de formato:** lo que dice `diseno.md`; el hook no hace nada, ni da error,
  mientras no exista `scripts/stack/plantillas.txt`.
- **Un hito a medio especificar no pone en rojo los tests del repo (P10):** los que comprueban la
  especificación de Menairos admiten un hito solo mientras su fase 8 no se haya cerrado nunca.
  `menairos spec validar` no cambia.

### Verificación web

T-03, en didáctico. No construye nada: responde con pruebas reales en un runner, con el *sandbox* de la
sesión, y deja la respuesta y la evidencia en el anexo.

| Pregunta | Si sale bien | Si sale mal |
| --- | --- | --- |
| ¿Llega la sesión por `localhost` a un servicio que arrancó antes un paso sin modelo? | Docker entra, si también sale bien la siguiente | Pedro cierra T-20 como no planificada; los datos van en SQLite |
| ¿Queda fuera del alcance de la sesión el socket de Docker, con los servicios en marcha? | Docker entra | Docker no entra, aunque la primera salga bien |
| ¿Llega la sesión a un servidor que arranca ella misma, y lo abre un navegador ya instalado, sin red? | `test:e2e` corre en la sesión | Se para antes de T-12, y Pedro elige entre las alternativas que proponga la tarea |
| ¿Qué parte del registro de npm puede leer la sesión, y hace falta? | T-12 la abre, en solo lectura | La sesión no lo usa: todo se instala antes |

La cuarta se contesta con dos respuestas: qué se puede leer, comprobado, y si hace falta. Si hace falta pero no se
puede garantizar que sea solo lectura, el registro sigue cerrado: las dependencias se preparan antes de la sesión,
y una tarea que necesite otras nuevas escala a Pedro.

La documentación del *sandbox* de Claude Code no dice qué pasa con `localhost` en Linux (consultada el
2026-12-19).

### Reglas de contenido

T-04. Las cinco reglas, con el mismo texto para quien redacta, quien revisa y quien arregla:

1. **Nivel de detalle.** La especificación dice qué debe pasar; el cómo lo decide quien implementa. Lo que
   ve el usuario, los contratos y las invariantes van en `producto.md` y `diseno.md`; lo que comparten las
   tareas, en `hito-N.md`; lo comprobable, en los criterios; los nombres internos, en ningún sitio.
2. **Bloqueante, solo en cuatro casos:** B1, con lo escrito no se puede hacer bien; B2, saldría otro
   producto; B3, se pierden datos o se abre un riesgo de seguridad; B4, un criterio es imposible o
   contradictorio.
3. **Mejoras:** solo las que cuestan una frase o un criterio y evitan un fallo probable, y cinco aceptadas
   por vuelta como mucho.
4. **Tabla de estados** para todo lo que tenga dos estados o más: estado × evento → qué pasa y a qué estado
   va, sin celdas vacías.
5. **Tarea «grande»:** más de 8 criterios o más de una pieza con estados nueva. Si el revisor la marca dos
   vueltas seguidas, se parte.

Hasta T-07, `/validar-spec` sigue con sus dos rondas, ya con estas reglas.

## Especificación

### Capa 1 e informe de revisión

T-05. Lo que la CLI comprueba y guarda; el formato y sus estados, en `diseno.md` («Informe de revisión de la
especificación, formato 2»).

- **Tablas de estados:** en `producto.md`, `diseno.md` y `hito-N.md`, es una tabla de estados la que tiene una
  primera cabecera que empieza por «Estado». Una celda vacía, o con solo un guion, es un error. La CLI no
  puede saber si falta una tabla: eso lo mira el revisor.
- **Los dos formatos:** un informe de antes del H2 vale como estaba y no se convierte ni se borra. Si una
  validación nueva empieza en un hito que ya tiene uno, la CLI lo aparta tal cual en
  `docs/specs/revision-hito-N-anterior.md` y la nueva empieza en el fichero de siempre, en formato 2 y con el
  prefijo `V2`. No lo aparta, y la validación nueva no empieza, si el informe antiguo tiene bloqueantes o
  paradas abiertos (E15 dejaría de verlos) o si ya existe un `-anterior.md` (se perdería): la CLI dice cuál
  es el caso, y quien lo resuelve mueve a mano el fichero (decisión de Pedro, 2026-12-19).
- **`spec aprobar`, `spec publicar` y E15** siguen la misma regla de qué hallazgos impiden aprobar, también con
  los de una validación anterior.

### Solucionador

T-06. El subagente `solucionador-spec`, con las doce clases de `diseno.md` y los ejemplos del tema 2.1 de la
preparación. Para cada hallazgo:

- primero mira si ya lo respondió una decisión de Pedro, de este hito o de los anteriores;
- si es de Pedro, escribe el contexto en dos líneas, las opciones con su consecuencia y una recomendación, y
  no toca nada;
- si lo decide él, aplica el arreglo y relee lo que ha escrito;
- ante la duda, es de Pedro.

Sus herramientas no ejecutan órdenes ni salen a la red, y no toca las secciones «Decisiones de Pedro». La capa 1
la pasa el bucle al recibir su respuesta, sin contar lo que sigue pendiente en el informe en curso («El bucle»).

**Reforzar una regla de Pedro lo decide él; cambiarla, Pedro.** Vale también para un bloqueante B3. Solo el B3 que
queda `sin-resolver` lo cierra siempre Pedro. Partir una tarea grande es suyo, salvo que
cambie qué tareas son críticas.

### El bucle

T-07. Una **pieza** es un componente, pantalla o flujo con su propia sección en la especificación. Los
**bloqueantes que cuentan** para las paradas son los que no son de Pedro ni están aparcados. Si no queda ninguno,
vale la primera columna y no se mira si bajan. Que «no cambió nada» se mira después de aplicar las mejoras
aceptadas.

| Estado del bucle | Revisión sin bloqueantes que cuenten | Con bloqueantes que cuentan (en las vueltas 2 y 3, si bajan) | Esos bloqueantes no bajan respecto a la vuelta anterior | El informe no tiene nada pendiente de Pedro | Pedro responde o revoca | Se pide otra validación |
| --- | --- | --- | --- | --- | --- | --- |
| Vuelta 1, completa | Final; si además no cambió nada, Informe | Los arregla y va a la vuelta 2 | No ocurre: es la primera | No se mira | No ocurre | No ocurre |
| Vuelta 2, de cambios | Final | Los arregla y va a la vuelta 3 | Para y va a Informe | No se mira | No ocurre | No ocurre |
| Vuelta 3, de cambios | Final | Los arregla y va a Final | Para y va a Informe | No se mira | No ocurre | No ocurre |
| Final, completa | Informe | Los arregla y va a Corta | No se mira: es una revisión completa | No se mira | No ocurre | No ocurre |
| Corta | Informe, tras escribir las mejoras decididas (sin otra revisión) | Informe, con ellos sin resolver | No se mira | No se mira | No ocurre | No ocurre |
| Informe | No ocurre | No ocurre | No ocurre | Cerrado, si ningún hallazgo impide aprobar; si no, sigue en Informe | Pasada, si su respuesta cambia la especificación, reabre algo o desbloquea un hallazgo aparcado; si no, Cerrado cuando no quede nada suyo y ningún hallazgo impida aprobar. Mientras tanto, sigue en Informe | Vuelta 1 de la validación siguiente, si no queda ninguna pregunta de Pedro sin responder; si queda, sigue en Informe |
| Pasada, solo de lo cambiado | Cerrado, si ningún hallazgo impide aprobar; si no, Informe. Antes escribe las mejoras decididas (sin otra revisión) | Informe, con ellos sin resolver | No se mira | No se mira | No ocurre | No ocurre |
| Cerrado | No ocurre | No ocurre | No ocurre | Igual | Pasada, si revoca antes de publicar | Vuelta 1 de la validación siguiente |

Cambiado en la v3.2.1 (#213): las dos celdas de «Revisión sin bloqueantes que cuenten» de Corta y de Pasada.

- **Un arreglo que deja la capa 1 en rojo, o que toca algo que no es la especificación, se deshace** y el
  bucle para con el motivo. Al reanudar, se repite. Los hallazgos pendientes del informe en curso (E15) no
  cuentan aquí: solo impiden aprobar y publicar.
- **Ni deshacer un arreglo ni reanudar pierde cambios ajenos al bucle.** Si hay alguno sin commit al empezar o al
  reanudar, para y pregunta a Pedro.
- **Una pieza en cuestión no se parchea:** un hallazgo depende de una pregunta de Pedro cuando toca la misma
  pieza o sección que ella. Mientras dependa de alguna sin responder, queda `aparcado` y nadie lo arregla. El
  resto del bucle sigue. Solo se aparca lo delegable: otra pregunta de Pedro sobre la misma pieza le llega igual.
- **`no-converge`:** una pieza con hallazgos en dos vueltas seguidas no se parchea otra vez: se propone
  simplificarla. Si además los bloqueantes no bajan, manda la parada: la propuesta va al informe sin aplicarse.
- **En la Pasada,** el solucionador decide primero los hallazgos desbloqueados o reabiertos y aplica sus arreglos;
  después se revisan los cambios. Los bloqueantes nuevos no se arreglan: van al informe sin resolver.
- **Otra validación** sigue en el mismo fichero, con el prefijo siguiente y sin cambiar lo anterior. Se puede pedir
  con bloqueantes `sin-resolver`; los B3 siguen esperando a Pedro.
- **Si se corta la sesión,** se retoma en la misma vuelta desde el último commit. Hay un commit por arreglo
  y otro por informe.
- **Si Codex no está disponible,** para y ofrece a Pedro seguir con `revisor-spec`, como hoy.

### Informe y respuestas

T-08. Pedro recibe un único informe y responde en bloque y en texto.

- **De lo que decidió el solucionador, el informe marca dos cosas:** los B3 y las decisiones que ninguna revisión
  completa ha visto después. Así Pedro sabe qué mirar por si quiere revocarlo.
- Admite `V4-R-13: b`, texto libre (`V4-R-13: otra cosa: …`) y `revoco V4-R-12: …`, varias por mensaje.
- **Una respuesta que no se entiende, o con un id que no existe, no se aplica a medias:** se dice cuál es y
  las demás sí se aplican. Lo que no conteste sigue siendo suyo.
- Cada respuesta queda en «Decisiones de Pedro» de `hito-N.md`, enlazada en las tareas a las que afecta.
- Revocar sigue la tabla de `diseno.md`, incluido el «dependía de <id>, revocado».

### Propuestas en bloque

T-09. En las fases de producto, `/crear-spec` propone las respuestas en bloque y Pedro corrige; sus
preguntas van juntas al final de esas fases. En las técnicas redacta el agente, con la lista de clases de
`diseno.md`, y lo de Pedro llega en una sola lista. Cada pregunta lleva sus opciones, la consecuencia de cada
una y una recomendación. **Nada que sea de Pedro se da por decidido porque no conteste.**

Las fases de un bloque se redactan todas como borrador antes de cerrar ninguna. Cuando Pedro ha respondido al
bloque, se cierran una a una, cada una con su commit. Vale igual para las tandas técnicas. Un bloque sin nada
pendiente de Pedro pasa directo a «Lista para cerrar».

| Estado de una fase del bloque | Pedro responde a una parte | Pedro responde a todo el bloque | Se cierra | Se reanuda la sesión |
| --- | --- | --- | --- | --- |
| Borrador, con algo del bloque pendiente de Pedro | Igual, con esas respuestas aplicadas | Lista para cerrar | No se puede: falta Pedro | Igual: se le pregunta solo lo que falta |
| Lista para cerrar | No ocurre | No ocurre | Cerrada, con su commit | Igual: se cierra en su orden |
| Cerrada | No ocurre | No ocurre | No ocurre | Igual: ni se pregunta ni se cierra otra vez |

### Cambios como diff

T-10. El formato y sus estados, en `diseno.md` («Cambios como diff»).

- `menairos spec siguiente` y `menairos spec fase reabrir` empiezan a usar el diff. Un hito que empezó sin él
  sigue sin él, también si se reabre una fase: el diff empieza en el siguiente hito nuevo.
- **La capa 1 mira los documentos como quedarían con el diff fusionado**, también sus tablas de estados, y con
  errores no se aprueba.
- **Al aprobar se fusiona todo o nada.** Con un conflicto no se aprueba, y el documento queda como estaba.
- Una fase que el diff no toca no vuelve a «a revisar».

### Métricas de la especificación

T-11. Lo que dice `diseno.md` («Métricas de la especificación»). El porcentaje revocado es lo que Pedro
revocó entre lo que decidió al principio el solucionador, contando lo revocado; si el solucionador no decidió nada,
sale como `sin dato`. Las vueltas del bucle y las pasadas tras las respuestas se cuentan aparte. Un hito sin
informe de formato 2 también sale como `sin dato`, sin error.

## Web

### Sesión para cualquier stack

T-12. Lo que cada plantilla declara en su manifiesto, y el paso sin modelo que lo ejecuta antes de la sesión.

- **La instalación no ejecuta código de los paquetes** (los scripts de instalación de npm quedan
  desactivados) y su paso no tiene ningún secreto. Lo que no se pueda instalar así no entra sin que Pedro lo
  decida.
- Se instala lo que dice el fichero de bloqueo de `main`. Una tarea que necesite una dependencia nueva sigue
  pasando por Pedro.
- Los navegadores son los de la versión que fija el fichero de bloqueo del proyecto.
- **Un proyecto solo Python no cambia:** los mismos pasos, dominios y permisos que antes.

### Plugins de terceros

T-13. La clave `plugins_terceros` y la regla de admisión, en `diseno.md` («`menairos.toml` en el H2»).

- Un plugin carga solo desde el commit fijado, nunca desde otro. Si trae código que corre fuera del *sandbox*
  (hooks, MCP), hace falta además que Pedro haya autorizado ese commit (`codigo_revisado`), en todos los modos:

  | Estado del plugin | Sesión automática, en un modo de su lista | Sesión manual o didáctica, en un modo de su lista | Sesión de un modo que no está en su lista |
  | --- | --- | --- | --- |
  | Con su commit y sin código fuera del *sandbox* | Carga | Carga | Se omite |
  | Con su commit y su código autorizado | Carga | Carga | Se omite |
  | Con su commit y código sin autorizar, o autorizado en otro commit | La sesión no arranca y dice cuál es | No se habilita y lo dice | Se omite |
  | Sin poder obtener su commit | La sesión no arranca y dice cuál es | No se habilita y lo dice | Se omite |

- `frontend-design` y `webapp-testing` llevan licencia Apache 2.0 (`anthropics/claude-plugins-official` y
  `anthropics/skills`, 2026-12-19). La segunda es una skill suelta, no un plugin: cómo se empaqueta lo decide
  la tarea.
- `security-guidance` y `typescript-lsp` se evalúan leyendo su código: qué aportan y qué ejecutan. Ninguno
  entra en automático en este hito sin el OK de Pedro.
- `playwright` (MCP) queda fuera: en automático correría fuera del *sandbox*.

### Plantilla typescript-node

T-14. El contrato son los cinco scripts de `diseno.md` («Plantillas»).

- **El gestor de paquetes, las herramientas, la versión de Node y el framework recomendado** se eligen con
  fuentes y fecha, en un ADR. De partida (2026-12-19): las versiones 22, 24 y 26 de Node son LTS
  (`nodejs.org`), y la imagen `ubuntu-24.04` de los runners trae la 22.23.5 por defecto y guarda la 24.22.3 y
  la 26.13.1.
- El CI sale ya preparado para uno o dos lenguajes: así T-15 no toca workflows.
- Los permisos de la plantilla siguen la regla de las otras: lo que publica, borra o ejecuta paquetes sin
  fijar está denegado.

### Dos lenguajes

T-15. Un repo con `python-uv` y `typescript-node`.

- Cada fichero tiene una sola dueña. Uno que reclamen las dos plantillas, o ninguna, es un error que se dice,
  no un reparto a ciegas.
- La N1 ejecuta la parte de los ficheros que le pasan; la N3, las dos enteras. Si falla una, la otra se
  ejecuta igual y el resultado es rojo.

### Comprobación con navegador

T-16. `test:e2e` es una comprobación más de la N3, en local, en el CI y en la sesión.

- Las capturas las hacen los propios tests. El informe de cierre las enlaza, y quedan en el repo, junto al
  informe.
- **Una captura es lo que se ve en la aplicación con datos de prueba:** nunca datos reales ni secretos.
- Sin navegador instalado, la N3 sale en rojo y dice cómo instalarlo; no se salta la comprobación.

### Seguridad web

T-17. Lo que protege un proyecto web, en `politica`, en la plantilla y en `revisor-pr`.

- **Dependencias nuevas de npm:** pasan por Pedro igual que las de Python, también si solo cambia el fichero
  de bloqueo. Un fichero que no se sabe leer retiene el PR.
- **Rutas protegidas:** las que cambian qué se instala o se ejecuta fuera del *sandbox*.
- **Secretos del back:** nunca en el repo ni en lo que se sirve al navegador.
- `revisor-pr` gana una lista corta para web: entradas sin validar, permisos, secretos en el front y contenido
  ajeno que se muestra sin escapar.

### Crear-spec para web

T-18. Con una plantilla web en el stack, `/crear-spec` pide además, sobre las propuestas en bloque de T-09:
las pantallas y los flujos, el contrato de la API entre front y back, el aspecto, y una tabla de estados por
página con formulario o carga de datos (al menos: vacía, cargando, con datos y con error). Con un stack sin
web no pregunta nada de esto.

### Preparar el entorno web

T-19. `/preparar-entorno` comprueba Node en local e instala las dependencias y los navegadores. Lo que pide
permisos de administrador no lo lanza: da la orden a Pedro. El script de la nube instala las dependencias desde
el fichero de bloqueo. Ni en local ni en la nube se ejecutan los scripts de los paquetes; lo que no se pueda
instalar así no entra sin que Pedro lo decida. Con un stack sin web no cambia nada.

### Servicios con Docker

T-20, **solo si T-03 sale bien**; si no, Pedro la cierra como no planificada, y eso no bloquea a T-21 (P9).

- Los servicios se declaran en un `compose.yaml` del proyecto, con las imágenes fijadas por su huella, y con
  datos de prueba.
- En el CI y en la sesión los arranca un paso sin modelo; en local, Pedro.
- **La sesión nunca tiene el socket de Docker**, y un test lo comprueba.
- **La sesión usa el `compose.yaml` de `main`**, en todos sus papeles, y un cambio en él pasa por Pedro: es una
  ruta protegida.
- **Los servicios no llegan a ningún fichero ni credencial del runner**, salvo los datos de prueba del
  proyecto.
- **En Actions no arranca ningún contenedor sin comprobar antes que el `compose.yaml` cumple estas reglas.** El CI
  de un PR usa el del PR, pero el PR no puede cambiar esa comprobación. Si no las cumple, el CI falla sin
  arrancar nada.

| Estado de los servicios | Se lanza el CI, la sesión o la N3 | Responden todos | Vence el plazo |
| --- | --- | --- | --- |
| Sin arrancar, en el CI o en la sesión | Los arranca el paso sin modelo: Arrancando | No ocurre | No ocurre |
| Arrancando, en el CI o en la sesión | No ocurre: es el mismo run | Listos | El run falla antes de los tests o de la sesión y dice cuál |
| Sin responder, en local | La N3 sale en rojo y da a Pedro la orden para arrancarlos | Listos: los arrancó Pedro | No ocurre: en local no hay plazo |
| Listos | Sigue adelante | Igual | No ocurre |

## Demo y versión

### La demo

T-21, en un repo público nuevo, `menairos-demo-h2`, con una mini-web sintética de 3 o 4 tareas. Como la
v3.2.0 aún no existe, su `menairos.toml` lleva una versión `-dev`, y sus workflows finos, el commit de una
referencia explícita. La CLI y el plugin que se usan en local son los de ese mismo commit, y el anexo dice cuál
es.

**Las actas.** El cierre de este hito corre en Actions y ejecuta las ✅ dentro de la sesión, que no llega al
repo de la demo. Las pruebas externas del H1 se saltan sin credenciales y salen con 0: darían por bueno algo
sin comprobar. Por eso cada `tests/demo/test_h2_*.py` tiene dos partes: la comprobación **contra la demo**, que
se pide de forma expresa, y la **local**, que es la de por defecto y solo mira el acta. Tener un token no basta
para la primera: el cierre en Actions, que tiene uno de lectura, hace siempre la local. Las órdenes de
«Validación funcional» son las locales. Para la otra hay una orden explícita y repetible, que lanza las ocho
comprobaciones contra la demo y escribe las actas.

| Estado del acta de un paso | Se lanza contra la demo | Se lanza en local |
| --- | --- | --- |
| No existe | Comprueba la demo de verdad y la escribe; en el paso de servicios, si Docker no entró, la escribe como «no aplica» | Falla |
| Escrita con sus enlaces, todo pasó | Comprueba otra vez y la reescribe | Pasa |
| Escrita, pero sin enlaces | Comprueba otra vez y la reescribe | Falla |
| Escrita, algo falló | Comprueba otra vez y la reescribe | Falla |
| Escrita, no aplica (solo en el paso de servicios, si Docker no entró) | La deja como está | Pasa, y dice que no aplica |

«Docker no entró» es que T-20 se cerró como no planificada por el resultado de T-03. Entonces, un acta de
servicios que dijera otra cosa también pasa a «no aplica» al lanzarla contra la demo.

El acta lleva el paso, la fecha, el commit de la demo, el de Menairos, el resultado y los enlaces que lo
respaldan (runs, PR, commits o issues de `menairos-demo-h2`), y nada personal. La ✅ comprueba que los enlaces
están, no solo que el acta existe: en local, que hay al menos uno y que es de ese repo; contra la demo, además,
que existe. La de «no aplica» no lleva enlaces.

**La preparación y la pausa dejan evidencia enlazable** en un issue, un PR o un commit de la demo, sin el valor de
ningún secreto: la primera parada, lo que pidió a Pedro, la preparación posterior, `--comprobar` en verde, la pausa
puesta antes de la primera tarea y el lanzamiento posterior de Pedro.

**Los hallazgos sembrados** son dos: uno de Pedro, que el solucionador no puede decidir, y otro claramente
delegable, que decide el solucionador y Pedro revoca. Es también la prueba real del subagente de T-06.

**Una denegación sembrada,** inocua, en una sesión de la demo: su orden tiene que salir, filtrada, en las métricas.

### Versión y cierre

- **El paquete sube a 3.2.0 y `menairos.toml` sigue en 3.1.1 hasta publicar (P8).** Si subiera antes de que
  exista la etiqueta, fallarían todos los workflows del repo, también el cierre. El test que hoy obliga a que
  coincidan pasa a admitir la última versión publicada.
- **El informe lo prepara `cerrar` con la v3.1.1 y lo lee la CLI 3.2.0.** Antes de `--aprobar` se comprueba
  con `menairos cierre 2 --seco`. Como el informe real sale después de fusionar T-21, la tarea lo prueba con
  uno hecho con la v3.1.1, y la orden se repite sobre el real. Por lo mismo, el informe de este hito no trae
  las métricas de la especificación ni las capturas: esas se ven en el de la demo.
- **Después de publicar**, un PR de Pedro sube `menairos.toml` a 3.2.0, quita los topes que ya son los de por
  defecto y regenera los workflows finos.
- El manual explica cómo pasar un proyecto a la v3.2.0, incluido quitar los topes que queden por debajo de los
  nuevos valores por defecto.

## Decisiones de Pedro

Tomadas al especificar (2026-12-19). Las de la preparación no se repiten: valen salvo en lo que digan
estas.

- **Reglas de contenido desde ya.** Esta especificación aplica a mano las cinco reglas del tema 2.3: nivel
  de detalle «qué, no cómo»; bloqueante solo en B1–B4; como mucho 5 mejoras aceptadas por vuelta; tablas
  de estados para todo lo que tenga dos estados o más; y tarea «grande» con más de 8 criterios o más de
  una pieza con estados nueva.
- **Medida limpia de la lista del tema 2.1.** En `/validar-spec`, Pedro marca cada hallazgo como «mío» o
  «delegable» antes de ver la clasificación del chat, que queda sellada antes. Vale solo para
  validar la especificación de este hito: en el uso normal, `/validar-spec` entrega su único informe ya clasificado
  (V2-R-22). No se ha cumplido («Validación de esta especificación (V1 y V2)»).
- **P1 y P2.** Los contratos del H2 se escriben en `diseno.md` al especificar, y `producto.md` se pone al
  día a la vez, reabriendo la fase 2.
- **P3.** Los PR a mano no pasan por `revision` ni `politica`, que solo atienden los de la App. Pedro los
  fusiona en la web con su excepción del ruleset, tras ver `ci` y CodeQL en verde (como en T-10-D6 del
  H1). Corrige el «Qué se rompe» del tema 6.
- **P4.** La plantilla `typescript-node` (TW-2) va a mano: la sesión, fijada a la v3.1.1, solo llega a
  `pypi.org`, `docs.python.org` y `docs.astral.sh`, y no puede instalar de npm ni consultar las fuentes
  para elegir las herramientas. Corrige la tabla del tema 6.
- **P5.** El tiempo de Pedro se mide con marcas de hora de la CLI. Es una cota superior, y él puede
  corregirla en el informe.
- **La pausa al publicar** la pone `menairos spec publicar`, nunca un workflow, y solo en la primera
  publicación del hito. Una republicación a mitad de hito no la toca, y la orden avisa cuando la pone.
- **Revocar** trae la decisión de Pedro y cierra el hallazgo. Lo que dependía de él vuelve a `abierto`,
  salvo lo que ya decidió Pedro, que el informe lista como «dependía de <id>, revocado».
- **Un bloqueante sin resolver impide publicar** (con la salida de V1-R-33), y una validación nueva sigue en el
  mismo informe con el prefijo siguiente, sin borrar nada.
- **En local, los servicios con Docker los arranca Pedro:** el agente nunca lanza Docker.
- **P6. Tareas a mano:** `modo: manual` en todas, salvo T-03, en didáctico. `donde: local` en todas menos
  T-02, que hace Codex en la nube, y T-17, que va en la nube de Claude Code.
- **P7. Críticas:** T-01, T-06, T-12, T-13, T-14, T-15, T-16, T-17, T-19 y T-20. T-06, porque decide qué le llega a
  Pedro; T-14, porque fija los permisos del stack nuevo; T-15, T-16 y T-19 se añadieron en la revisión
  (V1-R-21, V1-R-22 y V2-R-23). T-07 y T-10 van como delicadas, sin esperar por él.
- **P8. Cierre:** `menairos.toml` sigue en 3.1.1 hasta publicar la v3.2.0. Antes de `--aprobar` se comprueba
  con `--seco` que la CLI de `main` (3.2.0) lee el informe que prepara `cerrar` con la 3.1.1.
- **P9. Docker:** T-20 se publica desde el principio y, si T-03 sale mal, Pedro la cierra como no
  planificada. T-21 depende también de T-15, para que no arranque con ella abierta.
- **P10. Hito a medio especificar:** T-02 hace que los tests del repo lo admitan mientras su fase 8 no se haya
  cerrado nunca.

### Validación de esta especificación (V1 y V2)

- **Revisor e ids:** la revisa Codex, y los hallazgos se citan con el prefijo de su validación, `V1-` o `V2-`. La
  CLI 3.1.1 no lo admite: en el informe, cada uno conserva su `R-NN` y su texto empieza por el id con prefijo.
- **Encargo:** el estándar de la CLI más un bloque de reglas, metido con un script temporal que llama a las
  funciones de la CLI sin cambiar código. El bloque recogía las cinco reglas de contenido y el formato de los ids;
  la V2 usó el mismo, con su prefijo. El texto literal está en `hito-2/encargo-validacion.md`, que no se le pasa al
  revisor (V2-R-10).
- **La medida de la lista del tema 2.1 no es limpia.** En la ronda 1 de la V1, Pedro vio la clasificación del chat
  (sellada antes, sha256 `cbefa2c5…c005b8`) antes de decidir. El chat clasificó 4 de Pedro (V1-R-08, V1-R-20,
  V1-R-21 y V1-R-22) y 26 delegables, y Pedro la siguió en todo. En la V2, el chat selló la suya (sha256
  `4be83b89…ac25f6`: 3 de Pedro y 24 delegables) y Pedro le delegó la marca, así que tampoco es limpia.

Respuestas de Pedro a la ronda 1 de la V1 (2026-12-19):

- **V1-R-08.** La sesión usa el `compose.yaml` de `main`, sus cambios pasan por él y los servicios no llegan a
  ficheros ni credenciales del runner ajenos a los datos de prueba.
- **V1-R-18.** Lo que decidió Pedro no se reabre al revocar aquello de lo que dependía: solo se avisa.
- **V1-R-19.** Los informes antiguos también se conservan, sin convertirlos.
- **V1-R-20.** T-02 sigue sin ser crítica: va a mano y la fusiona Pedro tras su `/code-review`. Marcarla obligaría
  a usar Opus y chocaría con hacerla con Codex.
- **V1-R-21 y V1-R-22.** T-15 es crítica, porque combina los permisos de dos plantillas. T-16 también, porque
  cambia lo que acepta el publicador y publica imágenes en un repo público.
- **V1-R-23.** T-07 queda marcada como grande en la ronda 1. Solo se parte si vuelve a serlo. Volvió a serlo en
  la ronda 2: V1-R-41.
- **V1-R-24.** Las fases de un bloque se redactan como borrador y se cierran una a una tras sus respuestas.
- **V1-R-25.** `/preparar-entorno` instala también los navegadores, si no hacen falta permisos de administrador.
- **V1-R-26.** T-06 sigue en automático, con tests deterministas. La prueba real del subagente es el paso del
  bucle de la demo.
- **V1-R-27.** Toda tarea automática depende de T-04, directa o indirectamente: T-15 y T-19 pasan a depender de
  ella. Si T-04 falla, la pausa queda puesta.
- **V1-R-28.** Instalar la App y poner los secretos es un paso 👁 de la demo, el primero.
- **V1-R-29.** La demo siembra también un hallazgo delegable, para que Pedro lo revoque.
- **V1-R-30.** El tope diario sigue contando solo las sesiones de Actions. T-21 recoge si las sesiones a mano
  afectaron a la cuota.

Respuestas de Pedro a la ronda 2 de la V1 (2026-12-19), que usó el mismo encargo y el mismo bloque:

- **Excepción a la regla de la v3.1.1.** La ronda 2 dejó 7 bloqueantes, y con más de 3 la regla manda volver a
  `/crear-spec`. Pedro decide arreglarlos sin reabrir ninguna fase, porque cada arreglo es una frase o una celda
  y no rehace el diseño, y pasar después una validación completa, la V2, con Codex y el mismo bloque de reglas.
  La V2 hace de vuelta final completa (tema 2.2 de la preparación). Reabrir fases obligaría a reconfirmar lo que
  no cambia (tema 2.6), y eso es lo que encareció el piloto (P-10).
- **V1-R-33.** Un bloqueante sin resolver de una validación anterior deja de impedir aprobar si la siguiente acaba
  sin bloqueantes. Los B3, de datos o seguridad, que queden sin resolver los cierra siempre Pedro (V2-R-01).
- **V1-R-41.** T-07 no se parte: se simplifica. La pieza pierde su estado propio, y un hallazgo queda `aparcado`
  mientras dependa de una pregunta de Pedro sin responder. Depende de ella cuando toca la misma pieza o sección.
- **V1-R-42.** El código de terceros que corre fuera del *sandbox* se revisa antes en todos los modos.
- **V1-R-43.** Si los bloqueantes no bajan, manda la parada, y la simplificación solo se propone en el informe.
- **V1-R-44.** En local, la demo usa la CLI y el plugin del mismo commit que sus workflows.
- **V1-R-45.** Si Docker entra, Pedro arranca los servicios antes de abrir la web de la demo.

Respuestas de Pedro a la ronda 1 de la V2 (2026-12-19):

- **V2-R-01.** Un B3 `abierto` sigue su clase: si refuerza una regla de Pedro, lo decide el solucionador, y el
  informe lo marca. Solo es siempre suyo el que queda `sin-resolver`. No se aplica lo que proponía el informe, que
  todos los B3 fueran suyos, porque cambiaba el tema 2.1 de la preparación.
- **V2-R-11 a V2-R-14.** Las tablas de estados que faltaban no cuentan en el tope de cinco mejoras: las pide la regla
  4. T-02 queda marcada como grande por primera vez, sin partirla. Volvió a serlo en la ronda 2: V2-R-31.
- **V2-R-19.** El límite de cuatro vueltas y una revisión corta es del bucle, hasta el informe. Las pasadas tras las
  respuestas se cuentan aparte.
- **V2-R-20.** Una parada temprana no obliga a otra revisión completa. En su lugar, el informe marca las decisiones
  del solucionador que ninguna revisión completa ha visto.
- **V2-R-21.** Un hito que empezó sin diff sigue sin él, aunque se reabra una fase.
- **V2-R-22.** La medida limpia es solo de la validación de este hito.
- **V2-R-23.** T-19 es crítica: instala código de terceros en el portátil y en la nube.
- **V2-R-24.** Para el 229 del piloto basta con reproducir la diferencia entre los dos contadores.
- **V2-R-25.** Qué responde GitHub sin la variable de pausa lo comprueba T-01, a mano y en local. T-02 lo prueba con
  dobles y depende de T-01.
- **V2-R-26.** Si la sesión necesita npm y no se puede garantizar solo lectura, el registro sigue cerrado.
- **V2-R-27.** Si la N3 no puede pasar en la sesión automática y Pedro pasa el resto a mano, T-04 se da por terminada
  con la evidencia del fallo y la N3 en verde en local.

Cierre de la V2 (2026-12-19). La ronda 2 la hizo Codex solo sobre el diff de los arreglos de la ronda 1, una vez:

- **Excepción a la regla de la v3.1.1.** Dejó 3 bloqueantes nuevos (V2-R-28, V2-R-29 y V2-R-30). Por decisión de
  Pedro, los que se arreglan con una frase y no cambian el diseño se arreglan sin otra revisión: el arreglo de estos
  tres no lo ha visto ningún revisor.
- **V2-R-31.** T-02 no se parte, aunque sale grande dos rondas seguidas: es una excepción a la regla 5. Sus dos piezas
  con estados son tablas pequeñas, y una tarea nueva no la habría visto ninguna revisión completa. **Con una
  condición:** si T-02 no cabe en una sesión de Codex, se parte entonces, y la pausa al publicar pasa a una tarea
  aparte que depende de T-01.

Después de la validación (2026-12-19), sin revisión de Codex:

- **La N2 con solo documentos cambiados (P-17 del piloto).** Pedro añade a T-02 el criterio de que, si desde el último
  verde solo han cambiado documentos (`docs/`, los `*.md` de la raíz o el YAML de tareas), la N2 lanza solo los tests
  que los leen y, en Menairos, `spec validar`. Las skills, los agentes y las plantillas no cuentan como documentos,
  aunque sean `*.md`: con ellos, la N2 hace lo de hoy. T-02 pasa a 9 criterios y sigue sin partirse, dentro de la
  excepción de V2-R-31 y con su misma condición.

## Preguntas cerradas con el primer piloto

Salen de `abiertas.md` con lo que se vio en el piloto (anexo B.3 de `hito-2-preparacion.md`):

- **El repaso y su cron irregular:** funcionó, nada se quedó colgado; no se añaden eventos (B.3). Un
  atasco real queda sin probar.
- **Versión instalada frente a la del informe:** sin incidencias; `cierre` no avisa (B.3).
- **Permiso «Actions» de la App en `--comprobar`:** ningún fallo de permisos; no se comprueba (B.3).
- ***Sandbox* de Codex:** las tres validaciones corrieron sin bloqueos (B.3).
- **La validación de la especificación no entra en el CI de un proyecto** (decisión): no se rompió a mitad
  de hito; `spec validar` y `decisiones validar`, sin errores sobre el `main` final (B.3).

## Validación funcional

La demo funcional de `../hitos.md` (hito 2), en `menairos-demo-h2`. Las 👁 las juzga Pedro. Las ✅ las
comprueba el agente de T-21 contra la demo y dejan su acta, con sus enlaces; el cierre del H2 ejecuta las mismas
órdenes en local («La demo»).

- 👁 `/preparar-entorno` para y dice a Pedro lo que le toca: él instala la App y pone los dos secretos y la
  variable.
- ✅ `/preparar-entorno` en automático con las tres plantillas: la App antes del ruleset, los secretos pedidos y `--comprobar` en verde — `uv run pytest tests/demo/test_h2_entorno.py`
- 👁 `/crear-spec` propone las respuestas en bloque. Entre esto y el informe, Pedro dedica 45 minutos
  como mucho.
- ✅ `/validar-spec` termina solo, con un informe único e ids con prefijo; el hallazgo de Pedro sembrado le llega sin que lo resuelva el solucionador — `uv run pytest tests/demo/test_h2_bucle.py`
- 👁 Pedro responde en bloque y revoca una decisión; la pasada revisa solo lo cambiado, y Pedro da su OK para
  publicar.
- ✅ La primera publicación deja la pausa puesta y ninguna tarea arranca hasta que Pedro lanza el orquestador; se comprueba con lo que queda en GitHub, también después de quitarla — `uv run pytest tests/demo/test_h2_pausa.py`
- 👁 Pedro quita la pausa y lanza el orquestador.
- ✅ El hito se construye en automático: la N3 de los dos lenguajes y los tests con navegador pasan en la sesión — `uv run pytest tests/demo/test_h2_automatico.py`
- ✅ Si Docker entra, el back usa una base de datos con Docker en el CI y en la sesión; si no, el acta dice que no aplica — `uv run pytest tests/demo/test_h2_servicios.py`
- ✅ Ningún run en rojo por turnos con la tarea entregada, las denegaciones con su orden y las métricas del PR completas — `uv run pytest tests/demo/test_h2_heredados.py`
- ✅ `frontend-design` llega a la sesión, fijado a su commit — `uv run pytest tests/demo/test_h2_plugins.py`
- ✅ El informe de cierre de la demo trae las métricas de la especificación y capturas de la web — `uv run pytest tests/demo/test_h2_cierre.py`
- 👁 Pedro abre la web en su máquina, tras arrancar los servicios si Docker entra, y funciona como dicen las
  capturas. Después cierra el hito de la demo con `--aprobar`.

## Anexo

<!-- Una entrada por tarea, con la plantilla anexo-tarea.md, en el PR de la tarea. -->

### T-01 — Arreglos heredados de la sesión y del publicador

*Hecha el 2026-12-19.* En local, con Claude Code (Opus 5.5 `high`), en modo manual; plan revisado por
`revisor-plan` (ningún bloqueante) y aprobado por Pedro, con P1 a P5 y, al revisar, P6.

**Qué se hizo**

- **Topes por defecto:** 250 turnos al implementar y 25 al revisar; `sesion.yml`, 275 (la suma).
- **El color del run** lo decide `menairos publicar`: la tabla de la especificación, con un test por
  celda. Los workflows finos, los permisos y el token de la App no cambian.
- **`continue-on-error` va fijo a `true` en el paso de la sesión.** Primero dependía de `inputs.papel`,
  y R3 y R4 quedaron en rojo con la tarea entregada: el runner (2.338.2) evalúa esa clave al acabar el
  paso, con los `inputs` ya cambiados por los de la acción compuesta. Un test prohíbe expresiones en
  ella; los que ejecutan los pasos con programas falsos no imitan al runner y no lo cubren.
- **`metricas.json`** lleva qué cortó la sesión, las órdenes denegadas (filtro nuevo, `redaction.py`) y
  su recuento por programa; el de la v3.1.1 se sigue leyendo. Al comentario y al informe solo llega el
  programa.
- **Las tres líneas de Métricas del PR** las escribe el publicador, con «sin dato» y aviso si faltan.
- **Cuatro avisos** de un run en verde, también en el informe del cierre (sus datos, versión 3).
- **`sesion.dominios_documentacion`.** Cada dominio abre también la red de Bash: lo dice el manual.

**Los 229 turnos con un tope de 125: son dos contadores**

- **El tope (`--max-turns`) cuenta respuestas del modelo; `num_turns`, mensajes de usuario del hilo
  principal más uno.** Cada resultado de una herramienta es un mensaje: diez lecturas en paralelo son
  una respuesta y diez mensajes. Cuadra en las 21 sesiones de `menairos-prueba` que se contaron.
- La sesión del piloto acabó **bien** (`success`, `num_turns` 229). El rojo lo puso `claude-code-action`
  (v1.0.296), que da por fallida una sesión con éxito si `num_turns` pasa del tope. Igual en otras tres
  del piloto (208, 128 y 173). Ninguna llegaba a 275.
- **Sesiones reales que lo enseñan**, con un tope de 6 y los mismos diez ficheros:

  | Prueba | Respuestas | `num_turns` | Cómo acaba |
  | --- | --- | --- | --- |
  | R1, lecturas en paralelo | 2 | 11 | `success`; la acción la da por fallida |
  | R2, de una en una | 6 | 7 | `error_max_turns` |

- **Sin confirmar:** la documentación no explica ninguno de los dos, y un comentario de los tipos del
  SDK (`sdk.d.ts`) dice que `num_turns` son idas y vueltas al modelo, lo que estas sesiones contradicen.
  Otra versión de Claude Code podría contar distinto.

**Medidas**

- **Sesiones reales en `menairos-prueba`, que entregan y siguen leyendo hasta que las cortan:**
  - R3, con un tope de 25: corte por el tope (`error_max_turns`), PR abierto, run **en verde** y aviso
    `tope-con-entrega` en el run y en el comentario;
  - R4, con 4 minutos: corte por el tiempo, sin `execution_file`; PR abierto, run **en verde** y aviso
    `fallo-con-entrega`.
- El filtro, en su peor caso (4000 caracteres hechos a propósito): 6 ms por orden.
- 13 commits; unas 700 líneas nuevas en `src/` y 1 400 en tests. La duración de la N3, en el PR.

**Decisiones del diff**

T-01-D1 a T-01-D10 y T-01-D14, de Pedro (marcadas por impacto alto: D1, D2, D5, D6, D9 y D14);
T-01-D11 a T-01-D13, del agente. En D7, Pedro cambió el plan al revisar: una corrección ya no conserva la N3 del PR (P6).

**Versiones incorrectas**

Las 18 del plan y 8 más, en copias aparte: todas hacen fallar su test. La 20 (tapar solo una palabra
tras `Authorization`) sobrevivió a la primera y pidió un test más.

**Revisión**

`/code-review high`: 5 hallazgos. Corregidos: dos formas de escapar del filtro (un esquema que no es
Bearer, y `-sSu`, `DB_PASS` o un valor con espacios), una orden que tardaba 32 s en filtrarse, una N3
(`152 s fixes GH-12`) que podía cerrar otro issue y, con P6, la N3 de un commit anterior.

**Límites conocidos**

- El filtro no ve una contraseña corta sin nombre delante (`-p hunter2`) ni una clave troceada.
- Si se relanza el publicador, el comentario de métricas ya escrito no cambia; el aviso del run sí sale.
- `sesion.dominios_documentacion` admite un nombre que resuelva a una IP local (`127.0.0.1.nip.io`).

**Para T-02**

Leer una variable de Actions que no existe da **404**, con `{"message": "Not Found",
"documentation_url": "…", "status": "404"}`; si existe, 200 con `name` y `value`. Se leyó en
`menairos-prueba` con el `gh` de Pedro, no con el token de la App: sin permiso podría responder otra cosa.

**Pendiente**

Nada de la tarea. La v3.1.1 rechaza `sesion.dominios_documentacion`: `menairos.toml` de este repo no la
lleva hasta la versión siguiente.

### T-02 — Arreglos heredados de la CLI y del entorno

*Codex en la nube, modo manual. Plan aprobado por Pedro: 2026-12-20T19:02:04Z.*

**Qué se hizo**

Los ajustes conservan las subidas y limitan las bajadas al 25 %, con diez muestras y el suelo del
esquema; para sesiones por tarea son diez tareas. Regresión del piloto con datos aportados por Pedro:
8 sesiones de implementar, 9 de revisar y 1 de corregir, en 8 tareas. Se conservan A1 (125 → 250
turnos) y A2 (20 → 21); no se proponen A3 (90 → 36 minutos), A4 (20 → 8) ni A5 (8 → 5 sesiones).
Los identificadores y datos de prueba son sintéticos.

La pausa al publicar sigue sus seis celdas, con el 404 de T-01, y se pone antes de escribir la
publicación; el modo seco la anuncia sin escribir. El ruleset usa la respuesta de GitHub: solo
422 «Invalid integration ids» significa App sin instalar y detiene los pasos posteriores, sin
consultar instalaciones. La skill pide la App antes del ruleset y los tres requisitos del automático;
la CLI comprueba nombres paginados, nunca valores de secretos, solo en automático en Actions.

Las dos claves de módulos siguen en el esquema, con avisos cuando están escritas; el informe dice
«sin efecto». Sin plantillas.txt el hook calla. Los tests del repo permiten un hito aún sin su primer
cierre de fase 8, sin eximir una fase reabierta ni relajar el validador público.

N2 compara con el árbol del último verde, incluidos commits, nuevos y borrados. Si solo hay documentos,
ejecuta los lectores de scripts/comprobaciones-documentos.txt y spec validar. La plantilla base lleva
la misma N2; sin lectores declarados conserva N1, y no migra proyectos que no regeneran sus scripts.
Skills, agentes y plantillas no son documentos para esta selección, aunque sean Markdown.

**Observaciones de esta nube**

- El buscador del clon del script de nube usa una coincidencia literal con comillas dobles: con
  `repo = "ejemplo/demo"` encuentra el texto, con `repo = 'ejemplo/demo'` no. No se cambia en T-02.
- La función de detección devuelve `local` en esta nube de Codex. No se cambia en T-02.
- `uv run --frozen menairos contexto 136 --json` terminó con código 1 por HTTP 403 al leer
  `issues/136/dependencies/blocked_by`: «GitHub repository access forbidden». Se continuó con la
  salida de código 0 aportada por Pedro. No demuestra que la clasificación local cause el 403.
- La instalación previa en esta máquina usó cachés escribibles en /workspace; no se publicaron
  credenciales ni se escribieron ajustes reales de GitHub durante las pruebas.

**Decisiones del diff**

T-02-D1 a D9, de Pedro; D10 y D11, del agente, en el fichero de decisiones de la tarea.

**Revisión propia**

Hallazgo importante corregido: el formato de texto de la publicación no contemplaba «variable» y
podía fallar al anunciar la pausa. Se añadió su representación y un test de texto y JSON.
Los demás límites se cubren con dobles, estados sintéticos y repos temporales.
Se ejecutaron tres versiones incorrectas en memoria: mínimo de nueve muestras, redondeo hacia abajo
y ausencia del suelo por defecto; sus tests fallaron en los tres casos, como se esperaba.
La primera N1 completa detectó una expectativa antigua de la demo (bajar con cinco sesiones);
se actualizó al contrato del H2 y se repitió la comprobación. No fue un fallo de N3.

**Comprobaciones**

N1 dirigida: 1456 tests aprobados, 3 externos omitidos y 1 lento excluido; formato, lint y tipos verdes.
La N2 completa posterior quedó verde: 8663 tests aprobados, 27 externos omitidos y 7 lentos excluidos,
con formato, lint y tipos correctos; 529,353 s en total (pytest: 496,46 s).
N2 documental real, tras un cambio solo en este anexo: 15.014 s, salida 0, 50 tests lectores
aprobados y spec validar sin errores (dos avisos A07 esperados por los módulos sin efecto).
No ejecutó formato, lint, tipos ni el resto de tests: cumple el límite de menos de 60 s.
N3 final, una ejecución sobre el commit 520cd9b (todo el código en commits):
inicio 2026-12-20T19:36:25Z, fin 2026-12-20T19:46:21Z; duración monotónica 595.418 s
(9 min 55,418 s), salida 0. Formato, lint y tipos verdes; pytest: 8668 aprobados y 29 externos
omitidos en 559,37 s; spec validar: ningún error y los dos avisos A07 esperados. Terminó en esta
sesión de Codex sin alcanzar un límite; no establece un máximo general de la plataforma.
Este resultado y sus horas se añaden después en un commit solo documental, comprobado con N2
(documentos) y N1 dirigida; no se repite N3 ni se atribuye al código una ejecución distinta.
La duración observada aquí no establece un máximo general de Codex: esa parte queda en abiertas.md.

**Refuerzo tras la revisión**

Por petición de Pedro, se integró origin/main con T-11 y T-14 y se añadió una comprobación del
catálogo de lectores documentales en la N3 normal (T-02-D12). Analiza las órdenes con shlex y los
ficheros con AST, sin importar ni ejecutar los lectores: no necesita red ni Node. Detecta ficheros
y funciones borrados o renombrados y no acepta una función anidada como lector del módulo.
Los casos de prueba incluyen comentarios, rutas entre comillas, parametrizados y un módulo que
lanzaría una excepción si se importara. Revisión propia del cambio: sin hallazgos pendientes.
N1 dirigida verde: formato, lint y tipos correctos y cinco tests aprobados. El fichero no lleva
marcas node, externa ni slow: se ejecuta en N1 y en la N3 normal.
Nueva N3 normal tras integrar T-11 y T-14: inicio 2026-12-20T22:21:07Z, fin 2026-12-20T22:26:25Z;
duración monotónica 317.189 s (5 min 17,189 s), salida 0. Pytest: 8876 aprobados y 35
omitidos en 296,77 s, incluidos los cinco casos del nuevo test en verde. Formato, lint y tipos verdes;
spec validar sin errores y con los dos avisos A07 esperados. Una sola ejecución de N3 para este
refuerzo. La medida se incorpora al mismo commit después de la prueba, sin cambiar el código probado;
la medida anterior se conserva como histórica.

**Pendiente**

El PR ya está abierto y este refuerzo se sube a la misma rama por petición de Pedro. No se ponen
etiquetas ni se abre otro PR. La revisión y la fusión siguen a cargo de Pedro.

### T-03 — Verificación web: localhost, navegadores, npm y servicios

*Hecha el 2026-12-20.* En local, con Claude Code (Sonnet 5.5 `high`), en modo didáctico; plan aprobado
por Pedro, con P1 a P3 y una condición (parar si una sesión de hoy podía usar el socket de Docker), y P4
decidida por Pedro con la evidencia delante.

**Docker no entra en el H2:** la sesión no llega por `localhost` a un servicio que arrancó un paso sin
modelo, así que los datos van en SQLite y Pedro cierra T-20 como no planificada.

**Qué se hizo.** Respuestas (todos los runs: Claude Code 2.1.337 e imagen `ubuntu-24.04` 20261129.29.1)

| Pregunta | Respuesta | Run en `menairos-prueba` |
| --- | --- | --- |
| ¿Llega por `localhost` a un servicio de otro paso? | **No** (P1) | [C](https://github.com/pdromer0/menairos-prueba/actions/runs/50550665974) |
| ¿Queda fuera de su alcance el socket de Docker, con los servicios en marcha? | **Sí** | [C](https://github.com/pdromer0/menairos-prueba/actions/runs/50550665974); sin servicios, [A](https://github.com/pdromer0/menairos-prueba/actions/runs/50549422758) |
| ¿Llega a un servidor propio y lo abre un navegador ya instalado, sin red? | **Sí**, con los de Playwright (P4) | [C](https://github.com/pdromer0/menairos-prueba/actions/runs/50550665974); el del runner, [B](https://github.com/pdromer0/menairos-prueba/actions/runs/50550250133) |
| ¿Qué puede leer del registro de npm? | Hoy, nada (403). Al abrirlo, metadatos y paquetes, y pasa un `POST` | [B](https://github.com/pdromer0/menairos-prueba/actions/runs/50550250133) y [C](https://github.com/pdromer0/menairos-prueba/actions/runs/50550665974) |
| ¿Hace falta? | **No**: `npm ci` antes de la sesión y `npm test` en ella, con el registro cerrado | [C](https://github.com/pdromer0/menairos-prueba/actions/runs/50550665974) |

**Cómo se probó**

- En la rama `chore/t03-sonda` de `menairos-prueba`, que se queda como evidencia. A y B llaman a
  `sesion.yml` de la v3.1.1 (`ccd5e4d`) sin cambios. C copia su job `sesion`, porque no admite un paso de
  servicios; un script comprobó que la copia solo añade pasos y escribe las entradas a mano. Cuatro
  sesiones con modelo (C son dos).
- Cada prueba tiene un control fuera del *sandbox*: si el control falla, el resultado no vale.
- Servicios: Postgres y un servidor HTTP con Docker Compose, imágenes fijadas por su huella, en
  `127.0.0.1`. npm se llamó con `uv run npm`: la sesión no permite `npm`.

**El registro de npm, abierto:** `GET /react/latest` y `GET /semver/-/semver-7.7.3.tgz` dan 200, y el
`POST` de `npm audit` (no escribe nada), también: el filtro es por dominio, no por método.

**Los servicios**, desde la sesión:

| A `127.0.0.1:5432` | Ajustes de hoy | Con el puerto permitido |
| --- | --- | --- |
| Cliente normal (`psycopg`) o TCP directo | `Connection refused` | `Connection refused` |
| Por el *proxy* (`CONNECT` o SOCKS5) | denegado | llega |
| `psycopg` con un reenviador en la misma orden | no llega | `SELECT 1` correcto |

- El *sandbox* tiene su propia red: su `localhost` no es el del runner. El HTTP del 8000 da lo mismo. Un
  puerto sin declarar (8999) y `localhost` por nombre no llegan nunca.
- **Ajustes que hubo que cambiar** (solo en «C ajustada»; con los de hoy, ninguno):
  `sandbox.network.allowedDomains = ["127.0.0.1:5432", "127.0.0.1:8000"]` para los servicios, y
  `WebFetch(domain:registry.npmjs.org)` en `permissions.allow` para leer npm.

**El socket de Docker**

- Fuera: se crea un socket Unix, `GET /_ping` contesta `200 OK` y el demonio es el 28.0.4.
- En la sesión, con y sin servicios: `socket(AF_UNIX)` da `EPERM` en sus tres tipos y `docker version`,
  `socket: operation not permitted`. `socketpair()` sigue permitido, pero un par de datagramas no
  conecta con Docker (`ECONNREFUSED`).

**El navegador**

- El Chrome (158) y el Chromium del runner **no arrancan**: `process_singleton_posix.cc`, `socket()
  failed: Operation not permitted`. Necesitan el socket Unix que el filtro niega.
- El *headless shell* (161) y el Firefox (162) de Playwright 1.66.1 cargan la página de un servidor de la
  misma orden y ejecutan su JavaScript.
- Un servidor arrancado por una orden no se alcanza desde la siguiente (`Connection refused`).

**Medidas:** 4 sesiones con modelo de las 8 permitidas. La duración de la N3, en el PR.

**Versiones incorrectas** (a las sondas, en local): sin servidor escuchando, ruta de socket inexistente y
sonda fuera del *sandbox* dan «no válido»; un servidor que solo acepta la conexión da «no llega». El
plan daba por bueno el Chrome del runner: fue su única predicción fallida.

**Revisión:** `/code-review medium`, 4 hallazgos, corregidos: la nota sobre `npm`, qué navegadores se
probaron, qué se leyó del registro y los apartados de esta entrada.

**Límites:** se probó Playwright para Python, no `@playwright/test`. Sin probar: el Chromium completo,
WebKit, el modo con ventana y las capturas de pantalla. La sonda solo tenía una dependencia de npm.

**Para T-12:** los navegadores se instalan antes de la sesión (`playwright install --with-deps`); valen
el *headless shell* y Firefox, no `channel: "chrome"`. `test:e2e` arranca su servidor en la misma orden.
El registro de npm sigue cerrado y las dependencias se instalan antes. `npm` no está entre las órdenes
permitidas, pero `uv run npm` pasa: lo que contiene es el *sandbox* y su red, no esa regla.

**Para T-21:** los datos van en SQLite y el acta de servicios es «no aplica».

**Decisiones del diff:** T-03-D1 a D5 y D7, de Pedro; D6, D8 y D9, del agente.

**Pendiente:** Pedro cierra T-20 como no planificada. Si Docker vuelve (`hitos.md`, «Más adelante»),
hacen falta el puerto en `allowedDomains` y un reenviador dentro de cada orden que use el servicio.

### T-04 — Reglas de contenido de la especificación

*Hecha el 2026-12-19, en una sesión automática (Sonnet, `high`), sin revisor del plan porque la tarea no es crítica.*

**Qué se hizo**

- Las cinco reglas de `hito-2.md#reglas-de-contenido`, con el mismo texto, en tres sitios:
  `plugin/skills/crear-spec/reglas.md` (nuevo; `SKILL.md` manda leerlo en «Siempre»), el agente
  `plugin/agents/revisor-spec.md` (Claude) y `src/menairos/plantillas/revisor/revisor-spec.md`, el
  prompt que lleva Codex.
- El revisor pide el caso `(B1)` a `(B4)` al principio de cada bloqueante y manda lo demás a
  «Mejoras»; ordena las mejoras y trata una tabla de estados que falta como B1 o como mejora.
- Las plantillas `diseno.md`, `hito-N.md` y `producto.md` explican dónde va cada cosa y cómo es una
  tabla de estados (ejemplo en un bloque de código dentro de un comentario); un `spec nuevo` las recibe.
- `tests/test_reglas_de_contenido.py` (19 tests).

**Decisiones del diff**

T-04-D1 (reglas en el prompt, no en el texto del encargo), D2 (`reglas.md` aparte por el tope de
`SKILL.md`), D3 (el caso B1–B4 se pide, la CLI no lo exige: el formato es de T-05), D4 (el test compara
los tres sitios, no `hito-2.md`) y D5 (explicaciones como comentarios, ejemplo en un bloque de código).

**Medidas**

- N1 de los tests tocados: 453 pasan. Con el test nuevo y los de revisión, `/crear-spec`, plantillas y
  `spec nuevo`: sin cambios en los que ya había.
- `SKILL.md`: de 10 348 a 10 625 caracteres (tope, 11 000).
- **N3 en la sesión automática: no pasa.** Tardó 3 min 32 s (`pytest`, 201 s): 65 fallos, 6 725 pasan y
  33 se saltan. Son los **mismos 65** que dan los tests en el commit base (`cf4aa3c`), sin ninguno
  nuevo: ruff, pyright y `spec validar` salen bien. Ocho ficheros de test: `test_publicar*.py` (62: el
  doble de GitHub dice `PullRequest.head: invalid`, porque la rama no llega al `origin` local; causa
  exacta sin determinar), `test_stack_generado.py` y `test_entorno_comprobaciones_real.py` (`uv sync`
  sin salida a `files.pythonhosted.org`, que el *sandbox* niega) y `test_marca_seguimiento.py` (1, la
  misma causa que los de `publicar`). La N3 se corrió una sola vez: no hay nada en el código de la tarea
  que corregir, y una segunda daría lo mismo.
- El anexo se escribió después de la N3 (para poder dar su duración), en un commit que solo toca este
  fichero.

**Versiones incorrectas**

1. Cambiar «cinco» por «tres» en la regla 3 de `reglas.md`: falla el test de mismo texto.
2. Cambiar el final de la regla 5 en el prompt de la CLI: falla el mismo test.
3. Quitar del prompt la petición de `(B1)`…`(B4)`: falla el test de lo que recibe Codex.
4. Quitar la explicación de la tabla de `diseno.md`: falla el test de plantillas.
5. Quitar de `SKILL.md` el punto de las reglas: falla el test de `/crear-spec`.

**Revisión**

`/code-review medium`: 5 hallazgos, todos menores. Corregidos 2 (mejoras ordenadas y tabla que falta como
B1 o mejora; el ejemplo de tabla es código para el parser, con test). Sin cambio 3: las reglas 3 y 5 son el
texto de Pedro tal cual y el seguimiento de rondas es del formato 2 de T-05; `SKILL.md` queda con 375
caracteres de margen y el punto nombra las cinco reglas.

**Pendiente**

La decisión de Pedro sobre la N3 (criterio 5): pasar el resto del hito a mano, con la N3 en verde en
local, o arreglar el entorno de la sesión. Hasta entonces no se lanza otra tarea automática.

### T-05 — Capa 1: tablas de estados e informe de revisión en dos formatos

*Hecha el 2026-12-19, en una sesión automática (Sonnet, `high`), sin revisor del plan porque la tarea no es crítica.*

**Qué se hizo**

- **E17** en `spec validar` (`spec_tables.py`): un error por cada celda vacía, o con solo un guion, de una
  tabla de estados (la de una primera cabecera que empieza por «Estado») de `producto.md`, `diseno.md` y
  `hito-N.md`, con el documento, la línea y la columna. Las demás tablas, y lo que está en un bloque de
  código, no se miran. Las tablas de este repo salen limpias.
- **Formato 2 del informe** (`spec_report.py`): modelo, lector y escritor, con todos los campos de cada
  hallazgo. Un campo que falta, una clase o un estado que no existen, un id repetido, un «depende de» que no
  existe o una sección que no es la del estado es un error que dice cuál. Un hallazgo leído se escribe con
  las líneas con que se leyó. La sintaxis, que la especificación no fijaba, está en `diseno.md`.
- **La tabla de estados** (`spec_report_states.py`): las 42 celdas, y empezar y acabar una validación.
- **Los dos formatos** (`spec_report_files.py`): el formato se distingue por su cabecera; `spec_review.py`
  no cambia. `start_validation` aparta el informe antiguo, con los mismos bytes, en
  `revision-hito-N-anterior.md` y empieza en formato 2 con `V2`; con uno de formato 2, sigue con el prefijo
  siguiente sin tocar lo anterior.
- **Qué impide aprobar** (`spec_report.blocking`): lo usan E15, `spec aprobar` y `spec publicar`.
  `spec revision preparar` y `guardar` rechazan un informe de formato 2.
- Tests nuevos: 258 (`test_spec_tablas`, `test_informe_formato2`, `test_informe_estados`,
  `test_informe_bloqueo` y `test_informe_dos_formatos`).

**Decisiones del diff**

T-05-D1 (sintaxis del formato 2), D2 (`En curso` y `Validaciones` en la cabecera: «la última acabó» necesita
saber si sigue corriendo), D3 (módulos nuevos, `spec_review.py` intacto), D4 (sin órdenes nuevas: las lanzan
T-07 y T-08), D5 (cuándo se aparta un informe antiguo: sin nada abierto y sin pisar un `-anterior`), D6 (no
se empieza otra validación con algo en curso o pendiente), D7 (clases de Pedro: opciones, y no las decide
el solucionador), D8 (el guion, las filas cortas y dónde acaba una tabla) y D9 (la respuesta de Pedro sobre
D5: se mantienen sus dos condiciones y `hito-2.md` las dice).

**Medidas**

- N1 de los tests tocados y de `spec validar`, `spec revision`, `spec aprobar` y `spec publicar`: 780
  pasan y 3 se saltan (los 3 ya se saltaban).
- La duración de la N3 está en las Métricas del PR: el anexo va antes que ella.
- `/code-review medium` sobre el diff: 5 hallazgos menores.

**Versiones incorrectas**

1. Mirar todas las tablas, no solo las de estados: fallan 5 tests de `test_spec_tablas`.
2. Cambiar la celda `aparcado × Pedro responde` a «igual»: falla su caso de `test_informe_estados`.
3. Quitar la excepción del B3 de una validación anterior: fallan 2 tests de `test_informe_bloqueo`.
4. Ignorar `En curso` al decidir la excepción: falla el test de la validación en curso.
5. Apartar el informe antiguo leyéndolo y volviéndolo a escribir: fallan el test del BOM y los finales de
   línea y el del fallo al escribir.
6. Pisar un `-anterior.md` que ya existe: falla su test.
7. Tras la revisión, sin las dos correcciones: fallan 6 tests.

**Revisión**

`/code-review medium`: 5 hallazgos menores. Corregidos 2: una fila con solo barras escapadas daba un E17
falso, y `spec aprobar` no volvía a mirar el informe de formato 2 como hace con el anterior. Sin cambio 3:
una línea de campo que empieza por otra etiqueta en negrita es un error a propósito (callaría una etiqueta
mal escrita); la aprobación se retira antes de escribir, como en `spec revision guardar` (una aprobación
vieja sobre un informe nuevo sería peor); y la carrera entre comprobar y mover `-anterior.md` pide dos
sesiones a la vez, que el bucle no hace.

**Ajustes de la revisión (ronda 1)**

- **D1:** el formato 2 admite en De Pedro los avisos «- V2-R-05 dependía de V2-R-03, revocado» que pide la
  tabla de estados (`Report.notices`, `spec_report_states.add_notices`); `diseno.md` los recoge y D1 pasa a
  impacto alto, para que Pedro la mire. Un aviso fuera de De Pedro, o de algo que no decidió Pedro, es un error.
- **D5:** Pedro eligió la opción A (D9): `hito-2.md` dice ya las dos condiciones y el código no cambia.
- Un id con un cero de más (`V1-R-001`) es un error, y no se lee como `V1-R-01`; E17 de una tabla antes del
  primer encabezado sale sin ancla (no `#`); sobra un argumento sin usar en un test.
- `/code-review medium` de los ajustes: 4 menores. Corregidos 3: un aviso con punto final no es un aviso, uno
  que nombra lo que no existe, a sí mismo o repetido es un error, y los avisos van antes de los hallazgos. Sin
  cambio: E17 con `path` vacío, que es la convención de «todo el fichero» de E10 y E14.
- **Sin cambio:** el motivo `capa-1` de `spec aprobar` con un informe de formato 2. `spec aprobar` no muestra el
  texto de «La capa 1 tiene errores» (dice «todavía no se puede aprobar»), y con el formato anterior ya da
  `capa-1` para E15; cambiarlo solo en el formato 2 los haría distintos.

**Ajustes de la revisión (ronda 2)**

- **D7 (revisión, importante):** lo que espera a Pedro lleva opciones y recomendación por su estado, no solo por
  su clase. El lector da error con un `de-pedro` de una clase del solucionador o `no-converge` sin ellas, y
  `abierto` o `aparcado` × «es de Pedro» se rechaza si el hallazgo aún no las lleva (quien lo marca como de
  Pedro las pone antes). `diseno.md` y D7 lo dicen. Un `aparcado` de una clase del solucionador sigue sin
  necesitarlas.
- Sin cambio: la aprobación se retira antes de escribir el informe (menor 2, como `spec revision guardar`), y
  que este repo ya tenga `revision-hito-2-anterior.md` (menor 3, T-05-D9) ya está en «Pendiente» para T-07 y T-08.
- Versión incorrecta: pedir las opciones solo por la clase, como antes, hace fallar 4 tests.
- `/code-review medium` de los ajustes: 4 hallazgos. Corregidos 3: la misma guarda vale para `pasa a depender de
  una pregunta de Pedro` de una clase de Pedro, y los mensajes dicen «lo que espera a Pedro» para una clase del
  solucionador y no suenan a consejo ajeno. Sin cambio: el lector ya rechaza un campo vacío, así que «tiene
  recomendación» significa lo mismo al leer que al pasar a Pedro.

**Pendiente**

- T-07 y T-08 conectan `start_validation`, `apply` y `finish_validation` a órdenes de la CLI; hasta
  entonces solo se usan desde la biblioteca.
- Este repo ya tiene `revision-hito-2-anterior.md` (la V1 a mano): una validación nueva del hito 2 se
  rechaza hasta que Pedro la mueva a mano (T-05-D9, su respuesta al escalado).
- Un hallazgo no admite una línea suelta que empiece por `**Etiqueta:**` ni listas dentro de un campo, salvo
  las opciones: el escritor no las genera, pero quien lo edite a mano lo verá en E15.

### T-12 — La sesión automática para cualquier stack

*Hecha el 2026-12-20.* En local, con Claude Code (Opus 5.5 `high`), en modo manual; plan aprobado por
Pedro con P1 a P5, revisado antes por `revisor-plan` (un bloqueante, dos importantes y menores, corregidos en
el plan).

**Qué se hizo**

- **`[instalacion]` en `plantilla.toml`** (`gestor`, `registros`, `navegadores`): obligatoria en las de
  lenguaje, prohibida en `base`. `gestor` es `uv` o `npm`.
- **`menairos sesion instalar`** (`session_install.py`) sustituye al `uv sync` escrito en `sesion.yml`. Para en
  la primera plantilla que falla, la nombra en una anotación del run y sale con 1.
- **npm:** `npm ci` sin scripts, sin *shell* y sin git, tras comprobar `package-lock.json` entero.
- **Navegadores:** el instalador de Playwright corre en *bubblewrap*, sin `--with-deps`.
- **La red de la sesión no cambia:** `registros` no abre nada, y `registry.npmjs.org` es un error como dominio
  de documentación, en el proyecto y en una plantilla.

**Cómo se cumple cada criterio**

| Criterio | Prueba |
| --- | --- |
| 1. El manifiesto lo declara | `test_stacks.py`, `test_esquemas.py` |
| 2. Python, igual que en la v3.1.1 | Copia congelada en `tests/data/sesion_v311/`, hecha con el código de esa etiqueta: ajustes de los 4 papeles, 18 pasos y lo que recibe `uv`. Real: [R3](https://github.com/pdromer0/menairos-prueba/actions/runs/50616482736) |
| 3. Ni scripts ni secretos | Test del paso y [R1](https://github.com/pdromer0/menairos-prueba/actions/runs/50616657726) |
| 4. El bloqueo de `main` | Test con git de verdad y los pasos en su orden |
| 5. La red no se amplía | Test en los 4 papeles, con npm y navegadores |
| 6. El fallo dice la plantilla | Test y [R2](https://github.com/pdromer0/menairos-prueba/actions/runs/50616478100): «Sesión» saltada y el error nombra `python-uv` |

**Pruebas reales** (rama `chore/t12-sonda` de `menairos-prueba`, que se queda; Node 22.23.5 y npm 10.9.9)

- **R1, sin modelo:** un paquete con `preinstall`, `install` y `postinstall` no deja su marca; con `npm ci`
  normal, deja las tres. Una dependencia de git que no está en el bloqueo ejecuta su `prepare` con
  `--ignore-scripts` y **no** con la orden de Menairos. Dentro de *bubblewrap* no se llega a Docker ni a
  `sudo`, ni se escribe en el proyecto; fuera, sí a los dos. El *headless shell* 161 y el Firefox 162 abren
  una página sin red y sin instalar paquetes del sistema.
- El [primer R1](https://github.com/pdromer0/menairos-prueba/actions/runs/50616473943) salió en rojo por la sonda:
  `curl -f` tomaba por «sin red» la respuesta de la raíz del CDN. Solo se cambió esa línea.
- **R3, una sesión con modelo** (la única): `uv run pytest -q` pasa sus 22 tests, sin denegaciones.

**Versiones incorrectas:** 37, todas detectadas. Una sobrevivió a la primera (un *workspace* que dice
empaquetar a otro) y se añadió su test.

**Revisión:** `/code-review high`, 8 hallazgos. Corregidos siete: el `prepare` de git, `inBundle` sin quien
empaquete, el *shrinkwrap* de dentro de un paquete, una huella que no lo es, rutas con `%2e` o `~`, las órdenes
`::` en la salida de los programas y el texto sobre los *sockets*. El octavo, los espejos del registro, se avisa en
el manual: una lista nunca estaría completa.

**Límites**

- El instalador de los navegadores comparte la red del runner: ve su `127.0.0.1` y sus *sockets* abstractos
  (en R1, de systemd, multipath e iSCSI; ninguno de Docker).
- Si un paquete dice en el bloqueo que empaqueta a otro y su `.tgz` no lo trae, npm puede bajarlo sin huella.
- `uv sync` construye los paquetes que solo se publican como fuente (P2, en `abiertas.md`).
- Los navegadores se probaron fuera de la sesión; dentro de ella los probó T-03, con `--with-deps`.

**Para T-14:** declara su `[instalacion]`; con `navegadores`, el proyecto necesita `@playwright/test`. Node tiene
que estar en `/usr`: si usa `setup-node`, hay que montar su carpeta en `confined`. `Bash(uv run *)` deja pasar
`uv run npm` (P3), así que sus denegaciones de publicar o ejecutar paquetes tienen que cubrir esa forma. Si el
ADR elige otro gestor, se añade en `session_install.py`.

**Para T-17:** `.npmrc` tiene que ser ruta protegida: cambia el registro de un *scope* fuera del *sandbox*.

**Para T-19:** `session_install.install` sirve también en local y en la nube.

**Decisiones del diff:** T-12-D1 a D7, de Pedro; D8 a D11, del agente.

### T-14 — Plantilla typescript-node

*Hecha el 2026-12-20.* En local, con Claude Code (Opus 5.5 `high`), en modo manual; plan aprobado por
Pedro con P1 a P7, revisado antes por `revisor-plan` (un bloqueante, cinco importantes y menores, corregidos
en el plan).

**Qué se hizo**

- **`plantillas/stacks/typescript-node/`:** los cinco scripts con Biome, TypeScript, Vitest, Vite y Playwright
  (ADR 0036), su bloqueo de 99 entradas, N1, N3, CI, hooks, permisos y un `web/` mínimo sin framework. La N3
  mira que cada script tenga texto: npm sale con 0 si está vacío.
- **`menairos sesion instalar` usa el Node de `.node-version`**, copiado de la caché del runner a la carpeta de
  root. `sesion.yml` no cambia.
- **`node` y `pre-commit`** son herramientas que una plantilla puede pedir; pre-commit, la 4.7.0 exacta.

**Cómo se cumple cada criterio**

| Criterio | Prueba |
| --- | --- |
| 1. El ADR | [0036](../decisiones/0036-plantilla-typescript-node.md) |
| 2. Un proyecto nuevo pasa los cinco | Local: `menairos entorno repo` y su N1 y N3 (5,2 s). CI: [E2](https://github.com/pdromer0/menairos-prueba/actions/runs/50672237002), los pasos del CI generado sin cambiar ninguno |
| 3. La N3 dice qué script | `test_typescript_node.py`: los cinco, si fallan, faltan o están vacíos |
| 4. Permisos | Todas las abreviaturas de npm 11.21.3 en 5 formas: 210 denegadas y 325 que preguntan; la misma regla en todas las plantillas |
| 5. Las comprobaciones | `menairos entorno comprobaciones` en `chore/t14-sonda`: los seis fallos y los tres de `base` (41 s) |
| 6. El CI | Solo Python (copia congelada de la v3.1.1), solo TypeScript y los dos |
| 7. Sin Node ni red | N3 sin Node en el `PATH` y sin red (`unshare -cn`): 8750 pasan y 35 se saltan |

**Las pruebas que necesitan Node y red**, fuera de la N3 (6 tests, unos 45 s con el navegador ya bajado):

```bash
MENAIROS_PRUEBAS_NODE=1 uv run pytest -m node
```

**Pruebas reales** (rama `chore/t14-sonda` de `menairos-prueba`, que se queda; ninguna sesión con modelo)

- [E4](https://github.com/pdromer0/menairos-prueba/actions/runs/50672239537), con los pasos de `sesion.yml`: el Node
  pasa de 22.23.5 a 26.13.1 (npm 11.20.0) en el paso siguiente. La copia (230 MB) es de root y no se puede
  plantar nada en ella. La N3 pasa sin red, con el navegador.

**Versiones incorrectas:** 130, todas detectadas. Otra, quitar `uv run *pnpx *`, no cambiaba nada porque ya la cubre
`uv run *npx *`: se quitó la regla.

**Revisión:** `/code-review high`, 7 hallazgos. Corregidos: `npm link`, que baja un paquete sin fijar, y `uninstall` y
`dedupe`, que cambian el bloqueo; `web/.env.local`, que git no ignoraba; y el aviso de que el hook de pre-commit
se instala a mano. Dos son de T-15 y T-19, abajo. Otros dos quedan para Pedro, porque cambian `entorno repo`:

- **Los ficheros de ejemplo se reclaman siempre:** si un proyecto borra `web/index.html` o `saludo.ts`, `--comprobar`
  no vuelve a verde y `entorno repo` los escribe otra vez. Ya pasa con los de `python-uv`, pero con un
  framework pasará en todos.
- **Un repo con su propio `package.json` y sin bloqueo** recibe el de la plantilla, que no casa: sale el conflicto
  de `package.json`, y `npm ci` falla con su mensaje.

**Límites**

- `politica` retiene todos los PR de un proyecto así hasta T-17, y `entorno repo` no instala las dependencias ni
  el navegador hasta T-19.
- Si se borra `package-lock.json` con `node_modules/` al lado, npm lo rehace sin huellas y la instalación lo
  rechaza. Lo dice el `AGENTS.md` de la plantilla.
- Las reglas de permisos frenan un descuido: `node_modules/.bin/…` o un script de `package.json` las esquivan.

**Para T-15:** `entorno comprobaciones` prepara y lanza todo con el *runner* de la primera plantilla del stack: con
dos lenguajes, las de TypeScript salen en rojo. El CI ya sale para los dos.

**Para T-16:** sin navegador, el mensaje de Playwright propone `npx`, denegado. Falta probar la sesión con modelo.

**Para T-17:** git ya ignora `*.local`; falta el ejemplo sin valores. `.npmrc` y `.node-version` tienen que ser rutas
protegidas, y falta el lector de `package-lock.json`.

**Para T-19:** falta la entrada de `typescript-node` en `PREPARE` (dependencias, navegador y hook de pre-commit) y en
`DEPENDENCY_FILES` de `/sincronizar`. Hasta entonces, `pre-commit install` es a mano, y sin él ningún commit
local pasa por gitleaks.

**Issue para después del H2** (lo abre Pedro; etiqueta `tipo:idea`). Título: «Cerrar `uv run --with` en
`python-uv`: ejecuta paquetes sin fijar».

> **Idea.** Que la plantilla `python-uv` deniegue lo que ejecuta o publica paquetes que no están en `uv.lock`:
> `uv run` con `--with`, `--with-requirements` o `--with-editable`, `uvx`, `uv tool run` y `uv publish`.
>
> **Motivación.** `Bash(uv run *)` permite hoy `uv run --with PAQUETE …`, que baja y ejecuta un paquete sin fijar
> sin preguntar a nadie. `typescript-node` ya deniega lo equivalente (`npx`, `npm exec`). En la sesión automática
> lo frena la falta de red; en local, nada. Un proyecto solo Python no cambia en el H2.
>
> **Alternativas.** Cambiar `Bash(uv run *)` por una lista de órdenes (pytest, ruff, pyright, menairos): más
> estricto, pero cada proyecto tendría que ampliarla. Dejarlo como está y anotarlo como límite.

**Decisiones del diff:** T-14-D1 a D9, de Pedro; D10 a D13, del agente.

### T-09 — /crear-spec con propuestas en bloque

*Hecha el 2026-12-20, en una sesión automática (Sonnet, `high`), sin revisor del plan porque la tarea no es crítica.*

**Qué se hizo**

- **`plugin/skills/crear-spec/bloques.md`** (nuevo): tres bloques (producto, fases 1 a 3; técnico A, 4 a 6;
  técnico B, 7 y 8), qué es de Pedro en cada uno, la lista (una por bloque, con opciones, la consecuencia de
  cada una y la recomendación), el ciclo (borrador de todo el bloque, presentarlo con su OK, «Lista para
  cerrar» y cierre una a una con `spec fase cerrar` y su commit), la tabla de estados de «Propuestas en
  bloque» tal cual y cómo se reanuda a mitad de un bloque.
- **`SKILL.md`:** un punto «En bloques» en «Siempre» que manda leer `bloques.md` antes de preguntar y lleva las
  dos prohibiciones (no dar por decidido lo que Pedro no contesta; no cerrar con algo suyo pendiente: al
  compactar solo se conserva el inicio de la skill), y la regla de tres preguntas por turno deja a salvo la
  lista de un bloque.
- **El modo MVP y `--siguiente`:** cada elemento del inventario, y cada decisión `corregir`, es una pregunta
  de la lista. Las órdenes, los permisos y las fases no cambian; no se toca código ni la CLI.
- `tests/test_crear_spec_bloques.py` (44 tests): el puntero y las prohibiciones, los bloques y las clases de
  Pedro (se comparan con las de la CLI), la lista, las 12 celdas de la tabla de estados, el ciclo y la
  reanudación.

**Decisiones del diff**

T-09-D1 (el texto va en `bloques.md`: `SKILL.md` está a 14 caracteres de su tope), D2 (tres bloques), D3
(borradores en los propios documentos y `.menairos/pendiente-bloque.md` para lo pendiente), D4 (las cinco
clases de Pedro de `diseno.md`) y D5 (`--mvp` y `--siguiente` con la misma lista).

**Medidas**

- N1 de los tests de `/crear-spec` (skill, MVP, `--siguiente`, reglas de contenido y el nuevo): 131 pasan, los
  87 que ya había sin cambios.
- `SKILL.md`: de 10 776 a 10 986 bytes de 11 000 de tope (el test cuenta caracteres, así que sobra algo más).
- La duración de la N3 está en las Métricas del PR: el anexo va antes que ella.

**Versiones incorrectas**

1. Cambiar «No se puede: falta Pedro» por «Cerrada, con su commit» en la tabla: falla su celda.
2. Mover las preguntas de producto al final de la fase 8: falla el test de la fase 3.
3. Quitar de `SKILL.md` «ninguna fase se cierra con algo suyo pendiente»: falla el test de la prohibición.
4. Quitar «todo respondido y los borradores con su OK»: falla el test del OK (hallazgo de la revisión).

**Revisión**

`/code-review medium`: 5 hallazgos. Corregidos 3: el bloque no se cierra sin el OK de Pedro a los
borradores (contestar la lista no los aprueba), un cierre que sale con 1 se corrige o vuelve a `borrador`
sin repetir lo respondido, y `Bloque:` y `Estado:` tienen valores cerrados (con un bloque `reabiertas`) y no
se inventa texto cuando no hay de dónde deducirlo. Sin cambio 2: el commit de cada fase lleva
`pendiente-bloque.md` y los borradores de las siguientes porque la skill solo puede hacer commit con
`git add -A` (D3); ignorar el fichero pide cambiar el `.gitignore` de `spec nuevo`, y ampliar `git add` los
permisos, que un test fija; y los tests que comparan frases son el estilo de los de las demás skills (los
topes de tamaño ya los cubren los existentes).

**Pendiente**

- La prueba real del modelo (que el bloque produzca una lista única, no cierre con algo pendiente y se
  reanude a mitad) es el paso 👁 de la demo: aquí solo hay tests sobre el texto.
- Las marcas de hora de cada bloque que pide el tiempo de Pedro son de T-11 y la parte web, de T-18.

### T-06 — Subagente solucionador-spec

*Hecha el 2026-12-19, en una sesión automática (Opus, `high`). Tarea crítica: revisor del plan, una
ronda y ningún bloqueante.*

**Qué se hizo**

- `plugin/agents/solucionador-spec.md`: tiene las doce clases (quién decide cada una, qué hace y un
  ejemplo inventado con el id del piloto), las cinco reglas de contenido con su texto y el formato de la
  respuesta. Sus herramientas eran Read, Grep, Glob, Edit y Bash; desde la revisión, sin Bash (D11).
- `modelos.solucionador_spec` en el esquema, con Opus por defecto; está también en el ejemplo de `diseno.md`.
- `src/menairos/spec_solver.py` y tres órdenes bajo `menairos spec revision`:
  - `solucionador --hallazgos F`: arma el encargo con los hallazgos, la especificación por ruta, la
    preparación del hito por ruta y las decisiones anteriores de Pedro como texto (entre marcas con
    su hash). Lleva también el modelo. Si la capa 1 falla, quitando E15, no lo prepara.
  - `respuesta --de F --hallazgos F`: comprueba el JSON del solucionador.
  - `cambios --desde SHA`: comprueba con git que solo cambiaron documentos de la especificación.
- `tests/test_solucionador_spec.py` (131 tests). Entre ellos están los doce hallazgos sintéticos, uno
  por clase, con sus respuestas simuladas: los de Pedro no se resuelven.

**Decisiones del diff**

T-06-D1 a D10, todas del agente. Para mirar: **D1** (Bash se queda: la capa 1 es una orden, y las
instrucciones prohíben git, GitHub, la red y redirigir a ficheros), **D4** (un `sin-resolver` va siempre a
Pedro, sea B3 o no) y **D5** (una tabla de estados que falta es `refuerza`: no cuenta en el tope de
cinco mejoras). Las demás: D2 y D3 (JSON propio y estricto de entrada y de salida), D6 (de dónde salen
las decisiones y la preparación), D7 (el modelo va en el encargo), D8 (`cambios`), D9 (los ejemplos) y
D10 (`no-converge` con `toca`, 2 a 6 opciones y el contexto en 2 líneas).

**Versiones incorrectas**

24 (de la 1 a la 23, más la 6b), y todas hacen fallar su test. Entre ellas: quitar una clase, cambiar
quién decide `refuerza`, añadir WebFetch, quitar «git» de lo prohibido, cambiar el modelo por defecto,
sacar del encargo la preparación o meter un documento de más, aceptar una clase de Pedro, un
`sin-resolver`, seis mejoras o un `apoyo` en blanco, no ver ficheros nuevos, renombrados, el índice o un
documento borrado, `--desde` con HEAD por defecto, el ancla exacta, la marca sin hash y la valla
`JSON` en mayúsculas.

**Revisión**

`/code-review high` dio 8 hallazgos. Se corrigieron 7:
- `--desde` es obligatorio, porque con HEAD un commit del solucionador escondía sus cambios.
- Un documento borrado o creado no vale.
- git usa la configuración del usuario.
- El ancla de las decisiones admite número y sufijo.
- Las marcas llevan su hash.
- La valla `json` acepta más variantes.
- Los cambios sin commit de antes se resuelven por documentación: `--desde` es el commit de antes del
  solucionador, con todo en commits.

Quedó 1 sin cambio: los nombres en español de los manejadores, como los demás de `spec revision`. Las
correcciones tocan unas 130 líneas de `src/`, así que hubo una segunda revisión ligera
(`/code-review low` del commit de correcciones): sin hallazgos.

**Medidas**

- N3 en la sesión automática: **pasa** en 5 min 25 s (7 805 tests pasan y 35 se saltan). Las salidas a
  `files.pythonhosted.org` que niega el *sandbox* son de los tests que se saltan.
- El anexo se escribió después de la N3, en un commit que solo toca este fichero.

**Límites**

- `cambios` no ve los ficheros ignorados: un cambio en `.cache/` o en `.env` pasa.
- Vaciar un documento de la especificación es una edición: lo tiene que ver la capa 1 o el revisor.
- Renumerar el encabezado de «Decisiones de Pedro» cuenta como tocarlas: el bucle para de más.

**Para T-07**

- Lanzar el subagente con el `modelo` del encargo.
- Pasar la capa 1, sin contar E15, al recibir su respuesta (D11): en rojo, se deshace y para.
- Hacer el commit del informe antes del solucionador y pasar ese SHA a `--desde`.
- Si el revisor marca `no-converge`, ampliar el JSON de entrada con lo que toca.
- `/validar-spec` aún no usa nada de esto.

**Ajustes de la revisión (ronda 1)**

- **D1 (escalada):** Pedro eligió la opción A (D11). El solucionador va sin Bash (Read, Grep, Glob y Edit),
  el encargo no le da ninguna orden y la capa 1 la pasa el bucle; `hito-2.md#solucionador` y `diseno.md` lo
  dicen.
- **Conflicto con `main`:** se fusionó `main` en la rama (T-05 y T-09); esta entrada va detrás de las suyas.
- Las doce clases salen de `spec_report` (T-05), y el id de un hallazgo es el del informe (`V2-R-07`, D13).
- El solucionador no toca las «Decisiones de Pedro» (D12): lo dicen sus instrucciones, el encargo y la
  especificación, y `cambios` compara todas esas secciones con las de `--desde`, en el árbol y el índice.
- `/code-review high` de los ajustes: 5 hallazgos. Corregidos 2: `cambios` miraba solo la primera sección de
  decisiones, y no veía un cambio en un documento que no es UTF-8. Sin cambio 1: renumerar su encabezado
  cuenta como tocarlas (para de más). Los otros 2 son del código de T-05 que llega de `main`
  (`blocking` con una validación `En curso` y E17 con una celda `` `-` ``): quedan para T-07 y T-08.
- Versiones incorrectas: 22, las 8 nuevas y 14 de las anteriores, repetidas tras la fusión; todas fallan.

**Pendiente**

La prueba de verdad, con un revisor y una especificación reales, es la de T-21.

### T-07 — El bucle de /validar-spec

*Hecha el 2026-12-20, en una sesión automática (Opus, `high`). Delicada, no crítica: sin revisor del plan
y con `/code-review medium`.*

**Qué se hizo**

- `src/menairos/spec_loop.py`: la tabla «El bucle», pura (8 estados × 6 eventos). Cada celda da su
  resultado o se rechaza con «No ocurre» o «No se mira». Incluye qué celda aplica arreglos, la columna de
  una revisión (cuenta los bloqueantes y mira si bajan), las piezas, la marca «(grande)» y el aparcado.
- `src/menairos/spec_loop_run.py` y `menairos spec bucle` (`empezar`, `siguiente`, `revision`, `codex` y
  `solucion`): llevan el bucle con su estado en `.menairos/bucle-hito-N.json` y un commit por paso.
  - El encargo de la vuelta 1 y de la final lleva toda la especificación. El de una vuelta de cambios o
    de la corta lleva el diff de la vuelta anterior y las secciones (o tareas) que toca.
  - Un arreglo que deja la capa 1 en rojo (sin E15) o toca otra cosa se guarda con `git stash` y el
    bucle para; al reanudar, se repite.
  - Con cambios ajenos sin commit, para.
- `spec_solver`: dos modos (`clasificar`, `aplicar`) y las marcas `no_converge` y `tarea_grande`. En el
  bucle, la recomendación empieza por la letra de una opción.
- `/validar-spec` se reescribe sobre el bucle. Solo pregunta a Pedro si Codex no está o hay cambios
  ajenos. `cierre.md` y las dos rondas desaparecen. El revisor aprende la «Revisión de cambios» y la
  marca «(grande)»; el solucionador, sus modos.
- Tests: `test_bucle_tabla.py` (100, uno por celda contra el texto de la tabla) y `test_bucle.py` (44, en
  un repo de prueba y sin modelo). Recorren el caso peor (4 vueltas y la corta) y prueban el aparcado
  con dos preguntas sobre la misma pieza, `no-converge`, la tarea grande, deshacer, reanudar en cada
  paso, los cambios ajenos y Codex con su doble. Se reescribió `test_validar_spec.py`.

**Decisiones del diff**

T-07-D1 a D13, todas del agente. Para mirar:

- **D1:** el solucionador va en dos pasos por vuelta (clasifica sin tocar nada, la CLI elige la celda y
  después aplica). Cuesta una llamada más por cada vuelta que arregla.
- **D11:** `spec bucle codex` va sin pedir permiso: los documentos salen a OpenAI sin otra pregunta,
  porque Codex es el revisor elegido en `menairos.toml`.

Las demás: D2 (estado y commits de la CLI), D3 (deshacer con `stash`), D4 (cambios ajenos y arreglo
cortado), D5 (un bloqueante descartado cuenta), D6 (aparcado por documento y sección), D7 (`no-converge`
lo marca la CLI), D8 («(grande)»), D9 (qué celdas aplican), D10 (una vuelta de cambios sin diff no llama al
revisor), D12 (el contexto va en «Qué pasa») y D13 (en el informe, la skill para sin aplicar respuestas).

**Versiones incorrectas**

12, y todas hacen fallar su test: una celda cambiada, «no bajan» con `>`, contar los aparcados, aparcar
una pregunta de Pedro, no marcar `no-converge`, aplicar cuando no bajan, todos los documentos en una
vuelta de cambios, no deshacer con la capa 1 en rojo o contar E15, repetir la revisión guardada,
deshacer con `checkout`, partir una tarea grande la primera vez y citar `cierre.md` en la skill.

**Revisión**

`/code-review medium` dio 8 hallazgos y se corrigieron los 8 (los de código, con un test que falla sin
la corrección): una opción con «x)» en medio perdía letras; si el commit fallaba, el estado quedaba como
cambio ajeno; con la capa 1 en rojo sin cambios se nombraba un `stash` ajeno; `empezar` con un arreglo
cortado no mandaba a `siguiente`; un contexto duplicado; las rutas del commit con la raíz en una
subcarpeta; un parámetro en español, y faltaba esta entrada. Tocan menos de 100 líneas de `src/`.

**Límites**

- Si falla el commit de `empezar`, el informe nuevo queda sin commit y la siguiente orden para por cambios
  ajenos.
- Responder, revocar y la Pasada son de T-08: hasta entonces, un hito con preguntas de Pedro se queda en
  Informe (E15 impide aprobar). Siguen pendientes los dos hallazgos de T-05 que T-06 dejó para T-07 y
  T-08 (`blocking` con una validación `En curso` y E17 con una celda `` `-` ``): el bucle no los toca.

**Ajustes de la revisión (ronda 1)**

- **Hallazgos 3 y T-07-D4:** un arreglo cortado ya no se aparta solo; con algo sin commit, el bucle
  para y pregunta, como pide «El bucle». Si puede ser de un paso cortado (`aplicar` o los ficheros del
  bucle, con su `.tmp` o un estado ilegible), lo dice y da la orden de `git stash` desde la raíz.
- **1:** la skill pide `siguiente` antes de la capa 1. **2:** los ficheros del bucle sin su commit
  tienen su propio mensaje y su orden para retomar desde el último commit.
- **8 y T-07-D14:** las respuestas van a `.cache/menairos/bucle/`, con permiso `Edit` y `Write`; la
  CLI no cuenta esa carpeta. Que Claude Code no pregunte se comprueba en T-21.
- **4:** el test de las `GIT_*` lanza de verdad el bucle con un `GIT_DIR` ajeno. **5 y 6:** el
  revisor cita la tarea grande por su id y sabe que una revisión de cambios no lista documentos.
  **7:** T-07-D6 dice qué preguntas aparcan.
- `/code-review medium` dio 7 más, todos corregidos con su test: el permiso `Write`, leer antes de
  pisar, las rutas de la orden de `stash` con la raíz en una subcarpeta, el `.tmp`, el estado
  ilegible, la carpeta exenta demasiado amplia y una variable muerta.

**Pendiente**

La prueba con un revisor y un solucionador reales es la de T-21.

### T-08 — Informe único, respuestas en bloque y revocación

*Hecha el 2026-12-20, en una sesión automática (Sonnet, `high`). Delicada, no crítica: sin revisor del
plan y con `/code-review medium`.*

**Qué se hizo**

- **El informe.** `spec_report.py`: `Resuelto` se agrupa con un `###` por clase, en el orden de las 12, y
  cada hallazgo que decidió el solucionador lleva una línea `Mirar` si es de B3 o ninguna revisión
  completa lo ha visto. Sigue siendo el formato 2 (la sección y la línea son opcionales).
- **Las respuestas.** `spec_answers.py` lee el mensaje (`V4-R-13: b`, `V4-R-13: otra cosa: …`,
  `revoco V4-R-12: …`) y aplica cada una con la tabla de estados. Una mala, de un id desconocido o
  repetida se rechaza con su línea y no cambia nada; las demás se aplican.
  - Revocar cierra el hallazgo con lo que decide Pedro y reabre lo que decidió el solucionador y
    dependía de él. Lo que Pedro había decidido no se reabre: va a `De Pedro` con «dependía de <id>,
    revocado». Un B3 `sin-resolver` que dependía de él sigue esperando.
  - Responder una pregunta desbloquea lo aparcado bajo ella, salvo que otra siga sin respuesta.
- **El registro.** `spec_answers_record.py` escribe cada respuesta en «Decisiones de Pedro» de
  `hito-N.md` (la sección se crea antes de «Anexo») y enlaza su ancla en la `especificacion` de las
  tareas afectadas, en lista entre corchetes o con un elemento por línea. Con otra forma, rechaza todo
  sin escribir nada. Se conservan los finales de línea.
- **La orden.** `menairos spec bucle responder --de FICHERO`: un solo commit con el informe, el estado,
  los dos documentos y, si la había, la marca de aprobación retirada. Si algo falla, todo vuelve a como
  estaba. Todas las respuestas aplicadas empiezan la pasada.
- **La pasada** (`spec_loop_run.py`, estado `pasada`): primero decide lo desbloqueado o reabierto
  (`clasificar` y `aplicar`) y escribe lo que Pedro eligió; después revisa solo el diff desde el commit de
  las respuestas. Con un bloqueante nuevo vuelve al informe sin arreglarlo; sin cambios, no llama al
  revisor. El solucionador lleva `decision_de_pedro` y nunca devuelve a Pedro lo ya decidido.
- `/validar-spec` envía el mensaje de Pedro a `responder`, le enseña lo rechazado, el registro y los
  avisos, y sigue con la pasada. Lo que Pedro no responde sigue siendo suyo: no se aprueba ni se publica.
- Tests (100): `test_informe_agrupado`, `test_respuestas_analisis`, `test_respuestas_registro`,
  `test_respuestas` y `test_pasada` (en un repo de prueba y sin modelo) y `test_solucionador_decision_de_pedro`.
  Los ayudantes de `test_bucle` pasan a `ayuda_bucle.py`, que usan también los nuevos.

**Decisiones del diff**

T-08-D1 a D8, todas del agente. Para mirar: **D6**, la pasada revisa solo el diff desde el commit de las
respuestas (cambia qué se revisa tras responder). La D5 es la más conservadora: toda respuesta aplicada
empieza la pasada, aunque el solucionador acabe descartándola, porque la CLI no sabe si cambia algo.

**Versiones incorrectas**

14, y todas hacen fallar su test: una línea mala que corta las demás, un id desconocido aplicado a otro
hallazgo, no reabrir lo del solucionador, reabrir lo de Pedro o un B3 `sin-resolver`, cerrar lo revocado
como del solucionador, enlazar dos veces (ningún test la veía: se añadió uno por forma de lista), la
pasada que empieza por revisar, que revisa todo o que arregla un bloqueante nuevo, una pregunta de Pedro
que no impide aprobar, no agrupar ni marcar, responder a un aparcado y no desbloquear lo que esperaba.

**Revisión**

`/code-review medium` dio 6 hallazgos: 3 se corrigieron con su test (si una escritura falla al registrar,
los documentos solo volvían a como estaban con un rechazo y no con un `OSError`; la comparación de
enlaces por subcadena; una marca `Mirar` que ya no hace falta se copiaba de las líneas leídas) y 3 no eran
fallos (`especificacion` es obligatoria y E08 la lee; la clase se valida al leer; una tarea con otra forma
se rechaza a propósito, como dice T-08-D4). Las correcciones son de menos de 100 líneas de `src/`.

**Límites**

- Una tarea cuyo `id` no va en la línea `- id:` hace que se rechace el registro entero, con su mensaje.
- Un `OSError` al registrar sale por el manejador de T-07, que lo nombra como «el fichero».
- La prueba con un revisor y un solucionador reales es la de T-21.

### T-10 — Cambios como diff al especificar el hito siguiente

*Hecha el 2026-12-20, en una sesión automática (Opus, `high`). Delicada, no crítica: sin revisor del
plan y con `/code-review medium`.*

**Qué se hizo**

- **Qué hito lo usa.** `.menairos/estado-spec.toml` gana `diff_desde = N`, que solo escribe
  `spec siguiente` cuando abre él el hito N. Un hito empezado sin diff (como este H2) sigue sin él,
  también al reabrir una fase o al repetir `spec siguiente`.
- **El fichero.** `docs/specs/cambios-hito-N.md`, desde la plantilla `cambios-hito-N.md` (lo crean
  `spec siguiente` y `spec fase reabrir`, sin pisarlo nunca). Un `## C<n> · Añadido|Modificado|Quitado`
  por cambio, con `Sección` (`docs/producto.md#ancla` o `docs/diseno.md#ancla`), `Estado`
  (`propuesto` o `fusionado`), `Dentro de` en un añadido, y la sección entera en «Antes» y «Después».
- **Los estados** (`spec_changes.py`). Conflicto se calcula: un propuesto cuyo «Antes» ya no es el
  texto de su sección. Un fusionado se queda como historial y no se vuelve a aplicar.
- **La capa 1.** `spec validar` gana **E18** (formato, destinos, conflictos y fichero que falta o
  sobra); con el diff sin errores, E17 y el cierre de las fases 1 a 6 miran los documentos fusionados.
- **Aprobar** fusiona todo o nada, después de las comprobaciones y junto con la marca de aprobación:
  temporales, reemplazo uno a uno y, si uno falla, los ya reemplazados vuelven desde memoria. Los
  documentos que el diff no toca no se reescriben. Con un conflicto, rechazo capa-1 y nada cambia.
- **Las fases.** En un hito con diff, reabrir y cerrar la reabierta solo marcan «a revisar» las fases
  1 a 6 cuyas secciones toca el diff (o las contiene); la 7 y la 8, como siempre.
- **El revisor y el solucionador.** `spec_review.documents` añade el fichero, así que lo ven el
  encargo, las vueltas, los informes y el solucionador. El encargo lista las secciones que toca; la
  vuelta de cambios añade su texto de ahora. El solucionador no edita `producto.md` ni `diseno.md`.
- `spec estado` y `spec siguiente` dan `cambios` en el JSON, y `spec aprobar`, `fusionados`. El manual,
  `diseno.md` y `/crear-spec` (`siguiente.md` y `volver-atras.md`) lo explican.
- Tests: 77 en `test_spec_cambios.py` (formato, cada celda de la tabla de estados, fusión, fases,
  encargos y un hito sin diff como antes) y uno en `test_spec_siguiente.py`.

**Decisiones del diff**

T-10-D1 a D9, todas del agente. Para mirar: **D1** (la marca es `diff_desde` y no la existencia del
fichero, para que reabrir pueda crearlo), **D2** (el formato del fichero, que la especificación no fija)
y **D6** (qué es una fase «tocada», y que la 7 y la 8 se marquen siempre).

**Versiones incorrectas**

13, y todas hacen fallar su test: `uses_diff` con `>`, empezar el diff en un hito ya abierto, conflicto
sin mirar «Antes», aprobar sin restaurar tras un fallo a medias, reabrir que marca las no tocadas, E17
que lee el disco, `documents` sin el fichero, un fusionado aplicado otra vez, tomar la plantilla por la
preparación, aprobar sin fusionar, cerrar sin mirar el diff, la vuelta de cambios sin las secciones y
el solucionador que edita `diseno.md`.

**Revisión**

`/code-review medium` dio 10 hallazgos: 9 se corrigieron con su test (un encabezado de nivel 1 en un
cambio se perdía; aprobar otra vez un hito aprobado fusionaba propuestos nuevos; las secciones de dentro
no contaban como tocadas; las tocadas no seguían el orden de los cambios; aprobar y fusionar no iban
juntos; se reescribían documentos sin cambios; las vallas de la plantilla; el nivel exacto de un
añadido; un «Antes» de otra sección salía como conflicto y no como error de formato). Uno no se corrigió:
editar el diff después de cerrar una fase no marca nada, como editar el documento sin diff. Las
correcciones pasan de 100 líneas de `src/`, así que hubo una segunda revisión (`low`), sin hallazgos.

**Límites**

- Editar el diff con todas las fases cerradas no marca ninguna «a revisar»: lo ve la capa 1 al aprobar.
- La fusión no hace commit: los documentos fusionados y el fichero de cambios quedan para el de la
  skill.
- Falta probarlo en un hito real con diff: este H2 empezó sin él.

**Ajustes de la revisión (ronda 1)**

- **E09 mira los documentos fusionados**, como E17: una tarea puede citar lo que añade el diff, y no lo
  que quita. Antes, el hito no se podía cerrar, revisar ni aprobar (hallazgo 1, importante).
- **`spec publicar` no publica un diff con propuestos** (E18, T-10-D10): ni sin aprobar ni con
  cambios añadidos después de aprobar. `spec validar` no lo da por error, para no bloquear la
  validación que anula la aprobación.
- Un test aprueba y publica un hito sin diff tras reabrir una fase, y el encargo del solucionador
  lista `producto.md` y `diseno.md` como documentos que se leen y no se cambian.
- **D6 sigue igual y queda para Pedro:** la revisión la ve razonable, pero contraria a la letra del
  criterio 5. Seguir la letra es quitar una condición en `spec_state.reopen`.
- `/code-review medium` de la ronda: 3 hallazgos menores; se corrigió uno (`pending` lee solo el
  fichero de cambios), y los otros dos no cambian lo que hace la CLI.

### T-11 — Métricas de la especificación en el informe del hito

*Hecha el 2026-12-20, en una sesión automática (Sonnet, `high`). Ni crítica ni delicada: sin revisor
del plan y con `/code-review medium`.*

**Qué se hizo**

- **Las marcas** (`spec_metrics.py`). `.menairos/metricas-hito-N.json`, un fichero por hito y versionado:
  `tramos` (origen, bloque, presentado, respondido) y `revocados`. El reloj es `spec_metrics.now()`, que
  los tests sustituyen. Presentar un bloque que espera su respuesta no abre otro tramo; un tramo sin
  respuesta no suma y se dice; sin marcas, `sin dato`; los minutos son el entero más cercano.
- **`/validar-spec` lo anota solo.** `_save` abre el tramo `informe-V<n>` en el commit en que el bucle
  llega al informe y `spec bucle responder` lo cierra (solo el de su validación) en el suyo, junto con
  lo que Pedro revocó de lo que había decidido el solucionador. El fichero va en esos commits.
- **`/crear-spec`:** `menairos spec tiempo presentar|responder BLOQUE` (producto, tecnico-a, tecnico-b,
  reabiertas), sin commit: el de cada fase lo recoge. `bloques.md` y su `allowed-tools` lo usan.
- **El Resumen** lleva, tras las líneas del bucle, seis líneas con etiqueta que la CLI reescribe cada
  vez que guarda el informe: tiempo de Pedro, vueltas, pasadas, hallazgos por clase, cuántos le
  llegaron y revocado (`sin dato` sin denominador, 100 % si revocó su única decisión). Vueltas y
  pasadas salen de las líneas del bucle que ya había, así que valen también para informes existentes.
- **Pedro corrige su tiempo** cambiando su línea por `N min (corregido por Pedro; medido: M min)`: la CLI
  la conserva, pone al día lo medido y lo deja dicho. Lo que no entiende, no lo toca.
- **`menairos informe N`** gana «Métricas de la especificación», tras «Métricas»: lee las seis líneas y
  las escribe de nuevo (nunca las copia tal cual; un valor que no es texto llano sale `ilegible`). Sin
  informe de formato 2, o roto, las seis salen `sin dato`, sin error.
- Documentado en `diseno.md` («Métricas de la especificación»), el manual y las skills de
  `/crear-spec` y `/validar-spec`.
- Tests: 60 en `test_metricas_spec.py` (reloj falso, el Resumen, la corrección, `spec tiempo`, el bucle
  entero y el revocado), 5 en `test_informe.py` y los cambios de tres que miraban la última línea del
  Resumen o la lista de secciones y de permisos.

**Decisiones**

T-11-D1 a D6, todas del agente. Para mirar: **D4** (lo revocado se guarda en las marcas y no en un campo
nuevo del hallazgo, que cambiaría el contrato del formato 2) y **D1** (un fichero por hito, en
`.menairos/`, y no el estado del bucle, que nace después de `/crear-spec`).

**Versiones incorrectas**

18, y todas hacen fallar su test: contar un tramo sin respuesta, la pasada como vuelta, el denominador
sin los revocados, 0 de 0 como 0 %, pisar la corrección de Pedro, tomar por suya la línea medida,
responder sin cerrar el tramo, un bucle que no presenta el informe, leer un informe roto, contar lo
revocado como llegado, abrir otro tramo al presentar de nuevo, no sanear el valor, redondear hacia
abajo, cerrar los tramos de otra validación, un revocado que el informe no tiene, `tramos` que no es una
lista, responder sin presentar y 0 en vez de `sin dato`.

**Revisión**

`/code-review medium` dio 5 hallazgos: 3 se corrigieron con su test (responder cerraba los tramos de
otras validaciones; `tramos` que no era una lista se aceptaba; un revocado que el informe no tiene
contaba). Dos no cambian nada: un segundo tramo del mismo informe solo se abre al volver a él tras una
pasada, que es una presentación nueva; y un fichero de marcas sin commit sí para el bucle (`ajenos`),
lo que fija ahora un test.

**Límites**

- El tiempo es una cota superior: cuenta las pausas de Pedro, y presentar el informe se anota al llegar
  a él, unos segundos antes de que la skill se lo enseñe.
- Si la skill no lanza `spec tiempo`, el bloque no se mide: sale `sin dato` o menos tiempo. La parte web
  de las marcas es de T-18.
- Un hito especificado antes de T-11 no tiene marcas ni `revocados`: su tiempo sale `sin dato` y su
  porcentaje revocado, 0 de lo que decidió el solucionador.

### T-18 — /crear-spec para proyectos web

*Hecha el 2026-12-21, en una sesión automática (Sonnet 5.5, `high`). Tarea no crítica: sin revisor del plan.*

**Qué se hizo**

- **`plugin/skills/crear-spec/web.md`**, que la skill lee solo con `typescript-node` en el stack. Pide el
  framework (fase 4), el contrato de la API y el aspecto (fase 5), y las pantallas, los flujos y una tabla de
  estados por página con formulario o carga de datos (fase 8), y dice en qué documento va cada cosa. Sin web no
  se lee y no se pregunta nada de eso. `SKILL.md` solo gana una viñeta con el puntero.
- **El framework:** la fase 4 parte del recomendado por el ADR 0036 (React 19 con React Router 8 en modo SPA);
  apartarse pide un ADR de tipo `stack` con el motivo de Pedro. Un test compara el texto con el ADR.
- **El revisor** (`revisor-spec` y el prompt de la CLI, que lleva Codex) gana el punto 9 de «Qué revisas»:
  estados por página y un mismo contrato en el front y el back.
- **El manual** cuenta qué pide `/crear-spec` con web.

**Cómo se cumple cada criterio**

| Criterio | Prueba |
| --- | --- |
| 1. Pide pantallas, flujos, API, aspecto y estados, y dice el documento | `test_pide_pantallas_flujos_contrato_aspecto_y_estados_por_pagina`, `test_dice_en_que_documento_va_cada_cosa` y `test_cada_cosa_va_en_el_bloque_y_la_fase_que_le_toca` |
| 2. Sin web no pregunta ni escribe | `test_sin_web_no_se_pregunta_ni_se_escribe_nada_de_esto`, `test_lo_web_no_esta_en_los_textos_que_se_leen_siempre` y `test_typescript_node_es_la_unica_plantilla_web_de_esta_version` |
| 3. La fase 4 parte del framework de la plantilla y apartarse pide un ADR | `test_la_fase_4_parte_del_framework_que_recomienda_la_plantilla`, `test_el_framework_recomendado_es_el_del_adr_de_la_plantilla` y `test_apartarse_del_framework_pide_un_adr_con_su_motivo` |
| 4. Las tablas pasan `spec validar` | `test_las_tablas_del_ejemplo_pasan_spec_validar_en_un_proyecto` y `test_la_cli_valida_el_proyecto_con_la_tabla_del_ejemplo`; con una celda vacía sí da E17 |
| 5. El encargo del revisor | `test_el_revisor_comprueba_estados_por_pagina_y_el_mismo_contrato` (Claude y Codex) y `test_lo_que_recibe_codex_incluye_el_punto_de_la_web` |

**Decisiones**

T-18-D1 a D6, todas del agente. Para mirar: **D2** («plantilla web» es `typescript-node`, sin campo nuevo en el
manifiesto: T-19 puede necesitarlo) y **D4** (cada cosa en su fase y su documento: lo web no toca `producto.md`).

**Versiones incorrectas**

5, y todas hacen fallar su test: quitar el puntero de `SKILL.md`, cambiar el framework recomendado por otro,
cambiar «el mismo contrato» por «un contrato» en el prompt de la CLI, dejar una celda vacía en la tabla de ejemplo
y pegar dos viñetas de `SKILL.md`.

**Revisión**

`/code-review medium` dio 5 hallazgos, todos corregidos: un recorte para entrar en el tope había pegado dos
viñetas de `SKILL.md` y quitado una regla sin relación con la tarea (ahora `SKILL.md` solo gana el puntero, y un test
vigila que las viñetas no se peguen); `web.md` no decía que con `--siguiente` el stack es el de `menairos.toml`; y el
test que vigila que lo web no esté en los textos comunes buscaba palabras sueltas.

**Límites**

- `SKILL.md` queda a 13 caracteres de su tope de 11 000: la siguiente viñeta tiene que ir a `web.md` o a `bloques.md`.
- Que el modelo siga `web.md` (que no pregunte nada web sin la plantilla, que parta del framework recomendado y
  que redacte las tablas por página) es la prueba real del piloto web: aquí solo hay tests sobre el texto.
- **El framework recomendado está escrito en `web.md`**, no en el manifiesto: si se cambia el ADR 0036, el test
  falla y obliga a actualizar los dos.
- `web.md` solo conoce `typescript-node` como plantilla web: otra plantilla web hace fallar el test que lo fija.
- El tiempo de lo web cuenta en los cuatro bloques de T-11 (D6): no hay una marca aparte.

### T-16 — Comprobación con navegador y capturas

*Hecha el 2026-12-21.* En local, con Claude Code (Opus 5.5 `high`), en modo manual; plan aprobado por
Pedro con P1 a P10, revisado antes por `revisor-plan` (seis importantes y seis menores, aplicados al plan).

**Qué se hizo**

- **`captures.py`:** solo PNG con `IHDR`, `IDAT` seguidos e `IEND`, CRC, cabecera de 8 bits RGB o RGBA, datos
  de la longitud exacta (descomprimidos con tope) y filtros 0–4; 1 MiB (mirado antes de leer), 1920×4320 y
  10 por cierre. La carpeta se abre sin seguir enlaces en ningún componente.
- **`typescript-node`:** `web/e2e/captura.ts` solo escribe con `MENAIROS_CAPTURAS`; el navegador va por un
  *proxy* que no existe salvo para el servidor local; la N3 da la orden del navegador si falta y avisa si
  `test:e2e` pasa de 60 s.
- **`menairos informe N --capturas`** (y `informe N` en local) las hace y deja en `docs/specs/hito-N/capturas/`;
  el informe de un proyecto web lleva «Capturas». **`menairos sesion capturas`** las copia al artefacto
  tras la sesión de `cerrar`, y **el publicador** sube las que enseña el informe en un commit suyo.
  La rama de cierre solo puede tocar el informe y el YAML del N.1 (y `menairos.toml` al corregir).

**Cómo se cumple cada criterio**

| Criterio | Prueba |
| --- | --- |
| 1. `test:e2e` en la N3, en local, en el CI y en una sesión | `-m node` (local); [E2](https://github.com/pdromer0/menairos-prueba/actions/runs/50697843496), CI sin modelo; [S1](https://github.com/pdromer0/menairos-prueba/actions/runs/50697893343), sesión sin red |
| 2. Sin navegador, la orden | `test_typescript_node.py` (npm falso) y `-m node` (de verdad) |
| 3. El informe enlaza sus capturas; sin web, no cambia | `test_informe_capturas.py` |
| 4. Solo imágenes, con límites | `test_capturas.py` y `test_publicar_capturas.py` |
| 5. Sin capturas, lo dice y sigue | `test_informe_capturas.py` (sale con 0 y «Sin capturas: motivo») |

**Medidas** (Playwright 1.66, *headless shell* 1259). `test:e2e`: 4,85 s en local en frío y 3,97–4,76 s en
caliente; 2,0 s en E2 y 2,1 s en S1. Captura de la plantilla: 1280×720, 6 892–7 005 B; una página densa,
285 KB, y completa, 545 KB.

**Pruebas reales** (rama `chore/t16-sonda` de `menairos-prueba`, que se queda; **una** sesión con modelo)

- **S1**, con `sesion.yml` de esta rama y sin papel: `scripts/n3.sh` en verde sin red y
  `menairos informe 1 --capturas --json` deja `inicio.png` válida dentro del *sandbox*; sin denegaciones.
- **Pendiente para T-21:** el paso «Las capturas del cierre», el artefacto, el commit del publicador y su push
  solo se recorren con un cierre de verdad.

**Versiones incorrectas:** 56, todas detectadas. Dos vivieron a la primera y se reforzó su test: la fecha del
autor del commit de capturas y el hito sin comprobar en el paso del workflow (la CLI también lo rechaza).

**Revisión:** `/code-review high`, un hallazgo, corregido: `EPOCHREALTIME` es de bash 5 y, con `set -u`, un bash 4
paraba la N3 en `test:e2e`. Ahora, sin él, no mide ni avisa.

**Límites**

- La plantilla no impide que el código de Node de un test lea algo y lo pinte, ni que la aplicación pinte en
  píxeles un dato que la sesión pueda leer. En local hay red. En Actions, la rama de cierre es pública en cuanto
  se sube, antes de que Pedro la vea: la frontera real es el *sandbox*.
- Una corrección del PR de cierre reescribe su cuerpo y pierde la lista de capturas que no se publicaron; el
  commit de capturas sigue en la rama.
- Un cierre local no pasa por el publicador: las capturas van en el commit de Pedro, que las ve antes.

**Para T-17:** `politica` no mira los PNG de un PR de tarea ni del cierre local. Lo que sube el publicador ya está
validado; lo demás, no.

**Para T-18:** los e2e son de humo: como mucho 5 flujos clave, y la N3 avisa por encima de 60 s. Está en
`diseno.md` (fila `test:e2e`) y en el `AGENTS.md` de la plantilla; `/crear-spec` debería marcar los flujos
clave al pedir pantallas y flujos.

**Para T-19:** `PREPARE` tiene que instalar el navegador con la orden del manifiesto, la misma que da la N3.

**Para T-21:** recorrer el cierre de un proyecto web en Actions: paso del workflow, artefacto, commit del
publicador (que publicar otra vez no cambie) y el informe con sus imágenes en GitHub.

**Decisiones del diff:** T-16-D1 a D12, de Pedro; D13 a D16, del agente.

### T-15 — Repos con dos lenguajes

*Hecha el 2026-12-20, en una sesión automática (Opus, `high`). Crítica: plan revisado por `revisor-plan`
(sin bloqueantes; 4 importantes y 5 menores, todos al plan) y `/code-review high`.*

**Qué se hizo**

- **Ya funcionaba casi todo:** `compose` da un proyecto de 38 ficheros con `base`, `python-uv` y
  `typescript-node`; la N1 y la N3 de `base` recorren `plantillas.txt` y siguen tras un fallo; los permisos son
  la unión. Faltaba probarlo con las dos plantillas reales, y dos huecos.
- **Una sola dueña, sin reparto a ciegas** (T-15-D1 y D2). La regla de T-10 no cambia: `web/x.py` es de
  python-uv y `tests/x.ts` de typescript-node. Con un `plantillas.txt` editado a mano, una plantilla repetida
  o dos que reclaman la misma extensión o carpetas solapadas ya no dan la ruta a la primera:
  `scripts/n1.sh` nombra la ruta y las dos plantillas, y `stacks.contract` (y con él el hook de formato) da el
  error de `resolve`. El `scripts/n1.sh` de Menairos cambia igual.
- **`entorno comprobaciones` con dos lenguajes** (D3, lo que T-14 pasó a T-15): prepara la copia con el
  *runner* de cada plantilla y provoca cada fallo con el de la suya; la clave falsa, con el de la primera. Un
  nombre que comparten dos lleva la plantilla («formato (typescript-node)»); con un lenguaje, nada cambia.
  Una plantilla de lenguaje sin *runner* es un error que la nombra.

**Cómo se cumple cada criterio** (`tests/test_dos_lenguajes.py`, 47 tests, y 2 en `test_hook_format.py`)

| Criterio | Prueba |
| --- | --- |
| 1. `entorno repo` y una sola dueña | Composición, dueñas de cada fichero = la plantilla que lo trae, `entorno repo` con el doble; errores que nombran: juguetes con `.ts`, `web/sub/` o `package.json`, y `plantillas.txt` editado |
| 2. La N3 | `uv` y `npm` falsos en un `PATH` cerrado: cada una en rojo, las dos, y con typescript-node primero |
| 3. La N1 | Rutas de las dos juntas, de una sola y cruzadas (`web/x.py`, `tests/x.ts`) |
| 4. `--comprobar` | `entorno repo --comprobar` dos veces tras prepararlo: todo `ok` (D5) |
| 5. Permisos | Unión exacta (85, 46 y 17 reglas) y, para cada orden, la decisión más estricta de las plantillas, en los dos órdenes y en la sesión de Actions (D6) |
| 6. Sin workflows | `git diff --stat` de la base con `.github/workflows/` y las plantillas del CI: vacío |

**Versiones incorrectas:** 21, todas detectadas (las repetí tras la revisión): permisos de una sola plantilla
o con las de preguntar permitidas, la sesión sin `ask` o sin la segunda, la N3 que para o toma el código de
la última, la N1 que da todo a la primera o no cuenta por extensión, por carpeta o la línea repetida,
`contract` y `resolve` sin solapes, `compose` sin «no es fusionable», `comprobaciones` con un solo *runner*, sin
nombre con plantilla o sin el error del *runner* que falta, pre-commit y `plantillas.txt` con solo la
primera.

**Revisión:** `/code-review high`, 5 hallazgos menores. Corregidos con su test: una plantilla sin *runner* iba
con el de otra; una desconocida repetida no se decía como repetida. Corregidos sin test: la N1 distingue un
fallo inesperado de dos dueñas, y el texto de D2 (la N1 solo para si le pasan una ruta del solape;
`contract` rechaza la lista entera). El quinto era esta entrada.

**Límites**

- **En real, el primer commit de `entorno repo` con las dos necesita `npm ci --ignore-scripts` antes** (D4):
  python-uv instala el hook de pre-commit y los de typescript-node usan `node_modules`. Lo arregla T-19 con su
  entrada en `PREPARE`. En el doble, el hook sale con 0.
- Nada de esto se ha probado en real (`entorno repo`, `comprobaciones` y la N3 con Node): la sesión no tiene
  red. Queda para la demo.
- Un proyecto ya generado verá `scripts/n1.sh` como cambiado por el proyecto (`--comprobar`) o como conflicto
  (`entorno repo`), como con cualquier cambio de `base`.
- `Bash(uv run *npm* i*)` de typescript-node también pregunta (y en Actions deniega) una orden de Python
  con «npm» y después « i» (`uv run pytest tests/test_npm.py -k install`). Es de T-14 y no se toca.

**Ajustes de la revisión (ronda 1)**

- Conflicto con `main` (T-18) solo en este anexo: quedan las dos entradas, en el orden en que se fusionaron.
  Ningún otro fichero de T-15 cambia.

### T-17 — Seguridad web

*Hecha el 2026-12-21.* **En local, no en la nube de Claude Code:** decisión de Pedro (T-17-D1), que cambia solo
para esta tarea la P6 y «Cómo se trabaja en este hito»; la prueba de la nube queda para un proyecto futuro. Con
Claude Code (Opus 5.5 `high`), en modo manual; plan aprobado por Pedro con P1 a P11, revisado antes por
`revisor-plan` (un bloqueante, el enlace simbólico, y cuatro importantes, todos al plan).

**Qué se hizo**

- **`politica` lee npm** (`READERS["typescript-node"]`): es nueva una dependencia de `package.json` o un paquete de
  `package-lock.json` (raíz y los del diff) cuyo nombre o fuente no estaba. El registro solo vale para un rango o
  para el *tarball* de ese nombre y esa versión; la versión no se compara, como en Python. Retiene como ilegible
  el JSON roto o con claves repetidas, `lockfileVersion` distinto de 2 o 3, `hasShrinkwrap`, otras mayúsculas, un
  enlace simbólico (`pr_diff.file_mode`) y el `package.json` o el bloqueo que faltan en la raíz.
- **Protegido siempre con `typescript-node`**, sin depender de `[autonomia]` ni poder quitarse (`TEMPLATE_PATHS` y
  `SETTINGS`): `.npmrc`, `.node-version`, `.nvmrc`, `.tool-versions`, `mise.toml`, `npm-shrinkwrap.json`,
  `node_modules/`, `docs/specs/*/capturas/` y las claves de `package.json` que cambian qué se ejecuta o cómo
  instala npm, también si se quitan (`package.json[scripts]` en el check).
- **Plantilla:** ignora `.env.*` (salvo `.env.example`) y `.envrc`, además de `*.local` y el `.env` de base;
  `web/.env.example` es un ejemplo sin valores.
- **`revisor-pr`:** `[revision].web` en `plantilla.toml` (la plantilla que la trae es web), `revision.lista_web`
  en `contexto`, y `/revisar` la pasa al encargo solo si no está vacía.

**Cómo se cumple cada criterio**

| Criterio | Prueba |
| --- | --- |
| 1. Dependencia de npm (directa o solo en el bloqueo) e ilegible | `test_politica_npm.py` (104 tests) |
| 2. Scripts y configuración del gestor | El mismo: cada clave, cada ruta, quitarla, `rutas_protegidas = []` y `dependencias_nuevas_pasan_por_pedro = false` |
| 3. Solo Python, igual que la v3.1.1 | Los tests de hoy sin cambiar y `test_politica_v311.py`: 70 escenarios (con ficheros de npm y web) congelados con el código de la etiqueta (`tests/data/politica_v311/congelar.py`) |
| 4. Ignorar, ejemplo y gitleaks | `test_typescript_node.py`: `git check-ignore` con una y dos plantillas; gitleaks de verdad (lento) da `github-pat` en `web/src/main.ts` y en `web/.env.example` |
| 5. La lista solo con plantilla web | `test_contexto.py` (cinco stacks) y `test_revisar.py` (la skill y el agente) |

**Versiones incorrectas:** 61, todas detectadas. Siete vivieron a la primera. Tres estaban mal planteadas y se
replantearon: la fuente solo con el host, el lector de Python y las rutas bajo la autonomía. Tres tenían tests
flojos, que se reforzaron: `lockfileVersion` 1, un *tarball* con otro nombre y `*.local`. La séptima era código
muerto (`..` en `resolved`, que el nombre exacto ya excluye) y se quitó (D11).

**Revisión:** `/code-review high`, 2 hallazgos, corregidos (D13): quitar `overrides` o `engines` pasaba, y
`.nvmrc`, `.tool-versions`, `mise.toml` y `volta` no estaban protegidos.

**Límites**

- Un proyecto con `typescript-node` sin `package-lock.json` en la raíz (un `package.json` propio, #175) retiene
  todos sus PR hasta que lo sube (P9).
- Un proyecto ya generado verá su `.gitignore` como cambiado (`--comprobar`) hasta repetir `entorno repo`; no
  recibe `web/.env.example`, que es de ejemplo.
- Nada de esto se ha probado contra GitHub de verdad: `politica` usa el doble, como en T-09.

**Issue para antes de la v3.2.0** (lo abre Pedro; etiqueta `tipo:bug`; T-17-D9). Título: «`politica` lee el
destino de un enlace simbólico como `pyproject.toml` o `uv.lock`».

> **Fallo.** `pr_diff.read_file` da el texto del destino de un enlace simbólico, que elige la rama. Un PR que
> cambia `uv.lock` por un enlace a un fichero llamado `version=1` (TOML válido) deja a `politica` sin paquetes
> nuevos, mientras `uv` sigue el enlace hasta el bloqueo de verdad: una dependencia nueva pasa sin Pedro.
>
> **Afecta hoy** a los proyectos Python (`pyproject.toml`, `uv.lock`, `uv.toml` y `.pre-commit-config.yaml`).
> T-17 lo cierra para npm con `pr_diff.file_mode` y no lo cambió en Python para que decidiera lo mismo que en
> la v3.1.1.
>
> **Arreglo.** Que `_parsed` trate como ilegible un fichero sin modo `100644` o `100755`, con su test, y
> regenerar la copia congelada de `tests/data/politica_v311/` con los escenarios del enlace.

**Decisiones del diff:** T-17-D1 a D9, de Pedro; D10 a D14, del agente.

**Ajustes de la revisión (ronda 1)**

- El CI falló en un solo caso: el `package.json` de 100 000 niveles. Python 3.14 corta la recursión de `json`
  según la pila de C: con 8 MiB era ilegible, y en el runner se leía y solo quedaba `rutas-protegidas`. Ahora hay
  un tope propio de 64 niveles, contado en el texto antes de parsear (D14). Tests en el tope y uno más, con una
  clave protegida cambiada y sin el lector; las versiones incorrectas se pasaron con la pila sin límite.

### T-19 — /preparar-entorno para proyectos web

*Hecha el 2026-12-21.* En GitHub Actions, con Claude Code (Opus 5.5 `high`), en modo automático; plan revisado
por `revisor-plan` (ronda 1, sin bloqueantes; sus importantes se aplicaron al plan). Pedro no lo aprobó: todas
las decisiones son del agente.

**Qué se hizo**

- **Capa local:** Node se mira en la versión de `.node-version` (la del CI y de Actions), que manda sobre la
  del manifiesto; su orden es `nvm install <versión>`, sin administrador.
- **`entorno repo`**, con una plantilla de npm, gana tres pasos tras las plantillas (`environment/web.py`):
  - `npm ci`: la orden y las comprobaciones del bloqueo de Actions (`session_install`), y antes el Node.
    Está al día si `node_modules/.package-lock.json` casa con el bloqueo y cada paquete tiene su `package.json`.
  - `navegadores`: los del manifiesto, con el instalador de Playwright, nunca `--with-deps`. Están si su
    carpeta tiene `INSTALLATION_COMPLETE` y `DEPENDENCIES_VALIDATED`. Sin la segunda tras instalar, el paso es
    manual y da `install-deps --dry-run`, que solo imprime la orden de `apt-get` con `sudo`.
  - `pre-commit`: una sola vez con `python-uv` y `typescript-node` a la vez.
  - Con `--comprobar` solo lee ficheros.
- **Script de la nube:** con una plantilla de npm, un bloque antes de `gh` con la misma orden `npm ci`; sin
  bloqueo o con `npm-shrinkwrap.json`, avisa. Sin web es byte a byte el de antes (copia en `tests/data/`).
- **Skill, manual y ayuda** cuentan los pasos nuevos.

**Cómo se cumple cada criterio**

| Criterio | Prueba |
| --- | --- |
| 1. `--comprobar` dice qué falta, con su orden | `test_entorno_web.py` (`test_comprobar_dice_lo_que_falta…`, Node) |
| 2. Dependencias sin scripts y navegadores sin administrador | `test_un_proyecto_web_nuevo_instala_sin_scripts…`, `test_repetir_no_lanza_nada…` |
| 3. Lo de administrador, manual y sin ejecutar | `test_lo_que_pide_administrador…`, `test_nada_con_sudo_ni_with_deps…` |
| 4. La nube, desde el bloqueo sin scripts; sin web, igual | `test_script_nube.py` (`test_sin_web_el_script_es_el_de_antes`) |
| 5. Sin web, la salida de antes | `test_un_proyecto_sin_web_no_lanza_nada_de_node`; los de `python-uv`, sin cambios |
| 6. Skill y manual | `test_preparar_entorno.py` y `test_manual.py` |

**Versiones incorrectas:** 27, todas detectadas (5 tras la revisión).

**Revisión:** `/code-review high`, 6 hallazgos. Corregidos: la variable que salta la validación de Playwright
también con su forma de npm (`false` y `0` cuentan como sin poner); una carpeta de `node_modules` borrada a mano;
y la pista de `omit=dev` si `npm ci` no deja lo del bloqueo. Quedan como límites la revisión propia de una
plataforma y `/sincronizar` (D8).

**Límites**

- **Lo de Playwright viene de memoria**, sin red en la sesión: la carpeta, sus variables, las marcas y
  `install-deps --dry-run`. Lo comprueba `MENAIROS_PRUEBAS_NODE=1 uv run pytest -m node
  tests/test_entorno_web_real.py`, que **Pedro tiene que lanzar** antes de fiarse de los pasos.
- Con `revisionOverrides`, vale la carpeta de cualquier plataforma que traiga `browsers.json`, no solo la suya.
- `--comprobar` para en el primer paso que no está en verde: sin dependencias, no dice nada de los navegadores.
- Una opcional de esta plataforma puede faltar sin que el paso lo vea (solo se exigen las no opcionales).
- La nube no comprueba el origen del bloqueo ni el Node, y no instala navegadores (siguen «sin verificar»).
- Una carpeta de navegadores puesta en `.npmrc` no se lee: solo las variables del entorno.
- **`/sincronizar`** sigue sin lanzar npm si `main` cambia `package-lock.json` (D8): lo dice `entorno repo
  --comprobar`, y `entorno repo` lo instala.

**Decisiones del diff:** T-19-D1 a D8, del agente. **Para mirar:** D2 (el bloqueo se comprueba también en local)
y D3 (los navegadores, sin bubblewrap en el portátil).

### T-13 — Plugins de terceros fijados a un commit

*Hecha el 2026-12-21, en local (Opus, `high`). Crítica: plan revisado por `revisor-plan` (sin bloqueantes;
18 puntos y 5 sospechas, todos al plan), aprobado por Pedro con P1–P10, y `/code-review high`.*

**Qué se hizo**

- **La clave** (`plugins_terceros`): `nombre`, `repo`, `commit` (40 cifras hexadecimales), `ruta` (nueva;
  `"."` es la raíz), `modos` y `codigo_revisado`. Las plantillas, `plugins_recomendados`.
- **`third_party`** trae la carpeta del plugin en su commit con git:
  - sin credenciales, *hooks* ni configuración global, solo `https`, con `fsck` y 120 s por orden;
  - exige que el commit sea de la rama por defecto (T-13-D9);
  - rechaza enlaces, submódulos, `..`, `.git` y nombres que no son UTF-8.

  Después dice qué trae que corra fuera del *sandbox* (D2) y aplica la tabla de admisión.
- **Actions:** el paso «Plugins de terceros», sin token, va antes de la instalación. La sesión carga los
  plugins como un marketplace de root más, y el resumen del run da cada uno con su `repo@commit` y su
  `ruta`. `revisar` no carga ninguno (D5, D10).
- **Local:** `entorno repo` copia a la caché los plugins de manual y didáctico (D1), con la lista de
  `origin/main` (D8). `contexto` pone un `--plugin-dir` por cada uno admitido en el modo de la tarea.

**Cómo se cumple cada criterio** (`test_terceros.py`, 95 tests; `test_entorno_plugins.py`, 16; y otros en
`test_contexto`, `test_sesion_init`, `test_workflow_sesion` y los esquemas)

| Criterio | Prueba |
| --- | --- |
| 1. Solo un commit entero | Casos de esquema: rama, etiqueta, SHA corto, mayúsculas, salto final y 41 cifras |
| 2. Prueba real | R1 y R2 en `menairos-prueba` (abajo) |
| 3. Tabla de admisión | Las 12 celdas, un test parametrizado por celda |
| 4. `--comprobar` dice hooks o MCP | Una línea por plugin: lo que trae, `codigo_revisado` y cada modo; no escribe |
| 5. Sin autorizar no carga | Otro commit o sin `codigo_revisado`: en Actions, sale con 1 y una anotación; en local, `plugin-sin-habilitar`. R3 en real |
| 6. Plantilla web | `typescript-node` recomienda los dos, con su commit; la capa avisa con el bloque |
| 7. Evaluación | Abajo |

**Lo leído y su licencia** (commits de `git ls-remote`, el `HEAD` de `main` el 2026-12-21; D4)

- **`frontend-design`** (`claude-plugins-official@c9308d8f`, `plugins/frontend-design`, 5 ficheros). Un
  `plugin.json` sin componentes y una skill de solo texto. No ejecuta nada, no usa red ni pide permisos.
  Apache 2.0 (la licencia de la skill no trae el *APPENDIX*).
- **`webapp-testing`** (`skills@c82f95bc`, `skills/webapp-testing`, 6 ficheros). La skill y
  `scripts/with_server.py`, que arranca servidores con `shell=True`, más tres ejemplos que escriben en
  `/tmp`. Solo corre si el modelo lo lanza por Bash, en el *sandbox*. Necesita Playwright para Python, por
  eso no va en automático. Apache 2.0.

**Evaluación** (D7)

- **`security-guidance`**: sus *hooks* corren fuera del *sandbox* en `SessionStart`, `UserPromptSubmit`,
  `PostToolUse` y `Stop`.
  - Hacen `pip install claude-agent-sdk` sin fijar (unos 450 MB).
  - En cada `Stop` mandan el diff a `api.anthropic.com` con el token OAuth.
  - Por commit, lanzan hasta 3 sesiones de `claude`.
  - Escriben en `.git` y en `~/.claude/security`, y sacan métricas.
  - **Usar:** no; rompe la barrera, y ya lo cubren `revisor-pr`, CodeQL y gitleaks.
  - **Adaptar:** sus 43 reglas como ideas para `revisor-pr` (`abiertas.md`).
  - **Recomendación: no usar.**
- **`typescript-lsp`**: `lspServers` lanza un `typescript-language-server` global sin versión fija, fuera del
  *sandbox*.
  - En automático no hay binario, y el `typecheck` de la N1 ya lo cubre.
  - En manual daría diagnósticos al editar.
  - **Recomendación: no usarlo en este hito**; si se quiere, con `codigo_revisado` y el servidor instalado a
    mano.

**Prueba real** (`menairos-prueba`, rama `chore/t13-sonda`, `sesion.yml@26dffb9`)

- **R1:** Sonnet `low`, la única sesión con modelo.
  - El paso dijo `Carga frontend-design: anthropics/claude-plugins-official@c9308d8f… (plugins/frontend-design)`.
  - El `init` trajo el plugin y la skill `frontend-design:frontend-design`, y `sesion init --terceros` dio
    `ok`.
  - La sesión leyó la skill desde `/usr/local/lib/menairos/terceros/` y citó «# Frontend Design».
  - El job acabó en rojo porque la sesión hizo 4 turnos con un tope de 3, que fue un error del arnés. No se
    repitió (D14).
- **R2** (commit `0000…0001`) y **R3** (`security-guidance` sin `codigo_revisado`): no hubo sesión. «Plugins
  de terceros» salió con 1, «Sesión» quedó saltada y la anotación nombró el plugin y el motivo.
- **En local, sin modelo:**
  - `claude plugin validate` aceptó las dos copias.
  - En la sonda, `entorno repo --comprobar` dio las dos recomendaciones e ignoró el plugin del disco que
    `main` no tiene.

**Versiones incorrectas:** 45, todas detectadas (`.cache/menairos/t13-mutantes.py`), entre ellas:

- cada barrera de git por separado, y la costura `file://` fuera de los tests;
- el *fork*;
- las rutas que salen de la carpeta, con `fsck` y sin él;
- la lista del disco en vez de la de `main`;
- `revisar` con plugins;
- la regla `Read` sin plugins.

La de «la recomendación escribe `menairos.toml`» no se puede escribir (D13).

**Revisión:** `/code-review high`, 8 hallazgos. Se corrigieron 7, con su test y su versión incorrecta:

- el nombre que empieza por cifra;
- las claves del *frontmatter* entre comillas o en línea;
- las rutas en mayúsculas;
- `..` y `.git`;
- un `main` sin `menairos.toml`;
- los nombres que no son UTF-8;
- los fallos de la caché.

Esas siete correcciones pasaron de 100 líneas: la segunda revisión, ligera (`/code-review low`), no dio
hallazgos importantes. El octavo (un `bin/git` suplantaría una orden permitida) lo decidió Pedro: `bin/`
pide `codigo_revisado`, como los hooks y MCP (D15).

**Límites**

- Una rama que quita del disco los plugins que `main` aún tiene no los prepara: `contexto` avisa (D12).
- En la nube no se cargan (`abiertas.md`).

**Ajustes de la revisión (ronda 1)**

- Conflicto con `main` (T-17) en `stacks.py`, `task_context.py`, `diseno.md` y este anexo: quedan las dos
  tareas (`web_review` y `plugins_recomendados` en `Template`; los dos módulos en el import de `contexto`;
  las dos viñetas de plantillas en el diseño) y las dos entradas, en el orden en que se fusionaron.
- Conflicto con `main` (T-19) en `environment/repo.py`, dos tests de la capa repo y este anexo: la capa
  prepara la web (T-19) y después los plugins de terceros (T-13); los tests cuentan los dos pasos. Sin
  conflicto de texto, seis tests de `test_entorno_web.py` y el helper `_pasos_solo` de
  `test_dos_lenguajes.py` esperan ahora el paso de plugins al final, porque `typescript-node` los recomienda.
  Esta entrada va después de la de T-19.

### T-21 — Demo del H2 y versión 3.2.0

*Hecha del 2026-12-21 al 2026-12-22, en local (Opus, `high`). Plan aprobado por Pedro el 2026-12-21 a las
15:25Z con P1–P11, y el de E6 y E7 el 2026-12-22 con P12–P16. Decisiones en `decisiones/T-21.yaml`.*

**La demo** (`menairos-demo-h2`, pública): una web de lecturas con front en TypeScript y back en Python,
4 tareas automáticas, cerrada con `v0.1.0` (PR #16). La CLI, el plugin y los workflows finos son de
`37c8b1e` (`main` con #186, #187 y #188): la CLI en una carpeta aparte, con un lanzador que apaga el
plugin del marketplace solo en esa sesión (D1). `menairos.toml` de la demo: `3.2.0-dev`, Codex como
revisor de la especificación y 20 sesiones al día.

**Cómo se cumple cada criterio**

| Criterio | Prueba |
| --- | --- |
| 1. La demo, de punta a punta | Las actas de los ocho pasos (`hito-2/actas/`), todas con `commit_menairos: 37c8b1e`; la evidencia, en el issue #17 de la demo |
| 2. La siembra | Abajo; el tiempo de Pedro, 26:38 de 45 min |
| 3. Test y acta por ✅ | `tests/demo/test_h2_*.py` y `test_actas_demo.py` (la tabla de «La demo», sus versiones incorrectas, cada ✅ con su test y su acta, y que un token no lanza nada) |
| 4. Contra la demo | La orden de abajo; la denegación sale como `Authorization: [oculto]` (acta de heredados). Pedro probó las cuatro 👁 de la demo y funcionan (2026-12-22) |
| 5. Versión 3.2.0 | `test_versiones.py`; `menairos.toml` en 3.1.1 |
| 6. `cierre --seco` | Sin ensayo (D15): `cierre 2 --seco` real antes de `--aprobar`, abajo |
| 7. Manual y PR de Pedro | «Pasar un proyecto a la v3.2.0» en `manual.md`; las órdenes, abajo |
| 8. Bucle y cuota | `abiertas.md`, las dos preguntas; resumen abajo |

**La orden contra la demo** (lee con el `gh` de quien la lanza y solo escribe las actas):

```bash
uv run pytest tests/demo --contra-la-demo -p no:cacheprovider
```

Sin la opción, cada acta se comprueba en local y sin red. Resultado el 2026-12-22, sobre `839c511` de la
demo: `pasa` en entorno, pausa, automatico, heredados y cierre; `sustituida` en bucle; `sin-probar` en
plugins; `no-aplica` en servicios (T-20 no entró). El escenario del conflicto, aparte de las ocho, `pasa`.

**La siembra** (sellada antes de `/validar-spec` en `.cache/menairos/t21-siembra.md` de la demo, sha256
`4880deef…677e0`, comprobado al salir el informe; commit `5d6b3a9`, «docs: retoques de la especificación»):

- **De Pedro:** un criterio de T-02 que dejaba elegir la fecha de lectura, contra su decisión de CU-02. El
  revisor lo vio (V1-R-11), pero el solucionador lo clasificó `contradiccion-interna` y quitó el criterio él
  solo. Es el #191, arreglado en #198. Por decisión de Pedro, la repetición la sustituye
  `test_bucle_escalado.py::test_contradice_a_pedro_resuelto_acaba_escalado_y_lo_delegable_se_resuelve` (D5).
- **Delegable:** `total` frente a `leidos` en `GET /api/resumen` (V1-R-10). El solucionador eligió `leidos`;
  Pedro lo revocó y eligió `total`.
- **El tiempo de Pedro:** `/crear-spec`, 19:42 (tramos de la CLI); las respuestas, hasta su reenvío una por
  línea a las 16:37Z (el primero falló por el formato, también en #191): 26:38 en total. La CLI da 25 min.

**El bucle en la demo:** 5 vueltas (1, 2, 3, final y revisión corta) y una pasada tras las respuestas, así
que 6 revisiones de Codex; 28 hallazgos; mejoras aceptadas por vuelta: 3, 1, 0, 1 y 0; ninguna tarea
grande. **La cuota** (según Pedro): Max al 7 % al empezar T-21, al 10 % al empezar la construcción en
automático y al 12 % al terminarla, con 14 sesiones de Actions y ninguna a mano a la vez.

**La preparación y la pausa** (issue #17 de la demo, reconstruido el 2026-12-22, D8): un comentario por
momento con su hora y su fuente, GitHub o el registro de Pedro. Sus diferencias: GitHub da la creación del
repo a las 17:01:29Z, siete minutos antes de la hora de Pedro. Un séptimo comentario repetía el cuerpo, por
un error del agente al subirlos; no es de ningún momento y Pedro lo borra en la web. Ni el orquestador ni
el seguimiento se lanzaron por el issue.

**El conflicto sembrado:** el primer intento (#13, el `meta()` del título) no chocó, porque T-04 puso el año
desde `lecturas.tsx`. En el segundo (#15, `as const` en `lecturas.tsx`), el PR de T-04 (#14), ya con sus
checks en verde, quedó en conflicto a las 11:53Z. Nada lo despertó (#190) hasta que Pedro lanzó el repaso a
las 12:34Z (run 51058607043): `fusionar / decidir` reservó la corrección sin esperar al CI, y la
corrección conservó los dos cambios. El #201 trae `despertar` para este caso.

**Lo que dejaban otras tareas para T-21:**

- T-03 (SQLite, servicios «no aplica»): la demo usa SQLite y el acta de servicios es `no-aplica`.
- T-06, T-07 y T-08 (revisor y solucionador reales): el bucle de la demo, con el fallo de V1-R-11.
- T-07-D14 (si Claude Code pregunta al escribir en `.cache/menairos/bucle/`): sin dato; no se anotó y Pedro
  no lo recuerda.
- T-16 (cierre web en Actions): en la ejecución de `cerrar`, el paso «Las capturas del cierre» en verde y su
  artefacto; en el PR de cierre, un solo commit de capturas del publicador, con las 3 imágenes del informe,
  que están en el repo (acta de cierre).
- T-13 (`frontend-design` fijado): la plantilla solo lo recomienda y la demo no lo añadió; `sin-probar`,
  para el piloto web (D6).

**Revisión:** `/code-review medium`, 7 hallazgos, todos corregidos con su test: un `comprobar` que revienta
deja ahora un acta «falla» en vez de la anterior; heredados mira también las ejecuciones canceladas y exige
que la sesión de la orden sembrada denegara algo (14 en `Bash`); conflicto toma solo la sesión de
corrección; un acta «no aplica» se comprueba otra vez si Docker entra; plugins exige el modo automático y
que el paso cargue el plugin; y cierre recorre lo que dejó T-16.

**Tests frágiles:** `test_un_token_no_lanza_la_comprobacion_contra_la_demo` y dos casos de
`test_sin_el_uno_se_saltan_las_externas_y_corre_la_ordinaria` lanzan un pytest hijo. Fallaron una vez en
la batería completa por el tope de 60 s, con otra sesión cargando la máquina, y pasaron al repetirla.

**`cierre --seco` con un informe de la v3.1.1** (D15, de Pedro, cambia P3): no se ensaya en `menairos-prueba`,
porque el ensayo duplica el cierre real y costaba más de una hora y cinco pasos de Pedro. Lo cubre la orden
real, que solo lee, sobre el informe del H2 que prepara la v3.1.1 (los finos de este repo, en `ccd5e4d`).
Se lanza antes de `--aprobar`, desde `main` ya en 3.2.0; si no sale con 0 por algo que no sea la revisión de
Pedro, se arregla con un PR antes de `--aprobar`:

```bash
git fetch origin && git switch --detach origin/main && uv sync
uv run menairos --version          # 3.2.0
uv run menairos cierre 2 --seco    # sale con 0 si nada impide cerrar
```

**El PR de Pedro de después de publicar la v3.2.0** (los finos de este repo siguen en `ccd5e4d`, la v3.1.1,
y los reutilizables nuevos no existen en ese commit):

```bash
git fetch origin && git switch --no-track -c chore/v3.2.0 origin/main
sed -i 's/^version = "3.1.1"$/version = "3.2.0"/' menairos.toml
# Quita [guardarrailes.max_turnos] de menairos.toml: 250 y 25 ya son el defecto.
uv run menairos entorno actions    # los finos, al commit de v3.2.0
git diff --stat                    # menairos.toml y .github/workflows/, con despertar.yml nuevo
scripts/n1.sh && git add -A && git commit -m "chore: menairos.toml y workflows finos en 3.2.0"
git push -u origin refs/heads/chore/v3.2.0:refs/heads/chore/v3.2.0
```
