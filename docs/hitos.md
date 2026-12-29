# Menairos — hitos

> **Estado:** v3 (2026-12-29), con el piloto web hecho, la v3.2.1 y los hitos 3 y 4. La v2 (2026-12-19)
> añadió el H2 y el piloto web; la v1 (2026-11-25), con la estructura, la aceptó Pedro; el H1 se
> especificó el 2026-12-05 y salió como v3.1.0.
> La hoja de ruta. Cada hito se detalla en `specs/hito-N.md` al cerrar el anterior (punto 8 del
> diseño del método, ADR 0003): el H0 en `specs/hito-0.md`, el H1 en `specs/hito-1.md` y el H2 en `specs/hito-2.md`.
> El H3 y el H4 son solo un título y una o dos frases: se especifican con `/crear-spec --siguiente`.

## Vista general

```mermaid
---
title: "Cinco hitos de Menairos, con un piloto detrás del segundo y otro detrás del tercero, y lo que va entre el tercero y el cuarto"
---
flowchart LR
    h0["Hito 0<br/>núcleo en modo manual"] --> h1["Hito 1<br/>modo automático"]
    h1 --> piloto["Piloto (hecho)<br/>otro proyecto, hito 1 en automático"]
    piloto --> h2["Hito 2<br/>especificación dinámica y web"]
    h2 --> web["Piloto web (hecho)<br/>front y back, en automático"]
    web --> v321["v3.2.1<br/>parche"]
    v321 --> ensayo["Ensayo con un agente director<br/>en el PC, sin tocar Menairos"]
    ensayo --> nube["Prueba corta de la<br/>nube de Claude Code"]
    nube --> h3["Hito 3 (v3.3.0)<br/>el director y los niveles de autonomía"]
    h3 --> h4["Hito 4<br/>adoptar proyectos que ya existen"]
    h4 --> prod["Producción y despliegue"]
    h4 -.-> despues["Más adelante<br/>sin fecha"]
```

| Hito | Objetivo | Casos de uso | Modo de trabajo |
| --- | --- | --- | --- |
| **H0** | Menairos sustituye al método v2 en un proyecto nuevo | CU-01 a CU-06, CU-10 básico, CU-13 | Manual: primero con el flujo del método v2, después con el propio `/implementar` |
| **H1** | Un hito de un proyecto se construye sin intervención salvo escalados | CU-07 a CU-09, CU-10 completo | Manual con `/implementar` (el modo automático aún no existe) |
| **H2** | Especificar un hito le cuesta a Pedro menos de una hora, y Menairos construye también webs | CU-03 y CU-13 en bucle y con diffs; CU-01, CU-04 y CU-07 para la web | Mixto: unas 11 tareas en automático y unas 10 a mano |
| **v3.2.1** | Un parche que arregla el bucle de `/validar-spec`, `/crear-spec --siguiente`, el hook de formato y `politica` con npm | — | Manual, con `/implementar` y sin hito |
| **H3** (v3.3.0) | El director, los niveles de autonomía, funcionalidades y arreglos sueltos (sin abrir un hito, con una especificación más ligera) y actualizar las plantillas de un proyecto que ya existe | Por definir | Por definir |
| **H4** | Adoptar proyectos que ya existen, también ajenos con un fork | Por definir | Por definir |
| Más adelante | Lo que no hace falta hasta que se use | CU-11, CU-12 y alternativas | Según el disparador de cada módulo |

## Hito 0 — Núcleo en modo manual

**Objetivo.** Con H0 terminado, un proyecto nuevo se especifica, se prepara y se implementa en
modo manual o didáctico con Menairos, sin copiar nada a mano del método v2.

**Arranque.** Mientras `/implementar` no exista, las tareas se hacen con el flujo del método v2
(`tarea.md`, plan aprobado por Pedro, N1–N3, PR); el detalle, en §0 de `specs/hito-0.md`. En
cuanto `/implementar` funcione (tramo H0.4), el resto del hito se hace con el propio Menairos: es
la primera prueba real.

### Tramos

