# Menairos — preguntas abiertas y supuestos

> **Estado:** v1 (2026-11-25); añadida la licencia al preparar T-01.
> Formato (lo comprueba `menairos spec validar`, E11): cada punto abierto es un encabezado `###` y
> lleva una línea **Justificación:** que dice por qué sigue abierto y dónde se cierra. Cuando un
> punto se resuelve, se borra de aquí y su resultado va al anexo de la tarea y, si es una decisión,
> a un ADR.

## Verificaciones del hito 0

### ¿Se instala el plugin en `claude-code-action`?

**Justificación:** igual que la anterior, pero en GitHub Actions; necesita un workflow mínimo. Se
cierra en **T-26**. Si no, el plan B de `diseno.md` 2.1 (probado en T-04).

### ¿Sirve el token OAuth de Max para sesiones largas en `claude-code-action`?

**Justificación:** el modo automático del H1 depende de ello y no hay forma de saberlo sin una
sesión de 20 a 30 minutos de verdad. Se cierra en **T-26**. Si no sirve, el H1 usa las tareas
programadas de Claude Code o la ejecución en local (`diseno.md` §8).

### ¿Expone `claude-code-action` el consumo de cada sesión?

**Justificación:** los presupuestos de tokens del punto 17 dependen de poder leerlo. Se cierra en
**T-26**. Si no, los presupuestos se quedan en sesiones y tiempo.

### ¿Puede la revisión de Codex funcionar como check bloqueante?

**Justificación:** la revisión de Codex en GitHub se publica como comentario, no como check; hay
que probar si un workflow puede convertirla. Se cierra en **T-26**. Mientras tanto, el revisor
bloqueante es Claude y Codex es segunda opinión (punto 14).

### ¿Se pueden crear etiquetas y Releases con el token de una GitHub App?

**Justificación:** con el método v2, la nube daba 403 al crear Releases; con el token de la App puede ser
distinto. Se cierra en **T-26**. Si no, `menairos cierre --aprobar` deja la orden para lanzarla en
local (6.3).

### ¿Cuál es el id de la App `menairos-agente`?

**Justificación:** `menairos contexto` (T-19) reconoce a la App por su login,
`menairos-agente[bot]`, y su tipo, `Bot`. Al hacer T-19, la API no la encontraba, así que falta
comprobar los dos en un comentario real. Pedro la registra ya para reservar el nombre. Además, **el
filtro debe comprobar también el id de la App** (`performed_via_github_app` o el id del usuario
bot), no solo el login y el tipo (decisión de Pedro, T-19). Se cierra en **T-26**, que añade esa
comprobación a `is_trusted` con su test.

### ¿Qué destinos de red necesita el job del agente?

**Justificación:** la lista de destinos permitidos contra la exfiltración (punto 18) solo se puede
hacer observando un job real. Se cierra en **T-26**, con una herramienta de control de salida en
modo solo registro.

### ¿Cabe una N3 en el tiempo máximo de Codex, y qué hace el script con un `proyecto.repo` entre comillas?

**Justificación:** en **Codex no se encontró en la documentación cómo ampliar el tiempo máximo** de
los comandos: hay que ver si cabe una N3, y eso no se ve desde una sesión de Claude. El script
tampoco reconoce el clon si `proyecto.repo` va entre comillas simples: avisa y deja `uv sync` para la
sesión. Además, `menairos contexto` ve la nube de Codex y las de Actions como sesión local
(`CLAUDE_CODE_REMOTE` solo está en la de Claude): lo de Actions se mira en el H1. Lo de Claude Code
está comprobado (anexo de T-22, «Pruebas de hecho cuando»). Se cierra con la primera tarea con
Codex en la nube.

### ¿Qué responde GitHub en un repo privado sin plan de pago y en uno vacío?

**Justificación:** T-12 sigue la documentación y lo prueba con el doble, porque no hay un repo así.
En uno privado falta ver los 403 del ruleset y de CodeQL, el 422 del escaneo de secretos («not
available») y si el auto-merge da un error o no se guarda; en uno vacío, si la lista de ramas es
`[]` o un 409. Lo del repo vacío se cierra en **T-27**, si crea uno; lo del privado, con el primer
proyecto privado.

