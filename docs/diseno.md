# Menairos — diseño

> **Estado:** v2 (2026-11-25), aceptado por Pedro. Las seis propuestas nuevas de este documento
> (marcadas **[aceptada]**) se aprobaron el 2026-11-25: plugin + CLI, GitHub por `gh api`,
> workflows reutilizables, esquemas, estado de los módulos en `menairos.toml` y stack de Menairos.
> El cómo. El qué y el porqué están en `producto.md`; las decisiones de fondo, en `decisiones/`
> (ADRs).

## 1. Arquitectura

```mermaid
---
title: "Menairos: un repo con cuatro piezas, que cada proyecto instala fijado por versión"
---
flowchart TB
    subgraph M["Repo pdromer0/menairos (una sola versión v3.x)"]
        direction LR
        plugin["Plugin de Claude Code<br/>comandos, subagentes, hooks"]
        cli["CLI menairos (Python)<br/>lógica determinista, con tests"]
        plantillas["Plantillas y esquemas<br/>documentos, stacks, contratos"]
        workflows["Workflows reutilizables<br/>GitHub Actions, fijados por SHA"]
    end
    subgraph P["Repo de un proyecto"]
        direction LR
        toml["menairos.toml<br/>configuración"]
        instr["Instrucciones<br/>AGENTS.md, .claude/"]
        codigo["docs, src, tests<br/>especificación y código"]
    end
    M -->|"se instala fijado por versión"| P
    local["Local (WSL2)<br/>Docker, portátil"] --> P
    nube["Nube de Claude Code<br/>modos manual y didáctico"] --> P
    actions["GitHub Actions<br/>modo automático"] --> P
    classDef menairos fill:#EEEDFE,stroke:#534AB7,color:#3C3489
    classDef proyecto fill:#E1F5EE,stroke:#0F6E56,color:#085041
    classDef entorno fill:#F1EFE8,stroke:#5F5E5A,color:#444441
    class plugin,cli,plantillas,workflows menairos
    class toml,instr,codigo proyecto
    class local,nube,actions entorno
```

- **Repo de Menairos:** cuatro piezas con una sola versión: el plugin (lo que necesita criterio),
  la CLI (lo determinista), las plantillas y esquemas (los contratos) y los workflows
  reutilizables (el modo automático).
- **Repo de cada proyecto:** instala Menairos fijado a la versión de `menairos.toml`; tiene sus
  instrucciones (`AGENTS.md`, `.claude/`), su especificación y su código.
- **Entornos de ejecución:** local para lo que necesita el portátil, la nube de Claude Code para
  los modos manual y didáctico, y GitHub Actions para el modo automático.

**Principio que lo ordena todo:** lo que requiere criterio lo hace un modelo (siguiendo un
prompt del plugin); todo lo demás lo hace la CLI determinista, con tests. Es una decisión de fondo
del método v2 («la lógica determinista en scripts con tests»), llevada al extremo para ahorrar
tokens.

## 2. Componentes

### 2.1 Plugin de Claude Code **[aceptada]**

| Pieza | Contenido |
| --- | --- |
| Comandos (skills) | `/crear-spec`, `/validar-spec`, `/preparar-entorno`, `/implementar`, `/sincronizar`, `/cerrar-hito`, `/actualizar-menairos` |
| Subagentes | `revisor-spec`, `revisor-plan`, `revisor-pr`, `mutante` (versiones incorrectas), `inventario-mvp` (modo MVP de `/crear-spec`) |
| Hooks | `SessionStart` (rama, hito en curso, estado), `Stop` (N2 con sello), `PostToolUse` (formato), `PreToolUse`, `PostToolUse` y `PostToolUseFailure` de Bash (anti-bucle) |

- Los prompts de los comandos son cortos y delegan en la CLI todo lo que se pueda calcular: el
  modelo recibe el resultado, no lo reconstruye.