| Tramo | Contenido | Casos de uso | Depende de |
| --- | --- | --- | --- |
| **H0.0 Arranque** | Crear `pdromer0/menairos` (público, ruleset, CI con el stack ya probado con el método v2); meter los documentos de la especificación; convertir las decisiones de fondo del diseño del método y de `diseno.md` en ADRs; `menairos.toml` del propio repo | — | — |
| **H0.1 Contratos** | Esquemas JSON de `menairos.toml`, del YAML de tareas y de las decisiones; `menairos spec validar` (capa 1) y `menairos spec publicar` (idempotente) | CU-03 (script) | H0.0 |
| **H0.2 Plantillas y entorno** | Plantillas de documentos; plantillas de stack `base` y `python-uv` con el contrato común y sus comprobaciones deliberadas; `menairos entorno [--comprobar]` y `/preparar-entorno` (local, repo, GitHub, script de la nube) | CU-04 | H0.1 |
| **H0.3 Especificar** | `/crear-spec` (lluvia de ideas y MVP con `inventario-mvp`), guardado por fases, `--siguiente`; `/validar-spec` con `revisor-spec` (Codex o Claude), ciclo de dos rondas y publicación con OK | CU-01, CU-02, CU-03, CU-13 | H0.1, H0.2 (plantillas de docs) |
| **H0.4 Implementar** | `/implementar` en modos manual y didáctico; `menairos contexto`; fichero de decisiones por tarea; subagentes `revisor-plan` y `mutante`; hooks `SessionStart`, `Stop`, `PostToolUse` y `PreToolUse` (anti-bucle) | CU-05, CU-06 | H0.1, H0.2 |
| **H0.5 Cierre y prueba** | `/cerrar-hito` básico (`menairos informe`, `menairos cierre --aprobar` sin las partes del modo automático); proyecto de prueba de punta a punta; verificación de los pendientes | CU-10 básico | H0.3, H0.4 |

H0.3 y H0.4 se pueden hacer en cualquier orden una vez cerrados H0.1 y H0.2.

### Verificaciones del hito 0

Las de `abiertas.md`, que alimentan el diseño del H1, con su resultado (anexo de `specs/hito-0.md`
y `specs/hito-1-notas.md`):

- que `/implementar` funciona de punta a punta en una sesión en la nube de Claude Code (T-27);
- que el plugin llega a los proyectos (verificado en T-04: en local, por el `.claude/settings.json`
  del proyecto; en la nube, instalado por el script de entorno) y a `claude-code-action`
  (verificado en T-26: con `plugin_marketplaces` y `plugins`);
- que el token OAuth de Max sirve para sesiones largas en `claude-code-action` (T-26: 24,1 minutos;
  T-06 del H1: 28 minutos);
- que la revisión de Codex se puede convertir en check (T-26: viable, pero su señal es una frase;
  aplazado, «Más adelante»);
- que la etiqueta y la Release se pueden crear con el token de una App (T-26: basta
  `contents: write`);
- que `claude-code-action` expone el consumo de cada sesión (T-26: en el `execution_file`);
- la lista de destinos de red permitidos para el job del agente (T-26 la observó; en el H1 la
  barrera es el *sandbox* de Claude Code y `harden-runner` queda descartado).

Las que necesitan Actions o la App se prueban con un workflow mínimo en el repo de prueba, sin
construir todavía el modo automático.

### Criterios de salida

Los de `producto.md`, «Criterios de éxito», para el hito 0:

- de una idea a los issues publicados solo con conversación y el OK de Pedro;
- `/preparar-entorno` con, como mucho, 15 minutos de pasos manuales y `--comprobar` en verde;
- una tarea manual de punta a punta, con la calidad de una tarea del método v2, en una sesión en
  la nube y también en local.

### Demo funcional (la revisa Pedro al cerrar)

En un repo de prueba público:

1. 👁 `/crear-spec` en modo lluvia de ideas con una idea pequeña: la conversación es guiada y los
   documentos salen con el formato del punto 8.
2. ✅ `/validar-spec`: la capa 1 detecta un error sembrado a propósito (una dependencia en ciclo).
3. 👁 `/validar-spec`: el informe del revisor tiene sentido; con el OK, se publican el milestone,
   los issues, las dependencias y las etiquetas.
