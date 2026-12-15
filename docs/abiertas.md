# Menairos — preguntas abiertas y supuestos

> **Estado:** v1 (2026-11-25); añadida la licencia al preparar T-01; puesta al día con T-26 en el
> parche 3.0.1, con la especificación del H1 en su T-01 (2026-12-05), con los plazos pasados en
> su T-02, con el plugin en Actions cerrado en su T-06 (2026-12-06), con dos preguntas de `politica`
> en su T-09 (2026-12-07) y con el tope diario en su T-11 (2026-12-08) y con la demo del H1 en su T-20
> (2026-12-14).
> Formato (lo comprueba `menairos spec validar`, E11): cada punto abierto es un encabezado `###` y
> lleva una línea **Justificación:** que dice por qué sigue abierto y dónde se cierra. Cuando un
> punto se resuelve, se borra de aquí y su resultado va al anexo de la tarea y, si es una decisión,
> a un ADR.

## Verificaciones del hito 0

### ¿Cabe una N3 en el tiempo máximo de Codex, y qué hace el script con un `proyecto.repo` entre comillas?

**Justificación:** en **Codex no se encontró en la documentación cómo ampliar el tiempo máximo** de
los comandos: hay que ver si cabe una N3, y eso no se ve desde una sesión de Claude. El script
tampoco reconoce el clon si `proyecto.repo` va entre comillas simples: avisa y deja `uv sync` para la
sesión. Además, `menairos contexto` ve la nube de Codex como sesión local (`CLAUDE_CODE_REMOTE` solo
está en la de Claude); Actions ya la reconoce por `GITHUB_ACTIONS` (T-06). Lo de Claude Code
está comprobado (anexo de T-22, «Pruebas de hecho cuando»). Se cierra con la primera tarea con
Codex en la nube.

### ¿Qué responde GitHub en un repo privado sin plan de pago?

**Justificación:** T-12 sigue la documentación y lo prueba con el doble, porque no hay un repo así:
faltan los 403 del ruleset y de CodeQL, el 422 del escaneo de secretos («not available») y si el
auto-merge da un error o no se guarda. Lo del repo vacío quedó cerrado en **T-27**:
`menairos entorno github` creó `pdromer0/menairos-demo` vacío y lo dejó listo (anexo). Lo del privado
se cierra con el primer proyecto privado.

### ¿Qué bloquea el sandbox de Codex y qué instrucciones del proyecto recibe cada revisor?

**Justificación:** la primera revisión real con Codex (**T-27**, en `menairos-demo`, en WSL2) funcionó:
dos rondas, informes con el formato y especificación aprobada (anexo). Queda lo que no se vio: qué
bloquea exactamente `--sandbox read-only` (que funcione no dice qué impide) y con qué código sale
Codex al fallar (sin cuota, sin sesión). La documentación dice que Codex lee los `AGENTS.md` del
proyecto y el global y no documenta cómo desactivarlo (`project_doc_max_bytes` solo fija un tope;
`--ignore-user-config` se refiere a `config.toml`), y no se ha comprobado si el subagente
`revisor-spec` recibe el `CLAUDE.md` del proyecto. En T-27 el proyecto aún no tenía esos ficheros: se
revisaba antes de `/preparar-entorno`. Sigue abierta y se cierra como tarde en la
**primera validación del piloto**.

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

### ¿Debe impedirse que una sesión local de agente ponga `aprobado-pedro`?

**Justificación:** en local, los agentes usan el `gh` de Pedro (paso 3 de `AGENTS.md`), así que una
sesión podría poner `aprobado-pedro` como Pedro, y `politica` la daría por buena: es su cuenta.
Una regla `deny` o `ask` para `*aprobado-pedro*` en `.claude/settings.json` y en la plantilla `base`
ayudaría, pero no es una frontera de seguridad (lección de T-25), y cambia la plantilla de todos
los proyectos. Por ahora, la regla es de trabajo: un agente nunca pone ni quita esa etiqueta con el
`gh` de Pedro (decisión de Pedro en el plan de T-09). Se decide **antes del piloto**, con las reglas
de permisos de la plantilla.

### ¿Debe el tope diario contar también las sesiones locales?

**Justificación:** `guardarrailes.sesiones_dia` cuenta solo las sesiones de Actions: los jobs
`… / sesion` de los workflows finos (T-11, `menairos consumo dia`). Las sesiones locales de Claude
Code gastan la misma suscripción y no dejan rastro en Actions, así que no cuentan: el tope limita lo
que gasta el modo automático, no el total (decisión de Pedro en el plan de T-11). Se decide con los
datos del piloto, cuando Pedro compare el uso de Max que anota al empezar y al acabar el hito con
lo que contó el tope (§4.2 de `hito-1.md`).