- **Disponibilidad (verificada en T-04; decisión de Pedro, 2026-11-26):**
  - *Local:* basta con el `.claude/settings.json` del proyecto, que declara el marketplace de
    Menairos fijado a la versión de `menairos.toml` y habilita el plugin; carga tras aceptar la
    confianza en la carpeta.
  - *Nube de Claude Code:* el `.claude/settings.json` del repo no basta (las sesiones en la nube
    no instalan los plugins que declara). El script de entorno de la nube instala la CLI y el
    plugin antes de que arranque Claude Code
    (`claude plugin marketplace add "pdromer0/menairos#v<versión>"`, sin ref en una versión previa
    como `3.0.0-dev`, y `claude plugin install menairos@menairos`); `menairos entorno` lo genera
    con las plantillas, la capa nube lo comprueba y Pedro lo pega en el entorno.
  - *Versión y actualizaciones (decisiones de Pedro, T-22 y T-28):* hasta la 3.0.0, `plugin.json` no
    llevaba `version`, y la versión era el commit. Desde la 3.0.0 lleva la del paquete (un test vigila
    que coincidan), y **el plugin solo se actualiza en los proyectos cuando sube esa versión**: cada
    versión nueva, también un parche como la 3.0.1, la sube en `pyproject.toml` y en `plugin.json`.
    El marketplace no fija ninguna. **En local**, la CLI se actualiza con
    `uv tool install --reinstall git+https://github.com/pdromer0/menairos`, y el plugin, con
    `claude plugin update menairos@menairos` y una sesión nueva (o `/reload-plugins`); no se
    actualizan solos. **En la nube**, los dos llegan cuando se repite el script de entorno: al
    cambiarlo (basta un comentario), al cambiar los dominios permitidos o a los 7 días más o menos;
    después hace falta una sesión nueva.
  - *GitHub Actions (`claude-code-action`), verificado en T-26 (2026-12-01):* el plugin llega
    solo con `plugin_marketplaces` y `plugins` en la acción; el `.claude/settings.json` del repo no
    basta. Los detalles, la lista de destinos de red y lo que queda sin probar, en 2.4.
  - *Plan B, probado como respaldo:* `/preparar-entorno` copia los ficheros del plugin a
    `.claude/` del proyecto (como hacía el método v2 con sus skills) y `/actualizar-menairos` los
    mantiene al día; se usaría si el script de entorno dejara de servir.
  - *Alternativa sin probar:* subir el plugin a la cuenta de claude.ai, cuyos plugins llegan a las
    sesiones en la nube (una sola versión para todos los proyectos, subida a mano).

### 2.2 CLI determinista `menairos` **[aceptada]**

Paquete Python en el mismo repo, con la misma versión que el plugin. Se instala fijado a la
versión del proyecto (`uv tool install` desde la etiqueta del repo) en local, en la nube y en
Actions.

| Orden | Para qué | Usado por |
| --- | --- | --- |
| `menairos spec validar` | Capa 1 de `/validar-spec`: esquemas, dependencias sin ciclos, enlaces a secciones, `abiertas.md`, ADRs de stack, validación funcional, plantilla del stack | `/validar-spec`, CI |
| `menairos spec revision …` | El encargo del revisor de la capa 2, la revisión con Codex y el informe en dos rondas | `/validar-spec` |
| `menairos spec aprobar` | Anota el OK de Pedro a la especificación revisada | `/validar-spec` |
| `menairos spec siguiente` | Abre la especificación del hito N+1 tras cerrar el N: reabre la fase 7, anota `hito_actual` y crea sus documentos | `/crear-spec --siguiente` |
| `menairos spec publicar` | Milestone, issues, «blocked by», etiquetas, idempotente | `/validar-spec` (tras el OK), `/preparar-entorno` |
| `menairos contexto N` | Prepara el contexto de una tarea: issue, comentarios filtrados (solo Pedro y la App), secciones enlazadas de la especificación, modo, modelo y esfuerzo recomendados y la orden para lanzar la sesión | `/implementar`, revisores |
| `menairos siguiente` | Elige la siguiente tarea (punto 13) | Orquestador |
| `menairos politica PR` | El check `politica` (punto 14) | Workflow de revisión |
| `menairos sincronizar [PR]` | Tras la fusión de un PR: actualiza `main`, borra la rama local, quita `en-curso` del issue y enseña las tareas desbloqueadas | `/sincronizar` |
| `menairos decisiones …` | Valida los ficheros de decisiones y agrega el resumen del hito | `/implementar`, `/cerrar-hito` |
| `menairos informe N` | Informe del hito: métricas, decisiones marcadas, validación funcional, disparadores | `/cerrar-hito` |
| `menairos cierre N --aprobar` | Los pasos deterministas del cierre (issues, ADRs, `menairos.toml`, etiqueta, Release) | `/cerrar-hito --aprobar` |
| `menairos consumo …` | Registra y agrega el consumo; presupuestos y pausa | Workflows, hooks |
| `menairos entorno [--comprobar]` | Las cuatro capas de `/preparar-entorno` | `/preparar-entorno` |
| `menairos migrar` | Migraciones entre versiones | `/actualizar-menairos` |