4. ✅ `/preparar-entorno`: `--comprobar` en verde; los pasos manuales caben en 15 minutos.
5. 👁 `/implementar` de una tarea en una sesión en la nube: plan de 8 apartados, PR con anexo y
   fichero de decisiones.
6. 👁 `/implementar` de otra tarea en local y en modo didáctico: los conceptos se explican antes.
7. ✅ `/cerrar-hito` básico: informe del hito generado; `--aprobar` cierra, etiqueta y publica la
   Release.

✅ lo comprueba el agente antes; 👁 lo juzga Pedro.

## Hito 1 — Modo automático

**Preparación:** `docs/specs/hito-1-preparacion.md` (los temas grandes, con las decisiones de
Pedro ya cerradas) y `docs/specs/hito-1-notas.md` (lo que verificó T-26). `/crear-spec --siguiente`
parte de ellos: no vuelve a preguntar lo decidido, solo lo que quede abierto. El detalle, en
`specs/hito-1.md`.

Todo el H1 se construye en modo manual, con `/implementar`: el primer uso real del modo automático
es el piloto.

### Objetivo

Con el H1 terminado, un hito de un proyecto se construye en modo automático en GitHub Actions: el
orquestador elige y lanza las tareas; una sesión sin token de escritura las planifica, implementa
y revisa; un publicador sube su resultado y abre el PR; los checks `ci`, `revision` y `politica`
(los dos últimos, creados por la App) deciden la fusión; y Pedro solo responde escalados, aprueba las críticas y revisa el
cierre.

### Contenido

Seis tramos, entre 15 y 20 tareas en total:

