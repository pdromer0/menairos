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

### ¿Qué versión de `gh` hay en las sesiones en la nube?

**Justificación:** el envoltorio de T-07 solo usa opciones de `gh api` que existen desde gh 1.0.0
(`--method`, `--include`, `--input` y `--header`, comprobado en el código fuente de `gh`), y en
WSL2 (2.103.3) y Actions (2.105.0) está verificado; en la nube no se pudo mirar desde la sesión
local. Se cierra cuando Pedro lance `gh --version` en una sesión en la nube, o en **T-22**, con la
primera tarea hecha allí.

### ¿Funciona el script de entorno en la nube?

**Justificación:** T-12 lo probó con programas falsos y sus órdenes, en local, pero no en la nube.
Falta ver que Python 3.14 se descarga con `releases.astral.sh` permitido (no está en los dominios
por defecto de Claude Code ni de Codex), que el script encuentra el clon y que la sesión de Claude
Code lee el tiempo máximo de `~/.claude/settings.json`. En **Codex no se encontró en la
documentación cómo ampliar el tiempo máximo**: hay que ver si cabe una N3. El script tampoco
reconoce el clon si `proyecto.repo` va entre comillas simples: avisa y deja `uv sync` para la
sesión. Se cierra cuando Pedro lo pruebe o en **T-22**, con la primera tarea en la nube.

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
**T-27**.

### ¿Qué opciones de `codex exec` dan solo lectura y salida a fichero?

**Justificación:** el revisor Codex de `/validar-spec` depende de ellas y no se dan por supuestas
de memoria. Se cierra en **T-18**. Si no hay una forma limpia, `revisores.spec` usa Claude por
defecto.

### ¿Se ve `CLAUDE_CODE_REMOTE` desde Bash en la nube?

**Justificación:** `menairos contexto` (T-19) detecta la nube con esa variable. La documentación
dice que está en el entorno de la VM de la sesión, pero sus ejemplos son de hooks y ninguno la lee
con la herramienta Bash, que es la que lanza la orden. Si no se viera, una tarea `donde: local` no
pararía en la nube. Además, la nube de Codex y Actions salen como sesión local; lo de Actions se
mira en el H1. Se cierra en **T-22**, con la primera tarea en la nube.

### ¿Funciona `/implementar` de punta a punta en una sesión en la nube?

**Justificación:** es el entorno por defecto de los modos manual y didáctico (punto 13) y combina
varias piezas (REST, rama del issue, script de entorno, N3 dentro del tiempo máximo). Se cierra en
**T-22**, con la primera tarea hecha en la nube.

## Repo de Menairos

### ¿Qué licencia lleva Menairos?

**Justificación:** el repo es público desde T-01, pero sin licencia nadie puede reutilizar ni
adaptar el plugin. Pedro lo decide antes de publicar `v3.0.0` (T-28); opciones valoradas: MIT y
Apache-2.0, con el aviso de copyright a nombre de `pdromer0` (nada personal). El fichero `LICENSE`
entra por PR, como cualquier otro cambio.

### ¿Qué versión lleva el plugin durante el desarrollo?

**Justificación:** con `version` fijada en `plugin.json`, un proyecto se queda en esa versión
hasta que cambie, así que durante `3.0.0.dev0` los cambios del plugin no llegan solos. Se decide
en **T-22**, cuando el plugin empiece a cambiar de verdad.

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

### ¿Respeta `uv tool install` el `uv.lock`?

**Justificación:** las dependencias del paquete (jsonschema y PyYAML) solo tienen cota inferior en
`pyproject.toml`. Si `uv tool install` no usa las versiones de `uv.lock`, una versión mayor nueva
de cualquiera de ellas podría romper la CLI instalada; en ese caso, se ponen cotas superiores a
jsonschema y PyYAML. Se verifica en **T-22**, cuando el plugin empiece a usar la CLI instalada.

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

## Supuestos

Lo que se da por cierto para trabajar y se revisará si deja de serlo:

- Las suscripciones siguen siendo Claude Max y Codex Pro, sin API keys de pago por uso.
- Los repos de Menairos y del piloto son públicos (GitHub Free no aplica rulesets a los privados).
- El portátil de trabajo sigue siendo Windows con WSL2.
- Las funciones en vista previa (tareas programadas de Claude Code, Agent Teams) no son la opción
  por defecto de nada.