- **GitHub siempre por REST, a través de `gh api`** **[aceptada]**: reutiliza la autenticación
  que ya hay en cada entorno (local, nube, Actions con el token de la App) y evita GraphQL, que
  daba 403 en la nube.
- Salidas en JSON para que el modelo las lea sin interpretar texto libre, y en markdown cuando las
  lee Pedro.

### 2.3 Plantillas

```
src/menairos/plantillas/      dentro del paquete, para que viajen con la CLI instalada
├── docs/        las plantillas de documentos de hito-0.md 3.2, con las de issue y de PR
├── stacks/      una carpeta por plantilla: plantilla.toml y ficheros/ (con el sufijo .plantilla)
│   ├── base/        pre-commit, gitleaks, .gitignore, CI fino, AGENTS.md, CLAUDE.md, scripts N1–N3
│   └── python-uv/   pyproject (ruff, pytest, pyright, timeout), sus partes de N1 y N3
└── extras/
    └── servicios/   compose.yaml, N3 de integración (módulo opcional)
```

Toda plantilla de stack cumple el **contrato común** (punto 11): las órdenes de lint, formato,
tipos y tests; `scripts/n1.sh`, `scripts/n2.sh`, `scripts/n3.sh`; pre-commit; el job de CI; los
permisos del agente; y la sección de comandos de `AGENTS.md`. El contrato está pensado para varias
tecnologías (decisión de Pedro, T-10): cada plantilla de lenguaje declara qué ficheros son suyos
(por extensión y por carpeta), los scripts del proyecto ejecutan la parte de cada plantilla
presente, y el formato y los tests de un fichero se eligen por su dueña. `.claude/settings.json`
no es una plantilla: lo genera la CLI con las reglas de cada una. El detalle, en `hito-0.md` 3.3.

### 2.4 Workflows reutilizables **[aceptada]**

Los workflows viven en el repo de Menairos como *reusable workflows*; el proyecto solo tiene
ficheros finos que los llaman, fijados por SHA (punto 18). Así una mejora del orquestador llega
con `/actualizar-menairos` sin copiar YAML.

| Workflow | Disparo | Qué hace | Secretos |
| --- | --- | --- | --- |
| `ci` | PR, push a `main` | La N3 del contrato | **Ninguno** |
| `implementar` | Lo lanza el orquestador (`workflow_dispatch`) | Una sesión de `claude-code-action` para una tarea: plan, revisión del plan, implementación, PR | Token de Claude, App |
| `revisar` | PR de la App abierto o actualizado | Checks `revision` y `politica` | Token de Claude, App |
| `orquestador` | PR fusionado; etiqueta `necesita-pedro` quitada | `menairos siguiente` y lanza `implementar` | App |
| `repaso` | Programado (cada 3 h por defecto) | Sesiones colgadas, CI atascado, presupuestos | App |
| `cerrar` | Último issue del hito cerrado | Abre la tarea de cierre | App |

Todos comprueban primero `MENAIROS_PAUSA` y el autor del evento (solo `pdromer0` o la App),
llevan `timeout-minutes` y un grupo de concurrencia por issue.

**Lo que verificó T-26** (`claude-code-action` v1.0.291 en un repo de prueba; el detalle, en el anexo
de `hito-0.md` y en `hito-1-notas.md`, que dice qué se vio y qué se leyó sin probarlo):

