# Menairos — preguntas abiertas y supuestos

> **Estado:** v1 (2026-11-25); añadida la licencia al preparar T-01; puesta al día con T-26 en el
> parche 3.0.1, con la especificación del H1 en su T-01 (2026-12-05), con los plazos pasados en
> su T-02, con el plugin en Actions cerrado en su T-06 (2026-12-06), con dos preguntas de `politica`
> en su T-09 (2026-12-07) y con el tope diario en su T-11 (2026-12-08) y con la demo del H1 en su T-20
> (2026-12-14), con el parche 3.1.1 (2026-12-17: sale el producto piloto, la regla de cierre de
> `/validar-spec` y la denegación de `aprobado-pedro`) y con la especificación del H2 (2026-12-19:
> salen el *sandbox* de Codex, el cron del repaso, el CI que valida la especificación, la versión
> instalada y el permiso «Actions»; su resultado, en «Preguntas cerradas con el primer piloto» de
> `specs/hito-2.md`) y con la verificación web en su T-03 (2026-12-20: Docker no entra en el H2).
> Formato (lo comprueba `menairos spec validar`, E11): cada punto abierto es un encabezado `###` y
> lleva una línea **Justificación:** que dice por qué sigue abierto y dónde se cierra. Cuando un
> punto se resuelve, se borra de aquí y su resultado va al anexo de la tarea y, si es una decisión,
> a un ADR.

## Verificaciones del hito 0

### ¿Cuál es el tiempo máximo general de Codex para una N3?

**Justificación:** no se ha establecido un máximo general de duración de comandos en Codex ni cómo
ampliarlo. T-02 demostró que la N3 de este repo termina en esta sesión de la nube; eso no determina
un límite universal. La duda general sigue abierta.

**Evidencia de T-02 (2026-12-20):** N3 en 595.418 s (9 min 55,418 s), salida 0;
inicio 2026-12-20T19:36:25Z y fin 2026-12-20T19:46:21Z. No se reutiliza la medida del onboarding.
La parte de comportamiento del script y detección sí quedó comprobada: el buscador coincide con
comillas dobles y no con simples; la detección devuelve `local` en esta nube. Se documenta en el
anexo de T-02, sin corregir esos comportamientos en esta tarea.

`contexto 136 --json` recibió HTTP 403 al leer las dependencias del issue, y Pedro aportó su salida
válida. No se ha establecido que la clasificación local cause ese 403. Solo permanece abierta aquí
la pregunta sobre el máximo general, no las observaciones que ya se comprobaron.

### ¿Qué responde GitHub en un repo privado sin plan de pago?

**Justificación:** T-12 sigue la documentación y lo prueba con el doble, porque no hay un repo así:
faltan los 403 del ruleset y de CodeQL, el 422 del escaneo de secretos («not available») y si el
auto-merge da un error o no se guarda. Lo del repo vacío quedó cerrado en **T-27**:
`menairos entorno github` creó `pdromer0/menairos-demo` vacío y lo dejó listo (anexo). Lo del privado
se cierra con el primer proyecto privado.

## Actions y Codex (lo que dejó T-26 para el H1)

### ¿Puede exigirse Codex como check obligatorio?

**Justificación:** T-26 vio a Codex como check (`failure` con un hallazgo, `success` con «Didn't find
any major issues»), pero la señal limpia es una frase y no un contrato: si cambia, el check se queda
en rojo; mientras revisa, queda en `failure` (para uno obligatorio, mejor pendiente); no se probó
como obligatorio en el ruleset ni que atienda un `@codex review` escrito por la App; y `codex-review`
sale como de GitHub Actions, de modo que cualquier workflow con `checks: write` podría crear uno con
ese nombre (crearlo con la App permitiría exigir su origen). **Aplazado** (tema 1 de
`specs/hito-1-preparacion.md`): en el H1, Claude es el revisor bloqueante, y Codex como check se
decide con el disparador de `hitos.md`, «Más adelante» («Codex como revisor bloqueante»).

### ¿Cómo aprueba Pedro un PR en un repo de una organización?

**Justificación:** `politica` (T-09) da por buena una aprobación solo si `aprobado-pedro` lo puso la
cuenta del dueño del repo: login, tipo `User` e id iguales a los del dueño (`base.repo.owner` del
PR). En un repo de una organización el dueño no es una persona, así que `politica` retendría siempre:
falla cerrado. Se decide con el primer proyecto que viva en una organización: quién cuenta como
Pedro (una cuenta fijada en `menairos.toml`, por id) y cómo se comprueba.

### ¿Debe el tope diario contar también las sesiones locales?

