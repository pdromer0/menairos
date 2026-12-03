# Menairos — preparación del hito 1

> Entrada de `/crear-spec --siguiente` para el H1, junto con el informe del H0 (`v3.0.0`, T-28).
> Recoge los temas grandes discutidos con Pedro antes de especificar. No es la especificación: las
> tareas, los criterios de aceptación y la demo los fija `/crear-spec`.
>
> Base: lo cerrado en los puntos 12 a 18 del diseño del método (ADRs 0008 a 0014), con lo que
> cambian `docs/specs/hito-1-notas.md` (T-26) y la prueba de punta a punta (T-27).
>
> Cada tema: lo decidido, lo descartado y lo que queda por verificar.
>
> Última actualización: 2026-12-03

## Índice

| # | Tema | Estado |
| --- | --- | --- |
| 1 | Alcance | ✅ cerrado (2026-12-02) |
| 2 | Credenciales y quién escribe en GitHub | ✅ cerrado (2026-12-02) |
| 3 | Cómo llega Menairos al runner | ✅ cerrado (2026-12-02) |
| 4 | Forma de la sesión de implementar | ✅ cerrado (2026-12-02) |
| 5 | Red y permisos dentro de la sesión | ✅ cerrado (2026-12-02) |
| 6 | Orquestador | ✅ cerrado (2026-12-02) |
| 7 | Revisión y fusión | ✅ cerrado (2026-12-03) |
| 8 | Escalado | ✅ cerrado (2026-12-03) |
| 9 | Consumo, guardarraíles y modelo/esfuerzo | ✅ cerrado (2026-12-03) |
| 10 | `/cerrar-hito` completo | ✅ cerrado (2026-12-03) |
| 11 | Vista del estado y estimación | ✅ cerrado (2026-12-03) |
| 12 | Arreglos heredados del H0 y de T-27 | ✅ cerrado (2026-12-03) |
| 13 | Demo, repo de prueba, tramos y criterios de salida | ✅ cerrado (2026-12-03) |

## 1. Alcance

**Decisión de Pedro (2026-12-02):** entra en el H1 lo que piden los criterios de éxito del piloto
(`hitos.md`, «Después: el piloto»); lo demás se aplaza con su disparador, como un módulo.

| Entra en el H1 | Criterio del piloto que lo pide |
| --- | --- |
| La App con los permisos que faltan; workflows `implementar`, `revisar`, `orquestador`, `repaso` y `cerrar` | Hito completado en automático |
| Orquestador: `menairos siguiente`, eventos, repaso programado, `MENAIROS_PAUSA` | Hito completado en automático |
| Checks `revision` y `politica`, `revisor-pr` (puede marcar decisiones), rondas de corrección y auto-merge | Hito completado en automático |
| Escalado completo, con las paradas adelantadas | ≤ 3 escalados justificados |
| Consumo medido por sesión, tarea y papel; topes duros y anti-bucle activos; guardarraíles suaves en modo observación | Cuota; guardarraíles |
| `/cerrar-hito` con métricas de consumo y disparos, mini-hito N.1 que arranca solo y ajuste de autonomía propuesto en el informe | Validación funcional (N.1 sin Pedro); calibración |

| Se aplaza | Disparador |
| --- | --- |
| Codex como segunda opinión automática en las críticas | Tras el piloto, si la cuota de Claude lo pide. En el piloto las críticas pasan por Pedro, que puede pedir `@codex review` a mano |
| Codex como check bloqueante, paralelismo 2 y tareas programadas | Los de `hitos.md`, «Más adelante» |
| Resumen de aprendizaje | Tras el piloto, si Pedro echa en falta saber qué hizo el agente |
| Campo `corrige:` en el YAML de tareas (`abiertas.md`) | Si en el piloto molesta cerrar a mano los issues de Backlog |

- La vista del estado y la estimación de tiempo y coste se deciden en el tema 11; el reintento que
  sube de modelo o de esfuerzo, en el tema 9; las diferencias de `.claude/settings.json` por modo,
  en el tema 5.
- El «registro de decisiones completo» de `hitos.md` lo cubrió casi entero el H0 (validar, informe
  con veredictos y cierre); en el H1 solo queda que `revisor-pr` marque decisiones, dentro de
  revisión y fusión.
