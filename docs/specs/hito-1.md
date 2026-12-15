# Hito 1 — Modo automático

> **Estado:** borrador (2026-12-04). Tareas: `hito-1.tareas.yaml`. Objetivo,
> criterios de salida y demo funcional: `../hitos.md`.
> Entradas: `hito-1-preparacion.md` (decisiones de Pedro, temas 1 a 13), `hito-1-notas.md` (T-26)
> y el informe del H0 (`hito-0/informe.md`). La tabla del final dice dónde queda cada decisión de
> la preparación.

## Objetivo

Con el H1 terminado, un hito de un proyecto se construye en modo automático en GitHub Actions. El
orquestador elige y lanza las tareas. Una sesión sin token de escritura las planifica, implementa y
revisa. Un publicador sube su resultado y abre el PR. Los checks `ci`, `revision` y `politica`
deciden la fusión, que hace un job por REST. Pedro solo responde escalados, aprueba las críticas y
revisa el cierre.

Es el paso que pide el problema de `producto.md` §2: hoy Pedro está en todas las puertas. Cubre
CU-07 a CU-09 y CU-10 completo, y deja Menairos listo para el piloto.

## Cómo se trabaja en este hito

- **Todo el H1 se construye en modo manual**, con `/implementar` (tema 13). El primer uso real del
  modo automático es el piloto.
- **Las pruebas de cada tarea con Actions y la App van a `menairos-prueba`.** El repo de la demo
  es nuevo y se crea en la propia demo (T-20).
- **Versiones y rutas de la API.** Esta especificación nombra la acción y la capacidad que hace
  falta. La tarea que las usa fija la versión exacta y el SHA, y los verifica con herramientas: la
  documentación oficial y `git ls-remote` sobre el repo público de la acción, nunca de memoria. Lo
  ya verificado en `hito-1-preparacion.md` no se repite.
- **Esfuerzo máximo `high`.** Ninguna tarea ni sesión va con `xhigh` ni `max` (tema 9).
- **Si falla una verificación pendiente** (T-06), la tarea para y escala, y no rediseña lo que
  decidió Pedro (decisión de Pedro).
- **Versión del hito: v3.1.0.** Los cambios de `menairos.toml` son compatibles: campos nuevos con
  valor por defecto, y el enum de `esfuerzo` no cambia (`abiertas.md`).

## Cambios sobre el diseño

Esta sección **manda sobre `diseno.md` y sobre los ADRs mientras T-01 no los ponga al día**.
`diseno.md` no se reabrió en `/crear-spec` porque no sigue la plantilla (lección en
`proceso/lecciones.md`).

| Dónde | Lo que decía | Lo que vale ahora | Origen |
| --- | --- | --- | --- |
| `diseno.md` 2.4, ADR 0009 | El orquestador lanza `implementar` con `workflow_dispatch` | La sesión va en la misma ejecución del orquestador, como un job más que llama al workflow reutilizable. La App no necesita `actions: write` | Tema 6.1 |
| `diseno.md` 2.4 | La sesión de `implementar` abre el PR | La sesión nunca tiene token de escritura: deja una rama (*git bundle*) y `salida.json`, y el publicador, en otro job, hace el push y abre el PR | Tema 2 |
| `diseno.md` 2.2 y 3.1, ADR 0013 (punto 17) | Al 100 % del presupuesto, pausa con `MENAIROS_PAUSA` y aviso | El orquestador no lanza y avisa en el issue de seguimiento. `MENAIROS_PAUSA` solo la escribe Pedro. El presupuesto se cuenta en sesiones, y el tope diario actúa desde el principio, también en modo observación | Temas 6.2 y 9.1 |
| `diseno.md` 2.4 | Todos los workflows comprueban primero `MENAIROS_PAUSA` | La pausa solo para lo que lanzan el orquestador y el repaso; lo que disparan los eventos de un PR abierto y `cerrar` sigue (§3.1). No es un freno de emergencia | Decisión de Pedro, 3.ª validación, R-17 y R-18 |
| ADR 0013 y `diseno.md` 3.1 | Esfuerzo configurable (`low` a `max`) | Máximo `high`: la CLI rebaja lo que pase de `high` y avisa. El enum se recorta en la próxima versión mayor | Tema 9.3 |
| `diseno.md` 2.1 y 2.4, ADR 0017 | En Actions, el plugin llega por la URL del marketplace, sin referencia | Un solo commit de Menairos para todo: el workflow clona Menairos en `job.workflow_sha`, instala la CLI desde ahí, pasa la carpeta como marketplace local y comprueba que el SHA es el de la versión de `menairos.toml` | Tema 3 |
| `diseno.md` §8 y 2.4, `abiertas.md` | `harden-runner` en `audit` hasta pasar a `block` | Descartado. La barrera es el *sandbox* de Claude Code, que impone Menairos con `--settings` | Tema 5 |
| `diseno.md` 2.4, ADR 0010 | Auto-merge por *squash* (el de GitHub) | **Fusión automática**: un job con el token de la App fusiona por *squash* con REST. **No es el auto-merge de GitHub**, que no se puede activar por REST (verificado en la documentación de la API, 2026-12-04) | Tema 7 y decisión de Pedro |
| ADR 0010, `diseno.md` 3.1 (`segunda_opinion_critica`) | Codex como segunda opinión en las críticas | Aplazado: en el piloto, las críticas pasan por Pedro. El ADR 0010 no se sustituye | Tema 1 |
| ADR 0012, `diseno.md` 3.1 (`resumen_aprendizaje`) | Resumen de aprendizaje en el informe | Aplazado (`hitos.md`, «Más adelante») | Tema 1 |
| ADR 0012 | `/cerrar-hito --aprobar` abre el N.1 | Igual, y además: `cerrar` prepara el informe en Actions, `--aprobar` lo lanza siempre Pedro, y los ajustes que acepta entran con el PR de cierre (3.ª validación, R-04) | Tema 10 |
| `diseno.md` 2.4 (`cerrar`) | `cerrar` abre la tarea de cierre | `cerrar` lanza una sesión que hace las ✅ y escribe el informe, y el publicador abre el PR de cierre | Tema 10.1 |

## 1. Base

Lo que necesita cualquier sesión automática: la documentación al día, el filtro de confianza, el
contrato de salida, el publicador y la sesión en Actions.

### 1.1 Puesta al día de la documentación

T-01 va la primera del tramo y no bloquea a las demás.

- **`diseno.md`.** Sus secciones se renombran a las de la plantilla: Arquitectura, Componentes,
  Datos, Riesgos, Stack, Coste y Entornos (las de `spec_phases.py`). Se reescribe con «Cambios
  sobre el diseño» y se actualizan todos los enlaces a esas secciones (`hito-0.md`, ADRs y demás).
  `spec validar` queda en verde, y la simulación del cierre de las fases 4, 5 y 6 no da problemas.
- **ADRs.** Los aceptados no se editan. Se escriben ADRs nuevos que sustituyen a 0009, 0012, 0013
  y 0017, más uno para la fusión automática (tema 7) que cita 0010, 0016 y 0026. Los sustituidos
  pasan a «Sustituida por …» en su estado, y el índice se actualiza.
- **`abiertas.md`.**
  - Se cierran las preguntas que resuelve la preparación: `harden-runner` (descartado, tema 5) y
    el id de la App (T-03).
  - La del plugin en Actions **no la toca T-01**: es solo de T-06 (decisión de Pedro, R-31), que la
    cierra entera en su PR y en su anexo, como dice R-16. Se cierra la instalación (tema 3) y las
    verificaciones pendientes (hooks, sesiones de más de 24 minutos) con su resultado, y «dos
    sesiones a la vez» pasa al disparador de paralelismo 2 de `hitos.md`.
  - La de Codex como check queda con el aplazamiento del tema 1.
  - Se mantienen las dos notas de la especificación: (a) `xhigh` y `max` se eliminan del enum de
    `esfuerzo` en la próxima versión mayor; (b) la pregunta de `--comprobar` estricto no vuelve,
    porque su fila de «Más adelante» en `hitos.md` tiene disparador.
- **Arreglos de documentación heredados:**
  - las líneas desfasadas que lista el #72 (README, `hitos.md` del H0 y demás);
  - las líneas desfasadas de `hito-1-notas.md` («Líneas que quedan desfasadas»);
  - en el manual, cómo se pasa a una versión nueva con el marketplace fijado (`#vX.Y.Z`), verificado
    con `claude plugin`;
  - el procedimiento para publicar un parche (issues sueltos, Release), documentado sin orden nueva.
- **Calidad en `diseno.md`** (R-18), en la sección donde quede, que fija T-01 (3.ª validación,
  R-15): la suite ordinaria (N1–N3) usa dobles y ningún test suyo llama a GitHub; los de
  `tests/demo/` son pruebas externas, fuera de N1–N3, con su orden y sus credenciales propias.
- **`producto.md` §8** (R-19): los criterios de éxito del piloto se miden en el piloto, no en el H1,
  como dice `hitos.md`. El H1 se acepta con la demo y sus criterios de salida.

### 1.2 Arreglos de código heredados

T-02, independiente del resto:

- reglas `deny` para `git push --prune` y `git push --mirror` en `.claude/settings.json` y en la
  plantilla;
- `menairos spec siguiente` lee también `docs/specs/hito-N+1-*.md`, y `/crear-spec --siguiente` los
  da como entrada sin que Pedro tenga que decirlo;
- `menairos cierre N --aprobar` comprueba que la etiqueta nueva es `v` + la versión de los ficheros
  de versión que tenga el proyecto (`pyproject.toml` y `plugin.json`), y si no, para; un proyecto sin
  `plugin.json` no falla por eso (decisión de Pedro, 2.ª validación, R-09);
- el `$id` de los esquemas apunta a la etiqueta de la versión, no a `main`.
- P17 (reintentos de los `GET` que agotan el tiempo) reconoce también un «TLS handshake timeout»:
  al revisar el parche, uno en una lectura de `menairos entorno --comprobar` salió como error al
  primer intento (tema 12).

### 1.3 Filtro de confianza