- **El plugin.** Hacen falta `plugin_marketplaces` y `plugins`: con solo el `.claude/settings.json`
  del repo, la sesión acabó **en verde sin cargar el plugin**. El orquestador tiene que comprobar,
  en el `init` del `execution_file`, que el plugin y la skill están, no solo la conclusión del job.
  La entrada del marketplace pide una URL acabada en `.git` y no admite una referencia: la versión
  sale de la rama por defecto, no se fija a `v<versión>`.
- **Sesiones largas y consumo.** 24,1 minutos (`duration_ms`) con el token OAuth de Max y
  `timeout-minutes: 45`; una orden de Bash de más de 120 s necesita `BASH_DEFAULT_TIMEOUT_MS`. El
  consumo sale del mensaje `result` del `execution_file`: `modelUsage` (`usage` omite el modelo
  secundario) y `total_cost_usd`. La cuota de Max gastada no aparece en el log.
- **Destinos de red** del job del agente (puerto 443, con `harden-runner` en `audit`). Es lo
  observado, no una lista exhaustiva: el monitor avisó de huecos y `harden-runner` viene en `block`
  por defecto.
  - En las tres ejecuciones: `api.anthropic.com`, `api.github.com`, `claude.ai`,
    `downloads.claude.ai`, `files.pythonhosted.org`, `github.com`,
    `http-intake.logs.us5.datadoghq.com` (telemetría de Claude Code; no se probó qué pasa si se
    bloquea), `registry.npmjs.org`, `release-assets.githubusercontent.com` y `releases.astral.sh`.
  - Solo en la sesión larga: `pypi.org` y, del propio runner,
    `results-receiver.actions.githubusercontent.com`,
    `hosted-compute-watchdog-prod-eus-02.githubapp.com` y una IP sin nombre (`168.63.129.16:80`).
    Los nombres del runner llevan región y número.
- **Codex como check.** Viable (un PR, dos rondas): `failure` con un comentario en línea del commit
  y `success` con un comentario del bot que dice «Didn't find any major issues» (entre 75 y 92 s).
  La señal limpia es una frase, no un estado ni un contrato publicado: si Codex cambia la frase o el
  idioma, el check se queda en rojo. El bot es `Bot` en comentarios y revisiones y `User` en las
  reacciones, y un comentario suyo, nuevo o editado, dispara el workflow y deja el check en
  `failure` antes de la respuesta: para uno obligatorio, mejor pendiente que rojo. Solo se vio con
  el `@codex review` de Pedro; no se probó que lo atienda si lo escribe la App, ni el check como
  obligatorio en el ruleset.
- **Sin probar:** los hooks y `CLAUDE_CODE_REMOTE` dentro de Actions, sesiones de más de 24 minutos o
  dos a la vez, y qué pasa al agotar la cuota de Max. Pasan al H1 (`abiertas.md`).

### 2.5 Esquemas **[aceptada]**

JSON Schema versionados para `menairos.toml`, `hito-N.tareas.yaml` y los ficheros de decisiones.
Los usa `menairos spec validar` y sirven de documentación del contrato: un cambio de esquema que
rompa la compatibilidad es una versión mayor (punto 19).

## 3. Contratos

### 3.1 `menairos.toml` (ejemplo)

