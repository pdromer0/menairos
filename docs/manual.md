# Menairos v3.2.1 — manual de usuario

## Qué es Menairos

Menairos lleva un proyecto de software de la idea a una versión publicada con agentes de IA (Claude Code, y Codex como revisor). Tú decides el producto, apruebas los planes y validas lo que se entrega. Los agentes especifican contigo, implementan y revisan. Es la v3 del método: continúa el método v2 y lo convierte en un plugin de Claude Code más una CLI en Python.

**Qué hace la v3.2.0** (lo que cambia respecto a cada versión está en `docs/versiones.md`):

- **Especificar** un proyecto nuevo por fases, conversando contigo, o a partir de una demo que ya existe (modo MVP).
- **Validar** la especificación con reglas sin modelo y en un bucle (desde la v3.2.0): un revisor de contexto limpio (Claude o Codex) encuentra, un solucionador arregla lo que no es tuyo y a ti te llega un único informe que respondes en bloque. Después se publica en GitHub como milestone, issues y dependencias.
- **Preparar el entorno:** tu máquina, el repo con sus plantillas, GitHub protegido y el entorno de las sesiones en la nube.
- **Implementar** cada tarea de la rama al PR, en local o en la nube, en modo **manual** (apruebas el plan y fusionas tú) o **didáctico** (lo mismo, explicándote los conceptos).
- **Cerrar el hito** con su informe, tu revisión, la etiqueta de versión y la Release; y **especificar el siguiente** a partir de ese informe.
- **Proyectos web** (desde la v3.2.0): front en TypeScript y back en Python en el mismo repo, con comprobación en navegador y capturas en el cierre.
- **Modo automático** (desde la v3.1.0, en GitHub Actions): un orquestador que lanza las tareas solo, revisores que bloquean el PR y fusión por política. Tú respondes a los escalados, apruebas las críticas y lanzas `--aprobar` del cierre.

**Qué no hace todavía:** el primer uso real del modo automático es el piloto; la v3.1.0 y la v3.2.0 se probaron enteras en repos de demo con un hito sintético de cuatro tareas (las actas de la v3.2.0, en `docs/specs/hito-2/actas/`). Los servicios con Docker no entraron, y el diseño de la interfaz de un proyecto web queda para el piloto web.

**Para quién:** una persona que lleva sus propios proyectos en GitHub (cuenta personal), trabaja en WSL2 y usa Claude Code con una suscripción Max. Equipos de varias personas, proyectos fuera de GitHub y despliegue a producción quedan fuera por ahora.

## Instalación

Menairos son dos piezas que van siempre en la misma versión: la **CLI** `menairos` (Python, sin modelo) y el **plugin** de Claude Code (las skills, los subagentes y los hooks).

**Requisitos**, los que comprueba `menairos entorno local`:

| Herramienta | Versión mínima | Para qué |
| --- | --- | --- |
| WSL2 (Ubuntu) | — | Todo corre en Linux; los repos en `~/proyectos/`, nunca en `/mnt/c` |
| git | 2.43.0 | Repos locales |
| gh | 2.103.3, con sesión abierta (`gh auth login`) | Toda la conversación con GitHub, solo por REST |
| Claude Code | 2.1.326 | Las sesiones de trabajo |
| uv | 0.13.10 | Instala la CLI y gestiona Python 3.14 |
| Codex | Opcional, sin versión mínima (se probó con 0.166.0) | Revisor de la especificación |

**Instalar** (en una terminal de WSL2):

```bash
uv tool install git+https://github.com/pdromer0/menairos@v3.2.1
claude plugin marketplace add "pdromer0/menairos#v3.2.1"
claude plugin install menairos@menairos --scope user
```

En un proyecto preparado con `/preparar-entorno`, su `.claude/settings.json` ya declara el marketplace y activa el plugin: Claude Code lo ofrece al abrir la carpeta.

**Comprobar:** `menairos --version` y, dentro de Claude Code, escribir `/menairos:` y ver la lista de skills.

**Actualizar** a una versión nueva, con el marketplace fijado a una versión (`#vX.Y.Z`, como al instalar):

```bash
uv tool install --reinstall git+https://github.com/pdromer0/menairos@v<versión>
claude plugin marketplace remove menairos
claude plugin marketplace add "pdromer0/menairos#v<versión>"
claude plugin install menairos@menairos --scope user
```