**Justificación:** `guardarrailes.sesiones_dia` cuenta solo las sesiones de Actions: los jobs
`… / sesion` de los workflows finos (T-11, `menairos consumo dia`). Las sesiones locales de Claude
Code gastan la misma suscripción y no dejan rastro en Actions, así que no cuentan: el tope limita lo
que gasta el modo automático, no el total (decisión de Pedro en el plan de T-11). El piloto no lo probó:
hubo 18 sesiones de 20 en un día, pero ninguna local a la vez. En el H2, que mezcla tareas a mano y
automáticas, sigue contando solo Actions (decisión de Pedro, 2026-12-19); T-21 recoge si las sesiones a mano
afectaron a la cuota, y se decide al cierre con ese dato.

**Datos de la demo del H2 (T-21), según Pedro:** la cuota de Max estaba al 7 % al empezar T-21, al 10 %
al empezar la construcción en automático y al 12 % al terminarla. En ese tramo corrieron 14 sesiones de
Actions (7 de implementar o corregir y 7 revisiones) y ninguna sesión a mano trabajó a la vez.

## Repo de Menairos

### ¿Qué licencia lleva Menairos?

**Justificación:** el repo es público desde T-01, pero sin licencia nadie puede reutilizar ni
adaptar el plugin. `v3.0.0` y `v3.0.1` salieron sin ella, y **`v3.1.0` también saldrá sin
`license` en `pyproject.toml` ni `plugin.json` y sin `LICENSE`** (decisión de Pedro, 2026-12-14,
T-20-D1: por ahora no hay más usuarios que él). Se decide **antes de abrir Menairos a otros
usuarios**; opciones valoradas: MIT y Apache-2.0, con el aviso de copyright a nombre de `pdromer0`
(nada personal). El fichero `LICENSE` entra por PR, como cualquier otro cambio.

### ¿Debe `spec publicar` cerrar los issues de Backlog que cubre una tarea?

**Justificación:** hoy una decisión `corregir` que entra como tarea del hito siguiente lo dice en el
título (`Corrige T-05-D1, #123`) y `/validar-spec` da las órdenes para cerrar el issue de Backlog, que
lanza Pedro (T-17, decisión suya). La alternativa es un campo `corrige:` en el YAML de tareas, con su
esquema, y que `spec publicar` comente y cierre el issue en la misma publicación (idempotente, con su
marca). Cuesta un cambio de esquema y una escritura nueva en GitHub. El hito 1 del piloto no dejó
ninguna decisión `corregir`, así que no se ha visto: se decide en el **piloto web**.

### ¿Deben ir los scripts del contrato en un macOS de serie?

**Justificación:** `scripts/n1.sh`, `n2.sh` y `n3.sh` (y sus partes) necesitan bash 4 y el
`realpath` de GNU; un macOS de serie trae bash 3.2 y el `realpath` de BSD, así que no van ahí. El
entorno de trabajo es WSL2 o Linux (ver «Supuestos»), y la capa local de `menairos entorno` no lo
comprueba. Se decide cuando un proyecto lo necesite: o se reescriben en POSIX `sh`, o la capa local
pide bash 4 y coreutils. *Origen:* revisión de T-10; anotado en T-11.

### ¿Cuándo se quitan `xhigh` y `max` del enum de `esfuerzo`?

**Justificación:** el esfuerzo máximo es `high`, nunca `xhigh` (decisión de Pedro, tema 9 de
`specs/hito-1-preparacion.md`), pero el esquema de `menairos.toml` admite `low`, `medium`, `high`,
`xhigh` y `max`. Quitarlos del enum rompe la compatibilidad, y el H1 sale como v3.1.0 (decisión de
Pedro al especificarlo): hasta entonces la CLI rebaja a `high` lo que pase de `high` y avisa. Se
quitan en la próxima versión mayor.

## Cierre del hito y ajustes (lo que dejó T-20)

### ¿Es demasiado agresivo bajar los topes entre un 70 % y un 90 % con solo 5 sesiones?