### ¿Se dispara también el repaso desde otros eventos, si `schedule` es irregular?

**Justificación:** el repaso (T-13) solo se lanza con su cron y a mano. En `menairos-prueba`, el
2026-12-10, `repaso` estuvo activo a las 07:23, 09:23 y 10:23 UTC sin ninguna ejecución programada,
y se creyó que GitHub no la lanzaba nunca. **No era así:** desde el 2026-12-11 hay 5 ejecuciones con
`event=schedule` (11-12 05:58 y 23:43, 12-12 14:55, 12-13 06:00 y 21:56 UTC), con el cron
`23 */3 * * *`: un 17 % de las ranuras de 3 h (5 de unas 29), con huecos de 15 a 18 h y a minutos
que no son el :23. Propuesta (T-20, T-20-D8): no añadir eventos en el H1, tratar el repaso como una
«red de seguridad lenta» (el manual lo dice) y abrir una tarea del H2 que lo dispare con
`workflow_run` de `implementar`, `revisar` y `cerrar` completados, con su propio presupuesto de
sesiones, **solo si** en la demo de T-20 una recuperación espera más de un ciclo del cron. **Lo que
se vio en la demo** (`menairos-demo-h1`, del 2026-12-14 19:57 UTC al 2026-12-15 13:35): ninguna
ejecución con `event=schedule` del repaso en unas 17 h (con el cron de 3 h cabían unas 6) y ninguna
recuperación que lo necesitara: todo lo lanzaron eventos y el `workflow_dispatch` de Pedro. No cambia
la propuesta. Se decide con el primer hito del piloto.

## Repo de Menairos

### ¿Qué licencia lleva Menairos?

**Justificación:** el repo es público desde T-01, pero sin licencia nadie puede reutilizar ni
adaptar el plugin. `v3.0.0` y `v3.0.1` salieron sin ella, y **`v3.1.0` también saldrá sin
`license` en `pyproject.toml` ni `plugin.json` y sin `LICENSE`** (decisión de Pedro, 2026-12-14,
T-20-D1: por ahora no hay más usuarios que él). Se decide **antes de abrir Menairos a otros
usuarios**; opciones valoradas: MIT y Apache-2.0, con el aviso de copyright a nombre de `pdromer0`
(nada personal). El fichero `LICENSE` entra por PR, como cualquier otro cambio.

### ¿Cuándo valida el CI de un proyecto su especificación?

**Justificación:** la N3 de un proyecto generado con las plantillas de stack no ejecuta
`menairos spec validar`, porque necesitaría la CLI de Menairos instalada en el CI, fijada a una
versión publicada (decisión de Pedro, T-10), y un CI que la instalara desde `main` dejaría de ser
reproducible (decisión de Pedro, T-12). Desde la `v3.0.0` hay versiones publicadas (`v3.0.0` y
`v3.0.1`), pero falta decidir si compensa instalar la CLI en cada CI. Sigue abierta y se decide
**al especificar el piloto**.

### ¿Debe `spec publicar` cerrar los issues de Backlog que cubre una tarea?

**Justificación:** hoy una decisión `corregir` que entra como tarea del hito siguiente lo dice en el
título (`Corrige T-05-D1, #123`) y `/validar-spec` da las órdenes para cerrar el issue de Backlog, que
lanza Pedro (T-17, decisión suya). La alternativa es un campo `corrige:` en el YAML de tareas, con su
esquema, y que `spec publicar` comente y cierre el issue en la misma publicación (idempotente, con su
marca). Cuesta un cambio de esquema y una escritura nueva en GitHub. Se decide en el **H1**, según si
cerrar a mano molesta en el piloto.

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

### ¿Cuándo basta en `/validar-spec` con revisar el diff de los arreglos de la ronda 2?

**Justificación:** cada `/validar-spec` nueva revisa la especificación entera y siempre encuentra
algo, así que sin una regla de convergencia el ciclo no acaba (`proceso/lecciones.md`). En la 3.ª
validación del H1, Pedro usó la vía b′: una revisión independiente con `revisor-spec` solo del diff
de los arreglos de la ronda 2, en lugar de validar desde cero, porque la especificación convergía
(«Decisiones de Pedro» de `specs/hito-1.md`). Falta formalizar en `/validar-spec` cuándo vale esa
vía (cuántos bloqueantes, si derivan de los arreglos) y cómo se registra. Se relaciona con la idea
«Especificación automática con un agente decisor» (Project de Claude, `menairos/ideas.md`). Se
decide **antes de especificar el piloto**.

## Cierre del hito y ajustes (lo que dejó T-20)

### ¿Es demasiado agresivo bajar los topes entre un 70 % y un 90 % con solo 5 sesiones?