Después, abre una sesión nueva. Con el marketplace fijado no basta con actualizar: `claude plugin marketplace update menairos` lo refresca en la misma referencia, y `claude plugin update menairos@menairos` responde que ya está en la última. Tampoco se puede añadir otra vez con la referencia nueva (falla porque «its source doesn't match its extraKnownMarketplaces entry»), y cambiar a mano la referencia en `~/.claude/settings.json` deja el marketplace sin encontrar. `marketplace remove` desinstala el plugin de ese marketplace, así que va siempre seguido de `add` e `install`. Comprobado con Claude Code 2.1.332, de la v3.0.0 a la v3.0.1, en una configuración de usuario de prueba (T-01 del H1, 2026-12-05). Sin comprobar: si `remove` quita también las instalaciones de proyecto que vienen del mismo marketplace, y cómo pasa de versión un proyecto preparado con `/preparar-entorno` (su `.claude/settings.json` fija la referencia).

Desde la v3.0.0, el plugin lleva su versión en `plugin.json`: con un marketplace sin fijar, Claude Code solo lo actualiza cuando esa versión sube, también con un parche como la v3.0.1.

**Los proyectos ya generados** (con una versión anterior) no reciben solos lo nuevo de la v3.0.1: sus `.claude/settings.json` y `AGENTS.md` siguen como estaban, con `Bash(git push *)` como regla de push y sin las reglas `deny` nuevas (tampoco las de la v3.1.1, que impiden a una sesión local poner o quitar `aprobado-pedro` y `necesita-pedro` con `gh pr edit`, `gh issue edit` o `gh api`: no es una frontera de seguridad, y se deniega de más un `gh pr edit --body` que lleve la bandera y el nombre). `menairos entorno --comprobar` los lista en `cambiados_por_el_proyecto`, y `menairos entorno repo` nunca sobrescribe un fichero: copia tú a mano lo que quieras tomar. Las reglas de la v3.0.1 son las de [`.claude/settings.json`](https://github.com/pdromer0/menairos/blob/v3.0.1/.claude/settings.json) (sus `deny` y sus reglas `git push` de `allow` son las de la plantilla `base`), y el ciclo, el de su `AGENTS.md`.

**La nube** (sesiones en claude.ai/code), por proyecto. Lo guía `/preparar-entorno` como pasos manuales:

1. Dar acceso al repo a la app de Claude para GitHub. Sin él, la sesión da 403 al hacer push y al poner etiquetas.
2. Crear un entorno con `scripts/entorno-nube.sh` como «Setup script», **añadiendo tú la segunda línea** `export MENAIROS_NUBE=claude`.
3. En «Network access», «Custom», con la lista por defecto y `releases.astral.sh`.
4. Comprobar en una sesión nueva que responden `menairos --version`, `gh --version`, que `echo $BASH_DEFAULT_TIMEOUT_MS` da 900000 y que `scripts/n3.sh` termina.

En un proyecto web, el script también instala las dependencias de Node con `npm ci`, desde `package-lock.json` y sin los scripts de los paquetes; si falla (por ejemplo, porque el Node de la nube no es el de `.node-version`), lo avisa y sigue. Los navegadores de los tests no los instala: en la nube están sin verificar.

**La App `menairos-agente`** (GitHub App propia) se crea una vez por cuenta y se usa en el modo automático: con su token escriben `revision`, `politica`, el publicador, el orquestador, el seguimiento y el repaso. Sus permisos de repositorio son `contents`, `issues`, `pull_requests` y `checks` en escritura y, para que tu «Request changes» del PR de cierre lance la corrección, **`actions` en escritura** (la App puede entonces lanzar cualquier workflow de los repos donde está instalada; al subir el permiso, hay que aceptarlo en la instalación). Cada repo automático necesita, además de tener la App instalada:

```bash
gh secret set MENAIROS_APP_PRIVATE_KEY --repo DUENO/REPO < clave-privada.pem
gh variable set MENAIROS_APP_CLIENT_ID --repo DUENO/REPO --body "CLIENT_ID_DE_LA_APP"
claude setup-token        # genera un token de larga duración con tu suscripción
gh secret set CLAUDE_CODE_OAUTH_TOKEN --repo DUENO/REPO    # pega el token cuando lo pida
```

Comprueba que están con `gh api --method GET repos/DUENO/REPO/actions/secrets --jq '.secrets[].name'` y `…/actions/variables`. Si el token de Claude caduca, la sesión muere en segundos (ver «Solución de problemas»).

## El flujo de trabajo

Un proyecto avanza por hitos, y cada hito recorre el mismo ciclo. `/preparar-entorno` solo hace falta la primera vez; después, cada hito empieza en `/crear-spec --siguiente` y vuelve a pasar por `/validar-spec`.

```mermaid
flowchart TD
    A["1 · Especificar<br/>/crear-spec<br/>(--siguiente desde el 2.º hito)"] --> B["2 · Validar<br/>/validar-spec"]
    B --> C["3 · Aprobar<br/>y publicar si el repo ya existe"]
    C -->|"primer hito"| D["4 · Preparar el entorno<br/>/preparar-entorno<br/>(publica la especificación)"]
    C -->|"hitos siguientes"| E
    D --> E["5 · Implementar una tarea<br/>/implementar N"]
    E --> F["6 · Fusionar el PR<br/>siempre tú"]
    F --> G["7 · Sincronizar<br/>/sincronizar"]
    G -->|"quedan tareas"| E
    G -->|"hito completo"| H["8 · Cerrar el hito<br/>/cerrar-hito N"]
    H -->|"el hito siguiente"| A
```

Las puertas son siempre tuyas: el producto en `/crear-spec`, el OK de la especificación, cada escritura en GitHub, cada plan, cada fusión y la revisión del cierre. Los agentes nunca fusionan ni publican una versión sin tu confirmación.

| Paso | Lo haces tú | Lo hace el agente | Lo hace la CLI, sin modelo |
| --- | --- | --- | --- |
| Especificar | Contestas y decides el producto y el stack | Conduce la conversación y redacta | Cierra y comprueba cada fase |
| Validar | Decides cada hallazgo y das el OK | El revisor de contexto limpio | Capa 1, aprobar y publicar |
| Preparar | Pasos manuales y permisos | Resuelve contigo los conflictos | Las cinco capas y `--comprobar` |
| Implementar | Apruebas el plan; a veces, el push | Plan, código, tests, revisión, PR | Contexto, hooks, N1–N3 |
| Fusionar | Siempre tú, con la orden encadenada | — | `sincronizar` |
| Cerrar | Veredictos, 👁, versión y `--aprobar` | Prepara el PR de cierre | Informe, ✅ y cierre |

## Los comandos

Son skills del plugin: se escriben dentro de Claude Code como `/menairos:<comando>`. Una sesión no puede lanzar una skill por su cuenta; siempre la escribes tú.

### /crear-spec

- **Para qué:** de una idea a los documentos de la especificación: `producto.md`, `diseno.md`, `hitos.md`, `specs/hito-1.md` y sus tareas en YAML, los ADR y `abiertas.md`.
- **Cuándo:** al empezar un proyecto. Con `--mvp RUTA`, a partir de una demo que ya existe. Con `--siguiente`, al cerrar un hito.
- **Qué te pide:** que contestes por fases, con preguntas cerradas: (1) visión, (2) usuarios y casos de uso, (3) alcance y restricciones, (4) stack y coste, (5) arquitectura y datos, (6) entornos y modo, (7) hitos, (8) el primer hito y sus tareas. En el stack te da opciones con pros y contras, consultadas en internet (cada opción del ADR lleva su enlace, la fecha de consulta y su compatibilidad con la versión del lenguaje; sin red, lo dice y no da versiones de memoria); decides tú.
- **Qué esperar:** un commit por fase cerrada. Cada cierre lo comprueba la CLI (secciones con contenido, ADR del stack, `menairos.toml` válido). Reabrir una fase marca «a revisar» las que dependen de ella. Se retoma tras un `/clear` si abres la sesión **dentro** de la carpeta del proyecto (`claude --continue` retoma la última conversación de la carpeta desde la que lo lances): la skill lo comprueba y, si abriste la sesión en otra carpeta, te dice dónde está el proyecto. Un `cd` dentro de la sesión no sirve.
- **Proyectos web:** si el stack lleva `typescript-node`, además te pide el framework (parte del que recomienda la plantilla, React 19 con React Router 8 en modo SPA; apartarse de él pide un ADR con tu motivo), el contrato de la API entre front y back y el aspecto (en `diseno.md`), y las pantallas, los flujos y una tabla de estados por página con formulario o carga de datos (en `hito-N.md`). Con un stack sin web no pregunta nada de esto.
- **`--mvp`:** fase 0 que pasa gitleaks por toda la historia de la demo y un inventario de lo que hay. Con claves en la historia, no deja publicar el repo en abierto.
- **`--siguiente`:** lee el informe del hito cerrado, avisa de los fallos `[!]`, te ofrece cada decisión «corregir» (entra como tarea o se queda en Backlog) y solo recorre las fases 7 y 8, salvo que el cierre pida reabrir la 4, la 5 o la 6. Compara además el hito nuevo con `producto.md`: si contradice algo escrito (por ejemplo, algo que el producto excluye) o añade usuarios o casos de uso, te propone reabrir la 1, la 2 o la 3. Reabrirlas es siempre con tu OK, y con los cambios como diff, reabrir una fase no reabre las siguientes que el diff no toca: si hacen falta, te las propone todas a la vez. Si el hito añade la web a un proyecto que no la tiene, reabre la 4 y la 5 y te pregunta el framework, el contrato y el aspecto como en un proyecto nuevo.

### /validar-spec

- **Para qué:** revisar la especificación antes de publicarla.
- **Qué esperar:** primero la capa 1, sin tokens (`menairos spec validar`). Si falla, no llama a ningún modelo. Después, la capa 2: un revisor con contexto limpio (Codex por defecto, o el subagente de Claude) escribe `docs/specs/revision-hito-N.md` con bloqueantes, mejoras, preguntas y una predicción de paradas. Dos rondas como mucho. Si la ronda 2 deja 3 bloqueantes o menos, ninguno cambia el alcance ni contradice una decisión tuya y das tu OK, no hace falta volver a `/crear-spec`: los arreglos van en un commit propio, un revisor de contexto limpio mira solo ese diff, una vez, y los bloqueantes no pasan a «resuelto» hasta que sale limpio (si encuentra otro, sí se vuelve a `/crear-spec`). El uso de esta vía queda en «Decisiones de Pedro».
- **Qué te pide:** decidir cada hallazgo (aplicar, en parte, descartar) y dar el OK final. Cada parada que predice el revisor es una pregunta para ti, y tu respuesta queda en «Decisiones de Pedro». Con un bloqueante o una parada abiertos no se puede publicar (E15).
- **Al terminar:** `spec aprobar` y, si el repo ya existe, la publicación: milestone, issues, dependencias «blocked by» y etiquetas. Sin repo, la publica `/preparar-entorno`.

### /preparar-entorno

- **Para qué:** dejar el proyecto listo para trabajar, en cinco capas: local, repo, GitHub, nube y Actions.
- **Qué esperar:** comprueba tu máquina (en web, el Node de `.node-version`); escribe las plantillas del stack sin sobrescribir nunca un fichero (los ejemplos, como los de `web/` en `typescript-node`, solo al crear: después son tuyos y puedes borrarlos, con tus tests en su lugar, porque la N3 los pide; con tu propio `package.json`, no escribe el `package-lock.json` de la plantilla y te da la orden de npm que lo crea); en web, instala las dependencias sin los scripts de los paquetes y el navegador de los tests (lo que pide `sudo` no lo lanza: te da la orden); crea el repo en GitHub y lo protege (ruleset de `main`, solo squash, CodeQL, escaneo de secretos); publica la especificación aprobada y abre el PR que la marca como publicada (lo fusionas tú); genera el script de la nube y los workflows finos de Actions (fijados al commit de la etiqueta de la versión de `menairos.toml`), y seis comprobaciones deliberadas (una clave falsa, un error de formato, uno de tipos y un test que falla tienen que hacer saltar su barrera, y con `typescript-node` también uno de lint, uno del build y un test de navegador; las otras dos se leen de GitHub: que `ci` es un check obligatorio y que el ruleset rechaza el push a `main`).
- **Qué te pide:** permiso antes de cada escritura en GitHub (el de publicar incluye el PR de la marca); resolver cada conflicto con un fichero tuyo, uno a uno; y unos pasos manuales (unos 15 minutos) que la API no deja hacer. Al final, `--comprobar` tiene que salir en verde.

### /implementar N

- **Para qué:** una tarea (el issue N) de la rama al PR.
- **Qué esperar:** lee el issue con `menairos contexto N` (solo lo que la tarea necesita), pone `en-curso` y trabaja en la rama del YAML. Hace un plan de 8 apartados; en las tareas críticas lo revisa antes el subagente `revisor-plan`. Después implementa con un commit por paso y su N1, aplica versiones incorrectas para ver que los tests las cazan, pasa `/code-review` y una sola N3, escribe su anexo y el fichero de decisiones, y abre el PR con `Closes #N` y sus métricas. Al acabar mira que no queden ficheros sin seguimiento: si hay alguno, te lo dice y te pregunta, no lo borra.
- **El anexo:** desde la 3.2.0, cada tarea escribe el suyo en su fichero, `docs/specs/hito-N/anexo/T-XX.md`, para que las tareas en paralelo no choquen. Un hito que ya tiene entradas en `hito-N.md` sigue ahí hasta cerrarse. La ruta la da `menairos contexto` (`tarea.anexo`), y el informe de cierre lee los dos sitios.
- **Qué te pide:** aprobar el plan (en las críticas, mejor tras revisarlo con calma; aprobarlo incluye el permiso para el push de la rama) y las decisiones que no estén claras. La rama y la etiqueta `en-curso` se crean en órdenes separadas, y el push sale **solo** en su llamada: lo permite una regla estrecha del `.claude/settings.json` del proyecto. Si aun así el modo auto lo bloquea (por ejemplo, en un proyecto anterior a la v3.0.1), la skill te da la orden para que la lances tú con `!`. Nunca fusiona.
- **Modos:** `--modo didactico` explica los conceptos antes de implementar. En la nube funciona igual, con el entorno preparado.

### /revisar N

- **Para qué:** revisar en GitHub Actions el PR de una tarea abierto por la App. **No la escribes
  tú:** la lanza el workflow fino `revisar`, con cada PR de la App abierto o actualizado.
- **Qué esperar:** una puerta sin modelo decide si hace falta revisión. No la hay si la cabeza ya
  tiene el check `revision` o si la actualización solo trajo `main`, sin cambios propios.
  - **La sesión:** trabaja sobre `main`, con un perfil de solo lectura y sin red, y lee el PR solo
    por git. Lanza el subagente `revisor-pr`, que trata todo el PR como datos: un texto que intente
    dirigir su revisión es un hallazgo y pide cambios.
  - **Lo que publica la App:** un comentario de revisión, con las decisiones que conviene que
    mires, y el check `revision` en la cabeza revisada. El check es `success` o `failure`; en el PR
    de cierre, `neutral`. Si la cabeza cambió mientras tanto, no publica ni check ni comentario.
- **Qué te pide:** nada. Las decisiones que marca el revisor salen en el informe del hito con su
  veredicto pendiente.

### El check `politica`

- **Para qué:** decidir qué PR de la App necesita tu aprobación antes de fusionarse. No es una
  skill: lo calcula el workflow fino `politica`, sin modelo, con cada cabeza nueva del PR y cada vez
  que pones o quitas `aprobado-pedro`.
- **Qué esperar:** retiene el PR (check `failure` de la App) y te lo asigna si:
  - es el PR de cierre (siempre);
  - su tarea es crítica;
  - toca una ruta de `autonomia.rutas_protegidas`;
  - añade una dependencia nueva (de Python, de los hooks o, con `typescript-node`, de npm: también si
    solo cambia `package-lock.json`), o no se pueden leer sus ficheros de dependencias;
  - con `typescript-node`, cambia lo que se ejecuta o cómo instala npm, aunque `[autonomia]` diga otra
    cosa: `.npmrc`, `.node-version` (y `.nvmrc`, `.tool-versions` o `mise.toml`), `npm-shrinkwrap.json`,
    `node_modules/`, las capturas del cierre, o los `scripts` y la configuración de npm en `package.json`
    (`overrides`, `workspaces`, `engines`, `volta`…), también si se quitan.
    Sin `package-lock.json` en la raíz (un `package.json` propio, que `entorno repo` no completa),
    retiene todos los PR hasta que lo subas;
  - no se reconoce su tarea.

  Si no, o con tu aprobación vigente, el check es `success`.
- **Qué te pide:** con el PR retenido, revisa su cabeza y pon `aprobado-pedro`. Solo cuenta si la
  pone tu cuenta, y solo para esa cabeza: un push nuevo lo vuelve a retener. Una actualización con
  `main` que no cambia el diff propio no lo retiene. Un agente nunca pone ni quita esa etiqueta con
  tu `gh`.
- **En un repo público,** GitHub solo lanza `revisar` y `politica` con una política de Actions que
  permita `pull_request_target` a esos dos ficheros. La creas tú en la web, y `/preparar-entorno`
  te da los pasos.

### La fusión automática

- **Para qué:** fusionar sin ti los PR de la App que están listos. No es una skill: lo hace el
  workflow fino `fusion`, sin modelo, cada vez que acaba un check obligatorio del PR.
- **Qué esperar:**
  - **Fusiona** por squash solo con `ci`, `revision`, `politica` y `CodeQL` en verde para la cabeza
    del PR, cada uno con su origen, y la rama al día con `main`. Justo antes vuelve a calcular
    `politica`: si acabas de quitar `aprobado-pedro`, no fusiona. Nunca toca el PR de cierre ni los
    tuyos.
  - **Con la rama detrás de `main`,** la actualiza. Si el diff propio no cambia, conserva el
    veredicto de `revision` y no hay revisión nueva. La App no tiene el permiso `workflows`; aun
    así, en las pruebas de T-10 GitHub la dejó actualizar una rama con workflows cambiados en
    `main`. Si alguna vez lo rechaza por eso, te asigna el PR con un comentario y pulsas «Update
    branch».
  - **Con cambios pedidos o un conflicto,** lanza una sesión `corregir` en la misma rama, que pasa
    otra vez por la revisión. Como mucho dos rondas: a la tercera pone `necesita-pedro` en el issue
    de la tarea y escala. Un PR en conflicto con `main` no espera a los checks: GitHub no lanza su
    CI, así que se corrige en cuanto GitHub lo marca en conflicto.
- **Qué te pide:** responder a un escalado (ver «Responder a un escalado»). La pausa del modo
  automático (`MENAIROS_PAUSA`) no la frena.
- **Tus PR:** el ruleset del modo automático exige los cuatro checks, y los tuyos no reciben
  `revision` ni `politica`. Eres la única excepción del ruleset, y solo a través de un PR: fusiónalos
  en la web marcando «bypass rules», después de ver `ci` y `CodeQL` en verde. La App no es
  excepción: el job de fusión no puede saltarse el ruleset.

### El orquestador

- **Para qué:** lanzar solo las tareas del hito en modo automático. No es una skill: lo hace el
  workflow fino `orquestador`, sin modelo, que elige la tarea y lanza su sesión en la misma
  ejecución.
- **Qué lo despierta:** el cierre del issue de una tarea (al fusionarse su PR), que quites
  `necesita-pedro` y tu `workflow_dispatch` (`gh workflow run orquestador.yml`). Un hito recién
  publicado y una pausa quitada no dan ningún evento: lánzalo tú.
- **Qué elige:** la primera tarea lista del hito en curso, en el orden de su YAML: dependencias
  cerradas, sin `en-curso`, sin `necesita-pedro`, sin PR abierto, no local, no de Codex y en modo
  automático. Solo con plaza libre (`autonomia.paralelismo`) y por debajo del tope diario. Con tu
  respuesta a un escalado y el PR abierto, lanza en cambio `corregir` sobre su cabeza.
- **Qué no lanza:**
  - **Una tarea local:** te la asigna y te avisa en el issue de seguimiento.
  - **Una de Codex o en modo manual:** sale «esperando a Pedro» en la tabla.
  - **Una que ya falló dos veces** desde tu última respuesta (política de intentos, ver abajo), o
    con un escalado sin cerrar (la etiqueta la quitó otra cuenta, o se cortó entre su comentario y
    su etiqueta): sale «esperando a Pedro» y pasa a la siguiente tarea.
  - **Con todo parado:** si nada puede avanzar sin ti, avisa de «hito parado».
- **El tope diario** (`guardarrailes.sesiones_dia`):
  - **Qué cuenta:** las sesiones con modelo que arrancaron ese día en UTC, también las cortadas,
    también en modo observación. Las sesiones locales no cuentan, así que limita el gasto del
    automático, no el total.
  - **Qué para:** al llegar, no se lanza ningún `implementar` más ese día, y avisa una vez en el
    seguimiento; las revisiones, las correcciones y el cierre siguen. `menairos consumo dia` te da
    la cuenta.
- **Los intentos** (`menairos.attempts`, una sola política para todas las sesiones):
  - **Dos por ventana.** La ventana empieza en tu última respuesta a un escalado. Un fallo
    (`fallo` o `plan-rechazado`) gasta uno; un escalado, no.
  - **El segundo intento sube un escalón de modelo:** Sonnet `high` pasa a Opus `high`; Opus
    `high` se repite con la orden de buscar otro enfoque. El esfuerzo nunca pasa de `high`.
  - **El segundo fallo escala** con el historial (lo escribe el repaso).
  - **Sin plan aprobado en el issue,** el reintento empieza por el plan; con uno, parte de él.
  - **La cuota de Max agotada no gasta intento:** la reconoce `menairos salida completar` en el
    `execution_file` con dos señales a la vez (el rechazo de una ventana del plan y un resultado
    de error con 429) y el publicador lo deja escrito con el motivo `cuota-agotada`.
  - **`menairos contexto`** da la clave `intentos`, y `menairos spec validar` el aviso A06 si
    `menairos.toml` pide un esfuerzo `xhigh` o `max`.
- **Falla cerrado:** si no puede leer la pausa, las sesiones del día o las tareas, no lanza nada y
  te lo dice en el seguimiento.
- **Pausar y reanudar:** `gh variable set MENAIROS_PAUSA --body 1` pausa; `gh variable delete
  MENAIROS_PAUSA` la quita, y después lanzas el orquestador. Otro valor que no sea `1` también
  pausa, con un aviso.

### Métricas y guardarraíles suaves

- **Cada sesión deja en su issue «Métricas de la sesión»** (el de seguimiento en las del cierre),
  también si falló: duración, turnos y tokens por modelo del mensaje `result`, o «sin dato» si se
  cortó; las herramientas que `dontAsk` denegó, con cuántas veces; las órdenes de Bash denegadas,
  contadas por programa (`npm` (3) · `curl` (2)); los disparos y los avisos.
- **Qué se ve de una denegación:** en el comentario, que es permanente, solo el programa, nunca sus
  argumentos («otro» si la primera palabra no es un nombre simple o parece una clave). La orden,
  recortada a 200 caracteres y con las claves tapadas, está en `metricas.json`, dentro del artefacto
  de la sesión: 7 días, y en un repo público lo descarga cualquiera con sesión en GitHub. El filtro
  no ve una contraseña corta sin nombre delante (`-p hunter2`) ni una clave troceada.
- **Hay dos contadores de turnos, y no coinciden:**
  - **el tope** (`--max-turns`, que sale de `guardarrailes.max_turnos`) cuenta **respuestas del
    modelo**: diez lecturas pedidas a la vez son una;
  - **los «Turnos» del comentario** (`num_turns`) cuentan los **mensajes que recibe la sesión**, más
    uno: esas diez lecturas son diez. Por eso pueden pasar del tope sin que nadie la haya cortado.
    La acción de Claude da por fallida una sesión así aunque acabara bien; Menairos, no.
- **Cuándo un run queda en rojo** (implementar, corregir y cerrar): cuando no hay entrega, esto es,
  un PR abierto o actualizado.

  | La sesión | Con la tarea entregada | Sin entregar |
  | --- | --- | --- |
  | Acaba sola | Verde | Rojo; verde si escala o rechaza el plan |
  | La corta el tope de turnos | Verde, con aviso | Rojo |
  | La corta el tiempo u otro fallo | Verde, con aviso | Rojo |

- **Los avisos** de un run en verde salen en el propio run, en el comentario y en el informe del hito:
  `tope-con-entrega`, `fallo-con-entrega`, `plan-sin-dato` y `n3-sin-dato` (el PR no tiene un «Plan
  aprobado» o una N3 válidos: el publicador escribe «sin dato»). Con uno de los dos primeros, mira el
  PR con más cuidado: la sesión no llegó a terminar.
- **Los guardarraíles suaves solo registran, no paran nada**, en el comentario de métricas:
  - `sesion-turnos` y `sesion-tiempo`: la sesión llegó al `aviso_presupuesto_pct` (80 %) de sus
    turnos o de sus minutos;
  - `tarea-sesiones`: la tarea lleva `sesiones_por_tarea` (8) sesiones o más;
  - `tope-turnos`: `--max-turns` cortó la sesión (ese sí es un tope duro), o la acción la dio por
    fallida porque sus «Turnos» pasan del tope. Un tope de tiempo que salta no deja
    `execution_file`: esa sesión queda sin duración ni turnos, pero el corte sí se registra.
- **La documentación de tus librerías:** `sesion.dominios_documentacion` en `menairos.toml` añade
  dominios a los que la sesión puede ir con `WebFetch` (`["docs.astro.build"]`). **Cada dominio abre
  también la red de Bash** hacia él: pon solo sitios de documentación, nunca uno que acepte subidas.
  Solo cuenta lo que haya en `main`. El registro de npm (`registry.npmjs.org`) da error;
  tampoco pongas un espejo suyo, que Menairos no reconoce.
- **Las dependencias se instalan antes de la sesión**, desde el fichero de bloqueo de `main`, también al
  corregir. Si algo no se puede instalar, el run acaba en rojo antes de empezar la sesión y su error dice
  qué plantilla falló; el intento cuenta como fallido. Con npm, los scripts de instalación de los
  paquetes no se ejecutan, y no valen un `npm-shrinkwrap.json` (tampoco dentro de un paquete), una
  dependencia de git ni un paquete sin huella `sha512` o que salga de otro sitio que el registro o el
  propio repo. La versión de Node es la de `.node-version`: pon solo la principal (`26`), porque una
  exacta para la sesión el día que el runner deje de guardarla.
- **Un proyecto con `typescript-node` necesita en tu máquina** el Node de su `.node-version` (26) y `uv tool
  install pre-commit==4.7.0`; `menairos entorno local` lo comprueba y, si falta Node, te da `nvm install 26`,
  que no pide administrador (sin nvm, sigue https://nodejs.org/en/download). Lo demás lo instala
  `menairos entorno repo`: las dependencias con `npm ci`, desde `package-lock.json`, sin los scripts de los
  paquetes y con las mismas comprobaciones del bloqueo que en Actions; el navegador de los tests, con el
  instalador de Playwright y nunca con `--with-deps`; y `pre-commit install`. **Si al sistema le faltan
  paquetes para el navegador**, instalarlos pide `sudo` y no lo hace: te da una orden que solo imprime la de
  `apt-get`; la revisas, la lanzas tú y repites `menairos entorno repo`. `--comprobar` dice qué falta sin
  instalar nada. Un proyecto web preparado con una versión anterior tiene otro `scripts/entorno-nube.sh`, que
  `entorno repo` da como conflicto: bórralo y repite la orden.
- **El del día:** al lanzar la sesión que lleva el día al 80 % de `sesiones_dia`, el orquestador o
  el repaso avisan una vez en el seguimiento. Revisar y corregir no pasan por ahí: su cruce se
  avisa en la siguiente evaluación con tarea que lanzar.
- **El del hito** (`sesiones_por_tarea` × tareas) lo calculará el informe del hito.
- **Los topes duros** (tiempo, turnos, anti-bucle y tope diario) actúan siempre, valga lo que valga
  `modo_observacion`.
- **Una sesión que muere al arrancar** (error y coste 0; lo más probable, que
  `CLAUDE_CODE_OAUTH_TOKEN` haya caducado) sale como fallo `sin-arrancar`, con un aviso en el
  seguimiento (uno por hito y día; si dos sesiones mueren a la vez, puede salir repetido).
  Renueva el secreto del repositorio. Gasta intento como cualquier fallo.
- **Claves sin efecto:** `menairos spec validar` (aviso A07) y `contexto` avisan si pones
  `modo_observacion = false`, una `ventana_horaria`, o `fallos_seguidos`, `rondas_pr` o
  `rondas_plan` distintos de 2: hoy el código no las lee.

### El repaso

- **Para qué:** terminar lo que nadie terminó. Es el workflow fino `repaso`, sin modelo, que
  corre cada `guardarrailes.repaso_horas` (1 h por defecto; `menairos entorno` escribe su cron, al
  minuto 23) y a mano con tu `workflow_dispatch` (`gh workflow run repaso.yml`). Desde la v3.2.1
  se lanza también cuando un `orquestador` acaba en `failure`, y entonces solo relanza o escala la
  tarea que lanzó esa ejecución. Un repaso a la vez.
- **Qué hace, en este orden:**
  1. **Te recuerda** un `necesita-pedro` sin respuesta a las `escalado.recordatorio_horas` (24 h)
     de ponerse: un comentario que te menciona, una sola vez por cada vez que se pone la etiqueta.
     También con la pausa.
  2. **Termina sus escalados:** pone la etiqueta a uno que se cortó antes de ponerla, y te vuelve a
     preguntar una vez si quitas la de uno suyo sin responder.
  3. **Mira los PR abiertos de la App** (no los que esperan con `necesita-pedro`) con el job de
     fusión: si toca fusionar, actualizar la rama o corregir (también otro intento de
     una corrección que murió sin publicar, o la que se te debía tras tu respuesta durante la
     pausa), lanza ese job, que es quien lo hace. **El repaso no fusiona.** Si falta `revision` en
     la cabeza y no hay una revisión en marcha, relanza `revisar`. **Del PR de cierre** solo
     relanza un `revisar` cortado; al segundo fallo te avisa en el seguimiento (sin
     `necesita-pedro`) y no lo relanza más: relanza tú esa ejecución en Actions.
  4. **Relanza un `implementar`** con `en-curso` sin PR ni ejecución viva: el intento siguiente
     con su escalón de modelo, por debajo del tope diario.
  5. **Lanza la siguiente tarea,** como el orquestador, si no hay nada que relanzar.
  6. **El cierre del hito:** si `cerrar` falló antes de publicar su rama o su PR, lo relanza una
     vez (con el escalón de modelo) y, al segundo fallo, escala en el seguimiento. Con la rama de
     cierre y sin PR, escala sin relanzar.
- **Como mucho** una sesión y una llamada a la fusión por repaso; el resto, en el siguiente.
- **Cómo sabe si una sesión sigue viva:** quien la lanza deja en el issue un comentario
  «Lanzamiento» con la ejecución. Una ejecución acabada sin el comentario de su intento cuenta
  como intento fallido, si su sesión llegó a arrancar; la que no arrancó (el tope diario, por
  ejemplo) no cuenta.
- **Los intentos:** los de arriba. Al segundo fallo, escala con el historial y las ejecuciones,
  pone `necesita-pedro` y quita `en-curso`. Una sesión cortada por la cuota de Max no gasta
  intento: la relanza el repaso siguiente.
- **Con `MENAIROS_PAUSA`** solo recuerda. Al quitarla, el siguiente repaso lo retoma todo; si no
  quieres esperar, lanza el orquestador o el repaso a mano.
- **Coste:** un repaso sin nada que hacer es un job de 1 o 2 minutos. En un repo público no gasta
  minutos de Actions; GitHub desactiva un workflow programado tras 60 días sin actividad en el
  repo.

### Responder a un escalado

- **Cuándo:** una sesión, o el job de fusión, no puede seguir sin ti. La App pone `necesita-pedro`
  en el issue de la tarea y escribe allí la pregunta: primero la pregunta, las opciones con su
  consecuencia y la recomendación, y el contexto al final, en bloques de código de 30 columnas para
  leerlo en el móvil.
- **Cómo respondes:** con un comentario **en ese issue** (la letra de la opción o un matiz) y,
  **después**, quitas `necesita-pedro` con tu cuenta.
- **Qué cuenta** (R-12): tu último comentario entre ese escalado y la retirada de la etiqueta.
  - **No cuentan:** los comentarios en el PR, los anteriores al escalado (una respuesta a un
    escalado no vale para el siguiente) ni los de otra cuenta.
  - **Una edición:** antes de quitar la etiqueta, vale. Después, no vale y se te vuelve a preguntar,
    salvo que tu respuesta ya se hubiera aplicado.
  - **La etiqueta:** si la quita otra cuenta, no es una respuesta.
- **Qué pasa después:**
  - **Con el PR abierto,** el orquestador lanza `corregir` sobre su cabeza, con tu respuesta y dos
    rondas nuevas.
  - **Sin PR,** la tarea se vuelve a lanzar con tu respuesta. Si la sesión que escaló tenía
    commits, el escalado dice «Rama guardada» y la sesión nueva continúa desde esa rama, con `main`
    incorporado; también tras un fallo. Si ya no está en GitHub, parte de `main`. Si la reescribes,
    o queda en GitHub una rama que ningún escalado registró, la sesión no trabaja: te pregunta si la
    borras o la devuelves a lo guardado, y si había una respuesta tuya sin aplicar, te pide que la
    repitas o la confirmes. Si abandonas la tarea, borra tú su rama.
  - **En los dos casos,** la sesión la registra como decisión con `decidido_por: pedro` y la URL de
    tu comentario en `respuesta`. El publicador no sube una decisión tuya que no la cite.
- **Si quitas la etiqueta sin responder:** se te vuelve a preguntar lo mismo. Con el PR abierto, lo
  hace el job de fusión, sin sesión y sin gastar rondas; sin PR, la sesión relanzada.

### /sincronizar

- **Para qué:** después de fusionar un PR. Comprueba por REST que está fusionado, pone `main` al día, borra la rama local si su contenido ya está dentro, quita `en-curso` y te dice qué tareas quedan desbloqueadas.

### El cierre en Actions (`cerrar`)

- **Cuándo:** en un repo en automático, en cuanto se cierra el issue de la última tarea publicada
  del hito (el de seguimiento no cuenta). Es el workflow fino `cerrar`. Si ya hay rama o PR de
  cierre, no hace nada; dos cierres a la vez dan una sola sesión. `MENAIROS_PAUSA` no lo para.
- **Qué hace la sesión** (`modelos.informe`): ejecuta una a una las ✅ de la validación funcional,
  escribe el informe en la rama `chore/hN-cierre` y, si alguna falla, el YAML del N.1
  (`docs/specs/hito-N/correccion.tareas.yaml`, una tarea por ✅ que falla). El publicador abre el
  PR de cierre, asignado a ti y retenido por `politica`. El job de fusión no lo toca.
- **Cada ✅ tiene un id** (`V1`, `V2`…, solo las ✅, en su orden) y debajo de su casilla su
  resultado: `pasa`, `falla` o `no-ejecutada` (no llegó a ejecutarse: el programa no estaba, saltó
  el tope de 600 s…). Solo `falla` entra en el N.1.
- **El informe trae también** «Consumo y guardarraíles» (las métricas de las sesiones, los avisos
  de presupuesto y el disparo `hito-sesiones`) y «Ajustes propuestos» para `menairos.toml`.
- **Si `revision` pide cambios** en el PR de cierre, su check sale `neutral` (no bloquea) y el
  veredicto va en un comentario. No hay rondas automáticas: decides tú.
- **Lo que haces tú, en un «Request changes» del PR de cierre.** Una marca por línea, con el id:
  - `V2: al siguiente hito`: una ✅ que falla no entra en el N.1;
  - `V3: relanzar`, `V3: pasa` o `V3: falla`: para una `no-ejecutada`, la vuelve a ejecutar o la
    juzgas tú;
  - `A1: acepto` o `A1: rechazo`: un ajuste. El que no citas queda rechazado.

  El resto del texto son indicaciones libres. Tu revisión lanza una corrección que lo aplica y sube
  un avance rápido de la rama. **Todas las marcas o ninguna:** con una referencia que no existe
  (`V9`), una línea que empieza por `V` o `A` y una cifra y no es una marca, o una orden que no vale
  para su ✅, no se aplica nada y la App lo comenta en el PR; deja otro «Request changes». Una
  revisión de otra cuenta, aprobada o de una cabeza anterior no lanza nada.
- **Las rondas siguientes:** puedes copiar tu revisión anterior y añadir algo; repetir una marca ya
  aplicada no es un error. Un ajuste que no citas conserva su estado. **Un ajuste aceptado no se
  puede rechazar en una ronda siguiente:** ya está escrito en `menairos.toml` de la rama de cierre,
  y si lo intentas **no se aplica ninguna marca de esa ronda**. Para deshacerlo, cambia
  `menairos.toml` a mano después del cierre, en un PR tuyo.
- **Lo que marcas con commits tuyos en la rama de cierre:** la `Versión:` (y la del paquete, si hay
  que subirla), los veredictos de las decisiones marcadas y las 👁. Cada commit lanza una revisión.
  Si solo actualizas la rama con «Update branch», el job de fusión conserva su `revision`.
- **Después:** tu `aprobado-pedro` en la cabeza final y `/cerrar-hito N --aprobar` (ver abajo).
- **Si se corta:** una sesión `cerrar` cortada la relanza el repaso; un `revisar` cortado del PR de
  cierre también (una vez). Una corrección que falla la App la comenta en el PR y nadie la relanza:
  la vuelves a pedir tú.

### /cerrar-hito N

- **Para qué:** cerrar el hito y publicar su versión.
- **Qué esperar:** genera el informe (decisiones marcadas, validación funcional con las ✅ ya ejecutadas, métricas de los PR, desviaciones, lecciones) y abre el PR de cierre.
- **Qué te pide:** el veredicto de cada decisión marcada (aceptada, corregir o elevar a ADR), las comprobaciones 👁, la versión y las lecciones. En un repo en manual, también qué ajustes de «Ajustes propuestos» aceptas: la sesión los escribe en `menairos.toml` con `informe --aplicar-marcas`. Luego `--seco` te enseña lo que hará, y `--aprobar` (con tu confirmación) cierra el hito.

### /cerrar-hito N --aprobar

- **Lo lanzas solo tú.** Ningún workflow lo ejecuta (un test lo comprueba), y Claude Code te pide
  confirmarlo. Tu cuenta es excepción del ruleset, así que la orden no se fía de GitHub: lo
  comprueba todo ella misma.
- **Dos caminos, según el ruleset de `main`:**
  - **Automático** (exige `politica`, PR de cierre de la App): antes de escribir nada comprueba que
    el YAML del N.1 es exactamente el de las ✅ en `falla` del informe y que el cambio de
    `menairos.toml` son exactamente los ajustes que aceptaste en tus «Request changes» (ni más ni
    menos). Una ✅ `no-ejecutada` lo para hasta que la relances o la juzgues.
  - **El del H0** (sin `politica`, como Menairos en el H1): el PR lo preparó `/cerrar-hito` en
    local; el N.1 sale de los `[!]` del informe y los ajustes aceptados, del propio informe.
- **Antes de lanzarlo, comprueba tú la versión** (la orden compara los ficheros del commit con la
  etiqueta, pero no la versión instalada del paquete del proyecto):
  - la `Versión:` del informe es la que quieres publicar y su etiqueta `vX.Y.Z` no existe todavía
    (`git ls-remote --tags origin vX.Y.Z` no da nada);
  - `pyproject.toml` y los `plugin.json` dicen esa versión (`cierre --seco` lo comprueba);
  - tras `uv sync`, el paquete instalado dice lo mismo: `uv run python -c "import importlib.metadata
    as m; print(m.version('NOMBRE-DEL-PAQUETE'))"`. Si no coincide, sincroniza antes de seguir.
- **Justo antes de fusionar** vuelve a leer la cabeza del PR y sus checks, y fusiona por squash con
  ese `sha`; un 409 o un 405 lo paran.
  - En automático cuentan solo los obligatorios, cada uno el más reciente y de su App (`revision`
    vale en `neutral`), y además tu aprobación vigente para esa cabeza, leída de los eventos.
  - En el del H0 cuenta cualquier check o *status* de la cabeza: uno en rojo lo para, exigido o no.
- **Nada se escribe en GitHub antes de la fusión.** Después, en este orden: los issues «corregir»; el
  N.1 (en automático, publica sus tareas: milestone «Hito N.1 — Corrección», issues con su marca y
  etiquetas); la marca de publicación completa en la descripción de ese milestone, el último paso
  del N.1 (desde ahí, `siguiente` y el repaso ya pueden elegir sus tareas); la etiqueta, la
  Release y las lecciones; y, en automático, el orquestador con `workflow_dispatch`.
  `MENAIROS_PAUSA` lo para, como siempre.
- **Si para:**
  - `sin-aprobacion`: pon `aprobado-pedro` en la cabeza que dice (quítala antes si ya estaba) y
    repite. Si `--aprobar` acaba de subir los veredictos o los ADR, es lo esperado: apruebas esa
    cabeza nueva;
  - `no-ejecutada`, `ajustes-distintos`, `marca-sin-revision` o `n1-distinto`: pide la corrección
    en el PR con un «Request changes»;
  - `rama-por-detras`: «Update branch» en el PR (se conserva el veredicto) y repite;
  - `cabeza-cambiada`: la rama se movió; repite cuando esté quieta.
- **Repetir es seguro:** no vuelve a fusionar, no duplica issues ni la marca, y publica lo que
  faltara. Volver a lanzar el orquestador no hace daño.

## Las órdenes de la CLI

Las skills las usan por debajo; tú las lanzas para comprobar algo o repetir un paso. Casi todas aceptan `--json`; las que escriben en GitHub tienen `--seco`, que enseña lo que harían sin escribir.

| Orden | Qué hace | Cuándo la usas tú |
| --- | --- | --- |
| `menairos spec nuevo NOMBRE [--mvp RUTA]` | Crea la carpeta de la especificación con `git init`, el esqueleto y el estado | La lanza `/crear-spec` |
| `menairos spec estado` | Fases cerradas, abiertas y «a revisar» | Para ver por dónde vas |
| `menairos spec fase cerrar N` / `reabrir N` | Cierra una fase comprobándola, o la reabre | Las lanza `/crear-spec` |
| `menairos spec tiempo presentar producto` / `responder producto` | Anota cuándo se presenta un bloque de `/crear-spec` (`producto`, `tecnico-a`, `tecnico-b`, `reabiertas`) y cuándo respondes: de ahí sale tu tiempo en el informe. `/validar-spec` lo anota sola | Las lanza `/crear-spec` |
| `menairos spec validar` | Capa 1: errores E01–E18 y avisos, sin modelo | Tras tocar la especificación a mano |
| `menairos spec revision …` | Prepara, lanza (Codex) y guarda la revisión de la capa 2. Desde la 3.2.0, también el encargo de `solucionador-spec` (`solucionador`), la comprobación de su respuesta (`respuesta`) y la de que solo cambió la especificación (`cambios`) | Las lanza `/validar-spec` |
| `menairos spec aprobar` | Marca el hito aprobado. Desde la 3.2.0, antes fusiona los cambios como diff del hito en `producto.md` y `diseno.md`, todos o ninguno | Las lanza `/validar-spec` |
| `menairos spec publicar [--seco]` | Milestone, issues, dependencias y etiquetas; idempotente | Con `--seco`, para ver qué publicaría |
| `menairos spec secretos RUTA` | gitleaks por toda la historia, sin enseñar las claves | Antes de publicar una demo |
| `menairos spec siguiente` | Abre el hito N+1 a partir del informe del N. Desde la 3.2.0, con sus cambios a `producto.md` y `diseno.md` como diff, en `docs/specs/cambios-hito-N+1.md` | La lanza `/crear-spec --siguiente` |
| `menairos decisiones validar [T-xx]` | Valida los ficheros de decisiones | Tras editarlos a mano |
| `menairos contexto N [--modo]` | El issue, sus secciones y el modelo y esfuerzo que tocan, con los comentarios filtrados | Para ver la orden con que lanzar una tarea |
| `menairos entorno [capa] [--comprobar]` | Capas local, repo, github, nube y actions; sin `--comprobar`, escribe lo que falta | `--comprobar` para ver que el entorno sigue bien |
| `menairos estado [--hito N]` | La tabla de estado del hito: por tarea, estado, paso, sesiones y tiempo, con los avisos debajo. Es la misma del issue de seguimiento | Para ver cómo va el hito |
| `menairos seguimiento --repo R [--hito N] [--avisos F]` | Decide si hay que crear o actualizar el issue de seguimiento y qué avisos del orquestador le faltan; con `--aplicar`, lo escribe con el token de la App (lo hace el workflow) | Para ver su número o por qué no cambia |
| `menairos siguiente` | Decide qué lanzaría ahora el orquestador: la siguiente tarea, la corrección tras tu respuesta o nada, con el motivo (plazas llenas, presupuesto del día agotado, nada listo) y sus avisos; con `--aplicar`, pone `en-curso` con el token de la App (lo hace el workflow) | Para ver por qué el automático no arranca una tarea |
| `menairos consumo dia [--dia AAAA-MM-DD]` | Cuenta las sesiones del modelo en Actions de un día UTC y las compara con `guardarrailes.sesiones_dia`; las sesiones locales no cuentan | Para ver cuánto queda del presupuesto del día |
| `menairos politica PR --repo R` | Decide el check `politica` de un PR de la App; con `--aplicar`, lo escribe con el token de la App (lo hace el workflow) | Para ver por qué un PR está retenido |
| `menairos fusion PR --repo R` | Decide qué hace el job de fusión con un PR de la App: fusionar, actualizar la rama, corregir, escalar o nada (con el motivo); con `--aplicar`, lo hace con el token de la App (lo hace el workflow) | Para ver por qué un PR de la App no se fusiona |
| `menairos entorno actions [--ref REF]` | Genera los workflows finos con el commit de la etiqueta de la versión; con una `-dev`, el de `REF`, el que ya tienen o, si faltan, la cabeza de `main`. Un fino que falta solo se exige con `modo.defecto = "automatico"` (y `entornos.automatico = "actions"`); si no, «no aplica» | Tras cambiar la versión de `menairos.toml` |
| `menairos entorno comprobaciones` | Las comprobaciones deliberadas de cada plantilla | Tras cambiar el CI o pre-commit |
| `menairos sincronizar [PR] [--seco]` | Lo de `/sincronizar` | Tras cada fusión |
| `menairos informe N` | Escribe el informe del hito y ejecuta las ✅. Sus desviaciones y pendientes salen del anexo de `hito-N.md` y de los de `hito-N/anexo/`. En Actions, la sesión de `cerrar` lo hace por partes: `--recoger` (lo de GitHub, antes de la sesión), `--comprobacion Vk` (una ✅), `--datos` (el informe sin red), `--capturas` (las de un proyecto web) y `--aplicar-marcas` (tu «Request changes»). En un proyecto web, el informe lleva «Capturas»: las hacen sus tests de navegador al cerrar, con datos de prueba, y en Actions las sube el publicador. Desde la 3.2.0, copia al informe las métricas de la especificación del Resumen de `revision-hito-N.md` (tu tiempo, vueltas, pasadas, hallazgos, cuántos te llegaron y el % revocado); un hito sin informe de formato 2 sale como «sin dato». Puedes corregir tu tiempo en ese Resumen: `N min (corregido por Pedro; medido: M min)` | La lanza `/cerrar-hito` |
| `menairos sesion cerrar --issue N` / `--hito N` | Decide si se lanza `cerrar` y, con `--aplicar`, escribe su marca (lo hace el workflow) | Para ver por qué no arranca el cierre |
| `menairos cierre N --seco` / `--aprobar` | Ensayo y cierre real del hito; en automático, también publica el N.1 y lanza el orquestador | `--aprobar` siempre con tu confirmación |

Los códigos de salida siguen una regla: 0 si todo va bien, 1 si algo falla o hay que parar, 2 si la orden está mal escrita.

## Las decisiones de fondo

Explican por qué Menairos se comporta como lo hace. Las más importantes tienen su ADR en `docs/decisiones/`.

| Decisión | Por qué |
| --- | --- |
| **Primero lo determinista:** todo lo que no necesita criterio lo hace la CLI, sin tokens y con tests | Es repetible, barato y comprobable; el modelo queda para conversar, interpretar y escribir código |
| **La especificación vive en el repo** (`docs/`) y solo se detalla el hito siguiente; las tareas van en YAML con criterios comprobables | Es la fuente de verdad versionada. El issue resume y enlaza, nunca copia |
| **Validación funcional escrita de antemano:** cada hito dice qué comprueba el agente (✅, con su orden) y qué juzgas tú (👁) | El cierre no depende de lo que alguien recuerde al final |
| **Registro de decisiones por tarea**, en el PR. Una matriz de reversibilidad × impacto decide si una decisión se registra, se marca o hace parar | Lo que el agente interpreta queda escrito. Al cierre solo revisas las marcadas |
| **GitHub solo por REST**, con un envoltorio único de `gh api`; reintentos solo en lecturas | GraphQL da 403 en las sesiones en la nube, y una escritura repetida puede duplicar algo |
| **Escrituras peligrosas acotadas:** solo dos `DELETE` permitidos (quitar un «blocked by» y la etiqueta `en-curso`); nunca push forzado, ni a `main`, ni para borrar una rama; la única fusión automática es la de `cierre --aprobar`, con tu confirmación | Un agente no puede borrar ni fusionar por su cuenta. Las reglas `ask` y `deny` de `.claude/settings.json` lo refuerzan |
| **Repo público por defecto**, sin nada personal: gitleaks en pre-commit, protección de push y ruleset en `main` | Con GitHub Free, los rulesets solo funcionan en repos públicos |
| **Fusión solo por squash y con todos los checks en verde.** Las fusiones manuales, siempre encadenadas: `gh pr checks … --watch && … && gh pr merge` | CodeQL arranca unos 20 s después de `ci`: sin esperarlo, un PR puede entrar con una alerta |
| **Plantillas por stack con un contrato común** (órdenes de lint, tipos y tests, scripts N1/N2/N3, CI, permisos), componibles y sin sobrescribir nunca | `/implementar` no depende del lenguaje. Hoy hay `base`, `python-uv` y `typescript-node` |
| **Una sesión nueva por tarea**, con el contexto justo que prepara `menairos contexto`, que solo pasa al modelo lo tuyo y lo de la App | Menos tokens y menos superficie para instrucciones inyectadas en un repo público |
| **Modelo según el papel:** Opus `high` en las tareas críticas, la especificación y la revisión del plan; Sonnet `high` en las normales; Codex como revisor de la especificación | La calidad la pone el proceso (plan revisado, versiones incorrectas, `/code-review`, pruebas reales), no el esfuerzo máximo |
| **CLI y plugin, la misma versión**, con versionado semántico: mayor si cambia un contrato (YAML de tareas, plantillas, `menairos.toml`) | Cada proyecto fija su versión en `menairos.toml` |

## Publicar un parche

Un parche (vX.Y.Z+1) arregla algo sin abrir un hito: no pasa por `/crear-spec` ni por `/cerrar-hito`, porque la CLI trabaja con hitos enteros. Así salió la v3.0.1, sin orden propia:

1. **Issues sueltos**, uno por arreglo (o uno con varios PR), fuera del YAML de tareas. `menairos contexto` los da con el aviso `sin-marca`: no hay fichero de decisiones ni anexo, y las decisiones van en el PR.
2. **Cada uno con `/implementar N`**, en su rama (`fix/…`, `docs/…`), con su plan, N1–N3 y PR. Lo fusionas tú, como siempre.
3. **El último PR sube la versión**, en su último commit: `pyproject.toml`, `plugin/.claude-plugin/plugin.json` y `uv.lock` (`uv lock`), el `$id` de los esquemas (`src/menairos/esquemas/*.schema.json`: la etiqueta de su URL pasa de `v<anterior>` a `v<nueva>`), la sección nueva arriba en `docs/versiones.md` y la versión de este manual (su título y las órdenes de instalar). Todo cambia junto, y los tests de `tests/test_versiones.py` comprueban que coinciden. **La versión de `menairos.toml` del repo no sube aquí:** sin la etiqueta, `menairos sesion version` rechazaría los workflows finos, que fijan su commit con ella. Sube en el PR que regenera los workflows finos del repo, después de la etiqueta (paso 4); hasta entonces vale la anterior.
4. **Tú creas la etiqueta y la Release** sobre el commit fusionado de `main`, con el texto de la sección de `docs/versiones.md`, por REST (crea también la etiqueta):

   ```bash
   gh api --method POST repos/OWNER/REPO/releases -f tag_name=vX.Y.Z -f target_commitish=SHA -f name=vX.Y.Z -F body=@notas.md
   ```

5. **Actualizas** las instalaciones como en «Actualizar», más arriba.

## Pasar un proyecto a la v3.2.0

Lo nuevo de la v3.2.0 está en `docs/versiones.md`. Un proyecto creado con una versión anterior no lo recibe solo: `menairos entorno repo` nunca sobrescribe un fichero, y los workflows finos siguen fijados al commit de antes. En este orden:

1. **CLI y plugin, juntos**, como en «Actualizar», más arriba. Comprueba la CLI con `menairos --version` (`3.2.0`): con el plugin nuevo y la CLI de antes, `/implementar` no avisa de que falta `tarea.anexo`.
2. **`menairos.toml`**: `version = "3.2.0"`. Quita los topes de `[guardarrailes.max_turnos]` que estén por debajo de los nuevos por defecto (`implementacion` 250 y `revision` 25; antes, 100 y 20); si son iguales al defecto, sobran. Claves nuevas, opcionales: `sesion.dominios_documentacion`, `plugins_terceros` y `guardarrailes.repaso_horas`.
3. **Los workflows finos, regenerados** con `menairos entorno actions`, y en un PR tuyo. Sin esto, el proyecto sigue sin despertar los PR tras una fusión y con el repaso cada 3 h:
   - `seguimiento` gana el `push` a `main`;
   - `despertar` es nuevo: tras cada fusión, actualiza el PR atrasado de la App y pasa a corrección el que quedó en conflicto (`menairos despertar` da lo que haría, sin escribir);
   - `repaso` corre cada hora, el nuevo valor por defecto, salvo que `menairos.toml` fije `repaso_horas`.
4. **El paso 6 y la sección «Tests» del `AGENTS.md`**, copiados a mano de la plantilla `base`. El paso 6: la entrada del anexo va en el fichero que da `contexto` en `tarea.anexo`. La sección «Tests» (entre «Idiomas» y «Git»): lo que un test comprueba y depende de otras tareas se calcula en el test, sin usar el código que prueba.
5. **Con `typescript-node`**, dos líneas de `.pre-commit-config.yaml` dejan el alias de YAML. En el hook `biome-format`, `files: &web ^web/|\.(ts|tsx|mts|cts|js|jsx|mjs|cjs)$` pasa a `files: ^web/|\.(ts|tsx|mts|cts|js|jsx|mjs|cjs)$`, y en `biome-check`, `files: *web` pasa a esa misma línea. `menairos entorno --comprobar` avisa del alias con su línea.
6. **Las tablas de estados de los hitos ya cerrados (E17).** `menairos spec validar` mira ahora todas las tablas cuya primera cabecera empieza por «Estado», también las de los hitos cerrados: una celda con «—» o vacía da E17. Escribe «No ocurre» en ellas.
7. **A07, en `menairos.toml`.** Quita `modulos.orquestador` y `modulos.auto_merge`: no tienen efecto, porque lo determina el modo (`menairos spec validar` y `menairos contexto` lo avisan como A07).

Lo que cambia sin tocar nada:

- **La pausa al publicar.** La primera publicación de un hito (`menairos spec publicar`) pone `MENAIROS_PAUSA` y lo avisa; ninguna tarea arranca hasta que la quitas y lanzas el orquestador con `workflow_dispatch`. Una republicación a mitad de hito no la toca.
- **`/preparar-entorno`, en otro orden.** `menairos entorno github` va primero y, con la App sin instalar, para antes de crear el ruleset con un 422 («Invalid integration ids»): es lo esperado. Después instalas la App, pones los dos secretos (`MENAIROS_APP_PRIVATE_KEY` y `CLAUDE_CODE_OAUTH_TOKEN`) y la variable (`MENAIROS_APP_CLIENT_ID`), y lo repites. `--comprobar` mira que existan por su nombre, nunca sus valores.
- **Los navegadores.** La marca `DEPENDENCIES_VALIDATED` ya no se usa: `install-deps --dry-run` lista lo que falta, sin imprimir `sudo`, y `--comprobar` lanza esa simulación (la única vez que no solo lee ficheros).
- **`politica` retiene un enlace simbólico** en `pyproject.toml`, `uv.lock` o `uv.toml`: todo PR de un proyecto con uno se queda para ti (solo `python-uv`; con `typescript-node`, desde la v3.2.1).
- **`/validar-spec`:**
  - lo tuyo que el solucionador decide (una clase de Pedro, o una pregunta del revisor que no estaba respondida) te llega igual: la CLI lo escala, deshace su arreglo y lo cuenta en la línea «Preguntas que escaló la CLI» del resumen;
  - si la respuesta del solucionador no vale, la skill la reintenta con el error exacto, dos veces como mucho, y si no, te lo dice y para;
  - tus respuestas van **una por línea**: varias en una línea no aplican ninguna y dicen por qué.
- **La fusión, con un check ausente.** Si un check obligatorio no tiene ninguna ejecución en la cabeza del PR durante más de 20 min, la App lo relanza una vez con un commit vacío; si sigue faltando, el PR pasa a `necesita-pedro` con el motivo `check-ausente`.

## Pasar un proyecto a la v3.2.1

Lo nuevo de la v3.2.1 está en `docs/versiones.md`. Es un parche: arregla el bucle de `/validar-spec`, `/crear-spec --siguiente`, el hook de formato y `politica`, y lleva al modo automático los arreglos #209, #210 y #212. **El modo automático no recibe nada solo:** sus workflows finos siguen fijados al commit anterior, y es ese commit el que corre en Actions. En este orden:

1. **CLI y plugin, juntos**, como en «Actualizar», más arriba. Comprueba la CLI con `menairos --version` (`3.2.1`).
2. **`menairos.toml`**: `version = "3.2.1"`.
3. **Los workflows finos, regenerados** con `menairos entorno actions`, y en un PR tuyo, con la etiqueta `v3.2.1` ya creada (sin ella, `menairos sesion version` rechaza los workflows). Sin esto no llega ningún arreglo del modo automático, y `repaso` sigue sin la escucha de abajo.

Lo que cambia sin tocar nada (solo con la CLI y el plugin nuevos, en tu máquina):

- **`/validar-spec`.** El solucionador conoce los estados que admite cada clase. El encargo del revisor y del solucionador, y su reintento, se escriben en un fichero de `.cache/menairos/bucle/` y la skill pasa solo su ruta; la CLI da en `siguiente` la ruta donde se guarda cada respuesta, y rechaza (`ruta`) la que venga de otra: una respuesta de un paso anterior ya no vale. Un bucle empezado con la v3.2.0 termina: el estado no cambia, y con la skill vieja el rechazo dice qué ruta usar. Las mejoras que se deciden en una revisión corta, o en la revisión de los cambios de la pasada, que sale sin bloqueantes, se escriben (con la capa 1 en verde y sin otra vuelta), y el informe y el JSON de la CLI (`avisos`) dicen que se escribieron sin otra revisión: míralas antes de aprobar. El informe de un bucle que ya terminó con la v3.2.0 no se reescribe: pide otra validación.
- **`/crear-spec --siguiente`** compara el hito con `producto.md` y te propone reabrir las fases 1 a 3; un hito que añade la web a un proyecto sin ella reabre la 4 y la 5.
- **El hook de formato** ya no sale con 1 si a `scripts/stack/plantillas.txt` le falta la línea de una plantilla declarada: formatea con las demás y avisa de los ficheros de la que falta.
- **`menairos contexto`** da `continuacion` (#212): la rama que guardó el último escalado de `implementar` y cómo está en GitHub.

Lo que cambia al regenerar los workflows finos (en Actions):

- **#209, los permisos de escritura de la sesión.** Las reglas `Edit` y `Write` usan la ruta absoluta de la raíz, y `Bash` vuelve a la raíz tras cada orden: con una ruta relativa, tras un `cd` la sesión ya no podía escribir en la raíz, `salida.json` incluido. Un intento fallido cuenta, en el comentario de métricas, las escrituras denegadas.
- **#210, el repaso tras un fallo.** `repaso` se lanza también cuando `orquestador` acaba en `failure` (de este repo y de su rama por defecto): relanza o escala solo la tarea que lanzó esa ejecución, sin esperar al cron. Con `cuota-agotada` o `sin-arrancar`, espera al cron. Si falla una sesión que lanzó el propio `repaso`, espera al siguiente cron o a que lo lances a mano, como en la v3.2.0: GitHub da por inválido el fichero entero de un workflow que se nombra a sí mismo en `workflow_run` (#217).
- **#212, un escalado conserva sus commits.** Un escalado de `implementar` sube la rama sin PR, y la sesión siguiente parte de ella en vez de empezar de cero; el comentario del escalado dice si quedó guardada.
- **`politica` con `typescript-node`** retiene los enlaces simbólicos como con `python-uv`.

## Solución de problemas

Lo que salió de las pruebas reales del modo automático. Cada fila: lo que ves, por qué y qué haces.

| Lo que ves | Por qué | Qué haces |
| --- | --- | --- |
| `revisar` o `politica` terminan en `startup_failure` sin ningún job | Desde el 2-dic-2026, GitHub bloquea `pull_request_target` en un repo público sin una política de Actions que lo permita | Crea la política en la web (Settings → Actions → Policies, «Restrict events» solo con `pull_request_target`, para `revisar.yml` y `politica.yml`) y repite `menairos entorno actions --comprobar`. Lo verificas con `gh api --method GET repos/DUENO/REPO/actions/policies` |
| 403 al asignar un PR o al comentar en él | El token de la App solo tenía `issues`; asignar o comentar en un PR pide `pull_requests` | Revisa los permisos de la App (`/preparar-entorno` da la lista) y repite |
| 403 al hacer push o poner etiquetas en la nube | La app de Claude para GitHub no tiene acceso de escritura al repo; o es un límite de uso, no un permiso | Dale acceso al repo; si no, mira primero si es un límite de uso antes de tocar permisos |
| Una corrección falla con `Unexpected value '78'` | Las entradas de un `workflow_dispatch` llegan como texto y el fino viejo no las convertía (`fromJSON`) | Regenera los finos (`menairos entorno actions`) y fíjalos al commit nuevo; un fino viejo sigue fallando hasta refijarlo |
| Tu «Request changes» del PR de cierre lanza la ejecución y la sesión muere con «Workflow initiated by non-human actor: github-actions» | El fino `cerrar` es de una versión anterior a la v3.1.0 y pide el dispatch con el `GITHUB_TOKEN` (actor `github-actions[bot]`, que la sesión no admite) | Regenera los finos (`menairos entorno actions`), sube el permiso `actions` de la App a escritura y acéptalo en la instalación. Mientras, lanza tú el dispatch: `gh workflow run cerrar.yml --ref main -f pr=N -f revision=ID` |
| `revision` sale en `neutral` en el PR de cierre | Es el «hay cambios» del PR de cierre: GitHub lo da por superado, como `success`. No es un corte | Lee el comentario de la App; pide cambios con un «Request changes» o pon `aprobado-pedro` |
| La sesión muere en 2 segundos, con coste 0 (`sin-arrancar`) | El `CLAUDE_CODE_OAUTH_TOKEN` caducó | Genera otro con `claude setup-token` y vuelve a ponerlo como secreto |
| `pausa-ilegible` en el seguimiento | `MENAIROS_PAUSA` vale algo que no es `1` | Pon `1` para pausar o borra la variable |
| Quitas la pausa y no pasa nada | Quitarla no da ningún evento | Lanza el orquestador: `gh workflow run orquestador.yml` |
| El orquestador con `workflow_dispatch` solo ejecuta `evento` y para | La pausa sigue puesta | Quítala y lánzalo otra vez |
| Los workflows no ven los arreglos de una versión nueva | El fino va fijado a una rama borrada o a un SHA viejo | Regenera con `menairos entorno actions` (con `--ref` si la versión es `-dev`) |
| El repaso tarda horas en llegar | El `schedule` de GitHub es irregular: en `menairos-prueba`, 5 de unas 29 ejecuciones esperadas en 3,7 días, con huecos de 15 a 18 h | No cuentes con él para lo urgente: lánzalo con `gh workflow run repaso.yml`. Desde la v3.2.1 (con los finos regenerados), un `orquestador` que acaba en `failure` lanza el repaso solo, sin esperar al cron; con `cuota-agotada` y `sin-arrancar` sí espera, y también si falla una sesión que lanzó el propio repaso. Se desactiva solo a los 60 días sin actividad |
| `spec validar` da E16: «línea N, tarea T-xx: YAML toma «#…» por un comentario» | Un `#` sin comillas, tras un espacio, corta el texto de una tarea de `hito-N.tareas.yaml`: YAML lo toma por un comentario y lo quita (como D05 en los ficheros de decisiones) | Pon el texto entre comillas |
| `spec validar` (y la N3) se ponen en rojo tras actualizar la CLI con un informe de revisión antiguo | E15 cubre también las paradas: una parada `abierto` bloquea | Respóndela o descártala en el informe y apunta su respuesta en «Decisiones de Pedro» |
| `spec validar` da E17: «línea N, columna C (…): la celda de la tabla de estados no dice nada» | Una tabla de `producto.md`, `diseno.md` o `hito-N.md` cuya primera cabecera empieza por «Estado» tiene una celda vacía o con solo un guion | Escribe qué pasa y a qué estado va, o «igual» o «no ocurre». Una tabla que no es de estados no se mira: cambia su primera cabecera |
| `spec validar` da E18 en `docs/specs/cambios-hito-N.md` | El diff del hito no cumple su formato (lo explica el comentario del fichero), una sección de destino no existe (o ya existe, en un añadido) o un cambio está en conflicto: su sección cambió desde que se escribió su «Antes». También si el hito empezó sin diff y el fichero existe, o al revés | Corrige el cambio; en un conflicto, pon al día su «Antes» (y su «Después») con el texto de ahora. Un hito que empezó sin diff sigue escribiendo en los documentos: pasa allí los cambios y borra el fichero |
| `spec publicar` da E18: «C… siguen propuestos» | El diff tiene cambios sin fusionar: el hito no se ha aprobado, o se añadieron después de aprobarlo | Apruébalo con `menairos spec aprobar`, que los fusiona. Si ya estaba aprobado, empieza otra validación o reabre una fase, que anulan la aprobación |
| E15 dice que un hallazgo «sigue abierto», «espera la respuesta de Pedro» o «es un bloqueante … sin resolver» (informe de formato 2) | Impiden aprobar y publicar los hallazgos `abierto`, `de-pedro` y `aparcado` y los bloqueantes `sin-resolver`; una mejora `sin-resolver` no. Un bloqueante `sin-resolver` de una validación anterior deja de impedirlo si la última acabó sin bloqueantes sin resolver, salvo un B3 | Responde o revoca el hallazgo; con un B3 sin resolver, solo lo cierras tú |

## Problemas conocidos y lo que viene

La v3.0.0 se probó entera en un proyecto nuevo, de la idea a su `v0.1.0` (la prueba de punta a punta del hito 0). Lo que salió de esa prueba lo arregla la v3.0.1 (el detalle, en `docs/versiones.md`), salvo lo que queda para el H1:

| Problema | Qué hacer mientras | Cuándo se arregla |
| --- | --- | --- |
| `menairos entorno --comprobar` solo informa (`cambiados_por_el_proyecto`) de los ficheros del contrato (scripts N1–N3, CI, permisos) que el proyecto cambió: no los compara estrictamente | Los vigilan la propia N3 y el CI | Más adelante (`docs/hitos.md`): cuando un proyecto cambie sin querer un fichero del contrato |

**El hito 1 de Menairos** trajo el **modo automático** (la v3.1.0): un orquestador que elige y lanza las tareas en GitHub Actions, sesiones sin token de escritura y un publicador aparte, revisión del PR por otro agente, fusión por política (las críticas siguen pasando por ti), escalados a un issue cuando hace falta tu decisión, consumo medido y guardarraíles, y el mini-hito de corrección que arranca solo.

**La pausa del modo automático** (`MENAIROS_PAUSA`, una variable del repo que solo pones tú) solo para lo que lanzan el orquestador y el repaso: las sesiones nuevas de `implementar`, la corrección que se debe tras tu respuesta a un escalado, las recuperaciones y la red de seguridad de la fusión. Lo empezado termina: `ci`, la revisión, `politica`, la fusión de un PR abierto con sus correcciones y el cierre siguen. Al quitarla, lanza el orquestador con `workflow_dispatch`. **No es un freno de emergencia:** para que no se fusione ni se lance nada, desactiva los workflows en la pestaña Actions del repo o suspende la App `menairos-agente`.
