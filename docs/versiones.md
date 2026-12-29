# Versiones de Menairos

Una sección por versión, la más reciente arriba. La CLI y el plugin van siempre en la misma
versión: cada una la fija `pyproject.toml` y la repite `plugin/.claude-plugin/plugin.json`. Para
instalar o actualizar, ver `docs/manual.md`.

## v3.2.1

Parche de la v3.2.0 ([#213](https://github.com/pdromer0/menairos/issues/213)), sin hito. Arregla el bucle de `/validar-spec`, `/crear-spec --siguiente`, el hook de formato y `politica` con npm, y lleva al modo automático los arreglos #209, #210 y #212. **Los proyectos con modo automático regeneran sus workflows finos** (`menairos entorno actions`, en un PR suyo) para recibir #209, #210 y #212: sin eso siguen fijados al commit anterior. Para pasar un proyecto, «Pasar un proyecto a la v3.2.1» en `docs/manual.md`.

- **#209, permisos de escritura de la sesión.** Las reglas `Edit` y `Write` de los cuatro papeles usan la ruta absoluta de la raíz, `.claude/` se deniega en cualquier subcarpeta y `Bash` vuelve a la raíz tras cada orden: tras un `cd`, la sesión ya no podía escribir en la raíz, `salida.json` incluido. Un intento fallido cuenta, en el comentario de métricas, las escrituras denegadas.
- **#210, el repaso tras un fallo.** `menairos repaso` se lanza también al acabar en `failure` el `orquestador`, y relanza o escala solo la tarea de esa ejecución, sin esperar al cron. Si falla una sesión que lanzó el propio `repaso`, espera al siguiente cron o a un repaso a mano, como en la v3.2.0: GitHub da por inválido el fichero entero de un workflow que se nombra a sí mismo en `workflow_run` ([#217](https://github.com/pdromer0/menairos/issues/217)).
- **#212, un escalado de `implementar` conserva sus commits.** Sube la rama, sin PR, y la sesión siguiente parte de ella; `menairos contexto` da `continuacion` y el comentario del escalado dice si quedó guardada.
- **#213, arreglos de la v3.2.0:**
  - `/validar-spec`: el solucionador dice los estados que admite cada clase y un test los ata a la CLI; el encargo y el reintento van en un fichero de `.cache/menairos/bucle/` y la skill pasa solo su ruta; la CLI da la ruta de cada respuesta y rechaza otra (motivo `ruta`); las mejoras decididas en una revisión corta sin bloqueantes, o en la pasada, se escriben con la capa 1 en verde y sin otra vuelta, y el informe y `avisos` lo dicen.
  - `/crear-spec --siguiente` compara con `producto.md` y propone reabrir las fases 1 a 3, todas a la vez, y `web.md` cubre un hito que añade la web a un proyecto que ya existe.
  - El hook de formato sigue con las demás plantillas si a `plantillas.txt` le falta la línea de una; `stacks.contract` no cambia.
  - `politica` retiene con `typescript-node` los enlaces simbólicos, como con `python-uv`.
  - `docs/manual.md`: «Pasar un proyecto a la v3.2.0» suma E17, A07 y la sección «Tests» de `AGENTS.md`; «Pasar un proyecto a la v3.2.1» es nueva.
  - `docs/hitos.md`: el piloto web hecho, la v3.2.1, el ensayo con un agente director, la prueba de la nube, el H3 y el H4.

## v3.2.0

El hito 2 entero: **especificación dinámica y web**. Especificar un hito cuesta menos (en la demo, 26 min de Pedro de un tope de 45), Menairos construye aplicaciones web con front y back, y quedan arreglados los fallos que dejó el H1 en los guardarraíles, las métricas y el arranque. Se probó en un repo de demo de punta a punta, con un acta por paso (`docs/specs/hito-2/actas/`). Para pasar un proyecto, «Pasar un proyecto a la v3.2.0» en `docs/manual.md`.

- **`/validar-spec` en bucle.** Un revisor de contexto limpio encuentra y el subagente `solucionador-spec` decide cada hallazgo con doce clases: arregla lo que no es tuyo y te deja lo tuyo con sus opciones y una recomendación. Te llega un único informe; lo respondes en bloque, una respuesta por línea, y puedes revocar lo que decidió el solucionador. Lo tuyo que decidiera el solucionador lo escala la CLI.
- **`/crear-spec` con propuestas en bloque**, cambios como diff al especificar el hito siguiente, reglas de contenido que comparten el autor y el revisor, y las métricas de la especificación en el informe del hito.
- **Proyectos web:** la plantilla `typescript-node`, repos con dos lenguajes, la sesión automática para cualquier stack, la comprobación con navegador y capturas en el cierre, la seguridad web y `/crear-spec` y `/preparar-entorno` para proyectos web. Los servicios con Docker no entraron.
- **Plugins de terceros fijados a un commit** (`plugins_terceros`).
- **Arreglos heredados y del recorrido de la demo:** la pausa al publicar la primera vez, la App antes del ruleset, los secretos del automático comprobados por su nombre, el solucionador que escala lo de Pedro (#191), la plantilla `typescript-node` sin alias de YAML (#192), `despertar` tras una fusión y el check ausente (#193), y el entorno y `politica` (#194, #195 y #188).
- **Los proyectos ya generados** regeneran sus workflows finos con `menairos entorno actions` para tener `despertar` y el repaso cada hora, y cambian a mano lo que dice el manual.

## v3.1.1

Parche de la v3.1.0, previo al piloto ([#129](https://github.com/pdromer0/menairos/issues/129)). Ajusta la validación de la especificación, los permisos de las sesiones locales y la fase del stack; no cambia el modo automático.

- **`/validar-spec` cierra la ronda 2 con una revisión corta.** Con 3 bloqueantes o menos, ninguno que cambie el alcance ni contradiga una decisión tuya, y con tu OK, los arreglos van en un commit propio, un revisor de contexto limpio mira solo ese diff, una vez, y los bloqueantes no pasan a «resuelto» hasta que sale limpio. Si encuentra otro, se vuelve a `/crear-spec`, como antes. El uso queda en «Decisiones de Pedro». La CLI no cambia: no es una tercera ronda y no se guarda en el informe.
- **`menairos spec validar` da el error E16** (ahora E01–E16): un `#` sin comillas tras un espacio corta un texto de `hito-N.tareas.yaml` (YAML lo toma por un comentario). Da fichero, línea, tarea y ruta del dato, con el criterio de D05 y su misma detección (`src/menairos/yaml_inline.py`). Si tu `spec validar` se pone en rojo tras actualizar, pon ese texto entre comillas. No cubre `correccion.tareas.yaml`, que escribe la CLI ya con comillas.
- **D05 en `menairos decisiones validar`** ([#128](https://github.com/pdromer0/menairos/pull/128)): el mismo aviso para los ficheros de decisiones, con 18 textos arreglados.
- **Las sesiones locales no pueden poner ni quitar `aprobado-pedro` ni `necesita-pedro` con `gh`**: doce reglas `deny` (`gh pr edit` y `gh issue edit` con `--add-label` o `--remove-label`, y `gh api` con la etiqueta en la ruta de `…/issues/N/labels` o en `labels[]=`), en la plantilla `base` y en `.claude/settings.json`. Un PR o un comentario que solo las nombran, y `en-curso`, siguen pasando. Es una barrera contra el descuido, no una frontera de seguridad. **Los proyectos ya generados no las reciben solos**: copia las reglas a mano (ver `docs/manual.md`).
- **La fase 4 de `/crear-spec` consulta internet** para elegir stack y librerías: el ADR cita el enlace, la fecha de consulta y la compatibilidad con la versión del lenguaje; sin red, lo dice y no da versiones de memoria.
- **`docs/abiertas.md` y `docs/hitos.md`**, al día con lo decidido para el piloto (una plataforma de juegos en Python).

## v3.1.0

El hito 1 entero ([Release v3.1.0](https://github.com/pdromer0/menairos/releases/tag/v3.1.0)): el **modo automático** en GitHub Actions. Un hito de un proyecto se construye con el orquestador, una sesión sin token de escritura por tarea, un publicador, la revisión y la fusión por política; tú respondes a los escalados, apruebas las críticas y revisas el cierre. Todo el H1 se hizo en modo manual; el primer uso real del automático es el piloto.

- **Sesión y publicador:** cada intento es una sesión sin token de escritura (`dontAsk` y *sandbox* impuestos por Menairos) y el contrato `salida.json`; un publicador sin modelo sube la rama y abre el PR. El plugin llega al runner por ruta local desde el commit del workflow; los workflows finos los genera `menairos entorno` con el SHA de la etiqueta (o de una referencia, en una versión `-dev`).
- **Revisión y fusión:** `revisor-pr` y los checks `revision` y `politica`, que crea la App; el ruleset exige `ci` de GitHub Actions, esos dos y CodeQL; fusión por *squash* con un job por REST; dos rondas de corrección y `necesita-pedro` a la tercera.
- **Orquestador y estado:** `menairos siguiente`, el repaso programado, `MENAIROS_PAUSA` (solo la escribes tú), el issue de seguimiento con su tabla de estado y `menairos estado`.
- **Escalado, reintentos y consumo:** el comentario de escalado y tu respuesta, el reintento con un escalón de modelo (esfuerzo máximo `high`), las métricas de cada sesión, el tope diario y los guardarraíles suaves.
- **Cierre:** el workflow `cerrar`, `/cerrar-hito N --aprobar` (siempre tuyo), el N.1 automático con las comprobaciones que fallan y los ajustes de `menairos.toml` que propone un script y tú aceptas.
- **`/validar-spec` con paradas adelantadas.** Ojo al actualizar la CLI: el aviso **E15 cubre también las paradas**, así que un informe de revisión anterior con una parada `abierto` pone en rojo `menairos spec validar` (y la N3) hasta que la respondas o la descartes.
- **Sin licencia.** Menairos sigue sin licencia (decisión de Pedro, 2026-12-14): la v3.1.0 sale sin `license` ni `LICENSE`, y se decide antes de abrirlo a otros usuarios (`docs/abiertas.md`).
- **Para actualizar un proyecto con el modo automático:** vuelve a generar sus workflows finos con `menairos entorno actions`, pon la App y los secretos (`docs/manual.md`) y crea, en un repo público, la política de Actions que permite `pull_request_target`.

## v3.0.1

Parche de la v3.0.0. Arregla lo que salió de la prueba de punta a punta del hito 0 y de su cierre.

**CLI, escrituras en GitHub y push** ([#71](https://github.com/pdromer0/menairos/pull/71)):

- `/implementar` y `/cerrar-hito` hacen el push solo en su llamada, y `.claude/settings.json` lo permite con una regla por prefijo de rama, en vez de `git push *` (#60).
- `/implementar` crea la rama y pone `en-curso` en órdenes separadas: juntas, el modo auto las bloqueaba.
- Una escritura en GitHub con un 2xx que no es JSON ya no se da por fallida: `spec publicar` vuelve a leer lo que creó.
- Un `GET` que falla por un error de red pasajero (TLS, `i/o timeout`, conexión cortada) se reintenta como el que agota el tiempo.
- `menairos entorno repo` sustituye sin preguntar un `.gitignore` cuyas líneas ya están en el de la plantilla, como el de `spec nuevo`.
- El informe del hito admite `nota: …` en una 👁 marcada `[x]` (#63).
- El cierre ya no escapa el código del título de un ADR; corregidos el ADR 0022 y su fila del índice.

**Skills, documentación y versión:**

- `/preparar-entorno` abre sola el PR que marca la especificación como publicada, con el mismo OK que pide para publicarla (#59). Lo fusionas tú.
- `/implementar` no deja ficheros sin seguimiento al acabar: lo que se prueba a mano va a `.cache/menairos/` y, si queda alguno, lo dice y pregunta, sin borrarlo ni commitearlo por su cuenta.
- `/crear-spec` avisa de que, para retomar tras un `/clear`, la sesión tiene que abrirse en la carpeta del proyecto (#61); y `menairos spec estado` nombra el proyecto que haya en una carpeta padre o hija de donde se lanza.
- Seis reglas `deny` nuevas para el push, en el `.claude/settings.json` de Menairos y en la plantilla `base`: a `refs/heads/main` y el borrado de una rama (`--delete`, `-d` y `:rama`), también si la orden lleva varias ramas.
- `docs/manual.md`: el manual de usuario, al día con la v3.0.1.
- `docs/diseno.md` y `docs/abiertas.md`, al día con lo que verificó T-26: los destinos de red del job del agente, Codex como check y el plugin en Actions.
- Los proyectos ya generados no reciben solos las reglas nuevas de `.claude/settings.json` ni el ciclo de `AGENTS.md`: `menairos entorno --comprobar` los lista y `entorno repo` nunca sobrescribe, así que se copian a mano.

## v3.0.0

El hito 0 entero ([Release v3.0.0](https://github.com/pdromer0/menairos/releases/tag/v3.0.0), 2026-12-03): la v3 del método como plugin de Claude Code más una CLI en Python.

- `/crear-spec`, `/validar-spec`, `/preparar-entorno`, `/implementar`, `/sincronizar` y `/cerrar-hito`, con los modos manual y didáctico.
- La CLI `menairos`, determinista y sin modelo: `spec`, `decisiones`, `contexto`, `entorno`, `sincronizar`, `informe` y `cierre`.
- Las plantillas de stack `base` y `python-uv`, con N1, N2 y N3, y el entorno de la nube.
- GitHub solo por REST, con un envoltorio único de `gh api`.
