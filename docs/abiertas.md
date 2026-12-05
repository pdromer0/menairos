# Menairos — preguntas abiertas y supuestos

> **Estado:** v1 (2026-11-25); añadida la licencia al preparar T-01; puesta al día con T-26 en el
> parche 3.0.1.
> Formato (lo comprueba `menairos spec validar`, E11): cada punto abierto es un encabezado `###` y
> lleva una línea **Justificación:** que dice por qué sigue abierto y dónde se cierra. Cuando un
> punto se resuelve, se borra de aquí y su resultado va al anexo de la tarea y, si es una decisión,
> a un ADR.

## Verificaciones del hito 0

### ¿Comprueba `is_trusted` el id de la App `menairos-agente`?

**Justificación:** `menairos contexto` (T-19) reconoce a la App por su login,
`menairos-agente[bot]`, y su tipo, `Bot`, y **el filtro debe comprobar también el id de la App**
(`performed_via_github_app` o el id del usuario bot; decisión de Pedro, T-19). T-26 vio un
comentario real de la App (anexo): su usuario es `menairos-agente[bot]`, 362780672, tipo `Bot`, y
`performed_via_github_app.id` es la App, 5980951. Faltan el código y su test, que van en una tarea
aparte (decisión de Pedro, T-26), aún sin crear: se decide cuál antes de **T-28**.

### ¿Cabe una N3 en el tiempo máximo de Codex, y qué hace el script con un `proyecto.repo` entre comillas?

**Justificación:** en **Codex no se encontró en la documentación cómo ampliar el tiempo máximo** de
los comandos: hay que ver si cabe una N3, y eso no se ve desde una sesión de Claude. El script
tampoco reconoce el clon si `proyecto.repo` va entre comillas simples: avisa y deja `uv sync` para la
sesión. Además, `menairos contexto` ve la nube de Codex y las de Actions como sesión local
(`CLAUDE_CODE_REMOTE` solo está en la de Claude): lo de Actions se mira en el H1. Lo de Claude Code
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
revisaba antes de `/preparar-entorno`. Se cierra con la primera revisión de la especificación de un
hito siguiente (`/crear-spec --siguiente`), como tarde en el **piloto**.

## Actions y Codex (lo que dejó T-26 para el H1)

### ¿Qué se hace con los destinos de red que falten antes de pasar `harden-runner` a `block`?

**Justificación:** T-26 dejó la lista observada del job del agente (`diseno.md`, «Entornos»), y no es
exhaustiva: el monitor de `harden-runner` avisó de huecos en las tres ejecuciones (6, 7 y 7), los
nombres del runner llevan región y número, y hubo una IP sin nombre. `harden-runner` viene en `block`
por defecto (leído): antes de bloquear hay que decidir si lo que falte se permite por patrón o se
sigue en `audit`. Tampoco se probó qué pasa si se bloquea la telemetría de Claude Code
(`http-intake.logs.us5.datadoghq.com`). Se decide en el **H1**, con el orquestador funcionando.

### ¿Puede exigirse Codex como check obligatorio?

**Justificación:** T-26 vio a Codex como check (`failure` con un hallazgo, `success` con «Didn't find
any major issues»), pero la señal limpia es una frase y no un contrato: si cambia, el check se queda
en rojo; mientras revisa, queda en `failure` (para uno obligatorio, mejor pendiente); no se probó
como obligatorio en el ruleset ni que atienda un `@codex review` escrito por la App; y `codex-review`
sale como de GitHub Actions, de modo que cualquier workflow con `checks: write` podría crear uno con
ese nombre (crearlo con la App permitiría exigir su origen). Se decide en el **H1**, al montar
`revisar`; si no sirve, Claude es el revisor bloqueante y Codex, la segunda opinión.

### ¿Cómo llega el plugin a Actions de forma fiable y con qué token en el remoto?

**Justificación:** en Actions funciona con `plugin_marketplaces` y `plugins` (T-26), pero la entrada
del marketplace no admite una referencia, así que la versión sale de la rama por defecto y no se fija
a `v<versión>` como en local y en la nube; y una sesión sin el plugin acaba en verde, por lo que el
orquestador tiene que mirar el `init` del `execution_file`. Sin probar: los hooks y `CLAUDE_CODE_REMOTE`
dentro de Actions, y sesiones de más de 24 minutos o dos a la vez. Además, según el código de la acción
(leído, no probado), el token se queda en los argumentos de `git` y en `.git/config`: con un token de
escritura, como el del H1, es lo primero a resolver. Se cierra en el **H1**.

## Repo de Menairos

### ¿Qué licencia lleva Menairos?

**Justificación:** el repo es público desde T-01, pero sin licencia nadie puede reutilizar ni
adaptar el plugin. Pedro lo decide antes de publicar `v3.0.0` (T-28); opciones valoradas: MIT y
Apache-2.0, con el aviso de copyright a nombre de `pdromer0` (nada personal). El fichero `LICENSE`
entra por PR, como cualquier otro cambio.

### ¿Sirven los plugins de la cuenta de claude.ai para distribuir Menairos?

**Justificación:** en T-04 se vio que los plugins sincronizados desde claude.ai llegan a las
sesiones en la nube. Sería una vía sin script de entorno, pero con una sola versión para todos los
proyectos y subida a mano. No hace falta mientras funcione el script de entorno; se revisa al
cerrar el H0 (T-28).

### ¿Cuándo valida el CI de un proyecto su especificación?

**Justificación:** la N3 de un proyecto generado con las plantillas de stack no ejecuta
`menairos spec validar`, porque necesitaría la CLI de Menairos instalada en el CI, fijada a una
versión publicada, y todavía no hay ninguna (decisión de Pedro, T-10). Con una versión previa, el
script de la nube la instala desde `main`, y un CI así dejaría de ser reproducible (decisión de
Pedro, T-12). Se cierra en **T-28**, con `v3.0.0`.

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