| Tramo | Contenido | Casos de uso | Depende de |
| --- | --- | --- | --- |
| **H1.1 Base** | Primera tarea: poner al día `diseno.md` (con sus secciones renombradas a las de la plantilla y los enlaces a ellas actualizados), ADRs nuevos que sustituyen a 0009, 0012, 0013 y 0017, `abiertas.md` y los arreglos de documentación heredados (líneas desfasadas del #72, actualizar con el marketplace fijado en el manual, procedimiento de los parches). Después: el contrato `salida.json` con su esquema; el publicador (runner limpio, valida y sube la rama, abre el PR, publica comentarios, etiquetas y check); la sesión de implementar en Actions, una por intento, con el *sandbox* impuesto por Menairos y `dontAsk`; el plugin por ruta local desde el commit del workflow, con los workflows finos generados por `menairos entorno`, la comprobación de su SHA y del `init`; las verificaciones pendientes de la sesión en Actions; `is_trusted` con el id de la App y `menairos contexto` solo con los comentarios de la App con su marca; y, en otra tarea, los arreglos de código heredados (`deny` de `--prune` y `--mirror`, `--siguiente` lee `hito-N+1-*.md`, etiqueta `v` + versión en `cierre`, `$id` de los esquemas) | CU-07 | — |
| **H1.2 Revisión y fusión** | Workflow `revisar` y `revisor-pr`, que marca decisiones en su comentario estructurado; checks `revision` y `politica` creados por la App, con el ruleset exigiendo su origen, y CodeQL obligatorio; fusión automática por *squash* (un job por REST, no el auto-merge de GitHub); dos rondas de corrección y `necesita-pedro` a la tercera; rama desfasada con `main`; `politica` comprueba quién puso `aprobado-pedro` | CU-07 | H1.1 |
| **H1.3 Orquestador y estado** | `menairos siguiente`; workflows `orquestador` (eventos, sesión en la misma ejecución) y `repaso` (cada 3 h); `MENAIROS_PAUSA`, que solo escribe Pedro; tareas `donde: local`; issue de seguimiento del hito con la tabla de estado y `menairos estado` | CU-07, CU-09 | H1.1 |
| **H1.4 Escalado, reintentos y métricas** | `necesita-pedro` con su comentario estructurado, respuesta de Pedro por comentario y recordatorio de 24 h; paradas adelantadas en `/validar-spec`; reintento de Sonnet `high` a Opus `high` (esfuerzo máximo `high`); métricas de cada sesión en un comentario de la App; tope diario de sesiones activo desde el principio; guardarraíles suaves en modo observación; anti-bucle que escala | CU-07, CU-08 | H1.2, H1.3 |
| **H1.5 Cierre y N.1** | Workflow `cerrar`: sesión que hace las comprobaciones ✅ y escribe el informe con el consumo y los disparos de los guardarraíles, y PR de cierre del publicador; `--aprobar`, siempre de Pedro, crea el mini-hito N.1 con las comprobaciones que fallan y aplica los ajustes de `menairos.toml` que propone un script y Pedro acepta | CU-10 completo | H1.4 |
| **H1.6 Demo y cierre** | El mini-hito sintético de la demo en un repo nuevo; versión v3.1.0 | — | H1.5 |

### Criterios de salida

- La demo funcional pasa entera en un repo nuevo, y Pedro solo interviene en sus pasos 👁.
- Ninguna sesión del modelo tiene un token de escritura: lo que produce una sesión solo lo escribe el
  publicador; los jobs sin modelo escriben con la App, con permisos acotados y sin ejecutar nada del
  repo.
- `menairos entorno --comprobar` en verde en el repo de la demo, con la App, el secreto y el ruleset
  que exige `ci` (de GitHub Actions), `revision` y `politica` (creados por la App) y CodeQL.
- Todo el H1 se hace en modo manual con `/implementar`, y la v3.1.0 se publica con
  `/cerrar-hito 1 --aprobar`.

Los criterios del piloto («Después: el piloto») se miden en el piloto, no aquí.

### Demo funcional

En un repo público nuevo, con un mini-hito sintético de 4 tareas en modo automático:

1. ✅ `/preparar-entorno` en modo automático crea el repo con la App, el secreto y el ruleset con
   los checks nuevos; `--comprobar` en verde.
2. ✅ Una tarea normal: el orquestador la lanza, el publicador abre el PR, `ci`, `revision` y
   `politica` salen en verde y se fusiona sola.
3. 👁 Una tarea crítica: `politica` retiene el PR y se lo asigna a Pedro; con su `aprobado-pedro`,
   se fusiona.
4. 👁 Un escalado provocado: Pedro responde desde el móvil y quita `necesita-pedro`; la tarea se
   relanza y la decisión queda como «decidido por Pedro».
5. 👁 Pedro pone `MENAIROS_PAUSA` mientras corre la tercera tarea; tras la fusión de su PR, la quita
   y lanza el orquestador con `workflow_dispatch`.
6. ✅ Con `MENAIROS_PAUSA` el orquestador no lanza nada; al quitarla, sigue donde estaba.
7. 👁 La tabla de estado del issue de seguimiento está al día durante todo el hito.
8. ✅ `cerrar` prepara el informe con las métricas, y la comprobación sembrada sale como fallo.
9. 👁 `/cerrar-hito 1 --aprobar` (lo lanza Pedro): fusiona, etiqueta, publica la Release y crea
   el N.1.
10. ✅ El N.1 corrige el fallo sin Pedro.

✅ lo comprueba el agente antes; 👁 lo juzga Pedro.

## Hito 2 — Especificación dinámica y web

**Preparación:** `docs/specs/hito-2-preparacion.md` (los temas grandes, con las decisiones de Pedro ya
cerradas, y la evaluación del piloto). El detalle, en `specs/hito-2.md`; los contratos, en `diseno.md`.

### Objetivo

Con el H2 terminado:

- **especificar un hito le cuesta a Pedro menos de una hora** (en el piloto, casi tres): los agentes
  revisan y arreglan la especificación en un bucle, deciden lo menor y a él le llega un único informe
  con lo que es suyo;
- **Menairos construye aplicaciones web**, con front y back, como hoy construye proyectos Python:
  especificadas, implementadas en automático y comprobadas en un navegador;
- **los fallos que dejó el piloto** en los guardarraíles, las métricas y el arranque están arreglados.

### Contenido

Cuatro tramos, unas 21 tareas:

| Tramo | Contenido | Casos de uso | Depende de |
| --- | --- | --- | --- |
| **H2.1 Base** | Arreglos heredados del piloto: topes de turnos y runs que no quedan en rojo con la tarea entregada (#131), ajustes del cierre con muestra mínima (#132), órdenes denegadas (#133), métricas del PR escritas por el publicador, pausa al publicar, la App antes del ruleset, secretos del automático, dominios de documentación y módulos sin efecto. La verificación web (servicios por `localhost`, navegadores sin red y registro de npm), con la que Docker no entra en el H2 (T-03). Las reglas de contenido de la especificación | CU-03, CU-04, CU-07, CU-10 | — |
| **H2.2 Especificación** | Capa 1 con tablas de estados e informe de revisión en dos formatos; `solucionador-spec`; el bucle de `/validar-spec`; informe único, respuestas en bloque y revocación; `/crear-spec` con propuestas en bloque; cambios como diff; métricas de la especificación | CU-01, CU-03, CU-13 | H2.1 |
| **H2.3 Web** | La sesión automática para cualquier stack; plugins de terceros fijados a un commit; plantilla `typescript-node`; repos con dos lenguajes; comprobación con navegador y capturas; seguridad web; `/crear-spec` para web; `/preparar-entorno` con Node y navegadores | CU-01, CU-04, CU-07 | H2.1 y, para `/crear-spec` web, H2.2 |
| **H2.4 Demo y cierre** | La demo en un repo nuevo y la versión v3.2.0 | — | H2.2 y H2.3 |

**Construcción mixta.** A mano van los arreglos heredados, la verificación web, la sesión para
cualquier stack, la plantilla `typescript-node`, el navegador, la seguridad web, los plugins de
terceros y la demo: tocan los workflows, el *sandbox* o `politica`, o necesitan el registro de
npm. El resto va en automático, con la v3.1.1 publicada. Los PR a mano no pasan por `revision` ni
`politica`: los fusiona Pedro con `ci` y CodeQL en verde.

**Antes de la primera tarea automática**, Pedro prepara el repo en GitHub: la App, los secretos y la
variable, los workflows finos, la política de Actions y el ruleset con los checks del modo automático.

### Criterios de salida

1. La demo pasa entera en un repo nuevo, y Pedro solo interviene en sus pasos 👁.
2. Especificar la demo le cuesta a Pedro, como mucho, **45 minutos** entre `/crear-spec` y el informe.
3. Un proyecto solo Python no cambia: un test comprueba que su sesión hace lo mismo que antes.
4. Nada de terceros corre fuera del *sandbox* sin revisar y fijar, y la sesión nunca tiene el socket de
   Docker.
5. El informe del cierre recoge los datos de las tareas automáticas del propio H2.
6. La versión se publica con `/cerrar-hito 2 --aprobar`.

### Demo funcional

En un repo público nuevo, `menairos-demo-h2`, con una mini-web sintética de 3 o 4 tareas, front en
TypeScript y back en Python:

1. 👁 `/preparar-entorno` para y dice a Pedro lo que le toca: él instala la App y pone los dos secretos y la
   variable.
2. ✅ `/preparar-entorno` en automático con `base`, `python-uv` y `typescript-node`: la App antes del
   ruleset, los secretos pedidos y `--comprobar` en verde.
3. 👁 `/crear-spec` propone las respuestas en bloque; se mide el tiempo de Pedro.
4. ✅ `/validar-spec` con el bucle termina solo, con un informe único e ids con prefijo. Un hallazgo de
   Pedro sembrado a propósito le llega, y el solucionador no lo resuelve.
5. 👁 Pedro responde en bloque y revoca una decisión, también sembrada; la pasada corta revisa solo lo
   cambiado, y Pedro da su OK para publicar.
6. ✅ La primera publicación deja la pausa puesta, y ninguna tarea arranca hasta que Pedro lanza el
   orquestador.
7. 👁 Pedro quita la pausa y lanza el orquestador.
8. ✅ El hito se construye en automático: la N3 de los dos lenguajes y los tests con navegador pasan en
   la sesión.
9. ✅ No aplica: Docker no entró (T-03). El back usa SQLite y el acta del paso lo dice.
10. ✅ Ningún run en rojo por turnos con la tarea entregada, las denegaciones con su orden y las métricas
    completas.
11. ✅ `frontend-design` llega a la sesión, fijado a su commit.
12. ✅ El informe de cierre trae las métricas de la especificación y capturas de la web.
13. 👁 Pedro abre la web en su máquina y funciona como dicen las capturas. Después cierra el hito de la demo con `--aprobar`.

✅ lo comprueba el agente antes; 👁 lo juzga Pedro.

## Más adelante (sin fecha)

Cada pieza entra con su disparador, como un módulo:

| Pieza | Disparador |
| --- | --- |
| Otras plantillas de stack, con `/preparar-entorno --plantilla-nueva` (CU-11) | Un proyecto necesita un stack distinto de `python-uv` y `typescript-node` |
| Servicios con Docker (`extras/servicios`): la verificación del H2 los dejó fuera (T-03) | Un proyecto web necesita algo más que SQLite |
| `/actualizar-menairos` (CU-12) | El procedimiento del manual no basta para pasar un proyecto de una versión a otra |
| Codex como revisor bloqueante | La verificación del H0 lo permite y la cuota de Claude lo pide |
| Tareas programadas de Claude Code como alternativa a Actions | Salen de la vista previa |
| Paralelismo 2 (antes, comprobar dos sesiones a la vez en Actions: T-26 y T-06 no lo probaron) | El piloto cumple sus criterios de éxito |
| Codex como segunda opinión automática en las críticas (en el piloto pasan por Pedro, que puede pedir `@codex review`) | Tras el piloto, si la cuota de Claude lo pide |
| Resumen de aprendizaje | Tras el piloto, si Pedro echa en falta saber qué hizo el agente |
| Campo `corrige:` en el YAML de tareas | En el piloto web molesta cerrar a mano los issues de Backlog |
| Estimación de tiempo y coste de las tareas | Tras el piloto, con sus métricas |
| Página visual del estado del hito | Hay datos reales de un hito automático |
| `menairos entorno --comprobar` compara estrictamente los ficheros del contrato (por propiedad en el manifiesto) | Un proyecto cambia sin querer un fichero del contrato |
| Distribuir el plugin con los plugins de la cuenta de claude.ai (llegan a las sesiones en la nube, con una sola versión para todos los proyectos y subida a mano) | Si el script de entorno de la nube deja de servir |
| Diseño de la interfaz en los proyectos web: `frontend-design` activado por defecto en `typescript-node` (hoy la plantilla solo lo recomienda); un apartado «Aspecto» propio en `/crear-spec`, que amplía el `### Aspecto` que ya pregunta la fase 5; una maqueta antes de la primera tarea; y una biblioteca de componentes y revisión visual si hacen falta | El piloto web: los tres primeros entran al prepararlo, y la biblioteca de componentes y la revisión visual, si el piloto las echa en falta |

## Después: el piloto

**Hecho** (hito 1 cerrado el 2026-12-19, con la CLI v3.1.1). Otro proyecto, una plataforma de juegos en
Python (en el hito 1: serpiente, buscaminas y bloques que caen), con esta secuencia (punto 20 del diseño del método):

1. **Menairos, hito 0 (manual):** el núcleo.
2. **Menairos, hito 1:** el modo automático.
3. **Piloto, hito 0 (manual):** `/crear-spec`, `/validar-spec` y `/preparar-entorno` sobre el
   producto piloto.
4. **Piloto, hito 1 en modo automático:** la prueba de verdad.
5. **Cierre y evaluación** con los criterios de éxito; las lecciones vuelven a Menairos.

**Características que se pidieron al producto piloto:** útil para Pedro (validación funcional
real); pequeño (hito 1 de 5 a 8 tareas); stack con plantilla (Python + uv); sin Docker ni servicios
en el hito 1; sin datos personales (repo público); con algo de criterio de producto, para que haya
decisiones que registrar. Puede salir de una idea (lluvia de ideas) o de una demo (modo MVP).

**Criterios de éxito del piloto:**

| Criterio | Umbral | Resultado |
| --- | --- | --- |
| Hito 1 completado en modo automático | Sí | ✅ 8 de 8 tareas |
| Escalados | ≤ 3, todos justificados (ninguno evitable con mejor especificación) | ✅ Ninguno; el camino queda sin probar en un proyecto real |
| Validación funcional | Sin bloqueantes, o corregidos en el mini-hito N.1 sin intervención de Pedro | ✅ Sin N.1 |
| Decisiones marcadas aceptadas | ≥ 80 % | ✅ 2 de 2 |
| Tiempo de Pedro | Especificación + respuestas + revisión del cierre, medido y comparado con un hito manual del método v2 | 🟡 Casi 3 h en especificar y unos 15 min en la implementación; sin dato del método v2 para comparar |
| Cuota | El hito cabe en Max sin bloquear el uso interactivo | ✅ Unos 7 puntos de la cuota semanal |
| Guardarraíles | Pocas falsas alarmas en modo observación; umbrales calibrados al cierre | ❌ El tope de turnos saltó en 8 de 18 sesiones sin un problema real |

Fallaron los guardarraíles y el coste de especificar: es lo que ataca el H2. La evaluación completa,
en el anexo B de `specs/hito-2-preparacion.md`. Relajar la política (las críticas sin Pedro,
paralelismo 2…) sigue pendiente.

## Después: el piloto web

**Hecho**, tras publicar la v3.2.0: un producto web real se especificó con el bucle y se construyó en
automático. Los umbrales de abajo eran el borrador de entonces; los números de la evaluación no se recogen aquí.

**Requisitos del producto:** útil para Pedro; pequeño (hito 1 de 5 a 8 tareas); front y back, con la base
de datos en SQLite (Docker no entró, T-03); sin datos personales (repo público); con algo de criterio de producto. Se elige
al llegar al piloto (decisión de Pedro, 2026-12-19); los candidatos, en el tema 8 de la preparación.

**Umbrales en borrador**, que se confirman entonces:

| Criterio | Umbral |
| --- | --- |
| Tiempo de Pedro en especificar el hito 1 | ≤ 1 hora |
| Validaciones completas | 1, sin volver a `/crear-spec` |
| Lo que llega a Pedro | Solo lo de su lista; se cuenta cuántos hallazgos eran suyos de verdad |
| Revocaciones | ≤ 10 % de lo que decidió el solucionador |
| Hito 1 en automático, escalados, validación funcional, cuota y guardarraíles | Los mismos que en el primer piloto |

## Después: la v3.2.1

**Parche de la v3.2.0** (#213), sin hito: arregla el bucle de `/validar-spec`, `/crear-spec --siguiente`, el
hook de formato y `politica` con npm, y lleva al modo automático #209, #210 y #212. El procedimiento es
«Publicar un parche» del manual; un proyecto lo recibe con «Pasar un proyecto a la v3.2.1».

## Después: un ensayo con un agente director

Un agente director lleva un proyecto de punta a punta desde el PC de Pedro, con Menairos tal como está,
**sin tocar Menairos** y con las aprobaciones en manos de Pedro. Sirve para saber si decide como él y le
quita trabajo, antes de construir el director en el H3.

## Después: una prueba corta de la nube de Claude Code

Una prueba corta de las sesiones en la nube de Claude Code (no las de Actions), para saber hasta dónde
llegan antes de decidir el H3.

## Hito 3 — v3.3.0

**Solo un título y unas frases.** El director (un agente que lleva el trabajo de un hito), los niveles de
autonomía, las funcionalidades y arreglos sueltos (desarrollar una funcionalidad o un arreglo sin abrir un
hito, con una especificación más ligera) y actualizar las plantillas de un proyecto que ya existe.

## Hito 4 — Adoptar proyectos que ya existen

**Solo un título y unas frases.** Entenderlos, auditarlos y mejorarlos, también los ajenos con un fork. Los
cambios como diff son su base.

## Después: producción y despliegue

Después del H4: poner en producción y desplegar (la fase 2 de la web).