- **Al especificar:** actualizar en `hitos.md` el contenido previsto del H1 y la tabla «Más
  adelante» con lo aplazado.

## 2. Credenciales y quién escribe en GitHub

**Decisión de Pedro (2026-12-02): la sesión del modelo nunca tiene un token de escritura.** Dos jobs:

| Job | Token | Qué hace |
| --- | --- | --- |
| Sesión (implementar, revisar, corregir) | Token de la App de solo lectura (`contents`, `issues`, `pull_requests` en lectura); `GITHUB_TOKEN` del workflow en `contents: read` | Trabaja con el contexto que prepara `menairos contexto` antes de arrancar, hace commits en local y escribe `salida.json` (plan, veredicto, decisiones, escalado y su pregunta). Deja como artefacto un *git bundle* de la rama y `salida.json` |
| Publicador | Token de la App pedido al final (`contents`, `pull_requests`, `issues` y `checks` en escritura) | En un runner limpio y con la CLI fijada: valida (la rama es la del issue y parte del `main` esperado; `salida.json` cumple su esquema), hace el push, abre o actualiza el PR, publica comentarios y etiquetas y crea el check. No ejecuta nada del repo (ni hooks ni scripts del proyecto) |

**Por qué** (verificado en el código de `claude-code-action` v1.0.292 y en
`actions/create-github-app-token` v3.4.0):

- Con un token de escritura en la sesión, el modelo puede leerlo: sin `allowed_bots` la acción lo
  mete en la URL de `origin`; con `allowed_bots` usa un *credential helper*, pero deja el token en
  `GH_TOKEN` y `GITHUB_TOKEN` del proceso de Claude (su `docs/security.md` lo dice).
  `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB` es *best-effort*.
- La acción corre por defecto en modo auto: su clasificador puede parar un `git push` del modelo
  (T-27 lo vio en local).
- El token de instalación caduca a la hora y se revoca al acabar el job; el tope de
  `implementacion` es de 90 minutos.
- Riesgos de un token de escritura en una sesión secuestrada: ponerse `aprobado-pedro`, escribir
  comentarios como la App (que `menairos contexto` trata como de confianza), quitar
  `necesita-pedro`, crear etiquetas y Releases. No puede escribir en `main` (ruleset) ni tocar
  `.github/workflows/` (la App no tiene el permiso `workflows`).
- Coste estimado frente a dejar escribir a la sesión: una tarea más, quizá dos (el contrato
  `salida.json` y la orden de la CLI que publica) y un segundo job; a cambio desaparecen el
  clasificador en el push, la caducidad del token y las escrituras improvisadas por el modelo.

**Descartado:** la sesión con token de escritura (lo que trae la acción) y un solo job con dos
tokens (la sesión puede dejar trampas en el runner, como hooks de git o la CLI instalada
modificada, que se ejecutarían con el token de escritura).

**Defensas que hacen falta igualmente:**

- `politica` comprueba que `aprobado-pedro` la puso la cuenta de Pedro (eventos del issue).
- `menairos contexto` solo pasa al modelo los comentarios de la App estructurados (con su marca),
  no cualquier comentario de la App.

**Lo que no cubre:** el código malicioso que entre por el propio PR (lo paran la revisión y
`politica`) y el token OAuth de Max, que sigue en la sesión (tema 5).

**Para otros temas:** el formato de `salida.json` y si plan e implementación van en una sesión o en
varias (tema 4); `allowed_bots` (necesario si el actor del evento es `menairos-agente[bot]`) y el
modo de permisos fijado en `claude_args` (temas 5 y 6); `workflow_dispatch` con `actions: write` o
llamada al workflow reutilizable en la misma ejecución, y cómo se escribe `MENAIROS_PAUSA`
(`create-github-app-token` v3.4.0 no tiene entrada para el permiso de variables) (tema 6). Los
modos manual y didáctico no cambian: allí la sesión hace su push (lo de T-27, tema 12).

- El artefacto solo lleva la rama y `salida.json`: en un repo público lo descarga cualquiera con
  sesión en GitHub.

## 3. Cómo llega Menairos al runner