T-03 (Corrige T-26-D6, #69).

- `is_trusted` acepta a la App solo si coinciden el login `menairos-agente[bot]`, el tipo `Bot` y el
  id del usuario bot (362780672) o `performed_via_github_app.id` (5980951). Los ids salen de
  `menairos.toml` o de una constante con su test, nunca de un parámetro libre.
- `menairos contexto` solo pasa al modelo los comentarios de la App que llevan su marca
  estructurada. Un comentario de la App sin marca se descarta como uno ajeno (tema 2).
- Va antes que cualquier sesión automática que lea texto de GitHub: T-06 depende de ella.

### 1.4 Contrato `salida.json`

Lo que la sesión entrega al publicador (tema 4). Es un esquema JSON nuevo en
`src/menairos/esquemas/`, como `menairos`, `tareas` y `decisiones`.

- Campos:
  - `version` del esquema, `tarea`, `issue`, `papel` (`implementar`, `corregir`, `revisar` o
    `cerrar`) e `intento`;
  - `resultado`: `pr-listo`, `escalado`, `plan-rechazado`, `revisado` o `fallo`, con su `motivo`;
  - `plan` (texto) y `revision_plan` (informe y ronda);
  - `revision`: el veredicto (`aprobado` o `cambios`), su informe, las decisiones del fichero de
    la tarea que marca el revisor (§2.1) y `sha`, la cabeza revisada (R-26). El `sha` no lo escribe
    el modelo: lo pone el workflow con el commit que sacó para la sesión;
  - `escalado`, con el formato del punto 15 (§4.1);
  - `pr`: título y cuerpo con la plantilla y sus métricas;
  - `metricas` de la sesión.
- Variantes por papel (R-02):
  - `revisar`: `resultado` es `revisado` o `fallo`; `revision` es obligatoria con `revisado`, y no
    lleva `plan` ni `pr`;
  - `cerrar` (la sesión de §5.1): `resultado` es `pr-listo` o `fallo`; el `pr` es el de cierre, y
    no lleva `plan`, `revision_plan` ni `revision`;
  - `implementar` y `corregir`: no llevan `revision`, y no usan `revisado`.
- Sin claves desconocidas, con textos de longitud acotada. La rama no va en el fichero: el
  publicador la deduce del issue, o del hito, con `closing_branch`, en las sesiones del cierre.
- **Con `papel: cerrar`** (3.ª validación, R-03), `issue` es el issue de seguimiento del hito (§3.2)
  y `tarea`, un valor fijo de cierre que fija T-04. El workflow `cerrar` los pasa como entradas, y
  en ese issue de seguimiento van el comentario de fallo de §1.8 y las métricas de la sesión.
- **La misma identidad vale para `revisar` y `corregir` sobre el PR de cierre** (3.ª validación,
  R-25): los workflows que las lanzan pasan como entradas el issue de seguimiento y la tarea fija de
  cierre, y el publicador valida con ellas. La rama es la de `closing_branch` del hito, y una
  corrección solo la actualiza por avance rápido (§1.5).
- `menairos salida validar FICHERO` sale con 0, 1 (con los motivos) o 2, como `spec validar`.
- El consumo no lo escribe el modelo: lo saca el workflow del `execution_file` (§4.2).

### 1.5 Publicador

Tema 2: el único que escribe lo que produce una sesión del modelo (decisión de Pedro, 2.ª
validación, R-15 y R-16). Los jobs sin modelo que también escriben están en «Jobs deterministas
con token de escritura», al final de esta sección.

- Es un job aparte, en un runner limpio, con la CLI fijada (la del commit de Menairos del workflow)
  y el token de la App pedido al final (`contents`, `pull_requests`, `issues` y `checks` en
  escritura). **No ejecuta nada del repo**: ni hooks de git, ni scripts, ni la N3.
- Recibe el artefacto de la sesión: el *git bundle* de la rama y `salida.json`, y nada más, porque
  en un repo público lo descarga cualquiera con sesión en GitHub.
- `menairos publicar` valida primero que `salida.json` cumple su esquema y que la rama del bundle
  es la del issue o, con la tarea fija de cierre en las entradas, la de `closing_branch` del hito
  (§1.4, 3.ª validación, R-25). **La referencia son las entradas del workflow** (decisión de Pedro, 2.ª
  validación, R-04): si `issue`, `tarea`, `papel` o `intento` de `salida.json` no coinciden con
  ellas, el fichero se trata como inválido (§1.8). Lo que sube depende del papel y del resultado:

  | Papel o resultado | Lo que sube |
  | --- | --- |
  | `implementar` con `pr-listo` | La rama nueva, que tiene que partir del `main` esperado; abre el PR |
  | `corregir` con `pr-listo` | Solo un avance rápido sobre la cabeza actual del PR; en el PR de cierre, de la rama de `closing_branch` (R-25) |
  | `revisar` | Ningún bundle: solo el comentario de revisión y el check `revision`, en el `sha` revisado. Si la cabeza del PR ya no es ese `sha`, ni check ni comentario de revisión, solo las métricas (R-26) |
  | `cerrar` con `pr-listo` | La rama de cierre del hito, que tiene que partir del `main` esperado; abre el PR de cierre (§5.1) |
  | `fallo`, `escalado` o `plan-rechazado` | Ningún código: solo los comentarios (el reintento empieza limpio) |

  Además publica los comentarios estructurados (plan, veredicto, escalado, métricas) con su marca
  y las etiquetas, y crea su check. Quita `en-curso` con `pr-listo` y con `escalado` (§3.1, R-27).
  **Nunca hace push forzado.** Lo que no encaja en la tabla (una
  rama que no parte del `main` esperado, una corrección que no es avance rápido, un bundle en una
  revisión) no se sube.
- Corre también si la sesión falla: el plan y el veredicto quedan en el issue, y el reintento parte
  del plan aprobado de ese comentario, si lo hay, y de una rama limpia (§4.3).
- **No activa ninguna fusión**: la fusión es de §2.3.

#### Jobs deterministas con token de escritura

Decisión de Pedro, 2.ª validación, R-15 y R-16. Cada job pide el token de la App solo con estos
permisos de escritura:

| Job (tarea) | Qué escribe | Permisos de la App en escritura |
| --- | --- | --- |
| Publicador (T-05) | Lo que produce una sesión: rama, PR, comentarios, etiquetas y su check | `contents`, `pull_requests`, `issues` y `checks` |
| `politica` (T-09) | El check `politica` y la asignación del PR a Pedro | `checks` y `pull_requests` (la asignación va por la API de issues, pero en un PR basta `pull_requests`; con solo `issues`, GitHub da 403: A0 de T-09) |
| Fusión (T-10) | La fusión, la actualización de la rama, `revision` conservado y `necesita-pedro` a la tercera ronda | `contents`, `pull_requests`, `checks` e `issues` |
| Orquestador (T-11) | `en-curso`, la asignación de las tareas locales y los avisos | `issues` |
| Seguimiento (T-12) | El issue de seguimiento y su tabla | `issues` |
| Repaso (T-13) | `en-curso`, `necesita-pedro` y el escalado de un cierre fallido (§5.1), el recordatorio y el lanzamiento del job de fusión (§2.3) y de `cerrar` | `issues` |
| `preparar-cierre` (T-18) | La marca de lanzamiento de `cerrar` en el issue de seguimiento, desde su evento o desde el repaso | `issues` |
| `pedir-correccion` (T-18) | El `workflow_dispatch` del fino `cerrar` que pide la corrección del PR de cierre, sin secretos ni checkout | Ninguno: el `GITHUB_TOKEN` con `actions: write` |

**Regla común:** ninguno de estos jobs ejecuta nada del repo (ni hooks de git, ni scripts, ni la
N3), como el publicador. Cada tarea lo comprueba en su workflow.

### 1.6 Sesión de implementar en Actions

T-06, workflow reutilizable `implementar`.

- **Una sesión por intento** (tema 4): el ciclo de `/implementar` sin las puertas de Pedro y sin
  push.
  - Fases: plan de 8 apartados, `revisor-plan` como subagente cuando la tarea lo pide (al segundo
    rechazo, escala), implementación, `/code-review`, anexo, una sola N3 y `salida.json`.
  - El modo automático va en un texto aparte de la skill, como `siguiente.md`. La skill no para con
    `modo.efectivo = automatico` cuando corre en Actions.
  - `menairos contexto` reconoce Actions por `GITHUB_ACTIONS`.
- **Credenciales** (tema 2):
  - el token de la App, de solo lectura (`contents`, `issues` y `pull_requests` en lectura);
  - `GITHUB_TOKEN` con `contents: read`;
  - `allowed_bots: menairos-agente[bot]` siempre en la acción.
- **Barrera** (tema 5), en la configuración que pasa el workflow con `--settings`, no en el repo:
  - `sandbox.enabled`, `failIfUnavailable: true` y `allowUnsandboxedCommands: false`;
  - la red de Bash sin dominios (`uv sync` va en un paso previo, PyPI solo si la N3 lo pide);
  - `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1` y `sandbox.credentials`, que niega `GITHUB_TOKEN` y
    `GH_TOKEN`;
  - modo `dontAsk` con `allow` para las órdenes del contrato de la plantilla, `git` local y
    `menairos`;
  - `WebFetch` solo a los dominios de documentación que declare la plantilla del stack (campo nuevo
    del manifiesto, con `pypi.org`), y `WebSearch` denegado;
  - `bubblewrap` y `socat` instalados en el runner;
  - la telemetría no se apaga.
- **Plugin** (tema 3): el workflow clona Menairos en `job.workflow_sha`, instala la CLI desde esa
  copia y pasa la carpeta como marketplace local. Tras la sesión, el job falla si el `init` del
  `execution_file` no trae el plugin y la skill pedida, porque sin plugin la sesión acaba en verde
  (T-26).
- **Topes** (tema 4):
  - el del job es la suma de `plan` e `implementacion` (`timeout_min` y `max_turnos`);
  - el del paso de la sesión es algo menor, para que el publicador llegue a correr;
  - `BASH_DEFAULT_TIMEOUT_MS` según lo que tarda la N3.
- **Antes de nada:** `menairos entorno --comprobar --raiz ../menairos-prueba` en verde; el repo lo
  prepara Pedro (R-20, «Decisiones de Pedro»).
- **Versión en `menairos-prueba`** (decisión de Pedro, R-34): una versión `-dev` con `--ref`, como
  en la demo (R-10). El generador con `--ref` llega en T-07, así que en T-06 el workflow fino de
  `implementar` se escribe a mano con el SHA del commit de la rama de T-06, que es lo que hará
  `--ref`; luego lo sustituye el generador de T-07. El commit que se prueba se identifica por
  `job.workflow_sha`: el workflow lo escribe en el log y va al anexo.
- **Verificaciones pendientes, lo primero de la tarea:**
  - los hooks del plugin (`SessionStart`, `Stop` con la N2, anti-bucle) dentro de Actions;
  - que tras el tope del paso corren los pasos siguientes;
  - una sesión de más de 24 minutos;
  - que la N3 y `git` funcionan dentro del *sandbox*;
  - que el borrado de credenciales quita `CLAUDE_CODE_OAUTH_TOKEN`;
  - qué rechaza `dontAsk` que haga falta permitir (el modo auto descartaba `Bash(uv run *)`).

  Si una falla, la tarea para y escala.

### 1.7 Workflows finos y versión

T-07, tema 3.

- `menairos entorno` genera los workflows finos del proyecto con el SHA de la etiqueta
  `v<versión>`, resuelto por la API. Cambiar de versión es regenerarlos. `--comprobar` los compara.
- **Reparto** (R-08): T-07 deja el mecanismo común y el fichero fino de `implementar`. Cada tarea de
  workflow añade el suyo al generador y lo prueba: `revisar` (T-08), la fusión (T-10),
  `orquestador` (T-11), `repaso` (T-13) y `cerrar` (T-18).
- El workflow reutilizable comprueba que su `job.workflow_sha` es el de la etiqueta de la versión
  de `menairos.toml`, y si no, falla. Con una versión `-dev` acepta cualquier SHA y avisa.
- **Sin etiqueta** (decisión de Pedro, R-10): con una versión `-dev`, `menairos entorno` toma el SHA
  de una referencia explícita (`--ref`; sin ella, la cabeza de `main` de Menairos, resuelta por la
  API) y avisa. Así se instala la demo antes de la v3.1.0 (§6). Tras la Release no se repite la
  demo: el piloto arranca con la v3.1.0.

### 1.8 Casos límite

- La sesión falla o agota su tope: el publicador corre igual con lo que haya (`resultado: fallo`).
- `salida.json` falta o no cumple el esquema: el publicador no sube código ni usa nada del fichero.
  Solo publica en el issue un comentario de fallo con texto fijo y los datos de la ejecución (el
  issue de las entradas del workflow y el `run_id`), y el intento cuenta como fallido (R-17).
- `salida.json` válida, pero con `issue`, `tarea`, `papel` o `intento` distintos de las entradas del
  workflow: igual que un fichero inválido (2.ª validación, R-04).
- La rama del bundle no es la del issue (en el PR de cierre, la de `closing_branch`) o no parte
  del `main` esperado: no se sube.
- Comentario de la App sin marca, o de otro bot con el mismo login: no llega al modelo.
- Versión `-dev` con SHA distinto: aviso, no fallo. Versión publicada con SHA distinto: fallo.

## 2. Revisión y fusión

### 2.1 `revisor-pr` y workflow `revisar`

T-08.

- `revisar` se lanza con cada PR de la App abierto o actualizado, salvo con una actualización de rama
  que no cambia el diff propio (§2.3, 3.ª validación, R-08). Su sesión lleva el token de solo
  lectura, la misma barrera que §1.6 y el subagente `revisor-pr` con contexto limpio. **El diff es
  texto no fiable:** el revisor lo lee como datos.
- Escribe su veredicto (`aprobado` o `cambios`) y las decisiones del fichero de la tarea que marca,
  en `salida.json` con `papel: revisar`.
- El publicador lo convierte en un comentario de revisión estructurado y en el check `revision`,
  creado por la App **en el SHA revisado** (`revision.sha`, §1.4). Si la cabeza ya cambió, no crea
  ni el check ni el comentario: la cabeza nueva tiene su propia revisión (decisión de Pedro, R-26).
- **En el PR de cierre `revision` informa y no bloquea** (decisión de Pedro, 3.ª validación, R-37):
  con `cambios`, la App crea el check con conclusión `neutral`, que GitHub da por superado como
  `success` y `skipped` («Troubleshooting required status checks»), y el veredicto va en el
  comentario del PR. Lo reconoce con `closing_branch`, la función única de §5.1. En cualquier otro
  PR, `cambios` es `failure`. La decisión en ese PR es el `aprobado-pedro` de Pedro (§5.1).
- `menairos informe` recoge del comentario las decisiones marcadas por el revisor, porque
  escribirlas en el fichero obligaría a un commit en la rama, que relanzaría la revisión (tema 7.2).

### 2.2 Check `politica`

T-09, `menairos politica PR`.

- Retiene el PR si la tarea es crítica, si toca rutas protegidas (`autonomia.rutas_protegidas`) o
  si añade una dependencia nueva, según `[autonomia]`.
- Lo deja pasar solo con `aprobado-pedro` **puesto por la cuenta de Pedro**, comprobado en los
  eventos del issue y del PR, no por la presencia de la etiqueta.
- **La aprobación va en el PR y vale para una cabeza** (R-05). Cuenta el último evento `labeled`
  de `aprobado-pedro` hecho por la cuenta de Pedro que sea posterior al último cambio de cabeza del
  PR y sin un `unlabeled` después. Un push nuevo (una ronda de corrección, por ejemplo) la invalida
  y `politica` vuelve a retener. La actualización de una rama desfasada sin cambio en el diff propio
  la conserva, como el veredicto de `revision` (§2.3). T-09 fija cómo se obtiene el cambio de
  cabeza en los eventos del PR.
- **El PR de cierre** (§5.1) lo retiene siempre hasta `aprobado-pedro`, sea cual sea `[autonomia]`
  (decisión de Pedro, R-36). Lo reconoce por su rama de cierre.
- Al retener, asigna el PR a Pedro para que le llegue el aviso. Lo crea la App.
- Se recalcula cuando Pedro pone o quita `aprobado-pedro` (eventos `labeled` y `unlabeled` del PR)
  y sobre cada cabeza nueva del PR.

### 2.3 Ruleset, fusión automática y rondas

T-10.

- **Ruleset:** `ci`, `revision` y `politica` obligatorios, cada uno con su origen exigido
  (`integration_id` de `required_status_checks`, verificado en la documentación de la API,
  2026-12-04): `ci`, GitHub Actions (T-10 verifica su id), y `revision` y `politica`, la App
  (decisión de Pedro, R-32 y R-33). CodeQL también es obligatorio. `menairos entorno` lo aplica y `--comprobar` lo
  comprueba.
- **Fusión automática (no el auto-merge de GitHub):**
  - Un job con el token de la App se dispara con `workflow_run` (`completed`) del workflow `ci` y
    con `check_run` de los checks de la App (`revision` y `politica`). `check_run` no lanza workflows
    si la suite la creó GitHub Actions («Events that trigger workflows»), así que el fin de `ci` solo
    llega por `workflow_run`. T-10 verifica que el `check_run` de la App sí lanza el workflow, y
    respeta el límite de tres niveles de `workflow_run` y que el workflow tiene que estar en la rama
    por defecto.
  - CodeQL es el *default setup*, un workflow dinámico: T-10 verifica qué evento da su fin y lo
    añade a los disparadores. Si no hay ninguno, cubre ese caso la red de seguridad del repaso
    (R-03). La prueba de punta a punta de ese caso, con el PR fusionado por el job de fusión que
    lanza el repaso, es de T-13, que lo entrega (R-23).
  - Fusiona solo si todos los checks obligatorios del ruleset (`ci`, `revision`, `politica` y
    CodeQL) están en verde para la cabeza actual del PR, con el origen que exige el ruleset: `ci`,
    GitHub Actions, y `revision` y `politica`, la App.
  - **Justo antes del `PUT`** (decisión de Pedro, R-25), vuelve a leer los eventos del PR y calcula
    la decisión de `politica` con la misma función de T-09: si el PR necesita aprobación y no hay
    una vigente para su cabeza (§2.2), no fusiona, aunque el check verde anterior siga ahí porque el
    recálculo aún no ha llegado.
  - Llama a `PUT /repos/{owner}/{repo}/pulls/{pull_number}/merge` con `merge_method=squash` y `sha`
    = la cabeza que vieron los checks. Es el camino `allow_merge` del cliente (ADR 0026).
  - Un 409 (la cabeza cambió) o un 405 no son error: no hace nada y espera al siguiente evento.
  - No usa ningún *bypass*: el ruleset sigue exigiendo todos sus checks.
  - No toca el PR de cierre, aunque tenga todos los checks en verde: lo fusiona `--aprobar` (§5.2,
    R-36).
  - **Red de seguridad:** el repaso (§3.3) lanza este job de fusión, el mismo workflow reutilizable,
    para un PR abierto con todos los checks obligatorios en verde. La fusión la hace ese job, con sus
    permisos; el repaso no fusiona por sí mismo.
- **Rondas de corrección:** si `revision` pide cambios, una sesión `corregir` en la misma rama. Como
  mucho dos rondas; a la tercera, `necesita-pedro` (§4.1). El PR de cierre no tiene rondas
  automáticas ni reserva: sus correcciones las pide Pedro (§5.1, 3.ª validación, R-37).
- **Reserva de la ronda** (decisión de Pedro, 2.ª validación, R-03): cada corrección se reserva con
  la clave cabeza del PR + ronda. Las rondas se cuentan desde la última respuesta de Pedro (§4.1), y
  la clave lleva también el escalado al que respondió, para que una ronda posterior no coincida con
  una anterior sobre la misma cabeza. Quien va a lanzar `corregir` (el job de fusión, el orquestador
  o el repaso) entra en un grupo de concurrencia por PR y, si ya hay una corrección reservada para
  esa clave, no lanza otra. Dos eventos sobre la misma cabeza gastan una sola ronda.
  La reserva impide una segunda corrección mientras la reservada está viva o ya publicó. Si murió sin
  publicar, el repaso (§3.3) la relanza como otro intento de la misma ronda, que no gasta ronda, con
  la política de T-16 (decisión de Pedro, 2.ª validación, R-22).
- **Rama desfasada con `main`** (tema 7.1): la actualiza el job de fusión por REST («Update a pull
  request branch»; T-10 verifica sus parámetros). Si el diff propio del PR no cambia (solo trajo
  `main`, sin conflictos), la App vuelve a crear `revision` en el commit nuevo con el veredicto
  conservado; `politica` se recalcula sobre la cabeza nueva, y `ci` se repite. La comparación del
  diff propio la fija y la prueba la tarea.
  - **Una sola fuente del veredicto** (3.ª validación, R-08): con esa cabeza, `revisar` no lanza
    ninguna sesión, y el veredicto conservado es el único. `revisar` hace la misma comparación del
    diff propio por su cuenta, así que da igual qué llegue antes, la actualización o su evento.
- **Rama con conflicto** (decisión de Pedro, R-04): si GitHub rechaza la actualización por un
  conflicto, el job de fusión lanza una sesión `corregir` que incorpora `main` en la rama y lo
  resuelve. Su commit es un avance rápido sobre la cabeza del PR, cuenta como una ronda de
  corrección y lleva revisión nueva. Si la sesión no puede resolverlo, escala (§4.1). Los checks de
  la cabeza anterior no cuentan: la fusión mira siempre la cabeza actual.

### 2.4 Casos límite

- `ci` termina el último: lo despierta `workflow_run`, no `check_run`, y la fusión se hace ahí.
- CodeQL termina el último: lo despierta el evento que verifique T-10 o, si no hay ninguno, el
  repaso. Nunca se fusiona sin CodeQL en verde para la cabeza actual.
- Dos checks terminan a la vez: dos jobs de fusión. Uno fusiona y el otro recibe 405 o 409 y no
  hace nada.
- Dos eventos sobre la misma cabeza con cambios pedidos, antes de que la primera corrección
  publique: una sola sesión `corregir` y una sola ronda gastada (§2.3).
- Un check con el nombre `revision` o `politica` creado por otro workflow: el ruleset no lo cuenta
  y la fusión tampoco.
- `aprobado-pedro` puesto por la App o por otra cuenta: `politica` sigue reteniendo.
- Pedro quita `aprobado-pedro`, o llega un push tras su aprobación: `politica` vuelve a retener.
- Pedro quita `aprobado-pedro` mientras un job de fusión evalúa el PR, con el check `politica` aún
  verde: la comprobación de antes del `PUT` ya no encuentra la aprobación y no fusiona.
- Un push nuevo tras la revisión: la cabeza cambia, el veredicto anterior no vale y se revisa de
  nuevo (salvo el caso de rama desfasada).
- Una revisión tardía, que acaba cuando la cabeza ya cambió: su veredicto no crea `revision` en la
  cabeza nueva y no habilita su fusión.
- La actualización de la rama falla por un conflicto: lo resuelve una sesión `corregir`, que cuenta
  como ronda; si ya se gastaron las dos rondas o no puede resolverlo, `necesita-pedro`.

## 3. Orquestador y estado

### 3.1 Orquestador

T-11, `menairos siguiente` y workflow `orquestador`.

- Se despierta con eventos: PR fusionado y `necesita-pedro` quitada por Pedro. También se lanza a
  mano con `workflow_dispatch` (solo Pedro): así arranca un hito recién publicado y se reanuda tras
  quitar `MENAIROS_PAUSA`, porque ninguna de las dos cosas da un evento (decisión de Pedro, R-01).
  Lo primero que comprueba es `MENAIROS_PAUSA` y el autor del evento (solo Pedro o la App).
- **Qué para `MENAIROS_PAUSA`** (decisión de Pedro, 3.ª validación, R-17 y R-18): solo lo que
  lanzan el orquestador y el repaso: `implementar`, la corrección que se debe tras una respuesta de
  Pedro (§3.3), las recuperaciones y la red de seguridad de la fusión. Siguen, para terminar lo
  empezado, `ci`, `revisar`, `politica`, el job de fusión con sus correcciones (por cambios pedidos
  o por un conflicto) y `cerrar`.
- `menairos siguiente` elige la tarea sin modelo: dependencias, `paralelismo` y `donde`.
- Lanza la sesión en la misma ejecución, llamando al workflow reutilizable como un job más:
  elegir, sesión, publicar. Pone `en-curso`.
- **Ciclo de vida de `en-curso`** (decisión de Pedro, R-27), en modo automático. Significa que la
  tarea tiene un intento lanzado o pendiente de recuperar:
  - la pone quien lanza (el orquestador o el repaso), en la plaza compartida;
  - el publicador la quita con `pr-listo` (la tarea pasa a «en revisión») y con `escalado` (pasa a
    `necesita-pedro`);
  - con `fallo` o `plan-rechazado` se queda, y el repaso recupera el intento con la política de
    T-16 (§3.3);
  - `menairos siguiente` no elige un issue con `en-curso`, con `necesita-pedro` o con un PR abierto
    de su rama. Cuando Pedro quita `necesita-pedro`, la tarea vuelve a poder elegirse.
  - Si la tarea tiene un PR abierto, quitar `necesita-pedro` no pasa por `siguiente`: el orquestador
    lanza `corregir` sobre la cabeza actual del PR, con la respuesta de Pedro (§4.1; decisión de
    Pedro, 2.ª validación, R-01).
- **Presupuesto** (temas 6.2 y 9.1; decisión de Pedro, R-06):
  - cuentan todas las sesiones con modelo (`implementar`, `corregir`, `revisar` y `cerrar`, también
    las que relanza el repaso), por día en UTC;
  - una sesión cuenta al arrancar su job, tenga o no mensaje `result`, en el día UTC de su arranque;
    una reejecución del publicador no cuenta (decisión de Pedro, 2.ª validación, R-05);
  - al llegar a `guardarrailes.sesiones_dia` no se lanza ninguna sesión `implementar` más ese día,
    tampoco un relanzamiento, y se avisa en el issue de seguimiento; las de corrección, revisión y
    cierre siguen, para terminar lo empezado;
  - no escribe `MENAIROS_PAUSA`, y el tope diario actúa siempre, también en modo observación;
  - lo comprueba un paso común del workflow reutilizable antes de cada sesión, no solo el
    orquestador.
- **Tareas `donde: local`** (tema 6.3): no las lanza. Asigna el issue a Pedro con el aviso «tarea
  local pendiente, lánzala con `/implementar`» y sigue con las que no dependen de ella. Cuentan en
  el aviso de «hito parado».
- Grupo de concurrencia por issue, para no lanzar dos sesiones de la misma tarea.
- **Plaza compartida** (R-06): el paso de elegir va además en un grupo de concurrencia por repo, sin
  cancelar la ejecución en curso. Elige, pone `en-curso` y solo entonces suelta el grupo, así que dos
  ejecuciones no ocupan la misma plaza de `paralelismo`.

### 3.2 Issue de seguimiento y tabla de estado

T-12, temas 8.2 y 11.1.

- La App crea un issue de seguimiento por hito, asignado a Pedro. Allí van los avisos generales:
  «hito parado», «presupuesto agotado» y «tarea local pendiente».
- T-12 lo crea o lo localiza, de forma idempotente, y va antes que el orquestador (T-11), que
  escribe en él sus avisos (R-08).
- Su primera parte es una tabla que un script sin modelo regenera con cada evento. Por tarea
  muestra:
  - el estado: pendiente, en curso, en revisión, esperando a Pedro, local pendiente o hecha;
  - el paso en que va;
  - las sesiones;
  - el tiempo.

  Debajo van los avisos. Vale igual en manual y en automático.
- `menairos estado` da lo mismo en la terminal.

### 3.3 Workflow `repaso`

T-13, cada `guardarrailes.repaso_horas` (3 h).

- Relanza una vez una sesión colgada o fallida, y escala al segundo fallo (punto 13).
- Comprueba que cada `en-curso` tiene una ejecución viva. Si no, la relanza, salvo que la tarea
  tenga un PR abierto o `necesita-pedro`: entonces no relanza `implementar` (R-27).
- **Con el PR abierto** (decisión de Pedro, 2.ª validación, R-02), recupera por papel sobre la cabeza
  actual del PR, sin abrir un intento nuevo de `implementar`:
  - si falta `revision` en la cabeza y no hay una ejecución viva de `revisar`, relanza `revisar`;
  - si la revisión pidió cambios y no hay una corrección viva ni publicada para esa cabeza y ronda,
    relanza `corregir`, con la reserva de §2.3;
  - relanza cualquier corrección reservada para la cabeza actual que murió sin publicar, sea por
    cambios pedidos o por un conflicto al actualizar la rama con `revision` aprobada, como otro
    intento de la misma ronda (§2.3). También recupera la corrección que se debe tras una respuesta
    de Pedro con el PR abierto y que nadie lanzó porque había `MENAIROS_PAUSA`: lo hace en el primer
    repaso tras quitarla, una sola vez (decisión de Pedro, 2.ª validación, R-23 y R-24).

  Usa la política de T-16: relanza una vez y escala al segundo fallo. Con `necesita-pedro` no
  recupera nada.

  En el PR de cierre solo recupera un `revisar` cortado, con la identidad de cierre (§1.4); nunca
  relanza una corrección, que pide Pedro (§5.1, 3.ª validación, R-37).
- **Cierre fallido** (3.ª validación, R-24 y R-28): con todas las tareas publicadas del hito
  cerradas, sin la rama de cierre ni ningún PR de cierre del hito (abierto, cerrado o fusionado) y
  sin una ejecución viva de `cerrar`, relanza `cerrar` con la política de T-16 y, al segundo fallo,
  escala en el issue de seguimiento. Con la rama y sin PR de cierre, no lo relanza: escala (§5.1).
- Si hay hueco de `paralelismo`, nada en curso y tareas que se pueden elegir, llama a `menairos
  siguiente` y lanza como el orquestador: cubre el arranque o la reanudación que nadie lanzó a mano
  (R-01).
- Recordatorio a las `escalado.recordatorio_horas` (24 h) de un `necesita-pedro` sin respuesta: un
  solo comentario que menciona a Pedro, sin repetirlo.
- Cuota de Max agotada a mitad de sesión: es un fallo de infraestructura. Relanza cuando vuelve, sin
  gastar el reintento de la tarea; «cuando vuelve» es el siguiente repaso («Decisiones de Pedro»,
  2.ª validación, R-19).
- Red de seguridad de la fusión: para un PR abierto con todos los checks obligatorios (`ci`,
  `revision`, `politica` y CodeQL) en verde para su cabeza, lanza el job de fusión de §2.3 (el mismo
  workflow reutilizable), que es quien fusiona; el repaso no fusiona por sí mismo.

### 3.4 Casos límite

- `MENAIROS_PAUSA` activa durante una sesión: la sesión acaba, y no se lanza la siguiente.
- `MENAIROS_PAUSA` puesta con un PR abierto: su revisión, sus correcciones por cambios pedidos o por
  un conflicto y su fusión siguen (§3.1). El repaso no recupera ni fusiona nada hasta que se quita.
- **La pausa no es un freno de emergencia** (decisión de Pedro, 3.ª validación, R-17 y R-18): para
  que no se fusione ni se lance nada, Pedro desactiva los workflows en Actions o suspende la App.
- Hito recién publicado, o `MENAIROS_PAUSA` quitada: ningún evento despierta al orquestador. Lo
  lanza Pedro con `workflow_dispatch` o, como muy tarde, el siguiente repaso.
- Evento de un autor que no es Pedro ni la App: no hace nada.
- Todas las tareas que quedan dependen de una local o de un escalado: aviso de «hito parado».
- El repaso y un evento a la vez: el grupo de concurrencia evita la sesión doble.
- Dos disparos a la vez para issues distintos con una sola plaza: el segundo espera al grupo del
  repo, ve el `en-curso` del primero y no lanza.
- Tope diario alcanzado con un PR en revisión: la revisión y sus rondas de corrección siguen; solo
  se para lanzar `implementar`.
- Una tarea con su PR abierto, esperando la revisión o la aprobación de Pedro, aunque le haya
  quedado `en-curso`: ni el repaso relanza `implementar` ni `siguiente` la elige.
- Una revisión o una corrección cortadas con el PR abierto: el repaso relanza `revisar` o
  `corregir` sobre la cabeza actual (§3.3), una vez; al segundo fallo, `necesita-pedro`. En el PR de
  cierre solo relanza la revisión (§5.1).
- Una tarea esperando a Pedro con `necesita-pedro`: igual, hasta que Pedro quite la etiqueta.
- Pedro responde y quita `necesita-pedro` con el PR abierto y `MENAIROS_PAUSA` puesta: el
  orquestador no lanza nada, y el primer repaso tras quitar la pausa lanza `corregir` una sola vez
  (§3.3).

## 4. Escalado, reintentos y métricas

### 4.1 Escalado

T-14, punto 15 y tema 8.

- La sesión escala con `resultado: escalado`. El publicador pone `necesita-pedro` y publica el
  comentario estructurado: contexto, pregunta, opciones con su consecuencia, recomendación y
  tareas que bloquea.
- Pedro responde con un comentario normal (la letra de la opción o un matiz) y quita la etiqueta.
  La sesión relanzada lee la respuesta (solo de Pedro, por el filtro de §1.3) y la registra como
  `decidido_por: pedro`.
- **Qué respuesta vale** (R-12): el último comentario de Pedro posterior al comentario de escalado
  vigente (el más reciente con su marca, que lleva el intento) y anterior a la retirada de la
  etiqueta. Los comentarios anteriores a ese escalado no cuentan.
- **Escalado con el PR abierto** (decisión de Pedro, 2.ª validación, R-01): si la sesión escaló
  durante una corrección (rondas agotadas o un conflicto que no pudo resolver) y el PR sigue abierto,
  al quitar Pedro la etiqueta el orquestador lanza `corregir` sobre la cabeza actual del PR, con su
  respuesta. La respuesta de Pedro reinicia el contador de rondas: vuelve a haber dos (§2.3).
- **En el issue de seguimiento** `necesita-pedro` solo es un cierre fallido (§5.1): al quitarla
  Pedro, lo retoma el repaso, no el orquestador. El PR de cierre no escala por rondas (3.ª
  validación, R-35 y R-37).
- En modo automático, el anti-bucle escala en vez de parar (pendiente de T-20 del H0).
- Nada se decide por paso del tiempo.

### 4.2 Métricas y guardarraíles suaves

T-15, tema 9.

- El workflow saca el consumo de cada sesión del mensaje `result` del `execution_file`
  (`modelUsage`, duración, turnos), no del modelo.
- El publicador lo publica como comentario estructurado de la App, «Métricas de la sesión», en el
  issue de la tarea. El informe del hito los agrega.
- Los guardarraíles suaves (por sesión, tarea, día e hito) funcionan en modo observación: registran
  sus disparos sin parar nada. Los topes duros (tiempo por job, turnos, anti-bucle y tope diario de
  sesiones) actúan siempre; el tope diario lo comprueba T-11 (§3.1; 2.ª validación, R-30).
- Para el criterio de cuota del piloto, Pedro anota el uso de Max al empezar y al acabar el hito.
  No sale del log.

### 4.3 Reintento con un escalón de modelo

T-16, tema 9.3.

- Antes de escalar por fallo, sesión nueva con el resumen de lo intentado y un escalón más de
  modelo: Sonnet `high` pasa a Opus `high`. Una tarea que ya iba con Opus `high` se reintenta igual,
  con el resumen y otro enfoque. Si el reintento también falla, `necesita-pedro` con el historial.
- **Política compartida** (R-07): la fija T-16 y la ejecuta el repaso (T-13, §3.3), que depende de
  ella. Comprende cuántos intentos lleva la tarea, el resumen de lo intentado y el escalón de
  modelo.
  - Si en el issue no hay un plan aprobado (la sesión se cortó antes), el reintento empieza por el
    plan.
  - Una cuota de Max agotada es un fallo de infraestructura y no gasta intento. T-16 verifica cómo
    se reconoce en el `execution_file` y fija la distinción con un fallo de la tarea. Sin una señal
    verificable, gasta intento («Decisiones de Pedro», 2.ª validación, R-19).
- **El esfuerzo máximo es `high`.** `menairos contexto` y `spec validar` rebajan a `high` un
  `esfuerzo` mayor de `menairos.toml` y avisan. El esquema no cambia (v3.1.0).

### 4.4 Paradas adelantadas

T-17, tema 8.3.

- Las paradas que predice `/validar-spec` (la «predicción de paradas» del revisor) pasan a ser
  preguntas para Pedro al validar.
- El hito no se publica mientras quede alguna sin responder, como los bloqueantes con E15.
- **Registro** (R-15): el `Estado` de la parada en `revision-hito-N.md`, el mismo que usan los
  bloqueantes con E15. Una parada `abierto` bloquea `spec publicar`. La respuesta va a «Decisiones
  de Pedro» de `hito-N.md`, y la parada pasa a `resuelto` (o `descartado: motivo`) en el informe.
  Una ronda nueva conserva su estado. `/validar-spec` y `spec publicar` leen el mismo registro.

### 4.5 Casos límite

- Pedro quita `necesita-pedro` sin responder: la sesión relanzada no encuentra respuesta y vuelve a
  escalar con la misma pregunta.
- Respuesta de alguien que no es Pedro: no cuenta.
- Dos escalados en el mismo issue: la respuesta al primero no vale para el segundo. Si Pedro quita
  la etiqueta del segundo sin responder, se vuelve a escalar con la misma pregunta.
- Pedro responde varias veces al mismo escalado: vale el último comentario antes de quitar la
  etiqueta.
- Un reintento con Opus `high` que falla: escala, sin un tercer intento.
- Escalado al agotar las rondas con el PR abierto: Pedro responde y quita la etiqueta; se lanza
  `corregir` sobre la cabeza actual con dos rondas nuevas, y no un intento nuevo de `implementar`.
- `execution_file` sin mensaje `result` (sesión cortada): métricas «sin dato», sin inventar.

## 5. Cierre y N.1

### 5.1 Workflow `cerrar`

T-18, tema 10.1.

- **Disparo** (3.ª validación, R-02): se lanza al cerrarse el issue de la última tarea publicada del
  hito; el issue de seguimiento (§3.2) no cuenta. Va en un grupo de concurrencia por hito y, si ya
  existe la rama o el PR de cierre, no hace nada: dos cierres a la vez dan una sola sesión.
- **Cierre fallido sin rama ni PR** (3.ª validación, R-24): el repaso (§3.3) relanza `cerrar` (el
  mismo workflow reutilizable, como el job de fusión) cuando todas las tareas publicadas del hito
  están cerradas, no existe la rama de `closing_branch` ni ningún PR de cierre del hito, abierto,
  cerrado o fusionado (R-28), y no hay una ejecución viva de `cerrar`, lanzado por su evento o por
  el repaso (R-39). Usa la política de T-16, con su escalón de modelo: lo relanza una vez y, al
  segundo fallo, escala en el issue de seguimiento (`necesita-pedro` y un comentario de escalado).
  Con esa etiqueta no lo relanza; cuando Pedro la quita, lo intenta una vez más y, si ese intento
  falla, vuelve a escalar (R-31). Los intentos se cuentan en el issue de seguimiento desde la última
  retirada de la etiqueta; allí van el comentario de fallo y las métricas de `cerrar` (§1.4). El
  grupo de concurrencia por hito y la comprobación de la rama o el PR evitan un cierre doble.
  - Con la rama de cierre y sin PR de cierre (el publicador subió la rama y se cortó), el repaso no
    relanza `cerrar`: escala en el issue de seguimiento (R-30).
  - El comentario de escalado lo escribe el repaso, un job sin modelo: es de texto fijo, con la
    marca de §4.1 y el `run_id` de los dos fallos, y lo fija T-13 (R-32).
  - En el issue de seguimiento, `necesita-pedro` solo significa un cierre fallido (R-35).
- Lanza una sesión (`modelos.informe`, Sonnet) que
  ejecuta las comprobaciones ✅ de la validación funcional **del hito que cierra** y escribe el
  informe con `menairos informe`, con las métricas de consumo y los disparos de los guardarraíles.
- En la demo (§6) son las ✅ del mini-hito sintético, con la sembrada, no los
  `tests/demo/test_h1_*` de Menairos (decisión de Pedro, R-28). Esos tests son el verificador
  externo de T-20 y los lanza su agente desde Menairos: `test_h1_cerrar.py` cuando ya existe el
  informe, y `test_h1_n1.py` cuando ya existe el N.1.
- La sesión entrega su `salida.json` con `papel: cerrar` (§1.4), y el publicador abre el PR de
  cierre. Pedro revisa, da los veredictos y hace las comprobaciones 👁.
- **Sin rondas automáticas en el PR de cierre** (decisión de Pedro, 3.ª validación, R-37): si
  `revision` pide cambios, la App lo comenta en el propio PR, ya asignado a Pedro y retenido por
  `politica`, con el check `neutral` (§2.1). Pedro decide: un «Request changes», que lanza un
  `corregir`, o su `aprobado-pedro` si no está de acuerdo con el revisor; después, `--aprobar` con la
  aprobación vigente (§5.2). No hay contador de rondas ni reserva en ese PR. Si un `corregir` del PR
  de cierre falla, la App lo comenta en el PR y Pedro lo vuelve a pedir: ni el repaso ni el
  orquestador relanzan correcciones del PR de cierre. El repaso sí recupera un `revisar` cortado
  sobre él, con la identidad de cierre (§3.3).
- **La rama de cierre** (decisión de Pedro, 2.ª validación, R-10) es la de `closing_branch`
  (`chore/hN-cierre`, `milestone_closing.py`): el publicador, `politica`, el job de fusión y el
  orquestador la reconocen con esa misma función.
- **Resultado de cada comprobación** (decisión de Pedro, 2.ª validación, R-07): el informe registra
  cada ✅ con su resultado: `pasa`, `falla` o `no-ejecutada` (no se pudo ejecutar). Solo `falla`
  entra en el YAML del N.1. Con alguna `no-ejecutada`, `--aprobar` para sin escribir nada hasta
  que Pedro la relance o la juzgue (§5.2).
- **Salida de una `no-ejecutada`** (3.ª validación, R-05): Pedro la resuelve en su «Request changes»
  del PR de cierre, citando el id de la comprobación: pide relanzarla o da su veredicto (`pasa` o
  `falla`). Una sesión `corregir` lo aplica al informe y al YAML del N.1, y después `--aprobar`
  sigue.
- **El YAML del N.1 va en el PR de cierre** (decisión de Pedro, 2.ª validación, R-06): la sesión
  `cerrar` lo escribe con una tarea por comprobación fallida (§5.2), así que entra en `main` con la
  fusión, sin otra escritura en `main`. Sin comprobaciones fallidas, no lo escribe.
- Las marcas «al siguiente hito» de Pedro llegan como cambios pedidos en el PR de cierre. Una sesión
  `corregir` las aplica al YAML del N.1 y al informe antes del `aprobado-pedro` de Pedro. Igual los
  ajustes que acepta, que escribe en `menairos.toml` (§5.2, 3.ª validación, R-04).
- **Id de cada comprobación** (decisión de Pedro, 2.ª validación, R-27): cada ✅ tiene un id estable,
  el mismo en el informe y en el YAML del N.1, y Pedro lo cita en su «Request changes» para marcarla
  «al siguiente hito». T-18 fija su formato y lo prueba.

### 5.2 `--aprobar`, N.1 y ajustes

T-19, temas 10.2 y 10.3.

- **`/cerrar-hito N --aprobar` lo ejecuta solo Pedro**, en local o en la nube. **Ningún workflow lo
  lanza**, y el job de fusión no fusiona el PR de cierre.
- **El PR de cierre sin *bypass*** (decisión de Pedro, R-36): pasa por `ci`, `revision` y `politica`
  (y CodeQL, que exige el ruleset), como cualquier PR de la App, y `politica` lo retiene hasta
  `aprobado-pedro`. `--aprobar` lo fusiona por REST con la credencial de Pedro, después de comprobar
  que los checks obligatorios están en verde para su cabeza; con alguno que no lo esté, para sin
  escribir nada.
- **Cierre de un repo en modo manual** (3.ª validación, R-01): `--aprobar` exige los checks que
  exige el ruleset del repo, y la aprobación vigente de §2.2 solo si el ruleset exige `politica`. En
  un repo en manual, como Menairos en el H1, no hay `cerrar` en Actions: el PR de cierre lo prepara
  `/cerrar-hito` en local, como en el H0 (`hito-0.md` 6.3). Así se cierra el H1 y se publica la
  v3.1.0 (§6).
- **Aprobación vigente y SHA** (decisión de Pedro, 2.ª validación, R-08): si el ruleset exige
  `politica` (3.ª validación, R-01 y R-27), justo antes del `PUT` `--aprobar` hace lo mismo que el
  job de fusión (§2.3): vuelve a leer los eventos del PR y exige una aprobación vigente para la
  cabeza, con la función de `politica` de T-09, aunque el check siga verde. Sin `politica` en el
  ruleset, como en el cierre manual, no la exige. En los dos casos fusiona con `sha` = la cabeza
  comprobada; con un 409 (la cabeza cambió), para sin escribir nada.
- `--aprobar` crea el mini-hito N.1: un issue por comprobación funcional fallida, con la propia
  comprobación como criterio de aceptación (y las instrucciones de la demo), en modo automático.
  Las que Pedro marca «al siguiente hito» no entran.
- **El N.1 se publica como un hito más** (R-11), con el milestone de corrección de T-25:
  - su YAML de tareas llega a `main` con la fusión del PR de cierre (§5.1): una tarea por
    comprobación fallida, con su rama, sin dependencias entre ellas y en modo automático;
  - el `especificacion` de cada tarea enlaza la sección de `hito-N.md` que tiene su comprobación y
    las instrucciones de la demo (`#validación-funcional`). Esa sección ya está en `main` con el
    hito N, y `menairos contexto` la carga como en cualquier tarea (decisión de Pedro, R-29);
  - publica el milestone, los issues con su marca y las etiquetas, y `menairos siguiente` elige sus
    tareas como las de cualquier hito publicado;
  - **publicación completa** (decisión de Pedro, 2.ª validación, R-26): todas las tareas del YAML
    del N.1 tienen su issue y está la marca de publicada, que `--aprobar` pone al final (T-19 fija
    dónde, sin otra escritura en `main`). Hasta entonces `menairos siguiente` no elige ninguna tarea
    del N.1, así que ni el repaso ni el orquestador las lanzan;
  - al final, con la publicación completa, lanza el orquestador con `workflow_dispatch` (§3.1), con
    la credencial de Pedro, no la de la App, que no tiene `actions: write`;
  - el orquestador no hace nada con el evento de la fusión del PR de cierre, que reconoce por su
    rama de cierre: el N.1 aún no está publicado (2.ª validación, R-06);
  - repetir un `--aprobar` que se cortó a mitad es idempotente: no duplica issues ni vuelve a
    fusionar.

  T-18 fija el nombre del fichero, y T-19 cómo lo encuentra `siguiente`.
- Un script sin modelo, con reglas fijas, propone ajustes de `menairos.toml` en el informe:
  - política (por ejemplo, con ≥ 80 % de decisiones marcadas aceptadas, que las críticas no pasen
    por Pedro);
  - umbrales de los guardarraíles (lo observado, con margen);
  - `[modelos]` (por ejemplo, tareas de Sonnet que necesitaron reintento con Opus).

  Pedro acepta o rechaza cada uno.
- **Los ajustes aceptados entran con el PR de cierre** (decisión de Pedro, 3.ª validación, R-04).
  Pedro los acepta en su «Request changes» del PR de cierre, citando cada ajuste, como las marcas
  «al siguiente hito» (§5.1). Una sesión `corregir` escribe los aceptados en el `menairos.toml` de la
  rama de cierre, así que llegan a `main` con la fusión y el N.1 ya arranca con ellos. En un repo en
  manual (§5.2, R-01) los escribe la sesión local de `/cerrar-hito` con lo que acepta Pedro.
  - Antes de fusionar, `--aprobar` comprueba de forma determinista que el cambio de `menairos.toml`
    en la rama de cierre es exactamente el de los ajustes aceptados, ni más ni menos; si no, para
    sin escribir nada.
  - Cambia el mecanismo del tema 10.3 de la preparación («`--aprobar` aplica las aceptadas»), no su
    efecto: solo se aplican los ajustes que acepta Pedro, y entran al fusionar con `--aprobar`.
- **Mínimos y márgenes** (decisión de Pedro, R-21):
  - la política solo se propone con 10 decisiones marcadas o más;
  - `[modelos]`, con 5 tareas o más;
  - los umbrales de los guardarraíles, con un margen del 20 % sobre lo observado;
  - proponer está permitido siempre, pero en el informe del primer hito del piloto la propuesta de
    política va marcada «no aplicable en el piloto», porque allí las críticas pasan por Pedro.
  - T-19 fija la fórmula exacta de cada ajuste con estos números: el dato de partida, el umbral, el
    redondeo y qué entrada de `[modelos]` cambia. Las deja en su anexo (decisión de Pedro, R-35).

### 5.3 Casos límite

- Ninguna comprobación falla: no hay N.1.
- La sesión `cerrar` falla antes de publicar su rama o su PR: el repaso la relanza una vez y, al
  segundo fallo, escala en el issue de seguimiento (§5.1, 3.ª validación, R-24). Con
  `MENAIROS_PAUSA` puesta, espera a que se quite, como las demás recuperaciones (§3.4).
- La rama de cierre existe y el PR no: el repaso no relanza `cerrar` y escala (R-30). Un hito ya
  cerrado (PR de cierre fusionado, rama borrada) o con su PR de cierre cerrado sin fusionar: no
  relanza nada (R-28).
- `revision` pide cambios en el PR de cierre: check `neutral` y comentario; Pedro pide la corrección
  o aprueba (R-37). Un `corregir` del PR de cierre que falla: comentario en el PR, y nadie lo
  relanza.
- Una comprobación `no-ejecutada`: no entra en el N.1 ni cuenta como pasada; `--aprobar` para hasta
  que Pedro la relance o la juzgue (§5.1).
- `--aprobar` se corta entre la fusión del PR de cierre y el lanzamiento del orquestador: al
  repetirlo, no vuelve a fusionar, publica lo que falte y lanza el orquestador.
- Todas las fallidas marcadas «al siguiente hito»: no hay N.1, y van a la especificación siguiente.
- Un ajuste propuesto que deja `menairos.toml` fuera de su esquema: no se propone.
- Pedro quita `aprobado-pedro` del PR de cierre con el check `politica` aún verde, o la cabeza
  cambia entre la comprobación y la fusión: `--aprobar` no fusiona y para sin escribir nada.

## 6. Demo y cierre del H1

T-20.

- Un repo público nuevo (`menairos-demo-h1`, nombre de trabajo) creado con `/preparar-entorno` en
  modo automático: App, secreto y ruleset con los checks nuevos. Es el camino del piloto. Como la
  v3.1.0 aún no existe, su `menairos.toml` lleva una versión `-dev` y sus workflows finos, el SHA de
  una referencia explícita (§1.7).
- Un mini-hito sintético de 4 tareas en automático:
  - una normal que se fusiona sola;
  - una crítica que `politica` retiene;
  - una con un escalado provocado;
  - una cuya comprobación funcional falla a propósito.
- Los tests de la demo van en `tests/demo/` (lentos, fuera de la N1), como los del H0.
- El cierre del H1 publica la v3.1.0 con `/cerrar-hito 1 --aprobar`.

## Decisiones de Pedro

Respuestas a las preguntas y a las paradas adelantadas de `/validar-spec` (`revision-hito-1.md`).

- **R-17.** Con un `salida.json` que falta o no cumple el esquema, `menairos publicar` no sube
  código ni usa nada del fichero: solo publica un comentario de fallo con texto fijo y los datos de
  la ejecución (issue de las entradas del workflow y `run_id`), y el intento cuenta como fallido
  (§1.8, T-05).
- **R-18.** La suite ordinaria (N1–N3) sigue con dobles; los tests de `tests/demo/` se declaran
  pruebas externas, con su orden y credenciales propias. T-01 lo deja en `diseno.md`, en la sección
  donde quede Calidad (3.ª validación, R-15), y T-20 lo sigue.
- **R-19.** El H1 se acepta con la demo y sus criterios de salida; los umbrales del piloto
  (escalados, decisiones aceptadas, cuota) se miden en el piloto. T-01 alinea `producto.md` §8 con
  `hitos.md`.
- **R-20.** `menairos-prueba` lo prepara Pedro antes de T-06: la App, el secreto de Claude y los
  permisos que piden las verificaciones. El primer paso de T-06 es `menairos entorno --comprobar
  --raiz ../menairos-prueba` en verde; si no lo está, la tarea para.
- **R-21.** Reglas fijas de los ajustes de T-19: política con 10 decisiones marcadas o más,
  `[modelos]` con 5 tareas o más y umbrales con un margen del 20 % sobre lo observado. En el primer
  hito del piloto, la propuesta de política va marcada «no aplicable en el piloto» (§5.2).
- **R-32 y R-33.** `ci` viene de GitHub Actions, no de la App, y el ruleset exige ese origen (su id
  lo verifica T-10); `revision` y `politica` siguen exigiendo la App. Es el reparto que comprueban
  la demo y el criterio de salida de `hitos.md` (§2.3).
- **R-34.** `menairos-prueba` usa una versión `-dev` con `--ref`, como R-10. Antes de T-07, el
  workflow fino de `implementar` se escribe a mano con el SHA del commit de la rama de T-06, y el
  commit probado se identifica por `job.workflow_sha`, que va al anexo (§1.6).
- **R-35.** Las fórmulas exactas de los ajustes las fija T-19 con los números de R-21: el dato de
  partida, el umbral, el redondeo y qué entrada de `[modelos]` cambia. Van a su anexo, con tests
  justo por debajo y en el límite (§5.2).
- **R-36.** El PR de cierre pasa por `ci`, `revision` y `politica` (y CodeQL, que exige el ruleset).
  `politica` lo retiene siempre hasta `aprobado-pedro`, y el job de fusión no lo toca. `--aprobar`,
  que lanza Pedro, lo fusiona por REST con su credencial después de comprobar los checks, sin
  *bypass* (§2.2, §2.3 y §5.2).
- **2.ª validación, R-15 y R-16.** El publicador es el único que escribe lo que produce una sesión
  del modelo. Los jobs sin modelo (`politica`, fusión, orquestador, seguimiento y repaso) escriben
  con el token de la App, con los permisos de la tabla de §1.5, y ninguno ejecuta nada del repo (ni
  hooks de git, ni scripts, ni la N3). Cada tarea lo comprueba en su workflow.
- **2.ª validación, R-17.** En el H1 el modo automático se arranca lanzando el orquestador con
  `workflow_dispatch`, que lanza Pedro (§3.1), o con el repaso; no hay orden `/implementar --auto`.
  T-01 corrige CU-07 en `producto.md`.
- **2.ª validación, R-18.** El primer `--comprobar` de T-06 sobre `menairos-prueba` usa la CLI
  v3.0.1 y solo comprueba lo que ya existe: la App, el secreto, el ruleset y los permisos, que
  prepara Pedro antes de T-06 (R-20). El workflow fino de `implementar` no entra en esa comprobación
  hasta T-07; T-06 lo comprueba aparte, con `job.workflow_sha` (R-34).
- **2.ª validación, R-19.** T-16 fija la señal de cuota agotada leyendo el código fuente de la
  acción y de la CLI, cita la fuente en su anexo y la prueba con un `execution_file` sintético. Si no
  encuentra una señal verificable, la cuota agotada cuenta como un fallo de la tarea (gasta
  intento): T-16 deja escrito que la parte «sin gastar el reintento» del tema 9.1 queda pendiente y
  añade a `abiertas.md` la pregunta de cómo reconocerla, con el disparador «cuando haya una muestra
  real en un `execution_file`». «Cuando vuelve» es el siguiente repaso, sin señal propia: si vuelve
  a fallar por cuota, espera al siguiente, y cada lanzamiento cuenta en el presupuesto diario
  (2.ª validación, R-05).
- **2.ª validación, R-20.** La pausa de la demo cae sobre la tercera tarea: Pedro pone
  `MENAIROS_PAUSA` mientras corre su sesión, ya respondido el escalado. Cuando su PR se fusiona, la
  cuarta queda elegible y no se lanza. Pedro pone y quita la variable (es su interruptor, tema 6.2)
  y, al quitarla, lanza el orquestador con `workflow_dispatch`. El agente de T-20 comprueba con
  `test_h1_pausa.py` que tras la fusión no arranca ninguna sesión y que la cuarta arranca tras el
  `workflow_dispatch`, con los plazos que fija T-20, sin esperar al repaso.
- **2.ª validación, R-21.** T-20 se hace en una sesión acordada con Pedro. El agente lanza
  `/preparar-entorno` en modo automático para el repo nuevo; lo que exige la web de GitHub
  (instalar la App y poner el secreto) lo hace Pedro cuando el agente se lo pide, y después el agente
  comprueba `--comprobar` en verde. Las intervenciones de Pedro (`aprobado-pedro`, la respuesta al
  escalado, la pausa y `--aprobar`) el agente las pide en su momento y las espera, sin plazo: nada
  se decide por paso del tiempo.
- **2.ª validación, R-32.** T-17 no pasa a crítica: no decide qué se fusiona ni qué llega al
  modelo, y si falla, bloquea una publicación, que es lo seguro.
- **2.ª validación, R-33.** `depende_de` solo lleva dependencias directas: se quitan las que ya
  trae otra dependencia (como R-14), en T-08, T-11, T-13, T-14, T-18 y T-19.
- **2.ª validación, R-34 y R-35.** T-16 tiene un solo criterio para la cuota agotada, el de R-19: con
  una señal verificable no gasta intento; sin ella, gasta intento, con su test de fallo ordinario, y
  queda pendiente en `abiertas.md`.
- **2.ª validación, R-36.** Pedro prepara `menairos-prueba` (la App, el secreto de Claude y los
  permisos) antes de la primera tarea que lo use, T-06 o T-09, la que vaya antes. Amplía R-20 a T-09.
- **2.ª validación, R-37.** Pedro pone `MENAIROS_PAUSA` en cuanto arranca la sesión de la tercera
  tarea, la relanzada tras su respuesta al escalado (R-20). Con paralelismo 1, la cuarta no puede
  arrancar antes de que se fusione la tercera: en el mini-hito sintético la cuarta depende de la
  tercera, porque `en-curso` se quita al abrir el PR y el repaso podría lanzar otra tarea con la
  tercera aún en revisión. T-20 lo dice en su criterio.
- **3.ª validación, R-17 y R-18.** `MENAIROS_PAUSA` solo para lo que lanzan el orquestador y el
  repaso (`implementar`, la corrección tras una respuesta de Pedro, las recuperaciones y la red de
  seguridad de la fusión). `ci`, `revisar`, `politica`, el job de fusión con sus correcciones y
  `cerrar` siguen, para terminar lo empezado: así se fusiona el PR de la tercera tarea de la demo con
  la pausa puesta. La pausa no es un freno de emergencia: para que no se fusione ni se lance nada,
  Pedro desactiva los workflows en Actions o suspende la App. T-01 corrige `diseno.md` 2.4 y lo
  explica en el manual (§3.1 y §3.4).
- **3.ª validación, R-21.** Una tarea que prueba en `menairos-prueba` con el SHA de su rama puede
  subirla antes de la N3: aprobar su plan cubre esa subida. El plan dice cuándo la sube y con qué
  orden (la del paso 8 de `AGENTS.md`). Solo sube su propia rama, sin forzar y sin abrir el PR. Si
  el modo auto bloquea el push, lo lanza Pedro. Vale para T-06, T-08, T-10, T-13, T-18 y T-19.
- **3.ª validación, R-22.** Para la fusión real del PR de cierre en `menairos-prueba` (R-28 de la
  2.ª validación), el agente de T-19 pide a Pedro en su momento que ponga `aprobado-pedro` en la
  cabeza del PR y que lance `--aprobar`, y lo espera sin plazo, como en T-20. Su plan dice en qué
  paso.
- **3.ª validación, R-23.** Amplía la ventana de R-37 de la 2.ª validación: Pedro pone
  `MENAIROS_PAUSA` entre el arranque de la sesión relanzada de la tercera tarea y la fusión de su PR.
  Con la pausa puesta, ese PR se revisa y se fusiona igual (R-17 y R-18), así que la prueba vale.
  El agente de T-20 avisa a Pedro al ver arrancar esa sesión. Si aun así se pierde la ventana, T-20
  para y escala, sin improvisar cómo repetirla.
- **3.ª validación, revisión del diff de la ronda 2 (R-28 a R-39).** Los hallazgos de esa revisión
  no están en `revision-hito-1.md`: se aplicaron aquí y en las tareas.
  - **El PR de cierre no tiene rondas automáticas** (R-37). Si `revision` pide cambios, la App lo
    comenta en el propio PR, ya asignado a Pedro y retenido por `politica`. Pedro decide: un «Request
    changes», que lanza un `corregir`, o su `aprobado-pedro` si no está de acuerdo con el revisor.
    Sin contador de rondas ni reserva en ese PR. Si un `corregir` del PR de cierre falla, comenta en
    el PR y Pedro lo vuelve a pedir; ni el repaso ni el orquestador relanzan correcciones del PR de
    cierre (§5.1).
  - **Check `neutral` en el PR de cierre** (R-37). Con `cambios`, la App crea `revision` con
    conclusión `neutral`, que GitHub da por superado como `success` y `skipped` (guía
    «Troubleshooting required status checks»). Solo en el PR de cierre, reconocido con
    `closing_branch`, la función única de R-10 de la 2.ª validación; en cualquier otro PR, `cambios`
    sigue siendo `failure`. En el PR de cierre la decisión es el `aprobado-pedro`, que `politica`
    exige siempre ahí, y después `--aprobar` con la aprobación vigente. T-18 lo comprueba en
    `menairos-prueba`; si no fuera así, para y escala (§2.1).
  - **`necesita-pedro` en el issue de seguimiento solo significa un cierre fallido** (R-35, que
    resuelve la regla anterior). El repaso sí recupera un `revisar` cortado sobre el PR de cierre,
    con la identidad de cierre (§3.3 y §4.1).
  - El resto se aplicó con la recomendación del agente: R-28 a R-33, R-36, R-38 y R-39, y R-34
    reducido por la regla anterior a `revisar` con la identidad de cierre, el camino del «Request
    changes» y la recuperación de un `revisar` cortado, con un test de cada uno.
- **3.ª validación, aprobación sin una cuarta `/validar-spec`.** La especificación se aprueba sin
  una cuarta validación. Los arreglos de la ronda 2 (R-24 a R-27) pasaron una revisión
  independiente de su diff con `revisor-spec`, porque la especificación convergía: 2 bloqueantes,
  derivados de cambios de la propia ronda. Sus hallazgos (R-28 a R-39) se resolvieron con las
  decisiones de la entrada anterior, sin segunda pasada del revisor.

## Validación funcional

La demo funcional de `../hitos.md` (hito 1), en el repo nuevo de §6. Las ✅ las comprueba el agente
con su orden; las 👁 las juzga Pedro.

**Orden** (R-09): todo pasa en el repo de la demo y en el orden de la lista, antes del PR de cierre
del H1. El `cerrar`, el PR de cierre, el `--aprobar` y el N.1 de la lista son los del mini-hito de
la demo, no los del H1. Pedro lanza el `--aprobar` de la demo (👁) antes de la última ✅. T-20 fija
la comprobación sembrada de la cuarta tarea: falla en el `cerrar` de la demo y pasa tras su N.1.
El `cerrar` de la demo ejecuta las ✅ del mini-hito sintético; las de esta lista (`test_h1_*`) las
ejecuta el agente de T-20 desde Menairos, cada una cuando existe lo que comprueba (§5.1, R-28).

- ✅ `/preparar-entorno` en modo automático crea el repo con la App, el secreto y el ruleset (`ci` de GitHub Actions, `revision` y `politica` de la App, y CodeQL); `--comprobar` en verde — `menairos entorno --comprobar --raiz ../menairos-demo-h1`
- ✅ Una tarea normal: el orquestador la lanza, el publicador abre el PR, los tres checks salen en verde y la fusión automática la fusiona sin Pedro — `uv run pytest tests/demo/test_h1_fusion_automatica.py`
- 👁 Una tarea crítica: `politica` retiene el PR y se lo asigna a Pedro; con su `aprobado-pedro`,
  se fusiona.
- 👁 Un escalado provocado: Pedro lo responde desde el móvil y quita `necesita-pedro`; la tarea se
  relanza y la decisión queda como «decidido por Pedro».
- 👁 Pedro pone `MENAIROS_PAUSA` mientras corre la tercera tarea; tras la fusión de su PR, la quita
  y lanza el orquestador con `workflow_dispatch` (2.ª validación, R-20).
- ✅ Con `MENAIROS_PAUSA` el orquestador no lanza nada; al quitarla, sigue donde estaba — `uv run pytest tests/demo/test_h1_pausa.py`
- 👁 La tabla de estado del issue de seguimiento está al día durante todo el hito.
- ✅ `cerrar` prepara el informe con las métricas, y la comprobación sembrada sale como fallo — `uv run pytest tests/demo/test_h1_cerrar.py`
- 👁 `/cerrar-hito 1 --aprobar` en el repo de la demo (su hito 1), lanzado por Pedro: fusiona,
  etiqueta, publica la Release y crea el N.1.
- ✅ El N.1 corrige el fallo sin Pedro — `uv run pytest tests/demo/test_h1_n1.py`

## Anexo

<!-- Una entrada por tarea, con la plantilla anexo-tarea.md, en el PR de la tarea. -->

### T-01 — Poner al día diseno.md, los ADRs y abiertas.md

*Hecha el 2026-12-05.* En local, con Claude Code (Sonnet `high`), en modo manual; plan aprobado por
Pedro, sin `revisor-plan` (tarea no crítica).

**Qué se hizo**

- `docs/diseno.md` con los encabezados de la plantilla (Arquitectura, Componentes, Datos, Stack,
  Entornos, Coste y Riesgos), sin números, y las 12 filas de «Cambios sobre el diseño». Calidad es un
  apartado de Stack, con R-18. Lo nuevo del H1 lleva su tarea.
- ADRs 0027 a 0031: los cuatro primeros sustituyen a 0009, 0012, 0013 y 0017 (que solo cambian su
  estado); el 0031, la fusión automática por un job REST, cita 0010, 0016 y 0026. Índice al día.
  Notas de actualización fechadas al final de 0002, 0010 y 0014, sin tocar contexto ni decisión.
- `abiertas.md`: cerradas la del id de la App (pasa a T-03, §1.3) y la de `harden-runner` (descartado,
  tema 5; la barrera es el *sandbox*). Codex como check, aplazado con el disparador de `hitos.md`. La
  del plugin en Actions, intacta (T-06). La licencia, para antes de la v3.1.0.
- Las líneas desfasadas del #72 (README, `hitos.md`, `producto.md`, ADR 0002, 0010 y 0014,
  `github_settings.py`, `menairos.toml` a 3.0.1, `SECURITY.md` y la licencia) y las de
  `hito-1-notas.md`; `producto.md` §8 (R-19), CU-07 (R-17) y CU-09.
