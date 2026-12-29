# Menairos — diseño

> **Estado:** v4 (2026-12-19), con los contratos del H2, escritos al especificarlo. Lo que lleva
> «(H2)» es diseño acordado, aún sin construir: qué tarea lo trae lo dice `specs/hito-2.md`. La v3
> (2026-12-05) la puso al día T-01 del H1, con los encabezados de la plantilla (los que comprueba
> `/crear-spec` al cerrar las fases 4 a 6). La v2 (2026-11-25) la aceptó Pedro, con seis propuestas suyas: plugin + CLI,
> GitHub por `gh api`, workflows reutilizables, esquemas, estado de los módulos en `menairos.toml` y
> stack de Menairos.
> El cómo. El qué y el porqué están en `producto.md`; las decisiones de fondo, en `decisiones/`
> (ADRs), cuyo índice relaciona cada punto del diseño del método con su ADR. Lo que trajo el H1 lleva
> su tarea (T-xx de `specs/hito-1.tareas.yaml`).

## Arquitectura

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
  los modos manual y didáctico, y GitHub Actions para el modo automático (ver «Entornos»).
- **Quién escribe en GitHub en modo automático:** la sesión del modelo **nunca tiene un token de
  escritura**. Trabaja con un token de solo lectura, hace sus commits en local y deja una rama (*git
  bundle*) y `salida.json`; un **publicador**, en otro job y en un runner limpio, valida eso, sube
  la rama y abre el PR. Los jobs sin modelo (`politica`, fusión, orquestador, seguimiento y repaso)
  escriben con el token de la App, con permisos acotados y sin ejecutar nada del repo (ver
  «Workflows reutilizables»). En los modos manual y didáctico, la sesión hace su push, con la regla
  estrecha de `.claude/settings.json`.

**Principio que lo ordena todo:** lo que requiere criterio lo hace un modelo (siguiendo un
prompt del plugin); todo lo demás lo hace la CLI determinista, con tests. Es una decisión de fondo
del método v2 («la lógica determinista en scripts con tests»), llevada al extremo para ahorrar
tokens.

## Componentes

Las cuatro piezas del repo de Menairos, y cómo se reparten el trabajo los comandos entre el modelo
y la CLI.

### Plugin de Claude Code **[aceptada]**

| Pieza | Contenido |
| --- | --- |
| Comandos (skills) | `/crear-spec`, `/validar-spec`, `/preparar-entorno`, `/implementar`, `/sincronizar`, `/cerrar-hito`, `/actualizar-menairos` |
| Subagentes | `revisor-spec`, `solucionador-spec` (H2), `revisor-plan`, `revisor-pr`, `mutante` (versiones incorrectas), `inventario-mvp` (modo MVP de `/crear-spec`) |
| Hooks | `SessionStart` (rama, hito en curso, estado), `Stop` (N2 con sello), `PostToolUse` (formato), `PreToolUse`, `PostToolUse` y `PostToolUseFailure` de Bash (anti-bucle) |

- Los prompts de los comandos son cortos y delegan en la CLI todo lo que se pueda calcular: el
  modelo recibe el resultado, no lo reconstruye.
- **Versión y actualizaciones (decisiones de Pedro, T-22 y T-28 del H0):** hasta la 3.0.0,
  `plugin.json` no llevaba `version`, y la versión era el commit. Desde la 3.0.0 lleva la del
  paquete (un test vigila que coincidan), y **el plugin solo se actualiza en los proyectos cuando
  sube esa versión**: cada versión nueva, también un parche como la 3.0.1, la sube en
  `pyproject.toml` y en `plugin.json`, y con ella cambian el `$id` de los esquemas (apunta a la
  etiqueta de esa versión, no a `main`) y la versión de `menairos.toml`. Cómo se pasa a una
  versión nueva, en `manual.md`.
- Cómo llega el plugin a cada entorno, en «Entornos».
- En el H1, el modo automático va en un texto aparte de la skill `/implementar` (como
  `siguiente.md`), y la skill deja de parar con `modo.efectivo = automatico` cuando corre en Actions
  (T-06).

### CLI determinista `menairos` **[aceptada]**

Paquete Python en el mismo repo, con la misma versión que el plugin. Se instala fijado a la
versión del proyecto (`uv tool install` desde la etiqueta del repo) en local y en la nube; en
Actions, desde el commit del workflow (ver «Workflows reutilizables»).

| Orden | Para qué | Usado por |
| --- | --- | --- |
| `menairos spec validar` | Capa 1 de `/validar-spec`: esquemas, dependencias sin ciclos, enlaces a secciones, `abiertas.md`, ADRs de stack, validación funcional, plantilla del stack | `/validar-spec`, CI |
| `menairos spec revision …` | El encargo del revisor de la capa 2, la revisión con Codex y el informe en sus dos rondas (formato anterior), y el encargo del solucionador. En el H2, las respuestas de Pedro y sus marcas de hora | `/validar-spec` |
| `menairos spec bucle …` | El bucle de la capa 2 (H2): qué toca, los encargos del revisor y del solucionador, las vueltas según su tabla, un commit por paso y el informe | `/validar-spec` |
| `menairos spec aprobar` | Anota el OK de Pedro a la especificación revisada | `/validar-spec` |
| `menairos spec siguiente` | Abre la especificación del hito N+1 tras cerrar el N: reabre la fase 7, anota `hito_actual` y crea sus documentos | `/crear-spec --siguiente` |
| `menairos spec publicar` | Milestone, issues, «blocked by», etiquetas, idempotente. En el H2, también la pausa, en la primera publicación del hito (ver «Workflows reutilizables») | `/validar-spec` (tras el OK), `/preparar-entorno` |
| `menairos contexto N` | Prepara el contexto de una tarea: issue, comentarios filtrados (solo Pedro y la App), secciones enlazadas de la especificación, el fichero del anexo de la tarea, modo, modelo y esfuerzo recomendados y la orden para lanzar la sesión | `/implementar`, revisores |
| `menairos siguiente` | Elige la siguiente tarea (punto 13): dependencias, `paralelismo` y `donde` (T-11) | Orquestador, repaso |
| `menairos salida validar FICHERO [--sesion]` | Valida `salida.json` contra su esquema (T-04): el fichero final o, con `--sesion`, el que deja el modelo, sin los campos del workflow | Publicador, workflows con sesión |
| `menairos publicar` | El publicador: valida la rama y `salida.json`, sube lo que toca según el papel, abre o actualiza el PR, publica los comentarios estructurados y las etiquetas y crea su check (T-05) | Workflows con sesión |
| `menairos politica PR` | El check `politica` (punto 14, T-09) | Workflow de revisión, job de fusión |
| `menairos estado [--hito N]` | La tabla de estado del hito en la terminal, la misma del issue de seguimiento (T-12) | Pedro |
| `menairos seguimiento --repo R` | Crea o localiza el issue de seguimiento y regenera su tabla: decide en lectura y, con `--aplicar`, escribe (T-12) | Workflow de seguimiento, orquestador |
| `menairos sincronizar [PR]` | Tras la fusión de un PR: actualiza `main`, borra la rama local, quita `en-curso` del issue y enseña las tareas desbloqueadas | `/sincronizar` |
| `menairos decisiones …` | Valida los ficheros de decisiones y agrega el resumen del hito | `/implementar`, `/cerrar-hito` |
| `menairos informe N` | Informe del hito: métricas (en el H2, también las de la especificación), decisiones marcadas, validación funcional, capturas (de un proyecto web), disparadores | `/cerrar-hito`, `cerrar` |
| `menairos cierre N --aprobar` | Los pasos deterministas del cierre (issues, ADRs, `menairos.toml`, etiqueta, Release y, en el H1, el N.1) | `/cerrar-hito --aprobar`, siempre lanzado por Pedro |
| `menairos consumo …` | Registra y agrega el consumo; el presupuesto se cuenta en sesiones y el tope diario se comprueba antes de cada sesión, sin escribir nunca `MENAIROS_PAUSA` | Workflows, hooks |
| `menairos entorno [--comprobar] [--ref]` | Las cinco capas de `/preparar-entorno`: local, repo, github, nube y, desde el H1, `actions`, con los workflows finos fijados al SHA de la etiqueta (con `-dev`, al de `--ref`, al que ya tienen o, si faltan, a la cabeza de `main`; T-07). Solo exige el que falta con el modo automático en Actions | `/preparar-entorno` |
| `menairos migrar` | Migraciones entre versiones | `/actualizar-menairos` |

- **GitHub siempre por REST, a través de `gh api`** **[aceptada]**: reutiliza la autenticación
  que ya hay en cada entorno (local, nube, Actions con el token de la App) y evita GraphQL, que
  daba 403 en la nube.