**Decisión de Pedro (2026-12-02): un solo commit de Menairos para todo.** El proyecto fija el SHA
del workflow reutilizable en sus ficheros finos; el workflow clona Menairos en `job.workflow_sha`,
instala la CLI desde esa copia, pasa la carpeta como `plugin_marketplaces` (ruta local) y comprueba
que el SHA es el de la etiqueta `v<version>` de `menairos.toml` (si no, falla). Así workflow, CLI,
plugin y acciones fijadas (con `claude-code-action`, la versión de Claude Code) son el mismo commit.

**Verificado:**

- `plugin_marketplaces` acepta rutas locales (`./`, `../`, `/`) además de URLs acabadas en `.git`
  (`base-action/src/install-plugins.ts`, ya en v1.0.291); una URL no admite referencia y coge la
  rama por defecto (T-26).
- Un workflow reutilizable conoce su propio commit con `job.workflow_sha` y
  `job.workflow_repository` (GitHub, septiembre de 2026; no en GitHub Enterprise Server). Antes,
  el contexto `github` era siempre el del que llama.
- El marketplace de Menairos apunta al plugin con ruta relativa (`"source": "./plugin"`).

**Descartado:** instalar la CLI por etiqueta y el plugin por la URL del marketplace (el plugin
saldría de `main`, distinto de la CLI). **Respaldo:** el plan B de T-04 (copia en `.claude/` del
proyecto).

**Decisiones del chat:**

- Tras cada sesión, el workflow comprueba en el `init` del `execution_file` que están el plugin y
  la skill pedida; si faltan, el job falla (en T-26, sin plugin, acabó en verde).
- Con una versión `-dev` en `menairos.toml` (pruebas del H1 sin etiqueta), se acepta cualquier SHA
  de Menairos y se avisa, como en el script de la nube.
- `menairos entorno` genera los ficheros finos con el SHA de la etiqueta, resuelto por la API;
  cambiar de versión es regenerarlos.

## 4. Forma de la sesión de implementar

**Decisión de Pedro (2026-12-02): una sesión por intento**, con el ciclo de `/implementar` sin las
puertas de Pedro y sin push: plan (8 apartados) → `revisor-plan` como subagente cuando la tarea lo
pide (segundo rechazo: escala) → implementación → `/code-review` → anexo → una sola N3 →
`salida.json`.

- El publicador corre también si la sesión falla: el «Plan v1» y el veredicto quedan en el issue.
  Un reintento encuentra el plan aprobado en el comentario estructurado de la App y entra directo
  en la implementación (la reanudación que ya tiene la skill).
- La independencia del revisor la da el subagente (solo recibe el plan y la orden de `contexto`).
- **Descartado:** dos sesiones (plan y revisión; implementación) y tres (revisor del plan aparte):
  recargan el contexto, cuestan más cuota y en automático nadie mira el plan antes de implementar.
  Si en el piloto se echa en falta ver el plan antes, pasar a dos sesiones es separar la fase 1 en
  su job.

**`salida.json`**, contrato nuevo con su esquema JSON (como `menairos`, `tareas` y `decisiones`):

- versión del esquema, tarea e issue, papel (`implementar`, `corregir`, `revisar`) e intento;
- `resultado`: `pr-listo`, `escalado`, `plan-rechazado` o `fallo` (con su motivo);
- el plan (texto) y el veredicto del revisor del plan (informe y ronda);
- el escalado, con el formato del punto 15 (detalle en el tema 8);
- el PR: título y cuerpo con la plantilla y sus métricas (plan aprobado, N3, PR listo);
- métricas de la sesión. El consumo lo saca el workflow del `execution_file`; las decisiones siguen
  en su fichero, dentro de los commits.

**Decisiones del chat:**

- El modo automático va en un texto aparte de la skill `/implementar` (como `siguiente.md` en
  T-17); la skill deja de parar con `modo.efectivo = automatico` cuando corre en Actions.
- `menairos contexto` reconoce Actions por `GITHUB_ACTIONS` (GitHub lo pone a `true` en todo
  workflow); hoy la toma por sesión local (`abiertas.md`).
- Topes de partida: el job, la suma de `plan` e `implementacion` (20 + 90 min) y de sus turnos
  (25 + 100); el paso de la sesión, un tope algo menor para que el publicador llegue a correr;
  `BASH_DEFAULT_TIMEOUT_MS` según lo que tarda la N3.

