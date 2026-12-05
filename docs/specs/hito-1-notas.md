# Notas para la especificación del hito 1

Entradas para `/crear-spec --siguiente`, salidas de las verificaciones de T-26 (resultados en el anexo
de `hito-0.md`). No son decisiones: las toma Pedro al especificar el hito. Cada punto dice si se **vio**
en una ejecución, si se **leyó** en el código o la documentación de las acciones fijadas (sin probarlo)
o si es una consecuencia de lo anterior.

## La sesión en `claude-code-action`

- **Plugin (visto):** hacen falta `plugin_marketplaces` y `plugins`. El `.claude/settings.json` del repo
  no basta, y la sesión sin el plugin acabó **en verde**: el orquestador tiene que comprobar en el
  `init` del `execution_file` que el plugin y la skill están, no solo la conclusión del job.
- **Versión del plugin (leído):** la entrada del marketplace pide una URL acabada en `.git` y no admite
  una referencia; sale de la rama por defecto. Claude Code y sus dependencias se descargan al ejecutar.
- **Consumo (visto):** `execution_file`, mensaje `result`. Los presupuestos de tokens usan `modelUsage`
  (`usage` omite el modelo secundario). La cuota de Max gastada no aparece en el log.
- **Sesiones largas (visto):** 24,1 minutos (`duration_ms`) con el token OAuth de Max y `timeout-minutes: 45`. Una orden
  de Bash que pase de 120 s necesita `BASH_DEFAULT_TIMEOUT_MS`.
- **Lanzador (leído):** la acción rechaza una ejecución lanzada por un bot si no está en `allowed_bots`:
  afecta a un orquestador que lance `implementar` con el token de la App. Lanzada por Pedro, no hizo
  falta `id-token: write` (visto).
- **Ajustes del proyecto (visto en parte):** la sesión cargó los del repo (apareció su skill `/hola`).
  Si aplica también sus reglas `allow` (`uv run *`, `git push *`), con el token de Claude en el
  entorno, `--allowedTools` no es el único límite. No se probó.

## Identidad y permisos de la App

- **Ids (visto):** App 5980951; usuario `menairos-agente[bot]`, 362780672, tipo `Bot`. En su comentario,
  `performed_via_github_app.id` es la App y `author_association` es `NONE`: un filtro por asociación la
  dejaría fuera.
- **Sus eventos disparan workflows (visto):** su comentario creó una ejecución (saltada por el filtro).
- **Permisos que faltan para `diseno.md` (consecuencia):** sin `actions: write` el orquestador no puede
  lanzar `workflow_dispatch`, y sin permiso de variables no puede escribir `MENAIROS_PAUSA`. No se
  añadieron: lo decide Pedro.
- **Caducidad (leído):** el token de instalación dura 1 hora; una sesión más larga necesita renovarlo.
  Los permisos pedidos por job (`permission-*`) salen en el log; los concedidos, no, y no se probó que
  una escritura de más falle.
- **Etiqueta y Release (visto):** con `contents: write` basta.
- **Comentar (visto):** con `issues: write` sale en una incidencia y da 403 en un PR. Se deduce que ahí
  hace falta `pull_requests: write`; no se probó.

## Red y exfiltración

- **El token en el remoto (visto y leído):** el log de la sesión dice que la acción actualizó la URL
  del remoto con el token. Según su código queda en los argumentos de `git` y en `.git/config`, y
  `harden-runner` declara que recoge argumentos de procesos (no se comprobó qué envió). Con un token de
  escritura, como el del H1, es lo primero a resolver.
- **Lista de destinos (visto):** la del anexo. No es exhaustiva (el monitor avisa de huecos), los
  nombres del runner llevan región y número, y hubo una IP sin nombre. `harden-runner` viene en `block`
  por defecto (leído): antes de bloquear hay que decidir qué se hace con lo que falte.
- **Telemetría (visto):** Claude Code llamó a `http-intake.logs.us5.datadoghq.com`; no se probó qué pasa
  si se bloquea. El informe de `harden-runner` se enlaza en el log, que en un repo público ve cualquiera.

## Codex como check

- **Viable (visto, un PR y dos rondas):** `failure` con un comentario en línea del commit; `success` con
  un comentario del bot que lo nombra y dice «Didn't find any major issues». La respuesta tardó entre
  75 y 92 s.
- **La señal limpia es texto (consecuencia):** no hay un estado ni un contrato publicado; si Codex cambia
  la frase o el idioma, el check se queda en rojo. La reacción 👍 no dispara workflows.
- **Identidad (visto):** id 199175422. La API lo da como `Bot` en comentarios y revisiones, y como `User`
  en las reacciones: un filtro por login, id y tipo las descarta.
- **Quién lo pide (visto solo con Pedro):** la revisión automática está apagada y la pidió su
  `@codex review`; no se probó que lo atienda si lo escribe la App.
- **Mientras revisa (visto, las dos rondas):** un comentario del bot, nuevo o editado, dispara el
  workflow y el check queda en `failure` antes de la respuesta. Para un check obligatorio, mejor
  pendiente que rojo.
- **Quién lo crea (visto):** `codex-review` sale como de GitHub Actions; cualquier workflow con
  `checks: write` puede crear uno con ese nombre. Crearlo con la App permitiría exigir su origen.
- **Disparadores (leído):** no se filtran por autor (cada comentario crea una ejecución, que sale
  saltada), una reacción no dispara nada y `pull_request_review` usa el workflow del commit de fusión
  del PR.
- **Hallazgos (visto):** marcó P1 una inyección de órdenes sintética en la que CodeQL no dio alertas, y
  dio por limpio el commit que la quita. Es un solo caso.

## No probado

- Sesiones de más de 24 minutos, dos a la vez y qué pasa al agotar la cuota de Max.
- El check de Codex como obligatorio en el ruleset.
- `CLAUDE_CODE_REMOTE` y los hooks dentro de Actions.
- Un bot lanzando la sesión.

## Líneas que quedan desfasadas

No se han tocado (decisión de Pedro, T-26). Corregidas en T-01 del H1 (#74):

- `docs/diseno.md` 2.1, «GitHub Actions (`claude-code-action`): pendiente de verificar en T-26», y §8,
  los riesgos del plugin en Actions y del token OAuth.
- `docs/hitos.md`, «Verificaciones del hito 0»: el «(pendiente)» de `claude-code-action`.
- `docs/producto.md`, «etiquetas y Releases, por verificar»: con el token de la App salen; con la sesión
  de la nube de Claude no se probó.
- ADR 0002, el plugin en Actions «por verificar» (y su actualización de T-04).
- ADR 0010, «Codex como revisor bloqueante: pendiente de verificar».
- ADR 0014, la lista de destinos de red «por evaluar».
- `src/menairos/environment/github_settings.py`, el paso de la App: «cuando la App tenga permisos
  (T-26)».