### ¿Qué repo usa la prueba de punta a punta?

**Justificación:** desde T-12, la rama `main` de `pdromer0/menairos-prueba` está protegida: los
commits de `/crear-spec` no pueden subirse a ella directamente y tendrían que ir por un PR. Con un
repo nuevo, T-27 sería además la primera creación real con `menairos entorno github`, que T-12 solo
probó con el doble; habría que cambiar 6.4, la demo y el criterio de T-27. Lo decide Pedro antes de
**T-27**. **Candidato (T-14, 2026-11-30):** `pdromer0/menairos-demo`, público y desechable, creado en
la prueba real de `/preparar-entorno` con `menairos entorno github` (repo, `main` y los ajustes, con
la primera creación real). En un repo nuevo, la especificación de `/crear-spec` ya está en `main`
antes de crearlo, así que el ruleset no estorba. Lo borra Pedro a mano si no se usa.

### ¿Funciona en real la revisión de la especificación con Codex?

**Justificación:** `menairos spec revision codex` (T-18) usa opciones verificadas en
`codex exec --help` (codex-cli 0.166.0) y en la documentación oficial, pero **solo se ha probado con
un doble**: no se ha lanzado ninguna revisión real (decisión de Pedro, T-18). La documentación no
dice qué bloquea exactamente `--sandbox read-only` ni con qué código sale un fallo (sin cuota, sin
sesión). `revisores.spec` sigue siendo `codex` por defecto: si falla, la orden lo dice y ofrece
Claude. Además, «el revisor recibe solo los documentos» no está garantizado: la documentación dice
que Codex lee los `AGENTS.md` del proyecto y el global, no documenta cómo desactivarlo
(`project_doc_max_bytes` solo fija un tope) y `--ignore-user-config` se refiere a `config.toml`; y no
se ha comprobado si el subagente `revisor-spec` recibe el `CLAUDE.md` del proyecto. Un proyecto
nuevo no tiene esos ficheros antes de `/preparar-entorno`. Se cierra con la primera revisión real con
Codex (como tarde en el **piloto**), comprobando que el informe cumple el formato, que `read-only`
funciona en WSL2 y qué instrucciones del proyecto recibe cada revisor.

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

### ¿Quién avisa de que el resumen de la fase 8 se ha quedado atrás?

**Justificación:** en la prueba real de T-18, al aplicar un hallazgo de `/validar-spec`, T-01 pasó a
crítica en `hito-1.tareas.yaml`, pero el resumen de la fase 8 en `.menairos/estado-spec.toml` siguió
diciendo «cuatro tareas no críticas». La skill no edita ese fichero, y así debe seguir; `spec validar`
no compara los resúmenes con los documentos, y `/crear-spec` los lee al reanudar. Los hallazgos
tocan también otros documentos, así que puede pasar con el resumen de otra fase. Opciones: que
`menairos spec aprobar` avise si el YAML cambió tras cerrar la fase 8 (el estado no guarda fecha ni
huella al cerrar una fase, así que habría que anotar algo), o que el informe de la revisión lo marque.
Se decide en **T-17**, que lee ese estado con `--siguiente`, o después del hito 0 (decisión de Pedro,
revisión del PR de T-18).

### ¿Deben ir los scripts del contrato en un macOS de serie?

**Justificación:** `scripts/n1.sh`, `n2.sh` y `n3.sh` (y sus partes) necesitan bash 4 y el
`realpath` de GNU; un macOS de serie trae bash 3.2 y el `realpath` de BSD, así que no van ahí. El
entorno de trabajo es WSL2 o Linux (ver «Supuestos»), y la capa local de `menairos entorno` no lo
comprueba. Se decide cuando un proyecto lo necesite: o se reescriben en POSIX `sh`, o la capa local
pide bash 4 y coreutils. *Origen:* revisión de T-10; anotado en T-11.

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