**Por verificar en la primera tarea del H1:** los hooks del plugin (`SessionStart`, `Stop` con la
N2, anti-bucle) dentro de Actions; que tras el tope del paso corren los pasos siguientes; una
sesión de más de 24 minutos.

## 5. Red y permisos dentro de la sesión

**Decisión de Pedro (2026-12-02): la barrera es el *sandbox* de Claude Code, impuesto por Menairos.**
El workflow reutilizable pasa la configuración con `--settings` (no la pone el repo del proyecto):

- `sandbox.enabled`, `sandbox.failIfUnavailable: true` y `allowUnsandboxedCommands: false`
  (pasado con `--settings`, el *sandbox* es obligatorio y Claude Code ignora lo que lo afloje en la
  configuración del repo);
- red de Bash con lista mínima: las dependencias se instalan antes de la sesión (`uv sync` en un
  paso previo); en principio, ningún dominio (PyPI si la N3 lo pide);
- `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1` (quita credenciales del entorno de Bash, hooks y MCP, y en
  Linux aísla los procesos de Bash) y `sandbox.credentials` negando `GITHUB_TOKEN` y `GH_TOKEN` en
  Bash (el borrado deja a propósito los tokens de GitHub);
- modo `dontAsk` con reglas `allow` explícitas: las órdenes del contrato de la plantilla
  (`scripts/n1.sh`, `n3.sh`, `uv run …`), `git` local y `menairos`. Lo demás se rechaza siempre,
  sin clasificador;
- `WebFetch` solo a los dominios de documentación que declare la plantilla del stack (más
  `pypi.org`); `WebSearch` denegado (el *sandbox* no limita `WebFetch`);
- `bubblewrap` y `socat` instalados en el runner (Linux los necesita), como hace la acción con
  `allowed_non_write_users`.

**Por qué:** cierra la vía principal (las órdenes del agente) sin terceros y sin dejar abierto
`github.com`, es determinista y el repo no puede aflojarla. El `.claude/settings.json` del repo
sigue igual en los tres modos: lo propio del automático vive en Menairos.

**Descartado:** harden-runner en `block` para todo el job (tercero que recibe los metadatos de red
y publica su informe en un log público; la lista de T-26 no es exhaustiva y tiene que permitir
`github.com`, por donde se pueden sacar datos con un token ajeno; hasta la v2.15.1 se podía saltar
con DNS por TCP) y harden-runner en `audit` como registro durante el piloto.

**Lo que no cubre:** el propio proceso de Claude Code, los hooks (son la CLI de Menairos) y los MCP
(no hay).

**Decisiones del chat:** la telemetría de Claude Code no se apaga (no pasa por el *sandbox* y
`DISABLE_TELEMETRY` apaga también los *feature flags*); `allowed_bots: menairos-agente[bot]` va
siempre en la acción, y el modo de permisos lo fija `claude_args`.

**Por verificar en la primera tarea del H1:** que la N3 y `git` funcionan dentro del *sandbox*; que
el borrado quita `CLAUDE_CODE_OAUTH_TOKEN` (la documentación reconoce las credenciales por el nombre
o la forma del valor, sin nombrarlo); qué rechaza `dontAsk` que haga falta permitir.

## 6. Orquestador

Base cerrada (punto 13): elige `menairos siguiente` (sin modelo); se despierta con eventos (PR
fusionado, `necesita-pedro` quitada por Pedro); repaso cada 3 horas; interruptor `MENAIROS_PAUSA`.

**Decisiones de Pedro (2026-12-02):**

1. **La sesión se lanza dentro de la misma ejecución**, llamando al workflow reutilizable como un
   job más (elegir → sesión → publicar), no con `workflow_dispatch`. La App no necesita
   `actions: write` y todo lo de una tarea se ve en una sola ejecución.
2. **Presupuesto agotado: el orquestador no lanza y avisa.** Lo calcula cada vez que va a lanzar;
   no escribe `MENAIROS_PAUSA`, que queda solo para Pedro. La App no necesita permiso de variables.
   Cambia el mecanismo del punto 17 («al 100 %, pausa (`MENAIROS_PAUSA`) y aviso»), no su efecto:
   se actualiza en la especificación.