**Justificación:** las reglas de R-21 (T-19) bajan un umbral de `guardarrailes` cuando hay 5 sesiones
con datos o más (`MIN_DOWN`), con un margen del 20 % sobre lo observado. En la demo del H1, con
sesiones del tamaño de un mini-hito, el informe propuso `max_turnos.implementacion` 100 → 82 (A1, un
18 % menos), `max_turnos.revision` → 15 (A2), `timeout_min.implementacion` 90 → 6 (A3, un 93 % menos)
y `timeout_min.revision` → 4 (A4). Pedro aceptó A1 y rechazó A2 a A4: con cinco datos pequeños, un tope
de 6 minutos puede cortar la siguiente tarea normal. El piloto lo confirmó (A3 a A5, rechazados;
#132), y la regla nueva está decidida (`diseno.md`, «`menairos.toml` en el H2»). **La cierra la tarea
del H2** que la construye.

### ¿Debe la tarea del N.1 enlazar también la sección de la tarea original?

**Justificación:** la tarea del N.1 solo enlaza `#validación-funcional` y su criterio es que pase la
comprobación (`closing_n1.py`): un test cualquiera bastaría si la comprobación no fuera concreta.
Enlazar la sección de origen pide un marcador nuevo en el formato de la ✅ y una regla de validación
nueva (T-20-D7). Se decide cuando **una comprobación fallida de un hito real se arregle con un test
ajeno al sembrado**. En la demo, la revisión del PR de cierre marcó el hueco («podría cumplir el
criterio editando `aceptacion/test_agrupar.py`»), pero la sesión de T-08 implementó `agrupar` y dejó
la comprobación intacta; con una comprobación concreta, el hueco no se materializó.

## Producto

### ¿Cuántos elementos debe tener el inventario de un MVP?

**Justificación:** `inventario-mvp` no tiene tope: en la prueba real de T-16, un MVP de 3 ficheros dio
26 elementos (8 de ellos riesgos, varios repetidos de Calidad), y Pedro tendría que decidirlos uno a
uno (E14). Un tope por sección, o agrupar lo trivial, solo se puede ajustar con un MVP real: se decide
con **el primer proyecto que salga de un MVP** (el piloto salió de una idea), con su inventario delante. Hasta entonces el agente lista todo.
*Origen:* revisión de T-16, decisión de Pedro.

## Especificación dinámica y web (lo que deja abierto el H2)

### ¿Están bien puestos los umbrales de la especificación en bucle?

**Justificación:** son de partida y sin medir: cinco mejoras aceptadas por vuelta, tarea «grande» con más
de 8 criterios o más de una pieza con estados nueva, y unas 4 revisiones de la cuota de Codex por
especificación. Se miden en la demo del H2 y se ajustan con su cierre y con el piloto web.

**Datos de la demo del H2 (T-21):** una validación con 5 vueltas (1, 2, 3, final y revisión corta) y
una pasada tras las respuestas, así que **6 revisiones de Codex**, no 4. Mejoras aceptadas por vuelta:
3, 1, 0, 1 y 0, con lo que nunca se llegó al tope de cinco. Ninguna tarea salió marcada como
«grande». Los datos salen del historial y del informe de revisión de `menairos-demo-h2`.

### ¿Debe la sesión automática impedir que `uv sync` ejecute código de los paquetes?

**Justificación:** antes de la sesión y fuera del *sandbox*, `uv sync --frozen` construye los paquetes de
`uv.lock` que solo se publican como fuente, y también el propio proyecto, con un *backend* que `uv.lock` no
fija. Eso ejecuta código de terceros en el job que después recibe el secreto de la sesión. Con npm no pasa.
T-12 no lo cambia porque un proyecto solo Python tiene que recibir lo mismo que en la v3.1.1 (decisión de
Pedro, 2026-12-20), y `--no-build` impediría instalar el propio proyecto. Opciones: rechazar un `uv.lock`
con paquetes sin *wheel*, o construir dentro de *bubblewrap*. Se decide cuando un proyecto real necesite un
paquete así, o antes de abrir Menairos a otros usuarios.

### ¿Cómo se cargan los plugins de terceros en una sesión manual en la nube?

**Justificación:** T-13 los habilita en local con `--plugin-dir` sobre una copia en la caché del usuario,
y en Actions con el paso del workflow; en la nube de Claude Code no hay ni esa caché ni esa orden, y
`menairos contexto` solo avisa de que no se cargan (decisión de Pedro, P6). Se decide cuando una tarea
manual en la nube necesite uno.

### ¿Se adaptan las reglas de `security-guidance` a la lista de seguridad web de `revisor-pr`?

**Justificación:** T-13 recomienda no usar el plugin (sus hooks corren fuera del *sandbox*, con red y el
token; anexo de T-13), pero sus 43 reglas, con licencia Apache 2.0, son ideas para lo que `revisor-pr`
mira en un proyecto web. Se decide con el piloto web, si la revisión deja pasar fallos de esas clases.

### ¿Funciona Docker en las sesiones en la nube de Claude Code y de Codex?

**Justificación:** sin verificar. No bloquea el H2: Docker no entra en él, porque la sesión de Actions
no llega por `localhost` a un servicio de otro paso (anexo de T-03). Se decide si el módulo de servicios
entra (`hitos.md`, «Más adelante») y una tarea a mano de un proyecto con servicios se quiere hacer en la
nube.

## Supuestos

Lo que se da por cierto para trabajar y se revisará si deja de serlo:

- Las suscripciones siguen siendo Claude Max y Codex Pro, sin API keys de pago por uso.
- Los repos de Menairos y de los pilotos son públicos (GitHub Free no aplica rulesets a los privados).
- El portátil de trabajo sigue siendo Windows con WSL2.
- Las funciones en vista previa (tareas programadas de Claude Code, Agent Teams) no son la opción
  por defecto de nada.