- Salidas en JSON para que el modelo las lea sin interpretar texto libre, y en markdown cuando las
  lee Pedro.

### Validación de la especificación en bucle (H2)

`/validar-spec` revisa y arregla la especificación sin Pedro de mensajero: el **revisor** busca
fallos, el **solucionador** decide lo menor y aplica los arreglos, y a Pedro le llega un único informe
(«Datos», «Informe de revisión»). Las vueltas y sus estados, en `specs/hito-2.md`.

| Pieza | Recibe | Entrega | No puede |
| --- | --- | --- | --- |
| Revisor (Codex, o `revisor-spec`) | La especificación entera o, en una vuelta de cambios, el diff y las secciones que toca; las reglas de contenido | Hallazgos con su id | Escribir nada |
| `solucionador-spec` (Opus `high`, contexto limpio) | Los hallazgos, la especificación, las decisiones anteriores y la preparación del hito | Por cada hallazgo, su clase, la decisión y en qué se apoya; y el arreglo ya escrito en los documentos | Tocar otra cosa que los documentos de la especificación, o sus secciones «Decisiones de Pedro»; ejecutar órdenes; usar git, GitHub o la red |
| La sesión de `/validar-spec` | Lo de los dos | El informe, los commits, la capa 1 tras cada arreglo (sin contar lo pendiente del informe en curso) y las preguntas a Pedro | Decidir un hallazgo |

- **Qué decide el solucionador y qué llega a Pedro** es una lista cerrada de doce clases:

  | Lo decide | Clases |
  | --- | --- |
  | Solucionador | `ya-cubierto`, `detalle`, `refuerza`, `contradiccion-interna`, `jurisprudencia`, `mejora` |
  | Pedro | `contradice-pedro`, `alcance-coste-autonomia`, `riesgo`, `opciones`, `duda` |
  | Pedro si la simplificación que propone toca alguna clase suya; si no, el solucionador | `no-converge` |

- **Invariantes:**
  - el bucle siempre llega al informe: cuatro vueltas como mucho y una revisión corta. Después hay una
    pasada por cada bloque de respuestas de Pedro que cambie o desbloquee algo, y se cuentan aparte;
  - lo de Pedro nunca lo decide el solucionador, y la duda es de Pedro;
  - lo que el solucionador da por decidido y es de Pedro por su clase, o lo que el revisor plantea como
    pregunta para Pedro y el solucionador no cierra como `ya-cubierto` o `jurisprudencia`, la CLI se lo
    pasa a Pedro sin aplicarlo, con la propuesta del solucionador como opción recomendada;
  - tras cada arreglo la sesión comprueba, con el diff, que solo cambiaron documentos de la
    especificación; si no, para;
  - tras las respuestas de Pedro se revisa solo lo que cambian, nunca todo desde cero;
  - toda decisión dice quién la tomó y sirve de jurisprudencia en las validaciones siguientes.
- **Las reglas de contenido son las mismas para quien redacta, quien revisa y quien arregla:** nivel de
  detalle («qué», no «cómo»), bloqueante solo en cuatro casos, cinco mejoras por vuelta como mucho,
  tablas de estados y tamaño de las tareas.

### Plantillas

```
src/menairos/plantillas/      dentro del paquete, para que viajen con la CLI instalada
├── docs/        las plantillas de documentos de hito-0.md 3.2, con las de issue y de PR
├── stacks/      una carpeta por plantilla: plantilla.toml y ficheros/ (con el sufijo .plantilla)
│   ├── base/        pre-commit, gitleaks, .gitignore, CI fino, AGENTS.md, CLAUDE.md, scripts N1–N3
│   ├── python-uv/   pyproject (ruff, pytest, pyright, timeout), sus partes de N1 y N3
│   └── typescript-node/   package.json y su bloqueo, Biome, Vite, Vitest y Playwright, sus partes de N1 y N3
└── extras/
    └── servicios/   compose.yaml, N3 de integración (módulo opcional; en el H2, si se verifica)
```

Toda plantilla de stack cumple el **contrato común** (punto 11): las órdenes de lint, formato,
tipos y tests; `scripts/n1.sh`, `scripts/n2.sh`, `scripts/n3.sh`; pre-commit; el job de CI; los
permisos del agente; y la sección de comandos de `AGENTS.md`. El contrato está pensado para varias
tecnologías (decisión de Pedro, T-10 del H0): cada plantilla de lenguaje declara qué ficheros son
suyos (por extensión y por carpeta), los scripts del proyecto ejecutan la parte de cada plantilla
presente, y el formato y los tests de un fichero se eligen por su dueña. `.claude/settings.json`
no es una plantilla: lo genera la CLI con las reglas de cada una, y es el mismo en los tres modos (lo
propio del automático lo impone el workflow, ver «Entornos»). En el H1, el manifiesto de cada
plantilla declara además los dominios de documentación a los que puede ir `WebFetch` en Actions
(T-06). El detalle, en `hito-0.md` 3.3.

**En el H2, para la web:**

- **Cada plantilla de lenguaje declara en su manifiesto qué necesita antes de la sesión:** cómo se
  instalan sus dependencias desde el fichero de bloqueo, de qué registro y qué navegadores
  (`[instalacion]`: `gestor`, `registros` y `navegadores`, los tres siempre escritos; T-12). Lo ejecuta
  `menairos sesion instalar` en un paso del workflow sin modelo ni secretos. **La sesión no llega al
  registro de npm:** declararlo no abre su red, y no vale como dominio de documentación.
  - El gestor es de una lista cerrada (`uv` y `npm`): cómo instala cada uno lo fija la CLI, no la
    plantilla. `npm ci` va sin los scripts de los paquetes, sin *shell* y sin git, y antes se comprueba
    que todo lo de `package-lock.json` sale del registro, con su huella `sha512`, o del propio repo.
  - Los navegadores bajan de `cdn.playwright.dev`, en la versión del fichero de bloqueo. Su instalador es
    código de un paquete, así que corre encerrado en *bubblewrap*: sin `sudo`, sin los *sockets* del
    disco (el de Docker), sin variables y escribiendo solo en su carpeta. Comparte la red del runner.
- **La sesión usa el Node de `.node-version`** (decisión de Pedro, T-14): `menairos sesion instalar` lo toma
  de la caché del runner, sin bajar nada, y lo copia a `/usr/local/lib/menairos/node`, de root, porque Bash
  puede escribir en `/opt`. Si el runner no lo guarda, la sesión no empieza.
- **Lo que publica, borra o ejecuta paquetes sin fijar no está permitido en ninguna plantilla**, y en
  `typescript-node` está denegado, también con las abreviaturas de npm y con `uv run`. Añadir una
  dependencia pregunta. Excepción conocida: `uv run --with` en `python-uv` (anexo de T-14).
- **Invariante:** la sesión de un proyecto solo Python hace lo mismo que antes del H2.
- **Seguridad web (T-17).** `politica` lee npm igual que Python: es nueva una dependencia de `package.json` o
  un paquete de `package-lock.json` cuyo nombre o fuente no estaba (el registro solo vale para el *tarball*
  de ese nombre y esa versión), y retiene lo que no se puede leer o falta en la raíz. Lo que cambia qué se
  ejecuta, cómo instala npm o qué Node corre queda protegido siempre, sin depender de `[autonomia]`:
  `.npmrc`, `.node-version`, `.nvmrc`, `.tool-versions`, `mise.toml`, `npm-shrinkwrap.json`, `node_modules/`,
  las capturas del cierre y las claves `scripts`, `config`, `overrides`, `workspaces`, `packageManager`,
  `devEngines`, `engines`, `bundleDependencies` y `volta` de `package.json`, también si se quitan (en el
  check, `package.json[scripts]`). La plantilla ignora `.env`, `.env.*`, `*.local` y
  `.envrc`, y trae `web/.env.example` sin valores. Una plantilla con `[revision].web` es web: `contexto` da
  esa lista en `revision.lista_web`, y `/revisar` se la pasa a `revisor-pr` solo si no está vacía. Un
  proyecto sin plantilla web decide en `politica` lo mismo que en la v3.1.1.
- **Una plantilla puede recomendar plugins de terceros** (`[[plugins_recomendados]]`, con las claves de
  `plugins_terceros` salvo `codigo_revisado`; T-13). `menairos entorno repo` avisa de los que faltan en
  `plugins_terceros`, con su bloque, y nunca escribe `menairos.toml`. `typescript-node` recomienda
  `frontend-design` (los tres modos) y `webapp-testing` (manual y didáctico).