3. **Tareas `donde: local`: el orquestador no las lanza.** Asigna el issue a Pedro con el aviso
   «tarea local pendiente, lánzala con `/implementar`» y sigue con las que no dependen de ella;
   cuentan en el aviso de «hito parado». El piloto no tendrá ninguna en su hito 1.

**Decisiones del chat:** el repaso relanza una vez y escala al segundo fallo (punto 13), y comprueba
que cada `en-curso` tenga una ejecución viva; si no, la relanza.

## 7. Revisión y fusión

Base cerrada (punto 14): auto-merge por *squash* con `ci`, `revision` y `politica` en verde; si
`revision` pide cambios, sesión de corrección en la misma rama, dos rondas como mucho y a la tercera
`necesita-pedro`. Codex, aplazado (tema 1).

**Decisiones de Pedro (2026-12-03):**

1. **Rama desfasada con `main`:** al actualizarla, si el diff propio del PR no cambia (la
   actualización solo trajo `main`, sin conflictos), se conserva el veredicto de `revision` en el
   commit nuevo y solo se repite `ci`; si hubo que resolver un conflicto, revisión nueva.
2. **Las decisiones que marca el revisor** van en su comentario de revisión estructurado, y
   `menairos informe` las recoge de ahí (escribirlas en el fichero de decisiones obligaría a un
   commit en la rama, que volvería a lanzar la revisión).
3. **El ruleset exige que `revision` y `politica` los cree la App**, no cualquier workflow (T-26 vio
   que hoy cualquier workflow puede crear un check con ese nombre).

**Decisiones del chat:** el publicador activa el auto-merge al abrir el PR; cuando `politica`
retiene un PR (crítica, rutas protegidas, dependencia nueva), se lo asigna a Pedro para que le llegue
el aviso.

**Por verificar:** cómo se exige el origen de un check en el ruleset (la App que debe crearlo) y
cómo se compara el diff propio del PR antes y después de actualizar la rama.

## 8. Escalado

Base cerrada (punto 15): cuándo para el agente; el comentario estructurado (contexto, pregunta,
opciones con su consecuencia, recomendación y tareas que bloquea); Pedro responde en el issue y
quita la etiqueta para relanzar; nada se decide por paso del tiempo.

**Decisiones de Pedro (2026-12-03):**

1. **Respuesta de Pedro:** un comentario normal en el issue (la letra de la opción o un matiz) y
   quitar `necesita-pedro`. La sesión relanzada lee la respuesta y la registra como «decidido por
   Pedro». Descartado: casillas dentro del comentario de la App (mezcla la respuesta de Pedro con un
   texto de la App y complica saber quién dijo qué).
2. **Issue de seguimiento por hito**, creado por la App y asignado a Pedro, donde el orquestador
   escribe los avisos generales («hito parado», «presupuesto agotado», «tarea local pendiente»).
   Sin otros canales: bastan las notificaciones de GitHub (correo o app). El tema 11 decide si ese
   issue muestra también el estado del hito.
3. **Paradas adelantadas:** las paradas que predice `/validar-spec` pasan a ser preguntas para Pedro
   al validar la especificación, y el hito no se publica mientras quede alguna sin responder (como
   los bloqueantes con E15).

**Decisiones del chat:** el recordatorio de las 24 h lo pone el repaso: un solo comentario que
menciona a Pedro, sin repetirlo.

## 9. Consumo, guardarraíles y modelo/esfuerzo

Base cerrada (punto 17): se frena el consumo sin progreso; topes duros siempre activos (tiempo por
job, turnos por sesión, anti-bucle); guardarraíles suaves de tarea, día e hito en modo observación
en el primer hito del piloto. T-26: el `execution_file` da los tokens de cada sesión
(`modelUsage`), no el porcentaje de la cuota de Max.

**Decisiones de Pedro (2026-12-03):**

1. **El presupuesto se cuenta en sesiones**; los tokens se apuntan para informar. **Tope diario de
   sesiones, generoso y activo desde el principio** (red de seguridad del modo observación): al
   llegar, el orquestador no lanza más ese día y avisa en el issue de seguimiento. Para el criterio
   de cuota del piloto, Pedro anota el uso de Max (claude.ai) al empezar y al acabar el hito. Una
   cuota agotada a mitad de sesión es fallo de infraestructura: el repaso relanza cuando vuelve, sin
   gastar el reintento de la tarea.