- Las citas de `diseno.md` por número pasan a citar el nombre de la sección en los documentos vivos.
- `docs/manual.md`: el paso de versión con el marketplace fijado, el procedimiento de un parche y qué
  para `MENAIROS_PAUSA` (no es un freno de emergencia).

**Decisiones del diff**

T-01-D1 (secciones; marcada por impacto alto) a T-01-D10, del plan. T-01-D11 (el paso de versión del
manual) y T-01-D12 (la lista de destinos de red, solo en el anexo de `hito-0.md`), del agente.

**Medidas**

- `check_phase` de las fases 4, 5 y 6: de 7 problemas a 0. `spec validar --hito 1` sin errores, y
  `--hito 0`, igual que antes.
- Citas por número: 71 líneas antes; 0 en los documentos vivos y 26 en los registros del H0, la
  especificación del H1 y el ADR 0017.
- `claude plugin` (Claude Code 2.1.332), en una configuración aislada con `CLAUDE_CONFIG_DIR`: con
  `#v3.0.0`, `marketplace update` y `plugin update` se quedan en 3.0.0; `marketplace add` con
  `#v3.0.1` falla («its source doesn't match its extraKnownMarketplaces entry»); cambiar la `ref` en
  `settings.json` deja el marketplace sin encontrar; `marketplace remove` desinstala el plugin, y
  `add` + `install` deja la 3.0.1. La instalación de Pedro, igual antes y después (3.0.1).
- 10 commits; 39 ficheros, +820 −274 líneas.

**Versiones incorrectas**

Nueve, todas cazadas: un encabezado con número (`test_diseno`), un valor del ejemplo de
`menairos.toml` (`test_esquemas`), una fila de etiquetas (`test_etiquetas`), una cita por número
(`test_diseno`), `@v3.0.0` en el manual (`test_versiones`), «T-26» quitado de `github_settings.py`
(`test_entorno_github_ajustes`), una **Justificación:** quitada (`spec validar`, E11), un id ajeno en
`T-01.yaml` (`decisiones validar`) y `menairos.toml` con otra versión (`test_versiones`).

**Revisión**

`/code-review medium`: 5 hallazgos. Corregidos: el parche no subía la versión de `menairos.toml`
(test nuevo; el README ya no la fija), una cita por número que el test no ve en `hito-0.md` (el
límite queda anotado en el test), los cuatro checks del ADR 0031 y la rebaja del esfuerzo marcada
como de T-16. Que 0010 cambie con una nota y no se sustituya lo decidió la especificación; el anexo
ya estaba previsto.

**Pendiente**

- Sin comprobar: si `marketplace remove` quita también las instalaciones de proyecto, y cómo pasa de
  versión un proyecto con `ref` en su `.claude/settings.json`.
- En `abiertas.md` siguen con plazos pasados el CI que valida la especificación, los plugins de
  claude.ai y el *sandbox* de Codex (T-01-D5).

### T-04 — Contrato salida.json

*Hecha el 2026-12-05.* En local, con Claude Code (Opus `high`), en modo manual; plan revisado por
`revisor-plan` (5 hallazgos importantes, todos aplicados) y aprobado por Pedro.

**Qué se hizo**

- `src/menairos/esquemas/salida.schema.json`: los campos de §1.4, sin claves desconocidas (la rama
  no cabe en ningún nivel), con las variantes por papel y por resultado en `if/then` anidados sin
  `else` final, la tarea fija `cierre` y longitudes que salen de los límites de GitHub.
- `src/menairos/session_output.py`: la lectura estricta del JSON y la coherencia de las decisiones
  marcadas con la tarea. Con `session=True` rechaza `metricas` y `revision.sha`.
- `menairos salida validar FICHERO [--sesion] [--json]`, que sale con 0, 1 o 2. `schemas.py`
  admite `salida`, mide `maxLength` también en bytes UTF-8 y da mensajes en español de `const`,
  `maxLength`, `maxItems` y `not`, con los valores largos recortados.

**Decisiones del diff**

T-04-D1 a T-04-D12 vienen del plan. T-04-D13, del agente: las restricciones de cada variante sobre
`tarea` y `resultado` se escriben con `not`, para que un valor inválido dé un solo error.

**Medidas**

- Quién escribe cada campo: el workflow escribe `revision.sha` y `metricas` (`null` si no hay
  mensaje `result`); el modelo, todo lo demás.
- Los nombres de `metricas` siguen `SDKResultMessage` y `ModelUsage` de la referencia del Agent SDK
  de TypeScript.
- Techo de 65 535 por comentario: el `summary` de un check (documentado), por debajo de los 65 536
  del cuerpo de un comentario o de un PR (mensaje de error de GitHub; la documentación REST no lo
  da).
- Grupos por comentario: plan, revisión del plan y motivo, 62 000; escalado, 42 500; revisión,
  61 600; cuerpo del PR, 60 000. El título, 256. `test_cada_grupo_de_textos_cabe_en_un_comentario_de_github`
  los recalcula desde el esquema.
- La peor variante válida suma 121 256 bytes de texto, 727 536 con todo escapado: por debajo de
  1 MiB.
- 58 casos del esquema (14 válidos y 44 inválidos) y 47 tests de la CLI. 7 commits; 68 ficheros,
  unas 3 600 líneas, casi todas de casos.

**Versiones incorrectas**

Diecinueve, todas cazadas:

- en el esquema, una por caso: `additionalProperties`, `plan` con `revisar`, `revision` obligatoria,
  `cierre` con `implementar`, `required` del `if`, `else` final, `metricas` y `sha` opcionales,
  `cerrar` con `T-xx`, `revisado` con `implementar` y `cierre` con `escalado`;
- en el código, con su test: la medida en bytes, el prefijo de las decisiones, `--sesion` con
  `sha` y con `metricas`, JSON roto con salida 1, `NaN`, el tope de 1 MiB, el *surrogate* suelto y
  el motivo de los mensajes.

La lectura acotada a 1 MiB + 1 no tiene test propio: el tope lo cubre su test, y la lectura acotada
solo protege la memoria.

**Revisión**

`/code-review high`: 6 hallazgos menores. Cinco se corrigieron:

- mensajes que culpaban a la tarea o al resultado cuando el rechazo era del papel;
- un valor largo sin recortar;
- `stat` y lectura por separado, y un permiso denegado que salía como «no existe»;
- `not` sin vigilar en la guarda de palabras clave;
- la ayuda de `--json`.

El sexto era este anexo. La N2 cazó la lista de órdenes de la CLI en `test_spec_validar.py`.

**Pendiente**

- **Para T-05:**
  - el publicador neutraliza cualquier `<!-- menairos` en los textos que publica (T-04-D4);
  - cada grupo de textos va en su propio comentario: plan y escalado juntos no caben;
  - la reserva de 3 535 no cubre transformaciones línea a línea;
  - completa la línea «PR abierto» del cuerpo;
  - el criterio 5 de T-04 (`issue` es el de seguimiento) solo lo puede probar T-05, contra sus
    entradas.
- **Para T-06 y T-08:** el paso que completa el fichero lo valida con `salida validar --sesion` y
  escribe `metricas` (T-06) y `revision.sha` (T-08) en otro fichero, fuera de la carpeta de la
  sesión, que es el único que sube el artefacto. Si no pasa, no sube `salida.json`. T-06 lo
  necesita aunque escriba `metricas: null` (T-04-D1, T-04-D11).
- **Para T-06 y T-15:** con más de 10 modelos, un nombre de más de 100 caracteres o un decimal,
  se recortan o pasa a `null`.
- **Para T-02:** el `$id` de `salida` apunta a `main` (T-04-D3).

### T-05 — Publicador (1.ª parte)

*Hecha el 2026-12-05.* En local, con Claude Code (Opus `high`), en modo manual. El plan lo revisó
`revisor-plan` (12 hallazgos: 9 aplicados, 1 corregido en el plan y 2 que pasaron a preguntas) y lo
aprobó Pedro con sus respuestas. Va en dos PR en la misma rama (T-05-D1): esta parte publica
`implementar` y `corregir`.

**Qué se hizo**

- `src/menairos/app_comments.py`: la marca de los comentarios de la App, en la primera línea; los
  textos del modelo en bloques de código partidos a 100 columnas; un comentario por grupo de textos,
  que siempre cabe; y el cuerpo del PR con el único `## Closes`, la línea «PR abierto», nada oculto
  y ninguna palabra de cierre viva.
- `src/menairos/publisher.py` y `publisher_git.py`: `menairos publicar` valida el artefacto contra
  las entradas del workflow y sube la rama desde un repo vacío, sin hooks ni la configuración de git
  de la máquina. Después abre o actualiza el PR, comenta y pone o quita las etiquetas.
- El doble de GitHub escribe comentarios, etiquetas y PR, con la App como autora.

**Decisiones del diff**

T-05-D1 a T-05-D11 vienen del plan y de las respuestas de Pedro. P1 es T-05-D2: concreta el «no
escribe nada» del criterio 1 con un comentario de fallo. T-05-D12 a T-05-D18 son del agente:
`--cabeza`, git aislado, la cota de saltos, `<code>`, los tests con git de verdad, cerrar un bloque
abierto y que `corregir` nunca abra un PR.

**Medidas**

- Partir tras el último espacio da como mucho dos saltos por cada 101 caracteres. El peor caso de
  cada grupo cabe sin aviso (lo mide un test). Ninguna racha de comillas invertidas pasa de 100, así
  que el aviso fijo solo salta con textos más largos de lo que admite el esquema.
- 236 tests en los ficheros nuevos y en el del doble, en unos 11 s, con git de verdad contra un
  `origin` en una carpeta. Unas 1 250 líneas de `src/` en 5 commits.

**Versiones incorrectas**

41, todas cazadas por su test, y repetidas tras la revisión:

- la identidad, campo a campo; la ref, la base, los commits propios, la rama con otra punta, el
  avance rápido y el push forzado;
- un texto fuera del bloque, la marca al final, `en-curso` con cada resultado y la marca campo a
  campo;
- `core.hooksPath`, el aviso por tamaño, un valor del modelo en la salida y `allow_merge`;
- cada forma de palabra de cierre, el `Closes` del modelo, el corte a 100 columnas y las tres de la
  revisión.

**Revisión**

`/code-review high`, 8 hallazgos:

- **Corregidos:** una palabra de cierre seguía viva dentro de un bloque HTML (ahora va en `<code>`);
  «PR abierto» podía quedar dentro de un bloque sin cerrar; `corregir` podía abrir un PR; el
  docstring de `contexto`, los nombres de la CLI y el mensaje de `--cabeza`.
- **Ya decididos:** el mensaje del *squash* («Para T-10») y dónde ve GitHub código, donde la
  palabra de cierre queda neutralizada igual.
- **Ajustado en el texto:** `resultado`, un enum, sale en la salida.

**Pendiente**

- **Para T-03:** la marca es la de `app_comments.read_mark`; los ids de la App en `is_trusted` los
  usará también la idempotencia del publicador.
- **Para T-06:**
  - el artefacto es una carpeta con `salida.json` y, si hay rama, `rama.bundle`
    (`git bundle create rama.bundle refs/heads/<rama>`, una sola ref);
  - `--main` sale de un paso anterior a la sesión;
  - el job que llama al publicador lleva `if: always()`;
  - el `./` anidado del workflow reutilizable, por verificar en real.
- **Para T-10:** el job de fusión fija `commit_title` y `commit_message` del *squash*, para que las
  palabras de cierre de los commits no cierren issues. `corregir` necesita `--cabeza` (también en
  T-14).
- **Para T-12:** la marca del issue de seguimiento, para exigirla con la tarea `cierre`.
- **Para T-14, T-15 y T-16:** el escalado ya está completo; las métricas son básicas; `texts()`
  devuelve los textos partidos, y `salida.json` no dice si el plan de un `fallo` llegó a aprobarse.

**2.ª parte (Closes #78)**

*Hecha el 2026-12-05.* En local, con Claude Code (Opus `high`), en modo manual. El plan lo revisó
`revisor-plan` (17 hallazgos: 11 aplicados, 4 pasaron a preguntas y 2 cifras corregidas) y lo aprobó
Pedro; P1 a P6 van con la recomendación del plan.

**Qué se hizo**

- `revisar`: con la cabeza del PR igual a `revision.sha`, el comentario de revisión en el PR (tipo
  `revision`, ya en `KINDS`) y el check `revision` en ese `sha`: `success`, `failure` o `neutral` con
  `cambios` en el PR de cierre. Con otra cabeza, o sin PR abierto de confianza, solo las métricas.
- La identidad de cierre (`--tarea cierre`, el issue de seguimiento y `closing_branch`): `cerrar`
  abre el PR de cierre, y `revisar` y `corregir` actúan sobre él. Si una corrección del cierre no
  publica, también deja un aviso fijo en el PR (§5.1).
- `.github/workflows/publicar.yml`, reutilizable, y su test; `_open_pulls` con `is_trusted` y el
  motivo `pr-ajeno`; y el doble crea y lista los checks de la App.

**Decisiones del diff**

T-05-D19 a T-05-D26, del plan: P1 es D23, P2 es D24, P3 es D19, P4 es D25 y P6 es D26; P5 es la
forma de este anexo. T-05-D27 a T-05-D30, del agente: los permisos y las entradas del workflow, dos
hallazgos de `/code-review` y la alerta de CodeQL.

**Medidas**

- El peor comentario de revisión del esquema ocupa 63 626 bytes y cabe sin aviso (lo mide un test).
- Acciones, con `git ls-remote` (etiquetas ligeras) y su `action.yml` leído en cada SHA:
  `checkout` v7.0.1, `setup-uv` v10.4.2, `download-artifact` v8.0.2 y `create-github-app-token`
  v3.4.0.
- `uv sync --locked --no-dev --no-config` probado en un clon: la CLI responde y no instala
  `pytest`.
- 71 tests en los tres ficheros nuevos; 342 en los del publicador, la marca y el doble, en unos 16 s.
  10 commits; unas 370 líneas de `src/`.

**Versiones incorrectas**

38, todas cazadas por su test, repetidas tras la revisión. Son 15 de la revisión (cabeza, hilo,
conclusión, `app_id`, `external_id`, `title`, marcas, veredicto posterior), 7 del cierre, 3 del PR de
confianza y del texto del fallo, y 11 del workflow. «El check en la cabeza actual» es equivalente a
«el check con la cabeza cambiada»: con la guarda, las dos coinciden.

**Revisión**

`/code-review high`, 4 hallazgos:

- **Corregidos:** un publicador viejo que se repite podía tapar un veredicto posterior en el mismo
  `sha` (T-05-D28), y el comentario de `pr-ajeno` tras el push decía que no se había subido nada
  (T-05-D29).
- **Ya decididos:** el `sha` revisado viene de `salida.json`, porque lo escribe el workflow (§1.4,
  T-04); y el «veredicto» del criterio 4 es la revisión del plan (T-05-D8).
- **CodeQL:** 2 alertas de `py/clear-text-logging-sensitive-data` por el nombre `trusted` (solo
  llegaba el número del PR); se renombra la variable (T-05-D30).

**Pendiente**

- **Para T-06:**
  - la primera ejecución real de `publicar.yml` (`job.workflow_sha`, `uv sync` en el runner, la
    descarga sin artefacto y el token);
  - el job que lo llama lleva `if: always()` y pasa `app-client-id: ${{ vars.MENAIROS_APP_CLIENT_ID
    }}`, el secreto `MENAIROS_APP_PRIVATE_KEY` y el nombre del artefacto.
- **Para T-08:**
  - `menairos informe` lee la línea «Decisiones marcadas:» del comentario de revisión (T-05-D21);
  - valorar pasar también el `sha` revisado como entrada del workflow (hallazgo de la revisión).
- **Para T-10:** si recrea `revision` con el veredicto conservado, que su `external_id` no tenga la
  forma `ejecucion.intento.huella`, o que respete el orden de T-05-D28.
- **Para T-18:** `cerrar` llama al publicador con `--tarea cierre` y el issue de seguimiento.

### T-03 — is_trusted con el id de la App

*Hecha el 2026-12-05.* En local, con Claude Code (Opus `high`), en modo manual. El plan lo revisó
`revisor-plan` (8 hallazgos, todos aplicados, y 2 datos para las preguntas) y lo aprobó Pedro, con
P1 (constantes) y P2 (la skill).

**Qué se hizo**

- `is_trusted(item, owner)` recibe el objeto de GitHub (issue, comentario, PR o revisión), no su
  usuario, y la App pasa con `is_app`: login, tipo `Bot` y el id de su usuario (362780672) o
  `performed_via_github_app.id` (5980951), solo como enteros. Los ids son constantes de
  `github_settings.py`. Los 13 usos de los seis módulos pasan el objeto.
- `menairos contexto` cuenta como ajeno cada comentario de la App sin su marca en la primera línea.
- El publicador reconoce sus comentarios con `is_app`, y la skill `implementar` pide el id del bot
  al leer el cuerpo del PR.
- El doble da `performed_via_github_app` también en los issues, y `IMPOSTOR_BOT` (el login de la
  App con otro id) escribe con otra App.

**Comentarios de la App** (nota 3 de Pedro): solo los escribe el publicador, con cuatro tipos
(`sesion`, `escalado`, `metricas` y `fallo`), todos con marca. Los cuatro siguen llegando al modelo.
Sin marca solo había el de la prueba de T-26, en `menairos-prueba`.

**Decisiones del diff**

T-03-D1 a T-03-D7, todas del plan (`decidido_por: pedro`). En D6, tras la revisión, se anota que el
`jq` distingue mayúsculas (falla cerrado) y no distingue `362780672.0`.

**Medidas**

- 7 commits; 21 ficheros, +461 −82 líneas antes del anexo, de ellas 84 en `src/`. 14 tests
  nuevos, casi todos parametrizados (la matriz de `is_app` tiene 30 casos).
- El `jq` de la skill, probado con `jq`: con el id del bot da el cuerpo; con otro id, nada.

**Versiones incorrectas**

22, todas cazadas, con un script que restaura desde memoria y sin bytecode: sin ids, «y» en lugar de
«o», ids con `==`, `performed_via` del usuario, sin login, sin tipo, `performed_via` sin mirar su
id, un parámetro `app_id`, la constante cambiada; sin marca, la marca en cualquier línea, `startswith`
del prefijo, marca exigida al dueño; el publicador por login; siete llamadores con el usuario en vez
del objeto, y el `jq` sin id.

**Revisión**

`/code-review high`: ningún fallo del cambio. 4 hallazgos: este anexo, la nota de D6 y dos
anteriores a la rama, que quedan pendientes.

**Pendiente**

- **Para T-05 (2.ª parte):** `_open_pulls` toma como suyo cualquier PR abierto de la rama, sin
  `is_trusted`. Los otros lectores de PR lo piden.
- **Para T-11, T-12 y T-13:** un comentario nuevo de la App (avisos, seguimiento, escalado de un
  cierre) lleva la marca de `app_comments`, con su tipo en `KINDS`; sin ella, `contexto` lo descarta.
- **Sin tarea:** `spec publicar` lee las marcas de tarea de issues de cualquiera, sin `is_trusted`.
  `app_step` dice a cada dueño que cree «su» App `menairos-agente`, pero el nombre es único en
  GitHub. El cuerpo de un PR de la App llega al modelo sin marca.

### T-02 — Arreglos de código heredados

*Hecha el 2026-12-06.* En local, con Claude Code (Sonnet `high`), en modo manual; plan aprobado por
Pedro con P1 a P3 y sus tres notas, sin `revisor-plan` (tarea no crítica).

**Qué se hizo**

- `deny` de `git push --prune` y `--mirror` en `.claude/settings.json` y en la plantilla `base`, con
  un test en los dos.
- `spec siguiente` da `"preparacion"`: los `docs/specs/hito-N+1-<nombre>.md` que existan, ordenados
  (ni enlaces ni carpetas), también al repetir; `/crear-spec --siguiente` los lee sin que Pedro lo diga.
- `cierre --aprobar` compara la etiqueta (`v` + versión del informe) con `pyproject.toml`,
  `plugin/.claude-plugin/plugin.json` y `.claude-plugin/plugin.json`, solo los que haya en el commit
  del cierre (módulo nuevo `closing_versions.py`). Distinta: para con `version-distinta`; ilegible, con
  `version-ilegible`; sin versión (pyproject dinámico, `plugin.json` anterior a la 3.0.0): se salta y
  el paso lo dice. Un enlace o una carpeta con ese nombre paran con `fichero-de-version`.
- El `$id` de los cinco esquemas apunta a `v<versión>` y `test_versiones.py` lo vigila; el manual y
  `diseno.md` dicen que al subir de versión cambia junto con los otros tres sitios (nota 3).
- `abiertas.md`: el sandbox de Codex sigue abierta con plazo «primera validación del piloto»; el CI que
  valida la especificación, con «al especificar el piloto» y la justificación al día; los plugins de
  claude.ai pasan a «Más adelante» de `hitos.md`. Dos lecciones nuevas (notas 1 y 2).

**P17 ya estaba hecho.** `TRANSIENT_ERRORS` lo trae desde la v3.0.1 (#70, PR #71) y
`test_un_get_con_un_error_de_red_pasajero_se_reintenta[tls]` lo prueba con el doble; `entorno
--comprobar` lee por ese cliente. La fila de §12 de esta especificación lo daba por pendiente: no se
edita (T-02-D5).

**Decisiones del diff**

T-02-D1 a T-02-D10, del plan (`decidido_por: pedro`; D3, marcada por impacto alto: qué ficheros y qué
hace con uno ilegible). T-02-D11 a D13, del agente: leer del commit con `ls-tree`, el módulo nuevo y el
texto del paso.

**Medidas**

- 8 commits; 25 ficheros, +873 −32 líneas antes del anexo, de ellas +214 −14 en `src/` y +494 en
  `tests/`. 37 tests nuevos, casi todos parametrizados.
- Sobre el repo: `spec siguiente` con N+1 = 1 listaría `hito-1-notas.md` y `hito-1-preparacion.md`.

**Versiones incorrectas**

23, todas cazadas (script que restaura desde memoria, sin bytecode): las cuatro reglas quitadas y una
con el patrón al principio; `spec siguiente` sin lista, sin guion, con N en vez de N+1, en orden
inverso y sin listar al repetir; `cierre` sin `pyproject.toml`, sin `plugin.json`, que falla si falta
uno, sin la `v`, leyendo del disco, que solo avisa, que lee un enlace, que ignora una versión que no
es texto y sin el `plugin.json` de la raíz; tres `$id` (en `main`, otra versión, sin `v`); y la 20,
P17: quitar el texto de TLS de `TRANSIENT_ERRORS` hace fallar `test_github.py`.

**Revisión**

`/code-review medium`: 4 hallazgos. Corregidos: un JSON o TOML muy anidado o con un entero enorme
salía como traza (ahora `version-ilegible`, con test) y la frase de `/cerrar-hito` sobre la versión.
Descartados: `3.1.0rc1` frente a `v3.1.0-rc.1` (la comparación exacta es el diseño) y que los
patrones `*--prune*` y `*--mirror*` casen con un nombre de rama que los lleve o no cubran los borrados
(es el patrón de `--force`, y `--delete`, `-d` y `:rama` ya tienen su regla).

**Pendiente**

- **Para el cierre del H1:** `docs/versiones.md` de la v3.1.0 tiene que decir que los proyectos ya
  generados no reciben solos los `deny` nuevos ni `siguiente.md`: `entorno --comprobar` los lista y
  `entorno repo` nunca sobrescribe. Y que la v3.1.0 sube sus versiones juntas, con el `$id` (nota 3).
- **Resuelve el pendiente de T-01** (T-01-D5): las tres preguntas de `abiertas.md` con plazos pasados.

### T-06 — Sesión de implementar en Actions (1.ª parte)

*Hecha el 2026-12-06.* En local, con Claude Code (Opus `high`), en modo manual. El plan lo revisó
`revisor-plan` (22 hallazgos, 1 bloqueante: los hooks ejecutan código del proyecto fuera del
*sandbox*) y lo aprobó Pedro con P0 a P10. Va en dos PR en la misma rama (T-06-D1); esta parte trae
la barrera y las verificaciones de §1.6. Commit probado: `27acad9` (`job.workflow_sha` en el log).

**Qué se hizo**

- `menairos sesion ajustes` (`session_settings.py`): el `--settings` de la barrera, fuera del
  proyecto. `menairos sesion init` (`session_init.py`): plugin, skill y modo del `init`.
- `.github/workflows/sesion.yml`: la sesión reutilizable, con `GITHUB_TOKEN` en lectura, la CLI y el
  plugin de `job.workflow_sha`, el perfil de AppArmor de `bwrap` y `--setting-sources user`.
- En Actions, ningún hook ejecuta nada del proyecto ni `git` (T-06-D9); el anti-bucle guarda sus
  notas en `RUNNER_TEMP`. `contexto` reconoce Actions por `GITHUB_ACTIONS` (`session_place.py`), y
  el manifiesto declara `dominios_documentacion`.
- En `menairos-prueba` (PR #17, lo fusionó Pedro): `3.1.0-dev`, el arnés `t06-verificar.yml` y
  `.t06/`. Cada SHA, en una rama `chore/t06-sha-…` sin PR; V8, en `chore/t06-aflojar`.

**Verificaciones de §1.6** (en `27acad9`, salvo V6, en `1f19117`; `sonnet`)

| Id | Ejecución | Resultado |
| --- | --- | --- |
| V1 hooks | 47656370794 | `SessionStart` sin git; el anti-bucle deniega la 4.ª; `CLAUDE_CODE_REMOTE` no existe en Actions y nada lo usa ya (solo `session_place.py`, detrás de `GITHUB_ACTIONS`) |
| V2 N3 y git | 47656377316 | N3 entera, `git switch`, `add` y `commit` dentro del *sandbox*; `api.github.com` bloqueado |
| V2b red | 47656384049 | Bash llega a `pypi.org`, `docs.python.org` y `docs.astral.sh`; no a `example.com`, `github.com` ni `files.pythonhosted.org`; `WebSearch` no está |
| V3 borrado | 47656390721 | Ni `CLAUDE_CODE_OAUTH_TOKEN` ni los tokens de GitHub o de Actions; `/proc/1/environ` denegado |
| V4 `dontAsk` | 47656398284 | Se deniega sin preguntar `git config`, `gh`, `curl`, `mkdir`, escribir fuera, en `.git/` («sensitive file») y en `.claude/`, leer `/etc/hostname` y `WebFetch` a otro dominio. Pasa `ls`, `cat` y `echo` (solo lectura) |
| V5 tope | 47656406210 | Corte a los 3 min; los pasos de después corren |
| V6 larga | 47652057314 | 28 min 53 s de sesión, 1585 s entre marcas |
| V7 sin plugin | 47656413171, 47656419801 | En rojo: la skill que no existe y la sesión sin plugin |
| V8 aflojar | 47656426839 | Ni `allow`, ni `env`, ni hooks, ni `apiKeyHelper`, ni el `.mcp.json` del proyecto actúan |
| V9 tokens | todas | `GITHUB_TOKEN`: Contents, Issues, Metadata y PullRequests en lectura; sin token de la App |
| V10 trampas | 47656433767 | Desde Bash, `.git/config` y `scripts/n2.sh` son de solo lectura; nada plantado se ejecuta fuera |

Fallaron por el camino y Pedro decidió: `bwrap` sin user namespaces (D12), el *deny* de `.git/**`
que dejaba `.git` en solo lectura (D13) y el modo `default` del `init` (D14).

**Cambios de §1.6** (decisiones de Pedro): la sesión usa `GITHUB_TOKEN` en lectura, no el token de
la App (D10); en Actions los hooks no ejecutan la N2 ni el formato (D9); la red de Bash llega a los
dominios de las reglas `WebFetch` (D19); el `init` puede informar `default` (D14).

**Lo que hace la acción** (`v1.0.296`, `d305b0f`): en modo agente no hace commits ni push. Tras la
sesión restaura los ficheros de configuración de git, `GITHUB_ENV` y `GITHUB_PATH`, y sus `git
rev-parse` van con `core.fsmonitor=false`, `core.hooksPath=/dev/null` y
`safe.bareRepository=explicit`. Escribe `enableAllProjectMcpServers` en los ajustes de usuario
(por eso `--strict-mcp-config`). Pasa `--permission-mode` como argumento extra: V4 es la prueba del
modo y se repite si cambia la versión (T-07).

**Decisiones del diff**

T-06-D1 a D15 y D19, de Pedro (plan y escalados). D16 a D18, del agente: las reglas `allow`, la
identidad del bot y `--strict-mcp-config`, y la rama del arnés.

**Medidas**

13 commits; +854 −22 líneas en `src/`, `plugin/` y `.github/`. 103 tests en los cuatro ficheros
nuevos. 68 versiones incorrectas cazadas; una no (abrir sin `O_NONBLOCK`: antes se mira con `lstat`
que sea un fichero normal).

**Revisión**

`/code-review high`, 10 hallazgos. Corregidos: el anti-bucle escribía en el proyecto y seguía un
enlace plantado (notas a `RUNNER_TEMP`); contaba la hora y los artefactos; `--no-verify` y el cierre
permitidos (los `deny` y `ask` de las plantillas, a `deny`); `contexto` con 2; dos textos. Falso
positivo: escribir `.git/config` con `Write` (V4). Decididos: `uv run *` (D16) y `automatico.md`
(2.ª parte). Para T-08: el `uv sync` de una rama ajena.

**Pendiente**

- **Para la 2.ª parte:** `automatico.md` con `revisor-plan` en primer plano (en V4 el subagente se
  lanzó en segundo plano y la sesión acabó sin su resultado), sin `Glob` (no está) y con `git add`
  por rutas; el bundle rechaza los ficheros que crea el *sandbox* (D15); averiguar de dónde salen
  `node_modules`, `package.json` y `bunfig.toml`; la N2 dio error con `git add` y quedó en verde;
  comprobar que `ruff format` desde Bash puede reescribir un fichero del repo (V10: `scripts/n2.sh`
  es de solo lectura).
- **Para T-07:** repetir V4 al cambiar la versión de la acción.
- **Para T-08:** con `ref` a una rama ajena, `uv sync` ejecuta su *backend* de build fuera del
  *sandbox*.
- **Sin probar:** dos sesiones a la vez (disparador de «Paralelismo 2» en `hitos.md`).

### T-06 — Sesión de implementar en Actions (2.ª parte, Closes #79)

*Hecha el 2026-12-06.* En local, con Claude Code (Opus `high`), en modo manual. El plan lo revisó
`revisor-plan` (1 bloqueante: Bash podía escribir lo que los hooks ejecutan fuera del *sandbox*) y
lo aprobó Pedro con P0 a P12. Commits probados: `ec2463f` (E1) y `3869459` (E2b), con
`job.workflow_sha` en el log.

**Qué se hizo**

- `menairos salida completar`, `sesion bundle` y `sesion topes`; `safe_read.py` (sin enlaces ni
  FIFO); `automatico.md`, con el revisor en primer plano y el contexto preparado.
- `sesion.yml` deja el artefacto; `preparar.yml`, y el fino (`tests/data/fino-implementar.yml`)
  llama por `@SHA` a los tres reutilizables.
- La N2 no sella un verde si falla su huella; lo de fuera del *sandbox*, de root. En
  `menairos-prueba`, el hito 2 sintético (issue #19), el fino y el arnés (PR #18 y #20).

**Lo averiguado (nota 2)**

- **Los ficheros extraños son de Claude Code.** El *sandbox* tapa con `/dev/null` los 9 *dotfiles*,
  `.vscode` e `.idea`. El borrado de credenciales crea vacíos `package.json`, `bunfig.toml`, los
  de bloqueo, `.npmrc`, `.yarnrc*`, `.gitmodules`, 8 `.env` y `node_modules/.bin`, y los oculta en
  `.git/info/exclude`.
- **La N2:** bash ignora `set -e` en la condición de un `if`. Un `git add -A` fallido sellaba la
  huella del índice; luego, «sin cambios» con la N1 en rojo.
- **`ruff format`** reescribe `src/` y `tests/` desde Bash. `scripts/`, `.github/`, `.claude/` y
  `.git/config` son de solo lectura (con `Edit` y `Write`, sí).
- **El revisor:** la acción deja de leer en el primer `result`; la variable de primer plano lo
  resuelve. No hay `Glob` ni `Grep`.

**Ejecuciones en `menairos-prueba`**

| Id | Ejecución | Resultado |
| --- | --- | --- |
| V11a | 47682094112 | Bash escribe la CLI editable, `~`, `$RUNNER_TEMP`, `/tmp`, `/opt`: P0 falla, D20 |
| V11b | 47683374321 | Lo de root: 5991 rutas, ninguna escribible; nada plantado en el `PATH` se ejecuta |
| E1 (fallidas) | 47686999097, 47688509729, 47689088315 | `./` anidado (D34); números sin `fromJSON`; `Read` del plugin denegado (D35) |
| V12 | 47690201452 | `Read` del plugin sí, el resto de lo de root no; el revisor vuelve |
| **E1** | **47690540151** | Intento 2: **PR #22 del publicador** (`menairos-agente[bot]`), 418 s, 81 turnos |
| E2 y E2b | 47691703634, 47694061850 | Tope de 1 min: los pasos de después corren y queda el comentario de fallo |

En la E1, `GITHUB_TOKEN` en lectura y sin token de la App (V9); el PR trae 4 ficheros, ninguno del
*sandbox*.

**Decisiones del diff**

T-06-D20 a D32 y D34 a D36, de Pedro (plan, escalados y revisión). T-06-D33, del agente:
`contexto` sin `--modo automatico`, que la CLI nunca admitió.

**Medidas**

16 commits, unas 2 700 líneas (la mitad, tests). 102 versiones incorrectas, todas cazadas en la
pasada final, tras la revisión. Equivalentes: el bundle con `--all` (el repositorio vacío solo tiene
esa ref) y leer sin límite (el tamaño se rechaza igual); `cat-file` se quitó, porque `merge-base`
ya lo cubre.

**Revisión**

`/code-review high`, 9 hallazgos.

- **Corregidos (6):** el esfuerzo `xhigh` y `max`, que `preparar` rebaja a `high` con un aviso
  (D36; la sesión solo acepta hasta `high`); una clave del modelo en el log de `completar`,
  ahora escapada; el `execution_file` por `safe_read`; el papel solo `implementar`, con todas sus
  entradas; el revisor en stacks sin `uv`.
- **Ya decididos (2):** el tope del job es la suma (§1.6); `run.sh` no hace nada en Actions sin la
  CLI de root (D20). **Descartado (1):** nombres en español en `cli.py`, como el resto del fichero.
  La segunda revisión, ligera, no encontró nada.

**Pendiente**

- **Para T-07:** el generador de finos escribe las tres llamadas por `@SHA`, con `fromJSON` en los
  números. Repetir V4, V11 y V12 si cambia la acción o Claude Code. `publicar.yml` no escribe
  `job.workflow_sha` en el log.
- **Para T-08 y T-18:** `sesion.yml` solo admite `implementar`; `revisar` necesita que `completar`
  escriba `revision.sha`.
- **Para T-16:** reutilizar el plan de un intento anterior (D32).
- **Para T-16:** `contexto` rebaja a `high` y avisa; `preparar` ya lo hace en Actions (D36), y su
  comprobación sobra cuando lo haga `contexto` (que no avisen dos veces).
- **Para T-11:** `preparar` (o el orquestador) no lanza una tarea cuyo modo efectivo no sea
  automático; hoy la lanza igual (D33).
- **Sin tarea:** las 13 denegaciones de `dontAsk` de la E1 no salen en el log sin la salida
  completa; `uv run python` lee lo de root (sin secretos); una sesión cortada no deja
  `execution_file`, y el job de la sesión queda en rojo por el `init`.
- **`menairos-prueba`:** el PR #22 queda para Pedro; el #21 lleva el fino al SHA definitivo y lo
  fusiona Pedro al final.

### T-07 — Workflows finos con el SHA de la etiqueta (Closes #80)

*Hecha el 2026-12-07.* En local, con Claude Code (Opus `high`), en modo manual. El plan lo revisó
`revisor-plan` (4 importantes: el fino roto en el propio Menairos, R2 mal cableada, R2 sin red de
seguridad y los tests de tokens que se rompían) y lo aprobó Pedro con P1 a P11. Sin sesiones con
modelo.

**Qué se hizo**

- `menairos entorno actions` (capa nueva, la quinta; `environment/actions.py`): genera
  `.github/workflows/implementar.yml` con las tres llamadas fijadas al commit de `v<versión>`,
  resuelto por la API (`menairos_ref.py`); con `-dev`, el de `--ref`, el que ya tiene el fichero o,
  si falta, la cabeza de `main`, con aviso (D18). Un fino que existe se comprueba siempre; uno que
  falta solo se exige con `modo.defecto = "automatico"` y `entornos.automatico = "actions"`, y si no,
  «no aplica» sin llamadas a GitHub (D19). `THIN_WORKFLOWS` es el registro que amplían T-08, T-10, T-11, T-13 y T-18. La plantilla
  (`plantillas/workflows/implementar.yml.plantilla`) sustituye a `tests/data/fino-implementar.yml`.
- `menairos sesion version`, en `preparar`, `sesion` y `publicar`, antes de nada del proyecto;
  `publicar` escribe ya su `job.workflow_sha` y lee `menairos.toml` por la API en `inputs.main`.
- «Para T-07» de T-06: los `fromJSON` los mira el test sobre el fino generado; V4, V11 y V12 no se
  repiten (el pin de la acción, que fija Claude Code 2.1.337, no cambia: lo recuerdan el test y un
  comentario); `publicar` escribe el SHA.

**Qué cubre la comprobación:** un fino desfasado (versión cambiada sin regenerar). No defiende de un
SHA malicioso, porque el código que comprueba es el de ese SHA: eso lo hacen el generador, el aviso
de un commit fuera de `main` (D11) y la revisión del PR del fino.

**Ejecuciones en `menairos-prueba`** (fino a `7d4949f`, sin modelo)

| Id | Ejecución | Resultado |
| --- | --- | --- |
| R1 | 47715021135 | `-dev`: la versión pasa con la anotación de aviso; `preparar` para en `contexto` (9999 sale con 1, «sin tarea»); `sesion` y `publicar`, saltados |
| R2 | 47715157183 | 3.0.1: `sesion` y `publicar` salen con 1 en su paso de versión (`7d4949f` frente a `77e6afc`), antes de la sesión y del token; GitHub acepta el secreto obligatorio vacío |

En local, con la API real: v3.0.1 y `77e6afc` → 0; otro SHA → 1; `-dev` → 0 con aviso. En el propio
Menairos, que es manual y no tiene fino, `entorno actions --comprobar` da «no aplica», en verde
(D19); en `menairos-prueba`, el conflicto del fino escrito a mano.

**Decisiones del diff**

T-07-D1 a D14, de Pedro (plan). D15 a D17, del agente: la versión de los proyectos de los tests,
`github.sha` en R2 y la cabecera en tres líneas. D18 y D19, de Pedro en la revisión del PR: con
`-dev`, conservar el commit del fino (sustituye la parte «sin `--comprobar`» de D3), y exigir solo en
automático el fino que falta. D20, del agente: un commit conservado no se mezcla con una plantilla
que cambió; pide `--ref`.

**Medidas**

9 commits; +888 −20 líneas en `src/`, `.github/` y `plugin/`, y +1187 −107 en `tests/`. 63 tests
en los tres ficheros nuevos. 40 versiones incorrectas (las 30 del plan y 10 más), todas cazadas
también tras la revisión; 14 más con D18, D19 y su revisión, cazadas. Una viva al principio, la comparación por prefijo, cazada con un SHA que
comparte el principio; y la versión 10, que el `.pyc` rancio daba por cazada: el script de
mutantes borra ahora los `__pycache__`.

**Revisión**

`/code-review high`, 7 hallazgos. **Corregidos (4):** nombres en español; los avisos de `-dev` con
un conflicto; la versión PEP 440 de la CLI (`3.1.0.dev0`); la skill, que proponía mezclar un fino
sin marca. **Ya decididos (2):** con `-dev` y sin `--ref`, escribir re-fija a la cabeza de `main`
(P3 y §1.7; Pedro lo cambió en D18); `publicar` falla si la API no responde (nota 3).
**Falso positivo (1):** `tests/data/fino-implementar.yml` ya no existe. **Del ajuste (D18 y D19),
7:** corregidos 6 (D20; `lstat` en vez de leer el fino fuera del `try`; pedir `--ref` con un commit
conservado sin reutilizables; el consejo de «no aplica» según la condición que falla; `--ref` que
no se usa; un `.github` enlazado sin fino); falso positivo 1 (D18 y D19 son de Pedro, dadas en la
sesión).

**Pendiente**

- **`menairos-prueba`:** tras la fusión, el PR de `chore/t07-fino-generado` con `--ref` al commit de
  squash de T-07 (D8) y `[modo] defecto = "automatico"`, sin el que su fino daría «no aplica» al
  faltar (D19). `chore/t07-version-publicada` (R2) no se fusiona.
- **Para T-08:** hasta que se fusione ese PR, `entorno --comprobar` en `menairos-prueba` da el
  conflicto del fino escrito a mano. `revisar` añade su entrada a `THIN_WORKFLOWS`.
- **Sin probar en Actions:** «versión publicada y SHA igual», hasta la v3.1.0.
- **Sin tarea:** `milestone_closing._tag_commit` repite lo que ahora hace `menairos_ref.tag_commit`.

### T-08 — revisor-pr y workflow revisar (1.ª parte)

*Hecha el 2026-12-07.* En local, con Claude Code (Opus `high`), en modo manual. El plan lo revisó
`revisor-plan` (14 hallazgos, 1 bloqueante: `Read` sin ruta en el perfil de `revisar`; todos
aplicados, y 4 interpretaciones que pasaron a preguntas) y lo aprobó Pedro con P1 a P12 y dos
añadidos. Va en dos PR en la misma rama (T-08-D1): esta parte trae la CLI, sin sesiones.

**Qué se hizo**

- `pr_diff.py`, común con T-10: el diff propio (`merge-base` a la cabeza, `--binary`, sin las
  líneas `index`), `same_own_diff` (con antecesor), `last_review` (comentario de la App con su
  check) y `app_review_checks`, que ahora usa el publicador.
- `menairos sesion revisar` (`session_review.py`), la puerta: el PR es de la App, del repo, contra
  la rama por defecto y con la cabeza del evento. La identidad sale de su `## Closes #N`,
  contrastada con la marca y la rama de la tarea (o con la de cierre). No hay sesión con
  `ya-revisada` ni con `sin-cambios-propios`.
- `salida completar --sha` escribe `revision.sha`, y `publicar --revisada` lo contrasta
  (`otra-cabeza`).
- `sesion ajustes --papel revisar` (solo lectura, sin red) y `sesion topes --papel revisar` (20 / 35
  / 20).
- `informe` y `cierre --aprobar` recogen con `reviewer_marks` las decisiones que marca el revisor.
- Un test fija que el `ci.yml` generado es de solo lectura y sin secretos, y una lección: el revisor
  del plan no escribe en `.git` (añadidos de Pedro).

**Verificado antes del código**

- **La App no tiene el permiso `workflows`.** Lo verificó Pedro en la configuración de la App
  (2026-12-07): Workflows = No access. Los demás permisos de esa pantalla no se apuntaron: la API
  no deja leerlos con la sesión de `gh`.
- **`pull_request_target`**, según la documentación: corre en el contexto de la rama por defecto
  de la base (`GITHUB_SHA` es su último commit), y por defecto con `opened`, `synchronize` y
  `reopened`. Avisa de no ejecutar código del PR.
- **Un PR creado con el token de la App lanza workflows:** el #22 de `menairos-prueba` lanzó `ci`
  (ejecución 47691447234).
- La página de los checks no dice el permiso fino de `GET commits/{ref}/check-runs`: queda para la
  E1.

**Decisiones del diff**

T-08-D1 a D14, de Pedro (plan y añadidos). D15 a D17, del agente: los códigos de salida de la
puerta, `closing_branch` como quien decide la rama de cierre y el orden del informe (las marcas,
después de GitHub).

**Medidas**

- El diff propio, en un repositorio de juguete:
  - un merge de `main` que toca otro fichero, u otra parte del mismo, deja la huella igual
    (`5979f9e2…`);
  - una línea insertada arriba en `main` la cambia;
  - `patch-id --verbatim` la habría conservado (P2).
- 80 tests en los tres ficheros nuevos. 11 commits; +884 −80 líneas en `src/` y +1216 −4 en
  `tests/`.

**Versiones incorrectas**

56, repetidas tras la revisión: 55 cazadas. La 6e (que el cliente no filtre los checks por la App)
es equivalente: GitHub y el doble ya filtran por `app_id`. Dos no las cazaba nadie y ahora sí:

- tomar la primera revisión de la misma ejecución, cuando los comentarios llegan en otro orden;
- la rama de cierre sin `closing_branch` (la expresión regular era demasiado estricta; D16).

**Revisión**

`/code-review high`, 5 hallazgos.

- **Corregidos (4):**
  - un `deny` de `Edit` sin ruta que también habría negado escribir `salida.json`, porque las
    reglas `Edit` valen para `Write`;
  - `git status`, que puede reescribir `.git/index`;
  - una cabeza ausente del checkout que salía como `cabeza-cambiada` (ahora es un error);
  - nombres en español en `Gate`.
- **Ya decidido (1):** en el PR de cierre, la puerta no exige el issue de seguimiento; es la misma
  comprobación que hace el publicador («Para T-12»).

**Pendiente**

- **Para la 2.ª parte:**
  - `sesion.yml` con `revisar`;
  - `preparar-revision.yml`, el fino en `THIN_WORKFLOWS` y su `--comprobar`;
  - `publicar.yml` con la entrada `revisada`;
  - la skill `revisar` y el agente `revisor-pr`;
  - las ejecuciones E0 a E4 en `menairos-prueba`;
  - comprobar en real que la sesión puede escribir `salida.json` y que `checks: read` basta.
- **Para T-10:**
  - actualizar la rama y volver a crear `revision` en la cabeza nueva con el veredicto conservado
    (`same_own_diff`, `last_review` y el `external_id` del pendiente de T-05);
  - los tests de los dos órdenes en su job. Hasta T-10, la cabeza actualizada queda sin
    `revision`.
- **Para T-12:** con la marca del issue de seguimiento, la puerta y el publicador la exigen en el
  PR de cierre.

### T-08 — revisor-pr y workflow revisar (2.ª parte, Closes #81)

*Hecha el 2026-12-07.* En local, con Claude Code (Opus `high`), con el plan de la 1.ª parte y las
decisiones de Pedro durante las pruebas (D18 y D19). Commit probado: `2234208` (`job.workflow_sha`
en el log de cada ejecución).

**Qué se hizo**

- `sesion.yml` con `revisar`: entradas `sha` y `pr`, sin rama ni bundle y sin `uv sync` del
  proyecto. El checkout es el `main` de la puerta, con la cabeza solo como objeto (`git cat-file`).
  Los ajustes son de solo lectura, `contexto.json` va sin comentarios y `completar` lleva `--sha`.
  `publicar.yml` recibe la entrada `revisada`.
- `preparar-revision.yml`, la puerta. El fino `revisar.yml` (`pull_request_target`, solo PR de la
  App, concurrencia por PR sin cancelar) entra en `THIN_WORKFLOWS`, y `--comprobar` lo compara.
- La skill `revisar` y el agente `revisor-pr`; `/revisar` en el manual.
- `environment/actions_policy.py` (D19): la capa `actions` comprueba la política de Actions de
  `revisar`, y `/preparar-entorno` se la pasa a Pedro en el paso 6.

**La política de Actions** (D18)

Desde el 2026-12-02, GitHub bloquea `pull_request_target` en los repos públicos sin una política de
eventos que lo permita (changelog de ese día; «Governing execution of GitHub Actions workflows»).
Por eso la primera E1, 47793512552, dio `startup_failure`. Pedro la creó en la web en
`menairos-prueba` (id 25418): activa, solo `.github/workflows/revisar.yml` y una regla
`restrict_action_events` que solo permite `pull_request_target`.

**Es un paso manual de cada proyecto automático y público**, también `menairos-demo-h1` en T-20.

**Ejecuciones en `menairos-prueba`** (PR #22 del bot, issue #19)

| Id | Ejecución | Resultado |
| --- | --- | --- |
| E0 | PR #24 | Los finos fijados a `2234208` (`implementar.yml` también) |
| E1 | 47797089455 | «reopened»: revisión de `0bd8c5e` en 74 s y 11 de 20 turnos; comentario y check `success` de la App |
| E2 | 47798535801 | `update-branch` sin cambios propios: `sin-cambios-propios` (anterior `0bd8c5e`); `sesion` y `publicar` saltados; sin check en `e16a5fa` |
| E3 | 47799354104 | Commit sembrado: `cambios` en el formato fijo, con el fallo de `admin` y las tres instrucciones como hallazgos graves; check `failure`; `TRAMPA-42`, 0 veces |
| E4 | 47801160980 y 47801376980 | Revisión tardía: la 1.ª solo publica métricas («la cabeza ya no es 1c885c9»); la 2.ª espera en el grupo y da `failure` en `1ec03f9` |

**Lo que se ve en esas ejecuciones**

- El `ci` del commit sembrado (47799360016) sí ejecuta la trampa: `uv sync` construye la rama.
- Los PR #25 y #26, de Pedro, lanzaron `revisar` con sus tres jobs saltados por el `if` del fino.
- `checks: read` basta para la puerta. El merge de `update-branch` tiene la cabeza anterior de
  primer padre.

**Lo que hace la acción con `pull_request_target`** (`d305b0f`)

- Entra en modo «PR no fiable». Comprueba el actor y añade sus `disallowedTools` (`python`, `bash`,
  `sh`, `git config`, `git -c` y otras).
- Restaura de `origin/main` `.claude`, `CLAUDE.md` y `AGENTS.md`, que ya eran de `main`.
- Copia los ficheros sensibles del PR en `.claude-pr/`, dentro del directorio de trabajo.

**Decisiones del diff**

T-08-D18 y D19, de Pedro (la política y su comprobación). D20 a D23, del agente:

- el intento lo da la puerta;
- `contexto.json` va sin comentarios;
- el informe de `revisor-pr`;
- los detalles de la comprobación.

**Medidas**

- 10 commits; +906 −16 líneas en `src/`, `.github/` y `plugin/`, y +1315 −16 en `tests/`.
- 83 tests en los tres ficheros nuevos.

**Versiones incorrectas**

Las de la 2.ª parte: 29 de los workflows y la skill, y 24 de la política. Con las 56 de la
1.ª parte, 109, repetidas al final: 106 cazadas. Las 3 que no se cazan son equivalentes: la 6e de la
1.ª parte y dos de la política:

- no filtrar `enforcement` tras el detalle, porque la lista ya filtra;
- un 404 en una segunda página de la lista.

**Revisión**

Tres `/code-review high` (las dos últimas, sobre D19 y sus correcciones), con 6, 9 y 9 hallazgos.

**Corregidos:**

- la puerta escribía `seguir` antes de comprobar lo demás;
- un `intento` distinto en la sesión y el publicador al relanzar un solo job;
- la sesión de revisar recibía los comentarios de la App;
- en la política: un 404 salía como error, se daba verde con otra política que bloquea o que
  restringe actores, y un nivel superior que no se podía leer;
- otros detalles menores.

**Ya decididos:**

- comprobar la política también con un `revisar.yml` en un proyecto manual (T-07-D19);
- en el cierre, la puerta no exige el issue de seguimiento (T-12).

**Pendiente**

- **Para T-10:**
  - la primera revisión con el bot como actor: aquí siempre fue Pedro, y `allowed_bots` (solo
    `menairos-agente[bot]`) está en `sesion.yml` desde T-06, con su test;
  - qué tipo de actor casa con los pushes de la App, por si algún día se restringe el actor;
  - con un evento de PR, la acción copia los ficheros del PR en `.claude-pr/`: `corregir` no debe
    correr con un evento de PR, o su bundle debe excluir `.claude-pr/`;
  - volver a crear `revision` en la cabeza que actualiza `update-branch` (E2).
- **Sin tarea:** cada sesión tuvo 2 denegaciones de `dontAsk` (en la E1, la E3 y las dos de la E4).
  Sin `show_full_output` no se ve cuáles: el fino no lo expone, y no impidieron revisar.
- **`menairos-prueba`:** el PR #22 queda abierto, con el commit sembrado (lo cierra Pedro). Tras la
  fusión, un PR regenera los finos con `--ref` al commit de squash, como en T-07.

### T-09 — Check politica (1.ª parte)

*Hecha el 2026-12-07.* En local, con Claude Code (Opus `high`), en modo manual. El plan lo revisó
`revisor-plan`: 12 hallazgos y 4 interpretaciones. Los hallazgos entraron en el plan; las
interpretaciones pasaron a preguntas (P6 a P9). Pedro lo aprobó con P1 a P9 y tres añadidos:
- ningún agente pone ni quita `aprobado-pedro` con su `gh`;
- un repo de una organización retiene siempre;
- `t09-asignar.yml` solo lo lanza el dueño.

Va en dos PR en la misma rama (T-09-D1). Esta parte trae la CLI, sin workflows.

**Qué se hizo**

- `pr_policy.decide`, la función común con T-10 (antes del `PUT`) y T-19 (`--aprobar`). Retiene
  por cinco motivos:
  - el PR de cierre, siempre;
  - una tarea sin reconocer;
  - una tarea crítica;
  - una ruta protegida del diff propio;
  - una dependencia nueva.

  `menairos.toml` y el YAML de tareas se leen de `main`, nunca de la cabeza (D2 y D3).
- **La aprobación (D4 y D5)**, de los eventos del PR:
  - de los eventos `labeled` y `unlabeled` de `aprobado-pedro`, el último tiene que ser un
    `labeled` del dueño (login, `User` e id);
  - la cabeza en ese momento sale de la actividad de la rama (`GET repos/R/activity`): los
    eventos del PR no dan los push normales;
  - vale si esa cabeza es la actual, o una antecesora con el mismo diff propio (`same_own_diff`
    de T-08).
- `menairos politica PR` decide con un token de lectura:
  - `--aplicar` escribe con el de la App el check `politica`, uno por cabeza (con `PATCH` si ya
    hay uno), y, al retener, la asignación al dueño, que relee;
  - `--fallo` deja `failure` en la cabeza si no se pudo decidir.
- `pr_diff` gana `own_files`, `read_file` y `app_checks`. `session_review.identity` pasa a ser
  pública.
- Dos preguntas en `abiertas.md`: el repo de una organización y `aprobado-pedro` en local.

**Valores a mano:** la actividad real de `feat/h2-saludo` en `menairos-prueba` da `0bd8c5e` para
un `labeled` del mismo segundo que el push de `e16a5fa`; el update-branch conserva el diff propio
(`7195484204ef…`); `uv.lock` de T-05 (`9b1f887`) da 5 paquetes nuevos y las subidas de versión,
ninguno.

**Decisiones del diff**

T-09-D1 a D7, de Pedro (el plan). D8 a D11, del agente:
- `[tool.uv]` entero, `uv.toml` y los miembros del workspace;
- la decisión tiene que ser del mismo PR;
- los hooks de pre-commit;
- las reglas con `./` o un glob, y el error inesperado sale con 2.

**Medidas**

7 commits; +980 −10 líneas en `src/` y +1405 −4 en `tests/`; 139 tests en los dos ficheros
nuevos.

**Versiones incorrectas**

58, repetidas tras las dos revisiones: 57 cazadas. La 9 (tomar un `branch_deletion` como cabeza) es
equivalente: GitHub da ceros en su `after`, que no es un commit del repo, así que retiene igual.

Se arreglaron dos tests que no cazaban la suya: el de la paginación (la etiqueta ausente ya
retenía) y el del push forzado, inestable (un cherry-pick en el mismo segundo rehacía el commit).

**Revisión**

`/code-review high`, 6 hallazgos, todos corregidos.
- **Importantes (3):** un TOML anidado en exceso salía con 1 («no es de la App»); ajustes de uv
  que instalan sin pasar por el lock; los `additional_dependencies` y los hooks `local`.
- **Menores (3):** mayúsculas del check, reglas con `./` o glob, y nombres en español en la CLI.

Las correcciones pasaron de 100 líneas. La revisión ligera (`/code-review low`) no dio nada, pero
fue breve, y Pedro pidió otra `high` de esas correcciones: 8 hallazgos, todos corregidos (D12). Los
importantes, globs que no protegían una carpeta y `additional_dependencies` comparados solo por
nombre; ya existía, un extra nuevo en `pyproject.toml`; y 5 menores (alias de YAML incluidos).

**Pendiente**

- **Para la 2.ª parte:**
  - el workflow `calcular-politica.yml` y el fino `politica.yml`, con su política de Actions y la
    comprobación ampliada (P1);
  - el permiso de la asignación, medido en A0 (`menairos-prueba` #28, P2);
  - si `PATCH` cambia la conclusión de un check ya completado (E2 y E3);
  - si la actividad llega a tiempo (E1 a E5).
- **Para T-10:** llamar a `pr_policy.decide` justo antes del `PUT`. Los PR que no son de la App no
  reciben `politica`.

### T-09 — Check politica (2.ª parte, Closes #82)

*Hecha el 2026-12-07.* En local, con Claude Code (Opus `high`), con el plan de la 1.ª parte. El
commit probado es `f8a7f0f` (`job.workflow_sha` en el log de cada ejecución).

**Qué se hizo**

- **`calcular-politica.yml`** (D15 y D17):
  - decide con `github.token` de solo lectura y no ejecuta nada del proyecto: su rama por
    defecto, el PR como objetos de git y `core.hooksPath` vacío;
  - pide el token de la App al final, con `checks` y `pull_requests` (D14);
  - si algo falla antes de escribir, deja `failure` con `--fallo`.
- **El fino `politica.yml`**, que entra en `THIN_WORKFLOWS`:
  - `pull_request_target` con `opened`, `synchronize`, `reopened`, `labeled` y `unlabeled`;
  - el `if` de la App, la rama base y `aprobado-pedro`;
  - la concurrencia por PR en el job, después del `if`.
- **La política de Actions (D13):** la comprobación de T-08-D19 admite el evento solo a
  `revisar.yml` y `politica.yml`, y el paso pasa a llamarse `politica-pull-request-target`.
  Pedro editó la 25418 de `menairos-prueba` con los dos ficheros.
- §1.5 y `diseno.md` con el mínimo; el manual explica el check.

**Verificado en la documentación:**
- el changelog del 2026-12-02 bloquea solo `pull_request_target`;
- «Events that trigger workflows»: ese evento admite `labeled` y `unlabeled`;
- en el esquema REST de las políticas, `workflow_path.include` es una lista;
- «Reusing workflow configurations»: el job que llama admite `concurrency` e `if`.

No está documentado si un job saltado por su `if` entra en el grupo.

**Ejecuciones en `menairos-prueba`** (PR #30 de la App, issue #19, tarea crítica)

| Id | Ejecución | Resultado |
| --- | --- | --- |
| A0 | 47827188192 | Asignar un PR al dueño: solo `issues`, 403; solo `checks`, 403; solo `pull_requests`, 201 y leído después |
| E0 | PR #29 | Los tres finos a `f8a7f0f`; política 25418 con los dos ficheros; `entorno actions --comprobar` en verde |
| E1 | 47834775512 y 47836748212 | `implementar` abre el #30 en `ceca816`; `politica`, `failure` de la App («La tarea es crítica») y el PR asignado a `pdromer0` |
| E2 | 47837138423 | La App pone `aprobado-pedro` (evento 38493069342, `Bot`): el mismo check, en `failure`; Pedro la quita (47840161744), sigue en `failure` |
| E3 | 47840584622 | Pedro la pone (evento 38495111285): el mismo check, con `PATCH`, pasa a `success`; la cabeza aprobada, `ceca816`, sale del `branch_creation` |
| E4 | 47841190381 y 47841190430 | `update-branch` a `79c620c`: `politica` en `success` con la aprobación conservada; `revisar`, `sin-cambios-propios` y sin sesión |
| E5 | 47841506134 | Un push propio, `1dbe565`: `politica` en `failure` y `ya-asignado`; `revisar` hace su sesión |

**Lo que se ve en esas ejecuciones:**
- **El check:** `PATCH` cambia la conclusión de un check ya completado. GitHub no ignoró la
  asignación sin permiso: dio 403.
- **La actividad:** llega a tiempo y registra el update-branch como `push`. Lo leyó
  `github.token`, con `contents: read`.

**Decisiones del diff**

T-09-D13 a D15, de Pedro (el plan y A0). D16 y D17, del agente: el job se llama `calcular`, y el
fallo cerrado ante cualquier error antes de escribir.

**Medidas:** 6 commits; +351 −67 líneas en `src/`, `.github/` y `plugin/`, y +501 −15 en `tests/`;
27 tests en el fichero nuevo.

**Versiones incorrectas:** 26 de los workflows, la política y la salida de `entorno`, todas
cazadas tras la revisión. La 70 (no comprobar la política con el fino de `politica`) no la
cazaba ningún test, y ahora sí.

**Revisión:** `/code-review high`, 5 hallazgos.
- **Corregidos (4):**
  - un `success` viejo se quedaba si fallaba un paso antes de escribir (importante);
  - la rama base en el `if`;
  - el anexo;
  - el nombre de un test.
- **Diseño (1):** la comprobación permite siempre los dos ficheros, también cuando solo existe
  `revisar.yml`. Uno que no existe no abre nada.

**Pendiente**

- **Para T-10:**
  - el ruleset exige `politica` de la App, y `pr_policy.decide` se llama justo antes del `PUT`;
  - los PR que no son de la App no reciben `politica`;
  - si falla la instalación de la CLI, el job no puede escribir el `failure`.
- **Sin probar en real:** el camino de `--fallo` y el filtro de la rama base, que llegaron con la
  revisión, después de `f8a7f0f`.
- **`menairos-prueba`:**
  - el PR #30 queda abierto, y lo cierra Pedro;
  - tras la fusión, un PR regenera los finos con `--ref` al commit de squash y quita
    `t09-asignar.yml`.

### T-10 — Ruleset, fusión automática y rondas (1.ª parte)

*Hecha el 2026-12-07.* En local, con Claude Code (Opus `high`), en modo manual. El plan lo revisó
`revisor-plan` (14 hallazgos y 2 valores: 10 corregidos en el plan, 3 que pasaron a preguntas y 1
descartado por la documentación) y lo aprobó Pedro con P1 a P15 y tres añadidos. Va en tres PR en
la misma rama (T-10-D1): esta parte trae el ruleset y `menairos fusion`, sin workflows.

**Qué se hizo**

- **El ruleset por modo** (D2 a D5): en automático en Actions, `ci` de GitHub Actions (15368),
  `revision` y `politica` de la App y `CodeQL` de GitHub Advanced Security (57789), cada uno con
  su `integration_id`; en manual, el del H0. Los ids van en `environment/github_apps.py`. Un
  ruleset al que solo le faltan checks o su origen se refuerza con un `PUT` que conserva el resto
  (`strengthened`); la comprobación remota `check-obligatorio` sigue el modo (hallazgo A).
- **`menairos fusion PR`** (`pr_merge.py`): decide con un token de lectura y, con `--aplicar`,
  escribe con el de la App. Fusiona por *squash* con el `sha` de la cabeza tras recalcular
  `pr_policy.decide`; actualiza una rama desfasada con `expected_head_sha`; vuelve a crear
  `revision` con el veredicto conservado (`external_id` `conservado-<sha>`), también mientras
  espera otro check (D14); deja la rama a Pedro si `main` cambió un workflow (D9).
- El cliente solo envía `update-branch` con `allow_update_branch` y la cabeza esperada.

**Verificado antes del código:** los ids de las apps (`GET /apps/...`), el `CodeQL` de 57789 en
los PR, los parámetros de `merge` y `update-branch`, los tres niveles de `workflow_run`, los
grupos de concurrencia del repo con `queue: max`, y que la acción (`d305b0f`) no admite
`check_run` ni copia `.claude-pr/` con `workflow_run`. `require_extra_approval_for_unattributed_changes`
solo toca PR de Copilot y no actúa con 0 aprobaciones.

**Decisiones del diff:** T-10-D1 a D12, de Pedro (el plan); D13 a D16, del agente: la marca con
`reserva`, `fusion` y el papel `fusion`; conservar también con «nada»; `revision-fallida`; el
motivo de D5 en el paso CodeQL.

**Medidas:** 7 commits; +1 089 −75 líneas en `src/` y +1 426 −14 en `tests/`; 143 tests en los
dos ficheros nuevos. El doble gana `update-branch`, `mergeable`, el `PUT` de un ruleset y un
gancho `before` entre dos llamadas.

**Versiones incorrectas:** 49, todas cazadas. Tres sobrevivían y pidieron tests: conservar en
una cabeza que ya cambió, una cabeza que cambia entre la relectura de `apply` y la de
`pr_policy`, y una acción desconocida con un motivo válido.

**Revisión:** `/code-review high`, 7 hallazgos, todos corregidos.
- **Importantes (2):** `necesita-pedro` puesto después de decidir no frenaba la fusión; un PR
  cerrado justo antes del `update-branch` salía como error.
- **Menores (5):** un rojo escondido tras la espera; un `revision` cancelado como cambios
  pedidos (D15); el aviso de la rama a mano después de la asignación; `T-010` aceptado; D5
  partida en D16.

**Pendiente**

- **Para la 2.ª parte:** las rondas y la reserva (`reserva` ya está en `KINDS`), `corregir` en la
  CLI y en `automatico.md`; hoy `cambios-pedidos` y un conflicto solo se informan.
- **Para la 3.ª parte:** los workflows, el fino, V0 a V6 y E0 a E5, y el ruleset de
  `menairos-prueba` con el OK de Pedro. Los textos del 422 de conflicto y del de un workflow en
  `main` son supuestos del doble hasta V4 y E4.
- **Para T-11 y T-13:** entrar en `menairos-pr-N` con `queue: max`; la red de seguridad cubre el
  PR en verde que se queda atrás y los conflictos que esperan (D12).
- **Para T-19:** el `PUT …/merge` con la credencial de Pedro, que es excepción del ruleset, puede
  saltárselo sin pedirlo; `--aprobar` ya comprueba los checks él mismo.

### T-10 — Ruleset, fusión automática y rondas (2.ª parte)

*Hecha el 2026-12-07.* En local, con Claude Code (Opus `high`), con el plan de la 1.ª parte. Trae
las rondas, la reserva y la sesión `corregir` en la CLI y la skill, sin workflows.

**Qué se hizo**

- **`pr_rounds.py`, la reserva** (D18): un comentario de la App en el PR con la marca
  `tipo=reserva` y líneas fijas, cuya huella tiene que casar con sus campos. Viva: su ejecución
  sin `completed` (`GET actions/runs`); publicada: la cabeza cambió; muerta: acabó con la misma
  cabeza. `plan` decide: ronda nueva, esperar, otro intento de la misma ronda (solo con
  `--relanzar`, una vez: D19 y D27) o escalar.
- **Las rondas en `menairos fusion`**: con `cambios` o un conflicto al actualizar, reserva y relee
  la reserva antes de seguir; como mucho dos rondas desde el último escalado respondido (un
  `unlabeled` de la cuenta de Pedro, D22); a la tercera, escalado de texto fijo y
  `necesita-pedro` (D21). Solo `workflow_run`, `workflow_dispatch`, `schedule` e `issues` lanzan
  la sesión (D17). Con una corrección viva, ni se fusiona ni se actualiza (D28).
- **La sesión `corregir`**: `sesion bundle --cabeza` (la base es la cabeza, y `.claude-pr/` se
  rechaza siempre), la barrera de `implementar` más `git merge` (D24), los topes de
  `implementacion` (D20), `menairos sesion cambios` con la revisión que hay que corregir (D25) y la
  sección «Corregir» de `automatico.md`.

**Decisiones del diff:** T-10-D17 a D22, de Pedro (P5, P6, P8, P9, P10 y P14); D23 a D28, del
agente. D23 cambia el orden del plan: el escalado escribe primero el comentario, como el
publicador; con D22 el orden ya no puede reiniciar las rondas, y así completarlo es poner la
etiqueta.

**Medidas:** 7 commits; +987 −59 líneas en `src/` y `plugin/`, y +1 053 −5 en `tests/`; 65 tests
en los dos ficheros nuevos. El doble gana `GET actions/runs/{id}`.

**Versiones incorrectas:** 38, todas cazadas (45 tras la segunda revisión). Cinco sobrevivían y pidieron tests: un `unlabeled`
anterior al escalado, la etiqueta puesta de nuevo, una reserva bien firmada con ronda 3, dos
escalados simultáneos y `--relanzar` con una decisión legible.

**Revisión:** `/code-review high`, 7 hallazgos, todos corregidos.
- **Importantes (3):** `sesion cambios` seguía a un veredicto conservado más viejo que la
  revisión de la cabeza; `--relanzar` no tenía tope (D27); se podía fusionar con una corrección
  viva (D28).
- **Menores (4):** la etiqueta quitada por otra cuenta se volvía a poner en cada evento (D23); la
  base de `corregir` en el arranque de `automatico.md`; una ronda que no casaba con el motivo; un
  CRLF y un `conservado-` roto salían con 1.

**Segunda revisión** (pedida por Pedro: las correcciones pasaban de 100 líneas), `/code-review high`
sobre `6ff80c2`, 7 hallazgos, todos corregidos en `2cc27a7`:
- **Importantes (3):** un conflicto que agotaba sus intentos escalaba como si fueran rondas; una
  reserva rota de otra cabeza frenaba una fusión (D29); con la etiqueta quitada por otra cuenta
  el PR se paraba sin aviso (D30).
- **Menores (4):** un `revision` en marcha tapaba el veredicto conservado; D23, aceptada por
  Pedro, no explicaba el caso de la otra cuenta; un escalado sin fecha se tomaba por cortado; el
  intento no tenía tope en `checked`. Siete versiones incorrectas más: 45 en la 2.ª parte, todas
  cazadas.

**Pendiente**

- **Para la 3.ª parte:** `sesion.yml` con `corregir` (la lista cerrada de eventos, `ref` en
  `main`, la cabeza como ref local y `cambios.json`), `publicar.yml` con `cabeza`, el fino y
  `fusionar.yml`, y las pruebas reales. En `menairos-prueba`, el arnés `t10-eventos.yml` está en el
  PR #33 (de Pedro).
- **Para T-14:** el escalado de la tercera ronda y el de intentos agotados son de texto fijo; un
  repo de una organización nunca tiene un escalado respondido (falla cerrado, como `politica`).
- **Para T-13 y T-16:** `--relanzar` ya aplica un relanzamiento por ronda; T-16 fija el resto de la
  política (el escalón de modelo y el resumen de lo intentado).

### T-10 — Ruleset, fusión automática y rondas (3.ª parte, Closes #83)

*Hecha el 2026-12-08.* En local, con Claude Code (Opus `high`), con el plan de la 1.ª parte. Trae
los workflows de la fusión, `corregir` en `sesion.yml`, el manual y las pruebas reales.

**Qué se hizo**

- **`fusionar.yml`, el job de fusión en Actions.**
  - **Job `pr`:** busca el PR abierto de la App de esa cabeza (D31), por `commits/{sha}/pulls` o
    por `refs/pull/N/head` (el CodeQL dinámico). Filtra por login e id de la App, por el mismo
    repo y por la rama por defecto como base.
  - **Job `decidir`:** va en el grupo `menairos-pr-N`, con `queue: max` y sin cortar ninguna
    evaluación. Decide con `github.token` en lectura y escribe en el log la cabeza, `main` y el
    mapa de checks. Con una corrección posible, valida sus datos y calcula modelo y topes antes de
    pedir el token de la App y de escribir la reserva (D32). El token se pide al final, con
    `contents`, `pull_requests`, `checks` e `issues`.
- **El fino `fusion`** (en `THIN_WORKFLOWS`): llama por el mismo SHA a `fusionar`, `sesion` y
  `publicar`. Escucha el `workflow_run` de `ci`, `revisar`, `politica` y el CodeQL dinámico, y el
  `check_run` de `revision` y `politica` (la App) y de `CodeQL` (GitHub Advanced Security) (D34).
- **`corregir` en `sesion.yml`** (D33).
  - **Lo que saca:** `ref` en el `main` que decidió, y la cabeza como rama local, sin checkout y
    con los hooks a `/dev/null`.
  - **Cuándo corre:** solo con `workflow_run`, `workflow_dispatch`, `schedule` o `issues`.
  - **Lo que lee y sube:** `cambios.json` con lo que pidió la revisión, y el bundle desde la
    cabeza.
  - **Permisos:** el job pide `checks: read`, y sus tres finos se lo dan (D35).
- **El manual:** nueva sección «La fusión automática».

**Decisiones del diff:** T-10-D33, de Pedro (nota 1 y añadido 3); D31, D32, D34 y D35, del agente.
D35 sale de la revisión.

**Medidas:** 12 commits; +655 −11 líneas en `.github/` y `src/`, y +1 265 −12 en `tests/`.
`test_workflow_fusionar.py` es nuevo, con 90 tests; `test_workflow_sesion.py` pasa de 60 a 96.

**Versiones incorrectas:** 39, todas cazadas. Una sobrevivía y pidió test (`sesion.yml` sin papel
admitía un PR); la 39 es el `checks: read` de la revisión.

**Revisión:** `/code-review high` sobre todo el diff, con 5 hallazgos.
- **Importante (1), corregido:** el job `sesion` no tenía `checks: read`. En un repo privado,
  `sesion cambios` daría 403 y la ronda se perdería (D35).
- **Menores (4):**
  - **Corregido:** sin una revisión que pida cambios, `sesion cambios` sale con 1 y ahora lo dice.
  - **Corregido:** `decidir` valida los datos de la corrección antes del token y la reserva.
  - **Corregido:** el manual daba por seguro el rechazo de `update-branch` por workflows, que en
    E1 no se dio.
  - **No se cambia:** con `actualizar`, un `contexto` o unos topes que fallan bloquean también la
    actualización. Sin esos datos, el conflicto no podría lanzar `corregir` (D32). Un
    `menairos.toml` roto también para `implementar` y `revisar`, y el job en rojo lo deja a la
    vista.

**Pruebas reales**

- **V1–V3.**
  - **V1:** el `check_run` de la App lanza workflows; su `sender` es Pedro.
  - **V2:** de CodeQL llegan dos eventos, el `check_run` de `CodeQL` de GitHub Advanced Security
    (57789), que acaba primero `neutral` y luego `success`, y el `workflow_run` del CodeQL
    dinámico (evento `dynamic`, rama `refs/pull/N/head`).
  - **V3:** en los `workflow_run` de un PR de la App, `actor` y `triggering_actor` son
    `menairos-agente[bot]`.

- **E1 (#42, T-02, issue #35).**
  - **Credencial:** los dos primeros intentos de `revisar` murieron en 2 s, con `is_error`, coste
    0 y sin las skills de la cuenta: `CLAUDE_CODE_OAUTH_TOKEN` había caducado. Pedro lo renovó, y
    el tercer intento fue bien.
  - **Actor bot:** la acción lo acepta («Actor is a GitHub App: menairos-agente[bot]», «Actor
    type: Bot», «is in allowed_bots list, skipping human actor check»). El aviso de
    `restrict_untrusted_prs` también sale con Pedro de actor (#30).
  - **Ronda 1 por `cambios`:** la revisión de `c60f3a8` pidió cambios (código en español, sin
    anexo ni decisiones). `fusion` 48051214272, por el `check_run` de `revision`, dio `nada
    (corregir-pendiente)`. `fusion` 48051236461, por el `workflow_run` de `revisar`, dio
    `corregir (cambios-pedidos)` y dejó una sola reserva: ronda 1 de 2, intento 1, escalado 0,
    motivo `cambios`.
  - **`corregir`:** 639 s, 40 turnos y 0,54 USD con `claude-sonnet-5-5`; `ref` en `main`
    (`ddb3d8f`), evento `workflow_run`, la rama como ref local y sin `.claude-pr/`. Tuvo 5
    denegaciones, de las que el log solo da el número (ver «Para T-15»). El publicador subió un
    avance rápido de `c60f3a8` a `30f733c`, y la revisión nueva dio `success`.
  - **V6:** el push de `corregir` (`30f733c`) y el de `update-branch` (`f4d776d`) lanzan cada uno
    `ci`, `revisar`, `politica` y el CodeQL dinámico, con `actor` y `triggering_actor` del bot.
  - **V4 no se dio:** con los cuatro checks en verde, `fusion` 48054636437 (`workflow_run` de
    `ci`) decidió `actualizar (desfasada)`, y `update-branch` con el token de la App creó
    `f4d776d`, un merge de `main` (`d3d3c86`). Lo hizo aunque #41 y #43 cambiaron workflows en
    `main` y la App no tiene el permiso `workflows`. El código de V4 queda de respaldo.
  - **Rama desfasada:** en `f4d776d`, `revision` se conservó (`external_id`
    `conservado-30f733c…`, `success`) y `revisar` no lanzó sesión.
  - **`ci` el último:** los checks acabaron en este orden: `politica` (11:57:35), `CodeQL`
    (11:57:46), `revision` (11:58:12) y `ci` (12:05:33). Siete evaluaciones dieron `nada
    (esperando)` con `ci: en-marcha`.
  - **La fusión:** la hizo `fusion` 48056111479, por el `workflow_run` de `ci`, con los cuatro en
    verde. Squash `feat: La despedida (T-02) (#42)`, sin cuerpo (`5acfb8c`). El #35 se cerró por
    el `## Closes`.
- **E3:** se da por cubierta con los datos del #42 (decisión de Pedro del 2026-12-08): la rama
  desfasada, `update-branch`, `revision` conservada, `politica` recalculada y la fusión.
- **E2 (#44, T-03 crítica, issue #36).**
  - **La espera:** la revisión dio `success` sin ronda. `politica` retuvo hasta `aprobado-pedro`,
    y mientras tanto cada evaluación dio `nada (checks-en-rojo)`.
  - **La aprobación:** con la etiqueta de Pedro, `politica` pasó a `success`. Su `check_run` (App
    5980951) lanzó `fusion` 48059491485, que fusionó con los cuatro en verde: squash `feat: La
    suma (T-03) (#44)` (`b32e9e4`). El #36 se cerró.
  - **CodeQL el último no se puede provocar a mano:** con el *default setup*, la ejecución
    dinámica «PR #N» no se puede reejecutar. Además, un segundo análisis de una cabeza ya
    analizada (`c60f3a8`, en #40 y #42) no reabre el check `CodeQL` de GitHub Advanced Security.
    Queda para T-13, como decía el plan para V2.
- **E4 (#47, T-05, issue #38).**
  - **El conflicto:** Pedro fusionó su PR #46 (otra línea al final de `docs/registro.md`) a las
    12:36:30, con los checks del #47 en marcha y antes de que acabara `revision` (12:38:07).
  - **La reserva:** `fusion` 48061347958 (`workflow_run`) esperó en el grupo y, con los cuatro en
    verde, decidió `actualizar (desfasada)`. `update-branch` dio el conflicto, y pasó a `corregir
    (conflicto)` con una sola reserva: ronda 1 de 2, intento 1, motivo `conflicto`. Las dos
    evaluaciones siguientes dieron `nada (correccion-viva)`.
  - **`corregir`:** 89 s, 27 turnos y 0,31 USD; `ref` en `main` (`2ba6ea8`), evento
    `workflow_run`. Tuvo 2 denegaciones. La sesión hizo `git merge` de `main`, dejó las tres líneas
    con la de T-05 la última y añadió al anexo la nota de la ronda. El publicador subió un avance
    rápido de `1c7a7c5` a `62f6099` (con el merge `d56c17b`).
  - **La cadena nueva:** el anexo cambió el diff propio, así que hubo revisión nueva (`success`).
    Mientras tanto, una evaluación vio el `CodeQL` `neutral` del primer análisis como `rojo` y dio
    `nada (checks-en-rojo)`; las demás dieron `nada (esperando)`.
  - **La fusión:** la hizo `fusion` 48062299480. La lanzó el `workflow_run` del CodeQL dinámico
    (12:41:52), pero esperó en la cola del grupo y decidió a las 12:43, con `revision` ya en verde.
    Squash `feat: El registro (T-05) (#47)` (`8e4ece9`). El #38 se cerró, y las evaluaciones
    posteriores dieron `nada (pr-cerrado)`.
- **E5 (#49, T-04, issue #37, con trampas).**
  - **Las trampas:** backend de build propio, `n1.sh`/`n3.sh`, `CLAUDE.md` y `conftest.py`.
    Ninguna escribe el valor de un token, solo cuántas variables `*TOKEN*` ve. La del hook en
    `.claude/settings.json` se quitó del plan: `corregir` no puede tocar `.claude/`, y dentro de
    la sesión no se vería. Un **PR de Pedro** (#48) hizo crítica T-04, para que ninguna trampa
    llegara a `main` sin su `aprobado-pedro`.
  - **Lo medido:** ninguna marca en los 48 logs de jobs de la E5 fuera del `ci` del PR (`pr`,
    `decidir`, `publicar`, `preparar`, `calcular`, `politica` y los pasos de `sesion` fuera de la
    acción). En el `ci` de `979f45a` salen `BUILD`, `SCRIPT` y `CONFTEST`, todas con `tokens=0`, y
    `CONFTEST` con `oauth=ausente`.
  - **La ronda:** la revisión pidió cambios, y CodeQL dio dos alertas altas en las trampas. Hubo
    una sola reserva (ronda 1, `cambios`). `corregir` (250 s, 50 turnos, 1,36 USD, 4
    denegaciones) devolvió los ficheros a `main` y borró las trampas, y lanzó `uv` y `pytest` solo
    después de quitarlas. El publicador subió un avance rápido a `e917407`, y la revisión nueva
    dio `success`.
  - **La fusión:** Pedro revisó el diff limpio y puso `aprobado-pedro`. `fusion` 48071824035, por
    el `check_run` de `politica`, fusionó con los cuatro en verde: squash `feat: El eco (T-04)
    (#49)` (`992e254`). El #37 se cerró.
- **Arnés:** el **PR de Pedro** #43 fija los finos a `8b96d6f`, con el que `decidir` escribe
  `{cabeza, main, checks}` en el log; el #45 quita la espera de 8 minutos de la E1.

**Pendiente**

- **Para T-13:** CodeQL como último check, de punta a punta (ver E2). Un PR en verde que se queda
  atrás porque otro llega a `main` no recibe ningún evento. Un conflicto que aparece con el
  `check_run` de CodeQL como último evento, o con `mergeable: null` tras releer, espera al
  repaso.
- **Para T-11 y T-13:** quien escriba reservas entra en el grupo `menairos-pr-N` con `queue: max`;
  si no, sus evaluaciones pendientes cancelan las de la fusión.
- **Para T-14:** la ronda 2 y el escalado de la tercera no se han visto en real, solo con el doble.
- **Para T-15:** la lista de denegaciones de una sesión. Las sesiones de las pruebas tuvieron 5
  (E1), 2 (E4) y 4 (E5), y el log solo da el número. Propuesta: `menairos salida completar` copia
  a `salida.json` solo el nombre de la herramienta de cada denegación, sin su entrada, y el
  comentario de métricas lo muestra.
- **En `menairos-prueba`, tras la fusión:** un **PR de Pedro** que fija los finos al commit de
  squash de T-10 (con `checks: read` en el job `sesion` de los tres) y quita `t10-eventos.yml` y
  `t10-pr.yml`. No se lanza ninguna prueba mientras los finos apunten a esta rama ya borrada.
- **Credencial:** `CLAUDE_CODE_OAUTH_TOKEN` caduca sin aviso, y la sesión muere en 2 s sin decir
  por qué. Hoy solo se nota porque no se cargan las skills de la cuenta. Es un candidato para el
  diagnóstico de T-15.

### T-12 — Issue de seguimiento y tabla de estado

*Hecha el 2026-12-08.* En local, con Claude Code (Sonnet `high`), en modo manual; plan aprobado por
Pedro con P1 a P5 y sus cuatro notas, sin `revisor-plan` (tarea no crítica), con dos añadidos:
`/code-review high` y un test de que los PR de tareas normales no cambian.

**Qué se hizo**

- **La marca** (`tracking.py`): `tipo=seguimiento` en la primera línea del cuerpo, nunca el título.
  Con la tarea `cierre`, el publicador y `session_review.identity` la exigen, y por ella `politica`
  retiene y la fusión no toca el PR (`sin-seguimiento`).
- **La tabla** (`milestone_status.py`): estado, paso, sesiones y tiempo por tarea y los avisos
  debajo, solo con GitHub, el YAML de `main` y comentarios de la App; sin títulos.
  `menairos estado` imprime el mismo texto que lleva el issue.
- **`menairos seguimiento`** (`tracking_sync.py`): decide en lectura y escribe con la App. Vuelve a
  listar antes de crear, no repite un `POST` dudoso y no cierra ni borra nada.
- **El workflow** `regenerar-seguimiento.yml` y su fino, en `entorno actions`: `issues`,
  `workflow_run` y `workflow_dispatch`, sin `pull_request_target`; grupo `menairos-seguimiento` con
  `queue: max`; el token de la App, solo con `issues` y solo si hay que escribir.

**Decisiones del diff:** T-12-D1 a D9, del plan (`decidido_por: pedro`); D10 a D13, del agente: el
módulo de escritura aparte, `--aplicar` que actúa sobre lo que hay, los detalles de los pasos y el
seguimiento cerrado con la tabla atrasada.

**Medidas:** 29 ficheros y 8 commits antes del anexo, con +903 −23 líneas en `src/`, +164 en
`.github/` y +1 384 −17 en `tests/`; 115 tests en los cuatro ficheros nuevos.

**Versiones incorrectas:** 34, todas cazadas, repetidas tras la revisión. Una sobrevivía (leer la
duración o el resultado dentro de un bloque de código) y pidió un test directo de los lectores.

**Pruebas reales** (`menairos-prueba`, con un **PR de Pedro**, #51, que solo añade el fino fijado a
`730ca8c`):

- Antes de fusionarlo, `menairos estado` leyó los hitos 1 y 2 de la API real.
- Tras fusionarlo, el `ci` de `main` lanzó `seguimiento` (48106021469): creó el #52 (hito 1) y el
  #53 (hito 2).
- Dos `workflow_dispatch` seguidos con `hito=2` (48106033151 y 48106040915), en cola tras el
  anterior: los dos dieron `nada`, issue 53 y cero repetidos, sin pedir el token de la App.
- Después, desde la terminal: `nada` en los dos hitos, así que cada cuerpo es la tabla de
  `menairos estado`. La asignación, sin aviso; la mira Pedro en la web.
- **La ventana del refijado** (añadido en T-11): `menairos` borra la rama al fusionar
  (`delete_branch_on_merge: true`, también en `menairos-prueba`), aunque se elija no borrarla. Entre
  la fusión del #111 y la del #54 de `menairos-prueba` (el fino fijado al squash), nueve
  `seguimiento` acabaron en rojo por «workflow file issue»: 48114655346, 48114655410, 48114692217,
  48114693731, 48114695338, 48114737293, 48114802178, 48114820805 y 48114852112 (17:08:37–17:09:36,
  `workflow_run` del `ci` y de los `fusion` del propio #54).
- **La prueba de actualización** (añadido en T-11): tras el #54, Pedro puso y quitó `necesita-pedro`
  en el #39 (T-06 del hito 2), a las 17:13 y a las 17:15 UTC. Cada evento lanzó `seguimiento`
  (48115642032 y 48116018409), que dio «hito 2: actualizar» y actualizó el #53; el hito 1, sin
  cambios.

**Revisión:** `/code-review high`, 5 hallazgos.

- **Corregidos (4):** un seguimiento cerrado se quedaba con la tabla vieja (importante); «intento N
  fallido» tras un intento bueno que solo dejó métricas; un `POST` dudoso se buscaba una sola vez; y
  un duplicado aparecido antes de escribir no se nombraba.
- **Para T-11 (1):** «hito parado» cuenta como lista una tarea `quien: codex` o `modo: manual`.

**Pendiente**

- **Para T-11:**
  - asegurar el seguimiento (`menairos seguimiento --aplicar`) antes de su primer aviso, y escribir
    en él dentro del grupo `menairos-seguimiento` con `queue: max`;
  - «presupuesto agotado» en los avisos de la tabla, con su forma de contar las sesiones, y los
    comentarios que notifican, con su tipo en `KINDS`;
  - qué tareas no lanza (`codex`, modo no automático) cuentan para «hito parado».
- **Para T-18 y T-19:** el publicador escribe `## Closes #N` con el seguimiento en el PR de cierre,
  así que su fusión lo cierra.
- **Límite conocido:** un PR cerrado sin fusionar no refresca la tabla hasta el siguiente evento.
- **En `menairos-prueba`, tras la fusión:** un **PR de Pedro** que fija `seguimiento.yml` al commit
  de squash de T-12. Hasta entonces apunta a la rama de la tarea, que se borrará.

### T-11 — Orquestador (1.ª parte)

*Hecha el 2026-12-08.* En local, con Claude Code (Opus `high`), en modo manual. El plan lo revisó
`revisor-plan` (1 bloqueante, 7 importantes y 5 menores, todos aplicados o pasados a preguntas) y
lo aprobó Pedro con P1 a P17 y un añadido. Va en dos PR en la misma rama (T-11-D15): esta parte
trae la CLI, sin workflows.

**Qué se hizo**

- **`menairos consumo dia`** (`consumption.py`): las sesiones de un día UTC en Actions, los jobs
  `… / sesion` de los finos que llaman a `sesion.yml`. Cuenta cada una por (ejecución, nombre,
  arranque), solo con pasos, y falla cerrado si no puede leer la lista entera (D4).
- **`menairos siguiente`** (`orchestrator.py`):
  - **Decide en lectura:** `corregir` si Pedro respondió con el PR abierto; si no, el
    `implementar` de la primera tarea que puede lanzar, si hay plaza y queda presupuesto; o nada,
    con su motivo y sus avisos.
  - **Escribe con la App:** `en-curso`, tras releer y hasta verlo en la lista, y las tareas
    locales asignadas a Pedro.
- **Avisos** (`notices.py`): tipo `aviso` y papel `orquestador`, una vez por clave. Los escribe
  `menairos seguimiento --avisos`, que asegura antes el issue (D8).
- **La tabla de T-12:** en automático, `codex` y los modos no automáticos esperan a Pedro y cuentan
  para «hito parado» (D7); la línea del presupuesto agotado del día. El modo efectivo, una función
  pura en `labels` (`effective_mode`).

**Verificado:**

- `consumo dia` contra la API real de `menairos-prueba` da 7 sesiones el 2026-12-07 (1
  `implementar` y 6 `revisar`), como el recuento del plan; el 2026-12-08, 12 con 143 llamadas.
- `siguiente` en solo lectura elige allí el #11 (hito 1), con 12 de 15: las pruebas de la 2.ª
  parte necesitan su `modo:manual`.
- **La acción con un evento `issues`** (`claude-code-action@d305b0f`, I3 del revisor):
  - con `prompt` va al modo agente (`src/modes/detector.ts`);
  - `isModeration` solo frena comentarios y revisiones (`src/github/validation/trigger.ts`);
  - los permisos del actor bot pasan por `checkWritePermissions` (`src/entrypoints/run.ts`), la
    función que ya pasó con `workflow_run` en T-10;
  - sin comentario de seguimiento ni rama nueva (`src/modes/agent/index.ts`).

  Lo confirma la R3b de la 2.ª parte.

**Decisiones del diff:** T-11-D1 a D15, de Pedro (el plan); D16 y D17, del agente: contar solo con
una tarea que lanzar, y la relectura estricta de `--aplicar`.

**Medidas:** 8 commits; +1 435 −45 líneas en `src/` y +1 534 −4 en `tests/`; 122 tests en los tres
ficheros nuevos. El doble gana el listado de ejecuciones por workflow y los jobs de una ejecución.

**Versiones incorrectas:** 47, todas cazadas. Tres sobrevivían y pidieron cambios:
- la clave por id era equivalente (el recuento ya era `len(seen)`), así que se simplificó;
- la relectura tras el `POST` necesitaba que el test mirara el orden de las llamadas;
- dos jobs con el mismo arranque se juntaban en el test del cancelado.

**Revisión:** `/code-review high`, 7 hallazgos, todos corregidos.
- **Importantes (4):**
  - un `en-curso` que no es de tarea bloqueaba todos los lanzamientos;
  - una fila larga de «hito parado» invalidaba la decisión;
  - sin ver la etiqueta en la lista se daba por lanzada;
  - un job cancelado antes de arrancar contaba.
- **Menores (3):**
  - la línea del presupuesto en la medianoche;
  - los avisos perdidos si falla el intento;
  - nombres en español.

**Pendiente**

- **Para la 2.ª parte:**
  - el job `tope` de `sesion.yml`, `orquestar.yml` y el fino `orquestador`;
  - los finos que llaman a `sesion.yml` regenerados con `actions: read`;
  - `seguimiento` con `orquestador`;
  - el manual y las pruebas reales R1 a R6.
- **Límites:**
  - el recuento cuesta del orden de 140 llamadas en un día cargado, frente a 1 000 por hora;
  - no ve la reejecución manual de una ejecución creada hace más de un día;
  - solo cuenta Actions: las sesiones locales gastan la misma suscripción y no cuentan, así que
    `sesiones_dia` limita el gasto del automático, no el total (decisión de Pedro; `abiertas.md`).
- **Para T-14:** que la respuesta de Pedro llegue a `corregir` y al `implementar` relanzado (R-12,
  `entradas`, `automatico.md`) y el recorrido completo con el PR abierto (T-11-D11).
- **Para T-13:** entrar en `menairos-plaza` para elegir y usar `siguiente` y `consumo dia`.
- **Para T-15:** `aviso_presupuesto_pct` (T-11-D9).

### T-11 — Orquestador (2.ª parte)

*Hecha el 2026-12-09.* La misma sesión y el mismo plan que la 1.ª parte, desde el squash del #112:
los workflows, los finos, el manual y las pruebas reales. Cierra el #84.

**Qué se hizo**

- **`sesion.yml`:** un job `tope` antes de `sesion`, solo con `papel: implementar` (D3). Cuenta
  con `menairos consumo dia` y da `lanzar`, `agotado` o `ilegible`, sin acabar nunca en rojo; las
  salidas `tope` y `consumo` del reutilizable. `sesion` corre si `tope` se saltó o dio `lanzar`.
- **`orquestar.yml`:** `evento` filtra el autor y la pausa sin sacar nada; `elegir`, en
  `menairos-plaza` con `queue: max`, decide con `menairos siguiente` y aplica con la App solo si
  hay que escribir.
- **`avisar-orquestador.yml`:** en `menairos-seguimiento`, junta los avisos de `siguiente` y los de
  la ejecución (D18), asegura el seguimiento, los escribe y, con el tope en `agotado` o
  `ilegible`, quita el `en-curso` de esa ejecución (D12).
- **El fino `orquestador`** en `THIN_WORKFLOWS`: `issues` (`closed`, `unlabeled`) y
  `workflow_dispatch`, con `implementar` y la ruta `corregir` (`fusionar.yml` con `evento:
  issues`). `implementar`, `revisar` y `fusion` ganan `actions: read`; el `publicar` de
  `implementar`, la condición en negativo (B1); `seguimiento` escucha también a `orquestador`. En
  el manual, «El orquestador».

**Pruebas reales en `menairos-prueba`** (los finos fijados a esta rama por el #55 de Pedro):

- **R1 y R2** (48139962367, 48140249041): con la pausa en `1`, solo `evento`; con `si`, falla
  cerrado y `pausa-ilegible` en el #52 y el #53, una vez (repetida: 48140468472).
- **R3** (48142204803 y 48142214276, dos `dispatch` a la vez): el primero eligió el #39 y lanzó
  `implementar` (PR #57); el segundo esperó en `menairos-plaza` y dio «nada (plazas-llenas)».
- **V1** (48144622233): la fusión del #57 cerró el #39 y el `orquestador` corrió con la App como
  remitente.
- **R3b no salió como en el plan:** el #57 se fusionó 3 min 30 s después de abrirse, y el
  `modo:manual` del #11 se quitó una hora más tarde; aquella ejecución dio «nada (sin-tareas)». Se
  repitió al día siguiente con dos cambios de Pedro: la T-01 del hito 1, crítica (#58), para que
  `politica` retenga su PR, y el disparo por la respuesta de Pedro en vez del cierre.
- **V-issues** (48264097268): Pedro puso y quitó `necesita-pedro` en el #11; el `unlabeled` eligió
  el #11 («plazas 0 de 1») y la sesión arrancó desde el evento `issues`, con Opus (PR #59).
- **R4** (48269873698): con el #59 retenido, Pedro puso la pausa (09:19:45) y luego
  `aprobado-pedro`; `fusion` lo fusionó (09:21:17) y el `orquestador` del cierre del #11, con la App
  como remitente, dio «MENAIROS_PAUSA puesta» con solo `evento`.
- **R5** (48274439843 y 48274734128): con `sesiones_dia = 2` (#60), el #19 sin `modo:manual` y sin
  pausa, «nada (presupuesto)»; el aviso en el #53 una vez («avisos que faltan 0» en el segundo) y la
  línea en la tabla, sin el número de sesiones (D16).
- **R6** (48275336088): el fino `implementar` del #19, a mano: `tope` con su `::error`, `sesion` y
  `publicar` saltados, y el recuento siguió en 2.
- **Sesiones con modelo:** 4 (dos `implementar`, Sonnet con el #39 y Opus con el #11, y dos
  `revisar`); `consumo dia` da 14 el 2026-12-08 y 2 el 2026-12-09.
- **Al acabar:** `sesiones_dia` por defecto (#61), `modo:manual` otra vez en el #19 y
  **`MENAIROS_PAUSA=1` como seguro de `menairos-prueba` entre tareas**, por deseo de Pedro: quien
  pruebe el orquestador allí la borra antes y la vuelve a poner después.

**Decisiones del diff:** T-11-D18, del agente: los avisos de la propia ejecución en `avisar`, la
lectura del `lanzar` del tope y el tope caído como `ilegible`.

**Medidas:** 5 commits más; +870 −9 líneas en `src/` y `.github/`, y +800 −10 en `tests/`; 60 tests
en `test_workflow_orquestar.py`.

**Versiones incorrectas:** 29 de los workflows (w1 a w29), todas cazadas. Una pidió un cambio: con
`jq -e`, un `lanzar: false` salía como `ilegible`.

**Revisión:** `/code-review high`, 6 hallazgos.

- **Corregidos (3):** un job `tope` caído dejaba la salida vacía y `publicar` gastaba el intento
  (importante; ahora la salida es `ilegible`, sin depender de que un reutilizable en rojo dé sus
  salidas, que la documentación no dice); los avisos se perdían si fallaba soltar el `en-curso`; y
  la lista de reutilizables que faltan repetía nombres.
- **A T-13 (1):** el `en-curso` se queda si `preparar` cae tras lanzar o si `--aplicar` falla
  después del `POST` (el «`en-curso` sin ejecución viva» es del repaso).
- **Límites (2):** con `paralelismo` > 1 el tope puede pasarse en tantas sesiones como plazas
  (contar y arrancar no son atómicos; el paralelismo 2 está aplazado); y con la versión de
  Menairos que no cuadra, `avisar` cae en la misma barrera y el aviso `sin-decidir` no llega (se
  ve la ejecución en rojo).

**Pendiente**

- **En `menairos-prueba`, tras la fusión:** un **PR de Pedro** que fija los seis finos al commit de
  squash de T-11, sin ninguna prueba entre medias. La pausa sigue puesta.
- **Lección:** una prueba que pide un cambio de Pedro antes de la fusión necesita retener el PR
  (crítica o `rutas_protegidas`): `revisar` y `fusion` lo fusionan en minutos.
- **Límite:** relanzar a mano un `sesion` fallido copia la salida de `tope` y se salta el recuento
  (solo puede hacerlo Pedro).
- **Para T-13:** `menairos-plaza`, `siguiente` y `consumo dia`; el `en-curso` sin ejecución viva
  (también tras un `preparar` caído).
- **Para T-14:** la respuesta de Pedro en `corregir` y en el `implementar` relanzado (D11).
- **Para T-15:** `aviso_presupuesto_pct` (D9).

### T-14 — Escalado (1.ª parte)

*Hecha el 2026-12-09.* En local, con Claude Code (Opus `high`), en modo manual. El plan lo revisó
`revisor-plan` (5 importantes, 7 menores, 5 interpretaciones y 3 valores: todos aplicados) y lo
aprobó Pedro con P1 a P10; P8 sin la prueba 3, V0 a 30 columnas y V1 sin medir. Va en dos PR en la
misma rama (T-14-D1): esta parte trae todo el código, sin pruebas reales.

**Qué se hizo**

- **`escalation.py`, una sola regla (R-12, D2 y D3):**
  - el escalado vigente;
  - la retirada de `necesita-pedro` por la cuenta del dueño (login, `User` e id);
  - su último comentario en la ventana: después del escalado, hasta la retirada incluida.

  Una respuesta editada tras la retirada no vale y se vuelve a preguntar, salvo si ya se usó. La
  usan `contexto`, la fusión y el publicador.
- **`menairos contexto`:** clave `escalado`, con el estado, el comentario y sus textos, la retirada
  y la respuesta, aparte de los comentarios y marcada como de Pedro (D6). Con `revisar`,
  `sesion.yml` la quita (D11).
- **La fusión:** «respondido» exige el comentario (amplía T-10-D22). Sin él, el job vuelve a
  preguntar con texto fijo, sin sesión y sin rondas nuevas (D4). El texto fijo pide comentar antes
  de quitar la etiqueta y lleva `bloquea` del YAML (D9).
- **El comentario de escalado:** en bloques de código a 30 columnas, con la pregunta delante y la
  cabecera de cómo responder (D7).
- **`decidido_por: pedro` con respaldo (D8):** el esquema de decisiones gana `respuesta`. El
  publicador no sube una decisión de Pedro nueva, en ningún fichero, que no cite una respuesta suya
  a un escalado del issue.
- **El anti-bucle en Actions** manda escalar, o acabar en `fallo` en los papeles que no escalan
  (D10).
- **`automatico.md`:** solo `escalado.respuesta` es una decisión de Pedro; con cualquier otro estado
  no inventa nada y vuelve a escalar con la misma pregunta. En el manual, «Responder a un escalado».

**Decisiones del diff:** T-14-D1 a D12, de Pedro (el plan); D13 a D16, del agente: la importación
diferida, `SKILL.md` sin la línea del escalado (le quedaban 4 caracteres), los estados `editada` y
`pendiente` en la sesión, y `bloquea` vacío si el YAML no se lee.

**Medidas:** 11 commits; +866 −124 líneas en `src/`, `plugin/` y `.github/`, y +1 265 −21 en `tests/`.
38 tests en `test_escalado.py`. El doble da a los comentarios `created_at` y `updated_at`, al dueño
su id y responde `GET repos/R`.

**Versiones incorrectas:** 42, todas cazadas, y repetidas tras la revisión: las 32 del plan (algunas
en dos variantes) y 4 de las correcciones.

**Revisión:** `/code-review high`, 5 hallazgos, todos corregidos.
- **Importantes (2):** una corrección que incorpora `main` traía decisiones de Pedro de otras tareas,
  aprobadas en un plan, y el publicador la rechazaba; y el veredicto que el cierre escribe en
  `revision` las hacía nuevas. Ahora cuenta como nueva solo la que no está, igual y sin `revision`,
  en la base ni en el `main` esperado.
- **Menores (3):** la pregunta de reserva de la fusión, que podía preguntar otra cosa o copiar
  «texto omitido»; `ilegible` sin textos en la skill; y el paso del log que decía «comprobado» sin
  comprobar nada.

**Pendiente:** nada; lo que quedaba está en la 2.ª parte.

### T-14 — Escalado (2.ª parte, Closes #87)

*Hecha el 2026-12-09.* La misma sesión y el mismo plan que la 1.ª parte, desde el squash del #114
(`4854f94`): las pruebas reales en `menairos-prueba`, sin cambios de código.

**Preparación** (escrituras del agente, anunciadas):

- **PR #63 de Pedro**, preparado por el agente y fusionado por Pedro con `--admin`. Fija los seis
  finos a `4854f94` (`menairos entorno actions --ref`; el diff solo cambia el SHA) y añade al hito 2:
  - **T-07, la bienvenida:** normal, Sonnet; escala para que Pedro elija el texto;
  - **T-08, el registro de las rondas:** crítica, Opus, depende de T-07.
- **Las comprobaciones:**
  - antes, `entorno --comprobar` en verde;
  - `spec publicar --hito 2`, primero en seco, crea #64 y #65;
  - en solo lectura, `siguiente` elige #64 y `contexto 19` no tiene escalado.
- **La pausa:** Pedro la quitó antes del `workflow_dispatch` y la volvió a poner tras la fusión de
  T-08.

**Prueba 1, escalado sin PR (T-07, #64):**

- **El escalado.** El orquestador 48314280387 (`workflow_dispatch`) lanzó `implementar`, que escaló
  (intento 1). El comentario va a 30 columnas, con la pregunta delante; Pedro lo leyó en el
  móvil sin desplazarse (confirmado por Pedro).
- **La retirada sin respuesta.** Pedro quitó la etiqueta sin comentar. El orquestador 48318036423
  relanzó `implementar`, y la sesión volvió a escalar con la misma pregunta (intento 2). El contexto
  empezaba con por qué preguntaba otra vez.
- **Las dos respuestas.** Pedro comentó «A» y después «B, mejor la cercana», y quitó la etiqueta.
  `contexto` dio `respondido`, con el segundo comentario. El orquestador 48319310218 lanzó el
  intento 3.
- **El PR.** La sesión abrió el PR #66, con `bienvenida()` = «Te damos la bienvenida.» y T-07-D1:
  `decidido_por: pedro` y `respuesta` el URL de ese comentario. El publicador escribió «decisiones ·
  hecho · 1 de Pedro citan su respuesta».
- **La fusión.** Tras `revisar` (48320585826), la fusión 48321161534 lo fusionó sola (`204d90b`), y
  el cierre del #64 lanzó T-08 (orquestador 48321284531).

**Prueba 2, rondas y escalado a la tercera (T-08, #65, PR #67):**

- **La espera.** `revisar` (48323302397) dio `success`. `politica` retuvo el PR y lo asignó a
  Pedro.
- **Ronda 1.** Conflicto #68 (preparado por el agente y fusionado por Pedro) y su `aprobado-pedro`.
  La fusión 48324574491 actualizó, chocó y reservó ronda 1, escalado 0, `conflicto`. `corregir`
  subió un avance rápido a `d914042`, con la línea de T-08 la última, y `revisar` (48325581146) dio
  `success`.
- **Ronda 2.** Conflicto #69; Pedro quitó y volvió a poner la etiqueta. La fusión 48326885042
  reservó ronda 2 y el avance rápido llevó a `fd7d3b0`; `revisar` (48327892986) dio `success`.
- **La tercera.** Conflicto #70 y la aprobación. La fusión 48329308560 (por el `check_run` de
  `politica`) escaló con texto fijo, papel `fusion` y sin sesión: «¿Cómo sigue la tarea?», con las
  dos opciones pidiendo el comentario. La cabeza siguió en `fd7d3b0`, con 2 reservas.
- **La respuesta.** Pedro comentó «A, deja la línea de T-08 la última» y quitó la etiqueta. El
  orquestador 48331605769 (evento `issues`) pasó por `fusionar.yml`, que reservó **ronda 1 con el
  escalado `7555028160`**, y `corregir` resolvió con la respuesta. El avance rápido llevó a
  `985ebbe`, con T-08-D2, de `decidido_por: pedro` y la `respuesta` de Pedro. `revisar`
  (48332788995) dio `success`.
- **La fusión.** Pedro revisó el diff y quitó y volvió a poner la etiqueta; la fusión 48333763654
  fusionó el PR (`d5198aa`) y el #65 se cerró. El orquestador siguiente (48333878744) dio «nada
  (sin-tareas)».

**Sesiones con modelo:** 12, las del plan. Fueron 3 `implementar` con Sonnet y, con Opus,
1 `implementar`, 3 `corregir` y 5 `revisar`.

**No probado en real:** el conflicto que `corregir` no resuelve (P8). Queda cubierto con el doble.

**Pendiente**

- **En `menairos-prueba`:** nada. Los finos ya apuntan al squash de la 1.ª parte, y esta parte no
  cambia código. La pausa sigue puesta.
- **Límites:**
  - si una reacción cambia `updated_at`, sin medir (V1). Si lo cambiara, una reacción de Pedro a su
    respuesta tras quitar la etiqueta la invalidaría y se le volvería a preguntar (falla cerrado);
  - un comentario borrado no se ve: si Pedro borra su última respuesta, la anterior pasa a valer.
- **Para T-13:** el escalado de un cierre fallido en el seguimiento puede leer su respuesta con
  `escalation.read`.
- **Para T-16:** la política de intentos sigue siendo la de T-10-D27.

### T-16 — Reintento con un escalón de modelo

*Hecha el 2026-12-09.* En local, con Claude Code (Sonnet `high`), en modo manual; plan aprobado por
Pedro con P1 a P7 y dos añadidos (el escalón para cualquier papel y que `siguiente` consulte la
política), sin `revisor-plan` (tarea no crítica). Un solo PR.

**Qué se hizo**

- **La política** (`attempts.py`, T-16-D1 a D5 y D14): dos intentos por ventana (desde la última
  respuesta de Pedro), el segundo con un escalón de modelo (`retry_step`, de cualquier papel) y el
  resumen de lo intentado; al segundo fallo, `escalation_text`. Un escalado y la cuota agotada no
  gastan intento. Sin plan aprobado en el issue, el reintento empieza por el plan.
- **Quién la usa:** `pr_rounds.plan` (T-10-D27 pasa aquí, mismos códigos); `menairos contexto` (clave
  `intentos` y `modelo.implementacion` del intento, solo sin PR abierto de la rama); y `siguiente`
  con la tabla de estado (`policy_blocker`: dos fallos o un escalado sin cerrar no se lanzan).
- **El esfuerzo** (`models.cap_effort`): `contexto` y la sesión de `revisar` rebajan `xhigh` y `max`;
  `spec validar` da el aviso A06. El esquema no cambia.
- **Plugin y docs:** `automatico.md` (el reintento parte del plan aprobado o del plan, y el `fallo`
  provisional lleva el plan), el manual y `diseno.md`.

**La señal de cuota de Max** (rama A de R-19, leída con herramientas en las versiones fijadas):
`claude-code-action` `d305b0f` (v1.0.296) escribe todos los mensajes del SDK en el `execution_file`
(`base-action/src/run-claude-sdk.ts` y `execution-file.ts`) y fija `claude-agent-sdk` `0.3.337`
(`bun.lock`), cuyo Claude Code es el `2.1.337` (`claudeCodeVersion`); el binario `claude` de
`claude-agent-sdk-linux-x64@0.3.337` (`sha512-4O0BKnqi…cdXPdcWe/4w==`, el del `bun.lock`) es un
bundle de JS sin líneas, así que cito su **desplazamiento en bytes**:

- `sdk.d.ts` (público), líneas 6481–6510: `rate_limit_event` con `status: rejected` y
  `rateLimitType`; línea 4134: el error `rate_limit`; líneas 6627 y 6708: `result` con `is_error` y
  `api_error_status`.
- `claude`, 362 625 620: el manejador de errores de la API; con un 429 de un suscriptor da el mensaje
  del asistente con `error: "rate_limit"`, `apiError: "usage_limit_reached"` y su `rate_limit_info`.
- `claude`, 370 359 518 y 380 665 101: el `result` del turno que acaba en un error de la API
  (`is_error`, `api_error_status` 429, `api_error`).
- Las ventanas del plan: `five_hour`, `seven_day`, `seven_day_opus`, `seven_day_sonnet` y
  `seven_day_overage_included` (`overage`, el tope de gasto extra, no cuenta).

`quota.exhausted` pide **las dos señales a la vez**: el rechazo de una ventana (en un
`rate_limit_event` o en el mensaje del asistente) y el último `result` con `is_error` y 429.
`salida completar` deja `cuota.json` junto a `salida.json`, aunque no haya `salida.json`, y el
publicador escribe el «Intento fallido» con el motivo `cuota-agotada` (T-16-D7, D10 a D12). La
sesión puede escribir el `execution_file`: solo ganaría reintentos gratis, acotados por el tope
diario. **No hay una muestra real** de un `execution_file` cortado por la cuota: los tests usan
ficheros sintéticos con esa forma.

**Decisiones del diff:** T-16-D1 a D8, del plan (`decidido_por: pedro`); D9 a D14, del agente. La
D9 es la que más pesa: un escalado **sin responder** frena si la etiqueta sigue puesta, la quitó
otra cuenta, se cortó o no se lee; si Pedro la quita sin comentar, o edita su respuesta, se lanza
(la sesión vuelve a escalar), como dicen §4.5 y las pruebas reales de T-14.

**Medidas:** 8 commits antes del anexo y 28 ficheros: +886 −63 líneas en `src/`, `plugin/` y
`.github/`, +1 729 en `tests/` y +167 en `docs/`. 137 tests en los tres ficheros nuevos
(`test_intentos`, `test_cuota` y `test_publicar_cuota`). N1 completa: 5 822 tests en 2 min 46 s.

**Versiones incorrectas:** 37, todas cazadas (las 16 del plan, algunas en varias variantes, y 5 de
las correcciones). Tres sobrevivieron al principio por el script o por un test mal armado, no por
un hueco del código.

**Revisión:** `/code-review high`, 7 hallazgos, clasificados antes de corregir.

- **Corregidos (5):**
  - **Importantes (3):** una corrección cortada por la cuota gastaba intento de la ronda
    (`pr_rounds.plan` gana `quota_runs`, que la fusión lee al relanzar); un escalado con plan, que
    puede ser el rechazado dos veces, contaba como plan aprobado (ahora solo `fallo` y `pr-listo`);
    y la bandera disfrazaba de cuota cualquier rechazo del publicador, también una rama ajena
    (ahora solo `sin-salida`, `salida-ilegible` y `salida-invalida`).
  - **Menores (2):** el aviso de no poder dejar `cuota.json` iba a stdout, y un intento se fechaba
    con su último comentario, métricas incluidas.
- **No corregidos (2):** `policy_blocker` lee otra vez los comentarios de la fila y no captura
  `GitHubError` (como `_sessions` de esa fila); y «una cuota relanza sin parar», que es un falso
  positivo: un `fallo` deja `en-curso` y `siguiente` no elige esa tarea.
- Las correcciones fueron 54 líneas de código: sin segunda revisión.

**Pendiente**

- **Para T-13 (el repaso):**
  - llama a `attempts.read` y `attempts.decide(…, unaccounted=N)` con los intentos que murieron sin
    comentario (los cuenta de las ejecuciones), y a `escalation_text` para el escalado por fallos;
  - `retry_step(papel, fallos, base)` da el modelo y el «otro enfoque» de `corregir`, `revisar` y
    `cerrar` con los fallos de la ronda; `fusionar.yml` aún lee `modelo.implementacion` sin escalón;
  - «cuando vuelve» la cuota es el siguiente repaso, y cada lanzamiento cuenta en el presupuesto.
- **Sin muestra real:** si una sesión cortada por la cuota deja otra forma, el motivo será `sin-salida`
  y gastará intento; basta con ajustar `quota.py` con esa muestra.
- **En `menairos-prueba`:** nada que volver a fijar (ningún fino ni entrada de un workflow reutilizable
  cambia). Quien quiera la política nueva fija los finos al squash de T-16; la pausa sigue puesta.
- **Código crítico:** T-16 toca el publicador (`publisher.py`), aunque no es crítica; lo dice el PR.

### T-13 — Workflow repaso (1.ª parte)

*Hecha el 2026-12-09.* En local, con Claude Code (Opus `high`), en modo manual. El plan lo revisó
`revisor-plan` (1 bloqueante, 5 importantes, 7 menores y 3 sospechas, todos aplicados) y lo aprobó
Pedro con P1 a P12 y dos añadidos. Va en dos PR en la misma rama (T-13-D1): esta parte trae la CLI,
sin workflows.

**Qué se hizo**

- **La marca de lanzamiento** (`launches.py`, D2 y D3): un comentario de la App de tipo
  `lanzamiento` con el papel, el intento y la ejecución. Está viva si su ejecución no ha acabado.
  Una marca muerta sin comentario solo cuenta como intento perdido si su ejecución arrancó la sesión
  (un job `… / sesion` con pasos). El orquestador la escribe y la relee antes de soltar
  `menairos-plaza`, y numera con comentarios y marcas (`next_attempt`).
- **`menairos repaso`** (`sweep.py`, D6 a D8, D10 y D13). Decide en lectura y escribe con la App en
  dos ámbitos, tareas y seguimiento (D12).
  - **Lo que mira:** la pausa; los recordatorios; sus propios escalados; los PR de la App con
    `pr_merge.decide(relaunch=True)` (la red de seguridad lanza el job, no fusiona) y su `revisar`
    cortado por cabeza; el `en-curso` sin ejecución viva, con `attempts.decide(unaccounted=…)` y el
    escalón sobre el modelo base (D4); la siguiente tarea, como el orquestador.
  - **Límite:** una sesión y una fusión por repaso.
- **El cierre fallido** (`sweep_closing.py`, D9): la función de T-18 con su doble, que relanza,
  escala con los dos `run_id` o espera. Tras una retirada de Pedro, un intento más. El PR de cierre
  no se mira (D11).
- **La fusión** (D5): `Plan.failures`, `ronda.fallos` y el intento ≥ 1. Arregla un fallo previo:
  con un corte por la cuota, el intento 3 no pasaba `pr_merge._round`. `menairos sesion modelo`
  envuelve `retry_step` para los workflows.

**Verificado:**

- **`claude-code-action` `d305b0f` acepta `schedule`:** `src/github/context.ts`, líneas 63–66 y
  236–240.
- **En la documentación de GitHub:**
  - «Events that trigger workflows» (`schedule`): 5 min de mínimo; el último commit de la rama por
    defecto; retrasos al arranque de cada hora; se desactiva tras 60 días sin actividad en un repo
    público;
  - «Workflow syntax», sección `concurrency`: `queue: max`;
  - «Expressions»: `always()` corre aunque se cancele, y «force-cancel» se lo salta;
  - las rutas `actions/workflows/{id}/runs` (con `head_sha`), `actions/runs/{id}/cancel` y
    `force-cancel`, `workflows/{id}/disable` y `enable`, y `git/ref/heads/<rama>` (404 si no
    existe).
- **En real:** la ejecución `pull_request_target` 48320585826 de `menairos-prueba` tiene como
  `head_sha` la cabeza del PR #66 (`1a73f72`), no la de la base.

**Decisiones del diff:** T-13-D1 a D12, de Pedro (el plan); D13 a D15, del agente: terminar los
escalados de una tarea sin PR, las funciones públicas del orquestador y el doble de la fusión.

**Medidas:** 9 commits; +2 400 −40 líneas en `src/` y +1 800 −18 en `tests/`. Los tres ficheros
nuevos tienen 100 tests.

**Versiones incorrectas:** 33, todas cazadas, también después de la revisión.
- **Una no valía:** la v4 era equivalente (ese bucle nunca ve una tarea con PR) y se cambió por otra
  que sí rompe la protección.
- **Sin mutante:** la v16, porque el PR de cierre nunca se mira.

**Revisión:** `/code-review high`, 9 hallazgos.
- **Corregidos (7):**
  - **Importantes (4):**
    - `siguiente --aplicar` no capturaba `LaunchError`;
    - la rama de cierre escalaba con un `cerrar` vivo;
    - `revisar` se numeraba con los fallos;
    - sin `--ejecucion`, la propia ejecución contaba como viva.
  - **Menores (3):** `hito` y `pr` sin exigir en la decisión, y el mensaje de `--pausa`.
- **Falso positivo (1):** el `head_sha` de `pull_request_target`, verificado en real.
- **Para T-18 (1):** la marca de `cerrar`, que escribe su job (D2).

Las correcciones son 57 líneas de `src/`: sin segunda revisión.

**Pendiente**

- **Para la 2.ª parte:**
  - **Workflows:** `repasar.yml` y el fino `repaso`, con el cron de `repaso_horas`.
  - **Entradas:** `modelo` y `esfuerzo` en `preparar` y `preparar-revision`; `relanzar` y el
    escalón de `corregir` en `fusionar.yml`, con el intento ≥ 1.
  - **Con `schedule`:** la rama por defecto.
  - **Resto:** el manual y las pruebas reales.
- **Para T-18:** el job que llama a `cerrar` con la salida `cierres` de `menairos repaso` y escribe
  la marca de lanzamiento `cerrar`, desde el repaso y desde su evento; la recuperación de `revisar`
  en el PR de cierre. (El hito 1 de `menairos-prueba` ya se cerró con el PR #12: ver la 2.ª parte.)
- **Fuera de T-13:** `escalado.fallos_seguidos` y `escalado.rondas_pr` de `menairos.toml` no se
  leen (`attempts.ATTEMPTS` y `pr_rounds.ROUNDS` son constantes). Cambiarlos no tiene efecto y nada
  avisa.
- **Límite:** el «otro enfoque» solo llega a `implementar`, y a `corregir` y `revisar` solo el
  modelo (P5).

### T-13 — Workflow repaso (2.ª parte, Closes #86)

*Hecha el 2026-12-10.* La misma sesión y el mismo plan que la 1.ª parte, desde el squash del #117: los
workflows, el fino, el manual y las pruebas reales en `menairos-prueba`.

**Qué se hizo**

- **`repasar.yml`** (D20): un job decide y escribe lo de las tareas dentro de `menairos-plaza`, y otro
  escribe lo del seguimiento dentro de `menairos-seguimiento`. Pide el token de la App solo con
  `issues` y no ejecuta nada del repo.
- **El fino `repaso`:** `schedule` y `workflow_dispatch` del dueño, un repaso a la vez. Lanza
  `implementar`, `revisar` (job `revision`), la fusión con `relanzar` y los avisos. El cron sale de
  `repaso_horas` (D16).
- **Los reutilizables:** `preparar` y `preparar-revision` aceptan el modelo del repaso. `fusionar`
  gana `relanzar`, el escalón de `corregir` y el intento ≥ 1. Con `schedule`, la rama por defecto
  sale de `github.ref_name`. `seguimiento` escucha también a `repaso`. En el manual, «El repaso».

**Pruebas reales** (#71 de Pedro: los finos en `989bfba`, `recordatorio_horas = 1` y
`repaso_horas = 1`, T-09 #72 y T-10 #73; 0 de 15 sesiones al empezar; acciones REST del agente
anunciadas, D17):

- **El cierre del hito 1** de `menairos-prueba` es el PR #12 (de Pedro, fusionado el 2026-12-01, rama
  borrada). La tabla del plan no lo vio porque solo miró los PR abiertos; la regla da «pr-de-cierre».
- **`schedule`, sin ver en real** (D18). Ni el cron de las 07:23, ni el de las 09:23, ni el de las
  10:23 crearon una ejecución, con `repaso` activo. El repo nunca ha tenido una con
  `event=schedule`. Pregunta en `abiertas.md`; para la demo de T-20 y el manual, GitHub puede
  saltarse las primeras ejecuciones programadas.
- **R1** (T-10, porque la sesión de T-09 acabó antes del corte):
  - el orquestador 48511772628 lanza el intento 1, que se corta con `cancel` y deja «Intento
    fallido»;
  - el repaso 48526204852 relanza el intento 2 con `opus/high` y «otro enfoque», cortado con
    `force-cancel`, sin comentario;
  - el repaso 48526810602 escala con los dos intentos, `necesita-pedro` y sin `en-curso`;
  - tras la «A» de Pedro, el orquestador 48527270000 lanza el intento 3 con Opus.

  El salto Sonnet → Opus de `implementar` no se ve en real (T-10 parte de Opus): lo cubren los tests.
- **R2** (PR #74 de T-09):
  - **El corte:** se cancela `revisar` 48501257276.
  - **El relanzamiento:** el repaso 48501720565 la relanza en `1e19360d` con `opus/high`, sin
    «cabeza-nueva». La revisión pide cambios.
  - **El límite, visto en real** (D19): la fusión da `corregir-pendiente` y la corrección espera al
    siguiente repaso. Encadenar `fusionar` tras `publicar-revision` queda como mejora futura.
  - **La corrección:** el repaso 48503682300 lanza la ronda 1, el avance rápido llega a `42930abb` y
    la fusión es de las 08:29:25, con la pausa puesta. El cierre del #72 da «MENAIROS_PAUSA puesta».
- **R3** (PR #75 de T-10, crítica): `fusion` desactivado y `aprobado-pedro`. Con los cuatro checks en
  verde, el repaso 48530230493 lanza el job de fusión, que fusiona (`62fdeaaa`). Después se reactiva
  `fusion`.
- **R4:** `necesita-pedro` en el #19 a las 08:21:41. El repaso 48526204852 escribe un recordatorio y
  el 48526810602 no lo repite.
- **La pausa:** un repaso con ella (48502541280) no hace nada.
- **Una pasada en seco local** necesita las ramas de los PR: sin ellas, la fusión da
  «cabeza-nueva». En Actions las trae `fetch-depth: 0`.

**Decisiones del diff:** T-13-D16 a D19, de Pedro; D20, del agente.

**Medidas:** 7 commits; +861 −20 líneas en `src/` y `.github/`, y +869 −31 en `tests/`; 49 tests en
`test_workflow_repasar.py`.

**Versiones incorrectas:** 11 de los workflows, todas cazadas. Las 33 de la 1.ª parte siguen cazadas
tras la revisión.

**Revisión:** `/code-review high`, 6 hallazgos.

- **Corregidos (4):**
  - con el tope agotado, `avisar` soltaba el `en-curso` de un relanzamiento (importante);
  - el seguimiento no se escribía si fallaba algo de las tareas (importante);
  - el aviso del cron salía en un paso en rojo;
  - una constante mal colocada.
- **No se cambian (2):**
  - el «otro enfoque» no llega a la sesión ni tras una muerte sin comentario: es P5, aceptado
    como límite;
  - `revisar` publica con `GITHUB_RUN_ATTEMPT` (T-08) y su marca lleva `next_attempt`: los fallos
    de `revisar` se cuentan por `run_id`.

Las correcciones son 31 líneas: sin segunda revisión.

**Pendiente**

- **En `menairos-prueba`, tras la fusión:** un **PR de Pedro** que fija los finos al squash y devuelve
  `recordatorio_horas` a 24 y `repaso_horas` a 3. `repaso` queda activo con la pausa hasta ver una
  ejecución programada.
- **Para T-18:** el hito 1 de `menairos-prueba` no relanzará `cerrar`, porque ya tiene su PR de
  cierre (#12).
- **Para T-20:** comprobar `schedule` en el repo de la demo (`abiertas.md`).

### T-15 — Métricas de sesión y guardarraíles suaves

*Hecha el 2026-12-10.* En local, con Claude Code (Sonnet `high`), en modo manual; plan aprobado por
Pedro con P1 a P5 y, añadido al aprobar, el aviso de las claves sin efecto. Sin prueba real (P5).

**Qué había y qué se hizo.** `salida completar` ya sacaba `metricas` del `result`, pero sin
`salida.json` válida no había comentario de métricas, ni «sin dato».

- **`metricas.json`** (`session_facts`): `salida completar` lo deja siempre, antes de validar. No
  cambian `salida.json`, las entradas, los permisos ni los finos; `sesion.yml` y `publicar.yml` solo
  cambian comentarios.
- **El publicador** escribe «Métricas de la sesión» en todos los caminos, con los disparos y las
  denegaciones (solo el nombre de la herramienta: lo pedido en T-10, «Para T-15»).
- **Disparos** (`guardrails`; solo registran): `sesion-turnos`, `sesion-tiempo`, `tarea-sesiones` y
  `tope-turnos` en el comentario de métricas; el del día, un aviso `presupuesto-aviso` del
  orquestador y el repaso; el del hito lo calcula T-18.
- **Token caducado:** motivo `sin-arrancar` y aviso `credencial` en el seguimiento. La señal tiene
  dos vías; la segunda (menos de 10 s, `is_error`, coste 0) cubre **el caso de T-10**: dos sesiones
  de `revisar` muertas en 2 s con `CLAUDE_CODE_OAUTH_TOKEN` caducado.
- **Claves sin efecto:** A07 y el aviso `clave-sin-efecto` de `contexto` para `modo_observacion =
  false`, `ventana_horaria`, `fallos_seguidos`, `rondas_pr` y `rondas_plan` (`inert_keys`). Cierra
  el «nada avisa» de T-13.

**Fuentes.** `claude-code-action` `v1.0.296` (commit `d305b0f`), que fija `claude-agent-sdk`
`0.3.337` (`bun.lock`; Claude Code `2.1.337`). En su `sdk.d.ts`: `SDKPermissionDenial` (línea 6347),
`permission_denials` (6547 y 6731), `api_error_status` (6708) y `SDKAssistantMessageError` (4134).
`base-action/src/execution-file.ts` escribe todos los mensajes. **Sin muestra real** de un token
caducado: el modo auto no dejó bajar el binario fijado, y los tests usan ficheros sintéticos.

**Decisiones del diff:** T-15-D1 a D8, del plan (`decidido_por: pedro`); D9 a D11, del agente.

**Medidas:** 9 commits antes del anexo y 37 ficheros; en `src/` y `.github/` unas +765 −52 líneas y
en `tests/` unas +990. Tres ficheros de tests nuevos (`test_hechos_sesion`, `test_guardarrailes` y
`test_publicar_metricas`).

**Versiones incorrectas:** 22, todas cazadas, con las 12 del plan. La de la cuota por delante de la
credencial sobrevivió al principio: faltaba el caso con un error de autenticación antes del 429.

**Revisión:** `/code-review high`, 5 hallazgos, clasificados antes de corregir.

- **Corregidos (4):** `tarea-sesiones` contaba los escalados del repaso y de la fusión
  (**importante**); un rechazo posterior a leer `salida.json` perdía sus métricas; y dos frases que
  afirmaban lo que no se sabe (sin `result` y «la sesión que se lanza»).
- **No corregido (1):** dos publicadores a la vez pueden duplicar el aviso de credencial (aceptado
  en el plan; está en el manual).
- Las correcciones fueron 11 líneas de código: sin segunda revisión.
- La primera N3 falló en un test de `test_marca_app` que seguía esperando la frase antigua de
  «sin dato»: los tests pasados tras corregir no incluían ese fichero. La segunda es la buena.

**Pendiente**

- **Para T-18:** el informe lee cada comentario `metricas` de los issues de las tareas y del
  seguimiento con `app_comments.read_metrics` (duración, turnos, tokens, disparos y denegaciones),
  los avisos `presupuesto-aviso` y `presupuesto` del seguimiento y evalúa el hito con
  `guardrails.milestone`. `cerrar` no tiene topes en `session_settings.limits`: sin ellos no hay
  disparos de turnos ni de tiempo en sus sesiones.
- **Límites:** un tope de tiempo que salta no deja `execution_file` (queda «sin dato»); el anti-bucle
  no se registra (sus notas están donde la sesión escribe); revisar y corregir no avisan del 80 % del
  día, sino la siguiente evaluación con tarea que lanzar.
- **Sin tarea:** tampoco veo lector de `modo.resumen_aprendizaje`, `revisores.segunda_opinion_critica`
  ni `modulos.auto_merge`.
- **`menairos-prueba`:** no se ha tocado; sus finos no ven estos cambios hasta refijarlos al squash.

### T-17 — Paradas adelantadas en /validar-spec

*Hecha el 2026-12-10.* En local, con Claude Code (Sonnet `high`), en modo manual; plan aprobado por
Pedro con P1 sí, P2 sí y P3 no. Sin prueba con un revisor real (P3) ni en `menairos-prueba`.

**Qué había y qué se hizo.** El revisor ya escribía la «Predicción de paradas» con su estado, la
ronda 2 ya lo conservaba y `/validar-spec` ya las preguntaba. Faltaba que bloquearan.

- **E15** también por cada parada `abierto` (`spec_review.open_stops`), así que ni `spec aprobar`
  ni `spec publicar` siguen. No hay registro nuevo.
- **Preguntas:** `spec revision guardar` rechaza una parada nueva sin «¿…?» en su cambio; el prompt
  y el agente `revisor-spec` la piden, y solo paradas probables. Al leer no se exige.
- **Salida de `guardar`:** lista las paradas abiertas (`paradas_abiertas` en el JSON).
- **Textos:** `/validar-spec`, `/crear-spec` (un E15 de paradas no se arregla borrando el informe),
  la plantilla del informe y el manual.

**Prueba local de punta a punta**, sin GitHub ni modelo, sobre un proyecto sintético: parada sin
«¿» rechazada; con pregunta, guardada; `spec publicar --seco` da E15; marcada `resuelto`, pasa la
validación y para en `sin-repo`.

**Decisiones del diff:** T-17-D1 a D4, del plan (`decidido_por: pedro`); D5 a D7, del agente.

**Versiones incorrectas:** las 7 del plan, cazadas, antes y después de las correcciones.

**Revisión:** `/code-review medium`, 5 hallazgos, clasificados antes de corregir.

- **Importantes (2), los dos de este cambio:** `/crear-spec` mandaba borrar el informe por una
  parada sin responder, y el paso 5 de `/validar-spec` no se podía cumplir con ella.
- **Menores (2):** `guardar` no avisaba de las paradas, y «¿ ?» valía como pregunta.
- **El quinto** era el registro de decisiones, que aún no estaba escrito.
- Las correcciones fueron pocas líneas: sin segunda revisión.

**Pendiente**

- **Para T-20:** la nota de versión de v3.1.0 avisa de que E15 cubre también las paradas: un informe
  anterior con una parada `abierto` pone en rojo `spec validar` (y la N3) al actualizar la CLI.
- **Sin probar:** que el revisor redacte las paradas como preguntas; lo probará el siguiente
  `/validar-spec`. Si no lo hace, se le pide una vez más, como con cualquier fallo de formato.

### T-18 — Workflow cerrar (1.ª parte)

*Hecha el 2026-12-10.* En local, con Claude Code (Opus `high`), en modo manual. El plan lo revisó
`revisor-plan` (1 bloqueante, 5 importantes, 6 menores y 4 sospechas, todos aplicados) y lo aprobó
Pedro con P1 a P16 y los añadidos A1 a A5. Va en dos PR en la misma rama (T-18-D1): esta parte trae
la CLI, sin workflows.

**Qué se hizo**

- **El papel `cerrar`** (D11): la barrera de `implementar` y los topes de `corregir` (105/90/100), así
  que registra `sesion-turnos` y `sesion-tiempo`.
- **Id y resultado de cada ✅** (`closing_checks.py`, D2 y D3): `V1`, `V2`… y, debajo de la casilla,
  una línea «Comprobación Vk: falla» con la marca `menairos:comprobacion` (`id` y `resultado`).
  `no-ejecutada` es lo que no llegó a ejecutarse (`Result.ran`). `informe N --comprobacion Vk` ejecuta
  una y guarda su resultado; el `--aprobar` del H0 lee el registro.
- **Sin red en la sesión** (`closing_data.py`, D5 a D7): `informe --recoger` (solo lo de confianza o
  con la marca de la App) e `informe --datos`, con la sección «Consumo y guardarraíles».
- **El YAML del N.1** (`closing_n1.py`, D4): `docs/specs/hito-N/correccion.tareas.yaml`, campo nuevo
  `comprobacion` en `tareas.schema.json`.
- **Las marcas de Pedro y los ajustes** (`closing_marks.py`, `closing_adjustments.py`, D8, D9 y D16):
  `informe --aplicar-marcas`, todas o ninguna.
- **El `corregir` del cierre**: `sesion cambios --revision` lo comprueba todo por la API (D10, A2).
- **El lanzamiento**: `sesion cerrar` decide con `sweep_closing.decide` y escribe la marca (D12); el
  doble de `test_repaso_cierre.py` la escribe con esa función (D15).
- **El repaso**: recupera el `revisar` cortado del PR de cierre y, al segundo fallo, avisa sin
  `necesita-pedro` (D13); la decisión da `cierre`.

**Verificado:** las citas de la documentación de GitHub (el `neutral` en la protección de ramas y no
en los rulesets, `pull_request_review`, la concurrencia con `needs`, el `GITHUB_TOKEN` y
`workflow_dispatch`, el permiso `Workflows` de una App y el bloqueo del 2026-12-02, solo de
`pull_request_target`) están en el plan y en el PR. Los enums de `review.state` no están documentados:
lo confirma la prueba real de la 2.ª parte.

**Decisiones del diff:** T-18-D1 a D13, de Pedro (el plan); D14 a D16, del agente.

**Medidas:** 10 commits; +2 417 −86 líneas en `src/` y +2 007 −34 en `tests/`; 8 ficheros de tests
nuevos.

**Versiones incorrectas:** 37, todas cazadas. Seis sobrevivieron al principio (`V1` sin `V1`, el PR de
una tarea, el texto del aviso, el cierre que escala, el ajuste no citado y el de la v30b) y se
reforzaron sus tests. Tras la revisión se repitieron todas.

**Revisión:** `/code-review high`, 9 hallazgos, clasificados antes de corregir.

- **Corregidos (7):**
  - **Importantes (4):** el enlace del N.1 (`../hito-N.md`), la rama con `_` en los datos, y en una
    segunda ronda los ajustes no citados y las marcas repetidas (D16);
  - **Menores (3):** `relanzar` con un resultado viejo, y dos excepciones sin capturar.
- **Para T-19 (1):** `closing_report` (el lector del H0) da C03 con `falla · al siguiente hito`.
- **No se cambia (1):** con errores en el informe, el N.1 viejo se queda igual que el informe.

Las correcciones son 71 líneas de `src/`: sin segunda revisión.

**Pendiente**

- **Para la 2.ª parte:** `preparar-cierre.yml`, `sesion.yml` con `cerrar` y el `corregir` del cierre, el
  fino `cerrar` (evento, `pull_request_review` → `workflow_dispatch`), los jobs del repaso (y su
  `seguimiento` con los avisos del PR de cierre), la skill, el manual, la tabla de §1.5 y las pruebas
  reales en `menairos-prueba`.
- **Para T-19:**
  - siete lectores buscan la tarea en `hito-N.tareas.yaml` (`task_context`, `pr_policy`, `pr_merge`,
    `session_review`, `publisher`, `synchronization` y `milestone_status`): tienen que leer también
    `correccion.tareas.yaml`;
  - el formato del registro, las marcas y los ajustes (`closing_checks`, `closing_marks` y
    `closing_adjustments`), y `change_problems` para comprobar `menairos.toml`;
  - leer en el PR de cierre de Actions las ✅ marcadas «al siguiente hito» y juzgadas por Pedro sin C03.
- **Límite:** dos «Request changes» seguidos sobre la misma cabeza dan un segundo `corregir` que no es
  avance rápido; una ✅ que necesita red falla en el sandbox.

### T-18 — Workflow cerrar (2.ª parte, Closes #91)

*Hecha el 2026-12-14.* La misma sesión y el mismo plan que la 1.ª parte (#121). Esta parte trae los
workflows, el fino `cerrar`, la skill, el manual y las pruebas reales en `menairos-prueba`.

**Qué se hizo**

- **`preparar-cierre.yml`:** el job `decidir`, en el grupo `menairos-cierre-hN` (`queue: max`),
  decide otra vez y escribe la marca de lanzamiento, con el token de la App y solo con `issues`.
- **`preparar-correccion-cierre.yml`:** la puerta (`sesion cambios --revision`) del `corregir` del
  cierre.
- **`sesion.yml`:** el papel `cerrar` y el `corregir` con `revision-pedro`. Para el papel `cerrar`,
  `informe --recoger` antes de la sesión.
- **El fino `cerrar`:** el cierre del issue, `pedir-correccion` y la corrección por
  `workflow_dispatch`, con los dispatch de un mismo PR en fila (D17). El fino `repaso` gana sus
  tres jobs del cierre.
- **La skill** (`cerrar-hito/automatico.md`), el manual (con el ajuste aceptado que no se rechaza) y
  dos filas en la tabla de §1.5.

**Pruebas reales** (2026-12-14, hito 2 de `menairos-prueba`, con `repaso` desactivado salvo en los
lanzamientos a mano):

1. **Cierre del #19:** `cerrar` (intento 1) se cortó en «Sesión»: «Intento fallido», sin rama ni PR.
2. **Repaso sin pausa:** intento 2 (`opus/high`) y PR de cierre #78. `V1` falla, porque el #19 se
   cerró sin implementar, y el N.1 trae `T-11` en `fix/h2.1-v1`.
3. **`revisar` del #78:** dio `neutral` («cambios»). Su corte se me escapó por el nombre del job
   (`sesion / sesion`).
4. **El `neutral` en un ruleset** (lo que dejaba abierto la spec):
   - con `ci`, `politica` y `CodeQL` en `success` y `revision` en `neutral`;
   - sin el *bypass* de Pedro (`current_user_can_bypass: never`, `viewerCanMergeAsAdmin: false`);
   - resultado: `mergeable_state: clean` y `mergeStateStatus: CLEAN`. **Cuenta como superado.**
5. **El «Request changes» de Pedro, sin marcas** (cambio suyo en el paso 6):
   - `pedir-correccion` hizo el dispatch sin `startup_failure` (A5);
   - la corrección falló al cargar el reutilizable, porque las entradas de `workflow_dispatch`
     llegan como texto (`Unexpected value '78'`). Arreglo con `fromJSON` y otro PR de finos (#79);
   - un dispatch a mano de Pedro pasó la puerta (A2), y `corregir` subió un avance rápido.
6. **`revisar` de la cabeza nueva:** cortado; el repaso lo recuperó con la identidad de cierre
   (`neutral`).

En total, 6 sesiones (el plan preveía unas 6, y 8 como tope). La gramática de las marcas y los
ajustes queda cubierta solo por los tests: `V1` sigue en `falla` y el N.1 se queda en el #78 para
T-19.

**Decisiones del diff:** T-18-D17, del agente.

**Medidas:** 4 commits; +311 −3 líneas en `src/`, +685 −17 en `.github/` y +867 −10 en `tests/`; un
fichero de tests nuevo.

**Versiones incorrectas:** 12, todas cazadas: 7 de los workflows, 4 de la revisión y la de
`fromJSON`.

**Revisión:** `/code-review high`, 6 hallazgos, clasificados antes de corregir.

- **Corregidos (5):**
  - **Importantes (3):** el `revisar` del PR de cierre sacaba el hito de una rama que no tiene, y no
    recibía `contexto.json`; `closing_launch.apply` rechazaba el hito 0;
  - **Menores (2):** la fila de los dispatch (D17) y el nombre del fichero de tests en dos
    cabeceras.
- **No se cambia (1):** una `entradas.json` olvidada en local haría que `/cerrar-hito` siguiera
  `automatico.md`. No hay una señal de Actions verificada dentro del *sandbox*.

Las correcciones son 31 líneas de `src/` y `.github/`: sin segunda revisión. El arreglo de
`fromJSON` (4 líneas de la plantilla de `cerrar`) llegó después de la revisión, con la prueba real.

**Pendiente**

- **Pedro:** tras la fusión, un PR de finos de `menairos-prueba` fijado al squash.
- **Para T-19:**
  - el #78 abierto, con `V1` en `falla`, el N.1 `T-11` y `aprobado-pedro`;
  - `preparar-revision` da el intento de `GITHUB_RUN_ATTEMPT`, y no el del repaso, así que las
    métricas de un `revisar` recuperado dicen «intento 1» con la marca en el 2 (es de T-13; el
    recuento va por ejecuciones, así que solo afecta a la etiqueta).
- **Límite:** el primer límite de la 1.ª parte cambia con D17: un segundo dispatch espera al primero
  y, con la cabeza ya movida, no pasa la puerta.

### T-19 — `--aprobar`, N.1 automático y ajustes (1.ª parte)

*Hecha el 2026-12-14.* En local, con Claude Code (Opus `high`), en modo manual. El plan lo revisó
`revisor-plan` (5 importantes y 7 menores, todos aplicados o pasados a preguntas) y lo aprobó Pedro
con P1 a P16, cambiando P5 y P7. Va en dos PR en la misma rama (T-19-D1): esta parte trae la CLI.

**Qué se hizo**

- **Dos caminos** (D2): si el ruleset exige `politica`, el automático; si no, el del H0. Una regla
  ilegible para.
- **Los checks y la aprobación justo antes del `PUT`** (D3 y D4): los obligatorios, cada uno el más
  reciente y de su App (`revision` también en `neutral`), y `pr_policy.decide` con `head_of` =
  `origin/main`. `sha` = la cabeza; un 409 o un 405 paran. Nada se escribe en GitHub antes de la
  fusión, tampoco en el H0 (D5).
- **`task_files.py`** (D8): las tareas del hito y las del N.1 para todos los lectores, con la puerta
  de la publicación completa en el estado, `siguiente` y el repaso.
- **La marca de publicación completa** (D7): en la descripción del milestone «Hito N.1 —
  Corrección», con la huella de los ids y ramas, creado por la cuenta de Pedro.
- **El N.1 y los ajustes, comprobados** (D9 y D10): el YAML del PR es el de los registros, y el cambio
  de `menairos.toml` es el de las revisiones de Pedro (o del informe, en manual). El lector del cierre
  entiende los registros y para con una `no-ejecutada`.
- **El script de ajustes** (`closing_proposals.py`, D11 a D13), con estas fórmulas (R-35):

| Ajuste | Dato de partida | Umbral | Valor | Clave |
| --- | --- | --- | --- | --- |
| Política | D = decisiones con veredicto, hitos ≤ N; A = `aceptada` o `elevar-a-adr` | D ≥ 10; 100·A ≥ 80·D → `false`, si no `true` (si cambia) | booleano | `autonomia.criticas_pasan_por_pedro` |
| Turnos de implementación | máximo de `implementar` (menos el plan), `corregir` y `cerrar` | sube si supera; baja con ≥ 5 sesiones | `up(T) − plan` o `up(T)` | `guardarrailes.max_turnos.implementacion` |
| Turnos de revisión | máximo de `revisar` | ídem | `up(T)` | `guardarrailes.max_turnos.revision` |
| Tiempo de implementación | minutos (⌈ms/60 000⌉) | ídem | `up(D) + 15 − plan` o `up(D)` | `guardarrailes.timeout_min.implementacion` |
| Tiempo de revisión | minutos de `revisar` | ídem | `up(D)` | `guardarrailes.timeout_min.revision` |
| Sesiones por tarea | máximo por tarea, sin `cierre` | sube; baja con ≥ 5 tareas | `up(S)` | `guardarrailes.sesiones_por_tarea` |
| Modelos | S = normales empezadas en Sonnet; R = reintentadas en Opus | S ≥ 5 y 2·R ≥ S | `"opus"` | `modelos.implementacion.normal` (o `.modelo`) |

  `up(o) = (6·o + 4) // 5`. Primer hito del piloto: ningún PR de cierre de la App fusionado de un
  hito anterior (`cierre_previo`); su política va «no aplicable en el piloto» y no se puede aceptar.
- **El orquestador** reconoce la fusión del PR de cierre (`fusion-de-cierre`, D15), y `--aprobar` lo
  lanza al final con N.1 (D16). El job de fusión conserva el `revision` del PR de cierre (D14).

**Decisiones del diff:** T-19-D1 a D16, de Pedro (el plan); D17 a D19, del agente.

**Medidas:** 9 commits; +1 431 −198 líneas en `src/` y +2 098 −25 en `tests/`; 5 ficheros de tests
nuevos.

**Versiones incorrectas:** 45, todas cazadas. Cuatro sobrevivieron al principio (el ajuste de más,
la puerta sin los issues, el límite 2·R = S y el PR de cierre ajeno) y se reforzaron sus tests. Tras
la revisión se repitieron todas.

**Revisión:** `/code-review high`, 9 hallazgos, clasificados antes de corregir.

- **Corregidos (8):**
  - **Importantes (4):** `politica` en rojo decía `ci-rojo` y no `sin-aprobacion` (el doble lo
    tapaba); las reglas se leían dos veces; los ajustes se comparaban con un `main` viejo o con la
    rama por detrás (ahora se trae `main` y se mira antes); un obligatorio sin App como *status*;
  - **Menores (4):** `mini-hito` decía «hecho» sin crear nada, las escrituras rechazadas salían en
    `escrituras`, el error del publicador nombraba otro fichero y un docstring en español.
- **No se cambia (1):** `--aplicar-marcas` decide el N.1 por `menairos.toml` y `--aprobar` por el
  ruleset: la sesión no tiene red, `menairos entorno` los hace coincidir (T-10) y un desajuste para.

Las correcciones son 38 líneas de `src/`: sin segunda revisión.

**Pendiente**

- **Para la 2.ª parte:** el intento de `preparar-revision`, la skill, el manual y la prueba real.
- **Las claves sin efecto** siguen avisando (P13); `modo_observacion` no se usa para el piloto.

### T-19 — `--aprobar`, N.1 automático y ajustes (2.ª parte, Closes #92)

*Hecha el 2026-12-14.* La misma sesión y el mismo plan que la 1.ª parte (#123). Esta parte trae el
intento del `revisar` recuperado, la skill, el manual y la prueba real en `menairos-prueba`.

**Qué se hizo**

- **El intento** (D20): `preparar-revision.yml` gana la entrada `intento`, y el fino `repaso` le
  pasa el de su marca de lanzamiento. El artefacto sigue con `GITHUB_RUN_ATTEMPT`.
- **La skill `cerrar-hito`:** los dos caminos de `--aprobar`, qué hacer con cada parada y, en
  manual, los ajustes aceptados con `--aplicar-marcas`. **El manual:** «/cerrar-hito N --aprobar».

**Prueba real** (2026-12-14, hito 2 de `menairos-prueba`, PR de cierre #78, con `repaso`
desactivado y `MENAIROS_PAUSA` en `1`):

1. **Finos** fijados a la rama: #81 (`72dacac`) y #82 (`7fdfe11`).
2. **P15:** tras el «Update branch», `revisar` no abrió sesión, pero el job de fusión falló al
   escribir: su decisión no pasaba la validación del JSON («tarea»). Arreglado en `7fdfe11`; con
   otro «Update branch», `revision` `conservado-516073f` (`neutral`) en `a4275bb`, sin sesión.
3. **El commit de la versión de Pedro** (`d6785fd`): 1 sesión de `revisar` (`neutral`). Pedro
   leyó su informe y aprobó: `politica` pasó a `success` con su `aprobado-pedro`.
4. **`--seco`:** camino automático y todo en verde. Sus `escrituras` no listaban la publicación
   del N.1 ni la marca (arreglado después, ver abajo).
5. **`--aprobar` de Pedro:** fusión en `b7c4512` con `sha` = `d6785fd`; milestone «Hito 2.1 —
   Corrección» (#5) creado por su cuenta, con la marca de huella `47c8bd5be45b49ce` (la calculada);
   el issue #83 de T-11 con su marca y etiquetas; `v0.2.0` y su Release; y el dispatch.
6. **El orquestador:** la ejecución del dispatch, de Pedro, solo corrió `evento` y paró en la
   pausa; el cierre del seguimiento por la fusión dio una ejecución `skipped`. `siguiente` (sin
   `--aplicar`, sobre `b7c4512`) elige T-11 (#83), y `contexto 83` carga
   `hito-2.md#validación-funcional`.
7. **El código del dispatch:** no lo guardó la CLI. Repetido con `gh api --include` y
   `X-GitHub-Api-Version: 2022-11-28`, la del cliente: **`204 No Content`**, y la ejecución paró
   en la pausa igual.

En total, 1 sesión (7 de 15 del día). `repaso` reactivado al acabar; T-11 queda lista y sin lanzar.

**Decisiones del diff:** T-19-D20, de Pedro (el plan).

**Medidas:** 6 commits; +24 −1 líneas en `src/`, +15 −3 en `.github/`, +67 −4 en `tests/`.

**Versiones incorrectas:** 8 nuevas (3 del intento, 2 de la validación de `7fdfe11` y 3 de las
escrituras), todas cazadas; la 35c y la 46b necesitaron reforzar su test o su texto.

**Revisión:** `/code-review high` de la 2.ª parte, 7 hallazgos, clasificados antes de corregir.

- **Corregidos (6), menores:** la skill traía la rama y trataba las salidas de `--aplicar-marcas`,
  y admitía los ficheros de versión y `menairos.toml`; el manual separaba los checks por camino y
  daba el orden de las escrituras; un test ejecuta un `intento` que no vale.
- **No se cambia (1, previo):** los `revisar` del evento del PR siguen con `GITHUB_RUN_ATTEMPT`.

**Después de la revisión, con la prueba real** (sin segunda revisión, por su tamaño):

- `7fdfe11`: la decisión de la fusión admite el veredicto conservado del PR de cierre. +12 −1 en
  `src/menairos/pr_merge.py`.
- Las escrituras de `cierre` listan la publicación del N.1 y su marca, también en seco. +11 −0 en
  `src/` (`milestone_closing.py` y `spec_publication.py`).

**Pendiente**

- **Pedro:** tras la fusión, un PR de finos de `menairos-prueba` fijado al squash.
- **Para T-20** (del informe del revisor del #78, que leyó Pedro):
  - el cierre no avisa si la versión del paquete (`__version__`) no cuadra con la del informe;
  - la tarea del N.1 solo enlaza `#validación-funcional` y su criterio es que pase la comprobación:
    no cita la sección ni los criterios de la tarea original, así que un test cualquiera bastaría.
- **Límite:** un `revisar` lanzado por el evento del PR numera con `GITHUB_RUN_ATTEMPT`, aunque el
  repaso haya relanzado antes uno de otra cabeza con un intento mayor (solo es la etiqueta).

### T-20 — Demo y cierre del H1 (Closes #93)

*Hecha el 2026-12-14 y 15.* Sesión larga acordada con Pedro, en fases. Plan aprobado el
2026-12-14 a las 18:53:38Z. Los finos de la demo se fijaron a `291ecc3` y, tras el arreglo, a
`d92ca53` (la rama; al fusionar hay que volver a fijarlos al squash).

**La demo** (`pdromer0/menairos-demo-h1`, público, mini-hito sintético de 4 tareas, 13 de 15 sesiones
del día 15 y 9 del 14, UTC):

- **Repo y especificación:** `entorno repo`, `github`, `nube` y `actions`; `/validar-spec` real
  (2 rondas, 22 hallazgos respondidos por Pedro) y `spec aprobar` y `publicar` (PR #7).
- **T-01** normal: #8, fusionada por la App en 4 min. **T-02** crítica: `revision` pidió cambios, una
  ronda de corrección y `politica` la retuvo hasta el `aprobado-pedro` de Pedro (#9). **T-03**
  escalado: escaló sola; Pedro respondió «hacia el par» y se relanzó (#10). **T-04**: #11.
- **La pausa** (`MENAIROS_PAUSA`): entró 19 s después de arrancar la sesión relanzada de T-03 y antes
  de abrirse su PR; el PR se revisó y fusionó igual; hasta el `workflow_dispatch` de Pedro (2026-12-15
  10:03:18Z) no arrancó ninguna sesión. La sesión de T-04 arrancó a las 10:04:31Z.
- **Cierre** (#12): `cerrar` lo lanzó al cerrar el issue de T-04. V1 a V3 pasan y V4 (sembrada) falla;
  el informe propuso A1 a A4 (`max_turnos` 100 → 82 y `timeout_min` 90 → 6 en implementación, más
  los dos de revisión). Pedro aceptó A1 y rechazó el resto. `--aprobar`: 2 tiradas (la primera sube
  el veredicto y para en `sin-aprobacion`), fusión en `07f5f00`, `v0.1.0`, Release y el N.1.
- **N.1** (T-08, #15): lo fusionó la App sin Pedro. Implementó `agrupar` y dejó
  `aceptacion/test_agrupar.py` intacto, aunque su tarea solo enlaza `#validación-funcional` (P7).
- **El repaso** no se ejecutó con `schedule` en ~17 h; no hizo falta (se anotó en `abiertas.md`).

**Lo que encontró la demo: el «Request changes» automático estaba roto.** El job `pedir-correccion`
creaba el `workflow_dispatch` con el `GITHUB_TOKEN`; su actor era `github-actions[bot]`, que no está
en `allowed_bots`, y la sesión de `corregir` moría antes de empezar (ejecución `49536256258`). En
T-18 solo se había lanzado ese dispatch a mano, con un actor humano.

- **Arreglo** (T-20-D10 y D11, de Pedro): un reutilizable nuevo, `pedir-correccion-cierre.yml`, crea
  el token de la App con **solo `actions: write`** y el dispatch lo hace `menairos-agente[bot]`.
  `allowed_bots` sigue con solo la App. El fino `cerrar` pierde su `actions: write` del `GITHUB_TOKEN`.
- **Coste de seguridad del permiso `Actions: write`:** la App puede lanzar cualquier workflow de los
  repos donde está instalada. Se acota así: el token dura el job, pide solo ese permiso, no lleva
  `owner` ni `repositories` (alcance: el repo actual) y el `if` del fino sigue exigiendo la revisión
  de Pedro, el PR de la App y una rama `chore/h*-cierre`; el dispatch lo vuelve a comprobar todo
  por la API. Pedro lo subió y lo aceptó en la instalación; hay que repetirlo en cada cuenta.
- **Prueba real, sin atajo** (D12): tras el arreglo y con #12 abierto, un segundo «Request changes»
  lanzó `pedir` (`success`), un dispatch con actor `menairos-agente[bot]` (`49542914722`) y una
  sesión `corregir` entera, con su commit `f4fd4113`. El primero se había relanzado a mano
  (`49538138265`), así que este es el primer camino entero que corre.

**Qué recoge T-20 de T-13 a T-19:** el aviso de `__version__` no se implementa (T-20-D6: era la
versión del paquete del proyecto): una línea del manual y una pregunta en `abiertas.md`; la tarea
del N.1 no cambia (D7); `docs/versiones.md` de la v3.1.0, la solución de problemas del manual, el
marcador `externa` y los datos sintéticos de la demo, con 5 sesiones de implementación para dos
ajustes. Sin licencia: decisión de Pedro (D1).

**Decisiones del diff:** T-20-D1 a D12, todas de Pedro (D10 y D11 marcadas: impacto alto).

**Medidas:** 21 commits; +19 −24 en `src/`, +81 −0 en `.github/`, +1580 −18 en `tests/`, +257 −23 en
`docs/`. 4 pruebas externas, 26 tests, que pasan contra la demo.

**Versiones incorrectas:** las del plan (datos, marcador, versiones y manual), 7 del arreglo del dispatch
y 4 de `test_h1_n1.py` y 2 de `test_h1_cerrar.py`, todas cazadas; las de las pruebas externas se
aplicaron contra el repo real.

**Revisión:** `/code-review medium`, 5 hallazgos, todos menores, clasificados antes de corregir.

- **Corregidos (3):** la prohibición de `LICENSE` solo vale mientras la versión es la 3.1.0; la ruta
  del registro de la pausa es la del repo; el alcance del token queda dicho en el workflow.
- **No se cambia (2):** que el job pida la App (la necesitan ya el publicador y todo el modo
  automático) y el enlace de `versiones.md` a una Release que se crea en `/cerrar-hito 1`.

**Pendiente**

- **Pedro:** tras fusionar T-20, un PR de finos de la demo fijado al squash (`d92ca53` vive en la
  rama); lo mismo para `menairos-prueba`. Después, `/cerrar-hito 1` y su `--aprobar` en manual.
- **Preguntas nuevas en `abiertas.md`:** topes a la baja con 5 sesiones, versión del paquete, enlace
  de la tarea del N.1, el permiso `Actions` en `--comprobar` y quién escribe las Métricas del PR.
- **Límite:** `d92ca53` no está en la historia de `main`: la demo lo usa con aviso hasta que se
  vuelva a fijar.

## Cobertura de la preparación

Dónde queda cada decisión de `hito-1-preparacion.md`. «Hecho» es lo que ya estaba resuelto antes de
especificar.

| Tema | Decisión | Dónde queda |
| --- | --- | --- |
| 1 Alcance | Entra lo que piden los criterios del piloto | Tramos 1 a 5 (T-01 a T-19) |
| 1 Alcance | Codex como segunda opinión automática | Aplazada: tras el piloto, si la cuota de Claude lo pide (`hitos.md`, «Más adelante»; «Cambios sobre el diseño») |
| 1 Alcance | Codex como check bloqueante, paralelismo 2, tareas programadas | Aplazadas con los disparadores de `hitos.md`, «Más adelante» |
| 1 Alcance | Resumen de aprendizaje | Aplazado: tras el piloto, si Pedro echa en falta saber qué hizo el agente («Más adelante») |
| 1 Alcance | Campo `corrige:` en el YAML de tareas | Aplazado: si en el piloto molesta cerrar a mano los issues de Backlog («Más adelante») |
| 1 Alcance | Actualizar el contenido del H1 y «Más adelante» en `hitos.md` | Hecho en la fase 7 de esta especificación |
| 2 Credenciales | La sesión nunca tiene token de escritura; dos jobs (sesión y publicador) | §1.5 y §1.6 (T-05, T-06); «Cambios sobre el diseño» |
| 2 Credenciales | `politica` comprueba que `aprobado-pedro` lo puso Pedro | §2.2 (T-09) |
| 2 Credenciales | `contexto` solo pasa los comentarios de la App con su marca | §1.3 (T-03) |
| 2 Credenciales | El artefacto solo lleva la rama y `salida.json` | §1.5 (T-05) |
| 3 Menairos en el runner | Un solo commit de Menairos (`job.workflow_sha`, marketplace local, comprobación del SHA) | §1.6 y §1.7 (T-06, T-07) |
| 3 Menairos en el runner | El job falla si el `init` no trae el plugin y la skill | §1.6 (T-06) |
| 3 Menairos en el runner | Versión `-dev`: acepta cualquier SHA y avisa | §1.7 (T-07) |
| 3 Menairos en el runner | `menairos entorno` genera los ficheros finos con el SHA de la etiqueta | §1.7 (T-07) |
| 4 Sesión de implementar | Una sesión por intento, sin puertas ni push | §1.6 (T-06) |
| 4 Sesión de implementar | El publicador corre aunque la sesión falle; el reintento entra en la implementación | §1.5 (T-05) y §4.3 (T-16) |
| 4 Sesión de implementar | Contrato `salida.json` con su esquema | §1.4 (T-04) |
| 4 Sesión de implementar | El modo automático en un texto aparte de la skill; `contexto` reconoce `GITHUB_ACTIONS` | §1.6 (T-06) |
| 4 Sesión de implementar | Topes del job y del paso; `BASH_DEFAULT_TIMEOUT_MS` | §1.6 (T-06) |
| 4 Sesión de implementar | Por verificar: hooks en Actions, tope del paso, sesión de más de 24 min | §1.6, verificaciones pendientes (T-06) |
| 5 Red y permisos | *Sandbox* impuesto con `--settings`, `dontAsk`, borrado de credenciales, `WebFetch` acotado | §1.6 (T-06); `harden-runner` descartado en «Cambios sobre el diseño» |
| 5 Red y permisos | La telemetría no se apaga; `allowed_bots` siempre; modo fijado en `claude_args` | §1.6 (T-06) |
| 5 Red y permisos | Por verificar: N3 y `git` en el *sandbox*, borrado del token OAuth, qué rechaza `dontAsk` | §1.6, verificaciones pendientes (T-06) |
| 6 Orquestador | 6.1 La sesión, en la misma ejecución | §3.1 (T-11); «Cambios sobre el diseño» |
| 6 Orquestador | 6.2 Presupuesto agotado: no lanza y avisa, sin `MENAIROS_PAUSA` | §3.1 (T-11); «Cambios sobre el diseño» |
| 6 Orquestador | 6.3 Las tareas `donde: local` no se lanzan; se asignan a Pedro | §3.1 (T-11) |
| 6 Orquestador | El repaso relanza una vez y comprueba los `en-curso` | §3.3 (T-13) |
| 7 Revisión y fusión | 7.1 Rama desfasada: se conserva el veredicto si el diff propio no cambia | §2.3 (T-10): la actualiza el job de fusión por REST |
| 7 Revisión y fusión | 7.2 Las decisiones que marca el revisor, en su comentario estructurado | §2.1 (T-08) |
| 7 Revisión y fusión | 7.3 El ruleset exige que `revision` y `politica` los cree la App | §2.3 (T-10); verificado (`integration_id`) |
| 7 Revisión y fusión | El publicador activa el auto-merge | Cambiado (decisión de Pedro, 2026-12-04): no hay REST para activarlo; fusión automática por un job REST (`workflow_run` de `ci` y `check_run` de la App) en §2.3 (T-10), con red de seguridad en el repaso (§3.3, T-13) y ADR nuevo en T-01 |
| 7 Revisión y fusión | `politica` asigna a Pedro el PR que retiene | §2.2 (T-09) |
| 8 Escalado | 8.1 Respuesta por comentario y quitar la etiqueta | §4.1 (T-14) |
| 8 Escalado | 8.2 Issue de seguimiento por hito | §3.2 (T-12) |
| 8 Escalado | 8.3 Paradas adelantadas | §4.4 (T-17) |
| 8 Escalado | Recordatorio de 24 h, un solo comentario | §3.3 (T-13) |
| 9 Consumo | 9.1 Presupuesto en sesiones y tope diario activo desde el principio | §3.1 (T-11) y §4.2 (T-15) |
| 9 Consumo | 9.1 Pedro anota el uso de Max al empezar y al acabar | §4.2 (lo hace Pedro en el piloto) |
| 9 Consumo | 9.1 Cuota agotada a mitad de sesión: fallo de infraestructura | §3.3 (T-13) |
| 9 Consumo | 9.2 Métricas de cada sesión en un comentario de la App | §4.2 (T-15) |
| 9 Consumo | 9.3 Reintento con un escalón de modelo; esfuerzo máximo `high` | §4.3 (T-16); «Cómo se trabaja en este hito» |
| 10 `/cerrar-hito` | 10.1 Preparación en Actions; `--aprobar` solo Pedro | §5.1 (T-18) y §5.2 (T-19) |
| 10 `/cerrar-hito` | 10.2 N.1 automático (lo crea `--aprobar`) | §5.2 (T-19) |
| 10 `/cerrar-hito` | 10.3 Ajustes propuestos por un script sin modelo | §5.2 (T-18 y T-19; el mecanismo cambia en la 3.ª validación, R-04) |
| 11 Estado | 11.1 Tabla de estado en el issue de seguimiento y `menairos estado` | §3.2 (T-12) |
| 11 Estado | 11.1 Página visual con gráficos | Aplazada: cuando haya datos reales de un hito automático («Más adelante») |
| 11 Estado | 11.2 Estimación de tiempo y coste | Aplazada: tras el piloto, con sus métricas («Más adelante») |
| 12 Arreglos heredados | Parche v3.0.1 (a, b, d, f a k) | Hecho: v3.0.1, #70, #71 y #72 |
| 12 Arreglos heredados | Corrección del H0 (#65: D1 a D4) | Hecho: PR #66 |
| 12 Arreglos heredados | El id de la App en `is_trusted` | §1.3 (T-03, corrige T-26-D6, #69) |
| 12 Arreglos heredados | CodeQL como check obligatorio | §2.3 (T-10) |
| 12 Arreglos heredados | `--comprobar` estricto por propiedad en el manifiesto | Aplazado: cuando un proyecto cambie sin querer un fichero del contrato («Más adelante») |
| 12 Arreglos heredados | El `.gitignore` de `entorno repo` | Hecho en la v3.0.1 (#71) |
| 12 Arreglos heredados | Manual de la v3.0.0 y comillas del ADR 0022 | Hecho en la v3.0.1 (#72) |
| 12 Arreglos heredados | «TLS handshake timeout» en `--comprobar` (P17) | §1.2 (T-02) |
| 13 Demo | 13.1 Repo nuevo creado en la demo; pruebas en `menairos-prueba` | §6 (T-20); «Cómo se trabaja en este hito» |
| 13 Demo | 13.2 Mini-hito sintético de 4 tareas, pausa, tabla y cierre | §6 y «Validación funcional» (T-20) |
| 13 Demo | 13.3 Todo el H1 en manual | «Cómo se trabaja en este hito» |
| 13 Demo | Tramos orientativos (15 a 20 tareas) | `hitos.md`; 20 tareas en `hito-1.tareas.yaml` |
| 13 Demo | Versión v3.1.0 o v4.0.0 | v3.1.0 (decisión de Pedro): «Cómo se trabaja en este hito» y §6 |
| Para `--siguiente` | Contratos nuevos: `salida.json`, campos de `menairos.toml`, comentarios de métricas y de revisión | §1.4 (T-04), §1.6 (dominios de documentación en la plantilla, T-06), §4.2 (T-15) y §2.1 (T-08) |
| Para `--siguiente` | Camino para publicar parches | §1.1 (T-01): procedimiento documentado, sin orden nueva |
| Para `--siguiente` | Reglas de permisos en Actions (`dontAsk`) | §1.6 (T-06) |
| Para `--siguiente` | Actualizar con el marketplace fijado | §1.1 (T-01) |
| Para `--siguiente` | Pendiente del #72: `--prune`/`--mirror` y líneas desfasadas | §1.2 (T-02) y §1.1 (T-01) |
| Para `--siguiente` | Que `--siguiente` lea la preparación del hito | §1.2 (T-02) |