- **El contrato de `typescript-node` son cinco scripts del `package.json`**, no herramientas concretas:

  | Script | Qué comprueba | Nivel |
  | --- | --- | --- |
  | `lint` | Estilo y errores comunes | N1 y N3 |
  | `typecheck` | Los tipos | N1 y N3 |
  | `test` | Los tests sin navegador | N1 (los del área) y N3 |
  | `build` | Que la aplicación se construye | N3 |
  | `test:e2e` | La aplicación en un navegador, de humo: como mucho 5 flujos clave; la N3 avisa por encima de 60 s | N3 |

  El gestor de paquetes y las herramientas están en el ADR 0036, con fuentes y fecha. La N3 falla, y dice
  cuál, si uno de los cinco falta o está vacío (npm da por bueno un script vacío). El código va en `web/`
  y el `package.json`, en la raíz. La plantilla fija el lenguaje; el framework lo elige la especificación de cada proyecto, en la
  fase 4 y con un ADR, a partir de una recomendación por defecto.
- **Un repo puede llevar `python-uv` y `typescript-node` a la vez:** cada fichero tiene una sola dueña,
  la N3 ejecuta la parte de las dos y `--comprobar` mira cada fichero con la suya (T-15). Una ruta que dos
  plantillas reclaman en el mismo nivel (en un `plantillas.txt` editado a mano) es un error de la N1 y del
  contrato, nunca de la primera; `entorno comprobaciones` provoca cada fallo con el *runner* de su plantilla.
- **Docker** (`extras/servicios`) no entra en el H2: la sesión no llega por `localhost` a un servicio que
  arrancó un paso sin modelo (anexo de T-03). **El agente nunca lanza Docker ni ve su socket.**

### Workflows reutilizables **[aceptada]**

Los workflows viven en el repo de Menairos como *reusable workflows*; el proyecto solo tiene
ficheros finos que los llaman, fijados por SHA (punto 18, ADR 0030). `menairos entorno actions`
genera esos ficheros con el SHA de la etiqueta `v<versión>` de `menairos.toml`, resuelto por la API;
cambiar de versión es regenerarlos (T-07). Con una versión `-dev`, el SHA de `--ref`; sin ella, el
que ya tiene el fichero o, si falta, el de la cabeza de `main`, con un aviso. Regenera solo un
fichero con su marca en la primera línea; uno sin ella es un conflicto. Un fino que existe se
comprueba siempre; uno que falta solo se exige si el proyecto usa el modo automático en Actions
(`modo.defecto = "automatico"` y `entornos.automatico = "actions"`): si no, «no aplica». **Un solo commit de Menairos para todo:** el workflow clona Menairos en
`job.workflow_sha`, instala la CLI desde esa copia, pasa la carpeta como marketplace local y, antes
de nada del proyecto, comprueba con `menairos sesion version` que ese SHA es el de la etiqueta de la
versión; si no, falla (con una versión `-dev`, acepta cualquier SHA y avisa). La comprobación va en
los tres reutilizables (`preparar`, `sesion` y `publicar`) y detecta un fino desfasado; no defiende
de un SHA malicioso, porque el código que comprueba es el de ese SHA: eso lo hacen el generador y la
revisión del PR del fino.