2. **Métricas de cada sesión en un comentario estructurado de la App** en el issue de la tarea
   («Métricas de la sesión»); el informe del hito las agrega. Descartado: fichero en el repo (un
   commit en la rama relanza la revisión) y artefactos de Actions (caducan).
3. **Reintento antes de escalar:** sesión nueva con el resumen de lo intentado y un escalón más de
   modelo: Sonnet `high` → Opus `high`. **El esfuerzo máximo es `high`: nunca `xhigh`.** Una tarea
   que ya iba con Opus `high` se reintenta igual, con el resumen y otro enfoque. Si el reintento
   también falla, `necesita-pedro` con el historial.

Al tema 10: que `/cerrar-hito` proponga ajustes de `[modelos]` con lo medido.

## 10. `/cerrar-hito` completo

Base: lo hecho en T-25 (informe, `/cerrar-hito N --aprobar` con fusión, etiqueta, Release, ADRs y
milestone de corrección) y el punto 16.

**Decisiones de Pedro (2026-12-03):**

1. **Preparación en Actions, aprobación de Pedro.** Al cerrarse la última tarea, el workflow
   `cerrar` lanza una sesión (Sonnet) que ejecuta las comprobaciones ✅ de la validación funcional
   y escribe el informe, con las métricas de consumo y los disparos de los guardarraíles; el
   publicador abre el PR de cierre. Pedro revisa, da los veredictos y hace las comprobaciones 👁.
   `--aprobar` lo lanza siempre Pedro (en local o en la nube), nunca Actions: fusiona y publica la
   versión.
2. **Mini-hito N.1 automático:** cada comprobación funcional que falla se convierte en un issue de
   N.1 cuyo criterio de aceptación es la propia comprobación (con las instrucciones de la demo), en
   modo automático. En la revisión, Pedro puede marcar un fallo como «al siguiente hito» (necesita
   una decisión de producto); ese no entra en N.1.
3. **Ajustes propuestos por un script sin modelo**, con reglas fijas, sobre `menairos.toml`:
   política (p. ej., ≥ 80 % de decisiones marcadas aceptadas → proponer que las críticas no pasen
   por Pedro), umbrales de los guardarraíles (lo observado, con margen) y `[modelos]` (p. ej., tareas
   de Sonnet que necesitaron reintento con Opus). Pedro acepta o rechaza cada propuesta en el
   informe; `--aprobar` aplica las aceptadas.

## 11. Vista del estado y estimación

Las dos ideas que propuso Pedro el 2026-11-27, cuando se diseñaba el método.

**Decisiones de Pedro (2026-12-03):**

1. **Vista del estado en el issue de seguimiento del hito** (tema 8): su primera parte es una tabla
   que un script sin modelo regenera con cada evento; por tarea, el estado (pendiente, en curso, en
   revisión, esperando a Pedro, local pendiente, hecha), el paso en que va, las sesiones y el
   tiempo. Debajo, los avisos. Vale igual en manual y en automático, y se ve en la app de GitHub.
   Orden `menairos estado` con lo mismo en la terminal. Descartado para el H1: una página visual
   con gráficos (puede venir después, con datos reales).
2. **Estimación de tiempo y coste, aplazada.** Disparador: tras el piloto, con sus métricas (aún no
   hay historial de tareas en automático: el H1 de Menairos se construye en manual). Mientras tanto,
   la tabla enseña lo real (tiempo y sesiones por tarea) y el informe de cierre lo suma; la
   estimación será después una columna de «previsto».

## 12. Arreglos heredados del H0 y de T-27

**Decisión de Pedro (2026-12-03): parche v3.0.1** justo después del cierre del H0 (T-28) y antes de
empezar el H1, en una o dos tareas en modo manual. Así los arreglos están en uso mientras se
construye el H1 (también en manual, con `/implementar` y `/preparar-entorno`). Descartado: un primer
tramo del H1 (lo alarga y los arreglos no llegan hasta la v3.1.0).