```toml
[menairos]
version = "3.0.0"

[proyecto]
nombre = "ejemplo"
repo = "pdromer0/ejemplo"
visibilidad = "publico"          # publico | privado (automático en privado: GitHub Pro)
idioma_docs = "es"
idioma_codigo = "en"

[stack]
plantillas = ["base", "python-uv"]

[modo]
defecto = "manual"               # manual | didactico | automatico
resumen_aprendizaje = true

[entornos]                       # entornos por defecto, no una restricción
manual = "nube"                  # nube | local
didactico = "nube"
automatico = "actions"           # actions | tareas-programadas

[modelos]                        # "opus", o { modelo = "opus", esfuerzo = "high" } (por defecto, high)
crear_spec = "opus"
revisor_plan = "opus"
revisor_pr = "opus"
informe = "sonnet"

[modelos.plan]                   # critica: también para las tareas delicadas
normal = { modelo = "sonnet", esfuerzo = "high" }
critica = { modelo = "opus", esfuerzo = "high" }

[modelos.implementacion]
normal = { modelo = "sonnet", esfuerzo = "high" }
critica = { modelo = "opus", esfuerzo = "high" }

[revisores]
spec = "codex"                   # codex | claude
pr = "claude"
segunda_opinion_critica = "codex"

[autonomia]
paralelismo = 1
criticas_pasan_por_pedro = true
dependencias_nuevas_pasan_por_pedro = true
rutas_protegidas = [".github/workflows/", ".claude/", "AGENTS.md", "menairos.toml"]

[escalado]
rondas_plan = 2
rondas_pr = 2
fallos_seguidos = 2
recordatorio_horas = 24

[guardarrailes]
modo_observacion = true          # el primer hito automático: los suaves solo registran
anti_bucle_repeticiones = 3
sesiones_por_tarea = 8
sesiones_dia = 15
aviso_presupuesto_pct = 80
ventana_horaria = ""             # p. ej. "22:00-07:00"; vacío = sin ventana
repaso_horas = 3

[guardarrailes.max_turnos]
plan = 25
implementacion = 100
revision = 20

[guardarrailes.timeout_min]
plan = 20
implementacion = 90
revision = 20

[modulos]                        # inactivo | piloto | activo | retirado
revisor_plan = "activo"
mutante = "inactivo"
orquestador = "inactivo"
auto_merge = "inactivo"
```

- **El estado de los módulos vive aquí** **[aceptada]**, legible por los scripts; la tabla
  humana de módulos (con disparadores y fechas) la genera la CLI en `docs/proceso/modulos.md`.
- Los valores numéricos son de partida: el primer hito automático los calibra.

### 3.2 `hito-N.tareas.yaml` (ejemplo)

```yaml
hito: 1
titulo: "Hito 1 — …"
tareas:
  - id: T-01
    titulo: "Modelo de datos de …"
    rama: feat/h1-modelo
    depende_de: []
    area: nucleo
    critica: false
    complejidad: normal          # normal | delicada (delicada: el modelo de las críticas)
    donde: cualquiera            # cualquiera | local
    quien: claude                # claude | codex (codex: solo en modo manual)
    modo: null                   # null = el del hito; o manual | didactico | automatico
    especificacion: ["hito-1.md#modelo-de-datos"]
    criterios_aceptacion:
      - "Dado …, cuando …, entonces …"
      - "Los tests de tests/test_modelo.py cubren los casos límite de la sección …"
  - id: T-02
    titulo: "…"
    depende_de: [T-01]
    critica: true
    motivo_critica: "Decide el esquema de datos público"
    # …
```

### 3.3 Fichero de decisiones de una tarea

El del punto 9 (`docs/specs/hito-N/decisiones/T-xx.yaml`): id, decisión, alternativas, motivo,
reversibilidad, impacto, por qué no escaló, agente, revisor y estado de la revisión. La marca no se
escribe: se calcula (difícil de revertir o de impacto alto; `hito-0.md` 2.2).

### 3.4 Etiquetas de GitHub

| Etiqueta | Quién la pone | Para qué |
| --- | --- | --- |
| `tipo:tarea`, `tipo:bug`, `tipo:idea` | Script de publicación / Pedro | Clase de issue |
| `critica` | Script de publicación | Revisor del plan, política de fusión |
| `modo:manual`, `modo:didactico`, `modo:automatico` | Script / Pedro | Cambia el modo de una tarea |
| `en-curso` | Orquestador / `/implementar` | Idempotencia |
| `necesita-pedro` | Agente | Escalado; quitarla relanza |
| `aprobado-pedro` | Pedro | Desbloquea el check `politica` |
| `area:*` | Script de publicación | Paralelismo |

## 4. Flujos

| Comando | Lo hace el modelo | Lo hace la CLI |
| --- | --- | --- |
| `/crear-spec` | La conversación por fases, las opciones de stack y coste, la redacción | Plantillas, guardado por fases, comprobación de formato al cerrar cada fase |
| `/validar-spec` | Capa 2 (revisor con contexto limpio) y aplicar lo que Pedro acepte | Capa 1, encargo e informe, aprobación, publicación |
| `/preparar-entorno` | Solo lo que se sale de la plantilla | Las cuatro capas y `--comprobar` |
| `/implementar` | Plan, implementación, revisión propia, PR | Contexto, modo, modelo y esfuerzo, N1–N3, validación del fichero de decisiones |
| `/sincronizar` | Nada: enseña el resultado | Comprobar la fusión, actualizar `main`, borrar la rama, quitar `en-curso`, la siguiente tarea |
| `/cerrar-hito` | Resumen de aprendizaje y redacción del informe | Métricas, agregación, cierre con `--aprobar` |
| `/actualizar-menairos` | Solo los conflictos de una migración | Migraciones |