**Justificación:** las reglas de R-21 (T-19) bajan un umbral de `guardarrailes` cuando hay 5 sesiones
con datos o más (`MIN_DOWN`), con un margen del 20 % sobre lo observado. En la demo del H1, con
sesiones del tamaño de un mini-hito, el informe propuso `max_turnos.implementacion` 100 → 82 (A1, un
18 % menos), `max_turnos.revision` → 15 (A2), `timeout_min.implementacion` 90 → 6 (A3, un 93 % menos)
y `timeout_min.revision` → 4 (A4). Pedro aceptó A1 y rechazó A2 a A4: con cinco datos pequeños, un tope
de 6 minutos puede cortar la siguiente tarea normal. Se decide con **el primer hito real con ajustes a
la baja**.

### ¿Debe `cierre` avisar si la versión instalada del paquete del proyecto no cuadra con la del informe?

**Justificación:** `cierre` compara `pyproject.toml` y los `plugin.json` del commit con la etiqueta,
pero no la versión que tiene instalada el entorno (`importlib.metadata`), que solo cambia con
`uv sync`. T-19 lo dejó para T-20; en la demo se decidió no tocar el código (T-20-D6) y lo cubre una
línea de la lista de comprobaciones previa a `--aprobar` del manual. Se decide con **el primer hito
del piloto**.

### ¿Debe la tarea del N.1 enlazar también la sección de la tarea original?

**Justificación:** la tarea del N.1 solo enlaza `#validación-funcional` y su criterio es que pase la
comprobación (`closing_n1.py`): un test cualquiera bastaría si la comprobación no fuera concreta.
Enlazar la sección de origen pide un marcador nuevo en el formato de la ✅ y una regla de validación
nueva (T-20-D7). Se decide cuando **una comprobación fallida de un hito real se arregle con un test
ajeno al sembrado**. En la demo, la revisión del PR de cierre marcó el hueco («podría cumplir el
criterio editando `aceptacion/test_agrupar.py`»), pero la sesión de T-08 implementó `agrupar` y dejó
la comprobación intacta; con una comprobación concreta, el hueco no se materializó.

### ¿Debe `entorno --comprobar` verificar que la App tiene el permiso «Actions» en escritura?

**Justificación:** desde T-20 el «Request changes» del PR de cierre crea su `workflow_dispatch` con un
token de la App con `actions: write` (T-20-D10 y D11). Sin ese permiso aceptado en la instalación, el
job `pedir` falla al crear el token. `--comprobar` no puede leerlo: pide un JWT de la App, no el token
de Pedro. Se decide cuando **un proyecto falle por este permiso**, o con el primer hito del piloto.

### ¿Debe el publicador escribir las líneas de Métricas del PR, en vez de la sesión?

**Justificación:** en la demo, el informe de cierre salió con «sin dato» o «ilegible» en el plan
aprobado de T-02 y T-04 y en la N3 de T-03: la sesión escribe esas tres líneas a mano y a veces las
omite, las dice con otro texto o las aproxima. Lo que el publicador ya conoce (la hora de arranque de
la sesión y de apertura del PR) lo podría escribir él. Se decide con **el primer hito real cuyas
métricas salgan incompletas**.

## Producto

### ¿Cuál es el producto piloto?

**Justificación:** Pedro lo elegirá más adelante; se necesita antes del paso 3 de la secuencia del
punto 20 (piloto, hito 0), es decir, después de los hitos 0 y 1 de Menairos. Debe cumplir las
características del punto 20: útil para Pedro, pequeño, Python + uv, sin Docker en su hito 1, sin
datos personales y con algo de criterio de producto.

### ¿Cuántos elementos debe tener el inventario de un MVP?

**Justificación:** `inventario-mvp` no tiene tope: en la prueba real de T-16, un MVP de 3 ficheros dio
26 elementos (8 de ellos riesgos, varios repetidos de Calidad), y Pedro tendría que decidirlos uno a
uno (E14). Un tope por sección, o agrupar lo trivial, solo se puede ajustar con un MVP real: se decide
en el **piloto** (punto 20), con el inventario de su MVP delante. Hasta entonces el agente lista todo.
*Origen:* revisión de T-16, decisión de Pedro.

## Supuestos

Lo que se da por cierto para trabajar y se revisará si deja de serlo:

- Las suscripciones siguen siendo Claude Max y Codex Pro, sin API keys de pago por uso.
- Los repos de Menairos y del piloto son públicos (GitHub Free no aplica rulesets a los privados).
- El portátil de trabajo sigue siendo Windows con WSL2.
- Las funciones en vista previa (tareas programadas de Claude Code, Agent Teams) no son la opción
  por defecto de nada.