**Reparto con la corrección del H0 (issue #65, antes de T-28; decisión de Pedro, 2026-12-03):**
pasan a la corrección las plantillas de PR e issue en `.github/` (D2, #57), `UV_SYSTEM_CERTS` (D4,
#62, si la verificación lo deja claro; si no, vuelve al parche), el `.gitignore` de `spec nuevo` (D3,
#58) y `--comprobar` con plantillas cambiadas por el proyecto (D1). **Hecha** (PR #66, fusionado el
2026-12-03; prueba real en `menairos-demo`, PR #11 de la demo, con `--comprobar` todo en verde). D4:
el script nunca usó `UV_NATIVE_TLS` (el aviso viene del entorno de la nube); solo cambió el texto de
la segunda línea.

**Queda en el parche v3.0.1:**

| # | Arreglo | Origen |
| --- | --- | --- |
| a | **El push al final de `/implementar` en manual lo sigue haciendo la skill** (decisión de Pedro). En T-27, en local lo bloqueó el clasificador del modo auto y en la nube pidió autorización explícita | T-27 |
| b | **Cubierto por la corrección #65:** los pasos de la nube dicen ahora que la segunda línea `export MENAIROS_NUBE=…` la añade Pedro; el script no cambia | T-27 |
| d | **«Publicada» sigue exigiendo un PR** (proteger `main` antes de publicar es lo seguro); `/preparar-entorno` abre ese PR sola como último paso | T-27 |
| f | Un 2xx ilegible en las escrituras de `spec publicar` y `entorno github` | H0 («tras el H0») |
| g | Corregir en `abiertas.md` y `diseno.md` lo que T-26 dejó desfasado (lista de red, Codex, plugin en Actions) | T-26 |
| h | `/implementar` separa crear la rama y poner `en-curso`: juntas en una orden, el modo auto las bloquea | T-27 |
| i | `/implementar` no deja ficheros sin seguimiento al acabar (en la demo quedó un `viaje.json`) | T-27 |
| j | `/crear-spec` retoma aunque se abra desde otra carpeta (hoy solo encuentra el estado desde la del proyecto) | T-27 |
| k | Notas en las comprobaciones 👁 del informe (C03) | T-27 |

**Hecho (2026-12-03): v3.0.1** publicada, Release en `77e6afc`. Issue #70 con dos PR: #71 (CLI,
escrituras en GitHub y push; cierra #60 y #63) y #72 (skills, manual, `docs/versiones.md`, cuatro
`deny` más y la versión; cierra #59 y #61). El push de `/implementar` pasó sin bloqueo en local
(#71) y en la nube (#72). La causa del bloqueo de T-27 no era la regla `git push *`, sino las
órdenes compuestas: si una parte de la orden no tiene permiso, la orden entera va al clasificador.
Las reglas `allow` de push son ahora por prefijo de rama, y las `deny` cubren `refs/heads/main` y el
borrado de ramas (`--delete`, `-d`, `:rama`).

- **(a), cómo (decisión del chat):** una regla `allow` estrecha en la plantilla de
  `.claude/settings.json` para el push de la rama del issue (en modo auto, las reglas estrechas no
  pasan por el clasificador). Se comprueba en el parche, en local y en la nube; si no basta, la
  skill da la orden exacta de push como respaldo.
- **Lo previsto antes de T-28 pasa al H1** (decisiones de Pedro, 2026-12-03): el id de la App en
  `is_trusted` (en el H0 la App no comenta; importa cuando actúe sola) y CodeQL como check
  obligatorio en el ruleset (se decide con los checks del auto-merge, tema 7; hasta entonces,
  `cierre` espera a todos los checks de la cabeza, P14, y las fusiones manuales van encadenadas).
  `/sincronizar` en `diseno.md` sigue en T-28. El token en la URL del remoto y que `contexto` tome
  Actions por local quedan resueltos por los temas 2 y 4.
- **Para el H1** (D1 de la corrección; irá también a `abiertas.md`): la alternativa de que
  `--comprobar` compare estrictamente los ficheros del contrato (`scripts/n*.sh`,
  `.claude/settings.json`, CI) por propiedad en el manifiesto, en vez de darlos solo como
  «cambiados por el proyecto».
- **Para el H1 o el parche** (consecuencia de D3 de la corrección): que `menairos entorno repo`
  fusione solo un `.gitignore` cuyas líneas ya están todas en el de la plantilla; hoy todo proyecto
  nuevo lo da como conflicto en `/preparar-entorno`.
- **También en el parche** (decisiones de Pedro, 2026-12-03): el manual de usuario de la v3.0.0
  (borrador revisable en un doc de Claude, «Menairos v3.0.0 — manual de usuario», para `docs/manual.md`)
  y las comillas de código escapadas en el título del ADR 0022 y su fila del índice. El parche sube la
  versión en `pyproject.toml` y en `plugin.json`: desde la v3.0.0, el plugin solo se actualiza así.
- **Al revisar el parche:** un «TLS handshake timeout» en una lectura de `menairos entorno
  --comprobar` salió como error al primer intento; P17 (reintentos de los `GET` que agotan el tiempo)
  quizá no lo reconoce.

## 13. Demo, repo de prueba, tramos y criterios de salida

**Decisiones de Pedro (2026-12-03):**

1. **Repo de la demo: uno nuevo**, creado en la propia demo con `/preparar-entorno` en modo
   automático (App, secreto, ruleset con los checks nuevos): el camino que seguirá el piloto. Las
   pruebas de cada tarea durante el H1, en `menairos-prueba`.
2. **La demo:** un mini-hito sintético de 4 tareas en automático:
   - una normal que se fusiona sola;
   - una crítica que `politica` retiene hasta que Pedro pone `aprobado-pedro`;
   - una con un escalado provocado, que Pedro responde desde el móvil;
   - una cuya comprobación funcional falla a propósito, y N.1 la corrige solo.

   Además: pausa y reanudación con `MENAIROS_PAUSA`, la tabla de estado al día y el cierre con
   `--aprobar`.
3. **Todo el H1 se construye en manual**, con `/implementar` (`hitos.md`); el primer uso real del
   modo automático es el piloto.

**Tramos orientativos** (los fija `/crear-spec`; entre 15 y 20 tareas): base (`salida.json`,
publicador, sesión en Actions con el *sandbox* y las verificaciones pendientes) → revisión y fusión →
orquestador, issue de seguimiento y tabla de estado → escalado, reintentos y métricas → cierre y
N.1 → demo y cierre del H1.

**Decisión del chat:** v3.1.0 si los cambios de `menairos.toml` son compatibles (campos nuevos con
valor por defecto); v4.0.0 si no. Se decide al especificar.

## Para `/crear-spec --siguiente`

- Actualizar en `hitos.md` el contenido previsto del H1 y la tabla «Más adelante» (tema 1).
- Cambios sobre el diseño cerrado: el presupuesto agotado no escribe `MENAIROS_PAUSA` (tema 6,
  sobre el punto 17); el tope diario de sesiones actúa desde el principio (tema 9); esfuerzo
  máximo `high` (tema 9).
- Contratos nuevos o que cambian: `salida.json` (tema 4); campos nuevos de `menairos.toml`
  (presupuesto diario, dominios de documentación de la plantilla); el comentario estructurado de
  métricas y el de revisión (temas 7 y 9).
- Tema 12: la segunda línea del script de la nube (b) quedó cubierta por la corrección #65; el id de
  la App en `is_trusted` y CodeQL obligatorio entran en el H1.
- **Camino para publicar parches:** el v3.0.1 fue con issues sueltos fuera del YAML y la Release a
  mano, porque la CLI trabaja con hitos enteros. Al menos, documentar el procedimiento; mejor, una
  orden.
- **Reglas de permisos en Actions (tema 5):** el modo auto descarta `Bash(uv run *)` («package-manager
  run commands»). En la primera tarea del H1, comprobar qué reglas `allow` respeta `dontAsk`.
- **Actualizar con el marketplace fijado:** el manual instala con `#vX.Y.Z`, pero `claude plugin
  marketplace update` refresca en la misma referencia. Verificar cómo se pasa a una versión nueva y
  corregir el manual.
- **Pendiente del #72:** `git push --prune` y `--mirror` sin `deny`; líneas desfasadas en el README,
  en `hitos.md` y en otros ficheros que el PR lista.
- **Que `--siguiente` lea la preparación del hito:** hoy no lee `docs/specs/hito-N+1-*.md` (estas
  notas ni las de T-26) y hay que decírselo al lanzarla; volverá a pasar en cada hito.