## 5. Stack de Menairos **[aceptada]**

- **Python 3.14 con uv**, ruff, pytest (con timeout), pyright y pre-commit con gitleaks: el stack
  ya probado con el método v2, que es la primera plantilla que Menairos ofrece (se come su propia
  comida).
- Bash solo para los hooks y los envoltorios mínimos; la lógica, en Python con tests. La excepción
  son los scripts N1–N3 de las plantillas (el reparto de rutas y el sello de la N2): el CI de un
  proyecto no tiene la CLI de Menairos y el contrato sirve para cualquier lenguaje; tienen tests,
  y uno compara su reparto con el de la CLI.
- Dependencias mínimas: lectura de TOML de la biblioteca estándar, un validador de JSON Schema y
  un lector de YAML. Todo lo de GitHub, por `gh api`.

## 6. Calidad de Menairos

- **Niveles de tests N1–N3**, como en el método v2: N1 por commit (ruff, pyright, tests del área),
  N2 al final de cada turno (rápida con sello), N3 antes del push.
- **Dobles de GitHub con tope** (`RunawayLoop`): ningún test llama a GitHub de verdad.
- **Proyecto de prueba** para los tests de punta a punta de los comandos: un repo público de
  usar y tirar donde se ejercitan `/preparar-entorno`, `/validar-spec` y el orquestador.
- Las **comprobaciones deliberadas** del punto 11 van en el manifiesto de cada plantilla; las que
  ve la N3 (formato, tipos y un test que falla) las prueba un test lento sobre un proyecto
  generado, y todas las provoca `menairos entorno comprobaciones` (T-13).

## 7. Coste

- Infraestructura: **0 €**. Repos públicos, minutos de Actions gratis, sin servicios externos.
- Modelos: las suscripciones que ya existen (Claude Max y Codex Pro), sin API keys de pago por
  uso. El control de cuota es el del punto 17.
- Único coste condicional: GitHub Pro, solo si un proyecto privado va en modo automático.

## 8. Riesgos

| Riesgo | Mitigación |
| --- | --- |
| El plugin no llega a la nube o a Actions | En la nube lo instala el script de entorno (verificado en T-04); en Actions, con `plugin_marketplaces` y `plugins`, comprobando el `init` porque sin él la sesión acaba en verde (verificado en T-26, 2.4); plan B probado como respaldo (2.1) |
| El token OAuth de Max no sirve para sesiones largas en Actions | Verificado en T-26: una sesión de 24,1 min sin cortes. Sin probar: más de 24 minutos, dos a la vez y la cuota agotada (H1); si fallara, el modo automático corre en tareas programadas de Claude Code o en local |
| La revisión de Codex no se puede convertir en check | Viable (T-26, 2.4), pero su señal es una frase y no se probó como obligatorio: Claude como revisor bloqueante; Codex como segunda opinión hasta probarlo (H1) |
| Los destinos de red de Actions no se conocen del todo | La lista observada de 2.4 no es exhaustiva: `harden-runner` en `audit` hasta decidir qué hacer con lo que falte, antes de `block` (H1) |
| Las funciones en vista previa cambian (tareas programadas, Agent Teams) | No son la opción por defecto; quedan como alternativas configurables |
| El método crece demasiado antes de tiempo | El sistema de módulos: cada pieza entra con su disparador |

## 9. ADRs

Al crear el repo se convirtieron en ADRs (`decisiones/`) las decisiones de fondo del diseño del
método (puntos 7 a 19) y las seis de este documento aceptadas por Pedro el 2026-11-25: la
separación plugin + CLI, GitHub por `gh api`, los workflows reutilizables, los esquemas, el estado
de los módulos en `menairos.toml` y el stack de Menairos. El índice de `decisiones/README.md`
relaciona cada punto con su ADR.