| Workflow | Disparo | Qué hace | Credenciales |
| --- | --- | --- | --- |
| `ci` | PR, push a `main` | La N3 del contrato | **Ninguna** |
| `implementar` | Un job del orquestador o del repaso, **en la misma ejecución** (no por `workflow_dispatch`) | Una sesión de `claude-code-action` por intento: plan, revisión del plan, implementación, `/code-review`, N3 y `salida.json`, sin push (T-06) | Token de Claude; App de solo lectura |
| Publicador | Job tras cada sesión, también si falla | `menairos publicar`: sube la rama, abre o actualiza el PR, comentarios, etiquetas y su check (T-05) | App: `contents`, `pull_requests`, `issues` y `checks` |
| `revisar` | PR de la App abierto o actualizado (salvo una actualización de rama que no cambia el diff propio) | Sesión con `revisor-pr`; el publicador crea el check `revision` en el SHA revisado (T-08) | Token de Claude; App de solo lectura |
| `politica` | Cada cabeza nueva del PR; `aprobado-pedro` puesta o quitada | El check `politica`; asigna a Pedro el PR que retiene (T-09) | App: `checks` y `pull_requests` |
| Fusión automática | `workflow_run` de `ci`; `check_run` de `revision` y `politica`; el repaso; `despertar` | Fusiona por *squash* con REST cuando todos los checks obligatorios están en verde para la cabeza; actualiza una rama desfasada; lanza `corregir` y, a la tercera ronda, `necesita-pedro` (T-10, ADR 0031); con un check obligatorio sin ninguna ejecución en la cabeza más de 20 min, lo relanza una vez con un commit vacío de la App y, si sigue faltando, `necesita-pedro` (`check-ausente`, #193) | App: `contents`, `pull_requests`, `checks`, `issues` |
| `orquestador` | PR fusionado; `necesita-pedro` quitada por Pedro; `workflow_dispatch` (solo Pedro) | `menairos siguiente`, pone `en-curso` y lanza `implementar` como un job más (T-11) | App: `issues` |
| `seguimiento` | Etiquetas o estado de un issue (del dueño o la App); fin de `ci`, `implementar`, `revisar`, `politica` o `fusion`; push a `main` (#193); `workflow_dispatch` (solo Pedro). Sin `pull_request_target` | El issue de seguimiento del hito, con la tabla de estado y los avisos; una ejecución a la vez, en el grupo `menairos-seguimiento` con `queue: max` (T-12) | App: `issues` |
| `despertar` | Fin de un `seguimiento` lanzado por un push a `main` (una fusión) | Tras cada fusión, el job de fusión de cada PR abierto de la App con algo que hacer, tras esperar a que GitHub sepa si se puede fusionar: el atrasado se actualiza y el que está en conflicto pasa a corrección (una por despertar, la única con sesión) (#193) | Solo lectura; las escrituras, las de la fusión |
| `repaso` | Programado (cada hora por defecto, solo como respaldo: GitHub retrasa o pierde los cron, #193); y `workflow_run` de `orquestador` que acaba en `failure`, de este repo y de su rama por defecto (#210); no de `repaso`, porque GitHub invalida el fichero de un workflow que se nombra en su propio `workflow_run` (#217) | Recupera sesiones colgadas o cortadas, escala al segundo fallo, recordatorio de 24 h, red de seguridad de la fusión y del cierre (T-13) y el check obligatorio ausente (#193). Tras un `failure` del orquestador, solo relanza o escala la tarea que lanzó esa ejecución, sin esperar al cron; con `cuota-agotada` o `sin-arrancar`, espera al cron (#210). Si falla una sesión que lanzó el propio repaso, espera al siguiente cron o a un repaso a mano (#217) | App: `issues` |
| `cerrar` | Cerrado el issue de la última tarea publicada del hito | Una sesión hace las ✅ y escribe el informe; el publicador abre el PR de cierre (T-18) | Token de Claude; App de solo lectura y publicador. Para el «Request changes» del PR de cierre, un job sin modelo crea el `workflow_dispatch` con la App y solo `actions: write` (T-20; ver abajo) |

- **El autor del evento:** todos los workflows comprueban primero que lo lanzó `pdromer0` o la App;
  llevan `timeout-minutes` y un grupo de concurrencia por issue (y por PR en la fusión). Ninguno de
  los jobs sin modelo ejecuta nada del repo: ni hooks de git, ni scripts, ni la N3.
- **Qué para `MENAIROS_PAUSA`:** solo lo que lanzan el orquestador y el repaso: `implementar`, la
  corrección que se debe tras una respuesta de Pedro, las recuperaciones y la red de seguridad de la
  fusión. Siguen, para terminar lo empezado, `ci`, `revisar`, `politica`, el job de fusión con sus
  correcciones y `cerrar`. **La pausa no es un freno de emergencia:** para que no se fusione ni se
  lance nada, Pedro desactiva los workflows en Actions o suspende la App. `MENAIROS_PAUSA` solo la
  escribe Pedro; al quitarla, lanza el orquestador con `workflow_dispatch` (decisiones de Pedro,
  3.ª validación del H1, R-17 y R-18).
- **La pausa al publicar (H2; decisión de Pedro, 2026-12-19):** en un proyecto con el modo automático
  en Actions, `menairos spec publicar`, que se lanza con la sesión de Pedro y su OK, la pone en la
  primera publicación de un hito, para que nada arranque sin él. **Ningún workflow la escribe nunca.**

  | Estado de la pausa | Publica y crea el milestone | Publica, el milestone existe y ninguna tarea ha arrancado | Publica y alguna tarea ha arrancado (a mitad de hito) |
  | --- | --- | --- | --- |
  | Sin poner | La pone y lo avisa en su salida | La pone y lo avisa en su salida | No la toca |
  | Puesta | La deja como está | La deja como está | No la toca |

  La pone antes de crear la primera tarea; si no puede, para sin publicar. Una tarea ha arrancado si
  su issue tiene `en-curso`, un PR o está cerrado.
- **Presupuesto:** cuentan todas las sesiones con modelo, por día en UTC. Al llegar a
  `guardarrailes.sesiones_dia` no se lanza ninguna `implementar` más ese día y se avisa en el issue
  de seguimiento; corrección, revisión y cierre siguen. Lo comprueba un paso común antes de cada
  sesión, actúa desde el principio (también en modo observación) y nunca escribe `MENAIROS_PAUSA`.
- **Tareas `donde: local`:** el orquestador no las lanza: asigna el issue a Pedro con el aviso
  «tarea local pendiente» y sigue con las que no dependen de ella.
- **La fusión no es el auto-merge de GitHub**, que no se puede activar por REST: la hace el job de
  fusión con `PUT …/pulls/{n}/merge`, `merge_method=squash` y el `sha` de la cabeza que vieron los
  checks, sin *bypass*. Antes del `PUT` recalcula la decisión de `politica`. No toca el PR de cierre,
  que fusiona `--aprobar`. El ruleset exige `ci` (de GitHub Actions), `revision` y `politica` (de la
  App) y CodeQL.
- **Los PR de Pedro no reciben `revision` ni `politica`:** esos dos workflows solo atienden los de la
  App. En un proyecto en automático los fusiona él en la web, con su excepción del ruleset, tras ver
  `ci` y CodeQL en verde (T-10-D6).
- **El cierre:** `cerrar` prepara el informe en Actions, y `--aprobar` lo lanza siempre Pedro (en
  local o en la nube): fusiona el PR de cierre, etiqueta, publica la Release y crea el N.1. Los
  ajustes de `menairos.toml` que Pedro acepta entran con el PR de cierre (ADR 0028).

### Flujos

| Comando | Lo hace el modelo | Lo hace la CLI |
| --- | --- | --- |
| `/crear-spec` | La conversación por fases, las opciones de stack y coste, la redacción. En el H2 propone las respuestas en bloque; las preguntas de producto van juntas al final de sus fases, y las técnicas, en una sola lista | Plantillas, guardado por fases, comprobación de formato al cerrar cada fase |
| `/validar-spec` | Capa 2 (revisor con contexto limpio) y aplicar lo que Pedro acepte. En el H2, el bucle de revisor y solucionador | Capa 1, encargos e informe, aprobación, publicación |
| `/preparar-entorno` | Solo lo que se sale de la plantilla | Las cinco capas y `--comprobar` |
| `/implementar` | Plan, implementación, revisión propia, PR (en Actions, sin PR: `salida.json`) | Contexto, modo, modelo y esfuerzo, N1–N3, validación del fichero de decisiones |
| `/sincronizar` | Nada: enseña el resultado | Comprobar la fusión, actualizar `main`, borrar la rama, quitar `en-curso`, la siguiente tarea |
| `/cerrar-hito` | La redacción del informe (en Actions, la sesión de `cerrar`) | Métricas, agregación, propuestas de ajuste, cierre con `--aprobar` |
| `/actualizar-menairos` | Solo los conflictos de una migración | Migraciones |

## Datos

**El estado vive en GitHub** (issues, etiquetas, «blocked by», PRs y comentarios estructurados de la
App); no hay base de datos aparte. Lo demás son ficheros del repo con un contrato: los que valida un
esquema y los que escribe y lee la CLI.

### Esquemas **[aceptada]**

JSON Schema versionados para `menairos.toml`, `hito-N.tareas.yaml`, los ficheros de decisiones y, en
el H1, `salida.json` (T-04). Los usa `menairos spec validar` y sirven de documentación del contrato:
un cambio de esquema que rompa la compatibilidad es una versión mayor (punto 19).

### `menairos.toml` (ejemplo)

```toml
plugins_terceros = []           # antes de la primera tabla; o un [[plugins_terceros]] por plugin, al final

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
resumen_aprendizaje = true       # aplazado: tras el piloto (hitos.md, «Más adelante»)

[entornos]                       # entornos por defecto, no una restricción
manual = "nube"                  # nube | local
didactico = "nube"
automatico = "actions"           # actions | tareas-programadas

[modelos]                        # "opus", o { modelo = "opus", esfuerzo = "high" } (por defecto, high)
crear_spec = "opus"              # esfuerzo máximo high: la CLI rebaja xhigh y max y avisa (T-16)
revisor_plan = "opus"
revisor_pr = "opus"
solucionador_spec = "opus"       # el de solucionador-spec en /validar-spec (H2)
informe = "sonnet"

[modelos.plan]                   # critica: también para las tareas delicadas
normal = { modelo = "sonnet", esfuerzo = "high" }
critica = { modelo = "opus", esfuerzo = "high" }

[modelos.implementacion]         # el reintento sube un escalón: sonnet high pasa a opus high
normal = { modelo = "sonnet", esfuerzo = "high" }
critica = { modelo = "opus", esfuerzo = "high" }

[revisores]
spec = "codex"                   # codex | claude
pr = "claude"
segunda_opinion_critica = "codex"  # aplazado: en el piloto, las críticas pasan por Pedro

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
sesiones_dia = 15                # tope diario: actúa siempre, también en modo observación
aviso_presupuesto_pct = 80
ventana_horaria = ""             # p. ej. "22:00-07:00"; vacío = sin ventana
repaso_horas = 1

[guardarrailes.max_turnos]
plan = 25
implementacion = 250
revision = 25

[guardarrailes.timeout_min]
plan = 20
implementacion = 90
revision = 20

[sesion]
dominios_documentacion = []      # en Actions, se suman a los de las plantillas

[modulos]                        # inactivo | piloto | activo | retirado
revisor_plan = "activo"
mutante = "inactivo"
orquestador = "inactivo"
auto_merge = "inactivo"
```

- **El estado de los módulos vive aquí** **[aceptada]**, legible por los scripts; la tabla
  humana de módulos (con disparadores y fechas) la genera la CLI en `docs/proceso/modulos.md`.
- Los valores numéricos son de partida: el primer hito automático los calibra, y `/cerrar-hito`
  propone ajustes con un script sin modelo que Pedro acepta o rechaza (T-19).
- **Esfuerzo máximo `high`:** el esquema aún admite `xhigh` y `max`; `menairos contexto` y
  `spec validar` (aviso A06) los rebajan a `high` y avisan (T-16, `models.cap_effort`), y se quitan
  del enum en la próxima versión mayor (`abiertas.md`).
- **Una política de intentos** **[aceptada]** (T-16, `menairos.attempts`): dos intentos por
  ventana (desde la última respuesta de Pedro), el segundo con un escalón más de modelo y el
  resumen de lo intentado, y al segundo fallo, escalado. Un escalado y la cuota de Max agotada no
  gastan intento. La usan las rondas de corrección (`pr_rounds`), `menairos siguiente` y su tabla,
  `menairos contexto` y, después, el repaso (T-13).
- `resumen_aprendizaje` y `segunda_opinion_critica` siguen en el esquema, pero sin efecto: están
  aplazados con su disparador en `hitos.md`, «Más adelante».

### `menairos.toml` en el H2

Claves nuevas, todas con valor por defecto, y topes nuevos. El ejemplo de arriba los recoge cuando
cambie el esquema (un test los compara).

| Clave | Qué es | Por defecto |
| --- | --- | --- |
| `sesion.dominios_documentacion` | Dominios de documentación del proyecto. En Actions se suman a los de las plantillas | Ninguno |
| `plugins_terceros` | Lista de plugins ajenos: `nombre`, `repo` de GitHub, `commit` (el SHA entero de su rama por defecto, nunca una rama ni una etiqueta), `ruta` (la carpeta del plugin o de una skill suelta; `"."`, la raíz), `modos` en los que carga y, si trae código que corre fuera del *sandbox*, `codigo_revisado`: el commit que Pedro autorizó | Ninguno |
| `modelos.solucionador_spec` | Modelo de `solucionador-spec` | Opus `high` |
| `guardarrailes.max_turnos.implementacion` | Tope de turnos | 250 (antes, 100) |
| `guardarrailes.max_turnos.revision` | Tope de turnos | 25 (antes, 20) |

- **Las dos primeras amplían lo que la sesión puede leer o ejecutar.** Valen las de `main`, y cambiarlas
  pasa por Pedro, porque `menairos.toml` es una ruta protegida.
- **Un plugin ajeno se admite según lo que trae:** el conocimiento entra; lo que corre fuera del
  *sandbox* (hooks, también los de un *frontmatter*, servidores MCP y LSP, monitores), amplía los
  permisos (`allowed-tools`) o puede suplantar una orden permitida (los ejecutables de `bin/`) entra solo con su código revisado, en todos los modos; un proceso de trabajo
  completo no entra (`dependencies` o un `settings.json` en su raíz no se admiten nunca). La autorización
  es de un commit concreto: si `codigo_revisado` falta o no es igual a `commit`, el plugin no carga en
  ningún modo. Las órdenes `` !`…` `` corren por Bash, en el *sandbox*: solo se dicen.
- **Dónde carga** (T-13): en Actions, el paso «Plugins de terceros» los trae antes de la sesión y, si uno
  está bloqueado, la sesión no arranca; `revisar` no carga ninguno. En manual y didáctico,
  `menairos entorno repo` deja una copia en `~/.cache/menairos/terceros/` y `menairos contexto` pone un
  `--plugin-dir` por cada uno en la orden; en la nube no se cargan.
- **`modulos.orquestador` y `modulos.auto_merge` no tienen efecto:** siguen en el esquema hasta la
  próxima versión mayor, la CLI lo avisa y el informe no los da por inactivos.
- **Ajustes del cierre:** subir un tope se propone siempre. Bajarlo, solo con 10 sesiones o más de ese
  papel, como mucho un 25 % por cierre y nunca por debajo del valor por defecto.

### `hito-N.tareas.yaml` (ejemplo)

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

### Fichero de decisiones de una tarea

El del punto 9 (`docs/specs/hito-N/decisiones/T-xx.yaml`): id, decisión, alternativas, motivo,
reversibilidad, impacto, por qué no escaló, agente, revisor y estado de la revisión. La marca no se
escribe: se calcula (difícil de revertir o de impacto alto; `hito-0.md` 2.2). Las decisiones que
marca `revisor-pr` no van aquí, sino en su comentario de revisión, de donde las recoge `menairos
informe` (un commit en la rama relanzaría la revisión).

### `salida.json` y comentarios estructurados (H1)

- **`salida.json`** (T-04): lo que la sesión entrega al publicador: versión del esquema, tarea,
  issue, papel (`implementar`, `corregir`, `revisar` o `cerrar`) e intento; `resultado`
  (`pr-listo`, `escalado`, `plan-rechazado`, `revisado` o `fallo`, con su motivo); plan y revisión
  del plan; veredicto de la revisión; escalado; PR; métricas. Sin claves desconocidas. Va en el
  artefacto con el *bundle* de la rama, y nada más: en un repo público lo descarga cualquiera con
  sesión en GitHub. Esquema: `salida.schema.json`, con las variantes por papel y por resultado y las
  longitudes que salen de los límites de GitHub. `revision.sha` y `metricas` los escribe el workflow
  después de la sesión, nunca el modelo: `salida validar --sesion` los rechaza en el fichero del
  modelo. Las sesiones del cierre del hito llevan la tarea fija `cierre`.
- **Comentarios estructurados de la App**, con su marca: plan, veredicto de revisión, escalado y
  «Métricas de la sesión». `menairos contexto` solo pasa al modelo los comentarios de la App que la
  llevan (T-03). La marca es la primera línea del comentario, `<!-- menairos:comentario tipo=… hito=…
  tarea=… papel=… intento=… ejecucion=… huella=… -->`, y solo la escribe y la lee `app_comments`
  (T-05-D4). Los textos del modelo van en bloques de código, partidos a 100 columnas (T-05-D3).
- **Métricas y guardarraíles suaves** (T-15): el publicador escribe «Métricas de la sesión» en todos
  los caminos, también en los de fallo. `salida completar` deja además `metricas.json` (consumo,
  denegaciones de `dontAsk` por herramienta y si la sesión murió al arrancar), que no depende de
  `salida.json`. Desde el H2 (T-01) lleva también qué cortó la sesión (`tope` o `fallo`) y, de cada
  denegación, su orden recortada y sin secretos (`redaction`). Al comentario, que es permanente, solo
  llega el programa de cada orden. Los suaves solo registran: por sesión y tarea en ese comentario, el
  del día como aviso en el seguimiento y el del hito en su informe. Los topes duros actúan siempre.
- **El color del run lo decide el publicador** (H2, T-01), que es quien sabe si hay entrega: un PR
  abierto o actualizado. Con `implementar`, `corregir` y `cerrar`, que la sesión falle no pone
  su job en rojo; sin el plugin, la skill o `metricas.json`, el job falla igual. La tabla está en
  `manual.md`.
- **Las tres líneas de Métricas del PR las escribe el publicador** (H2, T-01). «Plan aprobado» y «N3»
  solo los conoce la sesión: los toma de su cuerpo si son válidos y, si no, escribe «sin dato» y avisa.
  Una corrección conserva el «Plan aprobado» del PR, pero no su N3, que es de otro commit. El PR de cierre no lleva esas dos.
- **Un escalado de `implementar` guarda su rama** (#212). El publicador la sube sin PR, con las
  comprobaciones de `pr-listo` y nunca forzando, y el escalado lo dice en una línea fija de su
  cabecera, antes de `#### Pregunta`: `Rama guardada: \`B\` en \`SHA\`.`, «No había commits que
  guardar» o «Rama sin guardar» con su motivo. Guardar nunca impide escalar ni cuenta como `fallo`.
  Si el push da error, relee la rama: si llegó, cuenta como guardada. `menairos contexto` da en
  `continuacion` desde dónde sigue la tarea: `continua` o `avanzada` (la rama de GitHub contiene la
  guardada, P1 de Pedro) parten de ella; `borrada` parte de `main`; `reescrita` y `sin-registro`
  (una rama que ningún escalado registró) escalan sin trabajar. Un error de GitHub que no sea 404
  sale con 2. `sesion.yml` crea la rama local en esa cabeza antes de la sesión, sin checkout ni
  hooks; con ella, los ajustes llevan `git merge` y el bundle va desde la cabeza. El publicador lo
  recalcula desde los comentarios y git: acepta la rama remota solo si contiene la guardada y la
  punta que sube la contiene. Los finos no cambian. `corregir` y `cerrar` no guardan: quedan fuera.
- **Capturas del cierre de un proyecto web** (H2, T-16). Web es un stack con navegadores en
  `[instalacion]`. Solo las hace el cierre (`menairos informe N`, o `--capturas` en la sesión de
  `cerrar`): los tests de navegador llaman a `captura(page, "nombre")`, que solo escribe con
  `MENAIROS_CAPTURAS`, así que ninguna N1, N2, N3 ni CI hace capturas. El navegador de los tests
  solo llega al servidor local (un *proxy* que no existe para lo demás). Se aceptan solo PNG
  (`IHDR`, `IDAT` e `IEND`, sin metadatos), de 1 MiB y 1920×4320 como mucho, y 10 por cierre. Van en
  `docs/specs/hito-N/capturas/` y el informe las enseña en «Capturas»; si los tests fallan, ninguna.
  En Actions no van en el bundle: el workflow las copia al artefacto y el publicador sube las válidas
  que enseña el informe en un commit suyo, determinista; la rama de cierre solo puede tocar el
  informe y el YAML del N.1 (y `menairos.toml` al corregir), mirado commit a commit.
- **Issue de seguimiento del hito** (T-12): creado por la App y asignado a Pedro. Se reconoce por la
  marca `tipo=seguimiento` en la primera línea de su cuerpo, nunca por el título, y con la tarea
  `cierre` el publicador, `revisar`, `politica` y la fusión la exigen. El cuerpo entero es del
  script: la tabla de estado por tarea (sin títulos ni texto libre) y debajo los avisos («tarea
  local pendiente», «hito parado» y, desde T-11, «presupuesto agotado»). Las notas, en comentarios.

### Informe de revisión de la especificación, formato 2 (H2)

`docs/specs/revision-hito-N.md` sigue siendo el contrato entre `/validar-spec`, `menairos spec validar`
(E15), `menairos spec aprobar` y el informe del hito. **La CLI lee los dos formatos**: el de antes del
H2 no se convierte y vale como estaba. Si ese hito se valida otra vez, se conserva aparte, en
`docs/specs/revision-hito-N-anterior.md`, y el nuevo empieza con el prefijo `V2`.

- **Cuatro secciones:** Resumen (vueltas, hallazgos por clase, cuántos de Pedro, tiempo y paradas que
  saltaron), De Pedro, Resuelto y Sin resolver.
- **Cada hallazgo lleva:** id, clase, si es bloqueante y su caso (B1 a B4), dónde está, qué pasa, el
  cambio, en qué se apoya, de qué hallazgos depende, quién lo decidió y su estado. En los de Pedro
  (los de una clase suya y los que están en `de-pedro`, sea cual sea su clase), además, las opciones con su
  consecuencia y una recomendación. Quién lo decidió es `solucionador` o
  `pedro` si está `resuelto` o `descartado`, y `sin-decidir` en los demás estados. Los que decidió el
  solucionador dicen también si alguna revisión completa los ha visto después.
- **El id es `V4-R-13`:** la cuarta validación de ese hito, hallazgo 13. Una validación nueva sigue en el
  mismo fichero con el prefijo siguiente; nada se borra, porque sus decisiones son jurisprudencia.
- **Pedro responde en bloque y en texto:** `V4-R-13: b`, `revoco V4-R-12: …`.
- **Cómo se escribe (T-05).** El formato se distingue por su cabecera, `> **Formato:** 2. **Validaciones:** N.
  **En curso:** sí|no. **Actualizado:** fecha.`: `Validaciones` cuenta también las que no hallaron nada, y `En curso`
  dice si la última sigue corriendo. Un hallazgo es un elemento de lista con un campo por línea, y va a la sección de
  su estado: De Pedro (`de-pedro`, `aparcado`), Resuelto (`resuelto`, `descartado: motivo`) o Sin resolver (`abierto`,
  `sin-resolver`). En De Pedro van también los avisos de lo que ya decidió Pedro y dependía de un
  hallazgo revocado, antes de los hallazgos: un elemento de lista sin negrita, `- V2-R-05 dependía de
  V2-R-03, revocado` (o «de otro hallazgo», si no se sabe de cuál). Solo se avisa de lo que decidió
  Pedro; el aviso no cambia el hallazgo.

  ```markdown
  - **V2-R-13** · `docs/diseno.md` § Sección
    **Clase:** refuerza
    **Bloqueante:** B1
    **Qué pasa:** …
    **Cambio:** …
    **Opciones:**                  (solo en los de Pedro; con **Recomendación:** a)
    - **a)** Una opción. **Consecuencia:** lo que pasa
    **Apoyo:** …
    **Depende de:** ninguno        (o ids: V2-R-01, V2-R-02)
    **Decidido por:** solucionador
    **Revisión completa:** no      (solo en lo que decidió el solucionador)
    **Estado:** resuelto
  ```

- **Qué impide empezar otra validación:** que la última siga en curso o que quede un hallazgo `abierto`, `de-pedro` o
  `aparcado`; con `sin-resolver` sí se puede. Un informe del formato anterior solo se aparta si no tiene bloqueantes ni
  paradas abiertos, y nunca se pisa un `revision-hito-N-anterior.md` que ya exista.

| Estado | El solucionador decide | Es de Pedro | Pasa a depender de una pregunta de Pedro sin responder | Pedro responde | Pedro lo revoca | Pedro revoca otro del que depende | Acaba el bucle o la pasada corta |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `abierto` | `resuelto` o `descartado` | `de-pedro` | `aparcado`, si es delegable; si es de Pedro, `de-pedro` | no ocurre | no ocurre | igual | `sin-resolver` |
| `de-pedro` | no ocurre | igual | igual | `resuelto` o `descartado` | no ocurre | igual | igual |
| `aparcado` | no ocurre | `de-pedro` | igual | `abierto`, si ya no depende de ninguna sin responder; si no, igual | no ocurre | igual | igual |
| `resuelto` | igual | no ocurre | igual | no ocurre | `resuelto` o `descartado`, decidido por Pedro | `abierto`, si lo decidió el solucionador; si lo decidió Pedro, igual, con su aviso | igual |
| `descartado` | igual | no ocurre | igual | no ocurre | `resuelto` o `descartado`, decidido por Pedro | `abierto`, si lo decidió el solucionador; si lo decidió Pedro, igual, con su aviso | igual |
| `sin-resolver` | no ocurre | no ocurre | no ocurre | `resuelto` o `descartado` | no ocurre | `abierto`; si es un B3, igual: lo cierra Pedro | igual |

- **Revocar trae la decisión de Pedro:** el hallazgo queda cerrado con ella y el solucionador no vuelve
  a decidirlo. Lo que dependía de él y decidió el solucionador vuelve a `abierto` y lo mira la pasada
  corta. Lo que ya decidió Pedro no se reabre, pero el informe lo lista en De Pedro como «dependía de
  <id>, revocado», para que lo vea (decisión suya, 2026-12-19).
- **En `aparcado`, la respuesta es la de la pregunta de la que depende**, no una propia. Un hallazgo depende
  de una pregunta de Pedro cuando toca la misma pieza o sección que ella. Solo se aparca lo delegable: una
  pregunta de Pedro sigue en `de-pedro` aunque dependa de otra.
- **No se aprueba ni se publica** con un hallazgo `abierto`, `de-pedro` o `aparcado`, ni con un
  bloqueante `sin-resolver`, sean de la validación que sean. La excepción: un bloqueante `sin-resolver` de
  una validación anterior deja de impedirlo cuando la última ha acabado sin bloqueantes `sin-resolver`.
  Sigue en el historial tal cual. Un B3 `sin-resolver` no tiene excepción: lo cierra siempre Pedro. Un B3
  `abierto` sigue su clase, como cualquier otro, y el informe lo marca si lo decidió el solucionador.

### Cambios como diff (H2)

Al especificar el hito siguiente, o al reabrir una fase de un hito que empezó con diff, lo que cambia en
`producto.md` y `diseno.md` se escribe aparte, en `docs/specs/cambios-hito-N.md`: **añadido**, **modificado** o **quitado**, cada uno
con la sección a la que va.

| Estado del cambio | Se edita | Pedro aprueba la especificación | La sección de destino cambió entretanto |
| --- | --- | --- | --- |
| Propuesto | Sigue propuesto | Fusionado en su documento | Conflicto |
| Conflicto | Propuesto | No se aprueba | Igual |
| Fusionado | No ocurre: es otro cambio | Igual | Igual |

Hasta que se fusiona, manda el diff sobre el documento, y el bucle revisa el diff y lo que toca. Una
fase que el diff no toca no se reconfirma.

- **El hito que empieza con diff** lo apunta el estado de `/crear-spec`: el que abre `spec siguiente` y los
  posteriores. Uno abierto antes sigue sin diff, aunque se reabra una fase.
- **Cada cambio** dice su sección de destino por su documento y su ancla, y lleva la sección entera: un
  modificado y un quitado, la de ahora («Antes»); un añadido y un modificado, la nueva («Después»). El
  conflicto no se escribe: es un propuesto cuyo «Antes» ya no es el texto de su sección. Un fusionado se queda
  en el fichero como historial.

### Métricas de la especificación (H2)

Tiempo de Pedro, vueltas y pasadas, hallazgos por clase, cuántos le llegaron y qué porcentaje de lo
decidido al principio por el solucionador revocó. Salen del Resumen del informe de revisión, y
`menairos informe` las copia al del hito.

**El tiempo de Pedro** se mide con marcas de hora (decisión suya, 2026-12-19): la CLI anota cuándo se le
presenta cada bloque, en `/crear-spec` y en `/validar-spec`, y cuándo responde, y los suma. Es una cota
superior, porque cuenta sus pausas, y él puede corregirla en el informe.

**Cómo se escribe (T-11).**

- **Las marcas** van en `.menairos/metricas-hito-N.json`, con el resto de los ficheros del bucle:
  `tramos` (origen, bloque, presentado, respondido) y `revocados` (los que Pedro revocó y había
  decidido el solucionador: tras revocar, el informe solo dice que lo decidió Pedro, y sin esto no se
  podría calcular el porcentaje). Presentar un bloque que ya espera su respuesta no abre otro tramo;
  un tramo sin respuesta no suma y el informe lo dice. En `/validar-spec` las anota el propio bucle
  (abre el tramo `informe-V<n>` al llegar al informe y lo cierra `spec bucle responder`); en
  `/crear-spec`, `menairos spec tiempo presentar|responder BLOQUE`.
- **El Resumen** lleva, tras las líneas del bucle (`- V1: …`), seis líneas con etiqueta, que la CLI
  reescribe cada vez que guarda el informe: **Tiempo de Pedro**, **Vueltas**, **Pasadas**,
  **Hallazgos** (por clase), **Hallazgos que le llegaron a Pedro** y **Revocado por Pedro**. Las vueltas
  y las pasadas salen de las líneas del bucle. Le llegan los de una clase suya, los de `de-pedro` y lo que
  decidió él sin haberlo revocado. El revocado es `revocados` entre lo que decide ahora el solucionador
  y lo revocado (`1 de 3 (33 %)`, `sin dato` si no hay denominador).
- **Pedro corrige su tiempo** cambiando su línea por `N min (corregido por Pedro; medido: M min)`: la
  CLI la conserva, sigue poniendo al día lo medido y no la pisa. Una línea que no entiende, la deja como
  está.
- **`menairos informe N`** lee cada una de las seis líneas y las vuelve a escribir en la sección
  «Métricas de la especificación» del informe del hito; nunca copia el texto tal cual. Sin informe de
  formato 2 (o con uno que no cumple el formato), cada línea sale como `sin dato`, sin error.

### Etiquetas de GitHub

| Etiqueta | Quién la pone | Para qué |
| --- | --- | --- |
| `tipo:tarea`, `tipo:bug`, `tipo:idea` | Script de publicación / Pedro | Clase de issue |
| `critica` | Script de publicación | Revisor del plan, política de fusión |
| `modo:manual`, `modo:didactico`, `modo:automatico` | Script / Pedro | Cambia el modo de una tarea |
| `en-curso` | Orquestador, repaso / `/implementar` | Idempotencia; en automático la quita el publicador con `pr-listo` o `escalado` |
| `necesita-pedro` | Agente (en automático, el publicador, el job de fusión o el repaso) | Escalado; quitarla relanza |
| `aprobado-pedro` | Pedro | Desbloquea el check `politica` (solo cuenta si la pone su cuenta, para la cabeza actual) |
| `area:*` | Script de publicación | Paralelismo |

## Stack

- **Python 3.14 con uv**, ruff, pytest (con timeout), pyright y pre-commit con gitleaks: el stack
  ya probado con el método v2, que es la primera plantilla que Menairos ofrece (se come su propia
  comida). **[aceptada]**
- Bash solo para los hooks y los envoltorios mínimos; la lógica, en Python con tests. La excepción
  son los scripts N1–N3 de las plantillas (el reparto de rutas y el sello de la N2): el CI de un
  proyecto no tiene la CLI de Menairos y el contrato sirve para cualquier lenguaje; tienen tests,
  y uno compara su reparto con el de la CLI.
- Dependencias mínimas: lectura de TOML de la biblioteca estándar, un validador de JSON Schema y
  un lector de YAML. Todo lo de GitHub, por `gh api`.

### Calidad

- **Niveles de tests N1–N3**, como en el método v2: N1 por commit (ruff, pyright, tests del área),
  N2 al final de cada turno (rápida con sello), N3 antes del push.
- **La suite ordinaria (N1–N3) usa dobles y ningún test suyo llama a GitHub**: los dobles de GitHub
  tienen tope (`RunawayLoop`), y `tests/test_sin_github_real.py` vigila que solo el envoltorio lance
  `gh`. Los tests de la demo del H0 que ya hay en `tests/demo/` también van con el doble y corren en
  la N3.
- **Las pruebas de la demo del H1 (`tests/demo/test_h1_*.py`) son pruebas externas** (decisión de
  Pedro, R-18): fuera de N1–N3, se lanzan con su propia orden (`uv run pytest tests/demo/test_h1_….py`,
  la que da la validación funcional de `specs/hito-1.md`) contra el repo de la demo y con sus
  credenciales propias. **Cómo quedan fuera de la N3** (T-20, T-20-D4): llevan el marcador
  `externa` (registrado en `pyproject.toml`), y `tests/conftest.py` las salta salvo con
  `MENAIROS_PRUEBAS_EXTERNAS=1`; solo a ellas les quita las barreras de `gh` y de la máquina real
  (las otras fixtures `autouse` siguen). La orden completa es
  `MENAIROS_PRUEBAS_EXTERNAS=1 uv run pytest tests/demo/test_h1_….py`, con la sesión de `gh` de
  Pedro. Los dos tests de la demo del H0 no son externos y siguen en la N3.
- **Repos de prueba:** `menairos-prueba` para las pruebas de cada tarea con Actions y la App durante
  el H1, y un repo nuevo para la demo del H1, creado en la propia demo.
- Las **comprobaciones deliberadas** del punto 11 van en el manifiesto de cada plantilla; las que
  ve la N3 (formato, tipos y un test que falla) las prueba un test lento sobre un proyecto
  generado, y todas las provoca `menairos entorno comprobaciones` (T-13 del H0).

## Entornos

| Entorno | Modo por defecto | Cómo llega Menairos |
| --- | --- | --- |
| Local (WSL2) | Solo las tareas `donde: local` | CLI con `uv tool install` desde la etiqueta; el plugin, por el `.claude/settings.json` del proyecto |
| Nube de Claude Code | Manual y didáctico | El script de entorno instala la CLI y el plugin antes de que arranque Claude Code |
| GitHub Actions | Automático | El workflow reutilizable clona Menairos en su propio commit e instala desde ahí la CLI y el plugin |

Son entornos por defecto (`[entornos]` de `menairos.toml`), no una restricción; solo `donde: local`
obliga a trabajar en local. Las tareas programadas de Claude Code son la alternativa configurable al
modo automático, mientras estén en vista previa.

### Proyectos web (H2)

| Entorno | Dependencias de Node | Navegadores para `test:e2e` | Base de datos |
| --- | --- | --- | --- |
| Local | Las instala `/preparar-entorno`, que comprueba Node | Los instala `/preparar-entorno` | SQLite. Si Docker entra, los servicios los arranca Pedro |
| CI | Las instala el job `ci` | Los instala el job `ci` | SQLite. Si Docker entra, los arranca el propio job |
| Sesión automática | Un paso sin modelo, antes de la sesión | El mismo paso | SQLite: la sesión no llega por `localhost` a un servicio de otro paso |
| Nube de Claude Code | El script de entorno | Sin verificar | SQLite. Docker, sin verificar (`abiertas.md`) |

Las tres incógnitas de la sesión automática, verificadas en T-03 (`specs/hito-2.md`, anexo): por
`localhost` no se llega a un servicio de otro paso; sin red, el *headless shell* y el Firefox de Playwright,
instalados antes, abren un servidor de la misma orden (el Chrome del runner no arranca); y el registro de
npm sigue cerrado.

### El propio repo de Menairos en el H2

- **Construcción mixta** (decisión de Pedro, 2026-12-19): `modo.defecto = "automatico"`. A mano van las
  tareas que tocan los workflows (la App no tiene ese permiso), el *sandbox* o `politica`, y la
  plantilla `typescript-node`, porque la sesión no llega al registro de npm.
- **Las sesiones automáticas usan la v3.1.1 publicada**, no el código que están cambiando.
- **Nada arranca al fusionar la especificación:** hacen falta antes la App, sus secretos y los workflows
  finos, que pone Pedro.

### Local y nube

**Disponibilidad del plugin (verificada en T-04 del H0; decisión de Pedro, 2026-11-26):**

- *Local:* basta con el `.claude/settings.json` del proyecto, que declara el marketplace de
  Menairos fijado a la versión de `menairos.toml` y habilita el plugin; carga tras aceptar la
  confianza en la carpeta.
- *Nube de Claude Code:* el `.claude/settings.json` del repo no basta (las sesiones en la nube no
  instalan los plugins que declara). El script de entorno de la nube instala la CLI y el plugin
  antes de que arranque Claude Code (`claude plugin marketplace add "pdromer0/menairos#v<versión>"`,
  sin ref en una versión previa como `3.0.0-dev`, y `claude plugin install menairos@menairos`);
  `menairos entorno` lo genera con las plantillas, la capa nube lo comprueba y Pedro lo pega en el
  entorno.
- *Actualizaciones:* **en local**, la CLI se reinstala con `uv tool install --reinstall` y el
  plugin se pasa de versión como dice `manual.md`, con una sesión nueva (o `/reload-plugins`); no se
  actualizan solos. **En la nube**, los dos llegan cuando se repite el script de entorno: al
  cambiarlo (basta un comentario), al cambiar los dominios permitidos o a los 7 días más o menos;
  después hace falta una sesión nueva.
- *Plan B, probado como respaldo:* `/preparar-entorno` copia los ficheros del plugin a `.claude/`
  del proyecto (como hacía el método v2 con sus skills) y `/actualizar-menairos` los mantiene al
  día; se usaría si el script de entorno dejara de servir.
- *Alternativa sin probar:* subir el plugin a la cuenta de claude.ai, cuyos plugins llegan a las
  sesiones en la nube (una sola versión para todos los proyectos, subida a mano).

### GitHub Actions

**El plugin y la CLI (decisión de Pedro, tema 3 de `specs/hito-1-preparacion.md`; T-06 y T-07):** un
solo commit de Menairos para todo. El workflow reutilizable clona Menairos en `job.workflow_sha`,
instala la CLI desde esa copia y pasa la carpeta a `claude-code-action` como `plugin_marketplaces`
(ruta local). Así workflow, CLI, plugin y acciones fijadas son el mismo commit. Tras cada sesión, el
job falla si el `init` del `execution_file` no trae el plugin y la skill pedida: T-26 vio que, sin
el plugin, la sesión acaba en verde.

**La barrera (decisión de Pedro, tema 5; T-06):** el *sandbox* de Claude Code, impuesto por Menairos
con `--settings` (un fichero que escribe `menairos sesion ajustes` fuera del proyecto) y
`--setting-sources user`, para que el `.claude/settings.json` del proyecto no se lea: las listas de
ajustes se combinan entre ámbitos. `harden-runner` **queda descartado**: publica su informe en un log
público, la lista de destinos no era exhaustiva y tendría que permitir `github.com`. El workflow
reutilizable es `sesion.yml`:

- `sandbox.enabled`, `failIfUnavailable: true`, `allowUnsandboxedCommands: false` y
  `autoAllowBashIfSandboxed: false`; en ubuntu-24.04, un perfil de AppArmor solo para
  `/usr/bin/bwrap`, nunca el `sysctl` (T-06-D12);
- la red de Bash llega solo a los dominios de las reglas `WebFetch` (`pypi.org` y los de
  documentación de las plantillas y de `sesion.dominios_documentacion`), porque el *sandbox* combina con su red los dominios de las
  reglas de permisos (T-06-D19); las dependencias se instalan antes, en un paso previo;
- `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1` y `sandbox.credentials` negando `GITHUB_TOKEN` y `GH_TOKEN`;
- modo `dontAsk` con `allow` para las órdenes del contrato de la plantilla, `git` local, `menairos`
  y las ediciones dentro del proyecto (nunca en `.claude/`); la acción informa el modo `default`, que
  sin nadie que conteste deniega igual (T-06-D14);
- `WebFetch` solo a esos dominios y `WebSearch` denegado; `--strict-mcp-config`;
- la sesión usa el `GITHUB_TOKEN` del job en lectura: la clave de la App no entra en el job
  (T-06-D10);
- en Actions, ningún hook del plugin ejecuta código del proyecto ni `git`, porque los hooks corren
  fuera del *sandbox* (T-06-D9);
- **lo que corre fuera del *sandbox* es de root** (T-06-D20). Con el borrado de credenciales, Bash
  puede escribir en `$HOME`, `$RUNNER_TEMP`, `/tmp` y `/opt`. Por eso la CLI (sin modo editable),
  su Python, la marketplace del plugin y los ajustes van en `/usr/local/lib/menairos`, de root.
  Los hooks llaman a la CLI por su ruta, y los pasos de después de la sesión corren con `PATH` y
  `HOME` de root y sin el `site-packages` del usuario;
- desde Bash no se pueden escribir `scripts/`, `.github/`, `.claude/` ni `.git/config` (con
  `Edit` y `Write` sí, salvo `.claude/`). Claude Code crea en el proyecto los ficheros que protege:
  los *dotfiles* del *sandbox* y, por el borrado, `package.json`, los ficheros de bloqueo y los
  `.env`. Por eso el ciclo hace `git add` por rutas, usa la N1 con rutas y no la N2 (T-06-D21), y
  el paso del bundle rechaza la rama que los traiga (T-06-D22);
- los subagentes van en primer plano (`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS`): la acción deja de
  leer en el primer `result` (T-06-D24);
- `allowed_bots: menairos-agente[bot]` siempre; la telemetría no se apaga.

**Una sesión por intento** (T-06): el workflow fino del proyecto llama por `@SHA` a tres
reutilizables de Menairos, porque un `./` anidado buscaría el workflow en el proyecto (T-06-D34).
`preparar.yml`, sin modelo, fija el `main` del que parte la sesión, la tarea y los topes.
`sesion.yml` sigue `automatico.md`, sin puertas ni push, y deja un artefacto con `salida.json`
(completado por `menairos salida completar`) y `rama.bundle` (`menairos sesion bundle`); con `cerrar`,
además, `capturas/` (`menairos sesion capturas`, T-16).
`publicar.yml` lo publica aunque la sesión falle. Una tarea que necesite escribir `scripts/` o
`.github/` desde Bash escala (T-06-D30).

**Lo que verificó T-26 del H0** (`claude-code-action` v1.0.291 en un repo de prueba; el detalle, en
el anexo de `hito-0.md` y en `specs/hito-1-notas.md`):

- **El plugin:** hacen falta `plugin_marketplaces` y `plugins`; el `.claude/settings.json` del repo
  no basta. Una URL de marketplace no admite referencia y coge la rama por defecto: por eso el H1 usa
  la ruta local.
- **Sesiones largas y consumo:** 24,1 minutos (`duration_ms`) con el token OAuth de Max y
  `timeout-minutes: 45`; una orden de Bash de más de 120 s necesita `BASH_DEFAULT_TIMEOUT_MS`. El
  consumo sale del mensaje `result` del `execution_file`: `modelUsage` (`usage` omite el modelo
  secundario) y `total_cost_usd`. La cuota de Max gastada no aparece en el log.
- **Destinos de red** observados del job del agente (con `harden-runner` en `audit`): ya no deciden
  nada, porque la barrera es el *sandbox*; la lista queda en el anexo de `hito-0.md`.
- **Codex como check:** viable (`failure` con un hallazgo, `success` con «Didn't find any major
  issues»), pero la señal limpia es una frase y no un contrato. Aplazado (tema 1 de la preparación):
  `abiertas.md` y `hitos.md`, «Más adelante».
- **Verificado en T-06** (`claude-code-action` v1.0.296, Claude Code 2.1.337; anexo de
  `specs/hito-1.md`): los hooks en Actions sin git, sin `CLAUDE_CODE_REMOTE` (no existe allí); una
  sesión de 28 minutos; la N3 y `git` dentro del *sandbox*; que el borrado quita
  `CLAUDE_CODE_OAUTH_TOKEN`; qué rechaza `dontAsk`; que el proyecto no afloja la barrera, y que sin
  plugin el job falla.

## Coste

- Infraestructura: **0 €**. Repos públicos, minutos de Actions gratis, sin servicios externos.
- Modelos: las suscripciones que ya existen (Claude Max y Codex Pro), sin API keys de pago por
  uso. El control de cuota es el del punto 17 (ADR 0029): el presupuesto se cuenta en sesiones, con
  un tope diario activo desde el principio; los tokens (`modelUsage`) se apuntan para informar. Para
  el criterio de cuota del piloto, Pedro anota el uso de Max al empezar y al acabar el hito.
- Único coste condicional: GitHub Pro, solo si un proyecto privado va en modo automático.

## Riesgos

| Riesgo | Mitigación |
| --- | --- |
| El plugin no llega a la nube o a Actions | En la nube lo instala el script de entorno (verificado en T-04); en Actions, por ruta local desde el commit del workflow, comprobando el `init` porque sin él la sesión acaba en verde (verificado en T-26; «Entornos»); plan B probado como respaldo |
| El token OAuth de Max no sirve para sesiones largas en Actions | Verificado: 24,1 min en T-26 y 28 min en T-06, sin cortes; una cuota agotada a mitad de sesión es un fallo de infraestructura que el repaso relanza. Si fallara, el modo automático corre en tareas programadas de Claude Code o en local |
| Una sesión secuestrada escribe en GitHub | La sesión nunca tiene token de escritura: lo que produce solo lo escribe el publicador, que valida rama y `salida.json`; `politica` comprueba que `aprobado-pedro` lo puso Pedro |
| El agente saca datos por la red o con un token | *Sandbox* impuesto con `--settings`, red de Bash limitada a `pypi.org` y los dominios de documentación, borrado de credenciales y sesión sin token de escritura, verificados en T-06; `harden-runner` descartado |
| La revisión de Codex no se puede convertir en check | Viable (T-26), pero su señal es una frase: Claude es el revisor bloqueante; Codex como check o como segunda opinión, aplazado con su disparador |
| Las funciones en vista previa cambian (tareas programadas, Agent Teams) | No son la opción por defecto; quedan como alternativas configurables |
| El método crece demasiado antes de tiempo | El sistema de módulos: cada pieza entra con su disparador |
| El solucionador decide algo que era de Pedro (H2) | Lista cerrada de clases y la duda es de Pedro; el revisor mira todo otra vez en la vuelta final, y el informe marca lo que ninguna revisión completa ha visto; el informe lista cada decisión, Pedro puede revocarla y el porcentaje revocado se mide |
| Un plugin de terceros ejecuta código fuera del *sandbox* (H2) | Fijado al SHA de un commit y revisado antes de admitirlo; sin eso, no carga en ningún modo |
| La web no cabe en la sesión automática: registro, navegadores o servicios (H2) | La primera tarea web lo verifica antes de construir nada; sin Docker, los datos van en SQLite |
| La N3 del propio Menairos no pasa en una sesión automática, donde no se ha probado nunca (H2) | La primera tarea automática del H2 es pequeña y sirve de prueba; si falla, esas tareas se hacen a mano |
